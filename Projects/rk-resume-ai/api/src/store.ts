import { ApiError, DB, Env, emptyDB } from "./types";

/** The database is split into several JSON files ("parts") so each stays small and writes to different parts never collide. */
export type Part = "users" | "billing" | "resumes" | "results" | "drafts";
export const PARTS: Record<Part, (keyof DB)[]> = {
  users: ["users", "admins", "webhook_events"],
  billing: ["orders", "payments", "ledger", "audit"],
  resumes: ["resumes"],
  results: ["analyses", "matches", "naukri", "jds", "jobs", "ai_log"],
  drafts: ["versions"],
};
export const ALL_PARTS = Object.keys(PARTS) as Part[];

/** A Store reads and writes parts of the database with optimistic locking (the token changes on every write). */
export interface Store {
  read(parts?: Part[]): Promise<{ db: DB; token: string }>;
  write(db: DB, token: string, message: string): Promise<boolean>;
}

const fnv = (s: string) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0).toString(36) + s.length; };
const slice = (db: DB, part: Part) => Object.fromEntries(PARTS[part].map((k) => [k, db[k]]));

const b64 = (s: string) => {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
};
const unb64 = (s: string) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\s/g, "")), (c) => c.charCodeAt(0)));

/** Files in a PRIVATE GitHub repository, written through the GitHub Contents API: data/users.json, data/billing.json, ... */
export class GitHubStore implements Store {
  constructor(private env: Env) {}
  private url(path: string) { return `https://api.github.com/repos/${this.env.GITHUB_DB_REPO}/contents/${path}`; }
  private q() { return this.env.GITHUB_DB_BRANCH ? `?ref=${encodeURIComponent(this.env.GITHUB_DB_BRANCH)}` : ""; }
  private headers(extra: Record<string, string> = {}) { return { Authorization: `Bearer ${this.env.GITHUB_DB_TOKEN}`, "User-Agent": "rk-resume-ai", "X-GitHub-Api-Version": "2022-11-28", Accept: "application/vnd.github+json", ...extra }; }
  private partPath(p: Part) { return `${this.env.GITHUB_DB_DIR || "data"}/${p}.json`; }

  private async getFile(path: string): Promise<{ data: any; sha: string } | null> {
    const res = await fetch(this.url(path) + this.q(), { headers: this.headers() });
    if (res.status === 404) return null;
    if (!res.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
    const j: any = await res.json();
    let text: string;
    if (j.content) text = unb64(j.content);
    else { // files over 1 MB come back without inline content
      const raw = await fetch(this.url(path) + this.q(), { headers: this.headers({ Accept: "application/vnd.github.raw+json" }) });
      if (!raw.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
      text = await raw.text();
    }
    return { data: JSON.parse(text || "{}"), sha: j.sha as string };
  }

  async read(parts: Part[] = ALL_PARTS) {
    const files = await Promise.all(parts.map((p) => this.getFile(this.partPath(p))));
    const db = emptyDB();
    const shas: Record<string, string> = {}, hashes: Record<string, string> = {};
    let legacy: any;
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      let data = files[i]?.data;
      if (!files[i]) { // not migrated yet: fall back to the old single db.json for this part
        legacy ??= (await this.getFile(this.env.GITHUB_DB_PATH || "db.json"))?.data ?? {};
        data = Object.fromEntries(PARTS[p].filter((k) => legacy[k] !== undefined).map((k) => [k, legacy[k]]));
      }
      for (const k of PARTS[p]) if (data && data[k] !== undefined) (db as any)[k] = data[k];
      shas[p] = files[i]?.sha || "";
      hashes[p] = fnv(JSON.stringify(slice(db, p)));
    }
    return { db, token: JSON.stringify({ shas, hashes }) };
  }

  async write(db: DB, token: string, message: string) {
    const { shas, hashes } = JSON.parse(token) as { shas: Record<string, string>; hashes: Record<string, string> };
    for (const p of Object.keys(shas) as Part[]) {
      const content = JSON.stringify(slice(db, p));
      if (fnv(content) === hashes[p]) continue; // unchanged part
      const body: Record<string, unknown> = { message: `db(${p}): ${message}`.slice(0, 120), content: b64(JSON.stringify(slice(db, p), null, 1)) };
      if (shas[p]) body.sha = shas[p];
      if (this.env.GITHUB_DB_BRANCH) body.branch = this.env.GITHUB_DB_BRANCH;
      const res = await fetch(this.url(this.partPath(p)), { method: "PUT", headers: this.headers({ "Content-Type": "application/json" }), body: JSON.stringify(body) });
      if (res.status === 409 || res.status === 422) return false; // someone else wrote first: caller re-reads and retries
      if (!res.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
    }
    return true;
  }
}

/** Short read cache (same isolate only). Any write clears it; conflicts always force a fresh read. */
export class CachedStore implements Store {
  private hits = new Map<string, { at: number; db: DB; token: string }>();
  constructor(private inner: Store, private ttlMs = 2000) {}
  async read(parts?: Part[]) {
    const key = (parts || ALL_PARTS).join(",");
    const h = this.hits.get(key);
    if (h && Date.now() - h.at < this.ttlMs) return { db: structuredClone(h.db), token: h.token };
    const r = await this.inner.read(parts);
    this.hits.set(key, { at: Date.now(), db: structuredClone(r.db), token: r.token });
    return r;
  }
  async write(db: DB, token: string, message: string) {
    this.hits.clear();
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
export async function mutate<T>(store: Store, label: string, fn: (db: DB) => T, parts?: Part[]): Promise<T> {
  for (let i = 0; i < 8; i++) {
    const { db, token } = await store.read(parts);
    const before = JSON.stringify(db);
    const out = fn(db);
    if (JSON.stringify(db) === before) return out;
    if (await store.write(db, token, label)) return out;
    await new Promise((r) => setTimeout(r, 40 + Math.random() * 120 * (i + 1)));
  }
  throw new ApiError(503, "db_busy", "The service is busy. Please try again in a moment.");
}

export async function view<T>(store: Store, fn: (db: DB) => T, parts?: Part[]): Promise<T> {
  const { db } = await store.read(parts);
  return fn(db);
}
