"""Stop the computer from going to sleep while a long job runs.

A laptop that sleeps pauses everything on it, so a two-hour audiobook would simply stop. On Windows this asks the system to stay awake
(the screen may still turn off) for as long as the job's thread lives; on other systems it does nothing.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager

_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


@contextmanager
def keep_awake() -> Iterator[None]:
    active = False
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)  # type: ignore[attr-defined]
            active = True
        except Exception:  # noqa: BLE001 - staying awake is a convenience, never a requirement
            active = False
    try:
        yield
    finally:
        if active:
            try:
                import ctypes

                ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS)  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
