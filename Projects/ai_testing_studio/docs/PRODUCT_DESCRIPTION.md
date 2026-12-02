# RK Testing Studio

### Give it a website. Get back a tested, documented, GitHub-ready automation suite.

![RK Testing Studio](../screenshots/cover.png)

**RK Testing Studio** is an AI-powered test automation platform you own and run yourself. It explores your application like a real tester, writes the **test scenarios**, **test cases** and **automation scripts**, **publishes them to your GitHub repository**, runs them, repairs the ones that break, and gives you a report you can send to a customer.

You get the **complete Python source code**. No subscription, no per-seat licence from a third party, no vendor holding your data.

---

## Short listing text (for a store page or social post)

> **RK Testing Studio – AI test automation with full GitHub source code.**
> Point it at any website. It discovers every page, generates test scenarios, detailed test cases and runnable Playwright/Selenium scripts, pushes them to GitHub, executes them, self-heals broken locators and exports HTML, Excel and JSON reports. Web, API and Mobile. Self-hosted, private accounts, Docker-ready. Includes the complete source code, setup guide and documentation.

---

## Why teams want it

| The old way | With RK Testing Studio |
| --- | --- |
| Someone clicks through the app for days to learn what is there | A real browser maps every view, form and control in minutes, signed in and signed out |
| Test cases are written by hand in spreadsheets | AI writes scenarios and detailed test cases from what was actually observed; you review and approve |
| Scripts are coded one by one, with guessed selectors | Scripts are generated from a verified locator repository, so selectors are not invented |
| Tests break on every UI change and someone repairs them | Auto-fix re-finds elements on the live app, re-runs, and marks fixed tests HEALED |
| Getting the suite into the repository is manual | One click publishes a clean branch, with a preview of exactly what will change |
| Reports are assembled by hand | Executive summary, traceability, defects and evidence export as HTML, Excel, JSON or ZIP |

---

## Everything you can do with it

### 1. Test scenario generation

- Business-level scenarios written from the **discovered application**, not from guesswork.
- **Coverage levels:** BASIC (critical happy paths), INTERMEDIATE (adds validation, boundaries, errors), ADVANCED (adds accessibility, responsive behaviour, authorization, edge cases), or **CUSTOM** with the categories you choose: Positive, Negative, Functional, Regression, Boundary, Validation, UI, Navigation, Accessibility, Responsive, Error Handling, Integration, Authentication. API projects add Security, Contract and Performance.
- Each scenario carries a module, page, preconditions, test type, priority (Critical to Low), expected outcome and an automation-suitability rating (High, Medium, Low, Manual only).
- Scenarios are tied to the real view they belong to, and a signed-in view is tested signed in.
- **Review workflow:** edit any scenario, add your own, approve or send back to draft in bulk, or tell the AI what to change in plain words ("add negative cases for the sign-in form"). Changing something resets the approval of whatever it touches.

### 2. Test case generation

- Detailed, ready-to-run test cases expanded from approved scenarios: title, description, preconditions, **test data**, numbered **steps**, **expected result**, priority, type, tags, and whether the case is automatable.
- **Grounded in what was observed.** Headings, messages and dropdown options recorded in discovery are given to the model with strict rules: quote only observed text, never invent what appears after a click. Quoted text that nothing observed is corrected to the closest real wording or tagged `unverified-text` and held back for manual review.
- Manual and AI cases live together: add your own test cases next to the generated ones.
- **Export to Excel:** Test Scenarios, Test Cases and a Coverage Summary in one workbook (or separately), with formula-injection protection so the file is safe to open and share.
- **API test cases** are structured requests (method, path, parameters, headers, body, saved variables, expected status, headers, JSON checks and schema) validated against your imported OpenAPI definition before they are accepted.

### 3. Test script generation

- Approved test cases become a **complete, runnable automation project**, not loose snippets.
- **Frameworks:** Playwright with Python (pytest), TypeScript or JavaScript; Selenium with Python or Java; API tests with Python (pytest + httpx); Mobile tests with Appium (Python).
- **Browsers:** Chromium, Firefox, WebKit, Chrome and Edge (Selenium images ship Chromium and Firefox).
- **Page-object style project:** page classes, base page, shared runtime, `config/locators.json`, `config/views.json` and `config/auth.json`, `.env.example`, `.gitignore`, `pytest.ini`, requirements and a README.
- **No invented selectors.** Every element is resolved from the locator repository built during discovery. Locators are ranked (the app's own test id, then role and accessible name, label, placeholder, id/name, visible text, and positional CSS/XPath last) and checked live to match exactly one element.
- **Scripts are walked on paper before they are written.** A script that cannot be mapped to real elements, or has no assertion, is reported as skipped with the reason instead of being run as a half-working test.
- **Smart runtime** in the generated code: opens the right view, signs in from environment variables, replays the recorded clicks, waits for single-page apps to settle, falls back to alternative selectors and records what worked for auto-fix.
- **Edit inside the app:** open any generated file, change it, save, or ask the AI to modify it. Download the whole project as a ZIP.
- **Traceability matrix:** scenario to test case to script file to result, with notes on anything not automated.
- Secrets never appear in code: credentials use `{{env:NAME}}` placeholders resolved at run time.

### 4. Upload to GitHub

Publishing is a first-class feature, with a safety net at every step.

- **Link and verify** your repository with a personal access token. The token is kept in memory only and is never stored on disk or in the database.
- **Clean-branch publishing.** Creates a branch containing only your generated test project: none of the files from `main`. The default branch is never touched. Publish again and the same branch is updated with a new commit; removed files disappear.
- **Or use an existing branch / commit from a base branch** and open a **pull request** automatically.
- **Preview before you publish.** See exactly which files will be added, changed or left alone, before anything is written.
- **Multi-channel repositories.** Web, API and Mobile projects can live side by side in one repository. Shared files are merged safely instead of overwritten: `requirements.txt` gets missing packages added, `pytest.ini` markers and paths are merged, `.gitignore` and `.env.example` only gain missing lines, and your README is only edited between marked sections.
- **Never commits secrets.** Credentials, tokens, app binaries, run output and logs are blocked from every commit and every ZIP.
- **Optional folder prefix** (for example `e2e/`) to place the project inside an existing repository.
- **AI-written branch names, commit messages and pull-request text.**
- **Import tests from GitHub:** pull an existing test project from a branch, tag or commit and run it in the studio.
- **Auto-fix pushes:** when the repair loop verifies a fix, the corrected files go to your branch in one commit. Healed locators can open a pull request that is **never merged automatically**.

### 5. Discovery that thinks like a tester

- A real Playwright browser **signs in once** and clicks through sidebar items, menus, tabs, radios and links inside that live session, then explores the signed-out views (welcome, sign-in, sign-up, reset) in a fresh one.
- Works on **single-page apps** (Streamlit, React and others) that keep one URL, by recording the clicks that open every view ("How to reach").
- Records elements, forms and their constraints, headings, messages, dropdown options, console errors, network activity, accessibility snapshots and screenshots.
- **Safe probes:** it tries the sign-in form once with a wrong password to learn the real error text.
- **Never clicks** destructive controls: log out, delete, save, send, submit, upload, social sign-in.
- Detects whether the app needs sign-in details (UI account, API key, bearer token, basic auth, OAuth2 client credentials) and stores them **encrypted**.
- Optional vision model reads page screenshots for better understanding.

### 6. Execution you can trust

- **Docker** (isolated containers with CPU/memory limits) or **local** mode. Playwright runs in the official Playwright images.
- **Background jobs.** Close the tab, lock the laptop, the run continues. Live per-test table, stage timeline and log on every page.
- **Parallel browsers** for Python projects.
- **Honest statuses:** PASS, FAIL, HEALED, INCONCLUSIVE (flaky or unexplained), SKIPPED. A test that passes only on retry is never reported as PASS.
- **Evidence per test:** executed steps, DOM at the moment of failure, screenshot, JUnit XML.

### 7. Self-healing and auto-fix

- Every failure is classified: application defect, automation issue, locator drift, test data, environment, timeout, assertion.
- Up to **3 repair rounds**: elements are searched again on the live application, replacements are used only when exactly one element clearly matches, script problems (wrong start view, missing click or wait) get an AI repair as exact text replacements.
- Assertions are **never weakened** and credentials are never hardcoded. If discovery saw the expected text, a mismatch is reported as a possible regression, not "fixed".
- Failures still open after the last attempt become **defect reports** with steps to reproduce, expected vs actual result and evidence.

### 8. Reports your customers will read

- Executive summary, pass-rate dashboard, results by module, traceability, defects and healing history, run history.
- Export as **HTML**, **Excel**, **JSON** or **ZIP with evidence**. HTML reports are escaped, carry a content-security policy and embed no remote resources. Secrets are masked.

### 9. Web, API and Mobile in one workspace

- **Web:** all of the above.
- **API:** import OpenAPI/Swagger-style definitions, generate scenarios and structured test cases, run pytest + httpx tests with status, header, JSON-path and schema checks, chained requests (save a value, reuse it later) and saved credentials for API keys, bearer tokens, basic auth and OAuth2.
- **Mobile:** upload an APK, analyse it through Appium, and generate Appium tests from the screens and elements found.
- A project can combine any of the three: *Web, API, Mobile, Web + API, Mobile + API, Web + Mobile, Web + Mobile + API*.

### 10. Private accounts for every user or customer

- Email and password sign-up, optional **Google** and **GitHub** sign-in, 30-day "keep me signed in" sessions.
- Passwords stored as bcrypt hashes, account lockout after repeated failures, emailed reset codes.
- Every project, run and report belongs to its account and is never listed to anyone else, so you can serve several customers from one installation.
- Optional durable backups to an S3-compatible bucket or a folder, for hosts that wipe their disk.

---

## Security and trust

- Secrets masked in logs, reports, defects, audit entries and exports.
- Target URLs validated; private/loopback addresses blocked unless you allow them.
- Path-traversal protection in the file store; secret files excluded from ZIPs and GitHub commits.
- Only timings and token counts of AI calls are logged, never prompts or responses.
- An audit log and status page show what the studio did and when.

---

## What you receive with the GitHub source code

- The **complete application source** (Python, Streamlit), organised into clear layers: UI, workflow, AI, discovery, locators, generation, automation, execution, analysis, API, mobile, GitHub, reporting and storage.
- Nine specialised **AI agents** and their prompts, fully readable and editable.
- Framework **adapters** for Playwright (Python, TypeScript, JavaScript), Selenium (Python, Java), API and Appium, so you can tune the generated code to your standards.
- A **test suite** with a local fixture website, a fake model client and a fake GitHub API, so you can change the code with confidence.
- A **benchmark** that measures discovery, execution and auto-fix on a sample app without any AI model.
- **Docker and docker-compose** files, runner images for Selenium, a `packages.txt` for Linux hosts, and `.env.example` documenting every setting.
- **Documentation:** this description, a [product overview with screenshots](PRODUCT_OVERVIEW.md), a step-by-step [setup guide](SETUP_GUIDE.md) and a full technical README.
- **Model freedom:** ships configured for NVIDIA Nemotron, and works with any OpenAI-compatible endpoint by changing three settings.

---

## Who should buy it

- **QA and test-automation engineers** who want a head start on every new project.
- **Software testing agencies and freelancers** who deliver automation to several customers and want a branded, private, self-hosted tool.
- **Development teams** who want tests generated and pushed to their own repository.
- **Startups and product companies** without a dedicated QA team.
- **Developers** who want to resell, white-label or extend an AI testing product (check the licence terms you receive).

---

## Get started in minutes

```powershell
git clone <your-repository-url>
cd ai_testing_studio
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env        # add your NVIDIA_API_KEY
streamlit run app.py
```

Open <http://localhost:8501>, create an account, add a project and press *Run discovery*. Full instructions are in the [setup guide](SETUP_GUIDE.md).

---

## Requirements

- Python 3.11 or newer
- An NVIDIA API key or any OpenAI-compatible key for the AI features (billed by your model provider, not included)
- Docker is optional but recommended for isolated test runs
- A GitHub personal access token if you want to publish to GitHub

## Good to know

- Scenarios, test cases and scripts are **drafts for human approval**. The studio is built so that nothing runs until a person approves it.
- The AI features need your own model key. Discovery, execution and reporting work without one.
- The screenshots show a real discovery-to-report run on a demo application (5 views, 47 locators, 28 generated files, 9 of 9 tests passing) using sample scenario and test-case text.
- Live GitHub publishing, Docker execution, the TypeScript/JavaScript and Java projects, and the Mobile channel are covered by automated tests with fakes and rendered-code checks rather than end-to-end runs in this release.
- SQLite is the storage backend; PostgreSQL is not yet implemented.
