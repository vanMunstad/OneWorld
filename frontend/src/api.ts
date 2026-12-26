// Kleine API-client. Demo-inlog via header X-Gebruiker (token in localStorage).
import { offlineApi } from "./offline";

/** Mobiele offline-demo (build met VITE_OFFLINE=1): opgenomen antwoorden in plaats van de server. */
export const OFFLINE = import.meta.env.VITE_OFFLINE === "1";
export const TOKENS = [
  { token: "demo-eigenaar", label: "Eigenaar" },
  { token: "demo-medewerker", label: "Medewerker" },
  { token: "demo-verzorger", label: "Bedrijfsverzorger" },
  { token: "demo-adviseur", label: "Dierenarts (lezen)" },
];

export function getToken(): string {
  if (OFFLINE) return "demo-eigenaar";
  try { return localStorage.getItem("nb-token") || "demo-eigenaar"; } catch { return "demo-eigenaar"; }
}
export function setToken(t: string) {
  try { localStorage.setItem("nb-token", t); } catch { /* geen opslag */ }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Json = any;

export async function api(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<Json> {
  if (OFFLINE) return offlineApi(path, opts);
  const headers: Record<string, string> = { "X-Gebruiker": getToken() };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* geen json */
    }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("json") ? res.json() : res.text();
}

// Leesbare namen voor interne codes (alleen weergave).
export const SOURCE_LABEL: Record<string, string> = { MGMT: "Management", MELK: "Melk", SENS: "Sensoren", VOER: "Voer", ENERGIE: "Energie", LOKAAL: "App" };
export const RULE_LABEL: Record<string, string> = { groepsafwijking: "groepsafwijking", melk_en_herkauwen: "melk én herkauwen" };
export const METRIC_LABEL: Record<string, string> = { melk_massa_kg: "Melk", herkauwen_min_dag: "Herkauwen", melk_volume_l: "Melkvolume" };
export function fmtNum(v: unknown, digits = 1): string {
  if (v == null || v === "") return "—";
  return Number(v).toLocaleString("nl-NL", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
/** Verhouding venster/basis als procentuele verandering, bijv. 0.73 → "−27%". */
export function fmtChange(ratio: unknown): string {
  if (ratio == null) return "—";
  const pct = Math.round((Number(ratio) - 1) * 100);
  return pct === 0 ? "0%" : `${pct > 0 ? "+" : "−"}${Math.abs(pct)}%`;
}

const TZ = "Europe/Amsterdam";
export function fmtDate(s?: string | null): string {
  if (!s) return "—";
  const d = new Date(s.length === 10 ? s + "T12:00:00Z" : s);
  return d.toLocaleDateString("nl-NL", { timeZone: TZ, day: "2-digit", month: "2-digit", year: "numeric" });
}
export function fmtDateTime(s?: string | null): string {
  if (!s) return "—";
  return new Date(s).toLocaleString("nl-NL", { timeZone: TZ, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
