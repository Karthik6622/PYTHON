import { ApiError, Env } from "./types";

export interface AuthUser { id: string; email: string; name: string }

const cache = new Map<string, { user: AuthUser; exp: number }>();

/** The identity comes ONLY from Supabase verifying the session token. The browser never supplies a user id. */
export async function authenticate(req: Request, env: Env): Promise<AuthUser> {
  const h = req.headers.get("authorization") || "";
  const token = h.startsWith("Bearer ") ? h.slice(7).trim() : "";
  if (!token || token.length > 4000) throw new ApiError(401, "unauthorized", "Please log in to continue.");
  const hit = cache.get(token);
  if (hit && hit.exp > Date.now()) return hit.user;
  let res: Response;
  try {
    res = await fetch(`${env.SUPABASE_URL.replace(/\/$/, "")}/auth/v1/user`, { headers: { apikey: env.SUPABASE_PUBLISHABLE_KEY, Authorization: `Bearer ${token}` } });
  } catch {
    throw new ApiError(503, "auth_unavailable", "Sign-in service is temporarily unavailable.");
  }
  if (res.status === 401 || res.status === 403) throw new ApiError(401, "unauthorized", "Your session has expired. Please log in again.");
  if (!res.ok) throw new ApiError(503, "auth_unavailable", "Sign-in service is temporarily unavailable.");
  const j: any = await res.json();
  if (!j?.id) throw new ApiError(401, "unauthorized", "Please log in to continue.");
  if (!j.email_confirmed_at && !j.confirmed_at) throw new ApiError(403, "email_unverified", "Please verify your email address first.");
  const user = { id: String(j.id), email: String(j.email || "").toLowerCase(), name: String(j.user_metadata?.name || j.user_metadata?.full_name || "").slice(0, 120) };
  if (cache.size > 500) cache.clear();
  cache.set(token, { user, exp: Date.now() + 60_000 });
  return user;
}

/** The single QA account that may take credits without paying. Exact match on the verified login email; unset = nobody. */
export const isTestAccount = (env: Env, email: string) => !!env.TEST_ACCOUNT_EMAIL && !!email && email.trim().toLowerCase() === env.TEST_ACCOUNT_EMAIL.trim().toLowerCase();
export const isAdminEmail = (env: Env, email: string) => (env.ADMIN_EMAILS || "").toLowerCase().split(",").map((s) => s.trim()).filter(Boolean).includes(email.toLowerCase());
