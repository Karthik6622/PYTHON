"""Edits the raw recording into the finished lesson.  Usage: python make_video.py [work_folder]"""

import json
import pathlib
import re
import subprocess
import sys
import wave

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).parent
WORK = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "work"
OUT = ROOT / "output" / "lesson01"
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS, RATE = 1920, 1080, 30, 48000
NAVY, GREEN = (13, 22, 38), (46, 204, 113)
TITLE = "Playwright with TypeScript #1: Install Node.js & VS Code and Run Your First Test (Step by Step)"

data = json.loads((WORK / "events.json").read_text(encoding="utf-8"))
events, clicks, durations = data["events"], data["clicks"], data["durations"]
# the screen recorder drops frames under load, so make the frame rate constant before mapping times to frames
RAW = WORK / "raw30.mp4"
if not RAW.exists():
    subprocess.run([FF, "-y", "-v", "error", "-i", str(WORK / "raw.mp4"), "-vf", "fps=30", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-g", "30", str(RAW)], check=True)
capture = cv2.VideoCapture(str(RAW))
source_fps = capture.get(cv2.CAP_PROP_FPS)
source_length = capture.get(cv2.CAP_PROP_FRAME_COUNT) / source_fps
start_wall = next(e["time"] for e in events if e["kind"] == "end") - source_length  # "end" is marked as the recorder stops


def font(size, name="seguibl.ttf"):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)


# ----------------------------------------------------------------- timeline
lines, fasts, chapters, opening = [], [], [], None
for event in events:
    t = min(max(event["time"] - start_wall, 0), source_length)
    if event["kind"] == "line":
        lines.append({"key": event["key"], "start": t, "zoom": event.get("zoom")})
    elif event["kind"] == "line_end":
        next(x for x in reversed(lines) if x["key"] == event["key"] and "end" not in x)["end"] = t
    elif event["kind"] == "fast_start":
        opening = t
    elif event["kind"] == "fast_end":
        fasts.append((opening, t))
    elif event["kind"] == "chapter":
        chapters.append((event["title"], t))
for line in lines:
    line.setdefault("end", min(line["start"] + durations[line["key"]] + 0.5, source_length))

# shorten every long stretch without narration (downloads, installs, typing); speech is never sped up
silent_fasts = []
for line, following in zip(lines, lines[1:]):
    a, b = line["start"] + durations[line["key"]] + 0.8, following["start"] - 0.4
    if b - a > 4:
        silent_fasts.append((a, b, min(b - a, max(3.5, (b - a) / 10))))

# zoom into the part of VS Code being talked about
TERMINAL, EDITOR = [420, 640, 1350, 400], [420, 80, 1350, 300]
for line in lines:
    if line["key"].startswith("p_") or line["key"] in ("init", "installing", "init_done", "version", "version_ok", "run", "passed", "run_fail", "fixed"):
        line["zoom"] = TERMINAL
    elif line["key"].startswith("c_") or line["key"] in ("save", "break", "practice"):
        line["zoom"] = EDITOR

pieces, cursor, output = [], lines[0]["start"], 0.0  # (out_start, out_end, source_start, speed)
end_of_lesson = min(lines[-1]["end"] + 2.0, source_length)
for a, b, target in silent_fasts + [(end_of_lesson, end_of_lesson, 0)]:
    if a > cursor:
        pieces.append((output, output + a - cursor, cursor, 1.0))
        output += a - cursor
    if b > a:
        pieces.append((output, output + target, a, (b - a) / target))
        output += target
    cursor = max(cursor, b)
total = output

# the browser question was on screen for under a second: pause on that real frame and explain it
HOLD_AT = 576.3  # seconds into the constant-frame-rate recording
spoken = json.loads((WORK / "voice" / "p_browsers.json").read_text(encoding="utf-8"))["words"][-1][1]
index = next(i for i, (a, b, s, speed) in enumerate(pieces) if s <= HOLD_AT < s + (b - a) * speed)
a, b, s, speed = pieces[index]
held_from = a + (HOLD_AT - s) / speed
previous = next(x for x in lines if x["key"] == "p_actions")
previous_end = a + (previous["start"] - s) / speed + durations["p_actions"]
hold_voice_at = max(held_from, previous_end) + 0.3
length = hold_voice_at - held_from + spoken + 0.6
pieces[index:index + 1] = [(a, held_from, s, speed), (held_from, held_from + length, HOLD_AT, 0.0), (held_from + length, b + length, HOLD_AT, speed)]
pieces[index + 3:] = [(x + length, y + length, z, v) for x, y, z, v in pieces[index + 3:]]
total += length


def to_source(t):
    for a, b, s, speed in pieces:
        if t < b:
            return s + (t - a) * speed, speed
    return end_of_lesson, 1.0


def to_output(s):
    for a, b, start, speed in pieces:
        if speed and start <= s <= start + (b - a) * speed + 1e-6:
            return a + (s - start) / speed
    return next((a for a, _, start, _ in pieces if start >= s), total)


by_key = {}
for line in lines:
    by_key.setdefault(line["key"], line)
# the opening shows real moments from later in this same recording
teaser_spots = [by_key[k]["start"] + offset for k, offset in (("w_custom", 1), ("c_expect", 5), ("passed", 0.2), ("failed", 2), ("report_ok", 6))]
intro_end = to_output(by_key["disclose"]["end"])


# ----------------------------------------------------------------- overlays
def layer(draw_function):
    image = Image.new("RGBA", (W, H))
    draw_function(ImageDraw.Draw(image))
    array = np.array(image)
    ys, xs = np.nonzero(array[..., 3])
    region = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    return region, array[region][..., 2::-1].astype(np.float32), array[region][..., 3:].astype(np.float32) / 255


def stamp(frame, item, opacity=1.0):
    region, colour, alpha = item
    alpha = alpha * opacity
    frame[region] = (frame[region] * (1 - alpha) + colour * alpha).astype(np.uint8)


def pill(text, y, size=34, x=W // 2, fill=NAVY + (235,)):
    def draw(d):
        width = d.textlength(text, font=font(size))
        d.rounded_rectangle([x - width / 2 - 28, y - size * 0.85, x + width / 2 + 28, y + size * 0.85], 16, fill=fill, outline=GREEN + (255,), width=3)
        d.text((x, y), text, font=font(size), fill="white", anchor="mm")
    return layer(draw)


def title_card(d):
    d.rectangle([0, 700, W, 950], fill=NAVY + (232,))
    d.rectangle([0, 700, W, 708], fill=GREEN + (255,))
    d.text((W // 2, 780), "RK TECH LEARNING", font=font(44), fill=GREEN, anchor="mm")
    d.text((W // 2, 870), "Playwright + TypeScript  |  Lesson 1: Setup and your first test", font=font(50), fill="white", anchor="mm")


intro_card = layer(title_card)
chapter_pills = [(to_output(s), pill(title, 54)) for title, s in chapters if title != "Welcome"]
speed_pill = pill("Waiting time speeded up  >>", 990, 30)
watermark = np.array(Image.open(ROOT / "channel" / "video_watermark.png").resize((84, 84)))
wm_colour, wm_alpha = watermark[..., 2::-1].astype(np.float32), watermark[..., 3:].astype(np.float32) / 255 * 0.75
click_times = [(c[0] - start_wall, c[1], c[2]) for c in clicks]


def zoom_rect(s):
    """16:9 crop around the active window while a line that asked for it is spoken."""
    for line in lines:
        if line["zoom"] and line["start"] <= s <= line["end"] + 0.4:
            x, y, w, h = line["zoom"]
            width = min(W, max(w, h * W / H, 1100))
            height = width * H / W
            left = min(max(x + w / 2 - width / 2, 0), W - width)
            top = min(max(y + h / 2 - height / 2, 0), H - height)
            return np.array([left, top, width, height])
    return np.array([0, 0, W, H], float)


# ----------------------------------------------------------------- picture
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    teaser = cv2.VideoCapture(str(RAW))
    silent = WORK / "picture.mp4"
    encoder = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    position, current = -1, None

    def read(s):
        nonlocal position, current
        wanted = int(s * source_fps)
        if wanted < position or wanted > position + 150:
            capture.set(cv2.CAP_PROP_POS_FRAMES, wanted)
            position = wanted - 1
        while position < wanted:
            ok, frame = capture.read()
            position += 1
            if ok:
                current = frame
        return current

    view, teaser_index, frames = zoom_rect(0), None, int(total * FPS)
    for n in range(frames):
        t = n / FPS
        s, speed = to_source(t)
        if t < intro_end:
            share = intro_end / len(teaser_spots)
            index = min(int(t / share), len(teaser_spots) - 1)
            if index != teaser_index:
                teaser.set(cv2.CAP_PROP_POS_FRAMES, int(teaser_spots[index] * source_fps))
                teaser_index = index
            ok, frame = teaser.read()
            frame = frame.copy()
            stamp(frame, intro_card)
        else:
            frame = read(s).copy()
            for when, x, y in click_times:
                age = (s - when) / 0.55
                if 0 <= age < 1:
                    cv2.circle(frame, (x, y), int(14 + 34 * age), (0, 200, 255), max(2, int(7 * (1 - age))), cv2.LINE_AA)
            view += (zoom_rect(s) - view) * 0.12
            left, top, width, height = view
            if width < W - 2:
                matrix = np.float32([[W / width, 0, -left * W / width], [0, H / height, -top * H / height]])
                frame = cv2.warpAffine(frame, matrix, (W, H), flags=cv2.INTER_CUBIC)
            for when, item in chapter_pills:
                if when <= t < when + 3.5:
                    stamp(frame, item, min(1.0, (t - when) * 4, (when + 3.5 - t) * 4))
            if speed > 1.2:
                stamp(frame, speed_pill)
        area = frame[H - 150: H - 66, W - 106: W - 22]
        area[:] = (area * (1 - wm_alpha) + wm_colour * wm_alpha).astype(np.uint8)
        encoder.stdin.write(frame.tobytes())
        if n % 3000 == 0:
            print(f"frame {n}/{frames}", flush=True)
    encoder.stdin.close()
    if encoder.wait():
        raise SystemExit("encode failed")

    track = np.zeros(int(total * RATE) + RATE, np.float32)
    subtitles = []
    for line in lines + [{"key": "p_browsers", "at": hold_voice_at}]:
        raw = subprocess.run([FF, "-v", "error", "-i", str(WORK / "voice" / f"{line['key']}.mp3"), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        sound = np.frombuffer(raw, np.float32)
        at = line["at"] if "at" in line else to_output(line["start"])
        i = int(at * RATE)
        track[i:i + len(sound)] += sound[: len(track) - i]
        subtitles += captions(line["key"], at)
    subtitles.sort()
    wav = WORK / "voice.wav"
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((np.clip(track[: int(total * RATE)], -1, 1) * 32767).astype(np.int16).tobytes())
    target = OUT / "lesson01.mp4"
    subprocess.run([FF, "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(RATE), "-ac", "2",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)], check=True)
    (OUT / "lesson01.srt").write_text("".join(f"{i}\n{clock(a)} --> {clock(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(subtitles, 1)), encoding="utf-8")
    metadata()
    thumbnail(by_key["passed"]["start"] + 0.2)
    print(f"done {target} {total / 60:.1f} minutes", flush=True)


def captions(key, at):
    """Subtitle cues with the script's own punctuation, timed from the speech engine's word marks."""
    info = json.loads((WORK / "voice" / f"{key}.json").read_text(encoding="utf-8"))
    text, marks, position, timed = info["text"], [], 0, []
    for start, end, word in info["words"]:
        found = text.find(word, position)
        if found >= 0:
            position = found + len(word)
            marks.append((found, start, end))
    for match in re.finditer(r"\S.*?(?:[.?!]+(?=\s|$)|$)", text):  # a dot inside "Node.js" does not end a sentence
        words = match.group().split()
        offset = match.start()
        for i in range(0, len(words), 12):
            chunk = " ".join(words[i:i + 12])
            begin = text.find(words[i], offset)
            offset = begin + len(chunk)
            inside = [m for m in marks if begin <= m[0] < offset]
            if inside:
                timed.append((at + inside[0][1], at + inside[-1][2] + 0.15, chunk))
    return timed


def clock(seconds):
    ms = int(round(seconds * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def metadata():
    stamps = [f"{int(to_output(s)) // 60}:{int(to_output(s)) % 60:02d} {title}" for title, s in chapters]
    stamps[0] = "0:00 Welcome"
    description = "\n".join([
        "Start Playwright automation from zero. In this lesson we install Node.js and VS Code on a real Windows computer, fix two common beginner "
        "errors, create a Playwright project, write our first TypeScript test, make it fail on purpose, and fix it.", "",
        "CHAPTERS", *stamps, "",
        "COMMANDS USED", "node --version", "npm --version", "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned", "mkdir playwright-course",
        "cd playwright-course", "code .", "npm init playwright@latest", "npx playwright --version",
        "npx playwright test first --project=chromium --headed", "npx playwright show-report", "",
        "PRACTICE", "Add a second test to first.spec.ts that opens https://playwright.dev/ and checks that the title contains \"Playwright\" (toHaveTitle).", "",
        "OFFICIAL LINKS", "https://nodejs.org/en/download", "https://code.visualstudio.com", "https://playwright.dev/docs/intro", "",
        "Next lesson: Playwright project structure.", "",
        "Recorded on a clean Windows Server 2025 test machine in the cloud. Playwright supports Windows 11 or later. Narrated with an AI voice.", "",
        "#Playwright #TypeScript #AutomationTesting"])
    tags = ("playwright tutorial, playwright typescript, playwright for beginners, playwright installation, install node js windows, install vs code, "
            "npm is not recognized, node is not recognized, running scripts is disabled on this system, playwright first test, automation testing, "
            "test automation tutorial, qa automation, sdet, typescript testing, end to end testing, playwright course, software testing, "
            "playwright html report, rk tech learning")
    assert len(tags) <= 500
    (OUT / "UPLOAD_LESSON01.md").write_text("\n".join([
        "# Lesson 1 upload sheet", "", "**Video:** `lesson01.mp4`  |  **Thumbnail:** `thumbnail.jpg`  |  **Subtitles:** `lesson01.srt`", "",
        "**Title:**", "```", TITLE[:100], "```", "**Description:**", "```", description, "```",
        f"**Tags ({len(tags.split(','))}):**", "```", tags, "```", "",
        "Category: Education | Language: English | Not made for kids | Playlist: Playwright Automation with TypeScript"]), encoding="utf-8")


def thumbnail(s):
    capture.set(cv2.CAP_PROP_POS_FRAMES, int(s * source_fps))
    shot = Image.fromarray(capture.read()[1][..., ::-1]).resize((1280, 720), Image.LANCZOS)
    canvas = Image.blend(shot, Image.new("RGB", (1280, 720), NAVY), 0.45)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, 760, 720], fill=NAVY)
    draw.rectangle([760, 0, 772, 720], fill=GREEN)
    for text, y, size, colour in (("PLAYWRIGHT", 70, 108, "white"), ("FROM ZERO", 205, 108, GREEN), ("Install + First Test", 365, 60, "white"),
                                  ("TypeScript | Real PC", 460, 48, (160, 178, 200))):
        while draw.textlength(text, font=font(size)) > 690:
            size -= 2
        draw.text((45, y), text, font=font(size), fill=colour)
    draw.rounded_rectangle([45, 565, 375, 660], 18, fill=GREEN)
    draw.text((210, 612), "LESSON 1", font=font(52), fill=NAVY, anchor="mm")
    inset = shot.crop((0, 0, 1280, 720)).resize((460, 259))
    canvas.paste(inset, (800, 60))
    draw.rectangle([800, 60, 1260, 319], outline="white", width=5)
    draw.rounded_rectangle([830, 420, 1240, 560], 24, fill=GREEN)
    draw.text((1035, 490), "1 passed", font=font(70), fill=NAVY, anchor="mm")
    canvas.save(OUT / "thumbnail.jpg", quality=93)


if __name__ == "__main__":
    main()
