2026/7/20

关于claude code subagent配置的知识 https://code.claude.com/docs/zh-CN/sub-agents#supported-frontmatter-fields
关于创建skill https://code.claude.com/docs/zh-CN/skills#getting-started

关于最终产出的文件的初稿
···
```list_dir
{"target_directory":"/home/enovo/agent_test/projects","depth":"3","ignore_globs":"[\"sim_build\", \"__pycache__\"]"}
```

The user wants to see the general file categories (not individual files) that a completed hardware module design should produce. Let me analyze both projects and distill the common categories.

From the two projects (spi_controller and uart_controller), the common deliverable categories are:

1. **spec_template.md** - User-filled design specification
2. **spec.json** - Structured machine-readable specification
3. **rtl/*.sv** - RTL source code files
4. **tests/test_top.py** - Cocotb testbench
5. **docs/design.md** - Design document
6. **docs/datasheet.md** - Datasheet
7. **docs/caselist.md** - Verification caselist with PASS/FAIL results
8. **dump.fst** - FST waveform file
9. **coverage_rpt/index.html** - HTML coverage report (with annotated source HTML files)
10. **coverage.dat** - Raw coverage data
11. **reports/summary.json** - Simulation summary
12. **reports/results.xml** - JUnit XML test results
13. **reports/attempt_*.log** - Simulation attempt logs
14. **state.json** - Workflow state
15. **task_journal.json** - Task execution journal

Let me also note differences:
- spi_controller has tests/Makefile and tests/coverage.dat, tests/dump.fst (duplicated)
- spi_controller has reports/coverage_rpt/ (coverage in reports dir)
- spi_controller has reports/caselist.md, reports/dump.fst, reports/coverage.dat
- uart_controller has coverage_rpt/ at root level, coverage.dat and dump.fst at root level

The uart_controller is more recent and better organized. Let me present the ideal file tree based on the uart_controller structure, which is cleaner.

Let me give the user a clean, deduplicated file tree showing the categories.

两个项目的产出对比如下，去重后归纳出**一个模块完成设计后的标准产出文件树**：

```
project_name/
│
├── spec_template.md          # 用户需求规格书（填写的设计需求）
├── spec.json                 # 结构化规格（JSON Schema 验证通过）
├── state.json                # 工作流状态机（阶段/重试/失败记录）
├── task_journal.json         # 任务日志（全流程事件追溯）
│
├── rtl/                      # RTL 源代码
│   ├── xxx_top.sv            #   顶层模块
│   ├── xxx_submodule1.sv     #   子模块（按需多个）
│   └── ...
│
├── tests/                    # 验证代码
│   └── test_top.py           # cocotb 测试入口（含 runner + 所有 test case）
│
├── docs/                     # 文档
│   ├── design.md             #   设计文档（架构/模块/寄存器/FSM）
│   ├── datasheet.md          #   数据手册（端口/寄存器/时序/特性）
│   └── caselist.md           #   验证 Caselist（测试项 + PASS/FAIL 结果）
│
├── reports/                  # 仿真报告
│   ├── summary.json          #   仿真汇总（通过/失败/尝试次数）
│   ├── results.xml           #   JUnit 格式测试结果
│   └── attempt_*.log         #   每次仿真运行的日志
│
├── coverage_rpt/             # 覆盖率报告
│   ├── index.html            #   覆盖率总览页
│   ├── *.sv.html             #   带颜色标注的源码（绿=覆盖，红=未覆盖）
│   └── logs/
│       └── coverage.log      #   文本格式覆盖率日志
│
├── dump.fst                  # FST 波形文件（GTKWave 查看）
├── coverage.dat              # 原始覆盖率数据
└── sim_build/                # （临时编译产物，非交付物）
```

### 大类总结

| 大类 | 目录/文件 | 说明 |
|------|-----------|------|
| **规格** | `spec_template.md`, `spec.json` | 需求输入 + 结构化规格 |
| **RTL** | `rtl/*.sv` | 可综合源代码 |
| **验证** | `tests/test_top.py` | cocotb 测试平台 |
| **文档** | `docs/` | 设计文档 + 数据手册 + Caselist |
| **仿真报告** | `reports/` | 汇总 + XML + 日志 |
| **覆盖率** | `coverage_rpt/`, `coverage.dat` | HTML 报告 + 原始数据 |
| **波形** | `dump.fst` | FST 格式波形 |
| **流程记录** | `state.json`, `task_journal.json` | 工作流状态 + 事件日志 |

ReportID: 46490f3d-5c36-43b6-9947-bfa1254b7b62
ConversationID: cccbf22e-fa63-4e16-b11f-1fe2135fcaec
···

3. 重构agent为claude code 模式，使用subagent引用skill。参考见https://code.claude.com/docs/zh-CN/sub-agents#preload-skills-into-subagents
4. subagent启用持久内存 启用持久内存 https://code.claude.com/docs/zh-CN/sub-agents#enable-persistent-memory