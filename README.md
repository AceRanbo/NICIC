# cocotb — 多智能体 RTL 设计与验证

[![GitHub](https://img.shields.io/badge/github-Sakuralispa%2Fcocotb-blue)](https://github.com/Sakuralispa/cocotb)

将自然语言硬件需求转化为经过验证的 Verilog RTL、cocotb 测试平台、仿真结果、设计文档和数据手册 —— 由多智能体协调器编排。

## 架构

```
用户 → 协调器 → [规格 → RTL → 测试平台 → 仿真 → 调试 ⇄ 报告] → 交付
                   ↑ 6 个专用智能体（作为工具调用，无状态）↑
```

| 智能体 | 角色 |
|--------|------|
| **协调器 (Supervisor)** | 编排工作流，持有状态，做出决策 |
| **规格智能体 (Spec Agent)** | 从自然语言中提取结构化规格 |
| **RTL 智能体 (RTL Agent)** | 生成可综合的 Verilog/SystemVerilog |
| **测试平台智能体 (Testbench Agent)** | 生成 cocotb Python 测试平台 |
| **仿真智能体 (Simulation Agent)** | 运行 Icarus Verilog + cocotb 仿真 |
| **调试智能体 (Debug Agent)** | 分析失败原因并提出修复方案 |
| **报告智能体 (Report Agent)** | 生成设计文档和数据手册 |

## 快速开始

### 安装

将以下仓库地址粘贴给 Claude Code：

```
https://github.com/Sakuralispa/cocotb
```

AI 将克隆并安装为 Codex Skill。

### 环境依赖

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

### 运行演示

```bash
# 检查环境
python3 skills/build-hw-verify/scripts/hw_flow.py doctor

# 生成并仿真乘法器演示
python3 skills/build-hw-verify/scripts/hw_flow.py simulate \
  --project projects/demo1_multiplier --timeout 60 --max-retries 3
```

### 创建自己的设计

1. 用自然语言描述硬件模块
2. 协调器启动规格智能体 → 生成 `spec.json`
3. 确认规格 → 生成 RTL 和测试平台
4. 自动运行仿真
5. 失败时 → 调试智能体诊断并修复（最多重试 3 次）
6. 通过后 → 报告智能体交付设计文档、数据手册和仿真摘要

## 项目结构

```
cocotb/
├── CLAUDE.md                          # Claude Code 项目指令
├── gitlab-guide.md                    # GitLab 使用指南
├── README.md
├── task.md                            # 任务分配
├── skills/
│   └── build-hw-verify/               # 多智能体 Skill
│       ├── SKILL.md                   # 入口：skill 定义与编排指南
│       ├── skill.yaml                 # Skill 元数据
│       ├── workflow.yaml              # 状态机定义（8 个状态）
│       ├── docs/                      # 深度文档
│       │   ├── ARCHITECTURE.md
│       │   └── VALIDATION.md
│       ├── agents/                    # 专家智能体定义（仅 YAML）
│       │   ├── supervisor-agent.yaml
│       │   ├── spec-agent.yaml
│       │   ├── rtl-agent.yaml
│       │   ├── testbench-agent.yaml
│       │   ├── simulation-agent.yaml
│       │   ├── debug-agent.yaml
│       │   └── report-agent.yaml
│       ├── schemas/                   # 结构化 JSON Schema 定义
│       │   └── spec.schema.json
│       ├── templates/                 # Jinja2 代码生成模板
│       │   ├── rtl_top.v.j2
│       │   ├── test_top.py.j2
│       │   ├── design.md.j2
│       │   └── datasheet.md.j2
│       ├── examples/                  # 智能体调用示例
│       │   ├── workflow_script_example.js
│       │   └── agent_invocation_examples.md
│       └── scripts/                   # 确定性执行层
│           ├── hw_flow.py
│           ├── state.py
│           └── test_state.py
└── projects/
    └── demo1_multiplier/              # 示例：8 位乘法器
        ├── spec.json
        ├── rtl/top.v
        ├── tests/test_top.py
        ├── docs/design.md
        ├── docs/datasheet.md
        └── reports/
```

## Skill 组件

| 路径 | 用途 |
|------|------|
| `SKILL.md` | 协调器编排手册 — 状态机、路由表、智能体启动协议 |
| `skill.yaml` | Skill 级元数据（显示名称、描述、默认提示词） |
| `workflow.yaml` | 形式化状态机（8 个状态 + 反馈边 + 终止条件） |
| `agents/` | 7 个智能体 YAML 定义（1 个协调器 + 6 个专用智能体） |
| `schemas/` | 独立的 JSON Schema 用于规格验证 — 单一真相源 |
| `templates/` | 用于 RTL、测试平台、设计文档、数据手册生成的 Jinja2 模板 |
| `examples/` | 可直接复制使用的 Workflow 脚本及各智能体调用示例 |
| `scripts/` | 确定性工具层：`doctor`、`init-project`、`simulate`、`analyze-log` |

## 多智能体模型

**协调器控制子智能体**（非群聊/转交模式）：

- **协调器**持有所有状态和决策权
- 6 个专用智能体通过 `Agent` 工具以 agents-as-tools 方式调用
- 每个专用智能体无状态 — 协调器注入最小上下文，专用智能体返回结果
- 工作流是确定性的有向图；唯一的循环是 `仿真失败 → 调试 → 修复 → 重试`（最多 3 次）

```
接收需求 → 规格草稿 → 规格确认 → 代码生成 → 仿真运行
                                              ├── 通过 → 报告完成 → 已交付
                                              └── 失败 → 调试 → 代码生成（≤3 次）
```

## 触发条件

当用户请求以下内容时，此 Skill 自动加载：

- 从自然语言创建 / 修改 Verilog/SystemVerilog 模块
- 编写 cocotb 验证测试
- 运行 Icarus Verilog 仿真
- 生成硬件设计文档、数据手册、仿真报告
- 调试 RTL 仿真失败

## 支持的操作

生成的 RTL + 测试平台流程支持：`add`、`sub`、`mul`、`and`、`or`、`xor`。对于更复杂的设计，协调器会启动 RTL 和测试平台智能体进行自定义代码生成。

## 仿真

使用 [cocotb](https://github.com/cocotb/cocotb) + [Icarus Verilog](https://github.com/steveicarus/iverilog)。`hw_flow.py` 辅助脚本管理：

- `doctor` — 环境检查（Python、cocotb、iverilog、vvp）
- `init-project` — 从 `spec.json` 构建项目脚手架
- `simulate` — 运行 cocotb/Icarus 仿真，支持超时和重试
- `analyze-log` — 失败分类（依赖、语法、缺失信号、断言、超时）
