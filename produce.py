"""Builds a finished lesson: slides, then the real screen recording, then closing slides.

Usage: python produce.py <lesson number>
"""

import asyncio
import json
import pathlib
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw

import slides
import voice
from script_a import LESSON1, LESSON2
from script_b import LESSON3, LESSON4

ROOT = pathlib.Path(__file__).parent
FF, RATE, W, H, FPS = voice.FF, voice.RATE, 1920, 1080, 30
NAVY, GREEN = (13, 22, 38), (46, 204, 113)
LESSONS = {1: LESSON1, 2: LESSON2, 3: LESSON3, 4: LESSON4}
TERMINAL, EDITOR = [420, 640, 1350, 400], [420, 40, 1350, 400]
START = {1: "Welcome", 2: "What we install and why", 3: "The project at a glance", 4: "What we will run"}


def zoom_for(number, key):
    if number == 2:
        if key.startswith("p_") or key in ("init", "init_done", "version", "version_ok", "run", "passed", "run_fail", "fixed"):
            return TERMINAL
        if key.startswith("c_") or key in ("save", "break", "practice"):
            return EDITOR
    if number == 3:
        if key == "s_open":
            return [0, 0, 960, 540]
        if key in ("s_run", "s_results", "s_end"):
            return TERMINAL
        return [0, 0, 1500, 760]
    if number == 4 and key in ("r_ui_open", "r_ui_run", "r_ui_trace"):
        return [0, 0, 960, 540]
    if number == 4 and key == "r_report_view":
        return [360, 70, 1200, 675]
    if number == 4 and key in ("r_all", "r_headed", "r_file", "r_title", "r_line", "r_script", "r_npmtest", "r_ui"):
        return [300, 560, 1300, 480]
    return None


class Recording:
    """Frames of one screen recording, with the times at which each narrated step happened."""

    def __init__(self, number):
        folder = ROOT / "work" / f"lesson{number:02d}"
        raw = folder / "raw30.mp4"
        if not raw.exists():
            subprocess.run([FF, "-y", "-v", "error", "-i", str(folder / "raw.mp4"), "-vf", "fps=30", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "18", "-g", "30", str(raw)], check=True)
        self.capture = cv2.VideoCapture(str(raw))
        self.length = self.capture.get(cv2.CAP_PROP_FRAME_COUNT) / FPS
        data = json.loads((folder / "events.json").read_text(encoding="utf-8"))
        origin = next(e["time"] for e in data["events"] if e["kind"] == "end") - self.length
        self.clicks = [(c[0] - origin, c[1], c[2]) for c in data["clicks"]]
        marks = [(e["key"], e["time"] - origin) for e in data["events"] if e["kind"] == "line"]
        ends = {e["key"]: e["time"] - origin for e in data["events"] if e["kind"] == "line_end"}
        self.chapters = [(e["title"], e["time"] - origin) for e in data["events"] if e["kind"] == "chapter"]
        self.position, self.frame = -1, None
        # (key, start, moment to hold while the explanation finishes, end)
        self.steps = []
        for i, (key, start) in enumerate(marks):
            end = marks[i + 1][1] if i + 1 < len(marks) else self.length - 0.5
            if number == 2:
                hold = ends.get(key, end) - 0.6
            elif key in ("s_run", "r_all", "r_headed", "r_file", "r_title", "r_line", "r_npmtest", "r_script", "r_ui_run"):
                hold = end - (5.5 if key != "r_ui_run" else 2.0)
            else:
                hold = start + (5.0 if key == "r_ui_trace" else 2.0)
            self.steps.append((key, start, min(max(hold, start + 0.3), end), end))
        if number == 2:
            index = next(i for i, s in enumerate(self.steps) if s[0] == "p_actions")
            key, start, _, end = self.steps[index]
            # the browser question was on screen for under a second (576.0-576.6): pause on it and explain
            self.steps[index:index + 1] = [(key, start, 575.4, 576.3), ("p_browsers", 576.3, 576.3, end)]
            self.steps = [s for s in self.steps if s[0] not in ("intro", "agenda", "disclose", "recap", "outro", "installing")]

    def read(self, seconds):
        wanted = int(min(seconds, self.length - 0.1) * FPS)
        if wanted < self.position or wanted > self.position + 120:
            self.capture.set(cv2.CAP_PROP_POS_FRAMES, wanted)
            self.position = wanted - 1
        while self.position < wanted:
            ok, frame = self.capture.read()
            self.position += 1
            if ok:
                self.frame = frame
        return self.frame


def overlay(image):
    data = np.array(image)
    ys, xs = np.nonzero(data[..., 3])
    region = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    return region, data[region][..., 2::-1].astype(np.float32), data[region][..., 3:].astype(np.float32) / 255


def stamp(frame, item, opacity=1.0):
    region, colour, alpha = item
    alpha = alpha * opacity
    frame[region] = (frame[region] * (1 - alpha) + colour * alpha).astype(np.uint8)


def pill(text, y, size):
    layer = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(layer)
    face = slides.font(size)
    width = draw.textlength(text, font=face)
    draw.rounded_rectangle([W / 2 - width / 2 - 28, y - size * 0.85, W / 2 + width / 2 + 28, y + size * 0.85], 16, fill=NAVY + (235,), outline=GREEN + (255,), width=3)
    draw.text((W / 2, y), text, font=face, fill="white", anchor="mm")
    return overlay(layer)


def crop_rect(zoom):
    if not zoom:
        return np.array([0, 0, W, H], float)
    x, y, w, h = zoom
    width = min(W, max(w, h * W / H, 960))
    height = width * H / W
    return np.array([min(max(x + w / 2 - width / 2, 0), W - width), min(max(y + h / 2 - height / 2, 0), H - height), width, height])


def segments(spec, recording, spoken):
    """The whole lesson as a list of pieces: ("slide", image, seconds) or ("video", from, to, seconds, key)."""
    pieces, cues, chapters = [], [], []
    clock = 0.0

    def say(text, at):
        sound, sentences = spoken[text]
        cues.extend((at + a, at + b, s) for a, b, s in sentences)
        return len(sound) / RATE

    def slideshow(deck):
        nonlocal clock
        for kind, heading, steps in deck:
            chapters.append((clock, heading.replace("\n", " ")))
            items = [item for _, item in steps]
            for i, (text, _) in enumerate(steps):
                length = say(text, clock) + (0.8 if i == len(steps) - 1 else 0.15)
                pieces.append(("slide", slides.slide(spec["number"], kind, heading, items, i), length, text, clock))
                clock += length

    slideshow(spec["intro"])
    if recording:
        marks = list(recording.chapters)
        for key, start, hold, end in recording.steps:
            while marks and marks[0][1] <= start + 0.5:
                title = marks.pop(0)[0]
                if title not in ("Welcome", "Recap and practice task"):
                    chapters.append((clock, title))
            if spec["number"] > 2 and key in ("s_open", "s_config", "s_example", "s_run", "r_open", "r_file", "r_script", "r_ui", "r_report"):
                names = {"s_open": "The project files", "s_config": "playwright.config.ts line by line", "s_example": "Example test and .gitignore",
                         "s_run": "Run the tests", "r_open": "Run all tests and headed mode", "r_file": "Run one file, title or line",
                         "r_script": "npm test shortcut", "r_ui": "UI Mode", "r_report": "HTML report"}
                chapters.append((clock, names[key]))
            text = spec["practical"].get(key)
            length = say(text, clock) + 0.35 if text else 0
            if text:
                pieces.append(("voice", text, clock))
            before, after = hold - start, end - hold
            if before > length + 1.5:  # waiting for a download or install: fast forward what is left after the explanation
                quick = min(before - length, max(1.5, (before - length) / 10))
                pieces.append(("video", start, start + length, length, key, False))
                pieces.append(("video", start + length, hold, quick, key, before - length > 6))
                before_time = length + quick
            else:
                pieces.append(("video", start, hold, before, key, False))
                if length > before:
                    pieces.append(("video", hold, hold, length - before, key, False))
                before_time = max(before, length)
            rest = after if after < 2.5 else max(2.5, after / 10)
            if rest > 0.03:
                pieces.append(("video", hold, end, rest, key, after > 8))
            else:
                rest = 0
            clock += before_time + rest
    slideshow(spec["outro"])
    return pieces, cues, chapters, clock


def render(number):
    spec = LESSONS[number]
    out = ROOT / "output" / f"lesson{number:02d}"
    out.mkdir(parents=True, exist_ok=True)
    work = ROOT / "work" / f"lesson{number:02d}"
    work.mkdir(parents=True, exist_ok=True)
    recording = Recording(number) if number > 1 else None
    texts = [t for deck in (spec["intro"], spec["outro"]) for _, _, steps in deck for t, _ in steps]
    texts += list(spec.get("practical", {}).values())
    spoken = asyncio.run(voice.batch(texts))
    if recording:
        missing = [k for k, *_ in recording.steps if k not in spec["practical"]]
        print("steps without narration:", missing, flush=True)
    pieces, cues, chapters, total = segments(spec, recording, spoken)

    cards = {k: overlay(slides.term_card(v)) for k, v in spec.get("cards", {}).items()}
    fast_pill = pill("Skipping the waiting time  >>", 990, 30)
    mark = np.array(Image.open(ROOT / "channel" / "video_watermark.png").resize((84, 84)))
    mark_colour, mark_alpha = mark[..., 2::-1].astype(np.float32), mark[..., 3:].astype(np.float32) / 255 * 0.75

    silent = work / "picture.mp4"
    encoder = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    written, elapsed = 0, 0.0
    view = crop_rect(None)
    previous_slide, last_key, cache = None, None, (None, None)
    track = np.zeros(int((total + 2) * RATE), np.float32)

    def place(text, at):
        sound = spoken[text][0]
        i = int(at * RATE)
        track[i:i + len(sound)] += sound[:len(track) - i]

    for piece in pieces:
        if piece[0] == "voice":
            place(piece[1], piece[2])
            continue
        seconds = piece[2] if piece[0] == "slide" else piece[3]
        elapsed += seconds
        count = int(round(elapsed * FPS)) - written
        if piece[0] == "slide":
            _, image, _, text, at = piece
            place(text, at)
            frame = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            for i in range(count):
                if previous_slide is not None and i < 8:  # soft cross fade between slides
                    blend = (i + 1) / 9
                    data = cv2.addWeighted(frame, blend, previous_slide, 1 - blend, 0).tobytes()
                else:
                    data = frame.tobytes()
                encoder.stdin.write(data)
            previous_slide = frame
        else:
            _, a, b, _, key, quick = piece
            target = crop_rect(zoom_for(number, key))
            if key != last_key:
                last_key, began = key, written
            for i in range(count):
                s = a + (b - a) * i / max(count, 1)
                view += (target - view) * 0.12
                if np.abs(target - view).max() < 0.5:
                    view = target.copy()
                rings = [(x, y, (s - t) / 0.55) for t, x, y in recording.clicks if 0 <= s - t < 0.55] if b > a else []
                card = key in cards and (written + i - began) > 20
                fade = min(1.0, (written + i - began - 20) / 10) if card else 0
                state = (int(s * FPS), tuple(view.round(1)), round(fade, 1), quick, tuple(rings))
                if state != cache[0]:
                    frame = recording.read(s).copy()
                    for x, y, age in rings:
                        cv2.circle(frame, (x, y), int(14 + 34 * age), (0, 200, 255), max(2, int(7 * (1 - age))), cv2.LINE_AA)
                    left, top, width, height = view
                    if width < W - 2:
                        matrix = np.float32([[W / width, 0, -left * W / width], [0, H / height, -top * H / height]])
                        frame = cv2.warpAffine(frame, matrix, (W, H), flags=cv2.INTER_CUBIC)
                    if card:
                        stamp(frame, cards[key], fade)
                    if quick:
                        stamp(frame, fast_pill)
                    area = frame[40:124, W - 120:W - 36]
                    area[:] = (area * (1 - mark_alpha) + mark_colour * mark_alpha).astype(np.uint8)
                    cache = (state, frame.tobytes())
                    previous_slide = frame
                encoder.stdin.write(cache[1])
        written += count
    encoder.stdin.close()
    if encoder.wait():
        raise SystemExit("encode failed")

    wav = work / "voice.wav"
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((np.clip(track[:int(total * RATE)], -1, 1) * 32767).astype(np.int16).tobytes())
    target = out / f"lesson{number:02d}.mp4"
    subprocess.run([FF, "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(RATE),
                    "-ac", "2", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)], check=True)
    silent.unlink()
    wav.unlink()
    (out / f"lesson{number:02d}.srt").write_text("".join(f"{i}\n{stamp_time(a)} --> {stamp_time(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(sorted(cues), 1))
                                                 .replace("R K Tech", "RK Tech").replace("N P M", "npm").replace("N P X", "npx").replace("V S Code", "VS Code")
                                                 .replace("Node dot J S", "Node.js").replace("H T M L", "HTML").replace("U R L", "URL").replace("C I", "CI")
                                                 .replace("I T ", "IT ").replace("U I", "UI"), encoding="utf-8")
    slides.powerpoint(spec, out / f"lesson{number:02d}_slides.pptx")
    upload_sheet(number, spec, out, chapters)
    thumbnail(number, spec, out, recording)
    print(f"done lesson {number}: {total / 60:.1f} minutes", flush=True)


def stamp_time(seconds):
    ms = int(round(seconds * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


ABOUT = {
    1: ("What Playwright is, how it works, why teams use it, where it is not the right tool, and our learning path.",
        "what is playwright, why playwright, playwright vs selenium, playwright introduction, test automation for beginners, manual testing vs automation"),
    2: ("Install Node.js and VS Code from zero, fix two common errors, create a Playwright project and write a first test with every line explained.",
        "playwright installation, install node js windows, playwright first test, node is not recognized, running scripts is disabled, install vs code"),
    3: ("Every file in a new Playwright project explained: package.json, package-lock.json, node_modules, playwright.config.ts line by line, and .gitignore.",
        "playwright project structure, playwright.config.ts explained, package.json explained, playwright configuration, playwright projects, retries workers"),
    4: ("All the practical ways to run Playwright tests: headed, one browser, one file, one title, one line, npm test, UI Mode and the HTML report.",
        "run playwright tests, playwright headed mode, playwright ui mode, playwright show report, playwright run single test, npx playwright test"),
}
NOTE = {1: "", 2: "Recorded on a Windows Server 2025 test machine. Playwright supports Windows 11 or later.",
        3: "Recorded on a Windows Server 2025 test machine. Playwright supports Windows 11 or later.",
        4: "Recorded on a Windows Server 2025 test machine. Playwright supports Windows 11 or later."}


def upload_sheet(number, spec, out, chapters):
    about, extra = ABOUT[number]
    lines, last = [], -10
    for at, title in chapters:
        if at - last >= 10 or not lines:  # YouTube needs chapters at least 10 seconds long
            lines.append(f"{int(at) // 60}:{int(at) % 60:02d} {START[number] if not lines else title}")
            last = at
    description = "\n".join([about, "", "CHAPTERS", *lines, "", "Playwright documentation: https://playwright.dev/docs/intro",
                             "Subscribe to RK Tech Learning for the next lesson.", "", NOTE[number], "#Playwright #TypeScript #AutomationTesting"])
    tags = extra + ", playwright tutorial, playwright typescript, playwright for beginners, automation testing, qa automation, sdet, software testing, playwright course, rk tech learning"
    assert len(tags) <= 500, len(tags)
    (out / f"UPLOAD_LESSON{number:02d}.md").write_text("\n".join([
        f"# Lesson {number} upload sheet", "", f"**Video:** `lesson{number:02d}.mp4` | **Thumbnail:** `thumbnail.jpg` | **Subtitles:** `lesson{number:02d}.srt` | "
        f"**Slides:** `lesson{number:02d}_slides.pptx`", "", "**Title:**", "```", spec["title"], "```", "**Description:**", "```", description, "```",
        f"**Tags ({len(tags.split(','))}):**", "```", tags, "```", "",
        "Category: Education | Language: English | Not made for kids | Playlist: Playwright Automation with TypeScript"]), encoding="utf-8")


def thumbnail(number, spec, out, recording):
    top, middle, third, small = spec["thumb"]
    canvas = Image.new("RGB", (1280, 720), NAVY)
    if recording:
        key = {2: "passed", 3: "c_projects", 4: "r_ui_trace"}[number]
        step = next((s for s in recording.steps if s[0] == key), recording.steps[-1])
        shot = Image.fromarray(recording.read(step[2])[..., ::-1])
        crop = {2: (420, 640, 1180, 1070), 3: (0, 0, 1180, 664), 4: (0, 0, 1180, 664)}[number]
        canvas.paste(shot.crop(crop).resize((540, int(540 * (crop[3] - crop[1]) / (crop[2] - crop[0])))), (710, 210))
    else:
        canvas.paste(slides.slide(1, "flow", "How it works", ["Your test", "Playwright", "Browser", "Report"], 3).crop((440, 240, 1480, 1000)).resize((540, 395)), (710, 160))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([680, 0, 692, 720], fill=GREEN)
    for text, y, size, colour in ((top, 60, 100, "white"), (middle, 190, 100, GREEN), (third, 350, 70, "white"), (small, 450, 40, (160, 178, 200))):
        face = slides.font(size, "seguibl.ttf")
        while draw.textlength(text, font=face) > 610:
            size -= 2
            face = slides.font(size, "seguibl.ttf")
        draw.text((45, y), text, font=face, fill=colour)
    draw.rounded_rectangle([45, 570, 375, 665], 18, fill=GREEN)
    draw.text((210, 617), f"LESSON {number}", font=slides.font(52, "seguibl.ttf"), fill=NAVY, anchor="mm")
    canvas.save(out / "thumbnail.jpg", quality=93)


if __name__ == "__main__":
    render(int(sys.argv[1]))
