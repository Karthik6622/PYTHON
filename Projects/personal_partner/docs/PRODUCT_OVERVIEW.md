# WithYou – Product Overview

![WithYou welcome page](../screenshots/cover.png)

**WithYou** is a private, self-hosted AI companion web app. Users create an account, chat with an AI that remembers each conversation, and switch between four chat personalities. It runs on your own computer or server, keeps all data in local files, and talks to an OpenAI-compatible model provider (NVIDIA-hosted Nemotron by default).

> WithYou is an AI assistant. It is not a human, therapist, doctor, or emergency service. This notice is shown to users on the welcome and sign-up pages.

## Who it is for

- People who want a personal AI companion for everyday questions, planning, learning and conversation.
- Buyers who want a ready-to-brand, self-hosted chat product with accounts, spoken replies, file reading, private cloud backup and an admin console already built.

## Key features

| Feature | What the user gets |
| --- | --- |
| Four chat modes | **Normal** (helpful assistant), **Romantic** (warm, affectionate, PG-13), **Friend** (caring best friend), **English Teacher** (corrects your English first, then answers). Each mode keeps its own separate chat history. |
| Private accounts | Email + password sign-up and login, plus optional Google and GitHub sign-in. Passwords are stored as bcrypt hashes. |
| Account security | Lock for 15 minutes after 5 failed logins, forgot-password flow, audit log of sign-in events. |
| Saved conversations | Many chats per user, rename, delete, and export as Markdown. |
| Live information | Date/time from the user's browser timezone, weather via the free Open-Meteo API, and web search via Tavily for questions that need current facts. |
| Smart routing | The model decides on its own whether a message needs a live web search and writes the search query itself. |
| Voice chat | Speak with the microphone (NVIDIA Nemotron speech-to-text) and turn on **Speak replies** to hear every answer in a natural NVIDIA Magpie voice, with automatic retry and a **Speak again** button if the voice service is busy. |
| File understanding | Attach up to 3 files (10 MB each): PDF, DOCX, text and images. Documents are read locally; images are read by a vision model. |
| Private GitHub backup | Every account and chat is copied to the owner's private GitHub repository about every 15 seconds and restored automatically after a restart. Nothing is lost until the user deletes it. |
| Admin console | Only the admin email(s): see every user, their chats and settings; edit details, reset passwords, deactivate accounts and delete messages, chats or users. |
| Personalisation | Reply tone, reply length, favourite topics, city, and romantic-mode partner style. |
| Responsive design | Dark, futuristic theme that works on desktop, tablet and phone. |
| Privacy controls | Users can delete their account and every saved conversation from Settings. |

## Demo video

`WithYou_Demo.mp4` (made with `tools/record_demo.py`) is a narrated walk-through of the real app: sign-up, the four chat modes, spoken replies, files, settings, the admin console and the phone layout.

## Screenshots

### Account pages

| Create account | Login |
| --- | --- |
| ![Create account](../screenshots/02-create-account.png) | ![Login](../screenshots/03-login.png) |

### Chat

![Chat](../screenshots/04-chat.png)

### Four chat modes

| Friend | Romantic | English Teacher |
| --- | --- | --- |
| ![Friend mode](../screenshots/05-friend-mode.png) | ![Romantic mode](../screenshots/06-romantic-mode.png) | ![English Teacher mode](../screenshots/07-english-teacher-mode.png) |

### Settings and mobile

| Settings | Mobile |
| --- | --- |
| ![Settings](../screenshots/08-settings.png) | ![Mobile chat](../screenshots/09-mobile-chat.png) |

The screenshots use sample demo data. The cover image is the welcome page.

## How it works

```
Browser (Streamlit UI)
   |
   v
src/ui.py  --- accounts, chat, settings, profile views
   |
   +-- src/auth.py, social_auth.py, storage.py   -> accounts and conversations (local JSON files)
   +-- src/router.py                             -> model decides: answer directly or search the web
   |       +-- src/web_search.py (Tavily)        -> current web results
   |       +-- src/live_info.py                  -> date/time and weather
   +-- src/assistant.py + model_client.py        -> builds the prompt per mode, streams the reply
   +-- src/voice.py                              -> speech-to-text and text-to-speech
   +-- src/attachments.py                        -> reads uploaded PDFs, DOCX, text, images
   +-- src/image_gen.py                          -> recognises picture requests and declines them kindly
   +-- src/cloud_store.py, src/cloud_sync.py     -> private GitHub chat backup
   +-- src/admin.py                              -> admin console
```

## Technology

- Python 3.11+ and [Streamlit](https://streamlit.io) 1.66+
- OpenAI-compatible chat API (default model `nvidia/nemotron-3.5-bolt-e4b`)
- bcrypt, Authlib, filelock, httpx, pypdf, python-docx, Pillow

## External services

| Service | Used for | Required? |
| --- | --- | --- |
| NVIDIA API (`NVIDIA_API_KEY`) | Chat replies, routing, image reading, speech-to-text | **Yes** |
| Tavily (`TAVILY_API_KEY`) | Live web search | Optional (the assistant says so if it is missing) |
| NVIDIA Magpie TTS (same `NVIDIA_API_KEY`) | Spoken replies | Included |
| Groq (`GROQ_API_KEY`) | Speech-to-text fallback | Optional (voice) |
| GitHub (`CLOUD_STORE_TOKEN`, `CLOUD_STORE_REPO`) | Private chat backup | Recommended |
| `ADMIN_EMAILS` | Who sees the admin console | Optional |
| Google / GitHub OAuth | "Sign in with" buttons | Optional |
| Open-Meteo | Weather | Free, no key |

Each buyer or operator supplies their own API keys. No keys are included in this project.

## Privacy and data

- Accounts are stored in `data/users.json`; each user's chats in `data/conversations/<user-id>.json`.
- Passwords are bcrypt hashes. API keys are never written to data files.
- Messages and chosen preferences are sent to the configured model provider. Passwords, emails and file paths are not.
- With the backup on, the same files are kept in the owner's private GitHub repository (never a public one) and deleted there when the user deletes them.
- Only the admin email(s) in `ADMIN_EMAILS` can open the admin console.
- Data files are ignored by Git. Anyone with file access to the server can read the data, so use a trusted machine or a secured private deployment.

## Project layout

```
personal_partner/
  app.py                  Streamlit entry point
  requirements.txt        Python dependencies
  .env.example            Template for API keys and model settings
  .streamlit/             Theme (config.toml) and secrets template
  src/                    Application code
  tests/                  Automated tests (pytest)
  data/                   Local accounts and conversations (created at runtime)
  docs/                   This documentation
  screenshots/            Marketing screenshots and cover image
```

## More documents

- [SETUP_GUIDE.md](SETUP_GUIDE.md) – installation, configuration, deployment and troubleshooting.
