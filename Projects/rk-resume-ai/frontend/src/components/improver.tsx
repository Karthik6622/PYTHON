"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowRight, Check, ChevronDown, Crown, Download, Gift, Lightbulb, Loader2, Lock, PenTool, RotateCcw, Sparkles, Undo2, Zap } from "lucide-react";
import { ApiFailure, api, saveFile } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { ResumePicker } from "./panes";
import { AgentProgress, Card, ScoreRing, Title, useLoad, useStreamJob } from "./ui";

type Sug = { id: string; kind: string; title: string; why?: string; impact: number; paid: boolean; locked: boolean; target: string; detail?: string[]; example?: { before: string; after: string } };
type Applied = { id: string; title: string; paid: boolean; gain: number; summary: string[]; changes: { before: string; after: string }[] };
type View = { content: any; score: number; base: number; potential: number; applied: Applied[]; suggestions: Sug[]; tips: string[]; can_undo: boolean; filename?: string };
const STEPS = ["Reading your resume", "Understanding your experience", "Rewriting with your facts", "Checking every claim", "Finalizing"];

const Change = ({ c }: { c: { before: string; after: string } }) => (
  <div className="mt-2 space-y-1 rounded-xl border border-white/10 bg-white/[.03] p-3 text-xs">
    <p className="text-[#ff9aa8] line-through decoration-[#ff9aa8]/40">{c.before}</p>
    <p className="text-[#c6ff3d]">{c.after}</p>
  </div>
);

export function Improver() {
  const { me, go, guard, notify, refresh, nav } = useApp();
  const tpls = useLoad<any[]>("/templates");
  const [rid, setRid] = useState<string>(nav.arg?.resume || "");
  const [jd, setJd] = useState<string>(nav.arg?.jd || "");
  const [d, setD] = useState<View | null>(null);
  const [open, setOpen] = useState<string>("");
  const [filter, setFilter] = useState<"all" | "free" | "paid">("all");
  const [template, setTemplate] = useState("classic_ats");
  const [busy, setBusy] = useState("");
  const [flash, setFlash] = useState(0);
  const job = useStreamJob();
  const seq = useRef(0);

  const load = useCallback(async (opts: { reset?: boolean } = {}) => {
    if (!rid) return null;
    const my = ++seq.current;
    try {
      const v: View = await api("/improve/plan", { method: "POST", json: { resume_id: rid, job_description: jd, reset: !!opts.reset } });
      if (my === seq.current) setD(v);
      return v;
    } catch (e) { guard(e); return null; }
  }, [rid, jd]); // eslint-disable-line
  useEffect(() => { setD(null); if (rid) load(); }, [rid]); // eslint-disable-line

  const credits = me?.credits ?? 0;
  const pending = d?.suggestions || [];
  const freeOpen = pending.filter((s) => !s.paid);
  const paidOpen = pending.filter((s) => s.paid);
  const working = !!busy || job.running;

  /** Applies one suggestion; the server stores the result, so nothing is lost if the user leaves. Returns false if it failed. */
  async function applyOne(s: Sug): Promise<boolean> {
    setBusy(s.id);
    const before = d?.score ?? 0;
    try {
      const v: View | null = s.paid
        ? await job.run("/improve/apply", { resume_id: rid, id: s.id, job_description: jd })
        : await api("/improve/apply", { method: "POST", json: { resume_id: rid, id: s.id, job_description: jd } });
      if (!v) { await load(); return false; } // the job failed (the credit is returned automatically): re-sync with the server
      setD(v); if (!s.paid) await refresh();
      setFlash(v.score - before); setTimeout(() => setFlash(0), 2800);
      return true;
    } catch (e) { if (e instanceof ApiFailure && e.status === 402) notify("You need a credit for this improvement"); guard(e); await load(); return false; }
    finally { setBusy(""); }
  }
  async function applyAll(list: Sug[]) {
    for (const s of list) { if (!(await applyOne(s))) break; }
    notify("Improvements applied");
  }
  async function undo() {
    setBusy("undo");
    try { const v = await api("/improve/undo", { method: "POST", json: { resume_id: rid, job_description: jd } }); setD(v); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function startOver() { if (!confirm("Start over from your original resume? Applied improvements will be cleared.")) return; setBusy("reset"); await load({ reset: true }); setBusy(""); }
  async function download(format: "pdf" | "docx") {
    if (!d) return; setBusy(format);
    try {
      const v = await api("/versions", { method: "POST", json: { title: `${(d.filename || "Resume").replace(/\.[a-z]+$/i, "")} (improved)`, template, content: d.content } });
      const f = await api("/documents", { method: "POST", json: { version_id: v.id, format, template } });
      saveFile(f.url, f.filename); await refresh(); notify("Your improved resume is downloading");
    } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function openBuilder() {
    if (!d) return; setBusy("builder");
    try { const v = await api("/versions", { method: "POST", json: { title: "Improved resume", template, content: d.content } }); go("builder", { draft: v.id }); } catch (e) { guard(e); } finally { setBusy(""); }
  }

  const shown = pending.filter((s) => filter === "all" || (filter === "free" ? !s.paid : s.paid));
  const gainSoFar = d ? d.score - d.base : 0;

  return (<>
    <Title sub="Apply improvements one by one and watch your ATS score climb. Free fixes are instant; premium rewrites use 1 credit each. Your progress is saved automatically." right={me && <span className="chip font-mono text-[#c6ff3d]"><Zap size={12} />{credits} credits</span>}>Resume Improver</Title>

    <Card className="mb-5"><div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
      <div><span className="muted text-xs">Resume</span><ResumePicker value={rid} onChange={setRid} /></div>
      <label className="block"><span className="muted text-xs">Target job title or description (optional — unlocks tailoring)</span><input className="input mt-1" value={jd} onChange={(e) => setJd(e.target.value)} onBlur={() => d && load()} placeholder="e.g. Automation Test Engineer, or paste a job description" /></label>
      <button className="btn" disabled={!rid || working} onClick={() => load()}>Refresh</button>
    </div></Card>

    {!rid && <Card className="text-center"><p className="muted text-sm">Choose a resume to see personalised improvements.</p></Card>}
    {rid && !d && <div className="skeleton h-64" />}

    {d && <div className="grid gap-5 xl:grid-cols-[1.1fr_1fr]">
      <div className="space-y-4">
        <Card className="flex flex-wrap items-center gap-6">
          <div className="relative"><ScoreRing score={d.score} size={128} />{flash > 0 && <span className="chip absolute -right-3 -top-2 animate-bounce !border-[#c6ff3d]/50 text-[#c6ff3d]">+{flash}</span>}</div>
          <div className="min-w-[200px] flex-1">
            <div className="flex flex-wrap items-center gap-2"><b className="text-lg">Your ATS score</b>{gainSoFar > 0 && <span className="chip text-[#c6ff3d]">+{gainSoFar} pts from {d.base}</span>}</div>
            <p className="muted mt-1 text-sm">{d.potential > d.score ? `Starting from your Resume Lab score of ${d.base}. Applying every suggestion can take you to about ${d.potential}/100.` : `Starting from ${d.base} — your resume is in great shape.`}</p>
            <div className="bar mt-3"><i style={{ width: `${d.score}%` }} /></div>
            <div className="mt-3 flex flex-wrap gap-2">
              {freeOpen.length > 1 && <button className="btn btn-primary !py-1.5 text-sm" disabled={working} onClick={() => applyAll(freeOpen)}><Gift size={14} />Apply all free ({freeOpen.length})</button>}
              {paidOpen.length > 0 && <button className="btn !py-1.5 text-sm" disabled={working || credits < paidOpen.length} onClick={() => applyAll(paidOpen)}><Crown size={14} />Apply all premium · {paidOpen.length} credit{paidOpen.length > 1 ? "s" : ""}</button>}
              {d.can_undo && <button className="btn !py-1.5 text-sm" disabled={working} onClick={undo}><Undo2 size={14} />Undo last</button>}
              {d.applied.length > 0 && <button className="btn !py-1.5 text-sm" disabled={working} onClick={startOver}><RotateCcw size={14} />Start over</button>}
            </div>
          </div>
        </Card>

        {job.running && <AgentProgress pct={job.pct} label={job.label} steps={STEPS} title="Improving your resume" />}

        <div className="flex gap-2">{(["all", "free", "paid"] as const).map((f) => <button key={f} onClick={() => setFilter(f)} className={cn("chip cursor-pointer", filter === f && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")}>{f === "all" ? `All (${pending.length})` : f === "free" ? `Free (${freeOpen.length})` : `Premium (${paidOpen.length})`}</button>)}</div>

        <ul className="space-y-3">
          {shown.map((s) => { const isOpen = open === s.id; return (
            <li key={s.id} className="glass overflow-hidden transition">
              <div className="flex flex-wrap items-center justify-between gap-3 p-4">
                <button className="flex min-w-0 flex-1 items-start gap-3 text-left" onClick={() => setOpen(isOpen ? "" : s.id)} aria-expanded={isOpen}>
                  <ChevronDown size={18} className={cn("mt-1 shrink-0 text-[#35e8ff] transition", isOpen && "rotate-180")} />
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-center gap-2"><b>{s.title}</b>{s.paid ? <span className="chip text-[#ffb84d]"><Lock size={11} />1 credit</span> : <span className="chip text-[#c6ff3d]"><Gift size={11} />Free</span>}<span className="chip font-mono text-[#35e8ff]">+{s.impact} pts</span></span>
                    <span className="muted mt-1 block text-xs">Affects: {s.target}</span>
                  </span>
                </button>
                <button className={cn("btn", !s.paid && "btn-primary")} disabled={working || (s.paid && credits < 1)} onClick={() => applyOne(s)}>{busy === s.id ? <Loader2 size={15} className="animate-spin" /> : s.paid ? <Crown size={15} /> : <Sparkles size={15} />}{s.paid && credits < 1 ? "Needs credit" : "Apply"}</button>
              </div>
              {isOpen && <div className="border-t border-white/10 bg-white/[.02] px-4 pb-4 pl-11 pt-3 text-sm">
                {s.paid
                  ? <div className="flex items-start gap-2"><Lock size={15} className="mt-0.5 shrink-0 text-[#ffb84d]" /><p className="muted">The exact rewrite is unlocked when you apply this improvement (1 credit). Right after, you will see precisely what changed, before and after. If the AI cannot produce a reliable result, your credit is returned automatically.</p></div>
                  : <><p className="font-semibold">What this will do</p>
                    <ul className="muted mt-1 list-disc space-y-1 pl-5">{s.detail?.map((x) => <li key={x}>{x}</li>)}</ul>
                    {s.example && <><p className="mt-3 text-xs font-semibold text-[#35e8ff]">Example from your resume</p><Change c={s.example} /></>}</>}
              </div>}
            </li>); })}
          {!shown.length && <Card className="text-center"><p className="muted text-sm">{filter === "all" ? "No more suggestions — your resume looks strong." : "Nothing in this group."}</p></Card>}
        </ul>
        {credits < 1 && paidOpen.length > 0 && <Card className="flex flex-wrap items-center justify-between gap-3 !border-[#ffb84d]/30"><div><b>Unlock premium rewrites</b><p className="muted text-sm">Credits are valid for a year, with no subscription.</p></div><button className="btn btn-primary" onClick={() => go("billing")}>Get credits <ArrowRight size={15} /></button></Card>}

        {d.applied.length > 0 && <Card>
          <h3 className="flex items-center gap-2 font-bold"><Check size={16} className="text-[#c6ff3d]" />Applied improvements ({d.applied.length})</h3>
          <ul className="mt-3 space-y-2">{d.applied.map((a) => (
            <li key={a.id} className="rounded-xl border border-white/10 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><b className="text-sm">{a.title}</b><span className="flex gap-2">{a.paid ? <span className="chip text-[#ffb84d]"><Crown size={11} />Premium</span> : <span className="chip text-[#c6ff3d]">Free</span>}<span className="chip font-mono text-[#c6ff3d]">{a.gain > 0 ? `+${a.gain}` : "0"} pts</span></span></div>
              {a.summary.map((x) => <p key={x} className="muted mt-1 text-xs">{x}</p>)}
              {a.changes.map((c, i) => <Change key={i} c={c} />)}
            </li>))}</ul>
        </Card>}

        {d.tips.length > 0 && <Card>
          <h3 className="flex items-center gap-2 font-bold"><Lightbulb size={16} className="text-[#ffd37d]" />Only you can fix these</h3>
          <p className="muted mt-1 text-xs">We never invent personal facts, so these need your input (use the AI Resume Builder to edit).</p>
          <ul className="mt-3 space-y-2 text-sm">{d.tips.map((t) => <li key={t} className="flex gap-2"><span className="text-[#ffd37d]">•</span><span className="muted">{t}</span></li>)}</ul>
        </Card>}
      </div>

      <div className="space-y-3 xl:sticky xl:top-4 xl:self-start">
        <div className="flex flex-wrap items-center gap-2">
          <button className="btn btn-primary" disabled={working} onClick={() => download("pdf")}>{busy === "pdf" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}Download PDF{(me?.free_dl ?? 0) > 0 && " (free)"}</button>
          <button className="btn" disabled={working} onClick={() => download("docx")}>{busy === "docx" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}DOCX</button>
          <button className="btn" disabled={working} onClick={openBuilder}><PenTool size={15} />Edit in Builder</button>
        </div>
        <div className="flex flex-wrap items-center gap-2"><span className="muted text-xs">Template</span><select className="input !w-auto !py-1.5 text-sm" value={template} onChange={(e) => setTemplate(e.target.value)} aria-label="Template">{tpls.data?.map((t) => <option key={t.id} value={t.id}>{t.name}{t.locked ? " (Pro)" : ""}</option>)}</select>{tpls.data?.find((t) => t.id === template)?.locked && <span className="text-xs text-[#ffd37d]">Pro template — preview free, export needs Professional</span>}</div>
        <div className="overflow-auto rounded-2xl border border-white/10 shadow-2xl" style={{ maxHeight: "78vh" }}><FitPreview data={d.content} template={template} /></div>
      </div>
    </div>}
    {d && !d.suggestions.length && <div className="mt-5"><button className="btn btn-primary" onClick={() => go("radar", { resume: rid })}>Find matching jobs <ArrowRight size={16} /></button></div>}
  </>);
}
