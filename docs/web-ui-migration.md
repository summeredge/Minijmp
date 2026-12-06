# MiniJMP V2.0 迁移基线

## Phase 1

2026-12-06 在原工作目录核查。正式版为 `v1.4.4`，当前通过 V1.5 增量对标的开发基线为 `62e7d35`（本地 main）。现有 `next/web-ui` 已基于该提交，分支上的 `97efd76` 保留原有文档、CI 和清理工作。启动时工作区干净。

### 功能验收清单

统计和质量功能逐 ID 复用 [覆盖矩阵](minitab-parity/coverage-matrix.csv) 与 [DOE 矩阵](doe-minitab/feature-matrix.csv)。主矩阵共有 213 项，其中已实现 158 项、别名 5 项、DOE 索引 36 项、部分支持 9 项、缺失 2 项、排除 2 项、待确认 1 项。部分支持按当前 MiniJMP 的实际能力迁移。矩阵之外的产品能力按真实入口复核。

| 入口 | 当前能力 | 迁移处理 |
| --- | --- | --- |
| `start.py → code/MiniJMP.py` | 主菜单、工作区、最近文件、工具栏、帮助、配置、结果导航 | 界面重建，保留独立 Tk 入口 |
| `Worksheets`、`MTable` 和 PandasTable | 多表、活动表、编辑、选区、剪贴板、撤销与重做、排序、筛选、查询、公式、合并、拆分、子集、列变换 | 提取 DataFrame 操作及校验，重建虚拟化表格和交互 |
| `worksheets.py`、`csv_import.py`、`import_limits.py` | Excel、多表导入、CSV 编码与表头确认、数据导出、工程打开与保存 | 复用格式、限制、精度恢复和原子写入，拆分 Tk 文件选择与状态 |
| `*_dialog.py` 与统计模块 | 描述统计、检验、回归、方差分析、分布拟合、质量与能力、SPC、MSA、时序、多变量、DOE | 保留计算函数，提取列选择、数值清洗、参数校验与报告组合 |
| `stat_table.py`、`project_results.py`、`graph_layout.py` | 文本、结构化表格、图像、结果快照、图形布局、打印与导出 | 拆出结果数据与导出，复用既有工程结构及 Matplotlib 图形输出 |
| `pi_import.py → pi_reader.py → PIReader.exe` | 配置、标签搜索、插值时间区间查询、导入及导出 | 复用进程协议和路径，拆出配置、查询校验及数据交付 |
| Windows PyInstaller onedir | 资源封装、用户配置、PIReader、发布清单与验证 | 延用工具链，为 Web 入口收集离线产物并验证 WebView2 |

当前统计计算多为独立函数，但 `StatTable` 导入 Tk 视图。工程序列化与 Excel 读取混在工作表窗口模块内。Tk 对话框还承载列清洗、参数默认值和结果编排。工程文件继续使用 ZIP/JSON/Parquet v1–v3，保留工作表元数据、结果与图形布局，延续旧 pickle 拒绝规则。

### Tk 性能基线

Windows 本机，项目 Python 3.11.9、pandas 3.0.6、NumPy 2.4.6、Matplotlib 3.11.2。耗时以 ms 计。除启动的三次新进程测量及统计脚本的内部重复外，为单次样本。系统文件缓存未清空。

| 检查 | 输入与口径 | 结果 |
| --- | --- | ---: |
| 启动 | 子进程启动至安装图标、构造主窗口及首次 Tk update | 2175、2198、2081 |
| 导入 | `benchmark_f3_3.py --case csv-100k --visible`，100k × 20，SHA-256 `aefb2de922c8bd623e0150f35b49c2bae1c0783ab47a053428dae6a408479f26` | 1540.84 |
| 导入内存 | 同上，工作集基线／峰值 | 214.61／278.83 MiB |
| 表格 | `benchmark_f3_3_table.py --visible`，100k × 20，种子 20261126 | 纵向滚动 1.64，重绘 38.14，筛选 240.44 |
| 统计 | `benchmark_statistics.py F01`，种子 20261021，单自变量线性回归 | 1000 行 5.04，3000 行 12.82，10000 行 35.46 |
| 图表 | `benchmark_f3_3_plots.py --visible --repeats 1 --lifecycle-cycles 1`，种子 20261126，自打开至绘制完成 | 250k 散点 1201.95，250k 折线 543.77，500k 直方图 459.65 |

Web 对照使用相同数据和操作，单列 WebView2 子进程内存和集成进程树总内存。各迁移项在通过真实入口、参数与结果对照后才能标为完成。

## Phase 2 · 首批 API

`Workspace` 管理独立工作区，复用 Tk 的 CSV 分块读取、Excel 精度恢复、工程读写和 PIReader 路径设置。描述统计、单样本 t 检验及一元线性回归保留原计算和报告生成。工作区分页及报告返回可序列化数据，浏览器无法精确表示的整数以字符串传输。工程源文件中的报告、元数据与图布局由同一读写层保留。

Tk 多变量描述统计使用共享列清洗及计算入口。新增测试覆盖无 Tk 导入、分页、报告和工程往返。其他统计族还需逐个提取原对话框的参数与工作表语义。

## Phase 3 · 本地 MCP

使用官方 Python SDK 2.3.0，通过 stdio 启动独立工作区。完成工具发现、CSV 导入、分页、回归、散点图及报告导出的子进程验证。PI 工具复用同一 PIReader 调用。连接真实 PI Server 待现场验证。见 [客户端配置](minijmp-mcp.md)。

## Phase 4 · Web 桌面入口

安装 `requirements-web.txt`，运行 `npm --prefix web-ui ci` 和 `npm --prefix web-ui run build`，再用项目解释器执行 `start_web.py`。Tk 仍由 `start.py` 启动。Vue、TanStack Virtual 与 ECharts 产物内联在 HTML 中，pywebview 通过 WebView2 载入该字符串并注入桥，运行时无 HTTP 服务。

WebView2 158 下使用 100k × 20 的合成 CSV 通过 `tools/smoke_web_ui.py`，覆盖分页滚动、描述性统计、散点图、文本报告、工程保存重开及窗口缩小。文件选择在自动化中由固定本地路径替代。复核了 WebView2 的实际数据表截图，760 × 480 窗口通过页面溢出和状态栏边界检查。

前端采用 Vue 3（MIT）、TanStack Virtual（MIT）和 ECharts（Apache-2.0），用 Vite 与单文件插件构建。采用 pywebview 6.2.1（BSD-3-Clause）。Vite 构建生成依赖许可证清单。

## Phase 5 · 功能迁移进展

| 能力 | Web / MCP 当前范围 | 待迁移或待验收 |
| --- | --- | --- |
| 工作表 | Web 支持虚拟化查阅、文本筛选、单元格编辑、排序、撤销重做、列公式、多表新建及复制、子集、拆分、合并 | 多选编辑、剪贴板、完整查询条件及工作表计算工具；DOE 设计表编辑仍由 Tk 处理 |
| 导入与工程 | CSV 格式确认与预览、Excel 多表导入、CSV/XLSX 导出、工程和结果快照读写；Web 散点图可存为工程快照 | 旧工程多图布局编辑、全套报告输出和图表交互；PI 现场联调 |
| 描述及推断 | 描述统计、单样本／双样本／配对 t、单因子 ANOVA 分组入口、正态性默认两检验、秩检验和一元线性回归 | 自定义描述百分位、部分输入模式和统计选项、复杂回归、多因子方差分析及其他检验 |
| 质量与能力 | 帕累托图、1 型量具统计、正态与非正态连续能力及变换分析 | 1 型量具图、二项和泊松能力、阶段对比、剩余 MSA 和 SPC |
| DOE、多变量、时序 | 复用的工程格式保留工作表与历史结果 | 设计、拟合、预测、过程分析及交互仍需逐项迁移 |

以 [覆盖矩阵](minitab-parity/coverage-matrix.csv) 和 [DOE 矩阵](doe-minitab/feature-matrix.csv) 的原能力口径验收完整迁移。保留 Tk 和 PandasTable 运行依赖，供使用尚未迁移的功能。

## Phase 6 · 已测性能

运行 `tools/smoke_web_ui.py --large-scatter`。表格只渲染视口附近的行列，10 万行样本首屏实际挂载 31 行。行列通过带上限的区域请求在 Python 中切片。250,000 点散点保持全部有效观测，改用 Float64 数据传输给 ECharts，调大分批绘制粒度。WebView2 本地实测从执行分析到 ECharts `finished` 由 1836 ms 降到 1069 ms。两次均为单次样本。

| 检查 | Tk 基线 | Web 样本 | 口径 |
| --- | ---: | ---: | --- |
| 启动 | 2081–2198 ms | 1258 ms | Tk 从子进程启动至首帧，Web 从应用导入与启动至 JS 桥可用，包含的解释器启动时间不同 |
| 100k × 20 CSV | 1541 ms | 1920 ms | 相同生成器数据，Tk 至可交互，Web 至首块数值可见 |
| 大跨度纵向滚动 | 1.64 ms | 45.84 ms | Tk 现有脚本计滚动调用，Web 含桥调用及新区域取数，不能直接相除 |
| 100k 行单列筛选 | 240.44 ms | 80.82 ms | 同样按半表阈值，Tk 使用表格专项数据，Web 使用导入专项 CSV，不能视作同输入的性能提升 |
| 250k 散点 | 1201.95 ms | 1068.81 ms | 同种子和观测，Tk 包含图窗打开，Web 从运行至完整绘制 |
| 首次就绪工作集 | 214.61 MiB | 530.06 MiB | Web 约 164.81 MiB Python 和 365.25 MiB WebView2 进程树；进程工作集相加未剔除共享页 |
| 导入后工作集 | 272.82 MiB | 615.96 MiB | 同样 CSV，取工作集快照 |

Web 大散点完成时工作集 813.88 MiB，其中 Python 281.58 MiB、WebView2 532.30 MiB。Web 描述统计 100k 行从运行到报告可见 261.62 ms，尚无同口径 Tk 对照。折线、直方图、持续滚动帧率和完整冷启动对照仍待验收。
