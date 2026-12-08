"use client";
import Link from "next/link";
import { useState } from "react";
import { motion } from "framer-motion";
import { BarChart3, BriefcaseBusiness, ChevronDown, FileText, Lock, Menu, ShieldCheck, Sparkles, Target, UserSquare2, X, Zap } from "lucide-react";

const nav = [["Features", "#features"], ["How it works", "#how"], ["Pricing", "#pricing"], ["FAQ", "#faq"], ["Contact", "#contact"]];

const features = [
  [BarChart3, "ATS Checker", "A transparent rubric score across parsing, structure, completeness, keywords and clarity — with fixes you can act on."],
  [Sparkles, "Resume Optimizer", "Rewrites weak bullets side by side. You accept, reject or edit every change. Nothing is invented."],
  [Target, "Job Matcher", "Paste a job description to see matched and missing keywords, skill gaps and honest suggestions."],
  [UserSquare2, "Naukri Generator", "Headline, summary, key skills and role descriptions that respect Naukri character limits."],
  [FileText, "Resume Builder", "Drag-and-drop sections, live preview, autosave and six ATS-safe templates. Export PDF or DOCX."],
  [ShieldCheck, "Private by design", "Private storage, signed links, per-user isolation and one-click data export or deletion."],
] as const;

const plans = [
  ["Free", "₹0", "2 basic ATS checks", ["Basic ATS score", "Upload PDF/DOCX", "Dashboard"]],
  ["Starter", "₹49", "5 credits", ["Detailed ATS report", "Job matching", "PDF download"]],
  ["Professional", "₹149", "20 credits", ["Resume optimizer", "Naukri generator", "DOCX + premium templates"]],
  ["Premium", "₹299", "50 credits", ["Advanced matching", "Version history", "Everything in Professional"]],
] as const;

const faqs = [
  ["Is the ATS score official?", "No. It is a transparent rubric-based estimate, not an official score from any employer's ATS."],
  ["Will AI invent experience for me?", "No. Numbers and skills that are not in your original resume are blocked. The AI asks you a question instead."],
  ["How do credits work?", "1 credit = 1 premium operation. Credits last 365 days from your latest purchase and are restored automatically if an AI job fails."],
  ["Is my resume private?", "Files live in private storage behind signed, expiring links. You can export or delete your data at any time."],
];

export default function Home() {
  const [open, setOpen] = useState(false);
  return (
    <main>
      <header className="sticky top-0 z-30 border-b border-white/5 bg-[#080b16]/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
          <Link href="/" className="flex items-center gap-2 font-bold"><Zap className="text-indigo-400" size={20} />RK Resume <span className="grad">AI</span></Link>
          <nav className="hidden gap-6 text-sm md:flex">{nav.map(([n, h]) => <a key={n} href={h} className="muted hover:text-white">{n}</a>)}</nav>
          <div className="hidden gap-2 md:flex"><Link className="btn btn-ghost" href="/login/">Login</Link><Link className="btn btn-primary" href="/signup/">Sign up</Link></div>
          <button className="md:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        </div>
        {open && <div className="flex flex-col gap-3 px-5 pb-4 md:hidden">{nav.map(([n, h]) => <a key={n} href={h} onClick={() => setOpen(false)}>{n}</a>)}<Link className="btn btn-primary" href="/signup/">Sign up</Link><Link className="btn btn-ghost" href="/login/">Login</Link></div>}
      </header>

      <section className="relative overflow-hidden px-5 pb-16 pt-16 md:pt-24">
        <div className="pointer-events-none absolute -top-40 left-1/2 h-[500px] w-[800px] -translate-x-1/2 rounded-full bg-indigo-600/25 blur-[120px]" />
        <div className="relative mx-auto grid max-w-6xl items-center gap-12 md:grid-cols-2">
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
            <span className="glass inline-block px-3 py-1 text-xs text-cyan-300">ATS-first • Truthful AI • Built for India</span>
            <h1 className="mt-5 text-4xl font-extrabold leading-tight md:text-6xl">Build Smarter Resumes with <span className="grad">AI</span></h1>
            <p className="muted mt-5 max-w-lg text-lg">Check your ATS readiness, optimize every bullet without losing the truth, match job descriptions and generate a Naukri-ready profile in minutes.</p>
            <div className="mt-8 flex flex-wrap gap-3"><Link className="btn btn-primary" href="/signup/">Check my resume free</Link><a className="btn btn-ghost" href="#features">See features</a></div>
          </motion.div>
          <motion.div initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, delay: 0.1 }} className="glass p-5" aria-label="Dashboard preview (illustrative)">
            <div className="flex items-center justify-between"><b>ATS Analysis</b><span className="muted text-xs">Illustrative preview</span></div>
            <div className="mt-4 flex items-center gap-5">
              <div className="grid h-28 w-28 place-items-center rounded-full" style={{ background: "conic-gradient(#6366f1 0 78%, rgba(148,163,184,.2) 0)" }}><div className="grid h-20 w-20 place-items-center rounded-full bg-[#111827] text-2xl font-bold">78</div></div>
              <ul className="flex-1 space-y-2 text-sm">{["Parsing", "Structure", "Keywords", "Clarity"].map((k, i) => <li key={k}><div className="muted flex justify-between"><span>{k}</span></div><div className="h-1.5 rounded bg-white/10"><div className="h-1.5 rounded bg-gradient-to-r from-indigo-500 to-cyan-400" style={{ width: `${90 - i * 12}%` }} /></div></li>)}</ul>
            </div>
            <div className="mt-4 rounded-xl bg-white/5 p-3 text-sm"><span className="text-emerald-400">Suggestion:</span> <span className="muted">Add measurable results to your two most recent roles.</span></div>
          </motion.div>
        </div>
      </section>

      <section id="features" className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="text-3xl font-bold">Everything you need to get shortlisted</h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map(([Icon, t, d], i) => (
            <motion.div key={t} initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.05 }} className="glass p-5 hover:border-indigo-400/40">
              <Icon className="text-cyan-400" /><h3 className="mt-3 font-semibold">{t}</h3><p className="muted mt-1 text-sm">{d}</p>
            </motion.div>
          ))}
        </div>
      </section>

      <section id="how" className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="text-3xl font-bold">How it works</h2>
        <ol className="mt-8 grid gap-4 md:grid-cols-4">{["Upload your PDF or DOCX", "Get an ATS report", "Review AI suggestions", "Download & apply"].map((s, i) => <li key={s} className="glass p-5"><span className="grad text-3xl font-extrabold">0{i + 1}</span><p className="mt-2">{s}</p></li>)}</ol>
        <div className="glass mt-8 flex flex-wrap items-center gap-3 p-5"><Lock className="text-emerald-400" /><p className="muted text-sm">Why RK Resume AI: you stay in control. Every AI change is shown to you first, and facts that are not in your resume are never added.</p></div>
      </section>

      <section id="pricing" className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="text-3xl font-bold">Simple, one-time pricing</h2>
        <p className="muted mt-2">No subscriptions. Pay once, use credits for 365 days.</p>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {plans.map(([n, p, c, f]) => (
            <div key={n} className={`glass p-5 ${n === "Professional" ? "border-indigo-400/60" : ""}`}>
              <h3 className="font-semibold">{n}</h3><div className="mt-2 text-3xl font-extrabold">{p}</div><div className="muted text-sm">{c}</div>
              <ul className="muted mt-4 space-y-1 text-sm">{f.map((x) => <li key={x}>✓ {x}</li>)}</ul>
              <Link href="/signup/" className="btn btn-ghost mt-5 w-full">Get started</Link>
            </div>
          ))}
        </div>
      </section>

      <section id="faq" className="mx-auto max-w-3xl px-5 py-16">
        <h2 className="text-3xl font-bold">FAQ</h2>
        <div className="mt-6 space-y-3">{faqs.map(([q, a]) => <details key={q} className="glass group p-4"><summary className="flex cursor-pointer items-center justify-between font-medium">{q}<ChevronDown size={16} /></summary><p className="muted mt-2 text-sm">{a}</p></details>)}</div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-10">
        <div className="glass flex flex-wrap items-center gap-4 p-6"><ShieldCheck className="text-emerald-400" /><div><h3 className="font-semibold">Privacy &amp; Security</h3><p className="muted text-sm">Private storage, signed expiring links, row-level isolation, rate limiting, and verified payment signatures. Export or delete your data any time from Settings.</p></div></div>
      </section>

      <footer id="contact" className="mt-10 border-t border-white/5 px-5 py-10 text-center text-sm">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3"><span className="flex items-center gap-2"><BriefcaseBusiness size={16} /> RK Resume AI</span><span className="muted">Scores are estimates, not guarantees of interviews or hiring.</span></div>
      </footer>
    </main>
  );
}
