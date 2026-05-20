---
name: build-hw-verify
description: Automate small RTL design and verification workflows from natural-language hardware requirements through design documentation, Verilog generation, cocotb/Icarus simulation, bounded failure iteration, and final Markdown datasheet delivery. Use when Codex needs to create or update hardware modules, cocotb tests, simulation reports, design docs, or datasheets for Verilog/SystemVerilog projects.
---

# Build HW Verify

## Overview

Use this skill to turn a hardware requirement into a reviewed design document, generated RTL, cocotb verification, automated simulation, failure-driven iteration, and final delivery docs.

The deterministic helper is `scripts/hw_flow.py`. It does not replace engineering review: Codex still owns requirement interpretation, design-doc approval, and source edits after failures.

## Workflow

1. Analyze the natural-language request and extract module purpose, operation, ports, widths, signedness, latency, reset/clock needs, and acceptance criteria.
2. Draft a design document before writing RTL when user intent is incomplete or the design has more than trivial combinational behavior. Show the document and incorporate user edits until the interface and behavior are stable.
3. Convert the approved design to a JSON spec. Keep this spec as the single source for generated demo scaffolds.
4. Run `hw_flow.py doctor` before simulation. If dependencies are missing, report exact install commands instead of silently skipping verification.
5. Generate or update RTL, cocotb tests, design docs, and datasheet. Prefer simple synthesizable Verilog for small modules unless the user explicitly asks for SystemVerilog.
6. Run `hw_flow.py simulate --project <project> --timeout 60 --max-retries 3`.
7. If simulation fails, run `hw_flow.py analyze-log --log <log>`, inspect the classified failure, edit RTL or tests, and rerun. Stop after the configured retry budget or when the cause is a missing dependency.
8. On success, deliver the final design doc, RTL, verification code, datasheet, and simulation summary.

## JSON Spec

Use this compact schema for `hw_flow.py init-project`:

```json
{
  "module_name": "top",
  "language": "verilog",
  "description": "8-bit unsigned combinational multiplier",
  "signed": false,
  "ports": [
    {"name": "a", "direction": "input", "width": 8},
    {"name": "b", "direction": "input", "width": 8},
    {"name": "c", "direction": "output", "width": 16}
  ],
  "operation": {
    "kind": "mul",
    "expression": "c = a * b",
    "latency": "combinational"
  },
  "test_strategy": {
    "directed": [
      {"a": 0, "b": 0},
      {"a": 1, "b": 1},
      {"a": 255, "b": 255}
    ],
    "random_seed": 20260520,
    "random_count": 128
  },
  "metadata": {
    "project_name": "demo1_multiplier",
    "version": "0.1.0",
    "owner": "build-hw-verify"
  }
}
```

Supported generated operation kinds are `add`, `sub`, `mul`, `and`, `or`, and `xor`. For other designs, write the RTL and tests directly while preserving the same project layout.

## Commands

Run the helper from the skill directory or by absolute path:

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec projects/demo1_multiplier/spec.json --out projects/demo1_multiplier --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log projects/demo1_multiplier/reports/attempt_1.log
```

`doctor` must check the active Python interpreter, `cocotb`, a compatible cocotb runner module, `iverilog`, and `vvp`. The expected dependency commands are:

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

## Failure Loop

Classify logs before editing:

- `dependency`: install or activate the missing tool; do not change RTL.
- `syntax` or `compile`: fix malformed Verilog, missing modules, invalid top names, or unsupported language options.
- `missing-signal`: align the cocotb test with the RTL port names or update the RTL interface to match the approved doc.
- `assertion`: compare expected behavior against the approved doc, then patch RTL or tests.
- `timeout`: inspect clocks, resets, waits, and deadlocks; keep cocotb test timeouts.
- `no-results`: inspect simulator startup and cocotb runner configuration.

Do not exceed the configured `--max-retries`. If a failure remains after the retry budget, deliver the latest classification, log path, and unresolved hypothesis.

## Delivery Checklist

For each completed project, provide:

- Approved design document in `docs/design.md`
- RTL source under `rtl/`
- Cocotb verification under `tests/`
- Datasheet in `docs/datasheet.md`
- Simulation logs and summary under `reports/`
- Clear statement of whether simulation passed, failed, or could not run because dependencies were missing
