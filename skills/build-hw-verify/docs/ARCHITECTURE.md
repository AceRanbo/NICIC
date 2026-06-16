# build-hw-verify 多 Agent 协作架构

> Repo: <https://github.com/Sakuralispa/cocotb>

## 1. 架构选型

基于 "主 agent 控制子 agent + graph workflow" 模式。这与 ChatGPT 讨论的结论一致：
**工程自动化场景优先用 supervisor + agents-as-tools + workflow graph，不做完全无中心。**

### 为什么不用其他模式

| 模式 | 为什么不用 |
|------|-----------|
| 完全无中心群聊 | 成本高、容易绕圈、输出不稳定、debug 困难 |
| Handoff | 控制权转移，不适合需要主控收敛的闭环流程 |
| 纯 prompt 单 agent | 上下文太长、职责混乱、难以复用 |

## 2. 整体架构

```
User (自然语言需求)
    │
    ▼
┌──────────────────────────────────────┐
│        Supervisor Agent (主控)        │
│  - 任务分解与路由                      │
│  - 状态跟踪 (spec/rtl/test/result)    │
│  - 重试决策 (≤ max_retries)           │
│  - 最终交付收敛                       │
└──────────┬───────────────────────────┘
           │ agents-as-tools 调用
           ▼
┌──────────────────────────────────────────────────┐
│              Specialized Agents                   │
│                                                   │
│  ┌─────────┐  ┌─────────┐  ┌────────────────┐   │
│  │  Spec   │  │   RTL   │  │   Testbench    │   │
│  │  Agent  │  │  Agent  │  │     Agent      │   │
│  └────┬────┘  └────┬────┘  └───────┬────────┘   │
│       │            │               │             │
│  ┌────┴────────────┴───────────────┴────────┐   │
│  │          Simulation Agent                │   │
│  │    (调用 hw_flow.py + Verilator)          │   │
│  └────────────────┬─────────────────────────┘   │
│                   │                              │
│  ┌────────────────┴─────────────────────────┐   │
│  │         Debug Agent (失败时)              │   │
│  │    (分析日志 → 定位根因 → 修复建议)        │   │
│  └────────────────┬─────────────────────────┘   │
│                   │                              │
│  ┌────────────────┴─────────────────────────┐   │
│  │         Report Agent (通过时)             │   │
│  │    (设计文档 + 数据手册 + 仿真报告)        │   │
│  └──────────────────────────────────────────┘   │
└──────────────────────────────────────────────────┘
           │
           ▼
┌──────────────────────────────────────┐
│      确定性工具层 (hw_flow.py)        │
│  - doctor: 环境检查                   │
│  - init-project: 工程生成             │
│  - simulate: 仿真执行                 │
│  - analyze-log: 日志分类              │
└──────────────────────────────────────┘
```

## 3. Agent 调用方式：Agents as Tools

这是 ChatGPT 讨论中推荐的最稳定模式：

```
Supervisor                    Specialist Agent
    │                              │
    │  1. 构造上下文+任务            │
    │─────────────────────────────→│
    │                              │
    │  2. Agent 执行推理/生成       │
    │                              │
    │  3. 返回结构化结果            │
    │←─────────────────────────────│
    │                              │
    │  4. Supervisor 验证+决策      │
    │                              │
```

关键特征：
- Specialist agent 无权调用其他 agent
- Supervisor 保持对话控制权和状态
- 每次调用是一次无状态的函数调用（上下文由 supervisor 注入）
- Specialist 只负责单一职责的计算/生成

## 4. 各 Agent 详细设计

### 4.1 Spec Agent — 需求规格化

```
输入: 用户自然语言需求
输出: 结构化 spec.json
职责:
  - 提取模块名称、功能描述
  - 推断端口 (名称/方向/位宽)
  - 提取行为类型、接口语义、时序/协议约束
  - 判断有符号/无符号
  - 判断组合逻辑/时序逻辑
  - 推断延迟 (combinational / N cycles)
  - 设计测试策略 (定向 + 随机)
边界:
  - 不确定时标注 TODO，不猜测
  - 不确定或未说明的行为明确标注 TODO
```

### 4.2 RTL Agent — SystemVerilog 代码生成

```
输入: 已批准的 spec.json
输出: 可综合单/多文件 SystemVerilog
职责:
  - 按 spec 生成模块声明和端口
  - 实现操作逻辑
  - 处理有符号/无符号语义
  - 生成 timescale 和注释
边界:
  - 只生成可综合代码
  - 仅输出 SystemVerilog `.sv` 文件
  - 对多文件设计使用 `// FILE: rtl/<name>.sv` 协议
  - 不添加未在 spec 中定义的端口
```

### 4.3 Testbench Agent — cocotb 验证代码生成

```
输入: spec.json + RTL 代码
输出: cocotb Python 测试文件集合，必须包含 `tests/test_top.py` runner
职责:
  - 生成 DUT 实例化代码
  - 定向测试用例
  - 随机测试用例 (可配置种子和数量)
  - 参考模型 (Python 实现期望行为)
  - 边界条件覆盖
边界:
  - 测试超时设置合理
  - 错误信息包含实际值和期望值
```

### 4.4 Simulation Agent — 仿真执行

```
输入: 项目目录路径
输出: 仿真结果 (pass/fail + 日志路径 + 统计)
职责:
  - 调用 hw_flow.py doctor 检查环境
  - 调用 hw_flow.py simulate 执行仿真
  - 解析 results.xml
  - 返回结构化 SimResult
工具:
  - Bash: python3 skills/build-hw-verify/scripts/hw_flow.py doctor
  - Bash: python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project <dir> --timeout 60 --max-retries 3
边界:
  - 不修改 RTL 或测试代码
  - 环境依赖缺失时上报，不自行安装
```

### 4.5 Debug Agent — 失败分析与修复

```
输入: 仿真日志 + RTL + 测试代码 + spec.json
输出: 根因分类 + 修复建议 + 修复后的代码
职责:
  - 调用 hw_flow.py analyze-log 做初步分类
  - 按 Failure Loop 分类处理:
    dependency → 不上报修复，要求安装依赖
    syntax/compile → 修复 SystemVerilog 语法
    missing-signal → 对齐端口名
    assertion → 对比期望行为，修补 RTL 或测试
    timeout → 检查时钟/复位/死锁
    no-results → 检查仿真器配置
  - 只输出修改建议，由 Supervisor 决定是否应用
边界:
  - 不直接修改文件（由 Supervisor 执行 Edit）
  - 不确定时给出多种假设和验证方案
```

### 4.6 Report Agent — 文档与报告生成

```
输入: spec.json + RTL + 测试代码 + 仿真结果
输出: 设计文档 + 数据手册 + 仿真摘要
职责:
  - 生成 docs/design.md (接口/行为/验证策略/验收标准)
  - 生成 docs/datasheet.md (端口/功能/时序/验证)
  - 生成交付清单检查
边界:
  - 不修改 RTL 或测试代码
  - 基于已确认的 spec 和实际仿真结果生成
  - 不生成流程 knowledge 或 skill 改进建议；这些是 Supervisor 的 Report 阶段产物
```

### 4.7 Supervisor Report 复盘产物

```
输入: agent 交互摘要 + 失败历史 + Debug 修复记录 + 最终仿真结果 + skill 问题观察
输出: knowledge + skill 改进建议
职责:
  - 生成 skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<timestamp>.md
  - 生成 skills/build-hw-verify/Improvements/improvement_<taskname>_<timestamp>.md
  - 管理 Improvements/history 归档规则
边界:
  - 不让 Report Agent 生成复盘产物
  - knowledge 和 improvement 必须来自 Supervisor 对整个流程的复盘
```

## 5. Workflow 图

```
                        ┌─────────────┐
                        │  User Input  │
                        └──────┬──────┘
                               │
                               ▼
                        ┌─────────────┐
                        │  Spec Agent │
                        └──────┬──────┘
                               │ spec.json written for review
                               ▼
                     ┌─────────────────┐
                     │ User Approval?  │
                     └────┬───────┬────┘
                          │ Yes   │ No → 修改 spec → 重新确认
                          ▼       │
                   ┌─────────────┐│
                   │  RTL Agent  ││
                   └──────┬──────┘│
                          │       │
                          ▼       │
                   ┌─────────────┐│
                   │  TB Agent   ││
                   └──────┬──────┘│
                          │       │
                          ▼       │
                   ┌─────────────┐│
                   │  Sim Agent  ││
                   └──────┬──────┘│
                          │       │
                    ┌─────┴─────┐│
                    │ PASS?     ││
                    └─┬──────┬─┘│
                      │Yes   │No│
                      ▼      ▼  │
               ┌──────────┐ ┌──────────┐
               │ Report   │ │ Debug    │
               │ Agent    │ │ Agent    │
               └────┬─────┘ └────┬─────┘
                    │            │ fix_plan
                    ▼            ▼
               ┌──────────┐ ┌──────────────┐
               │ Deliver  │ │ Retry < max? │
               │ 交付     │ └──┬───────┬───┘
               └──────────┘    │Yes    │No
                               ▼       ▼
                          ┌────────┐ ┌──────────┐
                          │RTL/TB  │ │ Deliver  │
                          │Agent   │ │ 失败报告 │
                          │(fix)   │ └──────────┘
                          └────────┘
```

## 6. 状态管理

Supervisor 维护以下状态，在每次 agent 调用间传递：

```python
class BuildState:
    # 输入
    user_requirement: str
    # 需求阶段
    spec: dict | None           # spec.json 内容
    spec_approved: bool
    # 代码阶段
    rtl_code: str | None        # rtl/*.sv 内容或摘要
    testbench_code: str | None  # tests/*.py 内容，tests/test_top.py 为 runner
    # 仿真阶段
    sim_result: SimResult | None
    # 迭代控制
    attempt: int
    max_retries: int
    failure_history: list[dict]  # 每次失败的分类和修复记录
    # 最终交付
    design_doc: str | None
    datasheet: str | None
```

## 7. Agent 的三要素

每个 agent 的能力来自三部分，与 ChatGPT 讨论一致：

| 要素 | 实现方式 |
|------|---------|
| System Prompt | agents/*.yaml 中的 system_prompt，定义角色、规则和边界 |
| Tools | 通过 tools 字段声明可调用的外部能力 (hw_flow.py, Read/Write/Edit) |
| Memory/State | Supervisor 注入的上下文 (spec, rtl, results, failure_history) |

## 8. 与单 Agent 模式的对比

| 维度 | 单 Agent (当前) | 多 Agent (新) |
|------|----------------|---------------|
| 需求提取 | Agent 边写边猜 | Spec Agent 专注结构化 |
| RTL 质量 | 依赖一次性生成 | RTL Agent 独立审查+迭代 |
| 测试覆盖 | 基础 template | Testbench Agent 专项设计 |
| 失败处理 | 简单重试 | Debug Agent 分类+根因+修复 |
| 文档质量 | 模板填充 | Report Agent 专项生成 |
| 上下文管理 | 单上下文易膨胀 | 每个 agent 精简上下文 |
| 可复用性 | 低 | 每个 agent 可独立复用 |
| Debug | 难定位问题出在哪个环节 | 每步输入输出清晰可追踪 |
