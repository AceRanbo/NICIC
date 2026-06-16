#!/usr/bin/env python3
"""Tests for BuildState and the state management module."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# Ensure the scripts directory is importable
_scripts = Path(__file__).resolve().parents[2] / "skills" / "build-hw-verify" / "scripts"
sys.path.insert(0, str(_scripts))

from state import BuildState, FailureRecord, WorkflowPhase


# ==========================================================================
# WorkflowPhase
# ==========================================================================


def test_workflow_phase_is_terminal():
    assert WorkflowPhase.DELIVERED.is_terminal
    assert WorkflowPhase.BLOCKED.is_terminal
    assert not WorkflowPhase.RECEIVED.is_terminal
    assert not WorkflowPhase.SIM_RUNNING.is_terminal


def test_workflow_phase_is_simulation():
    assert WorkflowPhase.SIM_RUNNING.is_simulation
    assert WorkflowPhase.SIM_PASSED.is_simulation
    assert WorkflowPhase.SIM_FAILED.is_simulation
    assert not WorkflowPhase.RECEIVED.is_simulation
    assert not WorkflowPhase.DELIVERED.is_simulation


def test_workflow_phase_from_string():
    assert WorkflowPhase("received") == WorkflowPhase.RECEIVED
    assert WorkflowPhase("delivered") == WorkflowPhase.DELIVERED


# ==========================================================================
# FailureRecord
# ==========================================================================


def test_failure_record_creation():
    fr = FailureRecord(attempt=1, category="assertion", detail="mismatch")
    assert fr.attempt == 1
    assert fr.category == "assertion"
    assert fr.fix_target is None
    assert fr.fix_applied is None


def test_failure_record_round_trip():
    fr = FailureRecord(
        attempt=2,
        category="syntax",
        detail="missing semicolon",
        fix_target="rtl",
        fix_applied="added semicolon at line 42",
    )
    d = fr.to_dict()
    restored = FailureRecord.from_dict(d)
    assert restored == fr


# ==========================================================================
# BuildState — basic lifecycle
# ==========================================================================


def test_buildstate_defaults():
    state = BuildState(user_requirement="test")
    assert state.phase == WorkflowPhase.RECEIVED
    assert state.attempt == 1
    assert state.max_retries == 3
    assert state.can_retry
    assert not state.is_blocked
    assert state.spec is None
    assert state.rtl_code is None
    assert state.sim_result is None
    assert state.failure_history == []


def test_buildstate_spec_phase():
    state = BuildState(
        user_requirement="8-bit adder",
        spec={"module_name": "top", "ports": []},
        spec_approved=True,
        phase=WorkflowPhase.SPEC_APPROVED,
    )
    assert state.spec is not None
    assert state.spec_approved
    assert state.phase == WorkflowPhase.SPEC_APPROVED


# ==========================================================================
# Failure recording & retry logic
# ==========================================================================


def test_record_failure_increments_attempt():
    state = BuildState(user_requirement="test")
    assert state.attempt == 1
    state.record_failure("assertion", "test failure", "rtl", "fixed")
    assert state.attempt == 2
    assert len(state.failure_history) == 1
    assert state.can_retry  # 2 < 3


def test_cannot_retry_after_exhaustion():
    state = BuildState(user_requirement="test", max_retries=2)
    state.record_failure("assertion", "fail 1")
    assert state.attempt == 2
    assert not state.can_retry  # 2 >= 2


def test_repeated_failure_detection():
    state = BuildState(user_requirement="test")
    state.record_failure("syntax", "bad systemverilog")
    assert not state.repeated_failure
    state.record_failure("syntax", "still bad")
    assert state.repeated_failure


def test_repeated_failure_different_category():
    state = BuildState(user_requirement="test")
    state.record_failure("syntax", "bad systemverilog")
    state.record_failure("assertion", "wrong output")
    assert not state.repeated_failure


def test_last_failure():
    state = BuildState(user_requirement="test")
    assert state.last_failure is None
    state.record_failure("syntax", "first")
    state.record_failure("assertion", "second")
    assert state.last_failure["category"] == "assertion"


# ==========================================================================
# Phase transitions
# ==========================================================================


def test_advance_to():
    state = BuildState(user_requirement="test")
    state.advance_to(WorkflowPhase.SPEC_DRAFT)
    assert state.phase == WorkflowPhase.SPEC_DRAFT


def test_mark_sim_passed():
    state = BuildState(user_requirement="test", phase=WorkflowPhase.SIM_RUNNING)
    state.mark_sim_passed()
    assert state.phase == WorkflowPhase.SIM_PASSED


def test_mark_sim_failed():
    state = BuildState(user_requirement="test", phase=WorkflowPhase.SIM_RUNNING)
    state.mark_sim_failed()
    assert state.phase == WorkflowPhase.SIM_FAILED


def test_mark_blocked():
    state = BuildState(user_requirement="test")
    state.mark_blocked("cannot find verilator")
    assert state.phase == WorkflowPhase.BLOCKED
    assert state.phase.is_terminal


def test_mark_delivered():
    state = BuildState(user_requirement="test")
    state.mark_delivered()
    assert state.phase == WorkflowPhase.DELIVERED
    assert state.phase.is_terminal


# ==========================================================================
# Serialization round-trip
# ==========================================================================


def test_to_dict_and_from_dict():
    state = BuildState(
        user_requirement="8-bit signed multiplier",
        spec={"module_name": "top", "operation": {"kind": "mul"}},
        spec_approved=True,
        rtl_code="module top(...); endmodule",
        testbench_code="import cocotb\n...",
        attempt=2,
        max_retries=5,
        failure_history=[
            {"attempt": 1, "category": "syntax", "detail": "bad", "fix_target": "rtl", "fix_applied": "fixed"}
        ],
        phase=WorkflowPhase.SIM_RUNNING,
        project_dir="/tmp/proj",
    )
    d = state.to_dict()
    restored = BuildState.from_dict(d)

    assert restored.user_requirement == state.user_requirement
    assert restored.spec == state.spec
    assert restored.spec_approved == state.spec_approved
    assert restored.rtl_code == state.rtl_code
    assert restored.testbench_code == state.testbench_code
    assert restored.attempt == 2
    assert restored.max_retries == 5
    assert restored.phase == WorkflowPhase.SIM_RUNNING
    assert restored.project_dir == "/tmp/proj"
    assert len(restored.failure_history) == 1


def test_to_json_and_from_json():
    state = BuildState(user_requirement="adder", phase=WorkflowPhase.CODE_GEN)
    json_str = state.to_json()
    restored = BuildState.from_json(json_str)
    assert restored.user_requirement == "adder"
    assert restored.phase == WorkflowPhase.CODE_GEN


def test_json_is_valid():
    state = BuildState(user_requirement="test")
    # Must parse without error
    json.loads(state.to_json())


def test_save_and_load():
    state = BuildState(
        user_requirement="test project",
        phase=WorkflowPhase.SPEC_APPROVED,
        spec={"module_name": "top"},
    )
    with TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "state.json"
        state.save(path)
        assert path.is_file()

        loaded = BuildState.load(path)
        assert loaded.user_requirement == state.user_requirement
        assert loaded.phase == WorkflowPhase.SPEC_APPROVED
        assert loaded.spec == {"module_name": "top"}


def test_unknown_phase_falls_back():
    state = BuildState(user_requirement="test")
    d = state.to_dict()
    d["phase"] = "nonexistent_phase"
    restored = BuildState.from_dict(d)
    assert restored.phase == WorkflowPhase.RECEIVED


# ==========================================================================
# is_blocked logic
# ==========================================================================


def test_is_blocked_when_phase_is_blocked():
    state = BuildState(user_requirement="test", phase=WorkflowPhase.BLOCKED)
    assert state.is_blocked


class _FakeSimResult:
    """Minimal fake for testing is_blocked with dependency category."""

    def __init__(self, category):
        self.category = category


def test_is_blocked_when_dependency():
    state = BuildState(user_requirement="test", phase=WorkflowPhase.SIM_FAILED)
    state.sim_result = _FakeSimResult("dependency")  # type: ignore[assignment]
    assert state.is_blocked


def test_is_not_blocked_for_assertion():
    state = BuildState(user_requirement="test", phase=WorkflowPhase.SIM_FAILED)
    state.sim_result = _FakeSimResult("assertion")  # type: ignore[assignment]
    assert not state.is_blocked


# ==========================================================================
# SimResult serialization handles Path objects
# ==========================================================================


class _FakeSimResultWithPath:
    def __init__(self):
        self.passed = True
        self.category = "pass"
        self.detail = "ok"
        self.tests = 2
        self.failures = 0
        self.log_path = Path("/tmp/fake.log")
        self.results_xml = Path("/tmp/fake.xml")
        self.returncode = 0


def test_sim_result_path_conversion():
    state = BuildState(user_requirement="test")
    state.sim_result = _FakeSimResultWithPath()  # type: ignore[assignment]
    d = state.to_dict()
    assert isinstance(d["sim_result"]["log_path"], str)
    assert isinstance(d["sim_result"]["results_xml"], str)
    # Ensure the whole dict is JSON-serializable
    json.dumps(d)


# ==========================================================================
# Run
# ==========================================================================

if __name__ == "__main__":
    import inspect

    tests = [
        (name, fn)
        for name, fn in locals().items()
        if name.startswith("test_") and callable(fn)
    ]
    passed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✓ {name}")
            passed += 1
        except Exception:
            print(f"  ✗ {name}")
            import traceback

            traceback.print_exc()
    print(f"\n{passed}/{len(tests)} passed")
    if passed < len(tests):
        sys.exit(1)
