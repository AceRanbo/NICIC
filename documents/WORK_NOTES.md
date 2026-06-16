# 工作纪要

## 2026-06-15

### workflow.yaml 的定位与后续处理

#### 背景

用户询问 `skills/build-hw-verify/workflow.yaml` 的用途，以及它是否可以作为自然语言驱动 LLM 的依据。

#### 当前结论

- `workflow.yaml` 当前主要是流程蓝图和状态机说明，用于描述 Supervisor 多 Agent 工作流。
- 它适合给人和 LLM 阅读，作为编排参考、设计契约和维护文档。
- 当前代码并没有动态读取 `workflow.yaml` 来驱动流程。
- 实际执行逻辑目前硬编码在：
  - `skills/build-hw-verify/scripts/state.py`
  - `skills/build-hw-verify/scripts/orchestrator.py`
- 因此它现在不是“真正的 workflow engine 配置”，而是“描述性配置/文档”。

#### 发现的问题

- `workflow.yaml` 已落后于 TASK-002 之后的新流程。
- 文件中仍描述旧的单文件代码生成路径，缺少：
  - `CODE_GEN_MULTI`
  - 多文件 `rtl/*.sv`
  - `// FILE: rtl/<name>.sv` 输出协议
  - Verilator 默认仿真器
  - `design_type: simple_op | sequential | ip_block` 分流逻辑

#### 后续建议

1. 先同步 `workflow.yaml`，让它反映当前 SystemVerilog + Verilator + 多文件 RTL 流程。
2. 再决定是否把 `orchestrator.py` 改成数据驱动：
   - 启动时读取 `workflow.yaml`
   - 根据当前 state 查 transitions
   - 根据 trigger/action 生成下一步 agent prompt 或执行脚本
3. 如果目标是“自然语言驱动 LLM”，建议保留 `workflow.yaml` 作为 LLM 可读的高层流程契约，但关键状态转换仍应由 Python 做校验，避免 LLM 自行跳过审批、仿真或重试边界。

#### 当前状态

- 已记录问题。
- 尚未修改 `workflow.yaml`。

### state.py 与 orchestrator.py 的职责问答

#### Q1: `scripts/state.py` 有什么用？

`state.py` 是工作流的状态账本，不负责调用 LLM、不生成 RTL、不跑仿真。它定义：

- `WorkflowPhase`：当前流程阶段，如 `received`、`spec_approved`、`code_gen`、`sim_failed`、`delivered`。
- `BuildState`：一次设计验证任务的完整状态，包括用户需求、spec、RTL/testbench 摘要、仿真结果、失败历史、重试次数、项目目录。
- `save()` / `load()`：把状态保存为 JSON，供流程中断后恢复。

简化关系：

```text
workflow.yaml   = 流程说明
state.py        = 状态账本
orchestrator.py = 实际推进状态机的执行者
```

#### Q2: 状态保存在哪里？

`state.py` 不固定保存路径，保存位置由命令参数决定。典型用法：

```bash
python3 skills/build-hw-verify/scripts/orchestrator.py init \
  -r "8-bit multiplier" \
  -p projects/demo1_multiplier \
  -o projects/demo1_multiplier/state.json
```

之后用同一个 `state.json` 继续流程：

```bash
python3 skills/build-hw-verify/scripts/orchestrator.py run \
  -s projects/demo1_multiplier/state.json
```

#### Q3: `orchestrator.py` 如何影响 LLM？

`orchestrator.py` 不直接控制大模型进程，也不替代 LLM 推理。它通过结构化输出约束 LLM 下一步该做什么。

典型循环：

```text
LLM/Supervisor
  -> 调用 orchestrator.py
  -> orchestrator.py 读取/更新 state.json
  -> 输出下一步任务 JSON
  -> LLM 根据任务 JSON 调用 Spec/RTL/Testbench/Debug/Report Agent
```

例如当前状态是 `received`，`orchestrator.py run` 会输出：

```json
{
  "action": "spawn_agent",
  "agent": "Spec Agent",
  "task": "Extract a structured hardware spec from the user requirement.",
  "context": {"requirement": "..."}
}
```

LLM 根据这个任务包去调用对应 Agent 或生成结果。

#### Q4: LLM 只能调用 `orchestrator.py` 吗？

不是。LLM 仍可以直接调用 `hw_flow.py`、读写文件、修改代码、运行仿真、调用专用 Agent。

但完整工作流中应优先走 `orchestrator.py`，因为它负责：

- 保存和恢复状态
- 控制阶段推进
- 阻止跳过 spec 审批
- 管理仿真、重试和阻塞条件
- 输出明确的下一步任务包

#### Q5: “优先通过 orchestrator.py 走主流程” 写在哪里？

主要写在：

- `skills/build-hw-verify/agents/supervisor-agent.yaml`

关键规则包括：

- “Use it as your primary loop driver”
- “The state JSON file is your single source of truth”
- “Never skip the orchestrator”
- “You do NOT track state manually”

`SKILL.md` 中也有较弱描述：Supervisor 通过 `orchestrator.py` 驱动循环。
