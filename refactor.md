# 重构说明

## 概述

对 `skills/build-hw-verify/` 目录进行了结构化重组（TASK-001），从原来的扁平结构变为分层模块化结构。

## 主要变化

### 1. `openai.yaml` → `skill.yaml`（根目录）

- **变化**：从 `agents/` 目录移出，重命名为 `skill.yaml`
- **原因**：`openai.yaml` 的内容是 skill 元数据（display_name、description、default_prompt），不是 agent 定义。放在 `agents/` 下会误导人以为有个 "openai" agent

### 2. 新增 `docs/` 目录

- **变化**：将 `ARCHITECTURE.md` 和 `VALIDATION.md` 从根目录移入 `docs/`
- **原因**：根目录只保留入口文件（SKILL.md、skill.yaml、workflow.yaml），补充文档归类存放，层次清晰

### 3. 新增 `schemas/` 目录

- **变化**：从 SKILL.md 中提取 JSON Schema，独立为 `schemas/spec.schema.json`
- **优点**：
  - 机器可验证，agent 和脚本可直接引用
  - 单一真相源，避免 SKILL.md、spec-agent.yaml、hw_flow.py 三处各维护一份
  - Schema 变更可独立追踪

### 4. 新增 `templates/` 目录

- **变化**：将 `hw_flow.py` 中的 f-string 模板提取为 4 个 Jinja2 模板文件
- **优点**：
  - 关注点分离：hw_flow.py 不再混合业务逻辑和模板渲染
  - 可编辑性：编辑 80 行 Verilog 模板比在 Python 字符串中调试转义容易得多
  - 支持 jinja2 不可用时回退到 f-string（graceful degradation）

### 5. 新增 `examples/` 目录

- **变化**：提供 `workflow_script_example.js` 和 `agent_invocation_examples.md`
- **优点**：降低上手门槛，用户有可直接 copy-paste 运行的模板

### 6. 新增 `orchestrator.py` 和 `test_orchestrator.py`

- **变化**：新增确定性工作流引擎，作为 AI Supervisor 和工具层之间的桥梁
- **优点**：
  - 确定性步骤自动执行，不会遗漏
  - 状态 JSON 持久化，支持断点续跑
  - 自动管理重试上限和重复失败检测
  - AI 介入点由引擎精确控制，输出结构化 prompt 指令

### 7. SKILL.md 路径引用更新

- **变化**：目录结构说明、Schema 引用路径等全部对齐新结构

## 重构优点总结

| 方面 | 重构前 | 重构后 |
|------|--------|--------|
| 目录结构 | 扁平，文件散落在根目录 | 分层，功能归类到子目录 |
| 模板管理 | 嵌入 Python f-string，难以编辑 | 独立 .j2 文件，语法高亮、易维护 |
| Schema 管理 | 散落在多个文件中 | 单一 JSON Schema，可验证、可引用 |
| 上手难度 | 无使用示例 | 提供 Workflow 脚本和 Agent 调用示例 |
| 流程控制 | Agent 自己看文档决定步骤 | Orchestrator 强制执行，不跳步 |
| 状态管理 | 纯上下文记忆，易丢失 | JSON 持久化，断点可续跑 |
| 元数据位置 | 错放在 agents/ 目录 | 独立为 skill.yaml，语义清晰 |

## 向后兼容

- `hw_flow.py` 的 `init-project`、`simulate`、`doctor`、`analyze-log` 命令接口不变
- `test_state.py` 26/26 通过
- `test_orchestrator.py` 13/13 通过
