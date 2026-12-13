import { afterEach, describe, expect, it, vi } from "vitest";
import { GitHubStore, GitFiles, MemoryBackend, githubBackend, mutate, view } from "../src/store";
import { createAccount, login, resetWithRecoveryCode, setPassword, changePassword, checkPasswordRules, signToken, readToken } from "../src/accounts";
import { Env } from "../src/types";

const env = { GITHUB_DB_REPO: "o/r", GITHUB_DB_TOKEN: "t", AUTH_SECRET: "x".repeat(32), ADMIN_EMAILS: "boss@example.com", ADMIN_PASSWORD: "Boss-Pass-1", TEST_ACCOUNT_EMAIL: "qa@example.com", TEST_ACCOUNT_PASSWORD: "Qa-Pass-1234" } as Env;

/** Minimal fake of the GitHub Contents API with real sha-based optimistic locking. */
function fakeGitHub(files: Record<string, string>, opts: { denyAll?: boolean } = {}) {
  const shas: Record<string, string> = {};
  let counter = 0;
  const log: string[] = [];
  let gets = 0;
  for (const k of Object.keys(files)) shas[k] = "s" + counter++;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init: any = {}) => {
    if (opts.denyAll) return new Response(JSON.stringify({ message: "Bad credentials" }), { status: 401 });
    const path = String(input).split("/contents/")[1].split("?")[0];
    if (!init.method || init.method === "GET") {
      gets++;
      if (!(path in files)) return new Response("{}", { status: 404 });
      return Response.json({ content: btoa(unescape(encodeURIComponent(files[path]))), sha: shas[path] });
    }
    if (init.method === "DELETE") { delete files[path]; delete shas[path]; log.push("del " + path); return Response.json({}); }
    const b = JSON.parse(init.body);
    if ((shas[path] || undefined) !== b.sha) return new Response("conflict", { status: 409 });
    files[path] = decodeURIComponent(escape(atob(b.content)));
    shas[path] = "s" + counter++;
    log.push(path);
    return Response.json({ content: { sha: shas[path] } });
  }));
  return { files, log, gets: () => gets };
}
afterEach(() => vi.unstubAllGlobals());

describe("per-user database files", () => {
  it("keeps each user in their own folder and writes only what changed", async () => {
    const gh = fakeGitHub({});
    const backend = githubBackend(env);
    await mutate(backend.user("alice"), "add user", (db) => { db.users.alice = { id: "alice", email: "a@x", name: "A" } as any; }, ["users"]);
    expect(gh.log).toEqual(["data/u/alice/users.json"]);
    await mutate(backend.user("bob"), "add user", (db) => { db.users.bob = { id: "bob", email: "b@x", name: "B" } as any; }, ["users"]);
    await mutate(backend.user("alice"), "add resume", (db) => { db.resumes.r = { id: "r", user_id: "alice" }; }, ["resumes"]);
    expect(gh.log).toEqual(["data/u/alice/users.json", "data/u/bob/users.json", "data/u/alice/resumes.json"]);
    await mutate(backend.user("alice"), "noop", () => {}, ["users", "resumes"]);
    expect(gh.log).toHaveLength(3);
    expect(await view(backend.user("bob"), (db) => Object.keys(db.resumes), ["resumes"])).toEqual([]); // bob never sees alice's data
    expect(await view(backend.user("alice"), (db) => [Object.keys(db.users), Object.keys(db.resumes)], ["users", "resumes"])).toEqual([["alice"], ["r"]]);
  });

  it("rejects folder names that could reach other files", () => {
    const backend = new MemoryBackend();
    for (const bad of ["../g", "a/b", "", "x y", "..", "a".repeat(80)]) expect(() => backend.user(bad)).toThrow();
  });

  it("retries when another request wrote the same file first", async () => {
    const gh = fakeGitHub({ "data/g/directory.json": JSON.stringify({ directory: {} }) });
    const files = new GitFiles(env);
    class Racy extends GitHubStore {
      n = 0;
      async read(parts?: any) {
        const r = await super.read(parts);
        if (this.n++ === 0) { const o = new GitHubStore(env, "g", new GitFiles(env)); const r2 = await o.read(["directory"]); r2.db.directory.z = { id: "z" } as any; await o.write(r2.db, r2.token, "other"); } // competing write lands after our read
        return r;
      }
    }
    await mutate(new Racy(env, "g", files), "race", (db) => { db.directory.me = { id: "me" } as any; }, ["directory"]);
    expect(Object.keys(JSON.parse(gh.files["data/g/directory.json"]).directory).sort()).toEqual(["me", "z"]);
  });

  it("loses nothing when many people sign up at once, from several workers", async () => {
    const gh = fakeGitHub({});
    const workers = Array.from({ length: 4 }, () => githubBackend(env)); // 4 separate workers
    await Promise.all(Array.from({ length: 40 }, (_, i) => createAccount(workers[i % 4], env, { name: "User " + i, email: `u${i}@example.com`, password: "Passw0rd!" + i })));
    expect(Object.keys(JSON.parse(gh.files["data/g/directory.json"]).directory)).toHaveLength(40);
    expect(Object.keys(gh.files).filter((f) => /^data\/u\/[^/]+\/users\.json$/.test(f))).toHaveLength(40);
  }, 60000);

  it("tells the site owner when the GitHub token is refused, instead of a vague error", async () => {
    fakeGitHub({}, { denyAll: true });
    await expect(view(githubBackend(env).global, (db) => db.directory, ["directory"])).rejects.toMatchObject({ status: 503, message: expect.stringContaining("GitHub token") });
  });

  it("erases a deleted account's folder", async () => {
    const gh = fakeGitHub({});
    const backend = githubBackend(env);
    await mutate(backend.user("alice"), "x", (db) => { db.users.alice = { id: "alice" } as any; db.resumes.r = { id: "r", user_id: "alice" }; }, ["users", "resumes"]);
    await backend.eraseUser("alice");
    expect(Object.keys(gh.files).filter((f) => f.includes("/u/alice/"))).toEqual([]);
  });
});

describe("accounts without any outside login service", () => {
  const fresh = () => new MemoryBackend();

  it("signs up, logs in, and shows a recovery code only once", async () => {
    const b = fresh();
    const made = await createAccount(b, env, { name: "Asha", email: "Asha@Example.com ", password: "Sunny-day-7" });
    expect(made.recovery_code).toMatch(/^[A-Z2-9]{4}(-[A-Z2-9]{4}){3}$/);
    const raw = JSON.stringify([...b.stores.values()].map((s) => s.db));
    expect(raw).not.toContain("Sunny-day-7"); expect(raw).not.toContain(made.recovery_code); expect(raw).toContain("pbkdf2$");
    const ok = await login(b, env, "asha@example.com", "Sunny-day-7");
    expect(ok.user.name).toBe("Asha");
    expect((await readToken(env, ok.token))?.sub).toBe(made.user.id);
    await expect(login(b, env, "asha@example.com", "wrong-pass-1")).rejects.toMatchObject({ code: "bad_credentials" });
    await expect(login(b, env, "nobody@example.com", "whatever-1")).rejects.toMatchObject({ code: "bad_credentials" }); // same answer, so emails cannot be probed
    await expect(createAccount(b, env, { name: "Other", email: "asha@example.com", password: "Another-pass-1" })).rejects.toMatchObject({ code: "email_taken" });
  });

  it("checks the password rules", () => {
    expect(checkPasswordRules("short1")).toMatch(/8 characters/);
    expect(checkPasswordRules("allletters")).toMatch(/letter and one number/);
    expect(checkPasswordRules("Good-pass-1")).toBe("");
  });

  it("locks the account for a while after repeated wrong passwords", async () => {
    const b = fresh();
    await createAccount(b, env, { name: "Asha", email: "asha@example.com", password: "Sunny-day-7" });
    for (let i = 0; i < 6; i++) await login(b, env, "asha@example.com", "nope-nope-1").catch(() => {});
    await expect(login(b, env, "asha@example.com", "Sunny-day-7")).rejects.toMatchObject({ code: "account_locked" });
  });

  it("recovers a forgotten password with the recovery code, then retires the old code and old logins", async () => {
    const b = fresh();
    const made = await createAccount(b, env, { name: "Asha", email: "asha@example.com", password: "Sunny-day-7" });
    await expect(resetWithRecoveryCode(b, env, "asha@example.com", "AAAA-BBBB-CCCC-DDDD", "Brand-new-9")).rejects.toMatchObject({ code: "bad_recovery" });
    const r = await resetWithRecoveryCode(b, env, "asha@example.com", made.recovery_code.toLowerCase(), "Brand-new-9");
    expect(r.recovery_code).not.toBe(made.recovery_code);
    expect((await login(b, env, "asha@example.com", "Brand-new-9")).user.id).toBe(made.user.id);
    await expect(login(b, env, "asha@example.com", "Sunny-day-7")).rejects.toMatchObject({ code: "bad_credentials" });
    await expect(resetWithRecoveryCode(b, env, "asha@example.com", made.recovery_code, "Third-pass-3")).rejects.toMatchObject({ code: "bad_recovery" }); // the old code is dead
  });

  it("changes the password only with the current one", async () => {
    const b = fresh();
    const made = await createAccount(b, env, { name: "Asha", email: "asha@example.com", password: "Sunny-day-7" });
    await expect(changePassword(b, env, made.user.id, "wrong-1-pass", "Newer-pass-2")).rejects.toMatchObject({ code: "bad_credentials" });
    const r = await changePassword(b, env, made.user.id, "Sunny-day-7", "Newer-pass-2");
    expect(r.token.split(".")).toHaveLength(3);
    expect((await login(b, env, "asha@example.com", "Newer-pass-2")).user.id).toBe(made.user.id);
  });

  it("creates the admin and test accounts only from the owner's secrets, never from the sign-up page", async () => {
    const b = fresh();
    await expect(createAccount(b, env, { name: "Intruder", email: "boss@example.com", password: "Intruder-pass-1" })).rejects.toMatchObject({ code: "email_reserved" });
    await expect(createAccount(b, env, { name: "Intruder", email: "qa@example.com", password: "Intruder-pass-1" })).rejects.toMatchObject({ code: "email_reserved" });
    await expect(login(b, env, "boss@example.com", "Intruder-pass-1")).rejects.toMatchObject({ code: "bad_credentials" });
    const boss = await login(b, env, "boss@example.com", "Boss-Pass-1");
    expect(boss.user.email).toBe("boss@example.com");
    expect((await login(b, env, "qa@example.com", "Qa-Pass-1234")).user.email).toBe("qa@example.com");
    // once the account exists the owner can change the password and the secret no longer works
    await setPassword(b, env, boss.user.id, "Changed-pass-5");
    await expect(login(b, env, "boss@example.com", "Boss-Pass-1")).rejects.toMatchObject({ code: "bad_credentials" });
  });

  it("rejects expired and forged tokens", async () => {
    const t = await signToken(env, { id: "a", email: "a@x.io", name: "A" }, -1);
    expect(await readToken(env, t)).toBeNull();
    expect(await readToken({ ...env, AUTH_SECRET: "y".repeat(32) } as Env, await signToken(env, { id: "a", email: "a@x.io", name: "A" }))).toBeNull();
  });
});
