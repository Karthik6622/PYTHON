"use client";
import { useCallback, useEffect, useState } from "react";
import { Copy, Download, Loader2, Trash2, Upload } from "lucide-react";
import { api, config, saveFile, supabase, waitForJob } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";

/* ---------- shared helpers ---------- */
const Title = ({ children, sub }: { children: React.ReactNode; sub?: string }) => (<div className="mb-6"><h1 className="text-2xl font-bold">{children}</h1>{sub && <p className="muted mt-1 text-sm">{sub}</p>}</div>);
const Card = ({ children, className }: { children: React.ReactNode; className?: string }) => <div className={cn("glass p-5", className)}>{children}</div>;
const Skeleton = () => <div className="space-y-3"><div className="skeleton h-8" /><div className="skeleton h-24" /></div>;
const Empty = ({ text }: { text: string }) => <Card><p className="muted text-sm">{text}</p></Card>;

function useLoad<T>(path: string, deps: unknown[] = []) {
  const { guard } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const reload = useCallback(async () => { setLoading(true); setError(""); try { setData(await api<T>(path)); } catch (e) { setError(e instanceof Error ? e.message : "Could not load this."); guard(e); } finally { setLoading(false); } }, [path]); // eslint-disable-line
  useEffect(() => { reload(); }, [reload, ...deps]); // eslint-disable-line
  return { data, loading, error, reload };
}

function ResumePicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { data } = useLoad<any[]>("/resumes");
  useEffect(() => { if (!value && data?.length) onChange(data[0].id); }, [data]); // eslint-disable-line
  if (!data) return <div className="skeleton h-10" />;
  if (!data.length) return <p className="muted text-sm">Upload a resume first (My Resumes).</p>;
  return <select className="input" value={value} onChange={(e) => onChange(e.target.value)} aria-label="Resume">{data.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}</select>;
}

function useJob() {
  const { guard, refresh } = useApp();
  const [status, setStatus] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const run = async (path: string, body: unknown) => {
    setBusy(true); setStatus("queued");
    try {
      const j = await api(path, { method: "POST", json: body });
      const done = await waitForJob(j.id, setStatus);
      await refresh();
      return done.result;
    } catch (e) { guard(e); await refresh(); return null; } finally { setBusy(false); setStatus(""); }
  };
  return { run, busy, status };
}

const Busy = ({ busy, status, label }: { busy: boolean; status: string; label: string }) => busy ? <span className="muted inline-flex items-center gap-2 text-sm"><Loader2 className="animate-spin" size={14} />{label} ({status})</span> : null;

async function openDoc(path: string, guard: (e: unknown) => void) {
  try { const d = await api(path); saveFile(d.url, d.filename || "download"); } catch (e) { guard(e); }
}

/* ---------- panes ---------- */
export function Overview({ go }: { go: (s: string) => void }) {
  const { me } = useApp();
  const { data, loading, error, reload } = useLoad<any>("/dashboard");
  if (loading) return <div className="space-y-4"><div className="skeleton h-40" /><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-24" />)}</div></div>;
  if (error && !data) return <Card className="bg-[#ff8fd0] !text-[#121212]"><h2 className="text-xl font-extrabold">We couldn&apos;t load your workspace</h2><p className="mt-1 text-sm font-medium">{error}</p><button className="btn mt-4" style={{ background: "#fff", color: "#121212", borderColor: "#121212", boxShadow: "3px 3px 0 #121212" }} onClick={reload}>Try again</button></Card>;
  const c = data?.counts || {};
  const first = (me?.name || "").split(" ")[0];
  const steps: [string, string, boolean, string][] = [
    ["Upload your resume", "PDF or DOCX — scanned images work too.", (c.resumes ?? 0) > 0, "resumes"],
    ["Run your first ATS check", "Get a 100-point score with fixes. 2 are free.", (c.analyses ?? 0) > 0, "ats"],
    ["Match a job you want", "Paste a job post to see skill gaps.", (c.matches ?? 0) > 0, "matcher"],
    ["Generate your Naukri profile", "Headline, summary and skills in limits.", (c.naukri ?? 0) > 0, "naukri"],
  ];
  const done = steps.filter((s) => s[2]).length;
  const next = steps.find((s) => !s[2]);
  const tiles: [string, any, string][] = [["Resumes", c.resumes, "bg-[#7f9bff]"], ["ATS analyses", c.analyses, "bg-[#ffd93d]"], ["Job matches", c.matches, "bg-[#00c48c]"], ["Credits", me?.credits ?? 0, "bg-[#ff8fd0]"]];
  return (<div style={{ color: "var(--ink)" }}>
    <div className="glass relative overflow-hidden bg-[#ffd93d] p-6 md:p-8" style={{ color: "#121212" }}>
      <div className="font-mono text-xs font-bold">● WORKSPACE · {(me?.plan || "free").toUpperCase()} PLAN</div>
      <h1 className="mt-2 text-3xl font-extrabold md:text-5xl">Hey{first ? `, ${first}` : ""} 👋<br />Let&apos;s make your resume <span className="rounded bg-white px-2">shortlist-ready.</span></h1>
      <p className="mt-3 max-w-xl text-sm font-semibold opacity-80">{done === 0 ? "Start by uploading your resume — your first ATS check is free." : done < steps.length ? `You're ${done}/${steps.length} through the setup. Keep going!` : "All set — explore the optimizer and templates next."}</p>
      <div className="mt-5 flex flex-wrap gap-3">{next ? <button className="btn btn-primary" onClick={() => go(next[3])}>{next[0]} →</button> : <button className="btn btn-primary" onClick={() => go("optimizer")}>Optimize my resume →</button>}<button className="btn" style={{ background: "#fff", color: "#121212", borderColor: "#121212", boxShadow: "3px 3px 0 #121212" }} onClick={() => go("billing")}>{(me?.credits ?? 0) > 0 ? `${me.credits} credits left` : "Get credits"}</button></div>
      <div className="pointer-events-none absolute -right-6 -top-6 hidden h-32 w-32 rotate-12 rounded-3xl border-2 border-black bg-[#ff6b2c] md:block" />
    </div>

    <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {tiles.map(([k, v, bg]) => <div key={k} className={`glass glow-card p-5 ${bg}`} style={{ color: "#121212" }}><div className="text-sm font-bold">{k}</div><div className="mt-1 text-4xl font-extrabold">{v ?? 0}</div></div>)}
    </div>

    <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <Card>
        <div className="flex items-center justify-between"><h2 className="text-xl font-extrabold">Getting started</h2><span className="font-mono text-xs font-bold">{done}/{steps.length}</span></div>
        <div className="mt-3 h-3 overflow-hidden rounded-full border-2 border-[var(--line)] bg-black/5"><div className="h-full bg-[#00c48c] transition-all" style={{ width: `${(done / steps.length) * 100}%` }} /></div>
        <ul className="mt-4 space-y-2">{steps.map(([t, d, ok, id]) => (
          <li key={t}><button onClick={() => go(id)} className={cn("flex w-full items-center gap-3 rounded-xl border-2 border-[var(--line)] p-3 text-left transition hover:-translate-y-0.5", ok ? "bg-[#00c48c]/25" : "bg-black/5")}>
            <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-full border-2 border-[var(--line)] text-sm font-bold", ok ? "bg-[#00c48c] text-[#121212]" : "bg-white text-[#121212]")}>{ok ? "✓" : ""}</span>
            <span><b className="block">{t}</b><span className="muted text-xs">{d}</span></span></button></li>))}</ul>
      </Card>
      <div className="space-y-6">
        <Card><h2 className="text-xl font-extrabold">Quick actions</h2><div className="mt-3 flex flex-wrap gap-2">{[["builder", "Build a resume"], ["optimizer", "Optimize"], ["templates", "Templates"], ["settings", "Settings"]].map(([id, l]) => <button key={id} className="btn btn-ghost" onClick={() => go(id)}>{l}</button>)}</div></Card>
        <Card><h2 className="text-xl font-extrabold">Recent activity</h2>{data?.recent?.length ? <ul className="mt-2 space-y-1.5 text-sm">{data.recent.map((r: any, i: number) => <li key={i} className="flex gap-2"><span className="text-[#ff6b2c]">●</span><span className="muted">{r.label || r.kind}</span></li>)}</ul> : <p className="muted mt-2 text-sm">Nothing yet — your activity will appear here.</p>}</Card>
      </div>
    </div>
  </div>);
}

export function Resumes() {
  const { guard, notify } = useApp();
  const { data, loading, reload } = useLoad<any[]>("/resumes");
  const [up, setUp] = useState(false);
  async function upload(f?: File | null) {
    if (!f) return;
    setUp(true);
    try { const fd = new FormData(); fd.append("file", f); await api("/resumes", { method: "POST", body: fd }); notify("Resume uploaded"); reload(); } catch (e) { guard(e); } finally { setUp(false); }
  }
  return (<>
    <Title sub="PDF or DOCX up to the size limit. Scanned files are read with OCR.">My Resumes</Title>
    <Card><label className="btn btn-primary cursor-pointer"><Upload size={16} />{up ? "Uploading…" : "Upload resume"}<input type="file" hidden accept=".pdf,.docx" disabled={up} onChange={(e) => upload(e.target.files?.[0])} /></label></Card>
    <div className="mt-6 space-y-3">{loading ? <Skeleton /> : data?.length ? data.map((r) => (
      <Card key={r.id} className="flex flex-wrap items-center justify-between gap-3"><div><b>{r.filename}</b><div className="muted text-xs">{r.pages} pages · {r.words} words · {r.sections.join(", ")}</div></div>
        <div className="flex gap-2"><button className="btn btn-ghost" onClick={() => openDoc(`/resumes/${r.id}/download`, guard)}><Download size={14} /></button><button className="btn btn-ghost" aria-label="Delete" onClick={async () => { if (confirm("Delete this resume?")) { await api(`/resumes/${r.id}`, { method: "DELETE" }); reload(); } }}><Trash2 size={14} /></button></div></Card>)) : <Empty text="No resumes yet." />}</div>
  </>);
}

function ScoreRing({ score }: { score: number }) {
  return <div className="grid h-28 w-28 place-items-center rounded-full" style={{ background: `conic-gradient(#2b50ff 0 ${score}%, rgba(148,163,184,.2) 0)` }}><div className="grid h-20 w-20 place-items-center rounded-full bg-white text-2xl font-bold text-black">{score}</div></div>;
}

export function Analyzer() {
  const { guard } = useApp();
  const [rid, setRid] = useState(""); const [jd, setJd] = useState(""); const [res, setRes] = useState<any>(null);
  const job = useJob();
  const hist = useLoad<any[]>("/analyses", [res]);
  async function go() { const r = await job.run("/jobs/ats", { resume_id: rid, job_description: jd }); if (r) setRes(await api(`/analyses/${r.analysis_id}`)); }
  return (<>
    <Title sub="A transparent rubric estimate — not an official ATS score.">ATS Analyzer</Title>
    <Card className="space-y-3"><ResumePicker value={rid} onChange={setRid} /><textarea className="input min-h-28" placeholder="Optional: paste a job description for keyword scoring" value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} />
      <div className="flex items-center gap-3"><button className="btn btn-primary" disabled={!rid || job.busy} onClick={go}>Analyze</button><Busy {...job} label="Analyzing" /></div></Card>
    {res && <Card className="mt-6"><div className="flex flex-wrap items-center gap-6"><ScoreRing score={res.score} /><div className="flex-1 space-y-2">{Object.entries(res.report?.categories || res.report || {}).filter(([, v]) => typeof v === "object" || typeof v === "number").map(([k, v]: any) => <div key={k} className="text-sm"><span className="capitalize">{k.replace(/_/g, " ")}</span> <b>{typeof v === "number" ? v : v?.score ?? ""}</b></div>)}</div></div>
      {!!res.advice && <pre className="muted mt-4 whitespace-pre-wrap text-sm">{typeof res.advice === "string" ? res.advice : JSON.stringify(res.advice, null, 2)}</pre>}
      <button className="btn btn-ghost mt-4" onClick={async () => { try { const d = await api(`/analyses/${res.id}/report`, { method: "POST" }); saveFile(d.url, d.filename); } catch (e) { guard(e); } }}><Download size={14} />PDF report</button></Card>}
    <Card className="mt-6"><h2 className="font-semibold">History</h2>{hist.data?.length ? <ul className="mt-2 space-y-1 text-sm">{hist.data.map((a) => <li key={a.id} className="flex justify-between"><span className="muted">{new Date(a.created_at).toLocaleString()}</span><b>{a.score}</b></li>)}</ul> : <p className="muted mt-2 text-sm">No analyses yet.</p>}</Card>
  </>);
}

export function Optimizer() {
  const { guard, notify } = useApp();
  const [rid, setRid] = useState(""); const [jd, setJd] = useState(""); const [ver, setVer] = useState<any>(null);
  const [accepted, setAccepted] = useState<Record<string, boolean>>({}); const [edits, setEdits] = useState<Record<string, string>>({});
  const job = useJob();
  async function go() { const r = await job.run("/jobs/optimize", { resume_id: rid, job_description: jd }); if (r) { const v = await api(`/versions/${r.version_id}`); setVer({ ...v, questions: r.questions }); setAccepted({}); setEdits({}); } }
  const changes: any[] = ver?.review?.changes || [];
  async function apply() {
    try { const ids = Object.keys(accepted).filter((k) => accepted[k]); const f = await api(`/versions/${ver.id}/apply`, { method: "POST", json: { accepted: ids, edits } }); notify(`Saved "${f.title}" to your drafts`); setVer(null); } catch (e) { guard(e); }
  }
  return (<>
    <Title sub="Review every change. Nothing is applied unless you accept it.">Resume Optimizer</Title>
    <Card className="space-y-3"><ResumePicker value={rid} onChange={setRid} /><textarea className="input min-h-24" placeholder="Optional: target job description" value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} />
      <div className="flex items-center gap-3"><button className="btn btn-primary" disabled={!rid || job.busy} onClick={go}>Optimize (1 credit)</button><Busy {...job} label="Optimizing" /></div></Card>
    {ver?.questions?.length > 0 && <Card className="mt-6"><h2 className="font-semibold">The AI needs your input</h2><ul className="muted mt-2 list-disc pl-5 text-sm">{ver.questions.map((q: string, i: number) => <li key={i}>{q}</li>)}</ul></Card>}
    {changes.map((c) => (
      <Card key={c.id} className="mt-4"><div className="mb-2 flex items-center justify-between"><b className="capitalize">{c.label || c.id}</b>
        <div className="flex gap-2"><button className={cn("btn btn-ghost", accepted[c.id] && "border-emerald-600 text-emerald-700")} onClick={() => setAccepted({ ...accepted, [c.id]: true })}>Accept</button><button className={cn("btn btn-ghost", accepted[c.id] === false && "border-red-600 text-red-600")} onClick={() => setAccepted({ ...accepted, [c.id]: false })}>Reject</button></div></div>
        <div className="grid gap-3 md:grid-cols-2"><div><div className="muted mb-1 text-xs">Original</div><p className="whitespace-pre-wrap rounded-lg bg-red-500/5 p-3 text-sm">{c.original || "—"}</p></div>
          <div><div className="muted mb-1 text-xs">Optimized (editable)</div><textarea className="input min-h-24 text-sm" defaultValue={c.optimized} onChange={(e) => setEdits({ ...edits, [c.id]: e.target.value })} /></div></div></Card>))}
    {changes.length > 0 && <button className="btn btn-primary mt-4" onClick={apply}>Apply accepted changes</button>}
  </>);
}

export function Matcher() {
  const [rid, setRid] = useState(""); const [jd, setJd] = useState(""); const [title, setTitle] = useState(""); const [res, setRes] = useState<any>(null);
  const job = useJob();
  async function go() { const r = await job.run("/jobs/match", { resume_id: rid, job_description: jd, job_title: title }); if (r) setRes(await api(`/matches/${r.match_id}`)); }
  return (<>
    <Title sub="See how your resume lines up with a role.">Job Matcher</Title>
    <Card className="space-y-3"><ResumePicker value={rid} onChange={setRid} /><input className="input" placeholder="Job title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} /><textarea className="input min-h-32" placeholder="Paste the job description (min 40 characters)" value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} />
      <div className="flex items-center gap-3"><button className="btn btn-primary" disabled={!rid || jd.length < 40 || job.busy} onClick={go}>Match</button><Busy {...job} label="Matching" /></div></Card>
    {res && <Card className="mt-6"><div className="flex items-center gap-6"><ScoreRing score={res.score} /><b>{res.job_title}</b></div><pre className="muted mt-4 whitespace-pre-wrap text-sm">{JSON.stringify(res.result, null, 2)}</pre></Card>}
  </>);
}

const LIMITS: Record<string, number> = { headline: 120, summary: 1000, role_description: 250 };
export function Naukri() {
  const { guard, notify } = useApp();
  const [rid, setRid] = useState(""); const [opt, setOpt] = useState({ role: "", experience: "", technologies: "", industry: "", location: "", focus: "balanced" });
  const [nid, setNid] = useState(""); const [sections, setSections] = useState<Record<string, any> | null>(null);
  const job = useJob();
  async function go() { const r = await job.run("/jobs/naukri", { resume_id: rid, options: opt }); if (r) { setNid(r.naukri_id); setSections((await api(`/naukri/${r.naukri_id}`)).sections); } }
  async function regen(section: string) { try { const r = await api(`/naukri/${nid}/regenerate`, { method: "POST", json: { section } }); setSections({ ...sections, [section]: r.value }); } catch (e) { guard(e); } }
  return (<>
    <Title sub="Generate profile sections that respect Naukri limits.">Naukri Profile Generator</Title>
    <Card className="space-y-3"><ResumePicker value={rid} onChange={setRid} />
      <div className="grid gap-3 sm:grid-cols-2">{(["role", "experience", "technologies", "industry", "location"] as const).map((k) => <input key={k} className="input" placeholder={k[0].toUpperCase() + k.slice(1)} value={opt[k]} onChange={(e) => setOpt({ ...opt, [k]: e.target.value })} />)}
        <select className="input" value={opt.focus} onChange={(e) => setOpt({ ...opt, focus: e.target.value })}>{["balanced", "ai", "qa", "python"].map((f) => <option key={f}>{f}</option>)}</select></div>
      <div className="flex items-center gap-3"><button className="btn btn-primary" disabled={!rid || job.busy} onClick={go}>Generate (1 credit)</button><Busy {...job} label="Generating" /></div></Card>
    {sections && Object.entries(sections).map(([k, v]) => { const text = Array.isArray(v) ? v.join(", ") : String(v); const lim = LIMITS[k]; return (
      <Card key={k} className="mt-4"><div className="mb-2 flex items-center justify-between"><b className="capitalize">{k.replace(/_/g, " ")}</b><div className="flex items-center gap-2">{lim && <span className={cn("text-xs", text.length > lim ? "text-red-600" : "muted")}>{text.length}/{lim}</span>}
        <button className="btn btn-ghost" onClick={() => { navigator.clipboard.writeText(text); notify("Copied"); }}><Copy size={14} /></button><button className="btn btn-ghost" onClick={() => regen(k)}>Regenerate</button></div></div><p className="whitespace-pre-wrap text-sm">{text}</p></Card>); })}
  </>);
}

const SECTION_LABELS: Record<string, string> = { summary: "Summary", experience: "Experience", education: "Education", skills: "Skills", projects: "Projects" };
export function Builder() {
  const { guard, notify } = useApp();
  const list = useLoad<any[]>("/versions");
  const tpls = useLoad<any[]>("/templates");
  const [id, setId] = useState<string>(""); const [title, setTitle] = useState("My resume"); const [template, setTemplate] = useState("classic_ats");
  const [c, setC] = useState<any>({ name: "", headline: "", contact: { email: "", phone: "", location: "", links: [] }, summary: "", experience: [], education: [], skills: [], projects: [] });
  const [order, setOrder] = useState(Object.keys(SECTION_LABELS)); const [drag, setDrag] = useState<string | null>(null);
  const [saved, setSaved] = useState("");
  const [suggest, setSuggest] = useState("");

  const save = useCallback(async () => {
    try { const body = { title, template, content: { ...c, section_order: order } }; const v = id ? await api(`/versions/${id}`, { method: "PUT", json: body }) : await api("/versions", { method: "POST", json: body }); setId(v.id); setSaved(new Date().toLocaleTimeString()); } catch (e) { guard(e); }
  }, [id, title, template, c, order]); // eslint-disable-line
  useEffect(() => { const t = setTimeout(() => { if (c.name || c.summary) save(); }, 2500); return () => clearTimeout(t); }, [c, title, template, order]); // eslint-disable-line

  async function load(v: any) { const f = await api(`/versions/${v.id}`); setId(f.id); setTitle(f.title); setTemplate(f.template); setC({ ...c, ...f.content }); if (f.content.section_order?.length) setOrder(f.content.section_order); }
  async function improve() { try { const r = await api("/writing", { method: "POST", json: { text: c.summary, kind: "improve" } }); setSuggest(r.improved || r.text || JSON.stringify(r)); } catch (e) { guard(e); } }
  async function exportDoc(format: "pdf" | "docx") { try { await save(); const d = await api("/documents", { method: "POST", json: { version_id: id, format, template } }); saveFile(d.url, d.filename); } catch (e) { guard(e); } }
  const set = (k: string, v: any) => setC({ ...c, [k]: v });
  const reorder = (to: string) => { if (!drag || drag === to) return; const o = order.filter((x) => x !== drag); o.splice(o.indexOf(to), 0, drag); setOrder(o); };

  return (<>
    <Title sub="Edit on the left, preview on the right. Drag sections to reorder. Autosaves.">Resume Builder</Title>
    <div className="mb-4 flex flex-wrap items-center gap-2">
      <select className="input w-auto" onChange={(e) => { const v = list.data?.find((x) => x.id === e.target.value); if (v) load(v); }} value={id} aria-label="Saved drafts"><option value="">New draft</option>{list.data?.map((v) => <option key={v.id} value={v.id}>{v.title}</option>)}</select>
      <select className="input w-auto" value={template} onChange={(e) => setTemplate(e.target.value)} aria-label="Template">{tpls.data?.map((t) => <option key={t.id} value={t.id} disabled={t.locked}>{t.name}{t.locked ? " 🔒" : ""}</option>) || <option>classic_ats</option>}</select>
      <button className="btn btn-ghost" onClick={save}>Save</button><button className="btn btn-ghost" onClick={() => exportDoc("pdf")}>PDF</button><button className="btn btn-ghost" onClick={() => exportDoc("docx")}>DOCX</button>{saved && <span className="muted text-xs">Saved {saved}</span>}
    </div>
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="space-y-3"><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Draft title" />
        <input className="input" placeholder="Full name" value={c.name} onChange={(e) => set("name", e.target.value)} /><input className="input" placeholder="Headline" value={c.headline} onChange={(e) => set("headline", e.target.value)} />
        <div className="grid grid-cols-2 gap-2"><input className="input" placeholder="Email" value={c.contact.email} onChange={(e) => set("contact", { ...c.contact, email: e.target.value })} /><input className="input" placeholder="Phone" value={c.contact.phone} onChange={(e) => set("contact", { ...c.contact, phone: e.target.value })} /></div>
        <textarea className="input min-h-24" placeholder="Professional summary" value={c.summary} onChange={(e) => set("summary", e.target.value)} />
        <div className="flex items-center gap-2"><button className="btn btn-ghost" disabled={!c.summary} onClick={improve}><span>✨ AI suggestion</span></button></div>
        {suggest && <div className="rounded-lg bg-[#2b50ff]/10 p-3 text-sm"><p>{suggest}</p><button className="btn btn-ghost mt-2" onClick={() => { set("summary", suggest); setSuggest(""); }}>Use this</button></div>}
        <textarea className="input min-h-20" placeholder="Skills (comma separated)" value={(c.skills[0]?.items || []).join(", ")} onChange={(e) => set("skills", [{ group: "Skills", items: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) }])} />
        <div><div className="mb-1 text-sm font-semibold">Experience</div>{c.experience.map((x: any, i: number) => <div key={i} className="mb-2 space-y-2 rounded-lg border border-black/10 p-2"><div className="grid grid-cols-2 gap-2"><input className="input" placeholder="Title" value={x.title} onChange={(e) => { const a = [...c.experience]; a[i] = { ...x, title: e.target.value }; set("experience", a); }} /><input className="input" placeholder="Company" value={x.company} onChange={(e) => { const a = [...c.experience]; a[i] = { ...x, company: e.target.value }; set("experience", a); }} /></div><textarea className="input" placeholder="One bullet per line" value={(x.bullets || []).join("\n")} onChange={(e) => { const a = [...c.experience]; a[i] = { ...x, bullets: e.target.value.split("\n") }; set("experience", a); }} /></div>)}
          <button className="btn btn-ghost" onClick={() => set("experience", [...c.experience, { title: "", company: "", bullets: [] }])}>+ Add role</button></div>
        <div className="text-sm font-semibold">Section order</div><ul className="space-y-1">{order.map((s) => <li key={s} draggable onDragStart={() => setDrag(s)} onDragOver={(e) => e.preventDefault()} onDrop={() => reorder(s)} className="glass cursor-grab px-3 py-1.5 text-sm">⠿ {SECTION_LABELS[s]}</li>)}</ul></Card>
      <Card className="bg-white !text-slate-900 [&_*]:!text-slate-900" ><div className="min-h-96 text-sm"><h2 className="text-xl font-bold">{c.name || "Your Name"}</h2><p>{c.headline}</p><p className="text-xs">{[c.contact.email, c.contact.phone].filter(Boolean).join(" • ")}</p>
        {order.map((s) => s === "summary" ? c.summary && <div key={s} className="mt-3"><h3 className="border-b font-bold uppercase">Summary</h3><p>{c.summary}</p></div> : s === "skills" ? c.skills[0]?.items.length > 0 && <div key={s} className="mt-3"><h3 className="border-b font-bold uppercase">Skills</h3><p>{c.skills[0].items.join(" • ")}</p></div> : s === "experience" ? c.experience.length > 0 && <div key={s} className="mt-3"><h3 className="border-b font-bold uppercase">Experience</h3>{c.experience.map((x: any, i: number) => <div key={i} className="mt-1"><b>{x.title}</b> {x.company && `— ${x.company}`}<ul className="list-disc pl-5">{(x.bullets || []).filter(Boolean).map((b: string, j: number) => <li key={j}>{b}</li>)}</ul></div>)}</div> : null)}</div></Card>
    </div>
  </>);
}

export function Templates() {
  const { data, loading } = useLoad<any[]>("/templates");
  return (<><Title sub="All templates are single-column and ATS-safe.">Templates</Title>{loading ? <Skeleton /> : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data?.map((t) => <Card key={t.id}><div className="h-1.5 rounded" style={{ background: t.accent?.startsWith?.("#") ? t.accent : "#2b50ff" }} /><h3 className="mt-3 font-semibold">{t.name} {t.premium && <span className="text-xs text-amber-700">Premium{t.locked ? " 🔒" : ""}</span>}</h3><p className="muted mt-1 text-sm">{t.description}</p></Card>)}</div>}</>);
}

declare global { interface Window { Razorpay?: any } }
function loadRazorpay(): Promise<boolean> {
  return new Promise((ok) => { if (window.Razorpay) return ok(true); const s = document.createElement("script"); s.src = "https://checkout.razorpay.com/v1/checkout.js"; s.onload = () => ok(true); s.onerror = () => ok(false); document.body.appendChild(s); });
}

export function Billing() {
  const { me, refresh, guard, notify } = useApp();
  const plans = useLoad<any>("/plans"); const bill = useLoad<any>("/billing");
  async function buy(planId: string) {
    try {
      if (!(await loadRazorpay())) throw new Error("Could not load the payment window.");
      const o = await api("/payments/order", { method: "POST", json: { plan_id: planId } });
      const rz = new window.Razorpay({ key: o.key_id || config.razorpayKey, order_id: o.order_id, amount: o.amount, currency: o.currency, name: "RK Resume AI", description: o.plan?.name,
        prefill: { email: me?.email }, theme: { color: "#2b50ff" }, modal: { ondismiss: () => notify("Payment cancelled. You have not been charged.") },
        handler: async (r: any) => { try { const v = await api("/verify-payment", { method: "POST", json: { razorpay_order_id: r.razorpay_order_id, razorpay_payment_id: r.razorpay_payment_id, razorpay_signature: r.razorpay_signature } }); notify(v.status === "paid" ? "Payment verified. Credits added." : "Payment is processing. Credits will appear shortly."); await refresh(); bill.reload(); } catch (e) { guard(e); } } });
      rz.on("payment.failed", (r: any) => notify(r?.error?.description || "Payment failed. You have not been charged."));
      rz.open();
    } catch (e) { guard(e); }
  }
  return (<>
    <Title sub="1 credit = 1 premium operation. Credits last 365 days. Failed AI jobs are refunded automatically.">Credits &amp; Billing</Title>
    <Card className="mb-6"><div className="flex flex-wrap gap-8"><div><div className="muted text-sm">Plan</div><b className="capitalize">{me?.plan}</b></div><div><div className="muted text-sm">Credits</div><b>{me?.credits ?? 0}</b></div><div><div className="muted text-sm">Expires</div><b>{me?.credits_expire_at ? new Date(me.credits_expire_at).toLocaleDateString() : "—"}</b></div></div></Card>
    {plans.loading ? <Skeleton /> : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{plans.data?.plans?.filter((p: any) => p.price_inr > 0).map((p: any) => <Card key={p.id}><h3 className="font-semibold">{p.name}</h3><div className="mt-1 text-3xl font-extrabold">₹{p.price_inr}</div><div className="muted text-sm">{p.credits} credits</div><button className="btn btn-primary mt-4 w-full" disabled={!plans.data.payments_enabled} onClick={() => buy(p.id)}>{plans.data.payments_enabled ? "Buy" : "Payments not enabled"}</button></Card>)}</div>}
    {plans.data?.policy && <p className="muted mt-4 text-xs">{typeof plans.data.policy === "string" ? plans.data.policy : JSON.stringify(plans.data.policy)}</p>}
    <Card className="mt-6"><h2 className="font-semibold">Payment history</h2>{bill.data?.payments?.length ? <table className="mt-2 w-full text-sm"><tbody>{bill.data.payments.map((p: any) => <tr key={p.id}><td className="muted py-1">{new Date(p.created_at).toLocaleDateString()}</td><td>{p.plan}</td><td>₹{p.amount_inr}</td><td className="capitalize">{p.status}</td></tr>)}</tbody></table> : <p className="muted mt-2 text-sm">No payments yet.</p>}</Card>
  </>);
}

export function SettingsPane() {
  const { me, guard, notify, refresh } = useApp();
  const [name, setName] = useState(me?.name || ""); const [pw, setPw] = useState("");
  const sb = supabase();
  const danger = async (path: string, label: string) => { if (!confirm(`${label}? This cannot be undone.`)) return; try { await api(path, { method: "DELETE" }); notify("Done"); if (path === "/account") { await sb?.auth.signOut(); window.location.href = "/"; } } catch (e) { guard(e); } };
  return (<>
    <Title>Settings</Title>
    <Card className="space-y-3"><h2 className="font-semibold">Profile</h2><input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Full name" /><button className="btn btn-primary" onClick={async () => { try { await api("/me", { method: "PATCH", json: { full_name: name } }); notify("Saved"); refresh(); } catch (e) { guard(e); } }}>Save profile</button></Card>
    <Card className="mt-4 space-y-3"><h2 className="font-semibold">Change password</h2><input className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="New password (min 8 chars)" /><button className="btn btn-ghost" disabled={pw.length < 8} onClick={async () => { const { error } = await sb!.auth.updateUser({ password: pw }); notify(error ? error.message : "Password updated"); setPw(""); }}>Update password</button>
      <button className="btn btn-ghost" onClick={async () => { await sb?.auth.signOut({ scope: "global" }); window.location.href = "/login/"; }}>Sign out of all devices</button></Card>
    <Card className="mt-4 space-y-3"><h2 className="font-semibold">Your data</h2><button className="btn btn-ghost" onClick={async () => { try { const d = await api("/account/export"); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); a.download = "rk-resume-ai-export.json"; a.click(); } catch (e) { guard(e); } }}>Export my data</button>
      <button className="btn btn-ghost text-red-600" onClick={() => danger("/account/resumes", "Delete all resumes")}>Delete all resumes</button><button className="btn btn-ghost text-red-600" onClick={() => danger("/account", "Delete your account")}>Delete account</button></Card>
  </>);
}

export function Admin() {
  const { notify, guard } = useApp();
  const ov = useLoad<any>("/admin/overview"); const hl = useLoad<any>("/admin/health"); const fl = useLoad<any>("/admin/failures");
  const data = useLoad<any>("/admin/data");
  const [table, setTable] = useState<string>(""); const [rows, setRows] = useState<any[] | null>(null);
  async function open(t: string) { setTable(t); setRows(null); try { setRows(await api(`/admin/table/${t}`)); } catch (e) { guard(e); } }
  async function delUser(u: any) { if (!confirm(`Delete ${u.email} and ALL their data? This is written to the database file immediately.`)) return; try { await api(`/admin/users/${u.id}`, { method: "DELETE" }); notify("User deleted"); data.reload(); ov.reload(); } catch (e) { guard(e); } }
  async function delRow(id: string) { if (!confirm("Delete this record? This is written to the database file immediately.")) return; try { await api(`/admin/records/${table}/${id}`, { method: "DELETE" }); notify("Record deleted"); open(table); data.reload(); ov.reload(); } catch (e) { guard(e); } }
  return (<><Title sub="Operational overview and database browser. Deletes are applied to the database file immediately and audited. Access is enforced server-side.">Admin</Title>
    <div className="grid gap-4 md:grid-cols-2">{[["Overview", ov], ["System health", hl], ["Recent failures", fl]].map(([t, q]: any) => <Card key={t}><h2 className="font-semibold">{t}</h2>{q.loading ? <Skeleton /> : <pre className="muted mt-2 overflow-auto text-xs">{JSON.stringify(q.data, null, 2)}</pre>}</Card>)}</div>
    <Card className="mt-6"><h2 className="font-semibold">Users</h2>{data.loading ? <Skeleton /> : <div className="mt-2 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="muted"><tr><th>Email</th><th>Plan</th><th>Credits</th><th>Resumes</th><th /></tr></thead><tbody>{data.data?.users?.map((u: any) => <tr key={u.id} className="border-t border-black/10"><td className="py-1.5">{u.email}</td><td className="capitalize">{u.plan}</td><td>{u.credits}</td><td>{u.resumes}</td><td className="text-right"><button className="btn btn-ghost py-1 text-red-600" onClick={() => delUser(u)}><Trash2 size={13} />Delete</button></td></tr>)}</tbody></table></div>}</Card>
    <Card className="mt-6"><h2 className="font-semibold">Database tables</h2>
      <div className="mt-3 flex flex-wrap gap-2">{Object.entries(data.data?.tables || {}).filter(([k]) => k !== "users").map(([k, n]: any) => <button key={k} className={cn("btn btn-ghost", table === k && "border-[#2b50ff]")} onClick={() => open(k)}>{k} ({n})</button>)}</div>
      {table && (rows ? (rows.length ? <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-xs"><tbody>{rows.map((r) => <tr key={r.id} className="border-t border-black/10 align-top"><td className="py-1.5 pr-3"><pre className="muted max-w-xl whitespace-pre-wrap break-all">{JSON.stringify(r)}</pre></td><td><button className="btn btn-ghost py-1 text-red-600" onClick={() => delRow(r.id)}><Trash2 size={13} /></button></td></tr>)}</tbody></table></div> : <p className="muted mt-3 text-sm">No records.</p>) : <div className="skeleton mt-4 h-20" />)}</Card></>);
}
