# Setup & Deployment

Order matters: Supabase → NVIDIA → Razorpay → Render (backend) → Cloudflare Pages (frontend) → wire URLs.

## 1. Supabase
1. Create a project. Note Project URL, publishable (anon) key, secret (service) key, and the Postgres connection string.
2. SQL Editor: run `supabase/migrations/0001_schema.sql`, then `0002_rls.sql` (tables, RLS, private buckets `user-resumes`, `generated-resumes`, `analysis-reports`).
3. Auth → Providers: enable Email (confirm email ON) and optionally Google. Auth → URL config: Site URL = your Pages URL; add `/login/` and `/dashboard/` redirects.
4. Make yourself admin: edit `supabase/seed/make_admin.sql` with your user id and run it. Admin rights come only from the `admin_roles` table.

## 2. AI models (NVIDIA)
Create a key at build.nvidia.com and set `AI_API_KEY`. Model roles:
- `AI_MODEL` (default `nvidia/nemotron-3.5-super-vl-120b-a12b`): main structured JSON work; vision-capable.
- `AI_MODEL_FAST` (intended: Nemotron 3.5 Lightning 30B): cheap tasks. `AI_MODEL_PREMIUM` (intended: Nemotron 3 Ultra 550B): hardest rewrites.
- `AI_VISION_MODEL`: OCR for scanned/image resumes. Text PDFs/DOCX are parsed locally first (same approach as the personal_partner project).
- The exact ids for Lightning and Ultra are **unverified** — copy them from the NVIDIA catalog; until set they fall back to `AI_MODEL`. Optional fallback provider: `AI_FALLBACK_*` (any OpenAI-compatible API).

## 3. Razorpay
Create test keys, set `RAZORPAY_KEY_ID/SECRET`. Add webhook `https://<backend>/api/payments/webhook` with events `payment.captured`, `order.paid`, `payment.failed`; set its secret as `RAZORPAY_WEBHOOK_SECRET`. Test with test cards before going live.

## 4. Backend on Render
New → Blueprint → select this repo (uses `render.yaml`, root `backend`). Fill the secrets from `.env.example`. Set `ALLOWED_ORIGINS` and `FRONTEND_URL` to your Pages URL. Check `https://<service>.onrender.com/api/health`. (Free Render instances sleep; use a paid instance for production.)

## 5. Frontend on Cloudflare Pages
```powershell
cd frontend
$env:NEXT_PUBLIC_API_URL="https://<service>.onrender.com"
$env:NEXT_PUBLIC_SUPABASE_URL="https://<project>.supabase.co"
$env:NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="<publishable key>"
$env:NEXT_PUBLIC_RAZORPAY_KEY_ID="<key id>"
npm run build
npx wrangler pages deploy out --project-name rk-resume-ai --branch main
```
`NEXT_PUBLIC_*` values are baked in at build time, so rebuild after changing them. Never put secret keys in them.

## 6. Troubleshooting
- "Authentication is not configured": the build had no `NEXT_PUBLIC_*` variables.
- CORS errors: `ALLOWED_ORIGINS` must exactly match the site origin (no trailing slash).
- 401 on every call: JWT secret/JWKS mismatch — set `SUPABASE_JWT_SECRET` or use JWKS signing keys.
- Payment succeeded but no credits: check `/api/admin/failures`; webhooks are idempotent and will reconcile.

## 7. Production launch checklist
- [ ] Migrations applied, RLS verified with two test users
- [ ] Email confirmation on; admin user created
- [ ] Real AI key + verified model ids; test one scanned PDF
- [ ] Razorpay live keys + webhook tested; one real refund tested
- [ ] `APP_ENV=production` (API docs disabled), CORS locked to site origin
- [ ] Privacy policy / terms pages added with your business details
- [ ] `pip-audit` and `npm audit` reviewed
