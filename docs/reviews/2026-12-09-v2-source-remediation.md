# MiniJMP V2.0 独立源码审查整改报告

| 项目 | 记录 |
| --- | --- |
| 开发分支 | `next/web-ui` |
| 审查基线 | `571403bf79a2b2d56cf60caed2fb67f8df0661fb` 及审查期间的相关未提交修改 |
| 历史对照 | V1.5.0 `657271973bc08b61d34c3b006f3b68fd7b9afff0` |
| 固定回归与实机基线 | `58f7e9b4890cea64840233befe553aab58778260` |
| 最终 Windows 候选 | `d80807e64e8bef55f6cec205821b4ddae61f8ce2`，仅追加 Tk Pearson 的 AST 测试基线 |
| 当前结论 | 待人工确认。原始审查报告及其部分原始反例待提供。 |

V1.5.0 用于核对功能迁移范围。统计验收采用独立公式、参考实现及目标文件明确给出的反例。目标文件有明确数值时按其输入复现，未取得原值时采用能独立触发相同缺陷的构造数据，并在对应行标明。

## 逐项整改

| 编号 | 原问题、影响与根因 | 修改与提交 | 独立参考、实测与剩余限制 |
| --- | --- | --- | --- |
| SRC-01 | 交互图写入没有容量检查，读取拒绝超过 64 MiB 的成员，造成成功保存的工程无法重开。 | `code/project_results.py` 统一图形 UTF-8 序列化字节上限，临时归档完成后才原子替换。R-A `6badb21`。 | `test_project_chart_member_capacity_boundary` 验证恰好上限及多一字节。用工作区生产编码生成 40 万行、16 曲线，超限拒存且原文件字节和重开结果一致。正常工程及 7 张各 10 万点散点的工程可重开。 |
| SRC-02 | 小数及相邻浮点值校验后的 pandas 转换可能改值。 | `code/worksheet_core/csv_import.py` 将通过 Decimal 往返检查的解析结果直接用于列推断，标准与高级导入复用。R-A `6badb21`。 | `test_numeric_inference_preserves_validated_float_values` 比较固定小数、科学计数法、两个相邻 IEEE 754 值、长整数文本及缺失值。真实 WebView2 工程重开重复核对原值。 |
| SRC-03 | 空行拼接扩宽整型为 float，丢失超过 2⁵³ 的整数，且无条件重置业务索引。 | `code/workspace_api.py` 按整数位宽使用 nullable dtype。默认无名连续 RangeIndex 重新编号，其他索引保留现有标识，新增与复制行的业务标识留空。R-A `6badb21`。 | `test_insert_rows_preserves_large_integers_and_business_index`、`test_workspace_row_and_empty_column_operations_are_atomic_and_undoable` 覆盖 int64/uint64、字符串和日期索引、默认索引、插删与撤销。真实应用重开验证 uint64 最大值及业务索引。 |
| SRC-04 | 交叉 R&R 完整模型复用固定效应 F 表，错误地用重复性均方检验零件和操作者。 | `code/GRR.py` 用交互均方检验主效应，用重复性均方检验交互，池化报告按残差均方检验。R-B `5879f73`。 | 按 [交叉量具 R&R ANOVA 方法](https://support.minitab.com/en-us/minitab/help-and-how-to/quality-and-process-improvement/measurement-system-analysis/how-to/gage-study/crossed-gage-r-r-study/methods-and-formulas/anova-table/) 计算 2×2×2 固定反例。零件、交互 SS 均为 8，F=1、p=.5。池化误差均方为 8.08/5。零交互均方时正分子得到 ∞、零分子结果不可估。Web 保存及 CSV 核对有限与无穷大 F。 |
| SRC-05 | Student t、Weibull 等复用未经估参分布校准的经验式，AD 极大时可产生越界 p。 | `code/dist_fit.py` 保留分布专用校准，移除通用经验回退。使用 log-CDF 和 log-survival 计算 AD，报告明确标记 p 不可用。R-B `5879f73`。 | `test_bimodal_fit_retains_ad_without_uncalibrated_p` 使用各 1,600 个的两个区间独立求和，Weibull AD≈574.157，Student t≈567.908，p 为空。正态、对数正态、指数和 Gamma 既有专用校准回归通过。原报告中双峰输入未取得。[NIST AD 方法](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3e.htm) |
| SRC-06 | 两对完全相关被当作 p=0，三对及以下强行生成 Fisher 区间。Web 和 Tk 的一对变量入口另有 n≥4 拦截。 | `code/utilities.py` 按有效配对计算，`code/web_regression.py` 与 `code/fit_dialog.py` 允许有效的小样本入口。R-B `5879f73`、补充 `afcd7f0`。 | n=2/3/4 正负完全相关、普通相关、常数列与缺失值测试通过。X=[1,2]、Y=[9,12] 的 r=1、双侧 p=1，n≤3 区间不可用。[SciPy Pearson 双侧精确分布](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.pearsonr.html) |
| SRC-07 | 公共分组按字典序改变 SPC 子组时序，S10 被放到 S1 之后。 | `code/control_chart.py`、`code/ctrlchart_dialog.py`、`code/web_control_charts.py` 的 SPC 专用路径按首次有效观测分组。同 ID 的非连续观测归同一子组。R-B `5879f73`。 | 使用 S1、S2、S3、S4、S5、S10，按输入排列均值 [1,3,4,5,6,2] 时无规则 3 报警，[1,2,3,4,5,6] 时有报警。跨行重复 ID 保留首次有效顺序。审查报告的完整原始输入未取得。 |
| SRC-08 | WLS 初次和二次预测套用训练权重列，更新后原目标信息仍留在历史。 | `code/web_regression.py`、`code/workspace_api.py`、`start_web.py`、`web-ui/src/App.vue`、`bridge.ts` 将权重从实际目标表传入，并在预测及绘图成功后更新报告、图形和历史。训练来源单独保留。R-C `8692d20`。 | 单测及真实 WebView2 的 A→B→C 权重依次为 train_w/b_w/c_w，错误权重失败后 B 记录不变。C 不选权重提供点预测和均值区间，指定 c_w 后提供 PI。结果重开、TXT/CSV 导出含 C 和 c_w，PNG 保留预测标题。重开恢复快照，重新预测需要重新拟合。 |
| SRC-09 | Web 报告只显示代表项系数，遗漏计算层的混杂关系与区间。 | `code/web_doe.py` 复用 `alias_groups` 与 `inference` 输出代表项、带符号完整别名和系数置信区间。R-C `8692d20`。 | C=AB 下 Y=8A 和 Y=8BC 给出 A 与 B*C 同组、系数均为 8。C=-AB 下系数 -8，证实符号。重复误差 ±.2 的区间由 `t(.975,4)×.1` 独立核对，工程和 CSV 保留组名。 |
| SRC-10 | 显示分页与工程完整报告的持久化混用，报告内容填满 16 MiB manifest。 | `code/project_results.py`、`code/worksheet_io.py` 使用 v4 JSON 报告成员，保留显示、原值与格式，单成员限额在替换文件前检查。R-A `6badb21`。 | 两份超过 16 MiB 的报告可保存重开，manifest <4 KiB。另验证超限失败原件不变、原始值转数据、分页、TXT/CSV/XLSX/PNG 导出。新读取器支持 v1–v4，老读取器无 v4 支持。 |
| SRC-11 | 缺失分组会产生空组。双因子饱和、秩亏和零误差时 Type III 推断可能产生误导输出。 | `code/one_way_ANOVA.py`、`code/two_way_anova.py`、`code/anova_dialog.py`、`code/web_hypothesis_analyses.py` 排除并报告无效行，先分辨可估计性和残差自由度，再将零误差分母区分为 ∞ 与不可估。R-B `5879f73`。 | 分组 [A,A,B,缺失] 与响应 [1,2,3,4] 得 F=3、排除一项。2×2 一格一观测拒绝饱和模型，缺格秩亏被拒绝，有重复且组内无变异的完整和加性模型分辨 ∞ 与 0/0。原报告中的退化输入未取得。 |
| SRC-12 | 历史 σ 模式仍用样本 MR 均值画中心线，控制限却依据历史参数。 | `code/control_chart.py` 历史模式中心线为 d₂σ，报告单列实际 MR 均值，默认模式保留。R-B `5879f73`。 | 100/120 交替、跨度 2、σ=1 时样本 MR=20，CL≈1.128、LCL=0、UCL≈3.686。缩放 0.01 后 CL 同比缩放，报告、图线与计算对照通过。[移动极差控制图方法](https://support.minitab.com/en-us/minitab/help-and-how-to/quality-and-process-improvement/control-charts/how-to/variables-charts-for-individuals/i-mr-chart/methods-and-formulas/methods-and-formulas-for-moving-range-chart/) |
| SRC-13 | 动态 S/N 零误差门槛以 1.0 为绝对下限，响应单位缩小后正常误差可能被拒绝。 | `code/doe_taguchi_sn.py` 用响应均方建立相对容差并保留零误差异常。R-B `5879f73`。 | 信号 [1,2,3,4]、响应 [3,5,5,7] 独立得到斜率 1.2、MSE=.4。普通与调整 S/N 在原尺度和 10⁻⁶ 尺度一致。原报告固定输入未取得。 |
| SRC-14 | 查找分页每次转字符串和匹配整个工作表。 | `code/workspace_api.py` 缓存同一工作表视图、查询与大小写条件对应的 uint32 行优先位置，返回时只读取当前页值。编辑、历史、筛选和工程切换使结果失效。R-D `f532c7a`。 | 100,000×4 数据得到 150,000 个匹配项，首扫 7 个块，用时 .139s；149 页总用时 2.356s，新增扫描为 0。核对完整位置和筛选、查询条件、编辑/撤销后的失效。耗时为本机观测。 |
| SRC-15 | Hoeffding 矩阵按有效行数平方乘计算项数增长，超规模调用阻塞交互。 | `code/nonpara_cor.py`、`code/web_regression.py`、`code/fit_dialog.py` 共用容量预检，Web 在矩阵项之间复用分析取消。R-D `f532c7a`。 | 工作量上限 50,000,000 次行对估算、528 个上三角计算项（含对角）。10 行有效的普通矩阵反序 D=1；5,000×2 或 33 列超限在配对前拒绝；首对后取消无结果登记，工作区仍可读取。 |

## 综合验收

- `707f5e4` 生产 HTML SHA-256 为 `3370b79679fe9f2a1dc24a6fffb3f34343b96f1198793e1bb846f045dd92ec66`。WebView2 实际窗口内通过 WLS 对话框和结果工具栏，使用真实 Desktop Bridge 完成导入、编辑、DOE、绘图、保存、关闭、重开和导出。测试夹具只替换原生文件路径和舍弃确认。
- 代表性工程包含 6 张工作表、3 条分析与图形结果。人为下调归档上限以验证应用层超限错误。失败前后工程 SHA-256 相同，原件随后关闭并重开。40 万行、16 曲线未替换原件另由生产编码测试覆盖。
- SRC-02 另从 Workspace 的两个真实导入入口对比普通 UTF-8 CSV 和使用 UTF-16、分号、逗号小数点与跳过首行设置的高级文本。两个入口取得相同的极小数、相邻浮点数、长整数文本及缺失值。
- Field Matrix 检查覆盖正常双列和 744×620 CSS 视口单列，新增权重控件使用现有网格。窄窗内容可滚动，操作按钮可达。
- 本地候选在 `dist/MiniJMP-WebPreview-707f5e4-Release`。运行归档包含 1,322 个条目，通过 CRC 与候选一致性校验，实际 EXE 启动显示「MiniJMP · 工作区」。从 EXE 提取的内嵌页面为 1,080,110 字节，与综合验收页面逐字节一致。构建保留 V1.5.0 标识。
- 定向用例包括普通和高级 CSV、Workspace 和工程存取、Tk/Web 统计入口、分析报告导出及软件构建。固定候选的复验见下节。

### SRC-03 追加索引复验

- 在 `707f5e4` 的产品源码上，字符串索引与默认连续索引的插删、撤销、重做及重开通过。可空 int64/uint64 业务索引插行后，Arrow 恢复索引时经浮点中间表示。带时区日期索引及秒精度日期索引的时间单位也会变化。保存时的精确比较拒绝了这三类不一致，原文件得以保留。
- 隔离工作树提交 `2ef2e1d` 依据已声明类型从物理 Parquet 列恢复可空整型索引，并还原日期索引时间单位。文本、秒精度日期、带时区日期、int64 和 uint64 五类业务索引的插删、撤销、重做及保存重开测试通过。该提交待合入后更新产品候选，`707f5e4` 的归档证据不包含这次修复。
- 保存未插行的规则日期索引还需保留频率元数据，已在隔离工作树提交 `5f8e1a1`。工程读写和五类索引场景合计 83 项通过。真实 WebView2 使用相同前端产物，在 7 张工作表的同一工程内验证了 uint64 业务标识、带时区的秒精度日期索引、高精度导入、重新预测、别名报告、超限原件保护、重开及导出。

### 最终候选复验

- SRC-03 的两项索引修复分别合入 `da83026` 和 `57f3804`。
- 独立复审发现 SRC-07 的 Web 三列入口把前 K 个原始行标签用作 K 个子组标签。整改提交 `e44f560` 在有效观测归组时取同一子组首个非空横轴标识，缺失时使用子组 ID。交错观测用例核对 D1、D2、D10 与均值 2、6.5、12 的逐组对应。质量图定向测试共 74 项通过。
- `e44f560` 生产 HTML 通过实际 WebView2 代表工程验收。七张工作表、三条分析，工程原件超限保护、高精度导入、业务索引、WLS 预测、DOE 别名和 TXT/PNG/CSV 导出均通过。
- 复审确认三列入口已通过，并复现固定组大小入口的同类错标。`7459faa` 按固定组的观测窗口读取首个非空标识，组内全空时使用组序号。固定组用例验证 D1、D2、D10 和组序号 4 与均值 1.5、3.5、5.5、7.5 对应。质量图定向测试共 75 项通过。
- `e44f560` 首次构建的标题比较超时，改用明确的 Unicode 字符重跑标题比对后通过。`c5818a0` 使用同样方式分别检查产物目录和解压 ZIP 内的 EXE，两次均在 5 秒打开「MiniJMP · 工作区」。发行归档校验通过，EXE 内嵌页面共 1,080,110 字节，SHA-256 与 WebView2 验收页面一致。
- `c5818a0` 的实际 WebView2 综合验收通过，重开工程含八张工作表及保存的三条分析。重开后分别通过 Desktop Bridge 检查标识分组和固定组大小的 Xbar-R 报告，均得 D1、D2、D10。
- 独立复审另发现可选横轴标签为空时，个体图会跳过有效观测。`c2e7d73` 以有效观测序号补标签，保留测量值和计算顺序。六点反例选择标签前后的中心线均为 19.5，控制限一致。质量图 76 项通过。独立复核覆盖个体图、按标识分组、固定窗口及每行一组四条路径，SRC-07 未发现 P1 遗留。
- 回归发现 30 条历史预期仍冻结旧的 AD p 值、交叉 R&R 表格、历史 σ 中心线或统计实现 AST。用 `f152f21`、`4dbac0c` 核对并同步这些断言，涉及的专项复验分别为 181、51 及 15 项通过。
- `a33ed70` 保留 Tk Pearson 对常数列的入口校验，仍允许两对有效观测。独立复核从真实 Tk 分析入口取得 N=2、r=1、双侧 p=1，并验证两个方向的常数列均在创建绘图窗口前报错。`d80807e` 同步该入口的 AST 守卫。
- `034547d` 从 Parquet 的列声明恢复单层业务索引名称，包括无名索引。带重复无名索引的工作表在排序、筛选、行列编辑及保存重开后保留格式与索引。独立复核还验证了无名字符串索引及超过 2⁵³ 的无名整数索引在帧序列化时保留业务值。
- `58f7e9b` 的 WebView2 代表工程验收通过，覆盖八张工作表及三条保存的分析，同时核对三种 SPC 入口。个体图的原第 4 个观测值 100 保留，中心线为 19.5。工程重开后，无名 uint64 业务索引保留名称和精度。
- `d80807e` 归档校验通过，产物目录和解压便携 ZIP 的 EXE 均在 6 秒打开「MiniJMP · 工作区」。内嵌 HTML 的 SHA-256 与 `58f7e9b` 实机验收一致，抽查的 16 个应用模块字节码一致。软件保留 V1.5.0 版本标识。

### 整体回归与结论

- 覆盖 234 个测试文件。首轮合计 7,193 项通过、5 项失败、4 项跳过。DOE 筛选 GUI 的 322 个参数化用例以独立进程分组，全数通过。
- 5 项失败均通过定向复验。一项 Tk Pearson AST 守卫在仅调整测试数据的 `d80807e` 验证。三项 Windows 启动弹窗断言在 `58f7e9b` 单独串行通过。一项 MCA 导出在首次运行遭遇 Windows 文件替换拒绝，在同提交单独通过。合计 7,198 项通过、4 项跳过、0 项未恢复失败。
- 复审复核了 SPC 四种布局、Tk Pearson 小样本与常数列入口，以及无名业务索引。复审确认这些修复通过。原始审查报告和 SRC-05、07、11、13 的完整原始输入仍待取得，当前证据覆盖任务文件给出的反例与另行构造的独立反例。综合结论为待人工确认。

| 候选产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-d80807e-Windows-x64-portable.zip` | 122,042,946 | `67CD6BBB05FF069DCC433887CE5912433899546EC954BE4CDA23557BC4198167` |
| `MiniJMP-WebPreview-d80807e-Source.zip` | 22,187,528 | `A8149A6865FD28B45312B35C8E8C18CB0E9E2517958ED97F0E94212C508B0FA3` |
| `SBOM.cdx.json` | 650,444 | `5E36F8477BB720C72027BF647DA234396AF5F7F61F3948F5EC858580C5D96A5F` |

## 格式兼容

新读取器继续读取 v1/v2/v3（包括内联报告、旧内联图形和已分离图形）。含独立报告的 v4 需要新读取器，既有旧读取器的版本白名单为 1–3。工程依然采用 JSON/Parquet ZIP 和原子替换。
