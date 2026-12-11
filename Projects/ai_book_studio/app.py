"""AI Book Studio: turn an idea into a planned, written, reviewed, illustrated and exported book."""

from __future__ import annotations

import html

import streamlit as st
from dotenv import load_dotenv

from config import APP_ICON, APP_NAME, ROOT_DIR, get_image_settings, get_nvidia_settings

st.set_page_config(page_title=APP_NAME, page_icon=APP_ICON, layout="wide", initial_sidebar_state="expanded")
load_dotenv(ROOT_DIR / ".env")

from components import audio_tab, chapters_tab, coloring_tab, create_tab, export_tab, images_tab, plan_tab, preview_tab  # noqa: E402
from components import cloud  # noqa: E402
from components.auth_session import current_user, require_login, sign_out  # noqa: E402
from components.progress_panel import render_sidebar_status  # noqa: E402
from components.identity import adopt_legacy_books, owner_id, remember_browser  # noqa: E402
from components.state import (  # noqa: E402
    current_project,
    delete_project,
    finalize_job,
    get_storage,
    init_state,
    nav_labels,
    new_book,
    open_project,
    render_flash,
    setup_logging,
    sync_mirrors,
)
from components.styles import apply_styles, pill, render_header  # noqa: E402

_SECTIONS = {
    "create": create_tab,
    "plan": plan_tab,
    "chapters": chapters_tab,
    "images": images_tab,
    "preview": preview_tab,
    "export": export_tab,
    "audio": audio_tab,
}

# A coloring book shares the Create tab; its plan, pages and export screens live in coloring_tab.
_COLORING_RENDER = {
    "create": create_tab.render,
    "plan": coloring_tab.render_plan,
    "chapters": coloring_tab.render_pages,
    "export": coloring_tab.render_export,
}


def render_sidebar() -> None:
    project = current_project()
    storage = get_storage()
    with st.sidebar:
        nvidia, image = get_nvidia_settings(), get_image_settings()
        st.markdown(
            f"""
<div class="side-brand">
  <div class="logo">{APP_ICON}</div>
  <div class="name">{APP_NAME}</div>
  <div class="tag">Your ideas, written and illustrated as a real book.</div>
  <span class="chip">Write</span><span class="chip">Illustrate</span><span class="chip">Export</span><span class="chip">Listen</span>
</div>
""",
            unsafe_allow_html=True,
        )
        if not nvidia.configured:
            st.markdown(pill("Text writing not set up", "bad"), unsafe_allow_html=True)
            st.warning("Add NVIDIA_API_KEY to .streamlit/secrets.toml or .env to generate text.")
        if not image.configured:
            st.markdown(pill("Placeholder images", "warn"), unsafe_allow_html=True)

        user = current_user() or {}
        st.markdown(
            f'<div class="side-user"><b>{html.escape(user.get("name", ""))}</b><span>{html.escape(user.get("email", ""))}</span></div>',
            unsafe_allow_html=True,
        )
        if st.button("Log out", key="sb_logout", width="stretch"):
            sign_out()
        cloud.render_status(owner_id())

        st.divider()
        st.markdown("### Generation status")
        render_sidebar_status()

        st.divider()
        st.markdown("### Saved projects")
        st.caption("Saved to your account.")
        saved = storage.list_projects(owner=owner_id())
        ids = [item["id"] for item in saved]
        if st.session_state.get("sb_open") not in ids:
            st.session_state.pop("sb_open", None)
        if saved:
            labels = {item["id"]: f"{item['title']} · {item['stage']} · {item['updated_at'][:10]}" for item in saved}
            selected = st.selectbox("Open a saved project", ids, format_func=lambda i: labels[i], key="sb_open")
            st.button("📂 Open selected project", on_click=open_project, args=(selected,), width="stretch")
        else:
            st.caption("Saved books appear here.")
        st.button("🆕 New book", on_click=new_book, width="stretch")

        if project is not None:
            with st.expander("Danger zone"):
                confirm = st.checkbox("I want to delete this saved project", key="sb_confirm_delete")
                st.button(
                    "🗑️ Delete saved project",
                    on_click=delete_project,
                    args=(project.project_id,),
                    disabled=not confirm,
                    width="stretch",
                )


def main() -> None:
    setup_logging()
    cloud.startup()  # a server with an empty disk gets its accounts back before anyone signs in
    if not require_login():
        st.stop()
    init_state()
    remember_browser()
    cloud.attach(owner_id())  # restore this user's saved work once, then keep it backed up
    adopt_legacy_books(get_storage())
    apply_styles()
    finalize_job()
    sync_mirrors(current_project())
    render_sidebar()
    render_header()
    render_flash()

    target = st.session_state.pop("nav_target", None)
    project = current_project()
    labels = nav_labels(project)
    if target in labels:
        st.session_state["nav"] = target
    elif "nav" in st.session_state and st.session_state["nav"] not in labels:
        # The open book has no such section (for example Preview in a coloring book): fall back to the closest one.
        st.session_state["nav"] = "export" if st.session_state.get("nav") == "preview" else "chapters"
    section = st.radio("Section", list(labels), format_func=labels.get, key="nav", horizontal=True, label_visibility="collapsed")
    if project is not None and project.book_input.is_coloring:
        _COLORING_RENDER[section]()
    else:
        _SECTIONS[section].render()


main()
