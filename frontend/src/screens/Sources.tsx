import { useEffect, useState } from "react";
import { api, fmtDateTime, OFFLINE, type Json } from "../api";
import { Card, ErrorBox } from "../components";
import type { Ctx } from "../App";

export function Sources({ ctx }: { ctx: Ctx }) {
  const [d, setD] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [profile, setProfile] = useState("");
  const [result, setResult] = useState<Json>(null);
  const [busy, setBusy] = useState(false);
  const isOwner = ctx.me?.user.role === "eigenaar";
  const load = () => api("/sources").then(setD).catch((e) => setErr(e.message));
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, []);
  if (!d) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;

  const upload = async (f: File | null = file) => {
    if (!f) return;
    setBusy(true); setErr(null); setResult(null);
    const fd = new FormData();
    fd.append("file", f);
    if (profile) fd.append("profile_id", profile);
    try { setResult(await api("/imports", { form: fd })); load(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div>
      <h2>Gegevensbronnen</h2>
      <div className="note">Alle bronnen hieronder zijn <strong>gesimuleerd</strong> met synthetische bestanden. Er is nog geen enkele echte leverancierskoppeling.</div>
      {isOwner && (
        <Card title="Bestand importeren (CSV of Excel)">
          <div className="form">
            {OFFLINE ? (
              <>
                <p className="meta" style={{ margin: 0 }}>In de mobiele demo kiest u een van de twee demobestanden:</p>
                {["05_melkingen.csv", "09_melkingen_aanvulling.csv"].map((n) => (
                  <button key={n} className="secondary" disabled={busy} onClick={() => upload(new File([""], n, { type: "text/csv" }))}>
                    {busy ? "Bezig…" : `Lees ${n} in`}
                  </button>
                ))}
              </>
            ) : (
              <input type="file" accept=".csv,.txt,.xlsx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            )}
            {!OFFLINE && <label>Mappingprofiel <select value={profile} onChange={(e) => setProfile(e.target.value)}>
              <option value="">automatisch herkennen op kolommen</option>
              {d.profiles.map((p: Json) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>}
            {!OFFLINE && <button disabled={!file || busy} onClick={() => upload()}>{busy ? "Bezig…" : "Importeren"}</button>}
          </div>
          <ErrorBox error={err} />
          {result && (
            <div className="note">
              <strong>Importverslag</strong>
              <ul>{result.report.samenvatting.map((l: string) => <li key={l}>{l}</li>)}</ul>
              <a href={`#/import/${result.import_run_id}`}>Volledig verslag en quarantaine →</a>
              <p className="meta">Berekeningen en kennisgraaf worden op de achtergrond bijgewerkt.</p>
            </div>
          )}
        </Card>
      )}
      <Card title="Verwerking">
        <p style={{ margin: "0 0 4px" }}>{d.graph.pending_jobs > 0 ? `⏳ ${d.graph.text}` : "✔ Alles is verwerkt; conclusies zijn bijgewerkt."}</p>
        {d.graph.pending_jobs > 0 && <p className="warnline">{d.graph.pending_jobs} opdracht(en) wachten: afhankelijke conclusies worden uitgesteld.</p>}
        {d.graph.snapshot && (
          <details>
            <summary>Technische details kennisgraaf</summary>
            <p className="meta">Snapshot v{d.graph.snapshot.version} · {d.graph.snapshot.triple_count} triples · checkpoint opdracht {d.graph.snapshot.checkpoint_job_id} · SHACL {d.graph.snapshot.shacl_conforms ? "geldig" : "FOUTEN"} · gemaakt {fmtDateTime(d.graph.snapshot.created_at)}</p>
          </details>
        )}
      </Card>
      <h3 className="section">Bronnen <span className="count">{d.sources.length}</span></h3>
      {d.sources.map((s: Json) => (
        <Card key={s.id} title={s.name}>
          <div className="chips"><span className={`chip st-${s.state.replace(/ /g, "-")}`}>{s.state}</span><span className="status">{d.support_levels[s.support_status]}</span></div>
          <p className="meta" style={{ margin: 0 }}>Laatste import {fmtDateTime(s.last_success)} · nieuwste gegevens {fmtDateTime(s.newest_data)}
            {s.lag_hours != null && ` · achterstand ${s.lag_hours} u (verwacht ≤ ${s.expected_freshness_hours ?? "?"} u)`}
            {s.open_quarantine > 0 && ` · ${s.open_quarantine} regel(s) in quarantaine`}</p>
        </Card>
      ))}
      <h3 className="section">Gegevensproblemen <span className="count">{d.issues.length}</span></h3>
      {d.issues.length === 0 ? <p className="empty">Geen open gegevensproblemen.</p> : (
        <ul className="list">{d.issues.map((i: Json) => <li key={i.id} className="warnline">⚠ {i.title}<div className="meta">{i.status} · {fmtDateTime(i.created_at)}</div></li>)}</ul>
      )}
      <h3 className="section">Ingelezen bestanden <span className="count">{d.imports.length}</span></h3>
      <div className="listcard">
        <ul className="list">{d.imports.map((r: Json) => (
          <li key={r.id}><a href={`#/import/${r.id}`}>{r.filename}</a><div className="meta">{r.source_name} · {fmtDateTime(r.started_at)}</div>
            <div className="meta">{(r.samenvatting ?? [])[1]}</div></li>))}</ul>
      </div>
      <h3 className="section">Koppelingen met leveranciers</h3>
      <p className="meta" style={{ margin: "0 2px 8px" }}>Nog geen enkele koppeling werkt met echte gegevens. Per leverancier staat wat nog uitgezocht moet worden.</p>
      <div className="listcard">
        <ul className="list">{d.adapters.map((a: Json) => (
          <li key={a.adapter_id}>
            <details style={{ border: 0, padding: 0, margin: 0 }}>
              <summary>{a.name} <span className="status">{a.support_status}</span></summary>
              <p className="meta">{a.access_routes.join("; ")}</p>
              <p className="meta">{a.notes}</p>
            </details>
          </li>))}</ul>
      </div>
    </div>
  );
}

export function ImportDetail({ id }: { id: string }) {
  const [r, setR] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api(`/imports/${id}`).then(setR).catch((e) => setErr(e.message)); }, [id]);
  if (!r) return <><ErrorBox error={err} /><p className="muted">Laden…</p></>;
  const rep = r.report;
  return (
    <div>
      <h2>Importverslag: {r.filename}</h2>
      <p className="meta">{r.status} · profiel {r.profile_id} · {fmtDateTime(r.started_at)} · sha256 {rep.sha256?.slice(0, 12)}…</p>
      <Card title="Samenvatting"><ul>{rep.samenvatting.map((l: string) => <li key={l}>{l}</li>)}</ul></Card>
      {rep.correcties?.length > 0 && <Card title="Correcties (oude waarden bewaard)"><ul className="meta">{rep.correcties.map((c: string) => <li key={c}>{c}</li>)}</ul></Card>}
      <Card title={`Quarantaine (${r.quarantine.length})`}>
        {r.quarantine.length === 0 ? <p className="muted">Geen regels in quarantaine.</p> : (
          <div style={{ overflowX: "auto" }}><table className="small"><thead><tr><th>Regel</th><th>Reden</th><th>Inhoud</th></tr></thead>
            <tbody>{r.quarantine.map((q: Json) => <tr key={q.row_number}><td>{q.row_number}</td><td>{q.reason}</td><td className="mono">{Object.values(q.raw).join(" ; ")}</td></tr>)}</tbody></table></div>
        )}
        <p className="meta">Regels in quarantaine zijn niet aan een dier gekoppeld. Er wordt geen dier geraden.</p>
      </Card>
    </div>
  );
}
