"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { BarChart3, CreditCard, FileText, LayoutDashboard, LayoutTemplate, LogOut, Moon, PenTool, Settings, ShieldAlert, Sparkles, Sun, Target, UserSquare2, Wallet } from "lucide-react";
import { ApiFailure, api, isConfigured, supabase } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Analyzer, Billing, Builder, Matcher, Naukri, Optimizer, Resumes, SettingsPane, Templates, Admin, Overview } from "@/components/panes";
import { Ctx } from "@/components/ctx";
import { Stage } from "@/components/fx";

const sections = [
  ["overview", "Dashboard", LayoutDashboard], ["resumes", "My Resumes", FileText], ["ats", "ATS Analyzer", BarChart3],
  ["optimizer", "Resume Optimizer", Sparkles], ["matcher", "Job Matcher", Target], ["naukri", "Naukri Generator", UserSquare2],
  ["builder", "Resume Builder", PenTool], ["templates", "Templates", LayoutTemplate], ["billing", "Credits & Billing", Wallet],
  ["settings", "Settings", Settings],
] as const;

export default function Dashboard() {
  const [section, setSection] = useState("overview");
  const [me, setMe] = useState<any>(null);
  const [ready, setReady] = useState(false);
  const [light, setLight] = useState(false);
  const [upgrade, setUpgrade] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const refresh = useCallback(async () => { try { setMe(await api("/me")); } catch {} }, []);

  useEffect(() => {
    const sb = supabase();
    if (!sb) { setReady(true); return; }
    sb.auth.getSession().then(({ data }) => {
      if (!data.session) { window.location.href = "/login/"; return; }
      refresh().finally(() => setReady(true));
    });
  }, [refresh]);

  useEffect(() => { document.documentElement.classList.toggle("dark", light); }, [light]);
  useEffect(() => { const h = location.hash.replace("#", ""); if (sections.some(([id]) => id === h) || h === "admin") setSection(h); }, []);

  const notify = (t: string) => { setToast(t); setTimeout(() => setToast(null), 4000); };
  const guard = (e: unknown) => {
    if (e instanceof ApiFailure && e.status === 402) { setUpgrade(e.message); return; }
    notify(e instanceof Error ? e.message : "Something went wrong.");
  };

  if (!isConfigured) return (
    <main className="grid min-h-screen place-items-center px-5"><div className="glass max-w-md p-7 text-center">
      <ShieldAlert className="mx-auto text-amber-700" /><h1 className="mt-3 text-xl font-bold">Backend not configured</h1>
      <p className="muted mt-2 text-sm">This deployment has no Supabase settings yet. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY and rebuild.</p>
      <Link className="btn btn-primary mt-5" href="/">Back to home</Link></div></main>
  );
  if (!ready) return <main className="p-8"><div className="skeleton h-10 w-64" /><div className="skeleton mt-6 h-64" /></main>;

  const items = [...sections, ...(me?.is_admin ? [["admin", "Admin", ShieldAlert] as const] : [])];
  const pane = {
    overview: <Overview go={setSection} />, resumes: <Resumes />, ats: <Analyzer />, optimizer: <Optimizer />, matcher: <Matcher />,
    naukri: <Naukri />, builder: <Builder />, templates: <Templates />, billing: <Billing />, settings: <SettingsPane />, admin: <Admin />,
  }[section];

  return (
    <Ctx.Provider value={{ me, refresh, guard, notify }}>
      <Stage />
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="glass m-0 flex shrink-0 gap-1 overflow-x-auto rounded-none p-2 md:w-60 md:flex-col md:overflow-visible md:p-4">
          <Link href="/" className="hidden px-2 pb-4 font-bold md:block">RK Resume <span className="grad">AI</span></Link>
          {items.map(([id, label, Icon]) => (
            <button key={id} onClick={() => setSection(id)} className={cn("flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm", section === id ? "bg-[#ffd93d] font-bold text-[#121212]" : "muted hover:bg-black/5")}><Icon size={16} />{label}</button>
          ))}
          <div className="mt-auto hidden flex-col gap-2 md:flex">
            <div className="glass p-3 text-xs"><div className="muted">Plan</div><b className="capitalize">{me?.plan ?? "free"}</b><div className="muted mt-1">Credits: <b className="text-ink">{me?.credits ?? 0}</b></div></div>
            <button className="btn btn-ghost" onClick={() => setLight(!light)}>{light ? <Sun size={14} /> : <Moon size={14} />}{light ? "Light mode" : "Dark mode"}</button>
            <button className="btn btn-ghost" onClick={async () => { await supabase()?.auth.signOut(); window.location.href = "/"; }}><LogOut size={14} />Log out</button>
          </div>
        </aside>
        <section className="min-w-0 flex-1 p-4 md:p-8">
          <AnimatePresence mode="wait"><motion.div key={section} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>{pane}</motion.div></AnimatePresence>
        </section>
      </div>
      {upgrade && <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-5" role="dialog" aria-modal="true"><div className="glass max-w-sm p-6"><CreditCard className="text-[#2b50ff]" /><h2 className="mt-2 text-lg font-bold">Upgrade needed</h2><p className="muted mt-1 text-sm">{upgrade}</p><div className="mt-5 flex gap-2"><button className="btn btn-primary" onClick={() => { setUpgrade(null); setSection("billing"); }}>View plans</button><button className="btn btn-ghost" onClick={() => setUpgrade(null)}>Close</button></div></div></div>}
      {toast && <div role="status" className="glass fixed bottom-5 right-5 z-50 px-4 py-3 text-sm">{toast}</div>}
    </Ctx.Provider>
  );
}
