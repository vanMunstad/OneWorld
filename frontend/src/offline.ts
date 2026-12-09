// Mobiele offline-demo: speelt opgenomen antwoorden van de echte API af (scripts/offline_snapshot.py).
// Alleen de route uit de demo is mogelijk; andere schrijfacties geven een duidelijke melding.
import { ApiError, type Json } from "./api";

type Blob = { status: number; body: Json };
type Snap = {
  files: { "05": string; "09": string };
  noord_signal: number;
  task: number;
  states: Record<string, Record<string, string>>;
  posts: Record<string, string>;
  blobs: Record<string, Blob>;
};
type St = { milk: boolean; t: number; sup: boolean; outcome?: string };

const KEY = "bb-offline-state";
const RECORDED_OUTCOME = "Voerhek om 14:00 al leeg; nieuwe partij snijmaïs wordt slecht opgenomen.";
const DEFAULTS: Record<string, string> = { groep: "NOORD", stalnummer: "381", datum: "2026-11-29" };
let snap: Promise<Snap> | null = null;
let st: St = readState();

function readState(): St {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) || "null");
    if (s && typeof s.t === "number") return s;
  } catch { /* geen opslag beschikbaar */ }
  return { milk: false, t: 0, sup: false };
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { /* geen opslag beschikbaar */ }
}
export function resetOffline() {
  st = { milk: false, t: 0, sup: false };
  save();
}
function load(): Promise<Snap> {
  if (!snap) snap = fetch("offline-data.json").then((r) => { if (!r.ok) throw new Error("demodata niet gevonden"); return r.json(); });
  return snap;
}
const stateKey = () => (st.milk ? `m${st.t}${st.sup ? 1 : 0}` : "s0");
const fail = (msg: string, status = 400): never => { throw new ApiError(status, msg); };

function serve(b: Blob | undefined): Json {
  if (!b) return fail("Dit onderdeel is niet opgenomen in de mobiele demo.", 404);
  let body = b.body;
  if (st.outcome && st.outcome !== RECORDED_OUTCOME) {
    const from = JSON.stringify(RECORDED_OUTCOME).slice(1, -1);
    const to = JSON.stringify(st.outcome).slice(1, -1);
    body = JSON.parse(JSON.stringify(body).split(from).join(to));
  }
  if (b.status >= 400) fail(typeof body?.detail === "string" ? body.detail : "Fout", b.status);
  return body;
}

export async function offlineApi(path: string, opts: { method?: string; body?: unknown; form?: FormData }): Promise<Json> {
  const s = await load();
  const method = opts.method || (opts.body !== undefined || opts.form ? "POST" : "GET");
  const rec = s.states[stateKey()];
  const blob = (k: string) => s.blobs[k];
  // POST-antwoorden zijn als kale inhoud opgenomen (altijd status 200).
  const posted = (k: string): Blob | undefined => (k in s.blobs ? { status: 200, body: s.blobs[k] as unknown as Json } : undefined);

  if (method === "GET") {
    if (path.includes("known_at=")) fail("De historische weergave werkt niet in de mobiele demo; wel in de volledige app.");
    if (path.endsWith("/export")) fail("Downloaden werkt niet in de mobiele demo; wel in de volledige app.");
    if (path.startsWith("/animals?q=")) {
      const q = decodeURIComponent(path.slice("/animals?q=".length)).trim().toLowerCase();
      const all = serve(blob(rec["GET /animals?q="])) as Json[];
      return q ? all.filter((a) => [a.stall, a.levensnummer, a.display_name].some((v) => String(v ?? "").toLowerCase().includes(q))) : all;
    }
    return serve(blob(rec["GET " + path]));
  }

  // Schrijfacties langs de demoroute
  if (path === "/imports") {
    const name = (opts.form?.get("file") as File | null)?.name ?? "";
    if (name === s.files["05"]) {
      if (st.milk) fail("Dit bestand is al eerder ingelezen. Er is niets gewijzigd.");
      st.milk = true; save();
      return serve(posted(s.posts["import 05"]));
    }
    if (name === s.files["09"]) {
      if (!st.milk) fail("Lees eerst de melkexport (05_melkingen.csv) in.");
      if (st.sup) fail("Dit bestand is al eerder ingelezen. Er is niets gewijzigd.");
      st.sup = true; save();
      return serve(posted(s.posts["import 09"]));
    }
    return fail("In de mobiele demo kunt u alleen de twee demobestanden inlezen.");
  }
  const sup = st.sup ? "1" : "0";
  if (path === `/signals/${s.noord_signal}/task-draft`) {
    if (st.t === 0) { st.t = 1; save(); }
    return serve(posted(s.posts[`draft ${sup}`]));
  }
  if (path.endsWith("/task-draft")) fail("In de mobiele demo kan alleen voor het groepssignaal van voergroep Noord een taak worden gemaakt.");
  if (path === `/tasks/${s.task}/confirm`) {
    if (st.t !== 1) fail("Deze taak is al bevestigd.");
    st.t = 2; save();
    return serve(posted(s.posts[`confirm ${sup}`]));
  }
  if (path === `/tasks/${s.task}/outcome`) {
    if (st.t !== 2) fail("Bevestig de taak eerst.");
    const text = String((opts.body as Json)?.text ?? "").trim();
    if (!text) fail("Vul in wat er is gevonden.");
    st.t = 3; st.outcome = text; save();
    return serve(posted(s.posts[`outcome ${sup}`]));
  }
  if (path.startsWith("/questions/")) {
    const params = ((opts.body as Json)?.params ?? {}) as Record<string, string>;
    if (Object.entries(params).some(([k, v]) => String(v).trim().toUpperCase() !== DEFAULTS[k])) {
      fail("In de mobiele demo zijn alleen de voorbeeldvragen opgenomen (groep NOORD, koe 381, 29-11-2026).");
    }
    return serve(blob(rec["POST " + path]));
  }
  return fail("Deze actie werkt niet in de mobiele demo (bijv. notities, intrekken, afwijzen). In de volledige app wel.");
}
