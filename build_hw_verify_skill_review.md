# build-hw-verify Skill 审查说明

审查对象：`skills/build-hw-verify/`

审查依据：`skill-creator` 的 `SKILL.md` 规范。

## 1. 这个工作区里哪一部分是 skill

这个工作区中的 Codex skill 是整个目录：

```text
skills/build-hw-verify/
├── SKILL.md
├── agents/openai.yaml
└── scripts/hw_flow.py
```

其中各部分的角色如下：

| 路径 | 是否属于 skill | 作用 |
| --- | --- | --- |
| `skills/build-hw-verify/SKILL.md` | 是，必需 | skill 的核心文件。包含 YAML frontmatter 和 Markdown 指令正文。 |
| `skills/build-hw-verify/SKILL.md` 的 frontmatter | 是，触发元数据 | `name` 和 `description` 是 Codex 判断是否调用 skill 的主要依据。 |
| `skills/build-hw-verify/SKILL.md` 的正文 | 是，触发后加载的指令 | Codex 只有在 skill 被触发后才读取这里的工作流、命令、失败处理和交付要求。 |
| `skills/build-hw-verify/scripts/hw_flow.py` | 是，可选 bundled resource | skill 携带的确定性辅助脚本，用来生成 RTL/cocotb 项目、检查环境、仿真和分析日志。 |
| `skills/build-hw-verify/agents/openai.yaml` | 是，推荐 metadata | UI 层使用的名称、简介、默认 prompt。不是主要触发逻辑。 |
| `projects/demo1_multiplier/` | 不是 skill 本体 | 这是 skill 产出的示例/项目目录，不是 skill 安装包的一部分。 |

## 2. 下载或安装为 Codex skill 后，哪一部分“变成 skill”

安装为 Codex skill 后，应该放到 Codex 可发现的 skills 目录中，例如：

```text
~/.codex/skills/build-hw-verify/
```

安装后真正被 Codex 识别为 skill 的仍然是整个 `build-hw-verify/` 文件夹。最小必需内容是：

```text
build-hw-verify/
└── SKILL.md
```

当前目录还额外提供：

```text
build-hw-verify/
├── agents/openai.yaml
└── scripts/hw_flow.py
```

这些会作为 skill 的附带资源一起存在。Codex 不会把 `projects/demo1_multiplier/` 当成这个 skill 的一部分，除非用户或打包流程显式把它放进 skill 目录。

## 3. Codex 的 skill 调用逻辑

根据 `skill-creator` 规范，skill 使用三层渐进加载：

1. Metadata：`name` 和 `description` 总是在上下文中，用来判断是否触发 skill。
2. `SKILL.md` 正文：只有 skill 触发后才加载。
3. Bundled resources：如 `scripts/`、`references/`、`assets/`，只有 Codex 判断需要时才读取或执行。

所以，“是不是先读下面这两行”这个问题的准确答案是：

Codex 的触发逻辑主要读取 frontmatter 里的 `name` 和 `description` 字段，而不是先读取整个正文。它看到的触发元数据是：

```yaml
name: build-hw-verify
description: Automate small RTL design and verification workflows from natural-language hardware requirements through design documentation, Verilog generation, cocotb/Icarus simulation, bounded failure iteration, and final Markdown datasheet delivery. Use when Codex needs to create or update hardware modules, cocotb tests, simulation reports, design docs, or datasheets for Verilog/SystemVerilog projects.
```

这两个字段决定 Codex 是否应该调用 `$build-hw-verify`。触发后，Codex 才读取 `SKILL.md` 余下的 Markdown 指令，例如 `Workflow`、`Commands`、`Failure Loop` 和 `Delivery Checklist`。

如果用户显式说“使用 `$build-hw-verify`”，会直接触发。即使用户没有显式点名，只要请求内容匹配 `description` 中的场景，比如“创建 Verilog 模块、写 cocotb 测试、跑 Icarus 仿真、生成 datasheet”，也应该触发。

## 4. 是否符合 skill-creator 要求

结论：结构基本符合要求。自动校验脚本未能完成，因为当前 Python 环境缺少 `yaml` 模块；手动检查未发现阻塞性结构问题。

| 检查项 | 结果 | 依据 |
| --- | --- | --- |
| skill 目录名等于 skill name | 通过 | 文件夹为 `build-hw-verify`，frontmatter 为 `name: build-hw-verify`。 |
| name 使用小写、数字、连字符 | 通过 | `build-hw-verify` 符合 hyphen-case，长度小于 64。 |
| 存在必需的 `SKILL.md` | 通过 | `skills/build-hw-verify/SKILL.md` 存在。 |
| frontmatter 存在 `name` 和 `description` | 通过 | `SKILL.md` 第 1-4 行包含 YAML frontmatter。 |
| frontmatter 不包含多余字段 | 通过 | 当前只有 `name` 和 `description`。 |
| description 同时说明功能和触发场景 | 通过 | 描述中包含 RTL、cocotb/Icarus、datasheet，以及 “Use when Codex needs to ...”。 |
| 正文不是触发说明堆砌，而是触发后执行指南 | 通过 | 正文包含 Overview、Workflow、JSON Spec、Commands、Failure Loop、Delivery Checklist。 |
| 正文保持精简 | 通过 | `SKILL.md` 共 104 行，低于规范建议的 500 行。 |
| bundled resource 被正文引用 | 通过 | `SKILL.md` 明确引用 `scripts/hw_flow.py` 和各命令。 |
| 推荐的 `agents/openai.yaml` 存在 | 通过 | 包含 `display_name`、`short_description`、`default_prompt`。 |
| 自动 quick_validate | 未完成 | 执行时报错：`ModuleNotFoundError: No module named 'yaml'`。这是当前校验环境缺少 PyYAML，不是 skill 文件本身的格式错误。 |

注意：`skill-creator` 规范说不要在 skill 目录内放额外 README、安装指南、审查文档等。因此本文档放在工作区根目录，而不是 `skills/build-hw-verify/` 内。

## 5. 这个 skill 要求 Codex 做什么

下面列出 skill 对 Codex 的主要要求，并给出对应的自然语言或代码依据。

### 5.1 从自然语言硬件需求开始分析接口和行为

对应自然语言：

```markdown
Analyze the natural-language request and extract module purpose, operation, ports, widths, signedness, latency, reset/clock needs, and acceptance criteria.
```

含义：Codex 不能直接盲写 RTL，需要先解析模块目的、操作、端口、位宽、有符号性、时序/组合逻辑、复位/时钟需求和验收标准。

### 5.2 必要时先写设计文档，并让接口/行为稳定后再写 RTL

对应自然语言：

```markdown
Draft a design document before writing RTL when user intent is incomplete or the design has more than trivial combinational behavior. Show the document and incorporate user edits until the interface and behavior are stable.
```

含义：用户需求不完整或设计超过简单组合逻辑时，Codex 要先产出设计文档，不能直接进入代码生成。

### 5.3 把批准后的设计转换成 JSON spec

对应自然语言：

```markdown
Convert the approved design to a JSON spec. Keep this spec as the single source for generated demo scaffolds.
```

对应 schema 示例：

```json
{
  "module_name": "top",
  "language": "verilog",
  "ports": [
    {"name": "a", "direction": "input", "width": 8},
    {"name": "b", "direction": "input", "width": 8},
    {"name": "c", "direction": "output", "width": 16}
  ],
  "operation": {
    "kind": "mul",
    "expression": "c = a * b",
    "latency": "combinational"
  }
}
```

脚本中对应的校验代码要求生成项目时必须是两个输入和一个输出：

```python
if len(inputs) != 2 or len(outputs) != 1:
    raise SystemExit("generated projects require exactly two inputs and one output")
```

### 5.4 仿真前必须检查环境

对应自然语言：

```markdown
Run `hw_flow.py doctor` before simulation. If dependencies are missing, report exact install commands instead of silently skipping verification.
```

脚本中的检查对象：

```python
for module_name in ("cocotb_tools.runner", "cocotb.runner"):
    ...
for command in ("iverilog", "vvp"):
    path = shutil.which(command)
```

脚本给出的依赖安装提示：

```python
DEPENDENCY_HINTS = [
    "pip install cocotb",
    "conda install -c conda-forge iverilog -y",
]
```

当前实际运行 `doctor` 的结果是：Python 存在，但缺少 `cocotb`、cocotb runner、`iverilog` 和 `vvp`。

### 5.5 生成或更新 RTL、cocotb 测试、设计文档和 datasheet

对应自然语言：

```markdown
Generate or update RTL, cocotb tests, design docs, and datasheet. Prefer simple synthesizable Verilog for small modules unless the user explicitly asks for SystemVerilog.
```

脚本中 `render_project` 的产物：

```python
return {
    Path("rtl/top.v"): render_rtl(spec),
    Path("tests/test_top.py"): render_cocotb_test(spec),
    Path("docs/design.md"): render_design_doc(spec),
    Path("docs/datasheet.md"): render_datasheet(spec),
}
```

### 5.6 默认用 Icarus/cocotb 跑仿真，并设置超时和重试

对应自然语言：

```markdown
Run `hw_flow.py simulate --project <project> --timeout 60 --max-retries 3`.
```

脚本中的命令入口：

```python
sim_parser = subparsers.add_parser("simulate", help="run cocotb/Icarus simulation")
sim_parser.add_argument("--timeout", type=int, default=60, help="timeout per attempt in seconds")
sim_parser.add_argument("--max-retries", type=int, default=3, help="maximum simulation attempts")
```

### 5.7 失败后先分类日志，再修改 RTL 或测试

对应自然语言：

```markdown
If simulation fails, run `hw_flow.py analyze-log --log <log>`, inspect the classified failure, edit RTL or tests, and rerun.
```

失败分类要求：

```markdown
- `dependency`: install or activate the missing tool; do not change RTL.
- `syntax` or `compile`: fix malformed Verilog, missing modules, invalid top names, or unsupported language options.
- `missing-signal`: align the cocotb test with the RTL port names or update the RTL interface to match the approved doc.
- `assertion`: compare expected behavior against the approved doc, then patch RTL or tests.
- `timeout`: inspect clocks, resets, waits, and deadlocks; keep cocotb test timeouts.
- `no-results`: inspect simulator startup and cocotb runner configuration.
```

脚本中对应的日志分类代码：

```python
checks = [
    ("dependency", r"(ModuleNotFoundError: No module named 'cocotb'|..."),
    ("syntax", r"(syntax error|malformed statement|invalid module item|...)"),
    ("missing-signal", r"(Unable to find.*handle|has no attribute|...)"),
    ("timeout", r"(TIMEOUT:|TimeoutExpired|SimTimeoutError|timed out)"),
    ("no-results", r"(Results file .* not found|results\.xml was not written|...)"),
    ("assertion", r"(AssertionError[^\n]*|ERROR: Failed \d+ of \d+ tests|...)"),
    ("compile", r"(Process '.?iverilog.?'.*error|iverilog.*error|...)"),
]
```

### 5.8 不超过 retry budget

对应自然语言：

```markdown
Do not exceed the configured `--max-retries`. If a failure remains after the retry budget, deliver the latest classification, log path, and unresolved hypothesis.
```

含义：Codex 不能无限循环修复，应当在配置的最大重试次数后停止并交付失败分类、日志路径和当前判断。

### 5.9 最终交付内容

对应自然语言：

```markdown
For each completed project, provide:

- Approved design document in `docs/design.md`
- RTL source under `rtl/`
- Cocotb verification under `tests/`
- Datasheet in `docs/datasheet.md`
- Simulation logs and summary under `reports/`
- Clear statement of whether simulation passed, failed, or could not run because dependencies were missing
```

含义：最终回答不能只说“代码写好了”，必须明确交付设计文档、RTL、测试、datasheet、日志/summary 和仿真状态。

## 6. 建议

1. 若要完成自动校验，给当前 Python 环境安装 PyYAML 后运行：

```bash
python3 /home/enovo/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/build-hw-verify
```

2. 若要真实运行硬件验证流程，还需要安装或激活：

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
```

3. 当前 skill 的结构可以作为 Codex skill 分发；打包时应包含 `SKILL.md`、`agents/openai.yaml`、`scripts/hw_flow.py`，不要把本审查文档放进 skill 目录内。
