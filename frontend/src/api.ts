// Kleine API-client. Demo-inlog via header X-Gebruiker (token in localStorage).
export const TOKENS = [
  { token: "demo-eigenaar", label: "Eigenaar" },
  { token: "demo-medewerker", label: "Medewerker" },
  { token: "demo-verzorger", label: "Bedrijfsverzorger" },
  { token: "demo-adviseur", label: "Dierenarts (lezen)" },
];

export function getToken(): string {
  return localStorage.getItem("nb-token") || "demo-eigenaar";
}
export function setToken(t: string) {
  localStorage.setItem("nb-token", t);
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
