import { ApiError, Env } from "./types";
import { readToken } from "./accounts";

export interface AuthUser { id: string; email: string; name: string; iat: number; ver: number }

/** The identity comes ONLY from our signed login token. The browser never supplies a user id. */
export async function authenticate(req: Request, env: Env): Promise<AuthUser> {
  const h = req.headers.get("authorization") || "";
  const token = h.startsWith("Bearer ") ? h.slice(7).trim() : "";
  if (!token || token.length > 4000) throw new ApiError(401, "unauthorized", "Please log in to continue.");
  const s = await readToken(env, token);
  if (!s) throw new ApiError(401, "unauthorized", "Your session has expired. Please log in again.");
  return { id: s.sub, email: s.email, name: s.name, iat: s.iat, ver: s.v || 0 };
}

/** The single QA account that may take credits without paying. Exact match on the verified login email; unset = nobody. */
export const isTestAccount = (env: Env, email: string) => !!env.TEST_ACCOUNT_EMAIL && !!email && email.trim().toLowerCase() === env.TEST_ACCOUNT_EMAIL.trim().toLowerCase();
export const isAdminEmail = (env: Env, email: string) => (env.ADMIN_EMAILS || "").toLowerCase().split(",").map((s) => s.trim()).filter(Boolean).includes(email.toLowerCase());
