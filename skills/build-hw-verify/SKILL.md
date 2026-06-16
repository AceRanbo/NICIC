---
name: build-hw-verify
description: 将自然语言硬件需求转化为设计文档、多文件 SystemVerilog 生成、cocotb/Verilator 仿真、有界失败迭代、最终 Markdown 数据手册、流程 knowledge 和 Skill 改进建议交付的 RTL/IP 设计与验证自动化工作流。当 Codex 需要创建或更新硬件模块、IP 块、cocotb 测试、仿真报告、设计文档、知识沉淀或 SystemVerilog 项目的数据手册时使用。
---

# Build HW Verify

## 概述

**仓库**：<https://github.com/Sakuralispa/cocotb>

将硬件需求转化为经过审查的设计文档、生成的 RTL、cocotb 验证、
自动化仿真、失败驱动的迭代以及最终交付文档。

**架构**：Supervisor + 专用智能体（agents-as-tools）+ 确定性编排器。
主智能体充当 **Supervisor** —— 持有状态、将任务路由到专用
子智能体，并通过 `orchestrator.py` 驱动循环。子智能体是无状态的专家，
通过 `Agent` 工具调用。完整设计原理见 `docs/ARCHITECTURE.md`。

**快速安装**：
```bash
git clone https://github.com/Sakuralispa/cocotb.git
pip install cocotb
conda install -c conda-forge verilator -y
```

```
用户 → Supervisor → [规格→RTL→测试平台→仿真→调试⇄报告] → 交付
                      ↑ agents-as-tools（无状态）↑
```

## 目录结构

```
skills/build-hw-verify/
├── SKILL.md                     ← 本文件 — skill 定义与工作流
├── skill.yaml                   ← Skill 元数据（显示名称、描述）
├── workflow.yaml                ← 状态机定义
├── docs/                        ← 补充文档
│   ├── ARCHITECTURE.md
│   └── VALIDATION.md
├── knowledge_base/              ← Report 阶段沉淀的问题、方案和可复用原则
├── agents/                      ← 专家智能体定义（YAML）
│   ├── spec-agent.yaml
│   ├── rtl-agent.yaml
│   ├── testbench-agent.yaml
│   ├── simulation-agent.yaml
│   ├── debug-agent.yaml
│   ├── report-agent.yaml
│   └── supervisor-agent.yaml
├── schemas/                     ← 结构化数据的 JSON Schema
│   └── spec.schema.json         ← spec.json 的正式 Schema
├── templates/                   ← 代码生成的 Jinja2 模板
│   ├── rtl_top.sv.j2
│   ├── test_top.py.j2
│   ├── design.md.j2
│   └── datasheet.md.j2
├── examples/                    ← 使用示例与智能体模板
│   └── agent_invocation_examples.md
└── scripts/                     ← 确定性工具层
    ├── hw_flow.py
    ├── state.py
    └── test_state.py
```

相关改进目录：

```
skills/build-hw-verify/Improvements/
├── improvement_<taskname>_<YYYY-MM-DD-HHmm>.md
└── history/
    └── improvement_<taskname>_<created_timestamp>_done_<done_timestamp>.md
```

## 智能体清单

Supervisor 启动以下专用智能体。每个智能体定义位于 `agents/<name>.yaml`：

| 智能体 | 文件 | 触发条件 | 输出 |
|--------|------|----------|------|
| **Spec Agent** | `agents/spec-agent.yaml` | 用户提供自然语言需求 | 结构化的 `spec.json` |
| **RTL Agent** | `agents/rtl-agent.yaml` | spec.json 已批准 | `rtl/*.sv` 文件块 |
| **Testbench Agent** | `agents/testbench-agent.yaml` | spec.json + RTL 就绪 | `tests/*.py`，必须包含 `tests/test_top.py` |
| **Simulation Agent** | `agents/simulation-agent.yaml` | 项目可仿真 | 结构化的 `SimResult` |
| **Debug Agent** | `agents/debug-agent.yaml` | 仿真失败 | 根因 + 修复方案 |
| **Report Agent** | `agents/report-agent.yaml` | 仿真通过 | `docs/design.md`、`docs/datasheet.md` |

## Supervisor 工作流（状态机）

```
STATE: RECEIVED        → 用户需求已收到
STATE: SPEC_DRAFT      → Spec Agent 输出 spec.json，已写入项目目录，等待用户确认
STATE: SPEC_APPROVED   → 用户确认 spec，可以生成代码
STATE: CODE_GEN        → RTL + Testbench 已生成
STATE: CODE_GEN_MULTI  → 多文件 RTL + Testbench 已生成
STATE: SIM_RUNNING     → Simulation Agent 正在执行
STATE: SIM_PASSED      → 仿真通过 → 进入 REPORT
STATE: SIM_FAILED      → 仿真失败 → 进入 DEBUG
STATE: DEBUG_DONE      → Debug Agent 输出修复方案
STATE: REPORT_DONE     → 文档、knowledge 和改进建议已生成
STATE: DELIVERED       → 最终交付完成
STATE: BLOCKED         → 依赖缺失或无法解决的错误
```

### 阶段 1：需求分析（RECEIVED → SPEC_DRAFT）

1. 接收用户的自然语言硬件需求。
2. **启动 Spec Agent**：通过 `Agent` 工具调用，注入用户需求。
   使用 `agents/spec-agent.yaml` 的 system prompt 作为指导。
3. Spec Agent 返回结构化的 JSON 规格。
4. **立即将完整规格写入 `projects/<project>/spec.json`，状态保持 `SPEC_DRAFT` 且 `spec_approved=false`。**
5. **将完整 `spec.json` 提交给用户审批**：展示文件路径、完整内容或完整内容摘要、
   提取的接口、运算和测试策略，并明确说明“确认后才会生成 RTL 和测试平台”。
   根据用户反馈修改直到确认。

### 阶段 2：代码生成（SPEC_APPROVED → CODE_GEN）

1. 仅在用户明确批准后进入本阶段；使用项目目录中已审阅的 `spec.json` 作为单一真相源。
2. 读取 `design_type` 和 `test_strategy.method`；默认分别为 `combinational` 和 `cocotb`。
3. 启动 RTL Agent，要求它按 `// FILE: rtl/<name>.sv` 协议输出一个或多个 `.sv` 文件。
4. Supervisor 使用 `orchestrator.py write-agent-output` 或同等解析逻辑将 agent 文件块写入项目目录。
5. 启动 Testbench Agent，注入 spec + `rtl/*.sv` 内容或摘要。默认按 `single_file` 输出 `// FILE: tests/test_top.py`；当 `test_strategy.layout == "multi_file"` 时可输出多个 `// FILE: tests/*.py` 文件块，但必须包含 `tests/test_top.py` 作为唯一 runner 入口。
6. `hw_flow.py init-project` 仅作为 legacy/simple scaffold 工具保留，不定义通用工作流。

### 阶段 3：仿真（CODE_GEN → SIM_RUNNING → SIM_PASSED 或 SIM_FAILED）

1. **运行环境检查：**
   ```bash
   python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
   ```
   如果依赖缺失 → 报告具体安装命令，进入 BLOCKED 状态。

2. **启动 Simulation Agent** 或直接运行：
   ```bash
   python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project_dir> --timeout 60 --max-retries 1
   ```
   （max-retries=1，因为 Supervisor 循环管理重试。）

3. 读取 `reports/summary.json` 获取结构化结果。

### 阶段 4：失败循环（SIM_FAILED → DEBUG_DONE → CODE_GEN）

这是有界重试循环。Supervisor 管理循环计数器。

1. **启动 Debug Agent**：通过 `Agent` 工具调用，注入：
   - 仿真日志内容
   - 当前 RTL 代码
   - 当前测试平台代码（`tests/*.py`，必须包含 `tests/test_top.py` runner）
   - 已批准的 spec.json

2. Debug Agent 返回结构化诊断：
   ```json
   {
     "category": "assertion|syntax|missing-signal|...",
     "root_cause": "...",
     "fix_target": "rtl|testbench|spec|environment",
     "code_changes": [{"file": "...", "old_snippet": "...", "new_snippet": "..."}]
   }
   ```

3. **Supervisor 应用修复**：使用 Edit 工具（而非 Debug Agent 直接修改）。

4. **重新运行阶段 3**（仿真）。

5. **停止条件：**
   - 仿真通过 → 进入阶段 5
   - `attempt >= max_retries` → 交付失败报告
   - `category == "dependency"` → 立即停止（代码修复无济于事）
   - 同一失败连续出现两次 → 升级给用户

### 阶段 5：报告生成（SIM_PASSED → REPORT_DONE）

1. **启动 Report Agent**：通过 `Agent` 工具调用，注入 spec + RTL + testbench + 仿真结果；Report Agent 只生成设计文档和数据手册。
2. 将 Report Agent 生成的设计文档写入 `docs/design.md`，数据手册写入 `docs/datasheet.md`。
3. **Supervisor 复盘完整流程**：汇总 spec → RTL → testbench → simulation → debug → report 的关键决策、agent 交互摘要、失败历史、修复记录和最终验证结果。
4. **Supervisor 生成流程知识**：写入 `skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<YYYY-MM-DD-HHmm>.md`，内容聚焦“问题 → 根因 → 解决方案 → 可复用原则”。
5. **Supervisor 生成 skill 改进建议**：写入 `skills/build-hw-verify/Improvements/improvement_<taskname>_<YYYY-MM-DD-HHmm>.md`，内容聚焦工作流、agent prompt、schema、脚本或模板中暴露的问题与验收标准。
6. `<taskname>` 使用 `spec.metadata.project_name`；若不存在则使用 `spec.module_name`；再不存在则使用 `hardware_task`。时间戳使用本地时间，格式为 `YYYY-MM-DD-HHmm`。
7. 或者，将 `init-project` 生成的现有文档作为基础，用 Report Agent 的输出进行增强。

### Improvements 归档规则

1. 活跃改进建议保留在 `skills/build-hw-verify/Improvements/improvement_*.md`。
2. 改进完成后，在对应文件中追加完成记录，至少包含完成时间、改动摘要和验证结果。
3. 将文件移动到 `skills/build-hw-verify/Improvements/history/improvement_<taskname>_<created_timestamp>_done_<done_timestamp>.md`。
4. 移动后不要在 `skills/build-hw-verify/Improvements/` 下保留同名活跃文件。

### 阶段 6：交付（DELIVERED）

向用户呈现最终交付物：
- 设计文档（`docs/design.md`）
- RTL 源码（`rtl/*.sv`）
- Cocotb 测试平台（`tests/*.py`，必须包含 `tests/test_top.py`）
- 数据手册（`docs/datasheet.md`）
- 流程知识（`skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<YYYY-MM-DD-HHmm>.md`）
- Skill 改进建议（`skills/build-hw-verify/Improvements/improvement_<taskname>_<YYYY-MM-DD-HHmm>.md`）
- 仿真摘要（测试数量、通过/失败、日志路径）
- 清晰的状态声明

## 状态管理

Supervisor 在整个工作流中跟踪状态。在上下文/工作内存中维护以下信息：

```
user_requirement:  <原始需求>
spec:              <spec.json 内容>
spec_approved:     true/false
rtl_files:         <rtl/*.sv 文件映射>
testbench_code:    <tests/*.py 内容；tests/test_top.py 为唯一 runner>
sim_passed:        true/false/null
sim_category:      <分类>
attempt:           <当前尝试次数>
max_retries:       3
failure_history:   [{attempt, category, fix_applied}, ...]
agent_interactions:<各 agent 输入/输出摘要>
knowledge_path:    <knowledge 文件路径或 null>
improvement_path:  <improvement 文件路径或 null>
```

## JSON Spec

`spec.json` 的参考 Schema。这是所有智能体共享的单一真相源。
正式的 JSON Schema 位于 `schemas/spec.schema.json` —— 用于验证和智能体 Schema 注入。

```json
{
  "module_name": "top",
  "language": "systemverilog",
  "design_type": "combinational",
  "description": "8位无符号组合逻辑乘法器",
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
  "behavior": {
    "summary": "sum continuously equals a times b",
    "corner_cases": ["zero operands", "maximum operands"]
  },
  "test_strategy": {
    "method": "cocotb",
    "layout": "single_file",
    "directed": [
      {"description": "zero operands", "inputs": {"a": 0, "b": 0}, "expected": {"c": 0}},
      {"description": "unit operands", "inputs": {"a": 1, "b": 1}, "expected": {"c": 1}},
      {"description": "maximum operands", "inputs": {"a": 255, "b": 255}, "expected": {"c": 65025}}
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

支持的 `design_type`：
- `combinational`：纯组合逻辑，端口数量不限。
- `sequential`：时序逻辑，通常生成 `rtl/top.sv` 与必要的 package/interface/helper 文件。
- `ip_block`：IP 级模块，按 `submodules` 计划生成多个 `rtl/*.sv` 文件。

操作类型不限制在固定枚举内。对于算术、协议、FIFO、寄存器块、仲裁器、
状态机或自定义数据通路，都保持同一项目布局，并通过 RTL/Testbench Agent
生成 RTL 和验证。

## 命令

从 skill 目录或通过绝对路径运行辅助工具：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec projects/demo1_multiplier/spec.json --out projects/demo1_multiplier --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log projects/demo1_multiplier/reports/attempt_1.log
```

依赖安装命令：

```bash
pip install cocotb
conda install -c conda-forge verilator -y
```

## 失败循环

在编辑前先分类日志。Debug Agent 使用 `hw_flow.py analyze-log` 进行初步
分类，然后进行深度分析：

- `dependency`：安装或激活缺失的工具；不要修改 RTL。
- `syntax` 或 `compile`：修复格式错误的 SystemVerilog、缺失的模块、无效的顶层名称。
- `missing-signal`：对齐 cocotb 测试端口名与 RTL，或更新 RTL 以匹配 spec。
- `assertion`：将期望行为与已批准的 spec 对比，修补 RTL 或测试。
- `timeout`：检查时钟、复位、等待和死锁。
- `no-results`：检查仿真器启动和 cocotb runner 配置。

不要超过 `max_retries`。如果在重试预算用完后仍有失败，交付
最新的分类、日志路径和未解决的假设。

## Agent 启动参考

启动专用智能体时，仅包含相关上下文：

**Spec Agent：**
```
Task: 从以下需求中提取结构化硬件规格：
<user requirement>

输出符合 build-hw-verify spec.json schema 的 JSON 规格。
```

**RTL Agent：**
```
Task: 根据此已批准的 spec 生成可综合 SystemVerilog RTL：
<spec.json 内容>

只输出 `// FILE: rtl/<name>.sv` 文件块。单文件设计可只输出 `rtl/top.sv`；`ip_block` 应按 spec.submodules 输出多文件。
```

**Testbench Agent：**
```
Task: 根据此 spec 和 RTL 生成 cocotb 测试平台。
Spec: <spec.json>
RTL: <rtl/*.sv 内容或摘要>

当 `test_strategy.layout` 缺省或为 `single_file` 时，只输出 `// FILE: tests/test_top.py`。
当 `test_strategy.layout == "multi_file"` 时，可输出多个 `// FILE: tests/*.py` 文件块，
但必须包含 `tests/test_top.py`，且它是唯一 runner 入口。
```

**Simulation Agent：**
```
Task: 运行 <project_dir> 项目的 cocotb/Verilator 仿真。
1. 运行 hw_flow.py doctor --method cocotb --simulator verilator
2. 如果 OK，运行 hw_flow.py simulate
3. 报告结构化结果。
```

**Debug Agent：**
```
Task: 诊断此仿真失败。
Log: <attempt_N.log 内容>
RTL: <rtl/*.sv>
Testbench: <tests/*.py，包含 tests/test_top.py runner>
Spec: <spec.json>

输出结构化诊断 JSON，包含 root_cause、fix_target 和 code_changes。
```

**Report Agent：**
```
Task: 生成设计文档和数据手册。
Spec: <spec.json>
RTL: <rtl/*.sv>
Testbench: <tests/*.py，包含 tests/test_top.py runner>
Simulation: <PASS/FAIL、测试数量、日志路径>

输出 design.md 和 datasheet.md。
```

**Supervisor Report 阶段复盘产物：**
```
Task: Supervisor 在 Report 阶段生成流程 knowledge 和 skill 改进建议。
Inputs:
- Agent interactions: <规格/RTL/Testbench/Simulation/Debug/Report 交互摘要>
- Failure history: <失败分类、根因、修复记录>
- Final verification: <PASS/FAIL、测试数量、日志路径>
- Skill issues observed: <流程中暴露的 agent/schema/script/template 问题>

输出：
- skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<timestamp>.md
- skills/build-hw-verify/Improvements/improvement_<taskname>_<timestamp>.md
```

各智能体详细调用示例：`examples/agent_invocation_examples.md`

## 路由决策表

| 当前状态 | 条件 | 下一状态 | 动作 |
|----------|------|----------|------|
| RECEIVED | — | SPEC_DRAFT | 启动 Spec Agent |
| SPEC_DRAFT | 用户批准 | SPEC_APPROVED | 使用已审阅的 spec.json |
| SPEC_DRAFT | 用户拒绝 | SPEC_DRAFT | 与用户一起修订 spec |
| SPEC_APPROVED | 已批准 spec | CODE_GEN | 启动 RTL Agent，然后 Testbench Agent |
| CODE_GEN | — | SIM_RUNNING | 运行 doctor + simulate |
| SIM_RUNNING | PASS | SIM_PASSED | → REPORT_DONE |
| SIM_RUNNING | FAIL | SIM_FAILED | 启动 Debug Agent |
| SIM_FAILED | attempt < max_retries | CODE_GEN | 应用修复，必要时重新生成 |
| SIM_FAILED | attempt >= max_retries | DELIVERED | 交付失败报告 |
| SIM_FAILED | category=dependency | BLOCKED | 报告依赖问题 |
| REPORT_DONE | — | DELIVERED | 呈现所有交付物（含 knowledge 和 improvement 路径） |

## 交付清单

对每个完成的项目，提供：

- `docs/design.md` 中已批准的设计文档
- `rtl/` 下的 RTL 源码
- `tests/` 下的 Cocotb 验证（`tests/test_top.py` 为唯一 runner）
- `docs/datasheet.md` 中的数据手册
- `skills/build-hw-verify/knowledge_base/` 下的流程知识沉淀
- `skills/build-hw-verify/Improvements/` 下的 skill 改进建议
- `reports/` 下的仿真日志和摘要
- 清晰声明仿真是通过、失败还是因依赖缺失无法运行
