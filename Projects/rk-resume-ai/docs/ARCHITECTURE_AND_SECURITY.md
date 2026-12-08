# Architecture, Security & Payments

## Architecture
Browser → Cloudflare Pages (static Next.js + the API as Pages Functions, same origin) → Supabase (login only), NVIDIA (AI), Razorpay (payments), job boards (live listings), and a private GitHub repo (the database). No other server.

### Database = several JSON files in a private GitHub repo
`data/users.json` · `billing.json` · `resumes.json` · `results.json` · `drafts.json`. Each file is written only when its own part changes and uses GitHub's file hash as an optimistic lock (a conflicting write is retried). Hot paths read only the file they need. The old single `db.json` is read once as a fallback, so existing data migrates automatically. Limits: every write is a GitHub API call (~1 s), so this suits hundreds of users; the whole layer is `api/src/store.ts` if you outgrow it. The Admin page browses and deletes records; deletes are committed immediately and audited.

### AI model routing (benchmarked on the NVIDIA account)
| Job | Model | Why |
|---|---|---|
| Reading, ATS advice, job fit, builder help, Naukri profile | `nvidia/nemotron-3.5-super-vl-120b-a12b` | ~8 s, best fact-grounded wording |
| Resume optimizer (premium rewrites) | `nvidia/nemotron-3-ultra-550b-a55b` | best quality, ~40 s — shown with a live progress bar |
| Scanned-image resumes | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | vision OCR |

"Thinking" mode is switched off: it made answers 4x slower and sometimes returned nothing. Tested and rejected: MiniMax M3.1 Flash (98 s), Nemotron 3.5 Lightning and Laguna XS (echoed instructions). muse-glimmer and DeepSeek V4.1 Flash are not offered on this key. Override with `AI_MODEL`, `AI_MODEL_FAST`, `AI_MODEL_PREMIUM`.

## ATS flow
Upload → full-text extraction (PDF, DOCX, scanned images via vision) → ATS check starts automatically with real progress events streamed to the browser. The 100-point score is rule-based; AI only writes the advice. Free users get 2 AI-reviewed checks, then an instant rule-based review (always free). If the AI step fails the user still gets the score and tips, and nothing is charged. PDFs that contain link/script actions are read normally (we only extract text, never execute anything) and a note is shown.

## Job Radar
Live listings from Remotive, Arbeitnow and RemoteOK (public APIs, cached 10 min) plus optional Adzuna (local jobs; set `ADZUNA_APP_ID/KEY`). Results are filtered by whole-word title relevance and ranked by title and skill overlap. Apply links are released only through `/api/radar/unlock`: 5 free applies, then 1 credit = 5 more. We link to employers' own pages and never apply for the user. Coverage depends on those boards; Naukri/LinkedIn/Indeed have no usable public API and scraping them would breach their terms.

## Naukri Profile Studio
Builds a full Naukri-style profile (photo, headline, skills, employment, education, IT skills, projects, summary, accomplishments, career profile, personal details, languages), editable, with "create new" or "update existing". The photo is taken from a DOCX resume when present, or uploaded. Naukri has no public API, so we do **not** create accounts or publish for the user; every section has a Copy button and the profile can be downloaded for pasting.

## Security model
- Identity comes only from Supabase validating the session token server-side; unverified emails are refused. The browser never sends a user id.
- Every record is checked against the caller; foreign and missing ids return the same 404. Admin access comes only from the `ADMIN_EMAILS` secret; admin deletes are audited.
- Uploads: extension + MIME + magic bytes must agree; 5 MB cap; DOCX macros / zip bombs are rejected.
- AI: resume and job text are wrapped as untrusted data with injection filters. The optimizer cannot invent facts: numbers not in the original are dropped, new skills are never added, missing facts become questions or [placeholders].
- Rate limits per IP, per user and tighter on AI/payment routes; security headers on every response; same-origin CORS. Secrets exist only as Cloudflare secrets.

## Payments (Razorpay Standard Checkout, multi-currency)
`POST /api/create-order` → price taken from a server price table for the chosen currency (INR, USD, EUR, GBP, AED, SGD, AUD, CAD; minimum 100 minor units) → Checkout modal (dismiss and `payment.failed` handled) → `POST /api/verify-payment` checks HMAC-SHA256(`order_id|payment_id`) in constant time, then fetches the payment from Razorpay and verifies order, amount and currency before granting credits. Webhooks are signature-verified and de-duplicated; the ledger makes grants/spends idempotent.
- **Non-INR currencies and international cards must be enabled on the Razorpay account** (Dashboard → Settings → Payment Methods → International). Until then the API replies "currency not available" and users can pay in INR.
- **The "Test Mode" ribbon** appears because the keys are `rzp_test_…`; it disappears with live keys.

## Testing
`api/tests` (30 tests): auth, IDOR, upload attacks, credits/refunds, streaming progress, rule-based fallback, payments (signature, tampering, replay, webhook, refund), currencies, job radar and unlock metering, builder AI guards, admin, and the multi-file store (partial writes, migration, conflict retry). The UI flows were also run end to end in a real browser (upload → auto ATS → radar → Naukri → builder → export → templates → currency) against mocked AI/auth.

ATS scores are rubric estimates, not official scores or hiring guarantees.
