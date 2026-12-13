import { describe, expect, it } from "vitest";
import { d1Backend, mutate, view } from "../src/store";
import { createAccount, login } from "../src/accounts";
import { D1Like, Env } from "../src/types";

/** A tiny in-memory stand-in for Cloudflare D1 that understands exactly the statements the store uses. */
export function fakeD1(): D1Like & { rows(): number } {
  const parts = new Map<string, { ver: number; chunks: number }>();
  const chunks = new Map<string, string>();
  const run = (sql: string, a: any[]): { results: any[]; changes: number } => {
    if (sql.startsWith("SELECT ver, chunks FROM parts")) { const r = parts.get(`${a[0]}|${a[1]}`); return { results: r ? [r] : [], changes: 0 }; }
    if (sql.startsWith("SELECT data FROM chunks")) {
      const rows = [...chunks.entries()].filter(([k]) => k.startsWith(`${a[0]}|${a[1]}|${a[2]}|`)).map(([k, data]) => ({ idx: Number(k.split("|")[3]), data })).sort((x, y) => x.idx - y.idx);
      return { results: rows.map((r) => ({ data: r.data })), changes: 0 };
    }
    if (sql.startsWith("INSERT OR REPLACE INTO chunks")) { chunks.set(`${a[0]}|${a[1]}|${a[2]}|${a[3]}`, a[4]); return { results: [], changes: 1 }; }
    if (sql.startsWith("INSERT INTO parts")) { const k = `${a[0]}|${a[1]}`; if (parts.has(k)) return { results: [], changes: 0 }; parts.set(k, { ver: a[2], chunks: a[3] }); return { results: [], changes: 1 }; }
    if (sql.startsWith("UPDATE parts")) { const k = `${a[2]}|${a[3]}`; const cur = parts.get(k); if (!cur || cur.ver !== a[4]) return { results: [], changes: 0 }; parts.set(k, { ver: a[0], chunks: a[1] }); return { results: [], changes: 1 }; }
    if (sql.startsWith("DELETE FROM chunks WHERE scope = ? AND part = ? AND ver <")) { for (const k of [...chunks.keys()]) { const [s, p, v] = k.split("|"); if (s === a[0] && p === a[1] && Number(v) < a[2]) chunks.delete(k); } return { results: [], changes: 1 }; }
    if (sql.startsWith("DELETE FROM chunks WHERE scope = ? AND part = ? AND ver =")) { for (const k of [...chunks.keys()]) { const [s, p, v] = k.split("|"); if (s === a[0] && p === a[1] && Number(v) === a[2]) chunks.delete(k); } return { results: [], changes: 1 }; }
    if (sql.startsWith("DELETE FROM chunks WHERE scope = ?")) { for (const k of [...chunks.keys()]) if (k.startsWith(a[0] + "|")) chunks.delete(k); return { results: [], changes: 1 }; }
    if (sql.startsWith("DELETE FROM parts WHERE scope = ?")) { for (const k of [...parts.keys()]) if (k.startsWith(a[0] + "|")) parts.delete(k); return { results: [], changes: 1 }; }
    throw new Error("unexpected SQL in test: " + sql);
  };
  const stmt = (sql: string, a: any[] = []) => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async () => run(sql, a).results[0] ?? null,
    all: async () => ({ results: run(sql, a).results }),
    run: async () => ({ meta: { changes: run(sql, a).changes } }),
    __run: () => run(sql, a),
  });
  return { prepare: (sql: string) => stmt(sql), batch: async (list: any[]) => list.map((s) => { const r = s.__run(); return { results: r.results, meta: { changes: r.changes } }; }), rows: () => chunks.size } as any;
}

const env = { AUTH_SECRET: "x".repeat(32) } as Env;

describe("Cloudflare D1 storage (no API key)", () => {
  it("keeps users apart, writes only what changed and splits big data into pieces", async () => {
    const db = fakeD1(), b = d1Backend(db);
    await mutate(b.user("alice"), "x", (d) => { d.resumes.r = { id: "r", user_id: "alice", text: "x".repeat(1_000_000) }; }, ["resumes"]);
    expect(db.rows()).toBe(3); // 1 MB of text = 3 pieces of at most 400,000 characters
    const back = await view(b.user("alice"), (d) => (d.resumes.r as any).text.length, ["resumes"]);
    expect(back).toBe(1_000_000);
    expect(await view(b.user("bob"), (d) => Object.keys(d.resumes), ["resumes"])).toEqual([]);
    await mutate(b.user("alice"), "small", (d) => { d.resumes.r = { id: "r", text: "short" }; }, ["resumes"]);
    expect(db.rows()).toBe(1); // the previous version's pieces were removed
    await b.eraseUser("alice");
    expect(db.rows()).toBe(0);
  });

  it("loses nothing when many people sign up at once from several workers, and logins still work", async () => {
    const db = fakeD1();
    const workers = Array.from({ length: 4 }, () => d1Backend(db));
    await Promise.all(Array.from({ length: 60 }, (_, i) => createAccount(workers[i % 4], env, { name: "User " + i, email: `d${i}@example.com`, password: "Passw0rd!" + i })));
    expect(Object.keys(await view(workers[0].global, (d) => d.directory, ["directory"]))).toHaveLength(60);
    expect((await login(workers[1], env, "d7@example.com", "Passw0rd!7")).user.name).toBe("User 7");
  }, 60000);
});