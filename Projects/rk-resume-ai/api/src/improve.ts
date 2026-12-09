import { buildParsed } from "./parse";
import { keywordScore, scoreResume } from "./ats";
import { Structured, cleanStructured } from "./services";

/** Plain text of a structured resume, used for the rule-based score. */
export function textOf(r: Structured): string {
  return [
    r.name, r.headline, [r.contact.email, r.contact.phone, r.contact.location, ...r.contact.links].filter(Boolean).join(" | "),
    r.summary && `Summary\n${r.summary}`,
    r.experience.length ? `Experience\n${r.experience.map((e: any) => `${e.title}, ${e.company} ${e.start} - ${e.end}\n${e.bullets.map((x: string) => "• " + x).join("\n")}`).join("\n")}` : "",
    r.education.length ? `Education\n${r.education.map((e: any) => `${e.degree}, ${e.institution} ${e.start} - ${e.end}`).join("\n")}` : "",
    r.skills.some((g) => g.items.length) ? `Skills\n${r.skills.map((g) => g.items.join(", ")).join(", ")}` : "",
    r.projects.length ? `Projects\n${r.projects.map((p: any) => `${p.name}\n${[p.description, ...p.bullets.map((x: string) => "• " + x)].filter(Boolean).join("\n")}`).join("\n")}` : "",
    r.certifications.length ? `Certifications\n${r.certifications.join("\n")}` : "",
    r.achievements.length ? `Achievements\n${r.achievements.join("\n")}` : "",
    r.languages?.length ? `Languages\n${r.languages.join(", ")}` : "",
    ...(r.custom || []).filter((c) => c.items.length).map((c) => `${c.title || "Additional information"}\n${c.items.map((x) => "• " + x).join("\n")}`),
  ].filter(Boolean).join("\n");
}

/** The resume as the ATS scorer reads it. Page count follows the amount of text (about 600 words a page). */
export function draftParsed(r: Structured) {
  const text = textOf(r);
  const p = buildParsed(text, Math.max(1, Math.ceil(text.split(/\s+/).filter(Boolean).length / 600)));
  if ((r.custom || []).some((c) => c.items.length)) p.sections.custom = (r.custom || []).map((c) => c.title).join(", ");
  return p;
}
export const scoreOf = (r: Structured, req?: any) => scoreResume(draftParsed(r), req);

export const RECOMMENDED_ORDER = ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"];

const hasNum = (s: string) => /\d/.test(s);
const words = (s: string) => (s.match(/[A-Za-z][A-Za-z+#.\-]+/g) || []).length;
const STRONG = /^(built|developed|designed|implemented|led|managed|created|delivered|automated|engineered|optimized|improved|reduced|increased|launched|migrated|integrated|tested|validated|analy[sz]ed|owned|drove|established|standardi[sz]ed|maintained|deployed|executed|configured|wrote|conducted|coordinated|streamlined|enabled|tuned|architected|resolved|documented|trained|mentored|collaborated|ensured|performed|supported|partnered)\b/i;

/** Split inline "•" runs into separate bullets, strip leading symbols, capitalise, drop duplicates. */
export function cleanBullets(list: string[]): string[] {
  const out: string[] = [];
  for (const raw of list) {
    for (const part of String(raw).split(/\s[•▪●◦]\s|\n/)) {
      let b = part.replace(/^[\s•\-–—*▪●◦]+/, "").replace(/\s+/g, " ").trim();
      if (b.length < 3) continue;
      b = b[0].toUpperCase() + b.slice(1);
      if (!out.some((x) => x.toLowerCase() === b.toLowerCase())) out.push(b);
    }
  }
  return out;
}
const bulletsNeedCleaning = (r: Structured) => [...r.experience, ...r.projects].some((x: any) => JSON.stringify(cleanBullets(x.bullets)) !== JSON.stringify(x.bullets));

export function cleanSkills(r: Structured): Structured["skills"] {
  const seen = new Set<string>(), items: string[] = [];
  const add = (s: string) => { const t = s.trim(); if (t && t.length < 60 && !seen.has(t.toLowerCase())) { seen.add(t.toLowerCase()); items.push(t); } };
  r.skills.forEach((g) => g.items.forEach(add));
  r.projects.forEach((p: any) => (p.tech || []).forEach(add)); // technologies already named in the user's own projects
  return items.length ? [{ group: "Core Skills", items: items.slice(0, 40) }] : [];
}
const skillsNeedWork = (r: Structured) => { const next = cleanSkills(r)[0]?.items || [], cur = r.skills.flatMap((g) => g.items); return next.length > cur.length || (cur.length && new Set(cur.map((s) => s.toLowerCase())).size < cur.length); };

export type Kind = "normalize_bullets" | "skills_cleanup" | "section_order" | "ai_summary" | "ai_headline" | "ai_bullets" | "ai_project" | "ai_tailor";
export interface Suggestion { id: string; kind: Kind; index?: number; title: string; why: string; impact: number; paid: boolean; target: string }

const SAMPLE_SUMMARY = "Experienced professional with a proven record of delivering reliable results across projects, collaborating with teams and applying strong technical skills to solve real problems for customers every day.";
const strongOpen = (b: string) => (STRONG.test(b) || !b ? b : "Delivered " + b[0].toLowerCase() + b.slice(1));

/** The improvement plan: free instant fixes plus AI-written improvements (1 credit each).
 *  `impact` is MEASURED, never guessed: free fixes are applied to a copy and re-scored; for an AI rewrite it is the most the score can gain if every weak line is fixed.
 *  Nothing here changes the resume; it only describes what could. */
export function buildPlan(r: Structured, hasJd: boolean, req?: any): Suggestion[] {
  const out: Suggestion[] = [];
  const base = scoreOf(r, req).score;
  const est = (next: Structured) => Math.max(0, scoreOf(next, req).score - base);
  if (bulletsNeedCleaning(r)) out.push({ id: "normalize_bullets", kind: "normalize_bullets", title: "Clean up bullet points", why: "Some bullets run together, start with symbols or repeat. ATS parsers read clean, separate bullets best.", impact: est(applyFree("normalize_bullets", r)), paid: false, target: "Experience & projects" });
  if (skillsNeedWork(r) || !r.skills.some((g) => g.items.length)) out.push({ id: "skills_cleanup", kind: "skills_cleanup", title: "Build a clear skills section", why: "ATS matches your skills list against job posts. We merge duplicates and add technologies already named in your projects.", impact: est(applyFree("skills_cleanup", r)), paid: false, target: "Skills" });
  if (!r.section_order?.length) out.push({ id: "section_order", kind: "section_order", title: "Use the recommended section order", why: "Summary, skills, then experience is the order recruiters and ATS expect.", impact: 0, paid: false, target: "Layout" });
  if (!r.summary || words(r.summary) < 25 || !hasNum(r.summary)) out.push({ id: "ai_summary", kind: "ai_summary", title: r.summary ? "Strengthen your summary" : "Write a professional summary", why: "A focused 3–4 line summary is the most-read part of a resume.", impact: est({ ...r, summary: words(r.summary) >= 25 ? r.summary : SAMPLE_SUMMARY }), paid: true, target: "Summary" });
  if (!r.headline || r.headline.length > 110) out.push({ id: "ai_headline", kind: "ai_headline", title: "Sharpen your headline", why: "A short role headline under your name helps recruiters place you instantly.", impact: 0, paid: true, target: "Headline" });
  r.experience.slice(0, 4).forEach((e: any, i: number) => {
    const weak = e.bullets.length && (e.bullets.filter((b: string) => !STRONG.test(b)).length >= Math.ceil(e.bullets.length / 2) || !e.bullets.some(hasNum));
    if (e.bullets.length && (weak || i === 0)) {
      const n = structuredClone(r); n.experience[i].bullets = e.bullets.map(strongOpen);
      out.push({ id: `ai_bullets_${i}`, kind: "ai_bullets", index: i, title: `Rewrite achievements — ${e.title || "role"}${e.company ? ` at ${e.company}` : ""}`, why: "Lead with action verbs and keep every fact. Metrics are only used if they are already in your resume.", impact: est(n), paid: true, target: e.title || "Experience" });
    }
  });
  r.projects.slice(0, 2).forEach((p: any, i: number) => {
    if (!p.bullets.length) return;
    const n = structuredClone(r); n.projects[i].bullets = p.bullets.map(strongOpen);
    out.push({ id: `ai_project_${i}`, kind: "ai_project", index: i, title: `Polish project — ${p.name || "project"}`, why: "Clear, outcome-focused project lines stand out for technical roles.", impact: est(n), paid: true, target: p.name || "Projects" });
  });
  if (hasJd) out.push({ id: "ai_tailor", kind: "ai_tailor", title: "Tailor to the job description", why: "Re-emphasise the experience that matches this role, using only what your resume already says.", impact: 0, paid: true, target: "Whole resume" });
  return out;
}

/** Instant, free fixes. Pure functions of the resume. */
export function applyFree(kind: Kind, r: Structured): Structured {
  const n = structuredClone(cleanStructured(r));
  if (kind === "normalize_bullets") { n.experience.forEach((e: any) => { e.bullets = cleanBullets(e.bullets); }); n.projects.forEach((p: any) => { p.bullets = cleanBullets(p.bullets); }); }
  else if (kind === "skills_cleanup") n.skills = cleanSkills(n);
  else if (kind === "section_order") n.section_order = RECOMMENDED_ORDER;
  return n;
}

/** Adds skills the user confirmed they really have (job-specific mode). Never adds anything the user did not pick. */
export function addSkills(r: Structured, skills: string[]): Structured {
  const n = structuredClone(cleanStructured(r));
  const have = new Set(n.skills.flatMap((g) => g.items.map((s) => s.toLowerCase())));
  const add = skills.map((s) => s.trim().slice(0, 60)).filter((s) => s && !have.has(s.toLowerCase()));
  if (!add.length) return n;
  if (!n.skills.length) n.skills = [{ group: "Core Skills", items: [] }];
  n.skills[0].items.push(...add);
  return n;
}

/* ------------------------------------------------------------------ persistent improvement session */
export interface Applied { id: string; kind: Kind | "add_skills"; title: string; paid: boolean; gain: number; summary: string[]; changes: { before: string; after: string }[]; at: string }
export interface ImproveState {
  id: string; user_id: string; resume_id: string; base: number; content: Structured; applied: Applied[]; history: { id: string; content: Structured }[]; jd: string; updated_at: string;
  /** Rule-based score of the untouched resume; the displayed score is base + (current score - raw0), so every point shown is a point really measured. */
  raw0?: number;
  /** Job-specific session: the requirements the score is measured against. */
  req?: any; job_title?: string; analysis_id?: string;
}

const bulletsOf = (r: Structured) => [...r.experience, ...r.projects].flatMap((x: any) => x.bullets as string[]);
const lines = (a: string[], b: string[]) => { const out: { before: string; after: string }[] = []; for (let i = 0; i < Math.min(a.length, b.length) && out.length < 3; i++) if (a[i] !== b[i]) out.push({ before: a[i], after: b[i] }); return out; };

/** Exactly what a FREE improvement will do to this resume, written from the user's own content. Premium details are never produced here. */
export function describeFree(kind: Kind, r: Structured): { detail: string[]; example?: { before: string; after: string } } {
  const next = applyFree(kind, r);
  if (kind === "normalize_bullets") {
    const a = bulletsOf(r), b = bulletsOf(next);
    const symbols = a.filter((x) => /^[\s•\-–—*▪●◦]/.test(x)).length, merged = Math.max(0, b.length - a.length), dupes = Math.max(0, a.length - b.length);
    const detail = [`Reviews ${a.length} bullet${a.length === 1 ? "" : "s"} across your roles and projects.`];
    if (merged) detail.push(`Splits ${merged} run-together bullet${merged === 1 ? "" : "s"} into separate lines.`);
    if (symbols) detail.push(`Removes leading symbols from ${symbols} bullet${symbols === 1 ? "" : "s"}.`);
    if (dupes) detail.push(`Removes ${dupes} duplicate line${dupes === 1 ? "" : "s"}.`);
    detail.push("Capitalises each bullet. Your wording and facts are not changed.");
    const ex = lines(a, b)[0];
    return { detail, example: ex };
  }
  if (kind === "skills_cleanup") {
    const cur = r.skills.flatMap((g) => g.items), nx = next.skills.flatMap((g) => g.items);
    const added = nx.filter((s) => !cur.some((c) => c.toLowerCase() === s.toLowerCase()));
    const dupes = cur.length - new Set(cur.map((s) => s.toLowerCase())).size;
    const detail = [`Combines your skills into one clear, scannable list (${nx.length} skills).`];
    if (dupes > 0) detail.push(`Merges ${dupes} duplicate skill${dupes === 1 ? "" : "s"}.`);
    if (added.length) detail.push(`Adds ${added.length} technolog${added.length === 1 ? "y" : "ies"} you already named in your projects: ${added.slice(0, 6).join(", ")}${added.length > 6 ? "…" : ""}.`);
    return { detail };
  }
  return { detail: ["Reorders sections to: " + RECOMMENDED_ORDER.map((s) => s[0].toUpperCase() + s.slice(1)).join(" → ") + ".", "No text is changed, only the order."] };
}

/** The score shown to the user: the starting score plus the REAL change measured by re-scoring the resume as it is now. */
export const scoreFor = (s: ImproveState) => {
  const now = s.raw0 === undefined ? s.base + s.applied.reduce((a, x) => a + x.gain, 0) : s.base + scoreOf(s.content, s.req).score - s.raw0;
  return Math.max(0, Math.min(100, Math.round(now)));
};

/** The API view of a session. Paid suggestions are returned LOCKED: no description of the change, only its headline. */
export function stateView(s: ImproveState, hasJd: boolean, extra: Record<string, unknown> = {}) {
  const done = new Set(s.applied.map((a) => a.id));
  const pending = buildPlan(s.content, hasJd, s.req).filter((x) => !done.has(x.id));
  const score = scoreFor(s);
  const suggestions = pending.map((x) => x.paid
    ? { id: x.id, kind: x.kind, title: x.title, impact: x.impact, paid: true, locked: true, target: x.target }
    : { ...x, locked: false, ...describeFree(x.kind, s.content) });
  let job: Record<string, unknown> | undefined;
  if (s.req) {
    const d = keywordScore(s.req, textOf(s.content))[2];
    const missing: string[] = [...(d.missing_required || []), ...(d.missing_preferred || [])];
    job = { title: s.job_title || s.req.title || "", matching: d.matching, missing_required: d.missing_required, missing_preferred: d.missing_preferred, coverage: d.required_coverage, can_add: missing.slice(0, 20) };
  }
  const now = scoreOf(s.content, s.req);
  const analysis = {
    categories: Object.fromEntries(Object.entries<any>(now.categories).map(([k, v]) => [k, { score: v.score, max: v.max, label: v.label || "" }])),
    failed: Object.entries<any>(now.categories).flatMap(([k, v]) => v.checks.filter((x: any) => !x.passed).map((x: any) => ({ category: k, check: x.check, lost: Math.round((x.max - x.points) * 10) / 10 }))).sort((a, b) => b.lost - a.lost),
    missing_sections: now.missing_sections,
  };
  return { content: s.content, score, base: s.base, potential: Math.min(100, score + pending.reduce((a, x) => a + x.impact, 0)), applied: s.applied, suggestions, tips: manualTips(s.content), can_undo: s.history.length > 0, mode: s.req ? "job" : "general", analysis, ...(job ? { job } : {}), ...extra };
}

/** Things only the user can fix (we never invent facts). */
export function manualTips(r: Structured): string[] {
  const t: string[] = [];
  if (!r.contact.email) t.push("Add a professional email address to your header.");
  if (!r.contact.phone) t.push("Add a phone number so recruiters can reach you.");
  if (!r.contact.links.length) t.push("Add your LinkedIn or portfolio link — it builds trust and earns ATS points.");
  if (!r.contact.location) t.push("Add your city and country; many roles filter by location.");
  if (!r.education.length) t.push("Add an Education section with degree, institution and year.");
  if (r.experience.some((e: any) => !e.start || !e.end)) t.push("Give a start and end date (month and year) for every role.");
  if (r.experience.some((e: any) => e.bullets.length > 7)) t.push("Keep each role to 4–6 bullets; trim older or minor ones.");
  if (r.experience.some((e: any) => e.bullets.length && e.bullets.length < 3)) t.push("Give each recent role at least 3 achievement bullets.");
  if (!bulletsOf(r).some((b) => /\d/.test(b))) t.push("Add real numbers (%, time saved, volume) to your strongest 2–3 bullets — only figures you can stand behind.");
  if (r.skills.flatMap((g) => g.items).length < 8) t.push("List at least 8 relevant skills and tools you genuinely use.");
  if (!r.certifications.length) t.push("List relevant certifications if you have any.");
  if (!r.languages?.length && !(r.custom || []).length) t.push("Add a Languages section (and any volunteering or training) — extra sections add context and ATS points.");
  return t.slice(0, 8);
}
export { lines as changedLines };