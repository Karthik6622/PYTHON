"""Build the WithYou marketing demo video (MP4, 1920x1080, voice-over plus soft music).

    python tools/make_demo_video.py [output.mp4]

Uses the product screenshots in ``screenshots/``, the NVIDIA Magpie voice (NVIDIA_API_KEY from .streamlit/secrets.toml or the
environment) and the ffmpeg binary that ships with ``imageio-ffmpeg`` (pip install imageio-ffmpeg numpy).
Set PP_INSECURE_TLS=1 only on a network that intercepts HTTPS.
"""

from __future__ import annotations

import io
import math
import os
import subprocess
import sys
import tempfile
import time
import tomllib
import wave
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"
W, H, FPS, RATE = 1920, 1080, 30, 44100
VOICE = "Magpie-Multilingual.EN-US.Jason.Happy"
TTS_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"

# (screenshot or None, headline, sub-line, narration)
SCENES = [
    ("cover.png", "Meet WithYou", "Your AI companion, always there for you",
     "Meet WithYou. The A I companion that is always there for you. Talk, laugh, learn, and feel heard, any time of the day or night."),
    ("04-chat.png", "Just say hi", "Instant, warm replies that remember your conversation",
     "Just say hi. WithYou replies instantly, remembers what you talked about, and adapts to you, whether you want a quick answer or a long, deep chat."),
    ("05-friend-mode.png", "Friend mode", "A best friend who listens, cares and keeps it real",
     "Need a best friend? Friend mode listens, cares, and keeps it real. No judgement, ever."),
    ("06-romantic-mode.png", "Romantic mode", "A caring partner who checks in on your day",
     "Missing someone special? Romantic mode gives you a warm and caring partner who checks in on your day."),
    ("07-english-teacher-mode.png", "English Teacher mode", "Every sentence corrected, explained, then answered",
     "Want better English? English Teacher mode corrects every sentence, explains the fix, and then answers your question. You improve with every message."),
    (None, "Talk, don't type", "Speak to WithYou and hear a natural voice reply",
     "Prefer talking? Tap the mic and just speak. WithYou understands your voice, and answers back in a natural, human sounding voice."),
    (None, "Files and live answers", "Ask about a PDF, a Word file or a photo. Get today's news and weather",
     "Share a P D F, a Word file, or a photo, and ask anything about it. Ask about today's news or the weather, and WithYou looks it up live."),
    ("09-mobile-chat.png", "On every screen", "Phone, tablet or laptop",
     "And it works beautifully on your phone, your tablet, and your laptop."),
    ("08-settings.png", "Private and safe", "Your chats stay yours, saved until you delete them",
     "Your chats are private to your account, safely backed up, and kept until you choose to delete them. Sign in with email, Google, or GitHub in seconds."),
    (None, "WithYou", "Someone to talk to, whenever you need it",
     "WithYou. Someone to talk to, whenever you need it. Start your free conversation today."),
]
BULLETS = {
    "Talk, don't type": ["Tap the mic and speak naturally", "Your words are understood instantly", "Replies are read aloud in a human-like voice"],
    "Files and live answers": ["PDF, Word and text documents", "Photos and screenshots", "Live news, weather and facts"],
    "WithYou": ["Normal  ·  Friend  ·  Romantic  ·  English Teacher", "Voice chat  ·  Files  ·  Live answers", "Start free today"],
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        if (FONTS / name).exists():
            return ImageFont.truetype(str(FONTS / name), size)
    return ImageFont.load_default(size)


def background() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    top, bottom = np.array([8, 4, 15]), np.array([42, 16, 80])
    mix = np.clip(0.55 * y + 0.45 * x, 0, 1)[..., None]
    base = Image.fromarray((top * (1 - mix) + bottom * mix).astype(np.uint8), "RGB")
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse((1150, -350, 2350, 650), fill=110)
    return Image.composite(Image.new("RGB", (W, H), (120, 50, 200)), base, glow.filter(ImageFilter.GaussianBlur(160)))


def slide(shot: str | None, title: str, sub: str) -> Image.Image:
    img = background()
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((90, 70, 330, 112), 21, fill=(168, 85, 247))
    draw.text((210, 91), "WithYou", font=font(26, True), fill="white", anchor="mm")
    if shot:
        draw.text((90, 140), title, font=font(70, True), fill="white")
        draw.text((92, 232), sub, font=font(36), fill=(214, 196, 255))
        pic = Image.open(SHOTS / shot).convert("RGB")
        box_w, box_h = 1740, 720
        if pic.width > pic.height and pic.height / pic.width > box_h / box_w:  # tall page shot: keep it wide, show the top
            pic = pic.crop((0, 0, pic.width, int(pic.width * box_h / box_w)))
        scale = min(box_w / pic.width, box_h / pic.height)
        pic = pic.resize((int(pic.width * scale), int(pic.height * scale)), Image.LANCZOS)
        left, top = (W - pic.width) // 2, 310 + (box_h - pic.height) // 2
        shadow = Image.new("L", (W, H), 0)
        ImageDraw.Draw(shadow).rounded_rectangle((left - 6, top + 14, left + pic.width + 6, top + pic.height + 24), 26, fill=150)
        img.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(24)))
        mask = Image.new("L", pic.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, pic.width, pic.height), 22, fill=255)
        img.paste(pic, (left, top), mask)
        draw.rounded_rectangle((left, top, left + pic.width, top + pic.height), 22, outline=(168, 85, 247), width=3)
    else:
        big = title == "WithYou"
        draw.text((W // 2, 360 if big else 330), title, font=font(140 if big else 92, True), fill="white", anchor="mm")
        draw.text((W // 2, 480 if big else 450), sub, font=font(42), fill=(214, 196, 255), anchor="mm")
        for i, line in enumerate(BULLETS.get(title, [])):
            y = 590 + i * 110
            draw.rounded_rectangle((W // 2 - 520, y - 42, W // 2 + 520, y + 42), 42, fill=(36, 18, 66), outline=(168, 85, 247), width=2)
            draw.ellipse((W // 2 - 490, y - 12, W // 2 - 466, y + 12), fill=(192, 132, 252))
            draw.text((W // 2 - 440, y), line, font=font(38), fill="white", anchor="lm")
    return img


def speak(text: str, key: str) -> np.ndarray:
    fields = {"text": (None, text), "language": (None, "en-US"), "voice": (None, VOICE), "encoding": (None, "LINEAR_PCM"), "sample_rate_hz": (None, str(RATE))}
    response = None
    with httpx.Client(verify=os.environ.get("PP_INSECURE_TLS") != "1", timeout=120) as client:
        for attempt in range(6):
            response = client.post(TTS_URL, headers={"Authorization": f"Bearer {key}"}, files=fields)
            if response.status_code == 200:
                break
            if response.status_code not in (429, 500, 502, 503, 504):
                raise SystemExit(f"Voice service error {response.status_code}")
            time.sleep(3 * (attempt + 1))
        else:
            raise SystemExit("The voice service stayed busy; try again in a minute.")
    with wave.open(io.BytesIO(response.content), "rb") as reader:
        if reader.getframerate() != RATE:
            raise SystemExit("The voice came back at an unexpected sample rate.")
        return np.frombuffer(reader.readframes(reader.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def music(seconds: float) -> np.ndarray:
    """A soft, original ambient pad (C, A minor, F, G) under the voice."""
    t = np.arange(int(seconds * RATE)) / RATE
    chords = [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)]
    out = np.zeros_like(t)
    span = 4.0
    for index in range(int(math.ceil(seconds / span)) + 1):
        start = index * span
        chord = chords[index % 4]
        seg = (t >= start - 0.6) & (t < start + span + 0.6)
        local = t[seg] - start
        env = np.clip((local + 0.6) / 1.2, 0, 1) * np.clip((span + 0.6 - local) / 1.2, 0, 1)
        tone = sum(np.sin(2 * np.pi * f * t[seg]) + 0.35 * np.sin(4 * np.pi * f * t[seg]) for f in chord)
        tone += 0.6 * np.sin(np.pi * chord[0] * t[seg])
        out[seg] += tone * env
    out /= np.max(np.abs(out)) or 1
    fade = np.clip(t / 2.0, 0, 1) * np.clip((seconds - t) / 3.0, 0, 1)
    return out * fade * 0.07


def main(target: Path) -> None:
    key = os.environ.get("NVIDIA_API_KEY", "")
    secrets = ROOT / ".streamlit" / "secrets.toml"
    if not key and secrets.exists():
        key = tomllib.loads(secrets.read_text(encoding="utf-8")).get("NVIDIA_API_KEY", "")
    if not key:
        raise SystemExit("Set NVIDIA_API_KEY.")
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    work = Path(tempfile.mkdtemp(prefix="withyou_video_"))
    voice_track: list[np.ndarray] = []
    segments = []
    for number, (shot, title, sub, line) in enumerate(SCENES):
        print(f"Scene {number + 1}/{len(SCENES)}: {title}", flush=True)
        speech = speak(line, key)
        lead, tail = 0.5, 0.8
        samples = int(lead * RATE) + len(speech) + int(tail * RATE)
        frames = int(round(samples / RATE * FPS))
        duration = frames / FPS
        pad = int(round(duration * RATE)) - int(lead * RATE) - len(speech)  # audio and picture lengths match to the frame
        voice_track += [np.zeros(int(lead * RATE), np.float32), speech, np.zeros(max(pad, 0), np.float32)]
        picture = work / f"s{number:02d}.png"
        slide(shot, title, sub).save(picture)
        clip = work / f"s{number:02d}.mp4"
        zoom = f"scale=3840:-2,zoompan=z='1+0.035*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
        fades = f"fade=t=in:st=0:d=0.35,fade=t=out:st={duration - 0.35:.3f}:d=0.35"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(picture), "-vf", f"{zoom},{fades},format=yuv420p",
                        "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS), str(clip)], check=True)
        segments.append(clip)
    voice_all = np.concatenate(voice_track)
    mix = voice_all * 0.95 + music(len(voice_all) / RATE)
    mix = np.clip(mix / max(1.0, float(np.max(np.abs(mix)))), -1, 1)
    stereo = (np.repeat(mix[:, None], 2, axis=1) * 32767).astype(np.int16)
    audio = work / "audio.wav"
    with wave.open(str(audio), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(stereo.tobytes())
    listing = work / "list.txt"
    listing.write_text("".join(f"file '{clip.as_posix()}'\n" for clip in segments), encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(target)], check=True)
    print(f"Done: {target} ({len(voice_all) / RATE:.0f} s)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "WithYou_demo.mp4")
