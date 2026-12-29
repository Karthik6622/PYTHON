"""Time helpers and transcript timestamp validation."""

from __future__ import annotations

import re

from models.errors import ValidationError
from models.schemas import Segment

MIN_SEGMENT_SECONDS = 0.2


def seconds_to_samples(seconds: float, rate: int) -> int:
    return int(round(seconds * rate))


def samples_to_seconds(samples: int, rate: int) -> float:
    return samples / rate


def format_clock(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def format_srt_time(seconds: float) -> str:
    total_ms = int(round(max(0.0, seconds) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


_CLOCK_RE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:[.,]\d+)?)$")


def parse_time(value) -> float:
    """Accepts seconds (12.5, '12.5') or clock text ('01:02.5', '00:01:02,500')."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        return float(text.replace(",", "."))
    except ValueError:
        pass
    match = _CLOCK_RE.match(text)
    if not match:
        raise ValidationError(f"'{value}' is not a valid time. Use seconds (12.5) or mm:ss.")
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds.replace(",", "."))


def validate_segments(segments: list[Segment], duration: float | None = None) -> list[str]:
    """Return human-readable problems. An empty list means the timeline is usable."""
    problems: list[str] = []
    previous_end = 0.0
    for index, seg in enumerate(segments, start=1):
        label = f"Segment {seg.id}"
        if not seg.text.strip():
            problems.append(f"{label} has no text.")
        if seg.start < 0:
            problems.append(f"{label} starts before 0 seconds.")
        if seg.end - seg.start < MIN_SEGMENT_SECONDS:
            problems.append(f"{label} must last at least {MIN_SEGMENT_SECONDS}s (start {seg.start:.2f}, end {seg.end:.2f}).")
        if duration is not None and seg.end > duration + 0.05:
            problems.append(f"{label} ends at {seg.end:.2f}s, after the video ends ({duration:.2f}s).")
        if index > 1 and seg.start < previous_end - 0.001:
            problems.append(f"{label} starts at {seg.start:.2f}s, before the previous segment ends ({previous_end:.2f}s).")
        previous_end = max(previous_end, seg.end)
    ids = [s.id for s in segments]
    if len(ids) != len(set(ids)):
        problems.append("Segment IDs must be unique.")
    return problems


def normalize_segments(segments: list[Segment], duration: float | None = None) -> list[Segment]:
    """Sort, renumber, clamp to the video and remove tiny overlaps (the later segment moves, text never changes)."""
    cleaned = [s for s in segments if s.text.strip()]
    cleaned.sort(key=lambda s: (s.start, s.end))
    previous_end = 0.0
    for new_id, seg in enumerate(cleaned, start=1):
        seg.id = new_id
        seg.text = " ".join(seg.text.split())
        seg.start = max(0.0, seg.start, previous_end if seg.start < previous_end else seg.start)
        if duration is not None:
            seg.start = min(seg.start, max(0.0, duration - MIN_SEGMENT_SECONDS))
            seg.end = min(seg.end, duration)
        seg.end = max(seg.end, seg.start + MIN_SEGMENT_SECONDS)
        previous_end = seg.end
    return cleaned
