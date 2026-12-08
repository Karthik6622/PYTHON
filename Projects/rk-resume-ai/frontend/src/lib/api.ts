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

export class ApiFailure extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const sb = supabase();
  if (!sb) throw new ApiFailure(0, "not_configured", "The backend is not configured yet.");
  const { data } = await sb.auth.getSession();
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  let body = init.body;
  if (init.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  const res = await fetch(`${config.apiUrl}/api${path}`, { ...init, headers, body });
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
  if (res.status === 204) return undefined as T;
  return res.json();
}

export async function waitForJob(id: string, onTick?: (s: string) => void): Promise<any> {
  for (let i = 0; i < 120; i++) {
    const job = await api(`/jobs/${id}`);
    onTick?.(job.status);
    if (job.status === "done") return job;
    if (job.status === "failed") throw new ApiFailure(500, "job_failed", job.error || "The job failed. Your credits were restored.");
    await new Promise((r) => setTimeout(r, 1500));
  }
  throw new ApiFailure(504, "timeout", "This is taking longer than expected.");
}
