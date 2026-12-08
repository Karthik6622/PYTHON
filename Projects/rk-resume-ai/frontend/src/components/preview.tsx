"use client";
import { useEffect, useRef, useState } from "react";

export const SAMPLE = {
  name: "Alex Morgan", headline: "Senior QA Automation Engineer",
  contact: { email: "alex@example.com", phone: "+1 555 0100", location: "Remote", links: ["linkedin.com/in/alexmorgan"] },
  summary: "QA engineer with 6 years of experience building reliable automation frameworks for web and API products, focused on fast feedback and clear reporting.",
  experience: [
    { title: "Senior QA Engineer", company: "Northwind", start: "2022", end: "Present", bullets: ["Built a Playwright + Python suite covering the checkout journey", "Cut regression time from 6 hours to 40 minutes with parallel runs", "Mentored 4 engineers on API testing practices"] },
    { title: "QA Engineer", company: "Contoso", start: "2019", end: "2022", bullets: ["Automated 300+ API tests with Pytest and CI pipelines", "Partnered with developers to catch defects before release"] },
  ],
  education: [{ degree: "B.E. Computer Science", institution: "State University", start: "2015", end: "2019", details: "" }],
  skills: [{ group: "Core Skills", items: ["Python", "Playwright", "Selenium", "Pytest", "REST APIs", "CI/CD", "SQL", "Git"] }],
  projects: [{ name: "Self-healing test framework", description: "Open-source locator recovery for UI tests", tech: ["Python", "Playwright"], bullets: ["Reduced flaky failures by auto-repairing selectors"], link: "" }],
  certifications: ["ISTQB Foundation"], achievements: [],
};

type R = typeof SAMPLE;
const ORDER: Record<string, string[]> = {
  classic_ats: ["summary", "experience", "education", "skills", "projects", "certifications"],
  modern_professional: ["summary", "experience", "skills", "projects", "education", "certifications"],
  software_engineer: ["skills", "experience", "projects", "education", "certifications"],
  ai_engineer: ["summary", "projects", "experience", "skills", "education", "certifications"],
  qa_automation: ["summary", "skills", "experience", "projects", "education", "certifications"],
  executive_minimal: ["summary", "experience", "education", "skills", "certifications"],
};
const ACCENT: Record<string, string> = { classic_ats: "#111827", modern_professional: "#4f46e5", software_engineer: "#0e7490", ai_engineer: "#7c3aed", qa_automation: "#047857", executive_minimal: "#1f2937" };

/** Paper-style preview. Layout varies per template (heading style, section order, header alignment, skill chips). */
export function ResumePreview({ data, template, scale = 1 }: { data: any; template: string; scale?: number }) {
  const d: R = { ...SAMPLE, ...data, contact: { ...SAMPLE.contact, ...(data?.contact || {}) } };
  const ac = ACCENT[template] || "#111827";
  const serif = template === "executive_minimal";
  const center = template === "executive_minimal";
  const chips = template === "software_engineer" || template === "qa_automation" || template === "ai_engineer";
  const band = template === "modern_professional";
  const H = ({ t }: { t: string }) => (
    <h3 style={{ color: ac, borderBottom: band ? "none" : `1.5px solid ${ac}`, borderLeft: band ? `4px solid ${ac}` : "none", paddingLeft: band ? 6 : 0, letterSpacing: ".08em", fontSize: 10.5, fontWeight: 700, margin: "12px 0 5px", textTransform: "uppercase" }}>{t}</h3>
  );
  const sec: Record<string, React.ReactElement | null> = {
    summary: d.summary ? <div><H t="Summary" /><p>{d.summary}</p></div> : null,
    skills: d.skills?.some((g: any) => g.items?.length) ? <div><H t="Skills" />{chips ? <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>{d.skills.flatMap((g: any) => g.items).map((s: string, i: number) => <span key={i} style={{ border: `1px solid ${ac}`, borderRadius: 4, padding: "1px 6px", fontSize: 9.5, color: ac }}>{s}</span>)}</div> : <p>{d.skills.flatMap((g: any) => g.items).join(" • ")}</p>}</div> : null,
    experience: d.experience?.length ? <div><H t="Experience" />{d.experience.map((e: any, i: number) => <div key={i} style={{ marginBottom: 6 }}><div style={{ display: "flex", justifyContent: "space-between" }}><b>{e.title}{e.company ? ` — ${e.company}` : ""}</b><span style={{ color: "#666", fontSize: 9.5 }}>{[e.start, e.end].filter(Boolean).join(" – ")}</span></div><ul style={{ margin: "2px 0 0 14px", listStyle: "disc" }}>{(e.bullets || []).filter(Boolean).map((b: string, j: number) => <li key={j}>{b}</li>)}</ul></div>)}</div> : null,
    projects: d.projects?.length ? <div><H t="Projects" />{d.projects.map((p: any, i: number) => <div key={i} style={{ marginBottom: 5 }}><b>{p.name}</b>{p.tech?.length ? <span style={{ color: "#666" }}> ({p.tech.join(", ")})</span> : null}{p.description && <div>{p.description}</div>}<ul style={{ margin: "2px 0 0 14px", listStyle: "disc" }}>{(p.bullets || []).filter(Boolean).map((b: string, j: number) => <li key={j}>{b}</li>)}</ul></div>)}</div> : null,
    education: d.education?.length ? <div><H t="Education" />{d.education.map((e: any, i: number) => <div key={i} style={{ display: "flex", justifyContent: "space-between" }}><span><b>{e.degree}</b>{e.institution ? ` — ${e.institution}` : ""}</span><span style={{ color: "#666", fontSize: 9.5 }}>{[e.start, e.end].filter(Boolean).join(" – ")}</span></div>)}</div> : null,
    certifications: d.certifications?.length ? <div><H t="Certifications" /><p>{d.certifications.join(" • ")}</p></div> : null,
  };
  return (
    <div style={{ width: 595, minHeight: 842, background: "#fff", color: "#111", padding: "38px 42px", fontFamily: serif ? "Georgia, 'Times New Roman', serif" : "'Segoe UI', Arial, sans-serif", fontSize: 10.5, lineHeight: 1.4, transform: `scale(${scale})`, transformOrigin: "top left", textAlign: "left", boxSizing: "border-box" }}>
      <div style={{ textAlign: center ? "center" : "left", borderBottom: band ? `3px solid ${ac}` : "none", paddingBottom: band ? 8 : 0 }}>
        <div style={{ fontSize: 22, fontWeight: 800, color: ac }}>{d.name || "Your Name"}</div>
        {d.headline && <div style={{ fontSize: 11.5, marginTop: 1 }}>{d.headline}</div>}
        <div style={{ fontSize: 9.5, color: "#555", marginTop: 3 }}>{[d.contact.email, d.contact.phone, d.contact.location, ...(d.contact.links || [])].filter(Boolean).join("  |  ")}</div>
      </div>
      {(ORDER[template] || ORDER.classic_ats).map((k) => <div key={k}>{sec[k]}</div>)}
    </div>
  );
}

/** Scales the A4 preview to exactly fill its container width (no empty margin), with the height following the content. */
export function FitPreview({ data, template }: { data: any; template: string }) {
  const outer = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const [dim, setDim] = useState({ w: 595, h: 842 });
  useEffect(() => {
    const o = outer.current, i = inner.current;
    if (!o || !i) return;
    const measure = () => setDim({ w: o.clientWidth || 595, h: i.offsetHeight || 842 });
    const ro = new ResizeObserver(measure);
    ro.observe(o); ro.observe(i); measure();
    return () => ro.disconnect();
  }, []);
  const scale = dim.w / 595;
  return (
    <div ref={outer} style={{ width: "100%", height: dim.h * scale, overflow: "hidden", background: "#fff" }}>
      <div ref={inner} style={{ width: 595, transform: `scale(${scale})`, transformOrigin: "top left" }}><ResumePreview data={data} template={template} /></div>
    </div>
  );
}