# cocotb - 多智能体 RTL 设计与验证 Skill

[![GitHub](https://img.shields.io/badge/github-Sakuralispa%2Fcocotb-blue)](https://github.com/Sakuralispa/cocotb)

## 安装指南

### 1. 获取项目

```bash
git clone https://github.com/Sakuralispa/cocotb.git
cd cocotb
```

如果在 Codex/Claude Code 中安装为 Skill，可将仓库地址交给对应工具的 Skill 安装入口：

```text
https://github.com/Sakuralispa/cocotb
```

### 2. 安装运行依赖

```bash
pip install cocotb
conda install -c conda-forge verilator -y
```

可选依赖：

```bash
pip install jinja2 pytest
```

`jinja2` 用于模板渲染；未安装时 `hw_flow.py` 会回退到内置渲染逻辑。`pytest` 用于运行 Skill 内部脚本测试。

### 3. 检查环境

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
```

### 4. 运行示例设计

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate \
  --project projects/demo1_multiplier \
  --timeout 60 \
  --max-retries 3
```

仿真结果会写入 `projects/demo1_multiplier/reports/`，其中 `summary.json` 是结构化摘要，`attempt_1.log` 是详细日志，`results.xml` 是 cocotb 测试结果。

## 项目简介

本项目是一个面向硬件设计与验证自动化的 Codex/Claude Code Skill。它把自然语言硬件需求转化为结构化 `spec.json`，再生成 SystemVerilog RTL、cocotb 测试平台，调用 Verilator 进行仿真，并在失败时通过调试智能体给出有界修复循环，最终交付设计文档、数据手册和仿真报告。

核心架构是：

```text
用户需求 -> Supervisor -> Spec -> RTL -> Testbench -> Simulation -> Report -> 交付
                                      ^                    |
                                      |                    v
                                   Debug <---------- 仿真失败
```

其中 Supervisor 持有状态和决策权；Spec、RTL、Testbench、Simulation、Debug、Report 六个专家智能体以 agents-as-tools 的方式被调用；`scripts/` 中的 Python 工具负责确定性动作，例如环境检查、项目生成、仿真、日志分类和状态推进。

## 项目目录

下面的目录树按“源文件、Skill 定义、示例项目、历史与参考资料”分组说明。`sim_build/`、`__pycache__/`、`.git/` 等构建缓存或版本库内部目录不逐项展开。

```text
cocotb/
├── README.md                         # 项目入口文档，说明安装、结构、工作流和使用方式
├── AGENTS.md                         # 智能体协作规则，定义角色、task.md 读取规则和任务归档方式
├── .gitignore                        # Git 忽略规则，排除缓存、构建产物和本地工具状态
├── .agents/                          # 本地 Agent 运行状态目录，不作为项目源码展开
├── .codex/                           # 本地 Codex 状态目录，不作为项目源码展开
├── .git/                             # Git 版本库内部目录，不展开
├── TASK-history/                     # 已完成任务归档目录
│   └── task-2026-06-15-1630.md       # 历史任务快照，保留任务完成后的可追溯记录
├── documents/                        # 项目级参考文档
│   ├── ARCHITECTURE.md               # 全仓库架构说明，解释分层设计、文件关系和引用路径
│   └── gitlab-guide.md               # GitLab 使用指南，覆盖 SSH、分支、合并请求与协作流程
├── skills/                           # Skill 源码根目录
│   └── build-hw-verify/              # 核心硬件设计与验证 Skill
│       ├── SKILL.md                  # Skill 入口说明，定义触发条件、智能体清单、状态机阶段和交付规则
│       ├── skill.yaml                # Skill 元数据，提供显示名称、简短描述和默认提示词
│       ├── workflow.yaml             # 形式化状态机，定义状态、转移、重试配置和 Agent 调用模式
│       ├── docs/                     # Skill 内部设计文档
│       │   ├── ARCHITECTURE.md       # 多智能体编排架构、状态管理和 agents-as-tools 设计细节
│       │   └── VALIDATION.md         # 对 Skill 架构设计进行验证，说明它如何满足多智能体工作流目标
│       ├── knowledge_base/           # Supervisor 在 Report 阶段生成的流程 knowledge
│       ├── Improvements/             # Supervisor 在 Report 阶段生成的活跃 Skill 改进建议
│       │   └── history/              # 已完成改进建议归档
│       ├── agents/                   # 专家智能体 YAML 定义，供 Supervisor 作为工具调用
│       │   ├── supervisor-agent.yaml # 主控智能体，负责状态推进、路由、重试和最终交付
│       │   ├── spec-agent.yaml       # 规格智能体，将自然语言需求转换为结构化 spec.json
│       │   ├── rtl-agent.yaml        # RTL 智能体，根据批准后的 spec 生成 SystemVerilog 文件块
│       │   ├── testbench-agent.yaml  # 测试平台智能体，根据 spec 和 RTL 生成 cocotb Python 测试
│       │   ├── simulation-agent.yaml # 仿真智能体，调用环境检查和仿真命令并返回结构化结果
│       │   ├── debug-agent.yaml      # 调试智能体，分析失败日志并输出根因分类与修复方案
│       │   └── report-agent.yaml     # 报告智能体，生成设计文档、数据手册和仿真摘要
│       ├── schemas/                  # 结构化数据规范目录
│       │   └── spec.schema.json      # spec.json 的正式 JSON Schema，是规格数据的单一真相源
│       ├── templates/                # Jinja2 生成模板目录，由 hw_flow.py 渲染
│       │   ├── rtl_top.sv.j2         # 简单 SystemVerilog RTL 顶层模板
│       │   ├── test_top.py.j2        # cocotb 测试平台模板，包含定向/随机测试和 runner 入口
│       │   ├── design.md.j2          # 设计文档模板
│       │   └── datasheet.md.j2       # 数据手册模板
│       ├── examples/                 # 使用示例目录
│       │   ├── workflow_script_example.js       # 工作流脚本示例，展示 Spec 到 Report 的完整自动化编排
│       │   └── agent_invocation_examples.md     # 各专家智能体的调用示例和输入输出样例
│       └── scripts/                  # 确定性执行层，承接可脚本化、可复现的动作
│           ├── hw_flow.py            # 核心 CLI，提供 doctor、init-project、simulate、analyze-log、state 命令
│           ├── orchestrator.py       # 工作流引擎，在 AI gate 和确定性步骤之间推进状态
│           ├── state.py              # 工作流状态模型，定义 BuildState、WorkflowPhase 和失败记录
│           ├── test_state.py         # state.py 的单元测试
│           └── test_orchestrator.py  # orchestrator.py 的单元测试
└── projects/                         # 示例和生成项目目录
    ├── demo1_multiplier/             # 完整 8 位无符号乘法器示例
    │   ├── spec.json                 # 示例硬件规格，描述模块、端口、乘法行为和测试策略
    │   ├── rtl/                      # RTL 源码目录
    │   │   └── top.sv                # 乘法器 SystemVerilog 实现
    │   ├── tests/                    # cocotb 测试目录
    │   │   └── test_top.py           # 乘法器测试平台，包含参考模型、定向测试和随机测试
    │   ├── docs/                     # 示例项目文档目录
    │   │   ├── design.md             # 设计说明文档
    │   │   └── datasheet.md          # 数据手册
    │   ├── reports/                  # 仿真报告目录
    │   │   ├── attempt_1.log         # 第一次仿真的完整日志
    │   │   ├── results.xml           # cocotb 测试结果 XML
    │   │   └── summary.json          # 仿真结构化摘要
    │   └── sim_build/                # Verilator/cocotb 生成的构建产物目录，可删除后重新生成
    ├── demo2_mac_matrix/             # 乘加矩阵示例目录，目前主要保留仿真构建缓存
    ├── demo3_uart/                   # UART 控制器示例目录，目前主要保留仿真构建缓存
    ├── demo4_sram/                   # SRAM 控制器示例目录，包含文档和仿真构建缓存
    └── demo5_sparse_mmult/           # 稀疏矩阵乘法器示例目录，目前主要保留仿真构建缓存
```

## 关键组件

| 组件 | 路径 | 作用 |
| --- | --- | --- |
| Skill 入口 | `skills/build-hw-verify/SKILL.md` | 说明何时触发 Skill、如何编排 Agent、如何交付产物。 |
| 状态机 | `skills/build-hw-verify/workflow.yaml` | 定义 `RECEIVED` 到 `DELIVERED`/`BLOCKED` 的状态转移。 |
| 元数据 | `skills/build-hw-verify/skill.yaml` | 给 Skill 系统读取的名称、描述和默认提示词。 |
| Agent 定义 | `skills/build-hw-verify/agents/*.yaml` | 定义 Supervisor 和 6 个专家智能体的职责、输入、输出和规则。 |
| Schema | `skills/build-hw-verify/schemas/spec.schema.json` | 约束 `spec.json` 结构，统一 Spec/RTL/Testbench/Report 的数据契约。 |
| 模板 | `skills/build-hw-verify/templates/*.j2` | 生成简单 RTL、cocotb 测试、设计文档和数据手册。 |
| 工具脚本 | `skills/build-hw-verify/scripts/hw_flow.py` | 环境检查、项目生成、仿真、日志分析和状态文件命令。 |
| 编排脚本 | `skills/build-hw-verify/scripts/orchestrator.py` | 推进确定性步骤，在需要 AI 判断的阶段停止并输出任务包。 |
| 状态模型 | `skills/build-hw-verify/scripts/state.py` | 保存阶段、重试次数、失败历史和终态判断。 |
| 示例项目 | `projects/demo1_multiplier/` | 已生成并仿真过的完整乘法器项目。 |

## 工作流程

### 流程图

```mermaid
flowchart TD
    A[用户自然语言需求] --> B[RECEIVED]
    B --> C[Spec Agent 生成 spec.json]
    C --> D{用户确认规格?}
    D -- 修改 --> C
    D -- 确认 --> E[SPEC_APPROVED]
    E --> F{简单 supported op?}
    F -- 是 --> G[hw_flow.py init-project]
    F -- 否 --> H[RTL Agent 生成 RTL]
    H --> I[Testbench Agent 生成 cocotb 测试]
    G --> J[CODE_GEN]
    I --> J
    J --> K[hw_flow.py doctor]
    K -- 依赖缺失 --> Z[BLOCKED]
    K -- 通过 --> L[Simulation Agent / hw_flow.py simulate]
    L --> M{仿真通过?}
    M -- 是 --> N[Report Agent 生成 docs]
    N --> N2[Supervisor 生成 knowledge + improvement]
    N2 --> O[DELIVERED]
    M -- 否 --> P[Debug Agent 分析日志]
    P --> Q{可自动修复且未超过重试?}
    Q -- 是 --> R[Supervisor 应用修复]
    R --> J
    Q -- 否 --> O
```

### 步骤、输入输出、工具和参考

| 步骤 | 输入 | 输出 | 调用的 Agent/工具 | 结合的参考 |
| --- | --- | --- | --- | --- |
| 1. 接收需求 | 用户自然语言硬件需求 | 初始 `BuildState`，状态为 `RECEIVED` | Supervisor；可用 `orchestrator.py init` | `SKILL.md`、`workflow.yaml`、`supervisor-agent.yaml` |
| 2. 规格提取 | 原始需求文本 | `spec.json` 草稿，状态为 `SPEC_DRAFT` | Spec Agent | `spec-agent.yaml`、`schemas/spec.schema.json` |
| 3. 规格确认 | `spec.json` 草稿、用户反馈 | 批准后的 `spec.json`，状态为 `SPEC_APPROVED` | Supervisor；可用 `orchestrator.py advance --to spec_approved` | `workflow.yaml`、`state.py` |
| 4A. 简单代码生成 | 批准后的 `spec.json`，且操作为 `add/sub/mul/and/or/xor` | `rtl/top.sv`、`tests/test_top.py`、`docs/*.md`、项目目录 | `hw_flow.py init-project` | `templates/rtl_top.sv.j2`、`templates/test_top.py.j2`、`templates/design.md.j2`、`templates/datasheet.md.j2` |
| 4B. 复杂 RTL 生成 | 批准后的 `spec.json` | 一个或多个 `rtl/*.sv` 文件块 | RTL Agent；Supervisor 写入文件 | `rtl-agent.yaml`、`spec.schema.json`、`orchestrator.py` |
| 5B. 复杂测试生成 | `spec.json`、`rtl/*.sv` | `tests/test_top.py` | Testbench Agent | `testbench-agent.yaml`、`hw_flow.py` runner 约定 |
| 6. 环境检查 | 项目路径、仿真方法和 simulator 名称 | 依赖检查报告，失败时进入 `BLOCKED` | `hw_flow.py doctor`，也可由 Simulation Agent 调用 | `simulation-agent.yaml`、`DEPENDENCY_HINTS` |
| 7. 仿真执行 | `rtl/*.sv`、`tests/test_top.py`、项目目录 | `reports/attempt_N.log`、`results.xml`、`summary.json` | Simulation Agent；`hw_flow.py simulate` | `simulation-agent.yaml`、`hw_flow.py`、cocotb/Verilator |
| 8. 失败分析 | 仿真日志、RTL、testbench、spec、失败历史 | 根因分类、`fix_target`、`code_changes` | Debug Agent；`hw_flow.py analyze-log` | `debug-agent.yaml`、`workflow.yaml` 重试策略 |
| 9. 修复与重试 | Debug Agent 的修复 JSON | 更新后的 RTL/testbench/spec，重新进入 `CODE_GEN` 或 `SPEC_DRAFT` | Supervisor Edit；可用 `orchestrator.py apply-fix` | `orchestrator.py`、`state.py` |
| 10. 报告生成 | 批准 spec、最终 RTL、最终 testbench、仿真结果 | `docs/design.md`、`docs/datasheet.md`、交付摘要 | Report Agent | `report-agent.yaml`、`templates/design.md.j2`、`templates/datasheet.md.j2` |
| 10B. 复盘沉淀 | Agent 交互摘要、失败历史、Debug 修复记录、最终验证结果、流程中暴露的 skill 问题 | knowledge、skill 改进建议 | Supervisor | `SKILL.md`、`supervisor-agent.yaml`、`workflow.yaml` |
| 11. 最终交付 | 文档、RTL、测试、报告、状态文件 | `DELIVERED` 或 `BLOCKED` 的清晰结论 | Supervisor | `SKILL.md` 交付清单、`reports/summary.json` |

## 常用命令

```bash
# 环境检查
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator

# 从 spec.json 生成项目脚手架
python3 skills/build-hw-verify/scripts/hw_flow.py init-project \
  --spec projects/demo1_multiplier/spec.json \
  --out projects/demo1_multiplier \
  --force

# 运行 cocotb/Verilator 仿真
python3 skills/build-hw-verify/scripts/hw_flow.py simulate \
  --project projects/demo1_multiplier \
  --timeout 60 \
  --max-retries 3

# 分类某次失败日志
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log \
  --log projects/demo1_multiplier/reports/attempt_1.log

# 创建工作流状态文件
python3 skills/build-hw-verify/scripts/hw_flow.py state init \
  --requirement "8-bit unsigned multiplier" \
  --out state.json

# 查看状态文件摘要
python3 skills/build-hw-verify/scripts/hw_flow.py state show --state state.json
```

## 运行内部测试

```bash
python3 -m pytest skills/build-hw-verify/scripts/test_state.py
python3 -m pytest skills/build-hw-verify/scripts/test_orchestrator.py
```

## 输出产物约定

一个完整项目通常包含：

| 路径 | 说明 |
| --- | --- |
| `spec.json` | 已确认的结构化硬件规格。 |
| `rtl/*.sv` | 生成或修复后的 SystemVerilog RTL。 |
| `tests/test_top.py` | cocotb 测试平台。 |
| `docs/design.md` | 设计说明文档。 |
| `docs/datasheet.md` | 数据手册。 |
| `skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<timestamp>.md` | Report 阶段沉淀的流程 knowledge。 |
| `skills/build-hw-verify/Improvements/improvement_<taskname>_<timestamp>.md` | Report 阶段由 Supervisor 生成的 Skill 改进建议。 |
| `reports/attempt_N.log` | 第 N 次仿真日志。 |
| `reports/results.xml` | cocotb 测试结果。 |
| `reports/summary.json` | 仿真结构化摘要，供 Supervisor 和 Report Agent 使用。 |
| `sim_build/` | 仿真构建缓存，可删除后重新生成。 |

## 支持范围

确定性简单生成器支持二输入一输出组合逻辑：`add`、`sub`、`mul`、`and`、`or`、`xor`。更复杂的时序逻辑、协议控制器、寄存器映射、多文件 IP 或接口/package 设计会进入 RTL Agent 和 Testbench Agent 路径，由专家智能体生成代码，再交给相同的仿真与调试闭环验证。
