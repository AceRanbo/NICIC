# .claude 目录结构说明

本目录是 **Claude Code** 的项目级配置目录。所有配置仅对当前项目生效。

---

## 📁 目录结构总览

```
.claude/
├── settings.json          # 项目级设置
├── settings.local.json    # 本地设置（不提交到 Git）
├── commands/              # 自定义斜杠命令
├── agents/                # 自定义 Agent 定义
├── skills/                # 自定义技能
├── workflows/             # 工作流脚本
├── plans/                 # Plan Mode 生成的计划文件
├── hooks/                 # Hook 脚本
├── memory/                # 项目级持久记忆
└── README.md              # 本说明文件
```

---

## 📄 顶层文件

### `settings.json`
**用途**：项目级配置文件，定义权限、Hook、环境变量等。

**常见配置项**：
- `permissions`：允许 / 拒绝的工具调用权限
- `hooks`：在特定事件触发时执行的脚本
- `env`：项目级环境变量
- `model`：项目默认使用的模型

**特点**：应提交到 Git，团队共享。

### `settings.local.json`
**用途**：用户本地配置，覆盖 `settings.json` 中的同名项。

**特点**：**不应提交到 Git**（建议加入 `.gitignore`），适合存放个人偏好和敏感信息。

---

## 📁 子目录详解

### `commands/` — 自定义斜杠命令
**用途**：定义项目专属的 `/` 命令，在 Claude Code 对话中直接调用。

**文件格式**：每个 `.md` 文件代表一条命令，文件名即命令名。

**示例**：
```
commands/
├── deploy.md      →  /deploy 触发部署流程
├── lint.md        →  /lint 运行代码检查
└── test.md        →  /test 运行测试套件
```

### `agents/` — 自定义 Agent 定义
**用途**：定义项目专属的子 Agent，包含特定的系统提示、工具集和模型配置。

**文件格式**：`.md` 或 `.yaml` 文件，通过 frontmatter 配置模型、工具等。

**示例**：
```
agents/
├── code-reviewer.md      # 代码审查专用 Agent
├── test-writer.md        # 测试编写专用 Agent
└── doc-generator.md      # 文档生成专用 Agent
```

**调用方式**：通过 `Agent` 工具指定 `agent_type` 或在对话中引用。

### `skills/` — 自定义技能
**用途**：打包特定领域的知识、工作流程和指令集，通过 `/skill-name` 调用。

**文件格式**：包含 `SKILL.md`（技能定义）和相关资源文件。

**示例**：
```
skills/
├── build-hw-verify/      # 硬件验证技能
│   ├── SKILL.md
│   ├── skill.yaml
│   └── scripts/
└── my-custom-skill/      # 自定义技能
    └── SKILL.md
```

**调用方式**：`/skill-name` 或通过 `Skill` 工具。

### `workflows/` — 工作流脚本
**用途**：存放多 Agent 编排的工作流脚本，用于复杂的并行 / 流水线任务。

**文件格式**：`.js` 或 `.ts` 文件，使用 `agent()`、`parallel()`、`pipeline()` 等 API。

**示例**：
```
workflows/
├── code-review.js        # 多维度代码审查工作流
├── migration.js          # 代码迁移工作流
└── security-audit.js     # 安全审计工作流
```

**调用方式**：通过 `Workflow` 工具按名称引用。

### `plans/` — Plan Mode 计划文件
**用途**：Plan Mode 自动生成和读取的实现计划文件。

**文件格式**：Markdown 文件，包含任务分解、架构决策和实现步骤。

**特点**：
- 由 `EnterPlanMode` / `ExitPlanMode` 工具自动管理
- 文件名通常以时间戳或任务名命名
- 可手动创建供 Plan Mode 加载

### `hooks/` — Hook 脚本
**用途**：存放 `settings.json` 中 hooks 配置引用的外部脚本。

**特点**：
- 支持任意可执行脚本（bash、python 等）
- 由 hooks 配置通过路径引用
- 适合复杂 hook 逻辑，避免在 settings.json 中内联长脚本

**常见 Hook 事件**：
- `PreToolUse` / `PostToolUse` — 工具调用前后
- `Notification` — 桌面通知触发
- `Stop` — Agent 响应结束时

### `memory/` — 项目级持久记忆
**用途**：存放跨会话持久化的项目知识，每个文件记录一条事实。

**文件格式**：Markdown 文件，带 YAML frontmatter（`name`、`description`、`metadata`）。

**示例**：
```
memory/
├── architecture.md       # 项目架构约定
├── coding-style.md       # 编码风格偏好
└── MEMORY.md             # 记忆索引
```

**特点**：在每次对话开始时自动加载到上下文中。

---

## 🔧 快速上手

1. **团队共享**：将 `settings.json`、`commands/`、`agents/`、`skills/` 提交到 Git
2. **个人配置**：使用 `settings.local.json`，不要提交
3. **添加命令**：在 `commands/` 中创建 `.md` 文件
4. **添加技能**：在 `skills/` 中创建子目录，包含 `SKILL.md`
