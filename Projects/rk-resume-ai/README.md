# RK Resume AI

ATS resume checker, truthful AI resume optimizer, job matcher, Naukri profile generator and resume builder.

**Stack:** Next.js (static export) · FastAPI · Supabase (Auth, Postgres, Storage, RLS) · Razorpay · NVIDIA Nemotron models · Cloudflare Pages (frontend) · Render (backend).

## Status — read this first
| Part | State |
|---|---|
| Backend (FastAPI, 44 endpoints, 68 passing tests) | Complete, tested **against mocks** |
| Supabase schema + RLS (`supabase/migrations`) | Complete, **not yet applied** to a live project |
| Frontend (landing, auth, dashboard, builder, billing, admin) | Complete, builds and deploys |
| Live Supabase / Razorpay / NVIDIA / Render | **Need your accounts and keys** — nothing is connected yet |

Until you set those up, the deployed site shows the landing page, but login, uploads, AI and payments are disabled with a friendly "not configured" message.

## Layout
```
backend/    FastAPI app + tests        frontend/  Next.js app
supabase/   SQL migrations + seed      docs/      guides
render.yaml Render blueprint           .env.example  all variables
```

## Run locally
```powershell
# backend
cd backend; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m pytest tests -q
.\.venv\Scripts\uvicorn main:app --reload        # uses SQLite + local storage when no env vars set
# frontend
cd frontend; npm install; npm run dev
```
Full production setup: [docs/SETUP_AND_DEPLOYMENT.md](docs/SETUP_AND_DEPLOYMENT.md). Architecture, security and payments: [docs/ARCHITECTURE_AND_SECURITY.md](docs/ARCHITECTURE_AND_SECURITY.md).
