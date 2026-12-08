"use client";
import { useMemo, useState } from "react";
import { Columns2, Crown, Eye, Lock, ShieldCheck, Wand2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { FitPreview } from "./preview";
import { Card, Modal, Skeleton, Title, useLoad } from "./ui";

export function Templates() {
  const { go } = useApp();
  const { data, loading, error, reload } = useLoad<any[]>("/templates");
  const [sel, setSel] = useState<any>(null);
  const [cat, setCat] = useState("All");
  const cats = useMemo(() => ["All", "Free", ...[...new Set((data || []).map((t) => t.category).filter(Boolean))]], [data]);
  const list = (data || []).filter((t) => cat === "All" || (cat === "Free" ? !t.premium : t.category === cat));
  return (<>
    <Title sub={`${data?.length || ""} professionally designed templates — from strict ATS-classic to modern sidebars. Click any template to preview it full size, then use it in the AI Resume Builder or Resume Improver.`}>Templates</Title>
    <div className="mb-5 flex flex-wrap gap-2">{cats.map((c) => <button key={c} onClick={() => setCat(c)} className={cn("chip cursor-pointer", cat === c && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")}>{c}{c !== "All" && <span className="muted font-mono">{(data || []).filter((t) => (c === "Free" ? !t.premium : t.category === c)).length}</span>}</button>)}</div>
    {loading ? <Skeleton rows={3} /> : error && !data ? <Card><p className="muted text-sm">{error}</p><button className="btn btn-primary mt-3" onClick={reload}>Try again</button></Card> :
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {list.map((t) => (
          <button key={t.id} onClick={() => setSel(t)} className="glass glow-card group overflow-hidden p-4 text-left" aria-label={`Preview ${t.name}`}>
            <div className="relative h-[330px] overflow-hidden rounded-xl bg-white shadow-inner">
              <div className="pointer-events-none"><FitPreview data={{}} template={t.id} /></div>
              <div className="absolute inset-0 grid place-items-center bg-black/55 opacity-0 transition group-hover:opacity-100"><span className="btn btn-primary"><Eye size={15} />Preview</span></div>
            </div>
            <div className="mt-3 flex items-center justify-between gap-2"><b>{t.name}</b>{t.premium ? <span className="chip text-[#ffb84d]"><Crown size={12} />Pro{t.locked && <Lock size={11} />}</span> : <span className="chip text-[#c6ff3d]">Free</span>}</div>
            <p className="muted mt-1 text-sm">{t.description}</p>
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]"><span className="chip !py-0.5"><span style={{ color: t.accent }}>●</span> {t.category}</span>{t.ats === "best" ? <span className="chip !py-0.5 text-[#c6ff3d]"><ShieldCheck size={11} />Best for ATS</span> : <span className="chip !py-0.5"><Columns2 size={11} />Two-column</span>}</div>
          </button>))}
      </div>}
    <Modal open={!!sel} onClose={() => setSel(null)} wide>
      {sel && <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="max-h-[78vh] overflow-auto rounded-xl"><FitPreview data={{}} template={sel.id} /></div>
        <div>
          <h2 className="text-2xl font-bold">{sel.name}</h2>
          <p className="muted mt-2 text-sm">{sel.description}</p>
          <ul className="muted mt-4 space-y-1 text-sm">
            <li>{sel.ats === "best" ? "✓ Single column — read perfectly by every ATS" : "✓ Two-column design — read well by modern ATS; choose a single-column template for strict portals"}</li>
            <li>✓ Live preview in the builder and improver</li>
            <li>✓ The PDF matches this preview exactly{sel.premium ? " · DOCX export included" : ""}</li>
          </ul>
          {sel.locked && <p className="mt-4 rounded-lg border border-[#ffb84d]/40 p-3 text-xs text-[#ffd37d]">You can design with this template now. Exporting it needs the Professional plan.</p>}
          <button className="btn btn-primary mt-5 w-full" onClick={() => { const id = sel.id; setSel(null); go("builder", { template: id }); }}><Wand2 size={16} />Use this template</button>
          <p className="muted mt-3 text-xs">Preview shows sample content. Your own details appear once you open it in the builder.</p>
        </div>
      </div>}
    </Modal>
  </>);
}
