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
