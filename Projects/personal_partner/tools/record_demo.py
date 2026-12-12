"""Record a narrated demo of the real WithYou app (MP4, 1920x1080).

    python tools/record_demo.py [output.mp4]

What it does:
1. Copies the app to a temporary folder with its own data (fictional demo users), so real accounts and chats are never touched.
   If CLOUD_STORE_TOKEN/CLOUD_STORE_REPO are set, the demo backs up to a separate ``personal_partner_demo`` folder that is
   deleted again at the end.
2. Starts that copy with Streamlit and drives it in a real browser (Playwright): sign-up, the four chat modes, a spoken reply
   (the app's own audio is used in the video), a Word file, live weather, settings, the admin console and the phone layout.
3. Adds a voice-over (NVIDIA Magpie), captions and soft music, and writes the MP4.

Needs: playwright (python -m playwright install chromium), imageio-ffmpeg, numpy, and NVIDIA_API_KEY.
Set PP_INSECURE_TLS=1 only on a network that intercepts HTTPS.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_demo_video import FPS, H, RATE, W, font, music, slide, speak  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
def _free_port() -> int:
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


PORT = _free_port()
DEMO_EMAIL = "priya.sharma" + "@" + "example.com"
DEMO_PASSWORD = "Sunrise#2026demo"
ZOOM = 1.25


@dataclass
class Scene:
    caption: str
    narration: str
    start: float = 0.0
    end: float = 0.0
    app_audio: bytes = b""  # the app's own spoken reply, played after the narration
    source: str = "desk"


@dataclass
class Recording:
    scenes: list[Scene] = field(default_factory=list)
    desk_video: Path | None = None
    phone_video: Path | None = None


# ---------------------------------------------------------------------------------------------- the isolated demo copy
def _secret(name: str) -> str:
    path = ROOT / ".streamlit" / "secrets.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return str(os.environ.get(name) or data.get(name, ""))


def prepare(work: Path) -> dict[str, str]:
    shutil.copytree(ROOT / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "app.py", work / "app.py")
    (work / ".streamlit").mkdir()
    shutil.copy2(ROOT / ".streamlit" / "config.toml", work / ".streamlit" / "config.toml")
    lines = [f'NVIDIA_API_KEY = "{_secret("NVIDIA_API_KEY")}"', f'ADMIN_EMAILS = "{DEMO_EMAIL}"', 'NVIDIA_TTS_VOICE = "Aria"']
    if _secret("TAVILY_API_KEY"):
        lines.append(f'TAVILY_API_KEY = "{_secret("TAVILY_API_KEY")}"')
    if _secret("CLOUD_STORE_TOKEN") and _secret("CLOUD_STORE_REPO"):
        lines += [f'CLOUD_STORE_TOKEN = "{_secret("CLOUD_STORE_TOKEN")}"', f'CLOUD_STORE_REPO = "{_secret("CLOUD_STORE_REPO")}"',
                  'CLOUD_STORE_DIR_PP = "personal_partner_demo"']
    (work / ".streamlit" / "secrets.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(work), "PYTHONIOENCODING": "utf-8"}
    if os.environ.get("PP_INSECURE_TLS") == "1":  # only for networks that intercept HTTPS; never part of the app
        (work / "sitecustomize.py").write_text(
            "import httpx, requests\n"
            "_c=httpx.Client.__init__\nhttpx.Client.__init__=lambda s,*a,**k:_c(s,*a,**{**k,'verify':False})\n"
            "_a=httpx.AsyncClient.__init__\nhttpx.AsyncClient.__init__=lambda s,*a,**k:_a(s,*a,**{**k,'verify':False})\n"
            "_p=httpx.post\nhttpx.post=lambda *a,**k:_p(*a,**{**k,'verify':False})\n"
            "_r=requests.Session.request\nrequests.Session.request=lambda s,*a,**k:_r(s,*a,**{**k,'verify':False})\n",
            encoding="utf-8",
        )
    seed = r'''
import bcrypt, uuid
from src import cloud_sync, storage
cloud_sync.boot = lambda d: None
storage.initialize_storage()
people = [
    ("Arjun Mehta", "arjun", [("Interview tomorrow", [("user", "I have a job interview tomorrow and I'm nervous."), ("assistant", "That's completely normal. Let's practise a few answers together so you walk in feeling ready.")])]),
    ("Sara Lee", "sara", [("Learning Spanish", [("user", "Can you teach me five Spanish greetings?"), ("assistant", "Of course! Hola, Buenos días, Buenas tardes, Buenas noches and ¿Qué tal?")])]),
    ("Daniel Kim", "daniel", [("Weekend hike", [("user", "Suggest a short hike near the city for Saturday."), ("assistant", "A sunrise trail with a lake view is perfect for a relaxed Saturday morning.")])]),
    ("Ananya Iyer", "ananya", [("Better sleep", [("user", "How can I sleep better?"), ("assistant", "Try a fixed bedtime, dim lights an hour before, and no screens in bed.")])]),
]
for name, handle, chats in people:
    uid = uuid.uuid4().hex
    storage.create_user({"user_id": uid, "username": handle, "display_name": name, "email": handle + "@example.com",
                         "password_hash": bcrypt.hashpw(b"Demo#password1", bcrypt.gensalt(rounds=4)).decode()})
    for title, messages in chats:
        chat = storage.create_conversation(uid, title)
        for role, text in messages:
            storage.append_message(uid, chat["conversation_id"], {"message_id": uuid.uuid4().hex, "role": role, "content": text, "created_at": "2026-12-10T09:00:00+00:00"})
'''
    subprocess.run([sys.executable, "-c", seed], cwd=work, env=env, check=True)
    return env


def start_server(work: Path, env: dict[str, str]) -> subprocess.Popen:
    log = open(work / "server.log", "w", encoding="utf-8")  # noqa: SIM115
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(PORT), "--server.headless", "true",
                               "--browser.gatherUsageStats", "false"], cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        try:
            if urllib.request.urlopen(f"http://localhost:{PORT}/_stcore/health", timeout=2).status == 200:
                return server
        except OSError:
            time.sleep(0.5)
    server.kill()
    raise SystemExit("The demo app did not start; see server.log in " + str(work))


# ---------------------------------------------------------------------------------------------- driving the real app
ZOOM_JS = "document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='body{zoom:%s}';document.head.appendChild(s);});"


def _settle(page, seconds: float = 0.8) -> None:
    page.wait_for_timeout(int(seconds * 1000))


def _type(page, locator, text: str) -> None:
    locator.click()
    locator.press_sequentially(text, delay=38)


def _send(page, text: str, timeout: float = 120) -> None:
    messages = page.locator("[data-testid='stChatMessage']")
    before = messages.count()
    box = page.get_by_test_id("stChatInputTextArea")
    _type(page, box, text)
    _settle(page, 0.4)
    box.press("Enter")
    deadline = time.time() + timeout
    while time.time() < deadline and messages.count() < before + 2:
        page.wait_for_timeout(300)
    last, stable = "", 0
    while time.time() < deadline:  # wait until the streamed reply stops changing
        page.wait_for_timeout(500)
        current = messages.last.inner_text() if messages.count() else ""
        busy = page.locator(".ks-typing, .ks-voice-loading").count() > 0
        stable = stable + 1 if current == last and current and not busy else 0
        last = current
        if stable >= 4:
            break
    _settle(page, 0.6)


def _mode(page, label: str) -> None:
    page.locator(".st-key-ks_modebar").get_by_text(label, exact=True).click()
    _settle(page, 1.5)


def _nav(page, label: str) -> None:
    page.locator("[data-testid='stSidebar']").get_by_text(label, exact=True).click()
    _settle(page, 2.0)


def _scroll(page, total: int, steps: int = 12, pause: int = 120) -> None:
    for _ in range(steps):
        page.mouse.wheel(0, total / steps)
        page.wait_for_timeout(pause)


def record(work: Path) -> Recording:
    from playwright.sync_api import sync_playwright

    rec = Recording()
    url = f"http://localhost:{PORT}"
    docx = work / "Goa_trip_plan.docx"
    from docx import Document

    doc = Document()
    doc.add_heading("Goa trip plan (3 days)", 1)
    for line in ("Day 1: Arrive, check in near Baga beach, sunset at Fort Aguada.", "Day 2: Old Goa churches in the morning, spice farm lunch, evening river cruise.",
                 "Day 3: Breakfast in Fontainhas, Palolem beach, fly back at 8 pm.", "Budget: about 18,000 rupees per person including stay and food."):
        doc.add_paragraph(line)
    doc.save(docx)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(work / "rec"), record_video_size={"width": W, "height": H},
                                  timezone_id="Asia/Kolkata", locale="en-US")
        ctx.add_init_script(ZOOM_JS % ZOOM)
        page = ctx.new_page()
        t0 = time.monotonic()
        mark = lambda: time.monotonic() - t0  # noqa: E731

        def cut() -> None:  # end the current scene here; what happens until the next scene (page changes) is left out
            if rec.scenes and not rec.scenes[-1].end:
                rec.scenes[-1].end = mark()

        def scene(caption: str, narration: str) -> Scene:
            cut()
            item = Scene(caption, narration, start=mark())
            rec.scenes.append(item)
            return item

        page.goto(url)
        page.get_by_text("Create account").first.wait_for(timeout=60000)
        _settle(page, 1.5)
        scene("WithYou · your AI companion", "Meet WithYou. The A I companion that is always there for you. Talk, laugh, learn, and feel heard, any time of the day or night.")
        _settle(page, 2)
        _scroll(page, 900, steps=14, pause=160)
        _settle(page, 1.2)
        _scroll(page, -900, steps=6, pause=80)

        scene("Sign up in seconds", "Getting started takes seconds. Create a free account with your name, email, and a strong password. Or sign in with Google or GitHub.")
        page.locator(".st-key-welcome_signup button").click()
        page.get_by_label("Display name").wait_for()
        _type(page, page.get_by_label("Display name"), "Priya Sharma")
        _type(page, page.get_by_label("Email"), DEMO_EMAIL)
        _type(page, page.get_by_label("Password", exact=True), DEMO_PASSWORD)
        _type(page, page.get_by_label("Confirm password"), DEMO_PASSWORD)
        page.get_by_text("I have read the privacy notice").click()
        _settle(page, 0.6)
        page.locator("[data-testid='stFormSubmitButton'] button").click()
        try:
            page.get_by_test_id("stChatInputTextArea").wait_for(timeout=60000)
        except Exception:
            page.screenshot(path=str(work / "fail_signup.png"), full_page=True)
            raise

        scene("Real conversations, in real time", "Just say hi, or ask anything. WithYou replies instantly, in real time, and remembers your whole conversation.")
        _send(page, "Hi! Plan a relaxing Sunday for me in Bengaluru on a small budget.")
        _scroll(page, 500, steps=6)
        _settle(page, 1)

        scene("Friend mode · a best friend who listens", "Need a best friend? Switch to Friend mode. It listens, cares, and keeps it real. No judgement, ever.")
        _mode(page, "Friend")
        _send(page, "I had a rough day. My manager criticised my report in front of everyone.")

        scene("Romantic mode · a caring partner", "Missing someone special? Romantic mode is a warm and caring partner, with its own private chat that never mixes with your other modes.")
        _mode(page, "Romantic")
        _send(page, "Good morning! Did you miss me?")

        scene("English Teacher · better English with every message", "Want better English? English Teacher mode corrects your sentence, explains the fix, and then answers. You improve with every single message.")
        _mode(page, "English Teacher")
        _send(page, "Yesterday I go to market and buyed three apple. Is it healthy?")

        voice = scene("Speak replies · hear every answer", "Prefer to listen? Turn on Speak replies, and WithYou answers out loud in a natural voice. Listen.")
        _mode(page, "Friend")
        page.get_by_text("Speak replies").click()
        _settle(page, 0.8)
        _send(page, "Say something sweet to cheer me up, in two short sentences.")
        try:
            player = page.locator("[data-testid='stAudio'] audio, audio").first
            player.wait_for(state="attached", timeout=90000)
            src = player.get_attribute("src") or ""
            if src:
                voice.app_audio = page.request.get(src if src.startswith("http") else url + src).body()
        except Exception as exc:  # the demo still works without the spoken reply
            print("Spoken reply not captured:", exc)
        _settle(page, 3)
        page.get_by_text("Speak replies").click()
        _settle(page, 0.5)

        cut()
        page.locator("[data-testid='stSidebar']").get_by_role("button", name="New chat").click()
        _settle(page, 2)
        _mode(page, "Normal")
        scene("Files · PDF, Word and photos", "Share a P D F, a Word file, or a photo, and ask anything about it. WithYou reads it and answers in seconds.")
        page.locator("[data-testid='stChatInput'] input[type='file']").set_input_files(str(docx))
        _settle(page, 1.2)
        _send(page, "What are the three highlights of this trip?")

        scene("Always up to date", "It always knows today's date and time. Add a web search key, and it looks up the news and the weather live.")
        _send(page, "What's the date and time right now?")

        cut()
        _nav(page, "Settings")
        scene("Make it yours", "Make it yours. Choose the reply tone, the length, your partner style, and your city.")
        _scroll(page, 400, steps=6, pause=150)
        _settle(page, 2)

        cut()
        _nav(page, "Admin")
        scene("Admin console · for the owner only", "And for you, the owner, there is a private admin console. See every user and their chats, edit accounts, reset passwords, and remove anything with one click.")
        _settle(page, 1)
        box = page.get_by_label("Find a user")
        _type(page, box, "sara")
        _settle(page, 2)
        _scroll(page, 600, steps=8, pause=150)
        _settle(page, 1.5)
        expander = page.locator("[data-testid='stExpander'] summary").first
        if expander.count():
            expander.click()
            _settle(page, 2.5)
        _scroll(page, 300, steps=4)
        _settle(page, 1.5)

        scene("Private GitHub backup · nothing is lost", "Every account and every chat is backed up to your own private GitHub repository, and restored automatically. Nothing is lost until your users delete it.")
        box.fill("")
        _scroll(page, -2000, steps=6, pause=80)
        _settle(page, 3.5)
        rec.scenes[-1].end = mark()
        ctx.close()
        rec.desk_video = Path(page.video.path())

        phone_ctx = browser.new_context(viewport={"width": 412, "height": 892}, is_mobile=True, has_touch=True,  # recorded at its exact size
                                        record_video_dir=str(work / "rec"), record_video_size={"width": 412, "height": 892}, timezone_id="Asia/Kolkata")
        phone = phone_ctx.new_page()
        p0 = time.monotonic()
        phone.goto(url)
        phone.get_by_text("Get started").first.wait_for(timeout=60000)
        phone.locator(".st-key-welcome_login button").click()
        phone.get_by_label("Email").wait_for()
        phone.get_by_label("Email").fill(DEMO_EMAIL)
        phone.get_by_label("Password", exact=True).fill(DEMO_PASSWORD)
        phone.locator("[data-testid='stFormSubmitButton'] button").click()
        phone.get_by_test_id("stChatInputTextArea").wait_for(timeout=60000)
        _settle(phone, 1.5)
        start = time.monotonic() - p0
        _send(phone, "Good night! Talk tomorrow?")
        _settle(phone, 2)
        rec.scenes.append(Scene("On your phone too", "And it works beautifully on your phone, your tablet, and your laptop.",
                                start=start, end=time.monotonic() - p0, source="phone"))
        phone_ctx.close()
        rec.phone_video = Path(phone.video.path())
        browser.close()
    return rec


# ---------------------------------------------------------------------------------------------- putting the film together
def caption_png(text: str, path: Path) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    label = font(38, True)
    width = int(draw.textlength(text, font=label)) + 110
    draw.rounded_rectangle((60, H - 150, 60 + width, H - 66), 42, fill=(20, 8, 40, 225), outline=(168, 85, 247, 255), width=3)
    draw.ellipse((92, H - 118, 112, H - 98), fill=(192, 132, 252, 255))
    draw.text((132, H - 108), text, font=label, fill="white", anchor="lm")
    img.save(path)


def wav_samples(data: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(data), "rb") as reader:
        rate, channels = reader.getframerate(), reader.getnchannels()
        audio = np.frombuffer(reader.readframes(reader.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != RATE:
        audio = np.interp(np.arange(int(len(audio) * RATE / rate)) * rate / RATE, np.arange(len(audio)), audio).astype(np.float32)
    return audio


def compose(rec: Recording, key: str, target: Path, work: Path) -> None:
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    run = lambda *args: subprocess.run([ffmpeg, "-y", "-loglevel", "error", *args], check=True)  # noqa: E731
    parts: list[Path] = []
    track: list[np.ndarray] = []

    def silence(seconds: float) -> np.ndarray:
        return np.zeros(int(seconds * RATE), np.float32)

    def card(name: str, title: str, sub: str, line: str) -> None:
        speech = speak(line, key)
        frames = int(np.ceil((0.5 + len(speech) / RATE + 0.9) * FPS))
        duration = frames / FPS
        track.extend([silence(0.5), speech, silence(max(duration - 0.5 - len(speech) / RATE, 0.0))])
        picture = work / f"{name}.png"
        slide(None, title, sub).save(picture)
        out = work / f"{name}.mp4"
        run("-loop", "1", "-i", str(picture), "-vf", f"fade=t=in:st=0:d=0.4,fade=t=out:st={duration - 0.4:.3f}:d=0.4,format=yuv420p",
            "-frames:v", str(frames), "-r", str(FPS), "-c:v", "libx264", "-crf", "18", str(out))
        parts.append(out)

    card("intro", "WithYou", "Someone to talk to, whenever you need it", "Here is WithYou, live. Let's take a look.")
    phone_bg = work / "phone_bg.png"
    slide(None, "", "").save(phone_bg)
    for index, item in enumerate(rec.scenes, 1):
        print(f"Voice-over {index}/{len(rec.scenes)}: {item.caption}", flush=True)
        speech = speak(item.narration, key)
        reply = wav_samples(item.app_audio) if item.app_audio else np.zeros(0, np.float32)
        audio = [silence(0.4), speech] + ([silence(0.4), reply * 0.9] if len(reply) else []) + [silence(0.7)]
        target_frames = int(np.ceil(sum(len(a) for a in audio) / RATE * FPS))
        duration = target_frames / FPS
        audio.append(silence(max(duration - sum(len(a) for a in audio) / RATE, 0.0)))
        track.extend(audio)
        length = max(item.end - item.start, 0.5)
        speed = length / duration  # > 1: the recorded part is longer than the voice-over, so it plays faster
        if speed > 3.0:  # keep the end (the finished answer) and play the rest at three times speed
            item.start = item.end - duration * 3.0
            speed = 3.0
        retime = f"setpts=(PTS-STARTPTS)/{speed:.5f}" if speed > 1 else "setpts=PTS-STARTPTS"
        pad = f",tpad=stop_mode=clone:stop_duration={duration + 1:.2f}" if speed <= 1 else ""
        caption = work / f"cap{index:02d}.png"
        caption_png(item.caption, caption)
        clip = work / f"part{index:02d}.mp4"
        source = rec.desk_video if item.source == "desk" else rec.phone_video
        fades = f"fade=t=in:st=0:d=0.3,fade=t=out:st={duration - 0.3:.3f}:d=0.3"
        if item.source == "desk":
            graph = (f"[0:v]trim=start={item.start:.3f}:end={item.end:.3f},{retime}{pad},fps={FPS},scale={W}:{H}[v];"
                     f"[1:v]format=rgba,fade=t=in:st=0.2:d=0.4:alpha=1[c];[v][c]overlay=0:0,{fades},format=yuv420p[out]")
            inputs = ["-i", str(source), "-loop", "1", "-i", str(caption)]
        else:
            graph = (f"[0:v]trim=start={item.start:.3f}:end={item.end:.3f},{retime}{pad},fps={FPS},scale=-2:960[p];"
                     f"[1:v][p]overlay=(W-w)/2:40[v];[2:v]format=rgba,fade=t=in:st=0.2:d=0.4:alpha=1[c];[v][c]overlay=0:0,{fades},format=yuv420p[out]")
            inputs = ["-i", str(source), "-loop", "1", "-i", str(phone_bg), "-loop", "1", "-i", str(caption)]
        run(*inputs, "-filter_complex", graph, "-map", "[out]", "-frames:v", str(target_frames), "-r", str(FPS), "-c:v", "libx264", "-crf", "18", str(clip))
        parts.append(clip)
    card("outro", "WithYou", "Start your free conversation today", "WithYou. Someone to talk to, whenever you need it. Start your free conversation today.")

    voice_all = np.concatenate(track)
    pad = music(len(voice_all) / RATE + 0.1)[: len(voice_all)]
    pad = np.pad(pad, (0, len(voice_all) - len(pad)))
    mix = voice_all * 0.95 + pad * 0.8
    mix = np.clip(mix / max(1.0, float(np.max(np.abs(mix)))), -1, 1)
    audio_path = work / "audio.wav"
    with wave.open(str(audio_path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.repeat(mix[:, None], 2, axis=1) * 32767).astype(np.int16).tobytes())
    listing = work / "list.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    run("-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(target))
    print(f"Done: {target} ({len(voice_all) / RATE:.0f} s)")


def cleanup_cloud() -> None:
    token, repo = _secret("CLOUD_STORE_TOKEN"), _secret("CLOUD_STORE_REPO")
    if not (token and repo):
        return
    if os.environ.get("PP_INSECURE_TLS") == "1":
        import requests

        original = requests.Session.request
        requests.Session.request = lambda self, *a, **k: original(self, *a, **{**k, "verify": False})
    sys.path.insert(0, str(ROOT))
    from src.cloud_store import CloudSettings, GitHubStore

    store = GitHubStore(CloudSettings(token=token, repo=repo, base="personal_partner_demo"))
    for path, (sha, _size) in store.listing("personal_partner_demo").items():
        store.remove(path, sha, message="Remove demo data")


def save_recording(rec: Recording, work: Path) -> None:
    rows = []
    for index, item in enumerate(rec.scenes):
        reply = ""
        if item.app_audio:
            reply = f"reply_{index:02d}.wav"
            (work / reply).write_bytes(item.app_audio)
        rows.append({"caption": item.caption, "narration": item.narration, "start": item.start, "end": item.end, "source": item.source, "reply": reply})
    data = {"desk": str(rec.desk_video), "phone": str(rec.phone_video), "scenes": rows}
    (work / "scenes.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


def load_recording(work: Path) -> Recording:
    data = json.loads((work / "scenes.json").read_text(encoding="utf-8"))
    rec = Recording(desk_video=Path(data["desk"]), phone_video=Path(data["phone"]))
    for row in data["scenes"]:
        audio = (work / row["reply"]).read_bytes() if row["reply"] else b""
        rec.scenes.append(Scene(row["caption"], row["narration"], row["start"], row["end"], audio, row["source"]))
    return rec


def main(target: Path) -> None:
    key = _secret("NVIDIA_API_KEY")
    if not key:
        raise SystemExit("Set NVIDIA_API_KEY.")
    if os.environ.get("PP_COMPOSE_ONLY"):  # re-edit an earlier recording kept with PP_KEEP_DEMO=1
        work = Path(os.environ["PP_COMPOSE_ONLY"])
        compose(load_recording(work), key, target, work)
        return
    work = Path(tempfile.mkdtemp(prefix="withyou_demo_"))
    env = prepare(work)
    server = start_server(work, env)
    try:
        rec = record(work)
        save_recording(rec, work)
    finally:
        server.terminate()
        server.wait(timeout=20)
    compose(rec, key, target, work)
    try:
        cleanup_cloud()
    except Exception as exc:  # noqa: BLE001
        print("Could not remove the demo backup folder:", exc)
    if os.environ.get("PP_KEEP_DEMO") != "1":
        shutil.rmtree(work, ignore_errors=True)
    else:
        print("Demo files kept in", work)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "WithYou_demo.mp4")
