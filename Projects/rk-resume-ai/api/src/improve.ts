import { buildParsed } from "./parse";
import { scoreResume } from "./ats";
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
  ].filter(Boolean).join("\n");
}
export const scoreOf = (r: Structured) => scoreResume(buildParsed(textOf(r), 1), undefined);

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

/** The improvement plan: free instant fixes plus AI-written improvements (1 credit each). Nothing here changes the resume; it only describes what could. */
export function buildPlan(r: Structured, hasJd: boolean): Suggestion[] {
  const out: Suggestion[] = [];
  if (bulletsNeedCleaning(r)) out.push({ id: "normalize_bullets", kind: "normalize_bullets", title: "Clean up bullet points", why: "Some bullets run together, start with symbols or repeat. ATS parsers read clean, separate bullets best.", impact: 3, paid: false, target: "Experience & projects" });
  if (skillsNeedWork(r) || !r.skills.some((g) => g.items.length)) out.push({ id: "skills_cleanup", kind: "skills_cleanup", title: "Build a clear skills section", why: "ATS matches your skills list against job posts. We merge duplicates and add technologies already named in your projects.", impact: 3, paid: false, target: "Skills" });
  if (!r.section_order?.length) out.push({ id: "section_order", kind: "section_order", title: "Use the recommended section order", why: "Summary, skills, then experience is the order recruiters and ATS expect.", impact: 1, paid: false, target: "Layout" });
  if (!r.summary || words(r.summary) < 25 || !hasNum(r.summary)) out.push({ id: "ai_summary", kind: "ai_summary", title: r.summary ? "Strengthen your summary" : "Write a professional summary", why: "A focused 3–4 line summary is the most-read part of a resume.", impact: 4, paid: true, target: "Summary" });
  if (!r.headline || r.headline.length > 110) out.push({ id: "ai_headline", kind: "ai_headline", title: "Sharpen your headline", why: "A short role headline under your name helps recruiters place you instantly.", impact: 2, paid: true, target: "Headline" });
  r.experience.slice(0, 4).forEach((e: any, i: number) => {
    const weak = e.bullets.length && (e.bullets.filter((b: string) => !STRONG.test(b)).length >= Math.ceil(e.bullets.length / 2) || !e.bullets.some(hasNum));
    if (e.bullets.length && (weak || i === 0)) out.push({ id: `ai_bullets_${i}`, kind: "ai_bullets", index: i, title: `Rewrite achievements — ${e.title || "role"}${e.company ? ` at ${e.company}` : ""}`, why: "Lead with action verbs and keep every fact. Metrics are only used if they are already in your resume.", impact: 5, paid: true, target: e.title || "Experience" });
  });
  r.projects.slice(0, 2).forEach((p: any, i: number) => { if (p.bullets.length || p.description) out.push({ id: `ai_project_${i}`, kind: "ai_project", index: i, title: `Polish project — ${p.name || "project"}`, why: "Clear, outcome-focused project lines stand out for technical roles.", impact: 2, paid: true, target: p.name || "Projects" }); });
  if (hasJd) out.push({ id: "ai_tailor", kind: "ai_tailor", title: "Tailor to the job description", why: "Re-emphasise the experience that matches this role, using only what your resume already says.", impact: 6, paid: true, target: "Whole resume" });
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
