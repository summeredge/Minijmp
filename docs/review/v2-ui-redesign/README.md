# V2.0 全局 UI/UX 重构：Phase 0–2 记录

核对日期 2026-12-07 至 2026-12-08。分支 `next/web-ui`，起点 `69c8686`。基准 V1.5.0 为 `6572719`。截图均在真实应用窗口内取得：V1.5.0 为 Tk 窗口（`ImageGrab`），V2.0 为 WebView2 页面截图（CDP `Page.captureScreenshot`）。

## 一、共享布局根因

以下三条都在公共层，所以修复不落在各个界面上：

1. `web-ui/src/style.css` 的 `dialog { width: min(360px, 92vw) }` 把每个分析对话框固定成 360px，所有业务参数只能纵向排队。
2. 同一文件的 `dialog form, dialog label { display: grid; gap: 5px }` 让标签与控件上下叠放，每个字段占一整行；`input/select` 又继承整行宽度，形成“窄长单列 + 控件拉满整行”。
3. 参数生成机制（`App.vue` 的 `visibleParameters` + 单一 `label/input` 模板）没有业务分组与角色区，所有分析共用一串纵向字段；`PlotBuilder.vue` 也是把参数叠在预览图上方的单页滚动。

`dialog` 默认 360px 还解释了截图里复选框被拉大、标签与控件分离、简单分析必须滚动三个现象：复选框继承了 `input` 的 `min-height` 与整行宽度。

## 二、界面清单

清单直接由当前 `analysis_options()` 生成（176 项，字段数与列角色数为实测值），存于 `analysis-options.json`。按任务复杂度归入 A/B/C/D 类：

| 类别 | 数量 | 判据 | 代表 |
| --- | ---: | --- | --- |
| A 紧凑参数 | 86 | ≤6 参数且 ≤2 列角色 | 描述统计、t/Z 检验、直方图、散点图 |
| B 专用分析（标准） | 79 | ≤14 参数且 ≤3 列角色 | 回归、PCA、过程能力、SPC、DOE |
| B 专用分析（宽） | 11 | >14 参数或更多角色 | 时间序列（24）、线性/正交回归（19）、多变量描述（18） |

另有 18 个专用组件与对话框（`PlotBuilder`、`DesignDialog`、`DataGrid`、`FindReplaceDialog`、`QueryDialog`、`GraphLayouts`、`PcaExplorer`、`WorksheetTools` 等），逐个核对后归入：

- C 绘图工作台：通用绘图器、时间序列图、多图布局。
- D 结果工作台：回归、PCA、过程能力、SPC、DOE 分析（结果页工具栏 + 图/表）。
- 辅助窗口：首选项、PI 导入、CSV 导入、查找替换、筛选、帮助/关于。

原清单逐项勾选与 Phase 3 的剩余界面留在本文件的“待办”一节；本轮只重构七组代表性界面，其余沿用新公共网格但未做专门视觉验收。

## 三、公共层改动

- `style.css`：语义 Token 化（`--ui-*` 仍指向既有配色，浅深主题都保留）；对话框 680px 基准、A 类 760px、B 类 1000px；统一「标签列 + 控件列」网格、控件统一 `width:100%`、复选框/单选 14×14、底部操作区常驻。新增 `.analysis-grid`、`.selection-roles`、`.csv-fields` 等共享网格容器，以及窄窗口单列降级（<760px）。
- `fieldGrid.ts`：新增的标签列测量，按每个表单最长标签设置 `--ui-field-label`（96–260px），字段显隐变化时重算。替代了“写死 132px 后再截断/折行”的做法。
- `App.vue`：分析对话框按 A/B/C 类宽度与两列字段网格组织；变量角色与业务分区（频数与拟合/分箱/坐标轴、规格限/分布与变换/估计/图形、模型/模型项/诊断图）；中文显示名映射保留后端值；多选列表 `size` 收敛到 3–4。
- `PlotBuilder.vue`：改为真正的绘图工作台（左侧 360px 参数栏 + 右侧预览，固定操作区，四个业务分区，图形类型相关选项显隐）。
- `DesignDialog.vue`：DOE 创建改为 960px 两列，因子按行分组。
- `QueryDialog.vue`：条件行改为紧凑横排，纳入表单网格。

统计计算、Workspace API、MCP、工程文件格式与导出契约均未改动。

## 四、截图

| 界面 | V1.5.0 | V2.0 |
| --- | --- | --- |
| 单列直方图 | `v1.5-histogram.png` | `histogram.png` |
| 通用绘图器 | `v1.5-plot-builder.png` | `plot-builder.png` |
| 完整回归（参数） | `v1.5-regression.png` | `regression.png` |
| 完整回归（结果） | V1.5.0 参数页已含图区 | `regression-result.png` |
| PCA（参数） | `v1.5-pca.png` | `pca.png` |
| PCA（结果） | `v1.5-pca.png` | `pca-result.png` |
| 过程能力（参数） | `v1.5-capability.png` | `capability.png` |
| 过程能力（结果） | `v1.5-capability.png` | `capability-result.png` |
| BBD 创建 | `v1.5-doe-create.png` | `doe-create.png` |
| BBD 响应面分析 | — | `doe-rsm.png` |
| 主工作区 | `v1.5-workspace.png` | `workspace.png` |
| CSV 导入 / 筛选 / 查找 / 首选项 | — | `csv-import.png`、`filter.png`、`find-replace.png`、`preferences.png` |
| 两水平全因子创建 / 结果 | — | `two-level-create.png`、`two-level-worksheet.png` |
| BBD 响应面优化（参数 / 结果） | — | `doe-optimize.png`、`doe-optimize-result.png` |
| PCA 样本探索 | — | `pca-explore.png` |

缺口：V1.5.0 的 BBD 分析窗口未截取（旧版分析入口要求已加载设计元数据的工作表，本轮未在旧版会话中构造）；`v1.5-pca.png`、`v1.5-capability.png` 是参数页，旧版结果在同窗口图区内，V2.0 结果页单独截图。

## 五、几何与视觉验收

`tools/capture_ui_redesign.py` 在真实 WebView2 中打开每个入口，记录 `dialog` 宽高、是否滚动、复选框尺寸、控件宽度分布和跨列字段，报告写入 `geometry.json`（脚本原先直接 `print` 到 GBK 控制台会在末尾报错，已改为 UTF-8 文件输出）。2026-12-08 一轮结果：

| 界面 | 宽 × 高 | 对话框滚动 | 复选框 | 控件宽度（px） |
| --- | --- | --- | --- | --- |
| 直方图 | 680 × 474 | 否 | 14×14 | 172 / 504 |
| 绘图器 | 1215 × 642 | 否 | 14×14 | 153 / 182 |
| 回归 | 1000 × 657 | 否 | 14×14 | 296 / 788 |
| PCA | 1000 × 456 | 否 | — | 268 / 760 |
| 过程能力 | 1000 × 582 | 否 | 14×14 | 268 / 760 |
| BBD 创建 | 960 × 638 | 否 | 14×14 | 312 / 784 |
| CSV 导入 | 760 × 636 | 否 | 14×14 | 212 / 584 |
| BBD 分析 | 1000 × 324 | 否 | 14×14 | 268 / 760 |
| 筛选行 / 查找 / 首选项 | 680–760 × 179–251 | 否 | 14×14 | 172 / 440 / 504 |

1266×746 窗口内，Geometry 检查（`misalignedFullWidthControls`）全部为空。`histogram-narrow`（视口 806×686）仍保持两列 680×474 且不滚动；把断点试改为 900px 后反而降级为单列、增高到 617px 并出现滚动，故保留 760px 断点，并在 `web-ui/DESIGN.md` 中记下这条实测依据。Geometry PASS 不等于视觉 PASS，以下视觉结论另行判断。

2026-12-09 收尾轮将标签测量改到 `toggle` 实际打开并经 Vue 渲染之后，关闭即断开观察器、重开重新测量；新增两水平创建、BBD 优化、PCA 样本探索及 `histogram` / `pca` / `doe-rsm` / `two-level-create` / `pca-explore` 的重复打开捕获。几何判定已改为按 DOM 网格轨道比较：每个常规控件必须从标签列后的控件轨道起始并填满单元；同一 `grid:列:跨度` 的左右边界一致；等宽列控件宽度一致；跨列控件止于外层网格最后一列；小于 80px 的常规控件直接失败。检查不再使用控件宽度门槛，也不再允许控件与自身匹配。修正后 26 个场景（含重复打开与窄窗动态分布切换）全部通过；过程中实际发现的 BBD 优化三列目标卡片 49px 窄控件已改为两列。

视觉复核结论：

- 直方图从“单列窄表单”变为数据列跨行、频数与拟合分布并排、组数与组距并排、上下限并排、复选框紧凑；首屏即可完成提交。
- 绘图器从“参数压在预览上方”变为参数栏与预览并排，预览 990×605 实际可用，确认/取消/预览常驻底部。
- 回归保留了 V1.5.0 的全部参数与结果工具栏（换图、预测表、导出、写回）；诊断图字段在最后一行，底部操作区未遮挡（截图已复核）。
- PCA 参数页与 V1.5.0 同为三块（变量/模型/图形），V2 更紧凑（456px 高），结果页图与表连续。
- 过程能力保留 V1.5.0 的规格限/分布与变换/估计/图形四块，但 V2 增加了“无规格变换诊断”和六西格玛语义说明，视觉上比 V1.5.0 更密。
- BBD 创建保留 V1.5.0 的因子表、重复、中心点、区组，字段边界一致；响应面分析窗口（`doe-rsm.png`）把响应列、模型项、等高线轴、固定因子分块。

## 六、构建与验证

- `npm run build`（Vue 类型检查 + Vite）通过，679 modules。
- `pytest tests/test_web_quality_analyses.py`：7 passed。原失败项（`test_quality_analysis_metadata_matches_tk_defaults_and_roles`）并非统计缺陷：帕累托参数表在恢复运行图标题与轴标签后新增了 `title`/`xlabel`/`ylabel` 三个可选文本参数，测试仍按旧表断言且把缺席的 `required` 当作必填键。已按实际元数据修正断言，统计实现未改。
- 截图脚本 `tools/capture_ui_redesign.py` 使用 `start_web` 的真实 `Desktop`/`Workspace`，不修改统计计算。
- V1.5.0 对照脚本 `tools/capture_v15_dialogs.py` 从只读 worktree `68e3` 导入 V1.5.0 源码，仅用于截图，不改动该 worktree。

未验证：V1.5.0 的 BBD 分析窗口、真实 WebView2 窗口系统按钮（最小化/最大化/拖拽）以及企业环境（Defender/DLP、真实 PI Server）。

## 七、待办（Phase 3 前置）

- 回归“诊断图”字段落在网格最后一行；已不再被遮挡，是否并入“拟合”分区留给 Phase 3 决定。
- 时间序列（24 参数）、线性/正交回归（19 参数）等 B-wide 界面尚未做专门布局。
- 帮助、关于、PI 导入、多图布局、工作表工具等辅助窗口未逐项复核。
- DOE 分析窗口（`doe-rsm.png`）当前 6 个字段、324px 高，可再补结果图切换与预测入口。
- 本轮修正：直方图「数据列」改为跨两列，横轴上下限与组数/组距各自同行；过程能力的可选角色不再单独跨列，两个下拉框同为 268px；DOE 响应面里被挤成 22px 的编码值输入框恢复为 268px（根因是 `.paired-fields` 作为网格项未跨列）；首选项改用「行高/列宽」同行 + 连接参数两列 + 配置路径带内联「选择…」按钮；查找替换的两个输入框统一为 212px。

## 八、2026-12-09 独立审查缺陷修复证据

- 断点两侧：`ux-fix-775/` 为 CSS 视口 761×686（两列），`ux-fix-761/` 为窗口 747×686（单列）；直方图、CSV 导入、DOE 优化、通用绘图器均通过当前几何规则，操作区可见。
- 640×360：`ux-fix-css640/` 使用 CDP `Emulation.setDeviceMetricsOverride` 取得真实 CSS 视口；绘图器纵向 608×346，参数区局部滚动，确认/取消可达。
- 普通窗口缩放尝试（原 `ux-fix-640/`）实际视口仅 746×466，不是 640×360 证据。该组及其他中间截图已归入 Git；现行保留清单与恢复方法见[历史证据与现行复验](../../repository-evidence.md)。
- 键盘、视图、菜单、角色、失败草稿与 CSV 实测：`ux-behavior/behavior.json`。散点 A→B→A 画布哈希一致回到 A；Xbar-R 默认显示横轴标识列；时间序列相关显示配对列、移动平均隐藏；过程能力无效规格保留 20/10。
- 候选 EXE 内复核：`ux-behavior/candidate.json`。十项菜单、新建 20×20 表、Tab 编辑提交、查看结果后返回数据恢复选区、菜单/子菜单焦点与 Esc 归还。
- 闭合清单与剩余现场项见 [UX-01～UX-14 缺陷闭合](../../reviews/2026-12-09-v2-ux-remediation.md)。
