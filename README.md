# build-hw-verify Skill

一个 Codex Skill，用多 Agent 协作把自然语言硬件需求变成经过仿真验证的 Verilog RTL、cocotb 测试、设计文档和数据手册。

架构：**Supervisor 主控 + 6 个专家 Agent (agents-as-tools) + 确定性脚本**。

```
User → Supervisor → [Spec → RTL → Testbench → Sim → Debug ⇄ Report] → 交付
```

## 安装为 Codex Skill

```bash
# 克隆到 Codex 的 skills 目录
git clone https://github.com/Sakuralispa/cocotb.git ~/.codex/skills/build-hw-verify
```

或者克隆到项目内作为 repo-local skill：

```bash
git clone https://github.com/Sakuralispa/cocotb.git
# skills/build-hw-verify/ 目录即 skill 本体
```

## Skill 包含什么

| 路径 | 用途 |
|------|------|
| `SKILL.md` | Supervisor 编排手册 —— 状态机、路由表、Agent 调用协议 |
| `ARCHITECTURE.md` | 完整架构设计（为什么选 agents-as-tools、各 Agent 职责边界） |
| `workflow.yaml` | 形式化状态机（8 状态 + 回边 + 终止条件） |
| `agents/` | 7 个 Agent 定义（supervisor + 6 个 specialist） |
| `scripts/hw_flow.py` | 确定性工具层 —— doctor / init-project / simulate / analyze-log |

## 多 Agent 协作方式

采用 **主 agent 控制子 agent** 模式（不搞群聊 / handoff）：

- **Supervisor** 拥有全部状态和决策权
- 6 个 specialist agent 通过 `Agent` tool 以 agents-as-tools 方式调用
- 每个 specialist 是无状态的 —— Supervisor 注入最小上下文，specialist 只返回结果
- 工作流是确定性的有向图，唯一的循环是 `SIM_FAILED → Debug → 修复 → 重试`（最多 3 次）

```
RECEIVED → SPEC_DRAFT → SPEC_APPROVED → CODE_GEN → SIM_RUNNING
                                                        ├── PASS → REPORT_DONE → DELIVERED
                                                        └── FAIL → DEBUG → CODE_GEN (≤3)
```

## 环境依赖

Skill 本身不需要额外 Python 包。但要跑仿真，目标机器需要：

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

Agent 应先跑 `hw_flow.py doctor` 检查，缺依赖时上报而不是静默跳过。

## 触发条件

当用户提出以下任务时自动加载此 Skill：

- 从自然语言创建 / 修改 Verilog/SystemVerilog 模块
- 写 cocotb 验证测试
- 跑 Icarus 仿真
- 生成硬件设计文档、数据手册、仿真报告
- 调试 RTL 仿真失败

## 示例工程

`projects/demo1_multiplier/` — 8 位无符号组合乘法器，已通过仿真验证。
