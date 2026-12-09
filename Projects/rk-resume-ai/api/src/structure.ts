import type { Parsed } from "./parse";
import type { Structured } from "./services";

/** A rule-based reading of an uploaded resume. It is instant and needs no AI, so the Improver and Naukri builder can always start from something real. */
const BULLET = /^\s*[•\-–—*▪●◦·]\s*/;
const MONTH = "(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\\.?";
const YEAR = `(?:${MONTH}\\s+)?(?:19|20)\\d{2}`;
const RANGE = new RegExp(`(${YEAR})\\s*(?:-|–|—|to)\\s*(${YEAR}|present|current|till date|now)`, "i");
const DEGREE = /\b(b\.?\s?e\b|b\.?\s?tech|m\.?\s?tech|bachelor|master|diploma|mba|b\.?\s?sc|m\.?\s?sc|bca|mca|ph\.?d|b\.?\s?com|m\.?\s?com|hsc|ssc|higher secondary|secondary school)/i;
const INSTITUTION = /(university|college|institute|school|academy|polytechnic)/i;

const lines = (t: string) => (t || "").split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
const part = (s: Record<string, string>, k: string) => [s[k], s[k + "_2"]].filter(Boolean).join("\n");
const isBullet = (l: string) => BULLET.test(l);
const unbullet = (l: string) => l.replace(BULLET, "").trim();

function skillItems(text: string): string[] {
  const ls = lines(text);
  const separated = ls.some((l) => /[,;|•·]/.test(l));
  const out: string[] = [];
  for (const l of ls) {
    let body = unbullet(l);
    const colon = body.indexOf(":");
    if (colon > 0 && colon < 36) body = body.slice(colon + 1);
    else if (separated && !/[,;|•·]/.test(body)) continue; // a label or heading from a table-style skills block
    for (const raw of body.split(/[,;|•·\t]/)) {
      const t = raw.replace(/\s+/g, " ").trim();
      if (t.length >= 1 && t.length <= 40 && t.split(" ").length <= 5 && !out.some((x) => x.toLowerCase() === t.toLowerCase())) out.push(t);
    }
  }
  return out.slice(0, 60);
}

function splitHeader(text: string): { title: string; company: string } {
  const at = text.split(/\s+at\s+/i);
  if (at.length === 2) return { title: at[0].trim(), company: at[1].trim() };
  const p = text.split(/\s+[|–—-]\s+|,\s+/).map((x) => x.trim()).filter(Boolean);
  return { title: p[0] || "", company: p.slice(1).join(", ") };
}

const COMPANY_WORDS = /\b(pvt|ltd|limited|inc|llc|corp|corporation|technologies|solutions|systems|services|labs|gmbh|company|consulting)\b/i;
const TITLE_WORDS = /\b(engineer|developer|tester|manager|analyst|lead|architect|consultant|specialist|associate|intern|director|designer|administrator|scientist|officer|executive|programmer)\b/i;
/** Resumes write "Company — Role" as often as "Role — Company": swap when the first part is clearly a company and the second a job title. */
const fixOrder = (h: { title: string; company: string }) => (COMPANY_WORDS.test(h.title) && !TITLE_WORDS.test(h.title) && TITLE_WORDS.test(h.company) ? { title: h.company, company: h.title } : h);

function roles(text: string) {
  const out: any[] = [];
  let cur: any = null;
  const ls = lines(text);
  const blank = () => ({ title: "", company: "", location: "", start: "", end: "", bullets: [] as string[] });
  for (let i = 0; i < ls.length; i++) {
    const l = ls[i];
    if (isBullet(l)) { if (!cur) { cur = blank(); out.push(cur); } cur.bullets.push(unbullet(l)); continue; }
    const m = l.match(RANGE);
    const nextHasDate = !m && l.length < 90 && /^[A-Z0-9]/.test(l) && !/[.;]$/.test(l) && [ls[i + 1], ls[i + 2]].some((x) => x && !isBullet(x) && RANGE.test(x));
    if (m || (nextHasDate && (!cur || cur.bullets.length))) { // a new role starts at a dated line, or a short line right above one
      const h = fixOrder(splitHeader(l.replace(RANGE, "").replace(/[()|,–—-]+\s*$/, "").trim()));
      cur = { ...blank(), title: h.title, company: h.company, start: m?.[1] || "", end: m?.[2] || "" };
      out.push(cur);
      continue;
    }
    if (!cur) { cur = blank(); cur.title = l.slice(0, 120); out.push(cur); continue; }
    if (cur.bullets.length) { cur.bullets[cur.bullets.length - 1] += " " + l; continue; } // a wrapped bullet line
    if (!cur.company && l.length < 90) { const h = splitHeader(l); if (!cur.title) cur.title = h.title; else cur.company = l; continue; }
    cur.bullets.push(l);
  }
  return out.filter((r) => r.title || r.bullets.length).slice(0, 12);
}

function education(text: string) {
  const out: any[] = [];
  const ls = lines(text).map(unbullet);
  for (let i = 0; i < ls.length; i++) {
    const l = ls[i];
    if (!DEGREE.test(l) && !INSTITUTION.test(l)) continue;
    const m = l.match(RANGE) || l.match(new RegExp(`(${YEAR})`));
    const clean = l.replace(RANGE, "").replace(new RegExp(`\\b${YEAR}\\b`, "g"), "").replace(/[|,–—-]\s*$/, "").trim();
    const cur = out[out.length - 1];
    if (INSTITUTION.test(clean) && !DEGREE.test(clean) && cur && !cur.institution) { cur.institution = clean; if (m && !cur.start) { cur.start = m[1] && m[2] ? m[1] : ""; cur.end = m[2] || m[1] || ""; } continue; }
    const p = clean.split(/\s+[|–—-]\s+|,\s+/).map((x) => x.trim()).filter(Boolean);
    const inst = p.find((x) => INSTITUTION.test(x)) || (INSTITUTION.test(ls[i + 1] || "") ? ls[i + 1].replace(RANGE, "").trim() : "");
    out.push({ degree: p.find((x) => DEGREE.test(x)) || p[0] || clean, institution: inst, start: m && m[2] ? m[1] : "", end: m ? m[2] || m[1] : "", details: "" });
  }
  return out.slice(0, 6);
}

function projects(text: string) {
  const out: any[] = [];
  let cur: any = null;
  for (const l of lines(text)) {
    if (isBullet(l)) { (cur ||= { name: "", description: "", tech: [], bullets: [], link: "" }).bullets.push(unbullet(l)); if (!out.includes(cur)) out.push(cur); continue; }
    const tech = l.match(/^(?:tech(?:nologies)?(?: stack)?|tools|stack)\s*[:\-]\s*(.+)$/i);
    if (tech && cur) { cur.tech = tech[1].split(/[,;|]/).map((x) => x.trim()).filter(Boolean).slice(0, 15); continue; }
    if (!cur || cur.bullets.length || (cur.description && l.length < 70)) { cur = { name: l.slice(0, 120), description: "", tech: [], bullets: [], link: "" }; out.push(cur); }
    else if (!cur.description) cur.description = l.slice(0, 600);
    else cur.description += " " + l;
  }
  return out.slice(0, 10);
}

export function heuristicStructure(p: Parsed): Structured {
  const s = p.sections;
  const head = lines(s.header || "");
  const raw = head.find((l) => l.length <= 60 && !/[@\d]/.test(l) && !/^(resume|curriculum vitae|cv)$/i.test(l)) || "";
  // "K A R T H I K  R" (letter-spaced in the PDF): rebuild the words, keeping a trailing initial separate
  const tokens = raw.split(" ");
  const name = tokens.length >= 4 && tokens.filter((t) => t.length === 1).length / tokens.length > 0.8 ? tokens.join("").replace(/^(.+?)([A-Z])$/, "$1 $2") : raw;
  const after = head.slice(head.indexOf(raw) + 1);
  const headline = after.find((l) => l.length <= 110 && !/[@]/.test(l) && !/\d{5,}/.test(l)) || "";
  const strip = (x: string) => x.replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, "").replace(/\+?\d[\d\s().-]{8,}\d/g, "").replace(/(https?:\/\/)?(www\.)?[\w-]+\.(com|in|io|dev|me|net|org)\/\S*/gi, "").replace(/\s{2,}/g, " ").trim();
  const location = after.flatMap((l) => l.split("|")).map(strip).find((x) => x !== headline && /^[A-Za-z][^,]{1,40},\s*\S/.test(x) && !/https?:|linkedin|github|portfolio/i.test(x) && x.length < 110) || "";
  const summary = lines(part(s, "summary")).map(unbullet).join(" ").slice(0, 1500);
  const items = skillItems(part(s, "skills"));
  const proj = projects(part(s, "projects"));
  return {
    name, headline, contact: { email: p.contact.email, phone: p.contact.phone, location, links: p.contact.links },
    summary,
    experience: roles(part(s, "experience")),
    education: education(part(s, "education")),
    skills: items.length ? [{ group: "Core Skills", items }] : [],
    projects: proj,
    certifications: lines(part(s, "certifications")).map(unbullet).slice(0, 20),
    achievements: lines(part(s, "achievements")).map(unbullet).slice(0, 20),
    languages: lines(part(s, "languages")).flatMap((l) => unbullet(l).split(/[,;|]/)).map((x) => x.replace(/\(.*?\)/g, "").trim()).filter(Boolean).slice(0, 10),
  };
}

/** Naukri fields that can be filled straight from the resume when an AI request for them fails. */
export function naukriFromResume(r: Structured): Record<string, any> {
  const first = r.experience[0];
  return {
    basics: { name: r.name, current_role: first?.title || "", current_company: first?.company || "", location: r.contact.location, email: r.contact.email, phone: r.contact.phone, total_experience: "", notice_period: "", current_ctc: "" },
    resume_headline: r.headline || first?.title || "",
    profile_summary: r.summary,
    key_skills: r.skills.flatMap((g) => g.items).slice(0, 30),
    languages: r.languages.map((language) => ({ language, proficiency: "", read: true, write: true, speak: true })),
    employment_description: r.experience.map((e: any) => ({ role: e.title, company: e.company, type: "Full-time", period: [e.start, e.end].filter(Boolean).join(" to "), notice_period: "", description: (e.bullets || []).join("\n") })),
    project_descriptions: r.projects.map((p: any) => ({ name: p.name, client: "", duration: "", description: [p.description, ...(p.bullets || [])].filter(Boolean).join("\n"), role_description: "", skills_used: p.tech || [] })),
    it_skills: r.skills.flatMap((g) => g.items).slice(0, 20).map((skill) => ({ skill, version: "", last_used: "", experience: "" })),
    education: r.education.map((e: any) => ({ degree: e.degree, institute: e.institution, year: e.end || "", course_type: "Full Time" })),
    certifications: r.certifications,
    accomplishments: r.achievements,
  };
}
