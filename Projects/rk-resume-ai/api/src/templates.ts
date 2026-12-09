/**
 * Resume template catalogue. The SAME file is copied to frontend/src/lib/templates.ts so the on-screen preview and the
 * downloaded PDF use one definition (a test fails if the two copies drift apart).
 */
export type Header = "left" | "center" | "band" | "split";
export type Heading = "rule" | "bar" | "pill" | "caps" | "underline";
export type Skills = "inline" | "chips" | "list";
export type Font = "sans" | "serif";
export interface TemplateDef {
  name: string; premium: boolean; desc: string; category: string; accent: string;
  header: Header; heading: Heading; skills: Skills; font: Font;
  /** "left"/"right" = two columns with a sidebar holding skills, education and certifications. */
  sidebar?: "left" | "right"; sidebarTint?: string;
  /** ATS-safe = single column, plain text order. Sidebar layouts are still parsed fine by most modern ATS, but are flagged honestly. */
  ats: "best" | "good";
  order: string[];
  dense?: boolean;
  /** Extra credits charged the first time a resume is downloaded with this template (0 = included in every paid plan). */
  credits?: number;
}

const MAIN = ["summary", "experience", "projects", "skills", "education", "certifications", "achievements"];
export const TEMPLATES: Record<string, TemplateDef> = {
  classic_ats: { name: "Classic ATS", premium: false, category: "ATS essentials", desc: "Plain single-column layout that every ATS reads correctly.", accent: "#111827", header: "left", heading: "rule", skills: "inline", font: "sans", ats: "best", order: ["summary", "experience", "education", "skills", "projects", "certifications", "achievements"] },
  clean_minimal: { name: "Clean Minimal", premium: false, category: "ATS essentials", desc: "Airy, centred header with thin rules — calm and readable.", accent: "#334155", header: "center", heading: "underline", skills: "inline", font: "sans", ats: "best", order: MAIN },
  compact_one_page: { name: "Compact One-Page", premium: false, category: "ATS essentials", desc: "Tighter spacing to fit more experience on a single page.", accent: "#0f172a", header: "split", heading: "caps", skills: "inline", font: "sans", ats: "best", dense: true, order: ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"] },
  modern_professional: { name: "Modern Professional", premium: true, category: "Professional", desc: "Indigo accent bars and a bold header band.", accent: "#4f46e5", header: "band", heading: "bar", skills: "chips", font: "sans", ats: "best", order: ["summary", "experience", "skills", "projects", "education", "certifications", "achievements"] },
  executive_minimal: { name: "Executive Minimal", premium: true, category: "Professional", desc: "Understated serif layout for senior and leadership roles.", accent: "#1f2937", header: "center", heading: "caps", skills: "inline", font: "serif", ats: "best", order: ["summary", "experience", "education", "skills", "certifications", "achievements"] },
  consultant: { name: "Consultant", premium: true, category: "Professional", desc: "Split header and crisp navy rules — made for client-facing roles.", accent: "#1e3a8a", header: "split", heading: "rule", skills: "inline", font: "sans", ats: "best", order: MAIN },
  finance_classic: { name: "Finance Classic", premium: true, category: "Professional", desc: "Traditional serif with a deep green accent for banking and finance.", accent: "#14532d", header: "left", heading: "underline", skills: "list", font: "serif", ats: "best", order: ["summary", "experience", "education", "certifications", "skills", "achievements"] },
  software_engineer: { name: "Software Engineer", premium: true, category: "Tech", desc: "Skills-first layout with tech chips for engineering roles.", accent: "#0e7490", header: "left", heading: "bar", skills: "chips", font: "sans", ats: "best", order: ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"] },
  ai_engineer: { name: "AI Engineer", premium: true, category: "Tech", desc: "Projects-forward layout for AI and ML roles.", accent: "#7c3aed", header: "band", heading: "pill", skills: "chips", font: "sans", ats: "best", order: ["summary", "projects", "experience", "skills", "education", "certifications", "achievements"] },
  qa_automation: { name: "QA Automation", premium: true, category: "Tech", desc: "Highlights tools, frameworks and test coverage up front.", accent: "#047857", header: "left", heading: "pill", skills: "chips", font: "sans", ats: "best", order: ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"] },
  data_scientist: { name: "Data Scientist", premium: true, category: "Tech", desc: "Right sidebar for skills and education, main column for impact.", accent: "#0369a1", header: "left", heading: "bar", skills: "list", font: "sans", sidebar: "right", sidebarTint: "#f0f9ff", ats: "good", order: MAIN },
  devops_cloud: { name: "DevOps & Cloud", premium: true, category: "Tech", desc: "Dark-accent sidebar listing platforms, tools and certifications.", accent: "#c2410c", header: "band", heading: "rule", skills: "list", font: "sans", sidebar: "left", sidebarTint: "#fff7ed", ats: "good", order: MAIN },
  aurora_sidebar: { name: "Aurora Sidebar", premium: true, category: "Modern", desc: "Elegant left sidebar with a violet accent — modern and memorable.", accent: "#6d28d9", header: "left", heading: "caps", skills: "list", font: "sans", sidebar: "left", sidebarTint: "#f5f3ff", ats: "good", order: MAIN },
  startup_bold: { name: "Startup Bold", premium: true, category: "Modern", desc: "Big name, pill headings and chips — confident and energetic.", accent: "#db2777", header: "left", heading: "pill", skills: "chips", font: "sans", ats: "best", order: ["summary", "experience", "projects", "skills", "education", "certifications", "achievements"] },
  product_manager: { name: "Product Manager", premium: true, category: "Modern", desc: "Teal header band and outcome-focused section order.", accent: "#0f766e", header: "band", heading: "underline", skills: "chips", font: "sans", ats: "best", order: ["summary", "experience", "skills", "projects", "education", "certifications", "achievements"] },
  designer_studio: { name: "Designer Studio", premium: true, category: "Creative", desc: "Warm amber sidebar and generous whitespace for creative roles.", accent: "#b45309", header: "center", heading: "caps", skills: "chips", font: "sans", sidebar: "right", sidebarTint: "#fffbeb", ats: "good", order: MAIN },
  healthcare_clean: { name: "Healthcare Clean", premium: true, category: "Industry", desc: "Calm blue serif layout for clinical and healthcare roles.", accent: "#1d4ed8", header: "center", heading: "rule", skills: "inline", font: "serif", ats: "best", order: ["summary", "experience", "certifications", "education", "skills", "achievements"] },
  academic_cv: { name: "Academic CV", premium: true, category: "Industry", desc: "Education-first serif CV for research and teaching positions.", accent: "#7f1d1d", header: "center", heading: "underline", skills: "inline", font: "serif", ats: "best", order: ["summary", "education", "experience", "projects", "certifications", "achievements", "skills"] },
  harvard_classic: { name: "Harvard Classic", premium: false, category: "ATS essentials", desc: "The university career-office format: serif, single column, education and experience first.", accent: "#111111", header: "center", heading: "rule", skills: "inline", font: "serif", ats: "best", order: ["summary", "education", "experience", "projects", "skills", "certifications", "achievements"] },
  recruiter_favorite: { name: "Recruiter Favorite", premium: true, category: "ATS essentials", desc: "Skills block near the top and strong rules — the layout recruiters scan fastest.", accent: "#0b3d91", header: "split", heading: "rule", skills: "inline", font: "sans", ats: "best", order: ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"], credits: 2 },
  ivy_league: { name: "Ivy League", premium: true, category: "Signature", desc: "Refined serif with small-caps headings for top-tier and senior applications.", accent: "#7a1f2b", header: "center", heading: "caps", skills: "inline", font: "serif", ats: "best", order: ["summary", "experience", "education", "skills", "projects", "certifications", "achievements"], credits: 2 },
  tech_lead_pro: { name: "Tech Lead Pro", premium: true, category: "Signature", desc: "Header band, skill chips and projects up front — made for senior engineers and leads.", accent: "#0f4c81", header: "band", heading: "bar", skills: "chips", font: "sans", ats: "best", order: ["summary", "skills", "experience", "projects", "certifications", "education", "achievements"], credits: 3 },
  executive_signature: { name: "Executive Signature", premium: true, category: "Signature", desc: "Quiet luxury for directors and VPs: serif, generous spacing, achievements highlighted.", accent: "#3f3f46", header: "split", heading: "underline", skills: "list", font: "serif", ats: "best", order: ["summary", "achievements", "experience", "education", "certifications", "skills", "projects"], credits: 3 },
};
export const SIDEBAR_SECTIONS = ["skills", "education", "certifications", "languages"];
/** The order sections are drawn in: the user's saved order, then anything the template adds, then languages and custom sections. */
export const sectionOrder = (saved: string[] | undefined, d: TemplateDef): string[] => [...new Set([...(saved?.length ? saved : d.order), ...d.order, "languages", "custom"])];
