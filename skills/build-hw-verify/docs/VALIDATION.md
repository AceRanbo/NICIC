# 设计验证：对照 ChatGPT 讨论的 Multi-Agent 建议

本文档将 ChatGPT 讨论中的每个关键结论映射到本 Skill 的实际设计。

## 1. 架构选型

| ChatGPT 建议 | 本设计实现 | 一致性 |
|-------------|-----------|--------|
| 工程系统优先用**主 agent + 子 agent tools + workflow graph** | ARCHITECTURE.md §1：Supervisor + agents-as-tools + workflow graph | ✅ |
| 不要一开始做完全无中心 | 所有子 agent 都是 stateless specialist，Supervisor 掌握全部决策权 | ✅ |
| 做真正可运行的工程系统用 supervisor + graph | workflow.yaml 定义了完整状态机，SKILL.md §Supervisor Workflow 定义了决策规则 | ✅ |

## 2. Agent 调用方式

| ChatGPT 建议 | 本设计实现 | 一致性 |
|-------------|-----------|--------|
| **Agents as tools 最稳定** | ARCHITECTURE.md §3：agents-as-tools 模式，子 agent 无权调用其他 agent | ✅ |
| 不推荐 handoff（控制权转移） | Supervisor 全程保持控制权，每次 agent 调用是 stateless function call | ✅ |
| 图/workflow 适合复杂工程任务 | workflow.yaml 定义了完整有向图，含回边和终止条件 | ✅ |
| 群聊式适合讨论评审，不适合工程自动化 | 未采用群聊模式，所有 agent 仅与 Supervisor 通信 | ✅ |

## 3. Agent 的三要素

| ChatGPT 讨论 | 本设计实现 |
|-------------|-----------|
| System Prompt：角色和规则 | 每个 agent YAML 包含 `system_prompt` 字段，精确定义角色、边界、输出格式 |
| Tools：调用什么外部能力 | Simulation Agent 调用 hw_flow.py；Debug Agent 调用 analyze-log；hw_flow.py 是确定性工具层 |
| Memory/State：能看到哪些上下文 | SKILL.md §State Management 定义 Supervisor 注入的上下文；§Agent Spawning Reference 规定每个 agent 只接收最小上下文 |

## 4. 推荐的架构设计

ChatGPT 讨论中建议的架构：

```
Supervisor Agent
 ├── Spec Agent → 需求规格化
 ├── Interface Agent → 端口/位宽/时序
 ├── RTL Agent → SystemVerilog 生成
 ├── Testbench Agent → cocotb 测试
 ├── Simulation Agent → 仿真执行
 ├── Debug Agent → 失败分析修复
 └── Report Agent → 文档、数据手册
 └── Supervisor → Report 阶段 knowledge、改进建议
```

本设计实现：
- ✅ Spec Agent — agents/spec-agent.yaml
- ✅ Interface Agent — 合并到 Spec Agent（端口/位宽/时序是 spec 的一部分）
- ✅ RTL Agent — agents/rtl-agent.yaml
- ✅ Testbench Agent — agents/testbench-agent.yaml
- ✅ Simulation Agent — agents/simulation-agent.yaml
- ✅ Debug Agent — agents/debug-agent.yaml
- ✅ Report Agent — agents/report-agent.yaml
- ✅ Supervisor Agent — agents/supervisor-agent.yaml

**差异说明**：ChatGPT 讨论中的 Interface Agent 在本设计中合并到 Spec Agent，
因为端口定义、位宽、时序是 spec.json 的自然组成部分，不需要独立 agent。

## 5. 伪代码流程对照

ChatGPT 讨论中的伪代码：
```
spec = spec_agent.run(user_requirement)
rtl = rtl_agent.run(spec)
testbench = testbench_agent.run(spec, rtl)
sim_result = simulation_agent.run(rtl, testbench)

while not sim_result.passed:
    fix_plan = debug_agent.run(sim_result.log, rtl, testbench)
    rtl, testbench = apply_fix_agent.run(fix_plan, rtl, testbench)
    sim_result = simulation_agent.run(rtl, testbench)

report = report_agent.run(spec, rtl, testbench, sim_result)
knowledge = supervisor.write_knowledge(agent_interactions, failure_history, sim_result)
improvement = supervisor.write_improvement(skill_issues, verification_result)
```

本设计的 SKILL.md 流程：
- Phase 1: Spec Agent ← spec_agent.run(user_requirement)
- Phase 2: RTL Agent + Testbench Agent (或 init-project 脚本)
- Phase 3: Simulation Agent (或直接 hw_flow.py simulate)
- Phase 4: Debug Agent + retry loop (attempt ≤ max_retries)
- Phase 5: Report Agent + Supervisor 复盘产物

✅ 流程完全对应，额外增加了用户审批 gate (SPEC_DRAFT → SPEC_APPROVED)。

## 6. 关键设计原则对照

| 原则 | 来源 | 实现 |
|------|------|------|
| Simulation Agent 要能调用真实工具 (verilator) | ChatGPT §5 | simulation-agent.yaml 通过 Bash tool 调用 hw_flow.py |
| 子 agent 不应只是 LLM | ChatGPT §5 | hw_flow.py 提供确定性执行层，agent 通过 tool 调用 |
| 最核心：用 orchestrator 把 agent 包装成 tool/node | ChatGPT §6 | 整个架构就是 Supervisor orchestrator + agents-as-tools |
| 工程落地是 有中心调度 + 局部自治 | ChatGPT §6 | Supervisor 有中心调度，每个 agent 在其职责范围内自治 |

## 7. 未采用的模式及理由

| 模式 | 理由 |
|------|------|
| 无中心群聊 (AutoGen GroupChat) | 硬件验证流程明确，不需要 agent 自由讨论 |
| Handoff (OpenAI Agents SDK) | 需要主控权收敛，不能转移控制权 |
| Swarm | 硬件设计不是多入口业务，不需要 swarm |
| CrewAI Flows | 当前 Codex Skill 的 Agent tool 更直接可控 |

## 总结

设计完全遵循 ChatGPT 讨论中的 **"主 agent 控制子 agent + graph workflow"** 核心建议。
