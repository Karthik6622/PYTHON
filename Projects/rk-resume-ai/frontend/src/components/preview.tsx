"use client";
import { useEffect, useRef, useState } from "react";
import { SIDEBAR_SECTIONS, TEMPLATES, TemplateDef, sectionOrder } from "@/lib/templates";

export const SAMPLE = {
  name: "Alex Morgan", headline: "Senior QA Automation Engineer",
  contact: { email: "[REDACTED_EMAIL_ADDRESS_10]", phone: "+1 555 0100", location: "Remote", links: ["linkedin.com/in/alexmorgan"] },
  summary: "QA engineer with 6 years of experience building reliable automation frameworks for web and API products, focused on fast feedback and clear reporting.",
  experience: [
    { title: "Senior QA Engineer", company: "Northwind", start: "2022", end: "Present", bullets: ["Built a Playwright + Python suite covering the checkout journey", "Cut regression time from 6 hours to 40 minutes with parallel runs", "Mentored 4 engineers on API testing practices"] },
    { title: "QA Engineer", company: "Contoso", start: "2019", end: "2022", bullets: ["Automated 300+ API tests with Pytest and CI pipelines", "Partnered with developers to catch defects before release"] },
  ],
  education: [{ degree: "B.E. Computer Science", institution: "State University", start: "2015", end: "2019", details: "" }],
  skills: [{ group: "Core Skills", items: ["Python", "Playwright", "Selenium", "Pytest", "REST APIs", "CI/CD", "SQL", "Git"] }],
  projects: [{ name: "Self-healing test framework", description: "Open-source locator recovery for UI tests", tech: ["Python", "Playwright"], bullets: ["Reduced flaky failures by auto-repairing selectors"], link: "" }],
  certifications: ["ISTQB Foundation"], achievements: [] as string[], languages: [] as string[], custom: [] as { title: string; items: string[] }[],
};

const SUB = "#5b6475";

function Heading({ t, d }: { t: string; d: TemplateDef }) {
  const base: React.CSSProperties = { fontSize: 10.5, fontWeight: 700, textTransform: "uppercase", margin: "12px 0 6px", color: d.accent };
  if (d.heading === "pill") return <h3 style={{ ...base, display: "inline-block", background: d.accent, color: "#fff", padding: "2px 8px", borderRadius: 3 }}>{t}</h3>;
  if (d.heading === "bar") return <h3 style={{ ...base, borderLeft: `3.5px solid ${d.accent}`, paddingLeft: 6 }}>{t}</h3>;
  if (d.heading === "caps") return <h3 style={{ ...base, letterSpacing: ".28em", fontSize: 9.5 }}>{t}</h3>;
  if (d.heading === "underline") return <h3 style={{ ...base }}>{t}<span style={{ display: "block", width: 34, height: 2, background: d.accent, marginTop: 3 }} /></h3>;
  return <h3 style={{ ...base, borderBottom: `1px solid ${d.accent}`, paddingBottom: 2 }}>{t}</h3>;
}

/** Paper-style preview driven by the same template catalogue as the PDF export. */
export function ResumePreview({ data, template, scale = 1 }: { data: any; template: string; scale?: number }) {
  const r: typeof SAMPLE & { section_order?: string[] } = { ...SAMPLE, ...data, contact: { ...SAMPLE.contact, ...(data?.contact || {}) } };
  const d = TEMPLATES[template] || TEMPLATES.classic_ats;
  const contact = [r.contact.email, r.contact.phone, r.contact.location, ...(r.contact.links || [])].filter(Boolean);
  const items: string[] = (r.skills || []).flatMap((g: any) => g.items || []);
  const fs = d.dense ? 9.7 : 10.5;
  const bullets = (list: string[]) => <ul style={{ margin: "2px 0 0 0", paddingLeft: 14, listStyle: "disc" }}>{list.filter(Boolean).map((b, j) => <li key={j} style={{ marginBottom: 1 }}>{b}</li>)}</ul>;
  const sec = (k: string, narrow: boolean): React.ReactNode => {
    if (k === "summary" && r.summary) return <><Heading t="Summary" d={d} /><p style={{ margin: 0 }}>{r.summary}</p></>;
    if (k === "skills" && items.length) return <><Heading t="Skills" d={d} />{d.skills === "chips" ? <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>{items.map((s, i) => <span key={i} style={{ border: `0.8px solid ${d.accent}`, padding: "1px 6px", fontSize: 9, color: d.accent }}>{s}</span>)}</div> : d.skills === "list" || narrow ? bullets(items) : <p style={{ margin: 0 }}>{items.join("  •  ")}</p>}</>;
    if (k === "experience" && r.experience?.length) return <><Heading t="Experience" d={d} />{r.experience.map((e: any, i: number) => { const dates = [e.start, e.end].filter(Boolean).join(" – "); return <div key={i} style={{ marginBottom: 7 }}><div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}><b>{e.title}{e.company ? ` — ${e.company}` : ""}</b>{!narrow && <span style={{ color: SUB, fontSize: 9, whiteSpace: "nowrap" }}>{dates}</span>}</div>{(narrow && dates) || e.location ? <div style={{ color: SUB, fontSize: 9 }}>{[narrow ? dates : "", e.location].filter(Boolean).join("  |  ")}</div> : null}{bullets(e.bullets || [])}</div>; })}</>;
    if (k === "projects" && r.projects?.length) return <><Heading t="Projects" d={d} />{r.projects.map((p: any, i: number) => <div key={i} style={{ marginBottom: 6 }}><b>{p.name}</b>{p.tech?.length ? <div style={{ color: SUB, fontSize: 9 }}>{p.tech.join(", ")}</div> : null}{p.description && <div>{p.description}</div>}{bullets(p.bullets || [])}</div>)}</>;
    if (k === "education" && r.education?.length) return <><Heading t="Education" d={d} />{r.education.map((e: any, i: number) => <div key={i} style={{ marginBottom: 4 }}><b>{e.degree}</b><div style={{ color: SUB, fontSize: 9 }}>{[e.institution, [e.start, e.end].filter(Boolean).join(" – "), e.details].filter(Boolean).join(narrow ? " · " : "  |  ")}</div></div>)}</>;
    if (k === "certifications" && r.certifications?.length) return <><Heading t="Certifications" d={d} />{bullets(r.certifications)}</>;
    if (k === "achievements" && r.achievements?.length) return <><Heading t="Achievements" d={d} />{bullets(r.achievements)}</>;
    if (k === "languages" && r.languages?.length) return <><Heading t="Languages" d={d} />{narrow ? bullets(r.languages) : <p style={{ margin: 0 }}>{r.languages.join("  •  ")}</p>}</>;
    if (k === "custom" && r.custom?.length) return <>{r.custom.filter((c: any) => c.items?.filter(Boolean).length).map((c: any, i: number) => <div key={i}><Heading t={c.title || "Additional information"} d={d} />{bullets(c.items)}</div>)}</>;
    return null;
  };
  const order = sectionOrder(r.section_order, d);
  const header = d.header === "band"
    ? <div style={{ background: d.accent, color: "#fff", margin: "-38px -42px 14px", padding: "26px 42px 16px" }}><div style={{ fontSize: 22, fontWeight: 800 }}>{r.name || "Your Name"}</div>{r.headline && <div style={{ fontSize: 11.5, opacity: 0.95 }}>{r.headline}</div>}<div style={{ fontSize: 8.8, opacity: 0.88, marginTop: 4 }}>{contact.join("   |   ")}</div></div>
    : d.header === "split"
      ? <div style={{ display: "flex", justifyContent: "space-between", gap: 12, borderBottom: `1.2px solid ${d.accent}`, paddingBottom: 8, marginBottom: 4 }}><div><div style={{ fontSize: 23, fontWeight: 800, color: d.accent, lineHeight: 1.1 }}>{r.name || "Your Name"}</div>{r.headline && <div style={{ fontSize: 11, color: "#334155", marginTop: 3 }}>{r.headline}</div>}</div><div style={{ textAlign: "right", fontSize: 8.8, color: "#475569" }}>{contact.map((c) => <div key={c}>{c}</div>)}</div></div>
      : <div style={{ textAlign: d.header === "center" ? "center" : "left", marginBottom: 2 }}><div style={{ fontSize: d.font === "serif" ? 21 : 23, fontWeight: 800, color: d.accent, lineHeight: 1.15 }}>{r.name || "Your Name"}</div>{r.headline && <div style={{ fontSize: 11, color: "#334155", marginTop: 2 }}>{r.headline}</div>}<div style={{ fontSize: 8.8, color: "#475569", marginTop: 3 }}>{contact.join("   |   ")}</div></div>;
  const page: React.CSSProperties = { width: 595, minHeight: 842, background: "#fff", color: "#1a1a1a", padding: d.dense ? "30px 34px" : "38px 42px", fontFamily: d.font === "serif" ? "Georgia, 'Times New Roman', serif" : "'Segoe UI', Helvetica, Arial, sans-serif", fontSize: fs, lineHeight: 1.38, transform: scale !== 1 ? `scale(${scale})` : undefined, transformOrigin: "top left", textAlign: "left", boxSizing: "border-box" };
  if (!d.sidebar) return <div style={page}>{header}{order.map((k) => <div key={k}>{sec(k, false)}</div>)}</div>;
  const side = <div style={{ width: 168, flexShrink: 0, background: d.sidebarTint || "#f8fafc", margin: "0 -2px", padding: "4px 10px 16px", alignSelf: "stretch" }}>{order.filter((k) => SIDEBAR_SECTIONS.includes(k)).map((k) => <div key={k}>{sec(k, true)}</div>)}</div>;
  const main = <div style={{ flex: 1, minWidth: 0 }}>{order.filter((k) => !SIDEBAR_SECTIONS.includes(k)).map((k) => <div key={k}>{sec(k, false)}</div>)}</div>;
  return <div style={{ ...page, display: "flex", flexDirection: "column" }}>{header}<div style={{ display: "flex", gap: 18, flex: 1 }}>{d.sidebar === "left" ? <>{side}{main}</> : <>{main}{side}</>}</div></div>;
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
