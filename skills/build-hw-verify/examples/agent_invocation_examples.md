# 智能体调用示例

> 每个示例展示如何通过 Claude Code `Agent` 工具直接调用 build-hw-verify 的专用智能体。
> 这些是构建块 —— Supervisor 可以按工作流状态将它们组合成端到端自动化。

## Spec Agent — 从自然语言需求提取结构化规格

```
Task: 从以下需求中提取结构化硬件规格：
<requirement>
构建一个 8 位无符号组合逻辑乘法器，输入 a[7:0]、b[7:0]，输出 c[15:0] = a * b。
</requirement>

输出符合 build-hw-verify spec.json schema 的 JSON 对象。
规则：
1. 精确提取用户描述的内容。不要自行添加特性。
2. 如果端口位宽未指定，从上下文中推断。
3. 未提及则默认为无符号，未给延迟则默认为组合逻辑。
4. 不确定的字段在 description 中用 TODO 标注 —— 不要猜测。
5. 保留用户描述的真实接口和行为，不限制端口数量或操作类型。
```

## RTL Agent — 从已批准的 Spec 生成 SystemVerilog

```
Task: 根据此已批准的 spec 生成可综合 SystemVerilog RTL：
<spec>
{
  "module_name": "top",
  "language": "systemverilog",
  "design_type": "combinational",
  "description": "8位无符号组合逻辑乘法器",
  "signed": false,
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
</spec>

仅输出 `// FILE: rtl/<name>.sv` 文件块。不要加 markdown 代码块标记，不要加解释。
包含 `timescale、module 声明、SystemVerilog 端口列表、连续赋值、endmodule。
```

## Testbench Agent — 从 Spec + RTL 生成 cocotb 测试

```
Task: 根据此 spec 和 RTL 生成 cocotb 测试平台。
<spec>
{"module_name": "top", "ports": [{"name": "a", "direction": "input", "width": 8}, ...], ...}
</spec>
<RTL>
// FILE: rtl/top.sv
module top (
    input logic [7:0] a,
    input logic [7:0] b,
    output logic [15:0] c
);
    assign c = a * b;
endmodule
</RTL>

当 `test_strategy.layout` 缺省或为 `single_file` 时，仅输出 `// FILE: tests/test_top.py` 文件块。
当 `test_strategy.layout == "multi_file"` 时，可额外输出 `// FILE: tests/*.py` helper/model 文件块，
但必须包含 `tests/test_top.py` 作为唯一 runner。内容包含：
- DUT 信号/端口常量（MODULE、PORTS、CLOCKS、RESETS 等）
- 预期行为的 Python 参考模型
- spec 的 test_strategy 中的定向测试用例
- 可配置种子和数量的随机测试用例
- cocotb runner 入口点（test_top_runner）
```

## Simulation Agent — 执行仿真

```
Task: 对 projects/demo1_multiplier 项目运行 cocotb/Verilator 仿真。

步骤 1 — 环境检查：
```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
```
如果依赖缺失，报告缺失项并停止。

步骤 2 — 运行仿真：
```bash
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/demo1_multiplier --timeout 60 --max-retries 1
```

步骤 3 — 读取 reports/summary.json 并报告：
- passed（true/false）
- category（pass|dependency|syntax|compile|missing-signal|assertion|timeout|no-results）
- 测试数量、失败数量
- 日志文件路径
```

## Debug Agent — 诊断仿真失败

```
Task: 诊断此仿真失败。

<log>
（reports/attempt_1.log 的内容）
</log>

<RTL>
（rtl/*.sv 的内容）
</RTL>

<testbench>
（tests/*.py 的内容，包含 tests/test_top.py runner）
</testbench>

<spec>
（spec.json 的内容）
</spec>

输出结构化 JSON 诊断：
{
  "category": "assertion|syntax|missing-signal|compile|timeout|no-results|dependency",
  "root_cause": "一行描述出错原因",
  "fix_target": "rtl|testbench|spec|environment",
  "code_changes": [
    {
      "file": "rtl/top.sv",
      "old_snippet": "出错的代码行",
      "new_snippet": "修正后的代码行"
    }
  ]
}

规则：
- category=dependency → 不要建议代码修改，只报告缺少什么
- 只建议与已批准 spec 一致的修改
- 如果不确定，提供多个按可能性排序的假设
```

## Report Agent — 生成设计文档 + 数据手册

```
Task: 生成设计文档和数据手册。

<spec>
（spec.json 的内容）
</spec>

<RTL>
（rtl/*.sv 的内容）
</RTL>

<testbench>
（tests/*.py 的内容，包含 tests/test_top.py runner）
</testbench>

<simulation_result>
仿真通过。133 个测试，0 个失败。日志：reports/attempt_1.log
</simulation_result>

输出两份文档：

1. docs/design.md — 摘要、接口表、行为描述、
   验证策略、验收标准

2. docs/datasheet.md — 标识、特性、端口摘要表、
   功能描述、时序说明、验证指令
```

## Supervisor — Report 阶段复盘产物

```
Task: Supervisor 在 Report 阶段生成流程 knowledge 和 skill 改进建议。

Inputs:
- Agent 交互摘要
- 失败历史与 Debug 修复记录
- 最终验证结果
- 流程中暴露的 skill 问题

输出：
1. skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<timestamp>.md —
   问题、根因、解决方案、可复用原则
2. skills/build-hw-verify/Improvements/improvement_<taskname>_<timestamp>.md —
   当前 skill 问题、建议修改点、验收标准、状态 proposed
```
