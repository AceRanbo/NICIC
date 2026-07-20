# Hardware Module Specification Template

> Fill out the sections below to describe your hardware module requirements.
> Leave sections blank if not applicable. Mark uncertain items with "TODO".
> After filling, inform the agent that you're done — it will review and ask
> clarifying questions if needed.

---

## 1. Module Overview

**Module Name**: _(e.g., `spi_controller`, `fir_filter`, `uart_tx`)_

**Description**: _(One or two sentences describing what this module does)_

**Design Type**: _(Choose one: combinational / sequential / ip_block)_
- `combinational`: Pure combinational logic (no clock)
- `sequential`: Clocked logic, FSM, counter, pipeline, memory
- `ip_block`: Protocol controller, register map, multi-submodule design

---

## 2. Interface (Ports)

List all input/output ports. For each port, specify:

| Port Name | Direction | Width (bits) | Description |
|-----------|-----------|--------------|-------------|
| _example_ | _input_   | _8_          | _Data input A_ |
|           |           |              |             |
|           |           |              |             |
|           |           |              |             |

**Signedness**: _(unsigned / signed / mixed — specify per-port if mixed)_

---

## 3. Functional Behavior

**Operation**: _(What does the module compute/do? e.g., "c = a * b", "FIFO with depth 16")_

**Latency**: _(combinational / N clock cycles / variable)_

**Detailed Behavior** _(if not captured by a single expression)_:
- 
- 
- 

**Corner Cases / Special Conditions**:
- 
- 

---

## 4. Timing & Clock (Sequential/IP only)

**Clock**: _(Name and target frequency, e.g., "clk, 100 MHz")_

**Reset**: _(Name, active high/low, synchronous/asynchronous)_

**Pipeline Stages**: _(if applicable)_

---

## 5. Protocol / Interface (IP Block only)

**Interface Type**: _(e.g., AXI-Lite, SPI, I2C, UART, custom)_

**Transaction Description**:
- 
- 

**Register Map** _(if applicable)_:

| Address | Name | Access | Description |
|---------|------|--------|-------------|
|         |      |        |             |

---

## 6. Verification Intent

**Test Method**: _(cocotb — default; or specify other)_

**Key Test Scenarios**:
1. 
2. 
3. 

**Random Test Count**: _(default: 128)_

**Coverage Goals**:
- 

---

## 7. Additional Notes

_(Any other requirements, constraints, or context the agent should know)_

---

**When you're done filling this out, let the agent know. It will:**
1. Review your inputs for completeness
2. Ask clarifying questions about anything unclear
3. Generate a structured `spec.json` for your confirmation
