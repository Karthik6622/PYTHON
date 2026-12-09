/** Deterministic ATS scoring. The score is computed here, never by an LLM. It is an ESTIMATE, not an official ATS score. */
import type { Parsed } from "./parse";

export const WEIGHTS = { parsing: 20, structure: 20, completeness: 20, keywords: 25, clarity: 15 };
export const DISCLAIMER =
  "This is an estimated compatibility score from ResumeNova AI's own rubric. It is not an official score from Naukri, Workday, Greenhouse or any other ATS vendor, and real systems may parse your resume differently.";

const ACTION_VERBS = new Set("built developed designed implemented led managed created delivered automated engineered optimized improved reduced increased launched migrated integrated tested validated analyzed owned drove established standardized maintained deployed executed configured wrote conducted coordinated streamlined enabled selected tuned architected resolved documented trained mentored".split(" "));
const NUM = /\b\d[\d,.]*\s?(%|\+|x|k|m|hrs?|hours|days|users|tests|files|workflows|modules|projects|types)?/i;
const BULLET_G = /^\s*[•\-–*▪●◦]\s+/gm;
const WEAK = /\b(responsible for|worked on|helped with|duties included|various|etc\.?)\b/gi;
const DATE_G = /((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(19|20)\d{2}/gi;
const FIRST_PERSON = /\b(I am|I have|I was|my)\b/;

type Check = { check: string; passed: boolean; points: number; max: number };
type Part = [boolean, number, string];

function grade(parts: Part[], total: number): [number, Check[]] {
  let earned = 0;
  const checks = parts.map(([ok, pts, label]) => { if (ok) earned += pts; return { check: label, passed: ok, points: ok ? pts : 0, max: pts }; });
  const scale = total / Math.max(1, parts.reduce((a, p) => a + p[1], 0));
  return [Math.round(Math.min(total, earned * scale)), checks];
}
const words = (t: string) => t.match(/[A-Za-z][A-Za-z+#.\-]{1,}/g) || [];
const count = (re: RegExp, s: string) => (s.match(re) || []).length;

export function scoreResume(parsed: Parsed, requirements?: any) {
  const { text, sections: s } = parsed;
  const lines = text.split("\n").filter((l) => l.trim());
  const avg = lines.reduce((a, l) => a + l.length, 0) / Math.max(1, lines.length);
  const weird = [...text].filter((c) => c === "\ufffd" || c === "\u25a1" || c.charCodeAt(0) > 0xfff0).length;
  const has = (...k: string[]) => k.some((x) => x in s || x + "_2" in s);
  const bullets = count(BULLET_G, text);
  const sents = text.split(/(?<=[.!?])\s+|\n/).filter((x) => x.split(/\s+/).length > 4);
  const long = sents.filter((x) => x.split(/\s+/).length > 38).length;

  const cats: Record<string, any> = {};
  const add = (key: string, [score, checks]: [number, Check[]], label?: string) => { cats[key] = { score, max: (WEIGHTS as any)[key], checks, ...(label ? { label } : {}) }; };

  add("parsing", grade([
    [text.length >= 400, 6, "Readable text can be extracted"],
    [weird < Math.max(3, text.length * 0.005), 4, "No garbled or unsupported characters"],
    [avg >= 8 && avg <= 140, 4, "Lines are a sensible length (no broken or merged text)"],
    [!parsed.needs_ocr, 3, "Resume is real text, not a scanned image"],
    [parsed.pages === 0 || parsed.pages <= 3, 3, "Length is 1 to 3 pages"],
  ], WEIGHTS.parsing));
  add("structure", grade([
    [has("experience") || has("projects"), 6, "Has an Experience or Projects section"],
    [has("education"), 4, "Has an Education section"],
    [has("skills"), 5, "Has a Skills section"],
    [has("summary"), 3, "Has a Summary section"],
    [Object.keys(s).filter((k) => !k.startsWith("header")).length >= 4, 2, "Uses clearly labelled section headings (4 or more)"],
  ], WEIGHTS.structure));
  const c = parsed.contact;
  add("completeness", grade([
    [!!c.email, 4, "Email address present"],
    [!!c.phone, 3, "Phone number present"],
    [c.links.length > 0, 2, "Professional link (LinkedIn, GitHub or portfolio)"],
    [count(DATE_G, (s.experience || "") + (s.education || "")) >= 2, 4, "Dates are given for roles or education"],
    [words(s.summary || "").length >= 20, 3, "Summary is substantial (20+ words)"],
    [!!(s.certifications || s.achievements || s.projects), 2, "Has projects, certifications or achievements"],
    [has("languages", "volunteer", "publications", "training", "interests", "custom"), 2, "Has extra sections that add context (languages, volunteering, publications, training)"],
    [words(text).length >= 250, 2, "Enough content overall (250+ words)"],
  ], WEIGHTS.completeness));
  add("clarity", grade([
    [bullets >= 5, 4, "Uses bullet points for achievements"],
    [long <= Math.max(1, sents.length * 0.08), 4, "Sentences are concise"],
    [count(WEAK, text) <= 2, 3, "Avoids weak phrases ('responsible for', 'worked on', 'etc.')"],
    [!FIRST_PERSON.test(text), 2, "Avoids first-person phrasing"],
    [lines.filter((l) => l.split(/\s+/).length >= 8 && /[A-Z]/.test(l) && l === l.toUpperCase()).length === 0, 2, "No long ALL-CAPS passages"],
    [words(text).length <= 1100, 3, "Concise: under about 1,100 words"],
  ], WEIGHTS.clarity));

  let mode = "general";
  let detail: any = {};
  const bl = text.split(/\n\s*[\u2022\-\u2013*\u25aa\u25cf\u25e6]\s+/).slice(1).map((b) => b.trim());
  const first = bl.map((b) => (b.split(/\s+/)[0] || "").toLowerCase().replace(/[.,;:]/g, "")).filter(Boolean);
  const verb = first.filter((w) => ACTION_VERBS.has(w) || w.endsWith("ed")).length / Math.max(1, first.length);
  const numbered = bl.filter((b) => NUM.test(b)).length / Math.max(1, bl.length);
  const frac = (v: number, target: number) => Math.min(1, v / target);
  const general = ((): [number, Check[]] => {
    const parts: [number, number, string][] = [
      [frac(verb, 0.6), 8, "Bullets start with strong action verbs"],
      [frac(numbered, 0.25), 8, "Some achievements are quantified with real numbers"],
      [frac((s.skills || "").split(/[,;|\u2022\n]/).filter((x) => x.trim()).length, 8), 5, "Skills section lists 8+ distinct skills"],
      [frac(bl.length, 8), 4, "Enough achievement bullets (8+)"],
    ];
    const checks = parts.map(([f, max, check]) => ({ check, passed: f >= 1, points: Math.round(max * f * 10) / 10, max }));
    return [Math.round(Math.min(WEIGHTS.keywords, checks.reduce((a, c) => a + c.points, 0))), checks];
  })();
  if (requirements && ((requirements.required_skills || []).length || (requirements.preferred_skills || []).length)) {
    const [sc, checks, d] = keywordScore(requirements, text);
    // Half content strength, half job keywords: a job-targeted score stays close to the general score (at most ~12 points apart) while still reflecting the job.
    cats.keywords = { score: Math.round((general[0] + sc) / 2), max: WEIGHTS.keywords, checks: [...checks, ...general[1]], label: "Keywords & content (job-specific)", job_keyword_score: sc };
    detail = d; mode = "job_specific";
  } else {
    add("keywords", general, "Content strength (general, not job-specific)");
  }
  const total = Object.values(cats).reduce((a: number, x: any) => a + x.score, 0);
  const missing = ["summary", "experience", "education", "skills", "projects", "certifications"].filter((k) => !has(k));
  const issues: string[] = [];
  if (parsed.needs_ocr) issues.push("The file has little or no selectable text. ATS systems cannot read scanned images.");
  if (count(/\|/g, text) > 14) issues.push("Table or column layouts were detected. Many ATS parsers read tables out of order.");
  if (!bullets) issues.push("No bullet points were detected. Bulleted achievements are easier for ATS and recruiters to scan.");
  if (parsed.pages > 3) issues.push("The resume is longer than 3 pages. Most recruiters prefer 1 to 2 pages.");
  issues.push(...parsed.parse_notes);
  return { score: Math.round(total), mode, categories: cats, missing_sections: missing, formatting_issues: issues, keyword_detail: detail, disclaimer: DISCLAIMER, rubric_version: "1.0" };
}

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9+#.]+/g, " ").trim();
const ALIASES: Record<string, string> = { js: "javascript", ts: "typescript", node: "node.js", nodejs: "node.js", k8s: "kubernetes", postgres: "postgresql", ml: "machine learning", ai: "artificial intelligence" };

export function skillPresent(skill: string, resumeText: string): boolean {
  let n = norm(skill);
  const hay = ` ${norm(resumeText)} `;
  n = ALIASES[n] || n;
  if (!n) return false;
  return hay.includes(` ${n} `) || Object.entries(ALIASES).some(([a, full]) => full === n && hay.includes(` ${a} `));
}

/** Matches many skills against many short texts: each skill is normalised once, each text once. Same rules as skillPresent. */
export function skillMatcher(skills: string[]): (text: string) => string[] {
  const needles = skills.map((s) => {
    let n = norm(s);
    n = ALIASES[n] || n;
    return { s, alts: n ? [n, ...Object.entries(ALIASES).filter(([, full]) => full === n).map(([a]) => a)].map((a) => ` ${a} `) : [] };
  }).filter((x) => x.alts.length);
  return (text) => {
    const hay = ` ${norm(text)} `;
    return needles.filter((x) => x.alts.some((a) => hay.includes(a))).map((x) => x.s);
  };
}

export function keywordScore(req: any, resumeText: string): [number, Check[], any] {
  const required: string[] = (req.required_skills || []).filter(Boolean);
  const pref: string[] = [...(req.preferred_skills || []), ...(req.tools || [])].filter((s: string) => s && !required.includes(s));
  const found: Record<string, boolean> = {};
  for (const s of [...required, ...pref]) found[s] = skillPresent(s, resumeText);
  const wt = required.length * 3 + pref.length;
  const got = required.filter((s) => found[s]).length * 3 + pref.filter((s) => found[s]).length;
  const score = wt ? Math.round(WEIGHTS.keywords * (got / wt)) : 0;
  const reqHit = required.filter((s) => found[s]).length;
  const detail = {
    matching: Object.keys(found).filter((s) => found[s]),
    missing_required: required.filter((s) => !found[s]),
    missing_preferred: pref.filter((s) => !found[s]),
    required_coverage: required.length ? Math.round((100 * reqHit) / required.length) : null,
    weighted_total: wt, weighted_got: got,
  };
  return [score, [{ check: `Required skills found: ${reqHit}/${required.length}`, passed: detail.required_coverage === 100, points: score, max: WEIGHTS.keywords }], detail];
}
