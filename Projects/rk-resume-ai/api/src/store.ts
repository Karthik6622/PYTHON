import { ApiError, D1Like, DB, Env, emptyDB } from "./types";

/** The database is split into small JSON files ("parts"). Each user has their own folder (data/u/<user id>/...) and a few shared files live in
 *  data/g/ (the account directory, feedback, payment totals). So a write only ever touches one user's files and users never block each other. */
export type Part = "users" | "billing" | "resumes" | "results" | "drafts" | "interviews" | "feedback" | "directory" | "stats";
export const PARTS: Record<Part, (keyof DB)[]> = {
  users: ["users", "creds"],
  billing: ["orders", "payments", "ledger", "audit"],
  resumes: ["resumes"],
  results: ["analyses", "matches", "naukri", "jds", "jobs", "ai_log"],
  drafts: ["versions", "improve"],
  interviews: ["interviews"],
  feedback: ["feedback"],
  directory: ["directory"],
  stats: ["stats", "webhook_events", "admins"],
};
/** What "everything" means for one user's folder (shared parts are always asked for by name). */
export const ALL_PARTS: Part[] = ["users", "billing", "resumes", "results", "drafts", "interviews"];

/** A Store reads and writes parts of the database with optimistic locking (the token changes on every write). */
export interface Store {
  readonly scope: string;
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

/** The GitHub Contents API calls, shared by every scope: one conditional-request cache and one place that talks to GitHub. */
export class GitFiles {
  constructor(private env: Env) {}
  private url(path: string) { return `https://api.github.com/repos/${this.env.GITHUB_DB_REPO}/contents/${path}`; }
  private q() { return this.env.GITHUB_DB_BRANCH ? `?ref=${encodeURIComponent(this.env.GITHUB_DB_BRANCH)}` : ""; }
  private headers(extra: Record<string, string> = {}) { return { Authorization: `Bearer ${this.env.GITHUB_DB_TOKEN}`, "User-Agent": "resumenova-ai", "X-GitHub-Api-Version": "2022-11-28", Accept: "application/vnd.github+json", ...extra }; }
  dir() { return this.env.GITHUB_DB_DIR || "data"; }

  /** Conditional-request cache: a 304 answer does not count against GitHub's API rate limit, so re-reading an unchanged file is free. */
  private etags = new Map<string, { etag: string; data: any; sha: string }>();

  async get(path: string): Promise<{ data: any; sha: string } | null> {
    const known = this.etags.get(path);
    let res: Response;
    try { res = await fetch(this.url(path) + this.q(), { headers: this.headers(known ? { "If-None-Match": known.etag } : {}) }); }
    catch { if (known) return { data: structuredClone(known.data), sha: known.sha }; throw new ApiError(503, "db_unavailable", "The service is temporarily unavailable. Please try again."); }
    if (res.status === 304 && known) return { data: structuredClone(known.data), sha: known.sha };
    if (res.status === 404) { this.etags.delete(path); return null; }
    if (!res.ok) { if (known) return { data: structuredClone(known.data), sha: known.sha }; throw new ApiError(503, "db_unavailable", res.status === 401 || res.status === 403 ? "The database login was refused. The site owner needs to renew the GitHub token." : "The service is temporarily unavailable. Please try again."); } // serve the last good copy if GitHub hiccups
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
    if (etag) { if (this.etags.size > 300) this.etags.clear(); this.etags.set(path, { etag, data: structuredClone(data), sha: j.sha as string }); }
    return { data, sha: j.sha as string };
  }

  /** Returns the new sha, or null when someone else wrote first (or GitHub asked us to slow down) so the caller re-reads and retries. */
  async put(path: string, text: string, sha: string, message: string): Promise<string | null> {
    const body: Record<string, unknown> = { message: message.slice(0, 120), content: b64(text) };
    if (sha) body.sha = sha;
    if (this.env.GITHUB_DB_BRANCH) body.branch = this.env.GITHUB_DB_BRANCH;
    const res = await fetch(this.url(path), { method: "PUT", headers: this.headers({ "Content-Type": "application/json" }), body: JSON.stringify(body) });
    if (res.status === 409 || res.status === 422) { this.etags.delete(path); return null; }
    if (res.status === 403 || res.status === 429) {
      if (res.status === 403 && !/rate|abuse|secondary/i.test(await res.clone().text().catch(() => ""))) throw new ApiError(503, "db_unavailable", "The database login was refused. The site owner needs to renew the GitHub token.");
      const wait = Math.min(4000, Number(res.headers.get("retry-after") || 1) * 1000); await new Promise((r) => setTimeout(r, wait)); return null; // rate-limited: back off, then retry
    }
    if (res.status === 401) throw new ApiError(503, "db_unavailable", "The database login was refused. The site owner needs to renew the GitHub token.");
    if (!res.ok) throw new ApiError(503, "db_unavailable", "The service is temporarily unavailable. Please try again.");
    const out: any = await res.json().catch(() => null);
    this.etags.delete(path);
    return String(out?.content?.sha || "x");
  }

  async remove(path: string): Promise<void> {
    const cur = await this.get(path);
    if (!cur) return;
    const body: Record<string, unknown> = { message: `delete ${path}`.slice(0, 120), sha: cur.sha };
    if (this.env.GITHUB_DB_BRANCH) body.branch = this.env.GITHUB_DB_BRANCH;
    await fetch(this.url(path), { method: "DELETE", headers: this.headers({ "Content-Type": "application/json" }), body: JSON.stringify(body) });
    this.etags.delete(path);
  }
}

/** One scope of the database in a PRIVATE GitHub repository: data/<scope>/<part>.json, e.g. data/u/<user id>/resumes.json or data/g/directory.json. */
export class GitHubStore implements Store {
  constructor(private env: Env, readonly scope: string, private files: GitFiles = new GitFiles(env)) {}
  private partPath(p: Part) { return `${this.files.dir()}/${this.scope}/${p}.json`; }

  async read(parts: Part[] = ALL_PARTS) {
    const files = await Promise.all(parts.map((p) => this.files.get(this.partPath(p))));
    const db = emptyDB();
    const shas: Record<string, string> = {}, hashes: Record<string, string> = {};
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      const data = files[i]?.data;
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
      const sha = await this.files.put(this.partPath(p), JSON.stringify(slice(db, p), null, 1), shas[p], `${this.scope} ${p}: ${message}`);
      if (sha === null) return false; // someone else wrote first: caller re-reads and retries
      shas[p] = sha;
    }
    return true;
  }

  /** Delete this scope's files (used when an account is deleted). */
  async erase(): Promise<void> { for (const p of Object.keys(PARTS) as Part[]) await this.files.remove(this.partPath(p)); }
}

/** Hands out the store for one scope: one folder per user ("u/<id>") plus the shared folder ("g"). */
export class Backend {
  private cache = new Map<string, Store>();
  constructor(private make: (scope: string) => Store) {}
  scope(name: string): Store {
    let s = this.cache.get(name);
    if (!s) { if (this.cache.size > 200) this.cache.clear(); s = this.make(name); this.cache.set(name, s); }
    return s;
  }
  user(id: string): Store {
    if (!/^[A-Za-z0-9_-]{3,64}$/.test(id)) throw new ApiError(400, "invalid_id", "That is not a valid account id.");
    return this.scope(`u/${id}`);
  }
  get global(): Store { return this.scope("g"); }
  /** Remove one user's whole folder (the account's data). */
  async eraseUser(id: string): Promise<void> {
    const s = this.user(id) as Store & { erase?: () => Promise<void> };
    this.cache.delete(`u/${id}`);
    await s.erase?.();
  }
}
export const githubBackend = (env: Env) => { const files = new GitFiles(env); return new Backend((scope) => new CachedStore(new GitHubStore(env, scope, files))); };
/** In-memory database for tests and local development: one MemoryStore per scope. */
export class MemoryBackend extends Backend {
  readonly stores: Map<string, MemoryStore>;
  constructor(stores = new Map<string, MemoryStore>()) {
    super((scope) => { let s = stores.get(scope); if (!s) { s = new MemoryStore(scope); stores.set(scope, s); } return s; });
    this.stores = stores;
  }
}
export const memoryBackend = () => new MemoryBackend();

/** Short read cache (same isolate only). Any write clears it; conflicts always force a fresh read. */
export class CachedStore implements Store {
  private hits = new Map<string, { at: number; db: DB; token: string }>();
  constructor(private inner: Store, private ttlMs = 2000) {}
  get scope() { return this.inner.scope; }
  async erase() { this.hits.clear(); await (this.inner as any).erase?.(); }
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

/** One scope of the database in Cloudflare D1 (the built-in database): no outside service and no API key.
 *  A part is a JSON document stored as numbered chunks under a version; a write adds the next version's chunks, then flips the version
 *  with a compare-and-swap, so two writers can never overwrite each other (the loser re-reads and retries, like with GitHub). */
const CHUNK_CHARS = 400_000; // D1 rows are limited to 2 MB (UTF-8), so a part is split into pieces
export class D1Store implements Store {
  constructor(private db: D1Like, readonly scope: string) {}

  async read(parts: Part[] = ALL_PARTS) {
    const heads = await this.db.batch(parts.map((p) => this.db.prepare("SELECT ver, chunks FROM parts WHERE scope = ? AND part = ?").bind(this.scope, p)));
    const info = heads.map((h: any) => h.results?.[0] as { ver: number; chunks: number } | undefined);
    const wanted = parts.map((_, i) => i).filter((i) => info[i]);
    const bodies = wanted.length ? await this.db.batch(wanted.map((i) => this.db.prepare("SELECT data FROM chunks WHERE scope = ? AND part = ? AND ver = ? ORDER BY idx").bind(this.scope, parts[i], info[i]!.ver))) : [];
    const db = emptyDB();
    const shas: Record<string, string> = {}, hashes: Record<string, string> = {};
    parts.forEach((p, i) => {
      const at = wanted.indexOf(i);
      const text = at >= 0 ? (bodies[at].results as { data: string }[]).map((r) => r.data).join("") : "";
      const data = text ? JSON.parse(text) : null;
      for (const k of PARTS[p]) if (data && data[k] !== undefined) (db as any)[k] = data[k];
      shas[p] = String(info[i]?.ver ?? 0);
      hashes[p] = fnv(JSON.stringify(slice(db, p)));
    });
    return { db, token: JSON.stringify({ shas, hashes }) };
  }

  async write(db: DB, token: string, _message: string) {
    const { shas, hashes } = JSON.parse(token) as { shas: Record<string, string>; hashes: Record<string, string> };
    for (const p of Object.keys(shas) as Part[]) {
      const text = JSON.stringify(slice(db, p));
      if (fnv(text) === hashes[p]) continue; // unchanged part
      const old = Number(shas[p]), next = old + 1;
      const pieces: string[] = [];
      for (let i = 0; i < text.length; i += CHUNK_CHARS) pieces.push(text.slice(i, i + CHUNK_CHARS));
      await this.db.batch(pieces.map((d, i) => this.db.prepare("INSERT OR REPLACE INTO chunks (scope, part, ver, idx, data) VALUES (?, ?, ?, ?, ?)").bind(this.scope, p, next, i, d)));
      const flip = old === 0
        ? this.db.prepare("INSERT INTO parts (scope, part, ver, chunks) VALUES (?, ?, ?, ?) ON CONFLICT(scope, part) DO NOTHING").bind(this.scope, p, next, pieces.length)
        : this.db.prepare("UPDATE parts SET ver = ?, chunks = ? WHERE scope = ? AND part = ? AND ver = ?").bind(next, pieces.length, this.scope, p, old);
      const done = await flip.run();
      if (!done.meta.changes) { // someone else wrote first: drop our unused pieces; the caller re-reads and retries
        await this.db.prepare("DELETE FROM chunks WHERE scope = ? AND part = ? AND ver = ?").bind(this.scope, p, next).run();
        return false;
      }
      shas[p] = String(next);
      await this.db.prepare("DELETE FROM chunks WHERE scope = ? AND part = ? AND ver < ?").bind(this.scope, p, next).run(); // tidy up the old version
    }
    return true;
  }

  /** Delete this scope's data (used when an account is deleted). */
  async erase(): Promise<void> {
    await this.db.batch([this.db.prepare("DELETE FROM chunks WHERE scope = ?").bind(this.scope), this.db.prepare("DELETE FROM parts WHERE scope = ?").bind(this.scope)]);
  }
}
export const d1Backend = (db: D1Like) => new Backend((scope) => new CachedStore(new D1Store(db, scope)));
/** In-memory store for tests and local development. */
export class MemoryStore implements Store {
  db: DB = emptyDB();
  version = 0;
  constructor(readonly scope = "mem") {}
  async erase() { this.db = emptyDB(); this.version++; }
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
  const key = `${store.scope}|${(parts || ALL_PARTS).slice().sort().join(",")}`;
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
