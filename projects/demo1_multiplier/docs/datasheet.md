# Datasheet: demo1_multiplier

## Identification

- Module: `top`
- Version: `0.1.0`
- Owner: `build-hw-verify`
- HDL: `systemverilog`

## Features

- Implements `c = a * b`
- Combinational datapath
- Signed mode: `False`
- Cocotb verification included

## Port Summary

| Port | Direction | Width | Description |
| --- | --- | ---: | --- |
| a | input | 8 | operand |
| b | input | 8 | operand |
| c | output | 16 | result |

## Functional Description

The module samples `a` and `b` continuously and drives `c` with the `multiplication` result. No clock, reset, or handshake is required for the generated combinational implementation.

## Timing

- Propagation delay is implementation and synthesis target dependent.
- The reference simulation checks output stability after a 1 ns cocotb timer step.

## Verification

Run:

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project-dir> --timeout 60 --max-retries 3
```
