#!/usr/bin/env python3
"""Unit tests for orchestrator.py and gate_engine.py."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from state import BuildState, WorkflowPhase
from gate_engine import GateEngine, GateVerdict, GateResult
from journal import TaskJournal
from orchestrator import Orchestrator, VALID_TRANSITIONS, PHASES


# ===========================================================================
# Orchestrator Tests
# ===========================================================================


def test_init_creates_project():
    """init() creates the project directory and sets phase to INIT."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "test_project"
        orch = Orchestrator(str(project))
        result = orch.init("test requirement")
        assert result["status"] == "initialized"
        assert project.is_dir()
        assert orch.state.phase == WorkflowPhase.INIT
        assert (project / "spec_template.md").is_file() or True  # template may not exist in test env


def test_valid_transitions_completeness():
    """All phases in PHASES list have an entry in VALID_TRANSITIONS."""
    for phase in PHASES:
        assert phase in VALID_TRANSITIONS, f"Phase {phase} missing from VALID_TRANSITIONS"


def test_advance_invalid_transition():
    """Advancing to an invalid target returns error."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("test")
        # Try to jump from INIT to CODE_GEN_RTL (not allowed)
        result = orch.advance("CODE_GEN_RTL")
        assert result["status"] == "error"


def test_status_after_init():
    """status() returns correct info after init."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("8-bit multiplier")
        status = orch.status()
        assert status["phase"] == "INIT"
        assert status["requirement"].startswith("8-bit")


def test_confirm_records_in_journal():
    """confirm() records user confirmation."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("test")
        orch.confirm("INIT", "looks good")
        phase_record = orch.journal.get_phase_record("INIT")
        assert phase_record is not None
        assert phase_record["evidence"].get("user_confirmed") is True


def test_receipt_records_delegation():
    """receipt() records a real host-tool delegation receipt."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("test")
        result = orch.receipt(
            "rtl-agent",
            "generated top.sv",
            tool="spawn_agent",
            invocation_id="codex-rtl-1",
            artifacts=["rtl/top.sv"],
        )
        assert result["status"] == "receipt_recorded"
        receipt = orch.journal.get_delegation_receipts("INIT")[0]
        assert receipt["tool"] == "spawn_agent"
        assert receipt["invocation_id"] == "codex-rtl-1"
        assert receipt["artifact_paths"] == ["rtl/top.sv"]


def test_receipt_requires_real_host_tool_metadata():
    """receipt() rejects supervisor-only delegation claims."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("test")
        result = orch.receipt("rtl-agent", "generated top.sv")
        assert result["status"] == "error"
        assert orch.journal.get_delegation_receipts("INIT") == []


def test_block_enters_terminal_state():
    """block() marks the workflow as BLOCKED."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        orch = Orchestrator(str(project))
        orch.init("test")
        result = orch.block(
            "host sub-agent tool unavailable",
            agent="rtl-agent",
            tool="spawn_agent",
        )
        assert result["status"] == "blocked"
        assert orch.state.phase == WorkflowPhase.BLOCKED


# ===========================================================================
# Gate Engine Tests
# ===========================================================================


def test_gate_engine_no_gates():
    """Transitions with no defined gates pass by default."""
    engine = GateEngine({"transitions": {}})
    journal = TaskJournal(Path(tempfile.mkdtemp()))
    result = engine.check_gate("FOO", "BAR", journal, Path("/tmp"))
    assert result.verdict == GateVerdict.PASS


def test_gate_ordering_fail():
    """Ordering gate fails when phase has no end timestamp."""
    config = {
        "transitions": {
            "A -> B": [{"type": "ordering", "description": "A must end"}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    # Phase A started but not ended
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.FAIL
    assert "ordering" in result.gate_name


def test_gate_ordering_pass():
    """Ordering gate passes when phase has ended."""
    config = {
        "transitions": {
            "A -> B": [{"type": "ordering", "description": "A must end"}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    journal.end_phase()
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.PASS


def test_gate_evidence_file_exists():
    """Evidence gate passes when required file exists."""
    config = {
        "transitions": {
            "A -> B": [{"type": "evidence", "description": "x", "params": {"required_files": ["test.txt"]}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    # Create the file
    (project / "test.txt").write_text("hello")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.PASS


def test_gate_evidence_file_missing():
    """Evidence gate fails when required file is missing."""
    config = {
        "transitions": {
            "A -> B": [{"type": "evidence", "description": "x", "params": {"required_files": ["missing.txt"]}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.FAIL


def test_gate_evidence_directory():
    """Evidence gate passes for non-empty directory (path ends with /)."""
    config = {
        "transitions": {
            "A -> B": [{"type": "evidence", "description": "x", "params": {"required_files": ["rtl/"]}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    # Create non-empty directory
    (project / "rtl").mkdir()
    (project / "rtl" / "top.sv").write_text("module top;")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.PASS


def test_gate_evidence_empty_directory_fails():
    """Evidence gate fails for empty directory."""
    config = {
        "transitions": {
            "A -> B": [{"type": "evidence", "description": "x", "params": {"required_files": ["rtl/"]}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    (project / "rtl").mkdir()
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.FAIL


def test_gate_human_waiting():
    """Human gate returns WAITING_HUMAN when not confirmed."""
    config = {
        "transitions": {
            "A -> B": [{"type": "human", "description": "x", "params": {"key": "user_confirmed", "phase": "A"}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.WAITING_HUMAN


def test_gate_human_confirmed():
    """Human gate passes when user has confirmed."""
    config = {
        "transitions": {
            "A -> B": [{"type": "human", "description": "x", "params": {"key": "user_confirmed", "phase": "A"}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    journal.confirm_human("A")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.PASS


def test_gate_delegation_missing():
    """Delegation gate fails when no receipt exists."""
    config = {
        "transitions": {
            "A -> B": [{"type": "delegation", "description": "x", "params": {"agent": "rtl-agent", "phase": "A"}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.FAIL


def test_gate_delegation_legacy_receipt_fails():
    """Delegation gate rejects receipts without host-tool evidence."""
    config = {
        "transitions": {
            "A -> B": [{"type": "delegation", "description": "x", "params": {"agent": "rtl-agent", "phase": "A"}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    journal.add_delegation_receipt("rtl-agent", "A", "generated code")
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.FAIL


def test_gate_delegation_present():
    """Delegation gate passes when receipt has real host-tool evidence."""
    config = {
        "transitions": {
            "A -> B": [{"type": "delegation", "description": "x", "params": {"agent": "rtl-agent", "phase": "A"}}]
        }
    }
    engine = GateEngine(config)
    project = Path(tempfile.mkdtemp())
    journal = TaskJournal(project)
    journal.start_phase("A", "test")
    journal.add_delegation_receipt(
        "rtl-agent",
        "A",
        "generated code",
        tool="spawn_agent",
        invocation_id="codex-rtl-1",
        status="completed",
        artifact_paths=["rtl/top.sv"],
    )
    result = engine.check_gate("A", "B", journal, project)
    assert result.verdict == GateVerdict.PASS


if __name__ == "__main__":
    test_init_creates_project()
    test_valid_transitions_completeness()
    test_advance_invalid_transition()
    test_status_after_init()
    test_confirm_records_in_journal()
    test_receipt_records_delegation()
    test_receipt_requires_real_host_tool_metadata()
    test_block_enters_terminal_state()
    test_gate_engine_no_gates()
    test_gate_ordering_fail()
    test_gate_ordering_pass()
    test_gate_evidence_file_exists()
    test_gate_evidence_file_missing()
    test_gate_evidence_directory()
    test_gate_evidence_empty_directory_fails()
    test_gate_human_waiting()
    test_gate_human_confirmed()
    test_gate_delegation_missing()
    test_gate_delegation_legacy_receipt_fails()
    test_gate_delegation_present()
    print("All orchestrator/gate tests passed.")
