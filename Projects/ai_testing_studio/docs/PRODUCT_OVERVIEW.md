# RK Testing Studio – Product Overview

![RK Testing Studio welcome page](../screenshots/cover.png)

**RK Testing Studio** is a self-hosted web application that turns a website URL into a reviewed, runnable, self-healing automated test suite. You point it at an application; it explores the app like a tester, designs test scenarios and test cases, writes automation code, runs the tests, repairs broken locators, and hands you a report.

Everything is driven from one Streamlit interface and one workflow, from discovery to report. Every AI output is a draft that a person approves before it moves on.

## Who it is for

- QA teams who want to go from "we have a URL" to a runnable regression suite in hours, not weeks.
- Agencies and consultants who deliver test automation to several customers and need private, per-customer workspaces and shareable reports.
- Development teams who want generated Playwright or Selenium projects pushed to GitHub, with failing tests analysed automatically.

## What it does

| Step | What happens |
| --- | --- |
| 1. Project | Create a project with the application URL, environment, coverage level, framework and browser. |
| 2. Discovery | A real browser signs in (if you provide a test account) and clicks through menus, tabs and views, signed in and signed out. It records elements, forms, headings, messages and screenshots. Destructive controls (delete, log out, submit...) are never clicked. |
| 3. Connections | The studio detects whether the application needs sign-in details (UI account, API key, bearer token, basic auth, OAuth2 client credentials) and lets you save them encrypted. |
| 4. Scenarios | AI-written business scenarios by coverage level (BASIC, INTERMEDIATE, ADVANCED, or custom categories). You edit and approve them. |
| 5. Test cases | Detailed, automatable test cases with steps, test data and expected results, expanded from the approved scenarios. |
| 6. Automation | Approved test cases become a runnable project. Every element comes from the discovered locator repository, so selectors are never invented. |
| 7. GitHub | Publish the generated project to a clean branch, and optionally open pull requests for verified fixes. |
| 8. Execute | Run the tests in the background in Docker (isolated) or locally, with a live per-test table and log. |
| 9. Results and auto-fix | Every failure is classified. Automation problems (a moved locator, a missing wait) are repaired on the live application, re-run, and reported as HEALED only when the re-run passes. |
| 10. Reports | Executive summary, module breakdown, traceability (scenario to test case to script to result), defect drafts and healing history. Export as HTML, Excel, JSON or ZIP with evidence. |

## Key features

- **Autonomous discovery** that maps single-page apps (Streamlit, React, and others) which keep one URL, by recording the clicks that open each view.
- **Web, API and Mobile testing.** A project can test any combination of the three channels:
  - Web: Playwright (Python, TypeScript, JavaScript) and Selenium (Python, Java).
  - API: import OpenAPI/Swagger and similar definitions; generated pytest + httpx tests with status, header, JSON and schema checks.
  - Mobile: Appium analysis of an APK and generated Appium tests.
- **Grounded generation.** Test cases and scripts are checked against what discovery actually observed. Quoted text that was never seen is corrected or flagged, so far fewer tests fail because of wrong claims.
- **Self-healing locators and auto-fix.** Up to 3 repair rounds per run. A repaired test is HEALED, never silently PASS. Assertions are never weakened.
- **Honest statuses:** PASS, FAIL, HEALED, INCONCLUSIVE (flaky or unexplained), SKIPPED.
- **Background jobs.** Discovery, generation and test runs keep going if you close the tab or lock the laptop; progress is stored and shown on every page.
- **Accounts and private workspaces.** Email/password sign-up, optional Google and GitHub sign-in, 30-day sessions, bcrypt-hashed passwords, lockout after 5 wrong passwords, and emailed reset codes.
- **Evidence for every test:** steps, DOM at the point of failure and a screenshot.
- **Security by design:** secrets masked in logs, reports and exports; private-network targets blocked unless allowed; escaped HTML reports with a content-security policy; path-traversal protection; Excel formula-injection protection.
- **Durable storage options** for hosts that reset their disk (S3-compatible bucket or a backup folder).

## Screenshots

### Welcome and sign-up

| Welcome and log in (cover) | Create account |
| --- | --- |
| ![Welcome](../screenshots/cover.png) | ![Sign up](../screenshots/02-sign-up.png) |

### Projects and discovery

![Projects](../screenshots/03-projects.png)

![Discovery: every view the browser found, and how to reach it](../screenshots/04-discovery.png)

![Connections: sign-in details and API credentials](../screenshots/05-connections.png)

### Scenarios and test cases

![Scenarios](../screenshots/06-scenarios.png)

![Test cases](../screenshots/07-test-cases.png)

### Automation and execution

![Automation: generated, editable project files and traceability](../screenshots/08-automation.png)

![Execute](../screenshots/09-execute.png)

### Results and reports

![Results](../screenshots/10-results.png)

![Reports: summary, module breakdown and exports](../screenshots/11-reports.png)

The screenshots show a real run on a small demo application: 5 views discovered, 47 locators, 6 scenarios, 9 test cases, 28 generated files, and 9 of 9 tests passing. The AI model was not connected for this run, so the scenario and test-case wording is sample content; with a model key the studio writes them itself.

## How it works

```mermaid
flowchart LR
  A[Project] --> B[Discovery]
  B --> B2[Connections]
  B2 --> C[Scenarios]
  C --> D[Test cases]
  D --> E[Automation project]
  E --> F[GitHub branch / PR]
  E --> G[Docker or local execution]
  F --> G
  G --> H[Results + analysis]
  H --> I[Auto-fix / healing]
  H --> K[Defect drafts]
  H --> L[Report]
```

### Architecture

| Layer | Package | Responsibility |
| --- | --- | --- |
| UI | `app.py`, `ats/ui/` | Pages, sidebar tracker, live run view |
| Workflow | `ats/workflow.py` | Stage state computed from stored data |
| Model layer | `ats/ai/` | OpenAI-SDK client (default NVIDIA Nemotron), JSON repair and validation, agents |
| Discovery | `ats/discovery/` | Isolated Playwright worker, DOM extraction, screenshots |
| Locators | `ats/locators/` | Ranked, uniqueness-checked selectors with alternatives |
| Generation | `ats/generation/` | Scenarios, test cases, framework adapters, Excel export |
| Automation | `ats/automation/` | Script service, bundle store, validation, traceability |
| Execution | `ats/execution/` | Docker/local runner, JUnit and evidence parsing |
| Analysis | `ats/analysis/` | Failure classification, healing, auto-fix, defects |
| API / Mobile | `ats/api/`, `ats/mobile/` | API definition import and tests; Appium analysis and tests |
| GitHub | `ats/github/` | Branch, commit, pull request, import |
| Reporting | `ats/reporting/` | HTML, Excel, JSON, ZIP exports |
| Storage | `ats/db.py`, `ats/repository.py` | SQLite behind a repository API |

### The AI agents

WebDiscoveryAgent, LocatorIntelligenceAgent, ScenarioAgent, TestCaseAgent, ScriptGenerationAgent, FailureAnalysisAgent, SelfHealingAgent, ReportAgent and GitHubAgent. Agents never touch files, the database or the network directly; services do, and services validate every agent output.

## Technology

- Python 3.11+ and Streamlit 1.50+
- NVIDIA Nemotron `nvidia/nemotron-3.5-super-vl-120b-a12b` through the OpenAI SDK (any OpenAI-compatible endpoint can be used)
- Playwright, pytest, pytest-xdist, Appium-Python-Client, pydantic, SQLite, bcrypt, Authlib, openpyxl, httpx, boto3 (optional)
- Docker and Docker Compose (optional, recommended for isolated test runs)

## External services

| Service | Used for | Required? |
| --- | --- | --- |
| NVIDIA API (`NVIDIA_API_KEY`) or any OpenAI-compatible key (`MODEL_API_KEY`) | Scenarios, test cases, script planning, failure analysis, reports | Yes for AI features |
| GitHub token | Publishing branches and pull requests | Optional |
| Google / GitHub OAuth | "Sign in with" buttons | Optional |
| SMTP server | Emailed password-reset codes | Optional (strongly advised when hosted) |
| S3-compatible bucket | Durable backups on hosts that lose their disk | Optional |

Each operator supplies their own keys. No keys are included in this project.

## Privacy and data

- Accounts live in `users.db`; projects, runs and reports in `studio.db` and the `projects/` folder, all inside `DATA_DIR` (default `data/`). Each project belongs to the account that created it.
- Passwords are bcrypt hashes. GitHub tokens are held in memory only. Saved connection secrets are stored encrypted.
- Only timings and token counts of model calls are logged, never prompts or responses.
- Page content and screenshots from discovery are sent to the configured model provider when AI features are used. Review your provider's data terms before testing applications with confidential data.

## Project layout

```
ai_testing_studio/
  app.py                  Streamlit entry point
  ats/                    Application code (ui, ai, discovery, generation, execution, analysis, ...)
  bench/                  Benchmark that measures discovery, execution and auto-fix without an AI model
  docker/runners/         Runner images for Selenium (Python, Java)
  tests/                  Automated tests (pytest)
  .streamlit/             Theme and secrets template
  .env.example            Template for all settings
  Dockerfile, docker-compose.yml
  data/                   Local database and generated projects (created at runtime)
  docs/                   This documentation
  screenshots/            Marketing screenshots and cover image
```

## More documents

- [PRODUCT_DESCRIPTION.md](PRODUCT_DESCRIPTION.md) – sales description: features, what you get with the source code, who it is for.
- [SETUP_GUIDE.md](SETUP_GUIDE.md) – installation, configuration, Docker, deployment, usage and troubleshooting.
- [../README.md](../README.md) – full technical reference.
