import { useEffect, useState } from "react";
import { api, fmtDate, fmtNum, type Json } from "../api";
import { Card, ErrorBox, Icon } from "../components";

type Serie = { key: string; label: string; cls: string };
const MONTHS: Record<string, string> = { "09": "september", "10": "oktober", "11": "november" };
const hourOf = (iso: string) => iso.slice(11, 13);

/** Gestapelde uurstaven; beide grafieken op het scherm gebruiken dezelfde tijdas. */
function HourBars({ title, hours, series, max }: { title: string; hours: Json[]; series: Serie[]; max: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 340, H = 118, padL = 26, padB = 16, padT = 6;
  const bw = (W - padL) / hours.length;
  const plot = H - padT - padB;
  const h = (v: number) => (plot * v) / max;
  const active = hover != null ? hours[hover] : null;
  return (
    <figure className="viz">
      <figcaption>{title} <span className="muted">(kWh per uur)</span></figcaption>
      <div className="legend">
        {series.map((s) => <span key={s.key}><i className={s.cls} />{s.label}</span>)}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}, kWh per uur`} onMouseLeave={() => setHover(null)}>
        {[0, 0.5, 1].map((f) => (
          <g key={f} className="axis">
            <line x1={padL} x2={W} y1={padT + plot * (1 - f)} y2={padT + plot * (1 - f)} />
            <text x={padL - 4} y={padT + plot * (1 - f) + 3} textAnchor="end">{fmtNum(max * f, max < 10 && f === 0.5 ? 1 : 0)}</text>
          </g>
        ))}
        {hours.map((r, i) => {
          let y = H - padB;
          return (
            <g key={r.hour} onMouseEnter={() => setHover(i)} onClick={() => setHover(i)} opacity={hover == null || hover === i ? 1 : 0.55}>
              <rect x={padL + i * bw} y={padT} width={bw} height={plot} fill="transparent" />
              {series.map((s) => {
                const bh = h(r[s.key]);
                if (bh < 0.4) return null;
                y -= bh;
                return <rect key={s.key} className={s.cls} x={padL + i * bw + 1} y={y + 0.5} width={bw - 2} height={Math.max(0.5, bh - 1)} rx={1.5} />;
              })}
              {Number(hourOf(r.hour)) % 6 === 0 && <text className="axis-label" x={padL + i * bw} y={H - 4}>{hourOf(r.hour)}:00</text>}
            </g>
          );
        })}
      </svg>
      <div className="viz-tip" aria-live="polite">
        {active
          ? `${hourOf(active.hour)}:00: ${series.map((s) => `${s.label.toLowerCase()} ${fmtNum(active[s.key])}`).join(" · ")} kWh`
          : "Tik op een uur voor de getallen."}
      </div>
    </figure>
  );
}

export function Energy() {
  const [buffer, setBuffer] = useState(40);
  const [d, setD] = useState<Json>(null);
  const [day, setDay] = useState<string | null>(null);
  const [detail, setDetail] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [price, setPrice] = useState({ buy: "0,25", sell: "0,05" });

  useEffect(() => {
    api(`/energie?buffer=${buffer}`).then((r) => {
      setD(r);
      setDay((cur) => cur ?? r.best_day);
    }).catch((e) => setErr(e.message));
  }, [buffer]);
  useEffect(() => {
    if (!day) return;
    let live = true;
    setErr(null);
    api(`/energie/dag?dag=${day}&buffer=${buffer}`).then((r) => live && setDetail(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [day, buffer]);

  if (!d) return err ? <><h2 className="page-title">Energie</h2><ErrorBox error={err} /></> : <p className="muted">Laden…</p>;
  const t = d.total;
  const a = d.assumptions;
  const days: string[] = d.days.map((x: Json) => x.date);
  const pos = day ? days.indexOf(day) : -1;
  const gap = d.days.find((x: Json) => !x.complete && x.n > 8);
  const hours: Json[] = (detail?.hours ?? []).map((h: Json) => ({ ...h, solar_rest: h.solar - (h.charge ?? 0) }));
  const maxSolar = Math.max(10, Math.ceil(Math.max(0, ...hours.map((h) => h.solar)) / 10) * 10);
  const maxCool = Math.max(5, Math.ceil(Math.max(0, ...hours.map((h) => h.cooling)) / 5) * 5);
  const num = (s: string) => { const v = Number(s.replace(",", ".")); return s.trim() && Number.isFinite(v) ? v : null; };
  const buy = num(price.buy), sell = num(price.sell);
  const euro = buy != null && sell != null ? t.import_saved * buy - t.export_less * sell : null;
  const share = t.cooling_from_solar_pct + t.cooling_from_buffer_pct;

  return (
    <div>
      <h2>Zon koelt de melk</h2>
      <p className="muted">Overdag schijnt de zon, maar de melk komt vroeg en laat. Een ijsbuffer bewaart zonnestroom als koude tot de melkbeurt.</p>

      <div className="seg" role="group" aria-label="Grootte van de ijsbuffer">
        {d.buffers.map((b: number) => (
          <button key={b} className={b === buffer ? "on" : ""} aria-pressed={b === buffer} onClick={() => setBuffer(b)}>{b} kWh</button>
        ))}
      </div>

      <div className="stats energy">
        <div className="stat"><b>{t.cooling_from_solar_pct}% → {share}%</b><span>van de koeling op zonnestroom</span></div>
        <div className="stat"><b>{fmtNum(t.import_saved, 0)}</b><span>kWh minder van het net</span></div>
        <div className="stat"><b>{fmtNum(t.export_less, 0)}</b><span>kWh minder teruggeleverd</span></div>
      </div>
      <p className="meta">Berekend over {t.days} volledige dagen, {fmtDate(days[0])} t/m {fmtDate(days[days.length - 1])}, met verzonnen meetwaarden. IJs maken kost meer stroom dan direct koelen; dat is meegerekend.</p>

      <Card title="Eén dag bekijken">
        <div className="daypick">
          <button className="secondary" aria-label="Vorige dag" disabled={pos <= 0} onClick={() => setDay(days[pos - 1])}>‹</button>
          <input type="date" aria-label="Dag" value={day ?? ""} min={days[0]} max={days[days.length - 1]} onChange={(e) => days.includes(e.target.value) && setDay(e.target.value)} />
          <button className="secondary" aria-label="Volgende dag" disabled={pos < 0 || pos >= days.length - 1} onClick={() => setDay(days[pos + 1])}>›</button>
        </div>
        <div className="chips">
          {d.best_day && <button className="link" onClick={() => setDay(d.best_day)}>Meeste voordeel</button>}
          {d.worst_day && <button className="link" onClick={() => setDay(d.worst_day)}>Minste voordeel</button>}
          {gap && <button className="link" onClick={() => setDay(gap.date)}>Dag met een gat</button>}
        </div>
        <ErrorBox error={err} />
        {detail && detail.date === day && (detail.complete ? (
          <>
            <p className="summary">
              {detail.totals.from_buffer < 1
                ? "Op deze dag levert de buffer vrijwel niets op: er bleef te weinig zon over. De melk is gewoon direct gekoeld."
                : <>De buffer nam <strong>{fmtNum(detail.totals.charge, 0)} kWh</strong> zon op en leverde <strong>{detail.totals.cooling_from_buffer_pct}%</strong> van de koeling. Van het net: {fmtNum(detail.totals.import_now, 0)} → <strong>{fmtNum(detail.totals.import_new, 0)} kWh</strong>.</>}
            </p>
            <HourBars title="Zon op het staldak" hours={hours} max={maxSolar} series={[
              { key: "charge", label: "IJs maken", cls: "c-ice" }, { key: "solar_rest", label: "Overige zon", cls: "c-sun" }]} />
            <HourBars title="Koeling van de melk" hours={hours} max={maxCool} series={[
              { key: "from_buffer", label: "Uit de ijsbuffer", cls: "c-ice" }, { key: "direct_new", label: "Direct gekoeld", cls: "c-direct" }]} />
            <details>
              <summary>Tabel per uur</summary>
              <table className="small counts">
                <thead><tr><th>Uur</th><th>Zon</th><th>IJs maken</th><th>Koeling</th><th>Uit buffer</th><th>Tank °C</th></tr></thead>
                <tbody>{hours.map((h) => (
                  <tr key={h.hour} style={{ fontWeight: 400 }}><td>{hourOf(h.hour)}:00</td><td>{fmtNum(h.solar)}</td><td>{fmtNum(h.charge)}</td><td>{fmtNum(h.cooling)}</td><td>{fmtNum(h.from_buffer)}</td><td>{fmtNum(h.temp)}</td></tr>
                ))}</tbody>
              </table>
            </details>
          </>
        ) : <p className="warnline">{detail.reason}</p>)}
      </Card>

      <Card title="Per maand">
        <table className="small counts plain">
          <thead><tr><th>Maand</th><th>Zon (kWh)</th><th>Koeling op zon</th><th>Minder van net (kWh)</th></tr></thead>
          <tbody>{d.months.map((m: Json) => (
            <tr key={m.month}><td>{MONTHS[m.month.slice(5)] ?? m.month}</td><td>{fmtNum(m.solar, 0)}</td><td>{m.cooling_from_solar_pct + m.cooling_from_buffer_pct}%</td><td>{fmtNum(m.import_saved, 0)}</td></tr>
          ))}</tbody>
        </table>
        <p className="meta">Hoe minder zon, hoe kleiner het voordeel. De winter (december t/m februari) zit niet in deze gegevens.</p>
      </Card>

      <Card title="Wat scheelt dat in geld?">
        <p className="summary">Vul uw eigen tarieven in. De bedragen hieronder zijn voorbeelden, geen echte prijzen.</p>
        <div className="price">
          <label>Stroom kopen (€/kWh)<input inputMode="decimal" value={price.buy} onChange={(e) => setPrice({ ...price, buy: e.target.value })} /></label>
          <label>Terugleveren (€/kWh)<input value={price.sell} onChange={(e) => setPrice({ ...price, sell: e.target.value })} /></label>
        </div>
        <p className="money">{euro == null ? "Vul twee getallen in" : <><b>{euro < 0 ? "−" : ""}€ {fmtNum(Math.abs(euro), 0)}</b> {euro < 0 ? "nadeel" : "voordeel"} over deze {t.days} dagen</>}</p>
        <p className="meta">Zonder aanschaf, onderhoud, netbeheer en belasting. Kost terugleveren u geld, vul dan een minteken in.</p>
      </Card>

      <Card tone="warn" title="De melk gaat altijd voor">
        <p className="summary">Dit scherm geeft alleen advies. Het schakelt de koeling niet en is niet verbonden met een tank of omvormer. Is de buffer leeg, dan koelt de bestaande koelmachine direct.</p>
        <p className="meta">Hoogste gemeten tanktemperatuur in deze (verzonnen) gegevens: {fmtNum(d.tank_temp_max)} °C, tijdens een melkbeurt. Het platform geeft hier geen oordeel over; de eis van uw zuivelafnemer is leidend.</p>
      </Card>

      <details>
        <summary>Aannames en herkomst</summary>
        <ul className="list">
          <li>Direct koelen: {fmtNum(a.direct_kwh_per_1000kg, 0)} kWh per 1.000 kg melk. Via ijs: {fmtNum(a.ice_kwh_per_1000kg, 0)} kWh.</li>
          <li>Buffer {a.buffer_kwh} kWh stroom aan de laadkant, laden met hooguit {fmtNum(a.charge_kw, 0)} kW en alleen met zon die over is. Verlies {fmtNum(a.loss_pct_per_hour)}% per uur.</li>
          <li>Onvolledige dagen tellen niet mee. Ontbrekende uren zijn onbekend, niet nul.</li>
          <li>Bron: {d.deliveries.map((x: Json) => x.filename).join(", ")} · berekening {a.calc_id}</li>
        </ul>
        <p className="meta"><Icon name="db" size={14} /> <a href="#/bronnen">Naar de gegevensbronnen</a></p>
      </details>
    </div>
  );
}
