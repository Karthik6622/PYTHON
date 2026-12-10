"""Audio tab: narrate the written book with text-to-speech (Pollinations tts-1 by default). It is separate from writing and exporting the book."""

from __future__ import annotations

import hashlib
import io
import wave
from pathlib import Path

import streamlit as st

from components.identity import owner_id
from components.state import current_project, get_storage, guarded, job_running
from components.styles import pill
from config import ROOT_DIR, get_tts_settings
from models.book_models import BookProject
from services.audio_book import (
    NVIDIA_LANGUAGES,
    NVIDIA_MAX_CHARS,
    AudiobookBuilder,
    AudioFile,
    AudioJob,
    NvidiaTTS,
    audio_dir,
    build_sections,
    existing_audio,
    language_code_for,
    make_engine,
    merge_audio,
    split_for_speech,
    voices_for,
)
from services.audio_from_file import (
    ACCEPTED_TYPES,
    GENRE_STYLE,
    GENRES,
    LANGUAGES,
    WORDS_PER_MINUTE,
    AudioBookPlan,
    BookInfo,
    build_audio_sections,
    prepare_audiobook,
    speakable_text,
    voice_for_genre,
    voices_for_language,
)
from services.nvidia_client import NvidiaClient
from utils.text_utils import count_words

_WORDS_PER_MINUTE = 150


@st.cache_resource
def _audio_registry() -> dict[str, AudioJob]:
    """Background audiobook jobs, outside any one session so they survive reruns and reconnects."""
    return {}


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _folder(project: BookProject):
    return audio_dir(get_storage().project_dir(project.project_id))


def _file_stem(project: BookProject) -> str:
    title = project.plan.title if project.plan else "book"
    stem = "".join(ch if ch.isalnum() else "_" for ch in title).strip("_")
    return stem[:60] or "book"


def _start(project: BookProject, include_front: bool, include_back: bool, voice: str) -> bool:
    settings = get_tts_settings()
    code = language_code_for(project.plan.language, settings.active_provider)
    engine = make_engine(settings, voice=voice)
    sections = build_sections(project, include_front, include_back)
    builder = AudiobookBuilder(
        project,
        _folder(project),
        engine,
        code,
        sections,
        voice=voice,
        workers=settings.workers,
    )
    job = AudioJob(builder)
    job.start()
    _audio_registry()[project.project_id] = job
    return True


def _live_body(job: AudioJob) -> None:
    if not job.running and not job.handled:
        st.rerun()  # finished: refresh the page once so the result is shown
    st.progress(min(max(job.fraction, 0.0), 1.0), text=f"{job.message}  ({job.fraction * 100:.0f}%)")
    st.caption(f"Running for {_clock(job.elapsed_seconds)}. You can leave this tab; narration continues in the background.")
    if job.running:
        label = "⏹ Stopping..." if job.stopping else "⏹ Stop audiobook"
        if st.button(label, key="ab_stop", disabled=job.stopping, width="stretch"):
            job.request_stop()
        with st.expander("Activity log", expanded=False):
            st.code("\n".join(reversed(job.log_lines())) or "Starting...", language=None)


def _show_result(job: AudioJob) -> None:
    job.handled = True
    if job.summary is not None:
        st.success(f"Your audiobook is ready: {len(job.summary.files)} sections, about {_clock(job.summary.seconds)} of audio.")
    elif job.stopped:
        st.warning("Audio generation was stopped. Finished sections are saved; press Continue to carry on.")
    elif job.error:
        st.error(f"{job.error} Finished sections are saved; press Continue to carry on.")


def _clock_long(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def chapter_markers(files: list[AudioFile], pause_seconds: float = 1.0) -> str:
    """A chapter list with the start time of each chapter in the full audiobook file (the sections are joined with a pause)."""
    lines, at = [], 0.0
    for item in files:
        lines.append(f"{_clock_long(at)}  {item.title}")
        at += item.seconds + pause_seconds
    return "\n".join(lines) + "\n"


def _library(project: BookProject) -> None:
    _library_for(_folder(project), _file_stem(project))


def _library_for(folder: Path, stem: str, markers: bool = False) -> None:
    files = existing_audio(folder)
    if not files:
        return
    st.markdown("##### Listen and download")
    total = sum(item.seconds for item in files)
    st.caption(f"{len(files)} sections, about {_clock(total)} in total. Download the whole audiobook as one file, or a single section.")
    full = None
    with guarded("Joining the audio sections"):
        full = merge_audio(folder)
    if full is not None:
        size_mb = full.path.stat().st_size / 1_048_576
        st.download_button(
            f"⬇️ Download full audiobook (WAV, {_clock(full.seconds)}, {size_mb:.0f} MB)",
            full.path.read_bytes(),
            file_name=f"{stem}_audiobook.wav",
            mime="audio/wav",
            type="primary",
            key="ab_dl_full",
            width="stretch",
        )
    if markers:
        st.download_button("⬇️ Download chapter list with times (TXT)", chapter_markers(files), file_name=f"{stem}_chapters.txt", mime="text/plain", key="ab_dl_markers")
    st.dataframe(
        [{"Section": item.title, "Length": _clock(item.seconds), "Size (MB)": round(item.path.stat().st_size / 1_048_576, 1)} for item in files],
        hide_index=True,
        width="stretch",
    )
    chosen = st.selectbox("Play a section", files, format_func=lambda item: item.title, key="ab_play")
    data = chosen.path.read_bytes()
    st.audio(data, format="audio/wav")
    st.download_button("⬇️ Download this section (WAV)", data, file_name=f"{chosen.key}.wav", mime="audio/wav", key=f"ab_dl_{chosen.key}")


def render() -> None:
    project = current_project()
    has_book = project is not None and project.plan is not None and bool(project.chapters)
    st.session_state.setdefault("ab_source", "book" if has_book else "file")
    choice = st.radio(
        "Make the audiobook from",
        ["book", "file"],
        format_func={"book": "📖 The book I wrote here", "file": "📄 An ebook I upload (PDF or DOCX)"}.get,
        key="ab_source",
        horizontal=True,
    )
    if choice == "file":
        _render_upload()
        return
    _render_written_book(project)


def _render_written_book(project: BookProject | None) -> None:
    if project is None or project.plan is None or not project.chapters:
        st.info("Write your book first (Plan and Chapters tabs). The audiobook is narrated from the finished chapters. "
                "Or choose “An ebook I upload” above to narrate a PDF or DOCX you already have.")
        return
    plan = project.plan
    settings = get_tts_settings()
    code = language_code_for(plan.language, settings.active_provider)
    st.subheader("Audiobook")
    engine_note = {"nvidia": "NVIDIA Magpie text-to-speech", "fal": "Kokoro on fal.ai"}.get(settings.active_provider, "OpenAI tts-1 on Pollinations")
    st.markdown(
        f'<p class="section-note">Narrates your book with {engine_note} using your API key. '
        "It is separate from the PDF and DOCX export, so you can create it whenever you like.</p>",
        unsafe_allow_html=True,
    )

    job = _audio_registry().get(project.project_id)
    if job is not None and not job.running and not job.handled:
        _show_result(job)
    if job is not None and (job.running or not job.handled):
        st.fragment(run_every=2 if job.running else None)(_live_body)(job)

    if code is None:
        spoken = "English, Spanish, French, German, Hindi and Japanese" if settings.active_provider == "nvidia" else "English, Spanish and French"
        st.warning(f"The audiobook voices speak {spoken}. {plan.language} audio is not available.")
        _library(project)
        return
    if not settings.configured:
        st.markdown(pill("Speech not configured", "warn"), unsafe_allow_html=True)
        st.info(
            "Add your NVIDIA key to `.streamlit/secrets.toml` as `NVIDIA_API_KEY` (or set it as an environment variable), then reload. "
            "The same key is used for the NVIDIA text-to-speech model. (Alternatives: `POLLINATIONS_API_KEY` or `FAL_KEY`.)"
        )
        _library(project)
        return

    running = bool(job and job.running)
    if job_running(project):
        st.info("The book is still being generated. Create the audiobook when it has finished.")
        running = True
    voices = voices_for(code, settings.active_provider)
    preferred = settings.voice if settings.voice in voices else voices[0]
    voice = st.selectbox("Voice", voices, index=voices.index(preferred), key="ab_voice", disabled=running)

    c1, c2 = st.columns(2)
    include_front = c1.checkbox("Read the dedication, preface and introduction", value=True, key="au_front", disabled=running)
    include_back = c2.checkbox("Read the conclusion", value=True, key="au_back", disabled=running)
    sections = build_sections(project, include_front, include_back)
    words = sum(count_words(section.text) for section in sections)
    limit = 450 if settings.active_provider == "nvidia" else 800
    parts = sum(len(split_for_speech(section.text, limit)) for section in sections)
    m1, m2, m3 = st.columns(3)
    m1.metric("Sections", len(sections))
    m2.metric("Words", f"{words:,}")
    m3.metric("Audio length", f"~{_clock(words / _WORDS_PER_MINUTE * 60)}")
    st.caption(f"The text is spoken in {parts:,} short parts ({settings.workers} at a time). Long books take a while; progress is saved after every section.")

    have_audio = bool(existing_audio(_folder(project)))
    label = "🎧 Continue / update audiobook" if have_audio else "🎧 Create audiobook"
    if st.button(label, type="primary", width="stretch", disabled=running or not sections, key="ab_start"):
        started = False
        with guarded("Starting the audiobook"):
            started = _start(project, include_front, include_back, voice)
        if started:
            st.rerun()

    _library(project)


# --------------------------------------------------------------------------------------
# Audiobook from an uploaded ebook (PDF or DOCX)
# --------------------------------------------------------------------------------------
def _upload_folder(sha: str) -> Path:
    return ROOT_DIR / "data" / "audiobooks" / owner_id() / sha


def _load_plan(folder: Path) -> AudioBookPlan | None:
    try:
        return AudioBookPlan.from_json((folder / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _save_plan(folder: Path, plan: AudioBookPlan) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(plan.to_json(), encoding="utf-8")


def _wav_bytes(pcm: bytes, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return buffer.getvalue()


def _voice_label(name: str) -> str:
    base, _, mood = name.partition(".")
    return f"{base} ({mood.lower()})" if mood else base


def _sample_text(plan: AudioBookPlan) -> str:
    """The first lines of the first chapter, so the voice is judged on the book itself."""
    for section in plan.sections:
        if section.kind == "chapter" and not section.is_part:
            text = speakable_text(section.text)
            sample = text[:NVIDIA_MAX_CHARS - 150]
            cut = max(sample.rfind(". "), sample.rfind("? "), sample.rfind("! "))
            return (section.heading + " " if section.heading else "") + (sample[: cut + 1] if cut > 80 else sample)
    return speakable_text(plan.sections[0].text)[:300] if plan.sections else "Hello, this is how your audiobook will sound."


def _render_upload() -> None:
    settings = get_tts_settings()
    st.markdown(
        '<p class="section-note">Upload a finished ebook (PDF or DOCX). It is read with the Nemotron document reader, cleaned of page numbers, '
        "headers and contents lists, split into its chapters and narrated like a real audiobook, in a voice that suits its genre.</p>",
        unsafe_allow_html=True,
    )
    if not settings.nvidia_key:
        st.markdown(pill("Speech not configured", "warn"), unsafe_allow_html=True)
        st.info("Add your NVIDIA key to `.streamlit/secrets.toml` as `NVIDIA_API_KEY` (or set it as an environment variable), then reload. It reads the book and speaks it.")
        return
    uploaded = st.file_uploader("Your ebook", type=list(ACCEPTED_TYPES), key="af_file", help="PDF, Word (.docx) or text. Up to 50 MB.")
    if uploaded is None:
        st.caption("Scanned books are fine too: pages that are only pictures are read with Nemotron vision.")
        return
    data = uploaded.getvalue()
    sha = hashlib.sha256(data).hexdigest()[:16]
    folder = _upload_folder(sha)
    registry_key = f"file:{owner_id()}:{sha}"
    job = _audio_registry().get(registry_key)
    if job is not None and not job.running and not job.handled:
        _show_result(job)
    if job is not None and (job.running or not job.handled):
        st.fragment(run_every=2 if job.running else None)(_live_body)(job)
    running = bool(job and job.running)

    plan = _load_plan(folder)
    if plan is None:
        st.caption(f"{uploaded.name} · {len(data) / 1_048_576:.1f} MB")
        if st.button("📚 Read my book", type="primary", width="stretch", key="af_read"):
            bar = st.progress(0.0, text="Starting…")

            def progress(fraction: float, message: str) -> None:
                bar.progress(min(max(fraction, 0.0), 1.0), text=message)

            ok = False
            with guarded("Reading the book"):
                new_plan = prepare_audiobook(uploaded.name, data, NvidiaClient(), progress)
                _save_plan(folder, new_plan)
                ok = True
            if ok:
                st.rerun()
        return

    info = plan.info
    st.success(
        f"Read “{plan.name}”: {len(plan.sections)} sections, {plan.words:,} words"
        + (f" ({plan.ocr_pages} scanned pages read with Nemotron vision)." if plan.ocr_pages else ".")
    )
    c1, c2 = st.columns(2)
    title = c1.text_input("Book title", value=info.title, key=f"af_title_{sha}", disabled=running)
    author = c2.text_input("Author", value=info.author, key=f"af_author_{sha}", disabled=running)
    c3, c4 = st.columns(2)
    language = c3.selectbox("Language", LANGUAGES, index=LANGUAGES.index(info.language) if info.language in LANGUAGES else 0, key=f"af_lang_{sha}", disabled=running)
    genre = c4.selectbox("Genre", GENRES, index=GENRES.index(info.genre) if info.genre in GENRES else 0, key=f"af_genre_{sha}", disabled=running)
    st.caption(
        ("Detected by AI" if info.detected_by == "ai" else "Detected by simple rules (the AI model was not available)")
        + f": {info.genre}" + (f", {info.mood}" if info.mood else "") + f". Suggested narration: {GENRE_STYLE.get(genre, 'natural')}."
    )
    voices = voices_for_language(language)
    suggested = voice_for_genre(genre, language)
    voice = st.selectbox(
        "Narrator voice", voices, index=voices.index(suggested) if suggested in voices else 0, format_func=_voice_label,
        key=f"af_voice_{sha}_{genre}_{language}", disabled=running, help="Chosen for the genre; pick another voice any time.",
    )
    code = NVIDIA_LANGUAGES[language]
    if st.button("▶ Hear this voice on your book", key=f"af_preview_{sha}", disabled=running):
        with guarded("Playing the voice sample"), st.spinner("Preparing the sample…"):
            engine = NvidiaTTS(settings, voice=voice)
            pcm = engine.synthesize(_sample_text(plan), code)
            st.audio(_wav_bytes(pcm, int(engine.sample_rate)), format="audio/wav")

    c5, c6 = st.columns(2)
    credits = c5.checkbox("Add opening and closing credits (title and author)", value=True, key=f"af_credits_{sha}", disabled=running)
    has_extras = any(s.kind == "optional" for s in plan.sections)
    extras = c6.checkbox("Read the dedication and acknowledgements", value=True, key=f"af_extras_{sha}", disabled=running or not has_extras)
    labels = {i: f"{s.label or 'Part ' + str(i + 1)}  ·  {s.words:,} words" for i, s in enumerate(plan.sections)}
    with st.expander(f"Sections to narrate ({len(plan.sections)})", expanded=False):
        selected = st.multiselect("Narrate these sections", list(labels), default=list(labels), format_func=labels.get, key=f"af_sel_{sha}", disabled=running)
    chosen = BookInfo(title=title.strip(), author=author.strip(), genre=genre, language=language, mood=info.mood, detected_by=info.detected_by)
    sections = build_audio_sections(chosen, plan.sections, selected, credits, extras) if selected else []
    words = sum(count_words(section.text) for section in sections)
    parts = sum(len(split_for_speech(section.text, NVIDIA_MAX_CHARS)) for section in sections)
    m1, m2, m3 = st.columns(3)
    m1.metric("Sections", len(sections))
    m2.metric("Words", f"{words:,}")
    m3.metric("Audio length", f"~{_clock(words / WORDS_PER_MINUTE * 60)}")
    st.caption(f"The text is spoken in {parts:,} short parts ({settings.workers} at a time). A whole book takes a while; progress is saved after every section.")

    have_audio = bool(existing_audio(folder / "audio"))
    label = "🎧 Continue / update audiobook" if have_audio else "🎧 Create audiobook"
    if st.button(label, type="primary", width="stretch", disabled=running or not sections or not title.strip(), key=f"af_start_{sha}"):
        with guarded("Starting the audiobook"):
            plan.info = chosen
            _save_plan(folder, plan)
            builder = AudiobookBuilder(None, folder / "audio", NvidiaTTS(settings, voice=voice), code, sections, voice=voice, workers=settings.workers)  # type: ignore[arg-type]
            new_job = AudioJob(builder)
            new_job.start()
            _audio_registry()[registry_key] = new_job
            st.rerun()
    if not title.strip():
        st.caption("Enter the book title to continue.")
    if st.button("🔄 Read the book again", key=f"af_again_{sha}", disabled=running):
        (folder / "plan.json").unlink(missing_ok=True)
        st.rerun()

    stem = "".join(ch if ch.isalnum() else "_" for ch in (title or "book")).strip("_")[:60] or "book"
    _library_for(folder / "audio", stem, markers=True)
