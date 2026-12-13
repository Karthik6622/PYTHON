# ResumeNova AI

ATS resume checker, truthful AI resume improver, job matcher, Naukri profile builder, resume builder and AI interview preparation studio.

**Stack:** Next.js static site + TypeScript API, both on **Cloudflare Pages** (the API runs as Pages Functions — no Render or other server) · Supabase for login only · NVIDIA Nemotron models · Razorpay · database = one JSON file in a **private** GitHub repo.

Live: https://resumenovaai.pages.dev (the old rk-resume-ai.pages.dev address redirects here)

## Layout
```
frontend/   Next.js app  (+ functions/api/[[path]].ts, the Cloudflare entry for the API)
api/        TypeScript backend: routes, credits, ATS scoring, AI guards, Razorpay, GitHub JSON store, tests
scripts/    deploy.ps1  (build + upload secrets + deploy)
docs/       setup and architecture
```

## Run the tests
```powershell
cd api; npm install; npm test          # 79 tests: auth, IDOR, uploads, ATS parity, credits, payments, admin, feedback, improver, templates, interviews
cd ..\frontend; npm install; npm test
```

## Deploy
Fill `.env` (copy `.env.example`), then `.\scripts\deploy.ps1`. Details: [docs/SETUP_AND_DEPLOYMENT.md](docs/SETUP_AND_DEPLOYMENT.md). Security and design: [docs/ARCHITECTURE_AND_SECURITY.md](docs/ARCHITECTURE_AND_SECURITY.md).


## Accounts and data (no outside login service)

- **Sign-in** is built in: email + password (PBKDF2-hashed) and a signed 30-day login token (`AUTH_SECRET`). There is no email step.
- **Forgot password:** every user gets a one-time **recovery code** at sign-up (shown once, with copy and download). Forgot password = email + recovery code + new password. If the code is lost, the admin sets a new password on the Admin page and passes on the new recovery code.
- **Admin and QA accounts** (`ADMIN_EMAILS`, `TEST_ACCOUNT_EMAIL`) cannot be registered from the sign-up page; their first login uses `ADMIN_PASSWORD` / `TEST_ACCOUNT_PASSWORD`. Change the admin password in Settings afterwards.
- **Storage:** the private GitHub repository (`GITHUB_DB_REPO`, token `GITHUB_DB_TOKEN` with Contents read and write). Each user has their own folder `data/u/<user id>/`; shared files (account directory, feedback, sales totals, audit log) are in `data/g/`. Writes for one user never block another, which keeps the app responsive with 1000+ users.
- **Payments:** Razorpay only. **Hosting:** Cloudflare Pages project `resumenovaai` (`scripts/deploy.ps1`).
- **Voice mock interview:** the interviewer reads questions aloud (NVIDIA Magpie TTS) and the candidate answers by voice (NVIDIA Nemotron Omni speech-to-text), the same models as the Personal Partner app. Uses credits.
