"""Service container: one object that wires every component together (shared by the Streamlit app and the tests)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from ats.analysis.autofix import AutoFixer
from ats.analysis.defects import DefectBuilder
from ats.analysis.healing import HealingEngine
from ats.analysis.pipeline import FailureAnalyzer
from ats.analysis.service import AnalysisService
from ats.api.service import ApiService
from ats.automation.bundle_store import BundleStore
from ats.automation.script_service import ScriptService
from ats.config import get_settings
from ats.connections.service import ConnectionService
from ats.db import Database
from ats.discovery.service import DiscoveryService
from ats.execution.executor import ExecutionService
from ats.generation.scenarios import ScenarioService
from ats.generation.testcases import TestCaseService
from ats.github.service import GitHubService
from ats.jobs import JobManager
from ats.mobile.service import MobileService
from ats.repository import Repository
from ats.reporting import ReportService
from ats.requirements_docs import RequirementService
from ats.security import register_secret


class TokenVault:
    """GitHub tokens live only in process memory, per project, and are never written to disk or to the database."""

    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}
        self._lock = threading.Lock()

    def set(self, project_id: str, token: str) -> None:
        token = token.strip()
        if not token:
            return
        register_secret(token)
        with self._lock:
            self._tokens[project_id] = token

    def get(self, project_id: str) -> str:
        with self._lock:
            return self._tokens.get(project_id, "")

    def clear(self, project_id: str) -> None:
        with self._lock:
            self._tokens.pop(project_id, None)


@dataclass
class Services:
    repo: Repository
    store: BundleStore
    discovery: DiscoveryService
    scenarios: ScenarioService
    testcases: TestCaseService
    scripts: ScriptService
    executor: ExecutionService
    analysis: AnalysisService
    github: GitHubService
    reports: ReportService
    jobs: JobManager
    connections: ConnectionService
    api: ApiService
    mobile: MobileService
    tokens: TokenVault = field(default_factory=TokenVault)
    requirements: RequirementService = field(default_factory=RequirementService)

    @property
    def healer(self) -> HealingEngine:
        return self.analysis.healer


def build_services(repo: Repository | None = None, keep: Services | None = None) -> Services:
    """Wire every component. ``keep`` (the services of the previous code version) hands over what lives only in memory:
    the job manager with its running jobs, and the GitHub tokens."""
    repo = repo or Repository(Database(get_settings().db_path))
    store = BundleStore()
    tokens = TokenVault()
    if keep is not None:
        tokens._tokens = dict(getattr(keep.tokens, "_tokens", {}))
    executor = ExecutionService(repo)
    analyzer = FailureAnalyzer(repo)
    healer = HealingEngine(repo, executor, analyzer, store=store)
    github = GitHubService(repo, store)

    def project_token(ctx_project_id: str) -> str:
        return tokens.get(ctx_project_id)

    def on_verified(ctx, healing_ids):  # noqa: ANN001 - signature fixed by AnalysisService
        github.pr_callback(lambda: project_token(ctx.project.id))(ctx, healing_ids)

    def push_fixes(project, files, message):  # noqa: ANN001, ANN202 - signature fixed by AutoFixer
        token = tokens.get(project.id)
        return github.push_fixes(project, token, files, message) if token else None

    fixer = AutoFixer(repo, executor, analyzer, healer, store, push=push_fixes)
    analysis = AnalysisService(repo, executor, analyzer, healer, DefectBuilder(repo), on_verified=on_verified, fixer=fixer)
    executor.post_run = analysis.post_run
    connections = ConnectionService(repo)
    requirements = RequirementService(repo)
    jobs = keep.jobs if keep is not None else JobManager(repo)  # a new manager would mark the running jobs as interrupted
    return Services(
        repo=repo, store=store, discovery=DiscoveryService(repo, connections=connections), scenarios=ScenarioService(repo, connections=connections, requirements=requirements),
        testcases=TestCaseService(repo, connections=connections, requirements=requirements), scripts=ScriptService(repo, store, connections=connections), executor=executor, analysis=analysis,
        github=github, reports=ReportService(repo), jobs=jobs, connections=connections, api=ApiService(repo), mobile=MobileService(repo), tokens=tokens,
        requirements=requirements,
    )  # fmt: skip
