# Design Document: demo1_multiplier

## Summary

8-bit unsigned combinational multiplier. The module computes c = a * b.

## Interface

| Port | Direction | Width |
| --- | --- | ---: |
| a | input | 8 |
| b | input | 8 |
| c | output | 16 |

## Behavior

- Module name: `top`
- Language: `verilog`
- Signed arithmetic: `False`
- Operation: `c = a * b`
- Latency: `combinational`

The output is the low-width representation defined by the output port. For the generated RTL this is implemented as a continuous assignment.

## Verification Strategy

- Directed tests: `6`
- Random tests: `128` with seed `20260520`
- Expected model: Python reference expression in `tests/test_top.py`
- Simulator target: Icarus Verilog through the cocotb Python runner

## Acceptance Criteria

- `hw_flow.py doctor` reports Python, cocotb, cocotb runner, `iverilog`, and `vvp` available.
- `hw_flow.py simulate` exits with code 0.
- `reports/results.xml` exists with total tests greater than 0 and zero failures.
