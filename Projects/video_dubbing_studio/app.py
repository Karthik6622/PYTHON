"""AI Video Dubbing Studio — Streamlit entry point.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from services.audio_mixer import separation_available  # noqa: E402
from services.transcription_service import available_provider  # noqa: E402
from ui import pages, progress_panel, state, styles  # noqa: E402
from utils.cleanup import purge_old_files  # noqa: E402
from utils.video_utils import find_ffmpeg  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

st.set_page_config(page_title="AI Video Dubbing Studio", page_icon="🎬", layout="wide")
styles.apply()


@st.cache_resource
def _startup_cleanup() -> int:
    return purge_old_files(state.get_settings().previews_dir, 24)


def sidebar() -> str:
    settings = state.get_settings()
    with st.sidebar:
        st.markdown("### 🎬 Dubbing Studio")
        projects = state.get_store().list_projects()
        current = state.project()
        options = ["➕ New project"] + [pid for pid, _, _ in projects]
        labels = {pid: name for pid, name, _ in projects}
        index = options.index(current.id) if current and current.id in options else 0
        choice = st.selectbox("Project", options, index=index, format_func=lambda o: o if o == options[0] else f"{labels.get(o, o)} ({o})", disabled=state.busy())
        if choice == options[0] and current is not None and current.id in labels:
            state.set_project(None)
            st.rerun()
        elif choice != options[0] and (current is None or current.id != choice):
            state.set_project(state.get_store().load(choice))
            st.rerun()

        st.divider()
        done = pages.completed_steps()
        page = st.radio("Workflow", list(pages.PAGES), format_func=lambda p: ("✅ " if p in done else "◻️ ") + p, label_visibility="collapsed")

        st.divider()
        st.caption("Configuration")
        try:
            find_ffmpeg()
            st.caption("✅ FFmpeg")
        except Exception:
            st.caption("❌ FFmpeg not found")
        st.caption(("✅" if settings.nvidia_api_key else "❌") + " NVIDIA API key (Nemotron + Magpie TTS)")
        provider = available_provider(settings)
        st.caption(("✅ Speech-to-text: " + ("Groq Whisper" if provider == "groq" else "local faster-whisper")) if provider else "❌ Speech-to-text engine")
        st.caption(("✅" if separation_available() else "➖") + " Source separation (Demucs, optional)")
    return page


def main() -> None:
    _startup_cleanup()
    page = sidebar()
    styles.header(list(pages.PAGES), page, pages.completed_steps())
    progress_panel.render()
    pages.PAGES[page]()


main()
