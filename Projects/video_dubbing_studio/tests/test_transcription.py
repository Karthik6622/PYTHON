from __future__ import annotations

import json

import pytest

from models.schemas import Segment, Word
from services import transcript_processor as tp
from services.nemotron_video_service import NemotronVideoService, _extract_json
from services.transcription_service import RawSegment, TranscriptionService, available_provider, find_cut_points
from models.errors import TranscriptionError
from tests.conftest import make_tone


def _words(text: str, start: float, step: float = 0.4) -> list[Word]:
    return [Word(start + i * step, start + i * step + step * 0.9, w) for i, w in enumerate(text.split())]


def test_build_segments_splits_sentences_with_word_timestamps():
    text = "Welcome to this demonstration. Today we are exploring artificial intelligence."
    raw = [RawSegment(0.0, 4.4, text, _words(text, 0.0))]
    segs = tp.build_segments(raw, duration=10)
    assert [s.text for s in segs] == ["Welcome to this demonstration.", "Today we are exploring artificial intelligence."]
    assert segs[0].start == pytest.approx(0.0)
    assert segs[0].end == pytest.approx(1.56)  # end of "demonstration."
    assert segs[1].start == pytest.approx(1.6)  # start of "Today"
    assert segs[1].words[0].text == "Today"


def test_abbreviations_do_not_split_sentences():
    tokens = "Dr. Smith met Mr. Jones at 5 p.m. today. Then they left.".split()
    sentences = [" ".join(tokens[a:b]) for a, b in tp.split_sentences(tokens)]
    assert sentences[0].startswith("Dr. Smith met Mr. Jones")
    assert sentences[-1] == "Then they left."


def test_long_sentences_are_split_at_commas_and_no_words_are_lost():
    text = " ".join(f"word{i}," if i == 24 else f"word{i}" for i in range(50)) + "."
    raw = [RawSegment(0.0, 20.0, text, _words(text, 0.0))]
    segs = tp.build_segments(raw, max_words=30, duration=30)
    assert len(segs) >= 2
    assert " ".join(s.text for s in segs) == text


def test_short_fragment_is_merged_into_previous_sentence():
    raw = [RawSegment(0.0, 2.0, "This is the first sentence.", _words("This is the first sentence.", 0.0)),
           RawSegment(2.1, 2.5, "Right.", [Word(2.1, 2.5, "Right.")])]
    segs = tp.build_segments(raw, duration=5)
    assert len(segs) == 1 and segs[0].text.endswith("Right.") and segs[0].end == pytest.approx(2.5)


def test_exports_srt_txt_json_round_trip():
    segs = [Segment(1, 0.0, 4.2, "speaker_1", "Welcome."), Segment(2, 4.2, 8.7, "speaker_2", "Hello.")]
    srt = tp.to_srt(segs)
    assert "1\n00:00:00,000 --> 00:00:04,200\n[speaker_1] Welcome." in srt
    assert tp.to_txt(segs) == "[speaker_1] Welcome.\n[speaker_2] Hello.\n"
    back = tp.segments_from_json(tp.to_json(segs))
    assert [(s.id, s.start, s.end, s.speaker, s.text) for s in back] == [(s.id, s.start, s.end, s.speaker, s.text) for s in segs]


def test_groq_parser_drops_hallucinated_silence_and_applies_offset():
    data = {
        "segments": [
            {"start": 0.0, "end": 2.0, "text": " Hello there.", "no_speech_prob": 0.01, "avg_logprob": -0.2},
            {"start": 2.0, "end": 5.0, "text": " Thank you.", "no_speech_prob": 0.9, "avg_logprob": -1.5},
        ],
        "words": [{"start": 0.1, "end": 0.5, "word": "Hello"}, {"start": 0.6, "end": 1.0, "word": "there."}],
    }
    segs = TranscriptionService._parse_groq(data, offset=100.0)
    assert len(segs) == 1
    assert segs[0].text == "Hello there." and segs[0].start == 100.0
    assert segs[0].words[0].start == pytest.approx(100.1)


def test_no_engine_configured_gives_actionable_error(settings, monkeypatch, tmp_path):
    monkeypatch.setattr("services.transcription_service.available_provider", lambda s: "")
    with pytest.raises(TranscriptionError, match="GROQ_API_KEY"):
        TranscriptionService(settings).transcribe(tmp_path / "x.wav", 1.0)


def test_cut_points_fall_in_silence(tmp_path):
    import numpy as np
    from utils.audio_utils import write_wav

    rate = 16000
    audio = np.full(rate * 30, 0.3, dtype=np.float32)
    audio[int(rate * 9.0): int(rate * 9.6)] = 0.0  # the only quiet moment near the 10 s target
    path = write_wav(tmp_path / "a.wav", audio, rate)
    cuts = find_cut_points(path, chunk_seconds=10)
    assert 9.0 <= cuts[1] <= 9.6
    assert cuts[-1] == pytest.approx(30.0)


def test_extract_json_handles_think_blocks_and_fences():
    text = "<think>reasoning</think>```json\n{\"summary\": \"ok\", \"scenes\": []}\n```"
    assert _extract_json(text) == {"summary": "ok", "scenes": []}


def test_frame_plan_respects_chunk_limits(settings):
    service = NemotronVideoService(settings)
    chunks = service.plan_frames(150.0, [3.0, 30.0, 31.0, 95.0])
    assert len(chunks) == 3  # 60 s chunks
    assert all(1 <= len(c) <= settings.frames_per_chunk for c in chunks)
    assert 30.0 in chunks[0] and 95.0 in chunks[1]
    assert all(0 <= t <= 150 for c in chunks for t in c)


class _FakeCompletions:
    """Stands in for the network client so the *parsing and safety logic* can be tested offline."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = type("M", (), {"content": self.reply})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()]})()


def _client(reply: str):
    completions = _FakeCompletions(reply)
    return type("Client", (), {"chat": type("Chat", (), {"completions": completions})()})(), completions


def test_review_applies_small_fixes_and_rejects_invented_rewrites(settings):
    segs = [Segment(1, 0, 2, text="We use the Nemo tron model."), Segment(2, 2, 4, text="It works well.")]
    reply = json.dumps({"corrections": [
        {"id": 1, "text": "We use the Nemotron model.", "reason": "on-screen name"},
        {"id": 2, "text": "Completely different invented dialogue that was never said at all.", "reason": "bad"},
    ]})
    client, completions = _client(reply)
    out, notes = NemotronVideoService(settings, client=client).review_transcript(segs, None)
    assert out[0].text == "We use the Nemotron model."
    assert out[1].text == "It works well."
    assert len(notes) == 1
    assert completions.calls[0]["model"] == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"


def test_analyze_sends_frames_as_image_urls(settings, test_video):
    from utils.video_utils import inspect_video

    reply = json.dumps({"summary": "Test patterns.", "scenes": [{"start": 0, "end": 4, "description": "colour test pattern"}],
                        "speakers": [], "visible_text": ["TEST"]})
    client, completions = _client(reply)
    analysis = NemotronVideoService(settings, client=client).analyze(inspect_video(test_video))
    content = completions.calls[0]["messages"][0]["content"]
    images = [part for part in content if part["type"] == "image_url"]
    assert images and images[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert analysis.frames_analyzed == len(images)
    assert analysis.scenes[0].description == "colour test pattern"
    assert analysis.visible_text == ["TEST"]


def test_available_provider_prefers_groq(settings, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_real_key")
    from config import load_settings

    assert available_provider(load_settings()) == "groq"


def test_make_tone_helper(tmp_path):
    from utils.audio_utils import wav_duration

    assert wav_duration(make_tone(tmp_path / "t.wav", 1.5)) == pytest.approx(1.5, abs=1e-3)
