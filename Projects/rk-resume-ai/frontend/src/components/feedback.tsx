"use client";
import { useState } from "react";
import { Bug, CheckCircle2, Heart, Lightbulb, Loader2, MessageCircle, Send, Star, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { Card, Empty, Skeleton, Title, useLoad } from "./ui";

const TYPES = [
  { id: "suggestion", label: "Suggestion", icon: Lightbulb, hint: "An idea to make the site better" },
  { id: "issue", label: "Problem", icon: Bug, hint: "Something is not working" },
  { id: "praise", label: "Compliment", icon: Heart, hint: "Something you liked" },
  { id: "other", label: "Other", icon: MessageCircle, hint: "Anything else" },
];
const STATUS: Record<string, { label: string; cls: string }> = {
  new: { label: "Received", cls: "text-[#35e8ff]" }, in_progress: { label: "Being worked on", cls: "text-[#ffb84d]" },
  resolved: { label: "Resolved", cls: "text-[#c6ff3d]" }, closed: { label: "Closed", cls: "muted" },
};
const PAGES = ["", "ATS Resume Checker", "Resume Improver", "Job Match Checker", "Resume Builder", "Resume Templates", "Job Finder", "Naukri Profile Builder", "AI Interview Studio", "Plans & Credits", "Other"];
const when = (iso: string) => { try { return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); } catch { return iso; } };

/** Every user can send feedback. Only the team (admin accounts) can read it; a user sees just their own messages. */
export function FeedbackPane() {
  const { guard, notify } = useApp();
  const [type, setType] = useState("suggestion");
  const [message, setMessage] = useState("");
  const [page, setPage] = useState("");
  const [rating, setRating] = useState(0);
  const [busy, setBusy] = useState(false);
  const mine = useLoad<any[]>("/feedback/mine");
  async function send() {
    setBusy(true);
    try {
      await api("/feedback", { method: "POST", json: { type, message, page, rating } });
      setMessage(""); setRating(0); setPage("");
      notify("Thank you! Your message reached our team.");
      mine.reload();
    } catch (e) { guard(e); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-5">
      <Title sub="Tell us what to improve or report a problem. Only the ResumeNova team can read these messages.">Feedback & Support</Title>
      <Card>
        <div className="grid gap-2 sm:grid-cols-4">
          {TYPES.map((t) => <button key={t.id} type="button" onClick={() => setType(t.id)} className={cn("glass flex flex-col items-start gap-1 p-3 text-left text-sm transition", type === t.id ? "ring-2 ring-[#c6ff3d]" : "hover:bg-white/5")}><t.icon size={18} className={type === t.id ? "text-[#c6ff3d]" : "text-slate-400"} /><b>{t.label}</b><span className="muted text-xs">{t.hint}</span></button>)}
        </div>
        <label className="mt-4 block text-sm"><span className="muted text-xs">Which page is it about? (optional)</span>
          <select className="input mt-1" value={page} onChange={(e) => setPage(e.target.value)}>{PAGES.map((p) => <option key={p} value={p}>{p || "Choose a page"}</option>)}</select>
        </label>
        <label className="mt-3 block text-sm"><span className="muted text-xs">Your message</span>
          <textarea className="input mt-1 min-h-[140px]" maxLength={3000} placeholder={type === "issue" ? "What happened? What did you expect? Steps to repeat it help us fix it faster." : "Write your message here…"} value={message} onChange={(e) => setMessage(e.target.value)} />
        </label>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1 text-sm"><span className="muted mr-1 text-xs">How is your experience?</span>{[1, 2, 3, 4, 5].map((n) => <button key={n} type="button" aria-label={`${n} star`} onClick={() => setRating(n === rating ? 0 : n)}><Star size={18} className={n <= rating ? "fill-[#ffb84d] text-[#ffb84d]" : "text-slate-500"} /></button>)}</div>
          <button className="btn btn-primary" disabled={busy || message.trim().length < 10} onClick={send}>{busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}Send to the team</button>
        </div>
        {message.trim().length > 0 && message.trim().length < 10 && <p className="muted mt-2 text-xs">Please write at least a sentence.</p>}
      </Card>
      <div>
        <h3 className="mb-2 text-sm font-semibold">Your messages</h3>
        {mine.loading && !mine.data ? <Skeleton rows={1} /> : !mine.data?.length ? <Empty text="You have not sent any messages yet." /> : (
          <div className="space-y-2">{mine.data.map((f) => (
            <Card key={f.id} className="!p-4 text-sm"><div className="flex flex-wrap items-center justify-between gap-2"><span className="chip capitalize">{TYPES.find((t) => t.id === f.type)?.label || f.type}</span><span className={cn("text-xs font-semibold", STATUS[f.status]?.cls)}>{STATUS[f.status]?.label || f.status}</span></div>
              <p className="mt-2 whitespace-pre-wrap">{f.message}</p><p className="muted mt-2 text-xs">{when(f.created_at)}</p></Card>
          ))}</div>
        )}
      </div>
    </div>
  );
}

/** Admin only: the server refuses this list to anyone who is not an admin. */
export function FeedbackInbox() {
  const { guard, notify } = useApp();
  const inbox = useLoad<any[]>("/admin/feedback");
  const [filter, setFilter] = useState("open");
  const [busy, setBusy] = useState("");
  const rows = (inbox.data || []).filter((f) => filter === "all" || (filter === "open" ? f.status === "new" || f.status === "in_progress" : f.status === filter || f.type === filter));
  const count = (k: string) => (inbox.data || []).filter((f) => f.status === k).length;
  async function update(id: string, patch: any) {
    setBusy(id);
    try { const f = await api(`/admin/feedback/${id}`, { method: "PATCH", json: patch }); inbox.setData((l) => (l || []).map((x) => (x.id === id ? f : x))); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function remove(id: string) {
    if (!confirm("Delete this message permanently?")) return;
    setBusy(id);
    try { await api(`/admin/feedback/${id}`, { method: "DELETE" }); inbox.setData((l) => (l || []).filter((x) => x.id !== id)); notify("Deleted."); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  return (
    <div className="space-y-5">
      <Title sub="Suggestions and problems sent by users. Visible only to admin accounts." right={<button className="btn" onClick={inbox.reload}>Refresh</button>}>Customer Feedback</Title>
      <div className="flex flex-wrap gap-2 text-sm">
        {[["open", `Open (${count("new") + count("in_progress")})`], ["new", `New (${count("new")})`], ["resolved", `Resolved (${count("resolved")})`], ["issue", "Problems"], ["suggestion", "Suggestions"], ["all", `All (${inbox.data?.length || 0})`]].map(([k, l]) => <button key={k} className={cn("chip cursor-pointer", filter === k && "ring-1 ring-[#c6ff3d] text-white")} onClick={() => setFilter(k)}>{l}</button>)}
      </div>
      {inbox.loading && !inbox.data ? <Skeleton rows={3} /> : !rows.length ? <Empty text="Nothing here." /> : (
        <div className="space-y-3">{rows.map((f) => (
          <Card key={f.id} className="!p-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2"><span className="chip">{TYPES.find((t) => t.id === f.type)?.label || f.type}</span>{f.page && <span className="chip">{f.page}</span>}{f.rating > 0 && <span className="flex items-center gap-0.5 text-xs text-[#ffb84d]">{Array.from({ length: f.rating }, (_, i) => <Star key={i} size={12} className="fill-current" />)}</span>}</div>
              <span className="muted text-xs">{when(f.created_at)}</span>
            </div>
            <p className="mt-2 whitespace-pre-wrap">{f.message}</p>
            <p className="muted mt-2 text-xs">From <b className="text-white">{f.name || "User"}</b> · {f.email}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <select className="input !w-auto !py-1.5 text-xs" value={f.status} disabled={busy === f.id} onChange={(e) => update(f.id, { status: e.target.value })}>{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select>
              <input className="input !py-1.5 text-xs sm:max-w-sm" placeholder="Private note for the team" defaultValue={f.admin_note} onBlur={(e) => e.target.value !== (f.admin_note || "") && update(f.id, { admin_note: e.target.value })} />
              {f.status !== "resolved" && <button className="btn !py-1.5 text-xs" disabled={busy === f.id} onClick={() => update(f.id, { status: "resolved" })}><CheckCircle2 size={13} />Mark resolved</button>}
              <button className="btn !py-1.5 text-xs text-red-300" disabled={busy === f.id} onClick={() => remove(f.id)}><Trash2 size={13} />Delete</button>
            </div>
          </Card>
        ))}</div>
      )}
    </div>
  );
}
