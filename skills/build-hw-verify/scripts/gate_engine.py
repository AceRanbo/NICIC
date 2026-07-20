#!/usr/bin/env python3
"""Gate Engine — Deterministic workflow gate enforcement.

This module provides **code-level** enforcement of workflow transitions.
Unlike natural language constraints, these gates cannot be bypassed by the
LLM supervisor. The orchestrator calls `check_gate()` before every phase
transition; if the gate fails, the transition is rejected with a machine-
readable error.

Key enforcement mechanisms:
1. Ordering Invariant — phase N requires phase N-1 to have an end_timestamp.
2. Evidence Check — required files must exist and pass schema validation.
3. Delegation Receipt — sub-agent completion receipts must be recorded.
4. Human Gate — user confirmation flag must be set.
5. Review Gate — review-agent approval must be recorded.

References:
- arXiv 2606.26924 "A Deterministic Control Plane for LLM Coding Agents"
- Aharness project (typed gates + delegation receipts)
- Spring AI checkpoint-based pause pattern
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Gate Result
# ---------------------------------------------------------------------------


class GateVerdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WAITING_HUMAN = "waiting_human"
    WAITING_REVIEW = "waiting_review"


@dataclass(frozen=True)
class GateResult:
    """Result of a gate check."""
    verdict: GateVerdict
    gate_name: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "gate_name": self.gate_name,
            "message": self.message,
            "details": self.details,
        }


# ---------------------------------------------------------------------------
# Gate Types
# ---------------------------------------------------------------------------


class GateType(str, Enum):
    """Types of gates that can guard a transition."""
    ORDERING = "ordering"          # Previous phase must be completed
    EVIDENCE = "evidence"          # Required files/artifacts must exist
    SCHEMA = "schema"              # File must pass JSON schema validation
    DELEGATION = "delegation"      # Agent delegation receipt required
    HUMAN = "human"                # User confirmation required
    REVIEW = "review"              # Review agent approval required
    ENV_CHECK = "env_check"        # Environment/dependency check


# ---------------------------------------------------------------------------
# Gate Definition (loaded from gates.yaml)
# ---------------------------------------------------------------------------


@dataclass
class GateDefinition:
    """A single gate definition for a phase transition."""
    gate_type: GateType
    description: str
    params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "GateDefinition":
        return cls(
            gate_type=GateType(d["type"]),
            description=d.get("description", ""),
            params=d.get("params", {}),
        )


@dataclass
class TransitionGates:
    """All gates that guard a specific phase transition."""
    from_phase: str
    to_phase: str
    gates: list[GateDefinition] = field(default_factory=list)

    @classmethod
    def from_dict(cls, from_phase: str, to_phase: str, gates_list: list[dict]) -> "TransitionGates":
        return cls(
            from_phase=from_phase,
            to_phase=to_phase,
            gates=[GateDefinition.from_dict(g) for g in gates_list],
        )


# ---------------------------------------------------------------------------
# Gate Engine
# ---------------------------------------------------------------------------


class GateEngine:
    """Deterministic gate enforcement engine.

    Loads gate definitions from gates.yaml and checks them before
    any phase transition is allowed.
    """

    def __init__(self, gates_config: dict[str, Any]) -> None:
        """Initialize with parsed gates.yaml content."""
        self.transitions: dict[tuple[str, str], TransitionGates] = {}
        self._load_config(gates_config)

    def _load_config(self, config: dict[str, Any]) -> None:
        """Parse gates.yaml structure into TransitionGates."""
        for transition_key, gates_list in config.get("transitions", {}).items():
            parts = transition_key.split("->")
            if len(parts) != 2:
                continue
            from_phase = parts[0].strip()
            to_phase = parts[1].strip()
            self.transitions[(from_phase, to_phase)] = TransitionGates.from_dict(
                from_phase, to_phase, gates_list
            )

    @classmethod
    def from_yaml_file(cls, path: Path) -> "GateEngine":
        """Load gate engine from a YAML file."""
        try:
            import yaml
        except ImportError:
            raise ImportError(
                "PyYAML is required for gate enforcement. Run: pip install pyyaml"
            )
        content = path.read_text(encoding="utf-8")
        config = yaml.safe_load(content)
        return cls(config)

    @classmethod
    def from_dict(cls, config: dict[str, Any]) -> "GateEngine":
        """Load gate engine from a pre-parsed dict."""
        return cls(config)

    def check_gate(
        self,
        from_phase: str,
        to_phase: str,
        journal: Any,
        project_dir: Path | None = None,
    ) -> GateResult:
        """Check all gates for a transition. Returns first failure or PASS.

        Args:
            from_phase: Current phase name.
            to_phase: Target phase name.
            journal: TaskJournal instance for reading state.
            project_dir: Project directory for file existence checks.

        Returns:
            GateResult with verdict PASS, FAIL, WAITING_HUMAN, or WAITING_REVIEW.
        """
        key = (from_phase, to_phase)
        transition = self.transitions.get(key)

        if transition is None:
            # No gates defined for this transition — check if transition is even allowed
            # If no gate definition exists, we allow it (backward compat for unlisted transitions)
            return GateResult(
                verdict=GateVerdict.PASS,
                gate_name="no_gates_defined",
                message=f"No gates defined for {from_phase} -> {to_phase}, transition allowed.",
            )

        for gate_def in transition.gates:
            result = self._check_single_gate(gate_def, from_phase, to_phase, journal, project_dir)
            if result.verdict != GateVerdict.PASS:
                return result

        return GateResult(
            verdict=GateVerdict.PASS,
            gate_name="all_gates_passed",
            message=f"All gates passed for {from_phase} -> {to_phase}.",
        )

    def _check_single_gate(
        self,
        gate_def: GateDefinition,
        from_phase: str,
        to_phase: str,
        journal: Any,
        project_dir: Path | None,
    ) -> GateResult:
        """Dispatch to the appropriate gate checker."""
        checkers = {
            GateType.ORDERING: self._check_ordering,
            GateType.EVIDENCE: self._check_evidence,
            GateType.SCHEMA: self._check_schema,
            GateType.DELEGATION: self._check_delegation,
            GateType.HUMAN: self._check_human,
            GateType.REVIEW: self._check_review,
            GateType.ENV_CHECK: self._check_env,
        }
        checker = checkers.get(gate_def.gate_type)
        if checker is None:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name=f"unknown_{gate_def.gate_type.value}",
                message=f"Unknown gate type: {gate_def.gate_type.value}",
            )
        return checker(gate_def, from_phase, to_phase, journal, project_dir)

    # ------------------------------------------------------------------
    # Individual gate checkers
    # ------------------------------------------------------------------

    def _check_ordering(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Ordering Invariant: from_phase must have an end_timestamp."""
        phase_record = journal.get_phase_record(from_phase)
        if phase_record is None:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="ordering_invariant",
                message=f"Phase '{from_phase}' has no record in journal. Cannot transition to '{to_phase}'.",
                details={"required_phase": from_phase},
            )
        if phase_record.get("ended_at") is None:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="ordering_invariant",
                message=f"Phase '{from_phase}' has not ended (no end_timestamp). Cannot proceed to '{to_phase}'.",
                details={"phase": from_phase, "started_at": phase_record.get("started_at")},
            )
        return GateResult(verdict=GateVerdict.PASS, gate_name="ordering_invariant", message="OK")

    def _check_evidence(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Evidence Check: required files/directories must exist.

        Path rules:
        - Ends with '/' → directory must exist and contain at least one file
        - Contains '*' → glob pattern, at least one match required
        - Otherwise → exact file must exist
        """
        required_files = gate_def.params.get("required_files", [])
        if not project_dir:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="evidence_check",
                message="No project directory set, cannot verify evidence files.",
            )
        missing = []
        for rel_path in required_files:
            full_path = project_dir / rel_path
            if rel_path.endswith("/"):
                # Directory check: must exist and be non-empty
                if not full_path.is_dir() or not any(full_path.iterdir()):
                    missing.append(rel_path)
            elif "*" in rel_path:
                # Glob check: at least one match
                if not list(project_dir.glob(rel_path)):
                    missing.append(rel_path)
            else:
                if not full_path.is_file():
                    missing.append(rel_path)
        if missing:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="evidence_check",
                message=f"Required evidence missing: {missing}",
                details={"missing_files": missing, "project_dir": str(project_dir)},
            )
        return GateResult(verdict=GateVerdict.PASS, gate_name="evidence_check", message="OK")

    def _check_schema(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Schema Validation: a JSON file must pass its schema."""
        file_rel = gate_def.params.get("file")
        schema_rel = gate_def.params.get("schema")
        if not file_rel or not schema_rel or not project_dir:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message="Schema gate misconfigured: missing file or schema param.",
            )

        file_path = project_dir / file_rel
        # Schema path is relative to the skill directory
        schema_path = Path(__file__).resolve().parent.parent / schema_rel

        if not file_path.is_file():
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message=f"File to validate does not exist: {file_rel}",
            )
        if not schema_path.is_file():
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message=f"Schema file not found: {schema_rel}. Ensure the skill directory is intact.",
            )

        try:
            import jsonschema
            data = json.loads(file_path.read_text(encoding="utf-8"))
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            jsonschema.validate(data, schema)
        except ImportError:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message="Python package 'jsonschema' is not installed. Run: pip install jsonschema",
            )
        except json.JSONDecodeError as e:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message=f"Invalid JSON in {file_rel}: {e}",
            )
        except Exception as e:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="schema_validation",
                message=f"Schema validation failed for {file_rel}: {e}",
            )

        return GateResult(verdict=GateVerdict.PASS, gate_name="schema_validation", message="OK")

    def _check_delegation(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Delegation Receipt: required agent must have a completion receipt."""
        required_agent = gate_def.params.get("agent")
        required_phase = gate_def.params.get("phase", from_phase)

        if not required_agent:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="delegation_receipt",
                message="Delegation gate misconfigured: missing 'agent' param.",
            )

        valid_tools = {"delegate_subagent", "spawn_agent"}
        receipts = journal.get_delegation_receipts(required_phase)
        agent_receipts = [r for r in receipts if r.get("agent") == required_agent]
        valid_receipts = [
            r for r in agent_receipts
            if r.get("tool") in valid_tools
            and r.get("status") == "completed"
            and r.get("invocation_id")
            and r.get("artifact_paths")
        ]

        if not agent_receipts:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="delegation_receipt",
                message=f"No delegation receipt found for agent '{required_agent}' in phase '{required_phase}'.",
                details={"required_agent": required_agent, "phase": required_phase},
            )

        if not valid_receipts:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="delegation_receipt",
                message=(
                    f"Delegation receipt for agent '{required_agent}' in phase "
                    f"'{required_phase}' lacks real host sub-agent tool evidence."
                ),
                details={
                    "required_agent": required_agent,
                    "phase": required_phase,
                    "valid_tools": sorted(valid_tools),
                    "required_fields": ["tool", "status=completed", "invocation_id", "artifact_paths"],
                },
            )

        return GateResult(verdict=GateVerdict.PASS, gate_name="delegation_receipt", message="OK")

    def _check_human(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Human Gate: user must have explicitly confirmed."""
        confirmation_key = gate_def.params.get("key", "user_confirmed")
        phase_to_check = gate_def.params.get("phase", from_phase)

        phase_record = journal.get_phase_record(phase_to_check)
        if phase_record is None:
            return GateResult(
                verdict=GateVerdict.WAITING_HUMAN,
                gate_name="human_gate",
                message=f"Waiting for user confirmation (phase '{phase_to_check}' not found).",
            )

        evidence = phase_record.get("evidence", {})
        if not evidence.get(confirmation_key, False):
            return GateResult(
                verdict=GateVerdict.WAITING_HUMAN,
                gate_name="human_gate",
                message=f"Waiting for user confirmation: '{confirmation_key}' not set in phase '{phase_to_check}'.",
                details={"key": confirmation_key, "phase": phase_to_check},
            )

        return GateResult(verdict=GateVerdict.PASS, gate_name="human_gate", message="OK")

    def _check_review(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Review Gate: review-agent must have approved."""
        review_phase = gate_def.params.get("review_phase", from_phase)

        phase_record = journal.get_phase_record(review_phase)
        if phase_record is None:
            return GateResult(
                verdict=GateVerdict.WAITING_REVIEW,
                gate_name="review_gate",
                message=f"Review agent has not been invoked for phase '{review_phase}'.",
            )

        evidence = phase_record.get("evidence", {})
        review_status = evidence.get("review_status")

        if review_status == "approved":
            return GateResult(verdict=GateVerdict.PASS, gate_name="review_gate", message="OK")
        elif review_status == "rejected":
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="review_gate",
                message=f"Review agent rejected phase '{review_phase}': {evidence.get('review_reason', 'no reason')}",
                details={"reason": evidence.get("review_reason")},
            )
        else:
            return GateResult(
                verdict=GateVerdict.WAITING_REVIEW,
                gate_name="review_gate",
                message=f"Waiting for review-agent approval on phase '{review_phase}'.",
            )

    def _check_env(
        self, gate_def: GateDefinition, from_phase: str, to_phase: str,
        journal: Any, project_dir: Path | None,
    ) -> GateResult:
        """Environment Check: required tools/packages must be available."""
        required_tools = gate_def.params.get("tools", [])
        import shutil

        missing = []
        for tool in required_tools:
            if shutil.which(tool) is None:
                missing.append(tool)

        if missing:
            return GateResult(
                verdict=GateVerdict.FAIL,
                gate_name="env_check",
                message=f"Required tools not found in PATH: {missing}",
                details={"missing_tools": missing},
            )

        return GateResult(verdict=GateVerdict.PASS, gate_name="env_check", message="OK")


# ---------------------------------------------------------------------------
# Convenience: load from default location
# ---------------------------------------------------------------------------

def load_default_gate_engine() -> GateEngine:
    """Load the gate engine from the default gates.yaml location."""
    gates_path = Path(__file__).resolve().parent.parent / "gates.yaml"
    if gates_path.is_file():
        return GateEngine.from_yaml_file(gates_path)
    # Return an empty engine (no gates enforced) if file missing
    return GateEngine({"transitions": {}})
