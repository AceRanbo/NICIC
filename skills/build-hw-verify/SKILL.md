---
name: build-hw-verify
description: Automate small RTL design and verification workflows from natural-language hardware requirements through design documentation, Verilog generation, cocotb/Icarus simulation, bounded failure iteration, and final Markdown datasheet delivery. Use when Codex needs to create or update hardware modules, cocotb tests, simulation reports, design docs, or datasheets for Verilog/SystemVerilog projects.
repo: https://github.com/Sakuralispa/cocotb
---

# Build HW Verify

## Overview

**Repo**: <https://github.com/Sakuralispa/cocotb>

Turn a hardware requirement into a reviewed design document, generated RTL, cocotb verification,
automated simulation, failure-driven iteration, and final delivery docs.

**Architecture**: Supervisor + specialized agents-as-tools + deterministic orchestrator.
The main agent acts as the **Supervisor** — it owns the state, routes tasks to specialized
sub-agents, and drives the loop via `orchestrator.py`. Sub-agents are stateless specialists
called via the `Agent` tool. See `docs/ARCHITECTURE.md` for the full design rationale.

**Quick Install**:
```bash
git clone https://github.com/Sakuralispa/cocotb.git
pip install cocotb
conda install -c conda-forge iverilog -y
```

```
User → Supervisor → [Spec→RTL→Testbench→Sim→Debug⇄Report] → Delivery
                       ↑ agents-as-tools (stateless) ↑
```

## Directory Structure

```
skills/build-hw-verify/
├── SKILL.md                     ← This file — skill definition & workflow
├── skill.yaml                   ← Skill metadata (display name, description)
├── workflow.yaml                ← State machine definition
├── docs/                        ← Supplementary documentation
│   ├── ARCHITECTURE.md
│   └── VALIDATION.md
├── agents/                      ← Specialist agent definitions (YAML)
│   ├── spec-agent.yaml
│   ├── rtl-agent.yaml
│   ├── testbench-agent.yaml
│   ├── simulation-agent.yaml
│   ├── debug-agent.yaml
│   ├── report-agent.yaml
│   └── supervisor-agent.yaml
├── schemas/                     ← JSON Schema for structured data
│   └── spec.schema.json         ← Formal schema for spec.json
├── templates/                   ← Jinja2 templates for code generation
│   ├── rtl_top.v.j2
│   ├── test_top.py.j2
│   ├── design.md.j2
│   └── datasheet.md.j2
├── examples/                    ← Usage examples & agent templates
│   ├── workflow_script_example.js
│   └── agent_invocation_examples.md
└── scripts/                     ← Deterministic tool layer
    ├── hw_flow.py               ← Project init, simulation, log analysis
    ├── orchestrator.py           ← Workflow engine (bridge between AI Supervisor & tools)
    ├── state.py                  ← Workflow state machine (BuildState, WorkflowPhase)
    ├── test_state.py             ← Tests for state.py
    └── test_orchestrator.py      ← Tests for orchestrator.py
```

## Agent Inventory

The Supervisor spawns these specialized agents. Each agent definition is in `agents/<name>.yaml`:

| Agent | File | Trigger | Output |
|-------|------|---------|--------|
| **Spec Agent** | `agents/spec-agent.yaml` | User provides NL requirement | Structured `spec.json` |
| **RTL Agent** | `agents/rtl-agent.yaml` | spec.json approved | `rtl/top.v` |
| **Testbench Agent** | `agents/testbench-agent.yaml` | spec.json + RTL ready | `tests/test_top.py` |
| **Simulation Agent** | `agents/simulation-agent.yaml` | Project ready to simulate | Structured `SimResult` |
| **Debug Agent** | `agents/debug-agent.yaml` | Simulation failed | Root cause + fix plan |
| **Report Agent** | `agents/report-agent.yaml` | Simulation passed | `docs/design.md`, `docs/datasheet.md` |

## Supervisor Workflow (State Machine)

```
STATE: RECEIVED        → 用户需求已收到
STATE: SPEC_DRAFT      → Spec Agent 输出 spec.json，等待用户确认
STATE: SPEC_APPROVED   → 用户确认 spec，可以生成代码
STATE: CODE_GEN        → RTL + Testbench 已生成
STATE: SIM_RUNNING     → Simulation Agent 正在执行
STATE: SIM_PASSED      → 仿真通过 → 进入 REPORT
STATE: SIM_FAILED      → 仿真失败 → 进入 DEBUG
STATE: DEBUG_DONE      → Debug Agent 输出修复方案
STATE: REPORT_DONE     → 文档已生成
STATE: DELIVERED       → 最终交付完成
STATE: BLOCKED         → 依赖缺失或无法解决的错误
```

### Phase 1: Requirement Analysis (RECEIVED → SPEC_DRAFT)

1. Receive the user's natural-language hardware requirement.
2. **Spawn Spec Agent** via the `Agent` tool, injecting the user's requirement.
   Use `agents/spec-agent.yaml` system prompt as guidance.
3. The Spec Agent returns a structured JSON spec.
4. **Present the spec to the user for approval.** Show the extracted interface,
   operation, and test strategy. Incorporate edits until the user confirms.

### Phase 2: Code Generation (SPEC_APPROVED → CODE_GEN)

1. Write the approved `spec.json` to the project directory.
2. **Spawn RTL Agent** via the `Agent` tool, injecting the approved spec.
3. Write the RTL output to `rtl/top.v`.
4. **Spawn Testbench Agent** via the `Agent` tool, injecting spec + RTL.
5. Write the testbench output to `tests/test_top.py`.

Alternatively, for simple generated operations (add/sub/mul/and/or/xor),
use the deterministic script:
```bash
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec <spec.json> --out <project_dir> --force
```

### Phase 3: Simulation (CODE_GEN → SIM_RUNNING → SIM_PASSED or SIM_FAILED)

1. **Run environment check:**
   ```bash
   python3 skills/build-hw-verify/scripts/hw_flow.py doctor
   ```
   If dependencies are missing → report exact install commands, enter BLOCKED state.

2. **Spawn Simulation Agent** or run directly:
   ```bash
   python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project_dir> --timeout 60 --max-retries 1
   ```
   (max-retries=1 because the Supervisor loop manages retries.)

3. Read `reports/summary.json` for the structured result.

### Phase 4: Failure Loop (SIM_FAILED → DEBUG_DONE → CODE_GEN)

This is the bounded retry loop. The Supervisor manages the loop counter.

1. **Spawn Debug Agent** via the `Agent` tool, injecting:
   - Simulation log content
   - Current RTL code
   - Current testbench code
   - The approved spec.json

2. Debug Agent returns a structured diagnosis:
   ```json
   {
     "category": "assertion|syntax|missing-signal|...",
     "root_cause": "...",
     "fix_target": "rtl|testbench|spec|environment",
     "code_changes": [{"file": "...", "old_snippet": "...", "new_snippet": "..."}]
   }
   ```

3. **Supervisor applies fixes** using the Edit tool (NOT the Debug Agent directly).

4. **Re-run Phase 3** (Simulation).

5. **Stop conditions:**
   - Simulation passes → proceed to Phase 5
   - `attempt >= max_retries` → deliver failure report
   - `category == "dependency"` → stop immediately (no code fix can help)
   - Same failure twice in a row → escalate to user

### Phase 5: Report Generation (SIM_PASSED → REPORT_DONE)

1. **Spawn Report Agent** via the `Agent` tool, injecting spec + RTL + testbench + sim results.
2. Write the generated documents to `docs/design.md` and `docs/datasheet.md`.
3. Alternatively, use the existing generated docs from `init-project` as a base and enhance
   with the Report Agent's output.

### Phase 6: Delivery (DELIVERED)

Present the final deliverables to the user:
- Design document (`docs/design.md`)
- RTL source (`rtl/top.v`)
- Cocotb testbench (`tests/test_top.py`)
- Datasheet (`docs/datasheet.md`)
- Simulation summary (test counts, pass/fail, log paths)
- Clear status statement

## State Management

The Supervisor tracks state across the workflow. Keep these in context / working memory:

```
user_requirement:  <原始需求>
spec:              <spec.json 内容>
spec_approved:     true/false
rtl_code:          <rtl/top.v 内容>
testbench_code:    <tests/test_top.py 内容>
sim_passed:        true/false/null
sim_category:      <分类>
attempt:           <当前尝试次数>
max_retries:       3
failure_history:   [{attempt, category, fix_applied}, ...]
```

## JSON Spec

Reference schema for `spec.json`. This is the single source of truth shared across all agents.
The formal JSON Schema is at `schemas/spec.schema.json` — use it for validation and agent schema injection.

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

Supported generated operation kinds: `add`, `sub`, `mul`, `and`, `or`, `xor`.
For other designs, write RTL and tests directly while preserving the project layout.

## Commands

Run the helper from the skill directory or by absolute path:

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec projects/demo1_multiplier/spec.json --out projects/demo1_multiplier --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log projects/demo1_multiplier/reports/attempt_1.log
```

Expected dependency commands:

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

## Failure Loop

Classify logs before editing. The Debug Agent uses `hw_flow.py analyze-log` for initial
classification, then does deeper analysis:

- `dependency`: install or activate the missing tool; do not change RTL.
- `syntax` or `compile`: fix malformed Verilog, missing modules, invalid top names.
- `missing-signal`: align cocotb test port names with RTL, or update RTL to match spec.
- `assertion`: compare expected behavior against approved spec, patch RTL or tests.
- `timeout`: inspect clocks, resets, waits, and deadlocks.
- `no-results`: inspect simulator startup and cocotb runner configuration.

Do not exceed `max_retries`. If a failure remains after the retry budget, deliver the
latest classification, log path, and unresolved hypothesis.

## Agent Spawning Reference

When spawning a specialized agent, include only the relevant context:

**Spec Agent:**
```
Task: Extract a structured hardware spec from the following requirement:
<user requirement>

Output the JSON spec matching the build-hw-verify spec.json schema.
```

**RTL Agent:**
```
Task: Generate synthesizable Verilog RTL from this approved spec:
<spec.json content>

Output only the complete Verilog source.
```

**Testbench Agent:**
```
Task: Generate a cocotb testbench from this spec and RTL.
Spec: <spec.json>
RTL: <rtl/top.v content>

Output only the complete Python test file.
```

**Simulation Agent:**
```
Task: Run cocotb/Icarus simulation for project at <project_dir>.
1. Run hw_flow.py doctor
2. If OK, run hw_flow.py simulate
3. Report structured results.
```

**Debug Agent:**
```
Task: Diagnose this simulation failure.
Log: <attempt_N.log content>
RTL: <rtl/top.v>
Testbench: <tests/test_top.py>
Spec: <spec.json>

Output structured diagnosis JSON with root_cause, fix_target, and code_changes.
```

**Report Agent:**
```
Task: Generate design documentation and datasheet.
Spec: <spec.json>
RTL: <rtl/top.v>
Testbench: <tests/test_top.py>
Simulation: <PASS/FAIL, test counts, log path>

Output design.md and datasheet.md.
```

Full workflow script example: `examples/workflow_script_example.js`
Detailed per-agent invocation examples: `examples/agent_invocation_examples.md`

## Routing Decision Table

| Current State | Condition | Next State | Action |
|---------------|-----------|------------|--------|
| RECEIVED | — | SPEC_DRAFT | Spawn Spec Agent |
| SPEC_DRAFT | user approves | SPEC_APPROVED | Write spec.json |
| SPEC_DRAFT | user rejects | SPEC_DRAFT | Revise spec with user |
| SPEC_APPROVED | simple op (add/sub/mul/...) | CODE_GEN | Run init-project script |
| SPEC_APPROVED | complex design | CODE_GEN | Spawn RTL Agent then Testbench Agent |
| CODE_GEN | — | SIM_RUNNING | Run doctor + simulate |
| SIM_RUNNING | PASS | SIM_PASSED | → REPORT_DONE |
| SIM_RUNNING | FAIL | SIM_FAILED | Spawn Debug Agent |
| SIM_FAILED | attempt < max_retries | CODE_GEN | Apply fixes, re-gen if needed |
| SIM_FAILED | attempt >= max_retries | DELIVERED | Deliver failure report |
| SIM_FAILED | category=dependency | BLOCKED | Report dependency issue |
| REPORT_DONE | — | DELIVERED | Present all deliverables |

## Delivery Checklist

For each completed project, provide:

- Approved design document in `docs/design.md`
- RTL source under `rtl/`
- Cocotb verification under `tests/`
- Datasheet in `docs/datasheet.md`
- Simulation logs and summary under `reports/`
- Clear statement of whether simulation passed, failed, or could not run because dependencies were missing
