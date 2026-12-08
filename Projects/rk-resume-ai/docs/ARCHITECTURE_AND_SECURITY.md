# Architecture, Security & Payments

## Architecture
Browser → Cloudflare Pages (static Next.js + API as Pages Functions, same origin) → Supabase (login only), NVIDIA (AI), Razorpay (payments), private GitHub repo (`db.json` database). No other server.

AI operations run inside the request (they finish well inside the limit), are charged first and refunded automatically if they fail.

## Security model
- Identity comes only from Supabase validating the session token server-side; unverified emails are refused. The browser never sends a user id.
- Every record is checked against the caller; foreign and missing ids return the same 404 (no IDOR hints).
- Admin access comes only from the `ADMIN_EMAILS` secret. Admin deletes are audited.
- Uploads: extension + MIME + magic bytes must agree; 5 MB cap; PDFs with JavaScript/launch actions and DOCX with macros or zip bombs are rejected.
- AI: resume and job text are wrapped as untrusted data with injection filters. **The optimizer cannot invent facts:** any number not in the original is dropped, new skills are never added, and missing facts become questions for the user. Naukri character limits are enforced in code.
- Rate limits per IP, per user, and tighter on AI/payment routes; security headers on every response; same-origin CORS.
- Secrets (NVIDIA, Razorpay secret, GitHub token) exist only as Cloudflare secrets; the browser gets only public values.
- Users can export their data and delete resumes or their account.

## Payments (Razorpay Standard Checkout)
`POST /api/create-order` (alias `/api/payments/order`): price comes from the server plan table (minimum 100 paise), order created at Razorpay. Browser opens the Checkout modal, handles dismiss and `payment.failed`. `POST /api/verify-payment` (alias `/api/payments/confirm`): HMAC-SHA256(`order_id|payment_id`, key secret) compared in constant time; mismatch → 400 and nothing is granted. It then fetches the payment from Razorpay and checks order, amount and currency before granting credits. Webhooks are signature-verified and de-duplicated. A ledger keyed by (user, type, reference) makes grants and spends idempotent.

## Plans
Free ₹0 (2 basic ATS) · Starter ₹49/5 credits · Professional ₹149/20 · Premium ₹299/50. 1 credit = 1 premium operation, valid 365 days from the latest purchase.

## Testing
`api/tests` (22 tests) run the real router with mocked Supabase, NVIDIA and Razorpay: auth, IDOR, upload attacks, credits and refunds on AI failure, payment signature/tampering/replay/webhook/refund, admin, optimizer guards, document generation, and write-conflict retries. PDF upload and ATS were also exercised in the real Cloudflare Workers runtime.

ATS scores are rubric estimates, not official scores or hiring guarantees.
