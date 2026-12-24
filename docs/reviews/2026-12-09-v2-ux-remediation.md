# V2.0 独立 UI/UX 审查缺陷闭合（UX-01～UX-14）

> 阶段记录：原命令与通过数只适用于文中验收版本，不是当前 Web 版复跑步骤。退役 Tk 测试可在迁移前提交 60dbc2f 查阅；现行入口和未覆盖项见[历史证据与现行复验](../repository-evidence.md)。 各视口保留的 JSON 和代表截图见索引。

日期：2026-12-09。分支 `next/web-ui`；独立审查源码基线 `571403b`，候选基线 `WebPreview-5ac4878`，V1.5.0 对照 `6572719`。本轮只处理 Phase 2 已确认缺陷，不进入 Phase 3 全局推广。

## 结论

UX-01～UX-14 均已按任务范围处理。UX-01～UX-04 关闭；UX-05～UX-11 中已确认的实质缺陷关闭；UX-12～UX-14 按本轮决策处理。真实 Windows 200% 显示缩放、真实 PI Server、企业 Defender/DLP、普通用户部署和系统剪贴板仍属现场验收；单图 SVG/PDF 矢量导出与三维连续拖动旋转保留用户决策。

## 闭合清单

| 编号 | 根因 | 修改位置 | 验证 | 状态 |
| --- | --- | --- | --- | --- |
| UX-01 | `ScatterPlot.vue` 只在 `onMounted` 读取 props；散点结果 A→B 时组件实例复用，标题与来源更新但 ECharts 仍是旧数据 | `App.vue` 增加 `scatterRevision`，散点组件按结果 key 重挂载；沿用时间序列 `trendRevision` 刷新机制 | 真实 WebView2：两张工作表生成散点，A→B→A 画布哈希 `19908216 → 3087442586 → 19908216`，标题与来源分别为 One/Two/One | 已关闭 |
| UX-02 | 交互图形 Base64 与点数组直接写入 `manifest.json`，正常多点图表可超过 16 MiB 元数据上限 | `project_results.py`：`chart` 写入 `results/chart_XXXX.json`，清单仅保留 `{file}` 引用；读取兼容旧内联 chart，静态 PNG 路径不变，继续使用原子保存 | 新增七张各 10 万点散点工程测试：清单 `<16 MiB`，七个 chart 成员均 `>1 MB`，读取图形与写入完全一致；保存失败后原工程字节不变 | 已关闭 |
| UX-03 | `_advanced_csv_frame` 在表头探测 `pd.read_csv(..., nrows=0, **kwargs)` 时 `kwargs` 已含 `nrows`，触发重复关键字 TypeError | `workspace_api.py` 表头探测使用移除 `nrows` 的副本；正式读取仍保留行数限制 | 定向测试覆盖预览、有限行、全量导入；前导零 `001234567890123456`、`00042` 保持文本；真实 WebView2 高级导入同一数据 | 已关闭 |
| UX-04 | 绘图器对话框固定高度且 `overflow:hidden`；窄/矮视口下参数栏与预览被裁切，无整体滚动 | `PlotBuilder.vue` 改为可收缩高度；≤900px 参数栏与预览纵向排列，预览区常驻最小高度，`plot-body` 局部滚动，底部确认/取消固定 | 真实 WebView2 CSS 视口 640×360：对话框 608×346，参数列宽 445px，预览/参数纵向，操作区可见；1266×746 仍为 360px 参数栏 + 预览并排 | 已关闭 |
| UX-05 | 760px 断点被更高优先级的 `.csv-import .csv-fields`、`.paired-fields`、`.optimization-factor` 及后置 980px 标签变量覆盖；验收脚本跳过零宽控件并复用旧测量标记 | `style.css` 明确窄屏选择器、980px 规则限定 `min-width:761px`，优化目标卡片改单列；`fieldGrid.ts` 关闭时清空测量标记；`capture_ui_redesign.py` 增加可见零宽失败、仅监视本次打开度量 | 视口 747（断点下）、761（断点上）、640×360：直方图、CSV、DOE 优化、通用绘图器几何全部通过；操作区均可见；无隐藏/跳过异常控件 | 已关闭 |
| UX-06 | `DataGrid.vue` 只有 Enter 打开编辑窗口，没有方向键、Tab/Shift+Tab、取消或活动单元格联动 | `DataGrid.vue` 增加方向键/Shift 扩展、Tab 环绕、Enter/F2/直接键入行内编辑、Esc 取消、提交后移动与滚动定位；保留虚拟表格、剪贴板、撤销 | 真实 WebView2：ArrowDown 到第 2 行，Shift+Right 选区 1×2；键入 9 后 Tab 提交并右移；再次键入后 Esc 保留原值 2 | 已关闭 |
| UX-07 | `App.vue` 的 `analysisRoles` 直接以 computed 对象作布尔值，`横轴标识列` 恒被隐藏、时间序列 `配对列` 恒显示 | `analysisRoles` 改用 `.value`；角色显隐与 `selectedAnalysisColumns`/提交索引保持一致 | 真实 WebView2：Xbar-R 默认显示“横轴标识列”；启用阶段对比后由阶段列替代；时间序列相关分析显示“配对列”，移动平均隐藏，切回相关恢复 | 已关闭 |
| UX-08 | 运行前先关闭参数窗口，`action()` 捕获错误只写页脚；取消只覆盖部分长计算，迟到结果仍可能提交 | `App.vue` 增加分析错误草稿回填与原窗口重开；`start_web.py` 取消后再检查事件，不发布迟到结果；过程能力/能力对比接入协作取消；`web_capability_analyses.py` 在阶段检查点响应取消 | 真实 WebView2：LSL=20 > USL=10 失败后窗口重开，错误显示“LSL < USL”，两个输入仍为 20/10；定向测试覆盖取消检查点与迟到结果不提交 | 已关闭 |
| UX-09 | 显示/搜索使用“已保存路径或默认”，读取使用 `PI_CONFIG`；无效选择可能先覆盖已保存路径；任意可读文件即被视为有效配置 | `pi_reader.resolve_config_path` 统一显式参数 > `PI_CONFIG` > 有效已保存路径 > 默认；`start_web`/`workspace_api` 共用；选择、保存、显示要求 `Server` 非空，无效选择不写设置 | 合成配置测试：环境变量优先、无效已保存路径回退默认、无效选择保留原路径，有效选择才持久化 | 已关闭 |
| UX-10 | “查看统计结果”只切换面板，仍显示上一工作表遗留结果；全局结果列表只有同名标题 | `App.vue` 新增按当前工作表解析结果；无结果时清空旧结果并显示空状态；全局结果列表在名称旁显示来源工作表，保留跨表导航 | 真实 WebView2：One 无结果时菜单显示“One · 暂无统计结果”，不打开其他表结果；结果列表保留来源 | 已关闭 |
| UX-11 | 菜单无方向键/子菜单焦点进退，Esc 仅关闭不归还焦点；对话框无标题关联；浅色控件边界、深色主按钮文字和焦点环不符合 DESIGN.md | `AppMenu.vue`/`MenuList.vue` 增加左右/上下、Home/End、子菜单左右进退、Esc 归还焦点；所有主要对话框补 `aria-labelledby`；`style.css` 控件边界 `#616161`、深色主按钮深色文字、双层焦点环 Token | 真实 WebView2：菜单右移到“编辑”，下移到首个命令，右进“导入 CSV”子菜单，Esc 回到触发器；浅色控件边界 `rgb(97,97,97)`，深色主按钮 `rgb(11,31,28)` / `rgb(69,184,168)`；焦点环 2px 外环 | 已关闭 |
| UX-12 | 高级导入 UI 只有固定编码、四个分隔符和前四行表头，未暴露后端已有自定义参数 | `App.vue` 增加自定义编码、自定义单字符分隔符、自定义表头行号，预览与导入统一构造有效参数 | 真实 WebView2：UTF-16、`|` 分隔、第 2 行表头、数字按文本导入为两列两行，`001234567890` 与 `00099` 原样保留；后端定向测试覆盖有限/全量 | 已按范围完成 |
| UX-13 | 切换工作表或结果页导致 `DataGrid` 卸载，选区与滚动丢失；网页没有旧版全局数值精度/千分位设置 | `App.vue` 按工作表保存/恢复 `anchor/endpoint/selectionKind/scroll`；面板离开数据页前主动保存当前视图；首选项增加小数显示位数与千分位并持久化；`DataGrid.vue` 仅格式化显示值，不改原始值、统计与导出 | 真实 WebView2：One 第 4 行第 2 列、scrollTop=140，切 Two 再回 One 后完全恢复；经“查看统计结果”进入结果页再返回数据页同样恢复（`panelRestore`）；1234.5678 显示 `1,234.57` | 已关闭 |
| UX-14 | “导出图形”同时指当前 ECharts 画布与工程标准 PNG，用户无法区分 | `App.vue` 交互结果按钮改为“导出当前视图”，提示明确当前缩放/图例状态，工程标准快照仍供 PDF 与多图布局 | 真实 WebView2 散点结果按钮文本为“导出当前视图”，title 说明标准快照不受影响 | 已按范围完成 |

## 仍需现场验收或用户决策

- Windows 实际 200% 显示缩放未改变系统环境；已用等效 CSS 视口 640×360 验证布局与操作区可达。
- 真实 PI Server、企业 Defender/DLP、普通用户部署、系统剪贴板与原生窗口按钮未验证。
- 单图 SVG/PDF 矢量导出未实现；没有把位图嵌入 PDF 充当矢量导出。
- 三维连续拖动旋转仍等待用户决定是否投入动态渲染架构。
- 过程能力取消采用协作检查点，不强制终止底层计算线程；取消后迟到结果不会发布。

## 证据

- `docs/review/v2-ui-redesign/ux-fix-check/`：常规窗口的基准几何（保留 JSON 所记录的 CSS 视口为 1252×732；旧图见历史索引）。
- `docs/review/v2-ui-redesign/ux-fix-775/`：CSS 视口 761×686（断点上）。
- `docs/review/v2-ui-redesign/ux-fix-761/`：窗口 747×686（断点下）。
- `docs/review/v2-ui-redesign/ux-fix-css640/`：CSS 视口 640×360，直方图、CSV、DOE 优化、通用绘图器。
- `docs/review/v2-ui-redesign/ux-behavior/behavior.json`：键盘、工作表切换与结果页返回的视图恢复、显示精度、菜单焦点、散点 A→B→A、角色显隐、失败草稿、高级 CSV、导出标签与 Token 实测。
- `tests/test_web_project.py`、`tests/test_workspace_api.py`、`tests/test_pi_reader.py`：工程归档、取消、CSV、PI 与能力定向测试。
- `docs/review/v2-ui-redesign/ux-behavior/candidate.json`：候选 EXE 内的十项菜单、新建 20×20 表、Tab 编辑提交、结果页返回选区恢复、菜单与子菜单焦点、Esc 归还实测。
- 候选 `WebPreview-1ce0681` 由干净提交构建；包内 HTML 与上述源码 WebView2 验证所用 `web-ui/dist/index.html` 字节一致（1,078,393 字节，`971B434…E4987D`）。实际 EXE 已通过启动、十项菜单、新增工作表、方向键/行内编辑 Tab 提交、结果页返回视图恢复、菜单与子菜单焦点、Esc 归还与无结果空状态检查。
