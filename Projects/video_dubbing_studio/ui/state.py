"""Shared UI state: settings, store, current project and the running background job."""

from __future__ import annotations

import logging
from pathlib import Path

import streamlit as st

from config import Settings, load_settings
from models.job_models import STAGES, BackgroundJob, Project
from services.pipeline import Pipeline
from services.project_store import ProjectStore

LOGGER = logging.getLogger("dubbing.ui")


@st.cache_resource
def get_settings() -> Settings:
    settings = load_settings()
    settings.ensure_dirs()
    return settings


@st.cache_resource
def get_store() -> ProjectStore:
    return ProjectStore(get_settings())


def get_pipeline() -> Pipeline:
    return Pipeline(get_settings(), get_store())


def project() -> Project | None:
    return st.session_state.get("project")


def set_project(value: Project | None) -> None:
    st.session_state["project"] = value
    st.session_state.pop("editor_version", None)


def save() -> None:
    current = project()
    if current is not None:
        get_store().save(current)


def job() -> BackgroundJob | None:
    return st.session_state.get("job")


def busy() -> bool:
    current = job()
    return current is not None and current.running


def start_job(title: str, target, stages: tuple[str, ...] = STAGES) -> None:
    """Start work in a background thread. Prevents duplicate runs when the user clicks twice or refreshes."""
    if busy():
        st.warning("Another step is still running. Wait for it to finish or cancel it.")
        return
    st.session_state["job"] = BackgroundJob(title, target, stages).start()
    st.rerun()


def file_ready(path: str | Path | None) -> bool:
    return bool(path) and Path(path).exists() and Path(path).stat().st_size > 0
