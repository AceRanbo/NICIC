#!/usr/bin/env python3
r"""Deterministic workflow orchestrator for build-hw-verify (v2).

This is the **central control plane** that enforces workflow execution.
Unlike v1, this orchestrator integrates:

1. **Gate Engine** — Code-level enforcement of transition preconditions.
   The LLM cannot bypass gates; they are checked in Python before any
   state transition occurs.

2. **Task Journal** — Persistent event log for every action taken.
   Enables progress tracking, interrupt resume, and report generation.

3. **Delegation Receipts** — Sub-agent completions are verified before
   advancing. The supervisor cannot claim work was done without evidence.

Architecture:
    User → Supervisor Agent → orchestrator.py → gate_engine → journal
                                    ↓
                            Sub-agents (via supervisor)

Usage (called by the Supervisor agent)::

    # Initialize a new task
    orchestrator.py init -r "8-bit multiplier" -p projects/mul

    # Advance the workflow (gate-checked)
    orchestrator.py advance --to SPEC_TEMPLATE

    # Record a real host sub-agent receipt
    orchestrator.py receipt --agent spec-agent --tool spawn_agent \
        --invocation-id codex-spec-001 --artifact spec.json \
        --summary "spec.json generated"

    # Enter terminal BLOCKED state
    orchestrator.py block --reason "host sub-agent tool unavailable"

    # Record user confirmation
    orchestrator.py confirm --phase SPEC_REVIEW

    # Run deterministic steps until next AI gate or human gate
    orchestrator.py run

    # Show current status
    orchestrator.py status

    # Resume from interruption
    orchestrator.py resume
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
_SCRIPTS = Path(__file__).resolve().parent
_SKILL_ROOT = _SCRIPTS.parent
sys.path.insert(0, str(_SCRIPTS))

from state import BuildState, WorkflowPhase  # noqa: E402
from gate_engine import GateEngine, GateVerdict, GateResult, load_default_gate_engine  # noqa: E402
from journal import TaskJournal  # noqa: E402

try:
    import hw_flow  # noqa: E402
except ImportError:
    hw_flow = None  # type: ignore[assignment]


# ==========================================================================
# Phase Definitions (new 10-phase state machine)
# ==========================================================================

PHASES = [
    "INIT",
    "SPEC_TEMPLATE",
    "SPEC_REVIEW",
    "SPEC_JSON_GEN",
    "SPEC_CONFIRMED",
    "ENV_CHECK",
    "CODE_GEN_RTL",
    "CODE_GEN_TB",
    "SIM_RUNNING",
    "SIM_PASSED",
    "SIM_FAILED",
    "DEBUG",
    "REPORT",
    "DELIVERED",
    "BLOCKED",
]

# Valid forward transitions (excluding retry back-edges which are handled separately)
VALID_TRANSITIONS: dict[str, list[str]] = {
    "INIT": ["SPEC_TEMPLATE"],
    "SPEC_TEMPLATE": ["SPEC_REVIEW"],
    "SPEC_REVIEW": ["SPEC_JSON_GEN", "SPEC_TEMPLATE"],  # can loop back for clarification
    "SPEC_JSON_GEN": ["SPEC_CONFIRMED"],
    "SPEC_CONFIRMED": ["ENV_CHECK"],
    "ENV_CHECK": ["CODE_GEN_RTL", "BLOCKED"],
    "CODE_GEN_RTL": ["CODE_GEN_TB"],
    "CODE_GEN_TB": ["SIM_RUNNING"],
    "SIM_RUNNING": ["SIM_PASSED", "SIM_FAILED", "BLOCKED"],
    "SIM_PASSED": ["REPORT"],
    "SIM_FAILED": ["DEBUG"],
    "DEBUG": ["CODE_GEN_RTL", "CODE_GEN_TB", "SIM_RUNNING", "DELIVERED"],  # retry or give up
    "REPORT": ["DELIVERED"],
    "DELIVERED": [],
    "BLOCKED": [],
}

TERMINAL_PHASES = {"DELIVERED", "BLOCKED"}
HUMAN_GATE_PHASES = {"SPEC_REVIEW", "SPEC_CONFIRMED"}  # Phases requiring user confirmation
VALID_DELEGATION_TOOLS = {"delegate_subagent", "spawn_agent"}
DELEGATION_TOOL_HOSTS = {
    "delegate_subagent": "comate",
    "spawn_agent": "codex",
}


# ==========================================================================
# Orchestrator (v2)
# ==========================================================================


class Orchestrator:
    """Deterministic workflow orchestrator with gate enforcement.

    Parameters:
        project_dir: Path to the project directory.
    """

    def __init__(self, project_dir: str) -> None:
        self.project_dir = Path(project_dir)
        self.state_path = self.project_dir / "state.json"
        self.gate_engine = load_default_gate_engine()
        self.journal = TaskJournal(self.project_dir)

        # Load or create state
        if self.state_path.is_file():
            self.state = BuildState.load(self.state_path)
        else:
            self.state = BuildState(project_dir=project_dir)

    # ======================================================================
    # Public API
    # ======================================================================

    def init(self, requirement: str, max_retries: int = 3) -> dict[str, Any]:
        """Initialize a new hardware design task."""
        self.project_dir.mkdir(parents=True, exist_ok=True)

        self.state = BuildState(
            user_requirement=requirement,
            max_retries=max_retries,
            phase=WorkflowPhase.INIT,
            project_dir=str(self.project_dir),
        )

        # Initialize journal
        self.journal = TaskJournal(self.project_dir)
        self.journal.metadata = {
            "requirement": requirement,
            "max_retries": max_retries,
            "project_dir": str(self.project_dir),
        }
        self.journal.log_event("task_created", "INIT", "supervisor", {
            "requirement": requirement,
            "max_retries": max_retries,
        })
        self.journal.start_phase("INIT", "supervisor")

        # Copy spec template to project
        self._copy_spec_template()

        self._save_state()
        return self._result("initialized", "Task initialized. Spec template copied to project directory.", {
            "project_dir": str(self.project_dir),
            "spec_template": str(self.project_dir / "spec_template.md"),
            "next_action": "Present spec_template.md to user for filling out.",
        })

    def advance(self, to_phase: str, **kwargs: Any) -> dict[str, Any]:
        """Attempt to advance to a target phase (gate-checked).

        This is the ONLY way to change phases. Gates are enforced here.
        """
        current = self._current_phase_name()

        # Validate transition is defined
        if to_phase not in VALID_TRANSITIONS.get(current, []):
            # Check retry back-edges
            if not (current == "DEBUG" and to_phase in ("CODE_GEN_RTL", "CODE_GEN_TB", "SIM_RUNNING")):
                return self._result("error", f"Invalid transition: {current} -> {to_phase}", {
                    "valid_transitions": VALID_TRANSITIONS.get(current, []),
                })

        # === GATE CHECK ===
        gate_result = self.gate_engine.check_gate(
            from_phase=current,
            to_phase=to_phase,
            journal=self.journal,
            project_dir=self.project_dir,
        )

        # Record gate check in journal
        self.journal.set_gate_status(
            current, gate_result.verdict.value,
            gate_result.gate_name, gate_result.message,
        )

        if gate_result.verdict == GateVerdict.FAIL:
            return self._result("gate_failed", gate_result.message, gate_result.to_dict())

        if gate_result.verdict == GateVerdict.WAITING_HUMAN:
            return self._result("waiting_human", gate_result.message, {
                "phase": current,
                "action": "Present output to user and wait for explicit confirmation.",
                "confirm_command": f"orchestrator.py confirm --phase {current}",
            })

        if gate_result.verdict == GateVerdict.WAITING_REVIEW:
            return self._result("waiting_review", gate_result.message, {
                "phase": current,
                "action": "Invoke review-agent to validate current phase output.",
            })

        # === GATE PASSED — Execute transition ===
        self.journal.end_phase(evidence=kwargs.get("evidence"))
        self.journal.start_phase(to_phase, kwargs.get("agent", "supervisor"))

        # Update state
        self._set_phase(to_phase)
        self._save_state()

        return self._result("advanced", f"Transitioned: {current} -> {to_phase}", {
            "from_phase": current,
            "to_phase": to_phase,
            "next_action": self._next_action_hint(to_phase),
        })

    def run(self) -> dict[str, Any]:
        """Execute deterministic steps until an AI gate, human gate, or terminal.

        Returns a prompt package telling the Supervisor what to do next.
        """
        current = self._current_phase_name()

        if current in TERMINAL_PHASES:
            return self._result("terminal", f"Workflow ended in {current}.")

        # Dispatch to phase handlers
        handler = getattr(self, f"_handle_{current.lower()}", None)
        if handler:
            return handler()

        return self._result("ai_needed", f"Phase {current} requires AI agent action.", {
            "phase": current,
            "action": self._next_action_hint(current),
        })

    def confirm(self, phase: str | None = None, note: str = "") -> dict[str, Any]:
        """Record user confirmation for a phase."""
        target = phase or self._current_phase_name()
        self.journal.confirm_human(target, note)
        return self._result("confirmed", f"User confirmation recorded for phase '{target}'.", {
            "phase": target,
            "note": note,
        })

    def receipt(
        self,
        agent: str,
        summary: str = "",
        output_hash: str = "",
        tool: str = "",
        invocation_id: str = "",
        artifacts: list[str] | None = None,
    ) -> dict[str, Any]:
        """Record a receipt for a completed real host sub-agent call."""
        artifacts = artifacts or []
        if tool not in VALID_DELEGATION_TOOLS:
            return self._result("error", "Delegation receipt requires a real host sub-agent tool.", {
                "agent": agent,
                "tool": tool,
                "valid_tools": sorted(VALID_DELEGATION_TOOLS),
            })
        if not invocation_id:
            return self._result("error", "Delegation receipt requires a host tool invocation id.", {
                "agent": agent,
                "tool": tool,
            })
        if not artifacts:
            return self._result("error", "Delegation receipt requires at least one artifact path.", {
                "agent": agent,
                "tool": tool,
                "invocation_id": invocation_id,
            })
        self.journal.log_delegation_start(agent, summary)
        self.journal.add_delegation_receipt(
            agent=agent,
            output_summary=summary,
            output_hash=output_hash,
            host=DELEGATION_TOOL_HOSTS[tool],
            tool=tool,
            invocation_id=invocation_id,
            status="completed",
            artifact_paths=artifacts,
        )
        return self._result("receipt_recorded", f"Delegation receipt recorded for '{agent}'.", {
            "agent": agent,
            "summary": summary,
            "tool": tool,
            "invocation_id": invocation_id,
            "artifacts": artifacts,
        })

    def block(self, reason: str, agent: str = "", tool: str = "", detail: str = "") -> dict[str, Any]:
        """Enter BLOCKED when workflow cannot safely proceed."""
        current = self._current_phase_name()
        self.state.mark_blocked(reason)
        self.journal.log_event("error", current, "supervisor", {
            "reason": reason,
            "agent": agent,
            "tool": tool,
            "detail": detail,
        })
        self.journal.start_phase("BLOCKED", "supervisor")
        self.journal.end_phase({
            "reason": reason,
            "agent": agent,
            "tool": tool,
            "detail": detail,
        })
        self._save_state()
        return self._result("blocked", reason, {
            "blocked_from": current,
            "agent": agent,
            "tool": tool,
            "detail": detail,
        })

    def status(self) -> dict[str, Any]:
        """Return comprehensive workflow status."""
        journal_status = self.journal.get_current_status()
        return {
            "phase": self._current_phase_name(),
            "is_terminal": self._current_phase_name() in TERMINAL_PHASES,
            "project_dir": str(self.project_dir),
            "requirement": self.state.user_requirement[:200],
            "spec_approved": self.state.spec_approved,
            "attempt": f"{self.state.attempt}/{self.state.max_retries}",
            "can_retry": self.state.can_retry,
            "failures": len(self.state.failure_history),
            "journal": journal_status,
        }

    def resume(self) -> dict[str, Any]:
        """Resume from last interruption point."""
        resume_phase = self.journal.can_resume_from()
        if resume_phase is None:
            return self._result("nothing_to_resume", "No interrupted phase found.")
        return self._result("resuming", f"Resuming from phase: {resume_phase}", {
            "phase": resume_phase,
            "action": self._next_action_hint(resume_phase),
            "journal_status": self.journal.get_current_status(),
        })

    # ======================================================================
    # Phase Handlers (deterministic steps)
    # ======================================================================

    def _handle_init(self) -> dict[str, Any]:
        """INIT phase: template should already be copied."""
        template_path = self.project_dir / "spec_template.md"
        if template_path.is_file():
            return self._result("ai_needed", "Spec template is ready. Present it to user for filling.", {
                "phase": "INIT",
                "spec_template_path": str(template_path),
                "next_action": "Show spec_template.md to user, guide them to fill it out, then advance to SPEC_TEMPLATE.",
            })
        # Template missing — copy it
        self._copy_spec_template()
        return self._result("ai_needed", "Spec template copied. Present to user.", {
            "phase": "INIT",
            "spec_template_path": str(template_path),
        })

    def _handle_env_check(self) -> dict[str, Any]:
        """ENV_CHECK: Run environment and dependency checks."""
        issues = []

        # Check OS
        import platform
        os_name = platform.system()
        if os_name == "Windows":
            issues.append("Windows detected. Some simulation tools may not be available.")

        # Check required tools
        import shutil
        required_tools = ["verilator", "python3"]
        for tool in required_tools:
            if shutil.which(tool) is None:
                issues.append(f"Tool not found: {tool}")

        # Check Python packages
        required_packages = ["cocotb"]
        for pkg in required_packages:
            try:
                __import__(pkg)
            except ImportError:
                issues.append(f"Python package not installed: {pkg}")

        if issues:
            # Non-blocking issues are reported but don't block (unless critical)
            critical = [i for i in issues if "verilator" in i.lower() or "cocotb" in i.lower()]
            if critical:
                self.journal.log_event("error", "ENV_CHECK", "init-agent", {"issues": critical})
                return self._result("blocked", "Critical dependencies missing.", {
                    "critical_issues": critical,
                    "all_issues": issues,
                    "action": "Report to user and ask them to install missing dependencies.",
                })

        # Create project skeleton
        self._create_project_skeleton()

        self.journal.log_event("note", "ENV_CHECK", "init-agent", {
            "os": os_name,
            "issues": issues,
            "skeleton_created": True,
        })

        return self._result("env_ok", "Environment check passed. Project skeleton created.", {
            "phase": "ENV_CHECK",
            "os": os_name,
            "warnings": issues,
            "next_action": "Advance to CODE_GEN_RTL. Call the host real sub-agent tool for RTL agent with spec.json.",
        })

    def _handle_sim_running(self) -> dict[str, Any]:
        """SIM_RUNNING: Execute simulation via hw_flow.py."""
        project = self.project_dir
        timeout = 120  # default timeout; complex designs may need more
        max_retries = self.state.max_retries

        # Run simulation
        rc = subprocess.run(
            [
                sys.executable, str(_SCRIPTS / "hw_flow.py"),
                "simulate",
                "--project", str(project),
                "--timeout", str(timeout),
                "--max-retries", str(max_retries),
            ],
            capture_output=True, text=True,
        )

        self.journal.log_event("note", "SIM_RUNNING", "sim-agent", {
            "returncode": rc.returncode,
            "stdout_tail": rc.stdout[-500:] if rc.stdout else "",
            "stderr_tail": rc.stderr[-500:] if rc.stderr else "",
        })

        # Parse summary
        summary_path = project / "reports" / "summary.json"
        if summary_path.is_file():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            last_attempt = (summary.get("attempts") or [{}])[-1]
            passed = last_attempt.get("passed", False)

            if passed:
                return self._result("sim_passed", "Simulation PASSED.", {
                    "phase": "SIM_RUNNING",
                    "next_action": "Advance to SIM_PASSED, then to REPORT.",
                    "summary": last_attempt,
                })
            else:
                category = last_attempt.get("category", "unknown")
                if category == "dependency":
                    return self._result("blocked", "Simulation blocked: dependency missing.", {
                        "detail": last_attempt.get("detail", ""),
                        "category": category,
                    })
                return self._result("sim_failed", "Simulation FAILED.", {
                    "phase": "SIM_RUNNING",
                    "next_action": "Advance to SIM_FAILED, then call the host real sub-agent tool for debug-agent.",
                    "summary": last_attempt,
                    "can_retry": self.state.can_retry,
                })
        else:
            return self._result("blocked", "Simulation produced no summary.json.", {
                "stdout": rc.stdout[-1000:] if rc.stdout else "",
                "stderr": rc.stderr[-1000:] if rc.stderr else "",
            })

    # ======================================================================
    # Internal Helpers
    # ======================================================================

    def _current_phase_name(self) -> str:
        """Get current phase as a string matching PHASES list."""
        phase = self.state.phase
        if isinstance(phase, WorkflowPhase):
            return phase.value.upper()
        return str(phase).upper()

    def _set_phase(self, phase_name: str) -> None:
        """Set the current phase from a string name."""
        self.state.phase = WorkflowPhase(phase_name.lower())

    def _save_state(self) -> None:
        """Persist state to disk."""
        self.state.save(self.state_path)

    def _copy_spec_template(self) -> None:
        """Copy spec_template.md to project directory."""
        template_src = _SKILL_ROOT / "templates" / "spec_template.md"
        template_dst = self.project_dir / "spec_template.md"
        if template_src.is_file() and not template_dst.is_file():
            self.project_dir.mkdir(parents=True, exist_ok=True)
            template_dst.write_text(template_src.read_text(encoding="utf-8"), encoding="utf-8")

    def _create_project_skeleton(self) -> None:
        """Create the standard project directory structure."""
        dirs = ["rtl", "tests", "docs", "reports"]
        for d in dirs:
            (self.project_dir / d).mkdir(parents=True, exist_ok=True)

    def _next_action_hint(self, phase: str) -> str:
        """Return a hint about what the supervisor should do next."""
        hints = {
            "INIT": "Present spec_template.md to user for filling.",
            "SPEC_TEMPLATE": "User has filled the template. Review it for completeness, clarify if needed.",
            "SPEC_REVIEW": "Confirm understanding with user. If clear, call the host real sub-agent tool for spec-agent.",
            "SPEC_JSON_GEN": "Call the host real sub-agent tool for spec-agent. Record receipt, then present spec.json for confirmation.",
            "SPEC_CONFIRMED": "User confirmed spec.json. Run environment check.",
            "ENV_CHECK": "Check environment dependencies, create project skeleton.",
            "CODE_GEN_RTL": "Call the host real sub-agent tool for rtl-agent with spec.json. Record receipt with tool metadata.",
            "CODE_GEN_TB": "Call the host real sub-agent tool for testbench-agent with spec.json + RTL code. Record receipt with tool metadata.",
            "SIM_RUNNING": "Run simulation via orchestrator.py run.",
            "SIM_PASSED": "Simulation passed. Advance to REPORT.",
            "SIM_FAILED": "Simulation failed. Call the host real sub-agent tool for debug-agent.",
            "DEBUG": "Apply fix from debug-agent, then retry simulation.",
            "REPORT": "Call the host real sub-agent tool for report-agent. Record receipt with tool metadata.",
            "DELIVERED": "Task complete. Present deliverables to user.",
            "BLOCKED": "Task blocked. Report issue to user.",
        }
        return hints.get(phase, f"Handle phase: {phase}")

    def _result(self, status: str, message: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a structured result dict."""
        result: dict[str, Any] = {
            "status": status,
            "message": message,
            "phase": self._current_phase_name(),
        }
        if extra:
            result.update(extra)
        return result


# ==========================================================================
# CLI
# ==========================================================================


def main() -> int:
    parser = argparse.ArgumentParser(
        description="build-hw-verify orchestrator v2 — gate-enforced workflow engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ---- init ----
    init_p = subparsers.add_parser("init", help="initialize a new hardware design task")
    init_p.add_argument("-r", "--requirement", required=True, help="natural-language requirement")
    init_p.add_argument("-p", "--project-dir", required=True, help="project output directory")
    init_p.add_argument("--max-retries", type=int, default=3)

    # ---- advance ----
    adv_p = subparsers.add_parser("advance", help="advance to a target phase (gate-checked)")
    adv_p.add_argument("-p", "--project-dir", required=True, help="project directory")
    adv_p.add_argument("--to", required=True, help="target phase name")
    adv_p.add_argument("--agent", default="supervisor", help="agent performing this phase")
    adv_p.add_argument("--evidence", type=str, default=None, help="JSON evidence dict")

    # ---- run ----
    run_p = subparsers.add_parser("run", help="execute deterministic steps until gate")
    run_p.add_argument("-p", "--project-dir", required=True, help="project directory")

    # ---- confirm ----
    conf_p = subparsers.add_parser("confirm", help="record user confirmation")
    conf_p.add_argument("-p", "--project-dir", required=True, help="project directory")
    conf_p.add_argument("--phase", default=None, help="phase to confirm (default: current)")
    conf_p.add_argument("--note", default="", help="user note")

    # ---- receipt ----
    rcpt_p = subparsers.add_parser("receipt", help="record agent delegation receipt")
    rcpt_p.add_argument("-p", "--project-dir", required=True, help="project directory")
    rcpt_p.add_argument("--agent", required=True, help="agent name")
    rcpt_p.add_argument("--tool", required=True, choices=sorted(VALID_DELEGATION_TOOLS), help="host sub-agent tool used")
    rcpt_p.add_argument("--invocation-id", required=True, help="host tool invocation id")
    rcpt_p.add_argument("--artifact", action="append", default=[], help="artifact path produced by the sub-agent")
    rcpt_p.add_argument("--summary", default="", help="output summary")
    rcpt_p.add_argument("--hash", default="", help="output hash")

    # ---- block ----
    block_p = subparsers.add_parser("block", help="enter terminal BLOCKED state")
    block_p.add_argument("-p", "--project-dir", required=True, help="project directory")
    block_p.add_argument("--reason", required=True, help="blocking reason")
    block_p.add_argument("--agent", default="", help="agent related to the block")
    block_p.add_argument("--tool", default="", help="host sub-agent tool related to the block")
    block_p.add_argument("--detail", default="", help="additional detail")

    # ---- status ----
    stat_p = subparsers.add_parser("status", help="show workflow status")
    stat_p.add_argument("-p", "--project-dir", required=True, help="project directory")

    # ---- resume ----
    res_p = subparsers.add_parser("resume", help="resume from last interruption")
    res_p.add_argument("-p", "--project-dir", required=True, help="project directory")

    args = parser.parse_args()

    # Dispatch
    if args.command == "init":
        orch = Orchestrator(args.project_dir)
        result = orch.init(args.requirement, args.max_retries)
    elif args.command == "advance":
        orch = Orchestrator(args.project_dir)
        evidence = json.loads(args.evidence) if args.evidence else None
        result = orch.advance(args.to, agent=args.agent, evidence=evidence)
    elif args.command == "run":
        orch = Orchestrator(args.project_dir)
        result = orch.run()
    elif args.command == "confirm":
        orch = Orchestrator(args.project_dir)
        result = orch.confirm(args.phase, args.note)
    elif args.command == "receipt":
        orch = Orchestrator(args.project_dir)
        result = orch.receipt(
            args.agent,
            args.summary,
            args.hash,
            args.tool,
            args.invocation_id,
            args.artifact,
        )
    elif args.command == "block":
        orch = Orchestrator(args.project_dir)
        result = orch.block(args.reason, args.agent, args.tool, args.detail)
    elif args.command == "status":
        orch = Orchestrator(args.project_dir)
        result = orch.status()
    elif args.command == "resume":
        orch = Orchestrator(args.project_dir)
        result = orch.resume()
    else:
        parser.error(f"unknown command: {args.command}")
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
