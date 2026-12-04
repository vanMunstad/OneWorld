import { type ReactNode, useState } from "react";
import { fmtDate, SOURCE_LABEL, type Json } from "./api";

export function Card({ title, children, tone }: { title?: ReactNode; children: ReactNode; tone?: "urgent" | "warn" | "muted" }) {
  return (
    <section className={`card ${tone ?? ""}`}>
      {title && <h3>{title}</h3>}
      {children}
    </section>
  );
}

export function Status({ value }: { value: string }) {
  return <span className={`status s-${value}`}>{value.replace("_", " ")}</span>;
}

export function ErrorBox({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="error" role="alert">{error}</div>;
}

export function Freshness({ sources }: { sources: Json[] }) {
  return (
    <div className="fresh">
      {sources
        .filter((s) => s.code !== "LOKAAL")
        .map((s) => (
          <span key={s.id} className={`chip st-${s.state.replace(/ /g, "-")}`} title={`${s.name}\nNieuwste gegevens: ${s.newest_data ?? "—"}${s.lag_hours != null ? `\nAchterstand: ${Math.round(s.lag_hours)} uur` : ""}`}>
            {SOURCE_LABEL[s.code] ?? s.code}: {s.state}
          </span>
        ))}
    </div>
  );
}

type Pt = { date: string; value: number; n: number; complete: boolean };

/** Eén reeks per grafiek (geen dubbele as). Onvolledige dagen gearceerd, ontbrekende dagen gemarkeerd. */
export function DailyBars({ title, unit, points, from, to, baseline, window }: {
  title: string; unit: string; points: Pt[]; from: string; to: string;
  baseline?: [string, string]; window?: [string, string];
}) {
  const [hover, setHover] = useState<number | null>(null);
  const days: string[] = [];
  for (let d = new Date(from + "T12:00:00Z"); d <= new Date(to + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + 1)) {
    days.push(d.toISOString().slice(0, 10));
  }
  const byDate = new Map(points.map((p) => [p.date, p]));
  const max = Math.max(1, ...points.map((p) => p.value)) * 1.1;
  const W = 340, H = 120, padL = 32, padB = 18, padT = 8;
  const bw = (W - padL) / days.length;
  const y = (v: number) => padT + (H - padT - padB) * (1 - v / max);
  const x = (i: number) => padL + i * bw;
  const idx = (d: string) => days.indexOf(d);
  const band = (r: [string, string] | undefined, label: string, cls: string) => {
    if (!r) return null;
    const a = idx(r[0]), b = idx(r[1]);
    if (a < 0 && b < 0) return null;
    const s = Math.max(0, a), e = b < 0 ? days.length - 1 : b;
    return (
      <g className={cls}>
        <rect x={x(s)} y={padT} width={(e - s + 1) * bw} height={H - padT - padB} />
        <text x={x(s) + 2} y={padT + 9}>{label}</text>
      </g>
    );
  };
  const hp = hover != null ? byDate.get(days[hover]) : undefined;
  return (
    <figure className="viz">
      <figcaption>
        {title} <span className="muted">({unit})</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title} per dag`} onMouseLeave={() => setHover(null)}>
        {band(baseline, "basis", "band")}
        {band(window, "venster", "band win")}
        {[0, 0.5, 1].map((f) => (
          <g key={f} className="axis">
            <line x1={padL} x2={W} y1={y(max * f / 1.1)} y2={y(max * f / 1.1)} />
            <text x={padL - 4} y={y(max * f / 1.1) + 3} textAnchor="end">{Math.round((max * f) / 1.1)}</text>
          </g>
        ))}
        {days.map((d, i) => {
          const p = byDate.get(d);
          const bx = x(i) + 1, w = Math.max(2, bw - 2);
          if (!p) {
            return (
              <g key={d} onMouseEnter={() => setHover(i)}>
                <rect x={x(i)} y={padT} width={bw} height={H - padT - padB} fill="transparent" />
                <text className="missing" x={bx + w / 2} y={H - padB - 3} textAnchor="middle">–</text>
              </g>
            );
          }
          const top = y(p.value), h = H - padB - top;
          return (
            <g key={d} onMouseEnter={() => setHover(i)}>
              <rect x={x(i)} y={padT} width={bw} height={H - padT - padB} fill="transparent" />
              <path className={p.complete ? "bar" : "bar incomplete"}
                d={`M${bx},${H - padB} v${-(h - 3)} q0,-3 3,-3 h${w - 6} q3,0 3,3 v${h - 3} z`} opacity={hover == null || hover === i ? 1 : 0.55} />
            </g>
          );
        })}
        <text className="axis-label" x={padL} y={H - 4}>{fmtDate(days[0])}</text>
        <text className="axis-label" x={W} y={H - 4} textAnchor="end">{fmtDate(days[days.length - 1])}</text>
      </svg>
      <div className="viz-tip" aria-live="polite">
        {hover != null
          ? `${fmtDate(days[hover])}: ${hp ? `${hp.value} ${unit} (${hp.n} meting${hp.n === 1 ? "" : "en"})${hp.complete ? "" : " — dag nog onvolledig"}` : "geen waarneming (onbekend)"}`
          : "Tik of beweeg over een dag voor details. Gearceerd = dag nog onvolledig; – = geen waarneming."}
      </div>
      <details>
        <summary>Tabel</summary>
        <table className="small">
          <thead><tr><th>Datum</th><th>Waarde</th><th>Metingen</th><th>Dag volledig</th></tr></thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.date}><td>{fmtDate(p.date)}</td><td>{p.value}</td><td>{p.n}</td><td>{p.complete ? "ja" : "nee"}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
