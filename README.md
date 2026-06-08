# cocotb — Multi-Agent RTL Design & Verification

[![GitHub](https://img.shields.io/badge/github-Sakuralispa%2Fcocotb-blue)](https://github.com/Sakuralispa/cocotb)

Turn natural-language hardware requirements into verified Verilog RTL, cocotb testbenches, simulation results, design docs, and datasheets — orchestrated by a multi-agent supervisor.

## Architecture

```
User → Supervisor → [Spec → RTL → Testbench → Sim → Debug ⇄ Report] → Delivery
                      ↑ 6 specialized agents-as-tools (stateless) ↑
```

| Agent | Role |
|-------|------|
| **Supervisor** | Orchestrates the workflow, owns state, makes decisions |
| **Spec Agent** | Extracts structured spec from natural language |
| **RTL Agent** | Generates synthesizable Verilog/SystemVerilog |
| **Testbench Agent** | Generates cocotb Python testbenches |
| **Simulation Agent** | Runs Icarus Verilog + cocotb simulation |
| **Debug Agent** | Analyzes failures and proposes fixes |
| **Report Agent** | Generates design docs and datasheets |

## Quick Start

### Prerequisites

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

### Clone & Use

```bash
git clone https://github.com/Sakuralispa/cocotb.git
cd cocotb
```

### Run the Demo

```bash
# Check environment
python3 skills/build-hw-verify/scripts/hw_flow.py doctor

# Generate and simulate the multiplier demo
python3 skills/build-hw-verify/scripts/hw_flow.py simulate \
  --project projects/demo1_multiplier --timeout 60 --max-retries 3
```

### Create Your Own Design

1. Describe your hardware module in natural language
2. The Supervisor spawns Spec Agent → produces `spec.json`
3. Approve the spec → RTL + Testbench are generated
4. Simulation runs automatically
5. On failure → Debug Agent diagnoses and fixes (up to 3 retries)
6. On success → Report Agent delivers design doc, datasheet, and simulation summary

## Project Structure

```
cocotb/
├── skills/build-hw-verify/          # Multi-agent Skill
│   ├── SKILL.md                     # Supervisor orchestration guide
│   ├── ARCHITECTURE.md              # Full design rationale
│   ├── VALIDATION.md                # Design validation
│   ├── workflow.yaml                # State machine definition
│   ├── agents/                      # Agent definitions
│   │   ├── supervisor-agent.yaml
│   │   ├── spec-agent.yaml
│   │   ├── rtl-agent.yaml
│   │   ├── testbench-agent.yaml
│   │   ├── simulation-agent.yaml
│   │   ├── debug-agent.yaml
│   │   └── report-agent.yaml
│   └── scripts/
│       └── hw_flow.py               # Deterministic execution layer
└── projects/
    └── demo1_multiplier/            # Example: 8-bit multiplier
        ├── spec.json
        ├── rtl/top.v
        ├── tests/test_top.py
        ├── docs/design.md
        ├── docs/datasheet.md
        └── reports/
```

## Supported Operations

The generated RTL + testbench flow supports: `add`, `sub`, `mul`, `and`, `or`, `xor`. For more complex designs, the Supervisor spawns RTL and Testbench agents for custom code generation.

## Simulation

Uses [cocotb](https://github.com/cocotb/cocotb) + [Icarus Verilog](https://github.com/steveicarus/iverilog). The `hw_flow.py` helper manages:

- `doctor` — environment check (Python, cocotb, iverilog, vvp)
- `init-project` — scaffold a project from `spec.json`
- `simulate` — run cocotb/Icarus with timeout and retry
- `analyze-log` — classify failures (dependency, syntax, missing-signal, assertion, timeout)
