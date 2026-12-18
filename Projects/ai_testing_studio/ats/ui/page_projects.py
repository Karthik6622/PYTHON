"""Projects page: create, open, configure and delete projects."""

from __future__ import annotations

import re
from html import escape

import streamlit as st

from ats.config import get_settings
from ats.models import COVERAGE_GUIDE, CUSTOM_CATEGORIES, SCOPE_CHOICES, AuthConfig, DiscoveryLimits, parse_scope, scope_label, scope_text
from ats.repository import Project
from ats.security import UnsafeURLError, validate_target_url
from ats.services import Services
from ats.ui import theme
from ats.ui.layers import open_next_step
from ats.ui.session import current_project, go_to, notify, owner_id, safe, select_project, show_notices
from ats.workflow import compute_workflow, next_page

FIRST_STEP = {
    "discovery": "Start by discovering the website.", "api": "Start by importing the API definition on the API page.",
    "mobile": "Start by describing the mobile app on the Mobile page.",
}

ENVIRONMENTS = ["Dev", "QA", "Staging", "UAT", "Production-like"]
AUTH_MODES = {
    "none": "No authentication", "storage_state": "Saved browser session (storage state)", "env_credentials": "Username / password",
    "login_workflow": "Scripted login form", "manual_capture": "Sign in manually in a browser window",
}  # fmt: skip
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,79}$")
CREDENTIALS_NAME = "ui-account"  # the saved connection that holds the typed username and password


def save_credentials(svc: Services, project: Project, owner: str, credentials: tuple[str, str] | None) -> None:
    """Store the typed sign-in details as an encrypted UI-account connection (a blank password keeps the saved one) and switch the mode on."""
    if not credentials:
        return
    user, password = credentials
    auth = project.auth
    saved = safe(lambda: svc.connections.save(
        project.id, owner, CREDENTIALS_NAME, "ui_account", values={"username": user, "password": password},
        envs={"username": auth.username_env or "TEST_APP_USERNAME", "password": auth.password_env or "TEST_APP_PASSWORD"},
    ))  # fmt: skip
    if saved and auth.mode == "none":
        auth.mode = "env_credentials"
        svc.repo.update_project(project.id, auth=auth)


def project_form(existing: Project | None, key: str, saved_username: str = "", saved_password: bool = False) -> dict | None:
    """Render the project form. Returns validated field values when submitted, else None."""
    settings = get_settings()
    p = existing
    limits, auth = (p.limits if p else DiscoveryLimits()), (p.auth if p else AuthConfig())
    # Outside the form on purpose: changing the testing type re-renders the form with only the inputs that apply to it.
    current_label = scope_label(p.test_scope) if p else SCOPE_CHOICES[0]
    scope_choice = st.selectbox(
        "Testing type", SCOPE_CHOICES, index=SCOPE_CHOICES.index(current_label), key=f"{key}_scope",
        help="The channels this project tests. Web, API and Mobile can be combined; each keeps its own scenarios, tests and results.",
    )
    channels = parse_scope(scope_choice)
    has_web = "web" in channels
    with st.form(key):
        tab_names = ["Essentials", "Requirement documents", "Discovery limits", "Authentication", "Notes"] if has_web else ["Essentials", "Requirement documents", "Notes"]
        tabs = st.tabs(tab_names)
        basics, extras, docs_tab = tabs[0], tabs[-1], tabs[1]
        requirement_files = []
        with docs_tab:
            from ats.requirements_docs import ACCEPTED_TYPES, MAX_FILE_MB, MAX_FILES

            st.markdown("**Requirement documents (optional)**")
            st.caption("Optional. If you add your requirements, user stories or specification, the AI designs the scenarios and test cases from them first, "
                       "and the website only tells it where and how each requirement is tested. Every part of each document is read. "
                       "If you add nothing, everything is designed from the website URL alone.")
            if p is None:
                requirement_files = st.file_uploader(
                    f"Add documents (PDF, Word, Excel, text, Markdown or images; up to {MAX_FILE_MB} MB each, {MAX_FILES} per project)",
                    type=ACCEPTED_TYPES, accept_multiple_files=True, key=f"{key}_req_files",
                ) or []
            else:
                st.info("Add or remove documents on the **Requirements** tab of this page (next to *Settings*).")
        tabs = [tabs[0], *tabs[2:]]  # the other tabs keep their original positions
        with basics:
            left, right = st.columns(2)
            name = left.text_input("Project name", value=p.name if p else "", max_chars=80, placeholder="Personal Partner")
            url = right.text_input("Application URL" if has_web else "Application URL (optional)", value=p.url if p else "", placeholder="https://app.example.com")
            description = st.text_area("Description (helps the AI understand the application)", value=p.description if p else "", height=90)
            left, right = st.columns(2)
            environment = left.selectbox("Environment", ENVIRONMENTS, index=ENVIRONMENTS.index(p.environment) if p and p.environment in ENVIRONMENTS else 1)
            base_url = right.text_input("Test base URL (optional)", value=p.base_url if p else "", help="Used by generated tests when it differs from the discovery URL.")
            coverage_options = list(COVERAGE_GUIDE)
            coverage = st.selectbox("Coverage level", coverage_options, index=coverage_options.index(p.coverage) if p else 0, format_func=lambda c: c.title())
            st.caption(COVERAGE_GUIDE[coverage])
            custom = st.multiselect("Categories (used when coverage is CUSTOM)", CUSTOM_CATEGORIES, default=p.custom_categories if p else [])
        max_pages, max_depth, domains, excluded = limits.max_pages, limits.max_depth, "\n".join(limits.allowed_domains), "\n".join(limits.excluded_paths)
        shots, insecure = limits.include_screenshots, limits.ignore_https_errors
        mode, user_env, pass_env, login_url = auth.mode, auth.username_env, auth.password_env, auth.login_url
        typed_user, typed_pass = "", ""
        user_sel, pass_sel, submit_sel, success, state_file = auth.username_selector, auth.password_selector, auth.submit_selector, auth.success_url_contains, auth.storage_state_file
        if has_web:
            with tabs[1]:
                a, b = st.columns(2)
                max_pages = a.number_input("Maximum pages", 1, 50, limits.max_pages)
                max_depth = b.number_input("Maximum link depth", 0, 5, limits.max_depth)
                domains = st.text_area("Additional allowed domains (one per line)", value="\n".join(limits.allowed_domains), height=70)
                excluded = st.text_area("Excluded paths (one per line)", value="\n".join(limits.excluded_paths), height=70, placeholder="/logout\n/admin")
                c, d = st.columns(2)
                shots = c.checkbox("Capture screenshots", value=limits.include_screenshots)
                insecure = d.checkbox("Ignore HTTPS certificate errors", value=limits.ignore_https_errors)
            with tabs[2]:
                modes = list(AUTH_MODES)
                mode = st.selectbox("Mode", modes, index=modes.index(auth.mode), format_func=AUTH_MODES.get)
                st.caption("For *Username / password*: type them here once. They are stored encrypted and used by discovery and the tests, so nothing has to be set on the server.")
                a, b = st.columns(2)
                typed_user = a.text_input("Username or email", value=saved_username, autocomplete="off")
                typed_pass = b.text_input("Password", type="password", autocomplete="new-password", placeholder="Saved. Leave blank to keep it." if saved_password else "")
                login_url = st.text_input("Login page URL (optional)", value=auth.login_url)
                with st.expander("Advanced: environment variable names and sign-in form selectors"):
                    st.caption("Only the NAMES of the variables that hold the values (letters, digits and underscores), not the credentials themselves.")
                    a, b = st.columns(2)
                    user_env = a.text_input("Username variable", value=auth.username_env)
                    pass_env = b.text_input("Password variable", value=auth.password_env)
                    a, b, c = st.columns(3)
                    user_sel = a.text_input("Username field selector", value=auth.username_selector, help="Leave empty to detect the sign-in form automatically.")
                    pass_sel = b.text_input("Password field selector", value=auth.password_selector)
                    submit_sel = c.text_input("Submit button selector", value=auth.submit_selector)
                    success = st.text_input("URL contains after login (optional)", value=auth.success_url_contains)
                    state_file = st.text_input("Storage-state file name (in the secure folder)", value=auth.storage_state_file)
        with extras:
            if "api" in channels:
                st.info("API inputs (the OpenAPI / Postman definition, the API base URL and saved credentials) are set on the **API** and **Connections** pages.")
            if "mobile" in channels:
                st.info("Mobile app and device inputs are set on the **Mobile** page.")
            notes = st.text_area("Test data notes (never put secrets here)", value=p.test_data_notes if p else "", height=120)
        submitted = st.form_submit_button("Save project" if p else "Create project", type="primary")
    if not submitted:
        return None
    if not name.strip():
        st.error("Enter a project name.")
        return None
    try:
        clean_url = validate_target_url(url, settings.allow_private_network) if has_web or url.strip() else ""
        clean_base = validate_target_url(base_url, settings.allow_private_network) if base_url.strip() else ""
    except UnsafeURLError as exc:
        st.error(str(exc))
        return None
    lines = lambda text: [x.strip() for x in text.splitlines() if x.strip()]  # noqa: E731
    credentials = None
    if has_web and (typed_user.strip() or typed_pass):
        if not ENV_NAME.match(user_env.strip()) or not ENV_NAME.match(pass_env.strip()):
            st.error("The variable names under Advanced may only hold letters, digits and underscores (for example TEST_APP_USERNAME). Put the username and password in the fields above.")
            return None
        credentials = (typed_user.strip(), typed_pass)
    return {
        "credentials": credentials, "requirement_files": [(f.name, f.getvalue()) for f in requirement_files],
        "name": name.strip(), "url": clean_url, "base_url": clean_base, "environment": environment, "description": description.strip(),
        "coverage": coverage, "custom_categories": custom, "test_data_notes": notes.strip(), "test_scope": scope_text(channels),
        "limits": DiscoveryLimits(max_pages=int(max_pages), max_depth=int(max_depth), allowed_domains=lines(domains), excluded_paths=lines(excluded), include_screenshots=shots, ignore_https_errors=insecure),
        "auth": AuthConfig(mode=mode, username_env=user_env.strip(), password_env=pass_env.strip(), login_url=login_url.strip(), username_selector=user_sel.strip(),
                           password_selector=pass_sel.strip(), submit_selector=submit_sel.strip(), success_url_contains=success.strip(), storage_state_file=state_file.strip()),
    }  # fmt: skip


def project_card(svc: Services, project: Project, active: Project | None, owner: str) -> None:
    is_active = bool(active and active.id == project.id)
    with st.container(border=True):
        a, b, c = st.columns([5, 1.2, 1], vertical_alignment="center")
        tags = theme.tag(project.environment, "info") + theme.tag(scope_label(project.test_scope), "info") + theme.tag(project.coverage.title())
        if "web" in project.channels:
            tags += theme.tag(f"{project.framework} / {project.browser}", "dim")
        if is_active:
            tags = theme.tag("active", "ok") + tags
        where = project.url or project.api_base_url or scope_label(project.test_scope)
        a.markdown(f'<div class="ats-card-title">{escape(project.name)}</div><div class="ats-card-meta">{escape(where)}</div><div style="margin-top:.35rem">{tags}</div>', unsafe_allow_html=True)
        if b.button("Open", key=f"open_{project.id}", type="secondary" if is_active else "primary", width="stretch"):
            select_project(project.id)
            open_next_step(project, compute_workflow(svc.repo, project))
            st.rerun()
        if c.button("Delete", key=f"del_{project.id}", width="stretch"):
            st.session_state["confirm_delete"] = project.id
        if st.session_state.get("confirm_delete") == project.id:
            st.warning("This permanently deletes the project, its generated files and its run history.")
            x, y = st.columns(2)
            if x.button("Yes, delete", key=f"yes_{project.id}"):
                svc.repo.delete_project(project.id, owner)
                st.session_state.pop("confirm_delete", None)
                if st.session_state.get("project_id") == project.id:
                    st.session_state.pop("project_id", None)
                st.rerun()
            if y.button("Cancel", key=f"no_{project.id}"):
                st.session_state.pop("confirm_delete", None)
                st.rerun()


def create_project_panel(svc: Services, owner: str) -> None:
    values = project_form(None, "new_project")
    if not values:
        return
    credentials = values.pop("credentials")
    documents = values.pop("requirement_files", [])
    project = safe(lambda: svc.repo.create_project(owner, **values))
    if project:
        save_credentials(svc, project, owner, credentials)
        if documents:  # read in the background right away, so the requirements are ready by the time scenarios are generated
            def read_documents(ctx):  # noqa: ANN001, ANN202
                result = svc.requirements.add_documents(project.id, documents, ctx.reporter)
                return {"count": result["requirements"]}

            try:
                svc.jobs.submit(project.id, owner, "requirements", f"Reading {len(documents)} requirement document(s)", read_documents,
                                notice="{count} requirements found in your documents.")  # fmt: skip
            except Exception:  # noqa: BLE001 - the limit message is shown when the job is started again from the Requirements tab
                notify("The project was created, but its documents could not be read yet. Add them again on the Requirements tab.", "warning")
        select_project(project.id)
        target = next_page(compute_workflow(svc.repo, project))
        notify(f"Project '{project.name}' created. {FIRST_STEP.get(target, 'Continue with the next step.')}")
        go_to(target)  # leaves this run, or opens the page on the next run when it only exists for this project; the page shows the notice
        st.rerun()  # only reached when navigation is not registered (isolated page runs)


def settings_panel(svc: Services, active: Project) -> None:
    saved = svc.connections.get(active.id, owner_id(), CREDENTIALS_NAME)
    parts = {p.part: p for p in saved.parts} if saved else {}
    values = project_form(active, "edit_project", parts["username"].value if "username" in parts else "", bool("password" in parts and parts["password"].configured))
    if values:
        credentials = values.pop("credentials")
        values.pop("requirement_files", None)
        save_credentials(svc, svc.repo.get_project(active.id, owner_id()), owner_id(), credentials)
        svc.repo.audit(active.id, "user", "project.updated", "project", {"name": values["name"]})
        notify("Project settings saved.")
        st.rerun()


def requirements_panel(svc: Services, active: Project) -> None:
    """Requirement documents: the primary source of scenarios and test cases; the website only says where and how each is tested."""
    from ats.requirements_docs import ACCEPTED_TYPES, MAX_FILE_MB, MAX_FILES, DocumentError
    from ats.ui import jobs_ui

    st.markdown("#### Requirement documents")
    st.caption(
        "Upload your requirements, user stories or specification. The AI reads every part of each document and lists every requirement. "
        "Scenarios and test cases are then designed from these requirements first, and the website discovery supplies the screens and controls."
    )
    if jobs_ui.running_panel(svc, active, ("requirements",), "Reading the requirement documents"):
        return
    jobs_ui.last_problem(svc, active, ("requirements",))
    docs = svc.requirements.store.documents(active.id)
    items = svc.requirements.store.requirements(active.id)
    if docs:
        for doc in docs:
            a, b = st.columns([6, 1], vertical_alignment="center")
            a.markdown(f"📄 **{escape(doc['name'])}** <span class='ats-card-meta'>{doc.get('words', 0):,} words</span>", unsafe_allow_html=True)
            if b.button("Remove", key=f"rq_del_{doc['name']}", width="stretch"):
                name = doc["name"]

                def remove(ctx):  # noqa: ANN001, ANN202
                    return {"count": svc.requirements.remove_document(active.id, name, ctx.reporter)}

                jobs_ui.start_job(svc, active, "requirements", f"Removing {name}", remove, notice="Document removed. {count} requirements remain.")
        if items:
            with st.expander(f"{len(items)} requirements found", expanded=False):
                st.dataframe(
                    [{"ID": r.req_id, "Screen": r.screen, "Requirement": r.title, "Type": r.type, "Priority": r.priority,
                      "Acceptance criteria": "; ".join(r.acceptance_criteria)} for r in items],  # fmt: skip
                    hide_index=True, width="stretch",
                )
        elif get_settings().model.configured:
            st.info("The documents are stored. Click **Read again** to list their requirements.")
            if st.button("Read again", key="rq_rebuild"):
                jobs_ui.start_job(svc, active, "requirements", "Reading the requirement documents",
                                  lambda ctx: {"count": svc.requirements.rebuild(active.id, ctx.reporter)}, notice="{count} requirements found.")  # fmt: skip
    files = st.file_uploader(
        f"Add documents (PDF, Word, Excel, text, Markdown or images; up to {MAX_FILE_MB} MB each, {MAX_FILES} per project)",
        type=ACCEPTED_TYPES, accept_multiple_files=True, key=f"rq_upload_{active.id}",
    )
    if files and st.button("Read and add these documents", type="primary", key="rq_add"):
        payload = [(f.name, f.getvalue()) for f in files]

        def work(ctx):  # noqa: ANN001, ANN202
            result = svc.requirements.add_documents(active.id, payload, ctx.reporter)
            if result["errors"] and not result["added"]:
                raise DocumentError(" ".join(result["errors"]))
            return {"count": result["requirements"], "problems": (" Not read: " + " ".join(result["errors"])) if result["errors"] else ""}

        try:
            jobs_ui.start_job(svc, active, "requirements", f"Reading {len(payload)} requirement document(s)", work,
                              notice="{count} requirements found in your documents.{problems}")  # fmt: skip
        except DocumentError as exc:
            st.error(str(exc))


def render(svc: Services) -> None:
    theme.page_header("Projects", "Create a project and the studio carries it from discovery to a finished test report.", "STEP 00 // SETUP")
    show_notices()
    owner = owner_id()
    projects = svc.repo.list_projects(owner)
    active = current_project(svc)

    if not projects:
        st.markdown("### Create your first project")
        create_project_panel(svc, owner)
        return

    tabs = ["Your projects", "New project"] + (["Requirements", "Settings"] if active else [])
    views = st.tabs(tabs)
    with views[0]:
        for project in projects:
            project_card(svc, project, active, owner)
    with views[1]:
        create_project_panel(svc, owner)
    if active:
        with views[2]:
            st.markdown(f"### {active.name}")
            requirements_panel(svc, active)
        with views[3]:
            st.markdown(f"### {active.name}")
            settings_panel(svc, active)
