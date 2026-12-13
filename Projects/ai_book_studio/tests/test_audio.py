"""Audiobook and parallel chapter tests (no network)."""

from __future__ import annotations

import io
import json
import time
import wave

import pytest

from config import TTS_SAMPLE_RATE, TTSSettings
from services.audio_book import (
    MAX_CHARS,
    AudiobookBuilder,
    AudioError,
    AudioJob,
    FalTTS,
    NvidiaTTS,
    PollinationsTTS,
    audio_dir,
    build_sections,
    existing_audio,
    language_code_for,
    make_engine,
    merge_audio,
    split_for_speech,
    strip_markdown,
    voices_for,
)
from services.book_pipeline import BookPipeline
from services.image_generator import PlaceholderImageGenerator

from conftest import FakeLLM


class FakeTTS:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def synthesize(self, text: str, language_code: str) -> bytes:
        self.calls.append(text)
        return b"\x00\x00" * (TTS_SAMPLE_RATE // 10)  # 0.1 s of silence


def _book(storage, book_input, workers: int = 1):
    project = storage.create_project(book_input)
    pipeline = BookPipeline(
        project, storage, llm=FakeLLM(fail_first_review=False), image_generator=PlaceholderImageGenerator(), chapter_workers=workers
    )
    pipeline.create_plan()
    pipeline.generate_complete_book()
    return project


def test_text_cleaning_and_splitting():
    assert "#" not in strip_markdown("# Title\n\nSome **bold** text.")
    text = " ".join(f"Sentence number {i} is here." for i in range(300)) + " " + "word " * 400
    parts = split_for_speech(text)
    assert parts and all(len(part) <= MAX_CHARS for part in parts)
    assert language_code_for("English") == "en"
    assert language_code_for("Klingon") is None
    assert voices_for("en")[0] == "af_heart" and voices_for("fr") == ["ff_siwis"] and voices_for("xx") == []


def _wav(rate: int = 24000, seconds: float = 0.1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\x01\x00" * int(rate * seconds))
    return buffer.getvalue()


class _FakeResponse:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self) -> None:
        pass

    def iter_content(self, size: int):
        yield self._data


class _FakeSession:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.urls: list[str] = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return _FakeResponse(self.data)


class _FakeFal:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.result = result if result is not None else {"audio": {"url": "https://example.com/a.wav"}}
        self.error = error
        self.calls: list[tuple[str, dict]] = []

    def subscribe(self, application, arguments=None, **kwargs):
        self.calls.append((application, arguments))
        if self.error:
            raise self.error
        return self.result


def test_fal_tts_returns_pcm_and_uses_real_sample_rate():
    client, session = _FakeFal(), _FakeSession(_wav(rate=16000, seconds=0.5))
    engine = FalTTS(TTSSettings(api_key="k"), voice="am_adam", client=client, session=session)
    pcm = engine.synthesize("Hello there.", "en")
    assert len(pcm) == 16000 // 2 * 2 and engine.sample_rate == 16000
    assert client.calls == [("fal-ai/kokoro/american-english", {"prompt": "Hello there.", "voice": "am_adam"})]
    assert session.urls == ["https://example.com/a.wav"]


def test_fal_tts_falls_back_to_a_valid_voice_for_the_language():
    client = _FakeFal()
    engine = FalTTS(TTSSettings(api_key="k"), voice="af_heart", client=client, session=_FakeSession(_wav()))
    engine.synthesize("Bonjour.", "fr")
    assert client.calls[0] == ("fal-ai/kokoro/french", {"prompt": "Bonjour.", "voice": "ff_siwis"})


def test_fal_tts_403_shows_fals_reason_without_the_key():
    class Denied(Exception):
        status_code = 403

    key = "keyid123456:keysecret654321"
    engine = FalTTS(TTSSettings(api_key=key), client=_FakeFal(error=Denied(f"User is locked. Exhausted balance ({key})")), session=_FakeSession(b""))
    with pytest.raises(AudioError) as info:
        engine.synthesize("Hi.", "en")
    text = str(info.value)
    assert "Exhausted balance" in text and "keyid123456" not in text and "keysecret654321" not in text


def test_fal_tts_errors_do_not_leak_and_are_clear():
    class Boom(Exception):
        status_code = 401

    engine = FalTTS(TTSSettings(api_key="secret-key"), client=_FakeFal(error=Boom("bad key secret-key")), session=_FakeSession(b""))
    with pytest.raises(AudioError) as info:
        engine.synthesize("Hi.", "en")
    assert "FAL_KEY" in str(info.value) and "secret-key" not in str(info.value)
    with pytest.raises(AudioError):
        FalTTS(TTSSettings(api_key=""))
    with pytest.raises(AudioError):
        FalTTS(TTSSettings(api_key="k"), client=_FakeFal(), session=_FakeSession(_wav())).synthesize("Hi.", "xx")
    with pytest.raises(AudioError):
        FalTTS(TTSSettings(api_key="k"), client=_FakeFal(), session=_FakeSession(b"junk")).synthesize("Hi.", "en")
    refused = FalTTS(TTSSettings(api_key="k"), client=_FakeFal({"audio": {"url": "http://example.com/a.wav"}}), session=_FakeSession(_wav()))
    with pytest.raises(AudioError):
        refused.synthesize("Hi.", "en")


class _FakePost:
    def __init__(self, status: int = 200, content: bytes = b"", body: dict | None = None) -> None:
        self.status_code, self.content, self._body = status, content, body
        self.text = json.dumps(body) if body is not None else ""

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class _FakePostSession:
    def __init__(self, response: _FakePost) -> None:
        self.response = response
        self.calls: list[dict] = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        return self.response


def test_pollinations_tts_posts_openai_request_and_returns_pcm():
    session = _FakePostSession(_FakePost(content=_wav(rate=24000, seconds=0.5)))
    engine = PollinationsTTS(TTSSettings(pollinations_key="sk_abcdefghijkl"), voice="nova", session=session)
    pcm = engine.synthesize("Hello there.", "en")
    assert len(pcm) == 24000 // 2 * 2 and engine.sample_rate == 24000
    call = session.calls[0]
    assert call["url"] == "https://gen.pollinations.ai/v1/audio/speech"
    assert call["json"] == {"model": "openai/tts-1", "input": "Hello there.", "voice": "nova", "response_format": "wav"}
    assert call["headers"]["Authorization"] == "Bearer sk_abcdefghijkl"


def test_pollinations_tts_unknown_voice_falls_back_and_errors_are_clear():
    key = "sk_abcdefghijkl"
    ok = _FakePostSession(_FakePost(content=_wav()))
    PollinationsTTS(TTSSettings(pollinations_key=key), voice="af_heart", session=ok).synthesize("Hi.", "en")
    assert ok.calls[0]["json"]["voice"] == "alloy"

    for status, expected in ((401, "rejected the API key"), (402, "Pollen"), (403, "denied access"), (400, "rejected the text")):
        session = _FakePostSession(_FakePost(status, body={"error": {"message": f"problem {key}"}}))
        with pytest.raises(AudioError) as info:
            PollinationsTTS(TTSSettings(pollinations_key=key), session=session).synthesize("Hi.", "en")
        assert expected in str(info.value) and key not in str(info.value) and "problem" in str(info.value)
    with pytest.raises(AudioError):
        PollinationsTTS(TTSSettings(pollinations_key=""))
    with pytest.raises(AudioError):
        PollinationsTTS(TTSSettings(pollinations_key=key), session=_FakePostSession(_FakePost(content=b"ID3mp3"))).synthesize("Hi.", "en")


def test_tts_provider_selection_and_languages():
    both = TTSSettings(api_key="fal", pollinations_key="sk_abcdefghijkl")
    assert both.active_provider == "pollinations" and isinstance(make_engine(both), PollinationsTTS)
    assert TTSSettings(api_key="fal").active_provider == "fal"
    assert TTSSettings(api_key="fal", pollinations_key="sk_abcdefghijkl", provider="fal").active_provider == "fal"
    assert not TTSSettings().configured
    assert language_code_for("German", "pollinations") == "german" and language_code_for("German") is None
    assert voices_for("german", "pollinations")[0] == "alloy"


class _FakeNvidiaSession:
    def __init__(self, *responses: _FakePost) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, files=None, headers=None, timeout=None):
        self.calls.append({"url": url, "fields": {k: v[1] for k, v in files.items()}, "headers": headers})
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def test_nvidia_tts_sends_the_documented_form_and_returns_pcm():
    key = "nvapi-abcdefghijkl"
    session = _FakeNvidiaSession(_FakePost(content=_wav(rate=22050, seconds=0.5)))
    engine = NvidiaTTS(TTSSettings(nvidia_key=key), voice="Mia", session=session)
    pcm = engine.synthesize("Hello there.", "en-US")
    assert len(pcm) == 22050 // 2 * 2 and engine.sample_rate == 22050
    call = session.calls[0]
    assert call["url"].endswith("/v1/audio/synthesize") and call["headers"]["Authorization"] == f"Bearer {key}"
    assert call["fields"] == {"text": "Hello there.", "language": "en-US", "voice": "Magpie-Multilingual.EN-US.Mia", "encoding": "LINEAR_PCM", "sample_rate_hz": "22050"}
    other = _FakeNvidiaSession(_FakePost(content=_wav()))
    NvidiaTTS(TTSSettings(nvidia_key=key), voice="af_heart", session=other).synthesize("Hola.", "es-US")
    assert other.calls[0]["fields"]["voice"] == "Magpie-Multilingual.ES-US.Aria"  # an unknown voice falls back to the first one


def test_nvidia_tts_splits_passages_that_are_too_large_and_hides_the_key():
    key = "nvapi-abcdefghijkl"
    too_big = _FakePost(400, body={"detail": "Stream removed (Received message larger than max (5087286 vs. 4194304))"})
    session = _FakeNvidiaSession(too_big, _FakePost(content=_wav()), _FakePost(content=_wav()))
    pcm = NvidiaTTS(TTSSettings(nvidia_key=key), session=session).synthesize("word " * 60, "en-US")
    assert len(session.calls) == 3 and len(pcm) > 0
    for status, expected in ((401, "rejected the API key"), (400, "rejected the text")):
        denied = _FakeNvidiaSession(_FakePost(status, body={"error": {"message": f"nope {key}"}}))
        with pytest.raises(AudioError) as info:
            NvidiaTTS(TTSSettings(nvidia_key=key), session=denied).synthesize("Hi.", "en-US")
        assert expected in str(info.value) and key not in str(info.value)
    with pytest.raises(AudioError):
        NvidiaTTS(TTSSettings(nvidia_key=""))
    with pytest.raises(AudioError):
        NvidiaTTS(TTSSettings(nvidia_key=key), session=_FakeNvidiaSession(_FakePost())).synthesize("Hi.", "xx-XX")


def test_nvidia_is_the_first_choice_engine_and_has_its_own_languages():
    all_keys = TTSSettings(api_key="fal", pollinations_key="sk_abcdefghijkl", nvidia_key="nvapi-abcdefghijkl")
    assert all_keys.active_provider == "nvidia" and isinstance(make_engine(all_keys), NvidiaTTS)
    assert TTSSettings(pollinations_key="sk_abcdefghijkl", nvidia_key="n" * 10, provider="pollinations").active_provider == "pollinations"
    assert language_code_for("German", "nvidia") == "de-DE" and language_code_for("Tamil", "nvidia") is None
    assert voices_for("en-US", "nvidia")[0] == "Aria" and voices_for("xx", "nvidia") == []

def test_parallel_chapters_complete(storage, book_input):
    project = _book(storage, book_input, workers=3)
    assert project.status.stage == "completed"
    assert all(project.chapter_done(n) for n in (1, 2, 3))
    assert set(storage.load_project(project.project_id).chapters) == {1, 2, 3}


def test_audiobook_builds_and_resumes(storage, book_input, tmp_path):
    project = _book(storage, book_input)
    sections = build_sections(project)
    assert sections[0].key.endswith("_title")
    assert sum(1 for s in sections if "chapter" in s.key) == 3

    folder = audio_dir(tmp_path)
    engine = FakeTTS()
    summary = AudiobookBuilder(project, folder, engine, "en-US", sections, voice="v", workers=2).build(lambda f, m: None, lambda: False)
    assert len(summary.files) == len(sections) and summary.seconds > 0
    assert len(existing_audio(folder)) == len(sections)
    assert all(item.path.read_bytes()[:4] == b"RIFF" for item in summary.files)
    first_calls = len(engine.calls)

    AudiobookBuilder(project, folder, engine, "en-US", sections, voice="v").build(lambda f, m: None, lambda: False)
    assert len(engine.calls) == first_calls  # nothing narrated twice

    AudiobookBuilder(project, folder, engine, "en-US", sections, voice="other").build(lambda f, m: None, lambda: False)
    assert len(engine.calls) == first_calls * 2  # a new voice narrates everything again


def test_full_audiobook_joins_all_sections_in_order(storage, book_input, tmp_path):
    project = _book(storage, book_input)
    sections = build_sections(project)
    folder = audio_dir(tmp_path)
    assert merge_audio(folder) is None  # nothing narrated yet
    summary = AudiobookBuilder(project, folder, FakeTTS(), "en-US", sections, voice="v").build(lambda f, m: None, lambda: False)

    full = merge_audio(folder, pause_seconds=1.0)
    assert full is not None and full.path.name == "full_audiobook.wav"
    with wave.open(str(full.path), "rb") as joined:
        frames, rate = joined.getnframes(), joined.getframerate()
    expected = 0
    for item in summary.files:
        with wave.open(str(item.path), "rb") as part:
            expected += part.getnframes()
    expected += rate * (len(summary.files) - 1)  # one second between sections
    assert frames == expected
    assert abs(full.seconds - frames / rate) < 0.01
    assert len(existing_audio(folder)) == len(sections)  # the joined file is not listed as a section
    assert merge_audio(folder).path.stat().st_mtime == full.path.stat().st_mtime  # not rebuilt when nothing changed


def test_audio_job_completes_and_stops(storage, book_input, tmp_path):
    project = _book(storage, book_input)
    sections = build_sections(project)
    builder = AudiobookBuilder(project, audio_dir(tmp_path), FakeTTS(), "en-US", sections)
    job = AudioJob(builder)
    job.start()
    deadline = time.time() + 60
    while job.running and time.time() < deadline:
        time.sleep(0.05)
    assert job.summary is not None and job.error is None and not job.stopped
    assert json.loads((audio_dir(tmp_path) / "manifest.json").read_text(encoding="utf-8"))

    stopped = AudioJob(AudiobookBuilder(project, audio_dir(tmp_path / "x"), FakeTTS(), "en-US", sections))
    stopped.request_stop()
    stopped.start()
    while stopped.running and time.time() < deadline:
        time.sleep(0.05)
    assert stopped.stopped and stopped.summary is None


def test_job_resumes_by_itself_when_the_speech_service_is_busy():
    from services.audio_book import AudioSummary, TransientAudioError

    class Flaky:
        calls = 0

        def build(self, progress, should_stop):
            Flaky.calls += 1
            progress(0.1 * Flaky.calls, "working")
            if Flaky.calls < 3:
                raise TransientAudioError("The speech service is busy or temporarily unavailable (HTTP 429).")
            return AudioSummary([])

    class FastJob(AudioJob):
        RESUME_WAIT = 0.01

    job = FastJob(Flaky())
    job.start()
    job._thread.join(10)
    assert Flaky.calls == 3 and job.error is None and job.summary is not None

def test_text_without_letters_becomes_a_pause_instead_of_stopping_the_book():
    key = "nvapi-abcdefghijkl"
    session = _FakeNvidiaSession(_FakePost(content=_wav()))
    engine = NvidiaTTS(TTSSettings(nvidia_key=key), session=session)
    for text in ("...", "* * *", "—", "“ ”"):
        pcm = engine.synthesize(text, "en-US")
        assert pcm and set(pcm) == {0}
    assert session.calls == []  # nothing was sent to the service
    rejected = _FakeNvidiaSession(_FakePost(500 - 100, body={"error": {"message": "Triton model failed during inference. Error message: Invalid text, only punctuation."}}))
    assert set(NvidiaTTS(TTSSettings(nvidia_key=key), session=rejected).synthesize("² ³", "en-US")) == {0}