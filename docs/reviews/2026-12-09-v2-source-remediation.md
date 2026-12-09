# MiniJMP V2.0 独立源码审查整改报告

| 项目 | 记录 |
| --- | --- |
| 开发分支 | `next/web-ui` |
| 审查基线 | `571403bf79a2b2d56cf60caed2fb67f8df0661fb` 及审查期间的相关未提交修改 |
| 历史对照 | V1.5.0 `657271973bc08b61d34c3b006f3b68fd7b9afff0` |
| 固定回归与实机基线 | `58f7e9b4890cea64840233befe553aab58778260` |
| 最终 Windows 候选 | `7aed60aa73dd3934a763fdf83de3e07c5849d57b`，统一包含统计、工程持久化及后续复审整改 |
| 历史回归候选 | `d80807e64e8bef55f6cec205821b4ddae61f8ce2`，仅追加 Tk Pearson 的 AST 测试基线 |
| 当前结论 | 候选构建与直接相关验证通过，等待用户人工验收及 V2.0 正式固化授权。原始审查报告及其部分原始反例仍待提供。 |

V1.5.0 用于核对功能迁移范围。统计验收采用独立公式、参考实现及目标文件明确给出的反例。目标文件有明确数值时按其输入复现，未取得原值时采用能独立触发相同缺陷的构造数据，并在对应行标明。

## 最终候选统一构建（7aed60a）

- `next/web-ui` 的 `7aed60aa73dd3934a763fdf83de3e07c5849d57b` 已推送至 `origin/next/web-ui`，本地 HEAD 一致且工作区干净。构建使用 `tools\build_windows_release.ps1 -WebPreview`、锁定依赖和独立发布环境；产品版本保持 V1.5.0 / 1.5.0.0，不创建正式标签。
- 候选交付目录为 `dist\MiniJMP-WebPreview-7aed60a-Release`。运行包 117,813,589 字节，SHA-256 `7E7BB996759397406DDA13583D3B4F633728D1D579F8BF3A0790535337A92A1E`；源码包 22,221,622 字节，SHA-256 `39754F3C3710C8C0AEB1FE480A53E7412C0B5025E79F2040CE9F49A627F2EF77`；SBOM 618,330 字节，SHA-256 `AC9632B6B7595FBE06A10F90819890921D6EF6C12EB4855A0752C71FB5AEC38E`。
- 归档 CRC、1,322 项运行归档、1,308 项源码归档、384 项 SBOM 组件、公开候选一致性检查和两次 EXE 启动均通过；无测试目录、缓存、开发环境文件、加密文件或三个专有 PI SDK DLL。内嵌 `minijmp_web_assets` 与 `web-ui/dist/index.html` 均为 1,080,110 字节且逐字节一致。
- 已记录的 563 项定向测试保留为整改阶段历史基线；本次补充尚未纳入该批次的 `test_review_final_round.py`、`test_g16_statistics.py`、`test_g9_tables.py`，得到 260 passed、0 failed。未重跑全量回归。
- 候选 EXE 实测打开 5 行×3 列工作表，运行描述性统计并进入结果页，保存后关闭重启并重新打开工程；工作表、统计结果和统计数值均保留。真实 PI Server、企业 Defender/DLP、普通用户部署与人工完整业务验收仍未执行。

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

新读取器继续读取 v1/v2/v3（包括内联报告、旧内联图形和已分离图形）。含独立交互图或独立报告的 v4 需要新读取器，既有旧读取器的版本白名单为 1–3。工程依然采用 JSON/Parquet ZIP 和原子替换。

## 第二轮独立复审整改（R-01～R-07）

审查基线为 `next/web-ui` 的 `c0068c8`，Windows 候选基线 `d80807e`，V1.5.0 对照 `6572719`。本轮仅处理七项残余缺陷，不重复上轮已关闭项。

| 编号 | 根因与修改位置 | 原始反例与修复后结果 | 回归与关闭条件 |
| --- | --- | --- | --- |
| R-01 | `code/web_control_charts.py::_run` 先对全部所选列调用 `filter_voids`，可选横轴标签为空时整行被丢弃。改为只按统计必需列（P/U 两列，NP/C 一列）判断有效观测，标签按原观测位置取值，空标签用该观测的顺序号。`utilities.filter_voids` 未改。 | P 图不合格数 `[1,2,3,100,5,6]`、各组基数 100、第 4 组标签为空：加标签前后均 6 点，CL 均为 0.195，LCL/UCL 均为 0.0761398/0.3138602，第 4 点及报警保留；标签为 D1、D2、D3、4、D5、D6。NP、C、U 用各自有效算例验证统计表与报警不变。 | `test_web_attribute_control_chart_ignores_missing_axis_label` 四类图通过；既有个体图与分组标签测试继续通过。关闭。 |
| R-02 | MultiIndex 插入空索引行后，Parquet 物理列为可空整数，Arrow 读回时把层级转为浮点，`_write_frame` 的无损比较因此拒绝保存。`code/worksheet_io.py` 在工程元数据中显式保存各层 `levels`（按标量编码，避免 `tolist()` 的浮点化）、`codes` 与名称，读取时按声明 dtype 重建并保留缺失码；无该字段的旧工程仍按原逻辑读取。`code/workspace_api.py` 的 `grid_page` 按层级码读取行标签，避免 MultiIndex 切片把大整数层级升为浮点。 | `(10,A)`、`(20,B)` 插入第 2 行后保存、重开、撤销、重做均保留 int64 层级与缺失码 `[0,-1,1]`；相邻 `2^53/2^53+1`、`2^63-2/2^63-1`、`-2^63/-2^63+1` 同样通过；标签为 `1000000000000000000, A`、`NaN, NaN`、`1000000000000000001, B`。 | `test_multiindex_insert_save_reopen_and_undo_keeps_integer_levels` 四组取值通过；真实 WebView2 插入、保存、重开及标签核对通过；原有索引与工程往返批次 162 项通过。关闭。 |
| R-03 | `wire_cell` 先对 NumPy 最小 int64 执行 `abs`，溢出后仍为负数，被误判在安全整数范围内并返回数字。改为先转 Python `int` 再判断 `-2^53 < n < 2^53`。底层整数列与统计语义不变。 | `-2^63`、`-2^63+1`、`2^63-1` 及正负 2^53 两侧相邻整数经 `page`、`grid_page`、`copy_cells`、工程保存重开均得到精确十进制文本；真实 WebView2 单元格渲染与系统剪贴板一致。 | `test_workspace_wire_precision_survives_page_copy_and_project_round_trip` 通过；真实 WebView2 六个边界值核对通过。关闭。 |
| R-04 | 提交边界原先只在 `Workspace.analyze` 计算返回后检查取消，`start_web.Desktop.analyze` 又在结果已登记后再次丢弃返回值，造成“取消但已登记”。现在以 `Workspace.analyze` 计算返回处为唯一提交点：此前取消抛 `InterruptedError` 且不登记；此后取消按成功返回。`start_web` 不再把已提交结果改为 `None`。 | 真实 Desktop→Workspace 路径中，渲染阶段阻塞时触发取消，返回结果索引 3、历史由 3 增至 4；提交前取消时历史保持 3、工程修改状态不变。 | `tests/test_web_project.py` 取消边界 9 项及真实 WebView2 两种时序通过。关闭。 |
| R-05 | 预测来源只从 WLS 报告中的“预测工作表”列推断，OLS 等模型没有该列，`_prediction_context` 返回空。`code/web_regression.py` 对所有外部预测写入“预测工作表”，仅 WLS 追加权重列；`code/workspace_api.py` 将 `prediction_sheet` 作为结果元数据保存，重复预测时更新，并保留旧工程从参数推断的读取路径。 | OLS 以 A 训练，预测 B 后改预测 C：快照、历史、工程重开、CSV 导出均标识 C，预测值 6.0666667/14.8666667 与独立拟合一致；WLS 原有权重行为保持。 | `test_ols_reprediction_keeps_prediction_source_across_results`、WLS 既有测试及真实 WebView2 A→B→C 通过。关闭。 |
| R-06 | `dynamic_sn` 用未中心化的响应平方均值作零残差门槛，响应整体平移 10⁶ 后门槛被抬高，正常 MSE 0.4 被判为不可辨识。改为以中心化响应的均方作为有效变化尺度，保留相对容差与完美拟合拒绝。 | 原始响应 S/N 5.563025 dB，缩小 10⁻⁶ 后 5.563025 dB；整体加 10⁶ 后斜率 1.2、MSE 0.4、S/N 5.563025 dB。另以斜率 1、MSE 0.02 的等价构造响应核对 16.989700 dB 的审查值，缩放与平移后一致。完美拟合 `[2,4,6]` 仍报“MSE 为零或数值上不可辨识”。原审查响应未提供，构造算例不等同原样复现。 | `test_dynamic_sn_is_invariant_to_response_offset`、`test_dynamic_sn_matches_review_high_baseline_case` 与田口动态 16 项通过。关闭。 |
| R-07 | 工程版本只在报告块为独立成员时升到 v4，外置交互图仍写 v1，与实际归档成员不符。`code/worksheet_io.py` 改为任一结果含独立 `blocks` 或 `chart` 成员即写 v4，并在读取时拒绝“外置成员却标旧版本”的清单。`docs/release/INSTALL-USAGE.md` 说明 v4 及兼容方向。 | 仅静态 PNG 仍为 v1；内联/外置交互图、外置报告、混合结果均为 v4，成员为 `results/chart_*.json`、`results/report_*.json`。V1.5.0 读取静态工程成功，读取 v4 三类工程均提示“不支持的工程格式或版本”。 | `test_project_version_follows_external_members` 四类通过；V1.5.0 `worksheets.read_project_file` 实测通过。关闭。 |

### 定向验证汇总

- `tests/test_workspace_api.py` 206 项通过；`tests/test_web_project.py` 32 项通过；工程读写、工作表、布局、DOE 持久化、安全与 pickle 批次 162 项通过；质量图、田口动态/静态、高级回归与报告 279 项通过。上述为按改动范围选择的定向批次，不是跨提交累计的全量成绩。
- `npm run build`（`vue-tsc --noEmit` + Vite）通过，679 modules。
- 真实 WebView2 使用生产 HTML 与 Desktop/Workspace：P 图标签不变性、六个整数边界值的单元格/剪贴板、MultiIndex 插入保存重开、OLS 预测来源 C、提交前后两种取消时序均通过。证据 `webview.json` 记录 `result: PASS`。
- 该轮候选由当时干净提交 `1f3698c` 构建：`dist/MiniJMP-WebPreview-1f3698c-Release/`，运行归档 1,322 文件、源码归档 1,307 文件、SBOM 384 项组件，CRC、公开候选一致性校验与独立解压启动通过。内嵌 HTML 为 1,080,110 字节，SHA-256 `3370B79679FE9F2A1DC24A6FFFB3F34343B96F1198793E1BB846F045DD92EC66`。该包已被 `7aed60a` 最终候选取代；更早的 `7f47f1a`、`2c7dfc8`、`d7c91c5` 候选不再分发。

| 候选产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-1f3698c-Windows-x64-portable.zip` | 117,800,169 | `4380B878E0ADC77A6788EE3D32610863A82845D6AF04CCD583032663B74C2647` |
| `MiniJMP-WebPreview-1f3698c-Source.zip` | 22,197,491 | `7A54DC4E8956316CEE4FB515E46A86135C585FB2FB3E58A95A661E24CCE9FE5C` |
| `SBOM.cdx.json` | 618,330 | `358FC1AAC5B7B51AAC4ABE222F2CACFFD49CA64F0D86435F4856C50AB1B5000D` |

该轮结论：七项缺陷均已按各自关闭条件完成源码、定向测试及真实桥接/归档验证；后续已由 `7aed60a` 提交并推送，未合并 main、未创建正式发布标签。

## 第三轮复审整改（RR-01～RR-08，已并入 7aed60a）

复审基线为 `next/web-ui` 的 `1f3698c`（整改时工作区 HEAD `7b2271a`）。本轮当时在工作区就地修改、未提交 Git，便于独立复审核对 diff；相关修改最终由 `7aed60a` 提交并推送。

| 编号 | 根因与修改位置 | 原始反例与修复后结果 | 回归与关闭条件 |
| --- | --- | --- | --- |
| RR-01 | `code/worksheet_io.py::read_project_file` 额外拒绝“结果含外置 `blocks`/`chart` 成员但版本小于 4”，而旧写入器确实生成过这类 v1/v2/v3 归档。删除该一致性拒绝，保留 ZIP 路径、成员集合、单项容量与解压上限校验。新写仍按实际成员升到 v4。 | 用 `0d59b9e` 的历史 writer 生成 v1 内联图、v1 外置图、v3 外置图+布局；当前读取器三份均可读，`ext_v3_layout.dexpl` 重存后 manifest 为 v4。另以真实写入结果改回 v1/v2/v3 的测试覆盖三种历史清单，内联 v1 图形仍可读。 | `test_legacy_archived_charts_still_open_and_resave_as_v4`（v1/v2/v3）与 `test_legacy_v1_inline_chart_still_opens` 通过；V1.5.0 读取 v1/v3 仍成功。关闭。 |
| RR-02 | MultiIndex 层级在 Parquet 中经 Arrow 物理列往返，大整数会被浮点化；`to_flat_index()` 也会把缺失码层升为 float。`code/worksheet_io.py` 将 `levels`/`codes`/`names` 移入独立成员并按声明 dtype 重建；`code/workspace_api.py` 新增 `_index_values`（按层级码读标量）与 `_index_as_columns`（Int64/UInt64/string/DatetimeIndex/boolean），`grid_page` 按层级码生成标签。 | `(9007199254740993,'A')`、`(9007199254740995,'B')` 插行后复制索引列得 `(9007199254740993,'A')`、`(None,None)`、`(9007199254740995,'B')`，重开一致；重置并保留索引列为 Int64 的 `9007199254740993 / <NA> / 9007199254740995`。日期+整数两层插行保存后层级为 `datetime64[us]`/`int64`，缺失码 `[0,-1,1]`，标签 `2026-01-02 00:00:00, 10`、`NaN, NaN`、`2026-01-03 00:00:00, 20`。 | `test_multiindex_copy_reset_and_reopen_keep_large_integer_values`、`test_multiindex_datetime_and_integer_insert_round_trip` 及既有四组整数索引用例共 8 项通过；真实 WebView2 复制、标签、保存重开通过。关闭。 |
| RR-03 | 多层索引副本原写入 16 MiB manifest，60 万行连续 10¹⁸ 索引即超限。索引副本超过 1 MiB 时改写入独立成员 `worksheets/index_XXX.json`（独立上限 256 MiB），小索引仍内联在 manifest 以保持 v1 兼容；超限在临时文件阶段报错，`os.replace` 前失败不替换原件。 | 60 万行、第一层 10¹⁸ 连续、第二层周期 50：索引成员 29.0 MiB，manifest 957 字节，版本 v4，重开 int64 首值精确。180 万行、低基数两整数层：成员 86.5 MiB，重开精确。monkeypatch 将上限调至 1 KiB 时保存报错且原文件字节不变，读取同样拒绝。 | `test_large_multiindex_uses_separate_member_and_keeps_original_on_limit` 通过；两个原始规模反例实测通过。普通多层索引工程仍为 v1，V1.5.0 可读。关闭。 |
| RR-04 | `fit_dynamic` 用未中心化 `lstsq`，大基线或常数响应的舍入残差被当成真实误差；`dynamic_sn` 门槛只看中心化尺度，无法识别这类浮点残差。改为对自由截距模型先中心化再估计斜率，并给出 `mse_floor`（响应量级 8 ulp）；`dynamic_sn` 同时比较相对尺度与 `mse_floor`。固定参考点定义与既有公式不变。 | X=`[0,0,1,1]`、Y 常数 1：斜率 0、MSE 0，S/N 报“不可辨识”；Y=`10¹⁰+2+2X`：斜率 2、MSE 0，同样报不可辨识。原 `Y=[1,1.2,2,2.2]` 得 16.989700043360 dB，缩放 10⁻⁶ 同值，平移 +10⁶ 为 16.989700045383 dB（差值约 2e-9 dB，属双精度舍入）。完美拟合仍报 MSE 为零。 | `tests/test_doe_taguchi_dynamic.py` 19 项通过，含新增两个退化反例与实际 `analyze_dynamic` 组合报表拒绝路径；平移断言按浮点精度放宽到 1e-6 dB 并在用例中注明依据。关闭。 |
| RR-05 | 可选标签回填用 `utilities.is_void`，该函数不识别 `pd.NaT`/`pd.NA`。在 `code/web_control_charts.py` 适配层新增 `missing_label`（先 `pd.isna` 再 `is_void`），公共函数未改。 | P/NP/C/U 四图分别以 None、`pd.NA`、`NaT` 作第 4 组标签：标签均回填为 4，有效点数、控制限表与异常点记录与原无标签结果一致。 | 新增 12 项参数化用例与既有缺标签用例共 16 项通过。关闭。 |
| RR-06 | `update_regression_result` 在预测成功、图形渲染前就写 `record['prediction_sheet']` 和参数，PLS `cv=0` 请求 CV 图时渲染抛错但历史已改。改为先完成预测与图形，全部成功后再一次性写入目标、报告、参数与 PNG。 | PLS `cv=0`、`n_components=1`、目标 B 后请求 C 的 CV 图：返回“请启用 PLS 交叉验证后查看误差曲线”，`result_snapshot` 与 `result_history` 完全不变，仍为 B；随后预测 C 成功，重开工程仍为 C。 | `test_pls_cv_rejection_keeps_previous_prediction_target` 与真实 WebView2 路径通过。关闭。 |
| RR-07 | 旧工程只在参数保存预测目标，`rename_dataset`/`remove_dataset` 仅比较 `prediction_sheet` 字段，旧记录改名后仍指向旧名、删除后仍显示不存在目标。新增 `_prediction_link` 统一新旧链接判定（旧记录要求报告含“预测工作表”），改名/删除与快照均走该判定；报告内文本保持生成时内容。 | 旧 WLS/OLS 记录（无 `prediction_sheet`，参数 B）改名 B→B2 后快照与参数均为 B2，报告文本仍为 B；删除 B2 后快照无 `prediction_sheet`、参数键移除。新记录 OLS A→B→C 快照、历史、重开、CSV 均为 C。 | `test_legacy_wls_parameter_target_follows_rename_and_removal`、`test_ols_reprediction_keeps_prediction_source_across_results` 通过。关闭。 |
| RR-08 | `packaging/windows/USAGE.txt` 与 `docs/release/INSTALL-USAGE.md` 未写 v4 外置成员、64 MiB 单成员上限，并把 V1.5.0 笼统写成不支持 v3。 | 两份说明改为：v4 覆盖外置交互图、外置报告及多层索引成员；单图/报告 64 MiB、索引成员 256 MiB；V1.5.0 读取白名单 v1–v3，实测可读纯布局 v3，v4 提示版本不支持。 | 文档修改与 `test_windows_release_tools.py`、`test_release_workflow.py` 文档守卫通过。关闭。 |

### 定向验证与未验项

- `tests/test_workspace_api.py tests/test_web_project.py tests/test_worksheets.py tests/test_g6_quality_charts.py tests/test_doe_taguchi_dynamic.py tests/test_file_io.py tests/test_web_equivalence.py tests/test_release_workflow.py tests/test_windows_release_tools.py` 合计 551 项通过（其中 workspace/web_project/worksheets 300 项、质量图 92 项、田口动态 19 项、工程与发行守卫 140 项）。上述为按改动选择的定向批次，不是全量回归成绩。
- `npm run build`（`vue-tsc --noEmit` + Vite）通过，679 modules，产物 1,080.11 kB。
- 真实 WebView2（生产 HTML + Desktop/Workspace）通过 RR-02 复制/标签/保存重开、RR-04 提交前后取消、RR-05 `NaT` 标签、RR-06 PLS 拒绝保持与成功切换；证据 `webview-rr/webview.json`，`result: PASS`，工程 SHA-256 `c934e3ee…23ba`。
- 未验证（整改当时）：尚未重新构建 Windows 候选包、尚未做候选 EXE 启动冒烟；后续已由 `7aed60a` 完成构建与启动冒烟。大索引 60 万/180 万行仍未做前端渲染实测，仅验证后端保存重开。RR-04 原始审查响应未提供，使用文件给出的 X/Y 与等价公式反例。
- Git（整改当时）：修改留在工作区；后续已由 `7aed60a` 提交并推送至 `origin/next/web-ui`，未合并 main、未创建正式标签。

## 第四轮复审整改（RR-08a、RR-02a/b/c、RR-03、RR-04、RR-07、RR-08，已并入 7aed60a）

本轮当时在上一轮工作区基础上继续修改、未提交；相关修改最终并入 `7aed60a`。用 `6572719` 的真实读取器（`worksheets.py` + `project_results.py`）复核，单文件近似会误判，以下结论均来自完整旧版读取器。

| 编号 | 根因与修改 | 复现与修复后结果 | 验证 |
| --- | --- | --- | --- |
| RR-08a | 含缺失码的整数索引、日期层级依赖显式 `minijmp_multi_index`，但工程仍写 v1，旧版按 Parquet 物理列读成浮点并静默另存。新增 `_index_meta_required`：缺失码整数/布尔层、日期层、元组/时间戳标签列均按内容升 v4；另对单层可空整数索引（`_single_index_needs_v4`）同样升 v4，因为它同样经浮点读回。无缺失的普通多层整数索引仍写 v1。 | 旧版对插空行 `9007199254740993/9007199254740995` 的 v1 文件读出 `9007199254740992.0/9007199254740996.0` 并成功另存；单层可空 Int64 索引同样被读成浮点。现在两者均写 v4，旧版报“不支持的工程格式或版本”，新版精确读回。普通 `(10,A)/(20,B)` 仍 v1，旧版可读。 | `test_indexed_projects_are_labelled_by_content_requirement`（含单层可空整数）、`test_plain_multiindex_project_keeps_v1_for_older_readers`、`test_multiindex_insert_save_reopen_and_undo_keeps_integer_levels`；真实旧读取器实测。 |
| RR-02a | `_encode_json` 不识别 `Timestamp`，索引复制成元组列后整档拒存。新增 `$timestamp`（ISO8601）与 `$timedelta` 标签及解码，并把含元组/时间标签的对象列按内容升 v4。 | 日期+整数索引复制到列后保存成功，重开元组仍为 `Timestamp` 与整数，网格与剪贴板保留 `.123000` 精度。 | `test_multiindex_copy_datetime_level_round_trips_exactly`；真实 Workspace 网格/剪贴板/重开实测。 |
| RR-02b | 日期层恢复用 `pd.to_datetime(values)` 按首个值推断格式，同层整秒与小数秒混合时另存失败（正序、反序、带时区均复现）。改用 `format='ISO8601'` 逐值解析，再按声明单位/时区重建。 | 混合精度层保存、打开、不编辑另存、重开均成功，顺序与 `.123` 精度保留；正序、反序、`Asia/Shanghai` 时区用例通过。 | `test_multiindex_mixed_precision_datetime_saves_and_reopens`（正/反序）；真实 Workspace 保存重开。 |
| RR-03 | 仅按单表 1 MiB 判断内联，18 张表各带索引副本时 manifest 超 16 MiB。新增全工程 `INLINE_INDEX_BUDGET = 8 MiB` 累计预算，超出部分写独立成员；不抬高 manifest 16 MiB 上限。 | `c0068c8` 生成的 18 表、各 175000×1 uint8、两层索引工程 12,860 字节可打开；新版另存 99,135 字节，manifest 11,569,182 字节（<16 MiB），7 张索引外置、11 张内联。 | `test_many_sheets_keep_index_copies_out_of_the_manifest`；真实旧档打开→另存→重开；60 万/180 万单表复跑仍为 29.0/86.5 MiB 成员、manifest 957 字节。 |
| RR-04 | `fit_dynamic` 原用未中心化 `lstsq`；上一轮的 `mse_floor` 以响应绝对量级计算，既拒绝真实小残差又放过高信号偏移。改为先减参考观测（`x[0]`/`y[0]`）再中心化两轴，斜率/残差在偏移坐标计算；`mse_floor` 用偏移后两轴的 `np.spacing` 与实际斜率传播；`dynamic_sn` 只与 `mse_floor` 比较，去掉宽泛的 `1e-12×方差` 阈值。 | X=`[1700000000×2,1700000000.01×2]`、Y=`[1,1,3,3]`：斜率 200.00019、MSE 0，报不可辨识，不再出 135.4635 dB。X=`[0,0,1,1]`、Y=`10^15+[1,2,3,4]`：斜率 2、MSE .5、S/N 9.03089987 dB。X=`[0,1,2]`、Y=`[0,100,200.0001]`：MSE 1.6667e-9、S/N 127.78151685 dB。原 16.989700 dB 缩放/平移保持；常量、完美拟合仍拒绝。 | `tests/test_doe_taguchi_dynamic.py` 23 项通过，含新增三个反例与实际 `analyze_dynamic` 高信号偏移路径。 |
| RR-02c | `_index_as_columns` 只处理整数/布尔/日期，float 层落入字符串分支，保留索引重置后 `10.5` 排在 `2.5` 前。新增 Float32/Float64 可空列分支。 | float 索引重置后为 `Float64`，保存重开排序为 `[2.5, 10.5]`；整数、字符串、布尔、日期分支回归通过。 | `test_reset_keeps_float_index_level_numeric`。 |
| RR-07 | 旧档删除预测表后仅参数残留 B，加载时未清理；新建同名 B 后 `_prediction_link` 重新绑定。`open_project` 现按加载时的表集合一次性解析旧参数：存在则写 `prediction_sheet` 稳定链接，不存在则删除 `prediction_dataset`/`prediction_weight`，同名新表不会复活。 | 用 `c0068c8` 真实生成 A→B（weight_B）→删 B 的旧档：新版打开不显示 B，新建同名 B 后仍不绑定，改名 Unrelated、另存重开均无链接；报告文字与统计保留。 | `test_stale_legacy_prediction_target_does_not_rebind_to_new_sheet`；真实 `c0068c8` 归档实测；旧 B 正常改名/删除与 RR-06 用例回归通过。 |
| RR-08 | 两份说明把 V1.5.0 写成可读 v1 外置图，并用“版本白名单”暗示内容兼容。按真实旧读取器改写：v1 内联图、v3 纯布局可读；外置 `results/chart_*.json` 的 v1/v2/v3 报“工程文件结构无效”；v4 与元组/时间戳标签拒绝；注明历史上已被旧版改值的文件无法恢复。 | 真实旧读取器实测：`ext_v1`/`ext_v3_layout`（外置 chart）报结构无效，`inline_v1`、纯布局 v3 可读，v4 报版本不支持。 | `test_windows_release_tools.py`、`test_release_workflow.py` 40 项通过。 |

### 本轮验证与未验项

- 定向 pytest：`test_workspace_api.py test_web_project.py test_worksheets.py test_g6_quality_charts.py test_doe_taguchi_dynamic.py test_file_io.py test_web_equivalence.py test_release_workflow.py test_windows_release_tools.py` 合计 563 项通过。为按改动选择的定向批次，不是全量回归成绩。
- 真实 WebView2（生产 HTML + Desktop/Workspace）复跑通过 RR-02 复制/标签/保存重开、RR-04 提交前后取消、RR-05 `NaT` 标签、RR-06 PLS 拒绝保持与成功切换，`result: PASS`，工程 SHA-256 `531b8a5d…7c4e`。
- 未验证（整改当时）：尚未重建 Windows 候选包、尚未做候选 EXE 冒烟；后续已由 `7aed60a` 关闭这两项。大索引只做后端保存/重开，未做前端渲染；RR-04 原始审查响应未提供。
