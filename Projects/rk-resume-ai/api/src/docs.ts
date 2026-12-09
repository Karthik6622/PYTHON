import { PDFDocument, PDFFont, PDFPage, StandardFonts, rgb } from "pdf-lib";
import { zipSync, strToU8 } from "fflate";
import type { Structured } from "./services";
import { SIDEBAR_SECTIONS, TEMPLATES, TemplateDef, sectionOrder } from "./templates";

export { TEMPLATES };

const hex = (h: string) => rgb(parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255);
// Standard PDF fonts use WinAnsi: keep the typographic characters it supports, replace anything else so generation never fails.
const latin = (s: string) => (s || "").replace(/[▪●◦]/g, "•").replace(/[^\x09\x0a\x20-\x7e\xa0-\xff\u2022\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u20ac]/g, "?");

class Pdf {
  doc!: PDFDocument; font!: PDFFont; bold!: PDFFont;
  pages: PDFPage[] = []; idx = 0; y = 0;
  W = 595; H = 842; M = 44;
  x = 44; w = 507; // current column
  scale = 1;
  get page() { return this.pages[this.idx]; }
  async init(serif = false, dense = false) {
    this.doc = await PDFDocument.create();
    this.font = await this.doc.embedFont(serif ? StandardFonts.TimesRoman : StandardFonts.Helvetica);
    this.bold = await this.doc.embedFont(serif ? StandardFonts.TimesRomanBold : StandardFonts.HelveticaBold);
    this.scale = dense ? 0.92 : 1;
    if (dense) this.M = 36;
    this.x = this.M; this.w = this.W - 2 * this.M;
    this.pages.push(this.doc.addPage([this.W, this.H])); this.y = this.H - this.M;
  }
  /** Moves to the next page, reusing one that a sidebar already created. */
  next(topY = this.H - this.M) {
    this.idx++;
    if (this.idx >= this.pages.length) this.pages.push(this.doc.addPage([this.W, this.H]));
    this.y = topY;
  }
  ensure(h: number) { if (this.y - h < this.M) this.next(); }
  col(x: number, w: number) { this.x = x; this.w = w; }
  width(t: string, size: number, bold = false) { return (bold ? this.bold : this.font).widthOfTextAtSize(latin(t), size); }
  wrap(text: string, font: PDFFont, size: number, width: number): string[] {
    const out: string[] = [];
    for (const para of latin(text).split("\n")) {
      let line = "";
      for (let w of para.split(/\s+/).filter(Boolean)) {
        while (font.widthOfTextAtSize(w, size) > width && w.length > 1) { // a long URL or word is split so it never runs off the page
          let n = w.length - 1;
          while (n > 1 && font.widthOfTextAtSize(w.slice(0, n), size) > width) n--;
          if (line) { out.push(line); line = ""; }
          out.push(w.slice(0, n)); w = w.slice(n);
        }
        const t = line ? line + " " + w : w;
        if (font.widthOfTextAtSize(t, size) > width && line) { out.push(line); line = w; } else line = t;
      }
      out.push(line);
    }
    return out;
  }
  text(t: string, o: { size?: number; bold?: boolean; color?: string; indent?: number; gap?: number; align?: "left" | "center" | "right"; bullet?: string } = {}) {
    const size = (o.size || 10) * this.scale, font = o.bold ? this.bold : this.font, ind = o.indent || 0;
    const lines = this.wrap(t, font, size, this.w - ind - (o.bullet ? 9 : 0));
    lines.forEach((l, i) => {
      this.ensure(size);
      const lw = font.widthOfTextAtSize(l, size);
      const x = o.align === "center" ? this.x + (this.w - lw) / 2 : o.align === "right" ? this.x + this.w - lw : this.x + ind + (o.bullet ? 9 : 0);
      if (o.bullet && i === 0) this.page.drawText(o.bullet, { x: this.x + ind, y: this.y, size, font: this.font, color: hex(o.color || "#222222") });
      this.page.drawText(l, { x, y: this.y, size, font, color: hex(o.color || "#1a1a1a") });
      this.y -= size * 1.36;
    });
    this.y -= o.gap || 0;
  }
  heading(t: string, d: TemplateDef, onDark = false) {
    const size = 10.5 * this.scale;
    this.y -= 8 * this.scale;
    this.ensure(size + 14);
    const label = latin(t.toUpperCase());
    const ac = hex(d.accent);
    if (d.heading === "pill") {
      const tw = this.bold.widthOfTextAtSize(label, size);
      this.page.drawRectangle({ x: this.x, y: this.y - 3.5, width: tw + 14, height: size + 6, color: ac });
      this.page.drawText(label, { x: this.x + 7, y: this.y, size, font: this.bold, color: rgb(1, 1, 1) });
      this.y -= size + 8;
    } else if (d.heading === "bar") {
      this.page.drawRectangle({ x: this.x, y: this.y - 2.5, width: 3.5, height: size + 4, color: ac });
      this.page.drawText(label, { x: this.x + 9, y: this.y, size, font: this.bold, color: onDark ? rgb(1, 1, 1) : ac });
      this.y -= size + 6;
    } else {
      const spaced = d.heading === "caps" ? label.split("").join(" ") : label;
      const s2 = d.heading === "caps" ? size * 0.9 : size;
      this.page.drawText(spaced, { x: this.x, y: this.y, size: s2, font: this.bold, color: ac });
      if (d.heading === "rule") this.page.drawLine({ start: { x: this.x, y: this.y - 4 }, end: { x: this.x + this.w, y: this.y - 4 }, thickness: 0.7, color: ac });
      if (d.heading === "underline") this.page.drawRectangle({ x: this.x, y: this.y - 5, width: 34, height: 2, color: ac });
      this.y -= s2 + 9;
    }
  }
  chips(items: string[], d: TemplateDef) {
    const size = 8.6 * this.scale, padX = 5, h = size + 6, gap = 4;
    let cx = this.x;
    this.ensure(h);
    for (const raw of items) {
      const t = latin(raw);
      const tw = this.font.widthOfTextAtSize(t, size) + padX * 2;
      if (cx + tw > this.x + this.w && cx > this.x) { cx = this.x; this.y -= h + gap; this.ensure(h); }
      this.page.drawRectangle({ x: cx, y: this.y - 3.5, width: tw, height: h, borderColor: hex(d.accent), borderWidth: 0.7, color: rgb(1, 1, 1) });
      this.page.drawText(t, { x: cx + padX, y: this.y, size, font: this.font, color: hex(d.accent) });
      cx += tw + gap;
    }
    this.y -= h + 2;
  }
  async bytes() { return await this.doc.save(); }
}

function header(p: Pdf, r: Structured, d: TemplateDef) {
  const contact = [r.contact.email, r.contact.phone, r.contact.location, ...r.contact.links].filter(Boolean);
  const nameSize = d.header === "band" ? 22 : d.font === "serif" ? 21 : 23;
  if (d.header === "band") {
    // The band grows with the text, so a long contact line (e.g. a LinkedIn URL) that wraps stays inside the coloured band.
    const lh = (size: number, text: string, bold = false) => p.wrap(text, bold ? p.bold : p.font, size * p.scale, p.w).length * size * p.scale * 1.36;
    const contactH = contact.length ? lh(8.8, contact.join("   |   ")) - 8.8 * p.scale * 1.36 : 0;
    const top = p.H, h = Math.max(92 * p.scale + (r.headline ? 0 : -12), 38 + lh(nameSize, r.name || "Your Name", true) + (r.headline ? lh(11, r.headline) : 0) + contactH + 11);
    p.page.drawRectangle({ x: 0, y: top - h, width: p.W, height: h, color: hex(d.accent) });
    p.y = top - 38;
    p.text(r.name || "Your Name", { size: nameSize, bold: true, color: "#ffffff" });
    if (r.headline) p.text(r.headline, { size: 11, color: "#f1f5f9" });
    p.text(contact.join("   |   "), { size: 8.8, color: "#e2e8f0" });
    p.y = top - h - 14;
  } else if (d.header === "split") {
    const y0 = p.y;
    const cw = Math.min(210, p.w * 0.42);
    p.col(p.M, p.w - cw - 10);
    p.text(r.name || "Your Name", { size: nameSize, bold: true, color: d.accent });
    if (r.headline) p.text(r.headline, { size: 11, color: "#334155" });
    const yl = p.y;
    p.y = y0;
    p.col(p.W - p.M - cw, cw);
    for (const c of contact) p.text(c, { size: 8.8, color: "#475569", align: "right" });
    p.y = Math.min(yl, p.y) - 4;
    p.col(p.M, p.W - 2 * p.M);
    p.page.drawLine({ start: { x: p.M, y: p.y + 4 }, end: { x: p.W - p.M, y: p.y + 4 }, thickness: 1.2, color: hex(d.accent) });
    p.y -= 6;
  } else {
    const align = d.header === "center" ? "center" : "left";
    p.text(r.name || "Your Name", { size: nameSize, bold: true, color: d.accent, align });
    if (r.headline) p.text(r.headline, { size: 11, color: "#334155", align });
    p.text(contact.join("   |   "), { size: 8.8, color: "#475569", align, gap: 2 });
  }
}

function section(p: Pdf, s: string, r: Structured, d: TemplateDef, narrow: boolean) {
  const sub = "#5b6475";
  if (s === "summary" && r.summary) { p.heading("Summary", d); p.text(r.summary); }
  if (s === "skills" && r.skills.some((g) => g.items.length)) {
    p.heading("Skills", d);
    const items = r.skills.flatMap((g) => g.items);
    if (d.skills === "chips") p.chips(items, d);
    else if (d.skills === "list" || narrow) for (const i of items) p.text(i, { bullet: "•", size: 9.5 });
    else for (const g of r.skills) p.text((g.group && !/^(core )?skills$/i.test(g.group) ? g.group + ": " : "") + g.items.join("  •  "));
  }
  if (s === "experience" && r.experience.length) {
    p.heading("Experience", d);
    for (const e of r.experience) {
      p.ensure(30);
      const dates = [e.start, e.end].filter(Boolean).join(" – ");
      const head = `${e.title}${e.company ? " — " + e.company : ""}`;
      if (!narrow && dates && p.width(head, 10.5, true) + p.width(dates, 9) + 16 < p.w) {
        const y = p.y;
        p.text(head, { bold: true, size: 10.5 });
        const ny = p.y; p.y = y;
        p.text(dates, { size: 9, color: sub, align: "right" });
        p.y = ny;
        if (e.location) p.text(e.location, { size: 9, color: sub });
      } else {
        p.text(head, { bold: true, size: 10.5 });
        if (dates || e.location) p.text([dates, e.location].filter(Boolean).join("  |  "), { size: 9, color: sub });
      }
      for (const b of e.bullets) p.text(b, { bullet: "•", indent: 4 });
      p.y -= 4;
    }
  }
  if (s === "projects" && r.projects.length) {
    p.heading("Projects", d);
    for (const x of r.projects) {
      p.ensure(24);
      p.text(x.name, { bold: true });
      if (x.tech.length) p.text(x.tech.join(", "), { size: 9, color: sub });
      if (x.description) p.text(x.description);
      for (const b of x.bullets) p.text(b, { bullet: "•", indent: 4 });
      p.y -= 4;
    }
  }
  if (s === "education" && r.education.length) {
    p.heading("Education", d);
    for (const e of r.education) {
      p.text(e.degree, { bold: true });
      const line = [e.institution, [e.start, e.end].filter(Boolean).join(" – "), e.details].filter(Boolean).join(narrow ? "\n" : "  |  ");
      if (line) p.text(line, { size: 9, color: sub, gap: 3 });
    }
  }
  if (s === "certifications" && r.certifications.length) { p.heading(narrow ? "Certifications" : "Certifications", d); for (const c of r.certifications) p.text(c, { bullet: "•", size: narrow ? 9.5 : 10 }); }
  if (s === "achievements" && r.achievements.length) { p.heading("Achievements", d); for (const c of r.achievements) p.text(c, { bullet: "•" }); }
  if (s === "languages" && r.languages?.length) { p.heading("Languages", d); if (narrow) for (const l of r.languages) p.text(l, { bullet: "•", size: 9.5 }); else p.text(r.languages.join("  •  ")); }
  if (s === "custom") for (const cs of r.custom || []) if (cs.items.length) { p.heading(cs.title || "Additional information", d); for (const c of cs.items) p.text(c, { bullet: "•" }); }
}

export async function resumePdf(r: Structured, template: string): Promise<Uint8Array> {
  const d = TEMPLATES[template] || TEMPLATES.classic_ats;
  const p = new Pdf();
  await p.init(d.font === "serif", !!d.dense);
  header(p, r, d);
  const order = sectionOrder(r.section_order, d);
  if (!d.sidebar) {
    for (const s of order) section(p, s, r, d, false);
    return p.bytes();
  }
  // two columns: sidebar (skills, education, certifications) + main column, both starting under the header
  const top = p.y, sw = 168, gap = 18;
  const side = d.sidebar === "left" ? { x: p.M, w: sw } : { x: p.W - p.M - sw, w: sw };
  const main = d.sidebar === "left" ? { x: p.M + sw + gap, w: p.W - 2 * p.M - sw - gap } : { x: p.M, w: p.W - 2 * p.M - sw - gap };
  p.page.drawRectangle({ x: side.x - 10, y: p.M - 14, width: side.w + 20, height: top - p.M + 22, color: hex(d.sidebarTint || "#f8fafc") });
  p.col(side.x, side.w);
  for (const s of order.filter((x) => SIDEBAR_SECTIONS.includes(x))) section(p, s, r, d, true);
  p.idx = 0; p.y = top;
  p.col(main.x, main.w);
  for (const s of order.filter((x) => !SIDEBAR_SECTIONS.includes(x))) section(p, s, r, d, false);
  return p.bytes();
}

/* ------------------------------------------------------------------ DOCX: single column (best for ATS and easy editing), template colours and fonts */
const esc = (s: string) => (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]!));

export function resumeDocx(r: Structured, template = "classic_ats"): Uint8Array {
  const d = TEMPLATES[template] || TEMPLATES.classic_ats;
  const color = d.accent.slice(1);
  const font = d.font === "serif" ? "Georgia" : "Calibri";
  const run = (t: string, o: { bold?: boolean; size?: number; color?: string } = {}) => `<w:r><w:rPr><w:rFonts w:ascii="${font}" w:hAnsi="${font}"/>${o.bold ? "<w:b/>" : ""}${o.color ? `<w:color w:val="${o.color}"/>` : ""}<w:sz w:val="${Math.round((o.size || 10.5) * 2)}"/></w:rPr><w:t xml:space="preserve">${esc(t)}</w:t></w:r>`;
  const para = (t: string, o: { bold?: boolean; size?: number; bullet?: boolean; color?: string; center?: boolean; border?: boolean; after?: number } = {}) =>
    `<w:p><w:pPr>${o.border ? `<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="${color}"/></w:pBdr>` : ""}<w:spacing w:after="${o.after ?? 60}"/>${o.bullet ? '<w:ind w:left="360" w:hanging="200"/>' : ""}${o.center ? '<w:jc w:val="center"/>' : ""}</w:pPr>${run((o.bullet ? "• " : "") + t, o)}</w:p>`;
  const center = d.header === "center";
  const b: string[] = [para(r.name || "Your Name", { bold: true, size: 20, color, center })];
  if (r.headline) b.push(para(r.headline, { size: 11, center }));
  b.push(para([r.contact.email, r.contact.phone, r.contact.location, ...r.contact.links].filter(Boolean).join("  |  "), { size: 9, center, after: 160 }));
  const H = (t: string) => b.push(para(t.toUpperCase(), { bold: true, size: 11, color, border: d.heading === "rule" || d.heading === "underline", after: 80 }));
  const order = sectionOrder(r.section_order, d);
  for (const s of order) {
    if (s === "summary" && r.summary) { H("Summary"); b.push(para(r.summary)); }
    if (s === "skills" && r.skills.some((g) => g.items.length)) { H("Skills"); for (const g of r.skills) b.push(para((g.group && !/^(core )?skills$/i.test(g.group) ? g.group + ": " : "") + g.items.join(" • "))); }
    if (s === "experience" && r.experience.length) { H("Experience"); for (const e of r.experience) { b.push(para(`${e.title}${e.company ? " — " + e.company : ""}`, { bold: true, after: 0 })); const dt = [[e.start, e.end].filter(Boolean).join(" – "), e.location].filter(Boolean).join("  |  "); if (dt) b.push(para(dt, { size: 9 })); for (const x of e.bullets) b.push(para(x, { bullet: true, after: 20 })); } }
    if (s === "projects" && r.projects.length) { H("Projects"); for (const x of r.projects) { b.push(para(x.name + (x.tech.length ? ` (${x.tech.join(", ")})` : ""), { bold: true, after: 0 })); if (x.description) b.push(para(x.description)); for (const y of x.bullets) b.push(para(y, { bullet: true, after: 20 })); } }
    if (s === "education" && r.education.length) { H("Education"); for (const e of r.education) { b.push(para(`${e.degree}${e.institution ? " — " + e.institution : ""}`, { bold: true, after: 0 })); const dt = [e.start, e.end].filter(Boolean).join(" – "); if (dt || e.details) b.push(para([dt, e.details].filter(Boolean).join("  |  "), { size: 9 })); } }
    if (s === "certifications" && r.certifications.length) { H("Certifications"); for (const c of r.certifications) b.push(para(c, { bullet: true, after: 20 })); }
    if (s === "achievements" && r.achievements.length) { H("Achievements"); for (const c of r.achievements) b.push(para(c, { bullet: true, after: 20 })); }
    if (s === "languages" && r.languages?.length) { H("Languages"); b.push(para(r.languages.join(" • "))); }
    if (s === "custom") for (const cs of r.custom || []) if (cs.items.length) { H(cs.title || "Additional information"); for (const c of cs.items) b.push(para(c, { bullet: true, after: 20 })); }
  }
  const ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
  const sect = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="850" w:right="850" w:bottom="850" w:left="850" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>';
  return zipSync({
    "[Content_Types].xml": strToU8('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'),
    "_rels/.rels": strToU8('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'),
    "word/document.xml": strToU8(`<?xml version="1.0" encoding="UTF-8"?><w:document ${ns}><w:body>${b.join("")}${sect}</w:body></w:document>`),
  });
}

/* ------------------------------------------------------------------ interview questions and answers (PDF export) */
export async function interviewPdf(sess: any): Promise<Uint8Array> {
  const c = sess.config || {};
  const p = new Pdf();
  await p.init();
  const sub = "#5b6475";
  p.text(sess.title || "Interview preparation", { size: 18, bold: true, color: "#4f46e5", gap: 2 });
  p.text(`Role: ${c.role}   |   ${c.level}   |   Difficulty: ${c.difficulty}   |   ${sess.questions.length} questions`, { size: 9, color: sub, gap: 10 });
  const label = (t: string) => p.text(t, { size: 9.5, bold: true, color: "#334155" });
  sess.questions.forEach((q: any, i: number) => {
    p.ensure(70);
    p.text(`${i + 1}. ${q.question}`, { size: 11, bold: true, gap: 1 });
    p.text(`${q.category.replace("_", " ")} · ${q.difficulty}${q.basis ? " · about: " + q.basis : ""}`, { size: 8.5, color: sub, gap: 3 });
    if (q.answer) { label("Model answer"); p.text(q.answer, { gap: 3 }); }
    if (q.explanation) { label("Explanation"); p.text(q.explanation, { gap: 3 }); }
    if (q.code?.snippet) { label(`Code${q.code.language ? " (" + q.code.language + ")" : ""}`); for (const line of String(q.code.snippet).split("\n")) p.text(line.trim() || " ", { size: 8.5, indent: Math.min(String(line.match(/^\s*/)![0]).replace(/\t/g, "  ").length * 3, 120), color: "#0f172a" }); p.y -= 3; }
    if (q.criteria?.length) { label("What a strong answer covers"); for (const x of q.criteria) p.text(x, { bullet: "•", indent: 4 }); p.y -= 3; }
    if (q.follow_ups?.length) { label("Follow-up questions"); for (const x of q.follow_ups) p.text(x, { bullet: "•", indent: 4 }); p.y -= 3; }
    const a = sess.answers?.[q.id];
    if (a) { label("Your answer"); p.text(a.text, { gap: 2 }); p.text(`Feedback: ${a.feedback?.score}/10 — ${a.feedback?.verdict || ""}`, { bold: true, color: "#047857" }); for (const x of a.feedback?.improvements || []) p.text(x, { bullet: "•", indent: 4 }); }
    p.y -= 10;
  });
  if (sess.report) { p.ensure(60); p.text("Report", { size: 14, bold: true, color: "#4f46e5", gap: 2 }); p.text(sess.report.summary || "", { gap: 3 }); p.text(`Average ${sess.report.average ?? "—"}/10 · ${sess.report.readiness}`, { bold: true }); }
  return p.bytes();
}

/* ------------------------------------------------------------------ ATS report PDF */
export async function atsReportPdf(report: any, advice: any, score: number): Promise<Uint8Array> {
  const d = TEMPLATES.modern_professional;
  const p = new Pdf();
  await p.init();
  p.text("ATS Analysis Report", { size: 20, bold: true, color: "#4f46e5" });
  p.text(`Estimated score: ${score}/100`, { size: 13, bold: true, gap: 4 });
  for (const [k, c] of Object.entries<any>(report.categories || {})) {
    p.text(`${c.label || k[0].toUpperCase() + k.slice(1)}: ${c.score}/${c.max}`, { bold: true });
    for (const x of c.checks) p.text(`${x.passed ? "[pass]" : "[fix]"} ${x.check}`, { size: 9, indent: 8 });
  }
  if (report.formatting_issues?.length) { p.heading("Formatting issues", d); for (const i of report.formatting_issues) p.text(i, { bullet: "•" }); }
  if (advice?.recommendations?.length) {
    p.heading("Recommendations", d);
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
