# WithYou – Setup Guide

This guide takes you from a fresh download to a running app. Allow about 10 minutes.

## 1. Requirements

- Python **3.11 or newer** (tested on 3.14)
- An **NVIDIA API key** (required) from <https://build.nvidia.com>
- Optional keys: Tavily (web search), Groq (voice), GitHub (chat backup), Google/GitHub OAuth (social login)
- Windows, macOS or Linux, and a modern browser

## 2. Install

Windows (PowerShell):

```powershell
cd personal_partner
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

macOS / Linux:

```bash
cd personal_partner
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

## 3. Configure

Open `.env` and fill in your keys. Only `NVIDIA_API_KEY` is required.

| Variable | Purpose | Required |
| --- | --- | --- |
| `NVIDIA_API_KEY` | Chat, routing, image reading, speech-to-text | Yes |
| `TAVILY_API_KEY` | Live web search | No |
| `GROQ_API_KEY` | Speech-to-text fallback (spoken replies use `NVIDIA_API_KEY`) | No |
| `CLOUD_STORE_TOKEN`, `CLOUD_STORE_REPO` | Chat backup to a private GitHub repository | Recommended |
| `ADMIN_EMAILS` | Emails that see the Admin page | No |
| `LLM_BASE_URL` | Model endpoint (default `https://integrate.api.nvidia.com/v1`) | No |
| `LLM_MODEL` | Chat model (default `nvidia/nemotron-3.5-bolt-e4b`) | No |
| `LLM_TEMPERATURE` | 0 to 1 (default `0.6`) | No |
| `LLM_MAX_TOKENS` | 64 to 4000 (default `1200`) | No |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI` | GitHub sign-in | No |
| `VOICE_STT_MODEL`, `GROQ_STT_MODEL`, `NVIDIA_TTS_VOICE` | Voice model overrides | No |

You can use any OpenAI-compatible provider by changing `LLM_BASE_URL`, `LLM_MODEL` and the key (`LLM_API_KEY`).

Values in `.streamlit/secrets.toml` take precedence over environment variables. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` if you prefer that file. Keep plain `KEY = value` lines above the first `[table]` header.

**Never commit `.env` or `secrets.toml`.** Both are already in `.gitignore`.

## 4. Run

```powershell
python -m streamlit run app.py
```

Open <http://localhost:8501>. Click **Create account**, sign up, and start chatting.

To use another port: `python -m streamlit run app.py --server.port 8600`.

## 5. Optional: Google and GitHub sign-in

1. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`.
2. **Google:** create an OAuth client at the Google Cloud Console. Add the redirect URI `http://localhost:8501/oauth2callback`. Put the client id and secret under `[auth.google]`, and set a long random `cookie_secret` under `[auth]`.
3. **GitHub:** create an OAuth App. Set the callback URL to `http://localhost:8501`. Put the client id and secret under `[github]`.
4. When you deploy, replace the localhost addresses with your public URL in both providers and in the secrets file.

Both providers must return a verified email. A social login is linked to an existing account only when the verified email matches.

## 6. Using the app

| Area | What to do |
| --- | --- |
| Chat | Type a message, attach files with **+**, or tap the microphone. Turn on **Speak replies** to hear answers. |
| Chat mode | Choose Normal, Romantic, Friend or English Teacher above the chat. Each mode has its own history. |
| New chat / recent chats | Use the sidebar. **Manage current chat** renames or deletes a chat. |
| Pictures | Not offered: the assistant says so kindly and keeps chatting. |
| Settings | Reply tone and length, topics, default mode, romantic partner style, city (used for weather). |
| My Profile | View account details and export a conversation as Markdown. |
| Delete account | Settings > Privacy and account data. Removes the account and all chats permanently. |

Password rules: at least 10 characters with upper and lower case letters, a number and a special character.

## 7. Run the tests

```powershell
python -m pytest
```

## 8. Deploy

- **Private server / VM:** install as above, then run `python -m streamlit run app.py --server.port 8501`. Put it behind a reverse proxy (Nginx, Caddy) with HTTPS.
- **Streamlit Community Cloud:** push the project, set the same values in the app's **Secrets** settings. Note that local JSON storage is not permanent on ephemeral hosts; use a host with a persistent disk for real users.
- Back up the `data/` folder regularly. It holds all accounts and conversations.
- Use HTTPS in production, set the OAuth redirect URIs to your public address, and keep keys out of source control.

## 9. Data locations

| Path | Content |
| --- | --- |
| `data/users.json` | Accounts (bcrypt password hashes) |
| `data/conversations/<user-id>.json` | One user's chats |
| `data/**/*.corrupt-*.bak` | Automatic backup if a data file was damaged |

Writes use file locks and atomic replacement, so a crash does not corrupt data.

## 10. Troubleshooting

| Problem | Fix |
| --- | --- |
| "API key" or authentication errors | Check `NVIDIA_API_KEY` in `.env` or `secrets.toml`. Restart the app after editing. |
| No web results | Add `TAVILY_API_KEY`. Without it the assistant says it cannot search. |
| Microphone or spoken replies do not work | Check `NVIDIA_API_KEY` (spoken replies) and allow microphone access in the browser. |
| Spoken reply says the voice is busy | Wait a moment and tap **Speak again**; the reply text is always shown. |
| Google or GitHub button fails | Re-check redirect URIs and that `cookie_secret` is set. |
| Locked out after failed logins | Wait 15 minutes, or use **Forgot password**. |
| "Could not prepare its local data folder" | Make sure the `data/` folder is writable. |
| Reply is slow to start | Each message adds one routing call to the model; this is expected. |

## 11. Support checklist for buyers

Before asking for help, please have ready: your Python version (`python --version`), the exact error text, and the last lines of the terminal where Streamlit is running. Do not send your API keys.
