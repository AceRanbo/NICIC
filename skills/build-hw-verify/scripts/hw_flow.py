#!/usr/bin/env python3
"""Generate and verify small SystemVerilog/cocotb projects.

This helper keeps fragile build, simulation, and log parsing behavior
deterministic so the surrounding Codex skill can focus on design intent.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Template engine (jinja2 optional — falls back to built-in f-strings)
# ---------------------------------------------------------------------------
_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
_jinja2_env: Any = None


def _get_jinja2_env() -> Any:
    """Return a jinja2 Environment, or None if jinja2 is unavailable."""
    global _jinja2_env
    if _jinja2_env is not None:
        return _jinja2_env if _jinja2_env is not False else None
    try:
        import jinja2  # type: ignore[import-untyped]

        _jinja2_env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(_TEMPLATE_DIR)),
            autoescape=False,
            keep_trailing_newline=True,
        )
        return _jinja2_env
    except ImportError:
        _jinja2_env = False
        return None


def _render_template(name: str, context: dict[str, Any], fallback_fn: Any) -> str:
    """Render template *name* with *context*, falling back to *fallback_fn*.

    *name*        — template filename (e.g. ``rtl_top.sv.j2``)
    *context*     — dict of variables for the template
    *fallback_fn* — callable(context) → str, used when jinja2 is unavailable
    """
    env = _get_jinja2_env()
    if env is not None:
        try:
            template = env.get_template(name)
            return template.render(**context)
        except Exception as exc:
            print(
                f"Warning: template render failed for {name}: {exc} — falling back",
                file=sys.stderr,
            )
    return fallback_fn()

# Load BuildState from the sibling state module
try:
    from .state import BuildState, WorkflowPhase
except ImportError:
    _state_path = Path(__file__).resolve().parent / "state.py"
    if _state_path.exists():
        import importlib.util as _iu

        _spec = _iu.spec_from_file_location(
            "build_hw_verify.state", str(_state_path)
        )
        _state_module = _iu.module_from_spec(_spec)  # type: ignore[arg-type]
        sys.modules["build_hw_verify.state"] = _state_module
        _spec.loader.exec_module(_state_module)  # type: ignore[union-attr]
        BuildState = _state_module.BuildState
        WorkflowPhase = _state_module.WorkflowPhase
    else:
        BuildState = Any  # type: ignore[assignment,misc]
        WorkflowPhase = Any  # type: ignore[assignment,misc]


SUPPORTED_OPS = {
    "add": "+",
    "sub": "-",
    "mul": "*",
    "and": "&",
    "or": "|",
    "xor": "^",
}

OP_LABELS = {
    "add": "addition",
    "sub": "subtraction",
    "mul": "multiplication",
    "and": "bitwise AND",
    "or": "bitwise OR",
    "xor": "bitwise XOR",
}

DEPENDENCY_HINTS = [
    "pip install cocotb",
    "conda install -c conda-forge verilator -y",
]


@dataclass(frozen=True)
class EnvCheck:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class LogAnalysis:
    category: str
    detail: str


@dataclass(frozen=True)
class SimResult:
    passed: bool
    category: str
    detail: str
    tests: int | None
    failures: int | None
    log_path: Path
    results_xml: Path
    returncode: int


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subparsers.add_parser("doctor", help="check Python, cocotb, and simulator")
    doctor_parser.add_argument("--method", choices=("cocotb", "verilog_tb", "hybrid"), default="cocotb")
    doctor_parser.add_argument("--simulator", default="verilator", help="simulator executable to check")

    init_parser = subparsers.add_parser("init-project", help="generate a project from a JSON spec")
    init_parser.add_argument("--spec", required=True, type=Path, help="path to JSON spec")
    init_parser.add_argument("--out", required=True, type=Path, help="project output directory")
    init_parser.add_argument("--type", choices=("combinational", "sequential", "ip_block", "simple_op"), default=None,
                             help="override spec.design_type for scaffold selection")
    init_parser.add_argument("--force", action="store_true", help="overwrite generated files")

    sim_parser = subparsers.add_parser("simulate", help="run cocotb/SystemVerilog simulation")
    sim_parser.add_argument("--project", required=True, type=Path, help="project directory")
    sim_parser.add_argument("--timeout", type=int, default=60, help="timeout per attempt in seconds")
    sim_parser.add_argument("--max-retries", type=int, default=3, help="maximum simulation attempts")
    sim_parser.add_argument("--simulator", default="verilator", help="cocotb runner simulator name")
    sim_parser.add_argument("--state", type=Path, default=None,
                            help="load BuildState JSON before simulating (updates attempt count)")
    sim_parser.add_argument("--save-state", type=Path, default=None,
                            help="write updated BuildState JSON after simulation")

    log_parser = subparsers.add_parser("analyze-log", help="classify a simulator log")
    log_parser.add_argument("--log", required=True, type=Path, help="log file to classify")

    state_parser = subparsers.add_parser("state", help="inspect or manipulate workflow state")
    state_subparsers = state_parser.add_subparsers(dest="state_command")

    state_init = state_subparsers.add_parser("init", help="create a new BuildState")
    state_init.add_argument("--requirement", required=True, help="user's natural-language requirement")
    state_init.add_argument("--max-retries", type=int, default=3, help="max simulation retries")
    state_init.add_argument("--out", type=Path, required=True, help="path to write state JSON")

    state_show = state_subparsers.add_parser("show", help="display a summary of a state file")
    state_show.add_argument("--state", type=Path, required=True, help="path to state JSON")

    args = parser.parse_args()

    if args.command == "doctor":
        return command_doctor(args.method, args.simulator)
    if args.command == "init-project":
        return command_init_project(args.spec, args.out, args.force, args.type)
    if args.command == "simulate":
        return command_simulate(args.project, args.timeout, args.max_retries, args.state, args.save_state, args.simulator)
    if args.command == "analyze-log":
        return command_analyze_log(args.log)
    if args.command == "state":
        return command_state(args)

    parser.error(f"unknown command: {args.command}")
    return 2


def command_doctor(method: str = "cocotb", simulator: str = "verilator") -> int:
    checks = check_environment(method=method, simulator=simulator)
    print(format_doctor_report(checks))
    return 0 if all(check.ok for check in checks) else 1


def command_init_project(spec_path: Path, out_dir: Path, force: bool, design_type_override: str | None = None) -> int:
    spec = load_spec(spec_path)
    if design_type_override:
        spec["design_type"] = design_type_override
    validate_spec(spec)
    generated = render_project(spec)

    out_dir.mkdir(parents=True, exist_ok=True)
    for dirname in ("rtl", "tests", "tb", "docs", "reports"):
        (out_dir / dirname).mkdir(parents=True, exist_ok=True)
    for rel_path, content in generated.items():
        write_text(out_dir / rel_path, content, force=force)

    normalized_spec = json.dumps(spec, indent=2, sort_keys=True) + "\n"
    write_text(out_dir / "spec.json", normalized_spec, force=force)
    print(f"Generated project: {out_dir}")
    for rel_path in sorted(generated):
        print(f"  {rel_path}")
    print("  spec.json")
    print("  reports/")
    return 0


def command_simulate(
    project_dir: Path,
    timeout: int,
    max_retries: int,
    state_path: Path | None = None,
    save_state_path: Path | None = None,
    simulator: str = "verilator",
) -> int:
    if max_retries < 1:
        raise SystemExit("--max-retries must be at least 1")
    if timeout < 1:
        raise SystemExit("--timeout must be at least 1 second")

    # Load BuildState if provided, so the supervisor can track state across calls
    build_state: BuildState | None = None
    if state_path is not None:
        if state_path.is_file():
            build_state = BuildState.load(state_path)
            # Sync retry budget from state if not overridden on CLI
            if build_state.attempt > 1:
                max_retries = build_state.max_retries
        else:
            print(f"Warning: --state file not found: {state_path}, ignoring", file=sys.stderr)

    project_dir = project_dir.resolve()
    reports_dir = project_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    results_xml = reports_dir / "results.xml"
    summary_path = reports_dir / "summary.json"

    checks = check_environment(simulator=simulator)
    if not all(check.ok for check in checks):
        log_path = reports_dir / "attempt_1.log"
        write_text(log_path, format_doctor_report(checks), force=True)
        result = SimResult(
            passed=False,
            category="dependency",
            detail="simulation dependencies are missing",
            tests=None,
            failures=None,
            log_path=log_path,
            results_xml=results_xml,
            returncode=127,
        )
        write_summary(summary_path, [result])
        print_sim_result(result, attempt=1, max_retries=max_retries)
        if build_state is not None:
            build_state.sim_result = result
            build_state.mark_blocked(result.detail)
            _save_state_if_requested(build_state, save_state_path)
        return 2

    runner = project_dir / "tests" / "test_top.py"
    if not runner.is_file():
        raise SystemExit(
            f"missing cocotb runner entrypoint: {runner}; "
            "testbench outputs must include tests/test_top.py"
        )

    attempts: list[SimResult] = []
    for attempt in range(1, max_retries + 1):
        if results_xml.exists():
            results_xml.unlink()

        log_path = reports_dir / f"attempt_{attempt}.log"
        started = time.monotonic()
        completed = run_test_file(runner, project_dir, log_path, timeout, simulator)
        elapsed = time.monotonic() - started

        tests, failures = parse_results_xml(results_xml)
        log_text = read_text(log_path)
        analysis = analyze_text(log_text)
        passed = bool(completed.returncode == 0 and tests and failures == 0)

        if passed:
            category = "pass"
            detail = f"simulation passed in {elapsed:.2f}s"
        else:
            category = analysis.category
            detail = analysis.detail
            if category == "unknown" and completed.timed_out:
                category = "timeout"
                detail = f"simulation exceeded {timeout}s timeout"
            elif category == "unknown" and results_xml.exists() and failures:
                category = "assertion"
                detail = f"{failures} of {tests} cocotb tests failed"
            elif category == "unknown" and not results_xml.exists():
                category = "no-results"
                detail = "results.xml was not produced"

        result = SimResult(
            passed=passed,
            category=category,
            detail=detail,
            tests=tests,
            failures=failures,
            log_path=log_path,
            results_xml=results_xml,
            returncode=completed.returncode,
        )
        attempts.append(result)
        print_sim_result(result, attempt=attempt, max_retries=max_retries)

        if result.passed:
            write_summary(summary_path, attempts)
            if build_state is not None:
                build_state.sim_result = result
                build_state.mark_sim_passed()
                _save_state_if_requested(build_state, save_state_path)
            return 0
        if result.category == "dependency":
            break

    write_summary(summary_path, attempts)

    # Update BuildState with the final failing result
    if build_state is not None and attempts:
        last = attempts[-1]
        build_state.sim_result = last
        build_state.mark_sim_failed()

        if last.category == "dependency":
            build_state.mark_blocked(last.detail)
        else:
            build_state.record_failure(
                category=last.category,
                detail=last.detail,
            )

        _save_state_if_requested(build_state, save_state_path)

    return 1


def _save_state_if_requested(state: "BuildState", save_path: Path | None) -> None:
    """Save BuildState to *save_path* if it is not None."""
    if save_path is not None:
        state.save(save_path)


def command_analyze_log(log_path: Path) -> int:
    if not log_path.is_file():
        raise SystemExit(f"log file does not exist: {log_path}")
    analysis = analyze_text(read_text(log_path))
    print(json.dumps({"category": analysis.category, "detail": analysis.detail}, indent=2))
    return 0 if analysis.category != "unknown" else 1


def command_state(args: argparse.Namespace) -> int:
    """Dispatch ``hw_flow.py state <subcommand>``."""
    if not args.state_command:
        print("usage: hw_flow.py state {init|show} ...", file=sys.stderr)
        return 2

    if args.state_command == "init":
        return command_state_init(args.requirement, args.max_retries, args.out)

    if args.state_command == "show":
        return command_state_show(args.state)

    print(f"unknown state subcommand: {args.state_command}", file=sys.stderr)
    return 2


def command_state_init(requirement: str, max_retries: int, out: Path) -> int:
    """Create a fresh BuildState and write it as JSON."""
    state = BuildState(
        user_requirement=requirement,
        max_retries=max_retries,
        phase=WorkflowPhase.RECEIVED,
    )
    state.save(out)
    print(f"BuildState written to {out}")
    print(f"  phase: {state.phase.value}")
    print(f"  max_retries: {state.max_retries}")
    return 0


def command_state_show(state_path: Path) -> int:
    """Print a human-readable summary of a state file."""
    if not state_path.is_file():
        raise SystemExit(f"state file not found: {state_path}")

    state = BuildState.load(state_path)
    sim = state.sim_result

    print("BuildState summary:")
    print(f"  phase:          {state.phase.value}")
    print(f"  requirement:    {state.user_requirement[:80]}{'...' if len(state.user_requirement) > 80 else ''}")
    print(f"  spec_approved:  {state.spec_approved}")
    print(f"  has_rtl:        {state.rtl_code is not None}")
    print(f"  has_testbench:  {state.testbench_code is not None}")
    print(f"  attempt:        {state.attempt}/{state.max_retries}")
    print(f"  can_retry:      {state.can_retry}")
    print(f"  failures:       {len(state.failure_history)}")
    print(f"  is_terminal:    {state.phase.is_terminal}")
    print(f"  project_dir:    {state.project_dir or '(not set)'}")

    if sim is not None:
        passed = getattr(sim, "passed", None) or getattr(sim, "get", lambda k: None)("passed")
        category = getattr(sim, "category", "?") if hasattr(sim, "category") else sim.get("category", "?")
        print(f"  sim_passed:     {passed}")
        print(f"  sim_category:   {category}")

    if state.failure_history:
        print("failure history:")
        for fh in state.failure_history:
            print(f"  [#{fh.get('attempt')}] {fh.get('category')}: {fh.get('detail', '')[:100]}")

    return 0


@dataclass(frozen=True)
class CompletedRun:
    returncode: int
    timed_out: bool


def run_test_file(runner: Path, project_dir: Path, log_path: Path, timeout: int, simulator: str) -> CompletedRun:
    env = os.environ.copy()
    test_dir = str(runner.parent)
    env["PYTHONPATH"] = test_dir + os.pathsep + env.get("PYTHONPATH", "")
    env.setdefault("SIM", simulator)

    cmd = [sys.executable, str(runner)]
    with log_path.open("w", encoding="utf-8") as log:
        log.write(f"$ {' '.join(cmd)}\n")
        log.write(f"cwd={project_dir}\n")
        log.flush()
        try:
            completed = subprocess.run(
                cmd,
                cwd=project_dir,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
                text=True,
            )
            return CompletedRun(returncode=completed.returncode, timed_out=False)
        except subprocess.TimeoutExpired as exc:
            log.write(f"\nTIMEOUT: command exceeded {timeout}s\n")
            if exc.stdout:
                log.write(str(exc.stdout))
            if exc.stderr:
                log.write(str(exc.stderr))
            return CompletedRun(returncode=124, timed_out=True)


def check_environment(method: str = "cocotb", simulator: str = "verilator") -> list[EnvCheck]:
    checks: list[EnvCheck] = [
        EnvCheck("python", True, f"{sys.executable} ({platform.python_version()})")
    ]

    cocotb = import_status("cocotb")
    checks.append(EnvCheck("cocotb", cocotb[0], cocotb[1]))

    runner_detail = "not found"
    runner_ok = False
    for module_name in ("cocotb_tools.runner", "cocotb.runner"):
        ok, detail = import_status(module_name)
        if ok:
            runner_ok = True
            runner_detail = f"{module_name}: {detail}"
            break
        runner_detail = detail
    checks.append(EnvCheck("cocotb runner", runner_ok, runner_detail))

    if method in ("cocotb", "hybrid"):
        path = shutil.which(simulator)
        checks.append(EnvCheck(simulator, path is not None, path or "not found in PATH"))

    return checks


def import_status(module_name: str) -> tuple[bool, str]:
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:  # pragma: no cover - exercised by missing local deps
        return False, f"{type(exc).__name__}: {exc}"
    version = getattr(module, "__version__", None)
    return True, version or "import ok"


def format_doctor_report(checks: list[EnvCheck]) -> str:
    lines = ["Environment check:"]
    for check in checks:
        mark = "OK" if check.ok else "MISSING"
        lines.append(f"  [{mark}] {check.name}: {check.detail}")
    if not all(check.ok for check in checks):
        lines.append("")
        lines.append("Install or activate dependencies:")
        for hint in DEPENDENCY_HINTS:
            lines.append(f"  {hint}")
    return "\n".join(lines) + "\n"


def load_spec(spec_path: Path) -> dict[str, Any]:
    try:
        return json.loads(read_text(spec_path))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid JSON spec {spec_path}: {exc}") from exc


def validate_spec(spec: dict[str, Any]) -> None:
    require_type(spec, dict, "spec")
    module_name = require_key(spec, "module_name", str)
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module_name):
        raise SystemExit(f"invalid module_name: {module_name!r}")

    language = spec.get("language", "systemverilog")
    if language != "systemverilog":
        raise SystemExit("language must be systemverilog")

    design_type = spec.get("design_type", "combinational")
    if design_type not in ("combinational", "sequential", "ip_block", "simple_op"):
        raise SystemExit("design_type must be combinational, sequential, ip_block, or legacy simple_op")

    ports = require_key(spec, "ports", list)
    names: set[str] = set()
    for port in ports:
        require_type(port, dict, "port")
        name = require_key(port, "name", str)
        direction = require_key(port, "direction", str)
        width = require_key(port, "width", int)
        if direction not in ("input", "output"):
            raise SystemExit(f"invalid direction for port {name}: {direction}")
        if width < 1:
            raise SystemExit(f"invalid width for port {name}: {width}")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise SystemExit(f"invalid port name: {name!r}")
        if name in names:
            raise SystemExit(f"duplicate port name: {name}")
        names.add(name)

    if design_type != "simple_op":
        for submodule in spec.get("submodules", []):
            require_type(submodule, dict, "submodule")
            file_name = require_key(submodule, "file", str)
            if not re.fullmatch(r"rtl/[A-Za-z0-9_./-]+\.sv", file_name):
                raise SystemExit(f"invalid submodule file path: {file_name}")
        return

    inputs = [port for port in ports if port.get("direction") == "input"]
    outputs = [port for port in ports if port.get("direction") == "output"]
    if len(inputs) != 2 or len(outputs) != 1:
        raise SystemExit("legacy simple_op generated projects require exactly two inputs and one output")

    operation = require_key(spec, "operation", dict)
    kind = require_key(operation, "kind", str)
    if kind not in SUPPORTED_OPS:
        allowed = ", ".join(sorted(SUPPORTED_OPS))
        raise SystemExit(f"unsupported operation kind {kind!r}; expected one of: {allowed}")


def require_key(container: dict[str, Any], key: str, expected_type: type) -> Any:
    if key not in container:
        raise SystemExit(f"missing required spec key: {key}")
    value = container[key]
    require_type(value, expected_type, key)
    return value


def require_type(value: Any, expected_type: type, label: str) -> None:
    if not isinstance(value, expected_type):
        raise SystemExit(f"{label} must be {expected_type.__name__}")


def render_project(spec: dict[str, Any]) -> dict[Path, str]:
    if spec.get("design_type", "combinational") != "simple_op":
        return {}
    return {
        Path("rtl/top.sv"): render_rtl(spec),
        Path("tests/test_top.py"): render_cocotb_test(spec),
        Path("docs/design.md"): render_design_doc(spec),
        Path("docs/datasheet.md"): render_datasheet(spec),
    }


def render_rtl(spec: dict[str, Any]) -> str:
    module_name = spec["module_name"]
    ports = spec["ports"]
    inputs = [port for port in ports if port["direction"] == "input"]
    output = next(port for port in ports if port["direction"] == "output")
    op = SUPPORTED_OPS[spec["operation"]["kind"]]
    signed = bool(spec.get("signed", False))
    signed_kw = " signed" if signed else ""

    port_lines = []
    for index, port in enumerate(ports):
        suffix = "," if index < len(ports) - 1 else ""
        width = width_range(port["width"])
        port_lines.append(
            f"    {port['direction']} logic{signed_kw}{width}{port['name']}{suffix}"
        )

    assign_expr = f"{output['name']} = {inputs[0]['name']} {op} {inputs[1]['name']}"

    def _fallback() -> str:
        return (
            "`timescale 1ns/1ps\n\n"
            f"module {module_name} (\n"
            + "\n".join(port_lines)
            + "\n);\n\n"
            f"    assign {assign_expr};\n\n"
            f"endmodule\n"
        )

    return _render_template("rtl_top.sv.j2", {
        "module_name": module_name,
        "ports": port_lines,
        "assign_expr": assign_expr,
    }, _fallback)


def width_range(width: int) -> str:
    return " " if width == 1 else f" [{width - 1}:0] "


def render_cocotb_test(spec: dict[str, Any]) -> str:
    module_name = spec["module_name"]
    ports = spec["ports"]
    inputs = [port for port in ports if port["direction"] == "input"]
    output = next(port for port in ports if port["direction"] == "output")
    strategy = spec.get("test_strategy", {})
    directed = strategy.get("directed") or default_directed(inputs)
    random_seed = int(strategy.get("random_seed", 1))
    random_count = int(strategy.get("random_count", 64))
    op_kind = spec["operation"]["kind"]

    def _fallback() -> str:
        return f'''# Generated by build-hw-verify. Edit only after updating the approved spec.
import os
import random
from pathlib import Path

import cocotb
from cocotb.triggers import Timer


MODULE = {module_name!r}
INPUT_A = {inputs[0]["name"]!r}
INPUT_B = {inputs[1]["name"]!r}
OUTPUT = {output["name"]!r}
A_WIDTH = {inputs[0]["width"]}
B_WIDTH = {inputs[1]["width"]}
OUT_WIDTH = {output["width"]}
SIGNED = {bool(spec.get("signed", False))!r}
OPERATION = {op_kind!r}
DIRECTED_CASES = {json.dumps(directed, indent=4)}
RANDOM_SEED = {random_seed}
RANDOM_COUNT = {random_count}


def _mask(width):
    return (1 << width) - 1


def _as_signed(value, width):
    sign = 1 << (width - 1)
    return value - (1 << width) if value & sign else value


def _expected(a_raw, b_raw):
    a = _as_signed(a_raw, A_WIDTH) if SIGNED else a_raw
    b = _as_signed(b_raw, B_WIDTH) if SIGNED else b_raw
    if OPERATION == "add":
        result = a + b
    elif OPERATION == "sub":
        result = a - b
    elif OPERATION == "mul":
        result = a * b
    elif OPERATION == "and":
        result = a_raw & b_raw
    elif OPERATION == "or":
        result = a_raw | b_raw
    elif OPERATION == "xor":
        result = a_raw ^ b_raw
    else:
        raise AssertionError(f"unsupported operation: {{OPERATION}}")
    return result & _mask(OUT_WIDTH)


async def _drive_and_check(dut, a, b):
    getattr(dut, INPUT_A).value = a & _mask(A_WIDTH)
    getattr(dut, INPUT_B).value = b & _mask(B_WIDTH)
    await Timer(1, unit="ns")
    observed = int(getattr(dut, OUTPUT).value)
    expected = _expected(a & _mask(A_WIDTH), b & _mask(B_WIDTH))
    assert observed == expected, (
        f"{{OUTPUT}} mismatch for {{INPUT_A}}={{a}} {{INPUT_B}}={{b}}: "
        f"observed={{observed}} expected={{expected}}"
    )


@cocotb.test(timeout_time=1, timeout_unit="us")
async def test_directed_cases(dut):
    for case in DIRECTED_CASES:
        await _drive_and_check(dut, int(case[INPUT_A]), int(case[INPUT_B]))


@cocotb.test(timeout_time=1, timeout_unit="us")
async def test_random_cases(dut):
    rng = random.Random(RANDOM_SEED)
    for _ in range(RANDOM_COUNT):
        a = rng.randrange(0, 1 << A_WIDTH)
        b = rng.randrange(0, 1 << B_WIDTH)
        await _drive_and_check(dut, a, b)


def test_top_runner():
    try:
        from cocotb_tools.runner import get_runner
    except ImportError:
        from cocotb.runner import get_runner

    project = Path(__file__).resolve().parents[1]
    reports = project / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    os.environ["PYTHONPATH"] = str(Path(__file__).resolve().parent) + os.pathsep + os.environ.get("PYTHONPATH", "")

    runner = get_runner(os.getenv("SIM", "verilator"))
    build_dir = project / "sim_build"
    rtl_sources = sorted((project / "rtl").glob("*.sv"))
    runner.build(
        sources=rtl_sources,
        hdl_toplevel=MODULE,
        build_dir=build_dir,
        always=True,
    )
    runner.test(
        hdl_toplevel=MODULE,
        test_module="test_top",
        build_dir=build_dir,
        test_dir=build_dir,
        results_xml=str(reports / "results.xml"),
    )


if __name__ == "__main__":
    test_top_runner()
'''

    return _render_template("test_top.py.j2", {
        "module": repr(module_name),
        "input_a": repr(inputs[0]["name"]),
        "input_b": repr(inputs[1]["name"]),
        "output": repr(output["name"]),
        "a_width": inputs[0]["width"],
        "b_width": inputs[1]["width"],
        "out_width": output["width"],
        "signed": repr(bool(spec.get("signed", False))),
        "operation": repr(op_kind),
        "directed_cases": json.dumps(directed, indent=4),
        "random_seed": random_seed,
        "random_count": random_count,
        "rtl_source_glob": '"*.sv"',
        "simulator": repr("verilator"),
    }, _fallback)


def default_directed(inputs: list[dict[str, Any]]) -> list[dict[str, int]]:
    a = inputs[0]["name"]
    b = inputs[1]["name"]
    a_max = (1 << inputs[0]["width"]) - 1
    b_max = (1 << inputs[1]["width"]) - 1
    return [
        {a: 0, b: 0},
        {a: 1, b: 1},
        {a: a_max, b: 1},
        {a: 1, b: b_max},
        {a: a_max, b: b_max},
    ]


def render_design_doc(spec: dict[str, Any]) -> str:
    metadata = spec.get("metadata", {})
    module_name = spec["module_name"]
    operation = spec["operation"]
    ports = spec["ports"]
    port_table = "\n".join(
        f"| {p['name']} | {p['direction']} | {p['width']} |"
        for p in ports
    )
    strategy = spec.get("test_strategy", {})
    op_label = OP_LABELS[operation["kind"]]
    directed_cases = strategy.get("directed") or default_directed(
        [p for p in ports if p["direction"] == "input"]
    )

    def _fallback() -> str:
        return f"""# Design Document: {metadata.get('project_name', module_name)}

## Summary

{spec.get('description', f'{module_name} implements {op_label}.')}

## Interface

| Port | Direction | Width |
| --- | --- | ---: |
{port_table}

## Behavior

- Module name: `{module_name}`
- Language: `{spec.get('language', 'systemverilog')}`
- Signed arithmetic: `{bool(spec.get('signed', False))}`
- Operation: `{operation.get('expression', operation['kind'])}`
- Latency: `{operation.get('latency', 'combinational')}`

The output is the low-width representation defined by the output port. For the generated RTL this is implemented as a continuous assignment.

## Verification Strategy

- Directed tests: `{len(directed_cases)}`
- Random tests: `{int(strategy.get('random_count', 64))}` with seed `{int(strategy.get('random_seed', 1))}`
- Expected model: Python reference expression in `tests/test_top.py`
- Simulator target: Verilator through the cocotb Python runner

## Acceptance Criteria

- `hw_flow.py doctor` reports Python, cocotb, cocotb runner, and `verilator` available.
- `hw_flow.py simulate` exits with code 0.
- `reports/results.xml` exists with total tests greater than 0 and zero failures.
"""

    return _render_template("design.md.j2", {
        "project_name": metadata.get("project_name", module_name),
        "description": spec.get("description", f"{module_name} implements {op_label}."),
        "port_table": port_table,
        "module_name": module_name,
        "language": spec.get("language", "systemverilog"),
        "signed": str(bool(spec.get("signed", False))),
        "op_expression": operation.get("expression", operation["kind"]),
        "latency": operation.get("latency", "combinational"),
        "directed_count": len(directed_cases),
        "random_count": int(strategy.get("random_count", 64)),
        "random_seed": int(strategy.get("random_seed", 1)),
    }, _fallback)


def render_datasheet(spec: dict[str, Any]) -> str:
    metadata = spec.get("metadata", {})
    module_name = spec["module_name"]
    operation = spec["operation"]
    inputs = [port for port in spec["ports"] if port["direction"] == "input"]
    output = next(port for port in spec["ports"] if port["direction"] == "output")
    port_table = "\n".join(
        f"| {p['name']} | {p['direction']} | {p['width']} | {'operand' if p['direction'] == 'input' else 'result'} |"
        for p in spec["ports"]
    )
    op_label = OP_LABELS[operation["kind"]]

    def _fallback() -> str:
        return f"""# Datasheet: {metadata.get('project_name', module_name)}

## Identification

- Module: `{module_name}`
- Version: `{metadata.get('version', '0.1.0')}`
- Owner: `{metadata.get('owner', 'build-hw-verify')}`
- HDL: `{spec.get('language', 'systemverilog')}`

## Features

- Implements `{operation.get('expression', operation['kind'])}`
- Combinational datapath
- Signed mode: `{bool(spec.get('signed', False))}`
- Cocotb verification included

## Port Summary

| Port | Direction | Width | Description |
| --- | --- | ---: | --- |
{port_table}

## Functional Description

The module samples `{inputs[0]['name']}` and `{inputs[1]['name']}` continuously and drives `{output['name']}` with the `{op_label}` result. No clock, reset, or handshake is required for the generated combinational implementation.

## Timing

- Propagation delay is implementation and synthesis target dependent.
- The reference simulation checks output stability after a 1 ns cocotb timer step.

## Verification

Run:

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project-dir> --timeout 60 --max-retries 3
```
"""

    return _render_template("datasheet.md.j2", {
        "project_name": metadata.get("project_name", module_name),
        "module_name": module_name,
        "version": metadata.get("version", "0.1.0"),
        "owner": metadata.get("owner", "build-hw-verify"),
        "hdl": spec.get("language", "systemverilog"),
        "op_expression": operation.get("expression", operation["kind"]),
        "signed": str(bool(spec.get("signed", False))),
        "port_table": port_table,
        "input_a": inputs[0]["name"],
        "input_b": inputs[1]["name"],
        "output_name": output["name"],
        "op_label": op_label,
    }, _fallback)


def parse_results_xml(results_xml: Path) -> tuple[int | None, int | None]:
    if not results_xml.is_file():
        return None, None

    with contextlib.suppress(Exception):
        try:
            from cocotb_tools.runner import get_results
        except ImportError:
            from cocotb.runner import get_results
        tests, failures = get_results(results_xml)
        return int(tests), int(failures)

    try:
        tree = ET.parse(results_xml)
    except ET.ParseError:
        return None, None

    tests = 0
    failures = 0
    for suite in tree.iter("testsuite"):
        tests += int(suite.attrib.get("tests", 0) or 0)
        failures += int(suite.attrib.get("failures", 0) or 0)
        failures += int(suite.attrib.get("errors", 0) or 0)

    if tests == 0:
        testcases = list(tree.iter("testcase"))
        tests = len(testcases)
        failures = sum(
            1
            for case in testcases
            if list(case.iter("failure")) or list(case.iter("error"))
        )
    return tests, failures


def analyze_text(text: str) -> LogAnalysis:
    checks = [
        ("dependency", r"(ModuleNotFoundError: No module named 'cocotb'|No module named cocotb|not found in PATH|command not found|No such file or directory: '?(verilator)|Unable to find (command|simulator|executable).*(verilator))"),
        ("syntax", r"(syntax error|malformed statement|invalid module item|Incomprehensible case expression)"),
        ("missing-signal", r"(Unable to find.*handle|has no attribute|AttributeError:.*dut|No such object)"),
        ("timeout", r"(TIMEOUT:|TimeoutExpired|SimTimeoutError|timed out)"),
        ("no-results", r"(Results file .* not found|results\.xml was not written|Simulation terminated abnormally|COCOTB_RESULTS_FILE.*not found)"),
        ("assertion", r"(AssertionError[^\n]*|ERROR: Failed \d+ of \d+ tests|\*\*.*\bFAIL\b.*\*\*)"),
        ("compile", r"(Process '.?verilator.?'.*error|verilator.*error|Elaboration failed|Unable to elaborate|error:.*module)"),
    ]
    for category, pattern in checks:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return LogAnalysis(category, compact(match.group(0)))

    if re.search(r"\bPASS\b", text, re.IGNORECASE) and not re.search(
        r"\b(FAIL|ERROR|FAILED)\b", text, re.IGNORECASE
    ):
        return LogAnalysis("pass", "log contains PASS and no failure markers")

    return LogAnalysis("unknown", "no known failure pattern matched")


def compact(text: str, limit: int = 240) -> str:
    one_line = re.sub(r"\s+", " ", text).strip()
    if len(one_line) <= limit:
        return one_line
    return one_line[: limit - 3] + "..."


def print_sim_result(result: SimResult, attempt: int, max_retries: int) -> None:
    status = "PASS" if result.passed else "FAIL"
    print(f"[{status}] attempt {attempt}/{max_retries}: {result.category} - {result.detail}")
    print(f"  log: {result.log_path}")
    print(f"  results: {result.results_xml}")
    if result.tests is not None:
        print(f"  tests: {result.tests}, failures: {result.failures}")


def write_summary(summary_path: Path, attempts: list[SimResult]) -> None:
    payload = {
        "passed": bool(attempts and attempts[-1].passed),
        "attempts": [
            {
                "passed": attempt.passed,
                "category": attempt.category,
                "detail": attempt.detail,
                "tests": attempt.tests,
                "failures": attempt.failures,
                "log": str(attempt.log_path),
                "results_xml": str(attempt.results_xml),
                "returncode": attempt.returncode,
            }
            for attempt in attempts
        ],
    }
    write_text(summary_path, json.dumps(payload, indent=2) + "\n", force=True)


def write_text(path: Path, content: str, force: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        raise SystemExit(f"refusing to overwrite existing file without --force: {path}")
    path.write_text(content, encoding="utf-8")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
