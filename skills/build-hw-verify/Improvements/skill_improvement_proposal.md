# build-hw-verify Skill 改进建议

## 1. 问题总结

当前 skill 设计针对简单模块（单文件 RTL、组合逻辑、add/sub/mul 等运算），无法有效支持完整 IP 级设计（如 SPI 控制器：11 个模块文件、寄存器映射、FSM、FIFO、中断系统）。

在实际执行 SPI 控制器设计任务时，skill 流程被大面积绕过，缺失 spec.json、cocotb testbench、hw_flow.py 仿真、reports、RETROSPECTIVE 等产物。

---

## 2. spec.json Schema 扩展

### 现状

```json
{
  "module_name": "top",
  "ports": [...],
  "operation": {"kind": "mul", "expression": "c = a * b"},
  "test_strategy": {"directed": [...], "random_count": 128}
}
```

只能描述单一运算模块，无法表达寄存器、状态机、子模块层次等。

### 建议扩展

```json
{
  "module_name": "spi_top",
  "language": "verilog",
  "design_type": "ip_block",
  "description": "APB-based SPI controller with Master/Slave support",

  "ports": [
    {"name": "pclk", "direction": "input", "width": 1, "role": "clock"},
    {"name": "presetn", "direction": "input", "width": 1, "role": "reset", "active_low": true}
  ],

  "interfaces": [
    {
      "name": "apb",
      "protocol": "AMBA_APB",
      "role": "slave",
      "signals": ["psel", "penable", "paddr", "pwrite", "pwdata", "prdata", "pready", "pslverr"]
    },
    {
      "name": "spi",
      "protocol": "SPI",
      "role": "master",
      "signals": ["spi_sclk", "spi_cs_n", "spi_mosi", "spi_miso"]
    }
  ],

  "registers": [
    {
      "name": "SPI_CTRL",
      "offset": "0x00",
      "access": "RW",
      "fields": [
        {"name": "EN", "bits": "0", "reset": 0},
        {"name": "MODE", "bits": "2:1", "reset": 0},
        {"name": "START", "bits": "13", "reset": 0, "self_clear": true}
      ]
    }
  ],

  "submodules": [
    {"name": "spi_apb_if", "file": "rtl/spi_apb_if.v", "role": "APB protocol adapter"},
    {"name": "spi_fifo", "file": "rtl/spi_fifo.v", "role": "Sync FIFO", "instances": 2}
  ],

  "fsm": {
    "name": "spi_ctrl",
    "states": ["IDLE", "ASSERT_CS", "TRANSFER", "WAIT_LAST", "DEASSERT_CS", "DONE"],
    "initial": "IDLE"
  },

  "parameters": [
    {"name": "FIFO_DEPTH", "default": 4, "description": "log2 of FIFO depth"},
    {"name": "CS_COUNT", "default": 8, "description": "Number of chip selects"}
  ],

  "test_strategy": {
    "method": "verilog_tb",
    "test_cases": [
      {"name": "reset_test", "description": "Verify reset values"},
      {"name": "mode0_transfer", "description": "8-bit Mode 0 full-duplex"}
    ]
  },

  "metadata": {
    "project_name": "spi_controller",
    "version": "1.0.0",
    "complexity": "ip_block"
  }
}
```

### 关键新增字段

| 字段 | 用途 |
|:-----|:-----|
| `design_type` | 区分 `simple_op` / `sequential` / `ip_block`，用于路由决策 |
| `interfaces` | 描述标准总线接口（APB、AXI、SPI 等） |
| `registers` | 寄存器映射表，驱动 regfile 自动生成 |
| `submodules` | 子模块清单，支持多文件 RTL |
| `fsm` | 状态机描述 |
| `parameters` | 可配置参数 |
| `test_strategy.method` | 支持 `cocotb` 或 `verilog_tb` |

---

## 3. 多文件 RTL 支持

### 现状

- RTL Agent 只输出单个 `rtl/top.v`
- `hw_flow.py init-project` 只生成单文件

### 建议

**方案 A：分步生成**

RTL Agent 根据 `submodules` 列表，逐个生成子模块文件。Supervisor 循环调用：

```
for each submodule in spec.submodules:
    Spawn RTL Agent with (spec + submodule_context)
    Write output to rtl/{submodule.file}
Spawn RTL Agent for top-level integration
```

**方案 B：单次生成 + 分割**

RTL Agent 一次性输出所有代码（用 `// FILE: xxx.v` 分隔），Supervisor 负责分割写入文件。

**建议采用方案 A**，因为：
- 每个子模块上下文更聚焦，生成质量更高
- 单次生成长文本容易截断
- 更容易针对单个模块迭代修复

### hw_flow.py 改动

```python
# 新增参数支持多文件编译
def simulate(project_dir, timeout, max_retries):
    rtl_files = glob.glob(f"{project_dir}/rtl/*.v")
    include_dirs = [f"{project_dir}/rtl"]
    # iverilog -I rtl/ -o sim.vvp rtl/*.v tests/tb_top.v
```

---

## 4. Testbench 支持 Verilog TB

### 现状

只支持 cocotb (Python)。

### 建议

在 `spec.test_strategy.method` 中增加选项：

| method | 适用场景 | 工具链 |
|:-------|:---------|:-------|
| `cocotb` | 简单模块、随机验证、Python 生态 | cocotb + iverilog |
| `verilog_tb` | 复杂 IP、时序精确验证、传统流程 | iverilog + vvp |
| `hybrid` | cocotb 驱动 + Verilog monitor | 混合 |

Testbench Agent 根据 method 生成对应格式：
- `cocotb` → `tests/test_top.py`
- `verilog_tb` → `tb/tb_top.v` + `tb/Makefile`

### hw_flow.py simulate 改动

```python
if test_method == "cocotb":
    # 现有流程
    run_cocotb_simulation(...)
elif test_method == "verilog_tb":
    # 新增：编译运行 Verilog TB
    compile_cmd = f"iverilog -g2001 -I{rtl_dir} -o {sim_out} {tb_file} {rtl_files}"
    run_cmd = f"vvp {sim_out}"
    # 解析 $display 输出判断 PASS/FAIL
```

---

## 5. Routing Decision Table 扩展

### 现状

```
SPEC_APPROVED + simple op → init-project script
SPEC_APPROVED + complex design → Spawn RTL Agent then Testbench Agent
```

"complex design" 过于笼统。

### 建议

```
SPEC_APPROVED + design_type == "simple_op"     → init-project script (单文件)
SPEC_APPROVED + design_type == "sequential"    → RTL Agent (单文件) + TB Agent
SPEC_APPROVED + design_type == "ip_block"      → Multi-file RTL flow + TB Agent
```

对于 `ip_block` 路径：

```
STATE: CODE_GEN_MULTI
  1. Generate submodules one by one (RTL Agent × N)
  2. Generate top-level integration (RTL Agent × 1)
  3. Generate testbench (TB Agent × 1, method from spec)
  4. Generate Makefile / compile script
```

---

## 6. Spec Agent 对长文档的处理

### 问题

用户提供 800+ 行的详细规格书时，Spec Agent 需要：
1. 提取结构化信息到 spec.json
2. 不丢失关键细节（寄存器位域、FSM 转换条件、时序约束等）

### 建议

**分层 spec 结构：**

```
spec.json          ← 顶层摘要（模块名、接口、参数）
spec_registers.json ← 完整寄存器映射
spec_fsm.json       ← 状态机详细转换表
spec_timing.json    ← 时序约束
```

或使用单个 spec.json 但允许嵌套详细结构。Spec Agent 的 prompt 中应指导它：
- 从长文档中提取结构化字段
- 对无法 JSON 化的内容（如波形图、互联图）保留为 `notes` 字符串字段
- 标注哪些信息是 RTL Agent 必须遵守的硬约束

---

## 7. 仿真结果解析

### 现状

`hw_flow.py` 只解析 cocotb 的 results.xml。

### 建议

增加 Verilog TB 结果解析器：

```python
def parse_verilog_tb_output(log_text):
    """Parse [PASS]/[FAIL] format from Verilog $display output."""
    passes = re.findall(r'\[PASS\]', log_text)
    fails = re.findall(r'\[FAIL\]', log_text)
    return {
        "passed": len(passes),
        "failed": len(fails),
        "total": len(passes) + len(fails),
        "status": "PASS" if len(fails) == 0 else "FAIL"
    }
```

统一输出到 `reports/summary.json`：

```json
{
  "status": "PASS",
  "total_tests": 27,
  "passed": 27,
  "failed": 0,
  "method": "verilog_tb",
  "log_path": "reports/attempt_1.log"
}
```

---

## 8. 优先级排序

| 优先级 | 改动项 | 工作量 | 收益 |
|:-------|:-------|:-------|:-----|
| P0 | spec.json schema 扩展 (design_type + submodules) | 中 | 高 — 解锁 IP 级设计支持 |
| P0 | 多文件 RTL 生成流程 | 中 | 高 — 核心能力缺失 |
| P1 | Verilog TB 支持 | 低 | 中 — 扩展适用场景 |
| P1 | hw_flow.py 多文件编译 | 低 | 中 — 自动化关键环节 |
| P2 | Routing Decision Table 细化 | 低 | 中 — 减少人工判断 |
| P2 | 仿真结果解析器扩展 | 低 | 低 — 锦上添花 |
| P3 | 分层 spec 结构 | 高 | 中 — 超大规模设计才需要 |

---

## 9. 向后兼容

所有改动应保持对现有简单模块的兼容：

- `design_type` 缺省时视为 `simple_op`，走现有路径
- `test_strategy.method` 缺省时视为 `cocotb`
- `hw_flow.py init-project` 对 simple_op 行为不变
- 新增 `hw_flow.py init-project --type ip_block` 走多文件路径

---

*文档版本: 1.0 | 日期: 2026-06-10*
