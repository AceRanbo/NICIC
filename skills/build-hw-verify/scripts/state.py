#!/usr/bin/env python3
"""Workflow state management for the build-hw-verify Supervisor.

This module defines the ``BuildState`` type that the Supervisor agent uses
to track progression through the design → verify → deliver pipeline.
It corresponds to the state machine defined in ``workflow.yaml`` and the
architecture described in ``ARCHITECTURE.md``.

The classes here are **data containers** — they don't spawn agents or
touch the filesystem.  The Supervisor reads/writes them to pass context
between specialised agent calls.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any

# For type checking we reference SimResult; at runtime the import only
# executes when the caller already has hw_flow loaded.
try:
    from .hw_flow import SimResult
except ImportError:  # pragma: no cover — hw_flow may be on a different path
    SimResult = Any  # type: ignore[no-redef]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _serialize_sim_result(sim_result: Any) -> dict[str, Any]:
    """Convert a SimResult to a JSON-safe dict.

    Handles both the frozen dataclass ``SimResult`` from ``hw_flow`` and
    plain objects / dicts that may carry ``Path`` values.
    """
    # If it looks like a dict, use a shallow copy with stringified paths
    if isinstance(sim_result, dict):
        return {
            str(k): str(v) if isinstance(v, Path) else v
            for k, v in sim_result.items()
        }

    # Try dataclass asdict first
    if hasattr(sim_result, "__dataclass_fields__"):
        raw: dict[str, Any] = asdict(sim_result)
        for key, value in raw.items():
            if isinstance(value, Path):
                raw[key] = str(value)
        return raw

    # Fallback: extract public attributes (e.g. test fakes)
    raw = {
        k: str(v) if isinstance(v, Path) else v
        for k, v in vars(sim_result).items()
        if not k.startswith("_")
    }
    return raw


# ---------------------------------------------------------------------------
# WorkflowPhase — mirrors the states declared in workflow.yaml
# ---------------------------------------------------------------------------

class WorkflowPhase(str, Enum):
    """Ordered phases of the build-hw-verify state machine.

    10-phase gate-enforced workflow:
    INIT → SPEC_TEMPLATE → SPEC_REVIEW → SPEC_JSON_GEN → SPEC_CONFIRMED →
    ENV_CHECK → CODE_GEN_RTL → CODE_GEN_TB → SIM_RUNNING →
    [SIM_PASSED → REPORT → DELIVERED] | [SIM_FAILED → DEBUG → retry]
    """

    INIT = "init"
    SPEC_TEMPLATE = "spec_template"
    SPEC_REVIEW = "spec_review"
    SPEC_JSON_GEN = "spec_json_gen"
    SPEC_CONFIRMED = "spec_confirmed"
    ENV_CHECK = "env_check"
    CODE_GEN_RTL = "code_gen_rtl"
    CODE_GEN_TB = "code_gen_tb"
    SIM_RUNNING = "sim_running"
    SIM_PASSED = "sim_passed"
    SIM_FAILED = "sim_failed"
    DEBUG = "debug"
    REPORT = "report"
    DELIVERED = "delivered"
    BLOCKED = "blocked"

    @property
    def is_terminal(self) -> bool:
        """Terminal phases end the workflow with no further transitions."""
        return self in (WorkflowPhase.DELIVERED, WorkflowPhase.BLOCKED)

    @property
    def is_simulation(self) -> bool:
        """Phases during or immediately after simulation."""
        return self in (
            WorkflowPhase.SIM_RUNNING,
            WorkflowPhase.SIM_PASSED,
            WorkflowPhase.SIM_FAILED,
        )


# ---------------------------------------------------------------------------
# FailureRecord — one entry in the failure history log
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FailureRecord:
    """A single failure diagnosis captured during the retry loop."""

    attempt: int
    category: str
    detail: str
    fix_target: str | None = None  # "rtl" | "testbench" | "spec" | "environment"
    fix_applied: str | None = None  # human-readable summary of what was changed

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FailureRecord":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# ---------------------------------------------------------------------------
# BuildState — the core state container
# ---------------------------------------------------------------------------

@dataclass
class BuildState:
    """Supervisor workflow state, passed between every agent call.

    Mirrors the pseudocode class in ``ARCHITECTURE.md §6``.
    """

    # ---- input -----------------------------------------------------------
    user_requirement: str = ""

    # ---- spec phase ------------------------------------------------------
    spec: dict[str, Any] | None = None  # spec.json 内容
    spec_approved: bool = False

    # ---- code phase ------------------------------------------------------
    rtl_code: str | None = None  # rtl/*.sv 内容或摘要
    testbench_code: str | None = None  # tests/*.py 内容；tests/test_top.py 为 runner

    # ---- simulation phase ------------------------------------------------
    sim_result: SimResult | None = None  # type: ignore[valid-type]

    # ---- iteration control -----------------------------------------------
    attempt: int = 1
    max_retries: int = 3
    failure_history: list[dict[str, Any]] = field(default_factory=list)

    # ---- final delivery --------------------------------------------------
    design_doc: str | None = None
    datasheet: str | None = None

    # ---- derived / convenience -------------------------------------------
    phase: WorkflowPhase = WorkflowPhase.INIT
    project_dir: str = ""

    # ======================================================================
    # Properties
    # ======================================================================

    @property
    def can_retry(self) -> bool:
        """True when the retry budget hasn't been exhausted."""
        return self.attempt < self.max_retries

    @property
    def is_blocked(self) -> bool:
        """True when the workflow cannot proceed automatically."""
        return self.phase == WorkflowPhase.BLOCKED or (
            self.sim_result is not None
            and getattr(self.sim_result, "category", None) == "dependency"
        )

    @property
    def last_failure(self) -> dict[str, Any] | None:
        """Most recent failure record, or None."""
        return self.failure_history[-1] if self.failure_history else None

    @property
    def repeated_failure(self) -> bool:
        """True when the same category appears in the last two failures."""
        if len(self.failure_history) < 2:
            return False
        return (
            self.failure_history[-1].get("category")
            == self.failure_history[-2].get("category")
        )

    # ======================================================================
    # Phase transitions
    # ======================================================================

    def advance_to(self, phase: WorkflowPhase) -> None:
        """Set the current phase (no guard — callers decide validity)."""
        self.phase = phase

    def record_failure(
        self,
        category: str,
        detail: str,
        fix_target: str | None = None,
        fix_applied: str | None = None,
    ) -> None:
        """Append a failure record and increment the attempt counter."""
        self.failure_history.append(
            {
                "attempt": self.attempt,
                "category": category,
                "detail": detail,
                "fix_target": fix_target,
                "fix_applied": fix_applied,
            }
        )
        self.attempt += 1

    def mark_sim_passed(self) -> None:
        """Transition from SIM_RUNNING → SIM_PASSED."""
        self.phase = WorkflowPhase.SIM_PASSED

    def mark_sim_failed(self) -> None:
        """Transition from SIM_RUNNING → SIM_FAILED."""
        self.phase = WorkflowPhase.SIM_FAILED

    def mark_blocked(self, reason: str) -> None:
        """Enter the BLOCKED terminal state."""
        self.phase = WorkflowPhase.BLOCKED
        # stash the reason inside the last sim_result detail if available
        if self.sim_result is not None:
            object.__setattr__(self.sim_result, "detail", reason)

    def mark_delivered(self) -> None:
        """Enter the DELIVERED terminal state."""
        self.phase = WorkflowPhase.DELIVERED

    # ======================================================================
    # Serialization — allow state to be saved/restored between agent calls
    # ======================================================================

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for JSON persistence."""
        payload: dict[str, Any] = {
            "user_requirement": self.user_requirement,
            "spec": self.spec,
            "spec_approved": self.spec_approved,
            "rtl_code": self.rtl_code,
            "testbench_code": self.testbench_code,
            "attempt": self.attempt,
            "max_retries": self.max_retries,
            "failure_history": self.failure_history,
            "design_doc": self.design_doc,
            "datasheet": self.datasheet,
            "phase": self.phase.value if isinstance(self.phase, WorkflowPhase) else self.phase,
            "project_dir": self.project_dir,
        }
        if self.sim_result is not None:
            payload["sim_result"] = _serialize_sim_result(self.sim_result)
        else:
            payload["sim_result"] = None
        return payload

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BuildState":
        """Restore state from a dictionary (e.g. from JSON)."""
        state = cls()
        state.user_requirement = d.get("user_requirement", "")
        state.spec = d.get("spec")
        state.spec_approved = d.get("spec_approved", False)
        state.rtl_code = d.get("rtl_code")
        state.testbench_code = d.get("testbench_code")
        state.attempt = d.get("attempt", 1)
        state.max_retries = d.get("max_retries", 3)
        state.failure_history = d.get("failure_history", [])
        state.design_doc = d.get("design_doc")
        state.datasheet = d.get("datasheet")
        state.project_dir = d.get("project_dir", "")

        phase_raw = d.get("phase", "init")
        try:
            state.phase = WorkflowPhase(phase_raw)
        except ValueError:
            state.phase = WorkflowPhase.INIT

        if d.get("sim_result"):
            try:
                state.sim_result = SimResult(**d["sim_result"])
            except (TypeError, AttributeError):
                # SimResult not importable — store as raw dict
                state.sim_result = d["sim_result"]  # type: ignore[assignment]
        return state

    def to_json(self, indent: int = 2) -> str:
        """Serialize to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str) -> "BuildState":
        """Deserialize from a JSON string."""
        return cls.from_dict(json.loads(text))

    def save(self, path: Path) -> None:
        """Write state as JSON to *path*."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "BuildState":
        """Read state from a JSON file at *path*."""
        return cls.from_json(path.read_text(encoding="utf-8"))


# ==========================================================================
# Quick self-check
# ==========================================================================

if __name__ == "__main__":
    # Round-trip sanity test (no pytest required)
    state = BuildState(
        user_requirement="做一个 8 位无符号乘法器，输入 a[7:0] b[7:0]，输出 c[15:0] = a*b",
        spec={
            "module_name": "top",
            "ports": [
                {"name": "a", "direction": "input", "width": 8},
                {"name": "b", "direction": "input", "width": 8},
                {"name": "c", "direction": "output", "width": 16},
            ],
            "operation": {"kind": "mul"},
        },
        spec_approved=True,
        phase=WorkflowPhase.SPEC_CONFIRMED,
    )
    state.record_failure("assertion", "observed=0 expected=6", "rtl", "fixed sign extension")

    # to_dict → from_dict round-trip
    restored = BuildState.from_dict(state.to_dict())
    assert restored.user_requirement == state.user_requirement
    assert restored.spec == state.spec
    assert restored.phase == WorkflowPhase.SPEC_CONFIRMED
    assert restored.attempt == 2
    assert len(restored.failure_history) == 1
    assert restored.can_retry  # attempt=2, max=3

    # to_json → from_json round-trip
    json_str = state.to_json()
    from_json = BuildState.from_json(json_str)
    assert from_json.phase == WorkflowPhase.SPEC_CONFIRMED
    assert from_json.attempt == 2

    print("✓ BuildState round-trip OK")
    print(f"  phase={state.phase.value}, attempt={state.attempt}, can_retry={state.can_retry}")
    print(f"  failure_history entries={len(state.failure_history)}")
