"""The eight workflow sections of the studio."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import streamlit as st

from models.errors import DubbingError
from models.schemas import Segment
from services import transcript_processor as tp
from services.audio_mixer import MODES, separation_available
from services.pipeline import base_name
from services.transcription_service import available_provider
from services.tts_service import MagpieTTSService, SegmentSynthesizer
from services.voice_manager import LANGUAGES, language_label, list_voices, voice_names
from ui import state
from ui.styles import metrics_row
from utils.file_validator import save_upload
from utils.timestamp_utils import format_clock, normalize_segments, parse_time, validate_segments

LOGGER = logging.getLogger("dubbing.ui")


def _mb(size: int) -> str:
    return f"{size / 1048576:.1f} MB"


def _cell(value) -> str:
    """Editor cell as clean text; new rows contain pandas NA values."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    return str(value).strip()


def _need_video() -> bool:
    if state.project() is None or state.project().video is None:
        st.info("Upload a video in **1 · Video Upload** first.")
        return False
    return True


# --------------------------------------------------------------------------- 1. upload
def upload_page() -> None:
    st.subheader("1 · Video Upload")
    settings = state.get_settings()
    project = state.project()
    st.caption(f"Supported: MP4, MOV, MKV, AVI, WEBM · maximum {settings.max_upload_mb} MB and {settings.max_video_minutes} minutes (configurable in .env).")
    uploaded = st.file_uploader("Choose a video", type=["mp4", "mov", "mkv", "avi", "webm"], disabled=state.busy())
    if uploaded is not None and st.button("🚀 Start new project with this video", type="primary", disabled=state.busy()):
        store = state.get_store()
        new = store.create(Path(uploaded.name).stem)
        try:
            source = save_upload(uploaded, uploaded.name, new.root, settings.max_upload_mb)
        except DubbingError as exc:
            st.error(str(exc))
            return
        state.set_project(new)
        store.save(new)
        pipeline = state.get_pipeline()
        name = uploaded.name
        state.start_job("Preparing video", lambda progress, cancel: pipeline.ingest(new, source, progress, cancel, original_name=name))

    if project and project.video:
        info = project.video
        st.divider()
        metrics_row([("File", info.filename), ("Duration", format_clock(info.duration)), ("Resolution", f"{info.width}×{info.height}"),
                     ("Frame rate", f"{info.fps:.2f} fps"), ("Size", _mb(info.size_bytes))])
        st.write("")
        left, right = st.columns([3, 2])
        left.video(info.path)
        with right:
            st.markdown(f"**Video codec:** {info.video_codec} ({info.pixel_format or 'n/a'})")
            if info.has_audio:
                st.markdown(f"**Audio:** {info.audio_codec}, {info.audio_rate} Hz, {info.audio_channels} ch")
                st.success("Audio extracted for transcription and mixing." if project.stt_audio_path else "Audio not extracted yet.")
            else:
                st.warning("This video has **no audio track**. There is nothing to transcribe automatically: add the narration in the Transcript Editor, and the AI voice will be the only audio.")


# --------------------------------------------------------------------------- 2. analysis
def analysis_page() -> None:
    st.subheader("2 · Video Analysis (NVIDIA Nemotron)")
    if not _need_video():
        return
    settings, project = state.get_settings(), state.project()
    st.caption(f"Model: `{settings.nemotron_model}` · frames are sampled at scene changes and spread evenly, {settings.frames_per_chunk} per {settings.chunk_seconds:.0f}s section.")
    st.caption("This step is optional: transcription, voiceover and rendering work without it.")
    if not settings.nvidia_api_key:
        st.error("NVIDIA_API_KEY is not set in `.env`, so video analysis is unavailable.")
    pipeline = state.get_pipeline()
    label = "Re-analyze video" if project.analysis else "🔍 Analyze video with Nemotron"
    if st.button(label, type="primary", disabled=state.busy() or not settings.nvidia_api_key):
        state.start_job("Video analysis", lambda progress, cancel: pipeline.analyze(project, progress, cancel))
    if project.segments and not project.analysis:
        st.caption("Your transcript will be passed to Nemotron as context.")

    analysis = project.analysis
    if not analysis:
        return
    st.markdown("#### Summary")
    st.write(analysis.video_summary or "_No summary returned._")
    metrics_row([("Frames analysed", str(analysis.frames_analyzed)), ("Scenes", str(len(analysis.scenes))), ("Speakers", str(len(analysis.speakers)))])
    if analysis.scenes:
        st.markdown("#### Scenes")
        st.dataframe(pd.DataFrame([{"Start": format_clock(s.start), "End": format_clock(s.end), "Description": s.description} for s in analysis.scenes]), hide_index=True, width="stretch")
    cols = st.columns(2)
    if analysis.speakers:
        cols[0].markdown("#### Speakers")
        cols[0].dataframe(pd.DataFrame([{"Speaker": s.speaker_id, "Description": s.description} for s in analysis.speakers]), hide_index=True, width="stretch")
    if analysis.visible_text:
        cols[1].markdown("#### On-screen text and terms")
        cols[1].write(", ".join(analysis.visible_text))


# --------------------------------------------------------------------------- 3. transcript
def transcript_page() -> None:
    st.subheader("3 · Transcript Editor")
    if not _need_video():
        return
    settings, project = state.get_settings(), state.project()
    provider = available_provider(settings)
    pipeline = state.get_pipeline()
    left, right = st.columns([3, 2])
    with left:
        if project.video.has_audio:
            if provider:
                st.caption(f"Speech recognition: **{'Groq Whisper large-v3' if provider == 'groq' else 'local faster-whisper (' + settings.local_whisper_model + ')'}** with word timestamps. "
                           "Nemotron then checks names and terms against the video.")
            else:
                st.error("No speech-to-text engine is configured. Add GROQ_API_KEY to `.env`, or run `pip install faster-whisper`.")
            review = st.checkbox("Let Nemotron correct recognition errors using the video context", value=bool(settings.nvidia_api_key), disabled=not settings.nvidia_api_key)
            if st.button("📝 Generate transcript", type="primary", disabled=state.busy() or not provider):
                if project.segments and project.transcript_saved:
                    st.session_state["confirm_retranscribe"] = True
                else:
                    state.start_job("Transcription", lambda progress, cancel: pipeline.transcribe(project, progress, cancel, review))
            if st.session_state.get("confirm_retranscribe"):
                st.warning("This replaces your saved, edited transcript.")
                if st.button("Yes, replace it"):
                    st.session_state.pop("confirm_retranscribe")
                    state.start_job("Transcription", lambda progress, cancel: pipeline.transcribe(project, progress, cancel, review))
    with right:
        if project.transcript_provider:
            st.caption(f"Transcribed with {project.transcript_provider}.")
        if project.review_notes:
            with st.expander(f"Nemotron review ({len(project.review_notes)} notes)"):
                for note in project.review_notes:
                    st.write("• " + note)

    st.markdown("Edit text, speakers and times (seconds or mm:ss). Add rows with **+**, delete rows by selecting them and pressing **Delete**.")
    rows = [{"id": s.id, "start": f"{s.start:.2f}", "end": f"{s.end:.2f}", "speaker": s.speaker, "text": s.text} for s in project.segments]
    frame = pd.DataFrame(rows or [], columns=["id", "start", "end", "speaker", "text"]).astype({"start": "string", "end": "string", "speaker": "string", "text": "string"})
    version = st.session_state.setdefault("editor_version", 0)
    edited = st.data_editor(
        frame, key=f"editor_{project.id}_{version}", num_rows="dynamic", hide_index=True, width="stretch", disabled=state.busy(),
        column_config={
            "id": st.column_config.NumberColumn("#", disabled=True, width="small"),
            "start": st.column_config.TextColumn("Start (s)", width="small"),
            "end": st.column_config.TextColumn("End (s)", width="small"),
            "speaker": st.column_config.TextColumn("Speaker", width="small"),
            "text": st.column_config.TextColumn("Text", width="large"),
        },
    )
    save_col, status_col = st.columns([1, 4])
    if save_col.button("💾 Save Transcript", type="primary", disabled=state.busy()):
        try:
            segments = []
            for index, row in enumerate(edited.to_dict("records"), start=1):
                text = _cell(row.get("text"))
                if not text:
                    continue
                segments.append(Segment(index, parse_time(_cell(row.get("start")) or 0), parse_time(_cell(row.get("end")) or 0), _cell(row.get("speaker")) or "speaker_1", text))
            problems = validate_segments(sorted(segments, key=lambda s: s.start), project.video.duration)
            if problems:
                status_col.error("Please fix: " + " ".join(problems[:4]))
            else:
                project.segments = normalize_segments(segments, project.video.duration)
                project.transcript_saved = True
                for seg in project.segments:
                    project.voice.speaker_voices.setdefault(seg.speaker, "")
                state.save()
                st.session_state["editor_version"] = version + 1
                st.toast(f"Transcript saved ({len(project.segments)} segments).")
                st.rerun()
        except DubbingError as exc:
            status_col.error(str(exc))
    if project.segments:
        status_col.caption("✅ Saved — this transcript will be used for the voiceover." if project.transcript_saved else "⚠️ Not saved yet. Review it, then press Save Transcript.")

        st.markdown("#### Replay a section of the original video")
        choice = st.selectbox("Segment", project.segments, format_func=lambda s: f"#{s.id} [{format_clock(s.start)}–{format_clock(s.end)}] {s.text[:80]}")
        if choice:
            st.video(project.video.path, start_time=int(choice.start), end_time=int(choice.end) + 1)


# --------------------------------------------------------------------------- 4. voices
def voice_page() -> None:
    st.subheader("4 · AI Voice Selection")
    if not _need_video():
        return
    settings, project = state.get_settings(), state.project()
    voice = project.voice
    st.caption("Voices come from the NVIDIA Magpie multilingual TTS used by AI Book Studio. The service does not publish gender or accent details, so none are shown.")
    codes = list(LANGUAGES.values())
    voice.language = st.selectbox("Language", codes, index=codes.index(voice.language) if voice.language in codes else 0, format_func=language_label, disabled=state.busy())
    names = voice_names(voice.language)
    if voice.default_voice not in names:
        voice.default_voice = names[0]
    voice.default_voice = st.selectbox("Voice for the whole video", names, index=names.index(voice.default_voice), disabled=state.busy())

    speakers = sorted({s.speaker for s in project.segments})
    if len(speakers) > 1:
        st.markdown("#### Voices per speaker")
        for speaker in speakers:
            current = voice.speaker_voices.get(speaker) or ""
            options = ["(same as whole video)"] + names
            picked = st.selectbox(speaker, options, index=options.index(current) if current in options else 0, key=f"spk_{speaker}", disabled=state.busy())
            voice.speaker_voices[speaker] = "" if picked == options[0] else picked
    voice.speed = st.slider("Speaking speed", 0.8, 1.25, float(voice.speed), 0.05, help="Applied by pitch-preserving time-stretching after generation (the TTS API has no speed parameter).", disabled=state.busy())
    st.caption("Pitch control is not offered because the TTS API does not support it. English voices offer style variants such as *Calm*, *Neutral* or *Happy*.")
    state.save()

    st.markdown("#### Play a sample")
    sample_text = st.text_input("Sample sentence", value=(project.segments[0].text if project.segments else "Welcome to this demonstration of AI voice dubbing.")[:300])
    sample_voice = st.selectbox("Voice to preview", names, index=names.index(voice.default_voice), key="sample_voice")
    if st.button("▶ Play Sample", disabled=not settings.nvidia_api_key or not sample_text.strip()):
        try:
            with st.spinner("Generating sample…"):
                path = SegmentSynthesizer(MagpieTTSService(settings), settings.previews_dir).sample(sample_text, voice.language, sample_voice)
            st.audio(str(path))
        except DubbingError as exc:
            st.error(str(exc))
    with st.expander(f"All {len(names)} voices for {language_label(voice.language)}"):
        st.dataframe(pd.DataFrame([{"Voice": v.name, "Voice ID": v.voice_id, "Language": language_label(v.language), "Style": v.style or "default"} for v in list_voices(voice.language)]), hide_index=True, width="stretch")


# --------------------------------------------------------------------------- 5. generation
def generation_page() -> None:
    st.subheader("5 · Voiceover Generation")
    if not _need_video():
        return
    settings, project = state.get_settings(), state.project()
    if not project.segments:
        st.info("Create or generate a transcript first.")
        return
    if not project.transcript_saved:
        st.warning("The transcript has not been saved. Save it in the Transcript Editor so your edits are used.")
    st.caption("Each segment is generated separately and cached: after editing one sentence, only that sentence is generated again.")
    pipeline = state.get_pipeline()
    if st.button("🎙️ Generate AI voiceover", type="primary", disabled=state.busy() or not settings.nvidia_api_key or not project.transcript_saved):
        state.start_job("Voiceover generation", lambda progress, cancel: pipeline.generate_voiceover(project, progress, cancel))
    if not settings.nvidia_api_key:
        st.error("NVIDIA_API_KEY is not set in `.env`.")
    if project.reports:
        done = sum(r.status == "completed" for r in project.reports)
        metrics_row([("Segments", str(len(project.reports))), ("Generated", str(done)), ("Failed", str(sum(r.status == 'failed' for r in project.reports))),
                     ("Speech length", format_clock(sum(r.generated_audio_duration for r in project.reports)))])
        st.dataframe(pd.DataFrame([{
            "#": r.segment_id, "Text": r.text, "Voice": r.voice_id.split(".", 2)[-1] if r.voice_id else "", "Slot (s)": round(r.target_end - r.target_start, 2),
            "Speech (s)": round(r.generated_audio_duration, 2), "Fits": "yes" if r.generated_audio_duration <= (r.target_end - r.target_start) else "longer",
            "Status": r.status, "Error": r.error,
        } for r in project.reports]), hide_index=True, width="stretch")
        clips = pipeline.segment_clips(project)
        if clips:
            pick = st.selectbox("Listen to a segment", [s for s in project.segments if s.id in clips], format_func=lambda s: f"#{s.id} {s.text[:80]}")
            if pick:
                st.audio(str(clips[pick.id]))


# --------------------------------------------------------------------------- 6. sync & mix
def sync_page() -> None:
    st.subheader("6 · Synchronization and Audio Mixing")
    if not _need_video():
        return
    project = state.project()
    sync, mix, output = project.sync, project.mix, project.output
    disabled = state.busy()

    st.markdown("#### Timing")
    sync.mode = st.radio("When a generated sentence is longer than the original", ["natural", "strict"], index=0 if sync.mode == "natural" else 1, horizontal=True, disabled=disabled,
                         format_func=lambda m: "Prioritize natural speech" if m == "natural" else "Prioritize strict timing")
    st.caption("Speech is never cut. *Natural*: speed up at most to the limit below, use following silence, then move later sentences slightly. "
               "*Strict*: every sentence starts exactly at its original time; speed up further, and report any remaining overlap.")
    c1, c2, c3 = st.columns(3)
    sync.max_speedup = c1.slider("Natural speed-up limit", 1.0, 1.5, float(sync.max_speedup), 0.05, disabled=disabled)
    sync.strict_max_speedup = c2.slider("Strict speed-up limit", 1.0, 2.0, float(sync.strict_max_speedup), 0.05, disabled=disabled)
    sync.min_gap = c3.slider("Minimum pause between sentences (s)", 0.0, 0.5, float(sync.min_gap), 0.02, disabled=disabled)

    st.markdown("#### Original audio")
    has_audio = project.video.has_audio
    modes = list(MODES) if has_audio else ["mute"]
    mix.mode = mix.mode if mix.mode in modes else modes[0]
    mix.mode = st.radio("Mix mode", modes, index=modes.index(mix.mode), format_func=lambda m: MODES[m], disabled=disabled)
    if mix.mode == "replace_separated" and not separation_available():
        st.error("Source separation (Demucs) is not installed, so original speech cannot be removed while keeping music. Install it with `pip install demucs`, or choose another mode.")
    if not has_audio:
        st.info("The video has no audio track: the AI voice will be the only audio.")
    c1, c2, c3 = st.columns(3)
    mix.voice_volume = c1.slider("AI voice volume", 0.0, 2.0, float(mix.voice_volume), 0.05, disabled=disabled)
    if mix.mode in ("duck", "mix"):
        mix.original_volume = c2.slider("Original audio volume", 0.0, 2.0, float(mix.original_volume), 0.05, disabled=disabled)
    if mix.mode == "replace_separated":
        mix.background_volume = c2.slider("Music & effects volume", 0.0, 2.0, float(mix.background_volume), 0.05, disabled=disabled)
    if mix.mode == "duck":
        mix.duck_db = c3.slider("Lower original while AI speaks (dB)", -40.0, 0.0, float(mix.duck_db), 1.0, disabled=disabled)
    mix.normalize = st.checkbox("Loudness normalization (EBU R128) and peak limiting", value=mix.normalize, disabled=disabled)

    with st.expander("Output settings"):
        c1, c2, c3 = st.columns(3)
        output.crf = c1.slider("Video quality (CRF, used only when re-encoding)", 14, 28, int(output.crf), disabled=disabled)
        presets = ["ultrafast", "veryfast", "fast", "medium", "slow"]
        output.preset = c2.selectbox("Encoder preset", presets, index=presets.index(output.preset) if output.preset in presets else 3, disabled=disabled)
        rates = ["128k", "192k", "256k", "320k"]
        output.audio_bitrate = c3.selectbox("AAC bitrate", rates, index=rates.index(output.audio_bitrate) if output.audio_bitrate in rates else 1, disabled=disabled)
        output.extend_video = st.checkbox("If the voiceover runs past the end, extend the video by holding the last frame", value=output.extend_video, disabled=disabled)
        st.caption("H.264 videos are stream-copied (no quality loss). Other codecs are re-encoded to H.264. Audio: AAC, 48 kHz.")
    state.save()

    pipeline = state.get_pipeline()
    ready = bool(project.segments) and len(pipeline.segment_clips(project)) == len(project.segments)
    if not ready:
        st.info("Generate the voiceover for every segment first (section 5).")
    blocked = mix.mode == "replace_separated" and not separation_available()
    if st.button("🎬 Synchronize, mix and render", type="primary", disabled=disabled or not ready or blocked):
        state.start_job("Synchronize, mix and render", lambda progress, cancel: pipeline.synchronize_and_render(project, progress, cancel))
    if project.sync_warnings:
        with st.expander(f"Synchronization notes ({len(project.sync_warnings)})", expanded=True):
            for warning in project.sync_warnings:
                st.write("• " + warning)


# --------------------------------------------------------------------------- 7. preview
def preview_page() -> None:
    st.subheader("7 · Final Video Preview")
    if not _need_video():
        return
    project = state.project()
    if not state.file_ready(project.final_video):
        st.info("Render the final video in section 6 first.")
        return
    v = project.validation
    check = v.get("sync_check", {})
    metrics_row([("Original duration", format_clock(project.video.duration) + f" ({project.video.duration:.2f}s)"),
                 ("Final duration", format_clock(v.get("duration", 0)) + f" ({v.get('duration', 0):.2f}s)"),
                 ("Voice", project.voice.default_voice), ("Segments", str(len(project.segments)))])
    st.write("")
    metrics_row([("Sync status", v.get("sync_status", "n/a")),
                 ("Measured start error", f"max {check['max_offset_ms']} ms" if check.get("max_offset_ms") is not None else "n/a"),
                 ("Resolution", f"{v.get('width')}×{v.get('height')}"), ("File size", _mb(v.get("size_bytes", 0)))])
    st.write("")
    dubbed, original, side = st.tabs(["Dubbed video", "Original video", "Side by side"])
    dubbed.video(project.final_video)
    original.video(project.video.path)
    with side:
        a, b = st.columns(2)
        a.caption("Original")
        a.video(project.video.path)
        b.caption("Dubbed")
        b.video(project.final_video)
    if project.reports:
        with st.expander("Segment synchronization report"):
            st.dataframe(pd.DataFrame([{
                "#": r.segment_id, "Original start": round(r.target_start, 2), "Placed start": round(r.placed_start, 2), "Placed end": round(r.placed_end, 2),
                "Speed": r.speed_factor, "Sync": r.sync_status, "Notes": " ".join(r.warnings),
            } for r in project.reports]), hide_index=True, width="stretch")
    st.caption(f"Measured start error: where each AI sentence actually begins in the voice track compared with its planned time ({check.get('checked', 0)} of {check.get('total', 0)} sentences measured).")


# --------------------------------------------------------------------------- 8. downloads
def download_page() -> None:
    st.subheader("8 · Download Center")
    if not _need_video():
        return
    project = state.project()
    name = base_name(project)
    valid = bool(project.validation.get("valid")) and state.file_ready(project.final_video)
    if valid:
        with open(project.final_video, "rb") as handle:
            st.download_button("⬇ Download Final Video", handle, file_name=f"{name}_dubbed.mp4", mime="video/mp4", type="primary", width="stretch")
    else:
        st.info("The final video is available after a successful, validated render (section 6).")
    c1, c2 = st.columns(2)
    if state.file_ready(project.voiceover_wav):
        with open(project.voiceover_wav, "rb") as handle:
            c1.download_button("Voiceover audio (WAV)", handle, file_name=f"{name}_voiceover.wav", mime="audio/wav", width="stretch")
    else:
        c1.button("Voiceover audio (WAV)", disabled=True, width="stretch")
    has_text = bool(project.segments)
    c2.download_button("Transcript (TXT)", tp.to_txt(project.segments) if has_text else "", file_name=f"{name}_transcript.txt", mime="text/plain", disabled=not has_text, width="stretch")
    c1.download_button("Transcript with timestamps (SRT)", tp.to_srt(project.segments) if has_text else "", file_name=f"{name}_transcript.srt", mime="application/x-subrip", disabled=not has_text, width="stretch")
    c2.download_button("Transcript (JSON)", tp.to_json(project.segments, include_words=True) if has_text else "", file_name=f"{name}_transcript.json", mime="application/json", disabled=not has_text, width="stretch")


PAGES = {
    "1 · Video Upload": upload_page,
    "2 · Video Analysis": analysis_page,
    "3 · Transcript Editor": transcript_page,
    "4 · AI Voice Selection": voice_page,
    "5 · Voiceover Generation": generation_page,
    "6 · Sync & Audio Mixing": sync_page,
    "7 · Final Video Preview": preview_page,
    "8 · Download Center": download_page,
}


def completed_steps() -> set[str]:
    project = state.project()
    done: set[str] = set()
    if not project:
        return done
    names = list(PAGES)
    if project.video:
        done.add(names[0])
    if project.analysis:
        done.add(names[1])
    if project.transcript_saved:
        done.update(names[2:4])
    if project.reports and all(r.status == "completed" for r in project.reports):
        done.add(names[4])
    if project.validation.get("valid"):
        done.update(names[5:])
    return done
