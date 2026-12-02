# RK Testing Studio – Setup Guide

This guide takes you from a fresh download to a running studio. Allow about 15 minutes (longer if you use Docker for the first time).

## 1. Requirements

| Item | Needed for |
| --- | --- |
| Python **3.11 or newer** | Running the studio (tested on 3.14) |
| A modern browser | Using the interface |
| An **NVIDIA API key** (<https://build.nvidia.com>) or any OpenAI-compatible key | All AI features: scenarios, test cases, script planning, analysis, reports |
| Chromium installed through Playwright | Discovery and local test execution |
| Docker Desktop / Docker Engine | Optional: isolated test execution (recommended for teams) |
| A GitHub token | Optional: publishing the generated project |
| Java and Maven | Only to run generated Selenium-Java projects locally (Docker runner images include what is needed) |
| Android SDK, Appium server, device or emulator | Only for Mobile testing |

Without an AI key the studio still opens, discovers, executes and reports, but it cannot write scenarios or test cases.

## 2. Install

Windows (PowerShell):

```powershell
cd ai_testing_studio
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env
```

macOS / Linux:

```bash
cd ai_testing_studio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env
```

On a Linux server, the Chromium system libraries listed in `packages.txt` must be installed (Streamlit Community Cloud installs them automatically from that file).

## 3. Configure

Open `.env` and set at least the key:

```
NVIDIA_API_KEY=your-key        # or MODEL_API_KEY
```

You can instead put keys in `.streamlit/secrets.toml` (copy `.streamlit/secrets.toml.example`). Secrets take precedence over environment variables. **Never commit `.env` or `secrets.toml`**; both are in `.gitignore`.

### Most useful settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `NVIDIA_API_KEY` / `MODEL_API_KEY` | empty | Model key (required for AI features) |
| `MODEL_NAME` | `nvidia/nemotron-3.5-super-vl-120b-a12b` | Model name |
| `MODEL_BASE_URL` | `https://integrate.api.nvidia.com/v1` | Any OpenAI-compatible endpoint |
| `MODEL_ENABLE_THINKING` | `true` | Let the model reason before answering |
| `MODEL_USE_VISION` | `true` | Send page screenshots to the vision model |
| `ALLOW_PRIVATE_NETWORK` | `false` | Set `true` to test `localhost` or intranet applications |
| `EXECUTION_MODE` | `docker` | `docker` (isolated) or `local` (separate OS process) |
| `EXECUTION_TIMEOUT_SECONDS` | `1800` | Maximum length of one run |
| `DISCOVERY_TIMEOUT_SECONDS` | `600` | Maximum length of discovery |
| `DISCOVERY_DEFAULT_MAX_PAGES` / `_DEPTH` | `20` / `3` | Default exploration limits |
| `HEALING_ENABLED` | `true` | Self-healing proposals |
| `AUTOFIX_MAX_ROUNDS` | `3` | Auto-fix attempts per run (0 turns it off) |
| `RECHECK_FLAKY` | `true` | Re-run unexplained failures once; a pass on retry is INCONCLUSIVE |
| `DATA_DIR` | `data` | Where accounts, projects and generated files live |
| `DATABASE_URL` | `sqlite:///data/studio.db` | Studio database |
| `ATS_SECRET_KEY` | empty | Long random text that keeps saved connection secrets readable after a restore |
| `GITHUB_TOKEN` | empty | Optional default token (a token can also be typed on the GitHub page) |

`.env.example` documents every setting, including Docker limits (`DOCKER_CPUS`, `DOCKER_MEMORY`), runner images and backup options.

No Docker on the machine? Set `EXECUTION_MODE=local`.

## 4. Run

```powershell
streamlit run app.py
```

Open <http://localhost:8501>, choose **Create account**, and sign up. Your account and projects stay in your own `data/` folder.

Another port: `streamlit run app.py --server.port 8600`.

## 5. Optional: Google and GitHub sign-in, password-reset email

All of this lives in `.streamlit/secrets.toml` (copy the commented tables from `secrets.toml.example`; keep tables at the end of the file).

- **Google:** create an OAuth client (Web application) in Google Cloud Console. Authorised redirect URI: `http://localhost:8501/oauth2callback`. Fill `[auth]` (with a long random `cookie_secret`) and `[auth.google]`.
- **GitHub:** create an OAuth App. Callback URL: `http://localhost:8501`. Fill `[github]`.
- **Password-reset email:** fill `[smtp]` (for Gmail, use an App password). **Without `[smtp]`, anyone who knows an account's email can set a new password for it, so configure it before exposing the studio publicly.**

When you deploy, replace the localhost addresses with your public HTTPS address in both providers and in the file.

## 6. Run with Docker

```powershell
Copy-Item .env.example .env       # add NVIDIA_API_KEY
docker compose up --build
```

The studio opens on <http://localhost:8501>. It starts test runs in sibling containers through the Docker socket. The data folder (`ATS_DATA_DIR`, default `/opt/ats-data`) must exist at the same path inside and outside the container. Mounting the Docker socket gives the studio control over the host's Docker daemon; run it only on trusted hosts.

## 7. Using the studio: your first project

1. **Projects > New project.** Enter a name, the application URL, environment, coverage level (BASIC, INTERMEDIATE, ADVANCED or custom), the testing type (Web, API, Mobile or a combination), framework and browser.
2. **Test account (if the app needs sign-in).** Save the username and password on the **Connections** page; they are stored encrypted and tests read them as environment variables.
3. **Discovery.** Click *Run discovery*. Watch progress live; check the Pages and Locators tabs.
4. **Connections.** Confirm the detected sign-in requirements, then *Continue to scenarios*.
5. **Scenarios.** Generate, edit and approve. Use *Tell the AI what to change* for quick edits.
6. **Test cases.** Generate from the approved scenarios, review, approve.
7. **Automation.** Pick a framework and browser, generate, review or edit files, approve, and download the ZIP if you want.
8. **GitHub (optional).** Enter the repository and a token, then publish to a clean branch.
9. **Execute.** Choose which tests to run (empty = all), add run-time values if needed, keep *Auto-fix* on, and start. You can close the browser; the run continues.
10. **Results.** Review statuses, evidence, healing proposals and defect drafts.
11. **Reports.** Build the report and download HTML, Excel, JSON or a ZIP with evidence.

The sidebar always shows the progress percentage and the **Go to next step** button.

### API and Mobile projects

- **API:** on the API page, import an OpenAPI/Swagger (or similar) definition; generate scenarios and test cases for the endpoints; save keys or tokens on Connections.
- **Mobile:** on the Mobile page, upload an APK, point to an Appium server and a device or emulator, and analyse the app before generating tests.

## 8. Run the automated tests and the benchmark

```powershell
python -m pytest -q -p no:cacheprovider
```

Tests use a local fixture website, a fake model client and a fake GitHub API. Tests that need a browser are skipped when Chromium is not installed.

`python bench/run_bench.py` discovers a small local Streamlit app, builds a project without any AI, runs it and writes a JSON report (add `--hard` and `--autofix` to simulate an application change and let the studio repair it). It needs port 8611 and no model key.

## 9. Deploy

- **Private server / VM:** install as above (or use Docker), run behind a reverse proxy such as Nginx or Caddy with HTTPS, and set up `[smtp]`.
- **Streamlit Community Cloud:** push the project, put keys in the app's Secrets settings, and use `EXECUTION_MODE=local`. These hosts erase the disk on every restart or redeploy, so turn on durable storage (below).

### Durable storage

Set `BACKUP_S3_BUCKET` (plus its keys; works with AWS S3, Cloudflare R2, Backblaze B2, Supabase Storage and MinIO) or `BACKUP_DIR` (a folder that survives restarts). A snapshot of both databases, `projects/` and `secure/` is written about a minute after something changes (the newest 10 are kept) and restored when the app starts with an empty disk. Set `ATS_SECRET_KEY` as well. The Status page shows the backup state.

On any host, back up the `data/` folder regularly.

## 10. Data locations

| Path | Content |
| --- | --- |
| `data/users.db` | Accounts (bcrypt password hashes) and sessions |
| `data/studio.db` | Projects, discoveries, scenarios, test cases, runs, results, healings, defects, jobs, audit log |
| `data/projects/` | Generated automation projects, run evidence, screenshots |
| `data/secure/` | Encrypted connection secrets |

## 11. Troubleshooting

| Problem | Fix |
| --- | --- |
| "AI model is not configured" or authentication errors | Set `NVIDIA_API_KEY` (or `MODEL_API_KEY`) and restart. |
| Discovery says the URL is not allowed | Private addresses are blocked by default. Set `ALLOW_PRIVATE_NETWORK=true` to test `localhost` or an intranet app. |
| Browser launch fails | Run `python -m playwright install chromium`. On Linux, install the libraries from `packages.txt`. |
| Docker run does not start | Check that Docker is running, or set `EXECUTION_MODE=local`. |
| The first page takes a long time to load | The first load starts the studio; wait a few seconds. |
| Tests cannot sign in | Save the test account on Connections, or enter the values under *Run-time values* on Execute. |
| Accounts and projects vanish after a restart (cloud host) | Turn on durable storage (section 9). |
| Saved connection secrets unreadable after a restore | Set the same `ATS_SECRET_KEY` as before. |
| Locked out after wrong passwords | Wait 10 minutes, or use *Forgot password?*. |
| A test is INCONCLUSIVE | It passed only on retry (flaky) or failed without a clear cause; review the evidence. |

## 12. Support checklist

Before asking for help, have ready: your Python version (`python --version`), the exact error text, and the last lines of the terminal running Streamlit. Do not send API keys.

## 13. Known limitations

- The PostgreSQL backend is not implemented; SQLite is used (all SQL lives in the repository layer).
- Edge and WebKit availability depends on the runner image; Selenium images ship Chromium and Firefox only.
- Live NVIDIA calls, real GitHub, Docker execution and the TypeScript/JavaScript and Java projects were covered in this project by unit tests with fakes and rendered-code checks, not by end-to-end runs.
