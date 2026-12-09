"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowRight, Check, ChevronDown, Crown, Download, Gift, Lightbulb, Loader2, Lock, PenTool, RotateCcw, Sparkles, Undo2, Zap } from "lucide-react";
import { ApiFailure, api, saveFile } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { ResumePicker } from "./panes";
import { TemplateSelect } from "./templates";
import { AgentProgress, Card, ScoreRing, Title, useStreamJob } from "./ui";

type Sug = { id: string; kind: string; title: string; why?: string; impact: number; paid: boolean; locked: boolean; target: string; detail?: string[]; example?: { before: string; after: string } };
type Applied = { id: string; title: string; paid: boolean; gain: number; summary: string[]; changes: { before: string; after: string }[] };
type JobInfo = { title: string; matching: string[]; missing_required: string[]; missing_preferred: string[]; coverage: number | null; can_add: string[] };
type View = {
  content: any; score: number; base: number; potential: number; applied: Applied[]; suggestions: Sug[]; tips: string[]; can_undo: boolean; filename?: string;
  mode: "general" | "job"; job?: JobInfo; last?: Applied;
  analysis?: { categories: Record<string, { score: number; max: number; label: string }>; failed: { category: string; check: string; lost: number }[]; missing_sections: string[] };
};
const STEPS = ["Reading your resume", "Understanding your experience", "Rewriting with your facts", "Checking every claim", "Finalizing"];
const LOAD_STEPS = ["Reading your resume", "Finding your roles, skills and education", "Measuring every ATS check", "Preparing your suggestions"];
const CAT: Record<string, string> = { parsing: "Readability", structure: "Sections", completeness: "Completeness", keywords: "Content & keywords", clarity: "Clarity" };

const Change = ({ c }: { c: { before: string; after: string } }) => (
  <div className="mt-2 space-y-1 rounded-xl border border-white/10 bg-white/[.03] p-3 text-xs">
    <p className="text-[#ff9aa8] line-through decoration-[#ff9aa8]/40">{c.before}</p>
    <p className="text-[#c6ff3d]">{c.after}</p>
  </div>
);

/** What a suggestion is worth, said honestly: free fixes show the exact measured points; AI rewrites show the most they can add. */
function ImpactChip({ s }: { s: Sug }) {
  if (s.impact > 0) return <span className="chip font-mono text-[#35e8ff]" title={s.paid ? "The most this rewrite can add. You only gain the points the rewrite really earns — shown after you apply it." : "Measured on your resume: this is exactly what you gain."}>{s.paid ? `up to +${s.impact}` : `+${s.impact}`} pts</span>;
  return <span className="chip text-[11px]" title="Does not change the ATS score, but makes your resume easier for recruiters to read.">Recruiter polish</span>;
}

/** Loader for the first visit: the resume is read once (up to ~20 s), then everything is instant. */
function FirstLoad() {
  const [t, setT] = useState(0);
  useEffect(() => { const i = setInterval(() => setT((x) => x + 1), 1000); return () => clearInterval(i); }, []);
  const pct = Math.min(94, Math.round(100 * (1 - Math.exp(-t / 9))));
  return <AgentProgress pct={pct} label={t < 4 ? "Reading your resume…" : t < 12 ? "Finding your roles, skills and education…" : "Almost ready — measuring every ATS check…"} steps={LOAD_STEPS} title="Analysing your resume" />;
}

/** The complete improvement workspace. Used by the Resume Improver (general score) and the Job Match Checker (score for one job). */
export function ImprovePanel({ rid, analysisId, jd = "", onChange }: { rid: string; analysisId?: string; jd?: string; onChange?: (v: View) => void }) {
  const { me, go, guard, notify, refresh } = useApp();
  const [d, setD] = useState<View | null>(null);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<string>("");
  const [filter, setFilter] = useState<"all" | "free" | "paid">("all");
  const tplKey = `rk_tpl_${analysisId ? "job" : "general"}`;
  const [template, setTemplateState] = useState(() => { try { return localStorage.getItem(tplKey) || "classic_ats"; } catch { return "classic_ats"; } });
  const setTemplate = (t: string) => { setTemplateState(t); try { localStorage.setItem(tplKey, t); } catch {} }; // the chosen design is remembered across pages and visits
  const [busy, setBusy] = useState("");
  const [flash, setFlash] = useState<number | null>(null);
  const [have, setHave] = useState<Record<string, boolean>>({});
  const job = useStreamJob();
  const seq = useRef(0);
  const ids = { resume_id: rid, ...(analysisId ? { analysis_id: analysisId } : {}), job_description: jd };

  const show = useCallback((v: View) => { setD(v); onChange?.(v); }, [onChange]);
  const load = useCallback(async (opts: { reset?: boolean } = {}) => {
    if (!rid) return null;
    const my = ++seq.current;
    setErr("");
    try {
      const v: View = await api("/improve/plan", { method: "POST", json: { ...ids, reset: !!opts.reset } });
      if (my === seq.current) show(v);
      return v;
    } catch (e) { if (my === seq.current) setErr(e instanceof Error ? e.message : "Could not load your suggestions."); return null; }
  }, [rid, analysisId, jd]); // eslint-disable-line
  useEffect(() => { setD(null); setHave({}); load(); }, [rid, analysisId]); // eslint-disable-line
  useEffect(() => { if (!d || analysisId) return; const t = setTimeout(() => load(), 900); return () => clearTimeout(t); }, [jd]); // eslint-disable-line

  const credits = me?.credits ?? 0;
  const pending = d?.suggestions || [];
  const freeOpen = pending.filter((s) => !s.paid);
  const paidOpen = pending.filter((s) => s.paid);
  const working = !!busy || job.running;

  function landed(v: View, before: number) {
    show(v);
    const gain = v.last ? v.last.gain : v.score - before;
    setFlash(gain); setTimeout(() => setFlash(null), 3200);
  }
  /** Applies one suggestion; the server stores the result, so nothing is lost if the user leaves. Returns false if it failed. */
  async function applyOne(s: Sug): Promise<boolean> {
    setBusy(s.id);
    const before = d?.score ?? 0;
    try {
      const v: any = s.paid ? await job.run("/improve/apply", { ...ids, id: s.id }) : await api("/improve/apply", { method: "POST", json: { ...ids, id: s.id } });
      if (!v) { await load(); return false; } // the job failed (the credit is returned automatically): re-sync with the server
      if (!v.content) { const nv = await load(); if (nv) landed({ ...nv, last: nv.applied[nv.applied.length - 1] }, before); return true; } // recovered after a dropped connection
      landed(v, before);
      if (!s.paid) await refresh();
      return true;
    } catch (e) { if (e instanceof ApiFailure && e.status === 402) notify("You need a credit for this improvement"); guard(e); await load(); return false; }
    finally { setBusy(""); }
  }
  async function applyAll(list: Sug[]) {
    let n = 0;
    for (const s of list) { if (!(await applyOne(s))) break; n++; }
    if (n) notify(`${n} improvement${n > 1 ? "s" : ""} applied`);
  }
  async function addSkills() {
    const skills = Object.keys(have).filter((k) => have[k]);
    if (!skills.length) return;
    setBusy("skills");
    const before = d?.score ?? 0;
    try { landed(await api("/improve/apply", { method: "POST", json: { ...ids, id: "add_skills", skills } }), before); setHave({}); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function undo() {
    setBusy("undo");
    try { show(await api("/improve/undo", { method: "POST", json: ids })); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function startOver() { if (!confirm("Start over from your original resume? Applied improvements will be cleared.")) return; setBusy("reset"); await load({ reset: true }); setBusy(""); }
  async function download(format: "pdf" | "docx") {
    if (!d) return; setBusy(format);
    try {
      const suffix = d.mode === "job" ? ` (for ${d.job?.title || "job"})` : " (improved)";
      const v = await api("/versions", { method: "POST", json: { title: `${(d.filename || "Resume").replace(/\.[a-z]+$/i, "")}${suffix}`.slice(0, 150), template, content: d.content } });
      const f = await api("/documents", { method: "POST", json: { version_id: v.id, format, template } });
      saveFile(f.url, f.filename); await refresh(); notify(f.charged ? `Downloading · ${f.charged} credits used for this template` : "Your resume is downloading");
    } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function openBuilder() {
    if (!d) return; setBusy("builder");
    try { const v = await api("/versions", { method: "POST", json: { title: d.mode === "job" ? `Resume for ${d.job?.title || "job"}` : "Improved resume", template, content: d.content } }); go("builder", { draft: v.id }); } catch (e) { guard(e); } finally { setBusy(""); }
  }

  if (!rid) return null;
  if (err && !d) return <Card className="flex flex-wrap items-center gap-4 !border-[#ff8c8c]/40"><AlertTriangle className="text-[#ff8c8c]" /><div className="min-w-[200px] flex-1"><b>We could not load your suggestions</b><p className="muted text-sm">{err}</p></div><button className="btn btn-primary" onClick={() => load()}>Try again</button></Card>;
  if (!d) return <FirstLoad />;

  const shown = pending.filter((s) => filter === "all" || (filter === "free" ? !s.paid : s.paid));
  const gainSoFar = d.score - d.base;
  const isJob = d.mode === "job";
  const missing = d.job?.can_add || [];

  return (<>
    <div className="grid gap-5 xl:grid-cols-[1.1fr_1fr]">
      <div className="space-y-4">
        <Card className="flex flex-wrap items-center gap-6">
          <div className="relative"><ScoreRing score={d.score} size={128} label={isJob ? "job match" : "/100"} />{flash !== null && <span className={cn("chip absolute -right-3 -top-2 animate-bounce", flash > 0 ? "!border-[#c6ff3d]/50 text-[#c6ff3d]" : "text-white/70")}>{flash > 0 ? `+${flash}` : "±0"}</span>}</div>
          <div className="min-w-[200px] flex-1">
            <div className="flex flex-wrap items-center gap-2"><b className="text-lg">{isJob ? `Job match score${d.job?.title ? ` — ${d.job.title}` : ""}` : "Your ATS score"}</b>{gainSoFar > 0 && <span className="chip text-[#c6ff3d]">+{gainSoFar} from {d.base}</span>}</div>
            <p className="muted mt-1 text-sm">{d.potential > d.score ? `You started at ${d.base}. Applying every suggestion below can take you to about ${d.potential}/100.` : `You started at ${d.base}. ${pending.length ? "The remaining suggestions improve readability for recruiters." : "Your resume is in great shape."}`}</p>
            <div className="bar mt-3"><i style={{ width: `${d.score}%` }} /></div>
            <div className="mt-3 flex flex-wrap gap-2">
              {freeOpen.length > 1 && <button className="btn btn-primary !py-1.5 text-sm" disabled={working} onClick={() => applyAll(freeOpen)}><Gift size={14} />Apply all free ({freeOpen.length})</button>}
              {paidOpen.length > 0 && <button className="btn !py-1.5 text-sm" disabled={working || credits < paidOpen.length} title={credits < paidOpen.length ? `Needs ${paidOpen.length} credits — you have ${credits}` : ""} onClick={() => applyAll(paidOpen)}><Crown size={14} />Apply all AI rewrites · {paidOpen.length} credit{paidOpen.length > 1 ? "s" : ""}</button>}
              {d.can_undo && <button className="btn !py-1.5 text-sm" disabled={working} onClick={undo}><Undo2 size={14} />Undo last</button>}
              {d.applied.length > 0 && <button className="btn !py-1.5 text-sm" disabled={working} onClick={startOver}><RotateCcw size={14} />Start over</button>}
            </div>
          </div>
        </Card>

        {job.running && <AgentProgress pct={job.pct} label={job.label} steps={STEPS} title="Improving your resume" />}

        {isJob && d.job && <Card>
          <h3 className="font-bold">Skills this job asks for</h3>
          <div className="mt-2 flex flex-wrap gap-1.5">{d.job.matching.map((s) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}{!d.job.matching.length && <span className="muted text-xs">None of the job&apos;s key skills were found yet.</span>}</div>
          {d.job.coverage !== null && <div className="mt-3"><div className="flex justify-between text-xs"><span>Required skills covered</span><span className="font-mono">{d.job.coverage}%</span></div><div className="bar !h-2"><i style={{ width: `${d.job.coverage}%` }} /></div></div>}
          {missing.length > 0 && <>
            <p className="mt-4 text-sm font-semibold">Missing from your resume — tick the ones you really have</p>
            <p className="muted text-xs">We add only what you tick. Honest keywords get you past the ATS and hold up in the interview.</p>
            <div className="mt-2 flex flex-wrap gap-1.5">{missing.map((s) => <label key={s} className={cn("chip cursor-pointer select-none", have[s] ? "!border-[#c6ff3d] text-[#c6ff3d]" : d.job!.missing_required.includes(s) ? "text-[#ffd37d]" : "")}><input type="checkbox" className="sr-only" checked={!!have[s]} onChange={(e) => setHave({ ...have, [s]: e.target.checked })} />{have[s] ? "✓ " : "+ "}{s}{d.job!.missing_required.includes(s) && <span className="muted text-[10px]">required</span>}</label>)}</div>
            <button className="btn btn-primary mt-3 !py-1.5 text-sm" disabled={working || !Object.values(have).some(Boolean)} onClick={addSkills}>{busy === "skills" ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}Add selected skills · free</button>
          </>}
        </Card>}

        <div className="flex gap-2">{(["all", "free", "paid"] as const).map((f) => <button key={f} onClick={() => setFilter(f)} className={cn("chip cursor-pointer", filter === f && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")}>{f === "all" ? `All suggestions (${pending.length})` : f === "free" ? `Free (${freeOpen.length})` : `AI rewrites (${paidOpen.length})`}</button>)}</div>

        <ul className="space-y-3">
          {shown.map((s) => { const isOpen = open === s.id; return (
            <li key={s.id} className="glass overflow-hidden transition">
              <div className="flex flex-wrap items-center justify-between gap-3 p-4">
                <button className="flex min-w-0 flex-1 items-start gap-3 text-left" onClick={() => setOpen(isOpen ? "" : s.id)} aria-expanded={isOpen}>
                  <ChevronDown size={18} className={cn("mt-1 shrink-0 text-[#35e8ff] transition", isOpen && "rotate-180")} />
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-center gap-2"><b>{s.title}</b>{s.paid ? <span className="chip text-[#ffb84d]"><Lock size={11} />1 credit</span> : <span className="chip text-[#c6ff3d]"><Gift size={11} />Free</span>}<ImpactChip s={s} /></span>
                    <span className="muted mt-1 block text-xs">Changes: {s.target}</span>
                  </span>
                </button>
                <button className={cn("btn", !s.paid && "btn-primary")} disabled={working || (s.paid && credits < 1)} onClick={() => applyOne(s)}>{busy === s.id ? <Loader2 size={15} className="animate-spin" /> : s.paid ? <Crown size={15} /> : <Sparkles size={15} />}{s.paid && credits < 1 ? "Needs a credit" : "Apply"}</button>
              </div>
              {isOpen && <div className="border-t border-white/10 bg-white/[.02] px-4 pb-4 pl-11 pt-3 text-sm">
                {s.paid
                  ? <div className="flex items-start gap-2"><Lock size={15} className="mt-0.5 shrink-0 text-[#ffb84d]" /><p className="muted">The AI rewrites this part using only facts already in your resume (1 credit). You will see exactly what changed, before and after, and the real points gained. If the AI cannot produce a reliable result, your credit is returned automatically.</p></div>
                  : <><p className="font-semibold">What this will do</p>
                    <ul className="muted mt-1 list-disc space-y-1 pl-5">{s.detail?.map((x) => <li key={x}>{x}</li>)}</ul>
                    {s.example && <><p className="mt-3 text-xs font-semibold text-[#35e8ff]">Example from your resume</p><Change c={s.example} /></>}</>}
              </div>}
            </li>); })}
          {!shown.length && <Card className="text-center"><p className="muted text-sm">{filter === "all" ? "No more automatic suggestions — see the full analysis below for anything left." : "Nothing in this group."}</p></Card>}
        </ul>
        {credits < 1 && paidOpen.length > 0 && <Card className="flex flex-wrap items-center justify-between gap-3 !border-[#ffb84d]/30"><div><b>Unlock AI rewrites</b><p className="muted text-sm">Credits are valid for a year, with no subscription.</p></div><button className="btn btn-primary" onClick={() => go("billing")}>Get credits <ArrowRight size={15} /></button></Card>}

        {d.analysis && <Card>
          <h3 className="font-bold">Full analysis</h3>
          <p className="muted mt-1 text-xs">Every check we run, and where your remaining points are.</p>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2">{Object.entries(d.analysis.categories).map(([k, v]) => <div key={k}><div className="flex justify-between text-xs"><span className="font-semibold">{CAT[k] || k}</span><span className="font-mono">{v.score}/{v.max}</span></div><div className="bar !h-2"><i style={{ width: `${(v.score / v.max) * 100}%` }} /></div></div>)}</div>
          {d.analysis.failed.length > 0 && <ul className="mt-4 space-y-1.5 text-sm">{d.analysis.failed.slice(0, 10).map((f) => <li key={f.check} className="flex items-start justify-between gap-3"><span className="flex gap-2"><span className="text-[#ffd37d]">•</span><span>{f.check} <span className="muted text-xs">({CAT[f.category] || f.category})</span></span></span><span className="chip shrink-0 font-mono text-[11px] text-[#ffd37d]">−{f.lost}</span></li>)}</ul>}
          {d.analysis.missing_sections.length > 0 && <p className="muted mt-3 text-xs">Sections not found: <span className="capitalize text-white/80">{d.analysis.missing_sections.join(", ")}</span></p>}
        </Card>}

        {d.applied.length > 0 && <Card>
          <h3 className="flex items-center gap-2 font-bold"><Check size={16} className="text-[#c6ff3d]" />Applied improvements ({d.applied.length})</h3>
          <ul className="mt-3 space-y-2">{d.applied.map((a) => (
            <li key={a.id} className="rounded-xl border border-white/10 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><b className="text-sm">{a.title}</b><span className="flex gap-2">{a.paid ? <span className="chip text-[#ffb84d]"><Crown size={11} />AI rewrite</span> : <span className="chip text-[#c6ff3d]">Free</span>}<span className="chip font-mono text-[#c6ff3d]" title="The real change in your score">{a.gain > 0 ? `+${a.gain}` : "±0"} pts</span></span></div>
              {a.summary.map((x) => <p key={x} className="muted mt-1 text-xs">{x}</p>)}
              {a.changes.map((c, i) => <Change key={i} c={c} />)}
            </li>))}</ul>
        </Card>}

        {d.tips.length > 0 && <Card>
          <h3 className="flex items-center gap-2 font-bold"><Lightbulb size={16} className="text-[#ffd37d]" />Only you can fix these</h3>
          <p className="muted mt-1 text-xs">We never invent personal facts, so these need your input. Open the Resume Builder to edit.</p>
          <ul className="mt-3 space-y-2 text-sm">{d.tips.map((t) => <li key={t} className="flex gap-2"><span className="text-[#ffd37d]">•</span><span className="muted">{t}</span></li>)}</ul>
        </Card>}
      </div>

      <div className="space-y-3 xl:sticky xl:top-20 xl:self-start">
        <div className="flex flex-wrap items-center gap-2">
          <button className="btn btn-primary" disabled={working} onClick={() => download("pdf")}>{busy === "pdf" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}Download PDF{(me?.free_dl ?? 0) > 0 && (me?.tier ?? 0) === 0 && " (free)"}</button>
          <button className="btn" disabled={working} onClick={() => download("docx")}>{busy === "docx" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}Word (DOCX)</button>
          <button className="btn" disabled={working} onClick={openBuilder}><PenTool size={15} />Edit in Resume Builder</button>
        </div>
        <TemplateSelect value={template} onChange={setTemplate} />
        <div className="overflow-auto rounded-2xl border border-white/10 shadow-2xl" style={{ maxHeight: "78vh" }}><FitPreview data={d.content} template={template} /></div>
      </div>
    </div>
    {!pending.length && <div className="mt-5"><button className="btn btn-primary" onClick={() => go("radar", { resume: rid })}>Find matching jobs <ArrowRight size={16} /></button></div>}
  </>);
}

export function Improver() {
  const { me, nav } = useApp();
  const saved = (k: string) => { try { return localStorage.getItem(k) || ""; } catch { return ""; } };
  const [rid, setRid] = useState<string>(nav.arg?.resume || saved("rk_improver_rid"));
  const [jd, setJd] = useState<string>(nav.arg?.jd ?? saved("rk_improver_jd"));
  useEffect(() => { try { localStorage.setItem("rk_improver_rid", rid); localStorage.setItem("rk_improver_jd", jd); } catch {} }, [rid, jd]);
  return (<>
    <Title sub="Apply improvements one by one and watch your ATS score rise. Free fixes are instant; AI rewrites use 1 credit each. Every point shown is measured on your resume, and your progress is saved automatically." right={me && <span className="chip font-mono text-[#c6ff3d]"><Zap size={12} />{me.credits ?? 0} credits</span>}>Resume Improver</Title>
    <Card className="mb-5"><div className="grid gap-3 md:grid-cols-2 md:items-end">
      <div><span className="muted text-xs">Resume</span><ResumePicker value={rid} onChange={setRid} /></div>
      <label className="block"><span className="muted text-xs">Target job title (optional — adds a &quot;tailor to this job&quot; rewrite)</span><input className="input mt-1" value={jd} onChange={(e) => setJd(e.target.value)} placeholder="e.g. Automation Test Engineer" /></label>
    </div><p className="muted mt-2 text-xs">Want a score for one specific job? Use the <b>Job Match Checker</b> — it keeps its own score and suggestions.</p></Card>
    {!rid ? <Card className="text-center"><p className="muted text-sm">Choose a resume to see personalised improvements.</p></Card> : <ImprovePanel key={rid} rid={rid} jd={jd.trim()} />}
  </>);
}
