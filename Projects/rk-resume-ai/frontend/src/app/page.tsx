"use client";
import Link from "next/link";
import { Logo } from "@/components/logo";
import { useEffect, useState } from "react";
import { ArrowUpRight, BarChart3, Bot, Check, ChevronDown, FileText, Globe2, Lock, Menu, Radar, ScanLine, ShieldCheck, Sparkles, UserSquare2, X, Zap } from "lucide-react";
import { CountUp, Reveal, Stage, Tilt, Typer } from "@/components/fx";
import { CountryPicker } from "@/components/country";
import { PRICES, currencyOf, detectCountry, money } from "@/lib/geo";
import { supabase } from "@/lib/api";
import { SiteFooter } from "@/components/seopage";
import { HOME_DESC, SITE_NAME, abs } from "@/lib/seo";

const nav = [["Features", "#features"], ["How it works", "#how"], ["Pricing", "#pricing"], ["FAQ", "#faq"]];
const ticker = ["FREE ATS SCORE", "JOB MATCH CHECKER", "LIVE JOB FINDER", "NAUKRI PROFILE BUILDER", "RESUME BUILDER", "23 RESUME TEMPLATES", "PAY ONCE · NO SUBSCRIPTION"];

const bento = [
  [ScanLine, "Your ATS score in seconds", "Upload a PDF or Word resume. We read every page and score it out of 100 on a clear checklist — the same score for PDF and DOCX — with fixes you can apply.", "col-span-2", "53,232,255"],
  [Radar, "Job Finder", "Live openings in your country that match your title and skills. Filter by city, see your match %, apply directly.", "", "198,255,61"],
  [UserSquare2, "Naukri Profile Builder", "Photo, headline, skills, employment, education, IT skills — laid out like a real Naukri profile and fully editable.", "", "139,92,246"],
  [Bot, "Resume Builder", "Write each section with AI help, add extra sections, and watch your ATS score update as you type.", "", "255,95,200"],
  [ShieldCheck, "Honest suggestions", "We never add numbers or skills you did not write. Anything we do not know becomes a [placeholder] for you to fill in.", "col-span-2", "255,184,77"],
] as const;

const pipeline = [
  ["Read", "We read every page of your PDF, Word file or photo of a resume."],
  ["Score", "A clear 100-point ATS checklist — the same result every time."],
  ["Advise", "We explain what is weak and how to fix it."],
  ["Improve", "Apply fixes in one click and see the real points you gain."],
  ["Match & apply", "Check your fit for a job and find live openings."],
];

const faqs = [
  ["What is an ATS resume checker?", "An ATS (applicant tracking system) is software employers use to collect and filter resumes. An ATS resume checker reads your resume the way that software does and shows what it can and cannot parse, so you can fix problems before you apply."],
  ["How can I check my resume ATS score?", "Create a free account, upload your PDF or DOCX in the ATS Resume Checker, and the check starts automatically. You get a score out of 100 with a breakdown and a list of fixes. Use the Job Match Checker to get a score for one specific job."],
  ["Is ResumeNova AI free?", "Yes, to start. Every account gets an instant rule-based ATS score at no cost, plus two AI-reviewed ATS checks. Premium rewrites and extra features use credits, which you buy once with no subscription."],
  ["How can I improve my resume for ATS?", "Use standard section headings, a clean single-column layout, and the keywords from the job description where they are true for you. Start bullets with action verbs and add measurable results. The Resume Improver applies these fixes for you."],
  ["What makes a resume ATS-friendly?", "Readable text rather than images, simple formatting, clear contact details, standard headings such as Experience and Education, and relevant skills spelled out the way the job post writes them."],
  ["Can AI help improve my resume?", "Yes. The AI suggests clearer summaries and stronger bullets based on what is already in your resume, and you approve every change. It is blocked from inventing numbers or skills."],
  ["Why are resume keywords important?", "ATS and recruiters search and rank resumes by the skills and terms in a job post. Missing the right keywords can push a strong candidate down the list, so matching them honestly matters."],
  ["Is the ATS score official?", "No. It is a transparent rubric-based estimate, not an official score from any employer's ATS."],
  ["Will AI invent experience for me?", "No. Numbers and skills that are not in your original resume are blocked. The AI asks you a question instead."],
  ["Which countries can pay?", "Everyone. Choose your country at the top right and prices switch to your currency (INR, USD, EUR, GBP, AED, SGD, AUD, CAD). Cards, UPI and wallets are supported."],
  ["How do credits work?", "1 credit = 1 premium operation. Credits last 365 days and come back automatically if an AI job fails. Your first AI-reviewed ATS checks and job applies are free."],
  ["Can you create my Naukri account?", "Not directly — we never log in to your accounts. We build a complete, Naukri-formatted profile and give you copy-ready sections to paste in about three minutes."],
  ["Is my resume private?", "Your data is only visible to you. You can export or delete it at any time from Settings."],
];

const SITE = abs("/");
const ldJson = {
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "WebSite", "@id": SITE + "#website", url: SITE, name: SITE_NAME, alternateName: ["ResumeNova", "Resume Nova AI"], description: HOME_DESC, inLanguage: "en", publisher: { "@id": SITE + "#org" } },
    { "@type": "Organization", "@id": SITE + "#org", name: SITE_NAME, url: SITE, logo: { "@type": "ImageObject", url: abs("/icon-512.png"), width: 512, height: 512 } },
    { "@type": "WebApplication", "@id": SITE + "#app", name: SITE_NAME, url: SITE, applicationCategory: "BusinessApplication", operatingSystem: "Any", description: "AI-powered ATS resume checker, resume builder, job finder and interview preparation tool.", isAccessibleForFree: true, publisher: { "@id": SITE + "#org" }, offers: { "@type": "Offer", price: "0", priceCurrency: "USD" } },
    { "@type": "FAQPage", mainEntity: faqs.slice(0, 7).map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })) },
  ],
};
const planInfo = [
  ["free", "Free", "2 AI-reviewed ATS checks", ["Instant ATS score, always free", "Free Resume Improver fixes", "5 job applies · 4 free templates"]],
  ["starter", "Starter", "5 credits", ["AI-reviewed ATS & job match checks", "All premium templates", "Unlimited AI writing help"]],
  ["professional", "Professional", "20 credits", ["AI resume rewrites, before/after", "Naukri Profile Builder", "PDF + Word downloads"]],
  ["premium", "Premium", "50 credits", ["Lowest price per credit", "Version history", "Everything in Professional"]],
] as const;

export default function Home() {
  const [open, setOpen] = useState(false);
  const [country, setCountry] = useState("IN");
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => { // Supabase may return a login token to the site root; hand it to the dashboard
    if (location.hash.includes("access_token")) location.replace("/dashboard/" + location.hash);
    setCountry(detectCountry());
    supabase()?.auth.getSession().then(({ data }) => setSignedIn(!!data.session)).catch(() => {});
  }, []);
  const start = signedIn ? "/dashboard/" : "/signup/";
  const pick = (cc: string) => { setCountry(cc); try { localStorage.setItem("rk_country", cc); } catch {} };
  const cur = currencyOf(country);
  return (
    <main>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ldJson) }} />
      <Stage />
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#05070f]/60 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-3">
          <Link href="/" className="flex text-lg" aria-label="ResumeNova AI home"><Logo /></Link>
          <nav className="hidden gap-7 text-sm md:flex">{nav.map(([n, h]) => <a key={n} href={h} className="muted transition hover:text-white">{n}</a>)}</nav>
          <div className="flex items-center gap-2">
            <CountryPicker value={country} onChange={pick} />
            {signedIn ? <Link className="btn btn-primary hidden sm:inline-flex" href="/dashboard/">Open my dashboard</Link> : <><Link className="btn hidden sm:inline-flex" href="/login/">Log in</Link><Link className="btn btn-primary hidden sm:inline-flex" href="/signup/">Start free</Link></>}
            <button className="md:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
          </div>
        </div>
        {open && <div className="flex flex-col gap-3 px-5 pb-4 md:hidden">{nav.map(([n, h]) => <a key={n} href={h} onClick={() => setOpen(false)}>{n}</a>)}{signedIn ? <Link className="btn btn-primary" href="/dashboard/">Open my dashboard</Link> : <><Link className="btn btn-primary" href="/signup/">Start free</Link><Link className="btn" href="/login/">Log in</Link></>}</div>}
      </header>

      {/* HERO */}
      <section className="relative px-5 pb-20 pt-14 md:pt-24">
        <div className="mx-auto grid max-w-6xl items-center gap-14 lg:grid-cols-[1.1fr_.9fr]">
          <div>
            <span className="chip"><span className="pulse-dot" /><span className="font-mono text-[11px] tracking-wider text-[#c6ff3d]">AI CAREER SUITE · BUILT FOR JOB SEEKERS WORLDWIDE</span></span>
            <h1 className="mt-6 text-3xl font-bold tracking-tight text-white/90 md:text-4xl">Free AI Resume Checker &amp; ATS Score Analyzer</h1>
            <div className="mt-3 text-5xl font-extrabold leading-[1.03] tracking-tight md:text-7xl" aria-hidden="true">Your resume,<br />reviewed by an <br /><Typer words={["ATS checker.", "career coach.", "recruiter's eye.", "job finder."]} /></div>
            <p className="muted mt-6 max-w-xl text-lg">Upload once. We read it completely, score it like an ATS, find live jobs that fit, build a Naukri-ready profile and help you rewrite every line — without ever inventing facts.</p>
            <div className="mt-9 flex flex-wrap gap-4"><Link className="btn btn-primary !px-6 !py-3 text-base" href={start}>Analyze my resume free <ArrowUpRight size={18} /></Link><a className="btn !px-6 !py-3 text-base" href="#how">See how it works</a></div>
            <div className="mt-10 grid max-w-md grid-cols-3 gap-4 font-mono">
              {[[100, "point ATS rubric"], [10, "seconds to your ATS score"], [0, "invented facts"]].map(([n, l]) => <div key={l as string}><div className="neon text-4xl font-bold"><CountUp to={n as number} /></div><div className="muted text-[11px] leading-tight">{l}</div></div>)}
            </div>
          </div>

          {/* command-center mock */}
          <div className="relative mx-auto w-full max-w-lg" aria-label="Product preview">
            <div className="float"><div className="glass hud overflow-hidden p-5">
              <div className="flex items-center justify-between font-mono text-[11px]"><span className="text-[#35e8ff]">● resume.pdf — ATS SCAN</span><span className="muted">preview</span></div>
              <div className="relative mt-3 overflow-hidden rounded-xl border border-white/10 bg-[#070a16] p-4">
                <div className="scanbeam" />
                {[88, 62, 94, 50, 76, 68, 90, 56].map((w, i) => <div key={i} className="mb-2.5 h-2 rounded bg-white/10" style={{ width: `${w}%` }} />)}
                <div className="mt-3 flex flex-wrap gap-1.5">{["Python", "Playwright", "LLMs", "CI/CD"].map((t) => <span key={t} className="chip text-[#c6ff3d]">{t}</span>)}</div>
              </div>
              <div className="mt-4 flex items-center gap-4">
                <div className="relative h-24 w-24 shrink-0"><svg viewBox="0 0 100 100" className="-rotate-90"><circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,255,255,.1)" strokeWidth="9" /><circle cx="50" cy="50" r="42" fill="none" stroke="#c6ff3d" strokeWidth="9" strokeLinecap="round" strokeDasharray="216 264" style={{ filter: "drop-shadow(0 0 8px #c6ff3d)" }} /></svg><div className="absolute inset-0 grid place-items-center text-2xl font-extrabold"><CountUp to={82} /></div></div>
                <ul className="flex-1 space-y-2 font-mono text-[11px]">{[["PARSING", 92], ["STRUCTURE", 80], ["KEYWORDS", 68], ["CLARITY", 74]].map(([k, v]) => <li key={k as string}><div className="muted flex justify-between"><span>{k}</span><span>{v}</span></div><div className="bar !h-1.5"><i style={{ width: `${v}%` }} /></div></li>)}</ul>
              </div>
            </div></div>
            <div className="float b absolute -bottom-6 -left-6 hidden w-60 sm:block"><div className="glass p-3 text-xs"><div className="flex items-center gap-2 font-semibold"><Radar size={14} className="text-[#c6ff3d]" />Job Finder</div><div className="mt-2 flex items-center justify-between"><span>Automation Engineer</span><span className="font-mono text-[#c6ff3d]">91%</span></div><div className="muted">Remote · 2d ago</div></div></div>
            <div className="float absolute -right-4 -top-5 hidden sm:block"><div className="glass p-3 text-xs"><div className="flex items-center gap-2 font-semibold"><Sparkles size={14} className="text-[#35e8ff]" />AI review</div><div className="muted mt-1">Reviewing wording… <span className="font-mono text-[#35e8ff]">64%</span></div><div className="bar mt-1.5 !h-1.5"><i style={{ width: "64%" }} /></div></div></div>
          </div>
        </div>
      </section>

      {/* MARQUEE */}
      <div className="overflow-hidden border-y border-white/10 bg-white/[.02] py-4" aria-hidden="true">
        <div className="marquee font-mono text-xs tracking-[.3em]">{[...ticker, ...ticker].map((t, i) => <span key={i} className="mx-7 flex items-center gap-7 text-white/70">{t}<span className="text-[#35e8ff]">✦</span></span>)}</div>
      </div>

      {/* FEATURES — bento */}
      <section id="features" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="font-mono text-sm text-[#35e8ff]">// CAPABILITIES</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">One upload. <span className="neon">A whole career toolkit.</span></h2></Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {bento.map(([Icon, t, d, span, glow], i) => (
            <Reveal key={t} delay={i * 70} className={span === "col-span-2" ? "lg:col-span-2" : ""}><Tilt className="h-full p-6" glow={glow}>
              <div className="grid h-12 w-12 place-items-center rounded-xl border border-white/10 bg-white/5" style={{ color: `rgb(${glow})`, boxShadow: `0 0 30px -8px rgba(${glow},.7)` }}><Icon size={22} /></div>
              <h3 className="mt-5 text-xl font-bold">{t}</h3><p className="muted mt-2 text-sm leading-relaxed">{d}</p>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* HOW */}
      <section id="how" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="font-mono text-sm text-[#c6ff3d]">// HOW IT WORKS</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">Five steps. <span className="neon">Every one visible.</span></h2><p className="muted mt-3 max-w-2xl">You watch a live progress bar at every step — no black box. Fast AI for reading and advice, a premium engine for rewrites, and OCR for scanned files.</p></Reveal>
        <ol className="relative mt-12 grid gap-4 md:grid-cols-5">
          {pipeline.map(([t, d], i) => (
            <Reveal key={t} delay={i * 90}><li className="glass glow-card h-full p-5"><div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] font-mono text-sm font-bold text-[#04110a]">{i + 1}</div><h3 className="mt-4 font-bold">{t}</h3><p className="muted mt-1 text-xs leading-relaxed">{d}</p></li></Reveal>
          ))}
        </ol>
        <Reveal><div className="glass mt-6 flex flex-wrap items-center gap-4 p-5"><Lock className="text-[#c6ff3d]" /><p className="muted text-sm">You stay in control: every AI change is shown to you first, and facts that are not in your resume are never added.</p></div></Reveal>
      </section>

      {/* PRICING */}
      <section id="pricing" className="mx-auto max-w-6xl px-5 py-24">
        <Reveal><p className="flex items-center gap-2 font-mono text-sm text-[#8b5cf6]"><Globe2 size={15} />// PRICING · SHOWN IN {cur}</p><h2 className="mt-2 text-4xl font-bold md:text-5xl">Pay once. <span className="neon">Use anywhere.</span></h2><p className="muted mt-3">No subscription. Credits last 365 days and are refunded automatically if an AI job fails.</p></Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {planInfo.map(([id, n, c, f], i) => (
            <Reveal key={id} delay={i * 80}><Tilt className={`relative h-full p-6 ${id === "professional" ? "hud" : ""}`} glow={id === "professional" ? "198,255,61" : "53,232,255"}>
              {id === "professional" && <span className="absolute -top-3 right-4 rounded-full bg-gradient-to-r from-[#c6ff3d] to-[#35e8ff] px-3 py-0.5 font-mono text-[10px] font-bold text-[#04110a]">MOST POPULAR</span>}
              <h3 className="font-bold">{n}</h3><div className="mt-3 text-4xl font-extrabold">{id === "free" ? money(0, cur) : money(PRICES[id][cur], cur)}</div><div className="muted font-mono text-xs">{c}</div>
              <ul className="muted mt-5 space-y-2 text-sm">{f.map((x) => <li key={x} className="flex gap-2"><Check size={15} className="mt-0.5 shrink-0 text-[#c6ff3d]" />{x}</li>)}</ul>
              <Link href={signedIn ? "/dashboard/#billing" : "/signup/"} className={`btn mt-6 w-full ${id === "professional" ? "btn-primary" : ""}`}>Get started</Link>
            </Tilt></Reveal>
          ))}
        </div>
      </section>

      {/* ABOUT */}
      <section id="about" className="mx-auto max-w-4xl px-5 py-16">
        <Reveal><h2 className="text-3xl font-bold md:text-4xl">What is <span className="neon">ResumeNova AI?</span></h2>
          <p className="muted mt-4 leading-relaxed">ResumeNova AI is an online resume checker and ATS resume analyzer. Upload your resume and it is read completely, scored on a transparent 100-point rubric covering parsing, structure, completeness, keywords and clarity, and reviewed by AI for wording and gaps. You then get clear fixes you can apply in one click.</p></Reveal>
        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {[["How the resume checker works", "Your file is read page by page, split into sections, scored by the rubric, and reviewed by AI. Add a job description to see a keyword-match score for that role."], ["Why use it", "Instant results, a free rule-based score, specific fixes instead of generic tips, and AI that never invents facts about you."], ["Improve your ATS score", "Use standard headings, a simple layout, quantified achievements and the keywords the job asks for. The Resume Improver walks you through each change."]].map(([t, d]) => <Reveal key={t}><div className="glass h-full p-5"><h3 className="font-bold">{t}</h3><p className="muted mt-2 text-sm leading-relaxed">{d}</p></div></Reveal>)}
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-3xl px-5 py-24">
        <Reveal><h2 className="text-4xl font-bold">Questions, <span className="neon">answered.</span></h2></Reveal>
        <div className="mt-8 space-y-3">{faqs.map(([q, a]) => <Reveal key={q}><details className="glass group p-5"><summary className="flex cursor-pointer items-center justify-between font-semibold">{q}<ChevronDown size={18} className="text-[#35e8ff] transition group-open:rotate-180" /></summary><p className="muted mt-3 text-sm">{a}</p></details></Reveal>)}</div>
      </section>

      <section className="mx-auto max-w-6xl px-5 pb-16">
        <Reveal><div className="glass hud overflow-hidden p-10 text-center"><div className="pointer-events-none absolute left-1/2 top-0 h-48 w-96 -translate-x-1/2 rounded-full bg-[#35e8ff]/20 blur-[80px]" /><h2 className="relative text-4xl font-extrabold md:text-6xl">Get shortlisted <span className="neon">faster.</span></h2><p className="muted relative mx-auto mt-3 max-w-lg">Your first AI-reviewed ATS check is free. No card needed.</p><Link href={start} className="btn btn-primary relative mt-7 !px-7 !py-3 text-base">{signedIn ? "Open my dashboard" : "Start free"} <ArrowUpRight size={18} /></Link></div></Reveal>
      </section>

      <SiteFooter />
    </main>
  );
}
