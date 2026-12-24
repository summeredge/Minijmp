# MiniJMP 全项目代码审查

> 阶段记录：原命令与通过数只适用于文中验收版本，不是当前 Web 版复跑步骤。退役 Tk 测试可在迁移前提交 60dbc2f 查阅；现行入口和未覆盖项见[历史证据与现行复验](../repository-evidence.md)。

2026-12-01 · Windows x64 · 本地 main · v1.4.2 · `359d713237df92c645e80de1f64eff02b3370047`

## 一、总体结论

审查面向一名 Windows 桌面用户使用多张工作表进行统计分析、绘图和工程保存的流程。开始时工作树干净。审查对象为当前检出的代码、帮助、依赖锁和测试。

MiniJMP 的基础检验、线性回归及单因子方差分析在抽查算例中与独立计算一致。筛选编辑撤销、跨表输出及工程往返有真实 Tk 测试支持。当前版本仍有一项会漏报越限的质量控制缺陷，以及四项会丢失计算结果或误导报告解读的高优先级问题。

**最高优先级是历史 σ 下的 S 控制图。** 当子组大小为 3、历史 σ=2 时，样本标准差 4.8 已超过正确上限 4.552，当前报告使用 5.136 并漏报。现有测试也接受该错误限值。另一个需要优先处理的故障边界是打开 B 工程后导航恢复失败，下一次保存会把 B 的表写入原先的 A 文件。本次用两个临时工程验证了完整后果。

| 级别 | 已确认 | 待验证 | 合计 |
|---|---:|---:|---:|
| P0 严重 | 1 | 0 | 1 |
| P1 高 | 4 | 0 | 4 |
| P2 中 | 9 | 2 | 11 |
| P3 低 | 4 | 0 | 4 |
| **总计** | **18** | **2** | **20** |

按根因统计。待验证项分别涉及桌面会话的原生中止条件和大对象导入的峰值内存。另列一项有实测数据的低优先级性能优化。测试失败数另行汇总。

**测试基线。** 共收集 6732 个节点，逐节点核对的分段结果为 **6673 通过、52 失败、7 跳过**。原单进程运行和一个后续 GUI 批次分别发生原生中止，剩余节点已在新进程补跑。成功覆盖所有收集节点，但没有一次从头到尾完成的单进程运行。52 个失败及另外执行的复查见第四节。

## 二、问题清单

### F01 · P0 · 指定历史标准差的 S 控制图会漏报越限子组

**已确认** · 修复复杂度 **低至中**

- **位置与调用路径**　[code/MiniJMP.py:345–348](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/MiniJMP.py#L345-L348) 的 Xbar-S 和 S 单图入口 → [code/ctrlchart_dialog.py:225](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/ctrlchart_dialog.py#L225) → [code/control_chart.py:444](../../code/control_chart.py#L444) 的 `x_plot` → `:122` 的 `xBar_S` 历史 σ 分支。
- **根因与影响**　图上绘制原始子组样本标准差 S，历史过程标准差 σ 却直接作为 S 的中心线。正态过程下 E(S)=c₄σ，SD(S)=σ√(1−c₄²)。这会抬高上限，使真实越限点不出现在异常报告中。
- **触发与证据**　历史均值 0、σ=2、k=3，子组 `[-4.8,0,4.8]` 和 `[-1,0,1]`。实际报告中心线 2、UCL 5.13634，第一组 S=4.8 未报警。n=3 时 c₄=√π/2，独立计算应为中心线 1.77245、UCL 4.55196、LCL 0。[tests/test_independent_subgroup_charts.py:59](../../tests/test_independent_subgroup_charts.py#L59) 虽独立算 c₄，却断言错误的中心线 2。
- **修复与验证**　复用函数现有 `c₄σ ± kσ√(1−c₄²)` 分支，按每组 n 计算限值。核对 Xbar-S、S 单图及阶段分析的重复修正。测试同时断言 4.8 越限和对应报告行。

### F02 · P1 · 筛选状态下写入的公式结果会消失

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/MiniJMP.py:181](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/MiniJMP.py#L181) 计算菜单 → [code/modified_table.py:76](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/modified_table.py#L76) 的 `calculator` → [code/worksheet_formulas.py:369](../../code/worksheet_formulas.py#L369) 的 `CalculatorDialog.ok` → [code/modified_table.py:153](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/modified_table.py#L153) 的 `define_formula`。[code/pandastable_local/core_orig.py:2067](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pandastable_local/core_orig.py#L2067) 的 `showAll` 恢复整表。保存取 [code/worksheets.py:809](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L809) 的 `_full_frame`。
- **根因与影响**　公式更新当前可见的 `model.df`，保存和取消筛选使用缓存的完整表。右键菜单虽然禁止了筛选时粘贴，仍允许分配公式。
- **触发与证据**　真实 Tk 工作表 `x=[1,2,3]`，筛选 `x >= 2` 后对新列 `double` 计算 `C1*2`。可见 `[4,6]`，保存取到的整表只有 `x`，关闭筛选后结果列消失。关联模式还留下指向已消失目标列、当时标为有效的定义。普通用户处理子集即可触发。
- **修复与验证**　在写公式的共用入口复用现有 `requireUnfiltered()`，同时禁用筛选视图中的相关写操作。保留查看公式。覆盖一次性和关联两种模式。

### F03 · P1 · 整数列相乘会回绕并输出错误符号

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/worksheet_formulas.py:99](../../code/worksheet_formulas.py#L99) 的 `_eval`、`:221` 的 `_evaluate`。界面由 [code/modified_table.py:153](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/modified_table.py#L153) 的 `define_formula` 使用。
- **根因与影响**　两个操作数均为整数列时，NumPy 先按固定位宽乘法运算，之后才转浮点并检查有限性。已经回绕的结果是有限数，能进入统计、保存及导出。
- **触发与证据**　两列 int64 各填 `4_000_000_000`，`C1*C2` 实际为 `-2.4467440737095516e18`，Python 整数乘法为 `16000000000000000000`。int32 的 `50000×50000` 也从 `2500000000` 变成 `-1794967296`。两次均无公式警告。触发取决于输入位宽及结果大小。
- **修复与验证**　按列公式已有的浮点结果约定，在算术运算前转换操作数。对需要精确整数的情况另做明确校验。用上述两种位宽检查结果和符号，并保留现有除零行为。

### F04 · P1 · 列联表的标签和频数可能错行，或导致报告中断

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/chi2_dialog.py:65](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/chi2_dialog.py#L65) 的 `Chi2TableDialog.apply` 分别清洗频数和标签。[code/utilities.py:637](../../code/utilities.py#L637) 的 `number_2Dlist` 删除非有限频数行。[code/chi_sq.py:198](../../code/chi_sq.py#L198) 的 `chi_square` 按标签序号取频数。
- **根因与影响**　汇总数据带行标签时，程序通过两套过滤规则分别产生标签和矩阵，随后按位置拼合。缺一个标签就可能把统计量归给另一组。
- **触发与证据**　直接运行生产对话框 `apply`。标签 `[甲,空,丙]`，频数两列 `[10,20,1]`、`[1,2,12]`，输出把 `(20,2)` 标给丙，遗漏丙的 `(1,12)`，合计却仍含三行。若标签完整而中间一个频数缺失，会抛出 `IndexError`。
- **修复与验证**　按同一行建立标签与频数，明确提示缺失行的处理方式。校验标签数与矩阵行数。用缺失位置不同的两例断言报告每个标签、数值和合计。

### F05 · P1 · ANOVA 字母分组把显著不同的组标为同组

**已确认** · 修复复杂度 **中**

- **位置与调用路径**　[code/anova_dialog.py:227](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/anova_dialog.py#L227)、`:296` 调用 [code/one_way_ANOVA.py:116](../../code/one_way_ANOVA.py#L116) 的 `JMP_ANOVA_t_test`，其中约 `:177` 起按均值顺序构造分组。[tests/test_g3_anova_reports.py:129](../../tests/test_g3_anova_reports.py#L129) 明确断言这一错误组合。
- **根因与影响**　算法按相邻组和端点扩展，缺少组内所有成对比较的约束。报告中的逐对 p 值正确，但不平衡组的字母摘要可能给出相反解读。
- **触发与证据**　A 组 `[-20,42]`，B 组 100 个 `10`，C 组 100 个 `9`。α=0.05 时复测 B/C 的 p 为 `0.02395469`，返回 `groups=[[0,1,2]]`。现有测试还要求三个组显示相同字母。界面已有提醒读者以 p 值为准。
- **修复与验证**　先保证显著差异的两组绝不共享字母，若仍保留完整字母展示，按全部逐对结果拆分重叠组。把旧测试改为验证成对关系，并保留对原 p 值的独立核对。

### F06 · P2 · 打开工程后半段失败，下一次保存可能覆盖前一个工程

**已确认** · 修复复杂度 **中**

- **位置与调用路径**　[code/worksheets.py:939](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L939) 的 `_replace` 在 `:959` 销毁旧表、`:965–966` 恢复图形及导航，最后才更新 `filename`。`:992` 的 `load_file` 返回失败，`:995` 的 `save_file` 沿用旧路径。
- **根因与影响**　工作表和保存目标在不同时间切换。仅在新表已生效、路径尚未更新的窗口遇到异常时触发。旧文件遭覆盖还需要用户随后执行保存。影响大，自然发生概率未测得。
- **触发与证据**　用真实 Tk 和两个临时 `.dexpl`，先打开 A，再打开 B。只在恢复导航时注入一次 `RuntimeError`。打开返回 `False` 并报错，但当前表是 B，文件名仍为 A。随后普通保存返回 `True`，重新读取 A 得到 B 的工作表。两个测试文件均为临时创建，未观察到正常打开时自发发生该异常。
- **修复与验证**　在放弃旧工作簿前形成一致的提交点。新数据生效时同时绑定新路径。可选导航或图形恢复异常单独提示，不能留下新数据与旧路径的组合。用双工程和故障注入覆盖后续保存去向。

### F07 · P2 · 公式上游失效时下游仍标为已更新

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/worksheet_formulas.py:245](../../code/worksheet_formulas.py#L245) 的 `evaluate`，[code/modified_table.py:195](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/modified_table.py#L195) 的 `refresh_formulas` 及 `:1367` 的 `tableChanged`。
- **根因与影响**　计算出错时保留上游列的最后一个值，继续用它计算下游，并清除下游错误及过期标记。含多个计算步骤的工作表容易误用旧结果。
- **触发与证据**　设 `x=1`、`y=C1+1`、`z=C2*2`，得到 y=2、z=4。删除 x 后按现存定义重算：y 保留 2 并提示来源不存在，z 仍为 4 且 `stale=False,error=''`。现有链式公式测试覆盖了正常重算。
- **修复与验证**　沿已有依赖顺序传播失效状态，上游失效时保留下游旧值并标记待重算。来源恢复后再清除标记。

### F08 · P2 · 无效的频数仍能产生看似有效的 Pearson p 值

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/chi2_dialog.py:68](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/chi2_dialog.py#L68) 的汇总入口只检验能否转数值。[code/chi_sq.py:156](../../code/chi_sq.py#L156) 起的 `chi_square` 在求边际和与期望频数前未拒绝负数。
- **根因与影响**　录入更正量或误粘负数后，频数的非负前提已不成立，但报告照常给出显著性结果。
- **触发与证据**　以对话框运行两列 `[10,-1,1]`、`[1,2,12]`，Pearson 统计量 `25.6993`、p 值 `2.6270e-6`，似然比结果却不可用。负计数不构成有效列联表。
- **修复与验证**　在统计入口明确拒绝负频数，在界面告知所在行列。保留合法零频数。补一项拒绝负值且不输出部分报告的测试。

### F09 · P2 · 合并结果补空时无法处理 NumPy 无符号整数列

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/worksheet_merge.py:15](../../code/worksheet_merge.py#L15) 的 `_take_rows`，`:178` 的 `WorksheetMergeDialog.preview`。已有正确映射见 [code/df_combine.py:5](../../code/df_combine.py#L5) 的 `_nullable_dtype`。
- **根因与影响**　为保留长整数精度，补行前把原列转为 pandas 可空类型。通过 `capitalize()` 拼出 `Uint64`，pandas 接受的名称是 `UInt64`。按行并列与外连接共用此路径。
- **触发与证据**　左表两行，右表只有一行 `uint64` 编号 `2**63+5`，两侧都选输出列，生产 `merge_worksheets` 报 `TypeError: data type 'Uint64' not understood`。匹配完整时不走补行分支。
- **修复与验证**　复用已有有符号／无符号／布尔类型映射。断言补空后类型、缺失位置及大编号原值。

### F10 · P2 · 重复键合并预览会生成整张超限表

**已确认** · 修复复杂度 **中**

- **位置与调用路径**　[code/worksheet_merge.py:56](../../code/worksheet_merge.py#L56) 的 `merge_worksheets` 调用 pandas `merge`，`:168` 的 `preview` 在 Tk 线程生成完整结果后才取前 20 行，`:199` 的 `confirm` 直接建表。工程保存按 [code/worksheets.py:394](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L394) 检查容量。
- **根因与影响**　多对多匹配按左右同键行数的乘积扩张。预览没有预估输出规模，创建结果时也没有检查整工程预算。
- **触发与证据**　两张各 300 行的单键表，实测预览所用函数生成 `90000×2`。同一规则下各 1500 行会产生 225 万行，超过项目 200 万行上限。此数由匹配规则推导，未实际分配。更大重复键会增加等待与内存占用，未把具体卡顿时长或崩溃列为实测。
- **修复与验证**　按组合键频数和连接方式预估行数，合并前复用 `check_shape`。确认写入时像工业时序入口一样复核现有工程总预算。保留正常的多对多语义。

### F11 · P2 · 阶段波动检验不可计算时报告“未发现显著差异”

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/stage_compare.py:90](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/stage_compare.py#L90) 的阶段分析进入 [code/improvement_chart.py:275](../../code/improvement_chart.py#L275) 的 `_differences`。
- **根因与影响**　两个阶段的绝对中位偏差都没有组内变异时，Brown–Forsythe 检验分母为零。返回的 NaN 与 α 比较为假，代码走入正常的不显著分支。
- **触发与证据**　I-MR 两阶段，前期 `[10,11,10,11,11,10,10,11]`，后期各加 2。实测生产 `analyze_improvement` 输出 Levene 统计量与 p 均为 NaN，结论却是“未发现显著差异”。两阶段均有 8 个观测，Ljung–Box p 均约 0.205。
- **修复与验证**　在解释检验结果前检查 p 值是否有限，对此情形显示“绝对偏差无组内变异，波动差异未评价”。保留有效 p 值的解释。

### F12 · P2 · 报告渲染测试在到达导出断言前因过时的假应用而失败

**已确认** · 修复复杂度 **低至中**

- **位置与调用路径**　[tests/test_g10_tables.py:158–163](../../tests/test_g10_tables.py#L158-L163)、[tests/test_g12_tables.py:161–164](../../tests/test_g12_tables.py#L161-L164)、[tests/test_g14_rendering.py:68–70](../../tests/test_g14_rendering.py#L68-L70) 使用 `SimpleNamespace` 调用 `Minijmp.print`。生产方法在 [code/MiniJMP.py:788](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/MiniJMP.py#L788) 访问 `_result_scope`，真实工作簿在 [code/worksheets.py:597](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L597) 初始化它。
- **根因与影响**　假对象缺少当前结果记录协议，测试在历史登记处抛出 `AttributeError`，随后本应验证的复制、分页、保存或导出断言没有执行。独立于产品中已验证的统计错误。
- **触发与证据**　当前快照上，G10 的真实应用路由用例、G12 的混合报告用例及 G14 的分页用例均报同一个缺失属性。已核对真实类的初始化位置，不能据这些失败断定用户也会遇到此异常。
- **修复与验证**　验证生产路由时复用现有真实应用夹具。只测渲染时直接向真实 viewer 送入报告块。保留最终导出值断言，勿通过放宽生产方法的接口掩盖测试准备问题。

### F13 · P2 · 完美线性拟合的旧快照要求给出不存在的正态性检验结果

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[tests/test_g10_tables.py:35](../../tests/test_g10_tables.py#L35) 构造 `y=2x+1`，`:65` 先将整段文本与 `tests/fixtures/g10_before.json` 比较。[code/linear_fit.py:180](../../code/linear_fit.py#L180) 输出残差诊断，调用 [code/utilities.py:509](../../code/utilities.py#L509) 的 `norm_test`。
- **根因与影响**　全部残差为零时不存在可检验的样本变异。旧快照保留了 Shapiro–Wilk 的 `1.000 / 1.000` 和 Anderson–Darling 的 p=`0.000`，会拒绝显示不可估计的当前报告，使后面的实际导出检查无法执行。
- **触发与证据**　分批回归中 `[perfect]` 的文本差异明确显示，期望上述数值，实际两项均显示 `*`。`y=2x+1` 的 OLS 直线可直接由输入推导，残差方差为零。
- **修复与验证**　针对这个输入用独立断言检查零残差、不可估计标记及导出内容，更新对应快照段落。保留其余输入与格式守卫。其他历史快照的失败应逐项核对。

### F14 · P2 · 两组菜单对话框回归在收集时静默变成零用例

**已确认** · 修复复杂度 **低至中**

- **位置与调用路径**　[tests/test_dialog_translation.py:18–28](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/tests/test_dialog_translation.py#L18-L28) 枚举 `Minijmp` 中的调用，要求对话框类可从 `MiniJMP` 模块全局取得。`:57`、`:193` 用结果 `CALLS` 参数化。实际菜单回调常在方法内导入对话框，如 [code/MiniJMP.py:1039](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/MiniJMP.py#L1039)。
- **根因与影响**　方法里的导入不会增加 `MiniJMP` 模块全局属性，发现器把现有对话框全部过滤掉。默认值、中文控件文本和关闭行为的两组通用检查因此整组跳过，其他显式命名的专项仍有效。
- **触发与证据**　在当前 6732 个收集节点中，这两组各只有一个 `[NOTSET]` 占位，运行时均跳过。对照源码可找到实际菜单对话框。这两次跳过不属于缺少 GUI 或依赖。
- **修复与验证**　从已有菜单或帮助映射中列出待测入口，或解析方法内导入获得类名。另断言集合非空并含代表性入口，让发现机制失效时测试报错。

### F15 · P3 · PI 导入帮助把新建表写成覆盖原表

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[README.md:40](../../README.md#L40)、[README_EN.md:69](../../README_EN.md#L69)、[docs/PI-data-import.md:3](../../docs/PI-data-import.md#L3)、`:11`、`:13` 与 [help/pages/operations.html:51–55](../../help/pages/operations.html#L51-L55)。实际入口 [code/worksheets.py:1166](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L1166) 的 `import_pi_data` 和 `:1043` 的 `_import_frames`，路径逻辑 [code/pi_reader.py:231](../../code/pi_reader.py#L231)、[code/pi_import.py:205](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pi_import.py#L205)。
- **根因与影响**　文档让用户选择可执行文件，并提示导入会替换原表、路径不会保存。实现固定可执行文件，仅允许选择配置文件。Windows 下记住有效配置路径，成功后新增并选中 PI 数据表。
- **触发与证据**　源码沿成功分支调用 `_make_sheet` 和 Notebook `add`，原表仍在。路径重开行为有 [tests/test_pi_import.py:50](../../tests/test_pi_import.py#L50) 的专项测试。帮助测试 [tests/test_help_center.py:297](../../tests/test_help_center.py#L297) 检查关键词、主题及链接，不能发现语义相反。
- **修复与验证**　按实际流程修正 README、PI 文档及 F1 帮助，重建搜索索引。帮助检查与成功导入测试应明确新表、原表和记住的配置路径。

### F16 · P3 · 筛选编辑后，右键菜单无法撤销

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[code/modified_table.py:751–758](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/modified_table.py#L751-L758) 的 `MTable.handle_right_click`，`:1325` 的 `undo`。筛选视图由 [code/pandastable_local/dialogs.py:2055](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pandastable_local/dialogs.py#L2055) 设置。
- **根因与影响**　右键菜单把批量写入的禁止条件也用于撤销。单元格编辑能产生有效历史，主菜单仍可撤销。
- **触发与证据**　真实 Tk 工作表筛选 `x>=20` 并编辑一个可见单元格，右键“撤销”禁用。执行已有撤销操作可恢复整表。[tests/test_table_regressions.py:646](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/tests/test_table_regressions.py#L646) 检查撤销结果，未检查该菜单项。
- **修复与验证**　根据可编辑性和历史计算 `can_undo`，单独保留粘贴、清除等批量操作的筛选限制。

### F17 · P3 · 裂区设计的独立参考检查在中文 Windows 下可能误报失败

**已确认** · 修复复杂度 **低**

- **位置与调用路径**　[tests/test_doe_phase2_splitplot_references.py:10](../../tests/test_doe_phase2_splitplot_references.py#L10) 的子进程检查未指定解码，[tests/fixtures/doe_phase2_splitplot_reference/verify.py:474](../../tests/fixtures/doe_phase2_splitplot_reference/verify.py#L474) 输出含 `1–6` 的验证消息。
- **根因与影响**　按贡献指南设置 `PYTHONIOENCODING=utf-8` 后，子进程写 UTF-8，父进程的 `subprocess.run(text=True)` 默认按本机 GBK 解码。读线程无法解码，成功的数值验证也显示为测试失败。
- **触发与证据**　在原工作树单跑本测试得到 `1 failed` 及 `UnicodeDecodeError: 'gbk' codec can't decode byte 0x93`。直接运行 verifier 通过并输出预期 SHA-256。额外设置 `PYTHONUTF8=1` 后同一测试 `1 passed`，验证的是测试通信问题。
- **修复与验证**　给运行 verifier 的进程明确一致的输出和解码编码，或将这条机器消费的成功摘要改为纯 ASCII。保留矩阵投影及摘要断言。

### F18 · P3 · 自动 ARIMA 的极小非零 Box–Cox λ 会把变化序列压成常数

**已确认** · 修复复杂度 **低（检测与提示），中（改变数值实现）**

- **位置与调用路径**　[code/advanced_time_series_dialog.py:171](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/advanced_time_series_dialog.py#L171) 传参，[code/time_series_analysis.py:565](../../code/time_series_analysis.py#L565) 的 `_boxcox_series` 计算带符号的幂，`:616` 的 `_search_arima` 使用变换结果，`:482` 的 `_fit_model` 拒绝常数序列。
- **根因与影响**　在 λ 极接近零时，即使原始数据不同，两个幂值也可能舍入到同一个双精度数。自动估计的 λ 来自离散取值，此条只影响手工输入的特殊参数。
- **触发与证据**　交替使用 1000、1010 共 40 个观测，`auto_arima`、`order=(0,0,0)`、预测 1 步。λ=`1e-16` 时变换后只剩 `1.0000000000000007`，所有候选失败。同样输入令 λ=0 得到两个不同的对数值并成功预测约 `1004.995`。
- **修复与验证**　最小方案是在手工 λ 令非常数输入失去浮点分辨率时指出原因并提示用 λ=0。若改用稳定的标准化变换，须同步验证逆变换、偏差修正及现有非零 λ 的尺度约定。

### R01 · P2 · 长时间单进程 Tk 回归出现原生中止，产品触发条件待定位

**待验证** · 修复复杂度 **中至高（定位），修复成本随根因**

- **位置与调用路径**　[tests/test_doe_screening_gui.py:457](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/tests/test_doe_screening_gui.py#L457) 的 `test_dsd_large_configurations_gui_lifecycle` → [code/doe_dialog.py:539](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/doe_dialog.py#L539) 的 `create` → [code/worksheets.py:693](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L693) 的 `addSheet` → `:630` 的 `_make_sheet` → [code/pandastable_local/core_orig.py:4465](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pandastable_local/core_orig.py#L4465) → [code/pandastable_local/dialogs.py:253](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pandastable_local/dialogs.py#L253) 的 `addButton`。
- **根因与影响**　两次独立长进程在创建 ttk 按钮时触发同一 Windows 原生断点。已确认测试运行会中止。调用栈只定位到最后一次控件创建，尚不能据此确认资源泄漏、DSD/PB 算法错误或普通桌面会话的崩溃概率。
- **触发与证据**　原单进程输出 2169 个已完成标记后退出 `0x80000003`，pytest 没有生成最终摘要。收集顺序和栈对应 DSD `[False-43]`，在新进程单跑该节点 `1 passed`。后续 GUI 批次在完成 198 项后，PB `[44-32]` 再次以同一码中止（[tests/test_doe_screening_gui.py:666](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/tests/test_doe_screening_gui.py#L666)，`core_orig.py:4483`）。不同输入都落在 `addSheet` → 状态栏 `addButton`，日常会话的触发条件仍待定位。
- **修复与验证**　先保留失败栈并缩小所需的前置 GUI 用例，记录 Tcl/Tk 窗口、GDI/USER 句柄和内存变化。若只随测试进程积累，调整夹具生命周期。若在真实连续建表时也出现，再修对应资源释放点。

### R02 · P2 · 大对象表导入时，峰值内存可能先于预算检查耗尽

**待验证** · 修复复杂度 **中至高**

- **位置与调用路径**　Excel 入口 [code/worksheets.py:554–558](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/worksheets.py#L554-L558) 的 `_read_excel` 路径。Parquet 在 `:235–241` 累计 Arrow 批次后转 pandas，工程读取在 `:463–467` 检查 DataFrame。预算定义在 [code/pandastable_local/import_limits.py:49](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/pandastable_local/import_limits.py#L49)。
- **根因与影响**　单元格数和文件体积合规的大型文本表，可能同时占用解析器、列缓冲和 pandas 对象内存。现有 1 GiB 检查针对已解析表的估计大小，无法单独证明进程峰值受限。
- **触发与证据**　已核对 Excel 形状预检、Arrow 批次和解析后预算的先后顺序。日常小表风险低。接近上限且内存紧张时风险上升。本次未构造耗尽内存的文件，未测得故障阈值或实际崩溃。
- **修复与验证**　先用获准的、有代表性的大表测进程峰值及可用内存。若部署设备确有压力，优先在读取前按表规模给出保守预算，再决定是否需要分批转换。

## 三、修复优先级

| 优先级 | 问题与次序 | 排序理由 |
|---|---|---|
| **必须修复，先处理** | **F01** 历史 σ 的 S 图漏报 → **F02** 筛选后公式丢失、**F06** 打开失败后保存到旧路径 → **F03–F05** 整数回绕、列联表错行、ANOVA 字母误分组 | 先恢复异常信号和正确保存目标，再处理能够静默流入后续分析的错误结果。F06 的异常窗口较窄，但覆盖旧文件的后果已经验证。 |
| **建议修复** | **F07–F11** 公式依赖、频数校验、无符号整数、合并容量和不可估计的检验 → **F12–F14** 报告夹具、无效快照和零用例发现器 | 前五项都有确定使用场景。后三项影响验证可信度，宜随对应生产修复补上能够拒绝旧实现的断言。 |
| **建议排查** | **R01** Tk 原生中止 | 两次不同 DOE 用例停在相同控件创建路径，值得缩小前置条件。单测通过不足以关闭该问题。 |
| **可以暂缓** | **F15–F17** PI 帮助、右键撤销、测试编码。**F18** 手工极小 λ。**R02** 大表导入峰值 | 前三项修复成本低，可随文档或测试维护处理。F18 的触发范围很窄。R02 宜结合实际设备内存和目标工作簿测量后再决定实现投入。 |

**一般性优化，未计入分级问题。** 分析历史面板可见时，[code/result_navigation.py:47](https://github.com/summeredge/Minijmp/blob/359d713237df92c645e80de1f64eff02b3370047/code/result_navigation.py#L47) 的 `refresh` 在追加记录或切表时重建整棵树。真实 Tk Treeview 逐条加入 100、300、600、1000 条模拟记录并刷新，累计耗时分别为 0.038、0.289、1.213、3.539 秒。普通几十条历史影响小。仅在实际工程历史规模值得投入时，为追加路径增量插入节点，重载仍可全量刷新。复杂度中等，需保留展开与选中状态。

## 四、审查与验证覆盖情况

### 实际检查的流程

| 审查面 | 已检查的路径与证据 | 验证边界 |
|---|---|---|
| 功能正确性、计算、测试有效性 | 菜单 → 对话框 → 公式、t 检验、OLS、单因子 ANOVA、列联表、S 控制图、阶段比较及 ARIMA。独立算例中，单样本 t=0.377964、p=0.741801，OLS 斜率=1.5、截距=1/3、SSE=1/6，单因子 ANOVA F=1.6、df=(1,4)。对错误算例同时检查数值和报告解释。 | 数值对照验证具体输入及定义。全部统计方法、全部参数组合及商业软件逐项对标超出本次实测范围。 |
| DOE、多变量和工业时序 | 检查 DSD 逐步选择、裂区分析的分层投影参考，PCA/PLS 的独立参照、交叉验证及缺失行对齐测试。核对时间清洗、聚合、滤波及结果写表的容量检查。 | 长缺口在滤波前临时插值、随后恢复缺失位置的语义已写入帮助。没有足够依据要求更换滤波方法。未使用工厂现场数据。 |
| 文件、数据与状态 | 跟踪 CSV/Excel 读取、长整数处理、筛选导出、可空整数合并、公式及依赖重算、多工作表保存和恢复。核对 ZIP/Parquet 保存的临时文件、回读、替换与异常清理，真实 Tk 检查工程切换故障和保存去向。 | 原子替换保护落盘过程，无法自行防止上层提供错误文件名。CSV 对公式样式文本的安全前缀是现有输出约定，未按任意文本都可无损往返评定缺陷。 |
| 功能完整性、UI 与异常恢复 | 使用真实 Tk 组件检查筛选、撤销、切表、公式、图形结果来源、历史面板和工程往返。交叉核对菜单、F1 和中英文 PI 文档。 | 未对每一对话框做人工点击、屏幕截图、DPI 或多屏验收。对报告可明确定位的错行、失效入口及错误提示单列。 |
| 性能与可维护性 | 以小规模实测验证重复键输出数量，按连接语义推导大表上限。用真实 Treeview 测量历史面板的累计刷新时间。识别无符号整数类型转换的重复逻辑和阶段图对历史 S 控制限的局部补偿。 | 无现场耗时分布、峰值进程内存或通用性能基准。不据文件长度、相似代码或单次测试耗时要求重构。 |
| 配置、部署与依赖 | 审阅 `start.py`、批处理启动器、Windows 打包入口、依赖清单、版本锁、哈希锁及发布工作流。核对本机既有候选包中的版本、归档、摘要、源码及 PI 组件规则。 | 本次验证本机 Windows x64 / Python 3.11.9。未重建 EXE、运行正式包全部菜单或验证其他 Python 版本和操作系统。 |
| 安全与访问边界 | 静态追踪外部工程拒绝旧 pickle、图像和 ZIP 成员检查、列公式 AST 白名单、筛选表达式检查、PI 固定可执行文件、参数分离、错误脱敏及公开包模板。发布工作流构建任务仅取只读权限，发布任务单独取写权限。 | 未连接真实 PI Server/SDK，未读取用户凭据。公开工作流按版本锁安装，本地预检可确认哈希锁完整。二者均不能单独证明本机已安装 wheel 的原始字节来源。未进行第三方库全量漏洞审计。 |

### 环境和可复核命令

`code/` 范围枚举到 184 个 Python 文件，`tests/` 有 224 个匹配 `test_*.py` 的文件。按主流程深查，文件数用于说明项目规模。项目解释器为 `C:\Users\shaoy\Documents\Minijmp\.venv\Scripts\python.exe`，Python 3.11.9，pandas 3.0.6、NumPy 2.4.6、SciPy 1.15.3、statsmodels 0.15.0、Matplotlib 3.11.2、Tk 8.6、pytest 9.1.1。

```powershell
$python = (Resolve-Path ".venv\Scripts\python.exe").Path
$env:PYTHONIOENCODING = "utf-8"
& $python -m pip check
& $python tools/release_env.py
& $python tools/release_metadata.py
& $python tools/verify_public_release.py --check-reader-input
& $python tools/verify_public_release.py dist/MiniJMP-V1.4.2-359d713-Release --release V1.4.2-359d713 --commit 359d713237df92c645e80de1f64eff02b3370047 --unreleased-candidate
```

依赖一致性通过，已安装版本与发布锁一致，PyInstaller 为 6.22.3。本机缺少能证明安装时验证 wheel 哈希的记录，预检如实给出警告。版本标识 `V1.4.2 / v1.4.2 / 1.4.2.0` 一致，PIReader 固定输入检查退出码为 0，本地同提交候选包的公开包校验通过。

真实 Tk 专项使用以下 5 个节点，由参数化展开为 **7 passed in 12.18s**。这 7 次定向结果单列，避免与全套重复计数。

```powershell
& $python -m pytest -p no:cacheprovider `
  tests/test_table_regressions.py::test_filtered_edit_and_undo_keep_hidden_rows `
  tests/test_worksheets.py::test_independent_tables_history_names_and_last_delete `
  tests/test_worksheets.py::test_dialogs_keep_source_after_switch `
  tests/test_plot_window_lifecycle.py::test_source_sheet_isolation_history_and_deleted_source `
  tests/test_worksheets.py::test_analysis_navigation_groups_publishes_and_restores_history -q --tb=short
```


### 全量尝试、续跑及失败归类

在同一提交的临时本地 Git 副本中运行，解释器始终使用原项目 `.venv` 的绝对路径。首轮运行前副本不包含后来生成的审查报告。首轮运行及收集命令如下。

```powershell
& $python -m pytest tests -q --tb=line -ra
& $python -m pytest tests --collect-only -q -p no:cacheprovider
```

续跑实际采用 pytest 的 `@参数文件`。例如在临时副本内执行 `& $python -m pytest "@C:\Users\shaoy\AppData\Local\Temp\minijmp-review-0b97c992\batch-00.args" -vv --tb=line -r fEs --color=no`，并为每批另存 JUnit XML。首次原生中止前有 2166 通过、1 失败、2 跳过。另一次 GUI 中止前有 198 通过，从停止处恢复的 233 个节点均通过。整轮以收集清单逐项去重，核对总数和差集，未覆盖节点为 0。

**52 个失败的组成**

| 初次有结果的失败类别 | 数量 | 核对结果 |
|---|---:|---|
| 报告夹具缺少 `_result_scope` | 21 | G7、G8、G10、G12、G14 在历史记录接口处退出，详见 F12。 |
| SPC 历史报告文本或返回值契约 | 20 | G11 9 项、G18 1 项、G1 2 项、P1/P2 专项 8 项。例子包括报告结尾是否提到异常点，以及期待回调返回 `None`、实际返回空事件列表。文本或接口差异已确认，不能据这 20 次失败推断有 20 个计算错误。 |
| 比例检验旧结果的浮点精确相等断言 | 5 | P1/P2 专项中，Fisher 算例已通过独立双侧及右尾断言，后续比较其他概率字典时失败。例如单比例 p 从旧参考的 0.022478873366125196 到当前的 0.022478873366125265。未观察到这些微差改变该组检验判断。 |
| ANOVA 计算源码哈希 | 2 | G9 的单、双因子源码冻结值与当前 AST 不同。哈希仅证明实现发生过变化，不能判定数值对错。实际确认的逐对字母问题另列 F05。 |
| 完美拟合残差的文本快照 | 1 | 旧快照要求输出零方差残差的正态性 p 值，见 F13。 |
| 独立裂区参考的子进程编码 | 1 | 直接运行 verifier 通过，明确 UTF-8 模式复查也通过，见 F17。 |
| Tk 初始化 | 2 | `test_statistics_regressions.py` 两个绘图节点在初始化时报告找不到可用 `tk.tcl`，当时无法完成断言。 |

两项 Tk 初始化失败在独立新进程分别执行原节点，合计 **2 passed**。F17 的编码复查在显式 UTF-8 模式下 **1 passed**。这些复查单列，均保留首次有结果时的失败记录。SPC 历史输出和源码摘要差异尚未逐一证明哪个版本符合每个契约，未据此刷新任何基线。

**7 个跳过** 包括 F14 的两个空参数集合、3 个需要可选 `numexpr` 的用例、1 个需要 Windows C# 编译器和本地 PI SDK 引用的用例，以及 1 个针对当前锁定依赖未附带文件的用例。PI 适配器模拟、配置与归档检查不能替代现场连接验收。

本机临时证据目录为 `C:\Users\shaoy\AppData\Local\Temp\minijmp-review-0b97c992`。其中 `collected.txt` 为收集清单，`pytest.txt` 为首轮原生中止栈，`batch-01.txt` 为第二次原生中止栈，后续文本和 XML 记录分批结果。临时目录可能被系统清理。

本次交付为审查报告。产品代码、测试、依赖及发布配置均未修改，未实施修复。
