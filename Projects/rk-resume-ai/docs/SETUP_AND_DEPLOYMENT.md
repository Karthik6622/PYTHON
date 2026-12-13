# Setup & Deployment

There is no separate server. The website and the API are deployed together to Cloudflare Pages.

## 1. One-time accounts
1. **Sign-in secrets:** `AUTH_SECRET` (a long random string) and `ADMIN_PASSWORD` (first login of the admin email). No outside login service or email set-up is needed.
2. **NVIDIA**: API key from build.nvidia.com.
3. **Razorpay**: Test-mode key id + secret (Dashboard → Settings → API Keys).
4. **Database repo**: create a **PRIVATE** GitHub repo (e.g. `rk-resume-ai-data`). Create a fine-grained token limited to that one repo with **Contents: Read and write**.

## 2. Configure
Copy `.env.example` to `.env` and fill every value (`ADMIN_EMAILS` = the email you sign up with). `.env` is git-ignored.

## 3. Deploy
```powershell
.\scripts\deploy.ps1
```
It builds the site (public values only), uploads server secrets to Cloudflare (`wrangler pages secret bulk`) and deploys. Re-run it after any change.

For Google sign-in, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` must come from the same Google OAuth web client. The deploy script accepts quoted or unquoted values. If you enter these directly in Cloudflare Pages instead, enter the values without surrounding quotes and redeploy.

## 4. Test payments (Razorpay test mode)
Log in → Credits & Billing → Buy. Use test card `4100 2800 0000 1007`, CVV `123`, expiry `12/26`, or UPI `test@razorpay`. Credits appear after the server verifies the signature and re-checks the payment with Razorpay. No real money moves with test keys.

## 5. The database file
All data is one `db.json` in the private repo; each change is a commit. The **Admin** page (visible only to `ADMIN_EMAILS`) lists users; open one to see all their data, add or remove credits, change their plan and free allowances, upload or delete their resumes and records, or delete the user. Every change is written immediately and recorded in the audit log.

**Know the limits of this choice:** every write is a GitHub API call (about 1 s), concurrent writes are retried, and a single JSON file suits hundreds of users, not thousands. Resume text and emails live in that repo: keep it private, keep the token scoped, and don't add collaborators you don't trust. When you outgrow it, the storage layer (`api/src/store.ts`) is the only file to replace.

## 6. Troubleshooting
- `db_unavailable`: wrong `GITHUB_DB_REPO`/token, or token lacks Contents write.
- `ai_unavailable`/`ai_failed`: check `NVIDIA_API_KEY` and model ids (Admin → Recent failures).
- "The database login was refused": the GitHub token in `GITHUB_DB_TOKEN` expired or lost access. Create a new fine-grained token (Contents: read and write on the data repo), put it in `.env` and run `deploy.ps1`.

## 7. Production checklist
- [ ] Rotate any key that was ever pasted in chat/email
- [ ] Switch Razorpay to live keys; add webhook `https://<site>/api/payments/webhook` (events `payment.captured`, `order.paid`, `payment.failed`, `refund.processed`) and set `RAZORPAY_WEBHOOK_SECRET`
- [ ] Add privacy policy and terms with your business details
- [ ] Confirm the data repo is private
