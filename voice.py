"""Conversational narration: one sentence at a time, with small changes of pace and natural pauses."""

import asyncio
import hashlib
import json
import pathlib
import re
import subprocess

import edge_tts
import imageio_ffmpeg
import numpy as np
import truststore

truststore.inject_into_ssl()
FF = imageio_ffmpeg.get_ffmpeg_exe()
VOICE, RATE = "en-US-AndrewMultilingualNeural", 48000
CACHE = pathlib.Path(__file__).parent / "work" / "voice2"
GATE = asyncio.Semaphore(6)


def sentences(text):
    return [m.group().strip() for m in re.finditer(r"\S.*?(?:[.?!]+(?=\s|$)|$)", text)]


def seed(text, n):
    return int(hashlib.md5(text.encode()).hexdigest()[:8], 16) % n


async def sentence(text):
    """PCM and word timings of one sentence, with the engine's silent padding cut off."""
    pace = f"{seed(text, 7) - 13:+d}%"  # a calm teaching pace
    key = hashlib.md5(f"{VOICE}{pace}{text}".encode()).hexdigest()
    audio, meta = CACHE / f"{key}.mp3", CACHE / f"{key}.json"
    if not meta.exists():
        async with GATE:
            for attempt in range(40):
                # the service occasionally keeps refusing one exact input, so later attempts vary it slightly
                spoken = text if attempt < 2 else text.replace(",", "") if attempt < 4 else text.rstrip(".?!") + (" ..." if attempt % 2 else " , .")
                try:
                    words = []
                    with open(audio, "wb") as handle:
                        async for chunk in edge_tts.Communicate(spoken, VOICE, rate=pace if attempt < 6 else "+0%", boundary="WordBoundary",
                                                                connect_timeout=15, receive_timeout=25).stream():
                            if chunk["type"] == "audio":
                                handle.write(chunk["data"])
                            elif chunk["type"] == "WordBoundary":
                                words.append((chunk["offset"] / 1e7, (chunk["offset"] + chunk["duration"]) / 1e7, chunk["text"]))
                    if words and audio.stat().st_size > 1000:
                        meta.write_text(json.dumps(words), encoding="utf-8")
                        break
                except Exception:
                    pass
                await asyncio.sleep(2 + attempt % 5)
            else:
                raise SystemExit("voice failed: " + text)
    words = json.loads(meta.read_text(encoding="utf-8"))
    raw = subprocess.run([FF, "-v", "error", "-i", str(audio), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    sound = np.frombuffer(raw, np.float32)
    start = max(words[0][0] - 0.04, 0)
    end = words[-1][1] + 0.18
    return sound[int(start * RATE):int(end * RATE)], end - start


async def line(text):
    """(samples, [(start, end, sentence)]) for a whole narration line."""
    parts = sentences(text)
    spoken = await asyncio.gather(*(sentence(p) for p in parts))
    track, cues, t = [], [], 0.0
    for part, (sound, length) in zip(parts, spoken):
        pause = (0.55 if part.endswith("?") else 0.28) + seed(part, 20) / 100
        cues.append((t, t + len(sound) / RATE, part))
        track += [sound, np.zeros(int(pause * RATE), np.float32)]
        t += len(sound) / RATE + int(pause * RATE) / RATE
    return np.concatenate(track), cues


async def batch(texts):
    CACHE.mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(line(t) for t in texts))
    return dict(zip(texts, results))
