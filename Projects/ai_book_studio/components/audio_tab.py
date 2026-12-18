"""Audio tab: narrate the written book with text-to-speech (Pollinations tts-1 by default). It is separate from writing and exporting the book."""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import tempfile
import time
import wave
from pathlib import Path

import streamlit as st

from components import cloud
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
    merge_mp3,
    mp3_available,
    split_for_speech,
    voices_for,
    wav_to_mp3,
    write_chapter_zip,
    set_current_keys,
)
from services.speech_text import load_fixes, save_fixes
from services.inaudio_export import write_lpf
from services.audio_sample import (
    DEFAULT_SAMPLE_MINUTES,
    SAMPLE_MINUTES,
    build_script,
    default_source,
    excerpt_from,
    prose_only,
    render_sample,
    sample_candidates,
    sample_plan,
    saved_sample,
    write_teaser,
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
    is_core,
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
        workers=settings.effective_workers,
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
    _library_for(_folder(project), _file_stem(project), title=project.plan.title if project.plan else "", author=project.plan.author if project.plan else "",
                 language=language_code_for(project.plan.language) or "en" if project.plan else "en")


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "", text).strip()[:80] or "audio"


# Downloads are prepared only when the button is clicked. Joining a whole book (hundreds of MB as WAV) on every page render made the page
# slow and let the browser's download link expire before it was used.
def _wav_bytes_of(path: Path) -> bytes:
    return path.read_bytes()


def _mp3_bytes_of(path: Path) -> bytes:
    made = wav_to_mp3(path)
    return (made or path).read_bytes()


def _full_wav_bytes(folder: Path) -> bytes:
    full = merge_audio(folder)
    return full.path.read_bytes() if full else b""


def _full_mp3_bytes(folder: Path) -> bytes:
    made = merge_mp3(folder)
    return made.read_bytes() if made else b""





def _lpf_flow(key: str, filename: str, signature: str, build) -> None:
    """Build the LPF file on a button click with a progress bar (it can take minutes), then offer it for download.

    A one-click download that builds the file while the browser waits never finishes on a long book, so the file is made first and saved to disk.
    """
    if st.button("🎼 Create the INaudio LPF file", key=f"{key}_make", type="primary", width="stretch"):
        target = Path(tempfile.gettempdir()) / "ai_book_studio_lpf" / f"{abs(hash(key + signature))}_{filename}"
        target.parent.mkdir(exist_ok=True)
        bar = st.progress(0.0, text="Starting...")
        st.session_state.pop(key, None)
        with guarded("Creating the LPF file"):
            with target.open("wb") as out:
                checks = build(out, lambda fraction, message: bar.progress(min(max(fraction, 0.0), 1.0), text=message))
            rows = [{"Chapter": c.name, "Length (min)": round(c.seconds / 60, 1), "RMS dB": round(c.rms_db, 1), "Peak dB": round(c.peak_db, 1),
                     "Start silence s": round(c.lead_seconds, 2), "End silence s": round(c.tail_seconds, 2), "INaudio audio rules": "OK" if c.ok else "CHECK"} for c in checks]
            st.session_state[key] = (signature, str(target), rows)
        bar.empty()
    ready = st.session_state.get(key)
    if ready and ready[0] == signature and Path(ready[1]).exists():
        size = Path(ready[1]).stat().st_size / 1_048_576
        st.success(f"Your LPF file is ready ({size:.0f} MB).")
        if any(row["INaudio audio rules"] != "OK" for row in ready[2]):
            st.warning("Some chapters are outside INaudio's audio rules (RMS -23 to -18 dB, peak below -3 dB, 0.5-1 s of silence at the start, 1-5 s at the end, at most 120 minutes). See the table.")
        with st.expander("Audio check for every chapter"):
            st.dataframe(ready[2], hide_index=True, width="stretch")
        st.download_button(
            f"⬇️ Download {filename}", data=lambda: Path(ready[1]).read_bytes(), file_name=filename, mime="application/lpf+zip",
            on_click="ignore", key=f"{key}_dl", width="stretch",
        )


def _zip_flow(key: str, filename: str, signature: str, files: list) -> None:
    """All chapters as separate numbered files in one ZIP: made on click with a progress bar, then offered for download."""
    if st.button("📦 Prepare every chapter as a separate file", key=f"{key}_make", width="stretch"):
        target = Path(tempfile.gettempdir()) / "ai_book_studio_lpf" / f"{abs(hash(key + signature))}_{filename}"
        target.parent.mkdir(exist_ok=True)
        bar = st.progress(0.0, text="Starting...")
        st.session_state.pop(key, None)
        with guarded("Preparing the chapter files"):
            with target.open("wb") as out:
                write_chapter_zip(out, files, lambda fraction, message: bar.progress(min(max(fraction, 0.0), 1.0), text=message))
            st.session_state[key] = (signature, str(target))
        bar.empty()
    ready = st.session_state.get(key)
    if ready and ready[0] == signature and Path(ready[1]).exists():
        size = Path(ready[1]).stat().st_size / 1_048_576
        st.success(f"{len(files)} chapter files are ready ({size:.0f} MB).")
        st.download_button(
            f"⬇️ Download all chapters ({filename})", data=lambda: Path(ready[1]).read_bytes(), file_name=filename, mime="application/zip",
            on_click="ignore", key=f"{key}_dl", type="primary", width="stretch",
        )


def _fixes_box() -> None:
    with st.expander("A word is said wrongly? Teach the narrator"):
        st.caption("One per line, as  word = how to say it  (for example: project = prah-jekt). Applies to audio made from now on.")
        text = st.text_area("Words", value="\n".join(f"{w} = {s}" for w, s in load_fixes().items()), key="ab_fixes", label_visibility="collapsed")
        if st.button("Save the word list", key="ab_fixes_save"):
            st.success(f"Saved {save_fixes(text)} words.")


def _library_for(folder: Path, stem: str, markers: bool = False, title: str = "", author: str = "", language: str = "en") -> None:
    files = existing_audio(folder)
    if not files:
        return
    st.markdown("##### Listen and download")
    total = sum(item.seconds for item in files)
    st.caption(f"{len(files)} sections, about {_clock(total)} in total. MP3 files are small and quick; WAV files are large studio-quality copies.")
    mp3 = mp3_available()
    all_wav = all(item.path.suffix.lower() == ".wav" for item in files)  # sections restored from the cloud copy exist as MP3 only
    name = _safe_name(stem)
    columns = st.columns(2 if (mp3 and all_wav) else 1)
    if mp3:
        columns[0].download_button(
            f"⬇️ Full audiobook (MP3, {_clock(total)})", data=lambda: _full_mp3_bytes(folder), file_name=f"{name}_audiobook.mp3", mime="audio/mpeg",
            type="primary", on_click="ignore", key="ab_dl_full_mp3", width="stretch",
        )
    if all_wav:
        columns[-1].download_button(
            "⬇️ Full audiobook (WAV, large)", data=lambda: _full_wav_bytes(folder), file_name=f"{name}_audiobook.wav", mime="audio/wav",
            type="secondary" if mp3 else "primary", on_click="ignore", key="ab_dl_full", width="stretch",
        )
    st.caption("The full file is joined at the moment you click, so on a long book the download starts after a short wait.")
    _zip_flow("ab_zip", f"{name}_chapters.zip", repr([(f.key, f.path.stat().st_mtime_ns) for f in files]), files)
    if mp3_available():
        def build_book(out, progress):
            return write_lpf(out, [(item.title, item.path) for item in files], title, author, language, progress=progress)

        _lpf_flow("ab_lpf", f"{name}.lpf", repr((title, author, language, [(f.key, f.path.stat().st_mtime_ns) for f in files])), build_book)
        st.caption("The single file INaudio accepts: every section is levelled and given room tone to match its audio rules. INaudio removes AI-voice audiobooks unless a trusted partner submits them.")
    if markers:
        st.download_button("⬇️ Chapter list with start times (TXT)", chapter_markers(files), file_name=f"{name}_chapters.txt", mime="text/plain", on_click="ignore", key="ab_dl_markers")
    st.dataframe(
        [{"Section": item.title, "Length": _clock(item.seconds), "Size (MB)": round(item.path.stat().st_size / 1_048_576, 1)} for item in files],
        hide_index=True,
        width="stretch",
    )
    chosen = st.selectbox("Play a section", files, format_func=lambda item: item.title, key="ab_play")
    with guarded("Preparing the player"):
        st.audio(_mp3_bytes_of(chosen.path) if mp3 else _wav_bytes_of(chosen.path), format="audio/mpeg" if mp3 else "audio/wav")
    index = files.index(chosen) + 1
    label = _safe_name(f"{index:02d} - {chosen.title}")
    is_wav = chosen.path.suffix.lower() == ".wav"
    c1, c2 = st.columns(2) if (mp3 and is_wav) else (st.container(), st.container())
    if mp3:
        c1.download_button("⬇️ This section (MP3)", data=lambda p=chosen.path: _mp3_bytes_of(p), file_name=f"{label}.mp3", mime="audio/mpeg",
                           on_click="ignore", key=f"ab_dl_{chosen.key}_mp3", width="stretch")
    if is_wav:
        c2.download_button("⬇️ This section (WAV)", data=lambda p=chosen.path: _wav_bytes_of(p), file_name=f"{label}.wav", mime="audio/wav",
                           on_click="ignore", key=f"ab_dl_{chosen.key}", width="stretch")
    _fixes_box()


def _sample_card(
    key: str, folder: Path, title: str, author: str, genre: str, style: str, language: str, code: str,
    sections: list, engine_factory, settings,
) -> None:
    """The listening sample shoppers hear before buying: title and author, a short hook, the real opening of the book, a closing line."""
    st.markdown("##### 🎧 Listening sample")
    minutes = st.selectbox(
        "Sample length", list(SAMPLE_MINUTES), index=list(SAMPLE_MINUTES).index(DEFAULT_SAMPLE_MINUTES),
        format_func=lambda m: f"{m} minute" + ("s" if m > 1 else ""), key=f"{key}_minutes",
    )
    limit, target_words = sample_plan(minutes)
    st.caption(
        "Most people decide to buy after hearing a sample. It plays the title and author, a short spoken hook, the real opening of your book "
        f"(without the chapter heading) and a closing line, and it is always shorter than {minutes} minute{'s' if minutes > 1 else ''}."
    )
    options = sample_candidates(sections)
    if not options:
        st.info("Create the audiobook sections first; the sample is made from the opening of your book.")
        return
    default = default_source(sections)
    source = st.selectbox("The sample starts at", options, index=options.index(default) if default in options else 0,
                          format_func=lambda i: sections[i].title, key=f"{key}_src")
    use_hook = st.checkbox("Open with a short spoken hook (written by AI from your book)", value=True, key=f"{key}_use")
    hook_key = f"{key}_hook"
    st.session_state.setdefault(hook_key, "")
    pending_hook = st.session_state.pop(f"{hook_key}_pending", None)  # a hook written during the last run, applied before the box is drawn
    if pending_hook:
        st.session_state[hook_key] = pending_hook

    def write_hook() -> str:
        excerpt = excerpt_from(prose_only(sections[source].text, sections[source].title) or sections[source].text, 450)
        return write_teaser(NvidiaClient(), title, author, genre, language, style, excerpt, minutes)

    if use_hook:
        if st.button("✨ Write the hook with AI", key=f"{key}_write"):
            with guarded("Writing the hook"), st.spinner("Writing the hook…"):
                hook = write_hook()
                if hook:
                    st.session_state[hook_key] = hook
                else:
                    st.warning("The AI could not write a hook this time. You can type your own, or make the sample without one.")
        st.text_area("Hook (read aloud after the title; edit it freely)", key=hook_key, height=100, max_chars=400)
    if st.button("🎧 Create sample", type="primary", key=f"{key}_make", width="stretch"):
        done = False
        with guarded("Creating the sample"):
            bar = st.progress(0.0, text="Starting…")
            hook = st.session_state.get(hook_key, "").strip() if use_hook else ""
            if use_hook and not hook:
                bar.progress(0.02, text="Writing the hook…")
                hook = write_hook()
                st.session_state[f"{hook_key}_pending"] = hook
            script = build_script(title, author, language, sections, source, hook, target_words)
            render_sample(engine_factory(), code, script, folder, workers=settings.effective_workers,
                          progress=lambda fraction, message: bar.progress(min(max(fraction, 0.0), 1.0), text=message), max_seconds=limit)
            done = True
        if done:
            st.rerun()
    saved = saved_sample(folder)
    if saved is not None:
        st.success(f"Sample ready: {_clock(saved.seconds)}.")
        use_mp3 = saved.mp3_path is not None
        st.audio((saved.mp3_path or saved.wav_path).read_bytes(), format="audio/mpeg" if use_mp3 else "audio/wav")
        d1, d2 = st.columns(2) if (use_mp3 and saved.wav_path) else (st.container(), st.container())
        stem = _safe_name(title)
        if use_mp3:
            d1.download_button("⬇️ Sample (MP3)", data=lambda: saved.mp3_path.read_bytes(), file_name=f"{stem}_sample.mp3", mime="audio/mpeg",
                               on_click="ignore", key=f"{key}_dl_mp3", width="stretch")
        if saved.wav_path:
            d2.download_button("⬇️ Sample (WAV)", data=lambda: saved.wav_path.read_bytes(), file_name=f"{stem}_sample.wav", mime="audio/wav",
                               on_click="ignore", key=f"{key}_dl_wav", width="stretch")

def _chapter_title(filename: str) -> str:
    stem = re.sub(r"\.mp3$", "", filename, flags=re.I)
    return re.sub(r"^\s*\d+\s*[-_.)]*\s*", "", stem).replace("_", " ").strip() or stem


def _render_lpf_maker() -> None:
    st.markdown("##### Make an INaudio LPF file from MP3 files you already have")
    st.caption("For audiobooks you made earlier: upload every chapter MP3 and get the one .lpf file INaudio accepts. Nothing is narrated again.")
    c1, c2 = st.columns(2)
    title = c1.text_input("Book title", key="lpf_title")
    author = c2.text_input("Author", key="lpf_author")
    c3, c4 = st.columns(2)
    language = c3.text_input("Language code", value="en", key="lpf_lang", help="For example en, hi, ta, es, fr.")
    narrator = c4.text_input("Narrator (optional)", key="lpf_narrator")
    uploads = st.file_uploader("Chapter MP3 files (select them all)", type=["mp3"], accept_multiple_files=True, key="lpf_files")
    cover = st.file_uploader("Cover image (optional, square JPG or PNG)", type=["jpg", "jpeg", "png"], key="lpf_cover")
    optimize = st.checkbox(
        "Level the volume and add room tone to match INaudio's audio rules (re-encodes at 192 kbps)", value=True, key="lpf_optimize",
        help="Turn off to put your MP3 files in the LPF file exactly as they are.",
    )
    if not uploads:
        st.info("Upload the chapter files. They are put in order by file name, so name them 01, 02, 03 ... .")
        return
    ordered = sorted(uploads, key=lambda f: [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", f.name)])
    st.dataframe([{"#": i, "Chapter": _chapter_title(f.name), "File": f.name, "MB": round(f.size / 1_048_576, 1)} for i, f in enumerate(ordered, 1)], hide_index=True, width="stretch")
    if not title.strip():
        st.warning("Enter the book title. It is written into the LPF file and must match your cover and opening credits.")
        return

    def build(out, progress):
        with tempfile.TemporaryDirectory() as tmp:
            sections = []
            for i, f in enumerate(ordered, 1):
                path = Path(tmp) / f"{i:03d}.mp3"
                path.write_bytes(f.getvalue())
                sections.append((_chapter_title(f.name), path))
            art = (cover.name, cover.getvalue()) if cover else None
            return write_lpf(out, sections, title.strip(), author.strip(), language.strip() or "en", narrator.strip(), optimize, art, progress)

    signature = repr((title, author, language, narrator, optimize, cover.name if cover else "", [(f.name, f.size) for f in ordered]))
    _lpf_flow("lpf", f"{_safe_name(title)}.lpf", signature, build)
    st.caption("INaudio removes AI-voice audiobooks unless a trusted partner submits them.")


def render() -> None:
    project = current_project()
    has_book = project is not None and project.plan is not None and bool(project.chapters)
    st.session_state.setdefault("ab_source", "book" if has_book else "file")
    choice = st.radio(
        "Make the audiobook from",
        ["book", "file", "lpf"],
        format_func={"book": "📖 The book I wrote here", "file": "📄 An ebook I upload (PDF or DOCX)", "lpf": "🎼 Make an INaudio LPF file from my MP3s"}.get,
        key="ab_source",
        horizontal=True,
    )
    if choice == "lpf":
        _render_lpf_maker()
        return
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
    if cloud.is_restoring(owner_id()):
        st.info("Your saved audio is being restored from the cloud copy. Create or continue the audiobook when that has finished, so nothing is narrated twice.")
        running = True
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
    if sections and not running:
        set_current_keys(_folder(project), [s.key for s in sections])
    words = sum(count_words(section.text) for section in sections)
    limit = 450 if settings.active_provider == "nvidia" else 800
    parts = sum(len(split_for_speech(section.text, limit)) for section in sections)
    m1, m2, m3 = st.columns(3)
    m1.metric("Sections", len(sections))
    m2.metric("Words", f"{words:,}")
    m3.metric("Audio length", f"~{_clock(words / _WORDS_PER_MINUTE * 60)}")
    st.caption(f"The text is spoken in {parts:,} short parts ({settings.effective_workers} at a time). Long books take a while; progress is saved after every section.")

    have_audio = bool(existing_audio(_folder(project)))
    label = "🎧 Continue / update audiobook" if have_audio else "🎧 Create audiobook"
    if st.button(label, type="primary", width="stretch", disabled=running or not sections, key="ab_start"):
        started = False
        with guarded("Starting the audiobook"):
            started = _start(project, include_front, include_back, voice)
        if started:
            st.rerun()

    if sections:
        bi = project.book_input
        _sample_card(
            "abs", audio_dir(get_storage().project_dir(project.project_id)) / "sample", plan.title, plan.author, bi.effective_book_type,
            bi.tone or "natural", plan.language, code, sections, lambda: make_engine(settings, voice=voice), settings,
        )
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


def _saved_audiobooks() -> list[tuple[str, str, AudioBookPlan]]:
    """This user's audiobooks on disk, newest first: (id, label, plan). The label says how far each one has got."""
    root = ROOT_DIR / "data" / "audiobooks" / owner_id()
    found = []
    if root.is_dir():
        for folder in root.iterdir():
            plan = _load_plan(folder) if folder.is_dir() else None
            if plan is not None:
                found.append((folder.stat().st_mtime, folder.name, plan, folder))
    found.sort(key=lambda item: item[0], reverse=True)
    out = []
    for _time, sha, plan, folder in found:
        done = len(existing_audio(folder / "audio"))
        total = len([s for s in plan.sections if s.words])
        job = _audio_registry().get(f"file:{owner_id()}:{sha}")
        state = "narrating now" if job is not None and job.running else (f"{done} of {total + 2} parts narrated" if done else "not narrated yet")
        out.append((sha, f"{plan.info.title or plan.name}  ·  {state}", plan))
    return out


def _remove_folder(folder: Path) -> bool:
    """Delete a folder for good. True when no file is left (OneDrive can hold an empty folder for a moment after its files are gone)."""
    for attempt in range(6):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return True
        time.sleep(0.5 * (attempt + 1))
    return not any(path.is_file() for path in folder.rglob("*"))


def _close_delete() -> None:
    st.session_state.pop("af_confirm_delete", None)


@st.dialog("Delete this audiobook?", on_dismiss=_close_delete)
def _confirm_delete(sha: str, title: str) -> None:
    st.warning(
        f"“{title}” will be deleted permanently: its reading plan, every narrated chapter, the sample and its cloud backup. This cannot be undone."
    )
    cancel, confirm = st.columns(2)
    if cancel.button("Cancel", width="stretch", key="af_del_no"):
        _close_delete()
        st.rerun()
    if not confirm.button("Yes, delete permanently", type="primary", width="stretch", key="af_del_yes"):
        return
    owner = owner_id()
    job = _audio_registry().get(f"file:{owner}:{sha}")
    if job is not None and job.running:
        st.error("This audiobook is still being narrated. Wait for it to finish or stop it first.")
        return
    folder = _upload_folder(sha)
    if not _remove_folder(folder):
        st.error("Some files could not be deleted (they may be open in another program). Close them and try again.")
        return
    _audio_registry().pop(f"file:{owner}:{sha}", None)
    cloud.forget_audiobook(owner, sha)
    for key in [k for k in st.session_state if sha in str(k) or k in ("af_saved", "af_last_upload", "af_confirm_delete")]:
        del st.session_state[key]
    st.session_state["af_upload_n"] = st.session_state.get("af_upload_n", 0) + 1  # a fresh, empty uploader
    st.rerun()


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
    if cloud.is_restoring(owner_id()):
        st.info("Your saved work is being restored from the cloud copy. This page updates by itself when it is done.")
        return
    saved = _saved_audiobooks()
    uploaded = None
    if saved:
        st.caption("One audiobook at a time: to start a new one, delete the current book below first.")
    else:
        uploaded = st.file_uploader(
            "Your ebook", type=list(ACCEPTED_TYPES), key=f"af_file_{st.session_state.get('af_upload_n', 0)}", help="PDF, Word (.docx) or text. Up to 50 MB.",
        )
    data = uploaded.getvalue() if uploaded is not None else b""
    sha = hashlib.sha256(data).hexdigest()[:16] if uploaded is not None else ""
    if uploaded is None or any(item[0] == sha for item in saved):
        # Saved audiobooks stay here whatever happens to the browser page (a closed tab, a sleeping laptop, a reconnect): no need to upload again.
        if not saved:
            st.caption("Scanned books are fine too: pages that are only pictures are read with Nemotron vision.")
            return
        running_now = next((key.rsplit(":", 1)[1] for key, job in _audio_registry().items() if key.startswith(f"file:{owner_id()}:") and job.running), "")
        ids = [item[0] for item in saved]
        if sha in ids and st.session_state.get("af_last_upload") != sha:  # a file was just added: show it (but let the user switch afterwards)
            st.session_state["af_saved"] = sha
            st.session_state["af_last_upload"] = sha
        elif running_now in ids and "af_saved" not in st.session_state:
            st.session_state["af_saved"] = running_now
        sha = st.selectbox(
            "Your audiobooks", ids, key="af_saved", format_func=lambda i: next(label for key, label, _plan in saved if key == i),
            help="Everything you have started is saved here, with its finished chapters.",
        )
        plan_loaded = next(item[2] for item in saved if item[0] == sha)
        folder = _upload_folder(sha)
        name = plan_loaded.name
        if st.button("🗑 Delete this book", key=f"af_delete_{sha}", disabled=any(j.running for k, j in _audio_registry().items() if k == f"file:{owner_id()}:{sha}"),
                     help="Remove the book and all its audio for good, then start a new one."):
            st.session_state["af_confirm_delete"] = sha
        if st.session_state.get("af_confirm_delete") == sha:
            _confirm_delete(sha, plan_loaded.info.title or plan_loaded.name)
    else:
        folder = _upload_folder(sha)
        name = uploaded.name
    registry_key = f"file:{owner_id()}:{sha}"
    job = _audio_registry().get(registry_key)
    if job is not None and not job.running and not job.handled:
        _show_result(job)
    if job is not None and (job.running or not job.handled):
        st.fragment(run_every=2 if job.running else None)(_live_body)(job)
    running = bool(job and job.running)
    plan = _load_plan(folder)
    if plan is None:
        st.caption(f"{name} · {len(data) / 1_048_576:.1f} MB")
        if st.button("📚 Read my book", type="primary", width="stretch", key="af_read"):
            bar = st.progress(0.0, text="Starting…")

            def progress(fraction: float, message: str) -> None:
                bar.progress(min(max(fraction, 0.0), 1.0), text=message)

            ok = False
            with guarded("Reading the book"):
                new_plan = prepare_audiobook(name, data, NvidiaClient(), progress)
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
    extras = c6.checkbox("Also read other sections (preface, foreword, conclusion, dedication, appendices…)", value=False, key=f"af_extras_{sha}", disabled=running or not has_extras)
    labels = {i: f"{s.label or 'Part ' + str(i + 1)}  ·  {s.words:,} words" for i, s in enumerate(plan.sections)}
    core = [i for i, s in enumerate(plan.sections) if is_core(s)]
    with st.expander(f"Sections to narrate ({len(plan.sections)})", expanded=False):
        selected = st.multiselect("Narrate these sections", list(labels), default=core, format_func=labels.get, key=f"af_sel_{sha}", disabled=running)
    chosen = BookInfo(title=title.strip(), author=author.strip(), genre=genre, language=language, mood=info.mood, detected_by=info.detected_by)
    sections = build_audio_sections(chosen, plan.sections, selected, credits, extras) if selected else []
    if sections and not running:
        set_current_keys(folder / "audio", [s.key for s in sections])  # audio of older plans is hidden at once
    words = sum(count_words(section.text) for section in sections)
    parts = sum(len(split_for_speech(section.text, NVIDIA_MAX_CHARS)) for section in sections)
    m1, m2, m3 = st.columns(3)
    m1.metric("Sections", len(sections))
    m2.metric("Words", f"{words:,}")
    m3.metric("Audio length", f"~{_clock(words / WORDS_PER_MINUTE * 60)}")
    st.caption(f"The text is spoken in {parts:,} short parts ({settings.effective_workers} at a time). A whole book takes a while; progress is saved after every section.")

    have_audio = bool(existing_audio(folder / "audio"))
    label = "🎧 Continue / update audiobook" if have_audio else "🎧 Create audiobook"
    if st.button(label, type="primary", width="stretch", disabled=running or not sections or not title.strip(), key=f"af_start_{sha}"):
        with guarded("Starting the audiobook"):
            plan.info = chosen
            _save_plan(folder, plan)
            builder = AudiobookBuilder(None, folder / "audio", NvidiaTTS(settings, voice=voice), code, sections, voice=voice, workers=settings.effective_workers)  # type: ignore[arg-type]
            new_job = AudioJob(builder)
            new_job.start()
            _audio_registry()[registry_key] = new_job
            st.rerun()
    if not title.strip():
        st.caption("Enter the book title to continue.")
    if st.button("🔄 Read the book again", key=f"af_again_{sha}", disabled=running):
        (folder / "plan.json").unlink(missing_ok=True)
        st.rerun()

    if sections:
        _sample_card(
            f"afs_{sha}", folder / "sample", title.strip(), author.strip(), genre, GENRE_STYLE.get(genre, "natural"), language, code, sections,
            lambda: NvidiaTTS(settings, voice=voice), settings,
        )
    stem = "".join(ch if ch.isalnum() else "_" for ch in (title or "book")).strip("_")[:60] or "book"
    _library_for(folder / "audio", stem, markers=True, title=title.strip(), author=author.strip(), language=code)
