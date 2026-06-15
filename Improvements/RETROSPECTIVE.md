# RETROSPECTIVE — demo5: 2:4 Structured Sparse Matrix Multiplier

> **Project**: demo5_sparse_matmul_24  
> **Date**: 2026-06-09  
> **Duration**: ~1.5 hours (spec → RTL → testbench → debug → pass)  
> **Final Status**: ✅ All 7 tests passing

---

## 1. 总体流程概览

| Phase | State | Duration | Key Events |
|-------|-------|----------|------------|
| 1. Requirement Analysis | RECEIVED → SPEC_DRAFT | ~10 min | Wrote spec.json with interface, 2:4 encoding, test strategy |
| 2. Spec Approval | SPEC_DRAFT → SPEC_APPROVED | ~2 min | User approved without changes |
| 3. RTL Generation | SPEC_APPROVED → CODE_GEN | ~15 min | Wrote 3 SV files: PE, Controller, Top |
| 4. Testbench | CODE_GEN | ~10 min | Wrote cocotb testbench with 7 tests |
| 5. Simulation & Debug | SIM_RUNNING → SIM_FAILED → SIM_PASSED | ~40 min | 4 debug iterations |
| 6. Documentation | SIM_PASSED → DELIVERED | ~10 min | Datasheet + retrospective |

**Total iterations to pass**: 4 (Icarus compatibility × 2, API deprecation × 1, deadlock × 1)

---

## 2. 各阶段关键决策

| Phase | Decision Point | Options Considered | Choice | Rationale |
|-------|---------------|-------------------|--------|-----------|
| Architecture | PE design | (a) Single-MAC per PE, 2-cycle per group (b) Dual-MAC per PE, 1-cycle per group | **Dual-MAC** | Better throughput; N=8 small enough for area cost; demonstrates sparsity advantage clearly |
| Architecture | Pipeline depth | (a) Combinational (b) 2-stage (c) 3-stage | **3-stage** | Balances fmax vs latency; natural mapping to Decode→Read→MAC |
| Controller | B loading | (a) Dedicated B_LOAD state (b) Load in IDLE state | **Load in IDLE** | Simplified FSM by 1 state; B loading is independent of computation |
| Interface | A input format | (a) 3-bit metadata encoding C(4,2)=6 patterns (b) 2×2-bit explicit offsets | **Explicit 2-bit offsets** | Simpler decoding in hardware; `{group, offset}` directly forms B row address; no LUT needed |
| Test strategy | Feed/collect order | (a) Serial: feed all A then collect all C (b) Interleaved: row-by-row | **Interleaved row-by-row** | Avoids deadlock; controller pipeline depth mismatch between A-feeding and C-collection |
| Verification | Reference model | (a) Bit-accurate RTL simulation (b) High-level software model | **Python software model** | Expand sparse→dense, do standard matmul; verifiable independently |

---

## 3. 做对的决策 vs 做错的决策

### ✅ Right Decisions

1. **Explicit 2-bit offsets over 3-bit pattern encoding**
   - The address `{group, offset}` is computed with zero logic (just concatenation)
   - Pattern encoding would have required a 3→(2×2) decoder LUT
   - Saved area and critical path

2. **Dual-MAC PE design**
   - One group processed per cycle (vs 2 cycles with single-MAC)
   - Throughput directly demonstrates the 2:4 sparsity advantage: 50% fewer operations

3. **Interleaved row-by-row test protocol**
   - Avoided a fundamental architectural deadlock
   - The design is simpler (no internal C buffering needed)

### ❌ Mistakes and Fixes

| # | Mistake | Root Cause | Discovery | Fix |
|---|---------|-----------|-----------|-----|
| 1 | `b_rf_we`/`b_rf_waddr` multiple drivers | `assign` + `always_comb` driving same signals | Icarus elaboration error | Moved assign logic into `always_comb` S_IDLE case |
| 2 | `for` loop with dynamic index inside `always_ff` | Icarus doesn't support `[i*DW +: DW]` with variable `i` in always_ff | Icarus "constant selects" sorry message | Used `generate for` with `genvar` and `wire` slices |
| 3 | `TestFailure`/`TestSuccess` import error | cocotb 2.0.1 removed these classes | Python ImportError at load time | Replaced with `assert False` for failures |
| 4 | Test deadlock: feed-ahead vs collect-behind | Controller blocks in S_EMIT waiting for c_ready, but test is still feeding A | Simulation hang (no progress after first test log) | Changed to row-interleaved feed/collect protocol |
| 5 | Clock not starting | Missing `cocotb.start_soon(clock.start())` | "Simulator shut down prematurely" | Added clock start to `run_computation` |

---

## 4. 通用设计原则提炼

### Principle 1: **Pipeline backpressure needs end-to-end consideration**
The 3-stage pipeline creates a mismatch between input and output rates. When the output consumer is slower than the input producer, buffers or flow control are needed. For simple demos, interleaved row-by-row processing is sufficient; for production designs, add output FIFOs.

### Principle 2: **Explicit offsets beat encoded patterns for hardware**
When the pattern-to-address mapping is trivial (concatenation), prefer sending explicit addresses over encoded patterns that require decode logic. The extra wire cost (2×2b vs 3b per group) is negligible compared to the logic savings.

### Principle 3: **Icarus has specific SystemVerilog limitations**
- No dynamic part-selects `[var*W +: W]` inside `always_ff` → use `generate for` with `genvar`
- `always_comb` with part-select LHS may infer latches → prefer `assign` in generate blocks
- No multiple drivers on `logic` nets → consolidate into single `always_comb`

### Principle 4: **Always initialize ALL inputs before starting clock in cocotb**
Uninitialized inputs can propagate X values through combinational paths, causing unexpected behavior or simulator hangs.

---

## 5. 最终指标

| Metric | Value |
|--------|-------|
| RTL lines of code | ~300 (PE: 40, Controller: 200, Top: 170) |
| Testbench lines of code | ~350 |
| Simulation pass rate | 7/7 (100%) |
| Directed tests | 5 |
| Random tests | 64 |
| Total simulated cycles | ~10,360 |
| Throughput (theoretical) | 1 row per 7 cycles (4 groups × 3 pipeline + EMIT) |
| DSP elements (estimates) | 16 multipliers (8×8) |

---

## 6. 流程改进建议

### For the build-hw-verify skill:

1. **Add Icarus compatibility checklist**
   - Script: `hw_flow.py check-icarus` that scans RTL for known Icarus limitations
   - Catch issues like dynamic part-selects before simulation

2. **Add cocotb version detection**
   - `hw_flow.py doctor` should report cocotb major version
   - Warn about API changes (TestFailure removal, MODULE→COCOTB_TEST_MODULES, units→unit)

3. **Template testbench with clock start**
   - The `init-project` generated testbench should include boilerplate clock startup
   - "Simulator shut down prematurely" is a cryptic error for missing clock

4. **Pipeline deadlock detection**
   - Static analysis or sim warning when valid/ready handshake could deadlock
   - Flag designs where input rate > output rate without buffering
