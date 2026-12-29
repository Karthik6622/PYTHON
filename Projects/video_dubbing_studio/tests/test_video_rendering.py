from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
import pytest

from models.errors import MediaError, RenderError, TTSError, ValidationError
from models.job_models import JobProgress, Project
from models.schemas import MixSettings, OutputSettings, Segment, SegmentReport, VoiceSettings
from services.audio_mixer import AudioMixer
from services.audio_sync_service import AudioSyncService, VoiceTrack
from services.pipeline import Pipeline
from services.project_store import ProjectStore
from services.tts_service import FatalTTSError, MagpieTTSService, SegmentSynthesizer, split_for_speech
from services.video_audio_extractor import extract_original_audio, extract_stt_audio
from services.video_renderer import can_copy_video, render_video, validate_output
from services.voice_manager import list_voices, resolve_voice, voice_id
from tests.conftest import make_tone
from utils.audio_utils import pcm_to_wav_bytes, read_wav, wav_info
from utils.file_validator import detect_container, save_upload, validate_extension
from utils.video_utils import inspect_video, run_ffmpeg


# -- upload validation & metadata ------------------------------------------------------
def test_extension_validation():
    assert validate_extension("Clip.MOV") == ".mov"
    with pytest.raises(ValidationError):
        validate_extension("notes.txt")


def test_real_signature_is_required(tmp_path):
    with pytest.raises(ValidationError, match="not a real video"):
        save_upload(io.BytesIO(b"hello, I am text pretending to be a video" * 10), "fake.mp4", tmp_path, 10)
    assert not (tmp_path / "source.mp4").exists()


def test_size_limit_is_enforced_while_streaming(tmp_path):
    big = io.BytesIO(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (2 * 1024 * 1024))
    with pytest.raises(ValidationError, match="limit is 1 MB"):
        save_upload(big, "big.mp4", tmp_path, 1)


def test_container_signatures():
    assert detect_container(b"\x00\x00\x00\x20ftypisom") == "mp4/mov"
    assert detect_container(b"\x1a\x45\xdf\xa3....") == "matroska/webm"
    assert detect_container(b"RIFF\x00\x00\x00\x00AVI LIST") == "avi"


def test_metadata_extraction(test_video):
    info = inspect_video(test_video)
    assert (info.width, info.height) == (640, 360)
    assert info.duration == pytest.approx(12.0, abs=0.1)
    assert info.fps == pytest.approx(25.0)
    assert info.has_audio and info.video_codec == "h264"


def test_video_without_audio_is_handled(silent_video, tmp_path):
    info = inspect_video(silent_video)
    assert not info.has_audio
    assert extract_stt_audio(info, tmp_path / "a.wav") is None
    assert extract_original_audio(info, tmp_path / "b.wav") is None


def test_corrupted_video_is_rejected(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"garbage" * 500)
    with pytest.raises(MediaError):
        inspect_video(bad)


def test_audio_extraction_rates(test_video, tmp_path):
    info = inspect_video(test_video)
    assert wav_info(extract_stt_audio(info, tmp_path / "s.wav"))[:2] == (16000, 1)
    rate, channels, frames = wav_info(extract_original_audio(info, tmp_path / "o.wav", 48000))
    assert (rate, channels) == (48000, 2) and frames / rate == pytest.approx(12.0, abs=0.05)


# -- voices & TTS client -----------------------------------------------------------------
def test_voice_catalogue_matches_audiobook_integration():
    assert voice_id("en-US", "Aria") == "Magpie-Multilingual.EN-US.Aria"
    assert "Aria.Calm" in [v.name for v in list_voices("en-US")]
    assert "Aria.Calm" not in [v.name for v in list_voices("fr-FR")]
    assert resolve_voice("ja-JP", "Mia") == "Louise"  # unsupported voice falls back to the language's first voice


class _Response:
    def __init__(self, status: int, content: bytes = b"", body: dict | None = None) -> None:
        self.status_code, self.content, self._body = status, content, body or {}
        self.text = str(self._body)

    def json(self):
        return self._body


class _Session:
    """Records requests and replays scripted responses (tests the request format, retries and error handling offline)."""

    def __init__(self, responses: list[_Response]) -> None:
        self.responses, self.calls = list(responses), []

    def post(self, url, files=None, headers=None, timeout=None):
        self.calls.append({"url": url, "files": files, "headers": headers})
        return self.responses.pop(0)


def _wav(seconds: float, rate: int = 22050) -> bytes:
    return pcm_to_wav_bytes(b"\x10\x00" * int(seconds * rate), rate)


def test_tts_request_format_matches_existing_integration(settings):
    session = _Session([_Response(200, _wav(1.0))])
    audio = MagpieTTSService(settings, session=session, sleep=lambda s: None).synthesize("Hello world.", "en-US", "Jason")
    call = session.calls[0]
    assert call["url"].endswith("/v1/audio/synthesize")
    assert call["headers"]["Authorization"] == "Bearer nvapi-test-key-123456"
    assert call["files"]["voice"] == (None, "Magpie-Multilingual.EN-US.Jason")
    assert call["files"]["sample_rate_hz"] == (None, "22050")
    assert call["files"]["encoding"] == (None, "LINEAR_PCM")
    with wave.open(io.BytesIO(audio)) as reader:
        assert reader.getnframes() == 22050


def test_tts_retries_when_busy(settings):
    session = _Session([_Response(429), _Response(503), _Response(200, _wav(0.5))])
    service = MagpieTTSService(settings, session=session, sleep=lambda s: None)
    service._cool_down = lambda seconds: None
    assert len(service.synthesize("Retry me.", "en-US", "Aria")) > 1000
    assert len(session.calls) == 3


def test_tts_bad_key_is_fatal_and_never_leaks_the_key(settings):
    session = _Session([_Response(401, body={"detail": "bad key nvapi-test-key-123456"})])
    with pytest.raises(FatalTTSError) as info:
        MagpieTTSService(settings, session=session, sleep=lambda s: None).synthesize("Hi.", "en-US", "Aria")
    assert "nvapi-test-key" not in str(info.value)


def test_long_text_is_split_for_the_endpoint():
    chunks = split_for_speech("A sentence here. " * 60, 450)
    assert all(len(c) <= 450 for c in chunks) and len(chunks) > 1


def test_segments_are_cached_and_only_changed_text_is_regenerated(settings, tmp_path):
    session = _Session([_Response(200, _wav(1.0)), _Response(200, _wav(1.2)), _Response(200, _wav(0.8))])
    synth = SegmentSynthesizer(MagpieTTSService(settings, session=session, sleep=lambda s: None), tmp_path / "cache")
    segs = [Segment(1, 0, 2, text="First line."), Segment(2, 2, 4, text="Second line.")]
    reports, clips = synth.generate(segs, VoiceSettings())
    assert [r.status for r in reports] == ["completed", "completed"]
    assert {round(r.generated_audio_duration, 1) for r in reports} == {1.0, 1.2}
    segs[1].text = "Second line, edited."
    synth.generate(segs, VoiceSettings())
    assert len(session.calls) == 3  # only the edited sentence was sent again


def test_failed_segment_is_reported_not_hidden(settings, tmp_path):
    session = _Session([_Response(400, body={"detail": "invalid text"})])
    synth = SegmentSynthesizer(MagpieTTSService(settings, session=session, sleep=lambda s: None), tmp_path / "cache")
    reports, clips = synth.generate([Segment(1, 0, 2, text="Bad line.")], VoiceSettings())
    assert reports[0].status == "failed" and "rejected" in reports[0].error and not clips


# -- rendering -------------------------------------------------------------------------
def _voiceover_for(test_video: Path, tmp_path: Path, starts: list[float]):
    info = inspect_video(test_video)
    segs = [Segment(i + 1, s, s + 2.0, text=f"Line {i + 1}.") for i, s in enumerate(starts)]
    clips = {s.id: make_tone(tmp_path / f"r{s.id}.wav", 1.2, freq=600, amp=0.6) for s in segs}
    reports = [SegmentReport(s.id, s.text, "v", s.start, s.end) for s in segs]
    result = AudioSyncService(48000).build(segs, clips, reports, VoiceSettings(), Project().sync, info.duration, tmp_path / "w")
    original = extract_original_audio(info, tmp_path / "orig.wav")
    mixed = tmp_path / "mixed.wav"
    AudioMixer().mix(VoiceTrack(result.clips, 48000), result.total_samples, MixSettings(mode="duck"), mixed, original,
                     duck_windows=[(r.placed_start, r.placed_end) for r in result.reports])
    return info, mixed, result


def test_render_produces_valid_synchronized_mp4(test_video, tmp_path):
    starts = [1.0, 5.0, 9.0]  # one sentence per scene
    info, mixed, _ = _voiceover_for(test_video, tmp_path, starts)
    out = render_video(info, mixed, tmp_path / "out.mp4", OutputSettings(), normalize=False)
    check = validate_output(out, info.duration)
    assert check["video_codec"] == "h264" and check["audio_codec"] == "aac" and check["audio_rate"] == 48000
    assert (check["width"], check["height"]) == (640, 360)
    assert check["fps"] == pytest.approx(25.0)
    assert check["duration"] == pytest.approx(12.0, abs=0.1)
    assert check["peak_db"] is not None and check["peak_db"] <= 0.0
    # Measure the rendered file itself: the 600 Hz "speech" must start at the intended timestamps.
    # High-pass filtering removes the 220/330 Hz music bed, leaving only the voice tone.
    filtered = tmp_path / "hp.wav"
    run_ffmpeg(["-i", str(out), "-af", "highpass=f=500,highpass=f=500,highpass=f=500", "-ac", "1", "-ar", "48000", str(filtered)])
    audio = np.abs(read_wav(filtered)[0][:, 0])
    onsets = [np.argmax(audio[int((s - 0.4) * 48000):] > 0.2) / 48000 - 0.4 for s in starts]
    assert all(abs(o) <= 0.01 for o in onsets), onsets


def test_h264_video_is_stream_copied(test_video):
    assert can_copy_video(inspect_video(test_video))


def test_extend_video_holds_last_frame(test_video, tmp_path):
    info, mixed, _ = _voiceover_for(test_video, tmp_path, [1.0])
    out = render_video(info, mixed, tmp_path / "ext.mp4", OutputSettings(preset="ultrafast"), normalize=False, extra_seconds=1.5)
    assert validate_output(out, info.duration + 1.5)["duration"] == pytest.approx(13.5, abs=0.15)


def test_validation_rejects_broken_output(tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"\x00" * 4096)
    with pytest.raises(RenderError):
        validate_output(broken, 5.0)


def test_end_to_end_pipeline_with_real_media(settings, test_video, tmp_path):
    """Everything except the remote AI calls: ingest -> cached voice clips -> sync -> mix -> render -> validation."""
    store = ProjectStore(settings)
    project = store.create()
    with open(test_video, "rb") as handle:
        source = save_upload(handle, "My Demo.mp4", project.root, 100)
    pipe = Pipeline(settings, store)
    progress = JobProgress()
    pipe.ingest(project, source, progress, original_name="My Demo.mp4")
    project.segments = [Segment(1, 0.5, 3.5, text="Welcome to the demo."), Segment(2, 4.5, 7.5, text="Here is the second scene.")]
    for seg in project.segments:  # place clips where the TTS cache would put them
        from services.tts_service import segment_clip_path

        make_tone(segment_clip_path(project.tts_dir, "en-US", "Aria", seg.text, 22050), 2.0)
    pipe.synchronize_and_render(project, progress)
    assert Path(project.final_video).name == "My_Demo_dubbed.mp4"
    assert project.validation["valid"] and project.validation["sync_check"]["max_offset_ms"] <= 30
    assert Path(project.voiceover_wav).exists()
    assert all(s.status == "done" for s in progress.snapshot() if s.name not in ("Analyzing video with Nemotron", "Generating transcript", "Preparing transcript", "Generating AI voiceover"))
    reloaded = store.load(project.id)
    assert reloaded.final_video == project.final_video and len(reloaded.segments) == 2


def test_pipeline_refuses_invalid_transcript(settings, tmp_path, test_video):
    store = ProjectStore(settings)
    project = store.create()
    project.video = inspect_video(test_video)
    project.segments = [Segment(1, 5.0, 4.0, text="Backwards.")]
    with pytest.raises(ValidationError, match="Fix the transcript"):
        Pipeline(settings, store).generate_voiceover(project, JobProgress())


def test_ffmpeg_errors_are_reported(tmp_path):
    with pytest.raises(MediaError, match="FFmpeg failed"):
        run_ffmpeg(["-i", str(tmp_path / "missing.mp4"), str(tmp_path / "x.wav")])


def test_tts_error_hierarchy_is_user_safe():
    assert issubclass(FatalTTSError, TTSError)
