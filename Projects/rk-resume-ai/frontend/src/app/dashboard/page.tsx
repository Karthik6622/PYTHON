"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { BarChart3, Briefcase, CreditCard, FileText, LayoutDashboard, LayoutTemplate, LogOut, PenTool, Radar, Settings, ShieldAlert, Sparkles, UserSquare2, Wallet, Zap } from "lucide-react";
import { ApiFailure, api, isConfigured, supabase } from "@/lib/api";
import { currencyOf, detectCountry } from "@/lib/geo";
import { cn } from "@/lib/utils";
import { Admin, Analyzer, Billing, Overview, Resumes, SettingsPane } from "@/components/panes";
import { Improver } from "@/components/improver";
import { JobRadar } from "@/components/radar";
import { NaukriStudio } from "@/components/naukri";
import { Builder } from "@/components/builder";
import { Templates } from "@/components/templates";
import { CountryPicker } from "@/components/country";
import { Ctx } from "@/components/ctx";
import { Stage } from "@/components/fx";

const sections = [
  ["overview", "Dashboard", LayoutDashboard],   ["resumes", "Resume Lab", FileText], ["improver", "Resume Improver", Sparkles], ["radar", "Job Radar", Radar], ["naukri", "Naukri Studio", UserSquare2],
  ["builder", "AI Resume Builder", PenTool], ["templates", "Templates", LayoutTemplate], ["ats", "Job-targeted ATS", BarChart3],
  ["billing", "Credits & Billing", Wallet], ["settings", "Settings", Settings],
] as const;
const IDS: string[] = [...sections.map((s) => s[0]), "admin"];

export default function Dashboard() {
  const [nav, setNav] = useState<{ section: string; arg?: any }>({ section: "overview" });
  const [me, setMe] = useState<any>(null);
  const [ready, setReady] = useState(false);
  const [country, setCountryState] = useState("IN");
  const [upgrade, setUpgrade] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const refresh = useCallback(async () => { try { setMe(await api("/me")); } catch {} }, []);
  const go = useCallback((section: string, arg?: any) => { setNav({ section, arg }); window.scrollTo({ top: 0, behavior: "smooth" }); try { history.replaceState(null, "", `#${section}`); } catch {} }, []);

  useEffect(() => {
    const sb = supabase();
    if (!sb) { setReady(true); return; }
    sb.auth.getSession().then(({ data }) => {
      if (!data.session) { window.location.href = "/login/"; return; }
      refresh().finally(() => setReady(true));
    });
  }, [refresh]);
  useEffect(() => { const h = location.hash.replace("#", ""); if (IDS.includes(h)) setNav({ section: h }); }, []);
  useEffect(() => { setCountryState(me?.country || detectCountry()); }, [me?.country]);

  const setCountry = useCallback((cc: string) => {
    setCountryState(cc);
    try { localStorage.setItem("rk_country", cc); } catch {}
    api("/me", { method: "PATCH", json: { country: cc } }).catch(() => {});
  }, []);

  const notify = (t: string) => { setToast(t); setTimeout(() => setToast(null), 4200); };
  const guard = (e: unknown) => {
    if (e instanceof ApiFailure && e.status === 402) { setUpgrade(e.message); return; }
    notify(e instanceof Error ? e.message : "Something went wrong.");
  };

  if (!isConfigured) return (
    <main className="grid min-h-screen place-items-center px-5"><Stage /><div className="glass max-w-md p-7 text-center">
      <ShieldAlert className="mx-auto text-[#ffb84d]" /><h1 className="mt-3 text-xl font-bold">Service unavailable</h1>
      <p className="muted mt-2 text-sm">We are setting things up. Please check back in a few minutes.</p><Link className="btn btn-primary mt-5" href="/">Back to home</Link></div></main>
  );
  if (!ready) return <main className="p-8"><Stage /><div className="skeleton h-10 w-64" /><div className="skeleton mt-6 h-64" /></main>;

  const items = [...sections, ...(me?.is_admin ? [["admin", "Admin", ShieldAlert] as const] : [])];
  const S = nav.section;
  const pane = S === "overview" ? <Overview /> : S === "resumes" ? <Resumes /> : S === "radar" ? <JobRadar /> : S === "naukri" ? <NaukriStudio /> : S === "builder" ? <Builder /> : S === "templates" ? <Templates />
    : S === "ats" ? <Analyzer /> : S === "improver" || S === "optimizer" ? <Improver /> : S === "billing" ? <Billing /> : S === "settings" ? <SettingsPane /> : S === "admin" ? <Admin /> : <Overview />;

  return (
    <Ctx.Provider value={{ me, refresh, guard, notify, country, currency: currencyOf(country), setCountry, go, nav }}>
      <Stage />
      <div className="flex min-h-screen flex-col lg:flex-row">
        <aside className="glass m-0 flex shrink-0 gap-1 overflow-x-auto rounded-none border-0 border-b p-2 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:flex-col lg:overflow-y-auto lg:border-b-0 lg:border-r lg:p-4">
          <Link href="/" className="hidden items-center gap-2 px-2 pb-5 pt-1 text-lg font-extrabold lg:flex"><span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] text-[#04110a]"><Zap size={16} /></span>RK Resume <span className="neon">AI</span></Link>
          {items.map(([id, label, Icon]) => (
            <button key={id} onClick={() => go(id)} className={cn("flex items-center gap-2.5 whitespace-nowrap rounded-xl px-3 py-2.5 text-sm transition", S === id ? "bg-gradient-to-r from-[#c6ff3d]/15 to-[#35e8ff]/10 font-semibold text-white shadow-[inset_2px_0_0_#c6ff3d]" : "muted hover:bg-white/5 hover:text-white")}><Icon size={17} />{label}</button>
          ))}
          <div className="mt-auto hidden flex-col gap-2 lg:flex">
            <button className="glass p-3 text-left text-xs" onClick={() => go("billing")}><div className="muted">Plan</div><b className="capitalize">{me?.plan ?? "free"}</b><div className="muted mt-1">Credits: <b className="text-white">{me?.credits ?? 0}</b></div></button>
            <button className="btn" onClick={async () => { await supabase()?.auth.signOut(); window.location.href = "/"; }}><LogOut size={14} />Log out</button>
          </div>
        </aside>
        <section className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-white/10 bg-[#05070f]/70 px-4 py-3 backdrop-blur-xl md:px-8">
            <div className="flex items-center gap-2 text-sm"><Briefcase size={16} className="text-[#35e8ff]" /><span className="muted hidden sm:inline">Workspace /</span><b>{items.find((i) => i[0] === S)?.[1]}</b></div>
            <div className="flex items-center gap-2">
              <button className="chip hidden cursor-pointer font-mono sm:inline-flex" onClick={() => go("billing")}><CreditCard size={12} />{me?.credits ?? 0} credits</button>
              <CountryPicker value={country} onChange={setCountry} />
              <button className="btn !p-2 lg:hidden" aria-label="Log out" onClick={async () => { await supabase()?.auth.signOut(); window.location.href = "/"; }}><LogOut size={15} /></button>
            </div>
          </header>
          <div className="p-4 md:p-8">
            <AnimatePresence mode="wait"><motion.div key={S} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>{pane}</motion.div></AnimatePresence>
          </div>
        </section>
      </div>
      {upgrade && <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-5 backdrop-blur-sm" role="dialog" aria-modal="true"><div className="glass hud max-w-sm p-6"><CreditCard className="text-[#35e8ff]" /><h2 className="mt-2 text-lg font-bold">Upgrade needed</h2><p className="muted mt-1 text-sm">{upgrade}</p><div className="mt-5 flex gap-2"><button className="btn btn-primary" onClick={() => { setUpgrade(null); go("billing"); }}>View plans</button><button className="btn" onClick={() => setUpgrade(null)}>Close</button></div></div></div>}
      {toast && <div role="status" className="glass fixed bottom-5 right-5 z-[60] max-w-sm px-4 py-3 text-sm shadow-2xl">{toast}</div>}
    </Ctx.Provider>
  );
}
