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
    files = unzipSync(data, { filter: (f) => { total += f.originalSize; if (total > 40_000_000) throw new Error("bomb"); return f.name === "word/document.xml" || /vbaProject/i.test(f.name); } });
  } catch { throw new ApiError(400, "unsafe_file", "This DOCX could not be read safely."); }
  if (Object.keys(files).some((k) => /vbaProject/i.test(k))) throw new ApiError(400, "unsafe_file", "This DOCX contains macros and was rejected for safety.");
  const xml = files["word/document.xml"];
  if (!xml) throw new ApiError(400, "unreadable_file", "We could not read text from this DOCX.");
  const doc = new TextDecoder().decode(xml);
  const paras = doc.split(/<w:p[ >]/).slice(1).map((p) => {
    const bullet = /<w:numPr>/.test(p) ? "• " : "";
    const t = p.replace(/<w:tab\/>/g, "\t").replace(/<w:br\/>/g, "\n").replace(/<[^>]+>/g, "");
    return bullet + decodeEntities(t).trim();
  });
  return paras.filter(Boolean).join("\n");
}

export async function pdfText(data: Uint8Array): Promise<{ text: string; pages: number }> {
  try {
    const { getDocumentProxy } = await import("unpdf");
    const pdf = await getDocumentProxy(new Uint8Array(data));
    const pages: string[] = [];
    for (let p = 1; p <= pdf.numPages; p++) {
      const content = await (await pdf.getPage(p)).getTextContent();
      // Rebuild visual lines from glyph positions: group by baseline (y), then order left to right.
      const rows = new Map<number, { x: number; s: string }[]>();
      for (const it of content.items as any[]) {
        if (!it.str?.trim() && !it.hasEOL) continue;
        const y = Math.round(it.transform[5] / 3);
        const row = rows.get(y) || rows.set(y, []).get(y)!;
        row.push({ x: it.transform[4], s: it.str });
      }
      pages.push([...rows.entries()].sort((a, b) => b[0] - a[0]).map(([, r]) => r.sort((a, b) => a.x - b.x).map((i) => i.s).join(" ").replace(/\s+/g, " ").trim()).filter(Boolean).join("\n"));
    }
    return { text: pages.join("\n\n"), pages: pdf.numPages };
  } catch { throw new ApiError(400, "unreadable_file", "We could not read this PDF. It may be damaged or password-protected."); }
}

const HEADINGS: Record<string, RegExp> = {
  summary: /^(professional\s+)?(summary|profile|objective|about( me)?|career objective)$/i,
  experience: /^((professional|work|relevant)\s+)?(experience|employment( history)?|work history)$/i,
  education: /^(education|academics?|academic (background|qualifications?))$/i,
  skills: /^((technical|core|key)\s+)?(skills|competencies|technologies|tech stack)$/i,
  projects: /^((personal|key|academic)\s+)?projects?$/i,
  certifications: /^(certifications?|certificates?|licenses?( & certifications?)?)$/i,
  achievements: /^(achievements?|awards?( & honou?rs)?|accomplishments)$/i,
  languages: /^languages?$/i,
};

export function normalizeText(t: string): string {
  return t.replace(/\r/g, "").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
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
