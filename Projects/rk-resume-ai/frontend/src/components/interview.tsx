"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Bookmark, BookmarkCheck, Briefcase, Check, ChevronDown, Code2, Copy, Download, FileText, History, Layers, Loader2, Lock, MessagesSquare, Mic, Pencil, Play, Plus, Send, Sparkles, Square, Terminal, Timer, Trash2, TrendingUp, Upload, Users, Workflow, X } from "lucide-react";
import { ApiFailure, api, saveFile, streamEvents } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { AgentProgress, Card, CreditTag, Empty, Modal, ScoreRing, Skeleton, Title, useLoad, useStreamJob } from "./ui";
import { AiImprove } from "./aitext";
import { Volume2, VolumeX } from "lucide-react";
import { AnswerRecorder, INTERVIEWER_VOICES, MAX_ANSWER_SECONDS, Speaker, transcribeAnswer, voiceSupported } from "@/lib/voice";

/** Small helpers that keep work in this browser tab, so leaving a screen (or the dashboard) and coming back never loses it. */
const keep = {
  get<T>(k: string, fallback: T): T { try { const v = sessionStorage.getItem(k); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; } },
  set(k: string, v: unknown) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
};

/* ================================================================= shared bits */
const CAT: Record<string, string> = { technical: "Technical", advanced: "Advanced technical", project: "Project-based", scenario: "Scenario", troubleshooting: "Troubleshooting", coding: "Coding", system_design: "System design", architecture: "Architecture", behavioral: "Behavioral", hr: "HR", leadership: "Leadership" };
const CAT_TO_TYPE: Record<string, string> = { technical: "Technical", advanced: "Technical", project: "Project-Based", scenario: "Scenario-Based", troubleshooting: "Troubleshooting", coding: "Coding", system_design: "System Design", architecture: "Architecture", behavioral: "Behavioral", hr: "HR", leadership: "Leadership" };
const GROUPS: [string, string][] = [["languages", "Programming languages"], ["frameworks", "Frameworks"], ["testing", "Testing & automation"], ["databases", "Databases"], ["cloud", "Cloud & DevOps"], ["ai_ml", "AI & machine learning"], ["tools", "Tools"], ["other", "Other skills"]];
const costOf = (count: number, deep: boolean) => (count > 20 ? 2 : 1) + (deep ? 1 : 0);
const day = (s?: string) => (s ? new Date(s).toLocaleDateString() : "");
const tone = (n: number) => (n >= 7.5 ? "text-[#c6ff3d]" : n >= 5.5 ? "text-[#ffd37d]" : "text-[#ff8c8c]");

/** Small, safe markdown: paragraphs, bullet lists, **bold**, `code` and fenced code blocks. Never injects HTML. */
function Md({ text }: { text: string }) {
  const inline = (t: string) => t.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((p, i) => p.startsWith("**") && p.endsWith("**") && p.length > 4 ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith("`") && p.endsWith("`") && p.length > 2 ? <code key={i} className="rounded bg-white/10 px-1 text-[12px]">{p.slice(1, -1)}</code> : <span key={i}>{p}</span>);
  return <div className="space-y-2 text-sm leading-relaxed">{text.split(/```/).map((chunk, i) => {
    if (i % 2) { const nl = chunk.indexOf("\n"); return <pre key={i} className="overflow-auto rounded-xl border border-white/10 bg-black/30 p-3 text-[12px]"><code>{chunk.slice(nl >= 0 ? nl + 1 : 0).replace(/\n$/, "")}</code></pre>; }
    return chunk.split(/\n{2,}/).filter((x) => x.trim()).map((para, j) => {
      const lines = para.split("\n");
      return lines.every((l) => /^\s*([-*•]|\d+[.)])\s+/.test(l)) ? <ul key={`${i}-${j}`} className="list-disc space-y-1 pl-5">{lines.map((l, k) => <li key={k}>{inline(l.replace(/^\s*([-*•]|\d+[.)])\s+/, ""))}</li>)}</ul> : <p key={`${i}-${j}`}>{inline(para)}</p>;
    });
  })}</div>;
}
const Back = ({ onClick, label = "Interview Studio" }: { onClick: () => void; label?: string }) => <button className="btn mb-4 !py-1.5 text-sm" onClick={onClick}><ArrowLeft size={14} />{label}</button>;

function Sel({ label, value, onChange, items }: { label: string; value: string; onChange: (v: string) => void; items: string[] }) {
  return <label className="block"><span className="muted text-xs">{label}</span><select className="input mt-1" value={value} onChange={(e) => onChange(e.target.value)}>{items.map((x) => <option key={x}>{x}</option>)}</select></label>;
}

/** 10 to 25 questions. The free plan can choose 10; larger sessions are shown but need credits. */
function QuestionCount({ value, onChange, counts, premium }: { value: number; onChange: (n: number) => void; counts: number[]; premium: boolean }) {
  return (
    <label className="block"><span className="muted text-xs">Number of questions</span>
      <select className="input mt-1" value={value} onChange={(e) => onChange(Number(e.target.value))} aria-label="Number of questions">
        {counts.map((c) => { const lock = !premium && c > 10; return <option key={c} value={c} disabled={lock}>{c} questions{c > 20 ? " · 2 credits" : ""}{lock ? " (needs credits)" : ""}</option>; })}
      </select>
      <span className="muted text-[11px]">{premium ? "More than 20 questions cost 2 credits." : "Free plan: 10 questions. Buy credits for up to 25."}</span>
    </label>
  );
}

function ChipEditor({ label, items, onChange, ph = "Add…" }: { label: string; items: string[]; onChange: (v: string[]) => void; ph?: string }) {
  const [v, setV] = useState("");
  const add = () => { const t = v.trim(); if (t && !items.some((x) => x.toLowerCase() === t.toLowerCase())) onChange([...items, t.slice(0, 60)]); setV(""); };
  return (
    <div><span className="muted text-xs">{label}</span>
      <div className="mt-1 flex flex-wrap items-center gap-1.5">
        {items.map((s, i) => <span key={s + i} className="chip !py-0.5 text-xs">{s}<button aria-label={`Remove ${s}`} onClick={() => onChange(items.filter((_, k) => k !== i))}><X size={11} /></button></span>)}
        <input className="input !w-36 !py-1 text-xs" value={v} placeholder={ph} aria-label={`Add to ${label}`} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} onBlur={add} />
      </div>
    </div>
  );
}

/* ================================================================= home */
const CARDS: { id: string; icon: any; title: string; desc: string; go: "setup" | "view"; types?: string[]; pref?: string; mode?: "mock" }[] = [
  { id: "resume", icon: FileText, title: "Resume-Based Interview", desc: "A mixed interview built from your own experience, skills and projects.", go: "setup", types: ["Mixed Interview"] },
  { id: "jd", icon: Briefcase, title: "Job Description Interview", desc: "Paste a job posting and practise for that exact role.", go: "setup", types: ["Mixed Interview"] },
  { id: "technical", icon: Code2, title: "Technical Interview", desc: "Fundamentals and deeper questions on the technologies you use.", go: "setup", types: ["Technical"] },
  { id: "project", icon: Layers, title: "Project-Based Interview", desc: "Architecture, your contribution, trade-offs and challenges in your real projects.", go: "setup", types: ["Project-Based"] },
  { id: "coding", icon: Terminal, title: "Coding Interview", desc: "Practical programming challenges with solutions and what a strong answer covers.", go: "setup", types: ["Coding"], pref: "code" },
  { id: "scenario", icon: Workflow, title: "Scenario-Based Interview", desc: "Real workplace situations and production-incident troubleshooting.", go: "setup", types: ["Scenario-Based", "Troubleshooting"] },
  { id: "behavioral", icon: Users, title: "Behavioral & HR Interview", desc: "STAR-style, HR and leadership questions with realistic follow-ups.", go: "setup", types: ["Behavioral", "HR", "Leadership"] },
  { id: "mock", icon: Mic, title: "AI Mock Interview", desc: "A timed, realistic voice interview: the interviewer asks each question out loud, you answer by speaking, and get instant feedback.", go: "setup", types: ["Mixed Interview"], mode: "mock" },
  { id: "chat", icon: MessagesSquare, title: "Ask Interview AI", desc: "Ask anything about interviews and get answers and explanations instantly.", go: "view" },
  { id: "history", icon: History, title: "Interview History", desc: "Reopen, rename, export or delete your previous sessions.", go: "view" },
  { id: "saved", icon: Bookmark, title: "Saved Questions", desc: "The questions you starred, with your answers and feedback.", go: "view" },
  { id: "progress", icon: TrendingUp, title: "Preparation Progress", desc: "Scores, strengths, weak areas and your practice streak.", go: "view" },
];

type Screen = { v: "home" } | { v: "setup"; card: (typeof CARDS)[number]; types?: string[]; resume?: string; jd?: string; role?: string } | { v: "session"; id: string } | { v: "mock"; id: string } | { v: "chat"; seed?: string; sid?: string; from?: Screen } | { v: "history" } | { v: "saved" } | { v: "progress" };

export function InterviewStudio() {
  const { nav, go } = useApp();
  const opts = useLoad<any>("/interview/options");
  const premium = !!opts.data?.premium;
  const [upsell, setUpsell] = useState("");
  const [screen, setScreenRaw] = useState<Screen>(() => {
    const a = nav.arg;
    if (a?.preset === "jd") return { v: "setup", card: CARDS[1], resume: a.resume, jd: a.jd, role: a.role };
    return restore(keep.get<any>(SCREEN_KEY, null)) || { v: "home" }; // back where you were, e.g. on the questions you generated
  });
  useEffect(() => { keep.set(SCREEN_KEY, store(screen)); }, [screen]);
  /** Free accounts get only the basics; anything else shows an upgrade prompt instead of opening. */
  const lockedScreen = (s: Screen) => !premium && ((s.v === "setup" && !FREE_CARDS.includes(s.card.id)) || s.v === "chat" || s.v === "mock");
  const setScreen = (s: Screen) => { if (lockedScreen(s)) setUpsell(s.v === "setup" ? s.card.title : s.v === "chat" ? "Ask Interview AI" : "AI Mock Interview"); else setScreenRaw(s); };
  useEffect(() => { if (opts.data && lockedScreen(screen)) { setUpsell(screen.v === "setup" ? (screen as any).card.title : "This feature"); setScreenRaw({ v: "home" }); } }, [opts.data]); // eslint-disable-line
  const home = () => setScreen({ v: "home" });
  const back = (s: Screen) => () => setScreen((s as any).from || { v: "home" }); // the chat returns to the screen that opened it
  const open = (s: any) => setScreen(s.mode === "mock" && s.status !== "completed" ? { v: "mock", id: s.id } : { v: "session", id: s.id });
  const body =
    screen.v === "home" ? <Home opts={opts.data} premium={premium} onPick={(c) => (c.go === "setup" ? setScreen({ v: "setup", card: c }) : setScreen({ v: c.id } as Screen))} onProgress={() => setScreen({ v: "progress" })} />
    : screen.v === "setup" ? <Setup key={screen.card.id} card={screen.card} opts={opts.data} premium={premium} init={screen} onBack={home} onCreated={(id, mock) => setScreen({ v: mock ? "mock" : "session", id })} />
    : screen.v === "session" ? <SessionView key={screen.id} id={screen.id} premium={premium} onUpsell={setUpsell} onBack={() => setScreen({ v: "history" })} onAsk={(t) => setScreen({ v: "chat", seed: t, sid: (screen as any).id, from: screen })} onMock={() => setScreen({ v: "mock", id: (screen as any).id })} />
    : screen.v === "mock" ? <MockRoom key={screen.id} id={screen.id} onBack={home} onReview={() => setScreen({ v: "session", id: (screen as any).id })} />
    : screen.v === "chat" ? <Chat key={screen.sid || "free"} seed={screen.seed} sid={screen.sid} backLabel={screen.from?.v === "session" ? "Back to your questions" : undefined} onBack={back(screen)} />
    : screen.v === "history" ? <HistoryView premium={premium} onUpsell={setUpsell} onBack={home} onOpen={open} />
    : screen.v === "saved" ? <Saved onBack={home} onOpen={(id) => setScreen({ v: "session", id })} />
    : <Progress onBack={home} onPractice={(types) => setScreen({ v: "setup", card: CARDS[2], types })} />;
  return (<>
    <Title sub="Practise like it is the real thing: personalised questions from your resume, timed mock interviews, instant feedback on your answers and a record of your progress.">AI Interview Studio</Title>
    {opts.error && !opts.data ? <Card><p className="muted text-sm">{opts.error}</p><button className="btn btn-primary mt-3" onClick={opts.reload}>Try again</button></Card> : opts.loading && !opts.data ? <Skeleton rows={3} /> : body}
    <Modal open={!!upsell} onClose={() => setUpsell("")}>
      <div className="flex items-center gap-2"><Lock className="text-[#ffb84d]" /><h2 className="pr-8 text-xl font-bold">{upsell} needs credits</h2></div>
      <p className="muted mt-2 text-sm">The free plan includes one basic Resume-Based Interview (up to 10 questions with short answers), feedback on your answers, history, saved questions and progress.</p>
      <ul className="mt-3 space-y-1 text-sm">{["Every interview type: job description, technical, project, coding, scenario, behavioral & HR", "Timed AI mock interviews with a full report", "Ask Interview AI chat", "10 to 25 questions per session, detailed answers, explanations and code", "Deep reasoning with our most advanced model", "PDF, Markdown and text exports"].map((x) => <li key={x} className="flex gap-2"><Check size={15} className="mt-0.5 shrink-0 text-[#c6ff3d]" />{x}</li>)}</ul>
      <div className="mt-5 flex gap-2"><button className="btn btn-primary" onClick={() => { setUpsell(""); go("billing"); }}>Get credits</button><button className="btn" onClick={() => setUpsell("")}>Not now</button></div>
    </Modal>
  </>);
}

const FREE_CARDS = ["resume", "history", "saved", "progress"];
const SCREEN_KEY = "rk_iv_screen";
/** Screens are stored without their icons (cards are found again by id). */
const store = (s: Screen): any => (s.v === "setup" ? { ...s, card: s.card.id } : s.v === "chat" ? { ...s, seed: undefined, from: s.from ? store(s.from) : undefined } : s);
const restore = (s: any): Screen | null => {
  if (!s || typeof s !== "object" || !s.v) return null;
  if (s.v === "setup") { const card = CARDS.find((c) => c.id === s.card); return card ? { ...s, card } : null; }
  if (s.v === "chat") return { ...s, from: restore(s.from) || undefined };
  return s;
};

function Home({ opts, premium, onPick, onProgress }: { opts: any; premium: boolean; onPick: (c: (typeof CARDS)[number]) => void; onProgress: () => void }) {
  const { me } = useApp();
  const prog = useLoad<any>("/interview/progress");
  const p = prog.data;
  const freeLeft = (me?.free_interviews ?? 1) > 0;
  return (<div className="space-y-6">
    {opts && !opts.configured && <Card className="flex items-start gap-3 !border-[#ff8c8c]/40"><X className="mt-0.5 shrink-0 text-[#ff8c8c]" /><div><b>The interview AI is not set up yet</b><p className="muted text-sm">The server is missing its NVIDIA API key, so questions cannot be generated. Please contact the site administrator.</p></div></Card>}
    {p && p.sessions > 0 && <button className="glass glow-card grid w-full gap-4 p-5 text-left sm:grid-cols-4" onClick={onProgress}>
      {[["Sessions", p.sessions], ["Questions answered", p.answered], ["Average score", p.average === null ? "—" : `${p.average}/10`], ["Practice streak", `${p.streak_days} day${p.streak_days === 1 ? "" : "s"}`]].map(([k, v]) => <div key={k as string}><div className="muted text-xs">{k}</div><div className="text-2xl font-extrabold">{v}</div></div>)}
    </button>}
    {!premium && <Card className="flex flex-wrap items-center gap-4 !border-[#ffb84d]/40"><Lock className="shrink-0 text-[#ffb84d]" /><div className="min-w-[220px] flex-1"><b>You are on the free plan</b><p className="muted text-sm">{freeLeft ? "You can create one basic Resume-Based Interview (up to 10 questions with short answers) for free, and get feedback on your answers." : "You have used your free interview session. You can still review it, practise answers and track your progress."} Every other option needs credits.</p></div><CreditsLink /></Card>}
    {premium && <p className="muted text-xs">A session costs 1 credit (2 credits for more than 20 questions, +1 for deep reasoning). Feedback and chat are unlimited on paid plans.</p>}
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {CARDS.map((c) => { const I = c.icon; const locked = !premium && !FREE_CARDS.includes(c.id); return (
        <button key={c.id} onClick={() => onPick(c)} className={cn("glass glow-card group relative flex flex-col gap-3 p-5 text-left transition hover:-translate-y-0.5", locked && "opacity-70")} aria-label={locked ? `${c.title} (needs credits)` : c.title}>
          {locked ? <span className="chip absolute right-4 top-4 !py-0.5 text-[11px] text-[#ffb84d]"><Lock size={11} />Credits</span> : !premium && c.id === "resume" ? <span className="chip absolute right-4 top-4 !py-0.5 text-[11px] text-[#c6ff3d]">{freeLeft ? "Free" : "Free used"}</span> : null}
          <span className={cn("grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-[#c6ff3d]/20 to-[#35e8ff]/20", locked ? "text-white/50" : "text-[#c6ff3d]")}><I size={22} /></span>
          <div><b className="text-base">{c.title}</b><p className="muted mt-1 text-sm">{c.desc}</p></div>
          <span className="mt-auto text-xs font-semibold text-[#35e8ff] opacity-0 transition group-hover:opacity-100">{locked ? "Unlock with credits →" : "Open →"}</span>
        </button>); })}
    </div>
  </div>);
}
function CreditsLink() { const { go } = useApp(); return <button className="btn btn-primary" onClick={() => go("billing")}>Get credits</button>; }

/* ================================================================= setup: resume → review → configure → generate */
function Setup({ card, opts, premium, init, onBack, onCreated }: { card: (typeof CARDS)[number]; opts: any; premium: boolean; init: any; onBack: () => void; onCreated: (id: string, mock: boolean) => void }) {
  const { me, guard, notify, go } = useApp();
  const resumes = useLoad<any[]>("/resumes");
  const job = useStreamJob();
  const mock = card.mode === "mock";
  const [rid, setRid] = useState<string>(init.resume || "");
  const [profile, setProfile] = useState<any>(null);
  const [reading, setReading] = useState("");
  const [profErr, setProfErr] = useState("");
  const [profLoading, setProfLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [roleSel, setRoleSel] = useState<string>("");
  const [customRole, setCustomRole] = useState(init.role || "");
  const [level, setLevel] = useState("4–6 years");
  const [difficulty, setDifficulty] = useState("Mixed");
  const [types, setTypes] = useState<string[]>(init.types || card.types || ["Mixed Interview"]);
  const [count, setCount] = useState(10);
  const [style, setStyle] = useState("Direct questions");
  const [pref, setPref] = useState(card.pref || "short");
  const [duration, setDuration] = useState(30);
  const [jd, setJd] = useState<string>(init.jd || "");
  const [focus, setFocus] = useState<string[]>([]);
  const [deep, setDeep] = useState(false);
  const [showProfile, setShowProfile] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);
  const jdRef = useRef<HTMLInputElement>(null);
  const role = (roleSel === "__custom" ? customRole : roleSel || customRole).trim();
  const n = count;
  const counts: number[] = opts?.counts || [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25];

  useEffect(() => { if (!rid && resumes.data?.length) setRid(resumes.data[0].id); }, [resumes.data]); // eslint-disable-line
  useEffect(() => { // pre-select the role passed from a job
    if (init.role && opts?.roles) setRoleSel(opts.roles.includes(init.role) ? init.role : "__custom");
  }, [opts]); // eslint-disable-line
  useEffect(() => {
    if (!rid) return;
    let dead = false;
    setProfLoading(true); setProfile(null); setProfErr("");
    api("/interview/profile", { method: "POST", json: { resume_id: rid, role } }).then((r) => { if (dead) return; setProfile(r.profile); setReading(r.reading); if (!roleSel && !customRole && r.profile.titles[0]) setCustomRole(r.profile.titles[0]); })
      .catch((e) => !dead && setProfErr(e instanceof Error ? e.message : "Could not read your resume.")).finally(() => !dead && setProfLoading(false));
    return () => { dead = true; };
  }, [rid]); // eslint-disable-line

  async function upload(f?: File | null) {
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { notify("Files can be up to 5 MB."); return; }
    setUploading(true);
    try { const fd = new FormData(); fd.append("file", f); const r = await api("/resumes", { method: "POST", body: fd }); await resumes.reload(); setRid(r.id); notify("Resume uploaded"); } catch (e) { guard(e); } finally { setUploading(false); }
  }
  async function uploadJd(f?: File | null) {
    if (!f) return;
    try { const fd = new FormData(); fd.append("file", f); const r = await api("/interview/jd", { method: "POST", body: fd }); setJd(r.text); notify("Job description added"); } catch (e) { guard(e); }
  }
  const upd = (fn: (p: any) => void) => setProfile((p: any) => { const c = structuredClone(p); fn(c); return c; });
  const toggleType = (t: string) => setTypes((cur) => t === "Mixed Interview" ? ["Mixed Interview"] : cur.includes(t) ? (cur.filter((x) => x !== t).length ? cur.filter((x) => x !== t) : ["Mixed Interview"]) : [...cur.filter((x) => x !== "Mixed Interview"), t]);
  const allSkills: string[] = profile ? GROUPS.flatMap(([g]) => profile.skills[g] || []) : [];

  const free = (me?.tier ?? 0) === 0 && (me?.free_interviews ?? 1) > 0 && n <= 10 && !deep;
  const cost = costOf(n, deep);
  const problems: string[] = [];
  if (!rid) problems.push("Choose or upload a resume.");
  if (role.length < 2) problems.push("Choose or enter the target job role.");
  if (n < counts[0] || n > counts[counts.length - 1]) problems.push(`Choose between ${counts[0]} and ${counts[counts.length - 1]} questions.`);
  if (card.id === "jd" && jd.trim().length < 40) problems.push("Paste or upload the job description (at least 40 characters).");
  if (jd.trim().length > 0 && jd.trim().length < 40) problems.push("The job description is very short — paste the full posting or clear it.");
  if (profile && !profile.summary && !profile.experience.length && !profile.projects.length && !allSkills.length) problems.push("Your profile is empty — add some experience, projects or skills above.");
  if (types.length === 1 && types[0] === "Project-Based" && profile && !profile.projects.length) problems.push("Project-based questions need at least one project or role in your profile.");

  async function generate() {
    const r = await job.run("/interview/sessions", { resume_id: rid, preset: card.id, mode: mock ? "mock" : "prep", profile, config: { role, level, difficulty, types, count: n, style, answer_pref: mock ? "criteria" : pref, duration, jd: jd.trim(), focus, deep } });
    if (r?.session_id) { notify(r.partial ? `Created with ${r.count} of ${r.requested} questions` : mock ? "Your mock interview is ready" : `${r.count} questions ready`); onCreated(r.session_id, mock); }
  }

  return (<>
    <Back onClick={onBack} />
    <div className="mb-4 flex items-center gap-3"><h2 className="text-xl font-bold">{card.title}</h2>{mock && <span className="chip text-[#ffb84d]"><Timer size={12} />Timed</span>}</div>
    <div className="space-y-5">
      {/* 1. resume */}
      <Card className="space-y-3">
        <h3 className="font-semibold">1 · Your resume</h3>
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[220px] flex-1"><span className="muted text-xs">Resume</span>
            {resumes.loading && !resumes.data ? <div className="skeleton mt-1 h-11" /> : resumes.data?.length ? <select className="input mt-1" value={rid} onChange={(e) => setRid(e.target.value)}>{resumes.data.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}</select> : <p className="muted mt-1 text-sm">No resume yet — upload one to begin.</p>}
          </label>
          <button className="btn" disabled={uploading} onClick={() => fileRef.current?.click()}>{uploading ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}Upload a new resume</button>
          <input ref={fileRef} type="file" hidden accept=".pdf,.docx,.png,.jpg,.jpeg" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
        </div>
        <p className="muted text-xs">PDF, Word, PNG or JPG up to 5 MB. Your resume stays private to you.</p>
        {profLoading && <div className="flex items-center gap-2 text-sm"><Loader2 size={15} className="animate-spin text-[#35e8ff]" />Reading your experience, projects and skills…</div>}
        {profErr && <p className="text-sm text-[#ff8c8c]">{profErr}</p>}
        {profile && <>
          <button className="flex w-full items-center justify-between text-left" onClick={() => setShowProfile(!showProfile)}><b className="text-sm">Review what we found <span className="muted font-normal">— edit anything before questions are written</span></b><ChevronDown size={16} className={cn("transition", showProfile && "rotate-180")} /></button>
          {reading === "basic" && <p className="rounded-lg border border-[#ffd37d]/30 p-2 text-xs text-[#ffd37d]">We used our quick reader for this resume, so please check the details below. Everything here comes from your resume; nothing was invented.</p>}
          {showProfile && <div className="space-y-4 border-t border-white/10 pt-3">
            <div className="grid gap-3 sm:grid-cols-[1fr_200px]"><label className="block"><span className="flex items-center justify-between gap-2"><span className="muted text-xs">Professional summary</span><AiImprove text={profile.summary || ""} label="Professional summary" onApply={(v) => upd((p) => { p.summary = v; })} /></span><textarea className="input mt-1 text-sm" rows={3} value={profile.summary} onChange={(e) => upd((p) => { p.summary = e.target.value; })} /></label>
              <label className="block"><span className="muted text-xs">Total experience</span><input className="input mt-1" value={profile.total_experience} placeholder="e.g. 4.5 years" onChange={(e) => upd((p) => { p.total_experience = e.target.value; })} /></label></div>
            <ChipEditor label="Job titles" items={profile.titles} onChange={(v) => upd((p) => { p.titles = v; })} ph="Add title" />
            <div className="grid gap-3 md:grid-cols-2">{GROUPS.map(([g, l]) => <ChipEditor key={g} label={l} items={profile.skills[g] || []} onChange={(v) => upd((p) => { p.skills[g] = v; })} />)}</div>
            <div className="space-y-2"><div className="flex items-center justify-between"><span className="text-sm font-semibold">Projects ({profile.projects.length})</span><button className="btn !py-1 text-xs" onClick={() => upd((p) => { p.projects.push({ name: "", domain: "", technologies: [], role: "", responsibilities: [], achievements: [] }); })}><Plus size={12} />Add project</button></div>
              {profile.projects.map((pr: any, i: number) => <div key={i} className="space-y-2 rounded-xl border border-white/10 p-3">
                <div className="grid gap-2 sm:grid-cols-3"><label className="block"><span className="muted text-xs">Project name</span><input className="input mt-1 text-sm" value={pr.name} onChange={(e) => upd((p) => { p.projects[i].name = e.target.value; })} /></label><label className="block"><span className="muted text-xs">Domain (optional)</span><input className="input mt-1 text-sm" value={pr.domain} onChange={(e) => upd((p) => { p.projects[i].domain = e.target.value; })} /></label><label className="block"><span className="muted text-xs">Your role (optional)</span><input className="input mt-1 text-sm" value={pr.role} onChange={(e) => upd((p) => { p.projects[i].role = e.target.value; })} /></label></div>
                <ChipEditor label="Technologies" items={pr.technologies} onChange={(v) => upd((p) => { p.projects[i].technologies = v; })} />
                <label className="block"><span className="flex items-center justify-between gap-2"><span className="muted text-xs">What you did (one per line)</span><AiImprove text={pr.responsibilities.join("\n")} label="Project responsibilities" onApply={(v) => upd((p) => { p.projects[i].responsibilities = v.split("\n").filter(Boolean); })} /></span><textarea className="input mt-1 text-sm" rows={3} value={pr.responsibilities.join("\n")} onChange={(e) => upd((p) => { p.projects[i].responsibilities = e.target.value.split("\n").filter(Boolean); })} /></label>
                <button className="btn !py-1 text-xs text-[#ff8c8c]" onClick={() => upd((p) => { p.projects.splice(i, 1); })}><Trash2 size={12} />Remove project</button></div>)}
              {!profile.projects.length && <p className="muted text-xs">No projects found. Add one so project questions can be written about your real work.</p>}</div>
            <div className="grid gap-3 md:grid-cols-2"><ChipEditor label="Certifications" items={profile.certifications} onChange={(v) => upd((p) => { p.certifications = v; })} /><ChipEditor label="Domains you have worked in" items={profile.domains} onChange={(v) => upd((p) => { p.domains = v; })} /></div>
            {profile.suggested?.length > 0 && <div className="rounded-xl border border-[#35e8ff]/25 bg-[#35e8ff]/5 p-3"><div className="text-sm font-semibold text-[#35e8ff]">Suggested areas to prepare <span className="muted font-normal">— common for this role, NOT on your resume</span></div><div className="mt-2 flex flex-wrap gap-1.5">{profile.suggested.map((s: string) => <button key={s} className={cn("chip cursor-pointer text-xs", focus.includes(s) && "!border-[#c6ff3d] text-[#c6ff3d]")} onClick={() => setFocus((f) => f.includes(s) ? f.filter((x) => x !== s) : [...f, s])}>{focus.includes(s) ? "✓ " : "+ "}{s}</button>)}</div><p className="muted mt-2 text-[11px]">Tap to add one as a focus area. These are practice topics, never presented as your experience.</p></div>}
          </div>}
        </>}
      </Card>

      {/* 2. configuration */}
      <Card className="space-y-4">
        <h3 className="font-semibold">2 · Interview settings</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="block"><span className="muted text-xs">Target job role</span><select className="input mt-1" value={roleSel} onChange={(e) => setRoleSel(e.target.value)}><option value="">{customRole && roleSel === "" ? `From your resume: ${customRole}` : "Choose a role…"}</option>{opts?.roles.map((r: string) => <option key={r}>{r}</option>)}<option value="__custom">Other (type your own)…</option></select></label>
          {(roleSel === "__custom" || (roleSel === "" && customRole)) && <label className="block"><span className="muted text-xs">Custom role</span><input className="input mt-1" value={customRole} maxLength={120} placeholder="e.g. Test Architect" onChange={(e) => { setCustomRole(e.target.value); if (roleSel === "") setRoleSel("__custom"); }} /></label>}
          <Sel label="Experience level" value={level} onChange={setLevel} items={opts?.levels || []} />
          <Sel label="Difficulty" value={difficulty} onChange={setDifficulty} items={opts?.difficulties || []} />
        </div>
        <div><span className="muted text-xs">Interview type {mock ? "" : premium ? "(choose one or more)" : "(free plan: mixed interview)"}</span><div className="mt-1 flex flex-wrap gap-1.5">{opts?.types.map((t: string) => { const lock = !premium && t !== "Mixed Interview"; return <button key={t} disabled={lock} title={lock ? "Needs credits" : ""} className={cn("chip", lock ? "cursor-not-allowed opacity-50" : "cursor-pointer", types.includes(t) && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")} onClick={() => toggleType(t)} aria-pressed={types.includes(t)}>{lock && <Lock size={10} />}{t}</button>; })}</div></div>
        <div className="grid gap-3 md:grid-cols-3">
          <QuestionCount value={count} onChange={setCount} counts={counts} premium={premium} />
          {mock && <div><span className="muted text-xs">Interview duration</span><div className="mt-1 flex flex-wrap gap-1.5">{opts?.durations.map((d: number) => <button key={d} className={cn("chip cursor-pointer", duration === d && "!border-[#c6ff3d] !bg-[#c6ff3d]/10 text-[#c6ff3d]")} onClick={() => setDuration(d)}>{d} min</button>)}</div><span className="muted text-[11px]">{n} questions, one at a time, with a countdown.</span></div>}
          <Sel label="Question style" value={style} onChange={setStyle} items={opts?.styles || []} />
          {!mock && <label className="block"><span className="muted text-xs">What to include with each question</span><select className="input mt-1" value={pref} onChange={(e) => setPref(e.target.value)}>{opts?.answer_prefs.map((a: any) => { const lock = !premium && !["questions", "short"].includes(a.id); return <option key={a.id} value={a.id} disabled={lock}>{a.label}{lock ? " (needs credits)" : ""}</option>; })}</select></label>}
          {!mock && <div><span className="muted text-xs">Practice session length</span><div className="mt-1 flex flex-wrap gap-1.5">{opts?.durations.map((d: number) => <button key={d} className={cn("chip cursor-pointer", duration === d && "!border-[#c6ff3d] !bg-[#c6ff3d]/10 text-[#c6ff3d]")} onClick={() => setDuration(d)}>{d} min</button>)}</div></div>}
        </div>
        <ChipEditor label="Focus skills (optional) — pick from your resume or type any technology" items={focus} onChange={setFocus} ph="Add a skill" />
        {allSkills.length > 0 && <div className="flex flex-wrap gap-1.5">{allSkills.slice(0, 24).filter((s) => !focus.includes(s)).map((s) => <button key={s} className="chip cursor-pointer !py-0.5 text-[11px]" onClick={() => setFocus((f) => [...f, s])}>+ {s}</button>)}</div>}
      </Card>

      {/* 3. job description */}
      <Card className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">3 · Job description {card.id === "jd" ? <span className="text-xs font-normal text-[#ffd37d]">(required)</span> : <span className="muted text-xs font-normal">(optional)</span>}</h3>
          <div className="flex gap-2"><button className="btn !py-1 text-xs" disabled={!premium} onClick={() => jdRef.current?.click()}><Upload size={13} />Upload PDF, Word or text</button>{jd && <button className="btn !py-1 text-xs" onClick={() => setJd("")}><X size={13} />Clear</button>}</div></div>
        <input ref={jdRef} type="file" hidden accept=".pdf,.docx,.txt" onChange={(e) => { uploadJd(e.target.files?.[0]); e.target.value = ""; }} />
        {premium ? <textarea className="input min-h-28 text-sm" maxLength={12000} placeholder="Paste the job description to get questions for that exact role. We compare it with your resume and ask about the gaps as preparation questions — never as experience you have." value={jd} onChange={(e) => setJd(e.target.value)} />
          : <p className="flex items-center gap-2 text-sm text-[#ffd37d]"><Lock size={14} />Tailoring questions to a job description needs credits. <button className="text-[#35e8ff] underline" onClick={() => go("billing")}>Get credits</button></p>}
      </Card>

      {/* 4. generate */}
      <Card className="space-y-3">
        <label className={cn("flex items-start gap-2 text-sm", premium ? "cursor-pointer" : "cursor-not-allowed opacity-60")}><input type="checkbox" className="mt-1" disabled={!premium} checked={deep} onChange={(e) => setDeep(e.target.checked)} /><span>{!premium && <Lock size={12} className="mr-1 inline text-[#ffb84d]" />}<b>Deep reasoning</b> <span className="muted">— uses our most advanced model for the hardest, most insightful questions. Slower (up to a few minutes) and costs 1 extra credit.</span></span></label>
        {problems.length > 0 && <ul className="space-y-1 text-xs text-[#ffd37d]">{problems.map((p) => <li key={p}>• {p}</li>)}</ul>}
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn btn-primary" disabled={job.running || problems.length > 0 || profLoading} onClick={generate}>{job.running ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}{mock ? `Create mock interview (${n} questions)` : `Generate ${n} questions`}</button>
          {free ? <CreditTag free="Your free interview session" /> : <CreditTag cost={cost} />}
          <span className="muted text-xs">{free ? "This one is on us." : `Credits left: ${me?.credits ?? 0}. If anything fails, your credit comes back automatically.`}</span>
        </div>
      </Card>
      {job.running && <AgentProgress pct={job.pct} label={job.label} steps={["Reading your profile", "Comparing the job description", "Writing your questions", "Checking every question", "Saving your session"]} title={mock ? "Preparing your mock interview" : "Writing your questions"} />}
    </div>
  </>);
}

/* ================================================================= feedback card (shared by practice and mock) */
function FeedbackCard({ f, compact }: { f: any; compact?: boolean }) {
  return (
    <div className="space-y-3 rounded-xl border border-white/10 bg-white/[.03] p-4 text-sm">
      <div className="flex items-center gap-4"><ScoreRing score={Math.round(f.score * 10)} size={64} label={`${f.score}/10`} /><div><b className={tone(f.score)}>{f.score >= 7.5 ? "Strong answer" : f.score >= 5.5 ? "Good start" : "Needs work"}</b><p className="muted">{f.verdict}</p></div></div>
      {f.strengths?.length > 0 && <div><div className="text-xs font-semibold text-[#c6ff3d]">What worked</div><ul className="muted mt-1 list-disc space-y-0.5 pl-5">{f.strengths.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
      {f.improvements?.length > 0 && <div><div className="text-xs font-semibold text-[#ffd37d]">How to improve</div><ul className="muted mt-1 list-disc space-y-0.5 pl-5">{f.improvements.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
      {!compact && f.missing_points?.length > 0 && <div><div className="text-xs font-semibold text-[#ff9aa8]">Points you missed</div><ul className="muted mt-1 list-disc space-y-0.5 pl-5">{f.missing_points.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
      {f.better_answer && <details><summary className="cursor-pointer text-xs font-semibold text-[#35e8ff]">See a stronger answer</summary><div className="mt-2 rounded-lg bg-black/20 p-3"><Md text={f.better_answer} /></div></details>}
      {f.follow_up && <div className="rounded-lg border border-[#35e8ff]/25 p-3"><span className="text-xs font-semibold text-[#35e8ff]">Interviewer follow-up: </span>{f.follow_up}</div>}
    </div>
  );
}

/* ================================================================= a session: questions, practice, export */
function SessionView({ id, premium, onUpsell, onBack, onAsk, onMock }: { id: string; premium: boolean; onUpsell: (f: string) => void; onBack: () => void; onAsk: (t: string) => void; onMock: () => void }) {
  const { guard, notify, refresh } = useApp();
  const q = useLoad<any>(`/interview/sessions/${id}`);
  const [sess, setSess] = useState<any>(null);
  const [cat, setCat] = useState("all");
  const [search, setSearch] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [draft, setDraftRaw] = useState<Record<string, string>>(() => keep.get(`rk_iv_draft_${id}`, {}));
  const setDraft = (d: Record<string, string> | ((d: Record<string, string>) => Record<string, string>)) => setDraftRaw((cur) => { const n = typeof d === "function" ? d(cur) : d; keep.set(`rk_iv_draft_${id}`, n); return n; });
  const [busy, setBusy] = useState("");
  const [report, setReport] = useState<any>(null);
  const [exportOpen, setExportOpen] = useState(false);
  useEffect(() => { if (q.data) { setSess(q.data); if (q.data.report) setReport(q.data.report); } }, [q.data]);
  if (q.loading && !sess) return <><Back onClick={onBack} label="History" /><Skeleton rows={3} /></>;
  if (!sess) return <><Back onClick={onBack} label="History" /><Card><p className="muted text-sm">{q.error || "That session could not be found."}</p></Card></>;

  const answered = Object.keys(sess.answers || {}).length;
  const cats = [...new Set<string>(sess.questions.map((x: any) => x.category))];
  const list = sess.questions.filter((x: any) => (cat === "all" || x.category === cat) && (!savedOnly || sess.saved.includes(x.id)) && (!search || (x.question + (x.answer || "")).toLowerCase().includes(search.toLowerCase())));
  async function toggleSave(qid: string) {
    const on = !sess.saved.includes(qid);
    setSess((s: any) => ({ ...s, saved: on ? [...s.saved, qid] : s.saved.filter((x: string) => x !== qid) }));
    try { await api(`/interview/sessions/${id}/save`, { method: "POST", json: { qid, saved: on } }); } catch (e) { guard(e); q.reload(); }
  }
  async function submit(qid: string) {
    setBusy(qid);
    try { const r = await api(`/interview/sessions/${id}/answer`, { method: "POST", json: { qid, answer: draft[qid] || "" } }); setSess((s: any) => ({ ...s, answers: { ...s.answers, [qid]: { text: draft[qid], feedback: r.feedback } }, status: s.status === "completed" ? "completed" : "in_progress" })); setDraft((d) => ({ ...d, [qid]: "" })); await refresh(); } catch (e) { guard(e); } finally { setBusy(""); }
  }
  async function exportAs(format: string) {
    setExportOpen(false);
    try { const d = await api(`/interview/sessions/${id}/export`, { method: "POST", json: { format } }); saveFile(d.url, d.filename); } catch (e) { guard(e); }
  }
  async function finish() { setBusy("finish"); try { const r = await api(`/interview/sessions/${id}/finish`, { method: "POST" }); setReport(r); setSess((s: any) => ({ ...s, status: "completed" })); await refresh(); } catch (e) { guard(e); } finally { setBusy(""); } }
  async function rename() { const t = prompt("Rename this session", sess.title); if (!t?.trim()) return; try { await api(`/interview/sessions/${id}`, { method: "PATCH", json: { title: t } }); setSess((s: any) => ({ ...s, title: t.trim() })); } catch (e) { guard(e); } }

  return (<>
    <Back onClick={onBack} label="History" />
    <Card className="hud mb-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0"><div className="flex items-center gap-2"><h2 className="truncate text-xl font-bold">{sess.title}</h2><button className="btn !p-1.5" aria-label="Rename" onClick={rename}><Pencil size={13} /></button></div>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs"><span className="chip">{sess.config.role}</span><span className="chip">{sess.config.level}</span><span className="chip">{sess.config.difficulty}</span><span className="chip">{sess.questions.length} questions</span>{sess.jd_analysis && <span className="chip text-[#35e8ff]">Tailored to a job</span>}</div></div>
        <div className="relative flex flex-wrap gap-2">
          <button className="btn" onClick={() => (premium ? setExportOpen(!exportOpen) : onUpsell("Exporting"))}>{premium ? <Download size={15} /> : <Lock size={14} />}Export</button>
          {exportOpen && <div className="glass absolute right-0 top-11 z-20 w-48 p-1.5">{[["pdf", "PDF document"], ["md", "Markdown (.md)"], ["txt", "Plain text (.txt)"]].map(([f, l]) => <button key={f} className="w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-white/10" onClick={() => exportAs(f)}>{l}</button>)}</div>}
          {sess.mode === "mock" && sess.status !== "completed" && <button className="btn btn-primary" onClick={onMock}><Play size={15} />Resume mock interview</button>}
          <button className="btn btn-primary" disabled={busy === "finish" || !answered} title={answered ? "" : "Answer at least one question first"} onClick={finish}>{busy === "finish" ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}Finish &amp; get report</button>
        </div>
      </div>
      <div className="mt-4"><div className="flex justify-between text-xs"><span>Answered {answered} of {sess.questions.length}</span><span className="muted">Saved: {sess.saved.length}</span></div><div className="bar mt-1 !h-2"><i style={{ width: `${(answered / sess.questions.length) * 100}%` }} /></div></div>
    </Card>
    {sess.jd_analysis && (sess.jd_analysis.gaps.length > 0 || sess.jd_analysis.matched.length > 0) && <Card className="mb-4"><b className="text-sm">How this job compares with your resume</b>
      <div className="mt-2 grid gap-3 text-xs md:grid-cols-2"><div><div className="muted">Required by the job and on your resume</div><div className="mt-1 flex flex-wrap gap-1">{sess.jd_analysis.matched.map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}</div></div><div><div className="muted">Required by the job, not on your resume (prepare for these)</div><div className="mt-1 flex flex-wrap gap-1">{sess.jd_analysis.gaps.map((s: string) => <span key={s} className="chip text-[#ffd37d]">{s}</span>)}</div></div></div></Card>}
    {report && <ReportCard r={report} />}
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <button className={cn("chip cursor-pointer", cat === "all" && "!border-[#35e8ff] text-[#35e8ff]")} onClick={() => setCat("all")}>All</button>
      {cats.map((c) => <button key={c} className={cn("chip cursor-pointer", cat === c && "!border-[#35e8ff] text-[#35e8ff]")} onClick={() => setCat(c)}>{CAT[c] || c}</button>)}
      <button className={cn("chip cursor-pointer", savedOnly && "!border-[#ffd37d] text-[#ffd37d]")} onClick={() => setSavedOnly(!savedOnly)}><Bookmark size={11} />Saved</button>
      <input className="input ml-auto !w-52 !py-1.5 text-sm" placeholder="Search questions" aria-label="Search questions" value={search} onChange={(e) => setSearch(e.target.value)} />
      <button className="btn !py-1.5 text-xs" onClick={() => setOpen(Object.fromEntries(list.map((x: any) => [x.id, !list.every((y: any) => open[y.id])])))}>{list.every((y: any) => open[y.id]) ? "Collapse all" : "Expand all"}</button>
    </div>
    <ul className="space-y-3">
      {list.map((x: any) => { const isOpen = !!open[x.id]; const a = sess.answers[x.id]; const n = sess.questions.indexOf(x) + 1; return (
        <li key={x.id} className="glass overflow-hidden">
          <div className="flex items-start gap-3 p-4">
            <button className="flex min-w-0 flex-1 items-start gap-3 text-left" aria-expanded={isOpen} onClick={() => setOpen({ ...open, [x.id]: !isOpen })}>
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full border border-white/20 font-mono text-xs">{n}</span>
              <span className="min-w-0"><span className="block font-semibold">{x.question}</span>
                <span className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]"><span className="chip !py-0.5">{CAT[x.category] || x.category}</span><span className="chip !py-0.5 capitalize">{x.difficulty}</span>
                  {x.source === "resume" && <span className="chip !py-0.5 text-[#c6ff3d]" title="This question is about something on your resume">✓ From your resume: {x.basis}</span>}{x.source === "jd" && <span className="chip !py-0.5 text-[#35e8ff]">Job description</span>}{x.source === "role" && <span className="chip !py-0.5" title="A common question for this role, not based on your resume">General role question</span>}
                  {a && <span className={cn("chip !py-0.5 font-mono", tone(a.feedback.score))}>{a.feedback.score}/10</span>}</span></span>
              <ChevronDown size={16} className={cn("ml-auto mt-1 shrink-0 text-[#35e8ff] transition", isOpen && "rotate-180")} />
            </button>
            <button className="btn !p-1.5" aria-label={sess.saved.includes(x.id) ? "Unsave question" : "Save question"} aria-pressed={sess.saved.includes(x.id)} onClick={() => toggleSave(x.id)}>{sess.saved.includes(x.id) ? <BookmarkCheck size={15} className="text-[#ffd37d]" /> : <Bookmark size={15} />}</button>
          </div>
          {isOpen && <div className="space-y-4 border-t border-white/10 bg-white/[.02] p-4 text-sm">
            {x.answer && <div><div className="mb-1 text-xs font-semibold text-[#35e8ff]">Model answer</div><Md text={x.answer} /></div>}
            {x.explanation && <div><div className="mb-1 text-xs font-semibold text-[#35e8ff]">Why</div><Md text={x.explanation} /></div>}
            {x.code?.snippet && <div><div className="mb-1 flex items-center justify-between text-xs font-semibold text-[#35e8ff]"><span>Code{x.code.language ? ` (${x.code.language})` : ""}</span><button className="btn !p-1" aria-label="Copy code" onClick={() => { navigator.clipboard.writeText(x.code.snippet); notify("Copied"); }}><Copy size={12} /></button></div><pre className="overflow-auto rounded-xl border border-white/10 bg-black/30 p-3 text-[12px]"><code>{x.code.snippet}</code></pre></div>}
            {x.criteria?.length > 0 && <div><div className="mb-1 text-xs font-semibold text-[#35e8ff]">What a strong answer covers</div><ul className="muted list-disc space-y-0.5 pl-5">{x.criteria.map((c: string) => <li key={c}>{c}</li>)}</ul></div>}
            {x.follow_ups?.length > 0 && <div><div className="mb-1 text-xs font-semibold text-[#ffd37d]">Follow-up questions to expect</div><ul className="muted list-disc space-y-0.5 pl-5">{x.follow_ups.map((c: string) => <li key={c}>{c}</li>)}</ul></div>}
            <div className="space-y-2 border-t border-white/10 pt-3">
              <div className="text-xs font-semibold">Practise your answer</div>
              {a && <div className="space-y-2"><div className="rounded-lg bg-black/20 p-3 text-xs"><span className="muted">Your answer: </span>{a.text}</div><FeedbackCard f={a.feedback} /></div>}
              <textarea className="input min-h-24 text-sm" maxLength={6000} placeholder={a ? "Try again with an improved answer…" : "Type your answer as you would say it in the interview…"} value={draft[x.id] || ""} onChange={(e) => setDraft({ ...draft, [x.id]: e.target.value })} aria-label={`Your answer to question ${n}`} />
              <div className="flex flex-wrap items-center gap-2"><AiImprove text={draft[x.id] || ""} label="Your answer" onApply={(v) => setDraft((d) => ({ ...d, [x.id]: v }))} /><button className="btn btn-primary" disabled={busy === x.id || (draft[x.id] || "").trim().length < 5} onClick={() => submit(x.id)}>{busy === x.id ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}Get feedback</button>
                <button className="btn" onClick={() => onAsk(`Help me answer this interview question: "${x.question}"`)}>{premium ? <MessagesSquare size={15} /> : <Lock size={14} />}Ask AI about this</button><span className="muted text-[11px]">{(draft[x.id] || "").length}/6000</span></div>
            </div>
          </div>}
        </li>); })}
      {!list.length && <Empty text={savedOnly ? "You have not saved any questions here yet." : "No questions match your filters."} />}
    </ul>
  </>);
}

function ReportCard({ r }: { r: any }) {
  return (
    <Card className="hud mb-4 space-y-4">
      <div className="flex flex-wrap items-center gap-5"><ScoreRing score={r.average === null ? 0 : Math.round(r.average * 10)} size={96} label={r.average === null ? "—" : `${r.average}/10`} />
        <div className="min-w-[220px] flex-1"><div className="flex items-center gap-2"><b className="text-lg">Interview report</b><span className={cn("chip", r.average === null ? "" : tone(r.average))}>{r.readiness}</span></div><p className="muted mt-1 text-sm">{r.summary}</p></div></div>
      {Object.keys(r.by_category || {}).length > 0 && <div className="grid gap-2.5 sm:grid-cols-2">{Object.entries<number>(r.by_category).map(([k, v]) => <div key={k}><div className="flex justify-between text-xs"><span>{CAT[k] || k}</span><span className={cn("font-mono", tone(v))}>{v}/10</span></div><div className="bar !h-2"><i style={{ width: `${v * 10}%` }} /></div></div>)}</div>}
      <div className="grid gap-4 text-sm md:grid-cols-3">
        {r.strengths?.length > 0 && <div><div className="text-xs font-semibold text-[#c6ff3d]">Strengths</div><ul className="muted mt-1 list-disc space-y-1 pl-5">{r.strengths.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
        {r.focus_areas?.length > 0 && <div><div className="text-xs font-semibold text-[#ffd37d]">Focus areas</div><ul className="muted mt-1 list-disc space-y-1 pl-5">{r.focus_areas.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
        {r.study_plan?.length > 0 && <div><div className="text-xs font-semibold text-[#35e8ff]">Study plan</div><ul className="muted mt-1 list-disc space-y-1 pl-5">{r.study_plan.map((x: string) => <li key={x}>{x}</li>)}</ul></div>}
      </div>
    </Card>
  );
}

/* ================================================================= mock interview room */
function MockRoom({ id, onBack, onReview }: { id: string; onBack: () => void; onReview: () => void }) {
  const { guard, notify, refresh } = useApp();
  const q = useLoad<any>(`/interview/sessions/${id}`);
  const [sess, setSess] = useState<any>(null);
  const [idx, setIdx] = useState(0);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [fb, setFb] = useState<any>(null);
  const [report, setReport] = useState<any>(null);
  const [left, setLeft] = useState<number | null>(null);
  const ended = useRef(false);
  useEffect(() => {
    if (!q.data) return;
    setSess(q.data);
    if (q.data.report && q.data.status === "completed") setReport(q.data.report);
    const next = q.data.questions.findIndex((x: any) => !q.data.answers[x.id]);
    setIdx(next < 0 ? q.data.questions.length - 1 : next);
    setLeft((q.data.config.duration || 30) * 60);
  }, [q.data]);
  useEffect(() => { if (left === null || report) return; const t = setInterval(() => setLeft((s) => (s === null ? s : Math.max(0, s - 1))), 1000); return () => clearInterval(t); }, [left === null, !!report]); // eslint-disable-line
  const finish = useCallback(async () => {
    if (ended.current) return; ended.current = true;
    try { setReport(await api(`/interview/sessions/${id}/finish`, { method: "POST" })); await refresh(); } catch (e) { ended.current = false; guard(e); }
  }, [id]); // eslint-disable-line
  useEffect(() => { if (left === 0 && !report && sess) { notify("Time is up — wrapping up your interview."); finish(); } }, [left]); // eslint-disable-line

  // ---- voice: the interviewer speaks every question and the candidate can answer out loud
  const pref = <T,>(k: string, d: T): T => { try { const v = localStorage.getItem(k); return v === null ? d : (JSON.parse(v) as T); } catch { return d; } };
  const [voiceOn, setVoiceOn] = useState<boolean>(() => pref("rn_voice_on", true));
  const [voice, setVoice] = useState<string>(() => pref("rn_voice", "Jason"));
  const [say, setSay] = useState<"idle" | "loading" | "playing" | "blocked">("idle");
  const [mic, setMic] = useState<"idle" | "recording" | "transcribing">("idle");
  const [micSec, setMicSec] = useState(0);
  const speaker = useRef<Speaker | null>(null); const recorder = useRef<AnswerRecorder | null>(null); const greeted = useRef(false);
  const canVoice = voiceSupported();
  const speak = useCallback((text: string) => {
    if (!voiceOn) return;
    speaker.current ??= new Speaker();
    speaker.current.say(text, voice, (st) => setSay(st === "done" ? "idle" : st)).catch((e) => { setSay("idle"); if (e instanceof ApiFailure && e.status === 402) setVoiceOn(false); else notify("The interviewer voice is not available right now. You can read the question on screen."); });
  }, [voiceOn, voice]); // eslint-disable-line
  const curId = sess?.questions?.[idx]?.id as string | undefined;
  useEffect(() => { // read each new question aloud (the first one with a short welcome)
    if (!sess || report || !voiceOn || !curId || fb) return;
    const question = sess.questions[idx].question as string;
    const intro = greeted.current ? "" : `Hello, and welcome to your mock interview${sess.config?.role ? ` for the ${sess.config.role} role` : ""}. Let us begin. `;
    greeted.current = true;
    speak(`${intro}Question ${idx + 1}. ${question}`);
  }, [curId, voiceOn, !!report]); // eslint-disable-line
  useEffect(() => () => { speaker.current?.stop(); recorder.current?.cancel(); }, []);
  useEffect(() => { if (mic !== "recording") return; const t = setInterval(() => setMicSec((n) => n + 1), 1000); return () => clearInterval(t); }, [mic]);
  useEffect(() => { if (mic === "recording" && micSec >= MAX_ANSWER_SECONDS) stopMic(); }, [micSec]); // eslint-disable-line
  async function startMic() {
    speaker.current?.stop(); setSay("idle");
    try { recorder.current ??= new AnswerRecorder(); await recorder.current.start(); setMicSec(0); setMic("recording"); }
    catch { notify("We could not use your microphone. Allow microphone access in the browser, or type your answer."); }
  }
  async function stopMic() {
    if (mic !== "recording" || !recorder.current) return;
    setMic("transcribing");
    try {
      const text = await transcribeAnswer(await recorder.current.stop());
      if (!text) notify("We could not hear anything. Please try again, a little closer to the microphone.");
      else setAnswer((a) => (a.trim() ? `${a.trim()} ${text}` : text));
    } catch (e) { guard(e); } finally { setMic("idle"); }
  }
  const toggleVoice = () => { const on = !voiceOn; setVoiceOn(on); try { localStorage.setItem("rn_voice_on", JSON.stringify(on)); } catch {} if (!on) { speaker.current?.stop(); setSay("idle"); } };
  const pickVoice = (v: string) => { setVoice(v); try { localStorage.setItem("rn_voice", JSON.stringify(v)); } catch {} };

  if (q.loading && !sess) return <><Back onClick={onBack} /><Skeleton rows={3} /></>;
  if (!sess) return <><Back onClick={onBack} /><Card><p className="muted text-sm">{q.error || "That interview could not be found."}</p></Card></>;
  if (report) return <><Back onClick={onBack} /><ReportCard r={report} /><div className="flex gap-2"><button className="btn btn-primary" onClick={onReview}>Review every question and answer</button><button className="btn" onClick={onBack}>Back to Interview Studio</button></div></>;

  const cur = sess.questions[idx];
  const answered = Object.keys(sess.answers).length;
  const mm = left === null ? "--:--" : `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
  async function submit() {
    setBusy(true);
    try { const r = await api(`/interview/sessions/${id}/answer`, { method: "POST", json: { qid: cur.id, answer } }); setFb(r.feedback); setSess((s: any) => ({ ...s, answers: { ...s.answers, [cur.id]: { text: answer, feedback: r.feedback } } })); await refresh(); speak(`Your score is ${r.feedback.score} out of 10. ${r.feedback.verdict || ""} ${r.feedback.follow_up ? `Follow up question: ${r.feedback.follow_up}` : ""}`); } catch (e) { guard(e); } finally { setBusy(false); }
  }
  const next = () => { setFb(null); setAnswer(""); if (idx + 1 < sess.questions.length) setIdx(idx + 1); else finish(); };
  return (<>
    <Back onClick={onBack} />
    <Card className="mb-4 flex flex-wrap items-center justify-between gap-4">
      <div><b>{sess.title}</b><div className="muted text-xs">Question {idx + 1} of {sess.questions.length} · {answered} answered</div></div>
      <div className="flex items-center gap-3"><span className={cn("chip font-mono text-base", left !== null && left < 120 && "!border-[#ff8c8c] text-[#ff8c8c]")} aria-label="Time left"><Timer size={14} />{mm}</span><button className="btn" onClick={finish}><Square size={14} />End interview</button></div>
      <div className="bar !h-2 w-full"><i style={{ width: `${(answered / sess.questions.length) * 100}%` }} /></div>
    </Card>
    <div className="space-y-4">
      <div className="flex gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] text-[#04110a]"><Mic size={18} /></span>
        <div className="glass max-w-3xl p-4"><div className="muted mb-1 text-xs">Interviewer · {CAT[cur.category] || cur.category}</div><p className="text-base font-semibold">{cur.question}</p></div></div>
      {canVoice && <div className="ml-[52px] flex flex-wrap items-center gap-2 text-xs" aria-label="Interviewer voice">
        <button className="btn !py-1" onClick={toggleVoice} aria-pressed={voiceOn}>{voiceOn ? <Volume2 size={14} /> : <VolumeX size={14} />}{voiceOn ? "Interviewer voice on" : "Interviewer voice off"}</button>
        {voiceOn && <><button className="btn !py-1" disabled={say === "loading"} onClick={() => speak(`Question ${idx + 1}. ${cur.question}`)}>{say === "loading" ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}{say === "blocked" ? "Tap to hear the question" : "Replay question"}</button>
          <select className="input !w-auto !py-1 text-xs" value={voice} onChange={(e) => pickVoice(e.target.value)} aria-label="Interviewer voice">{INTERVIEWER_VOICES.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}</select>
          {say === "playing" && <span className="chip text-[#35e8ff]"><Volume2 size={12} />Speaking…</span>}</>}
      </div>}
      {fb ? <>
        <div className="ml-[52px] rounded-xl border border-white/10 bg-white/[.03] p-3 text-sm"><span className="muted text-xs">Your answer</span><p className="mt-1">{sess.answers[cur.id]?.text}</p></div>
        <div className="ml-[52px]"><FeedbackCard f={fb} /></div>
        <div className="ml-[52px] flex gap-2"><button className="btn btn-primary" onClick={next}>{idx + 1 < sess.questions.length ? "Next question" : "Finish & see report"}</button></div>
      </> : <div className="ml-[52px] space-y-2">
        <textarea className="input min-h-36 text-sm" maxLength={6000} autoFocus value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="Answer as you would in a real interview…" aria-label="Your answer" />
        {canVoice && <div className="flex flex-wrap items-center gap-2">
          {mic === "idle" && <button className="btn btn-primary" disabled={busy} onClick={startMic}><Mic size={15} />Answer by voice</button>}
          {mic === "recording" && <><span className="chip font-mono text-[#ff8c8c]"><span className="h-2 w-2 animate-pulse rounded-full bg-[#ff5d5d]" />Recording {String(Math.floor(micSec / 60)).padStart(2, "0")}:{String(micSec % 60).padStart(2, "0")}</span><button className="btn btn-primary" onClick={stopMic}><Square size={14} />Stop and use my answer</button></>}
          {mic === "transcribing" && <span className="chip text-[#35e8ff]"><Loader2 size={13} className="animate-spin" />Writing down what you said…</span>}
          <span className="muted text-[11px]">Speak your answer, then check the text below. You can edit it before you submit.</span></div>}
        <div className="flex flex-wrap items-center gap-2"><AiImprove text={answer} label="Your answer" onApply={setAnswer} /><button className="btn btn-primary" disabled={busy || answer.trim().length < 5} onClick={submit}>{busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}Submit answer</button><button className="btn" disabled={busy} onClick={next}>Skip</button><span className="muted text-[11px]">{answer.length}/6000</span></div>
      </div>}
    </div>
  </>);
}

/* ================================================================= Ask Interview AI */
type Msg = { role: "user" | "assistant"; content: string };
const SUGGESTIONS = ["How do I answer “Tell me about yourself”?", "Give me 5 tricky questions on REST API testing, with answers.", "Explain the STAR method with an example.", "How should I explain a project I led in an interview?", "What should I ask the interviewer at the end?", "Show me a coding question on string manipulation with a solution."];
function Chat({ seed, sid, onBack, backLabel }: { seed?: string; sid?: string; onBack: () => void; backLabel?: string }) {
  const { guard, refresh } = useApp();
  const sessions = useLoad<any[]>("/interview/sessions");
  const chatKey = `rk_iv_chat_${sid || "free"}`;
  const [msgs, setMsgs] = useState<Msg[]>(() => keep.get<Msg[]>(chatKey, []).filter((m) => m.content)); // the conversation survives going back and forth
  const [input, setInput] = useState(seed || "");
  const [ctx, setCtx] = useState(sid || "");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const ctl = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs]);
  useEffect(() => { if (!busy) keep.set(chatKey, msgs.slice(-40)); }, [msgs, busy]); // eslint-disable-line
  useEffect(() => () => ctl.current?.abort(), []);

  async function send(text: string) {
    const t = text.trim(); if (!t || busy) return;
    const history: Msg[] = [...msgs, { role: "user", content: t }];
    setMsgs([...history, { role: "assistant", content: "" }]); setInput(""); setBusy(true); setNote("");
    const c = new AbortController(); ctl.current = c;
    let got = false;
    try {
      await streamEvents("/interview/chat", { messages: history, session_id: ctx || undefined }, (e) => {
        if (e.type === "delta") { got = true; setMsgs((m) => { const x = [...m]; x[x.length - 1] = { role: "assistant", content: x[x.length - 1].content + e.text }; return x; }); }
        else if (e.type === "notice") setNote(e.text);
        else if (e.type === "error") throw new ApiFailure(e.status || 500, e.code || "error", e.message || "Something went wrong.");
      }, c.signal);
    } catch (e) { setMsgs((m) => (got ? m : m.slice(0, -1))); if (!got) setInput(t); guard(e); }
    finally { setBusy(false); ctl.current = null; refresh(); }
  }
  const stop = () => ctl.current?.abort();
  return (<>
    <Back onClick={onBack} label={backLabel} />
    <Card className="mb-4 flex flex-wrap items-center gap-3">
      <MessagesSquare className="text-[#35e8ff]" /><div className="min-w-[180px] flex-1"><b>Ask Interview AI</b><p className="muted text-xs">Ask about questions, answers, concepts, coding, behavioural and HR topics, or practise out loud in writing.</p></div>
      <label className="flex items-center gap-2 text-xs"><span className="muted">Context</span><select className="input !w-56 !py-1.5 text-sm" value={ctx} onChange={(e) => setCtx(e.target.value)} aria-label="Interview context"><option value="">General (no resume)</option>{sessions.data?.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}</select></label>
      {msgs.length > 0 && <button className="btn !py-1.5 text-sm" disabled={busy} onClick={() => setMsgs([])}><Trash2 size={13} />Clear</button>}
    </Card>
    <div className="glass min-h-[40vh] space-y-4 p-4" aria-live="polite">
      {!msgs.length && <div className="py-6 text-center"><Sparkles className="mx-auto text-[#35e8ff]" /><p className="muted mt-2 text-sm">Try one of these to get started:</p><div className="mt-3 flex flex-wrap justify-center gap-2">{SUGGESTIONS.map((s) => <button key={s} className="chip cursor-pointer text-xs hover:!border-[#35e8ff]" onClick={() => send(s)}>{s}</button>)}</div></div>}
      {msgs.map((m, i) => <div key={i} className={cn("flex gap-3", m.role === "user" && "flex-row-reverse")}>
        <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-bold", m.role === "user" ? "bg-white/15" : "bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] text-[#04110a]")}>{m.role === "user" ? "You" : <Sparkles size={15} />}</span>
        <div className={cn("max-w-[85%] rounded-2xl px-4 py-3", m.role === "user" ? "bg-[#35e8ff]/10" : "bg-white/[.04]")}>{m.role === "user" ? <p className="whitespace-pre-wrap text-sm">{m.content}</p> : m.content ? <Md text={m.content} /> : <span className="flex items-center gap-2 text-sm text-white/60"><Loader2 size={14} className="animate-spin" />Thinking…</span>}</div>
      </div>)}
      {note && <p className="muted text-center text-xs">{note}</p>}
      <div ref={end} />
    </div>
    <form className="sticky bottom-3 mt-3 flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); send(input); }}>
      <textarea className="input min-h-12 flex-1 text-sm" rows={2} maxLength={4000} value={input} placeholder="Ask an interview question…" aria-label="Your message" onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }} />
      {busy ? <button type="button" className="btn" onClick={stop} aria-label="Stop"><Square size={15} />Stop</button> : <button className="btn btn-primary" disabled={!input.trim()} aria-label="Send"><Send size={15} />Send</button>}
    </form>
    <p className="muted mt-1 text-[11px]">Enter to send, Shift+Enter for a new line. Free accounts use one AI assist per message; paid plans are unlimited.</p>
  </>);
}

/* ================================================================= history, saved, progress */
function HistoryView({ premium, onUpsell, onBack, onOpen }: { premium: boolean; onUpsell: (f: string) => void; onBack: () => void; onOpen: (s: any) => void }) {
  const { guard, notify } = useApp();
  const list = useLoad<any[]>("/interview/sessions");
  async function del(s: any) { if (!confirm(`Delete "${s.title}"? This cannot be undone.`)) return; try { await api(`/interview/sessions/${s.id}`, { method: "DELETE" }); notify("Session deleted"); list.reload(); } catch (e) { guard(e); } }
  async function exp(s: any, format: string) { try { const d = await api(`/interview/sessions/${s.id}/export`, { method: "POST", json: { format } }); saveFile(d.url, d.filename); } catch (e) { guard(e); } }
  return (<>
    <Back onClick={onBack} />
    <h2 className="mb-3 text-xl font-bold">Interview history</h2>
    {list.loading && !list.data ? <Skeleton rows={3} /> : list.data?.length ? <div className="space-y-3">{list.data.map((s) => (
      <Card key={s.id} className="glow-card flex flex-wrap items-center justify-between gap-3">
        <button className="min-w-0 flex-1 text-left" onClick={() => onOpen(s)}><b className="block truncate">{s.title}</b>
          <div className="mt-1 flex flex-wrap gap-1.5 text-[11px]"><span className="chip !py-0.5">{s.level}</span><span className="chip !py-0.5">{s.answered}/{s.count} answered</span>{s.average !== null && <span className={cn("chip !py-0.5 font-mono", tone(s.average))}>{s.average}/10</span>}{s.mode === "mock" && <span className="chip !py-0.5 text-[#ffb84d]">Mock</span>}<span className="chip !py-0.5">{s.status === "completed" ? "Completed" : s.status === "in_progress" ? "In progress" : "Ready"}</span>{s.saved > 0 && <span className="chip !py-0.5 text-[#ffd37d]">★ {s.saved}</span>}</div>
          <div className="muted mt-1 text-xs">{day(s.created_at)}</div></button>
        <div className="flex items-center gap-2"><button className="btn btn-primary !py-1.5 text-sm" onClick={() => onOpen(s)}>{s.mode === "mock" && s.status !== "completed" ? "Continue" : "Open"}</button><button className="btn !p-2" aria-label="Export as PDF" title={premium ? "Export as PDF" : "Exporting needs credits"} onClick={() => (premium ? exp(s, "pdf") : onUpsell("Exporting"))}>{premium ? <Download size={14} /> : <Lock size={14} />}</button><button className="btn !p-2 text-[#ff8c8c]" aria-label="Delete session" onClick={() => del(s)}><Trash2 size={14} /></button></div>
      </Card>))}</div> : <Empty text="No interview sessions yet. Create your first one from the Interview Studio." action={<button className="btn btn-primary" onClick={onBack}>Start an interview</button>} />}
  </>);
}

function Saved({ onBack, onOpen }: { onBack: () => void; onOpen: (id: string) => void }) {
  const { guard } = useApp();
  const list = useLoad<any[]>("/interview/saved");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  async function unsave(x: any) { try { await api(`/interview/sessions/${x.session_id}/save`, { method: "POST", json: { qid: x.question.id, saved: false } }); list.reload(); } catch (e) { guard(e); } }
  return (<>
    <Back onClick={onBack} />
    <h2 className="mb-3 text-xl font-bold">Saved questions</h2>
    {list.loading && !list.data ? <Skeleton rows={3} /> : list.data?.length ? <ul className="space-y-3">{list.data.map((x) => { const k = `${x.session_id}:${x.question.id}`; const o = !!open[k]; return (
      <li key={k} className="glass p-4">
        <div className="flex items-start gap-3"><button className="min-w-0 flex-1 text-left" aria-expanded={o} onClick={() => setOpen({ ...open, [k]: !o })}><b>{x.question.question}</b><div className="mt-1 flex flex-wrap gap-1.5 text-[11px]"><span className="chip !py-0.5">{CAT[x.question.category] || x.question.category}</span><span className="chip !py-0.5">{x.role}</span>{x.answer && <span className={cn("chip !py-0.5 font-mono", tone(x.answer.feedback.score))}>{x.answer.feedback.score}/10</span>}</div></button>
          <button className="btn !p-1.5" aria-label="Remove from saved" onClick={() => unsave(x)}><BookmarkCheck size={15} className="text-[#ffd37d]" /></button></div>
        {o && <div className="mt-3 space-y-3 border-t border-white/10 pt-3 text-sm">
          {x.question.answer ? <div><div className="mb-1 text-xs font-semibold text-[#35e8ff]">Model answer</div><Md text={x.question.answer} /></div> : <p className="muted text-xs">This session was created without model answers. Open it and practise your own.</p>}
          {x.answer && <div><div className="mb-1 text-xs font-semibold text-[#35e8ff]">Your answer</div><p className="muted">{x.answer.text}</p></div>}
          <button className="btn !py-1 text-xs" onClick={() => onOpen(x.session_id)}>Open the full session</button></div>}
      </li>); })}</ul> : <Empty text="You have not saved any questions yet. Tap the bookmark on a question to keep it here." />}
  </>);
}

function Progress({ onBack, onPractice }: { onBack: () => void; onPractice: (types: string[]) => void }) {
  const p = useLoad<any>("/interview/progress");
  const d = p.data;
  return (<>
    <Back onClick={onBack} />
    <h2 className="mb-3 text-xl font-bold">Preparation progress</h2>
    {p.loading && !d ? <Skeleton rows={3} /> : !d || d.sessions === 0 ? <Empty text="Your progress will appear here after you create a session and answer a few questions." action={<button className="btn btn-primary" onClick={onBack}>Start an interview</button>} /> : <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">{[["Sessions", d.sessions, "#35e8ff"], ["Questions answered", d.answered, "#c6ff3d"], ["Average score", d.average === null ? "—" : `${d.average}/10`, "#ffb84d"], ["Practice streak", `${d.streak_days}d`, "#8b5cf6"], ["Readiness", d.readiness, "#ff5fc8"]].map(([k, v, c]) => <div key={k as string} className="glass p-4"><div className="muted text-xs">{k}</div><div className="mt-1 text-xl font-extrabold" style={{ color: c as string }}>{v}</div></div>)}</div>
      {d.trend.length > 1 && <Card><h3 className="font-semibold">Recent answer scores</h3><div className="mt-3 flex h-32 items-end gap-1.5" role="img" aria-label="Recent scores">{d.trend.map((t: any, i: number) => <div key={i} className="group relative flex-1" title={`${CAT[t.category] || t.category}: ${t.score}/10`}><div className="rounded-t bg-gradient-to-t from-[#35e8ff]/60 to-[#c6ff3d]" style={{ height: `${Math.max(4, t.score * 10)}%` }} /></div>)}</div><p className="muted mt-2 text-xs">Your last {d.trend.length} scored answers, oldest to newest.</p></Card>}
      <Card><h3 className="font-semibold">By topic</h3><div className="mt-3 grid gap-3 sm:grid-cols-2">{Object.entries<any>(d.by_category).map(([k, v]) => <div key={k}><div className="flex justify-between text-xs"><span>{CAT[k] || k} <span className="muted">· {v.answered} answered</span></span><span className={cn("font-mono", tone(v.average))}>{v.average}/10</span></div><div className="bar !h-2"><i style={{ width: `${v.average * 10}%` }} /></div></div>)}</div></Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card><h3 className="font-semibold text-[#ffd37d]">Needs more practice</h3>{d.weak_areas.length ? <><div className="mt-2 flex flex-wrap gap-1.5">{d.weak_areas.map((k: string) => <span key={k} className="chip">{CAT[k] || k}</span>)}</div><button className="btn btn-primary mt-3 !py-1.5 text-sm" onClick={() => onPractice([...new Set<string>(d.weak_areas.map((k: string) => CAT_TO_TYPE[k] || "Technical"))])}>Practise these topics</button></> : <p className="muted mt-2 text-sm">Nothing below 6/10 — keep going!</p>}</Card>
        <Card><h3 className="font-semibold text-[#c6ff3d]">Your strengths</h3>{d.strong_areas.length ? <div className="mt-2 flex flex-wrap gap-1.5">{d.strong_areas.map((k: string) => <span key={k} className="chip">{CAT[k] || k}</span>)}</div> : <p className="muted mt-2 text-sm">Score 7.5 or more in a topic to see it here.</p>}</Card>
      </div>
    </div>}
  </>);
}
