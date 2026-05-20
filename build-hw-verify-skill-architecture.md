# build-hw-verify Skill 设计架构说明

## 1. 总体定位

`build-hw-verify` 是一个面向小型 RTL 设计与验证闭环的 Codex Skill。它的目标不是只生成一段 Verilog，而是把流程固化为：

1. 自然语言需求分析
2. 设计文档草案与用户确认
3. JSON 规格化描述
4. RTL 与 cocotb 测试生成
5. Icarus Verilog + cocotb 自动仿真
6. 日志分类、失败定位、有限次数迭代
7. 最终设计文档、RTL、验证代码、datasheet 和报告交付

当前实现是 repo-local Skill，位置是：

```text
skills/build-hw-verify/
├── SKILL.md
├── agents/openai.yaml
└── scripts/hw_flow.py
```

演示工程位置是：

```text
projects/demo1_multiplier/
├── spec.json
├── rtl/top.v
├── tests/test_top.py
├── docs/design.md
├── docs/datasheet.md
└── reports/
```

## 2. 架构分层

### 2.1 Skill 触发层

文件：`skills/build-hw-verify/SKILL.md`

`SKILL.md` 的 YAML frontmatter 提供 Skill 名称和触发描述：

- `name: build-hw-verify`
- `description: ... natural-language hardware requirements ... Verilog ... cocotb/Icarus simulation ...`

这让 agent 在用户提出“硬件设计”“Verilog”“cocotb 验证”“仿真报告”“datasheet”等任务时知道应该加载该 Skill。

### 2.2 Agent 工作流层

文件：`skills/build-hw-verify/SKILL.md`

这是给 agent 看的自然语言运行手册，核心作用是规定 agent 应该怎么做：

- 先分析自然语言需求，提取模块功能、接口、位宽、有符号性、时序延迟等。
- 设计不明确时先生成设计文档并让用户确认。
- 将确认后的设计转成 `spec.json`。
- 调用脚本生成 RTL、cocotb 测试、设计文档和 datasheet。
- 仿真失败时读取日志分类结果，再修改 RTL 或测试并重跑。
- 设置最大重试次数，避免无限循环。

所以 `SKILL.md` 是 agent 的行为规范，不是仿真执行引擎。

### 2.3 确定性工具层

文件：`skills/build-hw-verify/scripts/hw_flow.py`

这是可执行 Python 脚本，负责容易出错、需要稳定行为的部分：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec <spec.json> --out <project-dir> --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <project-dir> --timeout 60 --max-retries 3
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log <log-file>
```

脚本的核心能力：

- `doctor`：检查 Python、`cocotb`、cocotb runner、`iverilog`、`vvp`。
- `init-project`：根据 JSON spec 生成 RTL、cocotb 测试、设计文档、datasheet。
- `simulate`：运行 cocotb/Icarus 仿真，写入 `reports/attempt_*.log`、`reports/results.xml`、`reports/summary.json`。
- `analyze-log`：把日志分类为 `dependency`、`syntax`、`compile`、`missing-signal`、`assertion`、`timeout`、`no-results` 或 `unknown`。

### 2.4 工程产物层

演示工程由 `spec.json` 驱动生成。以 `demo1_multiplier` 为例：

- RTL：`rtl/top.v`
- 验证：`tests/test_top.py`
- 设计文档：`docs/design.md`
- Datasheet：`docs/datasheet.md`
- 报告：`reports/summary.json`、`reports/attempt_1.log`

其中 `spec.json` 是生成工程的结构化源头，agent 可以基于用户确认后的设计文档更新它。

## 3. Agent 怎么使用这个 Skill

典型流程如下：

1. 用户提出自然语言需求，例如“做一个 8bit 乘法器，输出 c=a*b，并用 cocotb 验证”。
2. Agent 因任务匹配 Skill 描述，加载 `build-hw-verify`。
3. Agent 阅读 `SKILL.md`，按里面的 workflow 提取需求并准备设计文档。
4. 用户确认设计文档后，agent 生成或更新 `spec.json`。
5. Agent 调用：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor
```

6. 环境满足后，agent 调用：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py init-project --spec projects/demo1_multiplier/spec.json --out projects/demo1_multiplier --force
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
```

7. 如果失败，agent 调用：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py analyze-log --log projects/demo1_multiplier/reports/attempt_1.log
```

8. Agent 根据分类结果修改 RTL 或测试，然后重新仿真，直到通过或达到最大重试次数。

## 4. 核心部分是什么

核心不是单一文件，而是三件事配合：

1. `SKILL.md`：规定 agent 的工程流程和决策边界。
2. `hw_flow.py`：提供可执行、可复用、可验证的自动化命令。
3. `spec.json`：把自然语言需求落成稳定的结构化设计规格。

如果只有 `SKILL.md`，agent 仍然可以靠自然语言指导去写 RTL 和测试，但仿真执行、日志解析、依赖检查、最大重试等行为会更依赖临场发挥，不够稳定。现在的设计把这部分下沉到了脚本里。

## 5. 是不是只用 SKILL.md 去自然语言引导 LLM

不是。

`SKILL.md` 确实是自然语言引导层，它告诉 agent：

- 什么时候用这个 Skill
- 先写设计文档再写代码
- 如何组织 JSON spec
- 什么时候跑 `doctor`
- 什么时候跑 `simulate`
- 仿真失败如何分类和迭代
- 最终交付哪些文件

但实际自动化能力在 `scripts/hw_flow.py` 中实现。脚本负责真实执行：

- 环境检查
- 工程生成
- 仿真调用
- PASS/FAIL 解析
- 报告落盘
- 失败类型分类
- 最大重试边界

因此这个 Skill 是“自然语言工作流 + 确定性脚本”的组合，而不是纯 prompt。

## 6. 有没有告诉 agent 它可以跑仿真

有，明确告诉了。

`SKILL.md` 中有三处直接要求 agent 跑仿真：

1. Workflow 第 4 步：

```text
Run hw_flow.py doctor before simulation.
```

2. Workflow 第 6 步：

```text
Run hw_flow.py simulate --project <project> --timeout 60 --max-retries 3.
```

3. Commands 章节给出了可直接运行的命令：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
```

另外 `hw_flow.py` 自身也实现了 `simulate` 子命令，会调用 demo 工程里的 cocotb runner。当前环境因为缺少 `cocotb`、`iverilog` 和 `vvp`，所以仿真没有真正跑起来，而是正确进入 `dependency` 分类并生成了报告：

```text
projects/demo1_multiplier/reports/attempt_1.log
projects/demo1_multiplier/reports/summary.json
```

需要安装或激活依赖后，agent 就可以运行完整仿真：

```bash
pip install cocotb
conda install -c conda-forge iverilog -y
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 3
```

## 7. 闭环边界

当前闭环是“agent 驱动 + 脚本辅助”的闭环：

- 脚本会检测失败并分类。
- Agent 根据分类结果决定修改 RTL、测试或文档。
- Agent 重新调用仿真。
- `--max-retries` 控制最大尝试次数，防止无限循环。

脚本本身不会自动重写 RTL。这是有意设计的：RTL 修改需要结合设计文档和用户意图，交给 agent 做更安全。

## 8. 当前实现状态

已实现：

- Repo-local Skill。
- 可执行 helper 脚本。
- 8-bit unsigned multiplier demo。
- RTL、cocotb 测试、design doc、datasheet。
- dependency / assertion 等日志分类。
- 仿真报告输出。

当前受限：

- 本机缺少 `cocotb`。
- 本机缺少 `iverilog` 和 `vvp`。
- 官方 Skill validator 依赖 `PyYAML`，当前 Python 环境未安装，所以 `quick_validate.py` 暂时无法运行。

