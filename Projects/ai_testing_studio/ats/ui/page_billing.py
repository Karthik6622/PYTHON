"""Plan & billing (every user) and the revenue dashboard (administrators only, checked on the server)."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

import streamlit as st

from ats import admin_users, billing, payments
from ats.accounts.admin import is_admin
from ats.services import Services
from ats.ui import theme
from ats.ui.auth_session import current_user
from ats.ui.session import notify, show_notices


def _when(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d %b %Y")


def render(svc: Services) -> None:  # noqa: ARG001 - same signature as every page
    theme.page_header("Plan & billing", "Your free daily AI generations, your credits and your payments.", "ACCOUNT")
    show_notices()
    user = current_user()
    if not user:
        st.info("Sign in to see your plan.")
        return
    plans = billing.load_plans()
    have = billing.allowance(user["id"])
    a, b, c = st.columns(3)
    a.metric("Free AI generations today", f"{have.free_left} / {have.free_daily}", help="Resets every day at midnight UTC.")
    b.metric("Credits", have.credits, help="Used after the free generations of the day." + (f" Valid until {_when(have.expires_at)}." if have.expires_at else ""))
    c.metric("Available now", have.total_left)
    st.caption(
        "One AI generation = one discovery, one requirement-document reading, one round of scenarios, test cases or automation scripts, "
        "or one AI file edit. Running tests, reviewing, exporting and publishing to GitHub are free. A failed action is given back."
    )

    st.markdown("### Buy credits")
    ready, why = payments.status()
    if not ready:
        st.info(why)
    elif payments.is_test_mode():
        st.warning("Test mode: payments use Razorpay test cards and take no money.")
    columns = st.columns(len(plans["packs"]) or 1)
    for column, item in zip(columns, [p for p in plans["packs"] if p.get("active", True)]):
        with column.container(border=True):
            st.markdown(f"**{item['name']}**")
            st.markdown(f"<span style='font-size:1.6rem;font-weight:700'>₹{item['price']}</span> <span class='ats-card-meta'>one time</span>", unsafe_allow_html=True)
            st.caption(f"{item['credits']} AI generations · ₹{item['price'] / max(item['credits'], 1):.1f} each")
            for feature in item.get("features", []):
                st.markdown(f"- {feature}")
            if st.button(f"Buy {item['name']}", key=f"buy_{item['id']}", type="primary", width="stretch", disabled=not ready):
                try:
                    link = payments.create_link(user, item["id"])
                    st.session_state["pay_link"] = link.get("short_url", "")
                except payments.PaymentError as exc:
                    st.error(exc.user_message)
    if st.session_state.get("pay_link"):
        st.success("Your secure Razorpay payment page is ready.")
        st.link_button("Open the payment page", st.session_state["pay_link"], type="primary")
        st.caption("After paying, come back here and press **I have paid**. Your credits are added as soon as Razorpay confirms the payment.")

    rows = billing.payments_of(user["id"])
    if rows:
        st.markdown("### Payments")
        if st.button("I have paid - check my payments", type="secondary"):
            try:
                added = payments.refresh(user["id"])
                st.session_state.pop("pay_link", None)
                notify(f"Payment confirmed. {added} pack(s) added to your credits." if added else "No new payment was found yet. If you just paid, wait a minute and check again.",
                       "success" if added else "info")  # fmt: skip
                st.rerun()
            except payments.PaymentError as exc:
                st.error(exc.user_message)
        st.dataframe(
            [{"Date": _when(r["created_at"]), "Pack": r["pack_id"].title(), "Amount": f"₹{r['amount']}", "Status": r["status"].title(),
              "Reference": r["provider_payment_id"] or ""} for r in rows],  # fmt: skip
            hide_index=True, width="stretch",
        )
    st.caption("Packs are one-time payments, not subscriptions: nothing renews or is charged again. See the refund and cancellation policy on our website.")


def render_users(svc: Services, user: dict) -> None:
    """Every account: search, add credits, delete. The actions check the administrator again on the server (ats/admin_users.py)."""
    st.markdown("#### Users")
    try:
        users = admin_users.list_users(user, svc.repo)
    except admin_users.NotAllowed as exc:
        st.error(exc.user_message)
        return
    search = st.text_input("Search users by email or name", key="adm_search").strip().lower()
    shown = [u for u in users if not search or search in u["email"].lower() or search in u["name"].lower()]
    st.dataframe(
        [{"Email": u["email"], "Name": u["name"], "Joined": _when(u["joined"]), "Sign-in": u["sign_in"], "Projects": u["projects"], "Credits": u["credits"],
          "AI today": u["ai_today"], "AI total": u["ai_total"], "Paid (₹)": u["paid_inr"], "Admin": "yes" if u["is_admin"] else ""} for u in shown],  # fmt: skip
        hide_index=True, width="stretch",
    )
    st.caption(f"{len(shown)} of {len(users)} users.")
    if not shown:
        return
    by_email = {u["email"]: u for u in shown}
    chosen = by_email[st.selectbox("Choose a user", list(by_email), key="adm_user")]
    add, remove = st.columns(2)
    with add.container(border=True):
        st.markdown("**Add credits**")
        amount = st.number_input("Credits to add", min_value=1, max_value=100000, value=5, key="adm_credits")
        days = st.number_input("Valid for (days)", min_value=1, max_value=3650, value=365, key="adm_days")
        if st.button("Add credits", type="primary", key="adm_add"):
            try:
                admin_users.grant_credits(user, chosen["id"], int(amount), int(days))
                notify(f"Added {int(amount)} credits to {chosen['email']}.")
                st.rerun()
            except admin_users.NotAllowed as exc:
                st.error(exc.user_message)
    with remove.container(border=True):
        st.markdown("**Delete user**")
        st.caption("Deletes the account with all its projects, requirement documents, files, credits and usage. Payment records are kept for accounting. This cannot be undone.")
        if chosen["is_admin"]:
            st.info("An administrator account cannot be deleted here.")
        else:
            typed = st.text_input(f"Type the email to confirm: {chosen['email']}", key="adm_confirm")
            if st.button("Delete this user permanently", key="adm_delete", disabled=typed.strip().lower() != chosen["email"].lower()):
                try:
                    gone = admin_users.delete_user(user, chosen["id"], svc.repo)
                    notify(f"Deleted {gone}.")
                    st.rerun()
                except admin_users.NotAllowed as exc:
                    st.error(exc.user_message)


def render_admin(svc: Services) -> None:  # noqa: ARG001
    user = current_user()
    if not is_admin(user):  # checked here on the server: the page is also hidden from the menu, but hiding is not the protection
        st.error("This page is for administrators only.")
        return
    theme.page_header("Admin dashboard", "Users, AI usage and revenue.", "ADMIN")
    show_notices()
    render_users(svc, user)
    st.divider()
    days = st.selectbox("Period", [7, 30, 90, 365, 3650], index=1, format_func=lambda d: "All time" if d == 3650 else f"Last {d} days")
    since = (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
    data = billing.admin_summary(since)
    a, b, c, d = st.columns(4)
    a.metric("Registered users", data["users"])
    b.metric("Active users (30 days)", data["active_30d"])
    c.metric("Paying users", data["paying_users"])
    d.metric("Conversion", f"{100 * data['paying_users'] / max(data['users'], 1):.1f}%")
    a, b, c = st.columns(3)
    a.metric("Gross revenue (period)", f"₹{data['gross']:,}")
    b.metric("Successful payments", data["payments"])
    c.metric("Unpaid / abandoned checkouts", data["unpaid_links"])
    st.caption("Gross revenue is what customers paid. Razorpay fees (about 2% + GST) and refunds made in the Razorpay dashboard are not "
               "subtracted here; packs are one-time payments, so there is no monthly recurring revenue.")  # fmt: skip
    st.markdown("#### AI generations by feature")
    st.bar_chart(data["by_feature"] or {"none": 0})
    st.markdown("#### Payments")
    st.dataframe(data["rows"], hide_index=True, width="stretch")
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["id", "user_id", "pack_id", "amount", "currency", "status", "provider_payment_id", "created_at"])
    writer.writeheader()
    writer.writerows(data["rows"])
    st.download_button("Download payments (CSV)", out.getvalue(), "payments.csv", "text/csv")
    with st.expander("Plans and prices"):
        st.caption("Change prices, credits, validity or the free daily allowance. Saved to config/plans.json in the data folder.")
        text = st.text_area("plans.json", value=__import__("json").dumps(billing.load_plans(), indent=2), height=320)
        if st.button("Save plans"):
            try:
                data = __import__("json").loads(text)
                assert isinstance(data.get("packs"), list) and int(data.get("free_daily", 0)) >= 0
                billing.save_plans(data)
                billing.audit(user["email"], "plans.changed", {})
                notify("Plans saved.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("That is not a valid plans file.")
