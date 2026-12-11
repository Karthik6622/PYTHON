# AI Book Studio

Turn an idea into a planned, written, reviewed, illustrated and exported book (PDF and DOCX) with a Streamlit app.

- Text: **NVIDIA Nemotron 3.5 Lightning 30B A3B** (`nvidia/nemotron-3.5-lightning-30b-a3b`) through the NVIDIA NIM OpenAI-compatible API, streamed.
- Images: Nemotron only writes the image prompts. Pictures come from a configurable image API, or from a built-in placeholder generator when no image key is set.
- Resumable: every step is saved to `projects/{project_id}/` immediately, so a stopped run continues where it left off.

## 1. Features

- Six tabs: **Create**, **Plan**, **Chapters**, **Images**, **Preview**, **Export**.
- Editable plan, one model request per chapter, automatic quality review with up to two revisions, continuity summaries.
- Book bible (characters, locations, glossary terms or facts and style rules) for consistency.
- Cover (artwork plus real, readable title/subtitle/author text), chapter illustrations with orientation control.
- 6x9 inch PDF with a table of contents and real page numbers; DOCX with heading styles and a TOC field.
- Retry with backoff (2s, 5s, 10s), JSON repair and validation, secret redaction in logs, content screening.
- Two formats on the Create tab: **eBook** (default, everything above) and **Coloring book** (section 12a).

## 2. Architecture

```
app.py                     page config, sidebar, tabs
components/                Streamlit-only UI (state, styles, one module per tab)
services/                  nvidia_client, planner, bible, chapter writer/reviewer,
                           image prompt service, image generator, storage, book_pipeline
generators/                cover, pdf, docx builders (no Streamlit)
prompts/                   all prompt templates, separate from logic
models/                    pydantic models (lenient inputs, strict outputs)
utils/                     retry, JSON extraction, text/Markdown, image, validation helpers
tests/                     pipeline, exporter and UI smoke tests with a fake model
projects/                  saved projects (gitignored)
```

## 3. Pipeline

1. Validate and screen the request. 2. Plan with Nemotron. 3. Validate and normalise the plan.
4. Book bible. 5. Dedication, preface, introduction. 6. Each chapter (one request each).
7. Review. 8. Up to two revisions. 9. Summary. 10. Chapter image prompt. 11. Cover prompt.
12. Chapter images. 13. Cover artwork. 14. Conclusion, glossary, author page. 15. Compose the cover.
16. Build PDF and DOCX. 17. Validate the files.

## 4. Setup

Windows (PowerShell):

```powershell
cd Projects\ai_book_studio
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux:

```bash
cd Projects/ai_book_studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 5. API keys

Create `.streamlit/secrets.toml` (see `.streamlit/secrets.toml.example`) or a `.env` file (see `.env.example`):

```toml
NVIDIA_API_KEY = "nvapi-..."
IMAGE_API_KEY = ""        # optional
```

Keys are read from `st.secrets` first, then environment variables. They are never hard-coded, shown in the UI or written to logs. Both files are gitignored.

## 6. Run

```powershell
python -m streamlit run app.py
```

## 7. Image provider

Set `IMAGE_API_KEY` to use a real provider. The default endpoint is OpenAI-compatible
(`IMAGE_API_URL`, `IMAGE_API_MODEL`, `IMAGE_API_SIZE_*`, `IMAGE_API_RESPONSE_FORMAT`, `IMAGE_API_EXTRA_JSON`).
Both `b64_json` and HTTPS `url` responses are supported. Without a key (or with `IMAGE_PROVIDER=placeholder`) abstract
placeholder art is generated locally and the app clearly flags it as a placeholder. If a real provider fails, the image is replaced by
a placeholder and a warning is shown.

Cloudflare FLUX (`@cf/black-forest-labs/flux-1-schnell`) is used first when `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` are set: it runs on dedicated GPUs and takes seconds per image.
Its free plan has a daily allowance; when it runs out (HTTP 429) the app switches to AI Horde for the following images and tries Cloudflare again later. `CLOUDFLARE_STEPS` (1-8, default 6) sets the quality.
AI Horde (`Flux.1-Schnell fp8 (Compact)` by default: 4 steps and small images, so each image is quick once a worker takes it) is used as the backup, or on its own when only `AI_HORDE_API_KEY` is set (`IMAGE_PROVIDER=cloudflare|ai_horde|api|placeholder` forces a choice).
Requests wait in AI Horde's shared queue, so each image can take from seconds to a few minutes. FLUX always uses 4 steps.
Options: `AI_HORDE_MODEL` (comma separated list), `AI_HORDE_STEPS` (default 16, used by SDXL-type models), `AI_HORDE_FAST_ONLY` (default false; true needs upfront kudos),
`AI_HORDE_TIMEOUT` (seconds to wait per image, default 600) and `AI_HORDE_CONCURRENCY` (images at once, default 3).
Every picture is checked. If it fails or comes back blurry it is generated again (`IMAGE_RETRIES`, default 2 extra tries, with a sharper prompt); a good first image is used at once and the book moves on to the next chapter.
If every try is soft, the sharpest one is kept; the placeholder art is used only when no try produced a picture. `IMAGE_MIN_SHARPNESS` (default 25, 0 turns the blur check off) sets how strict the check is.
To use FLUX on AI Horde, set `AI_HORDE_MODEL=Flux.1-Schnell fp8 (Compact)`. It has far fewer workers, so its queue is often longer than SDXL's.

**Parallel chapters.** `CHAPTER_WORKERS` (default 4, max 8) writes chapters at the same time. Each chapter sees the book bible and the
full outline, plus the summaries of earlier chapters that have already finished. Use `1` for strictly sequential writing; lower it if you hit rate limits.

**Audiobook.** The Audio tab narrates with the NVIDIA Magpie text-to-speech model (English, Spanish, French, German, Hindi, Japanese) using your `NVIDIA_API_KEY`; OpenAI `tts-1` on Pollinations and Kokoro on fal.ai remain as fallbacks (`TTS_PROVIDER=auto|nvidia|pollinations|fal`).

**Audiobook from an uploaded ebook.** In the Audio tab choose "An ebook I upload" and add a PDF, Word or text file (up to 50 MB), so you do not have to write the book here. The file is read with the Nemotron document reader: text is read locally and scanned pages are read with Nemotron Nano Omni vision (`NVIDIA_VISION_MODEL`). Running headers, page numbers, the copyright page, the printed contents list and "About the author" are left out; the chapters are found and announced ("Chapter 3. The Storm."), and opening and closing credits (title and author) are added like a published audiobook. Nemotron detects the title, author, language and genre, and a narrator voice is chosen to match (for example Romance → Aria Calm, Horror → Ray Fearful, Comedy → Jason Happy, Business → Leo Neutral). You can change any of it, hear the voice on your own first paragraph, choose which sections to narrate, and download each chapter, the full audiobook (WAV) and a chapter list with start times. Files are kept under `data/audiobooks/` (not in git).

**Speed.** One worker pool narrates the pieces of all chapters in reading order, so it never idles between chapters, and the number of parallel requests lowers itself when the service answers 429/busy and rises again afterwards (`NVIDIA_TTS_WORKERS`, default 8, 1-12). The NVIDIA service tops out at roughly 20 times real time (about 3 minutes of work per hour of audio at best); finished pieces are saved so a stopped run continues mid-chapter. When the service stays busy (HTTP 429/5xx) the run waits and carries on by itself, so you no longer have to press Continue.

**One audiobook at a time.** While a book is saved, the upload box is replaced by the book and a "Delete this book" button. After you confirm, the book, its narrated chapters, sample and cloud copy are deleted permanently, and you can upload the next book.

**Downloads.** Each chapter and the full audiobook can be downloaded as MP3 (small, the format audiobook stores expect; made with `lameenc`) or WAV. Files are prepared only when you click, so the page stays fast and the download link cannot expire. MP3 files are 44.1 kHz / 128 kbps, the minimum Spotify and other stores accept; older files can be converted with `python tools/fix_mp3_for_spotify.py <folder>` (needs `miniaudio`).

**Listening sample (under 6 minutes).** The Audio tab makes a sample for the store page: title and author, a short spoken hook written by Nemotron from the book's own text (editable), the real opening of the first chapter ending with a fade-out, and a closing line. It is planned at about 4 minutes 40 seconds and checked on the real audio, which is trimmed if it would pass 5:30.

**Audiobook settings.** Optional: `NVIDIA_TTS_SAMPLE_RATE` (`22050` or `44100`) and `TTS_WORKERS` (parallel requests for the other engines, 1-6). Pollinations needs `POLLINATIONS_API_KEY`; fal needs `FAL_KEY`. Each section is saved as a WAV file under the audio folder and finished sections are reused.

## Cloud backup (accounts, books and audio survive restarts)

On hosts with a temporary disk (or a laptop that sleeps) everything saved locally can disappear. Set these in `.streamlit/secrets.toml` (git-ignored) and the app keeps a private copy in a GitHub repository:

```toml
CLOUD_STORE_TOKEN = "github_pat_..."        # fine-grained token for ONE private repository, "Contents: Read and write"
CLOUD_STORE_REPO  = "your-user/your-private-repo"
# CLOUD_STORE_DIR = "ai_book_studio"         # folder inside the repository (default)
```

- **What is saved, per user** (`users/<user id>/...`): written books (plan, chapters, images, front matter, audio), uploaded-ebook reading plans, chapter MP3s, manifests and samples. Accounts and login sessions are saved in `system/users.db`.
- **How:** local disk stays the working copy (nothing gets slower). A background thread uploads new or changed files every ~30 seconds, only what changed. WAV files, scratch pieces and exports are not uploaded (MP3 is the durable audio, about 5x smaller; exports can be made again).
- **Restore:** a fresh server brings the accounts back before sign-in, and each user's files when they sign in (the sidebar shows progress). Files already on the disk are never overwritten. "Continue" then skips every chapter that is already narrated, even if only its MP3 came back.
- **Safe by design:** an empty server can never wipe the cloud copy (the app only deletes cloud files when a user deletes a project), cloud paths are validated, and the token is never logged or committed.
- **Limits:** files over 40 MB stay local only; GitHub is not built for very large media, so for many users or very long books use a storage bucket instead.
- **Staying awake:** while an audiobook is being narrated on Windows the app asks the computer not to sleep (the screen may still turn off).
## 8. Nemotron settings

Streaming is always on. Only the answer text is kept; reasoning text is discarded. Thinking is off by default for speed and cost:
set `NVIDIA_ENABLE_THINKING=true` and `NVIDIA_REASONING_BUDGET=4096` to enable it. If the endpoint rejects the extra request fields, they are dropped automatically.

## 9. Page counts

The page count is a target. The app reserves pages for the cover and selected front/back matter, converts the rest to a word budget
(about 100 words per page for children's books, 150 for image-heavy books, 300 for fiction, 350 for non-fiction, 400 for technical books),
and reports the real PDF page count after export. Fonts, images and spacing mean the result is approximate.

## 10. Languages and fonts

English, Spanish, French, German, Tamil, Hindi and Japanese are supported. The PDF engine (ReportLab) embeds Unicode fonts but does not shape
complex scripts, so Tamil and Hindi PDFs can look imperfect; the DOCX renders correctly in Word. For Japanese, Tamil and Hindi PDFs
install or drop Noto fonts into `assets/fonts/` (see the README there). Windows fonts (Nirmala UI, Mangal, MS Gothic, Meiryo) are detected automatically.

## 11. Saved projects

```
projects/{project_id}/
  project.json  book_plan.json  book_bible.json  front_matter.json  images.json  generation_status.json
  chapters/chapter_01.md  chapter_01_summary.json  chapter_01_review.json ...
  images/cover_art.png  cover_final.png  chapter_01.png ...
  exports/completed_book.pdf  completed_book.docx
```

All writes are atomic. Use the sidebar to reopen, start a new book, or delete a saved project.

## 11a. Accounts and sign-in

The app opens on a Log in / Create account page. Each book belongs to an account, so projects are still there after a refresh, on another browser or after a restart.

- **Email and password** needs no setup. Passwords are hashed with bcrypt, repeated wrong attempts lock the account for 10 minutes, and the same message is shown for an unknown email and a wrong password.
- **Stay signed in.** A random session token is stored in the `ab_session` cookie (30 days); only its SHA-256 digest is stored on the server. "Log out" ends it.
- **Google and GitHub** buttons are enabled once the matching tables are in `.streamlit/secrets.toml` (see the example file for the exact keys, and keep them at the end of the file). Without them the buttons are shown disabled. Accounts with the same verified email are merged.
- **Forgot password?** (under the log-in form) asks for the email, then lets the person choose a new password; the change also signs the account out of every other device. When `[smtp]` is set in `.streamlit/secrets.toml`, a 6-digit code (15 minutes, 5 tries) is emailed first and must be entered. Without `[smtp]` there is no way to prove who owns the email, so set it before a public launch.
- Accounts live in `data/users.db` (gitignored). Books made before accounts existed in the same browser are moved to the account the first time that browser signs in.
- Storage is local disk, so on hosts with an ephemeral file system (some free tiers) accounts and books are lost on redeploy; mount a persistent volume for `data/` and `projects/`.

## 12. Quality review

Each chapter is reviewed by Nemotron acting as an editor. It passes with a score of 80 or more and no critical problems. Failing chapters are revised up to two times;
if they still fail, the best version is accepted automatically (the score and notes stay visible on the Chapters tab) so the book never waits for the user.
If the editor's or the summary's JSON reply cannot be read (even after repair and retries with a larger token limit), the review is skipped and the summary is
taken from the chapter text instead of stopping the run. Temporary API errors are retried automatically. You can still edit, regenerate or review a chapter manually.

For Tamil, Hindi and Japanese, generated text is cleaned of junk symbols and foreign scripts, and paragraphs that still contain English words are rewritten by the model.

Every English chapter also gets a spelling and sentence check without the model (`utils/proofread.py`): obvious typos and spacing are corrected automatically, and garbled or repeated words,
broken characters or a chapter that stops mid-sentence fail the review, so the normal revision loop rewrites the chapter. The eBook cover has a gold double frame.

## 12a. Coloring books

Choose **Coloring book** at the top of the Create tab. The form only asks for the theme, an optional title and author, the audience, the number of pages (4 to 100), the complexity and the page style.
There is no text, chapters, writing style or other eBook option.

- **Complexity:** **Easy** (one big subject, few large shapes, thick lines, lots of white space), **Medium** (moderate detail, simple background) or **Hard** (very intricate pages with many small areas). It changes the scene plan, the image prompt and the checks below.
- **Page style, "Page only":** a full black-and-white line-art page.
- **Page style, "Page + color preview":** the same black-and-white page plus a small colored picture of the same drawing in the top-left corner. The preview is made by coloring the line art itself, so it is always the same picture.
- **Every page can be colored:** solid black areas are turned into outlines, then each page is measured (share of dark lines, number and size of white areas, room to color) against the chosen complexity. A page that fails is redrawn up to three times; after that a drawn mandala of the same complexity is used and the page is flagged so it can be redrawn.
- **Which model draws what:** Nemotron is a text model, so it plans the title, the cover scene and one unique scene per page. The configured image model (section 7) draws the pictures, then Pillow turns each into clean black-and-white line art (no grey, closed outlines).
- **Cover:** a colored illustration with the title, subtitle and author as real text, a frame and a page-count badge.
- **Tabs:** Create, Plan (edit the title, cover scene, page scenes and page style), Pages (live progress, gallery, redraw a page or the cover) and Export.
- **Export:** the same files as an eBook: PDF, DOCX, DOCX without the cover, cover JPG, cover PDF and project JSON, plus a ZIP of the page images.
- Pages are drawn a few at a time and every page is saved immediately, so a stopped run continues where it left off.

## 13. Safety and content policy

Requests for sexual content, hate material, instructions that enable serious harm, reproduction or continuation of existing copyrighted books, imitation of a named
author's style, or damaging claims about real people are declined with an explanation. The model prompts repeat these rules. Generated books should be reviewed by a human before publishing.

## 14. Tests

```powershell
python -m pytest tests -q
```

The tests use a fake model and the placeholder image provider, so no network access or keys are needed.

## 15. Troubleshooting

| Symptom | Fix |
| --- | --- |
| "NVIDIA API key is missing" | Add `NVIDIA_API_KEY` to `.streamlit/secrets.toml` or `.env`, then restart. |
| "Authentication failed" | The key is wrong or lacks access to the model. |
| Run stopped midway | Progress is saved. Open the Plan tab and press **Resume Generation**. |
| Placeholder images | No `IMAGE_API_KEY`, or the provider failed (see the warning on the image). |
| Missing characters in the PDF | Install a Noto font for the language into `assets/fonts/`. |
| PDF page count differs | Expected; see "Page counts". |

## 16. Limitations

- Model output varies; always proofread. Page counts are approximate.
- ReportLab does not shape Tamil/Hindi ligatures perfectly.
- The DOCX table of contents lists chapter names; in Word, right-click it and choose **Update Field** to add page numbers.
- A single Streamlit session runs one generation at a time.
