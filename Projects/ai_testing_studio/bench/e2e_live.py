"""Live end-to-end check with the real AI models and a real website: discovery -> scenarios -> test cases -> scripts -> execution.

Usage (from the project folder):
    python bench/e2e_live.py [--url https://www.saucedemo.com] [--user standard_user] [--password secret_sauce]
                             [--max-pages 6] [--scenarios 6] [--autofix 0] [--report bench/e2e_report.json]

Uses the key in .streamlit/secrets.toml (or the environment), a temporary data folder and local execution. It prints every stage with its
time and, for every failed test, the step that failed and why, so changes to discovery and script generation can be judged on real results.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import traceback
from collections import Counter
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BENCH_DIR.parent


def main() -> int:  # noqa: C901, PLR0915
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="https://www.saucedemo.com")
    parser.add_argument("--user", default="standard_user")
    parser.add_argument("--password", default="secret_sauce")
    parser.add_argument("--max-pages", type=int, default=6)
    parser.add_argument("--scenarios", type=int, default=6, help="approve at most this many scenarios (keeps the run short)")
    parser.add_argument("--autofix", type=int, default=0, help="auto-fix rounds after the run (0 shows the raw first-run result)")
    parser.add_argument("--requirements", default="", help="path to a text file with requirements to generate from")
    parser.add_argument("--report", default=str(BENCH_DIR / "e2e_report.json"))
    args = parser.parse_args()

    data_dir = Path(tempfile.mkdtemp(prefix="ats_e2e_"))
    os.environ.update({
        "DATA_DIR": str(data_dir), "DATABASE_URL": "sqlite:///" + str(data_dir / "studio.db").replace("\\", "/"),
        "EXECUTION_MODE": "local", "AUTOFIX_MAX_ROUNDS": str(args.autofix), "RECHECK_FLAKY": "false",
        "E2E_USERNAME": args.user, "E2E_PASSWORD": args.password,
    })  # fmt: skip
    sys.path.insert(0, str(PROJECT_DIR))
    os.chdir(PROJECT_DIR)
    from ats.config import get_settings  # noqa: PLC0415
    from ats.models import AuthConfig, DiscoveryLimits  # noqa: PLC0415
    from ats.services import build_services  # noqa: PLC0415

    if not get_settings().model.configured:
        print("No model key found (.streamlit/secrets.toml NVIDIA_API_KEY or MODEL_API_KEY).", file=sys.stderr)
        return 2
    report: dict = {"url": args.url, "data_dir": str(data_dir), "stages": {}}
    svc = build_services()
    project = svc.repo.create_project(
        "e" * 32, name="E2E live", url=args.url,
        auth=AuthConfig(mode="env_credentials", username_env="E2E_USERNAME", password_env="E2E_PASSWORD") if args.user else AuthConfig(),
        limits=DiscoveryLimits(max_pages=args.max_pages, max_depth=2), test_data_notes="", coverage="BASIC",
    )  # fmt: skip
    say = lambda m: print(f"    {m}")  # noqa: E731

    def stage(name: str):  # noqa: ANN202
        print(f"\n== {name} ==")
        return time.time()

    try:
        t0 = stage("Discovery")
        discovery = svc.discovery.run(project, on_progress=say)
        report["stages"]["discovery"] = round(time.time() - t0, 1)
        specs = svc.repo.list_locators(project.id)
        print(f"{len(discovery.pages)} views, {len(specs)} locators in {report['stages']['discovery']}s; warnings: {discovery.warnings[:3]}")
        for page in discovery.pages:
            print(f"  - {page.page_key:<28} {page.view_name!r:<30} signed_in={page.signed_in} elements={len(page.elements)}")

        requirements = Path(args.requirements).read_text(encoding="utf-8") if args.requirements else ""
        t0 = stage("Scenarios")
        scenarios = svc.scenarios.generate(project, requirements=requirements, progress=say)
        report["stages"]["scenarios"] = round(time.time() - t0, 1)
        keep = [s.scenario_id for s in scenarios[: args.scenarios]]
        svc.scenarios.approve(project.id, keep)
        print(f"{len(scenarios)} scenarios generated, {len(keep)} approved in {report['stages']['scenarios']}s")

        t0 = stage("Test cases")
        cases = svc.testcases.generate(project, requirements=requirements, progress=say)
        report["stages"]["testcases"] = round(time.time() - t0, 1)
        svc.testcases.approve_all(project.id)
        automatable = [c for c in cases if c.automation_candidate]
        print(f"{len(cases)} test cases ({len(automatable)} automatable) in {report['stages']['testcases']}s")

        t0 = stage("Scripts")
        bundle_id = svc.scripts.generate(project, framework="playwright_python", browser="chromium", progress=say)
        report["stages"]["scripts"] = round(time.time() - t0, 1)
        bundle = svc.repo.get_bundle(bundle_id)
        plan = (bundle or {}).get("plan") or {}
        skipped = plan.get("skipped") or []
        print(f"bundle {bundle_id}: {len(plan.get('scripts') or [])} scripts, {len(skipped)} skipped in {report['stages']['scripts']}s")
        for item in skipped:
            print(f"  ! skipped {item['test_case_id']}: {item['reason'][:150]}")
        report["skipped"] = skipped
        files = svc.store.read_all(project.id, bundle_id)

        t0 = stage("Execution")
        execution_id = svc.executor.run(
            project, files, secrets={"E2E_USERNAME": args.user, "E2E_PASSWORD": args.password},
            framework="playwright_python", browser="chromium", bundle_id=bundle_id, mode="local", analyze=args.autofix > 0,
        )  # fmt: skip
        report["stages"]["execution"] = round(time.time() - t0, 1)
        results = svc.repo.list_results(execution_id)
        rows, kinds = [], Counter()
        for r in results:
            failure = (r.get("evidence") or {}).get("failure") or {}
            rows.append({"id": r["test_case_id"], "status": r["status"], "message": (r.get("message") or "")[:400], "step": failure.get("step"),
                         "action": failure.get("action"), "element": failure.get("element")})  # fmt: skip
            if r["status"] != "PASS":
                kinds[(failure.get("action") or "?") + " / " + ((r.get("message") or "").split("\n")[0][:70])] += 1
        passed = sum(1 for r in rows if r["status"] in ("PASS", "HEALED"))
        print()
        for row in rows:
            extra = f"  step {row['step']} {row['action']} {row['element']}: {row['message'][:200]!r}" if row["status"] not in ("PASS", "HEALED") else ""
            print(f"  {row['id']:<12} {row['status']:<8}{extra}")
        print(f"\nSUMMARY: {passed}/{len(rows)} passed in {report['stages']['execution']}s; skipped at generation: {len(skipped)}")
        report.update({"tests": len(rows), "passed": passed, "results": rows, "failure_kinds": dict(kinds)})
        return 0
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        report["error"] = repr(exc)[:400]
        return 1
    finally:
        Path(args.report).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"report: {args.report}")


if __name__ == "__main__":
    sys.exit(main())
