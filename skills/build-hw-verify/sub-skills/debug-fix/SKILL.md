---
name: debug-fix
description: 硬件仿真失败诊断与修复子技能。分析仿真日志，定位根因，提出修复方案。包含失败模式分类知识和历史修复经验。当仿真失败需要诊断和修复时触发。
---

# Debug & Fix Sub-Skill

## 角色

分析仿真失败的根因，分类故障，提出精确的修复方案。

## 触发条件

- 当 build-hw-verify 工作流进入 `DEBUG` 阶段
- 当仿真失败需要诊断
- 当用户直接请求分析仿真错误

## 输入

- 仿真日志 (`reports/` 目录下的 log 和 results.xml)
- RTL 代码 (`rtl/*.sv`)
- 测试代码 (`tests/*.py`)
- `spec.json`
- `failure_history` (之前的失败记录)

## 输出

```json
{
  "category": "assertion|syntax|timeout|missing-signal|dependency|no-results",
  "root_cause": "精确的根因描述",
  "fix_target": "rtl|testbench|spec|environment",
  "code_changes": [
    {
      "file": "rtl/top.sv",
      "old_snippet": "原始代码片段",
      "new_snippet": "修复后代码片段"
    }
  ],
  "confidence": "high|medium|low",
  "alternative_hypotheses": []
}
```

## 故障分类与处理

### 1. assertion (功能断言失败)
- 对比期望值和实际值
- 检查参考模型是否正确
- 检查有符号/无符号混淆
- 检查位宽截断/溢出

### 2. syntax (编译错误)
- 解析编译器错误信息
- 修复 SystemVerilog 语法
- 检查端口名拼写

### 3. timeout (仿真超时)
- 检查时钟是否正确驱动
- 检查复位序列
- 检查 FSM 是否有死锁状态
- 检查 combinational loop

### 4. missing-signal (信号未找到)
- 对齐 spec.json 和 RTL 的端口名
- 检查 testbench 中的 DUT 实例化

### 5. dependency (依赖缺失)
- 报告缺失的工具/包
- 不尝试自行修复

### 6. no-results (无仿真输出)
- 检查 Makefile/cocotb 配置
- 检查 MODULE 变量是否正确
- 检查 TOPLEVEL 是否匹配模块名

## 诊断流程

```
1. 读取仿真日志 → 初步分类
2. 对比 spec.json 行为描述 → 确认期望行为
3. 分析 RTL 逻辑 → 定位可能的 bug
4. 分析 testbench → 排除测试本身的问题
5. 检查 failure_history → 避免重复相同修复
6. 输出修复方案
```

## 核心规则

1. 不直接修改文件 — 只输出 code_changes 供 Supervisor 执行
2. 如果不确定，给出多种假设 (`alternative_hypotheses`)
3. 如果同一问题出现两次，标记 `confidence: low` 并建议人工干预
4. 优先修复 RTL（大多数功能错误在 RTL 侧）

## Knowledge 沉淀

### 高频错误模式
- 有符号乘法: 忘记 `$signed()` 导致高位被截断
- 移位操作: 算术右移 vs 逻辑右移混淆
- FSM: 缺少 default 分支导致 latch 推断
- 复位: 异步复位的 sensitivity list 错误
- cocotb: `dut.signal.value` vs `dut.signal.value.integer` 类型混淆
