# 硬件模块设计任务说明 — SPI 控制器

## 1. 设计目标

实现一个基于 APB 总线的 SPI 控制器，支持 Master/Slave 双模式，通过 APB 总线配置 SPI 传输参数，并完成全双工数据发送和接收。

模块名称：

```text
spi_top
```

设计类型：

```text
时序逻辑 + 控制器 + 数据通路 + 接口协议 + 完整 IP
```

目标语言：

```text
SystemVerilog
```

目标用途：

```text
标准工程 IP (FPGA / ASIC 均可)
```

工作流要求：

```text
本任务遵循 build-hw-verify Skill 工作流:
1. Spec Agent 先生成结构化 spec.json 草案。
2. Supervisor 必须将 spec.json 中的接口、寄存器、测试策略提交用户审批。
3. 用户确认后, RTL Agent 生成 rtl/*.sv。
4. Testbench Agent 生成 tests/test_top.py cocotb 测试平台。
5. Simulation Agent 或 hw_flow.py 使用 cocotb + Verilator 运行仿真。
6. 若仿真失败, Debug Agent 输出诊断, Supervisor 应用修复并有界重试。
7. 仿真通过后, Report Agent 生成 docs/design.md 与 docs/datasheet.md。
8. Supervisor 生成 knowledge_base 与 Improvements 流程沉淀。
```

---

## 2. 模块边界

本模块负责以下内容：

```text
1. APB 总线接口 (地址译码、读写握手、错误响应)
2. 寄存器文件 (SPI 模式/位宽/时钟分频/片选/中断使能等配置)
3. TX FIFO 和 RX FIFO (数据缓冲)
4. SCLK 时钟生成 (可编程分频 + CPOL/CPHA 控制)
5. 移位寄存器 (MSB/LSB first, 并-串/串-并转换)
6. SPI 协议内核 (采样沿/移位沿选择, 全双工数据收发)
7. 控制状态机 (传输启动 → 片选 → 移位 → 完成)
8. 片选控制 (最多 8 路, 自动/手动模式)
9. 中断生成 (8 个中断源, 写 1 清除)
```

本模块不负责以下内容：

```text
1. 外部 SPI 器件的物理层电气特性
2. DMA 传输
3. 多主仲裁
4. SPI 外设的厂商特定扩展
```

---

## 3. 顶层接口定义

### 3.1 APB 总线接口

| 信号名 | 方向 | 位宽 | 含义 |
|:-------|:-----|:----|:-----|
| `pclk` | input | 1 | APB 总线时钟 |
| `presetn` | input | 1 | 低电平有效异步复位 |
| `psel` | input | 1 | APB 片选 |
| `penable` | input | 1 | APB 使能 |
| `paddr` | input | 8 | APB 地址总线 |
| `pwrite` | input | 1 | APB 读写指示 (1=写, 0=读) |
| `pwdata` | input | 32 | APB 写数据 |
| `prdata` | output | 32 | APB 读数据 |
| `pready` | output | 1 | APB 就绪 |
| `pslverr` | output | 1 | APB 从机错误 |

### 3.2 SPI 物理接口

| 信号名 | 方向 | 位宽 | 含义 |
|:-------|:-----|:----|:-----|
| `spi_sclk` | output | 1 | SPI 串行时钟 (Master 输出, Slave 输入) |
| `spi_cs_n` | output | 8 | SPI 片选信号 (低有效) |
| `spi_mosi` | output | 1 | Master Out / Slave In |
| `spi_miso` | input | 1 | Master In / Slave Out |
| `spi_int` | output | 1 | 中断输出 (高有效) |

### 3.3 接口协议说明

**APB 协议**:
```text
遵循标准 APB 协议:
- IDLE   (psel=0, penable=0)
- SETUP  (psel=1, penable=0)  — 地址相位
- ACCESS (psel=1, penable=1)  — 数据相位, pready=1 表示完成
本模块单周期响应 (无等待态)。
```

**SPI 协议**:
```text
支持 CPOL/CPHA 四种组合 (Mode 0/1/2/3)。
全双工: 每移位一个 bit, 同时收发各一个 bit。
数据位宽可配置: 4 ~ 32 bit。
MSB-first 或 LSB-first 可配置。
```

---

## 4. 时钟与复位

时钟说明：

```text
模块使用单时钟域。
主时钟名称为 pclk (APB 时钟)。
目标频率为：100 MHz (典型值，可综合到更高/更低频率)。
SCLK 由内部分频器生成: SCLK = pclk / (2 × (clk_div + 1))。
Slave 模式下 SCLK 来自外部, 经两级同步器同步到 pclk 域。
```

复位说明：

```text
复位信号名称：presetn
复位类型：异步复位
有效电平：低有效
```

复位后模块状态要求：

```text
1. 所有配置寄存器恢复默认值
2. TX FIFO 和 RX FIFO 清空
3. 状态机回到 IDLE
4. spi_cs_n = 8'hFF (全部拉高, 无效)
5. spi_sclk = CPOL (空闲电平)
6. spi_mosi = 1'bz (高阻)
7. spi_int = 0
```

---

## 5. 功能行为描述

### 5.1 空闲状态

```text
模块复位后进入 IDLE 状态。
当软件通过 APB 写 SPI_CTRL.START 位 = 1 且 TX FIFO 非空时，开始一次 SPI 传输。
也可以通过 TX FIFO 非空 + 自动启动模式直接启动。
```

### 5.2 工作状态

```text
状态机流程 (Master 模式):
1. ASSERT_CS : 拉低 spi_cs_n[selected], 加载 TX 数据到移位寄存器
2. TRANSFER  : SCLK 开始翻转, 每拍移位一次, 每拍采样一次, 计数 bit_count
3. WAIT_LAST : (仅 CPHA=0) 等待最后一个采样沿完成
4. DEASSERT_CS: 拉高 spi_cs_n[selected]
5. DONE      : transfer_done 脉冲 1 clk, 回到 IDLE

传输期间 busy 标志保持为 1。
每接收到一笔完整数据, 写入 RX FIFO。
每发送一笔数据前, 从 TX FIFO 读取。
```

### 5.3 完成状态

```text
操作完成后, transfer_done 拉高 1 个 pclk 周期。
产生对应中断 (如果使能)。
模块返回 IDLE 状态。
```

### 5.4 输出行为

```text
spi_mosi: 在移位边沿更新, 与 SCLK 时序对齐。
spi_sclk: Master 模式由分频器生成, 空闲电平 = CPOL。
spi_cs_n: 传输期间选中通道为低, 其余保持高。
中断: int_status 锁存, 与 int_enable 按位与后输出 spi_int。
```

---

## 6. 时序要求

```text
1. START 信号只需要保持 1 个 pclk 周期 (寄存器写操作)。
2. busy 拉高期间, 新的 start 请求应被忽略。
3. transfer_done 信号只保持 1 个 pclk 周期。
4. rx_data 在 rx_valid 拉高时有效。
5. 从 start 到 done 的延迟为可变拍数, 取决于:
   - 数据位宽 (data_width)
   - 时钟分频 (clk_div)
   - CPHA 模式 (CPHA=0 多一个 WAIT_LAST)
```

**延迟估算** (Master 模式):

```text
总延迟 ≈ T_setup_cs + (data_width × T_half_sclk × 2) + T_hold_cs
其中 T_half_sclk = (clk_div + 1) × T_pclk
```

---

## 7. 参数化要求

```verilog
// spi_defines.sv
`define SPI_DATA_WIDTH_MAX    5'd31       // 最大数据位宽索引 (32 bits)
`define SPI_DATA_WIDTH_MIN    5'd3        // 最小数据位宽索引 (4 bits)
`define SPI_FIFO_DEPTH        4           // FIFO 深度 = 2^4 = 16
`define SPI_FIFO_WIDTH        32          // FIFO 数据位宽
`define SPI_CS_COUNT          8           // 片选信号数量
`define SPI_CLKDIV_WIDTH      16          // 时钟分频因子位宽
```

需要支持的参数包括：

```text
1. 数据位宽 (4 ~ 32, 运行时通过寄存器配置)
2. FIFO 深度 (默认 16, SystemVerilog parameter 可改)
3. 片选数量 (默认 8, 宏定义可改)
4. 时钟分频系数 (16-bit, 运行时通过寄存器配置)
5. SPI 协议模式 CPOL/CPHA (运行时通过寄存器配置)
6. MSB-first / LSB-first (运行时通过寄存器配置)
```

---

## 8. 异常与边界情况

| 异常情况 | 行为 |
|:---------|:-----|
| busy 期间再次收到 start | 忽略, 不启动新传输 |
| TX FIFO 满时继续写入 | 写使能被门控, 数据不写入, 原数据保持不变 |
| TX FIFO 空时启动传输 | 传输不启动, 状态机保持在 IDLE |
| RX FIFO 空时继续读取 | 读取数据为旧值或 0 |
| RX FIFO 满时继续接收 | 数据丢弃, rx_overflow 中断置位 (可选) |
| 配置 data_width < 4 或 > 32 | 行为未定义, 建议软件保证合法值 |
| 复位发生在传输过程中 | 所有状态清零, SCLK 回到 CPOL 电平, CS 全部拉高 |

错误信号：

```text
pslverr: APB 访问非法地址时拉高 (addr > 0x24 或 addr 未字对齐)
rx_overflow: RX FIFO 满时收到新数据 (内部连接至中断模块, 可选)
tx_underflow: TX FIFO 空时尝试读取发送数据 (内部连接至中断模块, 可选)
```

---

## 9. 性能与资源要求

目标性能：

```text
目标频率：100 MHz (pclk)
SCLK 最大频率：pclk / 2 (即 clk_div = 0 时, 50 MHz)
吞吐率：每传输 32 bit @ SCLK=50 MHz ≈ 1.56 Mbps (单次传输)
         连续传输可达接近 SCLK 速率 (取决于 FIFO 填充速度)
```

资源倾向：

```text
优先代码清晰，兼顾综合质量。
不使用 FPGA 特定原语。
```

是否允许使用：

```text
乘法器：不允许 (分频用计数器实现)
除法器：不允许
RAM：不允许 (FIFO 用寄存器实现)
DSP：不允许
```

---

## 10. RTL 代码要求

代码要求：

```text
1. 使用清晰的模块划分 (11 个文件, 见文件树)
2. 状态机使用 localparam 定义状态
3. 时序逻辑和组合逻辑分开 (always_ff @(posedge clk) + always_comb/assign)
4. 避免 latch (组合逻辑 always_comb 中所有分支完整覆盖)
5. 避免不可综合语法 ($display 等仅用于 testbench)
6. 所有寄存器在复位时有确定值
7. 信号命名清晰 (模块名_信号名 风格)
8. 添加必要注释
```

文件结构要求：

```text
rtl/
├── spi_top.sv            # 顶层集成
├── spi_core.sv            # SPI 协议内核
├── spi_ctrl.sv            # 控制状态机 (FSM)
├── spi_clk_gen.sv         # SCLK 时钟发生器 + 边沿检测
├── spi_shift_reg.sv       # 移位寄存器
├── spi_regfile.sv         # 寄存器文件
├── spi_apb_if.sv          # APB 总线接口
├── spi_fifo.sv            # 同步 FIFO (TX/RX 各例化一份)
├── spi_interrupt.sv       # 中断生成器
├── spi_cs_ctrl.sv         # 片选控制器
└── spi_defines.sv         # 全局宏定义或 package

tests/
└── test_top.py            # cocotb 测试平台

docs/
├── design.md              # 设计文档
└── datasheet.md           # 数据手册

reports/
├── summary.json           # 仿真摘要
├── results.xml            # cocotb/JUnit 风格测试结果
└── attempt_*.log          # 仿真日志
```

---

## 11. 验证要求

验证方式：

```text
cocotb Python testbench (tests/test_top.py)
```

需要覆盖以下测试：

| 序号 | 测试项 | 输入 | 预期输出 | 通过条件 |
|:-----|:-------|:-----|:---------|:---------|
| 1 | 复位测试 | 复位期间采样各输出 | 输出为默认值 | CS=0xFF, SCLK=CPOL, busy=0, int=0 |
| 2 | 基本传输 (Mode 0) | 配置 Mode 0, 写 0xAA 到 TX FIFO, 启动 | MISO=0 → 收到 0x00 | transfer_done=1, rx_fifo 有数据 |
| 3 | 基本传输 (Mode 3) | 配置 Mode 3, 写 0x55 到 TX FIFO, 启动 | 同上 | 同上 |
| 4 | 连续传输 | 连续写 16 笔 TX 数据, 启动连续传输 | 16 笔 RX 数据 | FIFO 无溢出, 数据顺序正确 |
| 5 | LSB-first | 配置 LSB=1, 写 0x81 到 TX | MISO=0 → 收到 0x00 | shift_out bit0 先出 |
| 6 | 数据位宽=4 | 配置 data_width=3 (4bit) | 4 个 SCLK 后完成 | bit_count 到 4 时 done |
| 7 | 数据位宽=32 | 配置 data_width=31 (32bit) | 32 个 SCLK 后完成 | bit_count 到 32 时 done |
| 8 | 时钟分频 | clk_div=9 (SCLK=pclk/20) | SCLK 周期=20×T_pclk | 频率计数值正确 |
| 9 | TX FIFO 满写 | 填满 TX FIFO 后继续写 | 写被忽略 | FIFO 数据不变, 无覆盖 |
| 10 | RX FIFO 空读 | 读空 RX FIFO | 返回 0 | 无异常 |
| 11 | busy 期间重复 start | 传输中再次写 START=1 | 第二次 start 被忽略 | 不中断当前传输 |
| 12 | 复位打断传输 | 传输中途拉低 presetn | 所有输出复位 | CS=0xFF, SCLK=CPOL |
| 13 | APB 非法地址 | 读/写地址 0x30 | pslverr=1 | pready=1, 错误响应 |
| 14 | 中断测试 | 使能 INT_TX_EMPTY, 清空 TX FIFO | spi_int=1 | 写 INTSTAT 清除后 int=0 |
| 15 | Mode 1/2 传输 | 分别配置 Mode 1 和 Mode 2 | 时序正确, 数据正确 | CPOL/CPHA 对应边沿采样/移位 |

仿真工具：

```text
Verilator + cocotb
仿真结果通过 reports/results.xml 和 reports/summary.json 供自动化流程解析。
```

运行命令：

```bash
python3 skills/build-hw-verify/scripts/hw_flow.py doctor --method cocotb --simulator verilator
python3 skills/build-hw-verify/scripts/hw_flow.py simulate --project projects/spi_controller_ip --timeout 60 --max-retries 1
```

---

## 12. 寄存器映射

| 地址偏移 | 寄存器名 | 类型 | 位域 | 描述 |
|:---------|:---------|:-----|:-----|:-----|
| `0x00` | `SPI_CTRL` | R/W | [0]:EN, [2:1]:MODE, [3]:MASTER, [4]:LSB, [12:8]:DATA_W, [13]:START | 控制寄存器 |
| `0x04` | `SPI_STATUS` | RO | [0]:BUSY, [7:4]:STATE | 状态寄存器 |
| `0x08` | `SPI_CLKDIV` | R/W | [15:0]:DIV | 时钟分频寄存器 |
| `0x0C` | `SPI_CSCTRL` | R/W | [7:0]:SEL, [8]:AUTO, [23:16]:MANUAL | 片选控制寄存器 |
| `0x10` | `SPI_TXDATA` | WO | [31:0]:DATA | 发送数据 (写入 → TX FIFO) |
| `0x14` | `SPI_RXDATA` | RO | [31:0]:DATA | 接收数据 (读取 ← RX FIFO) |
| `0x18` | `SPI_INTEN` | R/W | [7:0]:EN | 中断使能寄存器 |
| `0x1C` | `SPI_INTSTAT` | RO/W1C | [7:0]:STAT | 中断状态 (写 1 清除) |
| `0x20` | `SPI_FIFOSTAT` | RO | [4:0]:TX_CNT, [12:8]:RX_CNT, [16]:TX_FULL, [17]:TX_EMPTY, [18]:RX_FULL, [19]:RX_EMPTY | FIFO 状态 |
| `0x24` | `SPI_VER` | RO | [31:0]:VERSION | 版本号 (0x00010001) |

### SPI_CTRL 位域详情

| 位 | 名称 | 默认值 | 描述 |
|:---|:-----|:------|:-----|
| 0 | EN | 0 | SPI 使能 |
| 2:1 | MODE | 00 | SPI 模式: 00=Mode0, 01=Mode1, 10=Mode2, 11=Mode3 |
| 3 | MASTER | 0 | 1=Master, 0=Slave |
| 4 | LSB | 0 | 1=LSB-first, 0=MSB-first |
| 12:8 | DATA_W | 7 | 数据位宽编码 (实际位宽 = DATA_W + 1, 默认 7→8bit) |
| 13 | START | 0 | 写 1 启动传输 (自清除) |
| 31:14 | — | 0 | 保留 |

### SPI_INTEN / SPI_INTSTAT 位域

| Bit | 名称 | 描述 |
|:----|:-----|:-----|
| 0 | TX_EMPTY | TX FIFO 为空 |
| 1 | RX_FULL | RX FIFO 已满 |
| 2 | RX_NOT_EMPTY | RX FIFO 非空 (有数据可读) |
| 3 | TX_NOT_FULL | TX FIFO 非满 (有空位可写) |
| 4 | TRANSFER_DONE | SPI 传输完成 |
| 5 | MODE_FAULT | 模式错误 (多主冲突) |
| 6 | RX_OVERFLOW | RX 溢出 |
| 7 | TX_UNDERFLOW | TX 下溢 |

---

## 13. 模块划分与设计说明

### 13.1 模块互联图

```text
                         +-- spi_top -----------------------------------+
                         |                                              |
  APB Bus ───────────────┤→ spi_apb_if ──→ spi_regfile                  |
  (pclk,psel,penable,    |     │               │                        |
   paddr,pwdata,prdata,  |     │   ┌───────────┼───────────┐            |
   pready,pslverr)       |     │   │           │           │            |
                         |     │   ▼           ▼           ▼            |
                         |     │ spi_fifo   spi_fifo   spi_interrupt     |
                         |     │  (TX)       (RX)          │            |
                         |     │   │           ▲           │            |
                         |     │   ▼           │           │            |
                         |     │ spi_ctrl ──→ spi_core ────┘            |
                         |     │   │              │                      |
                         |     │   ▼              ▼                      |
                         |     │ spi_cs_ctrl  spi_shift_reg              |
                         |     │   │              │                      |
  SPI Pads ──────────────┤     │ spi_cs_n    spi_mosi/miso              |
  (sclk,cs_n,mosi,miso)  |     │              │                         |
                         |     └───── spi_clk_gen ──────────────────────┘|
                         +------------------------------------------------+
```

### 13.2 模块职责

| 模块 | 职责 | 关键逻辑 |
|:-----|:-----|:---------|
| `spi_apb_if` | APB 协议转内部寄存器读写 | 地址译码, 读/写使能生成, pready/pslverr |
| `spi_regfile` | 寄存器存储 + TX/RX FIFO 读写接口 | 寄存器写/读 mux, TXDATA→FIFO, FIFO→RXDATA |
| `spi_fifo` | 参数化同步 FIFO | 读写指针, full/empty/almost 标志 |
| `spi_ctrl` | 传输控制状态机 | IDLE→ASSERT_CS→TRANSFER→WAIT_LAST→DEASSERT_CS→DONE |
| `spi_core` | SPI 协议时序 | CPOL/CPHA 边沿选择, 采样/移位使能, TX/RX FIFO 读写 |
| `spi_clk_gen` | SCLK 生成 + 边沿检测 | 分频计数器, CPOL 空闲电平, 两级同步 (Slave) |
| `spi_shift_reg` | 并串/串并转换 | MSB/LSB first, 可变位宽, bit 计数 |
| `spi_cs_ctrl` | 片选管理 | 自动/手动模式, 位掩码, 拉低/拉高控制 |
| `spi_interrupt` | 中断状态锁存 + 输出 | 上升沿锁存, 写 1 清除, 位与使能后 OR 输出 |
| `spi_top` | 顶层互联 | 例化全部子模块, 直通 APB 和 SPI 物理接口 |

### 13.3 SPI 模式与边沿关系

| 模式 | CPOL | CPHA | 采样沿 (Sample) | 移位沿 (Shift) |
|:-----|:----:|:----:|:----------------|:---------------|
| Mode 0 | 0 | 0 | ↑ rising (leading) | ↓ falling (trailing) |
| Mode 1 | 0 | 1 | ↓ falling (trailing) | ↑ rising (leading) |
| Mode 2 | 1 | 0 | ↓ falling (leading) | ↑ rising (trailing) |
| Mode 3 | 1 | 1 | ↑ rising (trailing) | ↓ falling (leading) |

```verilog
// spi_core 中边沿选择逻辑:
wire leading_edge   = (cpolarity == 1'b0) ? sclk_rise  : sclk_fall;
wire trailing_edge  = (cpolarity == 1'b0) ? sclk_fall  : sclk_rise;
assign sample_en    = (cphase == 1'b0)    ? leading_edge : trailing_edge;
assign shift_en     = (cphase == 1'b0)    ? trailing_edge : leading_edge;
```

---

## 14. 简化 RTL 代码 (骨架)

> **说明**: 以下为简化骨架代码，完整 RTL 请由 Agent 根据本规格书生成。

### 14.1 spi_defines.sv

```verilog
`ifndef SPI_DEFINES_VH
`define SPI_DEFINES_VH

`define SPI_FIFO_DEPTH        4         // FIFO 深度 = 2^4 = 16
`define SPI_CS_COUNT          8         // 片选数量

// 状态机编码
`define SPI_STATE_IDLE        3'b000
`define SPI_STATE_ASSERT_CS   3'b001
`define SPI_STATE_TRANSFER    3'b010
`define SPI_STATE_WAIT_LAST   3'b011
`define SPI_STATE_DEASSERT_CS 3'b100
`define SPI_STATE_DONE        3'b101

// 寄存器地址
`define SPI_REG_CTRL          6'h00
`define SPI_REG_STATUS        6'h04
`define SPI_REG_CLKDIV        6'h08
`define SPI_REG_CSCTRL        6'h0C
`define SPI_REG_TXDATA        6'h10
`define SPI_REG_RXDATA        6'h14
`define SPI_REG_INTEN         6'h18
`define SPI_REG_INTSTAT       6'h1C
`define SPI_REG_FIFOSTAT      6'h20
`define SPI_REG_VER           6'h24

`define SPI_VERSION           32'h0001_0001

`endif
```

### 14.2 spi_fifo.sv (骨架)

```verilog
module spi_fifo #(
    parameter DATA_W = 32,
    parameter FIFO_DEPTH = 4   // 深度 = 2^FIFO_DEPTH
) (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 wr_en,
    input  wire [DATA_W-1:0]    wr_data,
    input  wire                 rd_en,
    output wire [DATA_W-1:0]    rd_data,
    output wire                 full,
    output wire                 empty,
    output wire                 almost_full,
    output wire                 almost_empty,
    output wire [FIFO_DEPTH:0]  fifo_count
);
    // TODO: 实现寄存器阵列 + 读写指针 + 状态标志
    // 读数据: assign rd_data = mem[rd_ptr];
    // 满标志: wr_ptr 和 rd_ptr 最高位不同, 低位相同
    // 空标志: wr_ptr == rd_ptr
endmodule
```

### 14.3 spi_shift_reg.sv (骨架)

```verilog
module spi_shift_reg (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [31:0]  tx_data,
    input  wire         tx_load,
    input  wire         shift_en,
    input  wire         sample_en,
    input  wire         shift_in,         // MISO
    output wire         shift_out,        // MOSI
    output reg  [31:0]  rx_data,
    output reg          rx_valid,
    input  wire [4:0]   data_width,
    input  wire         lsb_first,
    output reg  [4:0]   bit_count,
    input  wire         transfer_active
);
    // TODO: 实现可变位宽移位寄存器
    // MSB-first: 左移, shift_out = shift_reg[actual_width-1]
    // LSB-first: 右移, shift_out = shift_reg[0]
    // 采样: 在 sample_en 时锁存 shift_in 到对应位置
endmodule
```

### 14.4 spi_clk_gen.sv (骨架)

```verilog
module spi_clk_gen (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [15:0]  clk_div,
    input  wire         master_mode,
    input  wire         cpol,
    input  wire         transfer_active,
    input  wire         external_sclk,
    output wire         spi_sclk,
    output wire         sclk_rise,
    output wire         sclk_fall
);
    // TODO: 实现分频计数器 + SCLK 生成 + 边沿检测
    // Master: 计数器达到 clk_div 时翻转 SCLK
    // Slave:  通过两级同步器同步 external_sclk
    // 边沿:   sclk_rise = sclk_sync[1] && !sclk_sync[2]
endmodule
```

### 14.5 spi_cs_ctrl.sv (骨架)

```verilog
module spi_cs_ctrl (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [7:0]   cs_select,
    input  wire         auto_cs,
    input  wire [7:0]   manual_cs,
    input  wire         cs_assert,
    input  wire         cs_deassert,
    input  wire         master_mode,
    output reg  [7:0]   spi_cs_n,
    output wire         cs_active
);
    // TODO: 自动模式: cs_assert 时 spi_cs_n &= ~cs_select
    //                cs_deassert 时 spi_cs_n |=  cs_select
    //        手动模式: spi_cs_n = ~manual_cs
endmodule
```

### 14.6 spi_interrupt.sv (骨架)

```verilog
module spi_interrupt (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [7:0]   int_enable,
    input  wire [7:0]   int_status_clear,
    input  wire         tx_fifo_empty,
    input  wire         rx_fifo_full,
    input  wire         rx_fifo_not_empty,
    input  wire         tx_fifo_not_full,
    input  wire         transfer_done,
    input  wire         mode_fault,
    input  wire         rx_overflow,
    input  wire         tx_underflow,
    output reg  [7:0]   int_status,
    output wire         spi_int
);
    // TODO: 中断源上升沿锁存 + 写 1 清除
    // int_status <= (int_status | int_sources) & ~int_status_clear;
    // spi_int    <= |(int_status & int_enable);
endmodule
```

### 14.7 spi_ctrl.sv (骨架)

```verilog
module spi_ctrl (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         master_mode,
    input  wire         start_transfer,
    input  wire         tx_fifo_empty,
    input  wire [4:0]   bit_count,
    input  wire [4:0]   data_width,
    input  wire         cpha,
    output reg          cs_assert,
    output reg          cs_deassert,
    output reg          tx_load,
    output reg          transfer_active,
    output reg          transfer_done,
    output wire [2:0]   ctrl_state
);
    // TODO: 状态机
    // IDLE -(start_transfer && !tx_fifo_empty)→ ASSERT_CS
    // ASSERT_CS → TRANSFER
    // TRANSFER -(bit_count >= actual_width)→ WAIT_LAST(CPHA=0) / DEASSERT_CS(CPHA=1)
    // WAIT_LAST → DEASSERT_CS
    // DEASSERT_CS → DONE
    // DONE → IDLE
endmodule
```

### 14.8 spi_core.sv (骨架)

```verilog
module spi_core (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         cpol,
    input  wire         cpha,
    input  wire         master_mode,
    input  wire         lsb_first,
    input  wire [4:0]   data_width,
    input  wire         tx_load,
    input  wire         transfer_active,
    input  wire         sclk_rise,
    input  wire         sclk_fall,
    input  wire [4:0]   bit_count,
    input  wire [31:0]  tx_data,
    input  wire         tx_fifo_empty,
    output wire         shift_en,
    output wire         sample_en,
    output wire         shift_tx_load,
    input  wire [31:0]  rx_data,
    input  wire         rx_valid,
    output reg          rx_fifo_wr,
    output reg  [31:0]  rx_fifo_wdata,
    output reg          tx_fifo_rd
);
    // TODO: CPOL/CPHA 边沿选择 + TX/RX FIFO 读写控制
    // leading_edge  = (cpol==0) ? sclk_rise : sclk_fall;
    // trailing_edge = (cpol==0) ? sclk_fall : sclk_rise;
    // sample_en     = (cpha==0) ? leading_edge : trailing_edge;
    // shift_en      = (cpha==0) ? trailing_edge : leading_edge;
endmodule
```

### 14.9 spi_regfile.sv (骨架)

```verilog
module spi_regfile (
    input  wire         clk, rst_n,
    input  wire [5:0]   reg_addr,
    input  wire [31:0]  reg_wdata,
    input  wire         reg_we, reg_re,
    output reg  [31:0]  reg_rdata,
    // → 配置输出
    output wire [1:0]   spi_mode,
    output wire         master_mode, lsb_first,
    output wire [4:0]   data_width,
    output wire [15:0]  clk_div,
    output wire [7:0]   cs_select, manual_cs,
    output wire         auto_cs,
    output wire         start_transfer,
    output wire [7:0]   int_enable, int_status_clear,
    input  wire [7:0]   int_status_in,
    // → TX/RX FIFO 接口
    output reg          tx_fifo_wr,
    output reg  [31:0]  tx_fifo_wdata,
    input  wire         tx_fifo_full, tx_fifo_empty,
    output reg          rx_fifo_rd,
    input  wire [31:0]  rx_fifo_rdata,
    input  wire         rx_fifo_empty, rx_fifo_full,
    input  wire [4:0]   rx_fifo_count, tx_fifo_count,
    input  wire         transfer_done,
    input  wire [2:0]   ctrl_state
);
    // TODO: 10 个寄存器读写逻辑 + TXDATA→FIFO + FIFO→RXDATA
    // 寄存器写: case(reg_addr) SPI_REG_CTRL: ...
    // 寄存器读: case(reg_addr) SPI_REG_RXDATA: reg_rdata = rx_fifo_rdata
    // START 脉冲: reg_we && addr==CTRL && wdata[13]
endmodule
```

### 14.10 spi_apb_if.sv (骨架)

```verilog
module spi_apb_if (
    input  wire         pclk, presetn,
    input  wire         psel, penable,
    input  wire [7:0]   paddr,
    input  wire         pwrite,
    input  wire [31:0]  pwdata,
    output reg  [31:0]  prdata,
    output reg          pready, pslverr,
    output wire [5:0]   reg_addr,
    output wire [31:0]  reg_wdata,
    output wire         reg_we, reg_re,
    input  wire [31:0]  reg_rdata
);
    // TODO: APB 协议状态机
    // pready = psel && penable;
    // pslverr = psel && penable && !valid_addr;
    // reg_addr = paddr[7:2];
    // reg_we = psel && penable && pwrite;
    // reg_re = psel && penable && !pwrite;
endmodule
```

### 14.11 spi_top.sv (骨架)

```verilog
module spi_top (
    // APB
    input  wire         pclk, presetn,
    input  wire         psel, penable,
    input  wire [7:0]   paddr,
    input  wire         pwrite,
    input  wire [31:0]  pwdata,
    output wire [31:0]  prdata,
    output wire         pready, pslverr,
    // SPI
    output wire         spi_sclk,
    output wire [7:0]   spi_cs_n,
    output wire         spi_mosi,
    input  wire         spi_miso,
    // Interrupt
    output wire         spi_int
);
    // TODO: 例化全部 9 个子模块 + 2 个 FIFO + 互联
    // 参照 13.1 模块互联图
endmodule
```

---

## 15. 输出交付物

```text
1. ⬜ spec.json (由 Spec Agent 生成并经用户审批)
2. ⬜ RTL 源代码 (rtl/ 目录下所有 .sv 文件, 由 RTL Agent 生成)
3. ⬜ cocotb 测试平台 (tests/test_top.py, 由 Testbench Agent 生成)
4. ⬜ 仿真摘要 (reports/summary.json, 由 Simulation Agent 或 hw_flow.py 生成)
5. ⬜ 设计文档 (docs/design.md, 由 Report Agent 生成)
6. ⬜ 数据手册 (docs/datasheet.md, 由 Report Agent 生成)
7. ⬜ 流程知识 (skills/build-hw-verify/knowledge_base/knowledge_<taskname>_<timestamp>.md)
8. ⬜ Skill 改进建议 (skills/build-hw-verify/Improvements/improvement_<taskname>_<timestamp>.md)
9. ✅ 接口表 (见第 3 章)
10. ✅ 状态机说明 (见第 5 章 + 13.3)
11. ✅ 测试用例说明 (见第 11 章)
12. ✅ 模块划分说明 (见第 13 章)
```

---

## 16. 额外限制

```text
1. 不使用厂商 IP
2. RTL 不使用不可综合语法 ($display/$monitor 等仅用于 cocotb 或仿真辅助代码)
3. 不依赖外部黑盒模块
4. 使用可综合 SystemVerilog 子集；允许 package、logic、always_ff/always_comb 等基础 SystemVerilog 写法
5. 所有模块端口必须完整声明
6. 所有 always_comb 必须覆盖全部分支, 避免 latch
7. 所有寄存器必须有时钟 + 复位逻辑
8. FIFO 使用寄存器阵列实现, 不使用 SRAM IP
```

---

## 17. 关键参数速查

| 参数 | 默认值 | 范围 | 描述 |
|:-----|:------|:-----|:-----|
| DATA_WIDTH | 8 | 4 ~ 32 | 单次 SPI 传输 bit 数 |
| FIFO_DEPTH | 16 | 2 ~ 256 | TX/RX FIFO 深度 |
| CS_COUNT | 8 | 1 ~ 8 | 片选信号数量 |
| CLKDIV | 0 | 0 ~ 65535 | SCLK = pclk / (2×(CLKDIV+1)) |
| SPI_MODE | 0 | 0 ~ 3 | CPOL/CPHA 组合 |

---

## 18. 参考资料

```text
1. APB 协议规范: AMBA APB Protocol Specification (ARM IHI 0024)
2. SPI 协议: Motorola SPI Block Guide
3. Wikipedia: Serial Peripheral Interface
4. SPI 模式详解: CPOL/CPHA timing diagrams (Microchip, NXP 应用笔记)
```

---

## 19. 假设与前提

> 以下假设已默认采用。如有不一致, 请在生成 RTL 前修正。

```text
1. 单时钟域 (pclk), Slave 模式 SCLK 通过同步器采样
2. 异步复位 (presetn, 低有效)
3. APB 无等待周期 (单周期读写响应)
4. TX FIFO 空时, 传输不启动 (无下溢保护)
5. RX FIFO 满时, 新接收数据丢弃 (可选产生溢出中断)
6. CPHA=0 时, SS 在每字节/每帧间必须重新拉高再拉低
7. CPHA=1 时, SS 可保持低电平连续传输
8. Master 模式: SCLK 由分频器产生
9. Slave 模式: SCLK 由外部输入
10. SPI 模式切换仅在 IDLE 状态下进行
```

---

*文档版本: 3.0 | 生成日期: 2026-06-10*
