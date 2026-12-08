import { afterEach, describe, expect, it, vi } from "vitest";
import { GitHubStore, mutate, view } from "../src/store";
import { Env } from "../src/types";

const env = { GITHUB_DB_REPO: "o/r", GITHUB_DB_TOKEN: "t", GITHUB_DB_PATH: "db.json" } as Env;

/** Minimal fake of the GitHub Contents API with real sha-based optimistic locking. */
function fakeGitHub(files: Record<string, string>) {
  const shas: Record<string, string> = {};
  let counter = 0;
  const log: string[] = [];
  for (const k of Object.keys(files)) shas[k] = "s" + counter++;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init: any = {}) => {
    const path = String(input).split("/contents/")[1].split("?")[0];
    if (!init.method || init.method === "GET") {
      if (!(path in files)) return new Response("{}", { status: 404 });
      return Response.json({ content: btoa(unescape(encodeURIComponent(files[path]))), sha: shas[path] });
    }
    const b = JSON.parse(init.body);
    if ((shas[path] || undefined) !== b.sha) return new Response("conflict", { status: 409 });
    files[path] = decodeURIComponent(escape(atob(b.content)));
    shas[path] = "s" + counter++;
    log.push(path);
    return Response.json({ content: { sha: shas[path] } });
  }));
  return { files, log };
}
afterEach(() => vi.unstubAllGlobals());

describe("multi-file database", () => {
  it("writes only the files that changed", async () => {
    const gh = fakeGitHub({});
    const store = new GitHubStore(env);
    await mutate(store, "add user", (db) => { db.users.a = { id: "a", email: "a@x", name: "A" } as any; }, ["users"]);
    expect(gh.log).toEqual(["data/users.json"]);
    await mutate(store, "add resume", (db) => { db.resumes.r = { id: "r", user_id: "a" }; }, ["resumes"]);
    expect(gh.log).toEqual(["data/users.json", "data/resumes.json"]);
    await mutate(store, "noop", () => {}, ["users", "resumes"]);
    expect(gh.log).toHaveLength(2);
    const all = await view(store, (db) => [Object.keys(db.users), Object.keys(db.resumes)]);
    expect(all).toEqual([["a"], ["r"]]);
  });

  it("migrates from the old single db.json without losing anything", async () => {
    const gh = fakeGitHub({ "db.json": JSON.stringify({ users: { u: { id: "u", email: "u@x" } }, resumes: { r: { id: "r", user_id: "u" } }, ledger: [{ ref: "x" }] }) });
    const store = new GitHubStore(env);
    expect(await view(store, (db) => Object.keys(db.users))).toEqual(["u"]);
    await mutate(store, "touch users only", (db) => { db.users.u.name = "New"; }, ["users"]);
    expect(gh.log).toEqual(["data/users.json"]);
    // the other parts still come from the legacy file until they are first written
    expect(await view(store, (db) => [Object.keys(db.resumes), db.ledger.length, db.users.u.name])).toEqual([["r"], 1, "New"]);
  });

  it("retries when another request wrote the same file first", async () => {
    const gh = fakeGitHub({ "data/users.json": JSON.stringify({ users: {} }) });
    class Racy extends GitHubStore {
      n = 0;
      async read(parts?: any) {
        const r = await super.read(parts);
        if (this.n++ === 0) await mutate(new GitHubStore(env), "other", (d) => { d.users.z = { id: "z" } as any; }, ["users"]); // competing write lands after our read
        return r;
      }
    }
    await mutate(new Racy(env), "race", (db) => { db.users.me = { id: "me" } as any; }, ["users"]);
    expect(Object.keys(JSON.parse(gh.files["data/users.json"]).users).sort()).toEqual(["me", "z"]);
  });
});
