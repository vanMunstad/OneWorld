import { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, RULE_LABEL, type Json } from "../api";
import { Card, ErrorBox, Freshness, Status } from "../components";
import type { Ctx } from "../App";

function SignalCard({ s }: { s: Json }) {
  return (
    <Card tone={s.urgency === "urgent" ? "urgent" : undefined}
      title={<>{s.urgency === "urgent" && <span className="badge urgent">urgent</span>} {s.title}</>}>
      <p className="summary">{s.summary}</p>
      <p className="meta">Analysedatum {fmtDate(s.reference_date)} · regel {RULE_LABEL[s.rule_id] ?? s.rule_id}{s.open_task_id ? " · taak loopt" : ""}</p>
      <a className="btn" href={`#/signaal/${s.id}`}>Waarom zie ik dit?</a>
    </Card>
  );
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
  return (
    <div>
      <h2>Vandaag · {fmtDate(d.business_date)}</h2>
      <Freshness sources={d.sources} />
      {d.graph.pending_jobs > 0 && <div className="note">⏳ {d.graph.text} ({d.graph.pending_jobs} opdracht(en) in verwerking)</div>}

      <h3 className="section">Urgent ({d.urgent.length})</h3>
      {d.urgent.length === 0 && <p className="muted">Geen urgente aandachtspunten volgens de ingestelde regels.</p>}
      {d.urgent.map((s: Json) => <SignalCard key={s.id} s={s} />)}

      <h3 className="section">Overige aandachtspunten</h3>
      {d.selection.length === 0 && <p className="muted">Geen.</p>}
      {d.selection.map((s: Json) => <SignalCard key={s.id} s={s} />)}
      {d.hidden_non_urgent > 0 && <p className="muted">{d.hidden_non_urgent} niet-urgente punten niet uitgelicht (wel te vinden onder signalen).</p>}

      {d.handled?.length > 0 && (
        <>
          <h3 className="section">Al opgevolgd</h3>
          <ul className="list">
            {d.handled.map((s: Json) => (
              <li key={s.id}><a href={`#/signaal/${s.id}`}>✔ {s.title}</a>
                <div className="meta">Taak afgerond {fmtDateTime(s.handled_at)}{s.handled_text ? ` — “${s.handled_text}”` : ""}</div></li>
            ))}
          </ul>
        </>
      )}

      <h3 className="section">Taken en terugkommomenten</h3>
      {d.tasks_due.length + d.tasks_later.length === 0 && <p className="muted">Geen open taken.</p>}
      <ul className="list">
        {[...d.tasks_due, ...d.tasks_later].map((t: Json) => (
          <li key={t.id}>
            <a href={`#/taak/${t.id}`}>{t.title}</a>
            <div className="meta"><Status value={t.status} /> {t.owner_name ?? "geen eigenaar"} · terugkommoment {fmtDate(t.due_date)}
              {t.postpone_reason && ` · uitgesteld: ${t.postpone_reason}`}</div>
          </li>
        ))}
      </ul>

      <h3 className="section">Gegevensproblemen</h3>
      {d.data_problems.length === 0 && <p className="muted">Geen bekende gegevensproblemen.</p>}
      <ul className="list">
        {d.data_problems.map((p: Json, i: number) => (
          <li key={i} className="warnline">⚠ {p.title}{p.created_at && <span className="meta"> · {fmtDateTime(p.created_at)}</span>}</li>
        ))}
      </ul>
      {d.retracted_recent.length > 0 && (
        <>
          <h3 className="section">Recent ingetrokken conclusies</h3>
          <ul className="list">
            {d.retracted_recent.map((s: Json) => (
              <li key={s.id}><a href={`#/signaal/${s.id}`}><s>{s.title}</s></a><div className="meta">{s.retract_reason}</div></li>
            ))}
          </ul>
        </>
      )}
      <p><a href="#/vragen">Vaste vragen stellen →</a></p>
    </div>
  );
}
