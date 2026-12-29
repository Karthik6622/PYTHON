"""Exceptions. Every message is safe to show to the user (no keys, no raw tracebacks)."""

from __future__ import annotations


class DubbingError(RuntimeError):
    """Base class for all expected failures."""


class ValidationError(DubbingError):
    """The user's input (file, transcript, setting) is not usable."""


class MediaError(DubbingError):
    """FFmpeg / media inspection failed."""


class InsufficientDiskSpace(DubbingError):
    """Not enough free disk space for the requested operation."""


class NemotronError(DubbingError):
    """NVIDIA Nemotron video understanding failed."""


class TranscriptionError(DubbingError):
    """Speech-to-text failed."""


class EmptyTranscriptError(TranscriptionError):
    """No speech was found in the audio."""


class TTSError(DubbingError):
    """Voice generation failed."""


class TransientTTSError(TTSError):
    """Voice generation failed in a way that is worth retrying (busy, timeout)."""


class SyncError(DubbingError):
    """The voiceover could not be placed on the timeline."""


class RenderError(DubbingError):
    """Final video rendering or validation failed."""


class JobCancelled(DubbingError):
    """The user cancelled the running job."""
