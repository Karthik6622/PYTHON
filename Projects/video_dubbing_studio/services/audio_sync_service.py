"""Timestamp-based synchronisation engine (the heart of the app).

Generated speech is never concatenated. Every segment is placed on a sample-accurate timeline at its original start time.
If a sentence is longer than its original slot the engine, in this order:

1. speeds it up (pitch-preserving) within a configurable quality limit,
2. lets it run into the silence before the next sentence (no overlap, nothing cut),
3. in ``natural`` mode, moves the following sentences later; in ``strict`` mode, speeds up further (higher limit) and, if even that
   is not enough, keeps the original start times and reports the overlap.

Speech is never truncated. Anything that could not be done perfectly is reported in ``SyncResult.warnings``.
"""

from __future__ import annotations

import logging
import wave
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from models.errors import SyncError
from models.schemas import Segment, SegmentReport, SyncSettings, VoiceSettings
from utils.audio_utils import process_clip, read_wav_block, wav_info
from utils.timestamp_utils import seconds_to_samples

LOGGER = logging.getLogger("dubbing.sync")
MIN_USEFUL_BUDGET = 0.15  # seconds; a slot shorter than this cannot be fitted by speeding up


@dataclass
class PlacedClip:
    segment_id: int
    start_sample: int
    n_samples: int
    path: Path

    @property
    def end_sample(self) -> int:
        return self.start_sample + self.n_samples


@dataclass
class SyncResult:
    clips: list[PlacedClip]
    reports: list[SegmentReport]
    warnings: list[str]
    rate: int
    total_samples: int
    overflow_seconds: float = 0.0
    shifted: int = 0
    sped_up: int = 0

    @property
    def status(self) -> str:
        if self.overflow_seconds > 0.01 or any(r.sync_status == "overlapped" for r in self.reports):
            return "Needs attention"
        return "Synchronized with warnings" if self.warnings else "Synchronized"


class AudioSyncService:
    def __init__(self, rate: int = 48000) -> None:
        self.rate = rate

    def build(
        self, segments: list[Segment], raw_clips: dict[int, Path], reports: list[SegmentReport], voice: VoiceSettings,
        sync: SyncSettings, video_duration: float, work_dir: Path,
        progress: Callable[[float, str], None] | None = None, cancel=None,
    ) -> SyncResult:
        progress = progress or (lambda fraction, message: None)
        rate = self.rate
        work_dir.mkdir(parents=True, exist_ok=True)
        total = seconds_to_samples(video_duration, rate)
        ordered = sorted(segments, key=lambda s: (s.start, s.end))
        missing = [s.id for s in ordered if s.id not in raw_clips]
        if missing:
            raise SyncError(f"Voiceover is missing for segment(s) {', '.join(map(str, missing))}. Generate them first so no dialogue is lost.")
        by_id = {r.segment_id: r for r in reports}
        gap = seconds_to_samples(sync.min_gap, rate)
        max_factor = sync.max_speedup if sync.mode == "natural" else sync.strict_max_speedup
        warnings: list[str] = []
        placed: list[PlacedClip] = []
        cursor = 0
        shifted = sped = 0

        for index, seg in enumerate(ordered):
            if cancel:
                cancel.check()
            report = by_id.get(seg.id) or SegmentReport(seg.id, seg.text, "", seg.start, seg.end)
            report.target_start, report.target_end = seg.start, seg.end
            report.warnings = []
            raw_rate, _, raw_frames = wav_info(raw_clips[seg.id])
            n = int(round(raw_frames / raw_rate * rate / voice.speed))  # length at the chosen speaking speed
            target_s, target_e = seconds_to_samples(seg.start, rate), seconds_to_samples(seg.end, rate)
            next_start = seconds_to_samples(ordered[index + 1].start, rate) if index + 1 < len(ordered) else total
            desired = max(target_s, cursor) if sync.mode == "natural" else target_s
            ideal = target_e - desired
            extended = next_start - gap - desired

            factor, status = 1.0, "on_time"
            if n > ideal:
                if ideal >= MIN_USEFUL_BUDGET * rate and n / ideal <= max_factor:
                    factor, status = n / ideal, "sped_up"
                elif n <= extended:
                    status = "extended"
                else:
                    factor = min(max_factor, n / extended) if extended > 0 else max_factor
                    status = "extended" if n / factor <= extended else ("delayed" if sync.mode == "natural" else "overlapped")
            if factor < 1.01:
                factor = 1.0
            tempo = voice.speed * factor
            clip_path = work_dir / f"clip_{seg.id}.wav"
            n_final = process_clip(raw_clips[seg.id], clip_path, rate, tempo)
            if factor > 1.0:
                sped += 1
            placed_clip = PlacedClip(seg.id, desired, n_final, clip_path)

            if status in ("delayed", "overlapped") and desired + n_final <= next_start - gap:
                status = "extended"  # the measured length turned out to fit after all
            report.speed_factor = round(tempo, 3)
            report.placed_start, report.placed_end = desired / rate, placed_clip.end_sample / rate
            report.sync_status = status
            if factor > 1.15:
                report.warnings.append(f"Sped up x{factor:.2f} to fit its slot; it may sound fast.")
            if desired - target_s > 0.25 * rate:
                shifted += 1
                report.warnings.append(f"Starts {(desired - target_s) / rate:.2f}s later than in the original video.")
            if status == "delayed":
                report.warnings.append(f"Runs {(placed_clip.end_sample - next_start + gap) / rate:.2f}s past its slot; following dialogue is moved later.")
            if status == "overlapped":
                report.warnings.append(f"Still {(placed_clip.end_sample - next_start + gap) / rate:.2f}s too long at the maximum speed; it overlaps the next sentence.")
            warnings.extend(f"Segment {seg.id}: {w}" for w in report.warnings)
            report.status = "completed"
            by_id[seg.id] = report
            placed.append(placed_clip)
            cursor = max(cursor, placed_clip.end_sample + gap) if sync.mode == "natural" else max(cursor, placed_clip.end_sample)
            progress((index + 1) / len(ordered), f"Placed {index + 1} of {len(ordered)} segments")

        end = max((c.end_sample for c in placed), default=0)
        overflow = max(0, end - total) / rate
        if overflow > 0.01:
            warnings.append(f"The voiceover ends {overflow:.2f}s after the video ends. Extend the video or shorten the last sentence, otherwise it would be cut.")
        return SyncResult(placed, [by_id[s.id] for s in ordered if s.id in by_id], warnings, rate, total, overflow, shifted, sped)


class VoiceTrack:
    """Reads the placed clips block by block, so a one-hour video never needs one giant array in memory."""

    def __init__(self, clips: list[PlacedClip], rate: int, cache_size: int = 6) -> None:
        self.clips = sorted(clips, key=lambda c: c.start_sample)
        self.rate = rate
        self._cache: "OrderedDict[int, np.ndarray]" = OrderedDict()
        self._cache_size = cache_size

    def _load(self, clip: PlacedClip) -> np.ndarray:
        if clip.segment_id in self._cache:
            self._cache.move_to_end(clip.segment_id)
            return self._cache[clip.segment_id]
        with wave.open(str(clip.path), "rb") as reader:
            data = read_wav_block(reader, reader.getnframes())[:, 0]
        self._cache[clip.segment_id] = data
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return data

    def block(self, offset: int, length: int) -> np.ndarray:
        out = np.zeros(length, dtype=np.float32)
        end = offset + length
        for clip in self.clips:
            if clip.start_sample >= end:
                break
            if clip.end_sample <= offset:
                continue
            data = self._load(clip)
            a, b = max(offset, clip.start_sample), min(end, clip.end_sample)
            out[a - offset : b - offset] += data[a - clip.start_sample : b - clip.start_sample]
        return out

    def length(self) -> int:
        return max((c.end_sample for c in self.clips), default=0)
