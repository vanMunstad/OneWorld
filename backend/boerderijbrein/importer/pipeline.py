"""Importpipeline: ruwe aanlevering bewaren, valideren, mappen, quarantaine en importverslag.

Eén transactie per import: ruwe levering, canonieke records, verslag en vervolgopdracht.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import time as _time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from openpyxl import load_workbook

from .. import config, jobs, timeutil
from ..timeutil import AmbiguousLocalTime
from .profiles import PROFILES, detect_profile

MAX_BYTES = 25 * 1024 * 1024
ALLOWED_EXT = (".csv", ".txt", ".xlsx")


class ImportRejected(ValueError):
    pass


class RowError(ValueError):
    """Regel gaat naar quarantaine met een voor de boer leesbare reden."""


# ---------------------------------------------------------------- inlezen

def read_table(filename: str, content: bytes) -> tuple[list[str], list[dict]]:
    name = filename.lower()
    if name.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        header = [str(h).strip().lower() if h is not None else "" for h in next(it)]
        rows = []
        for values in it:
            if values is None or all(v is None for v in values):
                continue
            row = {}
            for h, v in zip(header, values):
                if isinstance(v, datetime):
                    v = v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat()
                elif isinstance(v, date):
                    v = v.isoformat()
                row[h] = "" if v is None else str(v)
            rows.append(row)
        return header, rows
    text = content.decode("utf-8-sig")
    first = text.splitlines()[0] if text else ""
    delim = ";" if first.count(";") >= first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    reader.fieldnames = header
    rows = [{k: (v or "").strip() for k, v in r.items() if k is not None} for r in reader]
    return header, rows


# ---------------------------------------------------------------- context

@dataclass
class Ctx:
    conn: object
    farm_id: int
    source_id: int
    delivery_id: int
    received_at: datetime
    profile_id: str
    profile: dict
    counts: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)
    animals_touched: set = field(default_factory=set)
    dates: list = field(default_factory=list)
    late_dates: Counter = field(default_factory=Counter)
    unit_counts: Counter = field(default_factory=Counter)
    corrections: list = field(default_factory=list)
    seen_in_file: dict = field(default_factory=dict)
    _lev: dict | None = None
    _aliases: dict | None = None
    _groups: dict = field(default_factory=dict)
    _devices: dict = field(default_factory=dict)

    # --- dieren
    def lev_index(self) -> dict:
        if self._lev is None:
            self._lev = {r["value"]: r["animal_id"] for r in self.conn.execute(
                "SELECT value, animal_id FROM animal_identifier WHERE farm_id=%s AND scheme='levensnummer'", (self.farm_id,))}
        return self._lev

    def alias_index(self) -> dict:
        if self._aliases is None:
            idx = defaultdict(list)
            for r in self.conn.execute(
                    "SELECT value, animal_id, valid_from, valid_to FROM animal_identifier WHERE farm_id=%s AND scheme='stalnummer'",
                    (self.farm_id,)):
                idx[r["value"]].append((r["animal_id"], r["valid_from"], r["valid_to"]))
            self._aliases = idx
        return self._aliases

    def animal_by_lev(self, lev: str) -> int:
        aid = self.lev_index().get(lev)
        if aid is None:
            raise RowError(f"levensnummer {lev} is onbekend; eerst stallijst importeren (geen automatisch nieuw dier)")
        return aid

    def animal_by_stall(self, nr: str, at: datetime) -> int:
        cands = [a for a, f, t in self.alias_index().get(nr, []) if (f is None or f <= at) and (t is None or at < t)]
        if not cands:
            raise RowError(f"stalnummer {nr} had op {at.astimezone(timeutil.FARM_TZ):%d-%m-%Y %H:%M} geen geldige koppeling met een dier")
        if len(set(cands)) > 1:
            raise RowError(f"stalnummer {nr} is op dit tijdstip aan meerdere dieren gekoppeld")
        return cands[0]

    def group(self, code: str, purpose: str) -> int:
        key = code.upper()
        if key not in self._groups:
            r = self.conn.execute("SELECT id FROM animal_group WHERE farm_id=%s AND code=%s", (self.farm_id, key)).fetchone()
            if r is None:
                r = self.conn.execute(
                    "INSERT INTO animal_group (farm_id, code, name, purpose) VALUES (%s,%s,%s,%s) RETURNING id",
                    (self.farm_id, key, f"{purpose.capitalize()} {key.title()}", purpose)).fetchone()
                self.counts["nieuwe_groepen"] += 1
            self._groups[key] = r["id"]
        return self._groups[key]

    def device(self, code: str, kind: str) -> int | None:
        if not code:
            return None
        if code not in self._devices:
            r = self.conn.execute("SELECT id FROM device WHERE farm_id=%s AND source_id=%s AND code=%s",
                                  (self.farm_id, self.source_id, code)).fetchone()
            if r is None:
                r = self.conn.execute("INSERT INTO device (farm_id, source_id, code, kind) VALUES (%s,%s,%s,%s) RETURNING id",
                                      (self.farm_id, self.source_id, code, kind)).fetchone()
            self._devices[code] = r["id"]
        return self._devices[code]


def _ts(text: str, ctx: Ctx, field_name: str) -> datetime:
    if not text:
        raise RowError(f"{field_name} ontbreekt")
    tz = ZoneInfo(ctx.profile.get("assume_tz", "Europe/Amsterdam"))
    try:
        return timeutil.parse_timestamp(text, tz)[0]
    except AmbiguousLocalTime as e:
        raise RowError(str(e))
    except ValueError:
        raise RowError(f"{field_name} '{text}' is geen geldig tijdstip")


def _ts_offset(text: str, ctx: Ctx) -> tuple[datetime, str]:
    tz = ZoneInfo(ctx.profile.get("assume_tz", "Europe/Amsterdam"))
    try:
        return timeutil.parse_timestamp(text, tz)
    except AmbiguousLocalTime as e:
        raise RowError(str(e))
    except ValueError:
        raise RowError(f"tijdstip '{text}' is ongeldig")


def _date(text: str, field_name: str) -> date:
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        raise RowError(f"{field_name} '{text}' is geen geldige datum (JJJJ-MM-DD)")


def _hash(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]


def _check_in_file(ctx: Ctx, rid: str, h: str) -> bool:
    """True = al gezien in dit bestand met dezelfde inhoud (dubbel)."""
    prev = ctx.seen_in_file.get(rid)
    if prev is None:
        ctx.seen_in_file[rid] = h
        return False
    if prev == h:
        return True
    raise RowError(f"record {rid} komt twee keer voor in dit bestand met verschillende inhoud")


# ---------------------------------------------------------------- handlers

def h_animal(ctx: Ctx, row: dict) -> str:
    lev = row["levensnummer"]
    nr = row["diernr"]
    if not lev or not nr:
        raise RowError("levensnummer of diernr ontbreekt")
    vanaf = timeutil.day_start_utc(_date(row["diernr_vanaf"], "diernr_vanaf"))
    tot = timeutil.day_start_utc(_date(row["diernr_tot"], "diernr_tot")) if row.get("diernr_tot") else None
    if tot is not None and tot <= vanaf:
        raise RowError("diernr_tot ligt niet na diernr_vanaf")
    c = ctx.conn
    status = "dubbel"
    aid = ctx.lev_index().get(lev)
    if aid is None:
        key = "dier-" + hashlib.sha256(f"{ctx.farm_id}|{lev}".encode()).hexdigest()[:12]
        aid = c.execute(
            "INSERT INTO animal (farm_id, internal_key, display_name, birth_date) VALUES (%s,%s,%s,%s) RETURNING id",
            (ctx.farm_id, key, row.get("naam") or None,
             _date(row["geboortedatum"], "geboortedatum") if row.get("geboortedatum") else None)).fetchone()["id"]
        c.execute("INSERT INTO animal_identifier (farm_id, animal_id, scheme, value, source_id, delivery_id) VALUES (%s,%s,'levensnummer',%s,%s,%s)",
                  (ctx.farm_id, aid, lev, ctx.source_id, ctx.delivery_id))
        ctx.lev_index()[lev] = aid
        ctx.counts["nieuwe_dieren"] += 1
        status = "nieuw"
    ctx.animals_touched.add(aid)
    existing = ctx.alias_index().get(nr, [])
    same = [x for x in existing if x[0] == aid and x[1] == vanaf and x[2] == tot]
    if not same:
        # Alleen dichten van een open periode is een toegestane wijziging.
        open_same = [x for x in existing if x[0] == aid and x[1] == vanaf and x[2] is None and tot is not None]
        for other_aid, f, t in existing:
            if (other_aid, f, t) in open_same:
                continue
            overlaps = (t is None or vanaf < t) and (tot is None or f is None or f < tot)
            if overlaps and other_aid != aid:
                raise RowError(f"stalnummer {nr} overlapt in tijd met een ander dier; handmatige controle nodig")
            if overlaps and other_aid == aid:
                raise RowError(f"stalnummer {nr} overlapt met een bestaande periode van hetzelfde dier")
        if open_same:
            c.execute("UPDATE animal_identifier SET valid_to=%s WHERE farm_id=%s AND animal_id=%s AND scheme='stalnummer' AND value=%s AND valid_from=%s",
                      (tot, ctx.farm_id, aid, nr, vanaf))
            ctx.corrections.append(f"stalnummer {nr}: periode afgesloten per {tot:%Y-%m-%d}")
            existing.remove(open_same[0])
            status = "correctie"
        else:
            status = "nieuw"
        c.execute("""INSERT INTO animal_identifier (farm_id, animal_id, scheme, value, valid_from, valid_to, source_id, delivery_id)
                     SELECT %s,%s,'stalnummer',%s,%s,%s,%s,%s WHERE NOT EXISTS (SELECT 1 FROM animal_identifier
                     WHERE farm_id=%s AND animal_id=%s AND scheme='stalnummer' AND value=%s AND valid_from=%s)""",
                  (ctx.farm_id, aid, nr, vanaf, tot, ctx.source_id, ctx.delivery_id, ctx.farm_id, aid, nr, vanaf))
        existing.append((aid, vanaf, tot))
        ctx.alias_index()[nr] = existing
    if row.get("afvoerdatum"):
        _upsert_event(ctx, aid, f"stallijst-afvoer-{lev}", "afvoer", _date(row["afvoerdatum"], "afvoerdatum"), None)
    return status


def _interval_upsert(ctx: Ctx, table: str, rid: str, values: dict, overlap_sql: str | None, overlap_args: tuple) -> str:
    c = ctx.conn
    h = _hash(*values.values())
    if _check_in_file(ctx, rid, h):
        return "dubbel"
    cur = c.execute(f"SELECT * FROM {table} WHERE farm_id=%s AND source_id=%s AND source_record_id=%s",
                    (ctx.farm_id, ctx.source_id, rid)).fetchone()
    if cur:
        same = all(cur[k] == v for k, v in values.items() if k not in ("recorded_at",))
        if same:
            return "dubbel"
        changed = [k for k, v in values.items() if k not in ("recorded_at",) and cur[k] != v]
        if changed == ["valid_to"] and cur["valid_to"] is None:
            c.execute(f"UPDATE {table} SET valid_to=%s WHERE id=%s", (values["valid_to"], cur["id"]))
            ctx.corrections.append(f"{rid}: einddatum vastgelegd")
            return "correctie"
        raise RowError(f"{rid} wijzigt een bestaand interval ({', '.join(changed)}); vraagt handmatige controle")
    if overlap_sql:
        clash = c.execute(overlap_sql, overlap_args).fetchone()
        if clash:
            raise RowError(f"{rid} overlapt in tijd met bestaand record {clash['source_record_id']}")
    cols = ["farm_id", "source_id", "delivery_id", "source_record_id", *values.keys()]
    args = [ctx.farm_id, ctx.source_id, ctx.delivery_id, rid, *values.values()]
    c.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})", args)
    return "nieuw"


def h_membership(ctx: Ctx, row: dict) -> str:
    aid = ctx.animal_by_lev(row["levensnummer"])
    gid = ctx.group(row["groep"], ctx.profile.get("group_purpose", "voergroep"))
    vf = _ts(row["vanaf"], ctx, "vanaf")
    vt = _ts(row["tot"], ctx, "tot") if row.get("tot") else None
    if vt is not None and vt <= vf:
        raise RowError("'tot' ligt niet na 'vanaf'")
    rec = _ts(row["geregistreerd_op"], ctx, "geregistreerd_op") if row.get("geregistreerd_op") else ctx.received_at
    ctx.animals_touched.add(aid)
    overlap = """SELECT m.source_record_id FROM membership m JOIN animal_group g ON g.id=m.group_id
                 WHERE m.farm_id=%s AND m.animal_id=%s AND g.purpose=(SELECT purpose FROM animal_group WHERE id=%s)
                 AND m.source_record_id<>%s AND (m.valid_to IS NULL OR m.valid_to > %s) AND (%s::timestamptz IS NULL OR m.valid_from < %s)"""
    return _interval_upsert(ctx, "membership", row["lidmaatschap_id"],
                            {"animal_id": aid, "group_id": gid, "valid_from": vf, "valid_to": vt, "recorded_at": rec},
                            overlap, (ctx.farm_id, aid, gid, row["lidmaatschap_id"], vf, vt, vt))


def h_ration(ctx: Ctx, row: dict) -> str:
    gid = ctx.group(row["groep"], "voergroep")
    code, version = row["rantsoen"], row["versie"]
    if not code or not version:
        raise RowError("rantsoen of versie ontbreekt")
    r = ctx.conn.execute("SELECT id FROM ration_version WHERE farm_id=%s AND code=%s AND version=%s", (ctx.farm_id, code, version)).fetchone()
    if r is None:
        r = ctx.conn.execute("INSERT INTO ration_version (farm_id, code, version, description, source_id) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                             (ctx.farm_id, code, version, row.get("omschrijving") or None, ctx.source_id)).fetchone()
    vf = _ts(row["aangeboden_vanaf"], ctx, "aangeboden_vanaf")
    vt = _ts(row["aangeboden_tot"], ctx, "aangeboden_tot") if row.get("aangeboden_tot") else None
    if vt is not None and vt <= vf:
        raise RowError("'aangeboden_tot' ligt niet na 'aangeboden_vanaf'")
    rec = _ts(row["geregistreerd_op"], ctx, "geregistreerd_op") if row.get("geregistreerd_op") else ctx.received_at
    overlap = """SELECT source_record_id FROM ration_offer WHERE farm_id=%s AND group_id=%s AND source_record_id<>%s
                 AND (valid_to IS NULL OR valid_to > %s) AND (%s::timestamptz IS NULL OR valid_from < %s)"""
    return _interval_upsert(ctx, "ration_offer", row["registratie_id"],
                            {"group_id": gid, "ration_version_id": r["id"], "valid_from": vf, "valid_to": vt, "recorded_at": rec},
                            overlap, (ctx.farm_id, gid, row["registratie_id"], vf, vt, vt))


def _upsert_event(ctx: Ctx, aid: int, rid: str, kind: str, day: date, recorded: datetime | None) -> str:
    c = ctx.conn
    et = timeutil.day_start_utc(day)
    rec = recorded or ctx.received_at
    details = {"datum": day.isoformat(), "precisie": "dag"}
    h = _hash(aid, kind, day)
    if _check_in_file(ctx, rid, h):
        return "dubbel"
    cur = c.execute("SELECT * FROM farm_event WHERE farm_id=%s AND source_id=%s AND source_record_id=%s AND superseded_at IS NULL",
                    (ctx.farm_id, ctx.source_id, rid)).fetchone()
    if cur and cur["animal_id"] == aid and cur["kind"] == kind and cur["event_time"] == et:
        return "dubbel"
    if cur:
        c.execute("UPDATE farm_event SET superseded_at=%s WHERE id=%s", (rec, cur["id"]))
    new = c.execute("""INSERT INTO farm_event (farm_id, animal_id, kind, event_time, recorded_at, source_id, delivery_id, source_record_id, details)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (ctx.farm_id, aid, kind, et, rec, ctx.source_id, ctx.delivery_id, rid, json.dumps(details))).fetchone()
    if cur:
        c.execute("UPDATE farm_event SET superseded_by=%s WHERE id=%s", (new["id"], cur["id"]))
        old = cur["event_time"].astimezone(timeutil.FARM_TZ).date()
        ctx.corrections.append(f"{rid}: {kind} {old:%d-%m-%Y} → {day:%d-%m-%Y} (bekend sinds {rec.astimezone(timeutil.FARM_TZ):%d-%m-%Y})")
        return "correctie"
    return "nieuw"


def h_event(ctx: Ctx, row: dict) -> str:
    aid = ctx.animal_by_lev(row["levensnummer"])
    kind = row["soort"].strip().lower()
    if kind not in ("afkalven", "afvoer", "aanvoer"):
        raise RowError(f"soort '{row['soort']}' wordt (nog) niet ondersteund")
    rec = _ts(row["geregistreerd_op"], ctx, "geregistreerd_op") if row.get("geregistreerd_op") else None
    ctx.animals_touched.add(aid)
    return _upsert_event(ctx, aid, row["gebeurtenis_id"], kind, _date(row["datum"], "datum"), rec)


class ObsWriter:
    """Verzamelt nieuwe waarnemingen; schrijft ze in één COPY (snel en binnen de transactie)."""

    def __init__(self, ctx: Ctx):
        self.ctx = ctx
        self.rows: list[tuple] = []
        self.existing = {r["source_record_id"]: (r["id"], r["content_hash"]) for r in ctx.conn.execute(
            "SELECT id, source_record_id, content_hash FROM observation WHERE farm_id=%s AND source_id=%s AND superseded_at IS NULL",
            (ctx.farm_id, ctx.source_id))}
        last = ctx.conn.execute("SELECT max(business_date) AS m FROM observation WHERE farm_id=%s AND source_id=%s AND superseded_at IS NULL",
                                (ctx.farm_id, ctx.source_id)).fetchone()["m"]
        # Bronniveau: een dag is afgesloten als er al gegevens van een latere dag zijn.
        self.last_closed = (last - timedelta(days=1)) if last else None

    def add(self, aid, metric, value, unit, raw_value, raw_unit, ts, offset, device_id, rid) -> str:
        ctx = self.ctx
        h = _hash(aid, ts.isoformat(), metric, raw_value, raw_unit, device_id)
        if _check_in_file(ctx, rid, h):
            return "dubbel"
        prev = self.existing.get(rid)
        if prev and prev[1] == h:
            return "dubbel"
        bd = timeutil.business_date(ts)
        row = (ctx.farm_id, aid, metric, value, unit, raw_value, raw_unit, ts, offset, bd, device_id,
               ctx.source_id, ctx.delivery_id, rid, h, ctx.received_at)
        ctx.dates.append(bd)
        ctx.animals_touched.add(aid)
        if prev:
            c = ctx.conn
            c.execute("UPDATE observation SET superseded_at=%s WHERE id=%s", (ctx.received_at, prev[0]))
            new = c.execute("""INSERT INTO observation (farm_id, animal_id, metric, value, unit, value_raw, unit_raw, observed_at, observed_offset,
                              business_date, device_id, source_id, delivery_id, source_record_id, content_hash, recorded_at)
                              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", row).fetchone()
            c.execute("UPDATE observation SET superseded_by=%s WHERE id=%s", (new["id"], prev[0]))
            self.existing[rid] = (new["id"], h)
            ctx.corrections.append(f"{rid}: waarde gecorrigeerd naar {raw_value} {raw_unit} (oude waarde bewaard)")
            return "correctie"
        if self.last_closed and bd <= self.last_closed:
            ctx.late_dates[bd.isoformat()] += 1
        self.rows.append(row)
        return "nieuw"

    def flush(self):
        if not self.rows:
            return
        with self.ctx.conn.cursor() as cur:
            with cur.copy("""COPY observation (farm_id, animal_id, metric, value, unit, value_raw, unit_raw, observed_at, observed_offset,
                             business_date, device_id, source_id, delivery_id, source_record_id, content_hash, recorded_at) FROM STDIN""") as cp:
                for r in self.rows:
                    cp.write_row(r)
        self.rows = []


def _number(text: str, field_name: str) -> float:
    try:
        v = float(text.replace(",", "."))
    except (ValueError, AttributeError):
        raise RowError(f"{field_name} '{text}' is geen getal")
    if v < 0:
        raise RowError(f"{field_name} is negatief")
    return v


def h_milking(ctx: Ctx, row: dict, w: ObsWriter) -> str:
    ts, offset = _ts_offset(row["tijdstip"], ctx)
    aid = ctx.animal_by_stall(row["diernr"], ts)
    if row.get("levensnummer"):
        if ctx.lev_index().get(row["levensnummer"]) != aid:
            raise RowError("levensnummer en stalnummer wijzen naar verschillende dieren")
    unit_raw = row["eenheid"]
    mapping = ctx.profile["units"].get(unit_raw.strip().lower())
    if mapping is None:
        raise RowError(f"eenheid '{unit_raw}' is niet vastgelegd in het profiel; geen omrekening verzonnen")
    metric, unit = mapping
    value = _number(row["melk"], "melk")
    ctx.unit_counts[unit] += 1
    dev = ctx.device(row.get("melkplaats", ""), "melkplaats")
    return w.add(aid, metric, value, unit, row["melk"], unit_raw, ts, offset, dev, row["melking_id"])


def h_daily(ctx: Ctx, row: dict, w: ObsWriter) -> str:
    aid = ctx.animal_by_lev(row["levensnummer"])
    day = _date(row["datum"], "datum")
    metric, unit = ctx.profile["metric"]
    col = [c for c in ctx.profile["required"] if c not in ("levensnummer", "datum")][0]
    value = _number(row[col], col)
    rid = f"{row['levensnummer']}|{day.isoformat()}"   # gedocumenteerde fallback-sleutel
    dev = ctx.device("herkauwsensoren", "sensor")
    return w.add(aid, metric, value, unit, row[col], unit, timeutil.day_start_utc(day), None, dev, rid)


def h_energy(ctx: Ctx, row: dict) -> str:
    ts, offset = _ts_offset(row["uur_start"], ctx)
    if ts.minute or ts.second:
        raise RowError("uur_start is geen heel uur")
    vals = [_number(row[c], c) for c in ("zon_kwh", "koeling_kwh", "overig_kwh")]
    temp = None
    if row.get("tanktemp_c"):
        try:
            temp = float(row["tanktemp_c"].replace(",", "."))
        except ValueError:
            raise RowError(f"tanktemp_c '{row['tanktemp_c']}' is geen getal")
    rid = row["meting_id"]
    if not rid:
        raise RowError("meting_id ontbreekt")
    h = _hash(ts.isoformat(), *vals, temp)
    if _check_in_file(ctx, rid, h):
        return "dubbel"
    c, key = ctx.conn, (ctx.farm_id, ctx.source_id, rid)
    cur = c.execute("SELECT id, content_hash FROM energy_hour WHERE farm_id=%s AND source_id=%s AND source_record_id=%s AND superseded_at IS NULL", key).fetchone()
    if cur and cur["content_hash"] == h:
        return "dubbel"
    clash = c.execute("SELECT source_record_id FROM energy_hour WHERE farm_id=%s AND hour_start=%s AND superseded_at IS NULL AND id<>%s",
                      (ctx.farm_id, ts, cur["id"] if cur else 0)).fetchone()
    if clash:
        raise RowError(f"voor dit uur bestaat al meting {clash['source_record_id']}")
    if cur:
        c.execute("UPDATE energy_hour SET superseded_at=%s WHERE id=%s", (ctx.received_at, cur["id"]))
        ctx.corrections.append(f"{rid}: uurwaarden gecorrigeerd (oude waarden bewaard)")
    bd = timeutil.business_date(ts)
    ctx.dates.append(bd)
    c.execute("""INSERT INTO energy_hour (farm_id, hour_start, observed_offset, business_date, solar_kwh, cooling_kwh, other_kwh, tank_temp_c,
                 source_id, delivery_id, source_record_id, content_hash, recorded_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
              (ctx.farm_id, ts, offset, bd, *vals, temp, ctx.source_id, ctx.delivery_id, rid, h, ctx.received_at))
    return "correctie" if cur else "nieuw"


HANDLERS = {"energy_hour": h_energy, "animal": h_animal, "membership": h_membership, "ration_offer": h_ration, "farm_event": h_event,
            "observation": h_milking, "daily_observation": h_daily}


# ---------------------------------------------------------------- hoofdfunctie

def import_file(conn, farm_id: int, filename: str, content: bytes, profile_id: str | None = None,
                user_id: int | None = None) -> dict:
    """Importeer één bestand. Moet binnen een transactie worden aangeroepen (zie db.transaction)."""
    t0 = _time.monotonic()
    if not filename.lower().endswith(ALLOWED_EXT):
        raise ImportRejected("alleen .csv, .txt of .xlsx worden geaccepteerd")
    if len(content) > MAX_BYTES:
        raise ImportRejected("bestand is groter dan 25 MB")
    try:
        header, rows = read_table(filename, content)
    except Exception as e:  # noqa: BLE001 - leesfout wordt een begrijpelijk verslag
        raise ImportRejected(f"bestand kon niet worden gelezen: {e.__class__.__name__}")
    profile_id = profile_id or detect_profile(header, filename)
    if profile_id is None or profile_id not in PROFILES:
        raise ImportRejected("geen passend mappingprofiel gevonden voor kolommen: " + ", ".join(header))
    profile = PROFILES[profile_id]
    missing = [c for c in profile["required"] if c not in header]
    if missing:
        raise ImportRejected(f"verplichte kolommen ontbreken voor profiel {profile_id}: {', '.join(missing)}")
    src = conn.execute("SELECT id, name FROM source WHERE farm_id=%s AND code=%s", (farm_id, profile["source_code"])).fetchone()
    if src is None:
        raise ImportRejected(f"bron {profile['source_code']} is niet ingericht voor dit bedrijf")
    now = timeutil.now()
    sha = hashlib.sha256(content).hexdigest()
    started = now

    dup = conn.execute("SELECT id, filename, received_at FROM raw_delivery WHERE farm_id=%s AND source_id=%s AND sha256=%s",
                       (farm_id, src["id"], sha)).fetchone()
    if dup:
        report = {"samenvatting": [f"Dit bestand is al eerder ingelezen ({dup['filename']}, levering #{dup['id']}). Er is niets gewijzigd."],
                  "aantallen": {"regels": len(rows)}, "sha256": sha, "eerdere_levering": dup["id"]}
        run = conn.execute("""INSERT INTO import_run (farm_id, delivery_id, source_id, profile_id, filename, started_at, finished_at, status, report)
                              VALUES (%s,%s,%s,%s,%s,%s,%s,'al_geimporteerd',%s) RETURNING id""",
                           (farm_id, dup["id"], src["id"], profile_id, filename, started, now, json.dumps(report))).fetchone()
        return {"import_run_id": run["id"], "status": "al_geimporteerd", "report": report}

    raw_dir = config.settings.raw_dir / str(farm_id)
    raw_dir.mkdir(parents=True, exist_ok=True)
    ext = ".xlsx" if filename.lower().endswith(".xlsx") else ".csv"
    path = raw_dir / f"{sha}{ext}"
    if not path.exists():
        path.write_bytes(content)
    delivery = conn.execute("""INSERT INTO raw_delivery (farm_id, source_id, profile_id, filename, sha256, size_bytes, storage_path, received_at)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                            (farm_id, src["id"], profile_id, filename, sha, len(content), str(path), now)).fetchone()
    run = conn.execute("""INSERT INTO import_run (farm_id, delivery_id, source_id, profile_id, filename, started_at, status)
                          VALUES (%s,%s,%s,%s,%s,%s,'bezig') RETURNING id""",
                       (farm_id, delivery["id"], src["id"], profile_id, filename, started)).fetchone()
    ctx = Ctx(conn, farm_id, src["id"], delivery["id"], now, profile_id, profile)
    handler = HANDLERS[profile["entity"]]
    writer = ObsWriter(ctx) if profile["entity"] in ("observation", "daily_observation") else None
    quarantine = []
    for i, row in enumerate(rows, start=2):  # regel 1 is de kop
        try:
            status = handler(ctx, row, writer) if writer else handler(ctx, row)
            ctx.counts[status] += 1
        except RowError as e:
            ctx.counts["quarantaine"] += 1
            quarantine.append((i, row, str(e)))
    if writer:
        writer.flush()
    for i, row, reason in quarantine:
        conn.execute("INSERT INTO quarantine_row (farm_id, import_run_id, row_number, raw, reason) VALUES (%s,%s,%s,%s,%s)",
                     (farm_id, run["id"], i, json.dumps(row), reason))

    summary = [f"{len(rows)} regels gelezen met profiel '{profile['label']}' (bron: {src['name']})."]
    summary.append(f"Nieuw: {ctx.counts['nieuw']}, al bekend (dubbel): {ctx.counts['dubbel']}, "
                   f"correcties: {ctx.counts['correctie']}, in quarantaine: {ctx.counts['quarantaine']}.")
    if ctx.counts["nieuwe_dieren"]:
        summary.append(f"{ctx.counts['nieuwe_dieren']} dieren aangemaakt.")
    if ctx.unit_counts.get("L"):
        summary.append(f"{ctx.unit_counts['L']} melkingen in liters opgeslagen als melkvolume; NIET omgerekend naar kg "
                       "(geen vastgelegde omrekening). Deze dieren tellen niet mee in kg-vergelijkingen.")
    if ctx.late_dates:
        days = ", ".join(f"{date.fromisoformat(d):%d-%m} ({n})" for d, n in sorted(ctx.late_dates.items()))
        summary.append(f"Nagekomen gegevens voor dagen die al als afgesloten golden: {days}. "
                       "Een eerdere levering was dus onvolledig; afhankelijke conclusies worden herberekend.")
    if quarantine:
        reasons = Counter(r for _, _, r in quarantine)
        summary.append("Quarantaine: " + "; ".join(f"{n}× {r}" for r, n in reasons.most_common(5)))
    if ctx.dates:
        summary.append(f"Periode in dit bestand: {min(ctx.dates):%d-%m-%Y} t/m {max(ctx.dates):%d-%m-%Y}.")
    report = {
        "samenvatting": summary,
        "aantallen": {"regels": len(rows), **{k: v for k, v in ctx.counts.items()}},
        "correcties": ctx.corrections[:50],
        "quarantaine_voorbeelden": [{"regel": i, "reden": r, "inhoud": row} for i, row, r in quarantine[:20]],
        "nagekomen_dagen": dict(ctx.late_dates),
        "eenheden": dict(ctx.unit_counts),
        "periode": [min(ctx.dates).isoformat(), max(ctx.dates).isoformat()] if ctx.dates else None,
        "dieren_geraakt": len(ctx.animals_touched),
        "sha256": sha, "profiel": profile_id, "duur_s": round(_time.monotonic() - t0, 2),
    }
    conn.execute("UPDATE import_run SET finished_at=%s, status='verwerkt', report=%s WHERE id=%s",
                 (timeutil.now(), json.dumps(report), run["id"]))
    if ctx.late_dates:
        days = sorted(ctx.late_dates)
        conn.execute("""INSERT INTO data_issue (farm_id, source_id, kind, issue_key, title, details, created_at)
                        VALUES (%s,%s,'nagekomen_gegevens',%s,%s,%s,%s) ON CONFLICT (farm_id, issue_key) DO NOTHING""",
                     (farm_id, src["id"], f"nagekomen:{src['id']}:{delivery['id']}",
                      f"{filename}: nagekomen gegevens voor {', '.join(date.fromisoformat(d).strftime('%d-%m-%Y') for d in days)} "
                      "(die dag(en) leken eerder compleet; conclusies worden opnieuw berekend)",
                      json.dumps({"dagen": ctx.late_dates, "levering": delivery["id"]}), now))
    if profile["entity"] != "energy_hour":   # energie wordt bij opvragen berekend; geen dierregels of graaf geraakt
        jobs.enqueue(conn, farm_id, "recompute", {"reason": f"import {run['id']}", "delivery_id": delivery["id"]})
    return {"import_run_id": run["id"], "status": "verwerkt", "report": report}
