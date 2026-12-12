"""Admin area: the configured admin email(s) can see every account and chat, edit accounts and delete data.

Set ADMIN_EMAILS (comma separated) in .env, .streamlit/secrets.toml or the host's settings. Nobody else sees the page, and the
check is repeated on every run from the signed-in account's email, never from anything the browser sends.
"""

from __future__ import annotations

import bcrypt
import streamlit as st

from . import cloud_sync, storage
from .model_client import _configured
from .validation import normalize_email

TONES = ["Warm", "Direct", "Encouraging", "Neutral"]
LENGTHS = ["Brief", "Balanced", "Detailed"]
MODES_ALL = ["Normal", "Romantic", "Friend", "English correction"]
PARTNERS = ["Auto", "Girlfriend", "Boyfriend"]


def admin_emails() -> set[str]:
    return {normalize_email(item) for item in _configured("ADMIN_EMAILS").replace(";", ",").split(",") if item.strip()}


def is_admin(email: str) -> bool:
    return bool(email) and normalize_email(email) in admin_emails()


def _pick(options: list[str], value: object) -> int:
    return options.index(value) if value in options else 0


def _user_editor(me: str, user: dict) -> None:
    uid = str(user["user_id"])
    st.subheader(user.get("display_name") or user.get("username") or "Account")
    st.caption(f"Account id {uid} · created {str(user.get('created_at', ''))[:10]} · {user['chats']} chat(s), {user['messages']} message(s)")
    prefs = dict(user.get("preferences") or {})
    with st.form(f"admin_edit_{uid}"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Display name", value=str(user.get("display_name", "")), max_chars=60)
        username = c2.text_input("Username", value=str(user.get("username", "")), max_chars=40)
        email = st.text_input("Email", value=str(user.get("email", "")), max_chars=120)
        c3, c4, c5 = st.columns(3)
        mode = c3.selectbox("Chat mode", MODES_ALL, index=_pick(MODES_ALL, prefs.get("mode", "Normal")))
        tone = c4.selectbox("Reply tone", TONES, index=_pick(TONES, prefs.get("tone", "Warm")))
        length = c5.selectbox("Reply length", LENGTHS, index=_pick(LENGTHS, prefs.get("response_length", "Brief")))
        c6, c7 = st.columns(2)
        partner = c6.selectbox("Romantic partner", PARTNERS, index=_pick(PARTNERS, prefs.get("partner", "Auto")))
        city = c7.text_input("City", value=str(prefs.get("city", "")), max_chars=60)
        active = st.toggle("Account active (off = the user cannot sign in)", value=bool(user.get("active", True)), disabled=uid == me)
        password = st.text_input("New password (leave empty to keep the current one)", type="password", max_chars=72)
        if st.form_submit_button("Save changes", type="primary"):
            hashed = bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode("ascii") if password else ""
            error = storage.admin_update_user(
                uid,
                {
                    "display_name": name, "username": username, "email": email, "active": active,
                    "preferences": {**prefs, "mode": mode, "tone": tone, "response_length": length, "partner": partner, "city": city.strip()},
                },
                hashed,
            )
            st.error(error) if error else st.success("Saved.")
            if not error:
                st.rerun()

    st.markdown("**Conversations**")
    chats = storage.load_conversations(uid)
    if not chats:
        st.caption("This user has no saved chats.")
    for chat in chats:
        messages = chat.get("messages", [])
        with st.expander(f"{chat.get('title', 'Conversation')} · {len(messages)} message(s) · {str(chat.get('updated_at', ''))[:10]}"):
            for message in messages[-60:]:
                who = "User" if message.get("role") == "user" else "Assistant"
                left, right = st.columns([9, 1])
                left.markdown(f"**{who}:** {str(message.get('content', ''))[:1500]}")
                if right.button("🗑", key=f"admin_msg_{message.get('message_id')}", help="Delete this message"):
                    storage.admin_delete_message(uid, str(chat.get("conversation_id")), str(message.get("message_id")))
                    st.rerun()
            if st.button("Delete this conversation", key=f"admin_chat_{chat.get('conversation_id')}"):
                storage.delete_conversation(uid, str(chat.get("conversation_id")))
                st.rerun()

    st.markdown("**Danger zone**")
    if uid == me:
        st.caption("You cannot delete your own admin account here.")
        return
    confirm = st.checkbox(f"Permanently delete {user.get('email')} and all their chats", key=f"admin_confirm_{uid}")
    if st.button("Delete this user", type="secondary", disabled=not confirm, key=f"admin_del_{uid}"):
        if storage.delete_all_user_data(uid):
            st.session_state.pop("admin_selected", None)
            st.rerun()
        st.error("The account could not be deleted.")


def render_admin(me: str, email: str) -> None:
    """The admin page. Does nothing for anybody who is not an admin."""
    if not is_admin(email):
        st.error("This area is only for administrators.")
        return
    st.title("Admin")
    st.caption(cloud_sync.status_text())
    users = storage.admin_list_users()
    c1, c2, c3 = st.columns(3)
    c1.metric("Users", len(users))
    c2.metric("Chats", sum(u["chats"] for u in users))
    c3.metric("Messages", sum(u["messages"] for u in users))
    query = st.text_input("Find a user", placeholder="Name, username or email").strip().lower()
    shown = [u for u in users if not query or query in f"{u.get('display_name', '')} {u.get('username', '')} {u.get('email', '')}".lower()]
    st.dataframe(
        [{"Name": u.get("display_name"), "Email": u.get("email"), "Mode": (u.get("preferences") or {}).get("mode", "Normal"),
          "Chats": u["chats"], "Messages": u["messages"], "Active": u.get("active", True), "Joined": str(u.get("created_at", ""))[:10]} for u in shown],
        hide_index=True, width="stretch",
    )
    if not shown:
        return
    ids = [str(u["user_id"]) for u in shown]
    chosen = st.selectbox(
        "Open a user", ids, key="admin_selected",
        format_func=lambda i: next(f"{u.get('display_name')} · {u.get('email')}" for u in shown if str(u["user_id"]) == i),
    )
    _user_editor(me, next(u for u in shown if str(u["user_id"]) == chosen))
