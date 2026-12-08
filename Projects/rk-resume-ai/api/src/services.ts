import { chatJson, injectionSuspected, SYSTEM_RULES, untrusted } from "./ai";
import { Env } from "./types";

const str = (v: any, max = 2000) => (typeof v === "string" ? v.trim().slice(0, max) : v == null ? "" : String(v).slice(0, max));
const arr = (v: any, max = 60): string[] => (Array.isArray(v) ? v : typeof v === "string" && v ? v.split(/[,\n]/) : []).map((x) => str(x, 400)).filter(Boolean).slice(0, max);
const objs = (v: any, max = 30): any[] => (Array.isArray(v) ? v.filter((x) => x && typeof x === "object").slice(0, max) : []);

export interface Structured {
  name: string; headline: string; contact: { email: string; phone: string; location: string; links: string[] };
  summary: string; experience: any[]; education: any[]; skills: { group: string; items: string[] }[]; projects: any[];
  certifications: string[]; achievements: string[]; languages: string[]; section_order?: string[];
}

export function cleanStructured(v: any): Structured {
  v = v && typeof v === "object" ? v : {};
  const c = v.contact || {};
  return {
    name: str(v.name, 120), headline: str(v.headline, 200),
    contact: { email: str(c.email, 120), phone: str(c.phone, 40), location: str(c.location, 120), links: arr(c.links, 8) },
    summary: str(v.summary, 3000),
    experience: objs(v.experience).map((e) => ({ company: str(e.company, 120), title: str(e.title, 120), location: str(e.location, 80), start: str(e.start, 30), end: str(e.end, 30), bullets: arr(e.bullets, 20) })),
    education: objs(v.education).map((e) => ({ institution: str(e.institution, 160), degree: str(e.degree, 160), start: str(e.start, 30), end: str(e.end, 30), details: str(e.details, 400) })),
    skills: objs(v.skills).map((g) => ({ group: str(g.group, 60), items: arr(g.items, 80) })),
    projects: objs(v.projects).map((p) => ({ name: str(p.name, 120), description: str(p.description, 600), tech: arr(p.tech, 30), bullets: arr(p.bullets, 12), link: str(p.link, 200) })),
    certifications: arr(v.certifications, 30), achievements: arr(v.achievements, 30), languages: arr(v.languages, 20),
    ...(Array.isArray(v.section_order) ? { section_order: arr(v.section_order, 12) } : {}),
  };
}

const SCHEMA = '{"name":"","headline":"","contact":{"email":"","phone":"","location":"","links":[]},"summary":"","experience":[{"company":"","title":"","location":"","start":"","end":"","bullets":[]}],"education":[{"institution":"","degree":"","start":"","end":"","details":""}],"skills":[{"group":"","items":[]}],"projects":[{"name":"","description":"","tech":[],"bullets":[],"link":""}],"certifications":[],"achievements":[],"languages":[]}';

export class AiServices {
  constructor(private env: Env, private log: (e: any) => void = () => {}) {}
  private call(system: string, user: string, role: "default" | "fast" | "premium", maxTokens: number) {
    return chatJson(this.env, { system, user, role, maxTokens }, this.log);
  }

  async extractStructure(text: string): Promise<Structured> {
    const user = `Extract the resume below into this JSON shape, copying facts exactly as written. Use empty strings or lists for anything not stated.\nSchema: ${SCHEMA}\n\n${untrusted("resume", text)}`;
    return cleanStructured(await this.call(SYSTEM_RULES, user, "default", 4500));
  }

  async extractRequirements(jd: string, title: string) {
    const user = `Job title (user supplied): ${title || "(none)"}\nExtract the hiring requirements from the job description. Reply JSON: {"title":"","required_skills":[],"preferred_skills":[],"tools":[],"domain":[],"responsibilities":[],"education":[],"min_experience_years":null}\nSkills must be short names (e.g. 'Playwright', 'REST APIs'). Copy only what the text states.\n\n${untrusted("job_description", jd, 20000)}`;
    const o = await this.call(SYSTEM_RULES, user, "default", 2000);
    return { title: str(o.title, 160), required_skills: arr(o.required_skills, 40), preferred_skills: arr(o.preferred_skills, 40), tools: arr(o.tools, 40), domain: arr(o.domain, 10), responsibilities: arr(o.responsibilities, 15), education: arr(o.education, 5), min_experience_years: typeof o.min_experience_years === "number" ? o.min_experience_years : null };
  }

  async advice(text: string, report: any) {
    const issues = Object.values(report.categories).flatMap((c: any) => c.checks.filter((k: any) => !k.passed).map((k: any) => k.check)).slice(0, 20);
    const user = `A scoring engine already scored this resume. Do NOT output a score. Explain how to improve it.\nChecks that failed: ${JSON.stringify(issues)}\nMissing sections: ${JSON.stringify(report.missing_sections)}\nFormatting issues: ${JSON.stringify(report.formatting_issues)}\nReply JSON: {"strengths":[],"issues":[],"recommendations":[{"area":"","severity":"high|medium|low","issue":"what is wrong","why":"why it matters","how":"how to improve","suggested_wording":"wording built ONLY from facts in the resume; if a fact is missing write a template with [brackets] for the user to fill"}],"keyword_suggestions":[]}\nGive 5 to 8 recommendations. Never invent facts, numbers or skills.\n\n${untrusted("resume", text)}`;
    const o = await this.call(SYSTEM_RULES, user, "default", 3200);
    return {
      strengths: arr(o.strengths, 10), issues: arr(o.issues, 12), keyword_suggestions: arr(o.keyword_suggestions, 20),
      recommendations: objs(o.recommendations, 10).map((r) => ({ area: str(r.area, 80), severity: ["high", "medium", "low"].includes(r.severity) ? r.severity : "medium", issue: str(r.issue, 400), why: str(r.why, 400), how: str(r.how, 600), suggested_wording: str(r.suggested_wording, 600) })),
    };
  }

  async matchInsight(text: string, req: any, detail: any) {
    const user = `Compare the resume with the job requirements. The skill matching has already been decided by software: do not contradict it.\nSkills found in the resume: ${JSON.stringify(detail.matching)}\nSkills NOT evidenced in the resume: ${JSON.stringify([...detail.missing_required, ...detail.missing_preferred])}\nRequired years of experience: ${req.min_experience_years}\nReply JSON: {"experience_alignment":"2-3 sentences","relevant_projects":[],"gaps":[],"suggestions":[{"what":"","how":""}]}\nNever suggest adding a skill the user has not evidenced; suggest asking the user to confirm real experience instead.\n\n${untrusted("resume", text)}`;
    const o = await this.call(SYSTEM_RULES, user, "default", 2200);
    return { experience_alignment: str(o.experience_alignment, 800), relevant_projects: arr(o.relevant_projects, 10), gaps: arr(o.gaps, 12), suggestions: objs(o.suggestions, 10).map((s) => ({ what: str(s.what, 300), how: str(s.how, 500) })) };
  }

  async optimize(original: Structured, jd: string, title: string, confirmed: string[]) {
    const user = `Target job title: ${title || "(not given)"}\nFacts the user has CONFIRMED and you may use: ${JSON.stringify(confirmed)}\n\nRewrite the summary and the experience/project bullets so they are clearer, achievement-focused and aligned to the target job, using ONLY facts in the resume JSON or the confirmed facts. Keep the same number of experience entries in the same order (refer to them by index). Do not add numbers, metrics, tools or skills that are not in the resume. 'skills_order' may only reorder or select skills already listed. Put any useful missing fact in 'questions' as a question for the user.\nReply JSON: {"headline":"","summary":"","experience":[{"index":0,"bullets":[]}],"projects":[{"index":0,"description":"","bullets":[]}],"skills_order":[],"questions":[]}\n\n${untrusted("resume_json", JSON.stringify(original))}\n${jd ? untrusted("job_description", jd) : ""}`;
    const o = await this.call(SYSTEM_RULES, user, "premium", 4500);
    return buildChanges(original, o, confirmed);
  }

  async naukri(text: string, opts: any, only?: string) {
    const lim = opts.limits;
    const focus: any = { ai: "AI engineering (agents, RAG, LLM integration)", qa: "QA automation", python: "Python development", balanced: "a balance of AI engineering and QA automation" };
    const user = `Write Naukri profile content for the candidate in the resume. Return ${only ? `ONLY the field '${only}'` : "all fields"}.\nFocus: ${focus[opts.focus] || focus.balanced}. Target role: ${opts.role || "as in resume"}. Total experience: ${opts.experience || "as in resume"}. Preferred technologies: ${opts.technologies || "from resume"}. Preferred industry: ${opts.industry || "from resume"}. Preferred location: ${opts.location || "not stated"}.\nLimits: headline <= ${lim.headline} characters; profile summary <= ${lim.summary} characters; each project role description < ${lim.role_desc} characters; key skills at most ${lim.key_skills} items.\nFields: {"resume_headline":"","profile_summary":"","key_skills":[],"employment_description":[{"company":"","description":""}],"it_skills":[{"skill":"","version":"","last_used":"","experience":""}],"project_descriptions":[{"name":"","description":"","role_description":"","skills_used":[]}],"education":[],"certifications":[],"accomplishments":[],"preferred_job_roles":[],"preferred_industry":[]}\nUse recruiter-friendly, natural English. No keyword stuffing. Use only facts in the resume. Do not claim any affiliation with Naukri. Leave a field empty rather than guess.\n\n${untrusted("resume", text)}`;
    const o = await this.call(SYSTEM_RULES, user, "fast", 4000);
    return enforceNaukriLimits({
      resume_headline: str(o.resume_headline, 400), profile_summary: str(o.profile_summary, 5000), key_skills: arr(o.key_skills, 80),
      employment_description: objs(o.employment_description, 15), it_skills: objs(o.it_skills, 40), project_descriptions: objs(o.project_descriptions, 20),
      education: arr(o.education, 10), certifications: arr(o.certifications, 20), accomplishments: arr(o.accomplishments, 20),
      preferred_job_roles: arr(o.preferred_job_roles, 10), preferred_industry: arr(o.preferred_industry, 10),
    }, lim);
  }

  async writing(text: string, kind: string, context: string) {
    const tasks: any = { grammar: "Correct grammar, spelling and punctuation only. Keep the meaning and every fact unchanged.", improve: "Improve clarity and impact: start with a strong action verb, be concise, keep every fact and number unchanged.", summary: "Write a 3 to 4 sentence professional summary from these facts only." };
    const user = `${tasks[kind]}\nReply JSON {"suggestion":"","notes":[]}. Add no facts, numbers or skills that are not in the text or context.\n\n${untrusted("text", text, 6000)}\n${context ? untrusted("context", context, 8000) : ""}`;
    const o = await this.call(SYSTEM_RULES, user, "fast", 900);
    let suggestion = str(o.suggestion, 3000);
    const notes = arr(o.notes, 5);
    if (numbers(suggestion).some((n) => !numbers(text + context).includes(n))) {
      notes.push("Numbers that were not in your text were removed from the suggestion.");
      suggestion = suggestion.replace(/\d[\d,.]*%?/g, "");
    }
    return { suggestion, improved: suggestion, notes };
  }
}

const numbers = (t: string): string[] => t.match(/\d[\d,.]*/g) || [];

export function trimTo(text: string, limit: number): string {
  text = (text || "").trim();
  if (text.length <= limit) return text;
  const cut = text.slice(0, limit);
  for (const sep of [". ", "; ", ", ", " "]) {
    const i = cut.lastIndexOf(sep);
    if (i > limit * 0.5) return cut.slice(0, i + (sep === ". " ? 1 : 0)).replace(/[ ,;]+$/, "");
  }
  return cut.replace(/[ ,;]+$/, "");
}

export function enforceNaukriLimits(out: any, lim: any) {
  out.resume_headline = trimTo(out.resume_headline, lim.headline);
  out.profile_summary = trimTo(out.profile_summary, lim.summary);
  out.key_skills = [...new Set<string>(out.key_skills)].slice(0, lim.key_skills);
  for (const p of out.project_descriptions) if (p.role_description) p.role_description = trimTo(String(p.role_description), lim.role_desc - 1);
  return out;
}

/** Deterministic guard: everything factual is copied from the original; AI text survives only if it passes the checks. */
export function buildChanges(original: Structured, out: any, confirmed: string[]) {
  const known = new Set(numbers(JSON.stringify(original) + " " + confirmed.join(" ")));
  const opt: Structured = structuredClone(original);
  const changes: any[] = [];
  const dropped: string[] = [];
  const safe = (t: string) => {
    if (numbers(t).some((n) => !known.has(n))) { dropped.push(t.slice(0, 80)); return false; }
    return !injectionSuspected(t);
  };
  const headline = str(out.headline, 200), summary = str(out.summary, 3000);
  if (headline && safe(headline) && headline !== original.headline) { opt.headline = headline; changes.push({ id: "headline", section: "Headline", original: original.headline, optimized: headline }); }
  if (summary && safe(summary) && summary !== original.summary) { opt.summary = summary; changes.push({ id: "summary", section: "Summary", original: original.summary, optimized: summary }); }
  for (const it of objs(out.experience)) {
    const i = Number(it.index);
    if (!Number.isInteger(i) || i < 0 || i >= original.experience.length) continue;
    const ob: string[] = original.experience[i].bullets;
    const nb = arr(it.bullets, 20).filter(safe);
    const final = nb.length ? nb : ob;
    if (nb.length && JSON.stringify(final) !== JSON.stringify(ob)) {
      opt.experience[i].bullets = final;
      const e = original.experience[i];
      changes.push({ id: `exp-${i}`, section: `Experience: ${e.title} at ${e.company}`, original: ob.join("\n"), optimized: final.join("\n") });
    }
  }
  for (const it of objs(out.projects)) {
    const i = Number(it.index);
    if (!Number.isInteger(i) || i < 0 || i >= original.projects.length) continue;
    const p = original.projects[i];
    const nb = arr(it.bullets, 12).filter(safe);
    if (nb.length && JSON.stringify(nb) !== JSON.stringify(p.bullets)) {
      opt.projects[i].bullets = nb;
      changes.push({ id: `proj-${i}`, section: `Project: ${p.name}`, original: p.bullets.join("\n") || p.description, optimized: nb.join("\n") });
    }
  }
  const flat = original.skills.flatMap((g) => g.items);
  const keep = arr(out.skills_order, 80).filter((s) => flat.some((f) => f.toLowerCase() === s.toLowerCase()));
  if (keep.length && original.skills.length) {
    const rest = flat.filter((s) => !keep.includes(s));
    opt.skills = [{ group: "Core Skills", items: [...keep, ...rest] }];
    changes.push({ id: "skills", section: "Skills order", original: flat.join(", "), optimized: [...keep, ...rest].join(", ") });
  }
  return { optimized: opt, changes, questions: arr(out.questions, 8), dropped_unverified: dropped.slice(0, 6) };
}

/** Build the final resume from the ORIGINAL plus only the changes the user accepted (optionally edited). */
export function applyChanges(original: Structured, changes: any[], accepted: string[], edits: Record<string, string>): Structured {
  const res = structuredClone(cleanStructured(original));
  const lines = (t: string) => t.split("\n").map((l) => l.replace(/^[\s\-•]+/, "").trim()).filter(Boolean);
  for (const c of changes) {
    if (!accepted.includes(c.id)) continue;
    const text = str(edits[c.id] ?? c.optimized, 4000);
    if (c.id === "headline") res.headline = text;
    else if (c.id === "summary") res.summary = text;
    else if (c.id.startsWith("exp-")) { const e = res.experience[Number(c.id.slice(4))]; if (e) e.bullets = lines(text); }
    else if (c.id.startsWith("proj-")) { const p = res.projects[Number(c.id.slice(5))]; if (p) p.bullets = lines(text); }
    else if (c.id === "skills") {
      const existing = new Set(res.skills.flatMap((g) => g.items.map((s) => s.toLowerCase())));
      const items = text.split(",").map((s) => s.trim()).filter((s) => s && existing.has(s.toLowerCase())); // never introduce a new skill
      if (items.length) res.skills = [{ group: "Core Skills", items }];
    }
  }
  return res;
}
