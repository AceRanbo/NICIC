#!/usr/bin/env python3
"""Tests for the orchestrator — deterministic workflow engine."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

_SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS))

from state import BuildState, WorkflowPhase
from orchestrator import Orchestrator, parse_file_blocks, write_agent_file_blocks


# ==========================================================================
# Orchestrator init
# ==========================================================================


def test_init_creates_state_and_project():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "project"
        orch = Orchestrator(state_path)
        orch.init("test requirement", str(project), max_retries=5)

        assert state_path.is_file()
        loaded = BuildState.load(state_path)
        assert loaded.user_requirement == "test requirement"
        assert loaded.phase == WorkflowPhase.RECEIVED
        assert loaded.max_retries == 5
        assert loaded.project_dir == str(project)
        assert project.is_dir()


# ==========================================================================
# Orchestrator advance
# ==========================================================================


def test_advance_to_spec_approved():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        spec_path = Path(tmp) / "spec.json"
        spec_path.write_text(json.dumps({"module_name": "top", "operation": {"kind": "add"}}))

        orch = Orchestrator(state_path)
        orch.init("adder", str(Path(tmp) / "proj"))
        orch.advance_to("spec_approved", spec_file=str(spec_path))

        assert orch.state.phase == WorkflowPhase.SPEC_APPROVED
        assert orch.state.spec_approved
        assert orch.state.spec == {"module_name": "top", "operation": {"kind": "add"}}


def test_advance_to_spec_draft_writes_review_file_without_approval():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        source_spec = Path(tmp) / "draft.json"
        spec = {"module_name": "top", "operation": {"kind": "add"}}
        source_spec.write_text(json.dumps(spec), encoding="utf-8")

        orch = Orchestrator(state_path)
        orch.init("adder", str(project))
        orch.advance_to("spec_draft", spec_file=str(source_spec))

        project_spec = project / "spec.json"
        assert orch.state.phase == WorkflowPhase.SPEC_DRAFT
        assert not orch.state.spec_approved
        assert orch.state.spec == spec
        assert json.loads(project_spec.read_text(encoding="utf-8")) == spec

        result = orch.run()
        assert result["status"] == "waiting"
        assert result["spec_approved"] is False
        assert result["spec_path"] == str(project_spec)


def test_advance_to_spec_approved_reuses_draft_spec_file():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        source_spec = Path(tmp) / "draft.json"
        spec = {"module_name": "top", "operation": {"kind": "add"}}
        source_spec.write_text(json.dumps(spec), encoding="utf-8")

        orch = Orchestrator(state_path)
        orch.init("adder", str(project))
        orch.advance_to("spec_draft", spec_file=str(source_spec))
        orch.advance_to("spec_approved")

        assert orch.state.phase == WorkflowPhase.SPEC_APPROVED
        assert orch.state.spec_approved
        assert orch.state.spec == spec


def test_advance_rejects_bad_phase():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test", str(Path(tmp) / "proj"))
        try:
            orch.advance_to("nonexistent_phase")
            assert False, "should have exited"
        except SystemExit:
            pass


# ==========================================================================
# Orchestrator run — AI gates
# ==========================================================================


def test_run_stops_at_received_for_spec_agent():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("make me a multiplier", str(Path(tmp) / "proj"))

        result = orch.run()
        assert result["action"] == "spawn_agent"
        assert result["agent"] == "Spec Agent"
        assert result["phase"] == "received"
        assert "multiplier" in result["context"]["requirement"]


def test_run_stops_at_spec_draft_for_approval():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test", str(Path(tmp) / "proj"))
        orch.state.advance_to(WorkflowPhase.SPEC_DRAFT)
        orch.state.spec = {"module_name": "top"}
        orch._save()

        result = orch.run()
        assert result["status"] == "waiting"
        assert result["spec"] == {"module_name": "top"}


# ==========================================================================
# Orchestrator run — general agent-generated path
# ==========================================================================


def test_run_approved_spec_stops_for_rtl_and_testbench_agents():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        orch = Orchestrator(state_path)
        orch.init("unsigned 8-bit adder", str(project))
        orch.state.spec = {
            "module_name": "top",
            "language": "systemverilog",
            "design_type": "combinational",
            "description": "adder",
            "signed": False,
            "ports": [
                {"name": "a", "direction": "input", "width": 8},
                {"name": "b", "direction": "input", "width": 8},
                {"name": "c", "direction": "output", "width": 8},
            ],
            "operation": {"kind": "add", "expression": "c = a + b", "latency": "combinational"},
            "test_strategy": {"directed": [{"a": 0, "b": 0}], "random_seed": 1, "random_count": 4},
            "metadata": {"project_name": "test"},
        }
        orch.state.spec_approved = True
        orch.state.advance_to(WorkflowPhase.SPEC_APPROVED)
        orch._save()

        result = orch.run()

        assert result["action"] == "spawn_agent"
        assert "RTL Agent" in result["agent"]
        assert "Testbench Agent" in result["agent"]
        assert result["phase"] == "spec_approved"
        assert (project / "spec.json").is_file()


# ==========================================================================
# Orchestrator run — complex op stops for AI
# ==========================================================================


def test_run_complex_op_stops_for_rtl_agent():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("custom divider", str(Path(tmp) / "proj"))
        orch.state.spec = {
            "module_name": "top",
            "operation": {"kind": "div"},  # not in supported ops
        }
        orch.state.spec_approved = True
        orch.state.advance_to(WorkflowPhase.SPEC_APPROVED)
        orch._save()

        result = orch.run()
        assert result["action"] == "spawn_agent"
        assert "RTL Agent" in result["agent"]
        assert result["phase"] == "spec_approved"


# ==========================================================================
# Orchestrator — retry exhaustion
# ==========================================================================


def test_run_exhausted_retries_goes_to_delivered():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test", str(Path(tmp) / "proj"))
        orch.state.phase = WorkflowPhase.SIM_FAILED
        orch.state.attempt = 3
        orch.state.max_retries = 3
        orch._save()

        result = orch.run()
        # Should skip Debug Agent and go to DELIVERED
        assert result["status"] == "terminal"
        assert result["phase"] == "delivered"


# ==========================================================================
# Orchestrator — repeated failure escalation
# ==========================================================================


def test_run_repeated_failure_escalates():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test", str(Path(tmp) / "proj"))
        orch.state.phase = WorkflowPhase.SIM_FAILED
        orch.state.failure_history = [
            {"attempt": 1, "category": "syntax", "detail": "bad"},
            {"attempt": 2, "category": "syntax", "detail": "still bad"},
        ]
        orch.state.attempt = 3
        orch.state.max_retries = 5  # still have budget but repeated
        orch._save()

        result = orch.run()
        assert result["status"] == "escalate"


# ==========================================================================
# apply-fix
# ==========================================================================


def test_apply_fix_patches_files():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        project.mkdir(parents=True)
        (project / "rtl").mkdir()
        (project / "tests").mkdir()
        (project / "docs").mkdir()
        (project / "reports").mkdir()

        # Write a bad RTL file
        rtl = project / "rtl" / "top.sv"
        rtl.write_text("assign c = a + b  // missing semicolon\n")

        orch = Orchestrator(state_path)
        orch.init("test", str(project))
        orch.state.phase = WorkflowPhase.SIM_FAILED
        orch.state.rtl_code = rtl.read_text()
        orch.state.max_retries = 5
        orch._save()

        fix = {
            "category": "syntax",
            "root_cause": "missing semicolon",
            "fix_target": "rtl",
            "code_changes": [
                {
                    "file": "rtl/top.sv",
                    "old_snippet": "assign c = a + b  // missing semicolon",
                    "new_snippet": "assign c = a + b;  // fixed",
                }
            ],
        }
        orch.apply_fix(fix)

        # File should be patched
        assert "assign c = a + b;" in rtl.read_text()
        # Failure should be recorded
        assert len(orch.state.failure_history) == 1
        assert orch.state.failure_history[0]["category"] == "syntax"
        assert orch.state.attempt == 2


def test_apply_fix_no_changes_is_error():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test", str(Path(tmp) / "proj"))

        result = orch.apply_fix({"code_changes": []})
        assert result["status"] == "error"


def test_parse_file_blocks_supports_multifile_sv():
    output = """// FILE: rtl/pkg.sv
package demo_pkg;
  typedef enum logic [0:0] {IDLE} state_t;
endpackage
// FILE: rtl/top.sv
module top;
endmodule
"""
    files = parse_file_blocks(output)
    assert sorted(files) == ["rtl/pkg.sv", "rtl/top.sv"]
    assert "package demo_pkg" in files["rtl/pkg.sv"]


def test_parse_file_blocks_supports_testbench_py():
    output = """// FILE: rtl/top.sv
module top;
endmodule
// FILE: tests/test_top.py
def test_top_runner():
    pass
"""
    files = parse_file_blocks(output)
    assert sorted(files) == ["rtl/top.sv", "tests/test_top.py"]
    assert "test_top_runner" in files["tests/test_top.py"]


def test_write_agent_file_blocks_supports_multifile_testbench():
    with TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        output = """// FILE: rtl/top.sv
module top;
endmodule
// FILE: tests/models.py
def expected(value):
    return value
// FILE: tests/test_top.py
from models import expected

def test_top_runner():
    pass
"""
        written = write_agent_file_blocks(project, output, force=True)

        assert sorted(path.relative_to(project).as_posix() for path in written) == [
            "rtl/top.sv",
            "tests/models.py",
            "tests/test_top.py",
        ]
        assert (project / "tests" / "models.py").is_file()
        assert "test_top_runner" in (project / "tests" / "test_top.py").read_text(encoding="utf-8")


def test_write_agent_file_blocks_requires_test_top_for_tests_bundle():
    with TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        output = """// FILE: tests/models.py
def expected(value):
    return value
"""
        try:
            write_agent_file_blocks(project, output, force=True)
            assert False, "missing tests/test_top.py should fail"
        except ValueError as exc:
            assert "tests/test_top.py" in str(exc)


def test_write_agent_file_blocks_requires_test_top_runner_function():
    with TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        output = """// FILE: tests/test_top.py
def helper():
    pass
"""
        try:
            write_agent_file_blocks(project, output, force=True)
            assert False, "missing test_top_runner should fail"
        except ValueError as exc:
            assert "test_top_runner" in str(exc)


def test_advance_to_code_gen_loads_agent_generated_sources():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        orch = Orchestrator(state_path)
        orch.init("test", str(project))

        output = """// FILE: rtl/top.sv
module top;
endmodule
// FILE: tests/test_top.py
def test_top_runner():
    pass
"""
        write_agent_file_blocks(project, output, force=True)
        orch.advance_to("code_gen")

        assert "module top" in (orch.state.rtl_code or "")
        assert "test_top_runner" in (orch.state.testbench_code or "")


def test_advance_to_code_gen_loads_multifile_testbench_bundle():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        project = Path(tmp) / "proj"
        orch = Orchestrator(state_path)
        orch.init("test", str(project))

        output = """// FILE: rtl/top.sv
module top;
endmodule
// FILE: tests/models.py
def expected(value):
    return value
// FILE: tests/test_top.py
from models import expected

def test_top_runner():
    pass
"""
        write_agent_file_blocks(project, output, force=True)
        orch.advance_to("code_gen")

        assert "// FILE: tests/models.py" in (orch.state.testbench_code or "")
        assert "// FILE: tests/test_top.py" in (orch.state.testbench_code or "")
        assert "def expected" in (orch.state.testbench_code or "")


# ==========================================================================
# status
# ==========================================================================


def test_status_returns_summary():
    with TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        orch = Orchestrator(state_path)
        orch.init("test requirement here", str(Path(tmp) / "proj"))

        status = orch.status()
        assert status["phase"] == "received"
        assert status["is_terminal"] is False
        assert status["attempt"] == "1/3"
        assert status["can_retry"] is True
        assert status["failures"] == 0
        assert "test requirement" in status["requirement"]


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
