# Retrospective: SPI Top Module

## 整体流程概览

| Phase | 状态 | 耗时 (估算) |
|-------|------|------------|
| 需求分析 (Spec) | ✅ 用户确认 | 1 轮 |
| 代码生成 (RTL + TB) | ✅ 生成 | 1 轮 |
| 仿真验证 | ✅ 12/12 PASS | 3 轮迭代 |
| 文档生成 | ✅ 完成 | 1 轮 |
| 复盘 | ✅ 完成 | 1 轮 |

**状态转换**: RECEIVED → SPEC_DRAFT → SPEC_APPROVED → CODE_GEN → SIM_FAILED → DEBUG_DONE → CODE_GEN → SIM_FAILED → DEBUG_DONE → CODE_GEN → SIM_PASSED → REPORT_DONE → DELIVERED

## 各阶段关键决策

| 阶段 | 决策点 | 选项 | 选择 | 理由 |
|------|--------|------|------|------|
| Spec | 工作模式 | Master/Slave/Both | **Both** | 用户明确要求 |
| Spec | CPOL/CPHA | 0-3 任意组合 | **全部4种** | 用户明确要求 |
| Spec | 数据位宽 | 8-bit | **8-bit** | 标准SPI字节传输 |
| Spec | 端口设计 | 独立引脚 vs 复用 | **独立主/从引脚** | 避免 inout 双向引脚复杂性 |
| RTL | 架构 | 单一 always vs 多 always | **多 always + 输出Mux** | 代码清晰、易维护 |
| RTL | 寄存器分离 | 共享 vs 独立 | **m_* / s_* 前缀独立** | 避免多驱动冲突 |
| RTL | CS_N时序 | M_DONE拉高 vs 等M_IDLE | **M_ACTIVE以外都拉高** | rx_valid和cs_n同步 |
| TB | 时钟生成 | cocotb.start vs start_soon | **cocotb.start (deprecated)** | start_soon在2.0.1有兼容问题 |
| Debug | 边沿检测 | s2→s3 vs s1→s2 | **s1→s2** | 3级同步器边沿在s1→s2传播 |
| Debug | MOSI采样 | mosi_in_s2 vs mosi_in_s1 | **mosi_in_s1** | 与s1→s2边沿检测对齐 |
| Debug | rx_valid宽度 | 单周期脉冲 vs 保持电平 | **保持电平 (slave)** | 避免测试漏检 |

## 做对的决策

1. **独立主/从寄存器命名 (`m_*`, `s_*`)**: 彻底避免了多驱动冲突，每个 reg 只有一个 always 块驱动。
2. **输出 Mux 独立 always 块**: 将主/从内部信号统一映射到输出端口，逻辑清晰。
3. **s1→s2 边沿检测**: 使用第一级到第二级同步器过渡检测边沿，比 s2→s3 更早检测且正确。
4. **从 COMBINATIONAL 模板切换到自定义 RTL**: 识别到 SPI 不是简单算术运算，直接手写 RTL 而非依赖 `hw_flow.py init-project`。
5. **Slave rx_valid 保持**: 设为电平信号而非脉冲，避免了测试时序窗口问题。

## 做错的决策与根因分析

| 错误 | 表现 | 根因 | 修复 |
|------|------|------|------|
| 第一版 RTL: 多 always 块驱动共享寄存器 | 仿真 Z/X 值，部分测试超时 | 主 FSM 和从逻辑在独立 always 块中驱动 `rx_shift`/`tx_shift`/`half_cycle` | 使用 `m_*`/`s_*` 前缀分离 + 输出 Mux 统一驱动 |
| 第二版 RTL: 统一 always 块过于复杂 | 所有测试超时 | 合并主/从逻辑到一个 always 块导致时序混乱 | 回退到多 always 架构，但确保寄存器分离 |
| s2→s3 边沿检测 | 从机永远检测不到 CS/SCLK 边沿 | 3级同步器中 s2 和 s3 始终同值（只在传播瞬间差一拍，但不能被 always 块捕获） | 改为 s1→s2 检测 |
| mosi_in_s2 用于从机采样 | 从机接收数据错位 (0x87 vs 0x0F) | MOSI 和 SCLK 同时变化，SCLK 边沿在 s1→s2 检测到，但 mosi_in_s2 还是旧值 | 改用 mosi_in_s1 采样，与边沿检测对齐 |
| cs_n 在 M_DONE 期间仍为低 | Master Mode 0 CS_N 断言失败 | 输出 Mux 中 `cs_n = (state == M_IDLE)` — M_DONE 不是 IDLE | 改为 `cs_n = (state != M_ACTIVE)` |
| Slave rx_valid 单周期脉冲 | 测试在200ns等待后错过脉冲 | 从机CS↑后 rx_valid 只持续1个周期 | 改为保持电平直到下次 CS↓ |

## 通用设计原则

1. **一个 reg，一个 always**: 每个寄存器只在一个 always 块中被赋值。使用命名前缀 (`m_*`/`s_*`) 区分子模块。
2. **同步器边沿检测用相邻级**: N级同步器的边沿检测应使用第1和第2级 (s1→s2)，而非更深级。更深级的边沿在稳态下不会触发。
3. **数据和边沿对齐**: 当多个信号通过不同深度同步器时，确保采样数据的同步深度与边沿检测深度匹配。
4. **状态信号保持足够宽度**: 跨时钟域或跨 always 块的状态信号应保持至少2-3个周期，避免被漏检。
5. **复杂协议模块不适合代码生成器**: SPI/I2C/UART 等协议模块端口多、时序复杂，`hw_flow.py` 的 2输入1输出模板不适用，应直接手写 RTL。
6. **测试先于假设**: 在花费大量时间理论分析前，先运行一个最小调试测试可以更快定位问题。

## 最终指标

| 指标 | 数值 |
|------|------|
| RTL 行数 | 225 |
| Testbench 行数 | 440 |
| 仿真测试数 | 12 |
| 通过率 | 100% (12/12) |
| 调试迭代轮次 | 3 |
| 支持 SPI 模式 | 4/4 |
| 支持主/从 | 2/2 |
| 验证覆盖 | 定向 + 随机 (主×4模式 + 从×4模式) |

## 流程改进建议

1. **hw_flow.py 扩展**: 支持自定义端口数量的复杂模块（不只是2输入1输出）。
2. **spec.json schema 扩展**: 增加 `protocol` 字段（spi/i2c/uart/custom），让 Spec Agent 能为协议模块生成合适的模板。
3. **cocotb 兼容性**: `cocotb.start` 在 2.0 中已废弃但 `start_soon` 有行为差异，需要在 skill 中处理版本兼容。
4. **调试辅助**: 添加自动波形生成 (VCD) 或在失败时自动 dump 内部信号值的脚本。
5. **时钟生成标准化**: 提供一个 skill 级别的 `start_clock` 辅助函数，封装 cocotb 版本差异。
