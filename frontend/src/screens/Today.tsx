import { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, RULE_LABEL, type Json } from "../api";
import { Card, ErrorBox, Freshness, Icon, Status } from "../components";
import type { Ctx } from "../App";

function SignalCard({ s }: { s: Json }) {
  const urgent = s.urgency === "urgent";
  return (
    <Card tone={urgent ? "urgent" : undefined}>
      <div className="sig">
        <span className="sig-ic"><Icon name={s.kind === "groep" ? "group" : "bell"} /></span>
        <div>
          {urgent && <span className="badge urgent">urgent</span>}
          <h4>{s.title}</h4>
          <p className="summary">{s.summary}</p>
          <p className="meta">
            {fmtDate(s.reference_date)} · {RULE_LABEL[s.rule_id] ?? s.rule_id}
            {s.open_task_id ? " · taak loopt" : ""}
          </p>
        </div>
      </div>
      <a className="btn go" href={`#/signaal/${s.id}`}>Waarom zie ik dit? <Icon name="chevron" size={18} /></a>
    </Card>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="empty"><Icon name="ok" /> {text}</p>;
}

function greeting(iso: string): string {
  const h = Number(new Date(iso).toLocaleString("nl-NL", { timeZone: "Europe/Amsterdam", hour: "2-digit", hour12: false }));
  return h < 12 ? "Goedemorgen" : h < 18 ? "Goedemiddag" : "Goedenavond";
}

export function Today({ ctx }: { ctx: Ctx }) {
  const [d, setD] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const load = () => api("/today").then(setD).catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [ctx.me]);
  if (!d) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;
  const tasks = [...d.tasks_due, ...d.tasks_later];
  const sources = d.sources.filter((s: Json) => s.code !== "LOKAAL");
  const fresh = sources.filter((s: Json) => s.state === "actueel").length;
  const weekday = new Date(d.business_date + "T12:00:00Z").toLocaleDateString("nl-NL", { weekday: "long", day: "numeric", month: "long" });

  return (
    <div>
      <section className="hero">
        <h2>{greeting(d.now)}</h2>
        <p>{weekday.charAt(0).toUpperCase() + weekday.slice(1)} · zo staat het bedrijf ervoor</p>
        <div className="kpis">
          <a className={`kpi ${d.urgent.length ? "alert" : ""}`} href="#urgent"><b>{d.urgent.length}</b><span>urgent</span></a>
          <a className="kpi" href="#overig"><b>{d.selection.length + d.hidden_non_urgent}</b><span>aandachts&shy;punten</span></a>
          <a className="kpi" href="#taken"><b>{tasks.length}</b><span>open taken</span></a>
          <a className={`kpi ${fresh === sources.length ? "good" : ""}`} href="#problemen"><b>{fresh}/{sources.length}</b><span>bronnen actueel</span></a>
        </div>
        <Freshness sources={d.sources} />
      </section>
      {d.graph.pending_jobs > 0 && <div className="note">⏳ {d.graph.text} ({d.graph.pending_jobs} opdracht(en) in verwerking)</div>}

      <h3 className="section" id="urgent">Urgent <span className="count">{d.urgent.length}</span></h3>
      {d.urgent.length === 0 && <Empty text="Niets urgents volgens de ingestelde regels." />}
      {d.urgent.map((s: Json) => <SignalCard key={s.id} s={s} />)}

      <h3 className="section" id="overig">Aandachtspunten <span className="count">{d.selection.length}</span></h3>
      {d.selection.length === 0 && <Empty text="Geen andere aandachtspunten." />}
      {d.selection.map((s: Json) => <SignalCard key={s.id} s={s} />)}
      {d.hidden_non_urgent > 0 && <p className="muted">{d.hidden_non_urgent} niet-urgente punten niet uitgelicht (wel te vinden onder signalen).</p>}

      {d.handled?.length > 0 && (
        <>
          <h3 className="section">Al opgevolgd</h3>
          <div className="listcard">
            <ul className="list">
              {d.handled.map((s: Json) => (
                <li key={s.id} className="handled">
                  <Icon name="ok" size={20} />
                  <div>
                    <a href={`#/signaal/${s.id}`}>{s.title}</a>
                    <div className="meta">Taak afgerond {fmtDateTime(s.handled_at)}{s.handled_text ? ` — “${s.handled_text}”` : ""}</div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </>
      )}

      <h3 className="section" id="taken">Taken en terugkommomenten <span className="count">{tasks.length}</span></h3>
      {tasks.length === 0 ? <Empty text="Geen open taken." /> : (
        <div className="listcard">
          <ul className="list">
            {tasks.map((t: Json) => (
              <li key={t.id}>
                <a href={`#/taak/${t.id}`}>{t.title}</a>
                <div className="meta"><Status value={t.status} /> {t.owner_name ?? "nog niemand"} · terugkommoment {fmtDate(t.due_date)}
                  {t.postpone_reason && ` · uitgesteld: ${t.postpone_reason}`}</div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <h3 className="section" id="problemen">Gegevensproblemen <span className="count">{d.data_problems.length}</span></h3>
      {d.data_problems.length === 0 && <Empty text="Geen bekende gegevensproblemen." />}
      <ul className="list">
        {d.data_problems.map((p: Json, i: number) => (
          <li key={i} className="warnline">⚠ {p.title}{p.created_at && <span className="meta"> · {fmtDateTime(p.created_at)}</span>}</li>
        ))}
      </ul>
      {d.retracted_recent.length > 0 && (
        <>
          <h3 className="section">Recent ingetrokken conclusies</h3>
          <div className="listcard">
            <ul className="list">
              {d.retracted_recent.map((s: Json) => (
                <li key={s.id}><a href={`#/signaal/${s.id}`}><s>{s.title}</s></a><div className="meta">{s.retract_reason}</div></li>
              ))}
            </ul>
          </div>
        </>
      )}
      <p><a className="btn secondary" href="#/vragen">Vaste vragen stellen <Icon name="chevron" size={18} /></a></p>
    </div>
  );
}
