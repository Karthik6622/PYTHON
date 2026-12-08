# Architecture, Security & Payments

## Architecture
Browser (Cloudflare Pages, static Next.js) → FastAPI on Render → Supabase Postgres/Storage; AI via NVIDIA OpenAI-compatible API; payments via Razorpay. The browser holds only public keys; every secret lives in the backend.

AI work (ATS, match, optimize, Naukri) runs as durable DB-backed jobs polled at `GET /api/jobs/{id}`. Failed jobs restore credits automatically; stale jobs are recovered on restart.

## Security model
- Identity comes only from the verified Supabase JWT; user ids are never accepted from the client.
- Ownership checks return the same 404 for missing and foreign ids (no IDOR hints). RLS enforces the same in the database.
- Admin rights come only from the `admin_roles` table.
- Uploads: extension + MIME + magic-byte checks, size limit, PDF active-content scan, DOCX macro / zip-bomb checks. Files sit in private buckets behind short-lived signed URLs.
- AI: resume and job text are wrapped as untrusted data with injection defenses; outputs are schema-validated. The optimizer is **truthful by construction**: numbers and skills not in the original are dropped and turned into questions for the user.
- Secure headers, CORS allow-list, rate limiting (stricter on AI routes), error responses without stack traces, API docs off in production.
- Users can export all data and delete resumes or their account.

## Payments
Prices come only from the `pricing_plans` table (server-side). Flow: `POST /payments/order` → Razorpay Checkout → `POST /payments/confirm` verifies the HMAC signature **and** reconciles with Razorpay's payments API (order id, amount, currency) before granting credits. Webhooks are signature-verified and deduplicated by event id. A unique ledger on (user, operation, reference) makes grants and spends idempotent, so retries never double-charge or double-grant. Credits: 1 = one premium operation, valid 365 days from latest purchase.

## Plans
Free ₹0 (2 basic ATS checks) · Starter ₹49 / 5 credits · Professional ₹149 / 20 · Premium ₹299 / 50. Higher tiers unlock optimizer, Naukri, DOCX, premium templates, advanced matching and version history.

## Testing
`backend/tests` (68 tests) cover auth, IDOR, upload attacks, credits, payments (signature, tampering, replay), jobs and every feature route against mock AI/Razorpay transports. `frontend/tests` has Vitest unit tests. Live Supabase, Razorpay and NVIDIA calls have **not** been exercised yet.

## Disclaimers
ATS scores are transparent rubric estimates, not official scores or hiring guarantees.
