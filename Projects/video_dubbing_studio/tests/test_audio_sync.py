from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from models.errors import SyncError
from models.schemas import MixSettings, Segment, SegmentReport, SyncSettings, VoiceSettings
from services.audio_mixer import AudioMixer, duck_envelope, merge_windows
from services.audio_sync_service import AudioSyncService, VoiceTrack
from services.video_renderer import measure_speech_onsets
from tests.conftest import make_tone
from utils.audio_utils import read_wav, soft_limit, wav_duration

RATE = 48000


def _setup(tmp_path: Path, spec: list[tuple[float, float, float]], speakers: list[str] | None = None):
    """spec: (start, end, generated speech seconds) per segment."""
    segs, clips, reports = [], {}, []
    for i, (start, end, length) in enumerate(spec, start=1):
        segs.append(Segment(i, start, end, (speakers or ["speaker_1"] * len(spec))[i - 1], f"Sentence {i}."))
        clips[i] = make_tone(tmp_path / f"raw_{i}.wav", length, freq=300 + 50 * i)
        reports.append(SegmentReport(i, f"Sentence {i}.", "v", start, end, length, status="completed"))
    return segs, clips, reports


def _build(tmp_path, spec, mode="natural", duration=20.0, speed=1.0, speakers=None):
    segs, clips, reports = _setup(tmp_path, spec, speakers)
    sync = SyncSettings(mode=mode, max_speedup=1.25, strict_max_speedup=1.6, min_gap=0.08)
    return AudioSyncService(RATE).build(segs, clips, reports, VoiceSettings(speed=speed), sync, duration, tmp_path / "work")


def test_short_speech_starts_exactly_on_its_timestamp(tmp_path):
    result = _build(tmp_path, [(1.0, 4.0, 2.0), (6.5, 9.0, 1.5)])
    assert [c.start_sample for c in result.clips] == [48000, 312000]  # sample-exact
    assert [r.sync_status for r in result.reports] == ["on_time", "on_time"]
    assert result.reports[0].placed_end == pytest.approx(3.0, abs=0.01)
    assert result.warnings == []


def test_slightly_long_speech_is_sped_up_within_limit_and_never_truncated(tmp_path):
    result = _build(tmp_path, [(0.0, 2.0, 2.4), (2.0, 4.0, 1.0)])
    first = result.reports[0]
    assert first.sync_status == "sped_up"
    assert first.speed_factor == pytest.approx(1.2, abs=0.01)
    assert result.clips[0].n_samples / RATE == pytest.approx(2.0, abs=0.05)  # whole sentence, just faster
    assert result.clips[0].end_sample <= result.clips[1].start_sample


def test_long_speech_uses_following_silence_instead_of_speeding_up(tmp_path):
    result = _build(tmp_path, [(0.0, 1.0, 3.0), (6.0, 8.0, 1.0)])
    assert result.reports[0].sync_status == "extended"
    assert result.reports[0].speed_factor == 1.0
    assert result.clips[0].n_samples / RATE == pytest.approx(3.0, abs=0.01)


def test_natural_mode_moves_next_sentence_instead_of_overlapping(tmp_path):
    result = _build(tmp_path, [(0.0, 1.0, 4.0), (1.0, 2.0, 1.0), (10.0, 11.0, 0.5)])
    first, second, third = result.clips
    assert first.n_samples / RATE >= 4.0 / 1.25 - 0.02  # never faster than the natural limit
    assert second.start_sample >= first.end_sample  # no overlap
    assert result.reports[0].sync_status == "delayed"
    assert third.start_sample == 10 * RATE  # later sentences are back on time once there is room
    assert any("later than in the original" in w for w in result.warnings)


def test_strict_mode_keeps_start_times_and_reports_overlap(tmp_path):
    result = _build(tmp_path, [(0.0, 1.0, 4.0), (1.0, 2.0, 1.0)], mode="strict")
    assert result.clips[1].start_sample == 1 * RATE
    assert result.reports[0].sync_status == "overlapped"
    assert result.status == "Needs attention"
    assert result.clips[0].n_samples / RATE == pytest.approx(4.0 / 1.6, abs=0.03)  # sped up to the strict limit, not cut


def test_missing_clip_is_refused_rather_than_silently_dropped(tmp_path):
    segs, clips, reports = _setup(tmp_path, [(0.0, 1.0, 0.5), (2.0, 3.0, 0.5)])
    del clips[2]
    with pytest.raises(SyncError, match="missing"):
        AudioSyncService(RATE).build(segs, clips, reports, VoiceSettings(), SyncSettings(), 5.0, tmp_path / "w")


def test_overflow_past_video_end_is_reported(tmp_path):
    result = _build(tmp_path, [(4.0, 4.8, 3.0)], duration=5.0)
    assert result.overflow_seconds > 1.0
    assert any("after the video ends" in w for w in result.warnings)


def test_speaking_speed_setting_shortens_clips(tmp_path):
    result = _build(tmp_path, [(0.0, 5.0, 2.0)], speed=1.25)
    assert result.clips[0].n_samples / RATE == pytest.approx(1.6, abs=0.02)


def test_multiple_speakers_are_placed_independently_and_measured_onsets_match(tmp_path):
    spec = [(0.5, 2.0, 1.2), (2.5, 4.0, 1.0), (5.0, 7.0, 1.5)]
    result = _build(tmp_path, spec, duration=8.0, speakers=["speaker_1", "speaker_2", "speaker_1"])
    track = VoiceTrack(result.clips, RATE)
    audio = track.block(0, result.total_samples)
    offsets = measure_speech_onsets(audio, [s for s, _, _ in spec], rate=RATE)
    assert all(o is not None and abs(o) <= 0.02 for o in offsets), offsets


def test_voice_track_blocks_equal_one_big_read(tmp_path):
    result = _build(tmp_path, [(0.3, 2.0, 1.0), (2.2, 4.0, 1.4)], duration=5.0)
    track = VoiceTrack(result.clips, RATE)
    whole = track.block(0, result.total_samples)
    pieces = np.concatenate([track.block(o, min(7000, result.total_samples - o)) for o in range(0, result.total_samples, 7000)])
    assert np.allclose(whole, pieces)


def _original(tmp_path: Path, seconds: float, amp: float = 0.4) -> Path:
    t = np.arange(int(seconds * RATE)) / RATE
    music = (amp * np.sin(2 * np.pi * 110 * t)).astype(np.float32)
    from utils.audio_utils import write_wav

    return write_wav(tmp_path / "orig.wav", np.stack([music, music], axis=1), RATE)


def test_ducking_lowers_background_only_while_ai_speaks(tmp_path):
    result = _build(tmp_path, [(2.0, 4.0, 1.5)], duration=8.0)
    out = tmp_path / "mix.wav"
    AudioMixer(RATE).mix(VoiceTrack(result.clips, RATE), result.total_samples, MixSettings(mode="duck", voice_volume=0.0, duck_db=-18),
                         out, _original(tmp_path, 8.0), duck_windows=[(2.0, 3.5)])
    data, _ = read_wav(out)
    before = np.abs(data[int(0.5 * RATE): int(1.5 * RATE)]).max()
    during = np.abs(data[int(2.5 * RATE): int(3.0 * RATE)]).max()
    after = np.abs(data[int(5.0 * RATE): int(6.0 * RATE)]).max()
    assert during < before * 0.2  # about -18 dB
    assert after == pytest.approx(before, rel=0.05)  # music comes back


def test_mute_mode_contains_only_voice(tmp_path):
    result = _build(tmp_path, [(1.0, 3.0, 1.0)], duration=4.0)
    out = tmp_path / "mix.wav"
    AudioMixer(RATE).mix(VoiceTrack(result.clips, RATE), result.total_samples, MixSettings(mode="mute"), out, _original(tmp_path, 4.0))
    data, _ = read_wav(out)
    assert np.abs(data[: int(0.9 * RATE)]).max() < 1e-3  # no original music before the voice
    assert np.abs(data[int(1.2 * RATE): int(1.8 * RATE)]).max() > 0.3


def test_mix_never_clips(tmp_path):
    result = _build(tmp_path, [(0.0, 3.0, 2.5)], duration=3.0)
    out = tmp_path / "mix.wav"
    report = AudioMixer(RATE).mix(VoiceTrack(result.clips, RATE), result.total_samples, MixSettings(mode="mix", voice_volume=2.0, original_volume=2.0),
                                  out, _original(tmp_path, 3.0, amp=0.9))
    data, _ = read_wav(out)
    assert np.abs(data).max() < 1.0
    assert report.limited


def test_mixed_length_matches_video_exactly(tmp_path):
    result = _build(tmp_path, [(0.5, 1.5, 0.5)], duration=7.3)
    out = tmp_path / "mix.wav"
    AudioMixer(RATE).mix(VoiceTrack(result.clips, RATE), result.total_samples, MixSettings(mode="duck"), out, _original(tmp_path, 7.3), duck_windows=[(0.5, 1.0)])
    assert wav_duration(out) == pytest.approx(7.3, abs=1 / RATE)


def test_envelope_and_window_helpers():
    assert merge_windows([(0, 1), (1.2, 2), (5, 6)]) == [(0, 2), (5, 6)]
    env = duck_envelope(0, 1000, [(400, 600)], 0.1, 50)
    assert env[0] == 1.0 and env[500] == pytest.approx(0.1) and 0.1 < env[370] < 1.0
    assert np.abs(soft_limit(np.array([2.0, -3.0, 0.5], dtype=np.float32))).max() < 1.0
