# AI Video Dubbing Studio

Upload a video, transcribe it, edit the transcript, pick an AI voice and download a synchronized, dubbed MP4.

## Install and run

```powershell
cd Projects\video_dubbing_studio
python -m pip install -r requirements.txt
python -m pip install faster-whisper      # only if you have no Groq key
Copy-Item .env.example .env               # then add your keys
streamlit run app.py
```

## API dependencies

| Purpose | Service | Setting | Reused from |
|---|---|---|---|
| Video understanding, transcript review | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | `NVIDIA_API_KEY` | `personal_partner` |
| Voice generation | NVIDIA Magpie multilingual TTS | `NVIDIA_API_KEY` | `ai_book_studio` |
| Speech to text | Groq Whisper large-v3, or local faster-whisper | `GROQ_API_KEY` (optional) | `personal_partner` |

All settings are listed in [.env.example](.env.example). `.env` is git-ignored.

## Workflow

1. **Upload** MP4, MOV, MKV, AVI or WEBM.
2. **Analyze** (optional) with Nemotron: summary, scenes, speakers, on-screen terms.
3. **Transcript**: generate, edit, then press **Save Transcript**.
4. **Voice**: choose language and voices, play a sample.
5. **Generate** the voiceover. Unchanged sentences are cached.
6. **Synchronize, mix and render.**
7. **Preview** and compare.
8. **Download** MP4, WAV, TXT, SRT and JSON.

## Synchronization

Each sentence is placed at its original timestamp. A longer sentence is first sped up within `MAX_SPEEDUP`,
then allowed to use the following silence. *Natural* mode then delays later sentences; *Strict* mode keeps start
times and speeds up further. Speech is never truncated, and every compromise is reported.

## Limitations

- Removing original speech while keeping music needs `pip install demucs`.
- Speaker detection is not automatic in Whisper. Set speakers in the transcript editor (Nemotron may suggest them).
- Voice gender and accent are not published by the TTS service. Pitch control is not supported.
- Nemotron image requests can time out when the hosted service is slow. The other steps still work.

## Tests

```powershell
python -m pytest tests -q
```

The tests use real FFmpeg media but no live AI calls.
