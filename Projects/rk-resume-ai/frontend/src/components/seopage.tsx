import Link from "next/link";
import { ArrowUpRight, Check } from "lucide-react";
import { Logo, LogoMark } from "@/components/logo";
import { Stage } from "@/components/fx";
import { PAGES, SITE_NAME, SeoPageDef, abs, pageBySlug, pageUrl } from "@/lib/seo";

/** A public, fully static feature page. All text is in the generated HTML, so search engines read it without running JavaScript. */
export function SeoPage({ page }: { page: SeoPageDef }) {
  const related = page.related.map((s) => pageBySlug(s)).filter(Boolean) as SeoPageDef[];
  const ld = {
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "WebPage", "@id": pageUrl(page.slug) + "#page", url: pageUrl(page.slug), name: page.title, description: page.description, isPartOf: { "@id": abs("/#website") }, inLanguage: "en" },
      { "@type": "BreadcrumbList", itemListElement: [{ "@type": "ListItem", position: 1, name: SITE_NAME, item: abs("/") }, { "@type": "ListItem", position: 2, name: page.nav, item: pageUrl(page.slug) }] },
      { "@type": "FAQPage", mainEntity: page.faqs.map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })) },
    ],
  };
  return (
    <main>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />
      <Stage />
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#05070f]/60 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-3">
          <Link href="/" className="flex text-lg" aria-label="ResumeNova AI home"><Logo /></Link>
          <nav aria-label="Main" className="hidden gap-6 text-sm md:flex">
            <Link href="/ats-resume-checker/" className="muted transition hover:text-white">ATS Resume Checker</Link>
            <Link href="/ai-resume-builder/" className="muted transition hover:text-white">AI Resume Builder</Link>
            <Link href="/ai-interview-preparation/" className="muted transition hover:text-white">Interview Preparation</Link>
            <Link href="/ai-career-tools/" className="muted transition hover:text-white">All tools</Link>
          </nav>
          <div className="flex items-center gap-2"><Link className="btn hidden sm:inline-flex" href="/login/">Log in</Link><Link className="btn btn-primary" href="/signup/">Start free</Link></div>
        </div>
      </header>

      <article className="mx-auto max-w-4xl px-5 pb-16 pt-12 md:pt-16">
        <nav aria-label="Breadcrumb" className="muted mb-6 text-xs"><Link href="/" className="hover:text-white">{SITE_NAME}</Link> <span aria-hidden="true">/</span> <span>{page.nav}</span></nav>
        <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">{page.h1}</h1>
        <p className="muted mt-5 text-lg leading-relaxed">{page.intro}</p>
        <div className="mt-7 flex flex-wrap gap-3"><Link className="btn btn-primary !px-6 !py-3" href="/signup/">Try it free <ArrowUpRight size={17} /></Link><Link className="btn !px-6 !py-3" href="/">Back to {SITE_NAME}</Link></div>

        {page.sections.map((s) => (
          <section key={s.h2} className="mt-12"><h2 className="text-2xl font-bold md:text-3xl">{s.h2}</h2><p className="muted mt-3 leading-relaxed">{s.body}</p></section>
        ))}

        <section className="glass mt-12 p-6"><h2 className="text-2xl font-bold">{page.bullets.h2}</h2>
          <ul className="mt-4 space-y-2 text-sm">{page.bullets.items.map((x) => <li key={x} className="flex gap-2"><Check size={16} className="mt-0.5 shrink-0 text-[#c6ff3d]" />{x}</li>)}</ul></section>

        <section className="mt-12"><h2 className="text-2xl font-bold md:text-3xl">How it works</h2>
          <ol className="mt-4 space-y-3">{page.steps.map((x, i) => <li key={x} className="flex items-start gap-3"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-[#c6ff3d] to-[#35e8ff] font-mono text-sm font-bold text-[#04110a]">{i + 1}</span><span className="muted pt-1">{x}</span></li>)}</ol></section>

        <section className="mt-12"><h2 className="text-2xl font-bold md:text-3xl">Frequently asked questions</h2>
          <div className="mt-4 space-y-3">{page.faqs.map(([q, a]) => <div key={q} className="glass p-5"><h3 className="font-semibold">{q}</h3><p className="muted mt-2 text-sm leading-relaxed">{a}</p></div>)}</div></section>

        <section className="mt-12"><h2 className="text-2xl font-bold md:text-3xl">Related tools</h2>
          <ul className="mt-4 grid gap-3 sm:grid-cols-3">{related.map((r) => <li key={r.slug}><Link href={`/${r.slug}/`} className="glass glow-card block h-full p-4 text-sm font-semibold transition hover:text-[#35e8ff]">{r.nav}<span className="muted mt-1 block text-xs font-normal">{r.description.slice(0, 90).replace(/\s+\S*$/, "")}…</span></Link></li>)}</ul></section>

        <section className="glass hud mt-12 p-8 text-center"><h2 className="text-2xl font-extrabold md:text-3xl">Start with your own resume</h2><p className="muted mt-2 text-sm">Create a free account, upload your resume and see your ATS score in seconds.</p><Link className="btn btn-primary mt-5 !px-7 !py-3" href="/signup/">Analyze my resume free</Link></section>
      </article>

      <SiteFooter />
    </main>
  );
}

/** Footer with links to every public page (also used on the homepage). */
export function SiteFooter() {
  return (
    <footer className="border-t border-white/10 px-5 py-10 text-sm">
      <div className="mx-auto max-w-6xl">
        <nav aria-label="Footer" className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">{PAGES.map((p) => <Link key={p.slug} href={`/${p.slug}/`} className="muted transition hover:text-white">{p.nav}</Link>)}</nav>
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3"><span className="flex items-center gap-2"><LogoMark size={20} /> {SITE_NAME}</span><span className="muted">Scores are estimates, not guarantees of interviews or hiring.</span></div>
      </div>
    </footer>
  );
}
