# Orchestrator 说明

## 概述

`orchestrator.py` 是 build-hw-verify skill 的确定性工作流引擎，位于 `scripts/orchestrator.py`，配套测试为 `scripts/test_orchestrator.py`。

## 定位

它是 **AI Supervisor 和确定性工具层之间的桥梁**。处理流程中所有可确定化步骤，只在需要 AI 判断的节点停下来并给出结构化指令。

```
AI Supervisor ←→ orchestrator.py ←→ hw_flow.py（工具脚本）
```

## 核心命令

| 命令 | 作用 |
|------|------|
| `orchestrator init` | 创建新状态文件和项目目录 |
| `orchestrator run` | 自动推进到下一个需要 AI 的步骤 |
| `orchestrator advance` | AI 产出结果后，喂回状态并推进 |
| `orchestrator apply-fix` | AI 诊断完失败后，自动应用修复到文件 |
| `orchestrator status` | 查看当前进度 |

## 工作流程

```
orchestrator run
  → 自动执行 doctor、init-project、simulate 等确定性步骤
  → 遇到需要 AI 的步骤时，打印结构化指令告诉 Agent 该做什么
  → Agent 产出结果后，orchestrator advance 吸收结果，继续推进
  → 自动管理重试次数、重复失败检测、状态持久化
```

## 优点

### 1. 流程可靠

由引擎控制步骤顺序，不会因 Agent 记忆不完整而漏步或跳步。

### 2. 状态持久化

每一步都保存状态到 JSON 文件，即使会话中断也能从断点恢复。

### 3. 精确的重试控制

重试上限和重复失败检测由代码强制，不会因 Agent 疏忽而无限循环。

### 4. 结构化 AI 交互

在需要 AI 介入的节点，输出标准化的 prompt package，告诉 Supervisor 调用哪个 agent、传入什么上下文。

### 5. 可测试

`test_orchestrator.py`（13 个测试）覆盖了初始化、阶段推进、AI 门控、重试耗尽、修复应用等全部流程，行为可验证。

## 缺点

### 1. 灵活性下降

Agent 无法根据实际情况调整流程。比如仿真失败后发现是依赖没装，也必须走完整 Debug → 修复 → 重跑流程，不能直接跳到安装依赖。

### 2. 维护成本增加

多了一个约 300 行的 Python 文件需要维护，其状态机逻辑需要与 `SKILL.md` 和 `workflow.yaml` 保持一致。

### 3. 引入耦合

`orchestrator.py` 通过 `import hw_flow` 直接耦合了 `hw_flow.py`，且硬编码了对"简单运算"的判断逻辑。如果 `hw_flow.py` 支持更多运算类型，`orchestrator.py` 也需要同步更新。

### 4. 学习成本

Agent 需要理解如何调用 `orchestrator.py` 的命令行接口并解析其输出的结构化 JSON，而不是只读自然语言文档就能干活。

### 5. 简单场景变重

小任务（如 8-bit 加法器）原来 3 步完成，现在也要走全套状态机。

## 适用场景

- 结构化强的工程流程（如硬件验证）
- 步骤间有硬性依赖（没 spec 就不能生成 RTL）
- 需要在多轮 Agent 交互间保持状态一致性
- 需要可重现、可测试的流程控制
