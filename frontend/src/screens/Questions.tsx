import { useEffect, useState } from "react";
import { api, type Json } from "../api";
import { Card, ErrorBox } from "../components";

const DEFAULTS: Record<string, string> = { groep: "NOORD", stalnummer: "381", datum: "2026-11-29" };

export function Questions() {
  const [qs, setQs] = useState<Json[]>([]);
  const [vals, setVals] = useState<Record<string, Record<string, string>>>({});
  const [ans, setAns] = useState<Record<string, Json>>({});
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api("/questions").then(setQs).catch((e) => setErr(e.message)); }, []);
  const ask = async (q: Json) => {
    const params = Object.fromEntries(q.params.map((p: string) => [p, vals[q.id]?.[p] ?? DEFAULTS[p]]));
    try { const a = await api(`/questions/${q.id}`, { body: { params } }); setAns({ ...ans, [q.id]: a }); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div>
      <h2>Vaste vragen</h2>
      <p className="meta">Antwoorden komen uit vaste, geteste zoekvragen op de database en kennisgraaf. Geen taalmodel. Bij ontbrekende gegevens zegt het systeem dat.</p>
      <ErrorBox error={err} />
      {qs.map((q) => (
        <Card key={q.id} title={q.text}>
          <div className="row">{q.params.map((p: string) => (
            <label key={p} className="meta">{p} <input value={vals[q.id]?.[p] ?? DEFAULTS[p]} onChange={(e) => setVals({ ...vals, [q.id]: { ...vals[q.id], [p]: e.target.value } })} /></label>))}
            <button onClick={() => ask(q)}>Vraag</button></div>
          {ans[q.id] && (
            <div className={ans[q.id].answered ? "note" : "warnline"}>
              <pre className="desc">{ans[q.id].answer}</pre>
              {ans[q.id].reason && <p>{ans[q.id].reason}</p>}
              {ans[q.id].needed?.length > 0 && <p className="meta">Nodig: {ans[q.id].needed.join("; ")}</p>}
              {ans[q.id].missing && <p className="meta">Ontbreekt: {ans[q.id].missing.join(" ")}</p>}
              <p className="meta">Bronnen: {ans[q.id].sources.length} · graaf-snapshot v{ans[q.id].graph_snapshot ?? "—"}</p>
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}
