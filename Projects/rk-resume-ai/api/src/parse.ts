import { unzipSync } from "fflate";
import { ApiError } from "./types";

export const MAX_BYTES = 5 * 1024 * 1024;
export type FileKind = "pdf" | "docx" | "png" | "jpg";

const starts = (b: Uint8Array, sig: number[]) => sig.every((v, i) => b[i] === v);

/** Extension, MIME and magic bytes must all agree. Active content is rejected. */
export function validateUpload(name: string, mime: string, data: Uint8Array): FileKind {
  if (!data.length) throw new ApiError(400, "empty_file", "That file is empty.");
  if (data.length > MAX_BYTES) throw new ApiError(413, "file_too_large", "Files can be up to 5 MB.");
  const ext = (name.split(".").pop() || "").toLowerCase();
  const m = (mime || "").toLowerCase();
  let kind: FileKind;
  if (ext === "pdf" && starts(data, [0x25, 0x50, 0x44, 0x46]) && (!m || m.includes("pdf") || m.includes("octet"))) kind = "pdf";
  else if (ext === "docx" && starts(data, [0x50, 0x4b, 0x03, 0x04]) && (!m || m.includes("officedocument") || m.includes("octet") || m.includes("zip"))) kind = "docx";
  else if (ext === "png" && starts(data, [0x89, 0x50, 0x4e, 0x47]) && (!m || m === "image/png")) kind = "png";
  else if ((ext === "jpg" || ext === "jpeg") && starts(data, [0xff, 0xd8, 0xff]) && (!m || m === "image/jpeg")) kind = "jpg";
  else throw new ApiError(400, "unsupported_file", "Upload a PDF or DOCX resume (PNG/JPG images are read with OCR). The file type does not match its content.");
  return kind;
}

/** Many ordinary PDFs (exports from Word, Canva, Google Docs) contain link/open actions. We only ever extract text and never run anything,
 *  so these are not a risk: we note them for the user instead of rejecting the resume. */
export function pdfNotes(data: Uint8Array): string[] {
  const head = new TextDecoder("latin1").decode(data.subarray(0, Math.min(data.length, 600_000))).replace(/stream[\s\S]*?endstream/g, "");
  return /\/(JavaScript|JS)\b\s*[(<\/]/.test(head) ? ["This PDF contains embedded scripts. They were ignored; only the text was read."] : [];
}

export const cleanFilename = (n: string) => (n.split(/[\\/]/).pop() || "resume").replace(/[^\w.\- ()]/g, "_").slice(0, 120) || "resume";

const decodeEntities = (s: string) => s.replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n));

/** First embedded picture of a DOCX (usually the candidate photo), as a data URL; null when there is none or it is large. */
export function docxPhoto(data: Uint8Array): string | null {
  try {
    const files = unzipSync(data, { filter: (f) => /^word\/media\/[^/]+\.(png|jpe?g)$/i.test(f.name) });
    const pic = Object.entries(files).map(([n, b]) => ({ n, b })).filter((x) => x.b.length > 4000 && x.b.length < 900_000).sort((a, b) => a.n.localeCompare(b.n))[0];
    if (!pic) return null;
    let bin = "";
    for (let i = 0; i < pic.b.length; i += 0x8000) bin += String.fromCharCode(...pic.b.subarray(i, i + 0x8000));
    return `data:image/${/png$/i.test(pic.n) ? "png" : "jpeg"};base64,${btoa(bin)}`;
  } catch { return null; }
}

export function docxText(data: Uint8Array): string {
  let total = 0;
  let files: Record<string, Uint8Array>;
  try {
    files = unzipSync(data, { filter: (f) => { total += f.originalSize; if (total > 40_000_000) throw new Error("bomb"); return f.name === "word/document.xml" || f.name === "word/_rels/document.xml.rels" || /vbaProject/i.test(f.name); } });
  } catch { throw new ApiError(400, "unsafe_file", "This DOCX could not be read safely."); }
  if (Object.keys(files).some((k) => /vbaProject/i.test(k))) throw new ApiError(400, "unsafe_file", "This DOCX contains macros and was rejected for safety.");
  const xml = files["word/document.xml"];
  if (!xml) throw new ApiError(400, "unreadable_file", "We could not read text from this DOCX.");
  const doc = new TextDecoder().decode(xml);
  const paras = doc.split(/<w:p[ >]/).slice(1).map((raw) => {
    const p = raw.replace(/^[^>]*>/, ""); // drop the <w:p ...> attributes that the split leaves behind
    const bullet = /<w:numPr>/.test(p) ? "• " : "";
    const t = p.replace(/<w:tab\/>/g, "\t").replace(/<w:br\/>/g, "\n").replace(/<[^>]+>/g, "");
    return bullet + decodeEntities(t).trim();
  });
  const body = paras.filter(Boolean).join("\n");
  // Like PDFs, Word files often show a label ("Portfolio", "LinkedIn") over the real link; ATS parsers read the link target too.
  const rels = files["word/_rels/document.xml.rels"] ? new TextDecoder().decode(files["word/_rels/document.xml.rels"]) : "";
  const links = [...new Set([...rels.matchAll(/Target="([^"]+)"[^>]*TargetMode="External"|TargetMode="External"[^>]*Target="([^"]+)"/g)].map((m) => decodeEntities(m[1] || m[2] || "")))]
    .filter((u) => /^(mailto:|tel:|https?:)/i.test(u)).map((u) => u.replace(/^mailto:/i, "").replace(/^tel:/i, "").split("?")[0]).filter((u) => !body.includes(u)).slice(0, 6);
  return links.length ? `${body}\n\nLinks: ${links.join(" | ")}` : body;
}

/** Joins the pieces of one visual line. Spaces come from the real gaps between pieces, so letter-spaced headings ("S U M M A R Y") stay words. */
function joinRow(r: { x: number; w: number; fs: number; s: string }[]): string {
  if (r.length === 1) return r[0].s.replace(/\s+/g, " ").trim();
  const gaps = r.slice(1).map((c, i) => c.x - (r[i].x + r[i].w));
  const single = r.filter((c) => c.s.trim().length === 1).length / r.length > 0.6 && r.length >= 5;
  let limit = Math.max(1, r.reduce((a, c) => a + c.fs, 0) / r.length) * 0.18;
  if (single) { // glyph-by-glyph text: letter gaps are tiny and word gaps much bigger
    const sorted = [...gaps].filter((g) => g > 0).sort((a, b) => a - b);
    const med = sorted[Math.floor(sorted.length / 2)] || 0;
    limit = Math.max(limit, med * 1.7);
  }
  let out = r[0].s;
  for (let i = 1; i < r.length; i++) {
    const s = r[i].s;
    const need = !out.endsWith(" ") && !s.startsWith(" ") && (r[i - 1].w <= 0 || gaps[i - 1] > limit);
    out += (need ? " " : "") + s;
  }
  return out.replace(/\s+/g, " ").trim();
}

export async function pdfText(data: Uint8Array): Promise<{ text: string; pages: number }> {
  try {
    const { getDocumentProxy } = await import("unpdf");
    const pdf = await getDocumentProxy(new Uint8Array(data));
    const pages: string[] = [];
    const hidden = new Set<string>();
    for (let p = 1; p <= pdf.numPages; p++) {
      const page = await pdf.getPage(p);
      // Emails and profile links are often hyperlinks whose visible text is a label; ATS parsers read the link target too.
      for (const a of (await page.getAnnotations().catch(() => [])) as any[]) { const u = String(a.url || a.unsafeUrl || ""); if (/^(mailto:|tel:|https?:)/i.test(u)) hidden.add(u.replace(/^mailto:/i, "").replace(/^tel:/i, "").split("?")[0]); }
      const content = await page.getTextContent();
      // Rebuild visual lines from glyph positions: group by baseline (y), then order left to right.
      const rows = new Map<number, { x: number; w: number; fs: number; s: string }[]>();
      for (const it of content.items as any[]) {
        if (!it.str?.trim() && !it.hasEOL) continue;
        const y = Math.round(it.transform[5] / 3);
        const row = rows.get(y) || rows.set(y, []).get(y)!;
        row.push({ x: it.transform[4], w: Number(it.width) || 0, fs: Math.abs(it.transform[3]) || Number(it.height) || 10, s: it.str });
      }
      pages.push([...rows.entries()].sort((a, b) => b[0] - a[0]).map(([, r]) => joinRow(r.sort((a, b) => a.x - b.x))).filter(Boolean).join("\n"));
    }
    const body = pages.join("\n\n");
    const extra = [...hidden].filter((u) => !body.includes(u)).slice(0, 6);
    return { text: extra.length ? `${body}\n\nLinks: ${extra.join(" | ")}` : body, pages: pdf.numPages };
  } catch { throw new ApiError(400, "unreadable_file", "We could not read this PDF. It may be damaged or password-protected."); }
}

const HEADINGS: Record<string, RegExp> = {
  summary: /^((professional|executive|career)\s+)?(summary|profile|objective|overview)$|^about( me)?$|^career objective$/i,
  experience: /^((professional|work|relevant|industry)\s+)?(experience|employment( history)?|work history|career history)$/i,
  education: /^(education(al)?( (background|qualifications?|details))?|academics?|academic (background|qualifications?))$/i,
  skills: /^((technical|core|key|professional|it)\s+)?(skills( (&|and) (tools|technologies|expertise))?|competencies|technologies|tech stack|expertise|proficiency|skill ?set|tools( (&|and) technologies)?)$|^(technical|areas of|core) (expertise|proficiency)$|^tools & technologies$/i,
  projects: /^((personal|key|academic|major|selected)\s+)?projects?$/i,
  certifications: /^(certifications?|certificates?|licenses?( & certifications?)?)$/i,
  achievements: /^(achievements?|awards?( & honou?rs)?|accomplishments)$/i,
  languages: /^languages?( known)?$/i,
  volunteer: /^(volunteer(ing)?( experience| work)?|community (service|involvement))$/i,
  publications: /^(publications?|research( papers)?|patents?)$/i,
  training: /^(training(s)?( (&|and) courses)?|courses?|professional development|workshops?)$/i,
  interests: /^(interests?|hobbies( (&|and) interests)?)$/i,
};

const HEADING_NAME: Record<string, string> = { summary: "Summary", experience: "Experience", education: "Education", skills: "Skills", projects: "Projects", certifications: "Certifications", achievements: "Achievements", languages: "Languages", volunteer: "Volunteering", publications: "Publications", training: "Training", interests: "Interests" };
const COMPACT = Object.fromEntries(Object.entries(HEADINGS).map(([k, re]) => [k, new RegExp(re.source.replace(/\\s\+/g, "\\s*"), "i")]));
/** "P R O F E S S I O N A L  S U M M A R Y" -> "Summary" when it is clearly a section heading. */
function unspace(line: string): string {
  const parts = line.trim().split(/\s+/);
  if (parts.length < 5 || parts.filter((x) => x.length === 1).length / parts.length < 0.8) return line;
  const compact = parts.join("").replace(/[:\-–—_]+$/, "");
  const hit = Object.keys(COMPACT).find((k) => COMPACT[k].test(compact));
  return hit ? HEADING_NAME[hit] : line;
}

export function normalizeText(t: string): string {
  return t.replace(/\r/g, "").split("\n").map(unspace).join("\n").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}

export function detectSections(text: string): Record<string, string> {
  const out: Record<string, string[]> = { header: [] };
  let cur = "header";
  for (const line of text.split("\n")) {
    const t = line.trim().replace(/[:\-–—_]+$/, "").trim();
    const hit = t.length > 0 && t.length < 40 ? Object.keys(HEADINGS).find((k) => HEADINGS[k].test(t)) : undefined;
    if (hit) { cur = hit in out ? hit + "_2" : hit; out[cur] = []; continue; }
    out[cur].push(line);
  }
  return Object.fromEntries(Object.entries(out).map(([k, v]) => [k, v.join("\n").trim()]).filter(([, v]) => v));
}

export function contactInfo(text: string) {
  const email = text.match(/[\w.+-]+@[\w-]+\.[\w.-]+/)?.[0] || "";
  const phone = text.match(/(\+?\d[\d\s().-]{8,15}\d)/)?.[0]?.trim() || "";
  const links = [...new Set(text.match(/(?:https?:\/\/)?(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com|behance\.net)\/[^\s,;)]+/gi) || [])].slice(0, 5);
  return { email, phone, links };
}

export interface Parsed { text: string; pages: number; sections: Record<string, string>; contact: ReturnType<typeof contactInfo>; needs_ocr: boolean; parse_notes: string[] }

export function buildParsed(rawText: string, pages: number, notes: string[] = []): Parsed {
  const text = normalizeText(rawText);
  return { text, pages, sections: detectSections(text), contact: contactInfo(text), needs_ocr: text.length < 200, parse_notes: notes };
}

const RESUME_WORDS = /\b(experience|employment|work history|education|skills?|projects?|certifications?|internships?|responsibilities|achievements|university|college|school|degree|bachelor|master|b\.?\s?tech|b\.?\s?e\.?|m\.?\s?tech|mba|diploma|engineer|developer|manager|analyst|intern|consultant|designer|teacher|nurse|accountant|executive|officer|assistant|specialist|worked|managed|developed|led|designed|implemented|curriculum vitae|resume|résumé|profile|objective|summary|linkedin)\b/gi;
const DATE_RANGE = /\b((19|20)\d{2}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(?:(19|20)\d{2})?\s*(?:-|–|—|to)\s*((19|20)\d{2}|present|current|now|till date|date)\b/i;
/** A light check that a file is a resume at all (a book cover or a random document is not). It counts basic signals and needs only a few, so unusual resumes still pass. */
export function looksLikeResume(p: Parsed): { ok: boolean; signals: string[] } {
  const signals: string[] = [];
  if (p.contact.email || p.contact.phone || p.contact.links.length) signals.push("contact");
  const heads = Object.keys(p.sections).filter((k) => k !== "header");
  if (heads.length) signals.push("sections");
  if (DATE_RANGE.test(p.text)) signals.push("dates");
  const words = new Set((p.text.match(RESUME_WORDS) || []).map((w) => w.toLowerCase()));
  if (words.size >= 4) signals.push("vocabulary");
  return { ok: signals.length >= 2 || (heads.length >= 2 && words.size >= 3) || (signals.includes("contact") && words.size >= 2), signals };
}
