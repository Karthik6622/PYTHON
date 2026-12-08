"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, BarChart3, ChevronDown, FileText, Lock, Menu, ShieldCheck, Sparkles, Target, UserSquare2, X, Zap } from "lucide-react";
import { CountUp, Reveal, Stage, Tilt, Typer } from "@/components/fx";

const nav = [["Features", "#features"], ["How it works", "#how"], ["Pricing", "#pricing"], ["FAQ", "#faq"]];
const INK = { color: "#121212" } as const;

const features = [
  [BarChart3, "ATS Checker", "A transparent 100-point rubric across parsing, structure, completeness, keywords and clarity — with fixes you can act on.", "bg-[#ffd93d]"],
  [Sparkles, "Resume Optimizer", "Side-by-side rewrites. You accept, reject or edit every change. Nothing is invented — ever.", "bg-[#ff8fd0]"],
  [Target, "Job Matcher", "Paste a job post. See matched and missing keywords, skill gaps and honest next steps.", "bg-[#00c48c]"],
  [UserSquare2, "Naukri Generator", "Headline, summary, key skills and role blurbs that respect Naukri's character limits.", "bg-[#ff6b2c]"],
  [FileText, "Resume Builder", "Drag-and-drop sections, live preview, autosave and six ATS-safe templates. PDF or DOCX.", "bg-[#7f9bff]"],
  [ShieldCheck, "Private by design", "Per-user isolation, rate limits, verified payments, one-click data export and deletion.", "bg-white"],
] as const;

const plans = [
  ["Free", "0", "2 basic ATS checks", ["Basic ATS score", "Upload PDF / DOCX", "Dashboard"], "bg-white"],
  ["Starter", "49", "5 credits", ["Detailed ATS report", "Job matching", "PDF download"], "bg-[#ffd93d]"],
  ["Professional", "149", "20 credits", ["Resume optimizer", "Naukri generator", "DOCX + premium templates"], "bg-[#00c48c]"],
  ["Premium", "299", "50 credits", ["Advanced matching", "Version history", "Everything in Professional"], "bg-[#ff8fd0]"],
] as const;

const faqs = [
  ["Is the ATS score official?", "No. It is a transparent rubric-based estimate, not an official score from any employer's ATS."],
  ["Will AI invent experience for me?", "No. Numbers and skills that are not in your original resume are blocked. The AI asks you a question instead."],
  ["How do credits work?", "1 credit = 1 premium operation. Credits last 365 days from your latest purchase and come back automatically if an AI job fails."],
  ["Is my resume private?", "Your data is only visible to you. You can export or delete it at any time from Settings."],
];

const ticker = ["ATS SCORE", "TRUTHFUL AI", "NAUKRI READY", "JOB MATCH", "PDF + DOCX", "NO FAKE EXPERIENCE", "6 TEMPLATES", "PAY ONCE"];

export default function Home() {
  const [open, setOpen] = useState(false);
  useEffect(() => { // Supabase may return a login token to the site root; hand it to the dashboard
    if (location.hash.includes("access_token")) location.replace("/dashboard/" + location.hash);
  }, []);
  return (
    <main>
      <Stage />
      <header className="sticky top-0 z-30 border-b-2 border-[var(--line)] bg-[var(--bg)]/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
          <Link href="/" className="flex items-center gap-2 text-xl font-extrabold tracking-tight"><span className="grid h-9 w-9 place-items-center rounded-lg border-2 border-[var(--line)] bg-[#ff6b2c] shadow-[3px_3px_0_var(--shadow)]" style={INK}><Zap size={18} /></span>RK Resume<span className="sticker ml-1 bg-[#ffd93d] text-xs">AI</span></Link>
          <nav className="hidden gap-7 text-sm font-semibold md:flex">{nav.map(([n, h]) => <a key={n} href={h} className="hover:underline hover:decoration-4 hover:decoration-[#ff6b2c] hover:underline-offset-4">{n}</a>)}</nav>
          <div className="hidden gap-3 md:flex"><Link className="btn btn-ghost" href="/login/">Log in</Link><Link className="btn btn-primary" href="/signup/">Sign up free</Link></div>
          <button className="md:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        </div>
        {open && <div className="flex flex-col gap-3 px-5 pb-4 font-semibold md:hidden">{nav.map(([n, h]) => <a key={n} href={h} onClick={() => setOpen(false)}>{n}</a>)}<Link className="btn btn-primary" href="/signup/">Sign up free</Link><Link className="btn btn-ghost" href="/login/">Log in</Link></div>}
      </header>

      {/* HERO */}
      <section className="relative px-5 pb-20 pt-12 md:pt-20">
        <div className="mx-auto grid max-w-6xl items-center gap-14 md:grid-cols-[1.15fr_.85fr]">
          <div>
            <span className="sticker inline-flex items-center gap-2 bg-white text-xs"><span className="pulse-dot" /> <span className="font-mono">ATS-FIRST · TRUTHFUL AI · MADE FOR INDIA</span></span>
            <h1 className="mt-6 text-5xl font-extrabold leading-[1.05] tracking-tight md:text-7xl">Resumes that <span className="mark">actually</span> get read, built with <Typer words={["honesty.", "AI.", "precision.", "speed."]} /></h1>
            <p className="muted mt-6 max-w-xl text-lg font-medium">Score your resume like an ATS would, rewrite every bullet without losing the truth, match any job post and generate a Naukri-ready profile — in minutes.</p>
            <div className="mt-9 flex flex-wrap gap-4"><Link className="btn btn-primary text-base" href="/signup/">Check my resume free <ArrowUpRight size={18} /></Link><a className="btn btn-ghost text-base" href="#features">See what you get</a></div>
            <div className="mt-10 flex flex-wrap gap-4 font-mono text-sm">
              {[[100, "point rubric", "bg-[#7f9bff]"], [6, "ATS-safe templates", "bg-[#00c48c]"], [0, "invented facts", "bg-[#ff8fd0]"]].map(([n, l, bg]) => <div key={l as string} className={`glass px-4 py-2 ${bg}`} style={INK}><div className="text-3xl font-extrabold"><CountUp to={n as number} /></div><div className="text-xs font-semibold">{l}</div></div>)}
            </div>
          </div>

          {/* paper resume with stickers */}
          <div className="relative mx-auto w-full max-w-md" aria-label="Illustrative resume scan">
            <div className="float">
              <div className="glass relative -rotate-2 overflow-hidden bg-white p-6" style={INK}>
                <div className="font-mono text-[11px] font-bold text-[#2b50ff]">● SCANNING resume.pdf</div>
                <div className="mt-1 text-xl font-extrabold">Alex Tester</div>
                <div className="text-xs text-black/60">QA Automation Engineer</div>
                <div className="relative mt-4 overflow-hidden rounded-lg border-2 border-black/80 bg-[#fffdf8] p-4">
                  <div className="scanbeam" />
                  {[85, 62, 92, 50, 74, 66, 88, 54].map((w, i) => <div key={i} className="mb-2.5 h-2 rounded bg-black/15" style={{ width: `${w}%` }} />)}
                  <div className="mt-3 flex flex-wrap gap-2">{["Python", "Playwright", "APIs", "CI/CD"].map((t) => <span key={t} className="sticker bg-[#ffd93d] text-[10px]">{t}</span>)}</div>
                </div>
              </div>
            </div>
            <div className="float b absolute -right-3 -top-6 z-10 rotate-6"><div className="sticker grid h-24 w-24 place-items-center rounded-full bg-[#00c48c] text-center leading-none"><div><div className="text-3xl font-extrabold"><CountUp to={82} /></div><div className="font-mono text-[10px]">/ 100</div></div></div></div>
            <div className="wiggle absolute -bottom-5 -left-4 z-10"><div className="sticker bg-[#ff8fd0] text-sm">↑ add metrics here!</div></div>
            <div className="wiggle absolute -right-2 bottom-10 z-10" style={{ animationDelay: "-1.4s" }}><div className="sticker bg-[#7f9bff] text-xs">keywords ✓</div></div>
          </div>
        </div>
      </section>

      {/* TAPE */}
      <div className="relative z-10 -my-2 overflow-hidden" aria-hidden="true">
        <div className="tape overflow-hidden py-3"><div className="marquee font-mono text-sm font-bold tracking-[.2em]">{[...ticker, ...ticker].map((t, i) => <span key={i} className="mx-6 flex items-center gap-6">{t}<span>✦</span></span>)}</div></div>
        <div className="tape alt -mt-1 overflow-hidden py-3"><div className="marquee rev font-mono text-sm font-bold tracking-[.2em]">{[...ticker, ...ticker].reverse().map((t, i) => <span key={i} className="mx-6 flex items-center gap-6">{t}<span>★</span></span>)}</div></div>
      </div>

      {/* FEATURES */}
      <section id="features" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><span className="sticker bg-[#ff6b2c] font-mono text-xs">WHAT YOU GET</span><h2 className="mt-4 text-4xl font-extrabold md:text-6xl">Everything to get <span className="mark">shortlisted</span></h2></Reveal>
        <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {features.map(([Icon, t, d, bg], i) => (
            <Reveal key={t} delay={i * 70}><Tilt className={`h-full p-6 ${bg}`}>
              <div style={INK}>
                <div className="grid h-12 w-12 place-items-center rounded-xl border-2 border-black bg-white shadow-[3px_3px_0_#121212]"><Icon size={22} /></div>
                <h3 className="mt-5 text-2xl font-extrabold">{t}</h3><p className="mt-2 text-sm font-medium leading-relaxed opacity-80">{d}</p>
              </div>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* HOW */}
      <section id="how" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><span className="sticker bg-[#00c48c] font-mono text-xs">4 STEPS</span><h2 className="mt-4 text-4xl font-extrabold md:text-6xl">From upload to <span className="mark">offer-ready</span></h2></Reveal>
        <ol className="mt-12 grid gap-6 md:grid-cols-4">
          {["Upload your PDF or DOCX", "Get a transparent ATS report", "Review every AI suggestion", "Download and apply"].map((s, i) => (
            <Reveal key={s} delay={i * 90}><li className="glass glow-card h-full p-6"><span className="font-mono text-6xl font-extrabold text-[#2b50ff]">0{i + 1}</span><p className="mt-3 text-lg font-bold">{s}</p></li></Reveal>
          ))}
        </ol>
        <Reveal><div className="glass mt-8 flex flex-wrap items-center gap-4 bg-[#ffd93d] p-6" style={INK}><Lock /><p className="text-sm font-semibold">You stay in control: every AI change is shown to you first, and facts that are not in your resume are never added.</p></div></Reveal>
      </section>

      {/* PRICING */}
      <section id="pricing" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><span className="sticker bg-[#ff8fd0] font-mono text-xs">PRICING</span><h2 className="mt-4 text-4xl font-extrabold md:text-6xl">Pay once. <span className="mark">No subscription.</span></h2><p className="muted mt-3 font-medium">Credits last 365 days. Failed AI jobs are refunded automatically.</p></Reveal>
        <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {plans.map(([n, p, c, f, bg], i) => (
            <Reveal key={n} delay={i * 80}><Tilt className={`relative h-full p-6 ${bg}`}>
              {n === "Professional" && <span className="sticker absolute -right-3 -top-4 rotate-6 bg-[#ff6b2c] font-mono text-[11px]">MOST POPULAR</span>}
              <div style={INK}>
                <h3 className="text-lg font-extrabold">{n}</h3><div className="mt-3 text-6xl font-extrabold"><span className="align-top text-2xl">₹</span>{p}</div><div className="font-mono text-xs font-semibold">{c}</div>
                <ul className="mt-5 space-y-2 text-sm font-semibold">{f.map((x) => <li key={x} className="flex gap-2"><span>✓</span>{x}</li>)}</ul>
                <Link href="/signup/" className={`btn mt-6 w-full ${n === "Professional" ? "btn-primary" : ""}`} style={n === "Professional" ? { borderColor: "#121212" } : { background: "#fff", color: "#121212", borderColor: "#121212", boxShadow: "3px 3px 0 #121212" }}>Get started</Link>
              </div>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-3xl px-5 py-24">
        <Reveal><h2 className="text-4xl font-extrabold md:text-5xl">Questions? <span className="mark">Answered.</span></h2></Reveal>
        <div className="mt-8 space-y-4">{faqs.map(([q, a]) => <Reveal key={q}><details className="glass group p-5"><summary className="flex cursor-pointer items-center justify-between text-lg font-bold">{q}<ChevronDown size={20} className="transition group-open:rotate-180" /></summary><p className="muted mt-3 font-medium">{a}</p></details></Reveal>)}</div>
      </section>

      <footer id="contact" className="border-t-2 border-[var(--line)] bg-[#121212] px-5 py-14 text-[#f4efe6]">
        <div className="mx-auto max-w-6xl">
          <div className="text-5xl font-extrabold leading-none md:text-8xl">Build a resume<br /><span className="text-[#ffd93d]">you can trust.</span></div>
          <div className="mt-8 flex flex-wrap items-center justify-between gap-4"><Link href="/signup/" className="btn border-[#f4efe6] bg-[#ff6b2c]" style={{ boxShadow: "3px 3px 0 #f4efe6", color: "#121212" }}>Start free <ArrowUpRight size={18} /></Link><span className="text-sm opacity-70">© RK Resume AI · Scores are estimates, not guarantees of interviews or hiring.</span></div>
        </div>
      </footer>
    </main>
  );
}
