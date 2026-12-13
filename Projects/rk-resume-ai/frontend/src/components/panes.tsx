"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowRight, Copy, Download, FileText, Minus, Plus, Rocket, ShieldCheck, Sparkles, Trash2, Upload } from "lucide-react";
import { api, config, saveFile } from "@/lib/api";
import { setToken, signOut } from "@/lib/session";
import { PRICES, money } from "@/lib/geo";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { AgentProgress, Card, CreditTag, Empty, Modal, ScoreRing, Skeleton, Title, useLoad, useStreamJob } from "./ui";
import { ImprovePanel } from "./improver";

const ATS_STEPS = ["Reading your resume", "Checking structure & contact details", "Checking keywords & wording", "Writing your advice", "Preparing your report"];
const CATS: Record<string, string> = { parsing: "Readability", structure: "Sections", completeness: "Completeness", keywords: "Content & keywords", clarity: "Clarity" };
const SEV: Record<string, string> = { high: "text-[#ff8c8c] border-[#ff8c8c]/40", medium: "text-[#ffd37d] border-[#ffd37d]/40", low: "text-[#7dffb0] border-[#7dffb0]/40" };

/* ================================================================= ATS report */
function RecCard({ r }: { r: any }) {
  const { notify } = useApp();
  return (
    <Card className="glow-card">
      <div className="flex items-center justify-between gap-2"><b>{r.area}</b><span className={cn("chip uppercase", SEV[r.severity])}>{r.severity}</span></div>
      <p className="mt-2 text-sm">{r.issue}</p>
      <p className="muted mt-1 text-xs">{r.why}</p>
      <p className="mt-2 text-sm"><span className="font-semibold text-[#35e8ff]">Fix: </span>{r.how}</p>
      {r.suggested_wording && <div className="mt-3 rounded-xl border border-white/10 bg-white/5 p-3 text-sm"><div className="flex items-start justify-between gap-2"><span>{r.suggested_wording}</span><button aria-label="Copy" className="shrink-0 opacity-70 hover:opacity-100" onClick={() => { navigator.clipboard.writeText(r.suggested_wording); notify("Copied"); }}><Copy size={14} /></button></div></div>}
    </Card>
  );
}

export function AtsReport({ a }: { a: any }) {
  const { guard } = useApp();
  const cats = Object.entries<any>(a.report?.categories || {});
  const recs: any[] = a.advice?.recommendations || [];
  return (
    <div className="space-y-5">
      <Card className="hud">
        <div className="flex flex-wrap items-center gap-6">
          <ScoreRing score={a.score} size={132} />
          <div className="min-w-[240px] flex-1 space-y-2.5">
            {cats.map(([k, v]) => (
              <div key={k}>
                <div className="flex justify-between text-xs"><span className="font-semibold">{v.label || CATS[k] || k}</span><span className="font-mono">{v.score}/{v.max}</span></div>
                <div className="bar !h-2"><i style={{ width: `${(v.score / v.max) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2 text-xs">
          <span className="chip">{a.report?.mode === "job_specific" ? "Job-specific score" : "General score"}</span>
          {a.ai === false && <span className="chip text-[#ffd37d]">Instant review — upgrade for the deeper AI review</span>}
          {a.advice?.strengths?.slice(0, 3).map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}
        </div>
      </Card>

      {a.report?.missing_sections?.length > 0 && <Card><h3 className="font-semibold">Missing sections</h3><div className="mt-2 flex flex-wrap gap-2">{a.report.missing_sections.map((s: string) => <span key={s} className="chip capitalize">{s}</span>)}</div></Card>}
      {a.report?.formatting_issues?.length > 0 && <Card><h3 className="font-semibold">Formatting notes</h3><ul className="muted mt-2 list-disc space-y-1 pl-5 text-sm">{a.report.formatting_issues.map((s: string) => <li key={s}>{s}</li>)}</ul></Card>}

      <div className="grid gap-4 lg:grid-cols-2">
        {recs.slice(0, 4).map((r, i) => <RecCard key={i} r={r} />)}
      </div>
      {recs.length > 4 && <details className="glass p-4"><summary className="cursor-pointer text-sm font-semibold">Show {recs.length - 4} more recommendations</summary><div className="mt-4 grid gap-4 lg:grid-cols-2">{recs.slice(4).map((r, i) => <RecCard key={i} r={r} />)}</div></details>}
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn" onClick={async () => { try { const d = await api(`/analyses/${a.id}/report`, { method: "POST" }); saveFile(d.url, d.filename); } catch (e) { guard(e); } }}><Download size={15} />Download PDF report</button>
        <p className="muted text-xs">{a.report?.disclaimer}</p>
      </div>
    </div>
  );
}

/* ================================================================= Resume Lab: upload → automatic ATS */
export function Resumes() {
  const { me, guard, notify, go } = useApp();
  const list = useLoad<any[]>("/resumes");
  const analyses = useLoad<any[]>("/analyses");
  const job = useStreamJob();
  const [uploading, setUploading] = useState("");
  const [report, setReport] = useState<any>(null);
  const [active, setActive] = useState<any>(null);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const bestScore = (id: string) => analyses.data?.find((a) => a.resume_id === id && a.kind !== "job")?.score;

  const analyze = useCallback(async (r: any) => {
    setActive(r); setReport(null);
    const res = await job.run("/jobs/ats", { resume_id: r.id });
    if (res) { setReport(await api(`/analyses/${res.analysis_id}`)); analyses.reload(); }
  }, [job]); // eslint-disable-line

  async function upload(f?: File | null) {
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { notify("Files can be up to 5 MB."); return; }
    setUploading(f.name); setReport(null);
    try {
      const fd = new FormData(); fd.append("file", f);
      const r = await api("/resumes", { method: "POST", body: fd });
      list.reload();
      setUploading("");
      await analyze(r); // automatic ATS check right after upload
    } catch (e) { guard(e); setUploading(""); }
  }

  async function open(r: any) {
    setActive(r); setReport(null);
    const latest = analyses.data?.find((a) => a.resume_id === r.id && a.kind !== "job");
    if (latest) setReport(await api(`/analyses/${latest.id}`));
    else await analyze(r);
  }

  const busy = !!uploading || job.running;
  const atsTag = (me?.tier ?? 0) >= 1 ? <CreditTag className="ml-1" /> : (me?.free_ats_remaining ?? 0) > 0 ? <CreditTag free={`AI-reviewed check — ${me.free_ats_remaining} free left`} className="ml-1" /> : <CreditTag free="Instant rule-based review — always free" className="ml-1" />;
  return (<>
    <Title sub="Upload your resume (PDF or Word). We read every page and give you an ATS score out of 100 with a clear list of fixes. The score is the same whether you upload PDF or DOCX — only the content counts." right={<span className="flex items-center gap-2 text-xs"><span className="muted">Cost:</span>{atsTag}</span>}>ATS Resume Checker</Title>
    <div
      className={cn("dropzone glass cursor-pointer rounded-3xl p-8 text-center md:p-12", over && "over")}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); if (!busy) upload(e.dataTransfer.files?.[0]); }}
      onClick={() => !busy && input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && !busy && input.current?.click()}>
      <div className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] text-[#04110a] shadow-[0_0_40px_-6px_rgba(53,232,255,.8)]"><Upload size={28} /></div>
      <h2 className="mt-4 text-xl font-bold">Drag &amp; drop your resume here</h2>
      <p className="muted mt-1 text-sm">PDF, DOCX, PNG or JPG · up to 5 MB · photos of resumes are read automatically</p>
      <button className="btn btn-primary mt-5" disabled={busy} onClick={(e) => { e.stopPropagation(); input.current?.click(); }}>{busy ? "Working…" : "Choose file"}</button>
      <input ref={input} type="file" hidden accept=".pdf,.docx,.png,.jpg,.jpeg" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
    </div>

    {uploading && <div className="mt-5"><AgentProgress pct={9} label={`Uploading and reading ${uploading}…`} steps={["Uploading file", "Reading every page", "Detecting sections"]} title="Reading your resume" /></div>}
    {!uploading && job.running && <div className="mt-5"><AgentProgress pct={job.pct} label={job.label} steps={ATS_STEPS} title="Checking your resume" /></div>}
    {report && !job.running && <div className="mt-6"><div className="mb-3 flex items-center gap-2"><span className="chip text-[#c6ff3d]">✓ Check complete</span><b className="truncate">{active?.filename}</b></div><AtsReport a={report} />
      <div className="mt-5 grid gap-3 sm:grid-cols-[1fr_auto]"><button className="glass glow-card flex items-center justify-between gap-4 p-5 text-left !border-[#c6ff3d]/40" onClick={() => go("improver", { resume: active?.id })}><span><b className="text-lg neon">Improve my resume →</b><span className="muted mt-1 block text-sm">See exactly what to fix, apply each improvement in one click and download the upgraded resume.</span></span><Sparkles className="shrink-0 text-[#c6ff3d]" /></button>
        <div className="flex flex-wrap items-center gap-2"><button className="btn" onClick={() => go("ats", { resume: active?.id })}>Match to a job</button><button className="btn" onClick={() => go("interview", { resume: active?.id })}>Interview prep</button><button className="btn" onClick={() => go("radar", { resume: active?.id })}>Find jobs</button></div></div></div>}

    <h2 className="mb-3 mt-10 text-lg font-bold">Your resumes</h2>
    <div className="space-y-3">{list.loading ? <Skeleton /> : list.data?.length ? list.data.map((r) => (
      <Card key={r.id} className="glow-card flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3"><div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-white/5"><FileText size={20} /></div><div className="min-w-0"><b className="block truncate">{r.filename}</b><div className="muted text-xs">{r.pages} pages · {r.words} words · {r.sections.slice(0, 4).join(", ")}</div></div></div>
        <div className="flex items-center gap-2">{bestScore(r.id) !== undefined && <span className="chip font-mono text-[#c6ff3d]">ATS {bestScore(r.id)}</span>}
          <button className="btn" disabled={busy} onClick={() => open(r)}>{bestScore(r.id) !== undefined ? "View report" : "Analyze"}</button>
          <button className="btn" disabled={busy} onClick={() => analyze(r)} title="Run a fresh analysis">Re-run {atsTag}</button>
          <button className="btn" aria-label="Delete" onClick={async () => { if (confirm("Delete this resume and its reports?")) { await api(`/resumes/${r.id}`, { method: "DELETE" }); if (active?.id === r.id) { setActive(null); setReport(null); } list.reload(); analyses.reload(); } }}><Trash2 size={14} /></button></div>
      </Card>)) : <Empty text="No resumes yet — drop one above to get your instant ATS analysis." />}</div>
  </>);
}

/* ================================================================= ATS analyzer (job-specific) */
export function ResumePicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { data } = useLoad<any[]>("/resumes");
  useEffect(() => { if (data?.length && (!value || !data.some((r) => r.id === value))) onChange(data[0].id); }, [data]); // eslint-disable-line -- also replaces a remembered resume that was deleted
  if (!data) return <div className="skeleton h-11" />;
  if (!data.length) return <p className="muted text-sm">Upload a resume first in the ATS Resume Checker.</p>;
  return <select className="input" value={value} onChange={(e) => onChange(e.target.value)} aria-label="Resume">{data.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}</select>;
}

export function Analyzer() {
  const { me, go: nav, nav: route } = useApp();
  const [rid, setRid] = useState<string>(route.arg?.resume || ""); const [jd, setJd] = useState(""); const [title, setTitle] = useState("");
  const [res, setRes] = useState<any>(null);
  const [live, setLive] = useState<number | null>(null);
  const job = useStreamJob();
  const history = useLoad<any[]>("/analyses");
  const paid = (me?.tier ?? 0) >= 1;
  const ready = !!rid && (title.trim().length >= 2 || jd.trim().length >= 40);
  const past = (history.data || []).filter((a) => a.kind === "job" && a.resume_id === rid);
  async function open(id: string) { setRes(null); setLive(null); try { setRes(await api(`/analyses/${id}`)); } catch { /* handled by toast */ } }
  async function run() {
    setRes(null); setLive(null);
    const r = await job.run("/jobs/ats", { resume_id: rid, job_description: jd.trim(), job_title: title.trim() });
    if (r) { await open(r.analysis_id); history.reload(); }
  }
  useEffect(() => { setRes(null); setLive(null); }, [rid]);
  const general = res?.report?.general_score;
  const onChange = useCallback((v: any) => setLive(v.score), []);
  return (<>
    <Title sub="Check how well your resume matches ONE specific job. You get a job match score, the skills the job asks for, and job-specific improvements you can apply right here. This is separate from your general ATS score.">Job Match Checker</Title>
    <Card className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        <div><span className="muted text-xs">Resume</span><ResumePicker value={rid} onChange={setRid} /></div>
        <label className="block"><span className="muted text-xs">Job title</span><input className="input mt-1" placeholder="e.g. Automation Test Engineer" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} /></label>
      </div>
      <label className="block"><span className="muted text-xs">Job description (recommended — paste the full posting for the most accurate result)</span><textarea className="input mt-1 min-h-32" placeholder="Paste the job description here" value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} /></label>
      {jd.trim().length > 0 && jd.trim().length < 40 && <p className="text-xs text-[#ffd37d]">That description is very short, so we will mainly use the job title. Paste the full posting for a precise match.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn btn-primary" disabled={!ready || job.running || !paid} onClick={run}><Rocket size={16} />Check job match</button>
        {paid ? <CreditTag /> : <span className="muted text-xs">Available on paid plans. <button className="text-[#35e8ff]" onClick={() => nav("billing")}>See plans</button></span>}
        {!ready && <span className="muted text-xs">Enter a job title or paste a description to continue.</span>}
      </div>
      {past.length > 0 && <div className="flex flex-wrap items-center gap-2 border-t border-white/10 pt-3"><span className="muted text-xs">Your earlier job checks:</span>{past.slice(0, 8).map((a) => <button key={a.id} className={cn("chip cursor-pointer", res?.id === a.id && "!border-[#35e8ff] text-[#35e8ff]")} onClick={() => open(a.id)}>{a.job_title || "Job"} <span className="font-mono">{a.score}</span></button>)}</div>}
    </Card>
    {job.running && <div className="mt-5"><AgentProgress pct={job.pct} label={job.label} steps={["Reading your resume", "Understanding the job", "Matching skills & keywords", "Writing your advice", "Preparing your report"]} title="Checking your job match" /></div>}
    {res && !job.running && <div className="mt-6 space-y-5">
      <Card className="hud flex flex-wrap items-center gap-6">
        <ScoreRing score={live ?? res.score} size={110} label="job match" />
        <div className="min-w-[220px] flex-1">
          <b className="text-lg">Match for {res.report?.job_title || title || "this job"}</b>
          <p className="muted mt-1 text-sm">Job match score when checked: <b className="text-white">{res.score}</b>{live !== null && live !== res.score && <> · now <b className="text-[#c6ff3d]">{live}</b> after your improvements</>}.{general !== undefined && <> Your general ATS score is <b className="text-white">{general}</b> — the difference comes from how well your resume covers this job&apos;s skills.</>}</p>
        </div>
      </Card>
      <ImprovePanel key={res.id} rid={rid} analysisId={res.id} onChange={onChange} />
      <details className="glass p-4"><summary className="cursor-pointer text-sm font-semibold">Detailed report and written advice</summary><div className="mt-4"><AtsReport a={res} /></div></details>
    </div>}
  </>);
}

/* ================================================================= Optimizer */
export function Optimizer() {
  const { guard, notify } = useApp();
  const [rid, setRid] = useState(""); const [jd, setJd] = useState(""); const [title, setTitle] = useState(""); const [ver, setVer] = useState<any>(null);
  const [accepted, setAccepted] = useState<Record<string, boolean>>({}); const [edits, setEdits] = useState<Record<string, string>>({});
  const job = useStreamJob();
  async function go() { setVer(null); const r = await job.run("/jobs/optimize", { resume_id: rid, job_description: jd, job_title: title }); if (r) { const v = await api(`/versions/${r.version_id}`); setVer({ ...v, questions: r.questions }); setAccepted({}); setEdits({}); } }
  const changes: any[] = ver?.review?.changes || [];
  async function apply() { try { const ids = Object.keys(accepted).filter((k) => accepted[k]); const f = await api(`/versions/${ver.id}/apply`, { method: "POST", json: { accepted: ids, edits } }); notify(`Saved "${f.title}" — open it in the Resume Builder`); setVer(null); } catch (e) { guard(e); } }
  return (<>
    <Title sub="Premium AI rewrites your bullets. You approve every change — nothing is invented.">Resume Optimizer</Title>
    <Card className="space-y-3"><ResumePicker value={rid} onChange={setRid} /><input className="input" placeholder="Target job title (optional)" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} />
      <textarea className="input min-h-24" placeholder="Optional: paste the job description to tailor the rewrite" value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} />
      <button className="btn btn-primary" disabled={!rid || job.running} onClick={go}><Sparkles size={16} />Optimize (1 credit)</button></Card>
    {job.running && <div className="mt-5"><AgentProgress pct={job.pct} label={job.label} steps={["Reading your resume", "Structuring your resume", "Premium rewriting", "Truth-checking every number", "Preparing the comparison"]} title="Optimizing" /></div>}
    {ver?.questions?.length > 0 && <Card className="mt-6"><h2 className="font-semibold">The AI needs your input</h2><ul className="muted mt-2 list-disc pl-5 text-sm">{ver.questions.map((q: string, i: number) => <li key={i}>{q}</li>)}</ul></Card>}
    {changes.map((c) => (
      <Card key={c.id} className="mt-4"><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><b>{c.section || c.id}</b>
        <div className="flex gap-2"><button className={cn("btn", accepted[c.id] && "!border-[#c6ff3d] text-[#c6ff3d]")} onClick={() => setAccepted({ ...accepted, [c.id]: true })}>Accept</button><button className={cn("btn", accepted[c.id] === false && "!border-[#ff8c8c] text-[#ff8c8c]")} onClick={() => setAccepted({ ...accepted, [c.id]: false })}>Reject</button></div></div>
        <div className="grid gap-3 md:grid-cols-2"><div><div className="muted mb-1 text-xs">Original</div><p className="whitespace-pre-wrap rounded-xl bg-white/5 p-3 text-sm">{c.original || "—"}</p></div>
          <div><div className="mb-1 text-xs text-[#35e8ff]">Optimized (editable)</div><textarea className="input min-h-24 text-sm" defaultValue={c.optimized} onChange={(e) => setEdits({ ...edits, [c.id]: e.target.value })} /></div></div></Card>))}
    {changes.length > 0 && <button className="btn btn-primary mt-4" onClick={apply}>Apply accepted changes</button>}
  </>);
}

/* ================================================================= Billing (multi-currency) */
declare global { interface Window { Razorpay?: any } }
function loadRazorpay(): Promise<boolean> {
  return new Promise((ok) => { if (window.Razorpay) return ok(true); const s = document.createElement("script"); s.src = "https://checkout.razorpay.com/v1/checkout.js"; s.onload = () => ok(true); s.onerror = () => ok(false); document.body.appendChild(s); });
}

export function Billing() {
  const { me, refresh, guard, notify, currency } = useApp();
  const plans = useLoad<any>("/plans"); const bill = useLoad<any>("/billing");
  const [busyPlan, setBusyPlan] = useState("");
  async function buy(planId: string) {
    setBusyPlan(planId);
    try {
      if (!(await loadRazorpay())) throw new Error("Could not load the payment window.");
      const o = await api("/create-order", { method: "POST", json: { plan_id: planId, currency } });
      if (o.test_mode) { notify(`${o.credits} credits added to your test account`); await refresh(); bill.reload(); setBusyPlan(""); return; }
      const rz = new window.Razorpay({ key: o.key_id || config.razorpayKey, order_id: o.order_id, amount: o.amount, currency: o.currency, name: "ResumeNova AI", description: `${o.plan?.name} credits`,
        prefill: { email: me?.email, name: me?.name }, theme: { color: "#35e8ff" }, modal: { ondismiss: () => { setBusyPlan(""); notify("Payment cancelled. You have not been charged."); } },
        handler: async (r: any) => { try { const v = await api("/verify-payment", { method: "POST", json: { razorpay_order_id: r.razorpay_order_id, razorpay_payment_id: r.razorpay_payment_id, razorpay_signature: r.razorpay_signature } }); notify(v.status === "paid" ? "Payment verified. Credits added!" : "Payment is processing. Credits will appear shortly."); await refresh(); bill.reload(); } catch (e) { guard(e); } finally { setBusyPlan(""); } } });
      rz.on("payment.failed", (r: any) => { setBusyPlan(""); notify(r?.error?.description || "Payment failed. You have not been charged."); });
      rz.open();
    } catch (e) { setBusyPlan(""); guard(e); }
  }
  return (<>
    <Title sub={`Prices shown in ${currency} for your country — change it from the top-right picker. Cards, UPI, net banking and wallets are supported. One-time payments, no subscription.`}>Plans &amp; Credits</Title>
    <Card className="mb-6"><div className="flex flex-wrap items-center gap-8"><div><div className="muted text-sm">Plan</div><b className="capitalize">{me?.plan}</b></div><div><div className="muted text-sm">Credits</div><b className="text-2xl text-[#c6ff3d]">{me?.credits ?? 0}</b></div><div><div className="muted text-sm">Valid until</div><b>{me?.credits_expire_at ? new Date(me.credits_expire_at).toLocaleDateString() : "—"}</b></div><div><div className="muted text-sm">Free job applies left</div><b>{me?.free_applies ?? 0}</b></div>{(me?.tier ?? 0) === 0 && <p className="ml-auto max-w-sm text-sm text-[#ffd37d]">You are on the Free plan. One small pack unlocks AI rewrites, job match checks, fit checks and all premium templates.</p>}</div></Card>
    {plans.loading ? <Skeleton /> : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{plans.data?.plans?.filter((p: any) => p.price_inr > 0).map((p: any) => {
      const price = PRICES[p.id]?.[currency] ?? p.prices?.[currency] ?? 0;
      const popular = p.id === "professional";
      const base = (PRICES.starter?.[currency] ?? 0) / 5;
      const save = base ? Math.round(100 - (100 * price) / p.credits / base) : 0;
      return (
      <Card key={p.id} className={cn("glow-card relative flex flex-col", popular && "hud !border-[#c6ff3d]/50")}>
        {popular && <span className="absolute -top-3 left-5 rounded-full bg-gradient-to-r from-[#c6ff3d] to-[#35e8ff] px-3 py-0.5 text-[11px] font-bold text-[#04110a]">MOST POPULAR</span>}
        <div className="flex items-center justify-between"><h3 className="font-bold">{p.name}</h3>{save > 0 && <span className="chip !py-0.5 text-[11px] text-[#c6ff3d]">Save {save}%</span>}</div>
        <div className="mt-1 text-4xl font-extrabold">{money(price, currency)}</div>
        <div className="muted text-sm">{p.credits} credits · {money(Math.round((price / p.credits) * 100) / 100, currency)} per credit · valid 365 days</div>
        <ul className="mt-3 flex-1 space-y-1.5 text-sm">{p.features.map((f: string) => <li key={f} className="flex gap-2"><span className="text-[#c6ff3d]">✓</span><span className="text-white/85">{f}</span></li>)}</ul>
        <button className="btn btn-primary mt-4 w-full" disabled={!plans.data.payments_enabled || !!busyPlan} onClick={() => buy(p.id)}>{busyPlan === p.id ? "Opening checkout…" : plans.data.payments_enabled ? `Get ${p.credits} credits` : "Payments not enabled"}</button></Card>); })}</div>}
    <Card className="mt-6"><h2 className="font-semibold">What a credit gets you</h2>
      <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">{[["AI-reviewed ATS check", "1 credit"], ["Job Match Checker", "1 credit"], ["AI fit check on a live job", "1 credit"], ["AI rewrite in the Resume Improver", "1 credit"], ["Naukri profile, created or refreshed", "1 credit"], ["5 more job applies", "1 credit"], ["Signature resume templates (first download)", "2–3 credits"], ["Free Improver fixes, instant ATS score, adding skills", "Free"]].map(([a, c]) => <div key={a} className="flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/[.03] px-3 py-2"><span>{a}</span><span className={cn("chip shrink-0 whitespace-nowrap !py-0.5 font-mono text-[11px]", c === "Free" ? "text-[#c6ff3d]" : "text-[#ffb84d]")}>{c}</span></div>)}</div>
      <p className="muted mt-3 text-xs">{plans.data?.policy} If an AI action fails, its credit is returned automatically.</p></Card>
    <Card className="mt-6"><h2 className="font-semibold">Credit history</h2>{bill.data?.transactions?.length ? <div className="mt-2 max-h-80 overflow-auto"><table className="w-full text-sm"><tbody>{bill.data.transactions.map((l: any) => <tr key={l.id} className="border-t border-white/10"><td className="muted py-1.5 pr-3 font-mono text-xs">{new Date(l.at).toLocaleString()}</td><td>{l.label}</td><td className={cn("text-right font-mono", l.change > 0 ? "text-[#c6ff3d]" : "text-[#ffb84d]")}>{l.change > 0 ? `+${l.change}` : l.change}</td><td className="muted pl-3 text-right font-mono text-xs">bal {l.balance_after}</td></tr>)}</tbody></table></div> : <p className="muted mt-2 text-sm">No credit activity yet.</p>}</Card>
    <Card className="mt-6"><h2 className="font-semibold">Payment history</h2>{bill.data?.payments?.length ? <table className="mt-2 w-full text-sm"><tbody>{bill.data.payments.map((p: any) => <tr key={p.id} className="border-t border-white/10"><td className="muted py-1.5">{new Date(p.created_at).toLocaleDateString()}</td><td className="capitalize">{p.plan}</td><td>{money(p.amount_inr, p.currency)}</td><td className="capitalize">{p.status}</td></tr>)}</tbody></table> : <p className="muted mt-2 text-sm">No payments yet.</p>}</Card>
  </>);
}

/* ================================================================= Settings */
export function SettingsPane() {
  const { me, guard, notify, refresh } = useApp();
  const [name, setName] = useState(me?.name || ""); const [pw, setPw] = useState("");
  const [cur, setCur] = useState(""); const [code, setCode] = useState("");
  const danger = async (path: string, label: string) => { if (!confirm(`${label}? This cannot be undone.`)) return; try { await api(path, { method: "DELETE" }); notify("Done"); if (path === "/account") { signOut(); window.location.href = "/"; } } catch (e) { guard(e); } };
  return (<>
    <Title>Settings</Title>
    <Card className="space-y-3"><h2 className="font-semibold">Profile</h2><input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Full name" /><button className="btn btn-primary" onClick={async () => { try { await api("/me", { method: "PATCH", json: { full_name: name } }); notify("Saved"); refresh(); } catch (e) { guard(e); } }}>Save profile</button></Card>
    <Card className="mt-4 space-y-3"><h2 className="font-semibold">Password and recovery</h2>
      <input className="input" type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} placeholder="Current password" />
      <input className="input" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="New password (min 8 chars, with a letter and a number)" />
      <div className="flex flex-wrap gap-2"><button className="btn" disabled={pw.length < 8 || !cur} onClick={async () => { try { const r = await api("/auth/password", { method: "POST", json: { current_password: cur, new_password: pw } }); setToken(r.token); setCode(r.recovery_code); notify("Password updated"); setPw(""); setCur(""); } catch (e) { guard(e); } }}>Update password</button>
      <button className="btn" disabled={!cur} onClick={async () => { try { const r = await api("/auth/recovery-code", { method: "POST", json: { password: cur } }); setCode(r.recovery_code); setCur(""); notify("New recovery code created"); } catch (e) { guard(e); } }}>Create a new recovery code</button>
      <button className="btn" onClick={async () => { try { await api("/auth/logout-all", { method: "POST" }); } catch { /* signing out here still works */ } signOut(); window.location.href = "/login/"; }}>Sign out of all devices</button></div>
      {code && <p className="rounded-xl border border-[#c6ff3d]/40 bg-[#c6ff3d]/10 p-3 text-sm">Your recovery code (shown once, keep it safe): <b className="select-all font-mono text-[#c6ff3d]">{code}</b></p>}
      <p className="muted text-xs">If you forget your password, use Forgot password with your recovery code. Without email, the site owner can also reset it for you.</p></Card>
    <Card className="mt-4 space-y-3"><h2 className="font-semibold">Your data</h2><div className="flex flex-wrap gap-2"><button className="btn" onClick={async () => { try { const d = await api("/account/export"); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); a.download = "resumenova-ai-export.json"; a.click(); } catch (e) { guard(e); } }}>Export my data</button>
      <button className="btn text-red-600" onClick={() => danger("/account/resumes", "Delete all resumes")}>Delete all resumes</button><button className="btn text-red-600" onClick={() => danger("/account", "Delete your account")}>Delete account</button></div></Card>
  </>);
}

/* ================================================================= Admin */
const when = (s?: string) => (s ? new Date(s).toLocaleString() : "—");

function AdminUser({ id, onBack, onChanged }: { id: string; onBack: () => void; onChanged: () => void }) {
  const { notify, guard } = useApp();
  const u = useLoad<any>(`/admin/users/${id}`);
  const [amount, setAmount] = useState(5); const [reason, setReason] = useState("");
  const [edit, setEdit] = useState<any>(null);
  const [text, setText] = useState<{ name: string; text: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [newPw, setNewPw] = useState(""); const [newCode, setNewCode] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const p = u.data?.profile;
  useEffect(() => { if (p) setEdit({ tier: p.tier, free_ats: p.free_ats, free_applies: p.free_applies, free_ai: p.free_ai, free_dl: p.free_dl }); }, [p?.id, p?.tier, p?.free_ats, p?.free_applies, p?.free_ai, p?.free_dl]); // eslint-disable-line
  const done = (msg: string) => { notify(msg); u.reload(); onChanged(); };
  async function credit(sign: 1 | -1) {
    const n = Math.abs(Math.trunc(amount)); if (!n) return;
    if (sign < 0 && !confirm(`Remove ${n} credits from ${p.email}?`)) return;
    setBusy("credits");
    try { const r = await api(`/admin/users/${id}/credits`, { method: "POST", json: { change: sign * n, reason } }); done(`Credits now ${r.credits}`); setReason(""); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function resetPw() { if (!confirm(`Set a new password for ${p.email}? They will be signed out everywhere.`)) return; setBusy("pw"); try { const r = await api(`/admin/users/${id}/reset-password`, { method: "POST", json: { new_password: newPw } }); setNewCode(r.recovery_code); setNewPw(""); notify("Password reset"); } catch (e) { guard(e); } finally { setBusy(""); } }
  async function saveEdit() { setBusy("edit"); try { await api(`/admin/users/${id}`, { method: "PATCH", json: edit }); done("User updated"); } catch (e) { guard(e); } finally { setBusy(""); } }
  async function del(table: string, rid: string, label: string) { if (!confirm(`Delete this ${label}? This cannot be undone.`)) return; try { await api(`/admin/records/${table}/${encodeURIComponent(rid)}?user=${encodeURIComponent(id)}`, { method: "DELETE" }); done(`${label[0].toUpperCase() + label.slice(1)} deleted`); } catch (e) { guard(e); } }
  async function delUser() { if (!confirm(`Delete ${p.email} and ALL their data? This cannot be undone.`)) return; try { await api(`/admin/users/${id}`, { method: "DELETE" }); notify("User deleted"); onChanged(); onBack(); } catch (e) { guard(e); } }
  async function upload(f?: File | null) { if (!f) return; setBusy("upload"); try { const fd = new FormData(); fd.append("file", f); await api(`/admin/users/${id}/resumes`, { method: "POST", body: fd }); done("Resume added to this user"); } catch (e) { guard(e); } finally { setBusy(""); } }
  async function read(r: any) { try { const d = await api(`/admin/users/${id}/resumes/${r.id}`); setText({ name: r.filename, text: d.text }); } catch (e) { guard(e); } }

  if (u.loading && !u.data) return <Skeleton rows={3} />;
  if (!p) return <Card><p className="muted text-sm">{u.error || "User not found."}</p><button className="btn mt-3" onClick={onBack}>Back to users</button></Card>;
  const d = u.data;
  const Row = ({ children, onDelete }: { children: React.ReactNode; onDelete?: () => void }) => <li className="flex items-center justify-between gap-3 border-t border-white/10 py-2 text-sm"><div className="min-w-0">{children}</div>{onDelete && <button className="btn !p-1.5 text-red-500" aria-label="Delete" onClick={onDelete}><Trash2 size={13} /></button>}</li>;
  const List = ({ title, items, render }: { title: string; items: any[]; render: (x: any) => React.ReactNode }) => <Card><h3 className="font-semibold">{title} <span className="muted font-mono text-xs">({items.length})</span></h3>{items.length ? <ul className="mt-2 max-h-72 overflow-auto">{items.map(render)}</ul> : <p className="muted mt-2 text-sm">None.</p>}</Card>;
  return (<>
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><button className="btn" onClick={onBack}>← All users</button><button className="btn text-red-500" onClick={delUser}><Trash2 size={14} />Delete user</button></div>
    <Card className="hud"><div className="flex flex-wrap items-center gap-6">
      <div className="min-w-[220px] flex-1"><h2 className="text-xl font-bold">{p.name || "—"}</h2><p className="muted text-sm">{p.email}</p><p className="muted mt-1 text-xs">Joined {when(p.created_at)} · Country {p.country || "—"}</p></div>
      <div><div className="muted text-xs">Plan</div><b className="capitalize">{p.plan}</b></div>
      <div><div className="muted text-xs">Credits</div><b className="text-2xl text-[#c6ff3d]">{p.credits}</b>{p.credits_expire_at && <div className="muted text-[11px]">valid until {new Date(p.credits_expire_at).toLocaleDateString()}</div>}</div>
    </div></Card>
    <div className="mt-4 grid gap-4 lg:grid-cols-2">
      <Card className="space-y-3"><h3 className="font-semibold">Add or remove credits</h3>
        <div className="flex flex-wrap items-center gap-2"><input type="number" min={1} max={10000} className="input !w-28" value={amount} onChange={(e) => setAmount(Number(e.target.value))} aria-label="Credits" /><input className="input min-w-[160px] flex-1" placeholder="Reason (shown in the user's history)" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} /></div>
        <div className="flex gap-2"><button className="btn btn-primary" disabled={busy === "credits" || amount < 1} onClick={() => credit(1)}><Plus size={14} />Add credits</button><button className="btn" disabled={busy === "credits" || amount < 1} onClick={() => credit(-1)}><Minus size={14} />Remove credits</button></div>
        <p className="muted text-xs">Credits never go below zero. Every change is recorded in the user&apos;s credit history and the audit log.</p></Card>
      <Card className="space-y-3"><h3 className="font-semibold">Reset password</h3>
        <p className="muted text-xs">For a user who forgot their password and lost their recovery code. Tell them the new password and the new recovery code below.</p>
        <div className="flex flex-wrap gap-2"><input className="input min-w-[200px] flex-1" type="text" autoComplete="off" placeholder="New password (8+ characters, letter and number)" value={newPw} onChange={(e) => setNewPw(e.target.value)} /><button className="btn" disabled={busy === "pw" || newPw.length < 8} onClick={resetPw}>Set password</button></div>
        {newCode && <p className="rounded-xl border border-[#c6ff3d]/40 bg-[#c6ff3d]/10 p-3 text-sm">New recovery code for the user: <b className="select-all font-mono text-[#c6ff3d]">{newCode}</b></p>}</Card>
      {edit && <Card className="space-y-3"><h3 className="font-semibold">Plan and free allowances</h3>
        <div className="grid grid-cols-2 gap-2 text-sm">
          <label className="col-span-2 block"><span className="muted text-xs">Plan</span><select className="input mt-1" value={edit.tier} onChange={(e) => setEdit({ ...edit, tier: Number(e.target.value) })}>{["Free", "Starter", "Professional", "Premium"].map((n, i) => <option key={n} value={i}>{n}</option>)}</select></label>
          {([["free_ats", "Free AI ATS checks"], ["free_applies", "Free job applies"], ["free_ai", "Free AI writing suggestions"], ["free_dl", "Free PDF downloads"]] as const).map(([k, l]) => <label key={k} className="block"><span className="muted text-xs">{l}</span><input type="number" min={0} className="input mt-1" value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: Number(e.target.value) })} /></label>)}
        </div>
        <button className="btn btn-primary" disabled={busy === "edit"} onClick={saveEdit}>Save changes</button></Card>}
    </div>
    <div className="mt-4 grid gap-4 lg:grid-cols-2">
      <Card><div className="flex items-center justify-between gap-2"><h3 className="font-semibold">Resumes <span className="muted font-mono text-xs">({d.resumes.length})</span></h3><button className="btn !py-1 text-xs" disabled={busy === "upload"} onClick={() => file.current?.click()}>{busy === "upload" ? "Uploading…" : <><Upload size={13} />Add resume</>}</button><input ref={file} type="file" hidden accept=".pdf,.docx,.png,.jpg,.jpeg" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} /></div>
        {d.resumes.length ? <ul className="mt-2 max-h-72 overflow-auto">{d.resumes.map((r: any) => <Row key={r.id} onDelete={() => del("resumes", r.id, "resume")}><button className="truncate text-left hover:text-[#35e8ff]" onClick={() => read(r)}><b>{r.filename}</b></button><div className="muted text-xs">{r.words} words · {when(r.created_at)}</div></Row>)}</ul> : <p className="muted mt-2 text-sm">None.</p>}</Card>
      <List title="ATS checks" items={d.analyses} render={(a) => <Row key={a.id} onDelete={() => del("analyses", a.id, "ATS check")}><b>{a.score}</b> <span className="muted text-xs">{a.mode === "job" ? `Job match — ${a.job_title}` : "General ATS"} · {when(a.created_at)}</span></Row>} />
      <List title="Saved resume drafts" items={d.drafts} render={(v) => <Row key={v.id} onDelete={() => del("versions", v.id, "draft")}><b className="truncate">{v.title}</b><div className="muted text-xs">{v.template} · {when(v.updated_at)}</div></Row>} />
      <List title="Improvement sessions" items={d.improve} render={(s) => <Row key={s.id} onDelete={() => del("improve", s.id, "improvement session")}><b>{s.applied} applied</b> <span className="muted text-xs">{s.job ? `for ${s.job}` : "general"} · {when(s.updated_at)}</span></Row>} />
      <List title="Naukri profiles" items={d.naukri} render={(n) => <Row key={n.id} onDelete={() => del("naukri", n.id, "Naukri profile")}><b>{n.name || "Profile"}</b><div className="muted truncate text-xs">{n.headline}</div></Row>} />
      <List title="Job fit checks" items={d.matches} render={(m) => <Row key={m.id} onDelete={() => del("matches", m.id, "job fit check")}><b>{m.score}%</b> <span className="muted text-xs">{m.job_title} · {when(m.created_at)}</span></Row>} />
      <List title="Payments" items={d.payments} render={(x) => <Row key={x.id}><b>{money(x.amount, x.currency || "INR")}</b> <span className="muted text-xs capitalize">{x.status} · {when(x.created_at)}</span></Row>} />
      <List title="Credit history" items={d.ledger} render={(l) => <Row key={l.id}><span className="font-mono text-xs">{l.change > 0 ? `+${l.change}` : l.change}</span> <span className="text-xs">{l.type}{l.note ? ` — ${l.note}` : ""}</span> <span className="muted text-xs">· balance {l.balance_after} · {when(l.at)}</span></Row>} />
    </div>
    <Modal open={!!text} onClose={() => setText(null)} wide><h2 className="pr-8 text-lg font-bold">{text?.name}</h2><pre className="mt-3 max-h-[70vh] overflow-auto whitespace-pre-wrap rounded-xl bg-white/5 p-4 text-xs">{text?.text}</pre></Modal>
  </>);
}

export function Admin() {
  const { notify, guard } = useApp();
  const ov = useLoad<any>("/admin/overview"); const hl = useLoad<any>("/admin/health");
  const data = useLoad<any>("/admin/data");
  const [sel, setSel] = useState("");
  const [q, setQ] = useState("");
  const reloadAll = () => { data.reload(); ov.reload(); };
  if (sel) return (<><Title sub="Everything about this user. Changes are saved immediately and recorded in the audit log.">Manage user</Title><AdminUser id={sel} onBack={() => setSel("")} onChanged={reloadAll} /></>);
  const users = (data.data?.users || []).filter((u: any) => !q || `${u.email} ${u.name}`.toLowerCase().includes(q.toLowerCase()));
  const o = ov.data || {};
  return (<><Title sub="Manage users, their credits, plans, resumes and data. Access is checked on the server; every change is recorded in the audit log.">Admin</Title>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[["Users", o.users], ["Paid users", o.paid_users], ["New this week", o.new_this_week], ["Paid payments", o.paid_payments], ["Revenue (INR)", o.revenue_inr]].map(([k, v]) => <div key={k as string} className="glass p-4"><div className="muted text-xs">{k}</div><div className="mt-1 text-2xl font-extrabold">{v ?? "—"}</div></div>)}</div>
    <Card className="mt-4"><h2 className="font-semibold">System health</h2><div className="mt-2 flex flex-wrap gap-2 text-xs">{Object.entries<any>(hl.data || {}).map(([k, v]) => <span key={k} className={cn("chip", v === true || v === "ok" ? "text-[#c6ff3d]" : v === false ? "text-[#ff8c8c]" : "")}>{k.replace(/_/g, " ")}: {String(v)}</span>)}</div></Card>
    <Card className="mt-6"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Users <span className="muted font-mono text-xs">({users.length})</span></h2><input className="input !w-64" placeholder="Search by email or name" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      {data.loading ? <Skeleton rows={1} /> : <div className="mt-2 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="muted"><tr><th className="py-1.5">Email</th><th>Name</th><th>Plan</th><th>Joined</th><th /></tr></thead><tbody>{users.map((u: any) => <tr key={u.id} className="cursor-pointer border-t border-white/10 hover:bg-white/[.04]" onClick={() => setSel(u.id)}><td className="py-2">{u.email}</td><td>{u.name}</td><td className="capitalize">{u.plan}</td><td className="muted text-xs">{new Date(u.created_at).toLocaleDateString()}</td><td className="text-right"><button className="btn !py-1 text-xs">Manage</button></td></tr>)}</tbody></table></div>}</Card>
  </>);
}

/* ================================================================= Overview */
export function Overview() {
  const { me, go } = useApp();
  const { data, loading, error, reload } = useLoad<any>("/dashboard");
  if (loading) return <div className="space-y-4"><div className="skeleton h-44" /><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-24" />)}</div></div>;
  if (error && !data) return <Card><h2 className="text-xl font-bold">We couldn&apos;t load your workspace</h2><p className="muted mt-1 text-sm">{error}</p><button className="btn btn-primary mt-4" onClick={reload}>Try again</button></Card>;
  const c = data?.counts || {};
  const first = (me?.name || "").split(" ")[0];
  const steps: [string, string, boolean, string][] = [
    ["Check your ATS score", "Upload your resume in the ATS Resume Checker — the score appears in seconds.", (c.resumes ?? 0) > 0, "resumes"],
    ["Improve your resume", "Apply the suggested fixes and watch your score rise.", (c.improved ?? 0) > 0, "improver"],
    ["Find jobs that fit", "Live openings matched to your title and skills.", (c.matches ?? 0) > 0, "radar"],
    ["Build your Naukri profile", "Photo, headline, skills and employment — ready to paste.", (c.naukri ?? 0) > 0, "naukri"],
    ["Prepare for interviews", "Personalised questions, mock interviews and instant feedback.", false, "interview"],
    ["Polish it in the Resume Builder", "Edit any section with AI help and download a clean PDF.", false, "builder"],
  ];
  const done = steps.filter((s) => s[2]).length;
  return (<div>
    <div className="glass hud relative overflow-hidden p-6 md:p-9">
      <div className="pointer-events-none absolute -right-20 -top-20 h-72 w-72 rounded-full bg-[#8b5cf6]/30 blur-[90px]" />
      <span className="chip text-xs capitalize text-[#35e8ff]">{me?.plan || "free"} plan</span>
      <h1 className="mt-3 text-3xl font-extrabold leading-tight md:text-5xl">Hi{first ? ` ${first}` : ""}!<br /><span className="neon">Let&apos;s get you shortlisted.</span></h1>
      <p className="muted mt-3 max-w-xl text-sm">{done === 0 ? "Start by checking your resume's ATS score — it is free and takes a few seconds." : `${done} of ${steps.length} steps done. Keep going!`}</p>
      <div className="mt-6 flex flex-wrap gap-3"><button className="btn btn-primary" onClick={() => go("resumes")}>ATS Resume Checker <ArrowRight size={16} /></button><button className="btn" onClick={() => go("billing")}>{(me?.credits ?? 0) > 0 ? `${me.credits} credits left` : "Get credits"}</button></div>
    </div>
    <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {[["Resumes uploaded", c.resumes ?? 0, "#35e8ff"], ["ATS checks run", c.analyses ?? 0, "#c6ff3d"], ["Job fit checks", c.matches ?? 0, "#8b5cf6"], ["Credits left", me?.credits ?? 0, "#ffb84d"]].map(([k, v, col]) => <div key={k as string} className="glass glow-card p-5"><div className="muted text-sm">{k}</div><div className="mt-1 text-4xl font-extrabold" style={{ color: col as string }}>{v}</div></div>)}
    </div>
    <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <Card>
        <div className="flex items-center justify-between"><h2 className="text-xl font-bold">Your next steps</h2><span className="font-mono text-xs">{done}/{steps.length}</span></div>
        <div className="bar mt-3"><i style={{ width: `${Math.max(4, (done / steps.length) * 100)}%` }} /></div>
        <ul className="mt-4 space-y-2">{steps.map(([t, d, ok, id], i) => (
          <li key={t}><button onClick={() => go(id)} className="flex w-full items-center gap-3 rounded-xl border border-white/10 bg-white/[.03] p-3 text-left transition hover:border-[#35e8ff]/50 hover:bg-white/[.06]">
            <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-full text-sm font-bold", ok ? "bg-[#c6ff3d] text-[#04110a]" : "border border-white/20")}>{ok ? "✓" : i + 1}</span>
            <span><b className="block">{t}</b><span className="muted text-xs">{d}</span></span></button></li>))}</ul>
      </Card>
      <div className="space-y-6">
        <Card><h2 className="text-xl font-bold">Quick actions</h2><div className="mt-3 flex flex-wrap gap-2">{[["resumes", "Check ATS score"], ["ats", "Match to a job"], ["radar", "Find jobs"], ["interview", "Interview prep"], ["builder", "Resume builder"], ["templates", "Resume templates"]].map(([id, l]) => <button key={id} className="btn" onClick={() => go(id)}>{l}</button>)}</div></Card>
        <Card><h2 className="text-xl font-bold">Recent activity</h2>{data?.recent?.length ? <ul className="mt-2 space-y-1.5 text-sm">{data.recent.map((r: any, i: number) => <li key={i} className="flex gap-2"><span className="text-[#35e8ff]">●</span><span className="muted">{r.label || r.kind}</span></li>)}</ul> : <p className="muted mt-2 text-sm">Nothing yet — your activity will appear here.</p>}</Card>
        <Card className="flex items-start gap-3"><ShieldCheck className="shrink-0 text-[#c6ff3d]" /><p className="muted text-xs">Your resumes are private to you. Export or delete everything any time from Settings.</p></Card>
      </div>
    </div>
  </div>);
}
