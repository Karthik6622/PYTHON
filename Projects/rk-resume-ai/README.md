# ResumeNova AI

ATS resume checker, truthful AI resume improver, job matcher, Naukri profile builder, resume builder and AI interview preparation studio.

**Stack:** Next.js static site + TypeScript API, both on **Cloudflare Pages** (the API runs as Pages Functions — no Render or other server) · Supabase for login only · NVIDIA Nemotron models · Razorpay · database = one JSON file in a **private** GitHub repo.

Live: https://rk-resume-ai.pages.dev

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
