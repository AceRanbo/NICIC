#!/usr/bin/env python3
r"""Deterministic workflow engine for the build-hw-verify skill.

This is the **bridge** between the AI Supervisor and the deterministic tool
layer.  The orchestrator:

1. Loads ``BuildState`` from a JSON file
2. Executes every step that can be done without AI (init-project,
   doctor, simulate, analyze-log, file patching)
3. Stops at phases that require AI judgement (spec extraction,
   complex RTL generation, failure diagnosis, report polishing)
4. At each stop it emits a **prompt package** — structured JSON on stdout
   telling the Supervisor exactly what to ask a specialist agent
5. Saves ``BuildState`` after every mutation so the workflow is
   resumable across agent calls

Usage (called by the Supervisor agent)::

    # One-shot: create state + project dir
    orchestrator.py init -r "8-bit multiplier" -p projects/mul -o state.json

    # Advance as far as deterministic steps allow
    orchestrator.py run -s state.json

    # After AI produces a spec draft, write it for review and stop for approval
    orchestrator.py advance -s state.json --to spec_draft --spec-file spec.json

    # After the user approves that exact spec
    orchestrator.py advance -s state.json --to spec_approved

    # After AI diagnoses a failure, apply the fix and re-simulate
    orchestrator.py apply-fix -s state.json --fix '{"code_changes":[...]}'

    # Show current progress
    orchestrator.py status -s state.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Bootstrap: load sibling modules (state.py, hw_flow.py) whether running as
# a script or as a package.
# ---------------------------------------------------------------------------
_SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS))

from state import BuildState, WorkflowPhase  # noqa: E402

# hw_flow.py is side-effect-heavy at import time (dataclass defs only — safe)
import hw_flow  # noqa: E402


# ==========================================================================
# Constants
# ==========================================================================

FILE_BLOCK_RE = r"(?m)^// FILE:\s*(?P<path>[A-Za-z0-9_./-]+\.(?:sv|py|md))\s*$"
ALLOWED_AGENT_DIRS = ("rtl", "tests", "tb", "docs")


# ==========================================================================
# Orchestrator
# ==========================================================================


class Orchestrator:
    """Deterministic workflow driver.

    Parameters:
        state_path: Path to the BuildState JSON file (read/write).
        project_dir: Optional project directory override.
    """

    def __init__(self, state_path: Path, project_dir: str = "") -> None:
        self.state_path = Path(state_path)
        self.state: BuildState = (
            BuildState.load(self.state_path)
            if self.state_path.is_file()
            else BuildState()
        )
        if project_dir:
            self.state.project_dir = project_dir

    # ======================================================================
    # Public API
    # ======================================================================

    def init(self, requirement: str, project_dir: str, max_retries: int = 3) -> None:
        """Create a fresh state and project directory."""
        self.state = BuildState(
            user_requirement=requirement,
            max_retries=max_retries,
            phase=WorkflowPhase.RECEIVED,
            project_dir=project_dir,
        )
        Path(project_dir).mkdir(parents=True, exist_ok=True)
        self._save()
        print(f"[orchestrator] initialized: phase={self.state.phase.value}, project={project_dir}")

    def advance_to(self, phase_name: str, **kwargs: Any) -> None:
        """Advance state to *phase_name*, storing extra data from kwargs.

        Supported kwargs:
            spec_file: Path to spec.json to load into state.spec
            spec_approved: bool
        """
        try:
            new_phase = WorkflowPhase(phase_name)
        except ValueError:
            print(f"error: unknown phase '{phase_name}'", file=sys.stderr)
            sys.exit(2)

        # --- guards ---
        if new_phase == WorkflowPhase.SPEC_DRAFT:
            spec_file = kwargs.get("spec_file")
            if spec_file:
                self._load_spec_file(spec_file)
            self.state.spec_approved = False
            self._write_spec()

        if new_phase == WorkflowPhase.SPEC_APPROVED:
            spec_file = kwargs.get("spec_file")
            if spec_file:
                self._load_spec_file(spec_file)
            elif self.state.spec is None:
                project_spec = Path(self.state.project_dir) / "spec.json"
                if project_spec.is_file():
                    self._load_spec_file(str(project_spec))
                else:
                    print("error: cannot approve spec before a spec draft is loaded", file=sys.stderr)
                    sys.exit(1)
            self.state.spec_approved = True
            self._write_spec()

        if new_phase == WorkflowPhase.CODE_GEN:
            self._load_project_sources_into_state()

        self.state.advance_to(new_phase)
        self._save()
        print(f"[orchestrator] advanced to {self.state.phase.value}")

    def run(self) -> dict[str, Any]:
        """Execute deterministic steps until an AI gate or terminal phase.

        Returns a prompt-package dict if AI is needed, or a completion dict.
        """
        while True:
            phase = self.state.phase

            # --- terminal ---
            if phase.is_terminal:
                return self._result("terminal", f"workflow ended in {phase.value}")

            # --- AI gates ---
            if phase == WorkflowPhase.RECEIVED:
                return self._ai_needed(
                    agent="Spec Agent",
                    task="Extract a structured hardware spec from the user requirement.",
                    context={
                        "requirement": self.state.user_requirement,
                    },
                    output_schema="spec.json (module_name, ports, operation, test_strategy, metadata)",
                )

            if phase == WorkflowPhase.SPEC_DRAFT:
                spec_path = self._write_spec()
                extra: dict[str, Any] = {
                    "spec": self.state.spec,
                    "spec_approved": False,
                }
                if spec_path is not None:
                    extra["spec_path"] = str(spec_path)
                return self._result(
                    "waiting",
                    "spec draft is written; present the full spec.json to the user and wait for approval",
                    extra,
                )

            if phase == WorkflowPhase.SPEC_APPROVED:
                self._write_spec()
                return self._ai_needed(
                    agent="RTL Agent + Testbench Agent",
                    task=(
                        "Generate synthesizable SystemVerilog RTL file blocks and a cocotb testbench "
                        "from the approved spec. Preserve the full interface and behavior; do not "
                        "reduce the design to a fixed two-input/one-output operation model."
                    ),
                    context={
                        "spec": self.state.spec,
                    },
                    output_schema="// FILE: rtl/<name>.sv blocks + // FILE: tests/*.py blocks including tests/test_top.py",
                )

            if phase == WorkflowPhase.CODE_GEN:
                self._step_simulate()
                continue  # simulate advances phase internally

            if phase == WorkflowPhase.SIM_PASSED:
                # If docs already exist from init-project, advance; else need AI
                if self._docs_exist():
                    self.state.advance_to(WorkflowPhase.REPORT_DONE)
                    self._save()
                    continue
                return self._ai_needed(
                    agent="Report Agent",
                    task="Generate design.md and datasheet.md from spec, RTL, testbench, and simulation results.",
                    context={
                        "spec": self.state.spec,
                        "rtl": self.state.rtl_code,
                        "testbench": self.state.testbench_code,
                        "sim_result": self._sim_result_dict(),
                    },
                    output_schema="docs/design.md + docs/datasheet.md",
                )

            if phase == WorkflowPhase.SIM_FAILED:
                if self.state.is_blocked:
                    return self._result("blocked", "dependency missing — cannot auto-recover")
                if not self.state.can_retry:
                    self.state.advance_to(WorkflowPhase.DELIVERED)
                    self._save()
                    continue
                # Check for repeated failure → escalate
                if self.state.repeated_failure:
                    return self._result(
                        "escalate",
                        "same failure twice in a row — user intervention needed",
                        {"last_failure": self.state.last_failure},
                    )
                return self._ai_needed(
                    agent="Debug Agent",
                    task="Diagnose this simulation failure and propose a fix.",
                    context={
                        "spec": self.state.spec,
                        "rtl": self.state.rtl_code,
                        "testbench": self.state.testbench_code,
                        "sim_result": self._sim_result_dict(),
                        "failure_history": self.state.failure_history,
                    },
                    output_schema=(
                        '{"category":"...", "root_cause":"...", "fix_target":"rtl|testbench|spec", '
                        '"code_changes":[{"file":"...", "old_snippet":"...", "new_snippet":"..."}]}'
                    ),
                )

            if phase == WorkflowPhase.REPORT_DONE:
                self.state.advance_to(WorkflowPhase.DELIVERED)
                self._save()
                continue

            # Fallback — shouldn't reach here
            return self._result("unknown", f"no handler for phase {phase.value}")

    def apply_fix(self, fix: dict[str, Any]) -> dict[str, Any]:
        """Apply code changes from a Debug Agent fix plan, then re-simulate.

        *fix* is expected to have a ``code_changes`` key:
            [{"file": "rtl/top.sv", "old_snippet": "...", "new_snippet": "..."}, ...]
        """
        changes = fix.get("code_changes", [])
        if not changes:
            return self._result("error", "fix has no code_changes array")

        project = Path(self.state.project_dir)
        applied = 0
        for change in changes:
            file_rel = change.get("file", "")
            old_snippet = change.get("old_snippet", "")
            new_snippet = change.get("new_snippet", "")
            if not file_rel or not old_snippet:
                continue
            target = project / file_rel
            if not target.is_file():
                print(f"[orchestrator] warning: file not found: {target}", file=sys.stderr)
                continue
            content = target.read_text(encoding="utf-8")
            if old_snippet not in content:
                print(f"[orchestrator] warning: snippet not found in {file_rel}", file=sys.stderr)
                continue
            new_content = content.replace(old_snippet, new_snippet, 1)
            target.write_text(new_content, encoding="utf-8")
            applied += 1
            print(f"[orchestrator] patched {file_rel}")

        if applied == 0:
            return self._result("error", "no changes were applied — snippets not found")

        # Record the fix
        self.state.record_failure(
            category=fix.get("category", "unknown"),
            detail=fix.get("root_cause", fix.get("detail", "fix applied")),
            fix_target=fix.get("fix_target"),
            fix_applied=f"applied {applied} code change(s)",
        )

        # Back to CODE_GEN → re-simulate
        self.state.advance_to(WorkflowPhase.CODE_GEN)
        self._save()

        # Re-run the deterministic pipeline
        return self.run()

    def status(self) -> dict[str, Any]:
        """Return a human-readable status summary."""
        s = self.state
        sim = self._sim_result_dict()
        return {
            "phase": s.phase.value,
            "is_terminal": s.phase.is_terminal,
            "project_dir": s.project_dir,
            "requirement": s.user_requirement[:100],
            "spec_approved": s.spec_approved,
            "has_rtl": s.rtl_code is not None,
            "has_testbench": s.testbench_code is not None,
            "attempt": f"{s.attempt}/{s.max_retries}",
            "can_retry": s.can_retry,
            "failures": len(s.failure_history),
            "sim_passed": sim.get("passed") if sim else None,
            "sim_category": sim.get("category") if sim else None,
        }

    # ======================================================================
    # Internal steps
    # ======================================================================

    def _docs_exist(self) -> bool:
        if not self.state.project_dir:
            return False
        design = Path(self.state.project_dir) / "docs" / "design.md"
        datasheet = Path(self.state.project_dir) / "docs" / "datasheet.md"
        return design.is_file() and datasheet.is_file()

    def _step_init_project(self) -> None:
        """Run hw_flow.py init-project and load generated code into state."""
        project = Path(self.state.project_dir)
        spec_path = project / "spec.json"

        # Write spec.json
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(self.state.spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        # Call init-project
        rc = subprocess.run(
            [
                sys.executable, str(_SCRIPTS / "hw_flow.py"),
                "init-project",
                "--spec", str(spec_path),
                "--out", str(project),
                "--force",
            ],
            capture_output=True, text=True,
        )
        if rc.returncode != 0:
            print(f"[orchestrator] init-project failed:\n{rc.stderr}", file=sys.stderr)
            self.state.mark_blocked("init-project failed")
            self._save()
            return

        print(rc.stdout.strip())

        # Load generated code into state
        self._load_project_sources_into_state()

        self.state.advance_to(WorkflowPhase.CODE_GEN)
        self._save()

    def _load_spec_file(self, spec_file: str) -> None:
        spec_path = Path(spec_file)
        if not spec_path.is_file():
            print(f"error: spec file not found: {spec_file}", file=sys.stderr)
            sys.exit(1)
        self.state.spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def _write_spec(self) -> Path | None:
        """Write the current spec into the project directory."""
        if not self.state.project_dir or self.state.spec is None:
            return None
        project = Path(self.state.project_dir)
        spec_path = project / "spec.json"
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(self.state.spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return spec_path

    def _load_project_sources_into_state(self) -> None:
        """Load agent-generated RTL and testbench files into BuildState."""
        if not self.state.project_dir:
            return
        project = Path(self.state.project_dir)
        rtl_parts: list[str] = []
        for rtl_file in sorted((project / "rtl").glob("*.sv")):
            rtl_parts.append(f"// FILE: rtl/{rtl_file.name}\n{rtl_file.read_text(encoding='utf-8')}")
        if rtl_parts:
            self.state.rtl_code = "\n".join(rtl_parts)

        tb_parts: list[str] = []
        for tb_file in sorted((project / "tests").glob("*.py")):
            rel_path = tb_file.relative_to(project).as_posix()
            tb_parts.append(f"// FILE: {rel_path}\n{tb_file.read_text(encoding='utf-8')}")
        if tb_parts:
            self.state.testbench_code = "\n".join(tb_parts)

    def _step_simulate(self) -> None:
        """Run hw_flow.py simulate and update state from result."""
        project = Path(self.state.project_dir)

        rc = subprocess.run(
            [
                sys.executable, str(_SCRIPTS / "hw_flow.py"),
                "simulate",
                "--project", str(project),
                "--timeout", "60",
                "--max-retries", "1",  # orchestrator manages retries
            ],
            capture_output=True, text=True,
        )
        print(rc.stdout.strip())
        if rc.stderr:
            print(rc.stderr.strip(), file=sys.stderr)

        # Parse the summary.json that simulate wrote
        summary_path = project / "reports" / "summary.json"
        if summary_path.is_file():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            last_attempt = (summary.get("attempts") or [{}])[-1]

            # Construct a SimResult-like object
            from state import _serialize_sim_result

            class _SimResult:
                def __init__(self, d: dict[str, Any]):
                    self.passed = d.get("passed", False)
                    self.category = d.get("category", "unknown")
                    self.detail = d.get("detail", "")
                    self.tests = d.get("tests")
                    self.failures = d.get("failures")
                    self.log_path = d.get("log", "")
                    self.results_xml = d.get("results_xml", "")
                    self.returncode = d.get("returncode", -1)

            sim = _SimResult(last_attempt)
            self.state.sim_result = sim  # type: ignore[assignment]

            if sim.passed:
                self.state.mark_sim_passed()
                # Read generated docs into state
                self._load_docs_into_state()
            elif sim.category == "dependency":
                self.state.mark_blocked(sim.detail)
            else:
                self.state.mark_sim_failed()
        else:
            self.state.mark_blocked("simulation produced no summary.json")

        self._save()

    def _load_docs_into_state(self) -> None:
        project = Path(self.state.project_dir)
        design = project / "docs" / "design.md"
        datasheet = project / "docs" / "datasheet.md"
        if design.is_file():
            self.state.design_doc = design.read_text(encoding="utf-8")
        if datasheet.is_file():
            self.state.datasheet = datasheet.read_text(encoding="utf-8")

    def _sim_result_dict(self) -> dict[str, Any] | None:
        sr = self.state.sim_result
        if sr is None:
            return None
        if isinstance(sr, dict):
            return sr
        # It's the _SimResult object from _step_simulate
        try:
            return {
                "passed": sr.passed,
                "category": sr.category,
                "detail": sr.detail,
                "tests": sr.tests,
                "failures": sr.failures,
                "log_path": str(sr.log_path),
                "results_xml": str(sr.results_xml),
                "returncode": sr.returncode,
            }
        except Exception:
            return {"raw": str(sr)}

    def _ai_needed(self, agent: str, task: str, context: dict[str, Any], output_schema: str) -> dict[str, Any]:
        return {
            "action": "spawn_agent",
            "agent": agent,
            "task": task,
            "context": context,
            "output_schema": output_schema,
            "phase": self.state.phase.value,
        }

    def _result(self, status: str, message: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": status,
            "message": message,
            "phase": self.state.phase.value,
        }
        if extra:
            result.update(extra)
        return result

    def _save(self) -> None:
        self.state.save(self.state_path)


def parse_file_blocks(agent_output: str) -> dict[str, str]:
    """Parse // FILE: path blocks emitted by RTL/Testbench agents."""
    import re

    matches = list(re.finditer(FILE_BLOCK_RE, agent_output))
    if not matches:
        raise ValueError("agent output does not contain any // FILE: <path> blocks")

    files: dict[str, str] = {}
    for index, match in enumerate(matches):
        rel_path = match.group("path")
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(agent_output)
        content = agent_output[start:end].strip() + "\n"
        validate_agent_file_path(rel_path)
        if rel_path in files:
            raise ValueError(f"duplicate file block: {rel_path}")
        files[rel_path] = content
    return files


def validate_agent_file_path(rel_path: str) -> None:
    path = Path(rel_path)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe file path in agent output: {rel_path}")
    if not path.parts or path.parts[0] not in ALLOWED_AGENT_DIRS:
        raise ValueError(f"agent output path must start with one of {ALLOWED_AGENT_DIRS}: {rel_path}")
    if path.parts[0] == "rtl" and path.suffix != ".sv":
        raise ValueError(f"RTL output must be a .sv file: {rel_path}")
    if path.parts[0] in {"tests", "tb"} and path.suffix != ".py":
        raise ValueError(f"testbench output must be a .py file: {rel_path}")
    if path.parts[0] == "docs" and path.suffix != ".md":
        raise ValueError(f"documentation output must be a .md file: {rel_path}")


def validate_testbench_file_set(files: dict[str, str]) -> None:
    test_paths = sorted(path for path in files if path.startswith("tests/") and path.endswith(".py"))
    if not test_paths:
        return
    if "tests/test_top.py" not in files:
        raise ValueError("testbench output must include tests/test_top.py as the runner entrypoint")
    if "def test_top_runner" not in files["tests/test_top.py"]:
        raise ValueError("tests/test_top.py must define test_top_runner()")


def write_agent_file_blocks(project_dir: Path, agent_output: str, force: bool = False) -> list[Path]:
    """Write parsed agent file blocks under *project_dir* and return written paths."""
    files = parse_file_blocks(agent_output)
    validate_testbench_file_set(files)
    written: list[Path] = []
    project_root = project_dir.resolve()
    for rel_path, content in files.items():
        target = (project_root / rel_path).resolve()
        if not str(target).startswith(str(project_root) + "/"):
            raise ValueError(f"agent output escapes project directory: {rel_path}")
        if target.exists() and not force:
            raise FileExistsError(f"refusing to overwrite existing file without force: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written


# ==========================================================================
# CLI
# ==========================================================================


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ---- init ----
    init_p = subparsers.add_parser("init", help="create a new state + project directory")
    init_p.add_argument("-r", "--requirement", required=True, help="natural-language hardware requirement")
    init_p.add_argument("-p", "--project-dir", required=True, help="project output directory")
    init_p.add_argument("--max-retries", type=int, default=3)
    init_p.add_argument("-o", "--out", required=True, type=Path, help="path to write state JSON")

    # ---- run ----
    run_p = subparsers.add_parser("run", help="execute deterministic steps until AI gate or terminal")
    run_p.add_argument("-s", "--state", required=True, type=Path, help="path to state JSON")

    # ---- advance ----
    adv_p = subparsers.add_parser("advance", help="manually advance to a phase")
    adv_p.add_argument("-s", "--state", required=True, type=Path, help="path to state JSON")
    adv_p.add_argument("--to", required=True, help="target phase name")
    adv_p.add_argument("--spec-file", type=Path, default=None, help="path to spec.json (for spec_approved)")

    # ---- apply-fix ----
    fix_p = subparsers.add_parser("apply-fix", help="apply Debug Agent code changes and re-simulate")
    fix_p.add_argument("-s", "--state", required=True, type=Path, help="path to state JSON")
    fix_p.add_argument("--fix", required=True, help="JSON string with code_changes array")

    # ---- status ----
    stat_p = subparsers.add_parser("status", help="show workflow progress")
    stat_p.add_argument("-s", "--state", required=True, type=Path, help="path to state JSON")

    # ---- write-agent-output ----
    write_p = subparsers.add_parser("write-agent-output", help="parse // FILE: blocks and write them under a project")
    write_p.add_argument("-p", "--project-dir", required=True, type=Path, help="project directory")
    write_p.add_argument("-i", "--input", required=True, type=Path, help="file containing agent output")
    write_p.add_argument("--force", action="store_true", help="overwrite existing files")

    args = parser.parse_args()

    # init creates a fresh state using --out as the state path
    if args.command == "init":
        orch = Orchestrator(args.out)
        orch.init(args.requirement, args.project_dir, args.max_retries)
        print(f"[orchestrator] state saved to {args.out}")
        return 0

    if args.command == "write-agent-output":
        output = args.input.read_text(encoding="utf-8")
        written = write_agent_file_blocks(args.project_dir, output, force=args.force)
        print(json.dumps({"written": [str(path) for path in written]}, indent=2, ensure_ascii=False))
        return 0

    orch = Orchestrator(args.state)

    if args.command == "run":
        result = orch.run()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "advance":
        kwargs: dict[str, Any] = {}
        if args.spec_file:
            kwargs["spec_file"] = str(args.spec_file)
        orch.advance_to(args.to, **kwargs)
        return 0

    if args.command == "apply-fix":
        try:
            fix = json.loads(args.fix)
        except json.JSONDecodeError as exc:
            print(f"error: invalid fix JSON: {exc}", file=sys.stderr)
            return 2
        result = orch.apply_fix(fix)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if args.command == "status":
        result = orch.status()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
