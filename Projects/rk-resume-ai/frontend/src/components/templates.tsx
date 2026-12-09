"use client";
import { useMemo, useState } from "react";
import { Columns2, Crown, Eye, Info, Lock, ShieldCheck, Wand2 } from "lucide-react";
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
  const paid = (me?.tier ?? 0) >= 1;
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
          </> : <button className="btn btn-primary mt-5 w-full" onClick={() => { const id = sel.id; setSel(null); go("builder", { template: id }); }}><Wand2 size={16} />Use this template</button>}
          <p className="muted mt-3 text-xs">The preview shows sample content. Your own details appear once you open it in the Resume Builder.</p>
        </div>
      </div>}
    </Modal>
  </>);
}
