# build-hw-verify Skill 设计文档

## 1. 文档目的

本文档是对 `skills/build-hw-verify` 的逆向工程设计说明。目标是：

1. 只凭本文档即可重新构建一个功能等价的 `build-hw-verify` skill。
2. 用户修改本文档中的设计信息后，Codex 可以据此反向修正 skill 中的 `SKILL.md`、agent YAML、workflow、schema、脚本、模板、测试和文档。
3. 明确当前实现与理想设计之间的差异，避免后续维护时把“已规划能力”误认为“已实现能力”。

本文档描述的是当前仓库内 `skills/build-hw-verify` 的实际结构与行为，逆向来源包括：

- `skills/build-hw-verify/SKILL.md`
- `skills/build-hw-verify/skill.yaml`
- `skills/build-hw-verify/workflow.yaml`
- `skills/build-hw-verify/agents/*.yaml`
- `skills/build-hw-verify/docs/*.md`
- `skills/build-hw-verify/schemas/spec.schema.json`
- `skills/build-hw-verify/scripts/*.py`
- `skills/build-hw-verify/templates/*.j2`
- `skills/build-hw-verify/examples/agent_invocation_examples.md`
- `skills/build-hw-verify/knowledge_base/*.md`
- `skills/build-hw-verify/Improvements/*.md`

## 2. Skill 定位

`build-hw-verify` 是一个 RTL/IP 设计与验证自动化 skill。它把用户的自然语言硬件需求转换为：

- 经用户确认的结构化 `spec.json`
- 一个或多个 SystemVerilog RTL 文件
- cocotb 测试平台，且必须包含 `tests/test_top.py`
- Verilator/cocotb 仿真结果
- 有界失败调试循环
- `docs/design.md`
- `docs/datasheet.md`
- 流程 knowledge 文档
- skill 改进建议文档

触发场景：

- 创建或更新硬件模块、IP block、RTL 代码。
- 生成或修正 cocotb 测试平台。
- 运行 Verilator/cocotb 仿真并根据失败日志调试。
- 生成 SystemVerilog 项目的设计文档、数据手册、验证报告。
- 沉淀一次硬件设计验证流程中的 knowledge 或 skill improvement。

当前主架构：

```text
用户需求
  -> Supervisor
  -> Spec Agent
  -> 用户审批 spec.json
  -> RTL Agent
  -> Testbench Agent
  -> Simulation Agent 或 hw_flow.py simulate
  -> Debug Agent 失败循环
  -> Report Agent
  -> Supervisor 生成 knowledge 和 improvement
  -> 交付
```

核心设计原则：

- `spec.json` 是所有后续阶段的单一真相源。
- 用户必须先审批 `spec.json`，审批前不能生成 RTL 或 testbench。
- 专用 agent 是无状态专家，Supervisor 持有状态和决策权。
- 确定性操作交给 Python 脚本，LLM 只做规格提取、复杂代码生成、调试判断和报告撰写。
- 失败循环必须有重试上限，依赖缺失不能靠修改 RTL 解决。

## 3. 目录结构设计

重建 skill 时应创建如下目录和文件。`__pycache__` 不属于设计产物，不应重建。

```text
skills/build-hw-verify/
├── SKILL.md
├── skill.yaml
├── workflow.yaml
├── agents/
│   ├── spec-agent.yaml
│   ├── rtl-agent.yaml
│   ├── testbench-agent.yaml
│   ├── simulation-agent.yaml
│   ├── debug-agent.yaml
│   ├── report-agent.yaml
│   └── supervisor-agent.yaml
├── docs/
│   ├── ARCHITECTURE.md
│   └── VALIDATION.md
├── examples/
│   └── agent_invocation_examples.md
├── schemas/
│   └── spec.schema.json
├── scripts/
│   ├── hw_flow.py
│   ├── orchestrator.py
│   ├── state.py
│   ├── test_orchestrator.py
│   └── test_state.py
├── templates/
│   ├── rtl_top.sv.j2
│   ├── test_top.py.j2
│   ├── design.md.j2
│   └── datasheet.md.j2
├── knowledge_base/
│   └── knowledge_<taskname>_<YYYY-MM-DD-HHmm>.md
└── Improvements/
    ├── RETROSPECTIVE.md
    ├── skill_improvement_proposal.md
    ├── improvement_<taskname>_<YYYY-MM-DD-HHmm>.md
    └── history/
        └── .gitkeep
```

运行时项目输出位于仓库根目录下的 `projects/<project>/`：

```text
projects/<project>/
├── spec.json
├── rtl/
│   └── *.sv
├── tests/
│   └── test_top.py
├── docs/
│   ├── design.md
│   └── datasheet.md
├── reports/
│   ├── attempt_1.log
│   ├── results.xml
│   └── summary.json
└── sim_build/
```

## 4. 顶层元数据

### 4.1 `SKILL.md` frontmatter

`SKILL.md` 必须使用如下语义：

```yaml
---
name: build-hw-verify
description: 将自然语言硬件需求转化为设计文档、多文件 SystemVerilog 生成、cocotb/Verilator 仿真、有界失败迭代、最终 Markdown 数据手册、流程 knowledge 和 Skill 改进建议交付的 RTL/IP 设计与验证自动化工作流。当 Codex 需要创建或更新硬件模块、IP 块、cocotb 测试、仿真报告、设计文档、知识沉淀或 SystemVerilog 项目的数据手册时使用。
---
```

`description` 是触发 skill 的主要依据，必须覆盖：

- 自然语言硬件需求
- RTL/IP 生成
- SystemVerilog
- cocotb/Verilator
- 失败调试循环
- 设计文档和数据手册
- knowledge 和 skill improvement

### 4.2 `skill.yaml`

`skill.yaml` 是 UI 元数据，结构如下：

```yaml
interface:
  display_name: "Build HW Verify"
  short_description: "Multi-agent RTL design and cocotb verification — Supervisor orchestrates Spec, RTL, Testbench, Simulation, Debug, and Report agents"
  default_prompt: "Use $build-hw-verify to create and verify an RTL design from a natural language requirement. The Supervisor agent will orchestrate specialized sub-agents for each phase."
```

如需修改显示名称、短描述或默认提示，应同步修改本文档、本文件和可能存在的 UI metadata。

## 5. `SKILL.md` 主体设计

`SKILL.md` 应保持为执行手册，而不是完整源码转储。它必须包含：

- 概述和快速安装命令
- 目录结构
- 智能体清单
- Supervisor 状态机
- 阶段 1 到阶段 6 的工作流
- 状态管理字段
- `spec.json` 示例和核心 schema 说明
- 常用命令
- 失败分类与调试规则
- Agent 启动参考
- 路由决策表
- 交付清单

安装命令：

```bash
git clone https://github.com/Sakuralispa/cocotb.git
pip install cocotb
conda install -c conda-forge verilator -y
```

常用命令：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec projects/demo1_multiplier/spec.json --out projects/demo1_multiplier --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log projects/demo1_multiplier/reports/attempt_1.log
```

注意：当前实现中 `init-project` 只对 legacy `simple_op` 生成 RTL/TB/文档。通用 `combinational`、`sequential`、`ip_block` 设计应通过 RTL Agent 和 Testbench Agent 生成文件块。

## 6. 多 Agent 架构

### 6.1 架构模式

采用 `Supervisor + agents-as-tools + workflow graph + deterministic scripts`。

不采用：

- 完全无中心群聊，因为容易循环、成本高、难收敛。
- handoff，因为硬件验证流程需要 Supervisor 持续掌握状态。
- 单 agent，因为规格、RTL、testbench、仿真、调试、报告职责混杂。

### 6.2 角色分工

| 角色 | 文件 | 输入 | 输出 | 权限边界 |
| --- | --- | --- | --- | --- |
| Supervisor | `agents/supervisor-agent.yaml` | 用户需求、状态 JSON、agent 输出 | 状态推进、交付、knowledge、improvement | 不直接写 RTL/TB 逻辑，负责决策和文件应用 |
| Spec Agent | `agents/spec-agent.yaml` | 自然语言需求 | JSON spec | 不生成 RTL |
| RTL Agent | `agents/rtl-agent.yaml` | 已批准 spec | `// FILE: rtl/*.sv` 文件块 | 只输出可综合 SystemVerilog |
| Testbench Agent | `agents/testbench-agent.yaml` | spec + RTL | `// FILE: tests/*.py` 文件块 | 必须包含 `tests/test_top.py` |
| Simulation Agent | `agents/simulation-agent.yaml` | project dir | structured simulation result | 不修改文件，不安装依赖 |
| Debug Agent | `agents/debug-agent.yaml` | log + RTL + TB + spec | structured diagnosis + code_changes | 不直接改文件 |
| Report Agent | `agents/report-agent.yaml` | spec + RTL + TB + sim result | design.md + datasheet.md | 不生成 knowledge/improvement |

### 6.3 Agent 上下文注入原则

每个 agent 只接收自己需要的上下文：

- Spec Agent：用户需求文本。
- RTL Agent：已批准 `spec.json`。
- Testbench Agent：`spec.json` 和 `rtl/*.sv` 内容或摘要。
- Simulation Agent：项目目录。
- Debug Agent：失败日志、RTL、testbench bundle、已批准 spec、failure history。
- Report Agent：spec、RTL、testbench、仿真结果。

Supervisor 的复盘上下文不能注入 Report Agent。knowledge 和 improvement 是 Supervisor 自己生成的产物。

## 7. 工作流状态机

### 7.1 逻辑状态

`workflow.yaml` 中定义的状态：

| 状态 | 含义 |
| --- | --- |
| `RECEIVED` | 用户需求已收到 |
| `SPEC_DRAFT` | Spec Agent 输出 spec，已写入项目，等待用户确认 |
| `SPEC_APPROVED` | 用户已确认 spec |
| `CODE_GEN` | RTL 和 testbench 已生成 |
| `SIM_RUNNING` | 正在执行仿真 |
| `SIM_PASSED` | 仿真通过 |
| `SIM_FAILED` | 仿真失败 |
| `REPORT_DONE` | 文档、knowledge、improvement 已生成 |
| `BLOCKED` | 依赖缺失或无法自动恢复 |
| `DELIVERED` | 最终交付 |

`SKILL.md` 还提到 `CODE_GEN_MULTI`，用于多文件 RTL + testbench 已生成。但当前 `state.py` 的 `WorkflowPhase` 没有 `CODE_GEN_MULTI` 枚举，这是设计与实现的差异。若要正式支持该状态，必须同步修改 `workflow.yaml`、`SKILL.md`、`state.py`、`orchestrator.py` 和测试。

### 7.2 代码中的枚举值

`scripts/state.py` 中的 `WorkflowPhase` 使用小写字符串：

```python
RECEIVED = "received"
SPEC_DRAFT = "spec_draft"
SPEC_APPROVED = "spec_approved"
CODE_GEN = "code_gen"
SIM_RUNNING = "sim_running"
SIM_PASSED = "sim_passed"
SIM_FAILED = "sim_failed"
REPORT_DONE = "report_done"
DELIVERED = "delivered"
BLOCKED = "blocked"
```

终止状态：

- `delivered`
- `blocked`

仿真相关状态：

- `sim_running`
- `sim_passed`
- `sim_failed`

### 7.3 状态转换

核心转换：

```text
RECEIVED
  -> SPEC_DRAFT
  -> SPEC_APPROVED
  -> CODE_GEN
  -> SIM_RUNNING
  -> SIM_PASSED
  -> REPORT_DONE
  -> DELIVERED
```

失败回边：

```text
SIM_FAILED
  -> CODE_GEN       当 Debug Agent 给出 code fix 且 attempt < max_retries
  -> SPEC_DRAFT     当 fix_target == spec，需要用户修正规格
  -> BLOCKED        当 category == dependency
  -> DELIVERED      当 attempt >= max_retries
  -> escalate       当连续两次同类失败
```

`workflow.yaml` 的重试配置：

```yaml
retry_config:
  default_max_retries: 3
  stop_on_categories: [dependency]
  escalate_on_repeat: true
```

## 8. 用户审批门

这是 skill 的关键安全设计。

流程：

1. Spec Agent 输出 JSON spec。
2. Supervisor 将完整 spec 写入 `projects/<project>/spec.json`。
3. 状态保持 `SPEC_DRAFT`，`spec_approved=false`。
4. Supervisor 向用户展示路径和完整内容或完整摘要。
5. 用户明确批准后，才能进入 `SPEC_APPROVED`。
6. 未批准前不能生成 RTL、testbench 或仿真。

重建时必须保证：

- `orchestrator.py advance --to spec_draft --spec-file ...` 会写项目 spec 并保持未批准。
- `orchestrator.py run` 在 `spec_draft` 阶段返回 `waiting`。
- `orchestrator.py advance --to spec_approved` 会加载项目 spec 或指定 spec 文件，并设置 `spec_approved=true`。

## 9. BuildState 数据模型

`scripts/state.py` 是持久化状态的单一实现。

### 9.1 `FailureRecord`

字段：

```python
attempt: int
category: str
detail: str
fix_target: str | None
fix_applied: str | None
```

用于记录每次失败和修复。

### 9.2 `BuildState`

字段：

```python
user_requirement: str
spec: dict | None
spec_approved: bool
rtl_code: str | None
testbench_code: str | None
sim_result: SimResult | dict | None
attempt: int
max_retries: int
failure_history: list[dict]
design_doc: str | None
datasheet: str | None
phase: WorkflowPhase
project_dir: str
```

默认值：

- `attempt = 1`
- `max_retries = 3`
- `phase = received`
- `spec_approved = false`
- `failure_history = []`

派生属性：

- `can_retry`: `attempt < max_retries`
- `is_blocked`: phase 为 `blocked` 或 sim category 为 `dependency`
- `last_failure`: failure_history 最后一项
- `repeated_failure`: 最近两次 failure category 相同

状态方法：

- `advance_to(phase)`
- `record_failure(category, detail, fix_target=None, fix_applied=None)`，追加失败并 `attempt += 1`
- `mark_sim_passed()`
- `mark_sim_failed()`
- `mark_blocked(reason)`
- `mark_delivered()`

序列化方法：

- `to_dict()`
- `from_dict()`
- `to_json()`
- `from_json()`
- `save(path)`
- `load(path)`

`sim_result` 序列化需要把 `Path` 转换为字符串，并兼容 dataclass、dict 和普通对象。

## 10. `spec.json` 数据模型

### 10.1 设计目标

`spec.json` 是所有 agent 共享的单一真相源。它既要描述简单组合逻辑，也要能描述时序逻辑和 IP block。

### 10.2 JSON Schema

`schemas/spec.schema.json` 使用 Draft 2020-12。

顶层必填：

```json
["module_name", "ports"]
```

顶层 `additionalProperties: false`。

核心字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `module_name` | string | SystemVerilog 合法模块名 |
| `language` | enum | 当前 schema 只允许 `systemverilog` |
| `design_type` | enum | `combinational`、`sequential`、`ip_block` |
| `description` | string | 一句话功能描述 |
| `signed` | boolean | 是否有符号运算 |
| `ports` | array | 顶层端口 |
| `operation` | object | 行为类别、表达式、延迟、语义 |
| `behavior` | object | summary、reset、transactions、invariants、corner_cases |
| `clocks` | array | 时钟端口和周期 |
| `resets` | array | reset 极性和同步性 |
| `test_strategy` | object | 验证策略 |
| `interfaces` | array | 协议或 SystemVerilog interface |
| `registers` | array | 寄存器映射 |
| `submodules` | array | 多文件 RTL 输出计划 |
| `fsm` | object | 状态机描述 |
| `parameters` | array | RTL 参数 |
| `metadata` | object | project_name、version、owner |

`ports` item：

```json
{
  "name": "string",
  "direction": "input|output|inout",
  "width": 1,
  "description": "string",
  "role": "clock|reset|data|valid|ready|address|..."
}
```

注意：schema 允许 `inout`，但当前 `hw_flow.py validate_spec()` 只接受 `input` 和 `output`。这是实现差异。

`test_strategy`：

```json
{
  "method": "cocotb|verilog_tb|hybrid",
  "layout": "single_file|multi_file",
  "directed": [],
  "random_seed": 20260520,
  "random_count": 128,
  "coverage": [],
  "assertions": []
}
```

注意：schema 允许 `verilog_tb` 和 `hybrid`，但当前 `hw_flow.py simulate` 只真正实现 cocotb runner 路径。

### 10.3 典型 spec 示例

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
    "summary": "c continuously equals a times b",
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

## 11. Agent 设计规范

每个 agent YAML 必须包含：

```yaml
name: <agent-name>
description: >
  <能力描述>
system_prompt: |
  <完整角色、输入、输出格式、规则>
```

### 11.1 Spec Agent

文件：`agents/spec-agent.yaml`

职责：

- 从自然语言硬件需求提取结构化 `spec.json`。
- 提取模块名、端口、位宽、方向、时钟、复位、协议接口、寄存器、FSM、参数、测试策略。
- 根据需求判断 `design_type`。
- 不确定字段用 TODO 标注，不自行发明功能。

输出：

- 只输出 JSON object。
- 不使用 Markdown code fence。
- `language` 默认为 `systemverilog`。
- `signed` 未提及时默认为 `false`。
- `test_strategy.method` 默认为 `cocotb`。
- 简单设计使用 `layout: single_file`。
- 协议/IP/复杂 FSM 使用 `layout: multi_file`。

`design_type` 规则：

- `combinational`: 纯组合逻辑。
- `sequential`: 时钟逻辑、FSM、计数器、流水线、存储器、reset 行为。
- `ip_block`: 协议块、寄存器映射、多模块、package、interface。

### 11.2 RTL Agent

文件：`agents/rtl-agent.yaml`

职责：

- 根据已批准 `spec.json` 生成可综合 SystemVerilog。
- 支持单文件或多文件。
- 保持 spec 中定义的端口、位宽、顺序和行为。

输出协议：

```text
// FILE: rtl/<file_name>.sv
<complete SystemVerilog source>
// FILE: rtl/<next_file_name>.sv
<complete SystemVerilog source>
```

规则：

- 只输出 `.sv` 文件块，不输出解释文字。
- 使用 SystemVerilog，可使用 `logic`、`always_ff`、`always_comb`、package、interface、struct、enum、SVA。
- 只生成可综合代码。
- 组合逻辑可用 `assign` 或 `always_comb`。
- 有符号设计使用 `logic signed` 和必要的 `$signed()`。
- 输入端口先列，输出端口后列，并匹配 spec 顺序。
- 多 bit 使用 `[WIDTH-1:0]`。
- 模块或 interface 文件顶部包含 `` `timescale 1ns/1ps ``。
- 顶层模块名必须与 `module_name` 精确一致。

### 11.3 Testbench Agent

文件：`agents/testbench-agent.yaml`

职责：

- 根据 spec 和 RTL 生成 cocotb 测试平台。
- 保留真实端口名和接口语义。
- 生成 directed test、random test、reference model、drive/check helpers、runner。

输出协议：

```text
// FILE: tests/test_top.py
<complete Python cocotb test file>
// FILE: tests/models.py
<optional helper module>
```

强制规则：

- 必须包含 `tests/test_top.py`。
- `tests/test_top.py` 必须定义 `test_top_runner()`。
- `tests/test_top.py` 是唯一 runner 入口。
- `layout` 缺省或 `single_file` 时只输出 `tests/test_top.py`。
- `layout == "multi_file"` 时可额外输出 helper。
- runner 优先导入 `cocotb_tools.runner.get_runner`，失败时 fallback 到 `cocotb.runner.get_runner`。
- runner 使用 `get_runner(os.getenv("SIM", "verilator"))`。
- runner 收集 `sorted((project / "rtl").glob("*.sv"))`。
- runner 把 `results.xml` 输出到 `reports/`。
- 每个 cocotb test timeout 为 `1 us`。
- assertion 信息必须包含 observed、expected 和相关输入或 transaction。

### 11.4 Simulation Agent

文件：`agents/simulation-agent.yaml`

职责：

- 检查环境。
- 运行 `hw_flow.py simulate`。
- 读取 `reports/summary.json`。
- 返回结构化仿真结果。

命令：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project_dir> --timeout 60 --max-retries 1
```

输出结构：

```json
{
  "status": "pass|fail|dependency_missing",
  "category": "pass|dependency|syntax|compile|missing-signal|assertion|timeout|no-results|unknown",
  "detail": "one-line description",
  "tests": null,
  "failures": null,
  "log_path": "path/to/attempt_N.log",
  "results_xml": "path/to/results.xml",
  "returncode": 0
}
```

规则：

- 不修改 RTL、testbench 或 spec。
- 不安装依赖，只报告缺失项。
- 优先读取 `reports/summary.json`。

### 11.5 Debug Agent

文件：`agents/debug-agent.yaml`

职责：

- 分析仿真失败。
- 先用 `hw_flow.py analyze-log` 做初步分类。
- 再结合 spec、RTL、testbench 判断根因。
- 输出可应用的修复建议。

输出结构：

```json
{
  "category": "classified category",
  "root_cause": "precise description",
  "fix_target": "rtl|testbench|spec|environment",
  "fix_description": "human-readable explanation",
  "code_changes": [
    {
      "file": "rtl/<name>.sv or tests/<name>.py",
      "old_snippet": "exact code to replace",
      "new_snippet": "replacement code",
      "reason": "why this change fixes the issue"
    }
  ],
  "confidence": "high|medium|low",
  "alternative_hypotheses": []
}
```

分类规则：

- `dependency`: 报告缺少 cocotb、runner、verilator 等，不建议代码修改。
- `syntax` 或 `compile`: 修 SystemVerilog 语法、模块名、顶层等。
- `missing-signal`: 对齐 spec、RTL、testbench 中的端口名。
- `assertion`: 同时检查 RTL 和 Python reference model。
- `timeout`: 检查 clock、reset、等待条件、死锁。
- `no-results`: 检查 runner 和仿真器启动。

### 11.6 Report Agent

文件：`agents/report-agent.yaml`

职责：

- 生成 `docs/design.md`。
- 生成 `docs/datasheet.md`。
- 给最终响应提供仿真摘要。

不负责：

- 不生成 knowledge。
- 不生成 skill improvement。
- 不修改 RTL 或 testbench。

`design.md` 内容：

- Summary
- Interface
- Behavior
- Verification Strategy
- Simulation Results
- Acceptance Criteria

`datasheet.md` 内容：

- Identification
- Features
- Port Summary
- Functional Description
- Timing
- Verification

### 11.7 Supervisor Agent

文件：`agents/supervisor-agent.yaml`

职责：

- 调用 `orchestrator.py`。
- 根据 `orchestrator.py run` 输出决定调用哪个 specialist agent。
- 将 agent 输出反馈给 orchestrator。
- 维护用户审批 gate。
- 应用 Debug Agent 的 code changes。
- 在 Report 阶段写 knowledge 和 improvement。
- 最终交付所有产物路径和状态。

关键命令：

```bash
python3 skills/build-hw-verify/scripts/orchestrator.py init -r "..." -p <project_dir> -o state.json
python3 skills/build-hw-verify/scripts/orchestrator.py run -s state.json
python3 skills/build-hw-verify/scripts/orchestrator.py advance -s state.json --to spec_draft --spec-file spec.json
python3 skills/build-hw-verify/scripts/orchestrator.py advance -s state.json --to spec_approved
python3 skills/build-hw-verify/scripts/orchestrator.py write-agent-output -p <project_dir> -i <agent_output.txt> --force
python3 skills/build-hw-verify/scripts/orchestrator.py advance -s state.json --to code_gen
python3 skills/build-hw-verify/scripts/orchestrator.py apply-fix -s state.json --fix '<json>'
python3 skills/build-hw-verify/scripts/orchestrator.py status -s state.json
```

## 12. `orchestrator.py` 设计

### 12.1 职责

`orchestrator.py` 是 AI Supervisor 和确定性工具层之间的桥梁：

1. 加载和保存 `BuildState`。
2. 执行无需 AI 判断的步骤。
3. 在需要 AI 的阶段返回 prompt package。
4. 解析 agent 文件块并写入项目目录。
5. 应用 Debug Agent 的 snippet patch。
6. 驱动仿真并根据结果更新状态。

### 12.2 CLI 子命令

| 命令 | 作用 |
| --- | --- |
| `init` | 创建 state JSON 和 project dir |
| `run` | 执行确定性步骤直到 AI gate 或终止 |
| `advance` | 手动推进状态 |
| `apply-fix` | 应用 Debug Agent `code_changes` 并重新仿真 |
| `status` | 输出状态摘要 |
| `write-agent-output` | 解析 `// FILE:` 文件块并写入项目 |

### 12.3 `run()` 行为

```text
received
  -> 返回 spawn_agent: Spec Agent

spec_draft
  -> 写 spec.json
  -> 返回 waiting，要求用户审批

spec_approved
  -> 写 spec.json
  -> 返回 spawn_agent: RTL Agent + Testbench Agent

code_gen
  -> 调用 hw_flow.py simulate --max-retries 1
  -> 根据 summary 更新 sim_passed / sim_failed / blocked

sim_passed
  -> 如果 docs/design.md 和 docs/datasheet.md 已存在，则进入 report_done
  -> 否则返回 spawn_agent: Report Agent

sim_failed
  -> dependency: blocked
  -> attempt 用尽: delivered
  -> 重复失败: escalate
  -> 否则返回 spawn_agent: Debug Agent

report_done
  -> delivered
```

### 12.4 文件块协议

文件块正则：

```python
FILE_BLOCK_RE = r"(?m)^// FILE:\s*(?P<path>[A-Za-z0-9_./-]+\.(?:sv|py|md))\s*$"
```

允许目录：

```python
ALLOWED_AGENT_DIRS = ("rtl", "tests", "tb", "docs")
```

校验规则：

- 路径不能是绝对路径。
- 路径不能包含 `..`。
- 顶层目录必须是 `rtl`、`tests`、`tb` 或 `docs`。
- `rtl/*` 必须是 `.sv`。
- `tests/*` 和 `tb/*` 必须是 `.py`。
- `docs/*` 必须是 `.md`。
- 如果输出了 `tests/*.py`，必须包含 `tests/test_top.py`。
- `tests/test_top.py` 必须包含 `def test_top_runner`。
- 重复文件块报错。
- 默认不覆盖现有文件，除非 `--force`。

注意：当前 `tb/*` 也被限制为 `.py`，这与部分 improvement 中提到的 Verilog TB 设想不一致。若正式支持 Verilog TB，需要放宽此规则。

### 12.5 `apply_fix()`

输入为 Debug Agent JSON：

```json
{
  "category": "syntax",
  "root_cause": "missing semicolon",
  "fix_target": "rtl",
  "code_changes": [
    {
      "file": "rtl/top.sv",
      "old_snippet": "assign c = a + b",
      "new_snippet": "assign c = a + b;"
    }
  ]
}
```

行为：

- 对每个 change，在 project dir 下寻找目标文件。
- 只替换第一个匹配的 `old_snippet`。
- 找不到文件或 snippet 时打印 warning。
- 至少应用一个 change，否则返回 error。
- 调用 `BuildState.record_failure()` 记录本次修复。
- 状态回到 `code_gen`。
- 自动再次 `run()`，即重新仿真。

## 13. `hw_flow.py` 设计

### 13.1 职责

`hw_flow.py` 提供确定性工程工具：

- 环境检查。
- legacy/simple scaffold 生成。
- cocotb/Verilator 仿真。
- results.xml 解析。
- 日志分类。
- BuildState 初始化和展示。

### 13.2 常量和 dataclass

支持的 legacy simple operations：

```python
SUPPORTED_OPS = {
    "add": "+",
    "sub": "-",
    "mul": "*",
    "and": "&",
    "or": "|",
    "xor": "^",
}
```

依赖提示：

```python
DEPENDENCY_HINTS = [
    "pip install cocotb",
    "conda install -c conda-forge verilator -y",
]
```

数据类：

```python
EnvCheck(name: str, ok: bool, detail: str)
LogAnalysis(category: str, detail: str)
SimResult(passed: bool, category: str, detail: str, tests: int|None,
          failures: int|None, log_path: Path, results_xml: Path, returncode: int)
CompletedRun(returncode: int, timed_out: bool)
```

### 13.3 `doctor`

命令：

```bash
hw_flow.py doctor --method cocotb --simulator verilator
```

检查项：

- Python executable 和版本。
- `import cocotb`。
- `import cocotb_tools.runner`，失败时尝试 `import cocotb.runner`。
- 当 method 为 `cocotb` 或 `hybrid` 时，用 `shutil.which(simulator)` 检查 simulator。

输出格式：

```text
Environment check:
  [OK] python: ...
  [OK] cocotb: ...
  [OK] cocotb runner: ...
  [OK] verilator: ...
```

任一失败时追加安装提示并返回非零。

### 13.4 `init-project`

命令：

```bash
hw_flow.py init-project --spec <spec.json> --out <project> [--type simple_op] [--force]
```

行为：

- 读取 JSON spec。
- 可用 `--type` 覆盖 `spec.design_type`。
- 调用 `validate_spec()`。
- 创建目录：`rtl`、`tests`、`tb`、`docs`、`reports`。
- 调用 `render_project()`。
- 写入生成文件和规范化后的 `spec.json`。

当前重要限制：

- `render_project()` 只有当 `design_type == "simple_op"` 时返回文件。
- 对 `combinational`、`sequential`、`ip_block` 返回空 dict。
- 因此 `init-project` 对通用设计只创建目录和 `spec.json`，不会生成 RTL/TB/文档。

`validate_spec()` 当前限制：

- `module_name` 必须匹配 `[A-Za-z_][A-Za-z0-9_]*`。
- `language` 必须是 `systemverilog`。
- `design_type` 可以是 `combinational`、`sequential`、`ip_block`、legacy `simple_op`。
- 每个 port 必须有 `name`、`direction`、`width`。
- `direction` 当前只接受 `input` 和 `output`。
- `simple_op` 必须正好两个 input 和一个 output。
- `simple_op.operation.kind` 必须属于 `SUPPORTED_OPS`。

### 13.5 `simulate`

命令：

```bash
hw_flow.py simulate --project <project> --timeout 60 --max-retries 3 --simulator verilator
```

可选：

```bash
--state <state.json>
--save-state <state.json>
```

行为：

1. 校验 `timeout >= 1`、`max_retries >= 1`。
2. 如提供 state，则加载 `BuildState`。
3. 创建 `reports/`。
4. 运行 `check_environment()`。
5. 依赖缺失时：
   - 写 `reports/attempt_1.log`。
   - 写 `reports/summary.json`。
   - 返回 code 2。
   - 若有 state，则 `mark_blocked()`。
6. 检查 `tests/test_top.py` 是否存在，否则退出。
7. 对每个 attempt：
   - 删除旧 `results.xml`。
   - 执行 `python tests/test_top.py`，cwd 为 project dir。
   - stdout/stderr 写 `reports/attempt_N.log`。
   - 超时则 returncode 为 124。
   - 解析 `reports/results.xml`。
   - 用 `analyze_text()` 分类日志。
   - 成功条件：returncode 0，tests 存在且大于 0，failures 为 0。
   - 写 `SimResult`。
8. 成功时写 summary，更新 state 为 `sim_passed`，返回 0。
9. 失败时写 summary，若有 state 则记录失败或 blocked，返回 1。

### 13.6 results.xml 解析

优先使用 cocotb runner API：

- `cocotb_tools.runner.get_results`
- fallback `cocotb.runner.get_results`

失败时手动 XML 解析：

- 汇总 `<testsuite tests="">`
- 汇总 `<testsuite failures="">` 和 `<testsuite errors="">`
- 若 tests 为 0，则统计 `<testcase>`，含 `<failure>` 或 `<error>` 的记为失败。

### 13.7 日志分类

`analyze_text()` 分类顺序：

1. `dependency`
2. `syntax`
3. `missing-signal`
4. `timeout`
5. `no-results`
6. `assertion`
7. `compile`
8. `pass`
9. `unknown`

关键模式：

- dependency：`ModuleNotFoundError: No module named 'cocotb'`、`not found in PATH`、找不到 `verilator` 等。
- syntax：`syntax error`、`malformed statement`、`invalid module item`。
- missing-signal：`Unable to find.*handle`、`has no attribute`、`No such object`。
- timeout：`TIMEOUT`、`TimeoutExpired`、`SimTimeoutError`。
- no-results：未产生 results.xml 或仿真异常终止。
- assertion：`AssertionError`、`Failed N of M tests`、`FAIL` 标记。
- compile：Verilator、elaboration、module error。

### 13.8 `state` 子命令

```bash
hw_flow.py state init --requirement "..." --max-retries 3 --out state.json
hw_flow.py state show --state state.json
```

`state show` 输出 phase、requirement、spec_approved、has_rtl、has_testbench、attempt、can_retry、failures、is_terminal、project_dir、sim_passed、sim_category、failure history。

## 14. 模板设计

模板使用 Jinja2；如果 Jinja2 不可用或渲染失败，`hw_flow.py` 使用内置 fallback 字符串。

### 14.1 `rtl_top.sv.j2`

适用范围：

- legacy `simple_op`
- 两输入、一输出、单组合 assign

变量：

- `module_name`
- `ports`
- `assign_expr`

输出结构：

```systemverilog
`timescale 1ns/1ps

module <module_name> (
    <port lines>
);

    assign <assign_expr>;

endmodule
```

### 14.2 `test_top.py.j2`

适用范围：

- legacy `simple_op`
- 两输入、一输出
- add/sub/mul/and/or/xor

变量：

- `module`
- `input_a`
- `input_b`
- `output`
- `a_width`
- `b_width`
- `out_width`
- `signed`
- `operation`
- `directed_cases`
- `random_seed`
- `random_count`

必须包含：

- `MODULE`
- `INPUT_A`
- `INPUT_B`
- `OUTPUT`
- width 常量
- `_mask()`
- `_as_signed()`
- `_expected()`
- `_drive_and_check()`
- `test_directed_cases`
- `test_random_cases`
- `test_top_runner()`
- `if __name__ == "__main__": test_top_runner()`

### 14.3 `design.md.j2`

变量：

- `project_name`
- `description`
- `port_table`
- `module_name`
- `language`
- `signed`
- `op_expression`
- `latency`
- `directed_count`
- `random_count`
- `random_seed`

章节：

- Summary
- Interface
- Behavior
- Verification Strategy
- Acceptance Criteria

### 14.4 `datasheet.md.j2`

变量：

- `project_name`
- `module_name`
- `version`
- `owner`
- `hdl`
- `op_expression`
- `signed`
- `port_table`
- `input_a`
- `input_b`
- `output_name`
- `op_label`

章节：

- Identification
- Features
- Port Summary
- Functional Description
- Timing
- Verification

## 15. 文档资源设计

### 15.1 `docs/ARCHITECTURE.md`

用途：

- 解释为什么采用 Supervisor + agents-as-tools + workflow graph。
- 说明不采用无中心群聊、handoff、单 agent 的原因。
- 描述整体架构图。
- 逐个解释 agent 职责。
- 给出 workflow 图。
- 描述 BuildState 概念。
- 对比单 agent 与多 agent。

重建时必须包含：

- 架构选型表。
- User -> Supervisor -> Specialized Agents -> deterministic tool layer 图。
- 每个 agent 的输入、输出、职责、边界。
- Supervisor Report 复盘产物说明。

### 15.2 `docs/VALIDATION.md`

用途：

- 将本 skill 设计映射到 multi-agent 建议。
- 验证架构、调用方式、三要素、伪代码流程、设计原则。
- 记录未采用模式及理由。

重建时可作为设计一致性说明，不参与运行。

### 15.3 `examples/agent_invocation_examples.md`

用途：

- 为每个 agent 提供手动调用示例。
- 展示 Spec、RTL、Testbench、Simulation、Debug、Report、Supervisor retrospective 的输入模板。

重建时应覆盖：

- Spec Agent 自然语言转 JSON。
- RTL Agent `// FILE: rtl/*.sv`。
- Testbench Agent `// FILE: tests/test_top.py`。
- Simulation Agent doctor + simulate。
- Debug Agent 结构化 JSON。
- Report Agent 两份文档。
- Supervisor knowledge + improvement。

## 16. Knowledge 与 Improvements 设计

### 16.1 Knowledge 文件

路径：

```text
skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<YYYY-MM-DD-HHmm>.md
```

`<taskname>` 选择规则：

1. `spec.metadata.project_name`
2. `spec.module_name`
3. `hardware_task`

建议结构：

```markdown
# Knowledge: <taskname>

## Problem

## Root Cause / Design Tensions

## Solution

## Reusable Principles
```

内容必须来自真实流程，不应编造未发生的失败或修复。

### 16.2 Improvement 文件

路径：

```text
skills/build-hw-verify/Improvements/improvement_<taskname>_<YYYY-MM-DD-HHmm>.md
```

建议结构：

```markdown
# Skill Improvement: <taskname>

## Observation

## Proposed Changes

## Acceptance Criteria
```

或带 frontmatter：

```yaml
---
name: improvement-<taskname>
description: <一句话说明>
metadata:
  type: reference
  project: <taskname>
  date: <YYYY-MM-DD>
  status: proposed
---
```

### 16.3 Improvement 归档规则

活跃改进建议保留在：

```text
skills/build-hw-verify/Improvements/improvement_*.md
```

完成后：

1. 在原文件追加完成记录，至少包含完成时间、改动摘要、验证结果。
2. 移动到：

```text
skills/build-hw-verify/Improvements/history/improvement_<taskname>_<created_timestamp>_done_<done_timestamp>.md
```

3. 不在 `Improvements/` 根目录保留同名活跃文件。

## 17. 回归测试设计

### 17.1 `scripts/test_state.py`

覆盖：

- `WorkflowPhase.is_terminal`
- `WorkflowPhase.is_simulation`
- `FailureRecord` 创建和 round trip
- `BuildState` 默认值
- `record_failure()` 递增 attempt
- retry budget
- repeated failure 检测
- phase transition 方法
- JSON round trip

运行：

```bash
python3 skills/build-hw-verify/scripts/test_state.py
```

### 17.2 `scripts/test_orchestrator.py`

覆盖：

- `init` 创建 state 和 project。
- `advance_to spec_draft` 写 review spec，且未审批。
- `advance_to spec_approved` 可复用项目 draft spec。
- 非法 phase 报错。
- `run` 在 `received` 返回 Spec Agent gate。
- `run` 在 `spec_draft` 返回 waiting。
- `run` 在 `spec_approved` 返回 RTL + Testbench Agent gate。
- retry exhaustion 进入 delivered。
- repeated failure 返回 escalate。
- `apply_fix` patch 文件并记录失败。
- `parse_file_blocks` 支持多文件 RTL。
- `write_agent_file_blocks` 支持多文件 testbench。
- 缺失 `tests/test_top.py` 报错。
- 缺失 `test_top_runner()` 报错。
- `advance_to code_gen` 加载 RTL 和 testbench bundle。
- `status` 返回摘要。

运行：

```bash
python3 skills/build-hw-verify/scripts/test_orchestrator.py
```

### 17.3 手工 smoke test

最小 smoke test：

1. 创建 simple_op spec。
2. 运行 `hw_flow.py init-project --type simple_op --force`。
3. 运行 `hw_flow.py doctor`。
4. 运行 `hw_flow.py simulate --max-retries 1`。
5. 检查 `reports/summary.json`。

通用 agent-generated 路径 smoke test：

1. `orchestrator.py init`。
2. `orchestrator.py run` 返回 Spec Agent gate。
3. 写 spec。
4. `advance --to spec_draft`。
5. 用户审批。
6. `advance --to spec_approved`。
7. `run` 返回 RTL + Testbench gate。
8. 准备 agent 输出文件块。
9. `write-agent-output`。
10. `advance --to code_gen`。
11. `run` 执行仿真。

## 18. 当前实现边界和设计债务

这些差异必须在重建和后续修改时显式处理。

### 18.1 `combinational` 与 `simple_op`

文档和 schema 把 `combinational` 作为一等设计类型，但 `hw_flow.py render_project()` 只为 `design_type == "simple_op"` 生成模板化工程。

影响：

- `init-project` 对 `combinational` 不生成 RTL/TB/docs。
- 简单乘法器如果使用 `combinational`，需要走 agent-generated 路径，或用 `--type simple_op` 覆盖。

改进方向：

- 让 `render_project()` 对“二输入一输出且 operation.kind 属于 SUPPORTED_OPS”的 `combinational` 也生成工程。
- 保留 `simple_op` 作为向后兼容 alias。

### 18.2 `CODE_GEN_MULTI`

`SKILL.md` 提到了 `CODE_GEN_MULTI`，但 `state.py` 和 `orchestrator.py` 没有实现该状态。

改进方向：

- 若需要单独表达多文件生成状态，新增 enum、workflow 状态、run handler、测试。
- 若不需要单独状态，从 `SKILL.md` 删除或改成 `CODE_GEN` 的一种布局。

### 18.3 Verilog TB 支持

schema 和 Improvements 中提到 `verilog_tb`、Icarus、`tb/Makefile`，但当前 `hw_flow.py simulate` 只执行 `tests/test_top.py` cocotb runner。

改进方向：

- `doctor --method verilog_tb` 检查 `iverilog` 和 `vvp`。
- `simulate` 根据 `spec.test_strategy.method` 或项目文件选择 cocotb/verilog_tb。
- `orchestrator.py` 放宽 `tb/*.v`、`tb/Makefile` 文件块规则。
- 增加 Verilog TB 结果解析。

### 18.4 `language: verilog`

部分历史改进建议希望支持 Verilog-2001，但当前 schema 只允许 `systemverilog`，`validate_spec()` 也要求 `systemverilog`。

### 18.5 `inout` 端口

schema 允许 `inout`，但 `hw_flow.py validate_spec()` 不允许。IP 级 SPI 等场景可能需要补齐。

### 18.6 Failure history 记录路径

`hw_flow.py simulate --state --save-state` 会记录仿真失败；但 `orchestrator.py _step_simulate()` 当前直接调用 `hw_flow.py simulate` 时不传 state，只从 summary 构造 sim result，并 `mark_sim_failed()`，不调用 `record_failure()`。因此 repeated failure escalation 依赖 `apply_fix()` 记录的历史，可能不完整。

改进方向：

- 让 orchestrator 调用 simulate 时传入 `--state` 和 `--save-state`。
- 或在 `_step_simulate()` 中对失败结果调用 `record_failure()`，并避免和 `apply_fix()` 重复计数。

## 19. 设计文档到 skill 的同步映射

当用户修改本文档时，应按下表更新 skill：

| 修改内容 | 应同步文件 |
| --- | --- |
| Skill 名称、触发描述 | `SKILL.md` frontmatter、`skill.yaml` |
| 总体流程、阶段说明 | `SKILL.md`、`workflow.yaml`、`agents/supervisor-agent.yaml` |
| 新增或删除 workflow 状态 | `workflow.yaml`、`scripts/state.py`、`scripts/orchestrator.py`、`scripts/test_state.py`、`scripts/test_orchestrator.py` |
| Spec 字段 | `schemas/spec.schema.json`、`agents/spec-agent.yaml`、`SKILL.md` JSON Spec、`hw_flow.py validate_spec()` |
| RTL 输出协议 | `agents/rtl-agent.yaml`、`scripts/orchestrator.py` 文件块解析、测试 |
| Testbench 输出协议 | `agents/testbench-agent.yaml`、`scripts/orchestrator.py validate_testbench_file_set()`、测试 |
| 新仿真方法 | `schemas/spec.schema.json`、`agents/testbench-agent.yaml`、`agents/simulation-agent.yaml`、`hw_flow.py doctor/simulate`、模板、测试 |
| Debug 分类 | `agents/debug-agent.yaml`、`hw_flow.py analyze_text()`、`SKILL.md` 失败循环 |
| Report 内容 | `agents/report-agent.yaml`、`templates/design.md.j2`、`templates/datasheet.md.j2`、`SKILL.md` 交付清单 |
| Knowledge 格式 | `SKILL.md`、`agents/supervisor-agent.yaml`、示例和历史文件 |
| Improvement 归档规则 | `SKILL.md`、`agents/supervisor-agent.yaml`、`Improvements/` |
| CLI 行为 | `scripts/hw_flow.py`、`scripts/orchestrator.py`、`SKILL.md` 命令区、测试 |
| 模板变量 | `templates/*.j2`、`hw_flow.py render_*()`、测试 |

## 20. 重建实施顺序

从零重建 skill 时，按以下顺序最稳妥：

1. 创建目录结构。
2. 写 `SKILL.md` frontmatter 和主体流程。
3. 写 `skill.yaml`。
4. 写 `workflow.yaml`。
5. 写 `schemas/spec.schema.json`。
6. 写 7 个 agent YAML。
7. 写 `scripts/state.py` 和 `scripts/test_state.py`。
8. 写 `scripts/hw_flow.py` 和模板。
9. 写 `scripts/orchestrator.py` 和 `scripts/test_orchestrator.py`。
10. 写 `docs/ARCHITECTURE.md` 和 `docs/VALIDATION.md`。
11. 写 `examples/agent_invocation_examples.md`。
12. 创建 `knowledge_base/` 和 `Improvements/history/`。
13. 运行回归测试。
14. 运行 simple_op smoke test。

## 21. 最小验收标准

重建后的 skill 至少应满足：

- `SKILL.md` 可触发硬件设计验证任务。
- `python3 skills/build-hw-verify/scripts/test_state.py` 通过。
- `python3 skills/build-hw-verify/scripts/test_orchestrator.py` 通过。
- `orchestrator.py init/run/advance/status/write-agent-output/apply-fix` 可用。
- `hw_flow.py doctor` 能正确报告 cocotb/verilator 环境。
- `hw_flow.py analyze-log` 能分类常见失败。
- `write-agent-output` 能安全拆分多文件 RTL 和 testbench。
- `tests/test_top.py` runner 缺失时明确报错。
- 用户审批 spec 之前不会生成 RTL/TB。
- 仿真通过后能交付 design.md、datasheet.md、summary.json、knowledge、improvement 路径。

## 22. 建议的后续改进路线

优先级建议：

1. P0：统一 `combinational` 与 legacy `simple_op`，让简单组合逻辑不需要 `--type simple_op`。
2. P0：修复 `orchestrator.py _step_simulate()` 的 failure_history 记录。
3. P1：正式实现 `verilog_tb`，包括 `iverilog/vvp` doctor、simulate、summary、文件块规则和模板。
4. P1：决定 `CODE_GEN_MULTI` 是新增真实状态还是从文档移除。
5. P2：让 schema、Spec Agent、validate_spec 对 `inout` 和 `language: verilog` 保持一致。
6. P2：增加 per-agent run log，记录每个 agent 的输入摘要、输出摘要、产物路径和时间戳。
7. P3：为 IP block 增加专用 cocotb 模板，例如 APB helper、register model、interrupt-safe waiting。

