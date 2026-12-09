"use client";
import { useMemo, useState } from "react";
import { Columns2, Crown, Eye, FilePlus2, FileText, Info, Lock, PenLine, ShieldCheck, Wand2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { Card, Modal, Skeleton, Title, useLoad } from "./ui";

/** What using a template costs this user, in words. */
export function templateCost(t: any, paid: boolean): { label: string; tip: string; tone: string } {
  if (!t?.premium) return { label: "Free", tip: "Free for everyone.", tone: "text-[#c6ff3d]" };
  if (!paid) return { label: "Paid plans", tip: "Available on any paid plan. You can preview it now; downloading needs a plan.", tone: "text-[#ffb84d]" };
  if (t.credits) return { label: `${t.credits} credits`, tip: `Signature template: ${t.credits} credits the first time you download a resume with it. Re-downloading the same resume with it is free.`, tone: "text-[#ffb84d]" };
  return { label: "Included", tip: "Included in your plan at no extra cost.", tone: "text-[#35e8ff]" };
}

/** Template dropdown shared by the Resume Builder and Resume Improver. Free users can pick only free templates; paid users see every template with its credit cost. */
export function TemplateSelect({ value, onChange, className }: { value: string; onChange: (id: string) => void; className?: string }) {
  const { me, go } = useApp();
  const { data } = useLoad<any[]>("/templates");
  const paid = (me?.tier ?? 0) >= 1;
  const cur = data?.find((t) => t.id === value);
  const cost = templateCost(cur, paid);
  const cats = [...new Set((data || []).map((t) => t.category))];
  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <span className="muted text-xs">Template</span>
      <select className="input !w-auto !py-1.5 text-sm" value={value} onChange={(e) => onChange(e.target.value)} aria-label="Template">
        {cats.map((cat) => <optgroup key={cat} label={cat}>{data?.filter((t) => t.category === cat).map((t) => {
          const c = templateCost(t, paid);
          return <option key={t.id} value={t.id} disabled={!paid && t.premium} title={c.tip}>{t.name}{t.premium ? (paid ? (t.credits ? ` · ${t.credits} credits` : "") : " — paid plans") : " · free"}</option>;
        })}</optgroup>)}
      </select>
      {cur && <span className={cn("chip cursor-help text-[11px]", cost.tone)} title={cost.tip}><Info size={11} />{cost.label}</span>}
      {!paid && <button className="text-xs text-[#35e8ff]" onClick={() => go("billing")}>Unlock all templates</button>}
    </div>
  );
}

export function Templates() {
  const { go, me } = useApp();
  const { data, loading, error, reload } = useLoad<any[]>("/templates");
  const [sel, setSel] = useState<any>(null);
  const [cat, setCat] = useState("All");
  const resumes = useLoad<any[]>("/resumes");
  const [fill, setFill] = useState("resume");
  const [rid, setRid] = useState("");
  const paid = (me?.tier ?? 0) >= 1;
  let draft: any = null;
  try { draft = typeof window !== "undefined" ? JSON.parse(localStorage.getItem("rk_builder") || "null") : null; } catch {}
  const hasDraft = !!(draft?.c && (draft.c.name || draft.c.summary || draft.c.experience?.length));
  const chosenRid = rid || resumes.data?.[0]?.id || "";
  const start = (id: string) => {
    setSel(null);
    if (fill === "resume" && chosenRid) go("builder", { template: id, resume: chosenRid });
    else if (fill === "draft") go("builder", { template: id });
    else go("builder", { template: id, blank: true });
  };
  const cats = useMemo(() => ["All", "Free", "Best for ATS", ...[...new Set((data || []).map((t) => t.category).filter(Boolean))]], [data]);
  const match = (t: any, c: string) => c === "All" || (c === "Free" ? !t.premium : c === "Best for ATS" ? t.ats === "best" : t.category === c);
  const list = (data || []).filter((t) => match(t, cat));
  return (<>
    <Title sub={`${data?.length || ""} professional resume designs. Single-column templates are read perfectly by every ATS. Free templates work for everyone; paid plans unlock all of them, and Signature templates cost a few credits on first download. The template you pick here is available in the Resume Builder dropdown.`}>Resume Templates</Title>
    <div className="mb-5 flex flex-wrap gap-2">{cats.map((c) => <button key={c} onClick={() => setCat(c)} className={cn("chip cursor-pointer", cat === c && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")}>{c}<span className="muted font-mono">{(data || []).filter((t) => match(t, c)).length}</span></button>)}</div>
    {loading ? <Skeleton rows={3} /> : error && !data ? <Card><p className="muted text-sm">{error}</p><button className="btn btn-primary mt-3" onClick={reload}>Try again</button></Card> :
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {list.map((t) => { const c = templateCost(t, paid); return (
          <button key={t.id} onClick={() => setSel(t)} className={cn("glass glow-card group overflow-hidden p-4 text-left", t.locked && "opacity-80")} aria-label={`Preview ${t.name}`}>
            <div className="relative h-[330px] overflow-hidden rounded-xl bg-white shadow-inner">
              <div className="pointer-events-none"><FitPreview data={{}} template={t.id} /></div>
              <div className="absolute inset-0 grid place-items-center bg-black/55 opacity-0 transition group-hover:opacity-100"><span className="btn btn-primary"><Eye size={15} />Preview</span></div>
            </div>
            <div className="mt-3 flex items-center justify-between gap-2"><b>{t.name}</b><span className={cn("chip", c.tone)} title={c.tip}>{t.premium && <Crown size={12} />}{c.label}{t.locked && <Lock size={11} />}</span></div>
            <p className="muted mt-1 text-sm">{t.description}</p>
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]"><span className="chip !py-0.5"><span style={{ color: t.accent }}>●</span> {t.category}</span>{t.ats === "best" ? <span className="chip !py-0.5 text-[#c6ff3d]"><ShieldCheck size={11} />Best for ATS</span> : <span className="chip !py-0.5"><Columns2 size={11} />Two-column</span>}</div>
          </button>); })}
      </div>}
    <Modal open={!!sel} onClose={() => setSel(null)} wide>
      {sel && <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="max-h-[78vh] overflow-auto rounded-xl"><FitPreview data={{}} template={sel.id} /></div>
        <div>
          <h2 className="text-2xl font-bold">{sel.name}</h2>
          <p className="muted mt-2 text-sm">{sel.description}</p>
          <ul className="muted mt-4 space-y-1 text-sm">
            <li>{sel.ats === "best" ? "✓ Single column — read perfectly by every ATS" : "✓ Two-column design — read well by modern ATS; choose a single-column template for strict job portals"}</li>
            <li>✓ Live preview in the Resume Builder and Resume Improver</li>
            <li>✓ The PDF matches this preview exactly</li>
            <li>Cost: <b className={templateCost(sel, paid).tone}>{templateCost(sel, paid).label}</b> — {templateCost(sel, paid).tip}</li>
          </ul>
          {sel.locked ? <>
            <p className="mt-4 rounded-lg border border-[#ffb84d]/40 p-3 text-xs text-[#ffd37d]">This template is part of the paid plans. Free templates are available to you right now.</p>
            <button className="btn btn-primary mt-4 w-full" onClick={() => { setSel(null); go("billing"); }}>See plans</button>
          </> : <div className="mt-5 space-y-2">
            <p className="text-sm font-semibold">What should go into this template?</p>
            {resumes.data?.length ? <label className={cn("glass flex cursor-pointer items-start gap-2 p-3 text-sm", fill === "resume" && "ring-1 ring-[#c6ff3d]")}><input type="radio" className="mt-1" checked={fill === "resume"} onChange={() => setFill("resume")} /><span className="flex-1"><span className="flex items-center gap-1.5 font-semibold"><FileText size={14} />My uploaded resume</span><span className="muted block text-xs">Fill the template with your resume's content, ready to edit.</span>
              {fill === "resume" && <select className="input mt-2 !py-1.5 text-xs" value={chosenRid} onChange={(e) => setRid(e.target.value)} aria-label="Resume to use">{resumes.data.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}</select>}</span></label> : null}
            {hasDraft && <label className={cn("glass flex cursor-pointer items-start gap-2 p-3 text-sm", fill === "draft" && "ring-1 ring-[#c6ff3d]")}><input type="radio" className="mt-1" checked={fill === "draft"} onChange={() => setFill("draft")} /><span><span className="flex items-center gap-1.5 font-semibold"><PenLine size={14} />My current Builder draft</span><span className="muted block text-xs">Keep “{draft.title || "My resume"}” and switch it to this design.</span></span></label>}
            <label className={cn("glass flex cursor-pointer items-start gap-2 p-3 text-sm", (fill === "blank" || (fill === "resume" && !resumes.data?.length) || (fill === "draft" && !hasDraft)) && "ring-1 ring-[#c6ff3d]")}><input type="radio" className="mt-1" checked={fill === "blank" || (fill === "resume" && !resumes.data?.length) || (fill === "draft" && !hasDraft)} onChange={() => setFill("blank")} /><span><span className="flex items-center gap-1.5 font-semibold"><FilePlus2 size={14} />Start blank</span><span className="muted block text-xs">Write a new resume from scratch with AI help.</span></span></label>
            <button className="btn btn-primary w-full" onClick={() => start(sel.id)}><Wand2 size={16} />Use this template</button>
          </div>}
          <p className="muted mt-3 text-xs">The preview shows sample content. Your own details appear once you open it in the Resume Builder.</p>
        </div>
      </div>}
    </Modal>
  </>);
}
