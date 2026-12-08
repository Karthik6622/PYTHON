"use client";
import Link from "next/link";
import { useState } from "react";
import { BarChart3, BriefcaseBusiness, ChevronDown, FileText, Lock, Menu, ShieldCheck, Sparkles, Target, UserSquare2, X, Zap } from "lucide-react";
import { CountUp, Reveal, Stage, Tilt, Typer } from "@/components/fx";

const nav = [["Features", "#features"], ["How it works", "#how"], ["Pricing", "#pricing"], ["FAQ", "#faq"], ["Contact", "#contact"]];

const features = [
  [BarChart3, "ATS Checker", "A transparent 100-point rubric across parsing, structure, completeness, keywords and clarity — with fixes you can act on.", "from-[#ff2e93] to-[#ff9a1f]"],
  [Sparkles, "Resume Optimizer", "Side-by-side rewrites. You accept, reject or edit every change. Nothing is invented — ever.", "from-[#3d5afe] to-[#ff2e93]"],
  [Target, "Job Matcher", "Paste a job post. See matched and missing keywords, skill gaps and honest next steps.", "from-[#b6ff3b] to-[#3d5afe]"],
  [UserSquare2, "Naukri Generator", "Headline, summary, key skills and role blurbs that respect Naukri's character limits.", "from-[#ff9a1f] to-[#ff2e93]"],
  [FileText, "Resume Builder", "Drag-and-drop sections, live preview, autosave and six ATS-safe templates. Export PDF or DOCX.", "from-[#3d5afe] to-[#b6ff3b]"],
  [ShieldCheck, "Private by design", "Per-user isolation, rate limits, verified payments, one-click data export and deletion.", "from-[#ff2e93] to-[#3d5afe]"],
] as const;

const plans = [
  ["Free", "0", "2 basic ATS checks", ["Basic ATS score", "Upload PDF / DOCX", "Dashboard"]],
  ["Starter", "49", "5 credits", ["Detailed ATS report", "Job matching", "PDF download"]],
  ["Professional", "149", "20 credits", ["Resume optimizer", "Naukri generator", "DOCX + premium templates"]],
  ["Premium", "299", "50 credits", ["Advanced matching", "Version history", "Everything in Professional"]],
] as const;

const faqs = [
  ["Is the ATS score official?", "No. It is a transparent rubric-based estimate, not an official score from any employer's ATS."],
  ["Will AI invent experience for me?", "No. Numbers and skills that are not in your original resume are blocked. The AI asks you a question instead."],
  ["How do credits work?", "1 credit = 1 premium operation. Credits last 365 days from your latest purchase and come back automatically if an AI job fails."],
  ["Is my resume private?", "Your data is only visible to you. You can export or delete it at any time from Settings."],
];

const ticker = ["ATS SCORE", "TRUTHFUL AI", "NAUKRI READY", "JOB MATCH", "PDF + DOCX", "NO FAKE EXPERIENCE", "6 TEMPLATES", "ONE-TIME PRICING"];

export default function Home() {
  const [open, setOpen] = useState(false);
  return (
    <main>
      <Stage />
      <header className="sticky top-0 z-30 border-b border-white/5 bg-[#06060c]/70 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
          <Link href="/" className="flex items-center gap-2 text-lg font-bold tracking-tight"><span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-[#ff2e93] to-[#ff9a1f]"><Zap size={16} /></span>RK Resume <span className="grad">AI</span></Link>
          <nav className="hidden gap-7 text-sm md:flex">{nav.map(([n, h]) => <a key={n} href={h} className="muted transition hover:text-white">{n}</a>)}</nav>
          <div className="hidden gap-2 md:flex"><Link className="btn btn-ghost" href="/login/">Login</Link><Link className="btn btn-primary" href="/signup/">Sign up</Link></div>
          <button className="md:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        </div>
        {open && <div className="flex flex-col gap-3 px-5 pb-4 md:hidden">{nav.map(([n, h]) => <a key={n} href={h} onClick={() => setOpen(false)}>{n}</a>)}<Link className="btn btn-primary" href="/signup/">Sign up</Link><Link className="btn btn-ghost" href="/login/">Login</Link></div>}
      </header>

      {/* HERO */}
      <section className="relative px-5 pb-20 pt-14 md:pt-24">
        <div className="mx-auto grid max-w-6xl items-center gap-14 md:grid-cols-[1.1fr_.9fr]">
          <div>
            <span className="glass inline-flex items-center gap-2 px-3 py-1.5 text-xs"><span className="pulse-dot" /> <span className="font-mono tracking-wide text-[#b6ff3b]">ATS-FIRST · TRUTHFUL AI · BUILT FOR INDIA</span></span>
            <h1 className="mt-6 text-5xl font-bold leading-[1.02] tracking-tight md:text-7xl">Build Smarter<br />Resumes with<br /><Typer words={["AI.", "honesty.", "precision.", "speed."]} /></h1>
            <p className="muted mt-6 max-w-xl text-lg">Score your resume like an ATS would, rewrite every bullet without losing the truth, match any job post and generate a Naukri-ready profile — in minutes.</p>
            <div className="mt-9 flex flex-wrap gap-3"><Link className="btn btn-primary text-base" href="/signup/">Check my resume free →</Link><a className="btn btn-ghost text-base" href="#features">Explore features</a></div>
            <div className="mt-10 flex gap-8 font-mono text-sm">
              {[[100, "", "point rubric"], [6, "", "ATS-safe templates"], [0, "", "invented facts"]].map(([n, s, l]) => <div key={l as string}><div className="grad-volt text-3xl font-bold"><CountUp to={n as number} suffix={s as string} /></div><div className="muted text-xs">{l}</div></div>)}
            </div>
          </div>

          {/* live scan visual */}
          <div className="relative" aria-label="Illustrative resume scan">
            <div className="float">
              <div className="border-run glass overflow-hidden rounded-2xl p-5">
                <div className="flex items-center justify-between font-mono text-xs"><span className="text-[#ff9a1f]">● SCANNING resume.pdf</span><span className="muted">illustrative</span></div>
                <div className="relative mt-4 overflow-hidden rounded-xl bg-[#0a0a14] p-4">
                  <div className="scanbeam" />
                  {[80, 60, 92, 48, 74, 66, 88, 54].map((w, i) => <div key={i} className="mb-2.5 h-2 rounded bg-white/10" style={{ width: `${w}%` }} />)}
                  <div className="mt-3 flex gap-2">{["Python", "QA", "APIs", "CI/CD"].map((t) => <span key={t} className="rounded bg-[#ff2e93]/20 px-2 py-0.5 font-mono text-[10px] text-[#ff8fc3]">{t}</span>)}</div>
                </div>
                <div className="mt-4 flex items-center gap-5">
                  <div className="grid h-24 w-24 shrink-0 place-items-center rounded-full" style={{ background: "conic-gradient(#b6ff3b 0 82%, rgba(255,255,255,.1) 0)" }}><div className="grid h-[4.4rem] w-[4.4rem] place-items-center rounded-full bg-[#0e0e1a] text-2xl font-bold"><CountUp to={82} /></div></div>
                  <ul className="flex-1 space-y-2 font-mono text-[11px]">{[["PARSING", 92], ["STRUCTURE", 80], ["KEYWORDS", 68], ["CLARITY", 74]].map(([k, v]) => <li key={k as string}><div className="muted flex justify-between"><span>{k}</span><span>{v}</span></div><div className="h-1.5 rounded bg-white/10"><div className="h-1.5 rounded bg-gradient-to-r from-[#ff2e93] to-[#ff9a1f]" style={{ width: `${v}%` }} /></div></li>)}</ul>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* MARQUEE */}
      <div className="overflow-hidden border-y border-white/10 bg-white/[.02] py-4" aria-hidden="true">
        <div className="marquee font-mono text-sm tracking-[.25em]">{[...ticker, ...ticker].map((t, i) => <span key={i} className="mx-8 flex items-center gap-8 text-white/70">{t}<span className="text-[#ff2e93]">✦</span></span>)}</div>
      </div>

      {/* FEATURES */}
      <section id="features" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="font-mono text-sm text-[#ff9a1f]">// WHAT YOU GET</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">Everything to get <span className="grad">shortlisted</span></h2></Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map(([Icon, t, d, g], i) => (
            <Reveal key={t} delay={i * 70}><Tilt className="h-full p-6">
              <div className={`grid h-12 w-12 place-items-center rounded-xl bg-gradient-to-br ${g}`}><Icon size={22} /></div>
              <h3 className="mt-5 text-xl font-semibold">{t}</h3><p className="muted mt-2 text-sm leading-relaxed">{d}</p>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* HOW */}
      <section id="how" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="font-mono text-sm text-[#b6ff3b]">// 4 STEPS</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">From upload to <span className="grad-volt">offer-ready</span></h2></Reveal>
        <ol className="relative mt-12 grid gap-5 md:grid-cols-4">
          {["Upload your PDF or DOCX", "Get a transparent ATS report", "Review every AI suggestion", "Download and apply"].map((s, i) => (
            <Reveal key={s} delay={i * 90}><li className="glass h-full p-6"><span className="grad font-mono text-5xl font-bold">0{i + 1}</span><p className="mt-3 font-medium">{s}</p></li></Reveal>
          ))}
        </ol>
        <Reveal><div className="glass mt-6 flex flex-wrap items-center gap-4 p-6"><Lock className="text-[#b6ff3b]" /><p className="muted text-sm">Why RK Resume AI: you stay in control. Every AI change is shown to you first, and facts that are not in your resume are never added.</p></div></Reveal>
      </section>

      {/* PRICING */}
      <section id="pricing" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="font-mono text-sm text-[#ff2e93]">// PRICING</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">Pay once. <span className="grad">No subscription.</span></h2><p className="muted mt-3">Credits last 365 days. Failed AI jobs are refunded automatically.</p></Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {plans.map(([n, p, c, f], i) => (
            <Reveal key={n} delay={i * 80}><Tilt className={`h-full p-6 ${n === "Professional" ? "border-run" : ""}`}>
              {n === "Professional" && <span className="absolute -top-3 right-4 rounded-full bg-gradient-to-r from-[#ff2e93] to-[#ff9a1f] px-3 py-0.5 font-mono text-[10px]">POPULAR</span>}
              <h3 className="font-semibold">{n}</h3><div className="mt-3 text-5xl font-bold"><span className="text-2xl align-top">₹</span>{p}</div><div className="muted font-mono text-xs">{c}</div>
              <ul className="muted mt-5 space-y-2 text-sm">{f.map((x) => <li key={x} className="flex gap-2"><span className="text-[#b6ff3b]">✓</span>{x}</li>)}</ul>
              <Link href="/signup/" className={`btn mt-6 w-full ${n === "Professional" ? "btn-primary" : "btn-ghost"}`}>Get started</Link>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-3xl px-5 py-24">
        <Reveal><h2 className="text-4xl font-bold">FAQ</h2></Reveal>
        <div className="mt-8 space-y-3">{faqs.map(([q, a]) => <Reveal key={q}><details className="glass group p-5"><summary className="flex cursor-pointer items-center justify-between font-medium">{q}<ChevronDown size={18} className="text-[#ff9a1f] transition group-open:rotate-180" /></summary><p className="muted mt-3 text-sm">{a}</p></details></Reveal>)}</div>
      </section>

      <section className="mx-auto max-w-6xl px-5 pb-10">
        <Reveal><div className="border-run glass flex flex-wrap items-center gap-5 p-8"><ShieldCheck className="text-[#b6ff3b]" size={32} /><div className="flex-1"><h3 className="text-xl font-semibold">Privacy &amp; Security</h3><p className="muted mt-1 text-sm">Your resumes are only visible to you, requests are rate-limited, payments are signature-verified, and you can export or delete everything from Settings.</p></div><Link href="/signup/" className="btn btn-primary">Start free</Link></div></Reveal>
      </section>

      <footer id="contact" className="mt-10 border-t border-white/10 px-5 py-10 text-sm">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3"><span className="flex items-center gap-2"><BriefcaseBusiness size={16} /> RK Resume AI</span><span className="muted">Scores are estimates, not guarantees of interviews or hiring.</span></div>
      </footer>
    </main>
  );
}
