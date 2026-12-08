"use client";
import { useState } from "react";
import { Crown, Eye, Lock, Wand2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { ResumePreview } from "./preview";
import { Card, Modal, Skeleton, Title, useLoad } from "./ui";

export function Templates() {
  const { go, me } = useApp();
  const { data, loading, error, reload } = useLoad<any[]>("/templates");
  const [sel, setSel] = useState<any>(null);
  return (<>
    <Title sub="Six ATS-safe layouts. Click any template to preview it full size, then use it in the AI Resume Builder.">Templates</Title>
    {loading ? <Skeleton rows={3} /> : error && !data ? <Card><p className="muted text-sm">{error}</p><button className="btn btn-primary mt-3" onClick={reload}>Try again</button></Card> :
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {data?.map((t) => (
          <button key={t.id} onClick={() => setSel(t)} className="glass glow-card group overflow-hidden p-4 text-left" aria-label={`Preview ${t.name}`}>
            <div className="relative h-[330px] overflow-hidden rounded-xl bg-white shadow-inner">
              <ResumePreview data={{}} template={t.id} scale={0.5} />
              <div className="absolute inset-0 grid place-items-center bg-black/55 opacity-0 transition group-hover:opacity-100"><span className="btn btn-primary"><Eye size={15} />Preview</span></div>
            </div>
            <div className="mt-3 flex items-center justify-between"><b>{t.name}</b>{t.premium ? <span className="chip text-[#ffb84d]"><Crown size={12} />Professional{t.locked && <Lock size={11} />}</span> : <span className="chip text-[#c6ff3d]">Free</span>}</div>
            <p className="muted mt-1 text-sm">{t.description}</p>
          </button>))}
      </div>}
    <Modal open={!!sel} onClose={() => setSel(null)} wide>
      {sel && <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="max-h-[78vh] overflow-auto rounded-xl bg-white p-2"><div style={{ width: 595, maxWidth: "100%" }}><ResumePreview data={{}} template={sel.id} /></div></div>
        <div>
          <h2 className="text-2xl font-bold">{sel.name}</h2>
          <p className="muted mt-2 text-sm">{sel.description}</p>
          <ul className="muted mt-4 space-y-1 text-sm"><li>✓ Single-column, ATS-readable</li><li>✓ Live preview in the builder</li><li>✓ PDF{sel.premium ? " & DOCX" : ""} export</li></ul>
          {sel.locked && <p className="mt-4 rounded-lg border border-[#ffb84d]/40 p-3 text-xs text-[#ffd37d]">You can design with this template now. Exporting it needs the Professional plan.</p>}
          <button className="btn btn-primary mt-5 w-full" onClick={() => { const id = sel.id; setSel(null); go("builder", { template: id }); }}><Wand2 size={16} />Use this template</button>
          <p className="muted mt-3 text-xs">Preview shows sample content. Your own details appear once you open it in the builder.</p>
        </div>
      </div>}
    </Modal>
  </>);
}
