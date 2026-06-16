# cocotb 项目架构文档

> 版本: 1.0 | 日期: 2026-06-12 | 仓库: <https://github.com/Sakuralispa/cocotb>

## 1. 项目概述

cocotb 是一个**多智能体 RTL 设计与验证自动化平台**，将自然语言硬件需求转化为经过仿真验证的 SystemVerilog RTL、cocotb 测试平台、设计文档、数据手册、流程 knowledge 和 Skill 改进建议。

核心价值：用户输入自然语言硬件需求 → 系统自动完成规格提取、RTL 生成、测试平台编写、仿真执行、失败调试、文档输出。

## 2. 目录总览

```
cocotb/
├── CLAUDE.md                              # Claude Code 项目指令（全局角色定义）
├── README.md                              # 项目入口文档，面向用户
├── .gitignore                             # Git 忽略规则
├── task.md                                # 任务分配文件（CLAUDE.md 引用）
│
├── documents/                             # 额外参考文档
│   ├── ARCHITECTURE.md                     # 【本文档】项目架构说明
│   └── gitlab-guide.md                     # GitLab 使用指南
│
├── projects/                              # 设计项目（输入/输出）
│   ├── demo1_multiplier/                   # 【完整示例】8位乘法器
│   │   ├── spec.json                       #   结构化硬件规格
│   │   ├── rtl/top.sv                      #   生成的 SystemVerilog RTL
│   │   ├── tests/test_top.py               #   生成的 cocotb 测试平台
│   │   ├── docs/design.md                  #   设计文档
│   │   ├── docs/datasheet.md               #   数据手册
│   │   ├── reports/                        #   仿真报告（日志+结果）
│   │   └── sim_build/                      #   仿真构建产物
│   ├── demo2_mac_matrix/                   # 乘加矩阵（仅 sim_build）
│   ├── demo3_uart/                         # UART 控制器（仅 sim_build）
│   ├── demo4_sram/                         # SRAM 控制器（仅 sim_build）
│   └── demo5_sparse_mmult/                 # 稀疏矩阵乘法器（仅 sim_build）
│
└── skills/                                 # Skill 源码和改进建议
    └── build-hw-verify/                    # 核心 Skill：多智能体硬件验证
        ├── SKILL.md                         #   Skill 入口：编排指南与路由表
        ├── skill.yaml                       #   Skill 元数据（名称、描述、默认提示词）
        ├── workflow.yaml                    #   形式化状态机定义（8状态 + 回边）
        ├── docs/                            #   深度文档
        │   ├── ARCHITECTURE.md              #     多 Agent 协作架构设计
        │   └── VALIDATION.md                #     设计验证（对照 ChatGPT 讨论）
        ├── knowledge_base/                  #   Supervisor Report 阶段流程 knowledge
        ├── Improvements/                    #   Supervisor Report 阶段 Skill 改进建议
        │   └── history/                     #     已完成改进建议归档
        ├── agents/                          #   专家智能体定义（7个 YAML）
        │   ├── supervisor-agent.yaml        #     主控协调器
        │   ├── spec-agent.yaml              #     需求 → 结构化规格
        │   ├── rtl-agent.yaml               #     规格 → SystemVerilog RTL
        │   ├── testbench-agent.yaml         #     规格+RTL → cocotb 测试
        │   ├── simulation-agent.yaml        #     执行仿真 + 报告结果
        │   ├── debug-agent.yaml             #     失败分析 + 修复建议
        │   └── report-agent.yaml            #     生成设计文档 + 数据手册
        ├── schemas/                         #   结构化数据 Schema
        │   └── spec.schema.json             #     spec.json 的 JSON Schema 定义
        ├── templates/                       #   Jinja2 代码生成模板
        │   ├── rtl_top.sv.j2                #     SystemVerilog RTL 模板
        │   ├── test_top.py.j2               #     cocotb 测试平台模板
        │   ├── design.md.j2                 #     设计文档模板
        │   └── datasheet.md.j2              #     数据手册模板
        ├── examples/                        #   使用示例
        │   ├── workflow_script_example.js   #     完整 Workflow 脚本示例
        │   └── agent_invocation_examples.md #     各 Agent 独立调用示例
        └── scripts/                         #   确定性工具层（Python）
            ├── hw_flow.py                   #     核心工具：环境检查、项目生成、仿真、日志分析
            ├── state.py                     #     状态管理：BuildState 数据模型
            ├── orchestrator.py              #     工作流引擎：确定性步骤 + AI 门控
            ├── test_state.py                #     state.py 的单元测试
            └── test_orchestrator.py         #     orchestrator.py 的单元测试
```

## 3. 分层架构

系统分为四个核心层次：

```
┌─────────────────────────────────────────────────────────────────┐
│                    用户界面层 (User Interface)                     │
│  README.md  │  CLAUDE.md  │  task.md                              │
├─────────────────────────────────────────────────────────────────┤
│                    智能体编排层 (Agent Orchestration)              │
│  SKILL.md (编排手册)                                              │
│  skill.yaml (元数据)  workflow.yaml (状态机)                      │
│  agents/*.yaml (7个专家智能体定义)                                 │
│  schemas/spec.schema.json (数据规范)                              │
│  examples/ (使用示例)  docs/ (深度文档)                           │
├─────────────────────────────────────────────────────────────────┤
│                    确定性执行层 (Deterministic Engine)              │
│  orchestrator.py (工作流引擎)  hw_flow.py (工具核心)               │
│  state.py (状态管理)  templates/*.j2 (代码生成模板)                │
├─────────────────────────────────────────────────────────────────┤
│                    项目输出层 (Project Artifacts)                  │
│  projects/demo*/  (spec.json → RTL → testbench → docs → reports) │
│  skills/build-hw-verify/knowledge_base/ (流程 knowledge)           │
│  skills/build-hw-verify/Improvements/ (Skill 改进建议与归档)       │
└─────────────────────────────────────────────────────────────────┘
```

## 4. 各文件详细说明

### 4.1 根目录文件

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `CLAUDE.md` | 定义 Claude Code 在此项目中的角色（Skill 设计师）和交互方式。规定不自动读取 `task.md`，需用户明确发送；任务完成后归档到 `TASK-history/` | Claude Code 运行时自动加载 | `task.md`（概念引用） |
| `README.md` | 项目入口文档，面向用户。包含架构图、快速开始、项目结构、Skill 组件说明、多智能体模型、触发条件 | 用户、GitHub 页面 | `CLAUDE.md`, `SKILL.md`, `hw_flow.py`, `demo1_multiplier/` |
| `.gitignore` | Git 忽略规则：排除 `.agents/`, `.codex/`, `__pycache__/`, `sim_build/`, IDE 配置 | Git | — |
| `task.md` | 任务分配文件。包含当前任务列表，每条任务有状态和优先级。当前记录 TASK-001（重构目录结构） | `CLAUDE.md`（概念引用） | `skills/build-hw-verify/` |

### 4.2 文档目录 (`documents/`)

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `ARCHITECTURE.md` | **本文档**：描述整个项目的文件架构、分层设计和内在引用关系 | `README.md` | 整个项目 |
| `gitlab-guide.md` | GitLab 使用指南，涵盖 SSH 配置、分支策略、MR 工作流、CI/CD 等 | — | — |

### 4.3 改进建议目录 (`skills/build-hw-verify/Improvements/`)

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `improvement_<taskname>_<timestamp>.md` | Report 阶段由 Supervisor 生成的活跃 Skill 改进建议，状态默认为 `proposed` | Supervisor | `SKILL.md`, `workflow.yaml`, `supervisor-agent.yaml` |
| `history/improvement_<taskname>_<created_timestamp>_done_<done_timestamp>.md` | 已完成改进建议归档；移动前需在文件内追加完成记录 | Skill 维护者 | 对应完成改动与验证结果 |

### 4.4 Skill 核心目录 (`skills/build-hw-verify/`)

#### 4.4.1 根级文件

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `SKILL.md` | **Skill 入口**：定义智能体清单、状态机工作流（6个阶段）、路由决策表、Agent 启动协议、JSON Spec 参考、命令参考、失败循环处理 | Claude Code Skill 系统（自动加载）、`README.md` | `docs/ARCHITECTURE.md`, `workflow.yaml`, `agents/*.yaml`, `schemas/spec.schema.json`, `scripts/hw_flow.py`, `examples/`, `templates/` |
| `skill.yaml` | Skill 元数据：display_name、short_description、default_prompt。声明多 Agent 协作模式为 agents-as-tools | Claude Code Skill 系统 | `docs/ARCHITECTURE.md`, `workflow.yaml` |
| `workflow.yaml` | **形式化状态机**：定义 8 个状态（RECEIVED→SPEC_DRAFT→SPEC_APPROVED→CODE_GEN→SIM_RUNNING→SIM_PASSED/SIM_FAILED→REPORT_DONE→DELIVERED/BLOCKED）、转换触发器、回边、重试配置 | `SKILL.md`, `docs/ARCHITECTURE.md`, `state.py` | `SKILL.md`（状态机定义被引用） |

#### 4.4.2 文档 (`docs/`)

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `ARCHITECTURE.md` | 多 Agent 协作架构设计文档：架构选型理由、整体架构图、Agent 调用方式（agents-as-tools）、各 Agent 详细设计、工作流图、状态管理 Python 伪代码、Agent 三要素、与单 Agent 模式对比 | `SKILL.md`, `skill.yaml`, `workflow.yaml`, `VALIDATION.md` | `workflow.yaml`, `agents/*.yaml`, `hw_flow.py` |
| `VALIDATION.md` | 设计验证文档：将 Skill 设计逐条映射到 ChatGPT 讨论的 Multi-Agent 建议，验证架构选型、Agent 调用方式、三要素、伪代码流程的一致性 | `docs/ARCHITECTURE.md` | `docs/ARCHITECTURE.md`, `SKILL.md`, `workflow.yaml`, `agents/*.yaml`, `hw_flow.py` |

#### 4.4.3 智能体定义 (`agents/`)

所有 Agent YAML 包含 `name`, `description`, `system_prompt` 三个核心字段，定义角色、规则、输入输出格式。由 Supervisor 通过 `Agent` 工具调用。

| 文件 | 智能体 | 核心职责 | 被谁引用 | 引用谁 |
|------|--------|----------|----------|--------|
| `supervisor-agent.yaml` | Supervisor（主控） | 分解任务→路由到专家→验证输出→决策下一步→交付。强调使用 `orchestrator.py` 驱动流程 | `SKILL.md` | `orchestrator.py`, `hw_flow.py`, 其他 6 个 Agent |
| `spec-agent.yaml` | Spec Agent | 将自然语言硬件需求转换为结构化 `spec.json`。提取模块名、端口、操作类型、位宽、有符号/无符号、测试策略 | `SKILL.md`, `Supervisor` | `spec.schema.json`（输出需符合其格式） |
| `rtl-agent.yaml` | RTL Agent | 根据已批准的 `spec.json` 生成可综合单/多文件 SystemVerilog RTL | `SKILL.md`, `Supervisor` | `spec.schema.json` |
| `testbench-agent.yaml` | Testbench Agent | 根据 `spec.json` + RTL 生成 cocotb Python 测试平台（包含参考模型、定向测试、随机测试、Runner 入口） | `SKILL.md`, `Supervisor` | `hw_flow.py`（概念引用 runner 行为） |
| `simulation-agent.yaml` | Simulation Agent | 执行 `hw_flow.py doctor` + `hw_flow.py simulate`，解析 `summary.json`，返回结构化 SimResult | `SKILL.md`, `Supervisor` | `hw_flow.py`（直接调用） |
| `debug-agent.yaml` | Debug Agent | 分析仿真失败日志，分类根因（dependency/syntax/compile/missing-signal/assertion/timeout/no-results），输出修复方案 JSON | `SKILL.md`, `Supervisor` | `hw_flow.py analyze-log`（调用此命令做初步分类） |
| `report-agent.yaml` | Report Agent | 根据 spec + RTL + testbench + 仿真结果生成 `design.md` 和 `datasheet.md` | `SKILL.md`, `Supervisor` | `templates/design.md.j2`, `templates/datasheet.md.j2`（模板参考） |

#### 4.4.4 Schema 定义 (`schemas/`)

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `spec.schema.json` | **spec.json 的正式 JSON Schema**：定义 module_name（正则）、language（systemverilog）、design_type、ports、operation、test_strategy、submodules、interfaces、registers、metadata。是规格数据的单一真相源 | `SKILL.md`（内嵌 schema 描述，声明此处为正式定义）、`spec-agent.yaml`（输出需符合此 schema）、`hw_flow.py`（`validate_spec()` 手写校验逻辑）、`rtl-agent.yaml`（输入由此 schema 约束） | — |

**引用关系说明**：
- `SKILL.md` 内嵌了 spec.json 的 JSON 示例，但明确声明 "The formal JSON Schema is at `schemas/spec.schema.json`"
- `hw_flow.py` 的 `validate_spec()` 函数是手写校验逻辑（未来版本计划改用 JSON Schema 验证）
- `workflow_script_example.js` 内嵌了类似的 schema 定义用于结构化输出

#### 4.4.5 模板 (`templates/`)

Jinja2 模板，被 `hw_flow.py` 的 `_render_template()` 函数加载。上下文变量由 `hw_flow.py` 预计算后传入。

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `rtl_top.sv.j2` | 生成 SystemVerilog RTL：module 声明、logic 端口列表、assign 表达式 | `hw_flow.py` → `render_rtl()` | — |
| `test_top.py.j2` | 生成 cocotb Python 测试：信号常量、参考模型、定向测试、随机测试、Runner 入口 | `hw_flow.py` → `render_cocotb_test()` | — |
| `design.md.j2` | 生成设计文档：摘要、接口表、行为描述、验证策略、验收标准 | `hw_flow.py` → `render_design_doc()` | — |
| `datasheet.md.j2` | 生成数据手册：标识、特性、端口摘要、功能描述、时序、验证指令 | `hw_flow.py` → `render_datasheet()` | — |

**模板引擎机制**：`hw_flow.py` 优先使用 Jinja2（`import jinja2`），若不可用则回退到内置 Python f-string（保持零依赖退化能力）。

#### 4.4.6 示例 (`examples/`)

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `workflow_script_example.js` | **完整可执行的 Workflow 脚本示例**：展示用 `pipeline()` + `parallel()` + `agent()` 编排 Spec→RTL→Testbench→Sim→Debug→Report 全流程，包含重试循环和结构化输出 Schema | `SKILL.md`（"Full workflow script example" 引用） | `agents/*.yaml`（通过 agent 调用）、`hw_flow.py`（命令引用） |
| `agent_invocation_examples.md` | **各 Agent 独立调用示例**：为每个 Agent 提供可直接 copy-paste 的 Agent tool 调用模板，包含输入上下文格式和预期输出 | `SKILL.md`（"Detailed per-agent invocation examples" 引用） | `agents/*.yaml` |

#### 4.4.7 脚本 (`scripts/`)

##### `hw_flow.py` — 核心工具脚本（~1017 行）

| 维度 | 说明 |
|------|------|
| **用途** | 确定性工具层核心：环境检查、项目脚手架生成、仿真执行、日志分类、状态管理 |
| **命令** | `doctor`, `init-project`, `simulate`, `analyze-log`, `state init/show` |
| **被谁引用** | `SKILL.md`（命令参考）、`simulation-agent.yaml`（执行仿真）、`debug-agent.yaml`（日志分类）、`orchestrator.py`（内部调用 init-project 和 simulate）、`README.md`（快速开始）、`test_state.py`（通过 state 子命令） |
| **引用谁** | `state.py`（BuildState, WorkflowPhase）、`templates/*.j2`（Jinja2 模板加载）、`spec.schema.json`（概念引用，手写校验） |
| **关键设计** | Jinja2 优先但有 f-string 回退；支持通过 `--state` / `--save-state` 与 BuildState 集成；仿真失败自动分类 |

##### `state.py` — 状态管理模块（~352 行）

| 维度 | 说明 |
|------|------|
| **用途** | 定义工作流状态数据模型：WorkflowPhase 枚举、FailureRecord、BuildState。提供 JSON 序列化/反序列化、文件读写 |
| **被谁引用** | `hw_flow.py`（BuildState、WorkflowPhase）、`orchestrator.py`（BuildState、WorkflowPhase）、`test_state.py`（单元测试） |
| **引用谁** | `hw_flow.py`（类型引用 SimResult）、`workflow.yaml`（状态枚举镜映） |
| **关键设计** | `WorkflowPhase` 提供 `is_terminal` 和 `is_simulation` 属性；`BuildState` 提供 `can_retry`, `is_blocked`, `repeated_failure` 属性；`FailureRecord` 是不可变数据类 |

##### `orchestrator.py` — 工作流引擎（~545 行）

| 维度 | 说明 |
|------|------|
| **用途** | **AI Supervisor 与确定性工具层之间的桥梁**。加载 BuildState，执行所有无需 AI 的步骤，在需要 AI 判断的阶段停止并输出 "prompt package" |
| **命令** | `init`, `run`, `advance`, `apply-fix`, `status` |
| **被谁引用** | `supervisor-agent.yaml`（system_prompt 中详细列出了 orchestrator 命令和用法）、`test_orchestrator.py`（单元测试） |
| **引用谁** | `state.py`（BuildState, WorkflowPhase）、`hw_flow.py`（通过子进程调用 init-project 和 simulate） |
| **关键设计** | 在 AI gate 状态（RECEIVED、SPEC_DRAFT、SPEC_APPROVED、SIM_PASSED、SIM_FAILED）停止并输出需要 AI 处理的任务描述；简单操作（add/sub/mul/...）走快速通道；`apply-fix` 接收 Debug Agent 的 code_changes JSON 并自动 patching + 重仿真 |

##### `test_state.py` — state.py 单元测试（~334 行）

| 维度 | 说明 |
|------|------|
| **用途** | 测试 WorkflowPhase、FailureRecord、BuildState 的所有功能和边界条件 |
| **被谁引用** | —（独立运行） |
| **引用谁** | `state.py`（BuildState, FailureRecord, WorkflowPhase） |
| **测试覆盖** | 终端状态检测、仿真阶段判断、失败记录、重试计数、重复失败检测、阶段转换、JSON 序列化/反序列化、文件 save/load、未知阶段回退、SimResult Path 序列化 |

##### `test_orchestrator.py` — orchestrator.py 单元测试（~335 行）

| 维度 | 说明 |
|------|------|
| **用途** | 测试 orchestrator 的所有核心功能 |
| **被谁引用** | —（独立运行） |
| **引用谁** | `orchestrator.py`（Orchestrator）、`state.py`（BuildState, WorkflowPhase） |
| **测试覆盖** | init 初始化、advance 阶段推进、AI gate 停止（RECEIVED/SPEC_DRAFT）、简单操作快速通道全流程、复杂操作 AI 停止、重试耗尽→DELIVERED、重复失败→escalate、apply-fix 文件 patching、status 状态摘要、is_simple_op 检测 |

### 4.5 项目目录 (`projects/`)

#### 4.5.1 `demo1_multiplier/` — 完整示例项目

| 文件 | 用途 | 被谁引用 | 引用谁 |
|------|------|----------|--------|
| `spec.json` | 结构化硬件规格：模块名 `top`、8位无符号乘法器、端口 a[7:0]/b[7:0]→c[15:0]、6个定向测试用例+128个随机测试 | `hw_flow.py init-project`（输入）、`SKILL.md`（命令示例） | — |
| `rtl/top.sv` | 生成的 SystemVerilog RTL：`module top` 实现 `assign c = a * b` | `tests/test_top.py`（通过 cocotb runner 构建 `rtl/*.sv`） | —（由 `spec.json` 生成） |
| `tests/test_top.py` | 生成的 cocotb 测试平台：参考模型、6个定向测试、128个随机测试 | `hw_flow.py simulate`（执行入口） | `rtl/*.sv`（DUT 源文件） |
| `docs/design.md` | 设计文档：摘要、接口表、行为描述、验证策略、验收标准 | `README.md` | `spec.json` |
| `docs/datasheet.md` | 数据手册：标识、特性、端口摘要、功能描述、时序、验证指令 | `README.md` | `spec.json` |
| `reports/` | 仿真报告：`attempt_1.log`、`results.xml`、`summary.json` | `hw_flow.py simulate`（输出）、`README.md` | — |
| `sim_build/` | Verilator/cocotb 构建产物 | — | — |

#### 4.5.2 其他 demo 项目

| 目录 | 状态 | 说明 |
|------|------|------|
| `demo2_mac_matrix/` | 仅 sim_build | 乘加矩阵模块（仿真构建缓存） |
| `demo3_uart/` | 仅 sim_build | UART 控制器（仿真构建缓存） |
| `demo4_sram/` | 仅 sim_build + docs | SRAM 控制器（仿真构建缓存，含文档） |
| `demo5_sparse_mmult/` | 仅 sim_build | 2:4 结构化稀疏矩阵乘法器（仿真构建缓存） |

> **注意**：demo2-demo5 的 RTL、测试平台、spec 等源文件位于其他分支或已清理，当前分支仅保留了仿真构建缓存和部分文档。完整内容见其他分支。

## 5. 核心引用关系图

```
                          ┌──────────┐
                          │  README  │ ◄── 用户入口
                          └────┬─────┘
                               │ 引用
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
       ┌──────────┐    ┌──────────────┐  ┌───────────┐
       │ CLAUDE.md│    │  SKILL.md    │  │demo1_mul/ │
       └────┬─────┘    └──────┬───────┘  └───────────┘
            │ 引用             │ 入口
            ▼                  ▼
       ┌──────────┐   ┌───────────────────────────┐
       │ task.md  │   │ skill.yaml  workflow.yaml  │
       └──────────┘   └──────────┬────────────────┘
                                 │ 引用/依赖
                    ┌────────────┼────────────┐
                    ▼            ▼            ▼
          ┌────────────┐ ┌────────────┐ ┌────────────┐
          │ docs/      │ │ agents/    │ │ schemas/   │
          │ ARCHITECTURE│ │ *.yaml ×7  │ │ spec.schema│
          │ VALIDATION  │ └─────┬──────┘ └─────┬──────┘
          └────────────┘       │ 被           │ 被
                               │ Supervisor   │ hw_flow.py
                    ┌──────────┤ 调用         │ 引用
                    ▼          ▼              ▼
          ┌──────────────────────────────────────────┐
          │          scripts/ (确定性执行层)            │
          │                                          │
          │  orchestrator.py ───调用──► hw_flow.py    │
          │       │                       │          │
          │       │ 引用                  │ 加载     │
          │       ▼                       ▼          │
          │  state.py ◄────────── templates/*.j2     │
          │                                          │
          │  test_state.py       test_orchestrator.py │
          └────────────┬─────────────────────────────┘
                       │ 生成/操作
                       ▼
              ┌─────────────────────┐
              │ projects/demo*/     │
              │ spec.json → rtl/    │
              │ → tests/ → docs/    │
              │ → reports/          │
              └─────────────────────┘
```

## 6. 数据流

```
用户自然语言需求
    │
    ▼
Spec Agent (spec-agent.yaml)  ──→  spec.json (符合 spec.schema.json)
    │ (用户确认)
    ▼
RTL Agent (rtl-agent.yaml)    ──→  rtl/*.sv
    │
    ▼
Testbench Agent (testbench-agent.yaml) ──→ tests/test_top.py
    │
    ▼
hw_flow.py doctor              ──→  环境检查报告
    │
    ▼
hw_flow.py simulate            ──→  reports/summary.json
    │                                   │
    ├── PASS ──────────────────────────→ Report Agent ──→ docs/design.md + docs/datasheet.md
    │                                      │
    │                                      └──→ Supervisor 复盘 ──→ knowledge + improvement ──→ DELIVERED
    │
    └── FAIL ──→ Debug Agent (分析日志) ──→ 修复方案 JSON
                     │
                     └──→ orchestrator.py apply-fix ──→ 重新仿真（最多3次）
                                                        │
                                              ┌─ PASS → DELIVERED
                                              └─ FAIL → BLOCKED 或 失败报告
```

## 7. 关键设计原则

1. **主控 + 子智能体模式（Supervisor + Agents-as-Tools）**：Supervisor 持有全部状态和决策权，6个专家智能体是无状态的工具调用。不采用群聊或 Handoff 模式。

2. **确定性层 + AI 层分离**：`orchestrator.py` 和 `hw_flow.py` 处理所有不需要 AI 判断的步骤（环境检查、项目脚手架生成、仿真执行、文件 patching），只在关键决策点（规格提取、复杂 RTL 生成、失败诊断、报告润色）才启动 AI 智能体。

3. **有界重试**：仿真失败→调试→修复→重仿真的循环最多 3 次，同一失败两次触发用户升级，依赖类失败立即停止。

4. **模板驱动生成**：简单操作（add/sub/mul/and/or/xor）走 Jinja2 模板确定性生成，复杂设计走 RTL Agent 自定义生成。

5. **单一真相源**：`spec.json` 是所有下游工作的唯一权威。`spec.schema.json` 是规格数据格式的单一定义。

6. **优雅降级**：`hw_flow.py` 的模板引擎 Jinja2 不可用时自动回退到 Python f-string，不增加硬依赖。

7. **状态可恢复**：`BuildState` 以 JSON 文件持久化，工作流可在任意 Agent 调用间中断和恢复。
