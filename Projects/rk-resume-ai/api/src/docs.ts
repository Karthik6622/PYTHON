import { PDFDocument, PDFFont, StandardFonts, rgb } from "pdf-lib";
import { zipSync, strToU8 } from "fflate";
import type { Structured } from "./services";

export const TEMPLATES: Record<string, { name: string; premium: boolean; desc: string; accent: string; serif?: boolean }> = {
  classic_ats: { name: "Classic ATS", premium: false, desc: "Plain single-column layout that every ATS reads correctly.", accent: "#111827" },
  modern_professional: { name: "Modern Professional", premium: true, desc: "Clean headings with a subtle indigo accent.", accent: "#4f46e5" },
  software_engineer: { name: "Software Engineer", premium: true, desc: "Skills-first layout for engineering roles.", accent: "#0e7490" },
  ai_engineer: { name: "AI Engineer", premium: true, desc: "Projects-forward layout for AI and ML roles.", accent: "#7c3aed" },
  qa_automation: { name: "QA Automation", premium: true, desc: "Highlights tools, frameworks and test coverage.", accent: "#047857" },
  executive_minimal: { name: "Executive Minimal", premium: true, desc: "Understated serif layout for senior roles.", accent: "#1f2937", serif: true },
};

const hex = (h: string) => rgb(parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255);
// Standard PDF fonts only cover Latin-1; other characters are replaced so generation never fails.
const latin = (s: string) => (s || "").replace(/[•▪●◦]/g, "-").replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-").replace(/\u2026/g, "...").replace(/[^\x09\x0a\x20-\x7e\xa0-\xff]/g, "?");

class Page {
  doc!: PDFDocument; font!: PDFFont; bold!: PDFFont; page: any; y = 0;
  W = 595; H = 842; M = 48;
  async init(serif = false) {
    this.doc = await PDFDocument.create();
    this.font = await this.doc.embedFont(serif ? StandardFonts.TimesRoman : StandardFonts.Helvetica);
    this.bold = await this.doc.embedFont(serif ? StandardFonts.TimesRomanBold : StandardFonts.HelveticaBold);
    this.add();
  }
  add() { this.page = this.doc.addPage([this.W, this.H]); this.y = this.H - this.M; }
  wrap(text: string, font: PDFFont, size: number, width: number): string[] {
    const out: string[] = [];
    for (const para of latin(text).split("\n")) {
      let line = "";
      for (const w of para.split(/\s+/).filter(Boolean)) {
        const t = line ? line + " " + w : w;
        if (font.widthOfTextAtSize(t, size) > width && line) { out.push(line); line = w; } else line = t;
      }
      out.push(line);
    }
    return out;
  }
  text(t: string, o: { size?: number; bold?: boolean; color?: string; indent?: number; gap?: number } = {}) {
    const size = o.size || 10, font = o.bold ? this.bold : this.font, ind = o.indent || 0;
    for (const l of this.wrap(t, font, size, this.W - 2 * this.M - ind)) {
      if (this.y < this.M + size) this.add();
      this.page.drawText(l, { x: this.M + ind, y: this.y, size, font, color: hex(o.color || "#111111") });
      this.y -= size * 1.35;
    }
    this.y -= o.gap || 0;
  }
  heading(t: string, accent: string) {
    this.y -= 6;
    this.text(t.toUpperCase(), { size: 10.5, bold: true, color: accent });
    this.page.drawLine({ start: { x: this.M, y: this.y + 8 }, end: { x: this.W - this.M, y: this.y + 8 }, thickness: 0.6, color: hex(accent) });
    this.y -= 2;
  }
  async bytes() { return await this.doc.save(); }
}

export async function resumePdf(r: Structured, template: string): Promise<Uint8Array> {
  const t = TEMPLATES[template] || TEMPLATES.classic_ats;
  const p = new Page();
  await p.init(!!t.serif);
  p.text(r.name || "Your Name", { size: 20, bold: true, color: t.accent });
  if (r.headline) p.text(r.headline, { size: 11 });
  p.text([r.contact.email, r.contact.phone, r.contact.location, ...r.contact.links].filter(Boolean).join("  |  "), { size: 9, color: "#444444", gap: 4 });
  const order = r.section_order?.length ? r.section_order : ["summary", "experience", "skills", "projects", "education", "certifications", "achievements"];
  for (const s of order) {
    if (s === "summary" && r.summary) { p.heading("Summary", t.accent); p.text(r.summary); }
    if (s === "skills" && r.skills.some((g) => g.items.length)) { p.heading("Skills", t.accent); for (const g of r.skills) p.text((g.group && g.group !== "Skills" ? g.group + ": " : "") + g.items.join(", ")); }
    if (s === "experience" && r.experience.length) {
      p.heading("Experience", t.accent);
      for (const e of r.experience) {
        p.text(`${e.title}${e.company ? " - " + e.company : ""}`, { bold: true });
        const dates = [e.start, e.end].filter(Boolean).join(" - ");
        if (dates || e.location) p.text([dates, e.location].filter(Boolean).join("  |  "), { size: 9, color: "#555555" });
        for (const b of e.bullets) p.text("- " + b, { indent: 8 });
        p.y -= 4;
      }
    }
    if (s === "projects" && r.projects.length) {
      p.heading("Projects", t.accent);
      for (const x of r.projects) {
        p.text(x.name + (x.tech.length ? "  (" + x.tech.join(", ") + ")" : ""), { bold: true });
        if (x.description) p.text(x.description);
        for (const b of x.bullets) p.text("- " + b, { indent: 8 });
        p.y -= 4;
      }
    }
    if (s === "education" && r.education.length) {
      p.heading("Education", t.accent);
      for (const e of r.education) { p.text(`${e.degree}${e.institution ? " - " + e.institution : ""}`, { bold: true }); const d = [e.start, e.end].filter(Boolean).join(" - "); if (d || e.details) p.text([d, e.details].filter(Boolean).join("  |  "), { size: 9, color: "#555555" }); }
    }
    if (s === "certifications" && r.certifications.length) { p.heading("Certifications", t.accent); for (const c of r.certifications) p.text("- " + c, { indent: 8 }); }
    if (s === "achievements" && r.achievements.length) { p.heading("Achievements", t.accent); for (const c of r.achievements) p.text("- " + c, { indent: 8 }); }
  }
  return p.bytes();
}

const esc = (s: string) => (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]!));
const para = (t: string, o: { bold?: boolean; size?: number; bullet?: boolean } = {}) =>
  `<w:p>${o.bullet ? '<w:pPr><w:ind w:left="360"/></w:pPr>' : ""}<w:r><w:rPr>${o.bold ? "<w:b/>" : ""}<w:sz w:val="${(o.size || 10.5) * 2}"/></w:rPr><w:t xml:space="preserve">${esc((o.bullet ? "• " : "") + t)}</w:t></w:r></w:p>`;

export function resumeDocx(r: Structured): Uint8Array {
  const b: string[] = [para(r.name || "Your Name", { bold: true, size: 18 })];
  if (r.headline) b.push(para(r.headline));
  b.push(para([r.contact.email, r.contact.phone, r.contact.location, ...r.contact.links].filter(Boolean).join("  |  "), { size: 9 }));
  const H = (t: string) => b.push(para(t.toUpperCase(), { bold: true, size: 11 }));
  if (r.summary) { H("Summary"); b.push(para(r.summary)); }
  if (r.skills.some((g) => g.items.length)) { H("Skills"); for (const g of r.skills) b.push(para((g.group && g.group !== "Skills" ? g.group + ": " : "") + g.items.join(", "))); }
  if (r.experience.length) { H("Experience"); for (const e of r.experience) { b.push(para(`${e.title}${e.company ? " - " + e.company : ""}`, { bold: true })); const d = [e.start, e.end].filter(Boolean).join(" - "); if (d) b.push(para(d, { size: 9 })); for (const x of e.bullets) b.push(para(x, { bullet: true })); } }
  if (r.projects.length) { H("Projects"); for (const x of r.projects) { b.push(para(x.name, { bold: true })); if (x.description) b.push(para(x.description)); for (const y of x.bullets) b.push(para(y, { bullet: true })); } }
  if (r.education.length) { H("Education"); for (const e of r.education) b.push(para(`${e.degree}${e.institution ? " - " + e.institution : ""}`, { bold: true })); }
  if (r.certifications.length) { H("Certifications"); for (const c of r.certifications) b.push(para(c, { bullet: true })); }
  const ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
  return zipSync({
    "[Content_Types].xml": strToU8('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'),
    "_rels/.rels": strToU8('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'),
    "word/document.xml": strToU8(`<?xml version="1.0" encoding="UTF-8"?><w:document ${ns}><w:body>${b.join("")}</w:body></w:document>`),
  });
}

export async function atsReportPdf(report: any, advice: any, score: number): Promise<Uint8Array> {
  const p = new Page();
  await p.init();
  p.text("ATS Analysis Report", { size: 20, bold: true, color: "#4f46e5" });
  p.text(`Estimated score: ${score}/100`, { size: 13, bold: true, gap: 4 });
  for (const [k, c] of Object.entries<any>(report.categories || {})) {
    p.text(`${c.label || k[0].toUpperCase() + k.slice(1)}: ${c.score}/${c.max}`, { bold: true });
    for (const x of c.checks) p.text(`${x.passed ? "[pass]" : "[fix]"} ${x.check}`, { size: 9, indent: 8 });
  }
  if (report.formatting_issues?.length) { p.heading("Formatting issues", "#4f46e5"); for (const i of report.formatting_issues) p.text("- " + i, { indent: 8 }); }
  if (advice?.recommendations?.length) {
    p.heading("Recommendations", "#4f46e5");
    for (const r of advice.recommendations) { p.text(`${r.area} (${r.severity})`, { bold: true }); p.text(r.issue); p.text("How: " + r.how, { color: "#333333" }); if (r.suggested_wording) p.text("Suggested: " + r.suggested_wording, { color: "#333333", gap: 4 }); }
  }
  p.y -= 8;
  p.text(report.disclaimer || "", { size: 8, color: "#666666" });
  return p.bytes();
}

export function naukriText(s: any): string {
  const out: string[] = [];
  const add = (t: string, v: any) => { const x = Array.isArray(v) ? v.map((i) => (typeof i === "string" ? i : Object.values(i).filter(Boolean).join(" - "))).join("\n") : String(v || ""); if (x.trim()) out.push(`== ${t} ==\n${x}\n`); };
  add("Resume headline", s.resume_headline); add("Profile summary", s.profile_summary); add("Key skills", (s.key_skills || []).join(", "));
  add("Employment", s.employment_description); add("IT skills", s.it_skills); add("Projects", s.project_descriptions);
  add("Education", s.education); add("Certifications", s.certifications); add("Accomplishments", s.accomplishments);
  add("Preferred job roles", s.preferred_job_roles); add("Preferred industry", s.preferred_industry);
  return out.join("\n");
}

export const toDataUrl = (bytes: Uint8Array, mime: string) => {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return `data:${mime};base64,${btoa(bin)}`;
};
