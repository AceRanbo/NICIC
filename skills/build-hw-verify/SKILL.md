---
name: build-hw-verify
description: 将自然语言硬件需求转化为设计文档、多文件 SystemVerilog 生成、cocotb/Verilator 仿真、有界失败迭代、最终 Markdown 数据手册的 RTL/IP 设计与验证自动化工作流。通过代码级门控(Gate Engine)强制流程执行，通过任务日志(Task Journal)追踪运行状态。当需要创建或更新硬件模块、IP 块、cocotb 测试、仿真报告、设计文档或 SystemVerilog 项目时使用。
---

# Build HW Verify

## 架构概述

**Gate-Enforced Multi-Agent Workflow** — 代码级门控 + 任务日志 + 审查机制

```
用户 → Supervisor → orchestrator.py → [Gate Engine 校验] → Sub-Agents → 交付
                         ↕                       ↕
                    task_journal.json        gates.yaml
```

核心保证：
- **不可跳步** — Ordering Invariant (phase N 需要 N-1 完成)
- **不可伪造** — Delegation Receipt (子 agent 必须产出凭证)
- **不可绕过用户** — Human Gate (spec 确认必须用户明确同意)
- **可审查** — Review Agent 在关键节点自动验证
- **可追溯** — Task Journal 记录每个事件

## 状态机 (10 phases)

```
INIT → SPEC_TEMPLATE → SPEC_REVIEW → SPEC_JSON_GEN → SPEC_CONFIRMED →
ENV_CHECK → CODE_GEN_RTL → CODE_GEN_TB → SIM_RUNNING →
[SIM_PASSED → REPORT → DELIVERED] | [SIM_FAILED → DEBUG → 重试]
```

## 目录结构

```
skills/build-hw-verify/
├── SKILL.md                      ← 本文件
├── skill.yaml                    ← Skill 元数据
├── workflow.yaml                 ← 状态机定义（含 review checkpoints）
├── gates.yaml                    ← 转换门控定义（代码级强制）
├── templates/
│   ├── spec_template.md          ← 用户需求填写模板
│   └── spec_template.json        ← spec.json 空模板
├── schemas/
│   ├── spec.schema.json          ← spec.json 的 JSON Schema
│   └── task_journal.schema.json  ← 任务日志 Schema
├── agents/
│   ├── supervisor-agent.yaml     ← 主控 Agent（门控约束版）
│   ├── init-agent.yaml           ← 环境检测 + 骨架生成
│   ├── spec-agent.yaml           ← 需求规格化
│   ├── rtl-agent.yaml            ← RTL 代码生成
│   ├── testbench-agent.yaml      ← 测试代码生成
│   ├── sim-agent.yaml            ← 仿真执行
│   ├── debug-agent.yaml          ← 失败诊断
│   ├── report-agent.yaml         ← 文档生成
│   └── review-agent.yaml         ← 流程审查
├── scripts/
│   ├── orchestrator.py           ← 门控编排引擎
│   ├── gate_engine.py            ← 门控验证逻辑
│   ├── journal.py                ← 任务日志系统
│   ├── state.py                  ← 状态容器
│   └── hw_flow.py                ← 仿真工具层
└── sub-skills/                   ← 独立子 Skills
    ├── rtl-gen/SKILL.md
    ├── testbench-gen/SKILL.md
    ├── simulation/SKILL.md
    └── debug-fix/SKILL.md
```

## 快速使用

Supervisor 使用以下命令驱动流程：

```bash
ORCH="python3 skills/build-hw-verify/scripts/orchestrator.py"

# 初始化任务
$ORCH init -r "8位无符号乘法器" -p projects/mul

# 推进阶段（门控检查）
$ORCH advance -p projects/mul --to SPEC_TEMPLATE

# 记录用户确认
$ORCH confirm -p projects/mul --phase SPEC_REVIEW

# 记录真实宿主子 agent 完成凭证
$ORCH receipt -p projects/mul --agent rtl-agent --tool spawn_agent \
  --invocation-id codex-rtl-1 --artifact rtl/top.sv --summary "generated top.sv"

# 子 agent 工具不可用/失败时进入 BLOCKED
$ORCH block -p projects/mul --reason "host sub-agent tool unavailable" \
  --agent rtl-agent --tool spawn_agent

# 执行确定性步骤（仿真等）
$ORCH run -p projects/mul

# 查看状态
$ORCH status -p projects/mul

# 中断续接
$ORCH resume -p projects/mul
```

> **注意**：`hw_flow.py init-project` 仅为 `simple_op` 类型（两输入一输出的基本算术/逻辑运算）提供自动代码骨架生成。
> 对于 `combinational`、`sequential`、`ip_block` 等复杂设计类型，RTL 和 Testbench 代码完全由 rtl-agent / testbench-agent 子 agent 生成。

## 门控机制

每个状态转换前，gate_engine.py 检查：

| 门控类型 | 作用 | 不满足时 |
|----------|------|----------|
| ordering | 前置 phase 必须完成 | 拒绝转换 |
| evidence | 产出文件必须存在 | 拒绝转换 |
| schema | JSON 文件必须合规 | 拒绝转换 |
| delegation | 子 agent 凭证必须存在 | 拒绝转换 |
| human | 用户必须明确确认 | 阻断等待 |
| review | review-agent 必须通过 | 退回重做 |
| env_check | 工具/依赖必须可用 | 阻断报告 |

## 任务日志 (task_journal.json)

每个项目目录下自动生成 `task_journal.json`，记录：
- 每个 phase 的开始/结束时间
- 每次子 agent 委托的凭证
- 每次门控检查的结果
- 用户确认事件
- 错误和重试事件

用途：进度追踪、中断续接、报告生成。

## 子 Skills

每个子 agent 有独立的 sub-skill，包含：
- 角色定义和触发条件
- 历史 knowledge 沉淀
- 执行后可追加新知识

详见 `sub-skills/` 目录。
