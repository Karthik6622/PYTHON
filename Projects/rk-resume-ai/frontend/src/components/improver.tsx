"use client";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Check, Crown, Download, Gift, Loader2, PenTool, Sparkles, Undo2, Zap } from "lucide-react";
import { ApiFailure, api, saveFile } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { ResumePicker } from "./panes";
import { AgentProgress, Card, ScoreRing, Title, useLoad, useStreamJob } from "./ui";

type Sug = { id: string; kind: string; index?: number; title: string; why: string; impact: number; paid: boolean; target: string };
const STEPS = ["Reading your resume", "Understanding your experience", "Rewriting with your facts", "Checking every claim", "Finalizing"];

export function Improver() {
  const { me, go, guard, notify, refresh, nav } = useApp();
  const tpls = useLoad<any[]>("/templates");
  const [rid, setRid] = useState<string>(nav.arg?.resume || "");
  const [jd, setJd] = useState("");
  const [plan, setPlan] = useState<{ content: any; score: number; suggestions: Sug[]; filename?: string } | null>(null);
  const [base, setBase] = useState<number | null>(null);
  const [applied, setApplied] = useState<Record<string, boolean>>({});
  const [history, setHistory] = useState<{ id: string; content: any; score: number }[]>([]);
  const [filter, setFilter] = useState<"all" | "free" | "paid">("all");
  const [template, setTemplate] = useState("classic_ats");
  const [busy, setBusy] = useState("");
  const [gain, setGain] = useState(0);
  const job = useStreamJob();

  const load = useCallback(async (content?: any) => {
    if (!rid) return;
    try {
      const p = await api("/improve/plan", { method: "POST", json: { resume_id: rid, job_description: jd, content } });
      setPlan(p); setBase((b) => (b === null ? p.score : b)); return p;
    } catch (e) { guard(e); }
  }, [rid, jd]); // eslint-disable-line
  useEffect(() => { setPlan(null); setBase(null); setApplied({}); setHistory([]); if (rid) load(); }, [rid]); // eslint-disable-line

  const credits = me?.credits ?? 0;
  const paidOpen = (plan?.suggestions || []).filter((s) => s.paid && !applied[s.id]);
  const freeOpen = (plan?.suggestions || []).filter((s) => !s.paid && !applied[s.id]);
  const potential = Math.min(100, (plan?.score || 0) + (plan?.suggestions || []).filter((s) => !applied[s.id]).reduce((a, s) => a + s.impact, 0));

  async function run(s: Sug, content: any) {
    if (s.paid) return job.run("/improve/apply", { kind: s.kind, index: s.index, content, job_description: jd });
    const r = await api("/improve/apply", { method: "POST", json: { kind: s.kind, index: s.index, content } }); await refresh(); return r;
  }
  async function applyList(list: Sug[]) {
    if (!plan || !list.length) return;
    let cur = plan.content, curScore = plan.score; const hist: typeof history = []; const done: Record<string, boolean> = {};
    setBusy(list.length === 1 ? list[0].id : "all");
    try {
      for (const s of list) {
        const r = await run(s, cur);
        if (!r?.content) break;
        hist.push({ id: s.id, content: cur, score: curScore }); done[s.id] = true; cur = r.content; curScore = r.score ?? curScore;
      }
    } catch (e) { if (e instanceof ApiFailure && e.status === 402) notify("You need a credit for this improvement"); guard(e); }
    finally { setBusy(""); }
    if (hist.length) {
      setHistory((h) => [...h, ...hist]); setApplied((a) => ({ ...a, ...done }));
      const np = await load(cur); if (np) setGain(np.score - plan.score);
      notify(hist.length > 1 ? `${hist.length} improvements applied` : "Improvement applied");
    }
  }
  const apply = (s: Sug) => applyList([s]);
  const applyAll = (list: Sug[]) => applyList(list);
  async function undo() {
    const last = history[history.length - 1]; if (!last) return;
    setHistory((h) => h.slice(0, -1)); setApplied((a) => { const n = { ...a }; delete n[last.id]; return n; });
    await load(last.content);
  }
  async function download(format: "pdf" | "docx") {
    if (!plan) return; setBusy(format);
    try {
      const v = await api("/versions", { method: "POST", json: { title: `${(plan.filename || "Resume").replace(/\.[a-z]+$/i, "")} (improved)`, template, content: plan.content } });
      const d = await api("/documents", { method: "POST", json: { version_id: v.id, format, template } });
      saveFile(d.url, d.filename); await refresh(); notify("Your improved resume is downloading");
    } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function openBuilder() {
    if (!plan) return; setBusy("builder");
    try { const v = await api("/versions", { method: "POST", json: { title: "Improved resume", template, content: plan.content } }); go("builder", { draft: v.id }); } catch (e) { guard(e); } finally { setBusy(""); }
  }

  const shown = (plan?.suggestions || []).filter((s) => filter === "all" || (filter === "free" ? !s.paid : s.paid));

  return (<>
    <Title sub="Apply improvements one by one and watch your ATS score climb. Free fixes are instant; premium rewrites use 1 credit each." right={me && <span className="chip font-mono text-[#c6ff3d]"><Zap size={12} />{credits} credits</span>}>Resume Improver</Title>

    <Card className="mb-5"><div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
      <div><span className="muted text-xs">Resume</span><ResumePicker value={rid} onChange={setRid} /></div>
      <label className="block"><span className="muted text-xs">Target job description (optional — unlocks tailoring)</span><input className="input mt-1" value={jd} onChange={(e) => setJd(e.target.value)} placeholder="Paste a job description" /></label>
      <button className="btn" disabled={!rid} onClick={() => load(plan?.content)}>Refresh</button>
    </div></Card>

    {!rid && <Card className="text-center"><p className="muted text-sm">Choose a resume to see personalised improvements.</p></Card>}
    {rid && !plan && <div className="skeleton h-64" />}

    {plan && <div className="grid gap-5 xl:grid-cols-[1.1fr_1fr]">
      <div className="space-y-4">
        <Card className="flex flex-wrap items-center gap-6">
          <ScoreRing score={plan.score} size={128} />
          <div className="min-w-[200px] flex-1">
            <div className="flex flex-wrap items-center gap-2"><b className="text-lg">Your ATS score</b>{base !== null && plan.score > base && <span className="chip text-[#c6ff3d]">+{plan.score - base} pts since you started</span>}</div>
            <p className="muted mt-1 text-sm">{potential > plan.score ? `Applying every suggestion can take you to about ${potential}/100.` : "Your resume is in great shape."}</p>
            <div className="bar mt-3"><i style={{ width: `${plan.score}%` }} /></div>
            <div className="mt-3 flex flex-wrap gap-2">
              {freeOpen.length > 1 && <button className="btn btn-primary !py-1.5 text-sm" disabled={!!busy || job.running} onClick={() => applyAll(freeOpen)}><Gift size={14} />Apply all free ({freeOpen.length})</button>}
              {paidOpen.length > 0 && <button className="btn !py-1.5 text-sm" disabled={!!busy || job.running} onClick={() => applyAll(paidOpen)}><Crown size={14} />Apply all premium · {paidOpen.length} credit{paidOpen.length > 1 ? "s" : ""}</button>}
              {history.length > 0 && <button className="btn !py-1.5 text-sm" onClick={undo}><Undo2 size={14} />Undo last</button>}
            </div>
          </div>
        </Card>

        {job.running && <AgentProgress pct={job.pct} label={job.label} steps={STEPS} title="Improving your resume" />}

        <div className="flex gap-2">{(["all", "free", "paid"] as const).map((f) => <button key={f} onClick={() => setFilter(f)} className={cn("chip cursor-pointer", filter === f && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")}>{f === "all" ? "All" : f === "free" ? "Free" : "Premium"}</button>)}</div>

        <ul className="space-y-3">
          {shown.map((s) => { const done = applied[s.id]; return (
            <li key={s.id} className={cn("glass p-4 transition", done && "opacity-60")}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2"><b>{s.title}</b>{s.paid ? <span className="chip text-[#ffb84d]"><Crown size={11} />1 credit</span> : <span className="chip text-[#c6ff3d]"><Gift size={11} />Free</span>}<span className="chip font-mono text-[#35e8ff]">+{s.impact} pts</span></div>
                  <p className="muted mt-1 text-sm">{s.why}</p><p className="muted mt-1 text-xs">Affects: {s.target}</p>
                </div>
                {done ? <span className="chip text-[#c6ff3d]"><Check size={12} />Applied</span> : <button className={cn("btn", !s.paid && "btn-primary")} disabled={!!busy || job.running} onClick={() => apply(s)}>{busy === s.id ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}Apply</button>}
              </div>
            </li>); })}
          {!shown.length && <Card className="text-center"><p className="muted text-sm">{filter === "all" ? "No more suggestions — your resume looks strong." : "Nothing in this group."}</p></Card>}
        </ul>
        {credits < 1 && paidOpen.length > 0 && <Card className="flex flex-wrap items-center justify-between gap-3 !border-[#ffb84d]/30"><div><b>Unlock premium rewrites</b><p className="muted text-sm">Credits start at a few dollars and never expire for a year.</p></div><button className="btn btn-primary" onClick={() => go("billing")}>Get credits <ArrowRight size={15} /></button></Card>}
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <button className="btn btn-primary" disabled={!!busy} onClick={() => download("pdf")}>{busy === "pdf" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}Download PDF{(me?.free_dl ?? 0) > 0 && " (free)"}</button>
          <button className="btn" disabled={!!busy} onClick={() => download("docx")}>{busy === "docx" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}DOCX</button>
          <button className="btn" disabled={!!busy} onClick={openBuilder}><PenTool size={15} />Edit in Builder</button>
        </div>
        <div className="flex flex-wrap gap-2">{tpls.data?.filter((t) => !t.locked).map((t) => <button key={t.id} className={cn("chip cursor-pointer", template === t.id && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")} onClick={() => setTemplate(t.id)}>{t.name}</button>)}</div>
        <div className="overflow-auto rounded-2xl border border-white/10 shadow-2xl" style={{ maxHeight: "78vh" }}><FitPreview data={plan.content} template={template} /></div>
        {gain > 0 && <p className="muted text-xs">Last change added {gain} points.</p>}
      </div>
    </div>}
    {plan && !plan.suggestions.length && base !== null && <div className="mt-5"><button className="btn btn-primary" onClick={() => go("radar", { resume: rid })}>Find matching jobs <ArrowRight size={16} /></button></div>}
  </>);
}
