"use client";
import { useState } from "react";
import { Check, Loader2, Wand2 } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { Modal } from "./ui";

/** "Improve with AI" for any text box: shows a few rewrites of what the user typed (same facts, better wording) and applies the one they pick. */
export function AiImprove({ text, label, onApply, className, compact }: { text: string; label: string; onApply: (v: string) => void; className?: string; compact?: boolean }) {
  const { guard, notify, refresh, me } = useApp();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [items, setItems] = useState<string[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  async function run() {
    if ((text || "").trim().length < 3) { notify("Type something first, then AI can improve it."); return; }
    setOpen(true); setBusy(true); setItems([]); setNotes([]);
    try {
      const r = await api("/ai/suggest", { method: "POST", json: { kind: "field", text, role: label } });
      setItems(r.suggestions || []); setNotes(r.notes || []);
      refresh();
    } catch (e) { setOpen(false); guard(e); } finally { setBusy(false); }
  }
  const hint = me && (me.tier ?? 0) < 1 ? ` · ${me.free_ai ?? 0} free uses left` : "";
  return (<>
    <button type="button" onClick={run} title={`Improve with AI${hint}`} aria-label={`Improve ${label} with AI`}
      className={cn("inline-flex shrink-0 items-center gap-1 rounded-md border border-[#c6ff3d]/30 bg-[#c6ff3d]/[.06] px-1.5 py-0.5 text-[11px] font-semibold text-[#c6ff3d] transition hover:border-[#c6ff3d]/70 hover:bg-[#c6ff3d]/15", className)}>
      <Wand2 size={11} />{!compact && "Improve with AI"}
    </button>
    <Modal open={open} onClose={() => setOpen(false)}>
      <h2 className="pr-8 text-xl font-bold">Improve with AI — {label}</h2>
      <p className="muted mt-1 text-xs">Same facts, better wording. Pick one to replace your text, or close to keep yours.</p>
      {busy ? <div className="mt-5 flex items-center gap-3 text-sm"><Loader2 className="animate-spin text-[#35e8ff]" />Improving your text…</div> : (
        <div className="mt-4 space-y-3">
          <div className="rounded-xl border border-white/10 p-3 text-sm"><div className="muted mb-1 text-[11px] uppercase tracking-wider">Your text</div><p className="whitespace-pre-wrap opacity-80">{text}</p></div>
          {items.map((s, i) => <div key={i} className="rounded-xl border border-[#c6ff3d]/25 bg-white/[.03] p-3 text-sm"><p className="whitespace-pre-wrap">{s}</p><button className="btn btn-primary mt-2 !py-1 text-xs" onClick={() => { onApply(s); setOpen(false); notify("Updated with the AI version"); }}><Check size={12} />Use this</button></div>)}
          {!items.length && <p className="muted text-sm">No better version this time — try adding a little more detail first.</p>}
          {notes.map((n, i) => <p key={i} className="muted text-xs">💡 {n}</p>)}
        </div>)}
    </Modal>
  </>);
}
