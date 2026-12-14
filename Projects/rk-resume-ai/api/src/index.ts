import { ApiError, DB, Env, User, nowIso, uid } from "./types";
import { Backend, Store, d1Backend, githubBackend, memoryBackend, mutate, view } from "./store";
import * as acct from "./accounts";
import * as voice from "./voice";
import * as oauth from "./oauth";
import { SearchOpts, findJob, jobDetail, searchJobs } from "./jobsearch";
import { authenticate, isAdminEmail, isTestAccount } from "./auth";
import * as credits from "./credits";
import * as pay from "./razorpay";
import { AiServices, Structured, applyChanges, cleanStructured } from "./services";
import { atsReportPdf, interviewPdf, naukriText, resumeDocx, resumePdf, TEMPLATES, toDataUrl } from "./docs";
import { buildParsed, cleanFilename, docxPhoto, docxText, looksLikeResume, pdfNotes, pdfText, validateUpload } from "./parse";
import { keywordScore, scoreResume } from "./ats";
import { chatModel, interviewModel, deepModel, ocrImage, requireAiKey, streamChat } from "./ai";
import * as iv from "./interview";
import { ImproveState, Applied, addSkills, applyFree, buildPlan, changedLines, describeFree, scoreFor, scoreOf, stateView } from "./improve";
import { heuristicStructure } from "./structure";

type Ctx = { req: Request; env: Env; store: Store; base: Backend; url: URL; params: Record<string, string>; ip: string; wait?: (p: Promise<unknown>) => void };
type Handler = (c: Ctx) => Promise<unknown>;
const routes: { method: string; re: RegExp; fn: Handler; public?: boolean }[] = [];
const route = (method: string, path: string, fn: Handler, isPublic = false) =>
  routes.push({ method, re: new RegExp("^/api" + path.replace(/:(\w+)/g, "(?<$1>[^/]+)") + "/?$"), fn, public: isPublic });

// ------------------------------------------------------------------ helpers
const buckets = new Map<string, { n: number; reset: number }>();
export const resetLimits = () => buckets.clear();
function limit(key: string, max: number, windowMs = 60_000) {
  const t = Date.now();
  const b = buckets.get(key);
  if (!b || b.reset < t) { if (buckets.size > 5000) buckets.clear(); buckets.set(key, { n: 1, reset: t + windowMs }); return; }
  if (++b.n > max) throw new ApiError(429, "rate_limited", "Too many requests. Please slow down and try again shortly.");
}

const SEC = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Strict-Transport-Security": "max-age=63072000; includeSubDomains" };
const json = (data: unknown, status = 200, extra: Record<string, string> = {}) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json", ...SEC, ...extra } });

async function body<T = any>(c: Ctx, maxBytes = 300_000): Promise<T> {
  const text = await c.req.text();
  if (text.length > maxBytes) throw new ApiError(413, "too_large", "That request is too large.");
  try { return JSON.parse(text || "{}"); } catch { throw new ApiError(400, "bad_json", "The request body is not valid JSON."); }
}

const owned = (table: Record<string, any>, id: string, userId: string, label: string) => {
  const row = table[id];
  if (!row || row.user_id !== userId) throw new ApiError(404, "not_found", `We could not find that ${label}.`); // same answer for missing and foreign ids
  return row;
};
const list = (table: Record<string, any>, userId: string) => Object.values(table).filter((r: any) => r.user_id === userId).sort((a: any, b: any) => (b.created_at || "").localeCompare(a.created_at || ""));

/** The signed-in user. From here on `c.store` is that user's own folder in the database; shared data goes through `c.base`. */
async function currentUser(c: Ctx): Promise<User> {
  const a = await authenticate(c.req, c.env);
  limit(`u:${a.id}`, 240);
  c.store = c.base.user(a.id);
  const rec = await view(c.store, (db) => ({ u: db.users[a.id], ver: db.creds[a.id]?.ver || 0 }), ["users"]);
  if (!rec.u) throw new ApiError(401, "unauthorized", "We could not find your account. Please log in again.");
  if (a.ver !== rec.ver) throw new ApiError(401, "unauthorized", "Your password was changed. Please log in again.");
  return rec.u;
}
const requireAdmin = async (c: Ctx) => {
  const u = await currentUser(c);
  if (!isAdminEmail(c.env, u.email)) throw new ApiError(403, "forbidden", "You do not have access to this area.");
  c.store = c.base.global; // admin pages work on the shared data; one user's folder is opened with c.base.user(id)
  return u;
};
const mePayload = (env: Env, u: User) => ({
  id: u.id, email: u.email, name: u.name, tier: u.tier, plan: credits.PLAN_FOR_TIER[u.tier], credits: credits.effectiveBalance(u), credits_expire_at: u.expires_at,
  free_ats_remaining: u.free_ats, free_applies: u.free_applies ?? 5, free_ai: u.free_ai ?? 8, free_dl: u.free_dl ?? 1, free_interviews: u.free_interviews ?? 1, country: u.country || "", is_admin: isAdminEmail(env, u.email), test_account: isTestAccount(env, u.email),
  features: Object.fromEntries(Object.entries(credits.FEATURES).map(([f, t]) => [f, u.tier >= t])),
});

const resumeOut = (r: any) => ({ id: r.id, filename: r.filename, file_type: r.file_type, size_bytes: r.size_bytes, created_at: r.created_at, pages: r.parsed.pages, sections: Object.keys(r.parsed.sections).filter((k) => k !== "header").sort(), words: r.parsed.text.split(/\s+/).filter(Boolean).length, source: r.source, parse_notes: r.parsed.parse_notes, has_photo: !!r.photo });

const ai = (c: Ctx, log: any[] = []) => new AiServices(c.env, (e) => log.push(e));

// ------------------------------------------------------------------ basics
route("GET", "/health", async () => ({ status: "ok" }), true);

// ------------------------------------------------------------------ accounts (our own sign-in: no outside login service and no email step)
const sessionOut = (u: User, token: string, extra: Record<string, unknown> = {}) => ({ token, user: { id: u.id, email: u.email, name: u.name }, ...extra });
route("GET", "/auth/providers", async (c) => oauth.configured(c.env), true);
route("GET", "/auth/oauth/:provider/start", async (c) => {
  limit(`oauth:${c.ip}`, 30, 600_000);
  const p = c.params.provider as oauth.Provider;
  if (!oauth.PROVIDERS.includes(p) || !oauth.configured(c.env)[p]) return Response.redirect(`${c.url.origin}/login/#error=${encodeURIComponent("That sign-in option is not available right now.")}`, 302);
  const { state, nonce } = await oauth.newState(c.env);
  return new Response(null, { status: 302, headers: { ...SEC, Location: oauth.authorizeUrl(c.env, p, c.url.origin, state), "Set-Cookie": `rn_oauth=${nonce}; Path=/api/auth/oauth; Max-Age=600; HttpOnly; Secure; SameSite=Lax` } });
}, true);
route("GET", "/auth/oauth/:provider/callback", async (c) => {
  const p = c.params.provider as oauth.Provider;
  const fail = (m: string) => new Response(null, { status: 302, headers: { ...SEC, Location: `${c.url.origin}/login/#error=${encodeURIComponent(m)}`, "Set-Cookie": "rn_oauth=; Path=/api/auth/oauth; Max-Age=0; HttpOnly; Secure; SameSite=Lax" } });
  try {
    if (!oauth.PROVIDERS.includes(p) || !oauth.configured(c.env)[p]) return fail("That sign-in option is not available right now.");
    const cookie = /(?:^|;\s*)rn_oauth=([^;]+)/.exec(c.req.headers.get("cookie") || "")?.[1] || "";
    const code = c.url.searchParams.get("code") || "";
    if (c.url.searchParams.get("error") || !code) return fail("Sign-in was cancelled. You can try again or use your email and password.");
    if (!(await oauth.checkState(c.env, c.url.searchParams.get("state") || "", cookie))) return fail("That sign-in link expired. Please try again.");
    const prof = await oauth.profileFromCode(c.env, p, code, c.url.origin);
    const r = await acct.socialLogin(c.base, c.env, prof.email, prof.name);
    return new Response(null, { status: 302, headers: { ...SEC, Location: `${c.url.origin}/login/#sso=${r.token}`, "Set-Cookie": "rn_oauth=; Path=/api/auth/oauth; Max-Age=0; HttpOnly; Secure; SameSite=Lax" } });
  } catch (e) { return fail(e instanceof ApiError ? e.message : "We could not sign you in. Please try again."); }
}, true);route("POST", "/auth/signup", async (c) => {
  limit(`signup:${c.ip}`, 10, 3_600_000);
  const b = await body(c, 5_000);
  const { user, recovery_code } = await acct.createAccount(c.base, c.env, { name: b.name, email: b.email, password: b.password });
  return sessionOut(user, await acct.signToken(c.env, user), { recovery_code }); // a brand-new account is at session version 0
}, true);
route("POST", "/auth/login", async (c) => {
  limit(`login:${c.ip}`, 30, 600_000);
  const b = await body(c, 5_000);
  limit(`loginmail:${acct.normEmail(b.email)}`, 12, 600_000);
  const { user, token } = await acct.login(c.base, c.env, b.email, b.password);
  return sessionOut(user, token);
}, true);
route("POST", "/auth/forgot", async (c) => {
  limit(`forgot:${c.ip}`, 10, 3_600_000);
  const b = await body(c, 5_000);
  const r = await acct.resetWithRecoveryCode(c.base, c.env, b.email, b.recovery_code, b.new_password);
  return sessionOut(r.user, r.token, { recovery_code: r.recovery_code });
}, true);
route("POST", "/auth/get-recovery-code", async (c) => {
  limit(`grc:${c.ip}`, 10, 3_600_000);
  const b = await body(c, 5_000);
  return { recovery_code: await acct.recoveryCodeForCredentials(c.base, c.env, String(b.email || ""), String(b.password || "")) };
}, true);
route("POST", "/auth/password", async (c) => {
  const u = await currentUser(c);
  limit(`pw:${u.id}`, 10, 600_000);
  const b = await body(c, 5_000);
  const r = await acct.changePassword(c.base, c.env, u.id, String(b.current_password || ""), String(b.new_password || ""));
  return { token: r.token, recovery_code: r.recovery_code };
});
route("POST", "/auth/logout-all", async (c) => { const u = await currentUser(c); await acct.logoutEverywhere(c.base, u.id); return { done: true }; });
route("POST", "/auth/recovery-code", async (c) => {
  const u = await currentUser(c);
  limit(`rc:${u.id}`, 10, 600_000);
  const b = await body(c, 5_000);
  return { recovery_code: await acct.renewRecoveryCode(c.base, c.env, u.id, String(b.password || "")) };
});

route("GET", "/me", async (c) => mePayload(c.env, await currentUser(c)));
route("PATCH", "/me", async (c) => {
  const u0 = await currentUser(c);
  const b = await body(c);
  const patch: Partial<User> = {};
  if (b.full_name !== undefined) { const name = String(b.full_name || "").trim().slice(0, 120); if (!name) throw new ApiError(400, "invalid_name", "Please enter your name."); patch.name = name; }
  if (b.country !== undefined) { const cc = String(b.country).toUpperCase(); if (!credits.COUNTRIES.some((x) => x[0] === cc)) throw new ApiError(400, "invalid_country", "Unknown country."); patch.country = cc; }
  const u = await mutate(c.store, "profile", (db) => Object.assign(db.users[u0.id], patch), ["users"]);
  if (patch.name) await acct.syncDirectory(c.base, u);
  return mePayload(c.env, u);
});

route("GET", "/dashboard", async (c) => {
  const u = await currentUser(c);
  return view(c.store, (db) => {
    const mine = (t: Record<string, any>) => list(t, u.id);
    const recent = [
      ...mine(db.analyses).map((a: any) => ({ kind: "ats", label: `ATS analysis — score ${a.score}`, at: a.created_at })),
      ...mine(db.matches).map((m: any) => ({ kind: "match", label: `Job match — ${m.job_title || "role"} (${m.score}%)`, at: m.created_at })),
      ...mine(db.versions).map((v: any) => ({ kind: "resume", label: `Resume draft — ${v.title}`, at: v.created_at })),
      ...mine(db.resumes).map((r: any) => ({ kind: "upload", label: `Uploaded ${r.filename}`, at: r.created_at })),
    ].sort((a, b) => b.at.localeCompare(a.at)).slice(0, 10);
    return { me: mePayload(c.env, db.users[u.id]), counts: { resumes: mine(db.resumes).length, analyses: mine(db.analyses).length, matches: mine(db.matches).length, documents: 0, naukri: mine(db.naukri).length, improved: Object.values<any>(db.improve).filter((x) => x.user_id === u.id && x.applied?.length).length }, recent };
  });
});

// ------------------------------------------------------------------ resumes
async function readUpload(c: Ctx): Promise<any> {
  let file: File | null = null;
  try { const f = (await c.req.formData()).get("file"); if (f && typeof f !== "string") file = f as File; } catch { /* handled below */ }
  if (!file) throw new ApiError(400, "no_file", "Choose a PDF or DOCX file to upload.");
  const data = new Uint8Array(await file.arrayBuffer());
  const name = cleanFilename(file.name);
  const kind = validateUpload(name, file.type, data);
  let text = "", pages = 0, source = "text", photo: string | null = null;
  const notes: string[] = [];
  if (kind === "pdf") { const r = await pdfText(data); text = r.text; pages = r.pages; notes.push(...pdfNotes(data)); }
  else if (kind === "docx") { text = docxText(data); pages = Math.max(1, Math.round(text.split(/\s+/).length / 500)); photo = docxPhoto(data); }
  else { text = await ocrImage(c.env, kind === "png" ? "image/png" : "image/jpeg", data); source = "ocr"; pages = 1; notes.push("Read from an image using OCR. Check the text for mistakes."); }
  const parsed = buildParsed(text, pages, notes);
  if (kind !== "pdf" && kind !== "docx" && parsed.text.replace(/\W/g, "").length < 30) throw new ApiError(400, "no_content", "There is no text to read in this image. Upload a clear photo or scan of your resume, or a PDF/DOCX file.");
  if (parsed.text.length < 50) throw new ApiError(400, "unreadable_file", kind === "pdf" ? "We could not find readable text. If this is a scanned PDF, upload it as a PNG/JPG image or a DOCX." : "We could not find readable text in that file.");
  if (!looksLikeResume(parsed).ok) throw new ApiError(400, "not_a_resume", `"${name}" does not look like a resume. We could not find the basics of a resume (contact details, sections such as Experience, Education or Skills, or job dates). Please upload your resume.`);
  return { filename: name, file_type: kind, size_bytes: data.length, parsed, structured: null, source, photo: photo && photo.length < 400_000 ? photo : null };
}
async function saveResume(c: Ctx, userId: string, f: any, label = "resume uploaded") {
  const row = { id: uid(), user_id: userId, ...f, created_at: nowIso() };
  await mutate(c.store, label, (db) => {
    if (list(db.resumes, userId).length >= 20) throw new ApiError(409, "limit_reached", "You have reached the limit of 20 resumes. Delete one first.");
    db.resumes[row.id] = row;
  }, ["resumes"]);
  return row;
}
route("POST", "/resumes", async (c) => {
  const u = await currentUser(c);
  limit(`up:${u.id}`, 20);
  return resumeOut(await saveResume(c, u.id, await readUpload(c)));
});
route("GET", "/resumes", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.resumes, u.id).map(resumeOut), ["resumes"]); });
route("GET", "/resumes/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const r = owned(db.resumes, c.params.id, u.id, "resume"); return { ...resumeOut(r), text: r.parsed.text, structured: r.structured }; }, ["resumes"]); });
route("GET", "/resumes/:id/download", async (c) => {
  const u = await currentUser(c);
  const r = await view(c.store, (db) => owned(db.resumes, c.params.id, u.id, "resume"), ["resumes"]);
  return { url: toDataUrl(new TextEncoder().encode(r.parsed.text), "text/plain"), filename: r.filename.replace(/\.\w+$/, "") + "-extracted.txt" };
});
const dropResume = (db: DB, id: string) => {
  delete db.resumes[id];
  for (const t of [db.analyses, db.matches, db.naukri, db.improve, db.interviews]) for (const [k, v] of Object.entries<any>(t)) if (v.resume_id === id) delete t[k];
};
route("DELETE", "/resumes/:id", async (c) => { const u = await currentUser(c); await mutate(c.store, "resume deleted", (db) => { owned(db.resumes, c.params.id, u.id, "resume"); dropResume(db, c.params.id); }); return { deleted: true }; });

/** Career profile derived from a resume: target title, a short description and the skills. Used to pre-fill the job finder and the improver.
 *  The AI reading gets 20 seconds; if it is slow or fails, a rule-based reading is used right away so the page never hangs or comes up empty. */
async function structuredFor(c: Ctx, u: User, resumeId: string): Promise<{ resume: any; structured: Structured }> {
  const resume = await view(c.store, (db) => owned(db.resumes, resumeId, u.id, "resume"), ["resumes"]);
  const retryAfter = 10 * 60_000;
  if (resume.structured && (resume.structured_src !== "rules" || Date.now() - (Date.parse(resume.structured_at) || 0) < retryAfter)) return { resume, structured: cleanStructured(resume.structured) };
  limit(`ai:${u.id}`, 12);
  const rules = cleanStructured(heuristicStructure(resume.parsed));
  let structured = rules, src: "ai" | "rules" = "rules";
  try {
    const out = await ai(c).extractStructure(resume.parsed.text, true);
    if (out.experience.length || out.skills.some((g) => g.items.length) || out.summary) { structured = out; src = "ai"; }
  } catch { /* rule-based reading below */ }
  await mutate(c.store, "structure saved", (db) => { const r = db.resumes[resume.id]; if (r) { r.structured = structured; r.structured_src = src; r.structured_at = nowIso(); } }, ["resumes"]);
  return { resume, structured };
}
route("POST", "/resumes/:id/profile", async (c) => {
  const u = await currentUser(c);
  const { structured: s } = await structuredFor(c, u, c.params.id);
  const title = s.experience[0]?.title || s.headline.split(/[|•\-–,]/)[0].trim() || "";
  const skills = [...new Set(s.skills.flatMap((g) => g.items))].slice(0, 40);
  const description = s.summary || s.experience[0]?.bullets.slice(0, 2).join(" ") || "";
  return { title, headline: s.headline, description: description.slice(0, 600), skills, location: s.contact.location, name: s.name };
});

// ------------------------------------------------------------------ AI jobs: charged first, refunded on failure, optional live progress (?stream=1)
type Prog = (pct: number, label: string, jobId?: string) => void;

/** Smoothly advances the progress bar while a slow AI call is running. */
async function ticking<T>(p: Prog, from: number, to: number, label: string, work: Promise<T>): Promise<T> {
  let v = from;
  p(from, label);
  const t = setInterval(() => { v = Math.min(to, v + (to - v) * 0.1 + 0.3); p(Math.round(v), label); }, 700);
  try { return await work; } finally { clearInterval(t); }
}

function respond(c: Ctx, work: (p: Prog) => Promise<any>): Promise<any> | Response {
  if (c.url.searchParams.get("stream") !== "1") return work(() => {});
  const { readable, writable } = new TransformStream();
  const w = writable.getWriter();
  const enc = new TextEncoder();
  const send = (o: unknown) => w.write(enc.encode(JSON.stringify(o) + "\n")).catch(() => {});
  const run = (async () => {
    try {
      await send({ type: "progress", pct: 3, label: "Starting" });
      const job = await work((pct, label, jobId) => { void send({ type: "progress", pct, label, ...(jobId ? { job_id: jobId } : {}) }); });
      await send({ type: "done", job });
    } catch (e) {
      if (e instanceof ApiError) await send({ type: "error", status: e.status, code: e.code, message: e.message, ...e.extra });
      else await send({ type: "error", status: 500, code: "server_error", message: "Something went wrong on our side. Please try again." });
    } finally { await w.close().catch(() => {}); }
  })();
  c.wait?.(run);
  return new Response(readable, { headers: { "Content-Type": "application/x-ndjson", "X-Accel-Buffering": "no", ...SEC } });
}

type Exec = (p: Prog) => Promise<{ result: any; save: (db: DB) => void; refund?: boolean }>;
type Charge = { op?: string; free?: boolean; freeField?: credits.FreeField; amount?: number };
async function runJob(c: Ctx, u: User, kind: string, charge: Charge, exec: Exec, p: Prog) {
  limit(`ai:${u.id}`, 12);
  const id = uid();
  const isFree = !!(charge.free || charge.freeField);
  const takeFree = (db: DB, user: User) => (charge.freeField ? credits.useFreeUnit(db, user, id, charge.freeField) : credits.useFreeAts(db, user, id));
  const giveFree = (db: DB, user: User) => (charge.freeField ? credits.restoreFreeUnit(db, user, id, charge.freeField) : credits.restoreFreeAts(db, user, id));
  await mutate(c.store, `charge ${kind}`, (db) => {
    const user = db.users[u.id];
    if (isFree) takeFree(db, user); else if (charge.op) credits.spend(db, user, charge.op, id, charge.amount);
    db.jobs[id] = { id, user_id: u.id, kind, status: "running", result: null, error: "", created_at: nowIso() };
  });
  p(4, "Starting", id); // lets the browser recover the result by id if the live connection drops
  try {
    const { result, save, refund } = await exec(p);
    p(96, "Saving your results");
    const after = await mutate(c.store, `done ${kind}`, (db) => {
      save(db);
      const { content: _omit, ...slim } = result || {}; // big payloads are returned to the caller, not stored
      db.jobs[id].status = "done"; db.jobs[id].result = slim;
      if (refund) { const user = db.users[u.id]; if (isFree) giveFree(db, user); else credits.restore(db, user, id); }
      const user = db.users[u.id];
      const spent = db.ledger.some((l) => l.user_id === u.id && l.type === "spend" && l.ref === id) && !db.ledger.some((l) => l.user_id === u.id && l.type === "restore" && l.ref === id);
      return { charged: spent ? charge.amount ?? credits.COSTS[charge.op || ""] ?? 0 : 0, credits_left: credits.effectiveBalance(user), free_ats_left: user.free_ats };
    });
    p(100, "Done");
    return { id, kind, status: "done", result, error: "", ...after };
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : "The AI service could not complete this request.";
    await mutate(c.store, `failed ${kind}`, (db) => {
      const user = db.users[u.id];
      if (isFree) giveFree(db, user); else credits.restore(db, user, id);
      db.jobs[id].status = "failed"; db.jobs[id].error = msg;
      db.ai_log.push({ at: nowIso(), operation: kind, model: "ai", error: String((e as Error)?.message || e).slice(0, 200) });
      db.ai_log = db.ai_log.slice(-500);
    }).catch(() => {});
    throw e instanceof ApiError ? e : new ApiError(502, "ai_failed", msg);
  }
}

const saveJd = (db: DB, userId: string, text: string, title: string) => { const id = uid(); db.jds[id] = { id, user_id: userId, title: title.slice(0, 160), text: text.slice(0, 20000), requirements: null, created_at: nowIso() }; return id; };

/** Advice written by rules, used when the AI is unavailable or the user is out of free AI reviews. The score itself is always rule-based. */
const RULES: [RegExp, string, string, string, string][] = [
  [/quantified/i, "Impact", "Numbers make achievements believable and memorable.", "Add a real figure (%, time saved, volume) to your 2-3 strongest bullets.", "Reduced [task] time by [X]% by [action]"],
  [/summary/i, "Summary", "A summary is the first thing recruiters and ATS read.", "Add a 3-4 line summary: role, years of experience, strongest skills and one result.", "[Role] with [N] years of experience in [skills], known for [result]."],
  [/skills section/i, "Skills", "ATS matches your skills list against the job post.", "List 8+ relevant tools and technologies under a clear 'Skills' heading.", ""],
  [/action verbs/i, "Wording", "Strong verbs show ownership.", "Start every bullet with a verb such as Built, Automated, Led, Reduced.", ""],
  [/bullet/i, "Formatting", "Bullets are easier to scan than paragraphs.", "Use bullets for achievements under each role.", ""],
  [/email|phone/i, "Contact", "Recruiters must be able to reach you.", "Add a professional email and a phone number in the header.", ""],
  [/link/i, "Links", "A LinkedIn or GitHub link adds credibility.", "Add your LinkedIn, GitHub or portfolio URL to the header.", ""],
  [/dates/i, "Dates", "ATS builds your timeline from dates.", "Give month and year for every role and degree.", ""],
  [/weak phrases/i, "Wording", "Phrases like 'responsible for' hide your impact.", "Replace them with what you actually achieved.", ""],
  [/Education/i, "Structure", "Education is a standard ATS section.", "Add an 'Education' heading with degree, institute and year.", ""],
  [/Experience or Projects/i, "Structure", "ATS needs a work history or projects section.", "Add an 'Experience' or 'Projects' heading.", ""],
];
function ruleAdvice(report: any) {
  const failed = Object.values<any>(report.categories).flatMap((cat) => cat.checks.filter((k: any) => !k.passed));
  const recs = failed.slice(0, 8).map((k: any) => {
    const r = RULES.find((x) => x[0].test(k.check));
    return { area: r?.[1] || "Improvement", severity: k.max >= 6 ? "high" : k.max >= 4 ? "medium" : "low", issue: k.check, why: r?.[2] || "This check affects how ATS systems read your resume.", how: r?.[3] || "Review this item and update your resume.", suggested_wording: r?.[4] || "" };
  });
  return { strengths: [], issues: failed.map((k: any) => k.check).slice(0, 8), recommendations: recs, keyword_suggestions: [] };
}

route("POST", "/jobs/ats", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const jd = String(b.job_description || "").trim().slice(0, 20000);
  const jobTitle = String(b.job_title || "").trim().slice(0, 160);
  const targeted = jd.length > 0 || jobTitle.length >= 2; // a job title alone is enough: the AI infers the usual requirements for that role
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"), ["resumes"]);
  if (targeted) credits.requireFeature(u, "ats_detailed");
  // free users: 2 AI-reviewed checks, then an instant rule-based score (always free); paid users: 1 credit per AI-reviewed check
  const mode: "free" | "rules" | "paid" = u.tier === 0 ? (u.free_ats > 0 ? "free" : "rules") : "paid";
  return respond(c, (p) => runJob(c, u, "ats", mode === "free" ? { free: true } : mode === "paid" ? { op: "ats_detailed" } : {}, async (p) => {
    const svc = ai(c);
    p(10, "Reading your resume");
    const req = targeted ? await ticking(p, 14, 28, jd.length >= 40 ? "Understanding the job description" : `Working out what ${jobTitle} roles ask for`, jd.length >= 40 ? svc.extractRequirements(jd, jobTitle) : svc.typicalRequirements(jobTitle || jd, jobTitle ? jd : "")) : undefined;
    p(32, "Scoring structure, contact details and dates");
    const report: any = scoreResume(resume.parsed, req);
    if (req) report.general_score = scoreResume(resume.parsed).score;
    if (req) { report.job_title = jobTitle || req.title || ""; report.requirements = req; report.job_description = jd.slice(0, 12000); }
    p(44, "Checking keywords and wording strength");
    let advice: any, aiUsed = false;
    if (mode === "rules") advice = ruleAdvice(report);
    else {
      try { advice = await ticking(p, 50, 90, "Reviewing wording, impact and gaps", svc.advice(resume.parsed.text, report)); aiUsed = true; }
      catch { advice = ruleAdvice(report); }
    }
    if (mode === "free") advice.recommendations = advice.recommendations.slice(0, 4);
    const aid = uid();
    return {
      result: { analysis_id: aid, score: report.score, ai: aiUsed },
      refund: mode !== "rules" && !aiUsed, // the AI part failed: score and rule-based tips are still delivered, but nothing is charged
      save: (db) => { db.analyses[aid] = { id: aid, user_id: u.id, resume_id: resume.id, mode: mode === "paid" ? "detailed" : "basic", score: report.score, report, advice, ai: aiUsed, created_at: nowIso() }; },
    };
  }, p));
});

route("POST", "/jobs/match", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "job_match");
  const b = await body(c);
  let jd = String(b.job_description || "").trim();
  let title = String(b.job_title || "").slice(0, 160);
  if (b.job_id) { // Job Radar: judge the fit against the job's FULL description, not a short snippet
    const job = await jobFor(c, u, String(b.job_id));
    const d = job ? await jobDetail(job.id, []) : null;
    if (d) { jd = `${d.job.title} at ${d.job.company}\n${d.description}`.slice(0, 12000); title = title || d.job.title; }
  }
  if (jd.length < 40) throw new ApiError(400, "jd_too_short", "Paste the full job description (at least 40 characters).");
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"), ["resumes"]);
  const listing = Math.max(0, Math.min(99, Math.round(Number(b.list_match) || 0)));
  return respond(c, (p) => runJob(c, u, "match", { op: "job_match" }, async (p) => {
    const svc = ai(c);
    p(10, "Reading the job requirements");
    const req = await ticking(p, 12, 45, "Extracting required skills", svc.extractRequirements(jd, title));
    const [, , detail] = keywordScore(req, resume.parsed.text);
    const wr = req.required_skills.length * 3 + [...req.preferred_skills, ...req.tools].length;
    const reqScore = wr ? Math.round((100 * detail.weighted_got) / wr) : 0;
    const score = !listing ? reqScore : wr ? Math.round((reqScore + listing) / 2) : listing; // stays consistent with the match % shown on the listing
    p(50, "Comparing with your resume");
    const insight = await ticking(p, 55, 92, "Assessing your fit for the role", svc.matchInsight(resume.parsed.text, req, detail));
    const mid = uid();
    const result = {
      requirements: req, existing_skills: detail.matching, unverified_skills: [...detail.missing_required, ...detail.missing_preferred], missing_required: detail.missing_required, required_coverage: detail.required_coverage, insight,
      parts: { listing, requirements: reqScore, matched: detail.matching.length, asked: detail.matching.length + detail.missing_required.length + detail.missing_preferred.length },
      note: "Existing skills are supported by your resume. Unverified skills appear in the job description but are not established by your resume and will never be added automatically.",
    };
    return { result: { match_id: mid, score }, save: (db) => { db.matches[mid] = { id: mid, user_id: u.id, resume_id: resume.id, job_title: title || req.title, score, result, created_at: nowIso() }; } };
  }, p));
});

route("POST", "/jobs/optimize", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "optimize");
  const b = await body(c);
  const template = String(b.template || "classic_ats");
  if (!TEMPLATES[template]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"), ["resumes"]);
  const confirmed = (Array.isArray(b.confirmed_facts) ? b.confirmed_facts : []).map((x: any) => String(x).trim().slice(0, 300)).filter(Boolean).slice(0, 20);
  const jd = String(b.job_description || "").trim().slice(0, 20000);
  return respond(c, (p) => runJob(c, u, "optimize", { op: "optimize" }, async (p) => {
    const svc = ai(c);
    p(8, "Reading your resume");
    const structured: Structured = resume.structured ? cleanStructured(resume.structured) : await ticking(p, 10, 30, "Structuring your resume", svc.extractStructure(resume.parsed.text));
    const out = await ticking(p, 32, 92, "Rewriting your bullets and checking every fact", svc.optimize(structured, jd, String(b.job_title || ""), confirmed));
    const vid = uid();
    const content = { ...out.optimized, _review: { original: structured, changes: out.changes, questions: out.questions, dropped_unverified: out.dropped_unverified, confirmed } };
    return {
      result: { version_id: vid, changes: out.changes.length, questions: out.questions },
      save: (db) => {
        db.resumes[resume.id] && (db.resumes[resume.id].structured = structured);
        db.versions[vid] = { id: vid, user_id: u.id, resume_id: resume.id, title: `${structured.name || "Resume"} - optimized`, template, content, kind: "optimized", version_no: 1, history: [], created_at: nowIso(), updated_at: nowIso() };
      },
    };
  }, p));
});

const naukriOptions = (o: any = {}) => {
  const n = (v: any, d: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, Number(v) || d));
  return {
    role: String(o.role || "").slice(0, 120), experience: String(o.experience || "").slice(0, 40), technologies: String(o.technologies || "").slice(0, 300), industry: String(o.industry || "").slice(0, 120), location: String(o.location || "").slice(0, 120),
    focus: ["ai", "qa", "python", "balanced"].includes(o.focus) ? o.focus : "balanced",
    limits: { headline: n(o.headline_limit, 120, 30, 250), summary: n(o.summary_limit, 1000, 100, 4000), role_desc: n(o.role_desc_limit, 250, 60, 250), key_skills: n(o.key_skills, 30, 5, 50) },
  };
};
const okPhoto = (p: any) => (typeof p === "string" && /^data:image\/(png|jpeg|webp);base64,/.test(p) && p.length < 420_000 ? p : null);

route("POST", "/jobs/naukri", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "naukri");
  const b = await body(c);
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"), ["resumes"]);
  const options = naukriOptions(b.options);
  const existingId = b.mode === "update" && b.existing_id ? String(b.existing_id) : "";
  if (existingId) await view(c.store, (db) => owned(db.naukri, existingId, u.id, "profile"), ["results"]);
  return respond(c, (p) => runJob(c, u, "naukri", { op: "naukri" }, async (p) => {
    p(8, "Reading your resume");
    const fallback = cleanStructured(resume.structured || heuristicStructure(resume.parsed));
    const { sections, filled } = await ticking(p, 12, 92, "Writing headline, summary, employment and skills", ai(c).naukri(resume.parsed.text, options, undefined, fallback));
    const contact = resume.parsed.contact || {};
    const basics = { ...(sections.basics || {}), email: sections.basics?.email || contact.email || "", phone: sections.basics?.phone || contact.phone || "" };
    const nid = existingId || uid();
    return {
      result: { naukri_id: nid, updated: !!existingId, partial: filled > 0 },
      save: (db) => {
        const prev = db.naukri[nid];
        db.naukri[nid] = { id: nid, user_id: u.id, resume_id: resume.id, options, sections, basics, photo: prev?.photo ?? okPhoto(resume.photo), created_at: prev?.created_at || nowIso(), updated_at: nowIso() };
      },
    };
  }, p));
});

route("GET", "/jobs/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const j = owned(db.jobs, c.params.id, u.id, "job"); return { id: j.id, kind: j.kind, status: j.status, result: j.status === "done" ? j.result : null, error: j.status === "failed" ? j.error : "" }; }, ["results"]); });

// ------------------------------------------------------------------ job radar (live listings)
const radarOpts = (u: User, sp: URLSearchParams): SearchOpts => ({ q: (sp.get("q") || "").trim(), location: sp.get("location") || "", country: (sp.get("country") || u.country || "").toUpperCase(), remote: sp.get("remote") === "only" || sp.get("remote") === "1" ? "only" : sp.get("remote") === "no" ? "no" : "", days: Number(sp.get("days")) || 0, source: sp.get("source") || "", skills: (sp.get("skills") || "").split(",").map((s) => s.trim()).filter(Boolean) });
route("GET", "/radar/search", async (c) => {
  const u = await currentUser(c);
  limit(`radar:${u.id}`, 40);
  const o = radarOpts(u, c.url.searchParams);
  if (o.q.length < 2) throw new ApiError(400, "query_required", "Enter a job title to search.");
  const res = await searchJobs(c.env, o);
  const unlocked = await view(c.store, (db) => new Set(db.ledger.filter((l) => l.user_id === u.id && l.type === "apply").map((l) => l.ref)), ["billing"]);
  return { jobs: res.jobs.map(({ url, ...j }) => ({ ...j, unlocked: unlocked.has(j.id), url: unlocked.has(j.id) ? url : undefined })), sources: res.sources, failed: res.failed, cities: res.cities, total: res.total, local: res.local, widened: res.widened, country: o.country, free_applies: u.free_applies ?? 5, fetched_at: nowIso() };
});
/** Listings live in this server's memory; if another server handled the search, quietly rebuild them from the same search. */
async function jobFor(c: Ctx, u: User, id: string) {
  let job = findJob(id);
  if (!job) { const o = radarOpts(u, c.url.searchParams); if (o.q.length >= 2) { await searchJobs(c.env, o); job = findJob(id); } }
  return job;
}
route("GET", "/radar/job", async (c) => {
  const u = await currentUser(c);
  limit(`radarjob:${u.id}`, 60);
  const id = c.url.searchParams.get("id") || "";
  if (!(await jobFor(c, u, id))) throw new ApiError(404, "job_expired", "That listing is no longer available. Search again to refresh the results.");
  const d = await jobDetail(id, (c.url.searchParams.get("skills") || "").split(",").map((s) => s.trim()).filter(Boolean));
  if (!d) throw new ApiError(404, "job_expired", "That listing is no longer available. Search again to refresh the results.");
  return d;
});
route("POST", "/radar/unlock", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const job = await jobFor(c, u, String(b.id || ""));
  if (!job) throw new ApiError(404, "job_expired", "That listing expired from our cache. Search again to refresh the results.");
  return mutate(c.store, "apply unlocked", (db) => {
    const user = db.users[u.id];
    if (db.ledger.some((l) => l.user_id === u.id && l.type === "apply" && l.ref === job.id)) return { url: job.url, free_applies: user.free_applies ?? 5, charged: false };
    user.free_applies ??= 5;
    let charged = false;
    if (user.free_applies <= 0) { credits.spend(db, user, "apply_pack", `pack:${uid()}`); user.free_applies += 5; charged = true; } // 1 credit = 5 more applies
    user.free_applies -= 1;
    db.ledger.push({ id: uid(), user_id: u.id, type: "apply", change: 0, ref: job.id, balance_after: user.balance, at: nowIso() });
    return { url: job.url, free_applies: user.free_applies, charged };
  });
});

// ------------------------------------------------------------------ builder AI
route("POST", "/ai/suggest", async (c) => {
  const u = await currentUser(c);
  limit(`ai:${u.id}`, 20);
  const b = await body(c);
  const kind = String(b.kind || "improve");
  if (!["summary", "bullets", "improve", "skills", "headline", "tailor", "grammar", "field"].includes(kind)) throw new ApiError(400, "invalid_kind", "Unknown AI action.");
  if (kind === "field" && String(b.text || "").trim().length < 3) throw new ApiError(400, "empty_text", "Type something first, then AI can improve it.");
  await mutate(c.store, "ai assist", (db) => {
    const user = db.users[u.id];
    if (user.tier >= 1) return; // paid plans: unlimited assists (rate-limited)
    user.free_ai ??= 8;
    if (user.free_ai <= 0) throw new ApiError(402, "upgrade_required", "You have used your free AI writing assists. Upgrade for unlimited AI help in the builder.", { required_plan: "starter" });
    user.free_ai -= 1;
  }, ["users"]);
  return ai(c).suggest(kind, { text: String(b.text || "").slice(0, 4000), role: String(b.role || "").slice(0, 160), company: String(b.company || "").slice(0, 160), skills: Array.isArray(b.skills) ? b.skills.map((s: any) => String(s).slice(0, 60)).slice(0, 40) : [], resume: b.resume && typeof b.resume === "object" ? JSON.stringify(cleanStructured(b.resume)).slice(0, 6000) : "", jd: String(b.jd || "").slice(0, 6000) });
});


// ------------------------------------------------------------------ results
route("GET", "/analyses", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.analyses, u.id).slice(0, 50).map((a: any) => ({ id: a.id, resume_id: a.resume_id, score: a.score, mode: a.mode, kind: a.report?.mode === "job_specific" ? "job" : "general", job_title: a.report?.job_title || "", created_at: a.created_at }))); });
route("GET", "/analyses/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const a = owned(db.analyses, c.params.id, u.id, "analysis"); return { id: a.id, resume_id: a.resume_id, mode: a.mode, kind: a.report?.mode === "job_specific" ? "job" : "general", score: a.score, report: a.report, advice: a.advice, created_at: a.created_at }; }); });

const download = async (c: Ctx, u: User, feature: string, filename: string, bytes: Uint8Array, mime: string, charge?: { amount: number; ref: string }) => {
  let charged = 0;
  await mutate(c.store, "download", (db) => {
    const user = db.users[u.id];
    if (user.tier === 0 && feature === "download_pdf" && (user.free_dl ?? 1) > 0) user.free_dl = (user.free_dl ?? 1) - 1; // every account gets one free PDF
    else credits.requireFeature(user, feature);
    if (user.tier === 1 && db.ledger.filter((l) => l.user_id === u.id && l.type === "download").length >= 5) throw new ApiError(402, "upgrade_required", "The Starter plan includes 5 downloads. Upgrade to Professional for unlimited downloads.", { required_plan: "professional" });
    if (charge?.amount && !db.ledger.some((l) => l.user_id === u.id && l.type === "spend" && l.ref === charge.ref)) charged = credits.spend(db, user, "template", charge.ref, charge.amount); // once per resume + template
    db.ledger.push({ id: uid(), user_id: u.id, type: "download", change: 0, ref: filename, balance_after: user.balance, at: nowIso() });
  });
  return { id: uid(), filename, url: toDataUrl(bytes, mime), charged };
};

route("POST", "/analyses/:id/report", async (c) => {
  const u = await currentUser(c);
  const a = await view(c.store, (db) => owned(db.analyses, c.params.id, u.id, "analysis"));
  return download(c, u, "download_pdf", `ATS-report-${a.score}.pdf`, await atsReportPdf(a.report, a.advice, a.score), "application/pdf");
});

route("GET", "/matches", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.matches, u.id).slice(0, 50).map((m: any) => ({ id: m.id, resume_id: m.resume_id, score: m.score, created_at: m.created_at }))); });
route("GET", "/matches/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const m = owned(db.matches, c.params.id, u.id, "match"); return { id: m.id, score: m.score, result: m.result, job_title: m.job_title, created_at: m.created_at }; }); });

route("GET", "/naukri", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.naukri, u.id).slice(0, 30).map((n: any) => ({ id: n.id, resume_id: n.resume_id, name: n.basics?.name || "", headline: n.sections?.resume_headline || "", created_at: n.created_at, updated_at: n.updated_at || n.created_at }))); });
route("GET", "/naukri/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const n = owned(db.naukri, c.params.id, u.id, "profile"); return { id: n.id, resume_id: n.resume_id, options: n.options, sections: n.sections, basics: n.basics || {}, photo: n.photo || null, created_at: n.created_at, updated_at: n.updated_at || n.created_at }; }); });
route("PUT", "/naukri/:id", async (c) => {
  const u = await currentUser(c);
  const b = await body(c, 700_000);
  if (!b.sections || typeof b.sections !== "object") throw new ApiError(400, "invalid", "Nothing to save.");
  await mutate(c.store, "naukri edit", (db) => {
    const n = owned(db.naukri, c.params.id, u.id, "profile");
    n.sections = b.sections;
    if (b.basics && typeof b.basics === "object") n.basics = Object.fromEntries(Object.entries(b.basics).map(([k, v]) => [k.slice(0, 40), String(v).slice(0, 200)]));
    if (b.photo !== undefined) n.photo = b.photo === null ? null : okPhoto(b.photo);
    n.updated_at = nowIso();
  });
  return { saved: true };
});
route("POST", "/naukri/:id/regenerate", async (c) => {
  const u = await currentUser(c);
  limit(`ai:${u.id}`, 12);
  credits.requireFeature(u, "naukri");
  const b = await body(c);
  const section = String(b.section || "");
  const { n, text } = await view(c.store, (db) => { const n = owned(db.naukri, c.params.id, u.id, "profile"); const r = db.resumes[n.resume_id]; return { n, text: r?.parsed.text || "" }; });
  if (!(section in n.sections)) throw new ApiError(400, "invalid_section", "Unknown section.");
  if (!text) throw new ApiError(409, "resume_missing", "The source resume was deleted.");
  const out = (await ai(c).naukri(text, n.options, section)).sections;
  await mutate(c.store, "naukri regen", (db) => { owned(db.naukri, c.params.id, u.id, "profile").sections[section] = out[section]; });
  return { section, value: out[section] };
});
route("POST", "/naukri/:id/download", async (c) => {
  const u = await currentUser(c);
  const n = await view(c.store, (db) => owned(db.naukri, c.params.id, u.id, "profile"));
  return download(c, u, "naukri", "naukri-profile.txt", new TextEncoder().encode(naukriText(n.sections)), "text/plain");
});

// ------------------------------------------------------------------ resume drafts (builder + optimizer)
const publicContent = (c: any) => Object.fromEntries(Object.entries(c || {}).filter(([k]) => !k.startsWith("_")));
const versionOut = (v: any, full = false) => ({ id: v.id, title: v.title, template: v.template, kind: v.kind, resume_id: v.resume_id, version_no: v.version_no, updated_at: v.updated_at, created_at: v.created_at, ...(full ? { content: publicContent(v.content), review: v.content?._review ?? null } : {}) });

route("GET", "/versions", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.versions, u.id).slice(0, 100).map((v) => versionOut(v))); });
route("GET", "/versions/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => versionOut(owned(db.versions, c.params.id, u.id, "resume draft"), true)); });
route("POST", "/versions", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  if (!TEMPLATES[b.template || "classic_ats"]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  return mutate(c.store, "draft created", (db) => {
    if (list(db.versions, u.id).length >= 50) throw new ApiError(409, "limit_reached", "You have reached the limit of saved resumes. Delete one first.");
    const id = uid();
    return versionOut(db.versions[id] = { id, user_id: u.id, resume_id: null, title: String(b.title || "Untitled resume").trim().slice(0, 160) || "Untitled resume", template: b.template || "classic_ats", content: cleanStructured(b.content), kind: "builder", version_no: 1, history: [], created_at: nowIso(), updated_at: nowIso() }, true);
  });
});
route("PUT", "/versions/:id", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  if (!TEMPLATES[b.template || "classic_ats"]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  const content = cleanStructured(b.content);
  return mutate(c.store, "draft saved", (db) => {
    const v = owned(db.versions, c.params.id, u.id, "resume draft");
    if (db.users[u.id].tier >= 3 && JSON.stringify(publicContent(v.content)) !== JSON.stringify(content)) { v.history = [{ at: v.updated_at, version_no: v.version_no, content: publicContent(v.content) }, ...(v.history || [])].slice(0, 20); v.version_no += 1; }
    const keep = v.content?._review ? { _review: v.content._review } : {};
    v.content = { ...content, ...keep }; v.title = String(b.title || v.title).trim().slice(0, 160) || v.title; v.template = b.template || v.template; v.updated_at = nowIso();
    return versionOut(v, true);
  });
});
route("GET", "/versions/:id/history", async (c) => { const u = await currentUser(c); credits.requireFeature(u, "version_history"); return view(c.store, (db) => owned(db.versions, c.params.id, u.id, "resume draft").history || []); });
route("DELETE", "/versions/:id", async (c) => { const u = await currentUser(c); await mutate(c.store, "draft deleted", (db) => { owned(db.versions, c.params.id, u.id, "resume draft"); delete db.versions[c.params.id]; }); return { deleted: true }; });
route("POST", "/versions/:id/apply", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "optimize");
  const b = await body(c);
  return mutate(c.store, "changes applied", (db) => {
    const v = owned(db.versions, c.params.id, u.id, "optimized resume");
    const review = v.content?._review;
    if (!review) throw new ApiError(400, "nothing_to_review", "This resume has no pending changes.");
    const final = applyChanges(review.original, review.changes, (b.accepted || []).map(String), b.edits && typeof b.edits === "object" ? b.edits : {});
    const id = uid();
    return versionOut(db.versions[id] = { id, user_id: u.id, resume_id: v.resume_id, title: String(b.title || "").trim().slice(0, 160) || v.title.replace("optimized", "final"), template: v.template, content: final, kind: "final", version_no: 1, history: [], created_at: nowIso(), updated_at: nowIso() }, true);
  });
});

route("POST", "/writing", async (c) => {
  const u = await currentUser(c);
  limit(`ai:${u.id}`, 12);
  credits.requireFeature(u, "builder_ai");
  const b = await body(c);
  const text = String(b.text || "").trim();
  if (text.length < 3 || text.length > 6000) throw new ApiError(400, "invalid", "Enter between 3 and 6000 characters.");
  const kind = ["grammar", "improve", "summary"].includes(b.kind) ? b.kind : "improve";
  return ai(c).writing(text, kind, String(b.context || "").slice(0, 8000));
});

route("GET", "/templates", async (c) => { const u = await currentUser(c); return Object.entries(TEMPLATES).map(([id, t]) => ({ id, name: t.name, premium: t.premium, description: t.desc, category: t.category, accent: t.accent, serif: t.font === "serif", ats: t.ats, two_column: !!t.sidebar, credits: t.credits || 0, locked: t.premium && u.tier < credits.FEATURES.premium_templates })); });

// draft helpers: build from an uploaded resume, and a free instant ATS meter for the builder
route("POST", "/versions/from-resume", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const tpl = String(b.template || "classic_ats");
  if (!TEMPLATES[tpl]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  const { structured } = await structuredFor(c, u, String(b.resume_id || ""));
  return mutate(c.store, "draft from resume", (db) => {
    if (list(db.versions, u.id).length >= 50) throw new ApiError(409, "limit_reached", "You have reached the limit of saved resumes. Delete one first.");
    const id = uid();
    return versionOut(db.versions[id] = { id, user_id: u.id, resume_id: String(b.resume_id), title: `${structured.name || "My resume"} - draft`, template: tpl, content: structured, kind: "builder", version_no: 1, history: [], created_at: nowIso(), updated_at: nowIso() }, true);
  });
});
// ------------------------------------------------------------------ resume improver
route("POST", "/improve/plan", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const jd = String(b.job_description || "").trim().slice(0, 12000);
  const st = await loadSession(c, u, String(b.resume_id || ""), !!b.reset, String(b.analysis_id || ""));
  return { ...stateView(st, hasJdFor(st, jd)), filename: st.filename, has_photo: st.has_photo };
});

const hasJdFor = (st: ImproveState, jd: string) => jd.length >= 15 || !!st.req;
const jdFor = (st: ImproveState, jd: string) => jd || st.jd || "";

/** The saved improvement session for a resume (created on first visit, so applied work survives leaving the page).
 *  With an analysis id it is a JOB-SPECIFIC session: the score is measured against that job's requirements and kept apart from the general one. */
async function loadSession(c: Ctx, u: User, resumeId: string, reset: boolean, analysisId = ""): Promise<ImproveState & { filename: string; has_photo: boolean }> {
  const { resume, structured } = await structuredFor(c, u, resumeId);
  const job = analysisId ? await view(c.store, (db) => owned(db.analyses, analysisId, u.id, "analysis"), ["results"]) : null;
  if (job && (job.resume_id !== resume.id || !job.report?.requirements)) throw new ApiError(400, "not_job_analysis", "Run the job match check for this resume first.");
  const key = job ? `${u.id}:${resume.id}:job:${job.id}` : `${u.id}:${resume.id}`;
  let st: ImproveState | undefined = reset ? undefined : await view(c.store, (db) => db.improve[key], ["drafts"]);
  if (st && st.raw0 === undefined) st = undefined; // sessions from the old points model are restarted so the score is measured honestly
  if (!st) {
    const req = job?.report?.requirements;
    const last = job || await view(c.store, (db) => Object.values<any>(db.analyses).filter((a) => a.user_id === u.id && a.resume_id === resume.id && a.report?.mode !== "job_specific").sort((x, y) => String(y.created_at).localeCompare(String(x.created_at)))[0], ["results"]);
    const raw0 = scoreOf(structured, req).score;
    const fresh: ImproveState = { id: key, user_id: u.id, resume_id: resume.id, base: last ? last.score : raw0, raw0, content: structured, applied: [], history: [], jd: job?.report?.job_description || "", updated_at: nowIso(), ...(job ? { req, job_title: job.report.job_title || req.title || "", analysis_id: job.id } : {}) };
    await mutate(c.store, "improve session", (db) => { db.improve[key] = fresh; }, ["drafts"]);
    st = fresh;
  }
  return { ...st, filename: resume.filename, has_photo: !!resume.photo };
}
const saveSession = (db: DB, st: ImproveState) => { const { filename: _f, has_photo: _p, ...clean } = st as any; clean.history = clean.history.slice(-8); clean.updated_at = nowIso(); db.improve[clean.id] = clean; };

route("POST", "/improve/undo", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const aid = String(b.analysis_id || "");
  const st = await loadSession(c, u, String(b.resume_id || ""), false, aid);
  await mutate(c.store, "improve undo", (db) => {
    const cur = db.improve[st.id] as ImproveState; const last = cur?.history.pop();
    if (!cur || !last) return;
    cur.content = last.content; cur.applied = cur.applied.filter((a) => a.id !== last.id); cur.updated_at = nowIso();
  }, ["drafts"]);
  const next = await loadSession(c, u, st.resume_id, false, aid);
  return { ...stateView(next, hasJdFor(next, String(b.job_description || ""))), filename: next.filename, has_photo: next.has_photo };
});

route("POST", "/improve/apply", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const sid = String(b.id || "");
  const st = await loadSession(c, u, String(b.resume_id || ""), false, String(b.analysis_id || ""));
  const jd = jdFor(st, String(b.job_description || "").trim().slice(0, 12000));
  const hasJd = hasJdFor(st, jd);
  const before = scoreFor(st);
  // The gain shown is the real change in the measured score, never a promised number.
  const finish = (sug: { id: string; kind: any; title: string; paid: boolean }, next: Structured, summary: string[], changes: { before: string; after: string }[], charged: boolean) => {
    const draft: ImproveState = { ...st, content: next, history: [...st.history, { id: sug.id, content: st.content }] };
    const rec: Applied = { id: sug.id, kind: sug.kind, title: sug.title, paid: sug.paid, gain: Math.max(0, scoreFor(draft) - before), summary, changes, at: nowIso() };
    const after: ImproveState = { ...draft, applied: [...st.applied, rec] };
    return { after, view: { ...stateView(after, hasJd, { charged, last: rec }), filename: st.filename, has_photo: st.has_photo } };
  };
  if (sid === "add_skills") { // job mode: skills the user ticked as genuinely theirs
    const picked = (Array.isArray(b.skills) ? b.skills : []).map((s: any) => String(s).trim()).filter(Boolean).slice(0, 20);
    if (!picked.length) throw new ApiError(400, "no_skills", "Tick the skills you really have first.");
    const next = addSkills(st.content, picked);
    const { after, view: v } = finish({ id: `add_skills_${Date.now()}`, kind: "add_skills", title: `Added ${picked.length} skill${picked.length > 1 ? "s" : ""} you confirmed`, paid: false }, next, [`Added to your skills: ${picked.join(", ")}.`], [], false);
    await mutate(c.store, "improve skills", (db) => saveSession(db, after), ["drafts"]);
    return v;
  }
  if (st.applied.some((a) => a.id === sid)) return { ...stateView(st, hasJd), filename: st.filename, has_photo: st.has_photo };
  const sug = buildPlan(st.content, hasJd, st.req).find((x) => x.id === sid);
  if (!sug) throw new ApiError(404, "suggestion_not_found", "That improvement is no longer available.");
  if (sug.kind === "ai_tailor" && jd.length < 15) throw new ApiError(400, "jd_required", "Enter the job title or paste a job description to tailor your resume.");
  if (!sug.paid) {
    const next = applyFree(sug.kind, st.content);
    const d = describeFree(sug.kind, st.content);
    const { after, view: v } = finish(sug, next, d.detail.slice(0, -1).length ? d.detail : ["Applied."], d.example ? [d.example] : [], false);
    await mutate(c.store, "improve free", (db) => saveSession(db, after), ["drafts"]);
    return v;
  }
  return respond(c, (p) => runJob(c, u, "improve", { op: "improve" }, async (p) => {
    const svc = ai(c);
    const next: Structured = structuredClone(st.content);
    let summary: string[] = [], changes: { before: string; after: string }[] = [];
    p(12, "Reviewing your resume");
    if (sug.kind === "ai_summary") { const was = next.summary; next.summary = await ticking(p, 15, 90, "Writing your summary", svc.oneShot("summary", st.content)); summary = ["Rewrote your professional summary."]; changes = [{ before: was || "(none)", after: next.summary }]; }
    else if (sug.kind === "ai_headline") { const was = next.headline; next.headline = await ticking(p, 15, 90, "Crafting your headline", svc.oneShot("headline", st.content)); summary = ["Replaced your headline with a sharper one."]; changes = [{ before: was || "(none)", after: next.headline }]; }
    else if (sug.kind === "ai_bullets") {
      const e = next.experience[sug.index || 0];
      if (!e || !e.bullets.length) throw new ApiError(400, "nothing_to_improve", "That role has no bullet points to improve.");
      const was = [...e.bullets];
      e.bullets = await ticking(p, 15, 90, "Rewriting your achievements", svc.rewriteLines(e.bullets, { role: e.title, company: e.company, jd }));
      const n = was.filter((x, i) => x !== e.bullets[i]).length; changes = changedLines(was, e.bullets); summary = [n ? `Rewrote ${n} of ${was.length} bullets; every fact kept. The rest were already strong.` : "Your bullets were already strong, so nothing needed to change."];
    } else if (sug.kind === "ai_project") {
      const pr = next.projects[sug.index || 0];
      if (!pr || !pr.bullets.length) throw new ApiError(400, "nothing_to_improve", "That project has no bullet points to improve.");
      const was = [...pr.bullets];
      pr.bullets = await ticking(p, 15, 90, "Polishing your project", svc.rewriteLines(pr.bullets, { role: pr.name }));
      const n = was.filter((x, i) => x !== pr.bullets[i]).length; changes = changedLines(was, pr.bullets); summary = [n ? `Polished ${n} of ${was.length} project lines.` : "These lines were already strong, so nothing needed to change."];
    } else {
      const out = await ticking(p, 15, 90, "Tailoring to the job", svc.optimize(st.content, jd, st.job_title || "", []));
      Object.assign(next, applyChanges(st.content, out.changes, out.changes.map((x: any) => x.id), {}));
      changes = out.changes.slice(0, 3).map((x: any) => ({ before: String(x.original || "").slice(0, 400), after: String(x.optimized || "").slice(0, 400) }));
      summary = [`Re-emphasised your experience for this role (${out.changes.length} change${out.changes.length === 1 ? "" : "s"}).`];
    }
    const { after, view: v } = finish(sug, next, summary, changes, true);
    return { result: v, save: (db) => saveSession(db, after) };
  }, p));
});
route("POST", "/versions/:id/ats", async (c) => {
  const u = await currentUser(c);
  limit(`meter:${u.id}`, 60);
  const b = await body(c);
  const content = b.content && typeof b.content === "object" ? cleanStructured(b.content) : cleanStructured(publicContent((await view(c.store, (db) => owned(db.versions, c.params.id, u.id, "resume draft"), ["drafts"])).content));
  const report = scoreOf(content);
  const tips = Object.values<any>(report.categories).flatMap((cat: any) => cat.checks.filter((k: any) => !k.passed).map((k: any) => ({ check: k.check, points: k.max }))).sort((a: any, b2: any) => b2.points - a.points).slice(0, 6);
  // what each custom section is worth right now: the score with and without it
  const custom = (content.custom || []).map((s) => ({ id: s.id, title: s.title, impact: report.score - scoreOf({ ...content, custom: (content.custom || []).filter((x) => x.id !== s.id) }).score }));
  return { score: report.score, categories: Object.fromEntries(Object.entries<any>(report.categories).map(([k, v]) => [k, { score: v.score, max: v.max }])), tips, missing_sections: report.missing_sections, custom };
});

route("POST", "/documents", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const format = b.format === "docx" ? "docx" : "pdf";
  const v = await view(c.store, (db) => owned(db.versions, String(b.version_id), u.id, "resume draft"));
  const template = String(b.template || v.template);
  if (!TEMPLATES[template]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  if (TEMPLATES[template].premium) credits.requireFeature(u, "premium_templates");
  const tplCharge = TEMPLATES[template].credits ? { amount: TEMPLATES[template].credits!, ref: `tpl:${v.id}:${template}` } : undefined;
  const content = cleanStructured(publicContent(v.content));
  const base = (content.name || v.title || "resume").replace(/[^\w\- ]/g, "").trim().replace(/\s+/g, "-").slice(0, 60) || "resume";
  if (format === "pdf") return download(c, u, "download_pdf", `${base}.pdf`, await resumePdf(content, template), "application/pdf", tplCharge);
  return download(c, u, "download_docx", `${base}.docx`, resumeDocx(content, template), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", tplCharge);
});

// ------------------------------------------------------------------ billing
route("GET", "/plans", async (c) => ({ plans: credits.PLANS.map((p) => ({ ...p, prices: credits.PRICES[p.id] || { INR: 0, USD: 0, EUR: 0, GBP: 0, AED: 0, SGD: 0, AUD: 0, CAD: 0 } })), currencies: credits.CURRENCIES, countries: credits.COUNTRIES, policy: credits.POLICY, payments_enabled: pay.configured(c.env) }), true);

const orderRoute: Handler = async (c) => { const u = await currentUser(c); limit(`pay:${u.id}`, 10); const b = await body(c); if (isTestAccount(c.env, u.email)) return pay.grantTestCredits(c.store, u.id, String(b.plan_id || "")); return pay.createOrder(c.env, c.store, u.id, String(b.plan_id || ""), String(b.currency || "INR")); };
const verifyRoute: Handler = async (c) => { const u = await currentUser(c); limit(`pay:${u.id}`, 20); const b = await body(c); return pay.verifyPayment(c.env, c.store, u.id, String(b.razorpay_order_id || ""), String(b.razorpay_payment_id || ""), String(b.razorpay_signature || ""), c.base); };
route("POST", "/payments/order", orderRoute);
route("POST", "/payments/confirm", verifyRoute);
route("POST", "/create-order", orderRoute); // aliases matching the standard Razorpay integration names
route("POST", "/verify-payment", verifyRoute);
route("POST", "/payments/webhook", async (c) => pay.handleWebhook(c.env, c.base, await c.req.text(), c.req.headers.get("x-razorpay-signature") || "", c.req.headers.get("x-razorpay-event-id") || ""), true);

const KIND_LABEL: Record<string, string> = { ats: "AI ATS review", match: "Job fit check", optimize: "Resume optimizer", naukri: "Naukri profile", improve: "Resume Improver rewrite" };
const LEDGER_LABEL = (l: any, db: DB) => l.type === "purchase" ? `Purchased ${l.change} credits` : l.type === "refund" ? "Refund" : l.type === "admin" ? `${l.change >= 0 ? "Added" : "Removed"} by support${l.note ? ` — ${l.note}` : ""}` : String(l.ref || "").startsWith("pack:") ? "5 more job applies" : String(l.ref || "").startsWith("tpl:") ? "Premium template download" : `${KIND_LABEL[db.jobs[l.ref]?.kind] || "AI action"}${l.type === "restore" ? " — credit returned" : ""}`;
route("GET", "/billing", async (c) => {
  const u = await currentUser(c);
  return view(c.store, (db) => ({
    me: mePayload(c.env, db.users[u.id]),
    payments: list(db.payments, u.id).map((p: any) => ({ id: p.id, payment_id: p.razorpay_payment_id, amount_inr: p.amount_paise / 100, currency: p.currency, status: p.status, method: p.method, plan: db.orders[p.order_id]?.plan_id || "", created_at: p.created_at })),
    transactions: db.ledger.filter((l) => l.user_id === u.id && ["spend", "restore", "purchase", "refund", "admin"].includes(l.type)).slice(-60).reverse().map((l) => ({ ...l, label: LEDGER_LABEL(l, db) })),
  }));
});

// ------------------------------------------------------------------ account
const userData = (db: DB, id: string) => ({ profile: db.users[id], resumes: list(db.resumes, id), analyses: list(db.analyses, id), matches: list(db.matches, id), naukri: list(db.naukri, id), drafts: list(db.versions, id), interviews: list(db.interviews, id), payments: list(db.payments, id), ledger: db.ledger.filter((l) => l.user_id === id) });
route("GET", "/account/export", async (c) => { const u = await currentUser(c); return view(c.store, (db) => userData(db, u.id)); });
route("DELETE", "/account/resumes", async (c) => { const u = await currentUser(c); await mutate(c.store, "resumes cleared", (db) => { for (const r of list(db.resumes, u.id)) dropResume(db, (r as any).id); }); return { deleted: true }; });
/** Remove an account completely: its directory entry, its feedback and its whole folder in the database. */
async function deleteAccount(base: Backend, id: string) {
  await mutate(base.global, "account removed", (db) => { delete db.directory[id]; }, ["directory"]);
  await mutate(base.global, "feedback removed", (db) => { for (const [k, v] of Object.entries<any>(db.feedback)) if (v.user_id === id) delete db.feedback[k]; }, ["feedback"]);
  await base.eraseUser(id);
}
route("DELETE", "/account", async (c) => { const u = await currentUser(c); await deleteAccount(c.base, u.id); return { deleted: true }; });

// ------------------------------------------------------------------ feedback (anyone can send; only admins can read)
const FEEDBACK_TYPES = ["suggestion", "issue", "praise", "other"];
const FEEDBACK_STATUS = ["new", "in_progress", "resolved", "closed"];
const MAX_FEEDBACK = 3000;
route("POST", "/feedback", async (c) => {
  const u = await currentUser(c);
  limit(`fb:${u.id}`, 6);
  const b = await body(c);
  const type = FEEDBACK_TYPES.includes(String(b.type)) ? String(b.type) : "other";
  const message = String(b.message || "").replace(/\r/g, "").trim().slice(0, 3000);
  if (message.length < 10) throw new ApiError(400, "invalid", "Please write at least a sentence so we can understand it.");
  const rating = Math.max(0, Math.min(5, Math.trunc(Number(b.rating) || 0)));
  const row = { id: uid(), user_id: u.id, email: u.email, name: u.name || "", type, message, rating, page: String(b.page || "").slice(0, 60), status: "new", admin_note: "", created_at: nowIso(), updated_at: nowIso() };
  await mutate(c.base.global, "feedback sent", (db) => {
    db.feedback[row.id] = row;
    const all = Object.values<any>(db.feedback).sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
    for (const old of all.slice(0, Math.max(0, all.length - MAX_FEEDBACK))) delete db.feedback[old.id];
  }, ["feedback"]);
  return { sent: true, id: row.id };
});
/** A user sees only what they sent (and its status), never anyone else's. */
route("GET", "/feedback/mine", async (c) => {
  const u = await currentUser(c);
  return view(c.base.global, (db) => list(db.feedback, u.id).sort((a: any, b: any) => String(b.created_at).localeCompare(String(a.created_at))).slice(0, 20).map((f: any) => ({ id: f.id, type: f.type, message: f.message, rating: f.rating, status: f.status, created_at: f.created_at })), ["feedback"]);
});
route("GET", "/admin/feedback", async (c) => {
  await requireAdmin(c);
  return view(c.store, (db) => Object.values<any>(db.feedback).sort((a, b) => String(b.created_at).localeCompare(String(a.created_at))).slice(0, 500), ["feedback"]);
});
route("PATCH", "/admin/feedback/:id", async (c) => {
  const admin = await requireAdmin(c);
  const b = await body(c);
  return mutate(c.store, "feedback updated", (db) => {
    const f = db.feedback[c.params.id];
    if (!f) throw new ApiError(404, "not_found", "Feedback not found.");
    if (b.status !== undefined) { if (!FEEDBACK_STATUS.includes(String(b.status))) throw new ApiError(400, "invalid", "Unknown status."); f.status = String(b.status); }
    if (b.admin_note !== undefined) f.admin_note = String(b.admin_note || "").slice(0, 1000);
    f.updated_at = nowIso(); f.updated_by = admin.id;
    return f;
  }, ["feedback"]);
});
route("DELETE", "/admin/feedback/:id", async (c) => {
  await requireAdmin(c);
  await mutate(c.store, "feedback deleted", (db) => { if (!db.feedback[c.params.id]) throw new ApiError(404, "not_found", "Feedback not found."); delete db.feedback[c.params.id]; }, ["feedback"]);
  return { deleted: true };
});

// ------------------------------------------------------------------ admin (access comes ONLY from the ADMIN_EMAILS secret)
const TABLES = ["resumes", "analyses", "matches", "naukri", "versions", "improve", "interviews", "jobs", "jds", "orders", "payments"] as const;
const userIdOk = (id: string) => /^[A-Za-z0-9_-]{3,64}$/.test(id);
route("GET", "/admin/overview", async (c) => {
  await requireAdmin(c);
  const [dir, stats] = await Promise.all([view(c.base.global, (db) => Object.values(db.directory), ["directory"]), view(c.base.global, (db) => db.stats, ["stats"])]);
  return { users: dir.length, paid_users: dir.filter((d) => d.tier > 0).length, new_this_week: dir.filter((d) => Date.now() - Date.parse(d.created_at) < 7 * 86400_000).length, paid_payments: stats.paid_payments || 0, revenue_inr: (stats.revenue_paise || 0) / 100 };
});
route("GET", "/admin/health", async (c) => { await requireAdmin(c); return { database: "ok", storage_backend: c.env.DB ? "cloudflare-d1" : "private-github-repo", ai_configured: !!c.env.NVIDIA_API_KEY, payments_configured: pay.configured(c.env), auth_configured: !!c.env.AUTH_SECRET, environment: "production" }; });
route("GET", "/admin/audit", async (c) => {
  await requireAdmin(c);
  return view(c.base.global, (db) => db.audit.slice(-150).reverse(), ["billing"]);
});
route("GET", "/admin/data", async (c) => {
  await requireAdmin(c);
  const dir = await view(c.base.global, (db) => Object.values(db.directory), ["directory"]);
  return { users: dir.sort((a, b) => b.created_at.localeCompare(a.created_at)).map((u) => ({ id: u.id, email: u.email, name: u.name, plan: u.plan, created_at: u.created_at })) };
});
/** Write one line in the admin audit log (kept in the shared "billing" file so the owner can see who changed what). */
const audit = (c: Ctx, entry: { actor: string; action: string; target: string; detail: string }) =>
  mutate(c.base.global, "audit", (db) => { db.audit.push({ id: uid(), ...entry, created_at: nowIso() }); if (db.audit.length > 1000) db.audit.splice(0, db.audit.length - 1000); }, ["billing"]);
route("DELETE", "/admin/users/:id", async (c) => {
  const admin = await requireAdmin(c);
  if (c.params.id === admin.id) throw new ApiError(400, "invalid", "You cannot delete your own account here.");
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  const entry = await view(c.base.global, (db) => db.directory[c.params.id], ["directory"]);
  if (!entry) throw new ApiError(404, "not_found", "User not found.");
  await audit(c, { actor: admin.id, action: "delete_user", target: entry.id, detail: entry.email });
  await deleteAccount(c.base, entry.id);
  return { deleted: true };
});
route("DELETE", "/admin/records/:table/:id", async (c) => {
  const admin = await requireAdmin(c);
  const name = c.params.table as (typeof TABLES)[number];
  const uidParam = c.url.searchParams.get("user") || "";
  if (!TABLES.includes(name) || !userIdOk(uidParam)) throw new ApiError(404, "not_found", "Unknown table.");
  await mutate(c.base.user(uidParam), `admin deleted ${name}`, (db) => {
    if (!db[name][c.params.id]) throw new ApiError(404, "not_found", "Record not found.");
    if (name === "resumes") dropResume(db, c.params.id); else delete db[name][c.params.id];
  });
  await audit(c, { actor: admin.id, action: "delete_record", target: `${name}/${c.params.id}`, detail: uidParam });
  return { deleted: true };
});

/** Everything about one user, for the admin user page. Large bodies (resume text, drafts) are summarised; open a resume to read it. */
route("GET", "/admin/users/:id", async (c) => {
  await requireAdmin(c);
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  return view(c.base.user(c.params.id), (db) => {
    const u = db.users[c.params.id];
    if (!u) throw new ApiError(404, "not_found", "User not found.");
    const mine = (t: Record<string, any>) => list(t, u.id);
    return {
      profile: { ...mePayload(c.env, u), created_at: u.created_at, balance_raw: u.balance, free_ats: u.free_ats, free_applies: u.free_applies ?? 5, free_ai: u.free_ai ?? 8, free_dl: u.free_dl ?? 1, free_interviews: u.free_interviews ?? 1 },
      resumes: mine(db.resumes).map(resumeOut),
      analyses: mine(db.analyses).map((a: any) => ({ id: a.id, resume_id: a.resume_id, score: a.score, mode: a.report?.mode === "job_specific" ? "job" : "general", job_title: a.report?.job_title || "", created_at: a.created_at })),
      matches: mine(db.matches).map((m: any) => ({ id: m.id, score: m.score, job_title: m.job_title || "", created_at: m.created_at })),
      drafts: mine(db.versions).map((v: any) => ({ id: v.id, title: v.title, template: v.template, kind: v.kind, updated_at: v.updated_at, created_at: v.created_at })),
      naukri: mine(db.naukri).map((n: any) => ({ id: n.id, name: n.basics?.name || "", headline: n.sections?.resume_headline || "", created_at: n.created_at })),
      interviews: mine(db.interviews).map((s: any) => ({ id: s.id, title: s.title, mode: s.mode, count: s.questions?.length || 0, answered: Object.keys(s.answers || {}).length, created_at: s.created_at, updated_at: s.updated_at })),
      improve: Object.values<any>(db.improve).filter((s) => s.user_id === u.id).map((s) => ({ id: s.id, resume_id: s.resume_id, applied: s.applied?.length || 0, job: s.job_title || "", updated_at: s.updated_at, created_at: s.updated_at })),
      payments: mine(db.payments).map((p: any) => ({ id: p.id, amount: p.amount_paise / 100, currency: p.currency, status: p.status, created_at: p.created_at })),
      ledger: db.ledger.filter((l) => l.user_id === u.id).slice(-80).reverse(),
    };
  });
});
route("GET", "/admin/users/:id/resumes/:rid", async (c) => {
  await requireAdmin(c);
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  return view(c.base.user(c.params.id), (db) => { const r = owned(db.resumes, c.params.rid, c.params.id, "resume"); return { ...resumeOut(r), text: r.parsed.text }; }, ["resumes"]);
});
route("POST", "/admin/users/:id/resumes", async (c) => {
  const admin = await requireAdmin(c);
  if (!userIdOk(c.params.id) || !(await view(c.base.global, (db) => !!db.directory[c.params.id], ["directory"]))) throw new ApiError(404, "not_found", "User not found.");
  const row = await saveResume({ ...c, store: c.base.user(c.params.id) }, c.params.id, await readUpload(c), "admin uploaded resume");
  await audit(c, { actor: admin.id, action: "add_resume", target: c.params.id, detail: row.filename });
  return resumeOut(row);
});
/** Add (positive) or remove (negative) credits. Never goes below zero; every change is in the user's credit history and the audit log. */
route("POST", "/admin/users/:id/credits", async (c) => {
  const admin = await requireAdmin(c);
  const b = await body(c);
  const change = Math.trunc(Number(b.change));
  if (!Number.isFinite(change) || !change || Math.abs(change) > 10000) throw new ApiError(400, "invalid", "Enter a whole number of credits to add or remove.");
  const reason = String(b.reason || "").trim().slice(0, 200);
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  const result = await mutate(c.base.user(c.params.id), "admin credits", (db) => {
    const u = db.users[c.params.id];
    if (!u) throw new ApiError(404, "not_found", "User not found.");
    const before = credits.effectiveBalance(u);
    u.balance = Math.max(0, before + change);
    if (change > 0 && !credits.creditsValid({ ...u, balance: 1 })) u.expires_at = null;
    if (change > 0 && !u.expires_at) u.expires_at = new Date(Date.now() + 365 * 86400_000).toISOString();
    db.ledger.push({ id: uid(), user_id: u.id, type: "admin", change: u.balance - before, ref: `admin:${admin.id}`, note: reason, balance_after: u.balance, at: nowIso() });
    return { credits: u.balance, applied: u.balance - before };
  });
  await audit(c, { actor: admin.id, action: change > 0 ? "add_credits" : "remove_credits", target: c.params.id, detail: `${result.applied} (${reason || "no reason"})` });
  return { credits: result.credits };
});
/** Set a new password for a user who is locked out and has lost their recovery code. The owner passes the new recovery code on. */
route("POST", "/admin/users/:id/reset-password", async (c) => {
  const admin = await requireAdmin(c);
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  const b = await body(c, 5_000);
  const rule = acct.checkPasswordRules(b.new_password);
  if (rule) throw new ApiError(400, "weak_password", rule);
  if (!(await view(c.base.global, (db) => !!db.directory[c.params.id], ["directory"]))) throw new ApiError(404, "not_found", "User not found.");
  const recovery_code = await acct.setPassword(c.base, c.env, c.params.id, String(b.new_password));
  await audit(c, { actor: admin.id, action: "reset_password", target: c.params.id, detail: "" });
  return { reset: true, recovery_code };
});
/** Change a user's plan and free allowances. */
route("PATCH", "/admin/users/:id", async (c) => {
  const admin = await requireAdmin(c);
  const b = await body(c);
  if (!userIdOk(c.params.id)) throw new ApiError(404, "not_found", "User not found.");
  const out = await mutate(c.base.user(c.params.id), "admin user edit", (db) => {
    const u = db.users[c.params.id];
    if (!u) throw new ApiError(404, "not_found", "User not found.");
    const n = (v: any, hi: number) => Math.max(0, Math.min(hi, Math.trunc(Number(v))));
    const changed: string[] = [];
    if (b.tier !== undefined) { const t = n(b.tier, 3); u.tier = t; u.plan = credits.PLAN_FOR_TIER[t]; changed.push(`plan=${u.plan}`); if (t > 0 && !u.expires_at) u.expires_at = new Date(Date.now() + 365 * 86400_000).toISOString(); }
    for (const k of ["free_ats", "free_applies", "free_ai", "free_dl", "free_interviews"] as const) if (b[k] !== undefined && Number.isFinite(Number(b[k]))) { (u as any)[k] = n(b[k], 1000); changed.push(`${k}=${(u as any)[k]}`); }
    if (b.name !== undefined) { u.name = String(b.name).trim().slice(0, 120) || u.name; changed.push("name"); }
    if (!changed.length) throw new ApiError(400, "invalid", "Nothing to change.");
    return { me: mePayload(c.env, u), user: { ...u }, changed };
  }, ["users"]);
  await acct.syncDirectory(c.base, out.user);
  await audit(c, { actor: admin.id, action: "edit_user", target: c.params.id, detail: out.changed.join(", ") });
  return out.me;
});

// ------------------------------------------------------------------ AI Interview Studio
const PRESETS: Record<string, string> = { resume: "Resume-based interview", jd: "Job description interview", technical: "Technical interview", project: "Project-based interview", coding: "Coding interview", scenario: "Scenario-based interview", behavioral: "Behavioral & HR interview", mock: "AI mock interview", custom: "Custom interview" };
/** Only the basics are free: one Resume-Based interview (up to 10 questions, short answers), feedback on answers, history, saved questions and progress. Everything else needs credits. */
const hasCredits = (u: User) => credits.effectiveBalance(u) > 0;
const UPGRADE = "This part of the AI Interview Studio needs credits. The free plan includes one basic Resume-Based Interview (up to 10 questions with short answers), feedback on your answers, history and progress. Buy a small credit pack to unlock every interview type, mock interviews, longer sessions, job descriptions, Ask Interview AI, deep reasoning and exports.";
const requireCredits = (u: User) => { if (!hasCredits(u)) throw new ApiError(402, "upgrade_required", UPGRADE, { required_plan: "starter" }); };
const ownedSession = (c: Ctx, u: User, id: string) => view(c.store, (db) => owned(db.interviews, id, u.id, "interview session"), ["interviews"]);

/** Coaching actions (feedback on an answer, chat, report): free accounts have a small allowance of AI assists, paid accounts are unlimited (rate-limited). */
async function spendAssist(c: Ctx, u: User): Promise<boolean> {
  return mutate(c.store, "ai assist", (db) => {
    const user = db.users[u.id];
    if (user.tier >= 1) return false;
    user.free_ai ??= 8;
    if (user.free_ai <= 0) throw new ApiError(402, "upgrade_required", "You have used your free AI coaching assists. Buy credits for unlimited interview coaching.", { required_plan: "starter" });
    user.free_ai -= 1;
    return true;
  }, ["users"]);
}
const refundAssist = async (c: Ctx, u: User, used: boolean) => { if (used) await mutate(c.store, "ai assist refund", (db) => { db.users[u.id].free_ai = (db.users[u.id].free_ai ?? 0) + 1; }, ["users"]).catch(() => {}); };
/** Token usage and model per AI call, kept for cost monitoring (the admin overview adds it up). Never contains resume text. */
const trackUsage = (c: Ctx, u: User, op: string, entries: any[]) => entries.length ? mutate(c.store, "ai usage", (db) => {
  for (const e of entries) db.ai_log.push({ at: nowIso(), user_id: u.id, operation: op, model: e.model, tokens: e.tokens || 0, ...(e.ok === false ? { error: e.error } : {}) });
  db.ai_log = db.ai_log.slice(-500);
}, ["results"]).catch(() => {}) : Promise.resolve();

route("GET", "/interview/options", async (c) => {
  const u = await currentUser(c);
  return {
    configured: !!c.env.NVIDIA_API_KEY,
    roles: iv.ROLES, levels: iv.LEVELS, difficulties: iv.DIFFICULTIES, types: iv.TYPES, counts: iv.COUNTS, max_questions: iv.MAX_QUESTIONS, styles: iv.STYLES, answer_prefs: iv.ANSWER_PREFS, durations: iv.DURATIONS, categories: iv.CATEGORY_LABEL,
    models: { interview: interviewModel(c.env), chat: chatModel(c.env), deep: deepModel(c.env) },
    free_interviews: u.free_interviews ?? 1, free_max_questions: 10, premium: hasCredits(u),
  };
});

route("POST", "/interview/profile", async (c) => {
  const u = await currentUser(c);
  limit(`prof:${u.id}`, 30);
  const b = await body(c);
  const { resume, structured } = await structuredFor(c, u, String(b.resume_id || ""));
  return { profile: iv.buildProfile(structured, resume.parsed.text, String(b.role || "").slice(0, 120)), filename: resume.filename, reading: resume.structured_src === "rules" ? "basic" : "full" };
});

/** A job description from a file (PDF, Word or text) or pasted text. The text is returned to the browser and is not stored here. */
route("POST", "/interview/jd", async (c) => {
  const u = await currentUser(c);
  requireCredits(u);
  limit(`up:${u.id}`, 20);
  let file: File | null = null;
  try { const f = (await c.req.formData()).get("file"); if (f && typeof f !== "string") file = f as File; } catch { /* handled below */ }
  if (!file) throw new ApiError(400, "no_file", "Choose a PDF, Word or text file.");
  const data = new Uint8Array(await file.arrayBuffer());
  const name = cleanFilename(file.name);
  let text = "";
  if (/\.txt$/i.test(name)) {
    if (data.length > 200_000) throw new ApiError(413, "file_too_large", "Text files can be up to 200 KB.");
    if (data.includes(0)) throw new ApiError(400, "unsupported_file", "That does not look like a text file.");
    text = new TextDecoder().decode(data);
  } else {
    const kind = validateUpload(name, file.type, data);
    if (kind === "pdf") text = (await pdfText(data)).text;
    else if (kind === "docx") text = docxText(data);
    else throw new ApiError(400, "unsupported_file", "Upload a PDF, Word or text file.");
  }
  text = buildParsed(text, 1).text.slice(0, 12000);
  if (text.length < 40) throw new ApiError(400, "unreadable_file", "We could not find readable text in that file.");
  return { text, filename: name };
});

route("POST", "/interview/sessions", async (c) => {
  const u = await currentUser(c);
  requireAiKey(c.env);
  const b = await body(c, 500_000);
  const mode: "prep" | "mock" = b.mode === "mock" ? "mock" : "prep";
  const cfg = iv.cleanConfig(b.config, mode);
  const preset = mode === "mock" ? "mock" : PRESETS[String(b.preset)] ? String(b.preset) : "custom";
  if (preset === "jd" && !cfg.jd) throw new ApiError(400, "invalid_config", "Paste or upload the job description for a job-description interview.");
  if (!hasCredits(u)) {
    const basic = mode === "prep" && preset === "resume" && cfg.count <= 10 && !cfg.deep && !cfg.jd && cfg.types.length === 1 && cfg.types[0] === "Mixed Interview" && ["questions", "short"].includes(cfg.answer_pref);
    if (!basic) requireCredits(u);
  }
  const { resume, structured } = await structuredFor(c, u, String(b.resume_id || ""));
  const profile = b.profile ? iv.cleanProfile(b.profile) : iv.buildProfile(structured, resume.parsed.text, cfg.role);
  if (!profile.summary && !profile.experience.length && !profile.projects.length && !iv.allSkills(profile).length) throw new ApiError(400, "empty_profile", "We could not find any experience, projects or skills to base questions on. Add some in the profile review step.");
  if (cfg.types.length === 1 && cfg.types[0] === "Project-Based" && !profile.projects.length) throw new ApiError(400, "no_projects", "Your profile has no projects or work experience to base project questions on. Add a project in the review step, or choose another interview type.");
  const count = await view(c.store, (db) => list(db.interviews, u.id).length, ["interviews"]);
  if (count >= iv.MAX_SESSIONS) throw new ApiError(409, "limit_reached", `You can keep up to ${iv.MAX_SESSIONS} interview sessions. Delete an old one first.`);
  const free = u.tier === 0 && iv.isFreeSession(cfg, u.free_interviews ?? 1);
  const charge: Charge = free ? { freeField: "free_interviews" } : { op: "interview", amount: iv.costOf(cfg) };
  return respond(c, (p) => runJob(c, u, "interview", charge, async (p) => {
    const logs: any[] = [];
    const svc = new iv.InterviewAi(c.env, (e) => logs.push(e));
    p(8, "Reading your profile");
    const jd = cfg.jd ? await ticking(p, 10, 24, "Comparing the job description with your resume", svc.analyzeJd(cfg.jd, profile, resume.parsed.text)) : null;
    p(26, "Writing your questions");
    const { questions, requested } = await svc.generate(cfg, profile, jd, (done, total) => p(Math.round(26 + 64 * (done / total)), `Writing questions (${done} of ${total} batches)`));
    p(93, "Checking every question");
    if (questions.length < Math.ceil(requested * 0.6)) throw new ApiError(502, "ai_failed", "We could not produce enough reliable questions this time. Your credit has been returned — please try again.");
    await trackUsage(c, u, "interview", logs);
    const id = uid();
    const session = { id, user_id: u.id, resume_id: resume.id, title: `${cfg.role} — ${PRESETS[preset]}`.slice(0, 160), mode, preset, config: cfg, profile, jd_analysis: jd, questions, answers: {}, saved: [] as string[], status: "ready", model: cfg.deep ? deepModel(c.env) : interviewModel(c.env), tokens: logs.reduce((a, e) => a + (e.tokens || 0), 0), created_at: nowIso(), updated_at: nowIso() };
    return { result: { session_id: id, count: questions.length, requested, partial: questions.length < requested }, save: (db) => { db.interviews[id] = session; } };
  }, p));
});

route("GET", "/interview/sessions", async (c) => {
  const u = await currentUser(c);
  return view(c.store, (db) => list(db.interviews, u.id).sort((a: any, b: any) => String(b.updated_at).localeCompare(String(a.updated_at))).map(iv.sessionSummary), ["interviews"]);
});
route("GET", "/interview/sessions/:id", async (c) => { const u = await currentUser(c); return ownedSession(c, u, c.params.id); });
route("DELETE", "/interview/sessions/:id", async (c) => { const u = await currentUser(c); await mutate(c.store, "interview deleted", (db) => { owned(db.interviews, c.params.id, u.id, "interview session"); delete db.interviews[c.params.id]; }, ["interviews"]); return { deleted: true }; });
route("PATCH", "/interview/sessions/:id", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const title = String(b.title || "").replace(/\s+/g, " ").trim().slice(0, 160);
  if (!title) throw new ApiError(400, "invalid", "Enter a title.");
  return mutate(c.store, "interview renamed", (db) => { const s = owned(db.interviews, c.params.id, u.id, "interview session"); s.title = title; return iv.sessionSummary(s); }, ["interviews"]);
});
route("POST", "/interview/sessions/:id/save", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const qid = String(b.qid || "");
  return mutate(c.store, "question saved", (db) => {
    const s = owned(db.interviews, c.params.id, u.id, "interview session");
    if (!s.questions.some((q: any) => q.id === qid)) throw new ApiError(404, "not_found", "We could not find that question.");
    const set = new Set<string>(s.saved || []);
    if (b.saved === false) set.delete(qid); else set.add(qid);
    s.saved = [...set];
    return { saved: s.saved };
  }, ["interviews"]);
});

/** Feedback on one answer (practice and mock interviews). */
route("POST", "/interview/sessions/:id/answer", async (c) => {
  const u = await currentUser(c);
  requireAiKey(c.env);
  limit(`ai:${u.id}`, 12);
  const b = await body(c);
  const text = String(b.answer || "").replace(/\r/g, "").trim();
  if (text.length < 5 || text.length > 6000) throw new ApiError(400, "invalid", "Write your answer first (5 to 6,000 characters).");
  const sess = await ownedSession(c, u, c.params.id);
  const q = sess.questions.find((x: any) => x.id === String(b.qid || ""));
  if (!q) throw new ApiError(404, "not_found", "We could not find that question.");
  const used = await spendAssist(c, u);
  const logs: any[] = [];
  let fb: iv.Feedback;
  try { fb = await new iv.InterviewAi(c.env, (e) => logs.push(e), c.req.signal).evaluate(q, text, sess.config); }
  catch (e) { await refundAssist(c, u, used); throw e; }
  return mutate(c.store, "interview answer", (db) => {
    const s = owned(db.interviews, sess.id, u.id, "interview session");
    s.answers[q.id] = { text, feedback: fb };
    s.updated_at = nowIso(); if (s.status !== "completed") s.status = "in_progress";
    for (const e of logs) db.ai_log.push({ at: nowIso(), user_id: u.id, operation: "interview_feedback", model: e.model, tokens: e.tokens || 0, ...(e.ok === false ? { error: e.error } : {}) });
    db.ai_log = db.ai_log.slice(-500);
    return { feedback: fb, answered: iv.answeredCount(s), total: s.questions.length, average: iv.averageScore(s) };
  }, ["interviews", "results"]);
});

/** Ends a session and writes the report. Scores are computed by software; the AI writes the summary and study plan, with a rule-based fallback. */
route("POST", "/interview/sessions/:id/finish", async (c) => {
  const u = await currentUser(c);
  limit(`ai:${u.id}`, 12);
  const sess = await ownedSession(c, u, c.params.id);
  let report: any = iv.ruleReport(sess);
  if (iv.answeredCount(sess) > 0 && c.env.NVIDIA_API_KEY) {
    let used: boolean | null = null;
    try { used = await spendAssist(c, u); } catch { /* out of free assists: the rule-based report is still complete */ }
    if (used !== null) {
      const logs: any[] = [];
      try {
        const b = iv.breakdown(sess);
        const ai_ = await new iv.InterviewAi(c.env, (e) => logs.push(e), c.req.signal).report({ role: sess.config.role, level: sess.config.level, average: report.average, byCategory: b.byCategory, weak: b.weak, items: b.items.slice(0, 30) });
        report = { ...report, summary: ai_.summary || report.summary, strengths: ai_.strengths.length ? ai_.strengths : report.strengths, focus_areas: ai_.focus_areas.length ? ai_.focus_areas : report.focus_areas, study_plan: ai_.study_plan.length ? ai_.study_plan : report.study_plan };
        await trackUsage(c, u, "interview_report", logs);
      } catch { await refundAssist(c, u, used); }
    }
  }
  await mutate(c.store, "interview finished", (db) => { const s = owned(db.interviews, sess.id, u.id, "interview session"); s.report = report; s.status = "completed"; s.updated_at = nowIso(); }, ["interviews"]);
  return report;
});

route("GET", "/interview/saved", async (c) => {
  const u = await currentUser(c);
  return view(c.store, (db) => list(db.interviews, u.id).flatMap((s: any) => (s.saved || []).map((qid: string) => {
    const q = s.questions.find((x: any) => x.id === qid);
    return q ? { session_id: s.id, session_title: s.title, role: s.config?.role, question: q, answer: s.answers?.[qid] || null } : null;
  }).filter(Boolean)), ["interviews"]);
});
route("GET", "/interview/progress", async (c) => { const u = await currentUser(c); return view(c.store, (db) => iv.progressOf(list(db.interviews, u.id)), ["interviews"]); });

/** Questions and answers as PDF, Markdown or plain text. Exporting your own study material never uses a download or a credit. */
route("POST", "/interview/sessions/:id/export", async (c) => {
  const u = await currentUser(c);
  requireCredits(u);
  const b = await body(c);
  const sess = await ownedSession(c, u, c.params.id);
  const base = (sess.title || "interview").replace(/[^\w\- ]/g, "").trim().replace(/\s+/g, "-").slice(0, 60) || "interview";
  const format = ["pdf", "md", "txt"].includes(b.format) ? b.format : "pdf";
  if (format === "pdf") return { filename: `${base}.pdf`, url: toDataUrl(await interviewPdf(sess), "application/pdf") };
  const md = iv.sessionMarkdown(sess);
  return { filename: `${base}.${format}`, url: toDataUrl(new TextEncoder().encode(md), format === "md" ? "text/markdown" : "text/plain") };
});

/** Ask Interview AI: a streamed chat. Replies arrive token by token; closing the page cancels the request. */
route("POST", "/interview/chat", async (c) => {
  const u = await currentUser(c);
  requireCredits(u);
  requireAiKey(c.env);
  limit(`chat:${u.id}`, 20);
  const b = await body(c);
  const sess = b.session_id ? await ownedSession(c, u, String(b.session_id)) : null;
  const messages = iv.chatMessages(b.messages, iv.chatContext(sess));
  const used = await spendAssist(c, u);
  const { readable, writable } = new TransformStream();
  const w = writable.getWriter();
  const enc = new TextEncoder();
  const send = (o: unknown) => w.write(enc.encode(JSON.stringify(o) + "\n")).catch(() => {});
  const run = (async () => {
    let sent = 0;
    const ask = (model: string) => streamChat(c.env, { model, messages, signal: c.req.signal, maxTokens: 1400 }, (t) => { sent++; void send({ type: "delta", text: t }); });
    try {
      let model = chatModel(c.env), usage;
      try { usage = await ask(model); }
      catch (e) { // the fast model is unavailable or failed before saying anything: fall back to the interview model and say so
        if (sent === 0 && e instanceof ApiError && ["ai_failed", "ai_model_unavailable"].includes(e.code) && model !== interviewModel(c.env)) { model = interviewModel(c.env); await send({ type: "notice", text: "Switched to the standard model for this reply." }); usage = await ask(model); }
        else throw e;
      }
      await send({ type: "done", model, tokens: usage.total });
      await trackUsage(c, u, "interview_chat", [{ model, ok: true, tokens: usage.total }]);
    } catch (e) {
      if (!sent) await refundAssist(c, u, used);
      if (e instanceof ApiError) await send({ type: "error", status: e.status, code: e.code, message: e.message });
      else await send({ type: "error", status: 500, code: "server_error", message: "Something went wrong on our side. Please try again." });
    } finally { await w.close().catch(() => {}); }
  })();
  c.wait?.(run);
  return new Response(readable, { headers: { "Content-Type": "application/x-ndjson", "X-Accel-Buffering": "no", ...SEC } });
});

// ------------------------------------------------------------------ voice for the mock interview (the interviewer speaks; the candidate answers aloud)
route("POST", "/voice/speak", async (c) => {
  const u = await currentUser(c);
  if (!hasCredits(u)) throw new ApiError(402, "credits_required", "Voice interviews are part of the credit plans. Add credits to use them.");
  limit(`tts:${u.id}`, 80, 600_000);
  const b = await body(c, 5_000);
  const text = String(b.text || "").trim().slice(0, 2000);
  if (!text) throw new ApiError(400, "invalid", "There is nothing to read aloud.");
  const wav = await voice.synthesize(c.env, text, String(b.voice || ""));
  return new Response(wav as unknown as BodyInit, { headers: { ...SEC, "Content-Type": "audio/wav" } }); // SEC already says no-store
});
route("POST", "/voice/transcribe", async (c) => {
  const u = await currentUser(c);
  if (!hasCredits(u)) throw new ApiError(402, "credits_required", "Voice interviews are part of the credit plans. Add credits to use them.");
  limit(`stt:${u.id}`, 40, 600_000);
  const audio = new Uint8Array(await c.req.arrayBuffer());
  if (audio.length < 1000) throw new ApiError(400, "invalid", "That recording is empty. Please try again.");
  if (audio.length > voice.MAX_AUDIO_BYTES) throw new ApiError(413, "too_large", "That recording is too long. Please answer in under three minutes.");
  return { text: await voice.transcribe(c.env, audio) };
});

// ------------------------------------------------------------------ entry point
let defaultBackend: Backend | null = null;
export async function handle(req: Request, env: Env, backend?: Backend, wait?: (p: Promise<unknown>) => void): Promise<Response> {
  try {
    const url = new URL(req.url);
    const ip = req.headers.get("cf-connecting-ip") || "local";
    limit(`ip:${ip}`, 300);
    const origin = req.headers.get("origin");
    if (origin && env.ALLOWED_ORIGIN && origin !== env.ALLOWED_ORIGIN && origin !== url.origin) throw new ApiError(403, "forbidden_origin", "This origin is not allowed.");
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: { ...SEC, "Access-Control-Allow-Origin": origin || url.origin, "Access-Control-Allow-Headers": "authorization, content-type", "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE" } });
    backend ??= defaultBackend ??= env.DEV_MEMORY_DB === "1" ? memoryBackend() : env.DB ? d1Backend(env.DB) : githubBackend(env);
    for (const r of routes) {
      if (r.method !== req.method) continue;
      const m = r.re.exec(url.pathname);
      if (!m) continue;
      const params = Object.fromEntries(Object.entries(m.groups || {}).map(([k, v]) => { try { return [k, decodeURIComponent(v)]; } catch { return [k, v]; } }));
      const out = await r.fn({ req, env, store: backend.global, base: backend, url, params, ip, wait });
      return out instanceof Response ? out : json(out);
    }
    throw new ApiError(404, "not_found", "That endpoint does not exist.");
  } catch (e) {
    if (e instanceof ApiError) return json({ error: { code: e.code, message: e.message, ...e.extra } }, e.status);
    console.error("unhandled", e instanceof Error ? e.message : e);
    return json({ error: { code: "server_error", message: "Something went wrong on our side. Please try again." } }, 500);
  }
}
