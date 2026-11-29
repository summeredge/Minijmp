# Minijmp 菜单中文化翻译清单

本次只翻译实际运行界面中的菜单文字，不改动功能逻辑、统计结果与数据格式。

## 一级菜单

源码位置：`code/MiniJMP.py` 的 `createMenuBar()`。

| 英文原文 | 中文译名 |
| --- | --- |
| File | 文件 |
| Worksheets | 工作表 |
| Edit | 编辑 |
| View | 视图 |
| Data | 数据 |
| Tools | 工具 |
| Stats | 统计 |
| Quality | 质量 |
| Plots | 图形 |
| Debug | 调试 |
| Help | 帮助 |

列计算入口为“工具 → 列公式”，位于“数值变换”之前。

## 试验设计（DOE）（Design of Experiments）

入口位于“统计 → 试验设计（DOE）”。

| 英文原文 | 中文译名 |
| --- | --- |
| Create Two-Level Full Factorial | 创建两水平全因子设计 |
| Create General Full Factorial Design | 创建一般全因子设计 |
| Create Two-Level Fractional Factorial | 创建两水平部分因子设计 |
| Foldover Two-Level Fractional Design | 折叠两水平部分因子设计 |
| Create Two-Level Split-Plot Design | 创建多因子裂区设计 |
| Analyze Factorial Design | 分析因子设计 |
| Create Central Composite Design | 创建中心复合设计 |
| Analyze Response Surface Model | 分析响应面模型 |
| Optimize Response Surface (DOE-4) | 优化响应面（DOE-4） |
| Create Box-Behnken Design | 创建 Box-Behnken 设计 |
| Response Surface Prediction | 响应面预测 |
| Overlaid Contour Plot | 叠加等高线 |
| Create Plackett–Burman Design | 创建 Plackett–Burman 设计 |
| Create Definitive Screening Design | 创建筛选设计（DSD） |
| Analyze Screening Design | 分析筛选设计 |
| Define Custom Factorial Design | 定义自定义因子设计 |
| Define Custom Response Surface Design | 定义自定义响应面设计 |
| Define Custom Screening Design | 定义自定义筛选设计 |
| Modify Design | 修改设计 |
| Add Runs | 增加运行 |
| Select Optimal Design | 选择最优设计 |
| Evaluate Design | 评价设计 |
| Create Mixture Design | 创建混料设计 |
| Analyze Mixture Design | 分析混料设计 |
| Mixture Prediction | 混料预测 |
| Optimize Mixture Response | 优化混料响应 |
| Select Optimal Mixture Design | 混料最优设计 |
| Mixture Plots | 混料图形 |
| Create Taguchi Design (Static) | 创建 Taguchi 设计（静态） |
| Create Taguchi Design (Dynamic) | 创建 Taguchi 设计（动态） |
| Analyze Taguchi Design | 分析 Taguchi 设计 |
| Analyze Factorial Binary Response | 因子设计二元响应分析 |
| Analyze Screening Binary Response | 筛选设计二元响应分析 |
| Analyze Response Surface Binary Response | 响应面二元响应分析 |
| Analyze Factorial Variability | 因子设计变异性分析 |


## 文件（File）

| 英文原文 | 中文译名 |
| --- | --- |
| New Project | 新建项目 |
| Open Project | 打开项目 |
| Save | 保存 |
| Save As | 另存为 |
| Import CSV | 导入 CSV |
| Advanced Import | 高级导入 |
| Import PI Data | 导入 PI 数据 |
| Import Excel | 导入 Excel |
| Export CSV | 导出 CSV |
| Export Current Sheet | 导出当前表（单表 / Excel） |
| Quit | 退出 |

## 工作表（Worksheets）

| 英文原文 | 中文译名 |
| --- | --- |
| Add Sheet | 新增工作表 |
| Copy Sheet | 复制工作表 |
| Rename Sheet | 重命名工作表 |
| Delete Sheet | 删除工作表 |
| Merge Project Worksheets | 合并项目工作表 |

## 编辑（Edit）

| 英文原文 | 中文译名 |
| --- | --- |
| Undo (C-Z) | 撤销 (Ctrl+Z) |
| Redo | 重做 |
| Paste w/o header (C-V) | 粘贴（不含表头）(Ctrl+V) |
| Paste w/ header | 粘贴（含表头） |
| Copy Table | 复制整表 |
| Copy Selected (C-C) | 复制所选 (Ctrl+C) |
| Del selected & move up | 删除所选并上移 |
| Clear Selected (DEL) | 清除所选 (Del) |
| Find/Replace (C-F) | 查找/替换 (Ctrl+F) |
| Preferences | 首选项 |

## 视图（View）

| 英文原文 | 中文译名 |
| --- | --- |
| Zoom In | 放大 |
| Zoom Out | 缩小 |
| Wrap Columns | 列宽自动换行 |
| Dark Theme | 深色主题 |
| Light Theme | 浅色主题 |
| View Statistical Results | 查看统计结果 |
| Analysis Navigator | 分析导航 |

## 数据（Data）

| 英文原文 | 中文译名 |
| --- | --- |
| Create Categorical | 创建分类变量 |
| Apply Function | 应用函数 |
| Resample/Transform | 重抽样/变换 |
| Timestamp and Sampling Interval Check | 时间戳与采样周期检查 |
| Time Alignment and Resampling | 时间对齐与重采样 |
| Missing Values and Outlier Handling | 缺失值与异常值处理 |
| Time Series Filtering | 时序滤波 |
| Value Counts | 取值计数 |
| String Operation | 字符串处理 |
| Date/Time Conversion | 日期/时间转换 |
| Filter Rows | 筛选行 |
| Subset Worksheet | 子集化工作表 |
| Split Worksheet | 按类别拆分工作表 |
| Split Data Column | 拆分数据列 |
| Stack Selected Columns | 堆叠所选列 |
| Unstack Columns | 逆堆叠列 |
| Sort All Columns | 全部列排序 |
| Sort Selected Colunms | 所选列排序 |
| Copy Row 1 to Headers | 首行提升为列名 |

## 工具（Tools）

| 英文原文 | 中文译名 |
| --- | --- |
| Convert Column Names | 转换列名 |
| Convert Numeric | 转换为数值 |
| Find Duplicates | 查找重复项 |
| Table to Text | 表格转换为文本 |
| Table Info | 表格信息 |
| Calculator | 列公式 |
| Transform Values | 数值变换 |
| Group-Aggregate | 分组聚合 |
| Cross Tabulation | 交叉表 |
| Merge/Concat Tables | 合并/拼接表 |
| Pivot Table | 透视表 |
| Melt Table | 逆透视表 |
| Sample From Columns | 从列随机抽样 |
| Random Data | 生成随机数据 |
| Probability Distributions | 概率分布 |

## 计算（Calculator）

| 英文原文 | 中文译名 |
| --- | --- |
| Calculator | 计算器 |

## 统计（Stats）

| 英文原文 | 中文译名 |
| --- | --- |
| Describe | 描述性统计 |
| Describe MutliVar | 多变量描述性统计 |
| Normality | 正态性检验 |
| Confidence Intervals | 置信区间 |
| Fit Distributions | 分布拟合 |
| Correlation | 相关分析 |
| Linear Regression | 线性回归 |
| Residual Plots | 残差图 |
| Orthogonal Regression | 正交回归 |
| Correlation Matrix | 相关系数矩阵 |
| Advanced Regression | 完整回归分析 |
| Poisson Regression | 泊松回归 |
| Nominal Logistic Regression | 名义多分类 Logistic 回归 |
| Ordinal Logistic Regression | 有序 Logistic 回归 |
| Partial Least Squares Regression (PLS) | 偏最小二乘回归（PLS） |
| Time Series Analysis | 时间序列分析 |
| One Sample Mean t-test | 单样本均值 t 检验 |
| One Sample Mean Z-test | 单样本均值 Z 检验 |
| One Sample SD | 单样本标准差检验 |
| One Proportion Test | 单比率检验 |
| Two Samples t-test | 双样本 t 检验 |
| Paired t-test | 配对 t 检验 |
| Two Proportions Test | 双比率检验 |
| 1-Sample Poisson Rate | 单样本泊松率检验 |
| 2-Sample Poisson Rate | 双样本泊松率检验 |
| 2 Variances | 双样本离散度检验 |
| Multi-Sample SD Test | 多样本标准差检验 |
| Power and Sample Size for DOE | 试验设计功效与样本量 |
| One-Way ANOVA | 单因子方差分析 |
| Two-Way ANOVA | 双因子方差分析 |
| Fit General Linear Model | 固定效应一般线性模型 |
| Basic Power and Sample Size | 基础功效与样本量 |
| Contingency table & Chi2 | 列联表与卡方检验 |
| Proportion Chi Square | 比率卡方检验 |

“统计 → 非参数检验”提供单样本符号检验、单样本 Wilcoxon 符号秩检验、Mann–Whitney 检验、Kruskal–Wallis 检验、Mood 中位数检验、Friedman 检验及游程检验。

“统计 → 等效性检验”提供单样本、双独立样本及配对样本三个入口。

## 质量（Quality）

| 英文原文 | 中文译名 |
| --- | --- |
| Crossed Gage R&R | 量具 R&R 研究（交叉） |
| Nested Gage R&R | 量具 R&R 研究（嵌套） |
| Type 1 Gage Study | 量具研究（1 型） |
| Gage Linearity and Bias | 量具线性与偏倚 |
| Process Capability (Cpk) | 过程能力分析 (Cpk) |
| Cpk with Subgroups | 含子组的 Cpk |
| Normal Capability Analysis (Complete) | 正态过程能力（完整） |
| Nonnormal Capability Analysis | 非正态过程能力 |
| Binomial Capability Analysis | 二项过程能力 |
| Poisson Capability Analysis | 泊松过程能力 |
| Box-Cox / Johnson Transformation | Box-Cox / Johnson 变换 |
| Normal Capability Sixpack | 正态能力 Sixpack |
| Nonnormal Capability Sixpack | 非正态能力 Sixpack |
| Tolerance Interval | 容差区间 |
| Control Chart I/MR | 控制图 I-MR |
| Control Chart I | 控制图 I（单值） |
| Control Chart MR | 控制图 MR（移动极差） |
| Control Chart xBar/R | 控制图 Xbar-R |
| Control Chart R | 控制图 R |
| Control Chart S | 控制图 S |
| Control Chart Xbar | 控制图 Xbar |
| Control Chart xBar/S | 控制图 Xbar-S |
| Control Chart NP | 控制图 NP |
| Control Chart P | 控制图 P |
| Control Chart C | 控制图 C |
| Control Chart U | 控制图 U |
| Advanced SPC Control Charts | 高级 SPC 控制图 |
| Rare Event Charts | 罕见事件控制图 |
| Pareto Chart | 帕累托图 |
| Run Chart | 运行图 |
| Cause-and-Effect Diagram | 因果图 |
| Multi-Vari Chart | 多变异图 |
| Attribute Agreement Analysis | 属性一致性分析 |

高级 SPC 入口位于“质量”菜单，调用 `Minijmp.advanced_spc`，延迟打开
`code/advanced_spc_dialog.py` 中的 `AdvancedSPCDialog`；离线帮助主题为
`quality.advanced_spc`。提供 EWMA、CUSUM、Nelson 和 Hotelling T² 模式，
既有控制图入口保留。菜单文字保留统计缩写 SPC。

阶段对比不是独立菜单项：I-MR、Xbar-R、Xbar-S 原窗口的“启用阶段对比
（改善前/改善后）”默认不勾选，勾选后展开阶段划分、控制限模式与显著性水平设置，
由 `code/stage_compare.py` 调用 `improvement_chart.analyze_improvement`，
并在 `ImprovementChartDialog` 中展示结果表和阶段图。离线帮助主题为
`quality.improvement_chart`。未勾选时保持原有控制图流程与输出。

完整过程能力的五个入口共用 `code/capability_dialog.py:CapabilityDialog`，分别调用
`capability_normal`、`capability_nonnormal`、`capability_transform`、
`capability_sixpack_normal`、`capability_sixpack_nonnormal`，通过
`capability_analysis(mode)` 选择初始模式。窗口帮助统一使用
`quality.capability_analysis`。旧 Cpk 与含子组的 Cpk 入口、算法及帮助主题保留。
五项初始模式依次为“正态能力”“非正态能力”“变换诊断”“正态 Sixpack”“非正态 Sixpack”；
离线帮助页面为 `help/pages/capability-analysis.html`，窗口帮助与 F1 均使用同一主题。
方法、公式、Minitab 对标差异及证据状态见 [过程能力分析](capability-analysis.md)。

## 图形（Plots）

| 英文原文 | 中文译名 |
| --- | --- |
| Plot Wizard (Legacy) | 通用绘图器 |
| Store plot | 保存图形 |
| Clear plots | 清除图形 |
| PDF report | PDF 报告 |
| Histogram & Dist. Fit | 直方图与分布拟合 |
| Histogram w/ Groups | 分组直方图 |
| Histogram 2D | 二维直方图 |
| Box Plot Multiple Y | 多变量箱线图 |
| Box Plot w/ Groups | 分组箱线图 |
| Count Plot w/ Grps | 分组计数图 |
| Bar Plot | 条形图 |
| Pie Plot | 饼图 |
| Area Plot | 区域图 |
| Dot Plot | 点图 |
| Scatter Matrix | 矩阵图 |
| Contour Plot | 等值线图 |
| 3D Scatter | 三维散点图 |
| 3D Surface | 三维曲面图 |
| Line Plot w/ Grps | 线条图 |
| Time Series Plot | 时间序列图 |
| Dot Plot w/ Groups | 散点图 |
| Display Probability | 概率图 |
| Prob. Plot Compare | 概率图对比 |
| Bubble Plot | 气泡图 |
| Empirical CDF | 经验累积分布函数图 |
| Individual Value Plot | 单值图 |
| Interval Plot | 区间图 |
| Marginal Plot | 边际图 |
| Stem-and-Leaf Plot | 茎叶图 |
| Sample Probability Plot | 样本概率图 |

## 调试（Debug）

| 英文原文 | 中文译名 |
| --- | --- |
| Print DF | 打印数据框 |

## 帮助（Help）

| 英文原文 | 中文译名 |
| --- | --- |
| Help documentation | 帮助文档 |
| View Error Log | 查看错误日志 |
| About | 关于 |


## 单元格右键菜单

源码位置：`code/modified_table.py` 的 `MTable.handle_right_click()`。

| 英文原文 | 中文译名 |
| --- | --- |
| Copy Selected | 复制所选 |
| Paste | 粘贴 |
| Undo | 撤销 |
| Clear Selected | 清除所选 |
| Formulas | 公式 |

公式子菜单：向列分配公式、编辑列公式、查看列公式、删除列公式、自动计算所有公式（勾选项）、立即计算所有公式。

## 列标题右键菜单

源码位置：`code/pandastable_local/headers.py` 的 `ColumnHeader.popupMenu()`。

| 英文原文 | 中文译名 |
| --- | --- |
| Sort All by <列> ↓ | 按 <列> 升序排序全表 ↓ |
| Sort All by <列> ↑ | 按 <列> 降序排序全表 ↑ |
| Copy Columns | 复制整列 |
| Paste Columns | 粘贴整列 |
| Delete Column(s) | 删除列 |
| Flatten Index | 展开多层列名 |
| Rename Column | 重命名列 |
| Add Column | 添加列 |
| Set Alignment | 设置对齐方式 |
| Fill With Data | 填充数据 |
| Set Data Type | 设置数据类型 |

多列选择时拼接的后缀：`+%s others` → `+%s 其他列`。列名本身是用户数据，不翻译。

## 行标题右键菜单

源码位置：`code/pandastable_local/headers.py` 的 `RowHeader.popupMenu()`。

| 英文原文 | 中文译名 |
| --- | --- |
| Sort by index | 按索引排序 |
| Reset index | 重置索引 |
| Toggle index | 显示/隐藏索引 |
| Rename index | 重命名索引 |
| Copy index to column | 复制索引到列 |
| Insert a Row here | 在此处插入行 |
| Add Row(s) at bottom | 在末尾添加行 |
| Delete Row(s) | 删除行 |
| Duplicate Row(s) | 复制行 |
| Copy Rows | 复制整行 |
| Paste Rows | 粘贴整行 |
| Select All | 全选 |

## 工作表标签右键菜单

源码位置：`code/worksheets.py` 的 Notebook 标签右键处理。

| 英文原文 | 中文译名 |
| --- | --- |
| Add Sheet | 新增工作表 |
| Copy Sheet | 复制工作表 |
| Rename Sheet | 重命名工作表 |
| Delete Sheet | 删除工作表 |
| Export Current Sheet | 导出当前工作表 |


## 保留不译的内容

以下按需求保留英文，不作为遗漏项：

- 统计缩写：Cpk、Cp、GRR、ANOVA、SPC、I-MR、Xbar-R、Xbar-S、NP、P、C、U、hdf5。
- 文件格式名：CSV、Excel、PDF。
- 快捷键含义：Ctrl+Z、Ctrl+V、Ctrl+C、Ctrl+F、Del。
- 用户数据列名、Tag 名称、文件名，以及绘图历史菜单中动态生成的时间戳标签。

## 本次未翻译（不在菜单范围）

- 普通参数对话框内的控件文字、按钮与标题。
- 统计分析输出报告正文、帮助文档。
- 文件选择框标题（如 `Import from CSV`、`Export to CSV`）。
- `code/pandastable_local/app.py` 中 `DataExplore.createMenuBar()` 的菜单。该类是上游 pandastable 遗留实现，Minijmp 覆盖了 `createMenuBar()`，运行时不可达。


## 多变量分析（Multivariate Analysis）

| 英文原文 | 简体中文 |
| --- | --- |
| Principal Component Analysis (PCA) | 主成分分析 |
| Simple Correspondence Analysis | 简单对应分析 |
| Multiple Correspondence Analysis | 多重对应分析 |
| Discriminant Analysis | 判别分析 |
| Factor Analysis | 因子分析 |
| K-means Cluster | K-means 聚类 |
| Cluster Observations | 观测聚类 |
| Cluster Variables | 变量聚类 |
