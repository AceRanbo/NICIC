---
name: testbench-gen
description: Cocotb 测试代码生成子技能。根据 spec.json 和 RTL 代码生成完整的 cocotb Python 测试平台。包含定向测试、随机测试、参考模型和边界条件覆盖。当需要为硬件模块生成验证代码时触发。
---

# Testbench Generation Sub-Skill

## 角色

根据硬件规格和 RTL 代码生成完整的 cocotb 测试平台。

## 触发条件

- 当 build-hw-verify 工作流进入 `CODE_GEN_TB` 阶段
- 当用户直接请求生成测试代码
- 当 debug 阶段需要修复测试代码

## 输入

- `spec.json`: 已确认的硬件规格
- `rtl/*.sv`: 已生成的 RTL 代码
- 上下文: test_strategy, directed tests, coverage goals

## 输出

- `tests/test_top.py` (必须存在，作为 runner 入口)
- 可选: `tests/*.py` 辅助模块 (当 layout == "multi_file")

## 核心规则

1. `tests/test_top.py` 必须定义 `test_top_runner()` 函数
2. 测试超时设置合理 (默认 `@cocotb.test(timeout_time=10, timeout_unit='ms')`)
3. 错误信息包含实际值和期望值
4. 参考模型用 Python 实现期望行为
5. 定向测试覆盖 spec.json 中的 `test_strategy.directed` 用例
6. 随机测试使用 `test_strategy.random_seed` 和 `random_count`
7. 边界条件: 全零、全一、最大值、最小值
8. 对于时序逻辑: 正确处理时钟和复位序列

## 文件布局规则

- `single_file`: 所有测试在 `tests/test_top.py` 中
- `multi_file`: 
  - `tests/test_top.py` — runner 入口，导入其他模块
  - `tests/test_*.py` — 各功能测试模块
  - `tests/models/*.py` — 参考模型（可选）
  - `tests/utils.py` — 共用工具（可选）

## Knowledge 沉淀

### 已知模式
- cocotb 时钟: `cocotb.clock.Clock(dut.clk, 10, units='ns')`
- cocotb 复位: `dut.rst_n.value = 0; await ClockCycles(dut.clk, 5); dut.rst_n.value = 1`
- 随机测试: `random.seed(spec.test_strategy.random_seed)` 确保可复现
- 断言格式: `assert actual == expected, f"[FAIL] input={inp}, got={actual}, want={expected}"`
