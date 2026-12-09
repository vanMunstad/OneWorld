import { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, type Json, fmtChange, METRIC_LABEL, SOURCE_LABEL } from "../api";
import { Card, DailyBars, ErrorBox, Icon, Status } from "../components";
import type { Ctx } from "../App";

export function Animals() {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Json[]>([]);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => api(`/animals?q=${encodeURIComponent(q)}`).then(setRows).catch((e) => setErr(e.message)), 200);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div>
      <h2>Koeien</h2>
      <input className="search" placeholder="Stalnummer, levensnummer of naam" value={q} onChange={(e) => setQ(e.target.value)} inputMode="search" />
      <ErrorBox error={err} />
      <p className="meta" style={{ margin: "10px 2px 0" }}>{rows.length} dieren</p>
      <ul className="cows">
        {rows.map((a) => (
          <li key={a.id}>
            <a className="cow" href={`#/koe/${a.id}`}>
              <span className={`tag-no ${a.stall ? "" : "none"}`}>{a.stall ?? "—"}</span>
              <span className="txt">
                <b>{a.stall ? `Koe ${a.stall}` : "Geen stalnummer"} · {a.display_name}</b>
                <span>{a.groep ? `Voergroep ${a.groep.toLowerCase()}` : "geen geldige groep (bijv. afgevoerd)"} · {a.levensnummer}</span>
              </span>
              {a.open_signals > 0 && <span className="dot" title={`${a.open_signals} open signaal`} aria-label={`${a.open_signals} open signaal`} />}
              <span className="chev"><Icon name="chevron" size={18} /></span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AnimalDetail({ id, ctx }: { id: string; ctx: Ctx }) {
  const [d, setD] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [knownAt, setKnownAt] = useState("");
  const [note, setNote] = useState("");
  const [resolve, setResolve] = useState<Json>(null);
  const canWrite = ctx.me?.user.role !== "adviseur";
  const load = () => api(`/animals/${id}${knownAt ? `?known_at=${knownAt}T12:00:00` : ""}`).then(setD).catch((e) => setErr(e.message));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [id, knownAt]);
  if (!d) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;
  const a = d.animal;
  const to = d.series.melk_massa_kg.at(-1)?.date ?? d.series.herkauwen_min_dag.at(-1)?.date;
  const from = to ? new Date(new Date(to + "T12:00:00Z").getTime() - 20 * 864e5).toISOString().slice(0, 10) : "";
  const mw = d.windows.find((w: Json) => w.metric === "melk_massa_kg");
  const rw = d.windows.find((w: Json) => w.metric === "herkauwen_min_dag");
  const curGroup = d.groups.find((g: Json) => !g.valid_to);

  const check = async () => {
    setErr(null);
    try { setResolve(await api("/notes/resolve", { body: { text: note } })); } catch (e) { setErr((e as Error).message); }
  };
  const save = async () => {
    try {
      await api(`/animals/${id}/notes`, { body: { text: note, confirmed: true } });
      setNote(""); setResolve(null); load();
    } catch (e) { setErr((e as Error).message); }
  };
  const mentionOk = !resolve?.number || resolve.candidates.some((c: Json) => c.current && String(c.id) === id);

  return (
    <div>
      <div className="dossier-head">
        <span className="tag-no">{a.stall ?? "—"}</span>
        <div>
          <h2>Koe {a.stall ?? "—"} <span className="muted">· {a.display_name}</span></h2>
          <p className="meta" style={{ margin: 0 }}>{a.levensnummer}{curGroup ? ` · voergroep ${String(curGroup.code).toLowerCase()}` : ""}</p>
        </div>
      </div>
      <div className="stats">
        <div className="stat"><b>{d.lactation.days_in_milk ?? "—"}</b><span>dagen in lactatie</span></div>
        <div className={`stat ${mw?.ratio != null && mw.ratio < 1 ? "down" : ""}`}><b>{mw?.ratio != null ? fmtChange(mw.ratio) : "—"}</b><span>melk t.o.v. basis</span></div>
        <div className={`stat ${rw?.ratio != null && rw.ratio < 1 ? "down" : ""}`}><b>{rw?.ratio != null ? fmtChange(rw.ratio) : "—"}</b><span>herkauwen t.o.v. basis</span></div>
      </div>
      <ErrorBox error={err} />
      <div className="row">
        <label className="meta">Historische weergave (alleen wat toen bekend was):{" "}
          <input type="date" value={knownAt} onChange={(e) => setKnownAt(e.target.value)} />
        </label>
        {knownAt && <button className="link" onClick={() => setKnownAt("")}>terug naar nu</button>}
        <a className="btn secondary" href={`/api/animals/${id}/export`} onClick={async (e) => {
          e.preventDefault();
          const txt = await api(`/animals/${id}/export`);
          const url = URL.createObjectURL(new Blob([txt], { type: "text/markdown" }));
          const l = document.createElement("a"); l.href = url; l.download = `dossier-koe-${a.stall ?? id}.md`; l.click();
        }}>Overzicht downloaden</a>
      </div>
      <Card title="Lactatie"><p className={d.lactation.status === "conflict" ? "warnline" : ""}>{d.lactation.text}</p></Card>

      {d.signals.length > 0 && (
        <Card title="Signalen">
          <ul className="list">{d.signals.map((s: Json) => (
            <li key={s.id}><a href={`#/signaal/${s.id}`}>{s.status === "ingetrokken" ? <s>{s.title}</s> : s.title}</a>
              <div className="meta"><Status value={s.status} /> {fmtDate(s.reference_date)}</div></li>))}</ul>
        </Card>
      )}

      <Card title="Metingen (laatste 21 dagen)">
        {to ? (
          <>
            <DailyBars title="Melk" unit="kg/dag" points={d.series.melk_massa_kg} from={from} to={to}
              baseline={mw ? [mw.baseline_from, mw.baseline_to] : undefined} window={mw ? [mw.window_from, mw.window_to] : undefined} />
            {d.series.melk_volume_l.length > 0 && (
              <DailyBars title="Melkvolume (niet omgerekend naar kg)" unit="L/dag" points={d.series.melk_volume_l} from={from} to={to} />
            )}
            <DailyBars title="Herkauwen" unit="min/dag" points={d.series.herkauwen_min_dag} from={from} to={to}
              baseline={rw ? [rw.baseline_from, rw.baseline_to] : undefined} window={rw ? [rw.window_from, rw.window_to] : undefined} />
            {d.windows.map((w: Json) => (
              <p key={w.id} className="meta">{METRIC_LABEL[w.metric] ?? w.metric}: {w.ratio != null ? `${fmtChange(w.ratio)} t.o.v. eigen basis` : "geen vergelijking mogelijk"} · analysedatum {fmtDate(w.analysis_date)} · gegevens {w.coverage_status}{w.coverage_reason ? ` · ${w.coverage_reason}` : ""}</p>
            ))}
          </>
        ) : <p className="muted">Geen metingen bekend.</p>}
      </Card>

      <Card title="Taken en uitkomsten">
        {d.tasks.length === 0 && <p className="muted">Geen taken.</p>}
        <ul className="list">{d.tasks.map((t: Json) => (
          <li key={t.id}><a href={`#/taak/${t.id}`}>{t.title}</a><div className="meta"><Status value={t.status} /> {t.owner_name ?? ""}</div></li>))}</ul>
        {d.outcomes.map((o: Json, i: number) => <p key={i} className="outcome">✔ {fmtDateTime(o.observed_at)} — {o.text} <span className="meta">({o.by_name})</span></p>)}
      </Card>

      <Card title="Notities">
        {canWrite && !d.known_at && (
          <div className="form">
            <textarea value={note} onChange={(e) => { setNote(e.target.value); setResolve(null); }}
              placeholder="Bijv. Koe 381 loopt afwijkend; morgen opnieuw bekijken." rows={2} />
            {!resolve ? <button disabled={!note.trim()} onClick={check}>Controleer</button> : (
              <div className={mentionOk ? "note" : "warnline"}>
                <p>Deze notitie wordt vastgelegd bij <strong>koe {a.stall} ({a.display_name}, {a.levensnummer})</strong>.</p>
                {resolve.number && <p>{resolve.message} {resolve.candidates.map((c: Json) => `${c.display_name}${c.current ? " (nu)" : " (vroeger)"}`).join(", ")}</p>}
                {!mentionOk && <p>Het genoemde nummer hoort nu bij een ander dier. Controleer voordat u bevestigt.</p>}
                <button onClick={save}>Bevestig notitie</button> <button className="secondary" onClick={() => setResolve(null)}>Annuleer</button>
              </div>
            )}
          </div>
        )}
        <ul className="list">{d.notes.map((n: Json) => (
          <li key={n.id}>{n.text}<div className="meta">{n.status} · {n.author} · {fmtDateTime(n.created_at)}</div></li>))}</ul>
      </Card>

      <Card title="Groepen in de tijd">
        <table className="small"><thead><tr><th>Groep</th><th>Vanaf</th><th>Tot</th><th>Bron</th></tr></thead>
          <tbody>{d.groups.map((g: Json) => (
            <tr key={g.id}><td>{g.code}</td><td>{fmtDateTime(g.valid_from)}</td><td>{g.valid_to ? fmtDateTime(g.valid_to) : "open"}</td><td>{g.source_record_id}</td></tr>))}</tbody></table>
      </Card>
      <Card title="Identiteit en aliassen">
        <table className="small"><thead><tr><th>Soort</th><th>Waarde</th><th>Geldig</th></tr></thead>
          <tbody>{d.identifiers.map((i: Json, k: number) => (
            <tr key={k}><td>{i.scheme}</td><td>{i.value}</td><td>{i.valid_from ? `${fmtDate(i.valid_from)} – ${i.valid_to ? fmtDate(i.valid_to) : "nu"}` : "altijd"}</td></tr>))}</tbody></table>
      </Card>
      <Card title="Gebeurtenissen">
        <table className="small"><thead><tr><th>Soort</th><th>Datum</th><th>Bekend sinds</th><th>Bron</th></tr></thead>
          <tbody>{d.events.map((e: Json) => (
            <tr key={e.id} className={e.current ? "" : "superseded"}><td>{e.kind}{!e.current && " (gecorrigeerd)"}</td><td>{fmtDate(e.date)}</td>
              <td>{fmtDate(e.recorded_at)}</td><td>{SOURCE_LABEL[e.source_code] ?? e.source_code}</td></tr>))}</tbody></table>
      </Card>
      <Card title="Wat ontbreekt" tone="muted"><ul>{d.missing.map((m: string) => <li key={m}>{m}</li>)}</ul></Card>
    </div>
  );
}
