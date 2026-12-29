from __future__ import annotations

import pytest

from models.errors import ValidationError
from models.schemas import Segment
from utils.timestamp_utils import format_clock, format_srt_time, normalize_segments, parse_time, seconds_to_samples, validate_segments


def test_srt_time_format():
    assert format_srt_time(0) == "00:00:00,000"
    assert format_srt_time(3661.5) == "01:01:01,500"
    assert format_srt_time(59.9996) == "00:01:00,000"


def test_clock_format():
    assert format_clock(75) == "01:15"
    assert format_clock(3725) == "01:02:05"


@pytest.mark.parametrize("value,expected", [(12.5, 12.5), ("12.5", 12.5), ("01:02.5", 62.5), ("00:01:02,500", 62.5), ("1:05", 65.0)])
def test_parse_time(value, expected):
    assert parse_time(value) == pytest.approx(expected)


def test_parse_time_rejects_garbage():
    with pytest.raises(ValidationError):
        parse_time("soon")


def test_sample_conversion_is_rounded_not_truncated():
    assert seconds_to_samples(1.0, 48000) == 48000
    assert seconds_to_samples(0.0000104, 48000) == 0
    assert seconds_to_samples(0.9999896, 48000) == 48000


def test_validate_segments_detects_every_problem():
    segs = [
        Segment(1, 0.0, 2.0, text="ok"),
        Segment(2, 1.5, 3.0, text="overlaps previous"),
        Segment(3, 3.0, 3.05, text="too short"),
        Segment(4, 4.0, 20.0, text="past the end"),
        Segment(5, 5.0, 6.0, text="   "),
    ]
    problems = " ".join(validate_segments(segs, duration=10.0))
    assert "before the previous segment ends" in problems
    assert "at least" in problems
    assert "after the video ends" in problems
    assert "no text" in problems


def test_validate_segments_accepts_clean_timeline():
    segs = [Segment(1, 0.0, 2.0, text="a"), Segment(2, 2.0, 4.0, text="b")]
    assert validate_segments(segs, duration=5.0) == []


def test_normalize_sorts_renumbers_and_fixes_overlap_without_changing_text():
    segs = [Segment(9, 5.0, 7.0, text="second  sentence"), Segment(4, 0.0, 6.0, text="first"), Segment(3, 1.0, 1.1, text="")]
    out = normalize_segments(segs, duration=8.0)
    assert [s.id for s in out] == [1, 2]
    assert [s.text for s in out] == ["first", "second sentence"]
    assert out[1].start >= out[0].end
    assert validate_segments(out, 8.0) == []
