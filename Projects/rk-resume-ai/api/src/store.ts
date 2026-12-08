import { ApiError, DB, Env, emptyDB } from "./types";

/** A Store reads and writes the whole database document with optimistic locking (the token changes on every write). */
export interface Store {
  read(): Promise<{ db: DB; token: string }>;
  write(db: DB, token: string, message: string): Promise<boolean>;
}

const b64 = (s: string) => {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
};
const unb64 = (s: string) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\s/g, "")), (c) => c.charCodeAt(0)));

/** The database is ONE JSON file in a PRIVATE GitHub repository, written through the GitHub Contents API. */
export class GitHubStore implements Store {
  private base: string;
  constructor(private env: Env) {
    this.base = `https://api.github.com/repos/${env.GITHUB_DB_REPO}/contents/${env.GITHUB_DB_PATH || "db.json"}`;
  }
  private headers(extra: Record<string, string> = {}) {
    return { Authorization: `Bearer ${this.env.GITHUB_DB_TOKEN}`, "User-Agent": "rk-resume-ai", "X-GitHub-Api-Version": "2022-11-28", ...extra };
  }
  private branchQ() { return this.env.GITHUB_DB_BRANCH ? `?ref=${encodeURIComponent(this.env.GITHUB_DB_BRANCH)}` : ""; }

  async read() {
    const res = await fetch(this.base + this.branchQ(), { headers: this.headers({ Accept: "application/vnd.github+json" }) });
    if (res.status === 404) return { db: emptyDB(), token: "" };
    if (!res.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
    const j: any = await res.json();
    let text: string;
    if (j.content) text = unb64(j.content);
    else {
      const raw = await fetch(this.base + this.branchQ(), { headers: this.headers({ Accept: "application/vnd.github.raw+json" }) });
      if (!raw.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
      text = await raw.text();
    }
    return { db: { ...emptyDB(), ...JSON.parse(text || "{}") } as DB, token: j.sha as string };
  }

  async write(db: DB, token: string, message: string) {
    const body: Record<string, unknown> = { message: `db: ${message}`.slice(0, 120), content: b64(JSON.stringify(db, null, 1)) };
    if (token) body.sha = token;
    if (this.env.GITHUB_DB_BRANCH) body.branch = this.env.GITHUB_DB_BRANCH;
    const res = await fetch(this.base, { method: "PUT", headers: this.headers({ Accept: "application/vnd.github+json", "Content-Type": "application/json" }), body: JSON.stringify(body) });
    if (res.status === 409 || res.status === 422) return false; // someone else wrote first: caller re-reads and retries
    if (!res.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
    return true;
  }
}

/** Short read cache (same isolate only). Writes invalidate it; conflicts always force a fresh read. */
export class CachedStore implements Store {
  private hit: { at: number; db: DB; token: string } | null = null;
  constructor(private inner: Store, private ttlMs = 2500) {}
  async read() {
    if (this.hit && Date.now() - this.hit.at < this.ttlMs) return { db: structuredClone(this.hit.db), token: this.hit.token };
    const r = await this.inner.read();
    this.hit = { at: Date.now(), db: structuredClone(r.db), token: r.token };
    return r;
  }
  async write(db: DB, token: string, message: string) {
    this.hit = null;
    return this.inner.write(db, token, message);
  }
}

/** In-memory store for tests and local development. */
export class MemoryStore implements Store {
  db: DB = emptyDB();
  version = 0;
  async read() { return { db: structuredClone(this.db), token: String(this.version) }; }
  async write(db: DB, token: string) {
    if (token !== String(this.version)) return false;
    this.db = structuredClone(db);
    this.version++;
    return true;
  }
}

/** Read-modify-write with retries on write conflicts. `fn` must be fast and must not call external services. */
export async function mutate<T>(store: Store, label: string, fn: (db: DB) => T): Promise<T> {
  for (let i = 0; i < 8; i++) {
    const { db, token } = await store.read();
    const before = JSON.stringify(db);
    const out = fn(db);
    if (JSON.stringify(db) === before) return out;
    if (await store.write(db, token, label)) return out;
    await new Promise((r) => setTimeout(r, 40 + Math.random() * 120 * (i + 1)));
  }
  throw new ApiError(503, "db_busy", "The service is busy. Please try again in a moment.");
}

export async function view<T>(store: Store, fn: (db: DB) => T): Promise<T> {
  const { db } = await store.read();
  return fn(db);
}
