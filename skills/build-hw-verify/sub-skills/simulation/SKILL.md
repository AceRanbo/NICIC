---
name: simulation
description: 硬件仿真执行子技能。管理 Verilator/cocotb 仿真流程，支持多仿真后端，解析仿真结果。当需要运行硬件仿真、检查仿真环境或解析仿真日志时触发。
---

# Simulation Sub-Skill

## 角色

执行硬件仿真，解析结果，报告通过/失败状态。

## 触发条件

- 当 build-hw-verify 工作流进入 `SIM_RUNNING` 阶段
- 当用户直接请求运行仿真
- 当 debug 后需要重新仿真验证

## 支持的仿真后端

1. **Verilator + cocotb** (默认，推荐)
   - 开源、快速、Linux/macOS 支持
   - 通过 `hw_flow.py simulate` 调用
   
2. **Icarus Verilog + cocotb** (备选)
   - 更广泛的语法支持
   - 较慢但兼容性好

3. **商业仿真器** (如环境可用)
   - VCS, Questa, Xcelium
   - 需要用户自行配置许可证

## 仿真流程

```
1. hw_flow.py doctor       ← 环境检查
2. hw_flow.py simulate     ← 执行仿真
3. 解析 reports/summary.json
4. 解析 reports/results.xml (JUnit 格式)
5. 输出 SimResult: passed/failed + category + detail
```

## 结果分类

| Category | 含义 | 后续动作 |
|----------|------|----------|
| `pass` | 所有测试通过 | → REPORT |
| `assertion` | 功能断言失败 | → DEBUG (修 RTL/TB) |
| `syntax` | 编译错误 | → DEBUG (修语法) |
| `timeout` | 仿真超时 | → DEBUG (检查死锁) |
| `dependency` | 缺少工具/包 | → BLOCKED |
| `no-results` | 无输出 | → DEBUG (检查配置) |

## Knowledge 沉淀

### 已知问题
- Verilator 不支持 `$display` 在 always_comb 中
- cocotb 需要 Makefile 或 `cocotb-config` 正确配置
- 超时通常意味着时钟未驱动或复位未释放
- `COCOTB_RESOLVE_X=ZEROS` 可避免 X 态问题
