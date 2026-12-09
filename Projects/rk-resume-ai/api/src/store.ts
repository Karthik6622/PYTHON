import { ApiError, DB, Env, emptyDB } from "./types";

/** The database is split into several JSON files ("parts") so each stays small and writes to different parts never collide. */
export type Part = "users" | "billing" | "resumes" | "results" | "drafts" | "interviews" | "feedback";
export const PARTS: Record<Part, (keyof DB)[]> = {
  users: ["users", "admins", "webhook_events"],
  billing: ["orders", "payments", "ledger", "audit"],
  resumes: ["resumes"],
  results: ["analyses", "matches", "naukri", "jds", "jobs", "ai_log"],
  drafts: ["versions", "improve"],
  interviews: ["interviews"],
  feedback: ["feedback"],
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

  /** Conditional-request cache: a 304 answer does not count against GitHub's API rate limit, so re-reading an unchanged file is free. */
  private etags = new Map<string, { etag: string; data: any; sha: string }>();

  private async getFile(path: string): Promise<{ data: any; sha: string } | null> {
    const known = this.etags.get(path);
    let res: Response;
    try { res = await fetch(this.url(path) + this.q(), { headers: this.headers(known ? { "If-None-Match": known.etag } : {}) }); }
    catch { if (known) return { data: structuredClone(known.data), sha: known.sha }; throw new ApiError(503, "db_unavailable", "The service is temporarily unavailable. Please try again."); }
    if (res.status === 304 && known) return { data: structuredClone(known.data), sha: known.sha };
    if (res.status === 404) return null;
    if (!res.ok) { if (known) return { data: structuredClone(known.data), sha: known.sha }; throw new ApiError(503, "db_unavailable", "The service is temporarily unavailable. Please try again."); } // serve the last good copy if GitHub hiccups
    const j: any = await res.json();
    let text: string;
    if (j.content) text = unb64(j.content);
    else { // files over 1 MB come back without inline content
      const raw = await fetch(this.url(path) + this.q(), { headers: this.headers({ Accept: "application/vnd.github.raw+json" }) });
      if (!raw.ok) throw new ApiError(503, "db_unavailable", "The database is temporarily unavailable.");
      text = await raw.text();
    }
    const data = JSON.parse(text || "{}");
    const etag = res.headers.get("etag");
    if (etag) this.etags.set(path, { etag, data: structuredClone(data), sha: j.sha as string });
    return { data, sha: j.sha as string };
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
      if (res.status === 409 || res.status === 422) { this.etags.delete(this.partPath(p)); return false; } // someone else wrote first: caller re-reads and retries
      if (res.status === 403 || res.status === 429) { const wait = Math.min(4000, Number(res.headers.get("retry-after") || 1) * 1000); await new Promise((r) => setTimeout(r, wait)); return false; } // rate-limited: back off, then retry
      if (!res.ok) throw new ApiError(503, "db_unavailable", "The service is temporarily unavailable. Please try again.");
      const out: any = await res.json().catch(() => null);
      this.etags.delete(this.partPath(p)); if (out?.content?.sha) shas[p] = out.content.sha;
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
  /** Like the real store, a read returns only the parts asked for, so code that touches data outside the parts it loaded fails in tests, not in production. */
  async read(parts: Part[] = ALL_PARTS) {
    const full = structuredClone(this.db) as any, out = emptyDB() as any;
    for (const p of parts) for (const k of PARTS[p]) out[k] = full[k];
    return { db: out as DB, token: `${this.version}|${parts.join(",")}` };
  }
  async write(db: DB, token: string) {
    const [v, list] = token.split("|");
    if (v !== String(this.version)) return false;
    const next = structuredClone(this.db) as any, src = structuredClone(db) as any;
    for (const p of (list ? list.split(",") : []) as Part[]) for (const k of PARTS[p]) next[k] = src[k];
    this.db = next;
    this.version++;
    return true;
  }
}

/** Per-file write queues inside one worker: requests that touch the same file run one after another instead of racing and retrying. */
const queues = new Map<string, Promise<unknown>>();
function serialized<T>(key: string, job: () => Promise<T>): Promise<T> {
  const prev = queues.get(key) || Promise.resolve();
  const next = prev.catch(() => {}).then(job);
  queues.set(key, next);
  next.finally(() => { if (queues.get(key) === next) queues.delete(key); }).catch(() => {});
  return next;
}

/** Read-modify-write with queueing, optimistic locking and exponential backoff with jitter. `fn` must be fast and must not call external services. */
export async function mutate<T>(store: Store, label: string, fn: (db: DB) => T, parts?: Part[]): Promise<T> {
  const key = (parts || ALL_PARTS).slice().sort().join(",");
  return serialized(key, async () => {
    for (let i = 0; i < 12; i++) {
      const { db, token } = await store.read(parts);
      const before = JSON.stringify(db);
      const out = fn(db);
      if (JSON.stringify(db) === before) return out;
      if (await store.write(db, token, label)) return out;
      await new Promise((r) => setTimeout(r, Math.min(2500, 60 * 2 ** i) * (0.5 + Math.random())));
    }
    throw new ApiError(503, "db_busy", "We are handling a lot of requests right now. Please try again in a few seconds.");
  });
}

export async function view<T>(store: Store, fn: (db: DB) => T, parts?: Part[]): Promise<T> {
  const { db } = await store.read(parts);
  return fn(db);
}
