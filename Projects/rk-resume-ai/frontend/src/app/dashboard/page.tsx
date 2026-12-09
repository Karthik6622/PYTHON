"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { BarChart3, CreditCard, FileText, FileWarning, Inbox, LayoutDashboard, LayoutTemplate, LogOut, MessageSquareHeart, MessagesSquare, PenTool, Radar, Settings, ShieldAlert, Sparkles, UserSquare2, Wallet } from "lucide-react";
import { ApiFailure, api, isConfigured, supabase } from "@/lib/api";
import { currencyOf, detectCountry } from "@/lib/geo";
import { cn } from "@/lib/utils";
import { Admin, Analyzer, Billing, Overview, Resumes, SettingsPane } from "@/components/panes";
import { Improver } from "@/components/improver";
import { JobRadar } from "@/components/radar";
import { NaukriStudio } from "@/components/naukri";
import { Builder } from "@/components/builder";
import { InterviewStudio } from "@/components/interview";
import { Templates } from "@/components/templates";
import { FeedbackInbox, FeedbackPane } from "@/components/feedback";
import { CountryPicker } from "@/components/country";
import { Logo } from "@/components/logo";
import { Ctx } from "@/components/ctx";
import { Stage } from "@/components/fx";

const sections = [
  ["overview", "Home", LayoutDashboard, "Your progress and next steps"],
  ["resumes", "ATS Resume Checker", FileText, "Upload a resume and get its ATS score"],
  ["improver", "Resume Improver", Sparkles, "Apply fixes and raise your score"],
  ["ats", "Job Match Checker", BarChart3, "Score your resume against one job"],
  ["builder", "Resume Builder", PenTool, "Write or edit your resume with AI help"],
  ["templates", "Resume Templates", LayoutTemplate, "Pick a professional design"],
  ["radar", "Job Finder", Radar, "Live jobs that match your resume"],
  ["naukri", "Naukri Profile Builder", UserSquare2, "A ready-to-paste Naukri profile"],
  ["interview", "AI Interview Studio", MessagesSquare, "Practise interviews with personalised questions"],
  ["billing", "Plans & Credits", Wallet, "Buy credits, see your history"],
  ["settings", "Settings", Settings, "Profile, password and your data"],
  ["feedback", "Feedback & Support", MessageSquareHeart, "Send a suggestion or report a problem"],
] as const;
const ADMIN_ITEMS = [["admin", "Admin", ShieldAlert, "Users, credits and data"], ["inbox", "Customer Feedback", Inbox, "Suggestions and issues sent by users"]] as const;
const GROUPS: [string, string[]][] = [["", ["overview"]], ["Check & improve", ["resumes", "improver", "ats"]], ["Create", ["builder", "templates"]], ["Find work", ["radar", "naukri"]], ["Prepare", ["interview"]], ["Account", ["billing", "settings", "feedback"]], ["Admin", ["admin", "inbox"]]];
const IDS: string[] = [...sections.map((s) => s[0]), "admin", "inbox"];
/** Work pages stay open in the background, so switching pages (or buying credits) never loses what you were doing. */
const KEEP = ["resumes", "improver", "ats", "builder", "templates", "radar", "naukri", "interview"];
const LAST = "rk_section";

export default function Dashboard() {
  const [nav, setNav] = useState<{ section: string; arg?: any }>({ section: "overview" });
  const [me, setMe] = useState<any>(null);
  const [ready, setReady] = useState(false);
  const [country, setCountryState] = useState("IN");
  const [upgrade, setUpgrade] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ title: string; text: string } | null>(null);
  const [seq, setSeq] = useState<Record<string, number>>({});
  const [visited, setVisited] = useState<string[]>([]);

  const refresh = useCallback(async () => { try { setMe(await api("/me")); } catch {} }, []);
  const go = useCallback((section: string, arg?: any) => {
    const s = section === "optimizer" ? "improver" : section;
    setNav({ section: s, arg });
    if (arg !== undefined) setSeq((q) => ({ ...q, [s]: (q[s] || 0) + 1 })); // opened with new content (e.g. a template or a resume): start that page fresh with it
    window.scrollTo({ top: 0, behavior: "smooth" });
    try { history.replaceState(null, "", `#${s}`); sessionStorage.setItem(LAST, s); } catch {}
  }, []);

  useEffect(() => {
    const sb = supabase();
    if (!sb) { setReady(true); return; }
    sb.auth.getSession().then(({ data }) => {
      if (!data.session) { window.location.href = "/login/"; return; }
      refresh().finally(() => setReady(true));
    });
  }, [refresh]);
  useEffect(() => { let h = location.hash.replace("#", ""); try { if (!IDS.includes(h)) h = sessionStorage.getItem(LAST) || ""; } catch {} if (IDS.includes(h)) setNav({ section: h }); }, []);
  useEffect(() => { setCountryState(me?.country || detectCountry()); }, [me?.country]);
  useEffect(() => { const s = nav.section; if (KEEP.includes(s)) setVisited((v) => (v.includes(s) ? v : [...v, s])); }, [nav.section]);

  const setCountry = useCallback((cc: string) => {
    setCountryState(cc);
    try { localStorage.setItem("rk_country", cc); } catch {}
    api("/me", { method: "PATCH", json: { country: cc } }).catch(() => {});
  }, []);

  const notify = (t: string) => { setToast(t); setTimeout(() => setToast(null), 4200); };
  const guard = (e: unknown) => {
    if (e instanceof ApiFailure && e.status === 402) { setUpgrade(e.message); return; }
    if (e instanceof ApiFailure && (e.code === "not_a_resume" || e.code === "no_content")) { setNotice({ title: e.code === "no_content" ? "Nothing to read in this file" : "This does not look like a resume", text: e.message }); return; }
    notify(e instanceof Error ? e.message : "Something went wrong.");
  };

  if (!isConfigured) return (
    <main className="grid min-h-screen place-items-center px-5"><Stage /><div className="glass max-w-md p-7 text-center">
      <ShieldAlert className="mx-auto text-[#ffb84d]" /><h1 className="mt-3 text-xl font-bold">Service unavailable</h1>
      <p className="muted mt-2 text-sm">We are setting things up. Please check back in a few minutes.</p><Link className="btn btn-primary mt-5" href="/">Back to home</Link></div></main>
  );
  if (!ready) return <main className="p-8"><Stage /><div className="skeleton h-10 w-64" /><div className="skeleton mt-6 h-64" /></main>;

  const items = [...sections, ...(me?.is_admin ? ADMIN_ITEMS : [])];
  const byId = (id: string) => items.find((i) => i[0] === id);
  let S = nav.section === "optimizer" ? "improver" : nav.section;
  if ((S === "admin" || S === "inbox") && !me?.is_admin) S = "overview";
  const cur = byId(S);
  const render = (id: string) => id === "overview" ? <Overview /> : id === "resumes" ? <Resumes /> : id === "radar" ? <JobRadar /> : id === "naukri" ? <NaukriStudio /> : id === "builder" ? <Builder /> : id === "interview" ? <InterviewStudio /> : id === "templates" ? <Templates />
    : id === "ats" ? <Analyzer /> : id === "improver" ? <Improver /> : id === "billing" ? <Billing /> : id === "settings" ? <SettingsPane /> : id === "admin" ? <Admin /> : id === "feedback" ? <FeedbackPane /> : id === "inbox" ? <FeedbackInbox /> : <Overview />;
  const kept = KEEP.includes(S) && !visited.includes(S) ? [...visited, S] : visited;

  return (
    <Ctx.Provider value={{ me, refresh, guard, notify, country, currency: currencyOf(country), setCountry, go, nav }}>
      <Stage />
      <div className="flex min-h-screen flex-col lg:flex-row">
        <aside className="glass m-0 flex shrink-0 gap-1 overflow-x-auto rounded-none border-0 border-b p-2 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:flex-col lg:overflow-y-auto lg:border-b-0 lg:border-r lg:p-4">
          <Link href="/" className="hidden px-2 pb-4 pt-1 text-lg lg:flex" aria-label="ResumeNova AI home"><Logo /></Link>
          {GROUPS.map(([g, ids]) => {
            const list = ids.map(byId).filter(Boolean) as unknown as (typeof items)[number][];
            if (!list.length) return null;
            return (<div key={g || "home"} className="flex shrink-0 gap-1 lg:flex-col lg:gap-0.5">
              {g && <div className="hidden items-center gap-2 px-3 pb-1.5 pt-5 lg:flex"><span className="text-[10.5px] font-bold uppercase tracking-[0.18em] text-[#35e8ff]">{g}</span><span className="h-px flex-1 bg-gradient-to-r from-[#35e8ff]/35 to-transparent" /></div>}
              {list.map(([id, label, Icon, hint]) => (
                <button key={id} title={hint} onClick={() => go(id)} className={cn("group flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-left text-[13.5px] transition", S === id ? "bg-gradient-to-r from-[#c6ff3d]/15 to-[#35e8ff]/10 font-semibold text-white shadow-[inset_3px_0_0_#c6ff3d]" : "font-medium text-slate-300 hover:bg-white/[0.06] hover:text-white")}><Icon size={16} className={cn("shrink-0", S === id ? "text-[#c6ff3d]" : "text-slate-400 group-hover:text-[#35e8ff]")} /><span>{label}</span></button>
              ))}
            </div>);
          })}
          <div className="mt-auto hidden flex-col gap-2 lg:flex">
            <button className="glass p-3 text-left text-xs" onClick={() => go("billing")}><div className="muted">Your plan</div><b className="capitalize">{me?.plan ?? "free"}</b><div className="muted mt-1">Credits left: <b className="text-white">{me?.credits ?? 0}</b></div></button>
            <button className="btn" onClick={async () => { await supabase()?.auth.signOut(); window.location.href = "/"; }}><LogOut size={14} />Log out</button>
          </div>
        </aside>
        <section className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-white/10 bg-[#05070f]/70 px-4 py-3 backdrop-blur-xl md:px-8">
            <div className="min-w-0 text-sm"><b className="block truncate">{cur?.[1]}</b><span className="muted hidden truncate text-xs sm:block">{cur?.[3]}</span></div>
            <div className="flex items-center gap-2">
              <button className="chip hidden cursor-pointer font-mono sm:inline-flex" onClick={() => go("billing")}><CreditCard size={12} />{me?.credits ?? 0} credits</button>
              <CountryPicker value={country} onChange={setCountry} />
              <button className="btn !p-2 lg:hidden" aria-label="Log out" onClick={async () => { await supabase()?.auth.signOut(); window.location.href = "/"; }}><LogOut size={15} /></button>
            </div>
          </header>
          <div className="p-4 md:p-8">
            {kept.map((id) => <motion.div key={`${id}:${seq[id] || 0}`} hidden={id !== S} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18 }}>{render(id)}</motion.div>)}
            {!KEEP.includes(S) && <AnimatePresence mode="wait"><motion.div key={S} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>{render(S)}</motion.div></AnimatePresence>}
          </div>
        </section>
      </div>
      {upgrade && <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-5 backdrop-blur-sm" role="dialog" aria-modal="true"><div className="glass hud max-w-sm p-6"><CreditCard className="text-[#35e8ff]" /><h2 className="mt-2 text-lg font-bold">Upgrade needed</h2><p className="muted mt-1 text-sm">{upgrade}</p><div className="mt-5 flex gap-2"><button className="btn btn-primary" onClick={() => { setUpgrade(null); go("billing"); }}>View plans</button><button className="btn" onClick={() => setUpgrade(null)}>Close</button></div></div></div>}
      {notice && <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-5 backdrop-blur-sm" role="alertdialog" aria-modal="true"><div className="glass hud max-w-md p-6"><FileWarning className="text-[#ffb84d]" /><h2 className="mt-2 text-lg font-bold">{notice.title}</h2><p className="muted mt-2 text-sm">{notice.text}</p><p className="muted mt-3 text-xs">Tip: upload your resume as a PDF or Word (DOCX) file. A clear photo or scan of a resume also works.</p><div className="mt-5"><button className="btn btn-primary" onClick={() => setNotice(null)}>OK, choose another file</button></div></div></div>}
      {toast && <div role="status" className="glass fixed bottom-5 right-5 z-[60] max-w-sm px-4 py-3 text-sm shadow-2xl">{toast}</div>}
    </Ctx.Provider>
  );
}
