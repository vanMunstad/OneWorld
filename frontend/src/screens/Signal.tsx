import { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, type Json, fmtNum, fmtChange, RULE_LABEL } from "../api";
import { Card, ErrorBox, Status } from "../components";
import type { Ctx } from "../App";

export function SignalDetail({ id, ctx }: { id: string; ctx: Ctx }) {
  const [s, setS] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [insp, setInsp] = useState<Json>(null);
  const [reason, setReason] = useState("");
  const role = ctx.me?.user.role;
  const load = () => api(`/signals/${id}`).then(setS).catch((e) => setErr(e.message));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [id]);
  if (!s) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;
  const a = s.analysis;
  const ex = s.explanation_view;
  const run = async (fn: () => Promise<unknown>) => { setErr(null); try { await fn(); } catch (e) { setErr((e as Error).message); } };
  const draft = () => run(async () => { const t = await api(`/signals/${id}/task-draft`, { method: "POST" }); window.location.hash = `#/taak/${t.id}`; });

  return (
    <div>
      <h2>{s.status === "ingetrokken" ? <s>{s.title}</s> : s.title}</h2>
      <p className="meta"><Status value={s.status} /> {s.urgency} · analysedatum {fmtDate(s.reference_date)} · regel {RULE_LABEL[s.rule_id] ?? s.rule_id} (v{s.rule_version}) · kennisgraaf versie {s.graph_snapshot_version}</p>
      <ErrorBox error={err} />
      {s.status === "ingetrokken" && <div className="warnline">Ingetrokken {fmtDateTime(s.retracted_at)}: {s.retract_reason}</div>}

      <Card title="Waarom zie ik dit?">
        <p>{ex.text}</p>
        <p className="meta">Tekstbron: {ex.source}{ex.blocked_reason ? ` (${ex.blocked_reason})` : ""}</p>
        {a.counts && (
          <table className="small counts">
            <thead><tr><th></th><th>Afwijkend</th><th>Vergelijkbaar</th><th>Aandeel</th></tr></thead>
            <tbody>
              <tr><td>Voergroep {a.group?.toLowerCase()}</td><td>{a.counts.deviating}</td><td>{a.counts.comparable}</td><td>{a.percentages.in_group}</td></tr>
              <tr><td>Buiten de groep</td><td>{a.counts.outside_deviating}</td><td>{a.counts.outside_comparable}</td><td>{a.percentages.outside}</td></tr>
              <tr><td>Niet vergelijkbaar (bedrijf)</td><td colSpan={3}>{a.excluded_total} dieren — tellen niet mee</td></tr>
            </tbody>
          </table>
        )}
        {a.milk_ratio != null && <p className="meta">Melk {fmtChange(a.milk_ratio)} · herkauwen {fmtChange(a.rumination_ratio)} ten opzichte van de eigen basisperiode</p>}
        <p className="meta">Selectie: basisperiode dag −14 t/m −8, venster dag −1 t/m 0; drempel {a.threshold ?? "zie regel"} (demonstratie-instelling). Percentages berekend door programmatuur.</p>
      </Card>

      <Card title="Wat te controleren">
        <ul>{(a.explanation?.checks ?? []).map((c: string) => <li key={c}>{c}</li>)}</ul>
        <p className="meta">{a.explanation?.missing}</p>
        <ul className="meta">{(a.caveats ?? []).map((c: string) => <li key={c}>{c}</li>)}</ul>
        {s.status === "actief" && role !== "adviseur" && (
          s.tasks.some((t: Json) => !["afgerond", "afgewezen"].includes(t.status))
            ? <a className="btn" href={`#/taak/${s.tasks.find((t: Json) => !["afgerond", "afgewezen"].includes(t.status)).id}`}>Naar lopende taak</a>
            : <button onClick={draft}>Maak taakvoorstel</button>
        )}
        {s.tasks.length > 0 && <ul className="list">{s.tasks.map((t: Json) => <li key={t.id}><a href={`#/taak/${t.id}`}>{t.title}</a> <Status value={t.status} /></li>)}</ul>}
      </Card>

      {a.context && (
        <Card title="Context uit de kennisgraaf">
          <p><strong>Aangeboden rantsoen nu:</strong> {a.context.current_rations.map((r: Json) => `${r.ration} (${r.description ?? ""})`).join("; ") || "onbekend"}</p>
          <p><strong>Wijzigingen in de aanloop (14 dagen):</strong></p>
          <ul>{a.context.preceding_changes.length === 0 ? <li>geen geregistreerd</li> : a.context.preceding_changes.map((c: Json) => (
            <li key={c.ration_offer_id}>{c.ration} vanaf {fmtDateTime(c.valid_from)} — geregistreerd {fmtDateTime(c.recorded_at)}
              {c.known_before_signal ? " (toen al bekend)" : " (pas later bekend!)"}</li>))}</ul>
          <p><strong>Groepswisselingen in de aanloop:</strong> {a.context.moves_into_group.length || "geen"}</p>
          <p><strong>Herkomst afwijkende vensters:</strong> melkplaats {a.context.shared_devices.map((x: Json) => `${x.device} (${x.deviating_windows} afwijkend, ${x.non_deviating_windows ?? "?"} niet-afwijkend)`).join(", ") || "—"};
            leveringen {a.context.shared_deliveries.map((x: Json) => `#${x.delivery_id} ${x.filename} (${x.deviating_windows})`).join(", ") || "—"}</p>
        </Card>
      )}

      <Card title="Gegevenscontrole">
        <p className="meta">Controleert of ontbrekende melkingen in een levering de afwijking kunnen verklaren.</p>
        <button className="secondary" onClick={() => run(async () => setInsp(await api(`/signals/${id}/inspect`)))}>Controleer gegevens</button>
        {insp && (
          <div className={insp.data_problem_suspected ? "warnline" : "note"}>
            <p>{insp.verdict}</p>
            {insp.findings.length > 0 && <ul className="meta">{insp.findings.map((f: Json) => (
              <li key={f.datum}>{fmtDate(f.datum)}: {f.dieren_met_minder_melkingen}/{f.van_afwijkende_dieren} dieren minder melkingen; {Object.keys(f.melkplaatsen).join(", ")}; levering(en) {Object.keys(f.leveringen).join(", ")}</li>))}</ul>}
          </div>
        )}
        {role === "eigenaar" && s.status === "actief" && (
          <div className="form">
            <input placeholder="Reden van intrekken" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="danger" disabled={reason.trim().length < 3}
              onClick={() => run(async () => { await api(`/signals/${id}/retract`, { body: { reason, data_problem: true } }); setReason(""); await load(); })}>
              Trek in als gegevensprobleem</button>
          </div>
        )}
      </Card>

      {s.animals.length > 0 && (
        <Card title={`Betrokken dieren (${s.animals.length})`}>
          <div className="chips">{s.animals.map((x: Json) => <a key={x.id} className="chip" href={`#/koe/${x.id}`}>{x.stall ?? x.display_name}</a>)}</div>
        </Card>
      )}
      {s.excluded_view.length > 0 && (
        <Card title={`Niet meegenomen in deze groep (${s.excluded_view.length})`} tone="muted">
          <ul className="meta">{s.excluded_view.map((e: Json) => <li key={e.animal_id}><a href={`#/koe/${e.animal_id}`}>{e.stall ?? e.display_name}</a>: {e.status} — {e.reason}</li>)}</ul>
        </Card>
      )}

      <Card title={`Bewijs (${s.evidence.length})`}>
        <details>
          <summary>Afwijkende vensters ({s.evidence_windows.length})</summary>
          <table className="small"><thead><tr><th>Dier</th><th>Basis (kg/dag)</th><th>Laatste 2 dagen</th><th>Verschil</th></tr></thead>
            <tbody>{s.evidence_windows.map((w: Json) => (
              <tr key={w.id}><td><a href={`#/koe/${w.animal_id}`}>{s.animals.find((x: Json) => x.id === w.animal_id)?.stall ?? w.animal_id}</a></td><td>{fmtNum(w.baseline_mean)}</td><td>{fmtNum(w.window_mean)}</td><td>{fmtChange(w.ratio)}</td></tr>))}</tbody></table>
        </details>
        <details>
          <summary>Alle bewijsobjecten</summary>
          <ul className="meta">{s.evidence.map((e: Json) => <li key={e.id}>#{e.id} [{e.kind}] {e.description}{e.ref_table ? ` → ${e.ref_table}/${e.ref_id}` : ""}</li>)}</ul>
        </details>
        {s.graph && (
          <details>
            <summary>Rechtstreeks uit de huidige kennisgraaf (versie {s.graph.snapshot}{s.graph.snapshot !== s.graph_snapshot_version ? `; signaal berekend op versie ${s.graph_snapshot_version}` : ""})</summary>
            <p className="meta">{s.graph.evidence.length} bewijsrelaties (nb:hasEvidence); {s.graph.tasks.length} taak/uitkomst-relaties.</p>
            <ul className="meta">{s.graph.tasks.map((t: Json, i: number) => <li key={i}>{t.taskLabel}: {t.status}{t.ownerLabel ? ` · ${t.ownerLabel}` : ""}{t.text ? ` · uitkomst: ${t.text}` : ""}</li>)}</ul>
          </details>
        )}
        <details>
          <summary>Historie ({s.revisions.length} revisies)</summary>
          <ul className="meta">{s.revisions.map((r: Json) => <li key={r.revision}>r{r.revision} {fmtDateTime(r.created_at)} — {r.status}: {r.note}</li>)}</ul>
        </details>
      </Card>
    </div>
  );
}
