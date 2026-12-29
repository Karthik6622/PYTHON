"""Live progress for the running background job. It refreshes itself until the job ends, then reloads the page once."""

from __future__ import annotations

import time

import streamlit as st

from ui import state

_ICONS = {"pending": "⏳", "running": "🔄", "done": "✅", "failed": "❌", "skipped": "➖"}


def render() -> None:
    current = state.job()
    if current is None:
        return
    if current.finished:
        if not current.reported:
            current.reported = True
            state.save()
        if current.cancelled:
            st.warning(f"**{current.title}** was cancelled. Completed work was kept.")
        elif current.error:
            st.error(f"**{current.title}** failed: {current.error}")
        else:
            st.success(f"**{current.title}** finished in {time.time() - current.started_at:.0f}s.")
        return
    _live()


@st.fragment(run_every=1.0)
def _live() -> None:
    current = state.job()
    if current is None:
        return
    if current.finished:
        st.rerun()  # full rerun so every page shows the new results
    with st.container(border=True):
        top, button = st.columns([5, 1])
        top.markdown(f"**{current.title}** · running for {time.time() - current.started_at:.0f}s")
        if button.button("Cancel", key="cancel_job", width="stretch", disabled=current.cancel.cancelled):
            current.cancel.cancel()
        for stage in current.progress.snapshot():
            if stage.status == "pending":
                continue
            st.markdown(f"{_ICONS.get(stage.status, '')} **{stage.name}** — {stage.message}")
            if stage.status == "running":
                st.progress(stage.fraction)
        if current.cancel.cancelled:
            st.caption("Cancelling after the current step finishes…")
