import { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, type Json } from "../api";
import { Card, ErrorBox, Status } from "../components";
import type { Ctx } from "../App";

const LABEL: Record<string, string> = {
  gezien: "Gezien", toegewezen: "Uitstellen / toewijzen", in_uitvoering: "Start uitvoering", afgerond: "Afronden", afgewezen: "Afwijzen", nieuw: "Nieuw",
};

export function Tasks() {
  const [rows, setRows] = useState<Json[]>([]);
  const [all, setAll] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api(`/tasks?alle=${all}`).then(setRows).catch((e) => setErr(e.message)); }, [all]);
  return (
    <div>
      <h2>Taken</h2>
      <label className="meta row" style={{ margin: "0 2px 12px" }}><input type="checkbox" style={{ width: 20, height: 20 }} checked={all} onChange={(e) => setAll(e.target.checked)} /> Toon ook afgeronde en afgewezen taken</label>
      <ErrorBox error={err} />
      {rows.length === 0 && <p className="empty">Geen open taken.</p>}
      {rows.length > 0 && <div className="listcard"><ul className="list">{rows.map((t) => (
        <li key={t.id}><a href={`#/taak/${t.id}`}>{t.title}</a>
          <div className="meta"><Status value={t.status} /> {t.owner_name ?? "nog niemand"} · terugkommoment {fmtDate(t.due_date)} · {t.n_animals} dier(en)</div></li>))}</ul></div>}
    </div>
  );
}

export function TaskDetail({ id, ctx }: { id: string; ctx: Ctx }) {
  const [t, setT] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [owner, setOwner] = useState<string>("");
  const [due, setDue] = useState<string>("");
  const [note, setNote] = useState("");
  const [outcome, setOutcome] = useState("");
  const users: Json[] = ctx.me?.users ?? [];
  const canWrite = ctx.me?.user.role !== "adviseur";
  const load = () => api(`/tasks/${id}`).then((x) => { setT(x); setDue(x.due_date ?? ""); setOwner(x.owner_user_id ? String(x.owner_user_id) : ""); }).catch((e) => setErr(e.message));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [id]);
  if (!t) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;
  const run = async (fn: () => Promise<Json>) => { setErr(null); try { setT(await fn()); setNote(""); } catch (e) { setErr((e as Error).message); } };
  const open = !["afgerond", "afgewezen"].includes(t.status);

  return (
    <div>
      <h2>{t.title}</h2>
      <p className="meta"><Status value={t.status} /> verantwoordelijke {t.owner_name ?? "—"} · terugkommoment {fmtDate(t.due_date)}
        {t.signal_id && <> · <a href={`#/signaal/${t.signal_id}`}>signaal en bewijs</a></>}</p>
      <ErrorBox error={err} />
      {t.status === "concept" && <div className="note">Dit is een <strong>voorstel</strong> van het systeem. Er gebeurt niets totdat u het bevestigt.</div>}
      <Card title="Wat te doen"><pre className="desc">{t.description}</pre>
        {t.protocol && <details><summary>Werkinstructie: {t.protocol.title} v{t.protocol.version} ({t.protocol.kind}, goedgekeurd door {t.protocol.approved_by ?? "—"}, geldig vanaf {fmtDate(t.protocol.valid_from)})</summary><pre className="desc">{t.protocol.body}</pre></details>}
      </Card>
      {t.animals.length > 0 && <Card title={`Dieren (${t.animals.length})`}><div className="chips">{t.animals.map((a: Json) => <a className="chip" key={a.id} href={`#/koe/${a.id}`}>{a.stall ?? a.display_name}</a>)}</div></Card>}

      {canWrite && t.status === "concept" && (
        <Card title="Taak bevestigen">
          <div className="form">
            <label>Verantwoordelijke <select value={owner} onChange={(e) => setOwner(e.target.value)}>
              <option value="">(nog niemand)</option>{users.filter((u) => u.role !== "adviseur").map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select></label>
            <label>Terugkommoment <input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
            <button onClick={() => run(() => api(`/tasks/${id}/confirm`, { body: { owner_user_id: owner ? Number(owner) : null, due_date: due || null } }))}>Bevestig taak</button>
            <button className="secondary" onClick={() => { const r = prompt("Reden van afwijzen?"); if (r) run(() => api(`/tasks/${id}/status`, { body: { to: "afgewezen", note: r } })); }}>Afwijzen</button>
          </div>
        </Card>
      )}

      {canWrite && open && t.status !== "concept" && (
        <>
          <Card title="Uitkomst vastleggen">
            <div className="form">
              <textarea rows={3} value={outcome} onChange={(e) => setOutcome(e.target.value)} placeholder="Wat heeft u waargenomen? Bijv. restvoer normaal, voerhek leeg om 14:00." />
              <button disabled={!outcome.trim()} onClick={() => run(async () => { const r = await api(`/tasks/${id}/outcome`, { body: { text: outcome, close: true } }); setOutcome(""); return r; })}>Uitkomst vastleggen en afronden</button>
            </div>
          </Card>
          <Card title="Status wijzigen">
            <div className="form">
              <input placeholder="Toelichting (verplicht bij uitstel of afwijzen)" value={note} onChange={(e) => setNote(e.target.value)} />
              <label>Eigenaar <select value={owner} onChange={(e) => setOwner(e.target.value)}>
                <option value="">(ongewijzigd)</option>{users.filter((u) => u.role !== "adviseur").map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select></label>
              <label>Terugkommoment <input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
              <div className="row">{t.allowed_transitions.filter((x: string) => x !== "afgerond").map((x: string) => (
                <button key={x} className="secondary" onClick={() => run(() => api(`/tasks/${id}/status`, { body: { to: x, note: note || null, owner_user_id: owner ? Number(owner) : null, due_date: due || null } }))}>{LABEL[x] ?? x}</button>))}</div>
            </div>
          </Card>
        </>
      )}

      {t.outcomes.length > 0 && <Card title="Uitkomsten">{t.outcomes.map((o: Json) => <p key={o.id} className="outcome">✔ {fmtDateTime(o.observed_at)} — {o.text} <span className="meta">({o.by_name})</span></p>)}</Card>}
      <Card title="Historie" tone="muted">
        <ul className="meta">{t.history.map((h: Json) => <li key={h.id}>{fmtDateTime(h.at)} {h.by_name}: {h.from_status ?? "—"} → {h.to_status}{h.note ? ` (${h.note})` : ""}</li>)}</ul>
      </Card>
    </div>
  );
}
