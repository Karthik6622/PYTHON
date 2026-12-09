import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export const config = {
  apiUrl: (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, ""),
  supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL || "",
  supabaseKey: process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || "",
  razorpayKey: process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID || "",
};

export const isConfigured = Boolean(config.supabaseUrl && config.supabaseKey);

/** The API is served from the same origin (Cloudflare Pages Functions), so no API URL is needed. */
export function saveFile(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

let client: SupabaseClient | null = null;
export function supabase(): SupabaseClient | null {
  if (!isConfigured) return null;
  if (!client) client = createClient(config.supabaseUrl, config.supabaseKey);
  return client;
}

/** Tells open pages that saved data changed (a resume was uploaded, a report was created…), so their lists refresh without losing what the user is doing. */
export function dataChanged(path: string) { try { window.dispatchEvent(new CustomEvent("rk:data", { detail: path })); } catch {} }

export class ApiFailure extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const sb = supabase();
  if (!sb) throw new ApiFailure(0, "not_configured", "The service is temporarily unavailable. Please try again shortly.");
  const { data } = await sb.auth.getSession();
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  let body = init.body;
  if (init.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try { res = await fetch(`${config.apiUrl}/api${path}`, { ...init, headers, body }); }
  catch { throw new ApiFailure(0, "network", "We could not reach the server. Please check your internet connection and try again."); }
  if (!res.ok) {
    let code = "error";
    let message = "Something went wrong. Please try again.";
    try {
      const j = await res.json();
      code = j?.error?.code || code;
      message = j?.error?.message || message;
    } catch {}
    throw new ApiFailure(res.status, code, message);
  }
  const method = String(init.method || "GET").toUpperCase();
  if (method !== "GET" && !/\/live\/|^\/ai\/|^\/me\b|^\/improve\/plan|^\/interview\/(profile|chat)|^\/radar\//.test(path)) setTimeout(() => dataChanged(path), 0); // only real saves, not previews
  if (res.status === 204) return undefined as T;
  return res.json();
}

export type ProgressEvent = { pct: number; label: string };

/** Runs an AI job and reports REAL server-side progress. Resolves with the finished job; throws ApiFailure on errors (402 etc. keep their status).
 *  If the live connection drops (mobile networks, proxies), the job keeps running on the server and its result is fetched by id instead. */
export async function streamJob(path: string, json: unknown, onProgress: (e: ProgressEvent) => void): Promise<any> {
  const sb = supabase();
  if (!sb) throw new ApiFailure(0, "not_configured", "The service is temporarily unavailable. Please try again shortly.");
  const { data } = await sb.auth.getSession();
  // Watchdog: if the server goes silent for 90 s the request is abandoned, so the screen can never stay stuck on a loader.
  const ctl = new AbortController();
  let idle = setTimeout(() => ctl.abort(), 90_000);
  const beat = () => { clearTimeout(idle); idle = setTimeout(() => ctl.abort(), 90_000); };
  let jobId = "";
  try {
  const res = await fetch(`${config.apiUrl}/api${path}${path.includes("?") ? "&" : "?"}stream=1`, {
    method: "POST",
    signal: ctl.signal,
    headers: { "Content-Type": "application/json", ...(data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {}) },
    body: JSON.stringify(json),
  });
  if (!res.ok || !res.body) {
    let code = "error", message = "Something went wrong. Please try again.";
    try { const j = await res.json(); code = j?.error?.code || code; message = j?.error?.message || message; } catch {}
    throw new ApiFailure(res.status, code, message);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (value) { buf += dec.decode(value, { stream: true }); beat(); }
    let nl: number;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1);
      if (!line) continue;
      const ev = JSON.parse(line);
      if (ev.type === "progress") { if (ev.job_id) jobId = ev.job_id; onProgress({ pct: ev.pct, label: ev.label }); }
      else if (ev.type === "done") { setTimeout(() => dataChanged(path), 0); return ev.job; }
      else if (ev.type === "error") throw new ApiFailure(ev.status || 500, ev.code || "error", ev.message || "Something went wrong.");
    }
    if (done) break;
  }
  throw new ApiFailure(502, "stream_ended", "The connection closed before the result arrived.");
  } catch (e) {
    const dropped = !(e instanceof ApiFailure) || e.code === "stream_ended";
    if (dropped && jobId) {
      onProgress({ pct: 92, label: "Reconnecting — your request is still being processed" });
      const job = await waitForJob(jobId);
      return { ...job, recovered: true };
    }
    if (e instanceof ApiFailure && !dropped) throw e;
    throw new ApiFailure(504, "network", "We lost the connection before the request started. Please check your internet and try again — no credits were used.");
  } finally { clearTimeout(idle); }
}

export async function waitForJob(id: string, onTick?: (s: string) => void): Promise<any> {
  for (let i = 0; i < 120; i++) {
    let job: any;
    try { job = await api(`/jobs/${id}`); } catch (e) { if (e instanceof ApiFailure && e.status && e.status < 500) throw e; await new Promise((r) => setTimeout(r, 2000)); continue; }
    onTick?.(job.status);
    if (job.status === "done") return job;
    if (job.status === "failed") throw new ApiFailure(500, "job_failed", job.error || "The job failed. Your credits were restored.");
    await new Promise((r) => setTimeout(r, 1500));
  }
  throw new ApiFailure(504, "timeout", "This is taking longer than expected. Your credit is returned automatically if it does not finish.");
}

/** POSTs JSON and reads a newline-delimited stream of events (used for the live interview chat). Abort the signal to cancel. */
export async function streamEvents(path: string, json: unknown, onEvent: (e: any) => void, signal?: AbortSignal): Promise<void> {
  const sb = supabase();
  if (!sb) throw new ApiFailure(0, "not_configured", "The service is temporarily unavailable. Please try again shortly.");
  const { data } = await sb.auth.getSession();
  let res: Response;
  try {
    res = await fetch(`${config.apiUrl}/api${path}`, { method: "POST", signal, headers: { "Content-Type": "application/json", ...(data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {}) }, body: JSON.stringify(json) });
  } catch (e) { if (signal?.aborted) return; throw new ApiFailure(0, "network", "We could not reach the server. Please check your internet connection and try again."); }
  if (!res.ok || !res.body) {
    let code = "error", message = "Something went wrong. Please try again.";
    try { const j = await res.json(); code = j?.error?.code || code; message = j?.error?.message || message; } catch {}
    throw new ApiFailure(res.status, code, message);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (value) buf += dec.decode(value, { stream: true });
      let nl: number;
      while ((nl = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1); if (line) onEvent(JSON.parse(line)); }
      if (done) break;
    }
  } catch (e) { if (!signal?.aborted) throw new ApiFailure(0, "network", "The connection was interrupted."); }
}
