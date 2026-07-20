#!/usr/bin/env python3
"""Unit tests for state.py — BuildState and WorkflowPhase."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from state import BuildState, WorkflowPhase


def test_phase_enum_values():
    """All expected phases exist and have lowercase string values."""
    expected = [
        "init", "spec_template", "spec_review", "spec_json_gen",
        "spec_confirmed", "env_check", "code_gen_rtl", "code_gen_tb",
        "sim_running", "sim_passed", "sim_failed", "debug",
        "report", "delivered", "blocked",
    ]
    for val in expected:
        phase = WorkflowPhase(val)
        assert phase.value == val


def test_terminal_phases():
    assert WorkflowPhase.DELIVERED.is_terminal
    assert WorkflowPhase.BLOCKED.is_terminal
    assert not WorkflowPhase.INIT.is_terminal
    assert not WorkflowPhase.SIM_RUNNING.is_terminal


def test_simulation_phases():
    assert WorkflowPhase.SIM_RUNNING.is_simulation
    assert WorkflowPhase.SIM_PASSED.is_simulation
    assert WorkflowPhase.SIM_FAILED.is_simulation
    assert not WorkflowPhase.CODE_GEN_RTL.is_simulation


def test_build_state_defaults():
    state = BuildState()
    assert state.phase == WorkflowPhase.INIT
    assert state.attempt == 1
    assert state.max_retries == 3
    assert state.can_retry
    assert not state.is_blocked


def test_record_failure():
    state = BuildState()
    state.record_failure("assertion", "mismatch", "rtl", "fixed")
    assert state.attempt == 2
    assert len(state.failure_history) == 1
    assert state.failure_history[0]["category"] == "assertion"


def test_repeated_failure():
    state = BuildState()
    state.record_failure("assertion", "first")
    state.record_failure("assertion", "second")
    assert state.repeated_failure
    state.record_failure("timeout", "third")
    assert not state.repeated_failure


def test_can_retry_exhaustion():
    state = BuildState(max_retries=2)
    assert state.can_retry  # attempt=1, max=2
    state.record_failure("x", "y")
    assert not state.can_retry  # attempt=2, max=2


def test_round_trip_dict():
    state = BuildState(
        user_requirement="test requirement",
        spec={"module_name": "top", "ports": []},
        spec_approved=True,
        phase=WorkflowPhase.CODE_GEN_RTL,
        project_dir="/tmp/test",
    )
    restored = BuildState.from_dict(state.to_dict())
    assert restored.user_requirement == "test requirement"
    assert restored.spec == {"module_name": "top", "ports": []}
    assert restored.spec_approved
    assert restored.phase == WorkflowPhase.CODE_GEN_RTL
    assert restored.project_dir == "/tmp/test"


def test_round_trip_json():
    state = BuildState(
        user_requirement="mul",
        phase=WorkflowPhase.SIM_PASSED,
    )
    json_str = state.to_json()
    restored = BuildState.from_json(json_str)
    assert restored.phase == WorkflowPhase.SIM_PASSED


def test_save_load(tmp_path=None):
    if tmp_path is None:
        tmp_path = Path(tempfile.mkdtemp())
    path = tmp_path / "state.json"
    state = BuildState(user_requirement="save test", phase=WorkflowPhase.ENV_CHECK)
    state.save(path)
    loaded = BuildState.load(path)
    assert loaded.user_requirement == "save test"
    assert loaded.phase == WorkflowPhase.ENV_CHECK


def test_invalid_phase_fallback():
    """Unknown phase values fall back to INIT."""
    data = {"phase": "nonexistent_phase_xyz"}
    state = BuildState.from_dict(data)
    assert state.phase == WorkflowPhase.INIT


if __name__ == "__main__":
    test_phase_enum_values()
    test_terminal_phases()
    test_simulation_phases()
    test_build_state_defaults()
    test_record_failure()
    test_repeated_failure()
    test_can_retry_exhaustion()
    test_round_trip_dict()
    test_round_trip_json()
    test_save_load()
    test_invalid_phase_fallback()
    print("All state tests passed.")
