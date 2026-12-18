"""Builds the AI Testing Studio marketing website: plain HTML + CSS, no framework, fast and crawlable.

    python marketing/build.py --site-url https://aitestingstudio.pages.dev --contact [REDACTED_EMAIL_ADDRESS_3]

Every page gets a unique title and description, an absolute canonical URL, Open Graph / Twitter tags, JSON-LD (SoftwareApplication,
Organization, BreadcrumbList; FAQPage only on the FAQ page) and a link to the app. sitemap.xml and robots.txt are written for the URL given,
so there is never a placeholder address in production. Output: marketing/site/ (ready for GitHub Pages or Cloudflare Pages).
Only features the app really has are described; nothing here claims customers, ratings or rankings.
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import date
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "site"
SHOTS = HERE.parent / "screenshots"
APP_URL = "https://aitestingstudio.streamlit.app/"
NAME = "AI Testing Studio"

FEATURE_PAGES = [
    ("ai-test-case-generator", "AI Test Case Generator", "Generate detailed, reviewable test cases from your website and requirement documents with AI.",
     "07-test-cases.png", [
        ("Test cases written from what really exists", "The studio opens your application in a real browser and records every view, field, button, "
         "message and dropdown option. Test cases are written from that record, so steps use the labels your users actually see."),
        ("Your requirements come first", "Upload a requirements document, user stories or a specification (PDF, Word, Excel, text or images). "
         "Every requirement is listed with an id, and each test case cites the requirement it proves."),
        ("Complete, structured cases", "Each case has a title, preconditions, test data, numbered steps, an expected result, a priority and a type, "
         "and is marked as automatable or manual. Edit, approve or ask the AI for changes in plain words."),
        ("Export", "Download scenarios, test cases and a coverage summary as one Excel workbook."),
     ]),
    ("ai-test-scenario-generator", "AI Test Scenario Generator", "Turn a website or a requirements document into prioritised, business-readable test scenarios.",
     "06-scenarios.png", [
        ("Journeys found by two AI models", "Each discovered page is read by two different AI models at the same time; the user journeys both agree on "
         "come first. Scenarios are designed around those journeys and around your requirements."),
        ("Coverage you choose", "Basic, intermediate, advanced or custom coverage: positive, negative, boundary, validation, navigation, accessibility, "
         "authentication and more."),
        ("Review before anything is built", "Every scenario has a module, page, priority, expected outcome and automation suitability. Approve them in bulk "
         "or one by one."),
     ]),
    ("playwright-test-automation", "Playwright Test Automation", "Generate runnable Playwright projects in Python, TypeScript or JavaScript from approved test cases.",
     "08-automation.png", [
        ("A real project, not snippets", "Page objects, a shared runtime, locator and view configuration, pytest or Playwright Test settings and a README."),
        ("Selectors that exist", "Every element comes from the locator repository built during discovery, ranked by stability (test ids, roles and "
         "accessible names first) and checked to match one element."),
        ("Checked before it runs", "Each script is walked through the recorded application on paper first: an assertion on text the page never showed, "
         "or a control on another screen, is corrected or reported instead of becoming a failing test."),
        ("Runs and repairs", "Run the suite in the studio, see each step's result, and let auto-fix re-find changed elements and re-run."),
     ]),
    ("selenium-test-automation", "Selenium Test Automation", "Generate Selenium test suites in Python or Java from the same reviewed test cases.",
     "08-automation.png", [
        ("Python or Java", "Selenium with Python (pytest) or Java (JUnit 5, Maven) from the same approved test cases and locators as Playwright."),
        ("Waits built in", "The generated runtime waits for elements and page changes, so tests do not depend on fixed sleeps."),
        ("Secrets stay out of code", "Credentials are read from environment variables at run time and never written into the scripts."),
     ]),
    ("api-testing-automation", "API Testing Automation", "Import an OpenAPI or Postman definition and get API scenarios, test cases and a pytest + httpx suite.",
     "09-execute.png", [
        ("From your definition", "Import OpenAPI (JSON or YAML) or a Postman collection; every endpoint, parameter and schema is listed."),
        ("Structured requests", "API test cases are requests with expected status codes, headers, JSON checks and schema validation, checked against "
         "your definition before they are accepted."),
        ("Saved connections", "API keys, bearer tokens, basic auth and OAuth2 client credentials are stored encrypted and referenced by name."),
     ]),
    ("github-testing-integration", "GitHub Testing Integration", "Publish the generated test suite to a branch of your GitHub repository and open a pull request.",
     "10-results.png", [
        ("Preview first", "See exactly which files will be added or changed before anything is written to your repository."),
        ("Your main branch is never touched", "The suite goes to its own branch; a pull request can be opened for review. Shared files are merged safely."),
        ("No secrets in commits", "Credentials, tokens, run output and logs are blocked from every commit."),
     ]),
]

FAQ = [
    ("What does AI Testing Studio do?", "It explores your web application in a real browser, reads your requirement documents if you upload them, and "
     "generates test scenarios, test cases and runnable automation scripts (Playwright or Selenium). It can run the tests, analyse failures and publish "
     "the suite to GitHub."),
    ("Do I need to know how to code?", "No. Scenarios and test cases are plain language. The generated scripts are a normal project that a developer can "
     "read and change, but you can create and run them without writing code."),
    ("What counts as one AI generation?", "One discovery of a website, one reading of requirement documents, one round of scenarios, test cases or automation "
     "scripts, or one AI edit of a file. Running tests, reviewing, exporting and publishing are free. A failed action is given back."),
    ("How many free AI generations do I get?", "Every account gets a free daily allowance (5 per day at launch). Credit packs add more and are used after "
     "the free generations of the day."),
    ("Is this a subscription?", "No. Credit packs are one-time payments through Razorpay. Nothing renews automatically."),
    ("Can it test applications that need sign-in?", "Yes. Enter a test account once; it is stored encrypted and used by discovery and by the generated "
     "tests through environment variables. Use a test account, never a personal one."),
    ("Which file types can I upload as requirements?", "PDF, Word (.docx), Excel (.xlsx), text, Markdown, CSV, JSON and images (PNG, JPG, WebP). "
     "Scanned pages and images are transcribed by a vision model."),
    ("Is my data private?", "Projects, documents and results belong to your account and are not shown to other users. Do not upload confidential "
     "production data or real customer data; use test environments."),
    ("Will every generated test pass?", "No tool can promise that. Each script is checked against what was observed before it runs, which removes most "
     "invented steps, and auto-fix repairs many failures caused by changed elements. A failing test can also be a real bug in your application."),
]

CSS = """
:root{--navy:#0b1630;--blue:#1d4ed8;--cyan:#06b6d4;--green:#10b981;--ink:#0f172a;--muted:#475569;--line:#e2e8f0;--bg:#ffffff;--soft:#f1f5f9}
*{box-sizing:border-box}body{margin:0;font:16px/1.65 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg)}
a{color:var(--blue)}img{max-width:100%;height:auto;border-radius:12px;border:1px solid var(--line)}
.wrap{max-width:1100px;margin:0 auto;padding:0 20px}
header{background:var(--navy);color:#fff}header .wrap{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:14px 20px;flex-wrap:wrap}
header a{color:#cbd5e1;text-decoration:none;margin-right:16px}header a:hover,header a:focus{color:#fff}.brand{color:#fff!important;font-weight:800;font-size:1.1rem}
.btn{display:inline-block;padding:12px 20px;border-radius:10px;font-weight:700;text-decoration:none}
.btn-primary{background:var(--green);color:#fff!important}.btn-ghost{border:2px solid var(--cyan);color:var(--cyan)}
.hero{background:linear-gradient(135deg,var(--navy),#132a5e);color:#fff;padding:72px 0}.hero h1{font-size:clamp(2rem,4.5vw,3.2rem);line-height:1.15;margin:0 0 16px}
.hero p{font-size:1.15rem;color:#cbd5e1;max-width:680px}.cta{display:flex;gap:12px;flex-wrap:wrap;margin-top:24px}
section{padding:56px 0}section.soft{background:var(--soft)}h2{font-size:1.8rem;margin:0 0 12px}h3{margin:0 0 6px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:18px}.card{border:1px solid var(--line);border-radius:14px;padding:20px;background:#fff}
.steps{counter-reset:s;list-style:none;padding:0}.steps li{counter-increment:s;margin:0 0 14px;padding-left:44px;position:relative}
.steps li:before{content:counter(s);position:absolute;left:0;top:0;width:30px;height:30px;border-radius:50%;background:var(--blue);color:#fff;text-align:center;font-weight:700;line-height:30px}
.price{font-size:2rem;font-weight:800}.muted{color:var(--muted)}
details{border:1px solid var(--line);border-radius:12px;padding:14px 18px;margin:0 0 10px;background:#fff}summary{font-weight:700;cursor:pointer}
footer{background:var(--navy);color:#94a3b8;padding:36px 0;font-size:.95rem}footer a{color:#cbd5e1;margin-right:14px}
.crumbs{font-size:.9rem;color:var(--muted);margin-bottom:10px}
"""


def page(site: str, path: str, title: str, description: str, body: str, crumbs: list[tuple[str, str]] | None = None, extra_ld: list | None = None) -> str:
    base = site.rstrip("/")
    url = base + "/" + path
    ld = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": NAME, "applicationCategory": "DeveloperApplication",
         "operatingSystem": "Web", "url": APP_URL, "description": "AI Testing Studio helps QA engineers generate test cases, create automation scripts, "
         "and streamline software testing workflows using AI.", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"}},
        {"@context": "https://schema.org", "@type": "Organization", "name": NAME, "url": base + "/", "logo": base + "/favicon.svg"},
    ]  # fmt: skip
    if crumbs:
        ld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": base + "/" + href} for i, (name, href) in enumerate(crumbs)]})
    ld += extra_ld or []
    trail = ""
    if crumbs:
        trail = ('<div class="wrap" style="padding-top:18px"><nav class="crumbs" aria-label="Breadcrumb">'
                 + " / ".join(f'<a href="/{h}">{escape(n)}</a>' for n, h in crumbs[:-1]) + f" / {escape(crumbs[-1][0])}</nav></div>")  # fmt: skip
    scripts = "".join(f'<script type="application/ld+json">{json.dumps(x)}</script>' for x in ld)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><meta name="description" content="{escape(description)}">
<link rel="canonical" href="{url}"><link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website"><meta property="og:site_name" content="{NAME}"><meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{base}/og.png">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{escape(title)}"><meta name="twitter:description" content="{escape(description)}">
<meta name="twitter:image" content="{base}/og.png"><!--GSC-->
<style>{CSS}</style>{scripts}
</head><body>
<header><div class="wrap"><a class="brand" href="/">⚡ {NAME}</a>
<nav aria-label="Main"><a href="/features/">Features</a><a href="/pricing/">Pricing</a><a href="/docs/">Docs</a><a href="/faq/">FAQ</a>
<a class="btn btn-primary" data-event="start_free" href="{APP_URL}?utm_source=website&amp;utm_medium=header&amp;utm_campaign=start_free">Start Testing for Free</a></nav></div></header>
<main>{trail}{body}</main>
<footer><div class="wrap"><p><a href="/features/">Features</a><a href="/pricing/">Pricing</a><a href="/docs/">Documentation</a><a href="/faq/">FAQ</a>
<a href="/about/">About</a><a href="/contact/">Contact</a></p><p><a href="/privacy/">Privacy Policy</a><a href="/terms/">Terms of Service</a>
<a href="/refund/">Refund and Cancellation</a></p><p>© {date.today().year} {NAME}</p></div></footer>
<script>document.addEventListener('click',function(e){{var a=e.target.closest('[data-event]');if(a&&window.plausible)plausible(a.dataset.event)}});</script>
<!--ANALYTICS-->
</body></html>
"""


def start_button(campaign: str, label: str = "Start Testing for Free", page: str = "") -> str:
    return f'<a class="btn btn-primary" data-event="start_free" href="{APP_URL}{page}?utm_source=website&amp;utm_medium=cta&amp;utm_campaign={campaign}">{label}</a>'


def build(site: str, contact: str, gsc: str = "", plausible: str = "") -> list[str]:
    from ats_plans import packs

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "img").mkdir(parents=True)
    for shot in SHOTS.glob("*.png"):
        shutil.copy2(shot, OUT / "img" / shot.name)
    if (SHOTS / "cover.png").exists():
        shutil.copy2(SHOTS / "cover.png", OUT / "og.png")
    (OUT / "favicon.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0b1630"/>'
                                     '<path d="M36 6 14 36h14l-4 22 26-32H36z" fill="#10b981"/></svg>', encoding="utf-8")  # fmt: skip
    pages: dict[str, str] = {}
    cards = "".join(f'<div class="card"><h3><a href="/{slug}/">{escape(title)}</a></h3><p class="muted">{escape(desc)}</p></div>' for slug, title, desc, _, _ in FEATURE_PAGES)

    pages[""] = page(site, "", f"{NAME} | AI Test Case Generator & Automation Platform",
                     "AI Testing Studio helps QA engineers generate test cases, create automation scripts, and streamline software testing workflows using AI.", f"""
<section class="hero"><div class="wrap"><h1>AI-Powered Software Testing,<br>Simplified.</h1>
<p>Generate test cases, accelerate automation, and streamline your QA workflows with AI Testing Studio.</p>
<div class="cta">{start_button("home_hero")}<a class="btn btn-ghost" href="/features/">Explore Features</a></div></div></section>
<section><div class="wrap"><h2>From a website and a requirements document to a running test suite</h2>
<ol class="steps"><li><b>Add your application.</b> Enter its URL and, if it needs one, a test account. Upload requirement documents if you have them.</li>
<li><b>Discovery.</b> A real browser explores every view; two AI models read each page in parallel to understand what users do there.</li>
<li><b>Scenarios and test cases.</b> Designed from your requirements first and the discovered pages second. You review and approve them.</li>
<li><b>Automation.</b> Approved cases become a Playwright or Selenium project. Every step is checked against what the browser really saw.</li>
<li><b>Run, fix, report.</b> Run the suite, let auto-fix repair changed elements, publish to GitHub and export a report.</li></ol>
<img src="/img/04-discovery.png" alt="AI Testing Studio discovery page listing the views and controls found on a website" loading="lazy" width="1280" height="720"></div></section>
<section class="soft"><div class="wrap"><h2>What you can do</h2><div class="grid">{cards}</div></div></section>
<section><div class="wrap"><h2>Built to be trusted</h2><div class="grid">
<div class="card"><h3>No invented selectors</h3><p class="muted">Elements come from the locator repository recorded in your application, not from guesses.</p></div>
<div class="card"><h3>Your data is yours</h3><p class="muted">Projects, documents and results belong to your account. Sign-in details are stored encrypted and never written into code.</p></div>
<div class="card"><h3>Honest results</h3><p class="muted">Steps the AI could not ground in the real page are reported, not hidden in a test that is bound to fail.</p></div>
</div><p style="margin-top:28px">{start_button("home_bottom")}</p></div></section>""")

    pages["features/"] = page(site, "features/", f"Features | {NAME}", "AI test case, scenario and script generation, Playwright and Selenium automation, API testing, GitHub publishing and reports.",
                              f'<section><div class="wrap"><h1>Features</h1><p class="muted">Every feature listed here is available in the app today.</p><div class="grid">{cards}'
                              '<div class="card"><h3>Reports</h3><p class="muted">Executive summary, traceability from requirement to result, defects and evidence as HTML, Excel, JSON or ZIP.</p></div>'
                              '<div class="card"><h3>Self-healing</h3><p class="muted">When an element changes, auto-fix finds it again on the live page, re-runs the test and marks it healed.</p></div>'
                              f'</div><p style="margin-top:24px">{start_button("features")}</p></div></section>', [("Home", ""), ("Features", "features/")])

    for slug, title, desc, shot, blocks in FEATURE_PAGES:
        body = "".join(f"<h2>{escape(h)}</h2><p>{escape(t)}</p>" for h, t in blocks)
        others = " · ".join(f'<a href="/{s}/">{escape(t)}</a>' for s, t, *_ in FEATURE_PAGES if s != slug)
        pages[f"{slug}/"] = page(site, f"{slug}/", f"{title} | {NAME}", desc, f"""
<section class="hero"><div class="wrap"><h1>{escape(title)}</h1><p>{escape(desc)}</p><div class="cta">{start_button(slug)}</div></div></section>
<section><div class="wrap">{body}<p><img src="/img/{shot}" alt="{escape(title)} in AI Testing Studio" loading="lazy" width="1280" height="720"></p>
<p>See also: {others}</p></div></section>""", [("Home", ""), ("Features", "features/"), (title, f"{slug}/")])

    plans, free_daily = packs()
    rows = "".join(f'<div class="card"><h3>{escape(p["name"])}</h3><div class="price">₹{p["price"]}</div><p class="muted">one-time · {p["credits"]} AI generations · '
                   f'valid {p.get("valid_days", 365)} days</p><ul>{"".join(f"<li>{escape(f)}</li>" for f in p.get("features", []))}</ul>'
                   f'<a class="btn btn-primary" data-event="upgrade_click" href="{APP_URL}billing?utm_source=website&amp;utm_medium=pricing&amp;utm_campaign={p["id"]}">Buy in the app</a></div>'
                   for p in plans)  # fmt: skip
    pages["pricing/"] = page(site, "pricing/", f"Pricing | {NAME}", f"Start free with {free_daily} AI generations a day. Buy one-time credit packs when you need more. No subscription.", f"""
<section><div class="wrap"><h1>Pricing</h1><p>Every account gets <b>{free_daily} free AI generations every day</b>. Credit packs add more, are used after the free ones and are
<b>one-time payments, not subscriptions</b>. Prices are in Indian rupees and are taken by Razorpay.</p>
<div class="grid"><div class="card"><h3>Free</h3><div class="price">₹0</div><p class="muted">{free_daily} AI generations per day</p><ul><li>Discovery, scenarios, test cases and scripts</li>
<li>Playwright, Selenium and API automation</li><li>Run tests and view results</li><li>GitHub publishing and reports</li></ul>{start_button("pricing_free", "Start free", "billing")}</div>{rows}</div>
<p class="muted" style="margin-top:20px">One AI generation = one discovery, one requirement-document reading, one round of scenarios, test cases or scripts, or one AI file edit.
Running tests, reviewing, exporting and publishing are free. Team workspaces are not available yet.</p></div></section>""", [("Home", ""), ("Pricing", "pricing/")])

    faq_html = "".join(f"<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>" for q, a in FAQ)
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}
    pages["faq/"] = page(site, "faq/", f"FAQ | {NAME}", "Answers about AI generations, pricing, requirement documents, sign-in, privacy and test reliability.",
                         f'<section><div class="wrap"><h1>Frequently asked questions</h1>{faq_html}</div></section>', [("Home", ""), ("FAQ", "faq/")], [faq_ld])

    pages["docs/"] = page(site, "docs/", f"Getting started | {NAME}", "How to create a project, upload requirements, run discovery and generate, run and publish tests.", f"""
<section><div class="wrap"><h1>Getting started</h1><ol class="steps">
<li><b>Create an account</b> in the app with your email or Google.</li>
<li><b>Create a project.</b> Enter a name and the application URL. If the application needs sign-in, enter a <i>test</i> account on the Authentication tab.</li>
<li><b>Upload requirements (optional, recommended).</b> On Projects → Requirements, add PDF, Word, Excel, text or image files. The list of requirements found appears when reading finishes.</li>
<li><b>Discovery.</b> Press Discover. The browser explores the site; when it finishes, confirm the sign-in details on Connections.</li>
<li><b>Scenarios.</b> Generate, review and approve. Each scenario names the requirement it covers.</li>
<li><b>Test cases.</b> Generate from the approved scenarios, review and approve, or export to Excel.</li>
<li><b>Automation.</b> Choose Playwright or Selenium and generate. Download the project or publish it to GitHub.</li>
<li><b>Execute and results.</b> Run the suite. Failures are analysed; auto-fix repairs changed elements and re-runs them.</li></ol>
<h2>Limitations</h2><p>Discovery explores up to the page limit you set and never clicks destructive controls (delete, log out, payment). Behaviour that only appears after such
actions is not observed, so test cases for it are marked for manual review. Captchas and multi-factor sign-in cannot be automated.</p>
<p>{start_button("docs")}</p></div></section>""", [("Home", ""), ("Documentation", "docs/")])

    mail = f'<a href="mailto:{escape(contact)}">{escape(contact)}</a>'
    today = date.today().strftime("%d %B %Y")
    simple = {
        "about/": ("About", f"About {NAME}: an AI test design and automation tool for QA engineers.",
                   f"<h1>About {NAME}</h1><p>{NAME} was built by a QA engineer to remove the slowest parts of test work: learning an application, writing cases and keeping "
                   "selectors up to date. It combines a real browser, several AI models and strict checks against what was observed, so the output can be reviewed and trusted.</p>"),
        "contact/": ("Contact", f"Contact the {NAME} team.", f"<h1>Contact</h1><p>Questions, feedback, billing or privacy requests: {mail}.</p><p>We reply on working days.</p>"),
        "privacy/": ("Privacy Policy", f"How {NAME} collects, uses and protects your data.", f"""<h1>Privacy Policy</h1><p>Last updated {today}.</p>
<h2>What we collect</h2><p>Your name and email; the projects, URLs, documents and results you create; payment records from Razorpay (we never see or store card details);
and usage counts (how many AI generations you used).</p><h2>How we use it</h2><p>To run the service for you, to apply plan limits, to process payments and
to answer support requests. Website analytics, when enabled, are cookie-less and contain no email addresses or project data.</p>
<h2>AI processing</h2><p>Page content, screenshots and documents you provide are sent to the AI model provider (NVIDIA-hosted models) to generate results.
Do not upload real customer data or confidential production information.</p><h2>Sharing</h2><p>We do not sell your data. Other users cannot see your projects.</p>
<h2>Your rights</h2><p>Ask for a copy or deletion of your data at {mail}.</p>"""),
        "terms/": ("Terms of Service", f"Terms for using {NAME}.", f"""<h1>Terms of Service</h1><p>Last updated {today}.</p>
<p>By using {NAME} you agree to these terms. Only test applications you own or are authorised to test. Do not use the service against third-party sites
without permission, to overload systems, or to break the law. Generated tests are provided as they are; review them before relying on them.
We may suspend accounts that abuse the service. Credit packs are licences to use AI generations within their validity period. Contact: {mail}.</p>"""),
        "refund/": ("Refund and Cancellation Policy", f"Refunds and cancellations for {NAME} credit packs.", f"""<h1>Refund and Cancellation Policy</h1>
<p>Credit packs are one-time payments; there is no subscription to cancel and nothing renews.</p><p>Unused packs can be refunded in full within 7 days of purchase.
A pack that was partly used is refunded for the unused credits within 7 days. AI generations that fail are returned to your allowance automatically.
Write to {mail} with your payment reference. Approved refunds are returned through Razorpay to the original payment method, usually within 5-7 working days.</p>"""),
    }  # fmt: skip
    for path, (title, desc, body) in simple.items():
        pages[path] = page(site, path, f"{title} | {NAME}", desc, f'<section><div class="wrap">{body}</div></section>', [("Home", ""), (title, path)])

    for path, html in pages.items():
        if gsc:
            html = html.replace("<!--GSC-->", f'<meta name="google-site-verification" content="{escape(gsc)}">')
        if plausible:
            html = html.replace("<!--ANALYTICS-->", f'<script defer data-domain="{escape(plausible)}" src="https://plausible.io/js/script.tagged-events.js"></script>')
        target = OUT / path / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
    base = site.rstrip("/")
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{base}/{p}</loc><lastmod>{date.today()}</lastmod></url>\n" for p in pages) + "</urlset>\n", encoding="utf-8")  # fmt: skip
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    (OUT / "404.html").write_text(page(site, "404.html", f"Page not found | {NAME}", "This page does not exist.",
                                       f'<section><div class="wrap"><h1>Page not found</h1><p><a href="/">Go to the home page</a> or {start_button("404", "open the app")}.</p></div></section>'), encoding="utf-8")  # fmt: skip
    return list(pages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--site-url", required=True, help="the final public address of this website, e.g. https://aitestingstudio.pages.dev")
    parser.add_argument("--contact", required=True, help="the public contact email shown on Contact, Privacy, Terms and Refund pages")
    parser.add_argument("--google-verification", default="", help="Search Console HTML-tag verification code (optional)")
    parser.add_argument("--plausible-domain", default="", help="enable cookie-less Plausible analytics for this domain (optional)")
    parser.add_argument("--out", default="", help="output folder (default marketing/site)")
    args = parser.parse_args()
    if args.out:
        OUT = Path(args.out).resolve()
    built = build(args.site_url, args.contact, args.google_verification, args.plausible_domain)
    print(f"{len(built)} pages written to {OUT}")
