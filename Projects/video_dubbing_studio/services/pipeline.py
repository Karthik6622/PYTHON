"""Orchestrates the services into the eleven workflow stages. Each method is safe to re-run and keeps completed work."""

from __future__ import annotations

import logging
from pathlib import Path

from config import Settings
from models.errors import EmptyTranscriptError, NemotronError, TTSError, ValidationError
from models.job_models import STAGES, CancelToken, JobProgress, Project
from models.schemas import SegmentReport
from services import transcript_processor
from services.audio_mixer import AudioMixer, separate_background
from services.audio_sync_service import AudioSyncService, VoiceTrack
from services.nemotron_video_service import NemotronVideoService
from services.project_store import ProjectStore
from services.transcription_service import TranscriptionService
from services.tts_service import MagpieTTSService, SegmentSynthesizer, segment_clip_path
from services.video_audio_extractor import extract_original_audio, extract_stt_audio
from services.video_renderer import decode_mono, measure_speech_onsets, render_video, validate_output
from services.voice_manager import resolve_voice
from utils.cleanup import clear_work_dir
from utils.file_validator import safe_name
from utils.timestamp_utils import validate_segments
from utils.video_utils import inspect_video

LOGGER = logging.getLogger("dubbing.pipeline")
(S_UPLOAD, S_INFO, S_AUDIO, S_ANALYZE, S_TRANSCRIBE, S_PREPARE, S_TTS, S_SYNC, S_MIX, S_RENDER, S_VALIDATE) = STAGES


def base_name(project: Project) -> str:
    stem = Path(project.video.filename).stem if project.video else (project.name or "video")
    return safe_name(stem + ".x").rsplit(".", 1)[0]


class Pipeline:
    def __init__(self, settings: Settings, store: ProjectStore) -> None:
        self.settings = settings
        self.store = store

    # -- stages 2-3 ---------------------------------------------------------------
    def ingest(self, project: Project, source: Path, progress: JobProgress, cancel: CancelToken | None = None, original_name: str = "") -> Project:
        progress.done(S_UPLOAD, "Upload saved")
        progress.update(S_INFO, 0.0, "Reading video information")
        info = inspect_video(source)
        if original_name:
            info.filename = Path(original_name).name
        if info.duration > self.settings.max_video_minutes * 60:
            raise ValidationError(f"The video is {info.duration / 60:.0f} minutes long. The limit is {self.settings.max_video_minutes} minutes (MAX_VIDEO_MINUTES).")
        project.video = info
        project.name = project.name or Path(info.filename).stem
        progress.done(S_INFO, f"{info.width}x{info.height}, {info.duration:.1f}s")
        progress.update(S_AUDIO, 0.0, "Extracting audio")
        stt = extract_stt_audio(info, project.root / "speech_16k.wav", cancel)
        original = extract_original_audio(info, project.root / "original_audio.wav", self.settings.audio_sample_rate, cancel)
        project.stt_audio_path = str(stt) if stt else ""
        project.audio_path = str(original) if original else ""
        progress.done(S_AUDIO, "Audio extracted" if stt else "This video has no audio track")
        self.store.save(project)
        return project

    # -- stage 4 -------------------------------------------------------------------
    def analyze(self, project: Project, progress: JobProgress, cancel: CancelToken | None = None) -> Project:
        self._need_video(project)
        service = NemotronVideoService(self.settings)
        project.analysis = service.analyze(
            project.video, project.segments or None,
            lambda fraction, message: progress.update(S_ANALYZE, fraction, message), cancel,
        )
        progress.done(S_ANALYZE, f"{project.analysis.frames_analyzed} frames analysed, {len(project.analysis.scenes)} scenes")
        self.store.save(project)
        return project

    # -- stages 5-6 ----------------------------------------------------------------
    def transcribe(self, project: Project, progress: JobProgress, cancel: CancelToken | None = None, review: bool = True) -> Project:
        self._need_video(project)
        if not project.stt_audio_path or not Path(project.stt_audio_path).exists():
            raise EmptyTranscriptError("This video has no audio track, so there is nothing to transcribe. Add the sentences yourself in the Transcript Editor.")
        result = TranscriptionService(self.settings).transcribe(
            Path(project.stt_audio_path), project.video.duration,
            lambda fraction, message: progress.update(S_TRANSCRIBE, fraction, message), cancel,
        )
        progress.done(S_TRANSCRIBE, f"{result.provider}: {len(result.segments)} raw segments")
        progress.update(S_PREPARE, 0.0, "Building sentence-level segments")
        segments = transcript_processor.build_segments(result.segments, duration=project.video.duration)
        notes: list[str] = []
        if review and self.settings.nvidia_api_key:
            try:
                segments, notes = NemotronVideoService(self.settings).review_transcript(
                    segments, project.analysis, lambda fraction, message: progress.update(S_PREPARE, 0.3 + 0.7 * fraction, message), cancel,
                )
            except NemotronError as exc:
                notes = [f"Nemotron review skipped: {exc}"]
                LOGGER.warning("Transcript review skipped: %s", exc)
        elif review:
            notes = ["Nemotron review skipped: NVIDIA_API_KEY is not set."]
        project.segments = segments
        project.transcript_provider = result.provider
        project.review_notes = notes
        project.transcript_saved = False
        for seg in segments:
            project.voice.speaker_voices.setdefault(seg.speaker, "")
        progress.done(S_PREPARE, f"{len(segments)} segments ready for review")
        self.store.save(project)
        return project

    # -- stage 7 -------------------------------------------------------------------
    def generate_voiceover(self, project: Project, progress: JobProgress, cancel: CancelToken | None = None) -> Project:
        self._need_video(project)
        if not project.segments:
            raise ValidationError("There is no transcript yet. Generate or add transcript segments first.")
        problems = validate_segments(project.segments, project.video.duration)
        if problems:
            raise ValidationError("Fix the transcript first: " + " ".join(problems[:3]))
        synth = SegmentSynthesizer(MagpieTTSService(self.settings), project.tts_dir)
        try:
            reports, _ = synth.generate(project.segments, project.voice, lambda fraction, message: progress.update(S_TTS, fraction, message), cancel)
        except Exception:
            self.store.save(project)  # finished clips stay cached on disk
            raise
        project.reports = reports
        self.store.save(project)
        failed = [r for r in reports if r.status != "completed"]
        if failed:
            raise TTSError(f"{len(failed)} of {len(reports)} segments could not be generated (first problem: {failed[0].error or 'unknown'}). Completed segments were kept; run it again to retry only the missing ones.")
        progress.done(S_TTS, f"{len(reports)} segments generated")
        return project

    def segment_clips(self, project: Project) -> dict[int, Path]:
        rate = self.settings.tts_sample_rate
        clips = {}
        for seg in project.segments:
            name = resolve_voice(project.voice.language, project.voice.voice_for(seg.speaker))
            path = segment_clip_path(project.tts_dir, project.voice.language, name, seg.text, rate)
            if path.exists():
                clips[seg.id] = path
        return clips

    # -- stages 8-11 ---------------------------------------------------------------
    def synchronize_and_render(self, project: Project, progress: JobProgress, cancel: CancelToken | None = None) -> Project:
        self._need_video(project)
        video = project.video
        rate = self.settings.audio_sample_rate
        clips = self.segment_clips(project)
        project.reports = project.reports or [SegmentReport(s.id, s.text, "", s.start, s.end) for s in project.segments]

        progress.update(S_SYNC, 0.0, "Placing segments on the timeline")
        result = AudioSyncService(rate).build(
            project.segments, clips, project.reports, project.voice, project.sync, video.duration, project.work_dir,
            lambda fraction, message: progress.update(S_SYNC, fraction, message), cancel,
        )
        project.reports = result.reports
        project.sync_warnings = result.warnings
        extra = result.overflow_seconds if project.output.extend_video else 0.0
        if result.overflow_seconds > 0.01 and not project.output.extend_video:
            self.store.save(project)
            raise ValidationError(f"The last sentence ends {result.overflow_seconds:.2f}s after the video. Enable 'Extend the video' so it is not cut, or shorten the transcript.")
        progress.done(S_SYNC, result.status)

        total = result.total_samples + int(round(extra * rate))
        track = VoiceTrack(result.clips, rate)
        mixer = AudioMixer(rate)
        out_dir = project.output_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        name = base_name(project)

        progress.update(S_MIX, 0.0, "Preparing audio")
        voiceover = mixer.write_voiceover(track, total, project.mix.voice_volume, out_dir / f"{name}_voiceover.wav", cancel)
        project.voiceover_wav = str(voiceover)
        background = None
        if project.mix.mode == "replace_separated" and project.audio_path:
            progress.update(S_MIX, 0.05, "Separating original speech from music and effects")
            background = separate_background(Path(project.audio_path), project.work_dir / "separated", cancel)
        windows = [(s.start - 0.1, s.end + 0.1) for s in project.segments] + [(r.placed_start, r.placed_end) for r in result.reports]
        mix_report = mixer.mix(
            track, total, project.mix, project.work_dir / "mixed_audio.wav", Path(project.audio_path) if project.audio_path else None,
            background, windows, lambda fraction, message: progress.update(S_MIX, 0.1 + 0.9 * fraction, message), cancel,
        )
        progress.done(S_MIX, f"Peak {mix_report.peak_dbfs:.1f} dBFS")

        progress.update(S_RENDER, 0.0, "Rendering with FFmpeg")
        final = render_video(video, project.work_dir / "mixed_audio.wav", out_dir / f"{name}_dubbed.mp4", project.output, project.mix.normalize, self.settings.target_loudness, extra, cancel)
        progress.done(S_RENDER, final.name)

        progress.update(S_VALIDATE, 0.0, "Checking output and synchronisation")
        info = validate_output(final, video.duration + extra)
        starts = [r.placed_start for r in result.reports]
        previous_ends = [None] + [r.placed_end for r in result.reports[:-1]]
        onsets = measure_speech_onsets(decode_mono(voiceover), starts, not_before=previous_ends)
        measured = [abs(o) * 1000 for o in onsets if o is not None]
        info["sync_check"] = {
            "checked": len(measured), "total": len(onsets),
            "max_offset_ms": round(max(measured), 1) if measured else None,
            "mean_offset_ms": round(sum(measured) / len(measured), 1) if measured else None,
        }
        info["sync_status"] = result.status
        info["voice"] = project.voice.default_voice
        project.final_video = str(final)
        project.validation = info
        progress.done(S_VALIDATE, "Output is a valid MP4")
        clear_work_dir(project.work_dir)
        self.store.save(project)
        return project

    @staticmethod
    def _need_video(project: Project) -> None:
        if not project.video:
            raise ValidationError("Upload a video first.")
