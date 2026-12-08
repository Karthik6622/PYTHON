import { ApiError, DB, Env, User, nowIso, uid } from "./types";
import { CachedStore, GitHubStore, MemoryStore, Store, mutate, view } from "./store";
import { authenticate, isAdminEmail } from "./auth";
import * as credits from "./credits";
import * as pay from "./razorpay";
import { AiServices, Structured, applyChanges, cleanStructured } from "./services";
import { atsReportPdf, naukriText, resumeDocx, resumePdf, TEMPLATES, toDataUrl } from "./docs";
import { buildParsed, cleanFilename, docxText, pdfText, validateUpload } from "./parse";
import { keywordScore, scoreResume } from "./ats";
import { ocrImage } from "./ai";

type Ctx = { req: Request; env: Env; store: Store; url: URL; params: Record<string, string>; ip: string };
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

async function currentUser(c: Ctx): Promise<User> {
  const a = await authenticate(c.req, c.env);
  limit(`u:${a.id}`, 240);
  return mutate(c.store, "user", (db) => {
    let u = db.users[a.id];
    if (!u) u = db.users[a.id] = { id: a.id, email: a.email, name: a.name, created_at: nowIso(), tier: 0, plan: "free", balance: 0, expires_at: null, free_ats: 2 };
    return u;
  });
}
const requireAdmin = async (c: Ctx) => {
  const u = await currentUser(c);
  if (!isAdminEmail(c.env, u.email)) throw new ApiError(403, "forbidden", "You do not have access to this area.");
  return u;
};

const mePayload = (env: Env, u: User) => ({
  id: u.id, email: u.email, name: u.name, tier: u.tier, plan: credits.PLAN_FOR_TIER[u.tier], credits: credits.effectiveBalance(u), credits_expire_at: u.expires_at,
  free_ats_remaining: u.free_ats, is_admin: isAdminEmail(env, u.email),
  features: Object.fromEntries(Object.entries(credits.FEATURES).map(([f, t]) => [f, u.tier >= t])),
});

const resumeOut = (r: any) => ({ id: r.id, filename: r.filename, file_type: r.file_type, size_bytes: r.size_bytes, created_at: r.created_at, pages: r.parsed.pages, sections: Object.keys(r.parsed.sections).filter((k) => k !== "header").sort(), words: r.parsed.text.split(/\s+/).filter(Boolean).length, source: r.source, parse_notes: r.parsed.parse_notes });

const ai = (c: Ctx, log: any[] = []) => new AiServices(c.env, (e) => log.push(e));

// ------------------------------------------------------------------ basics
route("GET", "/health", async () => ({ status: "ok" }), true);

route("GET", "/me", async (c) => mePayload(c.env, await currentUser(c)));
route("PATCH", "/me", async (c) => {
  const u0 = await currentUser(c);
  const b = await body(c);
  const name = String(b.full_name || "").trim().slice(0, 120);
  if (!name) throw new ApiError(400, "invalid_name", "Please enter your name.");
  const u = await mutate(c.store, "profile", (db) => { db.users[u0.id].name = name; return db.users[u0.id]; });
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
    return { me: mePayload(c.env, db.users[u.id]), counts: { resumes: mine(db.resumes).length, analyses: mine(db.analyses).length, matches: mine(db.matches).length, documents: 0, naukri: mine(db.naukri).length }, recent };
  });
});

// ------------------------------------------------------------------ resumes
route("POST", "/resumes", async (c) => {
  const u = await currentUser(c);
  limit(`up:${u.id}`, 20);
  let file: File | null = null;
  try { const f = (await c.req.formData()).get("file"); if (f && typeof f !== "string") file = f as File; } catch { /* handled below */ }
  if (!file) throw new ApiError(400, "no_file", "Choose a PDF or DOCX file to upload.");
  const data = new Uint8Array(await file.arrayBuffer());
  const name = cleanFilename(file.name);
  const kind = validateUpload(name, file.type, data);
  let text = "", pages = 0, source = "text";
  const notes: string[] = [];
  if (kind === "pdf") { const r = await pdfText(data); text = r.text; pages = r.pages; }
  else if (kind === "docx") { text = docxText(data); pages = Math.max(1, Math.round(text.split(/\s+/).length / 500)); }
  else { text = await ocrImage(c.env, kind === "png" ? "image/png" : "image/jpeg", data); source = "ocr"; pages = 1; notes.push("Read from an image using OCR. Check the text for mistakes."); }
  const parsed = buildParsed(text, pages, notes);
  if (parsed.text.length < 50) throw new ApiError(400, "unreadable_file", kind === "pdf" ? "We could not find readable text. If this is a scanned PDF, upload it as a PNG/JPG image or a DOCX." : "We could not find readable text in that file.");
  const row = { id: uid(), user_id: u.id, filename: name, file_type: kind, size_bytes: data.length, parsed, structured: null, source, created_at: nowIso() };
  await mutate(c.store, "resume uploaded", (db) => {
    if (list(db.resumes, u.id).length >= 20) throw new ApiError(409, "limit_reached", "You have reached the limit of 20 resumes. Delete one first.");
    db.resumes[row.id] = row;
  });
  return resumeOut(row);
});
route("GET", "/resumes", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.resumes, u.id).map(resumeOut)); });
route("GET", "/resumes/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const r = owned(db.resumes, c.params.id, u.id, "resume"); return { ...resumeOut(r), text: r.parsed.text, structured: r.structured }; }); });
route("GET", "/resumes/:id/download", async (c) => {
  const u = await currentUser(c);
  const r = await view(c.store, (db) => owned(db.resumes, c.params.id, u.id, "resume"));
  return { url: toDataUrl(new TextEncoder().encode(r.parsed.text), "text/plain"), filename: r.filename.replace(/\.\w+$/, "") + "-extracted.txt" };
});
const dropResume = (db: DB, id: string) => {
  delete db.resumes[id];
  for (const t of [db.analyses, db.matches, db.naukri]) for (const [k, v] of Object.entries<any>(t)) if (v.resume_id === id) delete t[k];
};
route("DELETE", "/resumes/:id", async (c) => { const u = await currentUser(c); await mutate(c.store, "resume deleted", (db) => { owned(db.resumes, c.params.id, u.id, "resume"); dropResume(db, c.params.id); }); return { deleted: true }; });

// ------------------------------------------------------------------ AI jobs (run inline; result stored under the job id)
async function runJob(c: Ctx, u: User, kind: string, charge: { op?: string; free?: boolean }, exec: () => Promise<{ result: any; save: (db: DB) => void }>) {
  limit(`ai:${u.id}`, 12);
  const id = uid();
  await mutate(c.store, `charge ${kind}`, (db) => {
    const user = db.users[u.id];
    if (charge.free) credits.useFreeAts(db, user, id); else if (charge.op) credits.spend(db, user, charge.op, id);
    db.jobs[id] = { id, user_id: u.id, kind, status: "running", result: null, error: "", created_at: nowIso() };
  });
  try {
    const { result, save } = await exec();
    await mutate(c.store, `done ${kind}`, (db) => { save(db); db.jobs[id].status = "done"; db.jobs[id].result = result; });
    return { id, kind, status: "done", result, error: "" };
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : "The AI service could not complete this request.";
    await mutate(c.store, `failed ${kind}`, (db) => {
      const user = db.users[u.id];
      if (charge.free) credits.restoreFreeAts(db, user, id); else credits.restore(db, user, id);
      db.jobs[id].status = "failed"; db.jobs[id].error = msg;
      db.ai_log.push({ at: nowIso(), operation: kind, model: "ai", error: String((e as Error)?.message || e).slice(0, 200) });
      db.ai_log = db.ai_log.slice(-200);
    }).catch(() => {});
    throw e instanceof ApiError ? e : new ApiError(502, "ai_failed", msg);
  }
}

const saveJd = (db: DB, userId: string, text: string, title: string) => { const id = uid(); db.jds[id] = { id, user_id: userId, title: title.slice(0, 160), text: text.slice(0, 20000), requirements: null, created_at: nowIso() }; return id; };

route("POST", "/jobs/ats", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const jd = String(b.job_description || "").trim().slice(0, 20000);
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"));
  if (jd) credits.requireFeature(u, "ats_detailed");
  const basic = u.tier === 0;
  return runJob(c, u, "ats", basic ? { free: true } : { op: "ats_detailed" }, async () => {
    const svc = ai(c);
    const req = jd ? await svc.extractRequirements(jd, String(b.job_title || "")) : undefined;
    const report = scoreResume(resume.parsed, req);
    const advice = await svc.advice(resume.parsed.text, report);
    if (basic) advice.recommendations = advice.recommendations.slice(0, 3);
    const aid = uid();
    return { result: { analysis_id: aid, score: report.score }, save: (db) => { db.analyses[aid] = { id: aid, user_id: u.id, resume_id: resume.id, mode: basic ? "basic" : "detailed", score: report.score, report, advice, created_at: nowIso() }; } };
  });
});

route("POST", "/jobs/match", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "job_match");
  const b = await body(c);
  const jd = String(b.job_description || "").trim();
  if (jd.length < 40) throw new ApiError(400, "jd_too_short", "Paste the full job description (at least 40 characters).");
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"));
  const title = String(b.job_title || "").slice(0, 160);
  return runJob(c, u, "match", { op: "job_match" }, async () => {
    const svc = ai(c);
    const req = await svc.extractRequirements(jd, title);
    const [, , detail] = keywordScore(req, resume.parsed.text);
    const wr = req.required_skills.length * 3 + [...req.preferred_skills, ...req.tools].length;
    const got = detail.weighted_got;
    const score = wr ? Math.round((100 * got) / wr) : 0;
    const insight = await svc.matchInsight(resume.parsed.text, req, detail);
    const mid = uid();
    const result = {
      requirements: req, existing_skills: detail.matching, unverified_skills: [...detail.missing_required, ...detail.missing_preferred], missing_required: detail.missing_required, required_coverage: detail.required_coverage, insight,
      note: "Existing skills are supported by your resume. Unverified skills appear in the job description but are not established by your resume and will never be added automatically.",
    };
    return { result: { match_id: mid, score }, save: (db) => { db.matches[mid] = { id: mid, user_id: u.id, resume_id: resume.id, job_title: title || req.title, score, result, created_at: nowIso() }; } };
  });
});

route("POST", "/jobs/optimize", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "optimize");
  const b = await body(c);
  const template = String(b.template || "classic_ats");
  if (!TEMPLATES[template]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"));
  const confirmed = (Array.isArray(b.confirmed_facts) ? b.confirmed_facts : []).map((x: any) => String(x).trim().slice(0, 300)).filter(Boolean).slice(0, 20);
  const jd = String(b.job_description || "").trim().slice(0, 20000);
  return runJob(c, u, "optimize", { op: "optimize" }, async () => {
    const svc = ai(c);
    const structured: Structured = resume.structured ? cleanStructured(resume.structured) : await svc.extractStructure(resume.parsed.text);
    const out = await svc.optimize(structured, jd, String(b.job_title || ""), confirmed);
    const vid = uid();
    const content = { ...out.optimized, _review: { original: structured, changes: out.changes, questions: out.questions, dropped_unverified: out.dropped_unverified, confirmed } };
    return {
      result: { version_id: vid, changes: out.changes.length, questions: out.questions },
      save: (db) => {
        db.resumes[resume.id] && (db.resumes[resume.id].structured = structured);
        db.versions[vid] = { id: vid, user_id: u.id, resume_id: resume.id, title: `${structured.name || "Resume"} - optimized`, template, content, kind: "optimized", version_no: 1, history: [], created_at: nowIso(), updated_at: nowIso() };
      },
    };
  });
});

const naukriOptions = (o: any = {}) => {
  const n = (v: any, d: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, Number(v) || d));
  return {
    role: String(o.role || "").slice(0, 120), experience: String(o.experience || "").slice(0, 40), technologies: String(o.technologies || "").slice(0, 300), industry: String(o.industry || "").slice(0, 120), location: String(o.location || "").slice(0, 120),
    focus: ["ai", "qa", "python", "balanced"].includes(o.focus) ? o.focus : "balanced",
    limits: { headline: n(o.headline_limit, 120, 30, 250), summary: n(o.summary_limit, 1000, 100, 4000), role_desc: n(o.role_desc_limit, 250, 60, 250), key_skills: n(o.key_skills, 30, 5, 50) },
  };
};

route("POST", "/jobs/naukri", async (c) => {
  const u = await currentUser(c);
  credits.requireFeature(u, "naukri");
  const b = await body(c);
  const resume = await view(c.store, (db) => owned(db.resumes, String(b.resume_id), u.id, "resume"));
  const options = naukriOptions(b.options);
  return runJob(c, u, "naukri", { op: "naukri" }, async () => {
    const sections = await ai(c).naukri(resume.parsed.text, options);
    const nid = uid();
    return { result: { naukri_id: nid }, save: (db) => { db.naukri[nid] = { id: nid, user_id: u.id, resume_id: resume.id, options, sections, created_at: nowIso() }; } };
  });
});

route("GET", "/jobs/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const j = owned(db.jobs, c.params.id, u.id, "job"); return { id: j.id, kind: j.kind, status: j.status, result: j.status === "done" ? j.result : null, error: j.status === "failed" ? j.error : "" }; }); });

// ------------------------------------------------------------------ results
route("GET", "/analyses", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.analyses, u.id).slice(0, 50).map((a: any) => ({ id: a.id, resume_id: a.resume_id, score: a.score, mode: a.mode, created_at: a.created_at }))); });
route("GET", "/analyses/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const a = owned(db.analyses, c.params.id, u.id, "analysis"); return { id: a.id, resume_id: a.resume_id, mode: a.mode, score: a.score, report: a.report, advice: a.advice, created_at: a.created_at }; }); });

const download = async (c: Ctx, u: User, feature: string, filename: string, bytes: Uint8Array, mime: string) => {
  await mutate(c.store, "download", (db) => {
    const user = db.users[u.id];
    credits.requireFeature(user, feature);
    if (user.tier === 1 && db.ledger.filter((l) => l.user_id === u.id && l.type === "download").length >= 5) throw new ApiError(402, "upgrade_required", "The Starter plan includes 5 downloads. Upgrade to Professional for unlimited downloads.", { required_plan: "professional" });
    db.ledger.push({ id: uid(), user_id: u.id, type: "download", change: 0, ref: filename, balance_after: user.balance, at: nowIso() });
  });
  return { id: uid(), filename, url: toDataUrl(bytes, mime) };
};

route("POST", "/analyses/:id/report", async (c) => {
  const u = await currentUser(c);
  const a = await view(c.store, (db) => owned(db.analyses, c.params.id, u.id, "analysis"));
  return download(c, u, "download_pdf", `ATS-report-${a.score}.pdf`, await atsReportPdf(a.report, a.advice, a.score), "application/pdf");
});

route("GET", "/matches", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.matches, u.id).slice(0, 50).map((m: any) => ({ id: m.id, resume_id: m.resume_id, score: m.score, created_at: m.created_at }))); });
route("GET", "/matches/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const m = owned(db.matches, c.params.id, u.id, "match"); return { id: m.id, score: m.score, result: m.result, job_title: m.job_title, created_at: m.created_at }; }); });

route("GET", "/naukri", async (c) => { const u = await currentUser(c); return view(c.store, (db) => list(db.naukri, u.id).slice(0, 30).map((n: any) => ({ id: n.id, resume_id: n.resume_id, created_at: n.created_at }))); });
route("GET", "/naukri/:id", async (c) => { const u = await currentUser(c); return view(c.store, (db) => { const n = owned(db.naukri, c.params.id, u.id, "profile"); return { id: n.id, options: n.options, sections: n.sections, created_at: n.created_at }; }); });
route("PUT", "/naukri/:id", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  if (!b.sections || typeof b.sections !== "object") throw new ApiError(400, "invalid", "Nothing to save.");
  await mutate(c.store, "naukri edit", (db) => { owned(db.naukri, c.params.id, u.id, "profile").sections = b.sections; });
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
  const out = await ai(c).naukri(text, n.options, section);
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

route("GET", "/templates", async (c) => { const u = await currentUser(c); return Object.entries(TEMPLATES).map(([id, t]) => ({ id, name: t.name, premium: t.premium, description: t.desc, accent: t.accent, locked: t.premium && u.tier < credits.FEATURES.premium_templates })); });

route("POST", "/documents", async (c) => {
  const u = await currentUser(c);
  const b = await body(c);
  const format = b.format === "docx" ? "docx" : "pdf";
  const v = await view(c.store, (db) => owned(db.versions, String(b.version_id), u.id, "resume draft"));
  const template = String(b.template || v.template);
  if (!TEMPLATES[template]) throw new ApiError(400, "invalid_template", "That template does not exist.");
  if (TEMPLATES[template].premium) credits.requireFeature(u, "premium_templates");
  const content = cleanStructured(publicContent(v.content));
  const base = (content.name || v.title || "resume").replace(/[^\w\- ]/g, "").trim().replace(/\s+/g, "-").slice(0, 60) || "resume";
  if (format === "pdf") return download(c, u, "download_pdf", `${base}.pdf`, await resumePdf(content, template), "application/pdf");
  return download(c, u, "download_docx", `${base}.docx`, resumeDocx(content), "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
});

// ------------------------------------------------------------------ billing
route("GET", "/plans", async (c) => ({ plans: credits.PLANS, policy: credits.POLICY, payments_enabled: pay.configured(c.env) }), true);

const orderRoute: Handler = async (c) => { const u = await currentUser(c); limit(`pay:${u.id}`, 10); const b = await body(c); return pay.createOrder(c.env, c.store, u.id, String(b.plan_id || "")); };
const verifyRoute: Handler = async (c) => { const u = await currentUser(c); limit(`pay:${u.id}`, 20); const b = await body(c); return pay.verifyPayment(c.env, c.store, u.id, String(b.razorpay_order_id || ""), String(b.razorpay_payment_id || ""), String(b.razorpay_signature || "")); };
route("POST", "/payments/order", orderRoute);
route("POST", "/payments/confirm", verifyRoute);
route("POST", "/create-order", orderRoute); // aliases matching the standard Razorpay integration names
route("POST", "/verify-payment", verifyRoute);
route("POST", "/payments/webhook", async (c) => pay.handleWebhook(c.env, c.store, await c.req.text(), c.req.headers.get("x-razorpay-signature") || "", c.req.headers.get("x-razorpay-event-id") || ""), true);

route("GET", "/billing", async (c) => {
  const u = await currentUser(c);
  return view(c.store, (db) => ({
    me: mePayload(c.env, db.users[u.id]),
    payments: list(db.payments, u.id).map((p: any) => ({ id: p.id, payment_id: p.razorpay_payment_id, amount_inr: p.amount_paise / 100, currency: p.currency, status: p.status, method: p.method, plan: db.orders[p.order_id]?.plan_id || "", created_at: p.created_at })),
    transactions: db.ledger.filter((l) => l.user_id === u.id && l.type !== "download").slice(-50).reverse(),
  }));
});

// ------------------------------------------------------------------ account
const userData = (db: DB, id: string) => ({ profile: db.users[id], resumes: list(db.resumes, id), analyses: list(db.analyses, id), matches: list(db.matches, id), naukri: list(db.naukri, id), drafts: list(db.versions, id), payments: list(db.payments, id), ledger: db.ledger.filter((l) => l.user_id === id) });
route("GET", "/account/export", async (c) => { const u = await currentUser(c); return view(c.store, (db) => userData(db, u.id)); });
route("DELETE", "/account/resumes", async (c) => { const u = await currentUser(c); await mutate(c.store, "resumes cleared", (db) => { for (const r of list(db.resumes, u.id)) dropResume(db, (r as any).id); }); return { deleted: true }; });
const purge = (db: DB, id: string) => {
  for (const t of [db.resumes, db.analyses, db.matches, db.naukri, db.versions, db.jobs, db.jds]) for (const [k, v] of Object.entries<any>(t)) if (v.user_id === id) delete t[k];
  db.ledger = db.ledger.filter((l) => l.user_id !== id);
  delete db.users[id];
};
route("DELETE", "/account", async (c) => { const u = await currentUser(c); await mutate(c.store, "account deleted", (db) => purge(db, u.id)); return { deleted: true }; });

// ------------------------------------------------------------------ admin (access comes ONLY from the ADMIN_EMAILS secret)
const TABLES = ["resumes", "analyses", "matches", "naukri", "versions", "jobs", "jds", "orders", "payments"] as const;
route("GET", "/admin/overview", async (c) => {
  await requireAdmin(c);
  return view(c.store, (db) => {
    const paid = Object.values<any>(db.payments).filter((p) => p.status === "paid");
    return { users: Object.keys(db.users).length, resumes: Object.keys(db.resumes).length, analyses: Object.keys(db.analyses).length, matches: Object.keys(db.matches).length, orders: Object.keys(db.orders).length, paid_payments: paid.length, revenue_inr: paid.reduce((a, p) => a + p.amount_paise, 0) / 100, credits_outstanding: Object.values(db.users).reduce((a, u) => a + credits.effectiveBalance(u), 0) };
  });
});
route("GET", "/admin/health", async (c) => { await requireAdmin(c); return { database: "ok", storage_backend: "github-json", ai_configured: !!c.env.NVIDIA_API_KEY, payments_configured: pay.configured(c.env), auth_configured: !!c.env.SUPABASE_URL, environment: "production" }; });
route("GET", "/admin/failures", async (c) => { await requireAdmin(c); return view(c.store, (db) => ({ ai: db.ai_log.filter((a) => a.error).slice(-30).reverse(), payments: Object.values<any>(db.payments).filter((p) => p.status === "failed").slice(-30).map((p) => ({ payment_id: p.razorpay_payment_id, amount_inr: p.amount_paise / 100, at: p.created_at })) })); });
route("GET", "/admin/audit", async (c) => { await requireAdmin(c); return view(c.store, (db) => db.audit.slice(-150).reverse()); });
route("GET", "/admin/data", async (c) => {
  await requireAdmin(c);
  return view(c.store, (db) => ({
    tables: { users: Object.keys(db.users).length, ...Object.fromEntries(TABLES.map((t) => [t, Object.keys(db[t]).length])) },
    users: Object.values(db.users).map((u) => ({ id: u.id, email: u.email, name: u.name, plan: u.plan, credits: credits.effectiveBalance(u), created_at: u.created_at, resumes: list(db.resumes, u.id).length, drafts: list(db.versions, u.id).length })),
  }));
});
route("GET", "/admin/table/:name", async (c) => {
  await requireAdmin(c);
  const name = c.params.name as (typeof TABLES)[number];
  if (!TABLES.includes(name)) throw new ApiError(404, "not_found", "Unknown table.");
  return view(c.store, (db) => Object.values<any>(db[name]).slice(-100).reverse().map((r) => {
    const { parsed, structured, content, report, advice, result, sections, text, ...rest } = r; // large or personal bodies stay out of the list view
    return { ...rest, ...(parsed ? { words: parsed.text.split(/\s+/).length } : {}) };
  }));
});
route("DELETE", "/admin/users/:id", async (c) => {
  const admin = await requireAdmin(c);
  if (c.params.id === admin.id) throw new ApiError(400, "invalid", "You cannot delete your own account here.");
  await mutate(c.store, "admin deleted user", (db) => {
    if (!db.users[c.params.id]) throw new ApiError(404, "not_found", "User not found.");
    db.audit.push({ id: uid(), actor: admin.id, action: "delete_user", target: c.params.id, detail: db.users[c.params.id].email, created_at: nowIso() });
    purge(db, c.params.id);
  });
  return { deleted: true };
});
route("DELETE", "/admin/records/:table/:id", async (c) => {
  const admin = await requireAdmin(c);
  const name = c.params.table as (typeof TABLES)[number];
  if (!TABLES.includes(name)) throw new ApiError(404, "not_found", "Unknown table.");
  await mutate(c.store, `admin deleted ${name}`, (db) => {
    if (!db[name][c.params.id]) throw new ApiError(404, "not_found", "Record not found.");
    if (name === "resumes") dropResume(db, c.params.id); else delete db[name][c.params.id];
    db.audit.push({ id: uid(), actor: admin.id, action: "delete_record", target: `${name}/${c.params.id}`, detail: "", created_at: nowIso() });
  });
  return { deleted: true };
});

// ------------------------------------------------------------------ entry point
let defaultStore: Store | null = null;
export async function handle(req: Request, env: Env, store?: Store): Promise<Response> {
  try {
    const url = new URL(req.url);
    const ip = req.headers.get("cf-connecting-ip") || "local";
    limit(`ip:${ip}`, 300);
    const origin = req.headers.get("origin");
    if (origin && env.ALLOWED_ORIGIN && origin !== env.ALLOWED_ORIGIN && origin !== url.origin) throw new ApiError(403, "forbidden_origin", "This origin is not allowed.");
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: { ...SEC, "Access-Control-Allow-Origin": origin || url.origin, "Access-Control-Allow-Headers": "authorization, content-type", "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE" } });
    store ??= defaultStore ??= env.DEV_MEMORY_DB === "1" ? new MemoryStore() : new CachedStore(new GitHubStore(env));
    for (const r of routes) {
      if (r.method !== req.method) continue;
      const m = r.re.exec(url.pathname);
      if (!m) continue;
      const out = await r.fn({ req, env, store, url, params: m.groups || {}, ip });
      return json(out);
    }
    throw new ApiError(404, "not_found", "That endpoint does not exist.");
  } catch (e) {
    if (e instanceof ApiError) return json({ error: { code: e.code, message: e.message, ...e.extra } }, e.status);
    console.error("unhandled", e instanceof Error ? e.message : e);
    return json({ error: { code: "server_error", message: "Something went wrong on our side. Please try again." } }, 500);
  }
}
