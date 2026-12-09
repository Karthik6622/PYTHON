"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, FilePlus2, Loader2, Plus, Save, Sparkles, Target, Trash2, Wand2 } from "lucide-react";
import { api, saveFile } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { TemplateSelect } from "./templates";
import { Card, Modal, ScoreRing, Title, useLoad } from "./ui";
import { AiImprove } from "./aitext";

const BLANK = { name: "", headline: "", contact: { email: "", phone: "", location: "", links: [] as string[] }, summary: "", experience: [] as any[], education: [] as any[], skills: [{ group: "Core Skills", items: [] as string[] }], projects: [] as any[], certifications: [] as string[], achievements: [] as string[], languages: [] as string[], custom: [] as { id: string; title: string; items: string[] }[] };

/** Extra sections ATS systems recognise by name. Adding real content under them adds context and points. */
const RECOMMENDED = [
  ["Volunteering", "Community work, mentoring, open source"],
  ["Training & Courses", "Courses, bootcamps, workshops you completed"],
  ["Publications", "Papers, articles, talks, patents"],
  ["Interests", "A few interests that show who you are"],
] as const;
const SNAP = "rk_builder";
const ATS_TITLES = /^(volunteer(ing)?( experience| work)?|community (service|involvement)|publications?|research( papers)?|patents?|training(s)?( (&|and) courses)?|courses?|professional development|workshops?|interests?|hobbies( (&|and) interests)?)$/i;

const Fld = ({ label, value, onChange, ph, area, rows = 3, ai }: { label?: string; value: any; onChange: (v: string) => void; ph?: string; area?: boolean; rows?: number; ai?: string }) => (
  <label className="block">{(label || ai) && <span className="flex items-center justify-between gap-2"><span className="muted text-xs">{label}</span>{ai && <AiImprove text={value || ""} label={ai} onApply={onChange} compact={!area} />}</span>}{area ? <textarea className="input mt-1 text-sm" rows={rows} value={value || ""} onChange={(e) => onChange(e.target.value)} placeholder={ph} /> : <input className="input mt-1 text-sm" value={value || ""} onChange={(e) => onChange(e.target.value)} placeholder={ph} />}</label>
);
const AiBtn = ({ onClick, label = "AI" }: { onClick: () => void; label?: string }) => <button type="button" className="btn !px-2.5 !py-1 text-xs !text-[#c6ff3d]" onClick={onClick}><Sparkles size={12} />{label}</button>;

export function Builder() {
  const { me, guard, notify, refresh, nav, go } = useApp();
  const drafts = useLoad<any[]>("/versions");
  const tpls = useLoad<any[]>("/templates");
  const resumes = useLoad<any[]>("/resumes");
  const [id, setId] = useState(""); const [title, setTitle] = useState("My resume"); const [template, setTemplate] = useState<string>(nav.arg?.template || "classic_ats");
  const [c, setC] = useState<any>(BLANK);
  const [saved, setSaved] = useState(""); const [dirty, setDirty] = useState(false); const [busy, setBusy] = useState("");
  const [meter, setMeter] = useState<any>(null);
  const [ai, setAi] = useState<{ open: boolean; title: string; loading: boolean; items: string[]; notes: string[]; pick?: (s: string) => void; multi?: boolean }>({ open: false, title: "", loading: false, items: [], notes: [] });
  const [jd, setJd] = useState(""); const [tailorOpen, setTailorOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false); const [importRid, setImportRid] = useState("");
  const restored = useRef(false);

  const upd = (fn: (d: any) => void) => { setC((p: any) => { const n = structuredClone(p); fn(n); return n; }); setDirty(true); };
  const skills: string[] = useMemo(() => (c.skills || []).flatMap((g: any) => g.items || []), [c.skills]);

  // live ATS meter (rule-based, free, instant)
  useEffect(() => {
    const t = setTimeout(async () => { try { setMeter(await api("/versions/live/ats", { method: "POST", json: { content: c } })); } catch {} }, 900);
    return () => clearTimeout(t);
  }, [c]);

  const save = useCallback(async (quiet = false) => {
    try {
      const body = { title, template, content: c };
      const v = id ? await api(`/versions/${id}`, { method: "PUT", json: body }) : await api("/versions", { method: "POST", json: body });
      setId(v.id); setDirty(false); setSaved(new Date().toLocaleTimeString()); drafts.reload();
      if (!quiet) notify("Resume saved");
      return v.id as string;
    } catch (e) { guard(e); return ""; }
  }, [id, title, template, c]); // eslint-disable-line

  useEffect(() => { if (!dirty || !(c.name || c.summary)) return; const t = setTimeout(() => save(true), 3000); return () => clearTimeout(t); }, [c, dirty, save]);

  async function load(vid: string) { if (!vid) { setId(""); setC(BLANK); setTitle("My resume"); return; } try { const f = await api(`/versions/${vid}`); setId(f.id); setTitle(f.title); setTemplate(f.template); setC({ ...BLANK, ...f.content }); setDirty(false); } catch (e) { guard(e); } }
  async function importResume(rid = importRid, tplId = template) { if (!rid) return; setBusy("import"); try { const v = await api("/versions/from-resume", { method: "POST", json: { resume_id: rid, template: tplId } }); await load(v.id); setTemplate(tplId); setImportOpen(false); drafts.reload(); notify("Your resume is filled into this template — now polish it with AI"); } catch (e) { guard(e); } finally { setBusy(""); } }
  async function exportDoc(format: "pdf" | "docx") {
    setBusy(format);
    try { const vid = id && !dirty ? id : await save(true); if (!vid) return; const d = await api("/documents", { method: "POST", json: { version_id: vid, format, template } }); saveFile(d.url, d.filename); if (d.charged) notify(`${d.charged} credits used for the ${tpl?.name || "Signature"} template`); await refresh(); } catch (e) { guard(e); } finally { setBusy(""); }
  }

  /** Ask the AI; results open in a picker. Nothing is applied without the user's click. */
  async function ask(kind: string, titleText: string, extra: Record<string, any>, pick: (s: string) => void, multi = false) {
    setAi({ open: true, title: titleText, loading: true, items: [], notes: [], pick, multi });
    try {
      const r = await api("/ai/suggest", { method: "POST", json: { kind, resume: c, skills, ...extra } });
      setAi((a) => ({ ...a, loading: false, items: r.suggestions || [], notes: r.notes || [] }));
      refresh();
    } catch (e) { setAi((a) => ({ ...a, open: false })); guard(e); }
  }

  // What opened the builder decides where it starts: a saved draft (from the Improver), a template filled with an uploaded resume,
  // a blank template, or — when you simply come back — exactly where you left off (kept even after leaving the dashboard).
  useEffect(() => {
    const a = nav.arg || {};
    let snap: any = null;
    try { snap = JSON.parse(localStorage.getItem(SNAP) || "null"); } catch {}
    if (a.draft) load(a.draft);
    else if (a.resume) { if (a.template) setTemplate(a.template); importResume(a.resume, a.template || template); }
    else if (a.blank) { setId(""); setTitle("My resume"); setC(BLANK); }
    else if (snap?.c) { setId(snap.id || ""); setTitle(snap.title || "My resume"); setC({ ...BLANK, ...snap.c }); setDirty(!!snap.dirty); if (!a.template && snap.template) setTemplate(snap.template); if (a.template) setDirty(true); }
    restored.current = true;
  }, []); // eslint-disable-line
  useEffect(() => { // remember the work in progress on this device
    if (!restored.current) return;
    const t = setTimeout(() => { try { localStorage.setItem(SNAP, JSON.stringify({ id, title, template, c, dirty })); } catch {} }, 400);
    return () => clearTimeout(t);
  }, [id, title, template, c, dirty]);
  const tpl = tpls.data?.find((t) => t.id === template);
  return (<>
    <Title sub="Write or edit your resume section by section, with AI help on every part, a live ATS score and an instant preview. The AI only uses your facts — anything it does not know appears as a [placeholder] for you to fill in." right={me && <span className="chip font-mono text-[#c6ff3d]"><Sparkles size={12} />{me.tier >= 1 ? "Unlimited AI help" : `${me.free_ai ?? 0} free AI suggestions left`}</span>}>Resume Builder</Title>

    <div className="mb-4 flex flex-wrap items-center gap-2">
      <select className="input !w-auto" value={id} onChange={(e) => load(e.target.value)} aria-label="Saved drafts"><option value="">＋ New resume</option>{drafts.data?.map((v) => <option key={v.id} value={v.id}>{v.title}</option>)}</select>
      <input className="input !w-48" value={title} onChange={(e) => { setTitle(e.target.value); setDirty(true); }} aria-label="Resume title" />
      <button className="btn" onClick={() => { if (!importRid && resumes.data?.[0]) setImportRid(resumes.data[0].id); setImportOpen(true); }}><FilePlus2 size={15} />Fill from my resume</button>
      <button className="btn" onClick={() => setTailorOpen(true)}><Target size={15} />Tailor to a job</button>
      <button className="btn" disabled={busy === "pdf"} onClick={() => exportDoc("pdf")}>{busy === "pdf" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}PDF</button>
      <button className="btn" disabled={busy === "docx"} onClick={() => exportDoc("docx")}>{busy === "docx" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}DOCX</button>
      <button className="btn btn-primary" onClick={() => save()}><Save size={15} />Save</button>
      <span className="muted text-xs">{dirty ? "Unsaved changes…" : saved ? `Saved ${saved}` : ""}</span>
    </div>
    <div className="mb-4 flex flex-wrap items-center gap-2"><TemplateSelect value={template} onChange={(t) => { setTemplate(t); setDirty(true); }} /><button className="btn !py-1.5 text-xs" onClick={() => go("templates")}>Browse all templates</button></div>

    <div className="grid gap-5 xl:grid-cols-[1.05fr_1fr]">
      {/* ---------------- editor ---------------- */}
      <div className="space-y-4">
        <Card className="space-y-3"><h3 className="font-bold">Basics</h3>
          <div className="grid gap-3 sm:grid-cols-2"><Fld label="Full name" value={c.name} onChange={(v) => upd((d) => { d.name = v; })} /><Fld label="Headline" ai="Headline" value={c.headline} onChange={(v) => upd((d) => { d.headline = v; })} ph="e.g. Senior QA Automation Engineer" />
            <Fld label="Email" value={c.contact.email} onChange={(v) => upd((d) => { d.contact.email = v; })} /><Fld label="Phone" value={c.contact.phone} onChange={(v) => upd((d) => { d.contact.phone = v; })} /><Fld label="Location" value={c.contact.location} onChange={(v) => upd((d) => { d.contact.location = v; })} /><Fld label="Links (comma separated)" value={(c.contact.links || []).join(", ")} onChange={(v) => upd((d) => { d.contact.links = v.split(",").map((x) => x.trim()).filter(Boolean); })} /></div>
          <AiBtn label="AI headline" onClick={() => ask("headline", "Headline ideas", { text: c.headline }, (s) => upd((d) => { d.headline = s; }))} /></Card>

        <Card className="space-y-3"><div className="flex items-center justify-between"><h3 className="font-bold">Professional summary</h3><div className="flex gap-2"><AiBtn label="Write with AI" onClick={() => ask("summary", "Summary options", { text: c.summary }, (s) => upd((d) => { d.summary = s; }))} />{c.summary && <AiBtn label="Improve" onClick={() => ask("improve", "Improved versions", { text: c.summary }, (s) => upd((d) => { d.summary = s; }))} />}</div></div>
          <Fld area rows={4} ai="Professional summary" value={c.summary} onChange={(v) => upd((d) => { d.summary = v; })} ph="3–4 lines: who you are, your strongest skills, one result." /><div className="muted text-right font-mono text-xs">{(c.summary || "").split(/\s+/).filter(Boolean).length} words</div></Card>

        <Card className="space-y-3"><div className="flex items-center justify-between"><h3 className="font-bold">Experience</h3><button className="btn !py-1 text-xs" onClick={() => upd((d) => { d.experience.push({ title: "", company: "", location: "", start: "", end: "", bullets: [""] }); })}><Plus size={13} />Add role</button></div>
          {c.experience.map((e: any, i: number) => (
            <div key={i} className="space-y-2 rounded-xl border border-white/10 p-3">
              <div className="grid gap-2 sm:grid-cols-2"><Fld label="Job title" ai="Job title" value={e.title} onChange={(v) => upd((d) => { d.experience[i].title = v; })} /><Fld label="Company" value={e.company} onChange={(v) => upd((d) => { d.experience[i].company = v; })} /><Fld label="Start" value={e.start} onChange={(v) => upd((d) => { d.experience[i].start = v; })} ph="Jan 2022" /><Fld label="End" value={e.end} onChange={(v) => upd((d) => { d.experience[i].end = v; })} ph="Present" /><Fld label="Location (optional)" value={e.location} onChange={(v) => upd((d) => { d.experience[i].location = v; })} ph="Bengaluru, India" /></div>
              <div className="space-y-2">{(e.bullets || []).map((b: string, j: number) => (
                <div key={j} className="flex gap-2"><textarea className="input !py-1.5 text-sm" rows={2} value={b} onChange={(ev) => upd((d) => { d.experience[i].bullets[j] = ev.target.value; })} placeholder="Achievement bullet — start with an action verb" />
                  <div className="flex flex-col gap-1"><button className="btn !p-1.5 !text-[#c6ff3d]" title="Improve with AI" aria-label="Improve bullet with AI" onClick={() => b.trim() ? ask("improve", "Stronger versions of this bullet", { text: b, role: e.title }, (s) => upd((d) => { d.experience[i].bullets[j] = s; })) : notify("Type something first, then AI can improve it.")}><Wand2 size={13} /></button><button className="btn !p-1.5" aria-label="Remove bullet" onClick={() => upd((d) => { d.experience[i].bullets.splice(j, 1); })}><Trash2 size={13} /></button></div></div>))}</div>
              <div className="flex flex-wrap gap-2"><button className="btn !py-1 text-xs" onClick={() => upd((d) => { d.experience[i].bullets.push(""); })}><Plus size={12} />Bullet</button>
                <AiBtn label="AI: suggest bullets" onClick={() => ask("bullets", `Bullet ideas for ${e.title || "this role"}`, { role: e.title, company: e.company, text: (e.bullets || []).join("\n") }, (s) => upd((d) => { const bl = d.experience[i].bullets; if (bl.length === 1 && !bl[0]) bl[0] = s; else bl.push(s); }), true)} />
                <button className="btn !py-1 text-xs text-[#ff8c8c]" onClick={() => upd((d) => { d.experience.splice(i, 1); })}><Trash2 size={12} />Remove role</button></div>
            </div>))}
          {!c.experience.length && <p className="muted text-sm">No roles yet. Add your most recent job first.</p>}</Card>

        <Card className="space-y-3"><div className="flex items-center justify-between"><h3 className="font-bold">Skills</h3><AiBtn label="Suggest skills" onClick={() => ask("skills", "Skills you may genuinely have — add only what is true", { text: skills.join(", "), role: c.headline || c.experience[0]?.title }, (s) => upd((d) => { const g = d.skills[0] || (d.skills[0] = { group: "Core Skills", items: [] }); if (!g.items.some((x: string) => x.toLowerCase() === s.toLowerCase())) g.items.push(s); }), true)} /></div>
          <div className="flex flex-wrap gap-2">{skills.map((s, i) => <span key={s + i} className="chip">{s}<button aria-label={`Remove ${s}`} onClick={() => upd((d) => { d.skills = [{ group: "Core Skills", items: skills.filter((_, k) => k !== i) }]; })}>×</button></span>)}
            <input className="input !w-44 !py-1 text-sm" placeholder="+ Add skill (Enter)" onKeyDown={(e) => { if (e.key === "Enter" && e.currentTarget.value.trim()) { const v = e.currentTarget.value.trim(); e.currentTarget.value = ""; upd((d) => { (d.skills[0] ||= { group: "Core Skills", items: [] }).items.push(v); }); } }} /></div></Card>

        <Card className="space-y-3"><div className="flex items-center justify-between"><h3 className="font-bold">Education</h3><button className="btn !py-1 text-xs" onClick={() => upd((d) => { d.education.push({ degree: "", institution: "", start: "", end: "", details: "" }); })}><Plus size={13} />Add</button></div>
          {c.education.map((e: any, i: number) => <div key={i} className="space-y-2 rounded-xl border border-white/10 p-3"><div className="grid gap-2 sm:grid-cols-4"><Fld label="Degree" ai="Degree" value={e.degree} onChange={(v) => upd((d) => { d.education[i].degree = v; })} /><Fld label="Institution" value={e.institution} onChange={(v) => upd((d) => { d.education[i].institution = v; })} /><Fld label="Start" value={e.start} onChange={(v) => upd((d) => { d.education[i].start = v; })} /><div className="flex items-end gap-2"><Fld label="End" value={e.end} onChange={(v) => upd((d) => { d.education[i].end = v; })} /><button className="btn !p-2" aria-label="Remove education" onClick={() => upd((d) => { d.education.splice(i, 1); })}><Trash2 size={14} /></button></div></div><Fld label="Details (optional) — grade, honours, key coursework" ai="Education details" value={e.details} onChange={(v) => upd((d) => { d.education[i].details = v; })} ph="CGPA 8.4 · First class with distinction" /></div>)}</Card>

        <Card className="space-y-3"><div className="flex items-center justify-between"><h3 className="font-bold">Projects</h3><button className="btn !py-1 text-xs" onClick={() => upd((d) => { d.projects.push({ name: "", description: "", tech: [], bullets: [], link: "" }); })}><Plus size={13} />Add</button></div>
          {c.projects.map((p: any, i: number) => <div key={i} className="space-y-2 rounded-xl border border-white/10 p-3"><div className="grid gap-2 sm:grid-cols-3"><Fld label="Project name" value={p.name} onChange={(v) => upd((d) => { d.projects[i].name = v; })} /><Fld label="Tech (comma separated)" value={(p.tech || []).join(", ")} onChange={(v) => upd((d) => { d.projects[i].tech = v.split(",").map((x) => x.trim()).filter(Boolean); })} /><Fld label="Link (optional)" value={p.link} onChange={(v) => upd((d) => { d.projects[i].link = v; })} ph="github.com/you/project" /></div>
            <Fld area rows={2} label="Description / outcome" ai="Project description" value={p.description} onChange={(v) => upd((d) => { d.projects[i].description = v; })} />
            <div className="flex gap-2"><AiBtn label="Improve" onClick={() => ask("improve", "Stronger project descriptions", { text: p.description }, (s) => upd((d) => { d.projects[i].description = s; }))} /><button className="btn !py-1 text-xs text-[#ff8c8c]" onClick={() => upd((d) => { d.projects.splice(i, 1); })}><Trash2 size={12} />Remove</button></div></div>)}</Card>

        <Card className="grid gap-3 sm:grid-cols-2"><Fld area rows={3} label="Certifications (one per line)" ai="Certifications" value={(c.certifications || []).join("\n")} onChange={(v) => upd((d) => { d.certifications = v.split("\n").filter(Boolean); })} /><Fld area rows={3} label="Achievements & awards (one per line)" ai="Achievements" value={(c.achievements || []).join("\n")} onChange={(v) => upd((d) => { d.achievements = v.split("\n").filter(Boolean); })} />
          <div className="sm:col-span-2"><Fld label="Languages (comma separated)" value={(c.languages || []).join(", ")} onChange={(v) => upd((d) => { d.languages = v.split(",").map((x) => x.trim()).filter(Boolean); })} ph="English (fluent), Hindi, Tamil" /></div></Card>

        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-bold">Extra & custom sections</h3><p className="muted text-xs">Add sections that show more of you. The badge on each one shows how it changes your ATS score right now.</p></div>
            <button className="btn !py-1 text-xs" onClick={() => upd((d) => { (d.custom ||= []).push({ id: `c${Date.now()}`, title: "", items: [""] }); })}><Plus size={13} />Custom section</button></div>
          <div className="flex flex-wrap gap-2">{RECOMMENDED.filter(([t]) => !(c.custom || []).some((x: any) => x.title.toLowerCase() === t.toLowerCase())).map(([t, hint]) => <button key={t} title={hint} className="chip cursor-pointer hover:!border-[#c6ff3d]" onClick={() => upd((d) => { (d.custom ||= []).push({ id: `c${Date.now()}`, title: t, items: [""] }); })}><Plus size={11} />{t}</button>)}</div>
          {(c.custom || []).map((s: any, i: number) => {
            const impact = meter?.custom?.find((x: any) => x.id === s.id)?.impact;
            const known = ATS_TITLES.test((s.title || "").trim());
            return (
              <div key={s.id} className="space-y-2 rounded-xl border border-white/10 p-3">
                <div className="flex flex-wrap items-end gap-2"><div className="min-w-[200px] flex-1"><Fld label="Section title" value={s.title} onChange={(v) => upd((d) => { d.custom[i].title = v; })} ph="e.g. Volunteering" /></div>
                  {impact !== undefined && <span className={cn("chip font-mono text-[11px]", impact > 0 ? "text-[#c6ff3d]" : impact < 0 ? "text-[#ff8c8c]" : "")} title={impact > 0 ? "This section raises your ATS score." : impact < 0 ? "This section lowers your ATS score — usually because the resume becomes too long or wordy." : "No change to the ATS score. It can still help a human reader."}>{impact > 0 ? `+${impact} ATS` : impact < 0 ? `${impact} ATS` : "±0 ATS"}</span>}
                  <button className="btn !p-2" aria-label="Remove section" onClick={() => upd((d) => { d.custom.splice(i, 1); })}><Trash2 size={14} /></button></div>
                <p className={cn("text-[11px]", known ? "text-[#c6ff3d]" : "muted")}>{known ? "✓ ATS systems recognise this heading." : "Tip: standard headings (Volunteering, Training & Courses, Publications, Interests) are recognised by ATS systems and earn points; unusual headings may be ignored."}</p>
                <Fld area rows={3} label="Entries (one per line)" ai={s.title || "Custom section"} value={(s.items || []).join("\n")} onChange={(v) => upd((d) => { d.custom[i].items = v.split("\n"); })} ph="One entry per line" />
              </div>);
          })}
        </Card>
      </div>

      {/* ---------------- live preview + ATS meter ---------------- */}
      <div className="space-y-4 xl:sticky xl:top-4 xl:h-fit">
        <Card className="hud flex flex-wrap items-center gap-5">
          <ScoreRing score={meter?.score ?? 0} size={92} label="ATS" />
          <div className="min-w-[200px] flex-1"><div className="flex items-center gap-2 font-bold">Live ATS score<span className="chip text-[10px]">updates as you type · free</span></div>
            {meter?.tips?.length ? <><p className="muted mt-2 text-xs">To raise it:</p><ul className="mt-1 space-y-1 text-xs">{meter.tips.slice(0, 5).map((t: any) => <li key={t.check} className="flex justify-between gap-2"><span className="muted">• {t.check}</span><span className="font-mono text-[#ffd37d]">{t.points} pts</span></li>)}</ul></> : <p className="muted mt-2 text-xs">{meter ? "Looking good — no major gaps." : "Start typing to see your score."}</p>}</div>
        </Card>
        <div className="overflow-auto rounded-2xl border border-white/10 shadow-2xl" style={{ maxHeight: "78vh" }}><FitPreview data={c} template={template} /></div>
        {tpl?.locked && <p className="text-xs text-[#ffd37d]">This template is part of the paid plans — you can preview with it; downloading needs a plan.</p>}
      </div>
    </div>

    {/* ---------------- AI suggestions picker ---------------- */}
    <Modal open={ai.open} onClose={() => setAi((a) => ({ ...a, open: false }))}>
      <h2 className="pr-8 text-xl font-bold">{ai.title}</h2>
      {ai.loading ? <div className="mt-5 flex items-center gap-3 text-sm"><Loader2 className="animate-spin text-[#35e8ff]" />Writing suggestions for you…</div> : (
        <div className="mt-4 space-y-3">{ai.items.map((s, i) => <div key={i} className="rounded-xl border border-white/10 bg-white/[.03] p-3 text-sm"><p className="whitespace-pre-wrap">{s}</p><button className="btn btn-primary mt-2 !py-1 text-xs" onClick={() => { ai.pick?.(s); if (!ai.multi) setAi((a) => ({ ...a, open: false })); else notify("Added"); }}>{ai.multi ? "Add" : "Use this"}</button></div>)}
          {!ai.items.length && <p className="muted text-sm">No suggestions this time — try adding a little more detail first.</p>}
          {ai.notes.map((n, i) => <p key={i} className="muted text-xs">💡 {n}</p>)}
          <p className="muted text-xs">Anything in [brackets] is a placeholder — replace it with your real figure. Only add skills you genuinely have.</p></div>)}
    </Modal>

    <Modal open={tailorOpen} onClose={() => setTailorOpen(false)}>
      <h2 className="text-xl font-bold">Tailor to a job</h2><p className="muted text-sm">Paste a job description and get specific, truthful suggestions for your resume.</p>
      <textarea className="input mt-3 min-h-40 text-sm" value={jd} onChange={(e) => setJd(e.target.value)} placeholder="Paste the job description" />
      <button className="btn btn-primary mt-3" disabled={jd.trim().length < 40} onClick={() => { setTailorOpen(false); ask("tailor", "How to tailor your resume", { jd }, () => notify("Noted — apply it in the sections on the left"), true); }}>Get suggestions</button>
    </Modal>

    <Modal open={importOpen} onClose={() => setImportOpen(false)}>
      <h2 className="text-xl font-bold">Fill from an uploaded resume</h2><p className="muted text-sm">We put your resume's content into the <b>{tpl?.name || "selected"}</b> template as editable sections (AI reads it once — takes a few seconds). You can switch templates any time without losing your content.</p>
      <select className="input mt-3" value={importRid} onChange={(e) => setImportRid(e.target.value)} aria-label="Resume to import"><option value="">Choose a resume…</option>{resumes.data?.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}</select>
      <button className="btn btn-primary mt-3" disabled={!importRid || busy === "import"} onClick={() => importResume()}>{busy === "import" ? <><Loader2 size={15} className="animate-spin" />Reading…</> : "Import"}</button>
    </Modal>
  </>);
}
