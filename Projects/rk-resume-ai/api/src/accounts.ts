import { ApiError, DirectoryEntry, Env, User, nowIso, uid } from "./types";
import { Backend, mutate, view } from "./store";
import { isAdminEmail, isTestAccount } from "./auth";
import * as credits from "./credits";

/** Accounts live in our own private database (no outside login service): a salted PBKDF2 password hash and a one-time recovery code per user,
 *  plus a signed login token (JWT, HS256) that the browser keeps until the user logs out or the token expires. */

const enc = new TextEncoder();
const PBKDF2_ITERATIONS = 100_000; // the maximum Cloudflare Workers allow
export const SESSION_DAYS = 30;
const LOGIN_FAILS = 6;
const LOCK_MS = 15 * 60_000;

const b64url = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64url = (s: string) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)) as Uint8Array<ArrayBuffer>;
const safeEq = (a: string, b: string) => { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; };

async function pbkdf2(password: string, salt: Uint8Array<ArrayBuffer>, iterations: number): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations }, key, 256));
}
export async function hashPassword(password: string): Promise<string> {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  return `pbkdf2$${PBKDF2_ITERATIONS}$${b64url(salt)}$${b64url(await pbkdf2(password, salt, PBKDF2_ITERATIONS))}`;
}
export async function checkPassword(password: string, stored: string): Promise<boolean> {
  const [kind, it, salt, hash] = String(stored || "").split("$");
  if (kind !== "pbkdf2" || !salt || !hash) return false;
  return safeEq(b64url(await pbkdf2(password, unb64url(salt), Number(it) || PBKDF2_ITERATIONS)), hash);
}

async function hmac(secret: string, data: string): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(data)));
}
const secretOf = (env: Env) => { if (!env.AUTH_SECRET || env.AUTH_SECRET.length < 24) throw new ApiError(503, "auth_unavailable", "Sign-in is not set up yet. The site owner needs to add AUTH_SECRET."); return env.AUTH_SECRET; };

export interface Session { sub: string; email: string; name: string; iat: number; exp: number; v?: number }
/** `ver` is the account's session version: a password reset or "sign out everywhere" raises it, so every older token stops working at once. */
export async function signToken(env: Env, u: { id: string; email: string; name: string }, days = SESSION_DAYS, ver = 0): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(enc.encode(JSON.stringify({ alg: "HS256", typ: "JWT" })));
  const body = b64url(enc.encode(JSON.stringify({ sub: u.id, email: u.email, name: u.name, iat: now, exp: now + days * 86400, v: ver } satisfies Session)));
  return `${head}.${body}.${b64url(await hmac(secretOf(env), `${head}.${body}`))}`;
}
export async function readToken(env: Env, token: string): Promise<Session | null> {
  const [h, b, s] = token.split(".");
  if (!h || !b || !s) return null;
  if (!safeEq(b64url(await hmac(secretOf(env), `${h}.${b}`)), s)) return null;
  try {
    const p = JSON.parse(new TextDecoder().decode(unb64url(b))) as Session;
    return p.exp * 1000 > Date.now() && p.sub ? p : null;
  } catch { return null; }
}

// ------------------------------------------------------------------ rules
export const normEmail = (e: unknown) => String(e ?? "").trim().toLowerCase();
export function validEmail(e: string) { return e.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e); }
export function checkPasswordRules(pw: unknown): string {
  const p = String(pw ?? "");
  if (p.length < 8) return "Use at least 8 characters for your password.";
  if (p.length > 72) return "Your password can be at most 72 characters.";
  if (!/[A-Za-z]/.test(p) || !/\d/.test(p)) return "Your password needs at least one letter and one number.";
  return "";
}
const cleanName = (n: unknown) => String(n ?? "").replace(/\s+/g, " ").trim().slice(0, 80);

/** Reserved sign-in emails (admin and the QA account) are created from the owner's secrets, never from the public sign-up page. */
const reservedPassword = (env: Env, email: string) => isAdminEmail(env, email) ? env.ADMIN_PASSWORD : isTestAccount(env, email) ? env.TEST_ACCOUNT_PASSWORD : undefined;
const isReserved = (env: Env, email: string) => isAdminEmail(env, email) || isTestAccount(env, email);

const RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
export function newRecoveryCode(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const chars = Array.from(bytes, (b) => RECOVERY_ALPHABET[b % RECOVERY_ALPHABET.length]);
  return [0, 4, 8, 12].map((i) => chars.slice(i, i + 4).join("")).join("-");
}
const recoveryHash = async (env: Env, code: string) => b64url(await hmac(secretOf(env), "recovery:" + code.toUpperCase().replace(/[^A-Z0-9]/g, "")));

export function startUser(env: Env, email: string, name: string): User {
  const dev = env.DEV_MEMORY_DB === "1" && env.DEV_TIER ? Number(env.DEV_TIER) : 0; // local testing only; production never sets DEV_MEMORY_DB
  return { id: uid(), email, name, created_at: nowIso(), tier: dev, plan: credits.PLAN_FOR_TIER[dev], balance: dev ? 20 : 0, expires_at: dev ? new Date(Date.now() + 86400_000 * 30).toISOString() : null, free_ats: 2, free_applies: 5, free_ai: 8, free_dl: 1, country: "" };
}
const entryOf = (u: User): DirectoryEntry => ({ id: u.id, email: u.email, name: u.name, created_at: u.created_at, tier: u.tier, plan: u.plan });

const findByEmail = (dir: Record<string, DirectoryEntry>, email: string) => Object.values(dir).find((d) => d.email === email);

/** Create an account: the email is reserved in the shared directory first, then the user's own folder is written. */
export async function createAccount(backend: Backend, env: Env, input: { name: string; email: string; password: string }, force = false): Promise<{ user: User; recovery_code: string }> {
  const email = normEmail(input.email);
  if (!validEmail(email)) throw new ApiError(400, "invalid_email", "Enter a valid email address.");
  const rule = checkPasswordRules(input.password);
  if (rule) throw new ApiError(400, "weak_password", rule);
  const name = cleanName(input.name);
  if (!name) throw new ApiError(400, "invalid_name", "Please enter your name.");
  if (!force && isReserved(env, email)) throw new ApiError(409, "email_reserved", "This email is reserved. Use Log in with the password from the site owner.");
  const user = startUser(env, email, name);
  await mutate(backend.global, "account reserved", (db) => {
    if (findByEmail(db.directory, email)) throw new ApiError(409, "email_taken", "An account with this email already exists. Try logging in instead.");
    db.directory[user.id] = entryOf(user);
  }, ["directory"]);
  const recovery = newRecoveryCode();
  try {
    const creds = { pw: await hashPassword(input.password), recovery: await recoveryHash(env, recovery), valid_after: 0, fails: 0, locked_until: 0, updated_at: nowIso() };
    await mutate(backend.user(user.id), "account created", (db) => { db.users[user.id] = user; db.creds[user.id] = creds; }, ["users"]);
  } catch (e) {
    await mutate(backend.global, "account reservation undone", (db) => { delete db.directory[user.id]; }, ["directory"]).catch(() => {});
    throw e;
  }
  return { user, recovery_code: recovery };
}

const BAD_LOGIN = () => new ApiError(401, "bad_credentials", "That email and password do not match. Check them and try again.");
const LOCKED = () => new ApiError(429, "account_locked", "Too many wrong attempts. Please wait 15 minutes, or use Forgot password.");

/** Log in with email and password. Returns the user and a fresh login token. */
export async function login(backend: Backend, env: Env, emailIn: string, password: string): Promise<{ user: User; token: string }> {
  const email = normEmail(emailIn);
  if (!email || !password) throw new ApiError(400, "missing_fields", "Enter your email and password.");
  let entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
  if (!entry) {
    const reserved = reservedPassword(env, email);
    if (reserved && safeEq(String(password), reserved)) await createAccount(backend, env, { name: email.split("@")[0], email, password }, true); // first login of the admin / QA account
    else { await checkPassword(String(password), "pbkdf2$1$AAAA$AAAA"); throw BAD_LOGIN(); } // same work whether or not the email exists
    entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
    if (!entry) throw BAD_LOGIN();
  }
  const store = backend.user(entry.id);
  const state = await view(store, (db) => ({ u: db.users[entry!.id], c: db.creds[entry!.id] }), ["users"]);
  if (!state.u || !state.c) throw BAD_LOGIN();
  if (state.c.locked_until > Date.now()) throw LOCKED();
  if (!(await checkPassword(String(password), state.c.pw))) {
    await mutate(store, "login failed", (db) => { const c = db.creds[entry!.id]; c.fails = (c.fails || 0) + 1; if (c.fails >= LOGIN_FAILS) { c.locked_until = Date.now() + LOCK_MS; c.fails = 0; } }, ["users"]);
    throw BAD_LOGIN();
  }
  if (state.c.fails) await mutate(store, "login ok", (db) => { db.creds[entry!.id].fails = 0; db.creds[entry!.id].locked_until = 0; }, ["users"]);
  return { user: state.u, token: await signToken(env, state.u, SESSION_DAYS, state.c.ver || 0) };
}

/** Forgot password without email: the recovery code shown at sign-up (or given by the site owner) proves it is you. */
export async function resetWithRecoveryCode(backend: Backend, env: Env, emailIn: string, code: string, newPassword: string): Promise<{ user: User; token: string; recovery_code: string }> {
  const email = normEmail(emailIn);
  const rule = checkPasswordRules(newPassword);
  if (rule) throw new ApiError(400, "weak_password", rule);
  const entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
  const bad = new ApiError(400, "bad_recovery", "That email and recovery code do not match. Check the code you saved when you signed up, or ask the site owner to reset your password.");
  if (!entry || !code) throw bad;
  const store = backend.user(entry.id);
  const c = await view(store, (db) => db.creds[entry.id], ["users"]);
  if (!c) throw bad;
  if (c.locked_until > Date.now()) throw LOCKED();
  if (!safeEq(await recoveryHash(env, String(code)), c.recovery)) {
    await mutate(store, "recovery failed", (db) => { const x = db.creds[entry.id]; x.fails = (x.fails || 0) + 1; if (x.fails >= LOGIN_FAILS) { x.locked_until = Date.now() + LOCK_MS; x.fails = 0; } }, ["users"]);
    throw bad;
  }
  const next = await setPassword(backend, env, entry.id, newPassword);
  const after = await view(store, (db) => ({ user: db.users[entry.id], ver: db.creds[entry.id]?.ver || 0 }), ["users"]);
  return { user: after.user, token: await signToken(env, after.user, SESSION_DAYS, after.ver), recovery_code: next };
}

/** Set a new password (and a new recovery code), and sign every older login out. Returns the new recovery code. */
export async function setPassword(backend: Backend, env: Env, userId: string, newPassword: string): Promise<string> {
  const code = newRecoveryCode();
  const pw = await hashPassword(newPassword), recovery = await recoveryHash(env, code);
  await mutate(backend.user(userId), "password changed", (db) => {
    const c = db.creds[userId];
    if (!c) throw new ApiError(404, "not_found", "User not found.");
    Object.assign(c, { pw, recovery, valid_after: Math.floor(Date.now() / 1000), ver: (c.ver || 0) + 1, fails: 0, locked_until: 0, updated_at: nowIso() });
  }, ["users"]);
  return code;
}

/** Log in (or create the account) for a person whose email a provider such as Google or GitHub has already verified. */
export async function socialLogin(backend: Backend, env: Env, emailIn: string, nameIn: string): Promise<{ user: User; token: string; created: boolean }> {
  const email = normEmail(emailIn);
  if (!validEmail(email)) throw new ApiError(400, "invalid_email", "That account has no usable email address.");
  let entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
  let created = false;
  if (!entry) {
    const random = "Aa1" + b64url(crypto.getRandomValues(new Uint8Array(24)));
    await createAccount(backend, env, { name: cleanName(nameIn) || email.split("@")[0], email, password: random }, true); // the provider verified the email, so even the admin email may sign in this way
    entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
    created = true;
  }
  if (!entry) throw new ApiError(500, "server_error", "Something went wrong on our side. Please try again.");
  const state = await view(backend.user(entry.id), (db) => ({ u: db.users[entry!.id], ver: db.creds[entry!.id]?.ver || 0 }), ["users"]);
  if (!state.u) throw new ApiError(401, "unauthorized", "We could not find your account.");
  return { user: state.u, token: await signToken(env, state.u, SESSION_DAYS, state.ver), created };
}

/** Sign every device out (all older login tokens stop working) without changing the password. */
export async function logoutEverywhere(backend: Backend, userId: string): Promise<void> {
  await mutate(backend.user(userId), "logout everywhere", (db) => { const c = db.creds[userId]; if (c) { c.valid_after = Math.floor(Date.now() / 1000); c.ver = (c.ver || 0) + 1; } }, ["users"]);
}

/** A user who is logged in can replace a lost recovery code (this needs the current password). */
export async function renewRecoveryCode(backend: Backend, env: Env, userId: string, password: string): Promise<string> {
  const c = await view(backend.user(userId), (db) => db.creds[userId], ["users"]);
  if (!c || !(await checkPassword(String(password), c.pw))) throw new ApiError(401, "bad_credentials", "That password is not right.");
  const code = newRecoveryCode(), recovery = await recoveryHash(env, code);
  await mutate(backend.user(userId), "recovery renewed", (db) => { db.creds[userId].recovery = recovery; }, ["users"]);
  return code;
}

/** Get a fresh recovery code without being signed in: the email must exist and the account's current password must be right. */
export async function recoveryCodeForCredentials(backend: Backend, env: Env, emailIn: string, password: string): Promise<string> {
  const email = normEmail(emailIn);
  if (!email || !password) throw new ApiError(400, "missing_fields", "Enter your email and password.");
  const entry = await view(backend.global, (db) => findByEmail(db.directory, email), ["directory"]);
  if (!entry) throw new ApiError(404, "email_not_found", "This email id does not exist.");
  const store = backend.user(entry.id);
  const c = await view(store, (db) => db.creds[entry.id], ["users"]);
  if (!c) throw new ApiError(404, "email_not_found", "This email id does not exist.");
  if (c.locked_until > Date.now()) throw LOCKED();
  if (!(await checkPassword(String(password), c.pw))) {
    await mutate(store, "recovery code password failed", (db) => { const x = db.creds[entry.id]; x.fails = (x.fails || 0) + 1; if (x.fails >= LOGIN_FAILS) { x.locked_until = Date.now() + LOCK_MS; x.fails = 0; } }, ["users"]);
    throw new ApiError(401, "bad_credentials", "That password is not right.");
  }
  return renewRecoveryCode(backend, env, entry.id, String(password));
}

export async function changePassword(backend: Backend, env: Env, userId: string, current: string, next: string): Promise<{ token: string; recovery_code: string }> {
  const rule = checkPasswordRules(next);
  if (rule) throw new ApiError(400, "weak_password", rule);
  const c = await view(backend.user(userId), (db) => db.creds[userId], ["users"]);
  if (!c || !(await checkPassword(String(current), c.pw))) throw new ApiError(401, "bad_credentials", "Your current password is not right.");
  const recovery_code = await setPassword(backend, env, userId, next);
  const after = await view(backend.user(userId), (db) => ({ u: db.users[userId], ver: db.creds[userId]?.ver || 0 }), ["users"]);
  return { token: await signToken(env, after.u, SESSION_DAYS, after.ver), recovery_code };
}

/** Keep the shared directory (used for login and the admin user list) in step with a user's name and plan. */
export async function syncDirectory(backend: Backend, u: User): Promise<void> {
  await mutate(backend.global, "directory updated", (db) => { if (db.directory[u.id]) db.directory[u.id] = entryOf(u); }, ["directory"]);
}
