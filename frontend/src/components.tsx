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

// Eenvoudige lijniconen (eigen tekeningen, 24×24, stroke = currentColor).
const ICONS: Record<string, ReactNode> = {
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  cow: <><path d="M6 8c-2 0-3.5-1.2-4-3 1.8-.4 3.4 0 4.5 1M18 8c2 0 3.5-1.2 4-3-1.8-.4-3.4 0-4.5 1" /><path d="M7 7.5C7 6 9 5 12 5s5 1 5 2.5V14a5 5 0 0 1-10 0z" /><ellipse cx="12" cy="16.5" rx="3.2" ry="2.2" /><path d="M10.8 16.5h.01M13.2 16.5h.01" /><path d="M9.5 10h.01M14.5 10h.01" /></>,
  check: <><rect x="3.5" y="3.5" width="17" height="17" rx="4" /><path d="m8 12 3 3 5-6" /></>,
  db: <><ellipse cx="12" cy="6" rx="7.5" ry="3" /><path d="M4.5 6v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6" /><path d="M4.5 12v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-6" /></>,
  bell: <><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z" /><path d="M10 20.5a2 2 0 0 0 4 0" /></>,
  group: <><circle cx="9" cy="8.5" r="3" /><circle cx="17" cy="9.5" r="2.4" /><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5M15 14.2c2.6-.2 4.8 1.3 5.5 4.3" /></>,
  chevron: <path d="m9 5 7 7-7 7" />,
  back: <path d="m15 5-7 7 7 7" />,
  ok: <><circle cx="12" cy="12" r="9" /><path d="m8 12.5 2.7 2.7L16 9.5" /></>,
  bolt: <path d="M13 2 5 13.5h6L10 22l9-12h-6.5z" />,
  leaf: <><path d="M5 19c0-8 5-13 14-14-1 9-6 14-14 14z" /><path d="M5 19 13 11" /></>,
};
export function Icon({ name, size = 22 }: { name: keyof typeof ICONS | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[name]}
    </svg>
  );
}
