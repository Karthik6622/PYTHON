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

**Is it a resume?** After reading, a light check (`looksLikeResume` in `parse.ts`) looks for basic resume signals: contact details, standard section headings, job date ranges and common resume words. Two signals are enough (or contact details plus a little resume vocabulary), so unusual resumes still pass. A book cover or random document is refused with `not_a_resume`, and an image with no readable text with `no_content`; the dashboard shows both as a popup, and nothing is scored or charged.

**Same score for PDF and DOCX.** The score depends only on content: PDF lines are rebuilt from glyph positions (letter-spaced headings such as "S U M M A R Y" are recognised), section headings accept the common variants ("Technical Expertise", "Work Experience", "Educational Qualifications"…), and link targets hidden behind labels are read from both PDF annotations and DOCX hyperlinks. A test renders the same resume to PDF and DOCX with several templates and requires the scores to be within 4 points.

## Job Finder
Country-aware live listings. The country comes from the top-right picker. Sources:
- **Employer career pages** through the public Greenhouse, Lever, Ashby and SmartRecruiters job-board APIs, with a list per region (`boardsFor` in `jobsearch.ts`): India (Paytm, Meesho, CRED, Zeta, Okta, Zscaler…), US/Canada, Europe (Wise, Monzo, N26, Adyen, Celonis, Wolt, Bolt…), Middle East, Africa and Asia-Pacific (Careem, Wise, Adyen, SumUp, Snowflake…) and Latin America. Each list stays under ~40 fetches so a cold search fits the Cloudflare per-request limit.
- **Remote boards:** Jobicy (country filter), Remotive and RemoteOK.
- **Arbeitnow:** EU countries.
- **Adzuna:** optional; set `ADZUNA_APP_ID/KEY`.

Each feed is cached for 15 minutes. Results show only jobs located in the chosen country, plus remote roles open to it; remote roles that name another place ("Remote - Colombia") are excluded. Changing the country (top-right picker or the picker on the page) clears the city filter and results and searches again; an older, slower search can never overwrite the newer one. City chips are built from the jobs actually found in that country. City chips (with counts) filter to one city, and aliases such as Bangalore/Bengaluru and Gurgaon/Delhi NCR are recognised. A work-type filter and a date filter are also available. Listings are ranked by title relevance and skill overlap.

**Every country shows something.** Each listing gets a `scope`: `local` (in the country), `remote` (remote and open to it), `related` (a close title that still mentions the field, e.g. "bank") or `global` (a matching role elsewhere). Local and remote roles come first. If fewer than 15 remain after filters (and no city is chosen), related roles and then the newest global matches are added up to 40; the response reports `local` and `widened`, and the page explains this with a banner and labels each added job ("Related role", "Outside <country>").

Every job card has a "View job description" arrow (and the card itself is clickable); it opens the description right under the job and closes on a second click. It loads the full description, with extracted highlights: salary, experience, employment type, education, required skills, and which of those skills the resume has. The fit check (1 credit) reads the full description and reports a score that blends the listing match with skill coverage, and shows that breakdown.

Apply links are released only through `/api/radar/unlock`: 5 free applies, then 1 credit = 5 more. We link to employers' own pages and never apply for the user. Naukri, LinkedIn and Indeed have no usable public API, and scraping them would breach their terms.

## Naukri Profile Builder
Builds a full Naukri-style profile (photo, headline, skills, employment, education, IT skills, projects, summary, accomplishments, career profile, personal details, languages), editable, with "create new" or "update existing". The photo is taken from a DOCX resume when present, or uploaded; after choosing a photo the user drags and zooms it to pick what shows inside the round frame. Generation runs as three smaller AI requests in parallel; if one fails, those sections are filled straight from the resume (rule-based reading) so a profile is always created. If the live connection drops, the browser fetches the finished result by job id instead of showing an error. Naukri has no public API for creating or updating profiles, so we do **not** create accounts or publish for the user. There is no "open Naukri" link either. Every section has a Copy button, and the complete profile can be downloaded for pasting.

## Job Match Checker
The user gives a job title, a job description, or both (1 credit, paid plans). With only a title, the AI lists the skills employers usually ask for in that role. The job match score keeps the general rubric and blends content strength 50/50 with job-keyword coverage. Everything happens on the same page: the skills found and missing, ticking missing skills the user really has (free), the job-specific suggestions and AI rewrites, undo, and PDF/DOCX download. Job sessions are stored per job check (`user:resume:job:<analysis id>`) and never mix with the general ATS score or the general Resume Improver session; earlier job checks can be reopened.

## Resume Improver scoring
Points are measured, never promised. A free fix shows the exact points it adds (it is applied to a copy and re-scored); an AI rewrite shows the most it can add ("up to +N"). After applying, the gain shown is the real change in the score. Suggestions that do not change the ATS score are labelled "Recruiter polish". The first visit reads the resume once: the AI gets 20 seconds, otherwise a rule-based reading is used immediately (and the AI is retried later), so the page never hangs or comes up empty. A load failure shows a retry card.

## Resume Builder
Besides the standard sections it supports Languages, experience location, education details, project links, recommended extra sections (Volunteering, Training & Courses, Publications, Interests) and custom sections. The live ATS score shows, for each custom section, how it changes the score right now (+N, ±0 or −N).

**Improve with AI on every text field** (`aitext.tsx`, `kind: "field"` of `/api/ai/suggest`): headline, summary, job titles, bullets, degree, education details, project descriptions, certifications, achievements and custom entries, plus the interview profile and answer boxes. It returns three rewrites with the same facts (new numbers are rejected), keeps one item per line for list fields, and the user picks one. It uses the normal AI-assist allowance.

**Templates to Builder.** "Use this template" asks what to put in it: an uploaded resume (filled automatically), the current Builder draft (kept, design switched) or a blank resume. The Builder also has "Fill from my resume".

## Customer feedback
Any signed-in user can send a suggestion, problem report, compliment or other message (with an optional page and star rating) from **Feedback & Support**, and sees only their own messages and their status. The messages are stored in their own database part (`data/feedback.json`) and only admin accounts (`ADMIN_EMAILS`) can list, update (status, private note) or delete them in **Customer Feedback**; every other account gets 403.

## Staying signed in and keeping work
The login token is kept in the browser until the user logs out or it expires (30 days). The landing page shows "Open my dashboard" when signed in, and the login and signup pages go straight to the dashboard. Inside the dashboard, work pages (ATS Resume Checker, Improver, Job Match Checker, Builder, Templates, Job Finder, Naukri, Interview Studio) stay open in the background, so switching pages or buying credits keeps their state; the last page, Builder draft and template, Improver resume and template are also remembered across visits. A page opened with new content (e.g. a template) starts fresh with it. Lists refresh quietly when related data changes (`rk:data` event).

## Admin
Admins (from `ADMIN_EMAILS`) open any user to see their profile, plan, credits, resumes (readable), ATS checks, drafts, improvement sessions, Naukri profiles, fit checks, payments and credit history. They can add or remove credits with a reason (never below zero; shown in the user's credit history), change the plan and free allowances, upload a resume for the user, and delete any of the user's records or the user. Every change is audited.

## AI Interview Studio
A new dashboard page (`frontend/src/components/interview.tsx`) backed by `api/src/interview.ts` and the `/api/interview/*` routes. It reuses the existing resume parsing, Supabase auth, credit ledger, job streaming and PDF code; nothing existing was replaced.

**Screens.** Home (12 cards) · Resume-, Job-description-, Technical-, Project-, Coding-, Scenario- and Behavioral/HR interviews (one setup flow with presets) · timed AI Mock Interview · Ask Interview AI (streamed chat) · History · Saved questions · Progress.

**Honesty rules.** The profile review step shows only what the resume says (skills grouped by software rules; experience from the dates; projects from the resume) and the user can edit it. Role-related preparation topics the resume does not mention are listed separately as "suggested" and are never presented as experience. Every generated question carries a `basis`; a basis that is not a project, title, company or skill on the (edited) profile is dropped, so the UI can label each question "From your resume", "Job description" or "General role question". With a job description, skills the job needs but the resume lacks are computed by software and asked about as preparation questions.

**Generation.** The requested count is spread over question categories (largest-remainder, interview order, juniors get no system-design or leadership questions) and written in parallel batches of 5 to 12 (4 at a time, smaller batches for longer answers). Every question is validated (length, category, difficulty, injection check, duplicates), a shortfall is topped up once, and fewer than 60% of the requested questions fails the job and returns the credit.

**Models (central: `api/src/ai.ts`; environment variables in `.env.example`).** Verified against the live NVIDIA `/models` list and benchmarked on this account: Nemotron 3.5 Super VL 120B (question generation, project analysis, answer feedback, reports; about 6 s per small batch), Nemotron 3.5 Lightning 30B (chat; first token about 2 s), Nemotron 3 Ultra 550B (only when the user ticks "Deep reasoning", about 28 s per request, +1 credit). Set `NVIDIA_INTERVIEW_MODEL`, `NVIDIA_CHAT_MODEL`, `NVIDIA_BASE_URL` to override. If the chat model fails before answering, the reply is retried once with the interview model and the user is told. A missing key returns `ai_not_configured` (503) and the page shows a configuration notice; there are no fake answers. The key stays on the server.

**Reliability.** Requests have timeouts; transient failures (429, 5xx, bad JSON) are retried with exponential backoff, honouring `Retry-After`; a wrong key or unknown model returns a clear configuration error instead of retrying. Chat streams token by token (`stream: true`, NDJSON to the browser) and is cancelled when the user clicks Stop or closes the page. Token usage and model per call are written to `ai_log` (never any resume text); the Admin overview shows `ai_tokens_recent`.

**Free plan versus credits (enforced on the server).** Without credits a user can create one basic Resume-Based Interview (mixed questions, up to 10, questions only or short answers), get feedback on answers, and use History, Saved questions and Progress. Every other interview type, mock interviews, more than 10 questions, detailed answers, explanations, code or evaluation criteria, job descriptions (paste or upload), deep reasoning, Ask Interview AI and exports need a credit balance; the API returns `upgrade_required` (402) and the page shows locked cards and an upgrade prompt.

**Cost and limits.** Every session (practice or mock) has 10 to 25 questions, chosen from a dropdown; the button reads "Generate N questions". A session costs 1 credit (2 above 20 questions), plus 1 for deep reasoning; each free account gets one free session of 10 questions. Feedback, chat and reports use the existing free AI assists (8 for free accounts, unlimited on paid plans, rate-limited). The mock interview duration only sets the timer.

**Questions fit the job.** The target is the job-description title when one is given, otherwise the chosen role. For jobs outside tech (`isTechRole`), coding, system-design and architecture questions are replaced by role knowledge and real situations, and "technical" means the field's own knowledge (e.g. KYC and branch operations for a bank manager). With a job description, at least 60% of each batch must test its responsibilities and domain (`analyzeJd` also extracts `domain` and `responsibilities`). When the resume is from another field (a career switch), at least 70% are about the target job and the rest are bridge questions on transferable experience.

**Nothing is lost when moving around.** The current Studio screen, chat conversation and answer drafts are kept in the browser tab; "Ask AI about this" returns to the same questions. Up to 40 sessions per user. Sessions are stored in their own database part (`data/interviews.json`), owned by the user (foreign ids return 404), deleted with the resume they came from, and included in account export and deletion. Exports (PDF, Markdown, text) never use a download or credit.

**Not included.** TXT resumes (the resume parser accepts PDF, DOCX and images only); job descriptions can be pasted or uploaded as PDF, Word or text.

## Credits
Every action that uses a credit shows a cost tag with the balance in its tooltip. After a charged action the user sees "1 credit used · N left". Billing lists the full credit history (what each credit was used for, plus refunds), read from the ledger.

## Templates
There are 23 templates (4 free) in `api/src/templates.ts`, with a copy in `frontend/src/lib/templates.ts`; a test fails if the two drift apart. Each template defines:
- header style (left, centre, colour band or split);
- heading style (rule, accent bar, pill, spaced caps or underline);
- skills style (inline, chips or list);
- font, accent colour and section order;
- an optional left or right sidebar for skills, education and certifications.

Premium templates are available on every paid plan; free users can pick only free templates in the builder (the rest are shown dimmed). "Signature" templates cost 2–3 credits, charged once per resume the first time it is downloaded with that template; the cost is shown next to the template in every dropdown.

The on-screen preview and the PDF renderer (`docs.ts`) both read this one definition, so downloads match the preview. DOCX export stays single-column for maximum ATS compatibility and editability, but uses the template's colour and font.

## Security model
- Identity comes only from our server-signed login token (HMAC-SHA256 with `AUTH_SECRET`); a password reset or 'sign out everywhere' revokes every older token. The browser never sends a user id.
- Every record is checked against the caller; foreign and missing ids return the same 404. Admin access comes only from the `ADMIN_EMAILS` secret; admin deletes are audited.
- Uploads: extension + MIME + magic bytes must agree; 5 MB cap; DOCX macros / zip bombs are rejected.
- AI: resume and job text are wrapped as untrusted data with injection filters. The optimizer cannot invent facts: numbers not in the original are dropped, new skills are never added, missing facts become questions or [placeholders].
- Rate limits per IP, per user and tighter on AI/payment routes; security headers on every response; same-origin CORS. Secrets exist only as Cloudflare secrets.

## Payments (Razorpay Standard Checkout, multi-currency)
`POST /api/create-order` → price taken from a server price table for the chosen currency (INR, USD, EUR, GBP, AED, SGD, AUD, CAD; minimum 100 minor units) → Checkout modal (dismiss and `payment.failed` handled) → `POST /api/verify-payment` checks HMAC-SHA256(`order_id|payment_id`) in constant time, then fetches the payment from Razorpay and verifies order, amount and currency before granting credits. Webhooks are signature-verified and de-duplicated; the ledger makes grants/spends idempotent.
- **Non-INR currencies and international cards must be enabled on the Razorpay account** (Dashboard → Settings → Payment Methods → International). Until then the API replies "currency not available" and users can pay in INR.
- **The "Test Mode" ribbon** appears because the keys are `rzp_test_…`; it disappears with live keys.

## Testing
`api/tests` (79 tests, including customer feedback visibility, non-resume upload refusal, long PDF contact lines, job-relevant interview questions and widened job search, including the AI Interview Studio flows, including all 23 templates rendered to PDF and DOCX, PDF/DOCX score parity, job match sessions, admin credit management, signature template charges and Naukri partial-failure fallback): auth, IDOR, upload attacks, credits/refunds, streaming progress, rule-based fallback, payments (signature, tampering, replay, webhook, refund), currencies, job finder and unlock metering, builder AI guards, admin, and the multi-file store (partial writes, migration, conflict retry). The UI flows were also run end to end in a real browser (upload → auto ATS → radar → Naukri → builder → export → templates → currency) against mocked AI/auth.

ATS scores are rubric estimates, not official scores or hiring guarantees.
