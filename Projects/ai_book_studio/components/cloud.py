"""Cloud backup in the app: restores accounts and a user's saved work on a fresh server, keeps new work backed up, shows the state."""

from __future__ import annotations

import time

import streamlit as st

import config
from components.state import get_storage
from services.cloud_store import CloudSettings, GitHubStore, get_cloud_settings
from services.cloud_sync import CloudSync, SyncManager


@st.cache_resource
def _build(token: str, repo: str, branch: str, base: str) -> SyncManager:
    settings = CloudSettings(token=token, repo=repo, branch=branch, base=base)
    storage = get_storage()
    sync = CloudSync(
        GitHubStore(settings),
        settings.base,
        config.PROJECTS_DIR,
        config.DATA_DIR,
        lambda owner: [item["id"] for item in storage.list_projects(owner=owner)],
        config.USERS_DB,
        config.DATA_DIR / "cloud_state.json",
    )
    return SyncManager(sync)


_OFF = SyncManager(None)


def manager() -> SyncManager:
    """Read the settings on every run, so adding the token later switches the backup on without a stale "off" being remembered."""
    settings = get_cloud_settings()
    if not settings.enabled:
        return _OFF
    return _build(settings.token, settings.repo, settings.branch, settings.base)

def startup() -> None:
    """Before sign-in: a server with an empty disk gets its accounts and login sessions back."""
    manager().restore_accounts_once()


def attach(owner: str) -> None:
    manager().attach(owner)


def is_restoring(owner: str) -> bool:
    return manager().status(owner).restoring


def forget_project(owner: str, project_id: str) -> None:
    manager().forget_project(owner, project_id)


def forget_audiobook(owner: str, book_id: str) -> None:
    manager().forget_audiobook(owner, book_id)


def kick() -> None:
    manager().kick()


def _ago(epoch: float) -> str:
    seconds = max(0, int(time.time() - epoch))
    if seconds < 90:
        return "just now"
    if seconds < 5400:
        return f"{seconds // 60} min ago"
    return f"{seconds // 3600} h ago"


def render_status(owner: str) -> None:
    """A small status line in the sidebar. It refreshes itself while files are being restored, then reloads the page once."""
    mgr = manager()
    if not mgr.enabled:
        st.caption("☁️ Cloud backup is off. Add CLOUD_STORE_TOKEN and CLOUD_STORE_REPO to .streamlit/secrets.toml so your books and audio survive a restart.")
        return

    @st.fragment(run_every=3)
    def box() -> None:
        status = mgr.status(owner)
        if status.restoring:
            st.session_state["cloud_was_restoring"] = True
            total = status.restore_total
            st.info(f"☁️ Restoring your saved work… {status.restore_done} of {total or '…'} files")
            return
        if st.session_state.pop("cloud_was_restoring", False):
            st.rerun()  # the restored books and audio are on disk now: show them
        if status.last_error:
            st.warning(f"☁️ Backup problem: {status.last_error}")
        elif status.last_push:
            st.caption(f"☁️ Backed up to your private cloud storage · {_ago(status.last_push)}")
        else:
            st.caption("☁️ Cloud backup is on. Your work is saved there automatically.")

    box()
