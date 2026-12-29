"""Turn recognised speech into clean, sentence-level transcript segments, and export them."""

from __future__ import annotations

import json
import re

from models.schemas import Segment, Word
from services.transcription_service import RawSegment
from utils.timestamp_utils import format_srt_time, normalize_segments

_SENTENCE_END = re.compile(r"[.!?…]+[\"'”’)\]]*$")
_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc", "e.g", "i.e", "inc", "ltd", "st", "no", "fig", "approx"}
_INITIAL = re.compile(r"^[A-Z]\.$")


def _ends_sentence(token: str) -> bool:
    if not _SENTENCE_END.search(token):
        return False
    bare = token.rstrip(".!?…\"'”’)]").lower()
    if token.endswith(".") and (bare in _ABBREVIATIONS or _INITIAL.match(token)):
        return False
    return True


def split_sentences(tokens: list[str]) -> list[tuple[int, int]]:
    spans, start = [], 0
    for index, token in enumerate(tokens):
        if _ends_sentence(token):
            spans.append((start, index + 1))
            start = index + 1
    if start < len(tokens):
        spans.append((start, len(tokens)))
    return spans


def _split_long(tokens: list[str], a: int, b: int, max_words: int) -> list[tuple[int, int]]:
    """Cut an over-long sentence at the comma/semicolon nearest its middle (or at the middle word)."""
    if b - a <= max_words:
        return [(a, b)]
    middle = (a + b) // 2
    candidates = [i + 1 for i in range(a + 3, b - 3) if tokens[i].endswith((",", ";", ":", "—", "-"))]
    cut = min(candidates, key=lambda i: abs(i - middle)) if candidates else middle
    return _split_long(tokens, a, cut, max_words) + _split_long(tokens, cut, b, max_words)


def build_segments(raw: list[RawSegment], max_words: int = 40, max_seconds: float = 12.0, merge_gap: float = 0.5, min_words: int = 3, speaker: str = "speaker_1", duration: float | None = None) -> list[Segment]:
    pieces: list[Segment] = []
    for item in raw:
        tokens = item.text.split()
        if not tokens:
            continue
        total = len(tokens)
        words = item.words

        def timing(a: int, b: int) -> tuple[float, float, list[Word]]:
            if words:
                count = len(words)
                wa = min(int(a * count / total), count - 1)
                wb = max(wa + 1, min(int(round(b * count / total)), count))
                return words[wa].start, words[wb - 1].end, words[wa:wb]
            span = item.end - item.start
            return item.start + span * a / total, item.start + span * b / total, []

        for a, b in split_sentences(tokens):
            for sa, sb in _split_long(tokens, a, b, max_words):
                start, end, chosen = timing(sa, sb)
                if end - start > max_seconds and sb - sa > 8:  # a very slow stretch: halve it once more
                    middle = (sa + sb) // 2
                    for ra, rb in ((sa, middle), (middle, sb)):
                        s2, e2, w2 = timing(ra, rb)
                        pieces.append(Segment(0, s2, e2, speaker, " ".join(tokens[ra:rb]), w2))
                else:
                    pieces.append(Segment(0, start, end, speaker, " ".join(tokens[sa:sb]), chosen))

    merged: list[Segment] = []
    for seg in pieces:
        if merged and len(seg.text.split()) < min_words and seg.start - merged[-1].end < merge_gap and seg.end - merged[-1].start <= max_seconds:
            prev = merged[-1]
            prev.text = f"{prev.text} {seg.text}"
            prev.end = max(prev.end, seg.end)
            prev.words = prev.words + seg.words
        else:
            merged.append(seg)
    return normalize_segments(merged, duration)


# -- exports -------------------------------------------------------------------
def _speaker_prefix(seg: Segment, multi: bool) -> str:
    return f"[{seg.speaker}] " if multi else ""


def to_txt(segments: list[Segment]) -> str:
    multi = len({s.speaker for s in segments}) > 1
    return "\n".join(f"{_speaker_prefix(s, multi)}{s.text}" for s in segments) + "\n"


def to_srt(segments: list[Segment]) -> str:
    multi = len({s.speaker for s in segments}) > 1
    blocks = []
    for index, seg in enumerate(segments, start=1):
        blocks.append(f"{index}\n{format_srt_time(seg.start)} --> {format_srt_time(seg.end)}\n{_speaker_prefix(seg, multi)}{seg.text}\n")
    return "\n".join(blocks)


def to_json(segments: list[Segment], include_words: bool = False) -> str:
    return json.dumps({"segments": [s.to_dict(with_words=include_words) for s in segments]}, indent=2, ensure_ascii=False)


def segments_from_json(text: str) -> list[Segment]:
    return [Segment.from_dict(item) for item in json.loads(text).get("segments", [])]
