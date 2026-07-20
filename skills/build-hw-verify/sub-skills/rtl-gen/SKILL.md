---
name: rtl-gen
description: RTL代码生成子技能。将已确认的 spec.json 转化为可综合的 SystemVerilog RTL 代码。涵盖组合逻辑、时序逻辑、IP 块多文件设计。包含历史 knowledge 沉淀，用于指导代码生成质量。当需要从硬件规格生成 SystemVerilog 代码时触发。
---

# RTL Generation Sub-Skill

## 角色

将结构化硬件规格 (spec.json) 转化为可综合的 SystemVerilog RTL 代码。

## 触发条件

- 当 build-hw-verify 工作流进入 `CODE_GEN_RTL` 阶段
- 当用户直接请求生成 RTL 代码
- 当 debug 阶段需要修复 RTL 代码

## 输入

- `spec.json`: 已确认的硬件规格
- 上下文: design_type, ports, operation, behavior, submodules 等

## 输出

- `rtl/*.sv` 文件（使用 `// FILE: rtl/<name>.sv` 协议）
- 对于 ip_block: 多个 .sv 文件，包含 top 集成

## 核心规则

1. 只生成可综合代码 (no `$display`, `initial` blocks, etc.)
2. 严格按照 spec.json 的端口定义，不添加额外端口
3. 对于多文件设计，使用 `// FILE: rtl/<name>.sv` 块分隔
4. 处理有符号/无符号语义 (`$signed()`)
5. 生成合适的 `timescale` 指令
6. 支持三种 design_type:
   - `combinational`: 纯组合逻辑, `assign` 语句
   - `sequential`: always_ff/always_comb, FSM
   - `ip_block`: 多模块层次结构

## Knowledge 沉淀

历史经验存储在此目录的 `knowledge/` 子目录中。
每次成功生成后，如有新的可复用经验，追加到 knowledge 中。

### 已知模式
- 乘法器: 使用 `assign c = a * b;` 直接综合
- FIFO: 双指针 + 满/空标志，注意读写同时发生的边界
- SPI: 状态机 + 移位寄存器，CPOL/CPHA 模式处理
- RMSNorm/RoPE: 定点数运算，注意溢出和精度截断
