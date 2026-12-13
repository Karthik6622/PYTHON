import { ApiError, Env } from "./types";

/** "Continue with Google / GitHub": the standard OAuth code flow, handled entirely by our own server (no outside login service). */
export type Provider = "google" | "github";
export const PROVIDERS: Provider[] = ["google", "github"];
const enc = new TextEncoder();
const b64url = (b: Uint8Array) => btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

export const configured = (env: Env): Record<Provider, boolean> => ({ google: !!(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET), github: !!(env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET) });
export const redirectUri = (origin: string, p: Provider) => `${origin}/api/auth/oauth/${p}/callback`;

async function sign(env: Env, data: string) {
  const key = await crypto.subtle.importKey("raw", enc.encode(env.AUTH_SECRET), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64url(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(data))));
}
/** The state is signed and expires in 10 minutes; the same random value is also kept in a cookie, so a callback can only finish in the browser that started it. */
export async function newState(env: Env): Promise<{ state: string; nonce: string }> {
  const nonce = b64url(crypto.getRandomValues(new Uint8Array(18)));
  const body = `${nonce}.${Date.now() + 600_000}`;
  return { nonce, state: `${body}.${await sign(env, body)}` };
}
export async function checkState(env: Env, state: string, cookieNonce: string): Promise<boolean> {
  const [nonce, exp, sig] = state.split(".");
  if (!nonce || !exp || !sig || nonce !== cookieNonce || Number(exp) < Date.now()) return false;
  return (await sign(env, `${nonce}.${exp}`)) === sig;
}

export function authorizeUrl(env: Env, p: Provider, origin: string, state: string): string {
  const q = new URLSearchParams({ client_id: p === "google" ? env.GOOGLE_CLIENT_ID! : env.GITHUB_CLIENT_ID!, redirect_uri: redirectUri(origin, p), state });
  if (p === "google") { q.set("response_type", "code"); q.set("scope", "openid email profile"); q.set("prompt", "select_account"); return `https://accounts.google.com/o/oauth2/v2/auth?${q}`; }
  q.set("scope", "read:user user:email"); return `https://github.com/login/oauth/authorize?${q}`;
}

const bad = () => new ApiError(400, "oauth_failed", "We could not sign you in with that account. Please try again, or use your email and password.");
/** Trade the one-time code for the person's verified email and name. */
export async function profileFromCode(env: Env, p: Provider, code: string, origin: string): Promise<{ email: string; name: string }> {
  if (p === "google") {
    const t: any = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ code, client_id: env.GOOGLE_CLIENT_ID!, client_secret: env.GOOGLE_CLIENT_SECRET!, redirect_uri: redirectUri(origin, p), grant_type: "authorization_code" }) }).then((r) => r.json()).catch(() => null);
    if (!t?.access_token) throw bad();
    const u: any = await fetch("https://openidconnect.googleapis.com/v1/userinfo", { headers: { Authorization: `Bearer ${t.access_token}` } }).then((r) => r.json()).catch(() => null);
    if (!u?.email || u.email_verified !== true) throw new ApiError(400, "oauth_unverified", "Google did not confirm your email address, so we cannot sign you in with it.");
    return { email: String(u.email), name: String(u.name || "") };
  }
  const t: any = await fetch("https://github.com/login/oauth/access_token", { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify({ client_id: env.GITHUB_CLIENT_ID, client_secret: env.GITHUB_CLIENT_SECRET, code, redirect_uri: redirectUri(origin, p) }) }).then((r) => r.json()).catch(() => null);
  if (!t?.access_token) throw bad();
  const h = { Authorization: `Bearer ${t.access_token}`, Accept: "application/vnd.github+json", "User-Agent": "resumenova-ai" };
  const [u, emails]: any[] = await Promise.all([fetch("https://api.github.com/user", { headers: h }).then((r) => r.json()).catch(() => null), fetch("https://api.github.com/user/emails", { headers: h }).then((r) => r.json()).catch(() => null)]);
  const best = Array.isArray(emails) ? emails.find((e: any) => e.primary && e.verified) || emails.find((e: any) => e.verified) : null;
  if (!best?.email) throw new ApiError(400, "oauth_unverified", "GitHub did not give us a verified email address. Add and verify one in your GitHub settings, then try again.");
  return { email: String(best.email), name: String(u?.name || u?.login || "") };
}