"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Loader2, X } from "lucide-react";
import { ApiFailure, ProgressEvent, api, streamJob } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";

export const Title = ({ children, sub, right }: { children: React.ReactNode; sub?: string; right?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-bold tracking-tight md:text-3xl">{children}</h1>{sub && <p className="muted mt-1 max-w-2xl text-sm">{sub}</p>}</div>{right}</div>
);
export const Card = ({ children, className, style }: { children: React.ReactNode; className?: string; style?: React.CSSProperties }) => <div className={cn("glass p-5", className)} style={style}>{children}</div>;

/** Small cost badge shown on every action that uses credits, with a tooltip showing the balance. */
export function CreditTag({ cost = 1, free, className }: { cost?: number; free?: string; className?: string }) {
  const { me } = useApp();
  const bal = me?.credits ?? 0;
  if (free) return <span className={cn("chip whitespace-nowrap !px-2 !py-0.5 text-[10px] text-[#c6ff3d]", className)} title={free}>FREE</span>;
  return (
    <span className={cn("chip whitespace-nowrap !px-2 !py-0.5 font-mono text-[10px] text-[#ffb84d]", className)} title={`Uses ${cost} credit${cost > 1 ? "s" : ""}. You have ${bal}. If something fails, the credit is returned automatically.`}>
      {cost} credit{cost > 1 ? "s" : ""}
    </span>
  );
}
export const Skeleton = ({ rows = 2 }: { rows?: number }) => <div className="space-y-3"><div className="skeleton h-8 w-1/2" />{Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton h-20" />)}</div>;
export const Empty = ({ text, action }: { text: string; action?: React.ReactNode }) => <Card className="text-center"><p className="muted text-sm">{text}</p>{action && <div className="mt-3">{action}</div>}</Card>;

export function Modal({ open, onClose, children, wide }: { open: boolean; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  useEffect(() => { if (!open) return; const h = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", h); document.body.style.overflow = "hidden"; return () => { window.removeEventListener("keydown", h); document.body.style.overflow = ""; }; }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={cn("glass relative my-8 w-full p-6", wide ? "max-w-5xl" : "max-w-lg")}>
        <button className="absolute right-4 top-4 rounded-lg p-1 hover:bg-white/10" aria-label="Close" onClick={onClose}><X size={18} /></button>
        {children}
      </div>
    </div>
  );
}

/** Loads a GET endpoint. `error` is kept so panes can show a retry card instead of an empty screen. */
const LISTS = ["/interview/sessions", "/interview/progress", "/interview/saved", "/feedback/mine", "/admin/feedback"];
export function useLoad<T>(path: string | null, deps: unknown[] = []) {
  const { guard } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true); setError("");
    try { setData(await api<T>(path)); } catch (e) { setError(e instanceof Error ? e.message : "Could not load this."); guard(e); } finally { setLoading(false); }
  }, [path]); // eslint-disable-line
  useEffect(() => { reload(); }, [reload, ...deps]); // eslint-disable-line
  useEffect(() => { // pages stay open in the background, so lists refresh quietly when related data changes elsewhere
    const base = (path || "").split("?")[0];
    if (!path || (base.split("/").filter(Boolean).length > 1 && !LISTS.includes(base))) return; // only lists; a single open item is never replaced under the user
    const seg = (p: string) => p.split(/[/?]/).filter(Boolean)[0] || "";
    const mine = seg(path);
    const on = (e: Event) => {
      const changed = seg(String((e as CustomEvent).detail || ""));
      if (changed !== mine && !(changed === "jobs" && ["analyses", "naukri", "improve", "matches"].includes(mine)) && !(changed === "admin" && mine === "admin")) return;
      api<T>(path).then(setData).catch(() => {});
    };
    window.addEventListener("rk:data", on);
    return () => window.removeEventListener("rk:data", on);
  }, [path]);
  return { data, loading, error, reload, setData };
}

/** The live progress panel: a real progress bar driven by server events, with the current step called out. */
export function AgentProgress({ pct, label, steps, title = "Working on it" }: { pct: number; label: string; steps: string[]; title?: string }) {
  const idx = Math.min(steps.length - 1, Math.floor((pct / 100) * steps.length));
  return (
    <div className="glass hud overflow-hidden p-5" role="status" aria-live="polite">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#35e8ff]"><Loader2 size={15} className="animate-spin" />{title}</div>
        <div className="font-mono text-2xl font-bold neon">{Math.round(pct)}%</div>
      </div>
      <div className="bar mt-3"><i style={{ width: `${Math.max(3, pct)}%` }} /></div>
      <p className="mt-3 text-sm font-medium">{label || "Starting…"}</p>
      <ol className="mt-3 grid gap-1.5 sm:grid-cols-2">
        {steps.map((s, i) => (
          <li key={s} className={cn("flex items-center gap-2 text-xs", i < idx ? "text-[#c6ff3d]" : i === idx ? "text-white" : "muted")}>
            {i < idx ? <Check size={13} /> : i === idx ? <Loader2 size={13} className="animate-spin" /> : <span className="inline-block h-[13px] w-[13px] rounded-full border border-white/20" />}{s}
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Runs a streamed AI job and exposes progress for <AgentProgress/>. */
export function useStreamJob() {
  const { guard, refresh, notify } = useApp();
  const [state, setState] = useState<{ running: boolean; pct: number; label: string }>({ running: false, pct: 0, label: "" });
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const run = useCallback(async (path: string, body: unknown): Promise<any | null> => {
    setState({ running: true, pct: 2, label: "Starting" });
    try {
      const job = await streamJob(path, body, (e: ProgressEvent) => alive.current && setState({ running: true, pct: e.pct, label: e.label }));
      await refresh();
      if (job.charged) notify(`${job.charged} credit${job.charged > 1 ? "s" : ""} used · ${job.credits_left ?? "some"} left`);
      return job.recovered ? { ...job.result, _recovered: true } : job.result;
    } catch (e) { guard(e); await refresh(); return null; }
    finally { alive.current && setState((s) => ({ ...s, running: false })); }
  }, [guard, refresh, notify]);
  return { ...state, run };
}

export { ApiFailure };

export const ScoreRing = ({ score, size = 112, label = "/100" }: { score: number; size?: number; label?: string }) => {
  const tone = score >= 75 ? "#c6ff3d" : score >= 50 ? "#ffb84d" : "#ff6b8a";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} aria-label={`Score ${score} out of 100`}>
      <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90"><circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,255,255,.1)" strokeWidth="9" /><circle cx="50" cy="50" r="42" fill="none" stroke={tone} strokeWidth="9" strokeLinecap="round" strokeDasharray={`${(score / 100) * 264} 264`} style={{ filter: `drop-shadow(0 0 8px ${tone})`, transition: "stroke-dasharray 1s" }} /></svg>
      <div className="absolute inset-0 grid place-items-center text-center"><div><div className="text-3xl font-extrabold leading-none">{score}</div><div className="muted font-mono text-[10px]">{label}</div></div></div>
    </div>
  );
};
