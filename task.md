# 任务文档

> 此文件用于向 Skill 设计师分配任务。每条任务包含状态标记和详细描述。

## 当前任务

### TASK-001: 重构 skills/build-hw-verify 文件夹结构

- **状态**: completed
- **优先级**: high
- **描述**: 对 `skills/build-hw-verify/` 目录进行结构化重组，使其更模块化、可维护、对用户友好。

#### 当前结构

```
skills/build-hw-verify/
├── SKILL.md
├── ARCHITECTURE.md
├── VALIDATION.md
├── workflow.yaml
├── agents/
│   ├── spec-agent.yaml
│   ├── rtl-agent.yaml
│   ├── testbench-agent.yaml
│   ├── simulation-agent.yaml
│   ├── debug-agent.yaml
│   ├── report-agent.yaml
│   ├── supervisor-agent.yaml
│   └── openai.yaml          ← 错放：是 skill 元数据，不是 agent 定义
└── scripts/
    ├── hw_flow.py
    ├── state.py
    └── test_state.py
```

#### 目标结构

```
skills/build-hw-verify/
├── SKILL.md                     ← 入口：skill 定义
├── skill.yaml                   ← skill 元数据（从 agents/openai.yaml 移出重命名）
├── workflow.yaml                ← 状态机定义
├── docs/                        ← 补充文档
│   ├── ARCHITECTURE.md
│   └── VALIDATION.md
├── agents/                      ← 专家 agent 定义（只放 agent YAML）
│   ├── spec-agent.yaml
│   ├── rtl-agent.yaml
│   ├── testbench-agent.yaml
│   ├── simulation-agent.yaml
│   ├── debug-agent.yaml
│   ├── report-agent.yaml
│   └── supervisor-agent.yaml
├── schemas/                     ← [新增] 结构化 schema 定义
│   └── spec.schema.json         ← 从 SKILL.md 提取，独立 JSON Schema
├── templates/                   ← [新增] 代码生成模板
│   ├── rtl_top.v.j2             ← 从 hw_flow.py render_rtl() 提取
│   ├── test_top.py.j2           ← 从 hw_flow.py render_cocotb_test() 提取
│   ├── design.md.j2             ← 从 hw_flow.py render_design_doc() 提取
│   └── datasheet.md.j2          ← 从 hw_flow.py render_datasheet() 提取
├── examples/                    ← [新增] Agent 脚本示例与模板
│   ├── workflow_script_example.js   ← Workflow 脚本示例
│   └── agent_invocation_examples.md ← 各 agent 调用示例
└── scripts/                     ← 确定性工具层
    ├── hw_flow.py               ← 需更新：引用 templates/ 下的模板
    ├── state.py
    └── test_state.py
```

#### 各新增/变更项的详细说明及理由

##### 1. `examples/` — Agent 脚本示例模板（用户明确要求）

| 文件 | 内容 |
|------|------|
| `workflow_script_example.js` | 完整的 Workflow 脚本示例，展示如何用 `pipeline()` + `agent()` 将 spec-agent → rtl-agent → testbench-agent → simulation-agent → debug-agent → report-agent 编排为一个可运行的 Workflow |
| `agent_invocation_examples.md` | 每个 agent 的独立调用示例（直接通过 Agent tool 调用），包含输入上下文模板和预期输出格式 |

**理由**：
- 当前 SKILL.md 的 "Agent Spawning Reference" 只有纯文本 prompt 片段，没有可执行的 Workflow script 示例
- 用户需要一个 copy-paste 即可运行的模板来快速上手
- Workflow script 示例能展示 `pipeline()` vs `parallel()` 的选择、schema 注入、phase 标记等最佳实践

##### 2. `schemas/` — 独立 Schema 定义

将 `spec.json` 的 JSON Schema 从 SKILL.md 内嵌代码块提取为 `schemas/spec.schema.json`。

**理由**：
- **机器可验证**：hw_flow.py 的 `validate_spec()` 是手写校验逻辑，改用 JSON Schema 验证更标准、更完整
- **Agent 可直接引用**：Spec Agent 的 system_prompt 可直接引用 `$ref: schemas/spec.schema.json`
- **单一真相源**：避免 SKILL.md、spec-agent.yaml、hw_flow.py 三处各维护一份 schema 描述
- **版本可追踪**：schema 变更独立于文档变更，git diff 更有意义

##### 3. `templates/` — 代码生成模板

将 `hw_flow.py` 中 ~150 行的 f-string 模板（`render_rtl`, `render_cocotb_test`, `render_design_doc`, `render_datasheet`）提取为独立 `.j2` 模板文件。

**理由**：
- **关注点分离**：hw_flow.py 当前混合了业务逻辑（环境检查、仿真执行、日志分析）和模板渲染，违反单一职责
- **可编辑性**：编辑一个 80 行的 Verilog 模板比在 Python 字符串中调试转义和缩进容易得多
- **可复用**：模板可被 hw_flow.py（确定性生成）和 Agent（AI 辅助生成）共同引用
- **可测试**：可以独立对模板进行渲染测试，不依赖完整仿真环境

##### 4. `docs/` — 文档归类

将 `ARCHITECTURE.md` 和 `VALIDATION.md` 移入 `docs/` 子目录。

**理由**：
- 根目录当前有 4 个 .md/.yaml 文件，加上新增的 schemas/templates/examples 会更杂乱
- SKILL.md 是入口，workflow.yaml 是配置，它们属于根级别；架构和验证文档是补充阅读材料
- 符合常见开源项目惯例（docs/ 放深度文档）

##### 5. `openai.yaml` 重定位与重命名

将 `agents/openai.yaml` 移出 `agents/` 目录，重命名为 `skill.yaml` 放在根目录。

**理由**：
- `openai.yaml` 的内容是 skill 元数据（display_name, description, default_prompt），不是 agent 定义
- 放在 `agents/` 下会让人误以为还有一个叫 "openai" 的 agent
- 重命名为 `skill.yaml` 更语义化，表明这是 skill 级别的接口声明

#### 验收标准

- [x] `docs/` 目录存在，包含 ARCHITECTURE.md 和 VALIDATION.md
- [x] `schemas/spec.schema.json` 是合法的 JSON Schema（可用 `check-jsonschema` 验证）
- [x] `templates/` 目录包含 4 个 `.j2` 模板，`hw_flow.py` 改为从模板文件加载（使用 `jinja2`）
- [x] `examples/` 目录包含 `workflow_script_example.js` 和 `agent_invocation_examples.md`
- [x] `agents/openai.yaml` 已移到根目录并重命名为 `skill.yaml`
- [x] `agents/` 目录只包含 7 个 agent YAML 文件（spec/rtl/testbench/simulation/debug/report/supervisor）
- [x] SKILL.md中的路径引用已更新
- [x] `python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec <spec> --out <dir> --force` 行为不变
- [x] `python3 skills/build-hw-verify/scripts/test_state.py` 全部通过

#### 备注

- 重构以向后兼容为原则：现有的 `init-project`、`simulate`、`doctor`、`analyze-log` 命令接口不变
- `jinja2` 是 Python 标准模板库，不引入新的重量级依赖
- 如果 `jinja2` 不可用，`hw_flow.py` 应回退到内置的 f-string 模板（graceful degradation）
