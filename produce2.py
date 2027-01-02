"""Builds lessons 4-11 from recording/content.py and the cloud recording.

Usage: python produce2.py <lesson number>      python produce2.py voices
"""

import asyncio
import json
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw

import produce
import slides
import voice

ROOT = produce.ROOT
sys.path.insert(0, str(ROOT / "recording"))
import videos  # noqa: E402
from course import LESSONS  # noqa: E402

FF, RATE, W, H, FPS = voice.FF, voice.RATE, 1920, 1080, 30
NAVY, GREEN = (13, 22, 38), (46, 204, 113)
EDITOR, TERMINAL, FULL = [420, 0, 1350, 760], [420, 640, 1350, 400], None


def texts(spec):
    decks = [spec["intro"], spec["outro"]] + [s["deck"] for s in spec["steps"] if s["do"] == "slides"]
    return [t for deck in decks for _, _, steps, *_ in deck for t, _ in steps] + [s["say"] for s in spec["steps"] if s["say"]]


class Recording(produce.Recording):
    """The recordings of all parts of a video on one shared timeline."""

    def __init__(self, parts):
        self.sources, self.clicks, self.spans, offset = [], [], {}, 0.0
        for part in parts:
            folder = ROOT / "work" / f"lesson{part:02d}"
            raw = folder / "raw30.mp4"
            if not raw.exists() or raw.stat().st_mtime < (folder / "raw.mp4").stat().st_mtime:
                subprocess.run([FF, "-y", "-v", "error", "-i", str(folder / "raw.mp4"), "-vf", "fps=30", "-c:v", "libx264", "-preset", "veryfast",
                                "-crf", "18", "-g", "30", str(raw)], check=True)
            capture = cv2.VideoCapture(str(raw))
            length = capture.get(cv2.CAP_PROP_FRAME_COUNT) / FPS
            data = json.loads((folder / "events.json").read_text(encoding="utf-8"))
            origin = next(e["time"] for e in data["events"] if e["kind"] == "end") - length
            self.clicks += [(offset + c[0] - origin, c[1], c[2]) for c in data["clicks"]]
            starts = {e["key"]: e["time"] - origin for e in data["events"] if e["kind"] == "line"}
            for e in data["events"]:
                if e["kind"] == "line_end":
                    self.spans[(part, int(e["key"][1:]))] = (offset + starts[e["key"]], offset + e["time"] - origin)
            self.sources.append(dict(offset=offset, length=length, capture=capture, position=-1, frame=None))
            offset += length
        self.length = offset

    def read(self, seconds):
        source = next((s for s in reversed(self.sources) if seconds >= s["offset"]), self.sources[0])
        wanted = int(min(seconds - source["offset"], source["length"] - 0.1) * FPS)
        capture = source["capture"]
        if wanted < source["position"] or wanted > source["position"] + 120:
            capture.set(cv2.CAP_PROP_POS_FRAMES, wanted)
            source["position"] = wanted - 1
        while source["position"] < wanted:
            ok, frame = capture.read()
            source["position"] += 1
            if ok:
                source["frame"] = frame
        return source["frame"]


def zooms(spec):
    editor, terminal, screen = [0, 0, 1600, 900], [0, 130, 1600, 900], None  # keep the file sidebar in view
    result, current = [], editor
    for step in spec["steps"]:
        do = step["do"]
        if do == "slides":
            result.append(None)
            continue
        if do in ("type", "edit", "show", "new", "ui_close", "report_close", "window_close", "mcp_start"):
            current = editor
        elif do in ("run", "report_open"):
            current = terminal
        elif do in ("ui_open", "ui_run"):
            current = [0, 0, 960, 540]
        elif do in ("ui_one", "window", "command"):
            current = screen
        if step.get("zoom") == "screen":
            current = screen
        elif step.get("zoom") == "full":
            current = [360, 70, 1200, 675]
        result.append(current)
    return result


def segments(number, spec, recording, spoken):
    pieces, cues, chapters = [], [], []
    clock = 0.0

    def say(text, at):
        sound, sentences = spoken[text]
        cues.extend((at + a, at + b, s) for a, b, s in sentences)
        return len(sound) / RATE

    def slideshow(deck):
        nonlocal clock
        for kind, heading, steps, *extra in deck:
            chapters.append((clock, heading.replace("\n", " ")))
            items = [item for _, item in steps]
            for i, (text, _) in enumerate(steps):
                length = say(text, clock) + (0.8 if i == len(steps) - 1 else 0.15)
                image = slides.slide(number, kind, heading, items, i, *extra)
                pieces.append(("slide", image, length, text, clock))
                clock += length

    slideshow(spec["intro"])
    previous_end = None
    for index, (step, zoom) in enumerate(zip(spec["steps"], zooms(spec))):
        if step["do"] == "slides":
            slideshow(step["deck"])
            previous_end = None
            continue
        start, end = recording.spans[step["key"]]
        if step["do"] in ("ui_run", "ui_one", "window"):
            end -= 0.8  # the recording clock is a little late; never show the next window early
        if step.get("chapter"):
            chapters.append((clock, step["chapter"]))
        length = say(step["say"], clock) + 0.9
        pieces.append(("voice", step["say"], clock))
        span = max(end - start, 0.2)
        if step["do"] == "note":  # hold the finished screen while talking
            start = end = previous_end or end
            span, play = 0, length
        else:
            longest = length * 1.2 + 1.5  # waiting beyond this is compressed
            play = max(length, span if span <= longest else max(longest, span / 3))
        if span >= play:
            pieces.append(("video", start, end, play, index, zoom, span > play * 1.3))
        else:
            if span:
                pieces.append(("video", start, end, span, index, zoom, False))
            pieces.append(("video", end, end, play - span, index, zoom, False))
        clock += play
        if step["do"] == "run":  # time to read the result
            pieces.append(("video", end, end, 3.0, index, zoom, False))
            clock += 3.0
        previous_end = end
    slideshow(spec["outro"])
    return pieces, cues, chapters, clock


def render(number):
    spec = videos.build(number)
    out = ROOT / "output" / f"lesson{number:02d}"
    out.mkdir(parents=True, exist_ok=True)
    work = ROOT / "work" / f"lesson{number:02d}"
    work.mkdir(parents=True, exist_ok=True)
    recording = Recording(spec["parts"])
    spoken = asyncio.run(voice.batch(texts(spec)))
    pieces, cues, chapters, total = segments(number, spec, recording, spoken)
    cards = {i: produce.overlay(slides.term_card(s["card"])) for i, s in enumerate(spec["steps"]) if s.get("card")}
    mark = np.array(Image.open(ROOT / "channel" / "video_watermark.png").resize((84, 84)))
    mark_colour, mark_alpha = mark[..., 2::-1].astype(np.float32), mark[..., 3:].astype(np.float32) / 255 * 0.75

    silent = work / "picture.mp4"
    encoder = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    written, elapsed = 0, 0.0
    view = produce.crop_rect(None)
    previous, last_index, began, cache = None, None, 0, (None, None)
    track = np.zeros(int((total + 2) * RATE), np.float32)

    def place(text, at):
        sound = spoken[text][0]
        i = int(at * RATE)
        track[i:i + len(sound)] += sound[:len(track) - i]

    for piece in pieces:
        if piece[0] == "voice":
            place(piece[1], piece[2])
            continue
        elapsed += piece[2] if piece[0] == "slide" else piece[3]
        count = int(round(elapsed * FPS)) - written
        if piece[0] == "slide":
            _, image, _, text, at = piece
            place(text, at)
            frame = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            for i in range(count):
                data = cv2.addWeighted(frame, (i + 1) / 9, previous, 1 - (i + 1) / 9, 0) if previous is not None and i < 8 else frame
                encoder.stdin.write(data.tobytes())
            previous = frame
        else:
            _, a, b, _, index, zoom, quick = piece
            target = produce.crop_rect(zoom)
            if index != last_index:
                last_index, began = index, written
            for i in range(count):
                s = a + (b - a) * i / max(count, 1)
                view += (target - view) * 0.12
                if np.abs(target - view).max() < 0.5:
                    view = target.copy()
                rings = [(x, y, (s - t) / 0.55) for t, x, y in recording.clicks if 0 <= s - t < 0.55] if b > a else []
                since = written + i - began
                fade = min(1.0, (since - 20) / 10) if index in cards and since > 20 else 0
                state = (int(s * FPS), tuple(view.round(1)), round(fade, 1), quick, tuple(rings), index)
                if state != cache[0]:
                    frame = recording.read(s).copy()
                    for x, y, age in rings:
                        cv2.circle(frame, (x, y), int(14 + 34 * age), (0, 200, 255), max(2, int(7 * (1 - age))), cv2.LINE_AA)
                    left, top, width, height = view
                    if width < W - 2:
                        matrix = np.float32([[W / width, 0, -left * W / width], [0, H / height, -top * H / height]])
                        frame = cv2.warpAffine(frame, matrix, (W, H), flags=cv2.INTER_CUBIC)
                    if fade > 0:
                        produce.stamp(frame, cards[index], fade)
                    area = frame[40:124, W - 120:W - 36]
                    area[:] = (area * (1 - mark_alpha) + mark_colour * mark_alpha).astype(np.uint8)
                    cache = (state, frame.tobytes())
                    previous = frame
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
    subtitles = "".join(f"{i}\n{produce.stamp_time(a)} --> {produce.stamp_time(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(sorted(cues), 1))
    for spoken_form, written_form in (("R K Tech", "RK Tech"), ("N P M", "npm"), ("N P X", "npx"), ("V S Code", "VS Code"), ("Node dot J S", "Node.js"),
                                      ("T S C", "tsc"), ("dot T S", ".ts"), ("H T M L", "HTML"), ("u r l", "url"), ("U R L", "URL"), ("U I", "UI")):
        subtitles = subtitles.replace(spoken_form, written_form)
    (out / f"lesson{number:02d}.srt").write_text(subtitles, encoding="utf-8")
    slides.powerpoint(spec, out / f"lesson{number:02d}_slides.pptx")
    upload_sheet(number, spec, out, chapters)
    thumbnail(number, spec, out)
    print(f"done lesson {number}: {total / 60:.1f} minutes", flush=True)


def upload_sheet(number, spec, out, chapters):
    lines, last = [], -10
    for at, title in chapters:
        if not lines or at - last >= 10:
            lines.append(f"{int(at) // 60}:{int(at) % 60:02d} {title}")
            last = at
    commands = list(dict.fromkeys(s["command"] for s in spec["steps"] if s["do"] == "run"))
    setup = ["Uses the TypeScript setup shown in the first TypeScript video.", ""] if spec.get("ts") else []
    description = "\n".join([spec["about"], "", *setup, "CHAPTERS", *lines, "", "COMMANDS USED", *commands, "",
                             "Subscribe to RK Tech Learning for the next lesson.", "",
                             "Recorded on a Windows Server 2025 test machine. Playwright supports Windows 11 or later.", "#Playwright #TypeScript #AutomationTesting"])
    description = description.replace("<", "(").replace(">", ")")  # YouTube rejects angle brackets in descriptions
    tags = ", ".join(dict.fromkeys(t.strip() for t in (spec["tags"] + ", playwright course, automation testing, qa automation, sdet, rk tech learning").split(",")))
    while len(tags) > 500:
        tags = tags.rsplit(", ", 1)[0]
    description = description[:4900]
    assert len(spec["title"]) <= 100, len(spec["title"])
    (out / f"UPLOAD_LESSON{number:02d}.md").write_text("\n".join([
        f"# Lesson {number} upload sheet", "", f"**Video:** `lesson{number:02d}.mp4` | **Thumbnail:** `thumbnail.jpg` | **Subtitles:** `lesson{number:02d}.srt` | "
        f"**Slides:** `lesson{number:02d}_slides.pptx`", "", "**Title:**", "```", spec["title"], "```", "**Description:**", "```", description, "```",
        f"**Tags ({len(tags.split(','))}):**", "```", tags, "```", "",
        "Category: Education | Language: English | Not made for kids | Playlist: Playwright Automation with TypeScript"]), encoding="utf-8")


def thumbnail(number, spec, out):
    top, middle, third, small = spec["thumb"]
    canvas = Image.new("RGB", (1280, 720), NAVY)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([730, 120, 1240, 600], 24, fill=(8, 13, 24), outline=GREEN, width=5)
    rows = spec["thumb_code"]
    size = 40
    while max(draw.textlength(row, font=slides.font(size, "consolab.ttf")) for row in rows) > 450:
        size -= 2
    for i, row in enumerate(rows):
        draw.text((760, 360 - len(rows) * 29 + i * 58), row, font=slides.font(size, "consolab.ttf"), fill=(255, 209, 102) if i % 2 == 0 else "white")
    draw.rectangle([680, 0, 692, 720], fill=GREEN)
    for text, y, size, colour in ((top, 60, 100, "white"), (middle, 190, 100, GREEN), (third, 350, 70, "white"), (small, 450, 40, (160, 178, 200))):
        face = slides.font(size, "seguibl.ttf")
        while draw.textlength(text, font=face) > 610:
            size -= 2
            face = slides.font(size, "seguibl.ttf")
        draw.text((45, y), text, font=face, fill=colour)
    draw.rounded_rectangle([45, 570, 405, 665], 18, fill=GREEN)
    draw.text((225, 617), f"LESSON {number}", font=slides.font(52, "seguibl.ttf"), fill=NAVY, anchor="mm")
    canvas.save(out / "thumbnail.jpg", quality=93)


async def voices():
    for number in videos.VIDEOS:
        await voice.batch(texts(videos.build(number)))
        print("voice ready for lesson", number, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "voices":
        asyncio.run(voices())
    else:
        render(int(sys.argv[1]))
