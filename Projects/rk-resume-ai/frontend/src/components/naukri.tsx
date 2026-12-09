"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { Camera, Check, Copy, Loader2, Lock, Move, Plus, Save, Sparkles, Trash2, ZoomIn, ZoomOut } from "lucide-react";
import { api, saveFile } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { AgentProgress, Card, CreditTag, Empty, Modal, Skeleton, Title, useLoad, useStreamJob } from "./ui";
import { ResumePicker } from "./panes";

const LIM = { headline: 120, summary: 1000 };
const asList = (v: any): any[] => (Array.isArray(v) ? v : []);
const edu = (e: any) => (typeof e === "string" ? { degree: e, institute: "", year: "", course_type: "" } : e || {});

/** Reads a chosen photo. Large photos are scaled down first so adjusting stays smooth. */
async function readPhoto(file: File): Promise<string> {
  if (!file.type.startsWith("image/")) throw new Error("not an image");
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, 1400 / Math.max(bmp.width, bmp.height));
  const cv = document.createElement("canvas");
  cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
  cv.getContext("2d")!.drawImage(bmp, 0, 0, cv.width, cv.height);
  return cv.toDataURL("image/jpeg", 0.92);
}

const VIEW = 260, OUT = 320;
/** Lets the user choose which part of the photo shows in the round profile picture: drag to move, slider to zoom. */
function PhotoAdjust({ src, onDone, onCancel }: { src: string; onDone: (dataUrl: string) => void; onCancel: () => void }) {
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  useEffect(() => { const i = new Image(); i.onload = () => setImg(i); i.src = src; }, [src]);
  const base = img ? VIEW / Math.min(img.width, img.height) : 1; // "cover" scale at zoom 1
  const w = img ? img.width * base * zoom : VIEW, h = img ? img.height * base * zoom : VIEW;
  const clamp = (p: { x: number; y: number }, ww = w, hh = h) => ({ x: Math.min(0, Math.max(VIEW - ww, p.x)), y: Math.min(0, Math.max(VIEW - hh, p.y)) });
  useEffect(() => { if (img) setPos(clamp({ x: (VIEW - w) / 2, y: (VIEW - h) / 2 })); }, [img]); // eslint-disable-line
  function setZ(z: number) {
    const nw = img ? img.width * base * z : VIEW, nh = img ? img.height * base * z : VIEW;
    const cx = (VIEW / 2 - pos.x) / w, cy = (VIEW / 2 - pos.y) / h; // keep the centre point in place while zooming
    setZoom(z); setPos(clamp({ x: VIEW / 2 - cx * nw, y: VIEW / 2 - cy * nh }, nw, nh));
  }
  const nudge = (dx: number, dy: number) => setPos((p) => clamp({ x: p.x + dx, y: p.y + dy }));
  function save() {
    if (!img) return;
    const cv = document.createElement("canvas"); cv.width = cv.height = OUT;
    const s = OUT / VIEW;
    cv.getContext("2d")!.drawImage(img, pos.x * s, pos.y * s, w * s, h * s);
    onDone(cv.toDataURL("image/jpeg", 0.88));
  }
  return (
    <div>
      <h2 className="pr-8 text-xl font-bold">Adjust your photo</h2>
      <p className="muted text-sm">Drag the photo to choose what shows inside the circle, and use the slider to zoom.</p>
      <div className="mt-4 flex justify-center">
        <div className="relative touch-none select-none overflow-hidden rounded-2xl bg-black" style={{ width: VIEW, height: VIEW, cursor: drag.current ? "grabbing" : "grab" }}
          onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture?.(e.pointerId); drag.current = { x: e.clientX, y: e.clientY, px: pos.x, py: pos.y }; }}
          onPointerMove={(e) => { const d = drag.current; if (d) setPos(clamp({ x: d.px + e.clientX - d.x, y: d.py + e.clientY - d.y })); }}
          onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}
          onWheel={(e) => setZ(Math.min(4, Math.max(1, zoom - e.deltaY / 600)))}
          tabIndex={0} aria-label="Photo position. Use arrow keys to move." onKeyDown={(e) => { const m: Record<string, [number, number]> = { ArrowLeft: [8, 0], ArrowRight: [-8, 0], ArrowUp: [0, 8], ArrowDown: [0, -8] }; if (m[e.key]) { e.preventDefault(); nudge(...m[e.key]); } }}>
          {img ? <img src={src} alt="" draggable={false} style={{ position: "absolute", left: pos.x, top: pos.y, width: w, height: h, maxWidth: "none" }} /> : <div className="grid h-full place-items-center"><Loader2 className="animate-spin" /></div>}
          <div className="pointer-events-none absolute inset-0" style={{ boxShadow: `0 0 0 ${VIEW}px rgba(0,0,0,.55)`, borderRadius: "50%" }} />
          <div className="pointer-events-none absolute inset-0 rounded-full border-2 border-white/80" />
        </div>
      </div>
      <label className="mx-auto mt-4 flex max-w-xs items-center gap-3 text-sm"><ZoomOut size={16} /><input type="range" min={1} max={4} step={0.01} value={zoom} onChange={(e) => setZ(Number(e.target.value))} className="flex-1" aria-label="Zoom" /><ZoomIn size={16} /></label>
      <div className="mt-5 flex justify-end gap-2"><button className="btn" onClick={onCancel}>Cancel</button><button className="btn" onClick={() => { setZ(1); }}>Reset</button><button className="btn btn-primary" disabled={!img} onClick={save}><Check size={15} />Use this photo</button></div>
    </div>
  );
}

function completeness(b: any, s: any, photo: any) {
  const checks = [!!photo, !!b.name, !!s.resume_headline, asList(s.key_skills).length >= 5, asList(s.employment_description).length > 0, asList(s.education).length > 0, asList(s.it_skills).length > 0, !!s.profile_summary, asList(s.project_descriptions).length > 0, !!b.location, !!b.email, !!b.phone];
  return Math.round((checks.filter(Boolean).length / checks.length) * 100);
}

const Fld = ({ label, value, onChange, ph, area, rows = 3 }: { label: string; value: any; onChange: (v: string) => void; ph?: string; area?: boolean; rows?: number }) => (
  <label className="block"><span className="muted text-xs">{label}</span>{area ? <textarea className="input mt-1 text-sm" rows={rows} value={value || ""} onChange={(e) => onChange(e.target.value)} placeholder={ph} /> : <input className="input mt-1 text-sm" value={value || ""} onChange={(e) => onChange(e.target.value)} placeholder={ph} />}</label>
);

export function NaukriStudio() {
  const { me, notify, guard, go, nav } = useApp();
  const profiles = useLoad<any[]>("/naukri");
  const [rid, setRid] = useState(nav.arg?.resume || "");
  const [mode, setMode] = useState<"new" | "update">("new");
  const [existing, setExisting] = useState("");
  const [opt, setOpt] = useState({ role: "", experience: "", technologies: "", industry: "", location: "", focus: "balanced" });
  const [cur, setCur] = useState<any>(null);   // { id, sections, basics, photo }
  const [dirty, setDirty] = useState(false);
  const [rawPhoto, setRawPhoto] = useState<string | null>(null);
  const job = useStreamJob();
  const fileRef = useRef<HTMLInputElement>(null);
  const locked = me && !me.features?.naukri;

  useEffect(() => { if (mode === "update" && !existing && profiles.data?.length) setExisting(profiles.data[0].id); }, [mode, profiles.data]); // eslint-disable-line

  async function load(id: string) { try { const p = await api(`/naukri/${id}`); setCur({ id: p.id, sections: p.sections, basics: p.basics || {}, photo: p.photo, resume_id: p.resume_id }); setDirty(false); setTimeout(() => document.getElementById("profile-top")?.scrollIntoView({ behavior: "smooth" }), 50); } catch (e) { guard(e); } }
  async function generate() {
    const r = await job.run("/jobs/naukri", { resume_id: rid, options: opt, mode, existing_id: mode === "update" ? existing : undefined });
    if (r) { await load(r.naukri_id); profiles.reload(); notify(r.partial ? "Profile created. A few sections were filled straight from your resume — use the AI button on any section to refresh it." : r.updated ? "Existing profile updated" : "New Naukri profile created"); }
  }
  async function save() {
    try { await api(`/naukri/${cur.id}`, { method: "PUT", json: { sections: cur.sections, basics: cur.basics, photo: cur.photo ?? null } }); setDirty(false); notify("Profile saved"); profiles.reload(); } catch (e) { guard(e); }
  }
  const set = (fn: (c: any) => void) => { setCur((c: any) => { const n = structuredClone(c); fn(n); return n; }); setDirty(true); };
  async function regen(section: string) { try { const r = await api(`/naukri/${cur.id}/regenerate`, { method: "POST", json: { section } }); set((c) => { c.sections[section] = r.value; }); } catch (e) { guard(e); } }
  async function pickPhoto(f?: File | null) { if (!f) return; try { setRawPhoto(await readPhoto(f)); } catch { notify("Could not read that image. Try a JPG or PNG photo."); } }
  const copy = (t: string) => { navigator.clipboard.writeText(t); notify("Copied"); };

  const s = cur?.sections, b = cur?.basics || {};
  const pct = useMemo(() => (cur ? completeness(b, s, cur.photo) : 0), [cur]); // eslint-disable-line
  const links = ["Resume headline", "Key skills", "Employment", "Education", "IT skills", "Projects", "Profile summary", "Accomplishments", "Career profile", "Personal details", "Languages"];

  return (<>
    <Title sub="We turn your resume into a complete profile laid out like a real Naukri profile — photo, headline, skills, employment, education and more. Edit anything, then copy each section into Naukri." right={<span className="chip text-[#ffb84d]">Professional plan</span>}>Naukri Profile Builder</Title>

    {locked && <Card className="mb-6 flex flex-wrap items-center gap-4 border-[#ffb84d]/40"><Lock className="text-[#ffb84d]" /><div className="flex-1"><b>Unlock the Naukri Profile Builder</b><p className="muted text-sm">Profile generation, photo, full editor and copy-ready export are part of the Professional plan.</p></div><button className="btn btn-primary" onClick={() => go("billing")}>View plans</button></Card>}

    <Card className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {([["new", "Create a new Naukri profile"], ["update", "Update my existing profile"]] as const).map(([k, l]) => <button key={k} className={cn("btn", mode === k && "!border-[#35e8ff] !bg-[#35e8ff]/10")} onClick={() => setMode(k)}>{l}</button>)}
      </div>
      {mode === "update" && (profiles.data?.length ? <select className="input" value={existing} onChange={(e) => setExisting(e.target.value)} aria-label="Profile to update">{profiles.data.map((p) => <option key={p.id} value={p.id}>{p.name || "Profile"} — {p.headline?.slice(0, 50) || p.id.slice(0, 6)} (updated {new Date(p.updated_at).toLocaleDateString()})</option>)}</select> : <p className="muted text-sm">You have no saved profile yet — create a new one first.</p>)}
      <ResumePicker value={rid} onChange={setRid} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {(["role", "experience", "technologies", "industry", "location"] as const).map((k) => <input key={k} className="input" placeholder={{ role: "Target role", experience: "Total experience (e.g. 5 Years)", technologies: "Key technologies", industry: "Preferred industry", location: "Preferred location" }[k]} value={opt[k]} onChange={(e) => setOpt({ ...opt, [k]: e.target.value })} />)}
        <select className="input" value={opt.focus} onChange={(e) => setOpt({ ...opt, focus: e.target.value })} aria-label="Focus">{[["balanced", "Balanced focus"], ["ai", "AI / GenAI"], ["qa", "QA automation"], ["python", "Python"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </div>
      <button className="btn btn-primary" disabled={!rid || job.running || locked || (mode === "update" && !existing)} onClick={generate}><Sparkles size={16} />{mode === "new" ? "Generate new profile" : "Update profile with AI"} <CreditTag /></button>
    </Card>

    {job.running && <div className="mt-5"><AgentProgress pct={job.pct} label={job.label} steps={["Reading your resume", "Writing headline & summary", "Building employment & projects", "Mapping skills", "Formatting your profile"]} title="Building your profile" /></div>}

    {!cur && !job.running && (
      <div className="mt-6"><h2 className="mb-3 text-lg font-bold">Saved profiles</h2>
        {profiles.loading ? <Skeleton rows={1} /> : profiles.data?.length ? <div className="grid gap-3 sm:grid-cols-2">{profiles.data.map((p) => <button key={p.id} className="glass glow-card p-4 text-left" onClick={() => load(p.id)}><b>{p.name || "Naukri profile"}</b><p className="muted mt-1 line-clamp-2 text-sm">{p.headline || "No headline yet"}</p><p className="muted mt-2 text-xs">Updated {new Date(p.updated_at).toLocaleDateString()}</p></button>)}</div> : <Empty text="No profiles yet. Generate your first one above." />}</div>)}

    {cur && s && (
      <div id="profile-top" className="mt-8 space-y-5">
        {/* header card — mirrors the Naukri profile header */}
        <div className="glass hud overflow-hidden p-6">
          <div className="flex flex-wrap items-center gap-6">
            <div className="relative">
              <div className="grid h-32 w-32 place-items-center rounded-full p-1.5" style={{ background: `conic-gradient(#c6ff3d ${pct}%, rgba(255,255,255,.12) 0)` }}>
                <div className="relative h-full w-full overflow-hidden rounded-full bg-[#0b1022]">
                  {cur.photo ? <img src={cur.photo} alt="Profile" className="h-full w-full object-cover" /> : <div className="grid h-full place-items-center text-4xl font-bold text-white/40">{(b.name || "?")[0]}</div>}
                </div>
              </div>
              <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-[#0b1022] px-2 font-mono text-xs font-bold text-[#c6ff3d]">{pct}%</span>
              <button className="btn absolute -right-1 top-0 !rounded-full !p-2" aria-label="Change photo" title="Upload a photo" onClick={() => fileRef.current?.click()}><Camera size={14} /></button>
              {cur.photo && <button className="btn absolute -left-1 top-0 !rounded-full !p-2" aria-label="Adjust photo" title="Adjust position and zoom" onClick={() => setRawPhoto(cur.photo)}><Move size={14} /></button>}
              <input ref={fileRef} type="file" hidden accept="image/*" onChange={(e) => { pickPhoto(e.target.files?.[0]); e.target.value = ""; }} />
            </div>
            <div className="grid min-w-[260px] flex-1 gap-3 sm:grid-cols-2">
              <Fld label="Name" value={b.name} onChange={(v) => set((c) => { c.basics.name = v; })} />
              <Fld label="Current role" value={b.current_role} onChange={(v) => set((c) => { c.basics.current_role = v; })} />
              <Fld label="Company" value={b.current_company} onChange={(v) => set((c) => { c.basics.current_company = v; })} />
              <Fld label="Location" value={b.location} onChange={(v) => set((c) => { c.basics.location = v; })} />
              <Fld label="Total experience" value={b.total_experience} onChange={(v) => set((c) => { c.basics.total_experience = v; })} />
              <Fld label="Notice period" value={b.notice_period} onChange={(v) => set((c) => { c.basics.notice_period = v; })} />
              <Fld label="Phone" value={b.phone} onChange={(v) => set((c) => { c.basics.phone = v; })} />
              <Fld label="Email" value={b.email} onChange={(v) => set((c) => { c.basics.email = v; })} />
              <Fld label="Current CTC (optional)" value={b.current_ctc} onChange={(v) => set((c) => { c.basics.current_ctc = v; })} ph="Only if you want it shown" />
            </div>
          </div>
          {!cur.photo && <p className="muted mt-3 text-xs">No photo was found in your resume. Add one with the camera button — profiles with a photo get noticed more.</p>}
        </div>

        <div className="grid gap-5 lg:grid-cols-[220px_1fr]">
          <aside className="glass hidden h-fit p-4 lg:sticky lg:top-4 lg:block"><div className="font-bold">Quick links</div><ul className="mt-3 space-y-2 text-sm">{links.map((l) => <li key={l}><a className="muted hover:text-white" href={`#nk-${l.replace(/\s/g, "")}`}>{l}</a></li>)}</ul></aside>
          <div className="space-y-5">
            <Sec id="Resumeheadline" title="Resume headline" onAI={() => regen("resume_headline")} onCopy={() => copy(s.resume_headline)}>
              <textarea className="input text-sm" rows={2} value={s.resume_headline || ""} onChange={(e) => set((c) => { c.sections.resume_headline = e.target.value; })} />
              <Count n={(s.resume_headline || "").length} max={LIM.headline} /></Sec>

            <Sec id="Keyskills" title="Key skills" onAI={() => regen("key_skills")} onCopy={() => copy(asList(s.key_skills).join(", "))}>
              <div className="flex flex-wrap gap-2">{asList(s.key_skills).map((k: string, i: number) => <span key={i} className="chip">{k}<button aria-label={`Remove ${k}`} onClick={() => set((c) => { c.sections.key_skills.splice(i, 1); })}>×</button></span>)}
                <input className="input !w-44 !py-1 text-sm" placeholder="+ Add skill" onKeyDown={(e) => { if (e.key === "Enter" && e.currentTarget.value.trim()) { const v = e.currentTarget.value.trim(); e.currentTarget.value = ""; set((c) => { (c.sections.key_skills ||= []).push(v); }); } }} /></div></Sec>

            <Sec id="Employment" title="Employment" onAdd={() => set((c) => { (c.sections.employment_description ||= []).push({ role: "", company: "", type: "Full-time", period: "", description: "" }); })} onCopy={() => copy(asList(s.employment_description).map((e: any) => `${e.role} | ${e.company} | ${e.period}\n${e.description}`).join("\n\n"))}>
              {asList(s.employment_description).map((e: any, i: number) => (
                <div key={i} className="mb-3 space-y-2 rounded-xl border border-white/10 p-3">
                  <div className="grid gap-2 sm:grid-cols-2"><Fld label="Designation" value={e.role} onChange={(v) => set((c) => { c.sections.employment_description[i].role = v; })} /><Fld label="Company" value={e.company} onChange={(v) => set((c) => { c.sections.employment_description[i].company = v; })} /><Fld label="Type" value={e.type} onChange={(v) => set((c) => { c.sections.employment_description[i].type = v; })} /><Fld label="Period" value={e.period} onChange={(v) => set((c) => { c.sections.employment_description[i].period = v; })} ph="Nov 2025 to Present" /></div>
                  <Fld area rows={4} label="Description" value={e.description} onChange={(v) => set((c) => { c.sections.employment_description[i].description = v; })} />
                  <button className="btn !py-1 text-xs" onClick={() => set((c) => { c.sections.employment_description.splice(i, 1); })}><Trash2 size={12} />Remove</button></div>))}</Sec>

            <Sec id="Education" title="Education" onAdd={() => set((c) => { (c.sections.education ||= []).push({ degree: "", institute: "", year: "", course_type: "Full Time" }); })} onCopy={() => copy(asList(s.education).map((e: any) => { const x = edu(e); return `${x.degree} - ${x.institute} (${x.year})`; }).join("\n"))}>
              {asList(s.education).map((raw: any, i: number) => { const e = edu(raw); return (
                <div key={i} className="mb-3 grid gap-2 rounded-xl border border-white/10 p-3 sm:grid-cols-4">
                  <Fld label="Degree" value={e.degree} onChange={(v) => set((c) => { c.sections.education[i] = { ...edu(c.sections.education[i]), degree: v }; })} /><Fld label="Institute" value={e.institute} onChange={(v) => set((c) => { c.sections.education[i] = { ...edu(c.sections.education[i]), institute: v }; })} /><Fld label="Year" value={e.year} onChange={(v) => set((c) => { c.sections.education[i] = { ...edu(c.sections.education[i]), year: v }; })} /><Fld label="Course type" value={e.course_type} onChange={(v) => set((c) => { c.sections.education[i] = { ...edu(c.sections.education[i]), course_type: v }; })} /></div>); })}</Sec>

            <Sec id="ITskills" title="IT skills" onAdd={() => set((c) => { (c.sections.it_skills ||= []).push({ skill: "", version: "", last_used: "", experience: "" }); })} onCopy={() => copy(asList(s.it_skills).map((k: any) => `${k.skill} ${k.version} · ${k.experience}`).join("\n"))}>
              <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="muted text-left text-xs"><tr><th>Skill</th><th>Version</th><th>Last used</th><th>Experience</th><th /></tr></thead><tbody>{asList(s.it_skills).map((k: any, i: number) => <tr key={i}>{(["skill", "version", "last_used", "experience"] as const).map((f) => <td key={f} className="pr-2 py-1"><input className="input !py-1 text-sm" value={k[f] || ""} onChange={(e) => set((c) => { c.sections.it_skills[i][f] = e.target.value; })} /></td>)}<td><button aria-label="Remove" onClick={() => set((c) => { c.sections.it_skills.splice(i, 1); })}><Trash2 size={14} /></button></td></tr>)}</tbody></table></div></Sec>

            <Sec id="Projects" title="Projects" onAdd={() => set((c) => { (c.sections.project_descriptions ||= []).push({ name: "", client: "", duration: "", description: "", role_description: "", skills_used: [] }); })} onCopy={() => copy(asList(s.project_descriptions).map((p: any) => `${p.name}\n${p.description}\n${p.role_description}`).join("\n\n"))}>
              {asList(s.project_descriptions).map((p: any, i: number) => (
                <div key={i} className="mb-3 space-y-2 rounded-xl border border-white/10 p-3">
                  <div className="grid gap-2 sm:grid-cols-3"><Fld label="Project title" value={p.name} onChange={(v) => set((c) => { c.sections.project_descriptions[i].name = v; })} /><Fld label="Client" value={p.client} onChange={(v) => set((c) => { c.sections.project_descriptions[i].client = v; })} /><Fld label="Duration" value={p.duration} onChange={(v) => set((c) => { c.sections.project_descriptions[i].duration = v; })} /></div>
                  <Fld area label="Details of project" value={p.description} onChange={(v) => set((c) => { c.sections.project_descriptions[i].description = v; })} />
                  <Fld area rows={2} label="Role description (max 250)" value={p.role_description} onChange={(v) => set((c) => { c.sections.project_descriptions[i].role_description = v.slice(0, 249); })} />
                  <button className="btn !py-1 text-xs" onClick={() => set((c) => { c.sections.project_descriptions.splice(i, 1); })}><Trash2 size={12} />Remove</button></div>))}</Sec>

            <Sec id="Profilesummary" title="Profile summary" onAI={() => regen("profile_summary")} onCopy={() => copy(s.profile_summary)}>
              <textarea className="input text-sm" rows={6} value={s.profile_summary || ""} onChange={(e) => set((c) => { c.sections.profile_summary = e.target.value; })} /><Count n={(s.profile_summary || "").length} max={LIM.summary} /></Sec>

            <Sec id="Accomplishments" title="Accomplishments" onCopy={() => copy(asList(s.accomplishments).join("\n"))}>
              <textarea className="input text-sm" rows={4} placeholder="One accomplishment per line" value={asList(s.accomplishments).join("\n")} onChange={(e) => set((c) => { c.sections.accomplishments = e.target.value.split("\n"); })} /></Sec>

            <Sec id="Careerprofile" title="Career profile">
              <div className="grid gap-2 sm:grid-cols-2">{["industry", "department", "role_category", "job_role", "desired_job_type", "desired_employment_type", "desired_shift", "desired_location"].map((f) => <Fld key={f} label={f.replace(/_/g, " ")} value={s.career_profile?.[f]} onChange={(v) => set((c) => { (c.sections.career_profile ||= {})[f] = v; })} />)}</div></Sec>

            <Sec id="Personaldetails" title="Personal details">
              <div className="grid gap-2 sm:grid-cols-2">{["date_of_birth", "gender", "permanent_address", "hometown", "pin_code"].map((f) => <Fld key={f} label={f.replace(/_/g, " ")} value={s.personal_details?.[f]} onChange={(v) => set((c) => { (c.sections.personal_details ||= {})[f] = v; })} ph="Only if you want to share it" />)}</div></Sec>

            <Sec id="Languages" title="Languages" onAdd={() => set((c) => { (c.sections.languages ||= []).push({ language: "", proficiency: "" }); })}>
              {asList(s.languages).map((l: any, i: number) => <div key={i} className="mb-2 grid gap-2 sm:grid-cols-[1fr_1fr_auto]"><Fld label="Language" value={l.language} onChange={(v) => set((c) => { c.sections.languages[i].language = v; })} /><Fld label="Proficiency" value={l.proficiency} onChange={(v) => set((c) => { c.sections.languages[i].proficiency = v; })} /><button className="btn self-end" aria-label="Remove" onClick={() => set((c) => { c.sections.languages.splice(i, 1); })}><Trash2 size={14} /></button></div>)}</Sec>

            <Card className="space-y-3 border-[#35e8ff]/30">
              <h3 className="text-lg font-bold">Use it on Naukri</h3>
              <p className="muted text-sm">Every section above is formatted to paste straight into your Naukri profile. Use the Copy button on each section, or download the complete profile — updating takes about 3 minutes. We never log in to your accounts.</p>
              <div className="flex flex-wrap gap-3"><button className="btn btn-primary" onClick={async () => { try { const d = await api(`/naukri/${cur.id}/download`, { method: "POST" }); saveFile(d.url, d.filename); } catch (e) { guard(e); } }}>Download complete profile (.txt)</button></div>
            </Card>
          </div>
        </div>
        {dirty && <div className="sticky bottom-4 z-20 flex justify-center"><button className="btn btn-primary shadow-2xl" onClick={save}><Save size={16} />Save changes</button></div>}
      </div>)}
    <Modal open={!!rawPhoto} onClose={() => setRawPhoto(null)}>
      {rawPhoto && <PhotoAdjust src={rawPhoto} onCancel={() => setRawPhoto(null)} onDone={(p) => { set((c) => { c.photo = p; }); setRawPhoto(null); notify("Photo updated — remember to save your changes"); }} />}
    </Modal>
  </>);
}

function Sec({ id, title, children, onAI, onAdd, onCopy }: { id: string; title: string; children: React.ReactNode; onAI?: () => void; onAdd?: () => void; onCopy?: () => void }) {
  return (
    <section id={`nk-${id}`} className="glass scroll-mt-6 p-5">
      <div className="mb-3 flex items-center justify-between gap-2"><h3 className="text-lg font-bold">{title}</h3>
        <div className="flex gap-2">{onAI && <button className="btn !py-1 text-xs" onClick={onAI}><Sparkles size={13} />Regenerate</button>}{onAdd && <button className="btn !py-1 text-xs" onClick={onAdd}><Plus size={13} />Add</button>}{onCopy && <button className="btn !py-1 text-xs" aria-label={`Copy ${title}`} onClick={onCopy}><Copy size={13} />Copy</button>}</div></div>
      {children}
    </section>
  );
}
const Count = ({ n, max }: { n: number; max: number }) => <div className={cn("mt-1 text-right font-mono text-xs", n > max ? "text-[#ff8c8c]" : "muted")}>{n}/{max}</div>;
