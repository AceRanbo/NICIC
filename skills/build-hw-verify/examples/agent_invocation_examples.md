# Agent Invocation Examples

> Each example shows how to invoke a build-hw-verify specialist agent directly
> via the Claude Code `Agent` tool. These are building blocks — combine them
> into a Workflow script (see `workflow_script_example.js`) for full automation.

## Spec Agent — Extract Structured Spec from NL Requirement

```
Task: Extract a structured hardware spec from the following requirement:
<requirement>
Build an 8-bit unsigned combinational multiplier with inputs a[7:0], b[7:0]
and output c[15:0] = a * b.
</requirement>

Output a JSON object matching the build-hw-verify spec.json schema.
Rules:
1. Extract exactly what the user describes. Do NOT invent features.
2. If port widths are not specified, infer from context.
3. Default to unsigned if not mentioned, combinational if no latency given.
4. Mark uncertain fields with TODO comments in the description — do not guess.
5. Supported operations: add, sub, mul, and, or, xor.
```

## RTL Agent — Generate Verilog from Approved Spec

```
Task: Generate synthesizable Verilog RTL from this approved spec:
<spec>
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
  }
}
</spec>

Output ONLY the complete Verilog source. No markdown fences, no explanation.
Include `timescale, module declaration, port list, continuous assignment, endmodule.
```

## Testbench Agent — Generate cocotb Test from Spec + RTL

```
Task: Generate a cocotb testbench from this spec and RTL.
<spec>
{"module_name": "top", "ports": [{"name": "a", "direction": "input", "width": 8}, ...], ...}
</spec>
<RTL>
module top (
    input wire [7:0] a,
    input wire [7:0] b,
    output wire [15:0] c
);
    assign c = a * b;
endmodule
</RTL>

Output ONLY the complete Python cocotb test file. Include:
- DUT signal constants (MODULE, INPUT_A, INPUT_B, OUTPUT)
- A Python reference model for the expected behavior
- Directed test cases from the spec's test_strategy
- Random test cases with configurable seed and count
- The cocotb runner entry point (test_top_runner)
```

## Simulation Agent — Execute Simulation

```
Task: Run cocotb/Icarus simulation for project at projects/demo1_multiplier.

Step 1 — Environment check:
```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor
```
If dependencies are missing, report them and STOP.

Step 2 — Run simulation:
```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 1
```

Step 3 — Read reports/summary.json and report:
- passed (true/false)
- category (pass|dependency|syntax|compile|missing-signal|assertion|timeout|no-results)
- tests count, failures count
- log file path
```

## Debug Agent — Diagnose Simulation Failure

```
Task: Diagnose this simulation failure.

<log>
(contents of reports/attempt_1.log)
</log>

<RTL>
(contents of rtl/top.v)
</RTL>

<testbench>
(contents of tests/test_top.py)
</testbench>

<spec>
(contents of spec.json)
</spec>

Output a structured JSON diagnosis:
{
  "category": "assertion|syntax|missing-signal|compile|timeout|no-results|dependency",
  "root_cause": "one-line description of what went wrong",
  "fix_target": "rtl|testbench|spec|environment",
  "code_changes": [
    {
      "file": "rtl/top.v",
      "old_snippet": "the broken line",
      "new_snippet": "the corrected line"
    }
  ]
}

Rules:
- category=dependency → do NOT suggest code changes, just report what's missing
- Only suggest changes that align with the approved spec
- If uncertain, provide multiple hypotheses ranked by likelihood
```

## Report Agent — Generate Design Doc + Datasheet

```
Task: Generate design documentation and datasheet.

<spec>
(contents of spec.json)
</spec>

<RTL>
(contents of rtl/top.v)
</RTL>

<testbench>
(contents of tests/test_top.py)
</testbench>

<simulation_result>
Simulation PASSED. 133 tests, 0 failures. Log: reports/attempt_1.log
</simulation_result>

Output TWO documents:

1. docs/design.md — Summary, Interface table, Behavior description,
   Verification strategy, Acceptance criteria

2. docs/datasheet.md — Identification, Features, Port summary table,
   Functional description, Timing notes, Verification instructions
```
