# 历史证据与现行复验

从 `2f8336d1131fca55a0db1fa6d74d80304b94b6fa` 起，MiniJMP 只维护 WebView2 工作区。该提交是本次清理前的**完整文件快照**；其父提交 `60dbc2f31311f052113b9a2d2b83c5342362aace` 还包含旧 Tk 测试。归档是从工作树移出，不是改写历史、重跑厂商软件或复制到另一个目录。

**仓库中实际不存在 `docs/archived-evidence/` 目录，本轮也没有创建物理归档目录。** 历史证据由 Git 提交 `2f8336d1131fca55a0db1fa6d74d80304b94b6fa` 保存：共移出 134 个受控文件，其中 119 件历史证据（`Out/p2_6_doe_function_completion/` 79 件、`docs/review/v2-ui-redesign/` 34 件、`docs/quality-tools-evidence/final/` 6 件），另有样例 7 件、退役测试夹具 7 件、旧截图脚本 1 件。逐件原路径、分类、基线 blob SHA-1 及存在性见[历史证据恢复清单](historical-evidence-recovery.csv)；134/134 均经 `git cat-file -e` 核验可从该快照恢复。

根目录 `DESIGN.md` 是用户个人设计规范，保留在工作树但不默认公开、不纳入版本控制或源码包；源码暂存只收录 Git 索引中的受控路径。

## 当前怎么测

从仓库根目录，按问题选择最小的一组。命令不给历史通过数背书：

```powershell
$py = '.\.venv\Scripts\python.exe'
# 数值算法：与 Tk/浏览器无关
& $py -m pytest -q tests/test_advanced_regression.py tests/test_pca_analysis.py tests/test_time_series_analysis.py tests/test_advanced_spc.py
# 质量工具的统计定义与部分 Web 适配；不是旧五项图窗的逐窗复验
& $py -m pytest -q tests/test_quality_tools.py tests/test_attribute_agreement.py tests/test_web_quality_analyses.py
# 用工作区 API 复验 PCA 保存/投影、时序拟合/预测导出；不等于实际窗口 UI 操作
& $py -m pytest -q tests/test_workspace_api.py::test_workspace_pca_model_json_and_project_projection tests/test_workspace_api.py::test_time_series_switches_chart_and_exports_fitted_forecast
# 真实 WebView2 行为探针（Windows，先按 README 建好 web-ui/dist）；默认输出到系统临时目录
& $py tools/smoke_web_ui.py
```

兼容入口 `tools/verify_ux_behavior.py` 执行同一套探针，不是第二份独立证明；两者可用 `--output <新目录>` 留存结果。不要把 pytest 的 `--basetemp` 指向仓库证据目录。发布操作见[打包操作卡](../PACKAGING.md)。物理显示、多 DPI、真实 PI/办公环境和正式包需独立验收。

[DOE 80 项](doe-minitab/feature-matrix.csv)、[功能对标](minitab-parity/coverage-matrix.csv)、[数值对标](minitab-parity/numeric-validation-matrix.csv)的测试列区分现存路径与“退役专项：当前 Web 等效覆盖未确认”。原功能状态、数值结论、旧源码/菜单位置不据此升级为现行验证。仍在的 `tests/test_doe_gui.py` 保留计算测试，不能凭文件名推断 Tk GUI 覆盖。

带“阶段记录”的报告保留当时命令、条件和结果；旧测试需配合同期源码和环境，不能在当前检出直接复跑。独立编号的 [P2-5 证据表](doe-minitab/phase2-p5-feature-evidence.csv)和 [P2-6 最终能力审计](../Out/p2_6_doe_function_completion/p2-6-final-feature-audit.csv)是历史原表，不是当前测试目录。真正的原始数值/厂商证据仍在 `Out/minitab19_parity/` 和 `Out/statistics_minitab19_parity/`，本轮没有挪动。

## 移出了什么，保留什么

下列均是快照中的**原相对路径**。需要完整清单时，用下节命令枚举对应目录；未列为移出的文件不由本索引授权清除。

| 范围（相对仓库根） | 移出工作树 | 仍在当前仓库的代表/理由 |
| --- | --- | --- |
| `Out/p2_6_doe_function_completion/`（DOE 阶段执行） | 第一层全部 40 个 `*.log`、38 个 `*.xml`，以及只跑旧 Tk 的 `run_final_gui.py`，共 79 件 | 原目录保留 8 件：`final-{gui-manifest,validation-summary}.json`、`p2-6-final-{acceptance.md,feature-audit.csv,statistical-review.md}`、`p2-6b-{acceptance.md,feature-status.csv}`、`report.md`。[验收与分组统计](../Out/p2_6_doe_function_completion/p2-6-final-acceptance.md)可定位当期细目；原始 JUnit 节点、时耗和警告仍可按文件恢复。 |
| `docs/review/v2-ui-redesign/ux-fix-{640,761,775,check,css640}/`（五轮各 7 张 PNG + 1 份 JSON） | 保留下节列出的 8 件，其余 32 件移出。普通窗口的 `ux-fix-640` 实际视口为 746×466，不作为真正的 640×360 验收。 | 对照图证明断点两侧而非重复堆图；CSS 窄窗留关键业务界面，常规宽度留数值测量。[阶段说明](review/v2-ui-redesign/README.md)。 |
| `docs/review/v2-ui-redesign/ux-behavior/` | `custom-import.csv`、`ux-behavior.dexpl`，2 个一次性导入/保存输入 | `behavior.json` 与 `candidate.json` 保留原验收；现行探针在自己的输出目录生成输入，不读取这 2 件。 |
| `tools/capture_phase3_closeout.py` | 仅 1 个旧阶段截图脚本 | 保留[验收报告](reviews/2026-12-09-v2-phase3-acceptance.md)和仍用的 [capture_ui_redesign.py](../tools/capture_ui_redesign.py)。 |
| `docs/quality-tools-evidence/final/`（19 对同名 CSV/XLSX） | 仅移出下面明确列出的 6 件 | 19 对里，仅 4 对的单元格转文本后完全相等，另 5 对按精确十进制数值与空值规范化后相等；其余 10 对可见尾数等差异，全部双格式保留。3 组等值代表也保留双格式，6 组仍各有一份。无删除原始独特数值或图像。[保留导出与回读背景](quality-tools-evidence/README.md)。 |
| `docs/release/PACKAGING.md` | 用指向现行打包操作卡的说明取代旧本机命令；办公核验清单原文保留，其余旧正文位于快照的同一路径。 | 根 `PACKAGING.md` 是 Web 版入口。发布资产、办公室核验材料、第三方 PDF 和法律材料不作为重复文件处理。 |

**保留的 8 件受控视口证据**（前缀 `docs/review/v2-ui-redesign/`；同目录中由工具生成并被忽略的 `ui-sample.*` 不属于历史证据，也不会进入源码包）：

- 正常工作区：`ux-fix-check/geometry.json`，CSS 视口 1252×732。
- 760px 断点以下：`ux-fix-761/{geometry.json,histogram.png}`，实际 747×686；以上：`ux-fix-775/{geometry.json,histogram.png}`，实际 761×686。
- 真实 640×360 CSS 视口：`ux-fix-css640/{geometry.json,plot-builder.png,doe-optimize.png}`，保留参数区、操作区及优化表单的窄屏依据。

**质量导出移出的 6 件**（前缀 `docs/quality-tools-evidence/final/`）：`test_attribute_gui_False_0/设计.xlsx`、`test_attribute_gui_True_0/设计.xlsx`、`test_attribute_gui_True_0/分类不一致.xlsx`、`test_pareto_gui0/分组 全部.xlsx`、`test_run_gui0/运行图数据.csv` 和 `test_run_gui0/来源观测.csv`。4 个移出工作簿的同名 CSV 都保留；两张运行图数据表保留 XLSX，可核对单元格类型。对照过的 19 个工作簿都只有一张无公式、合并或样式差异的数据表；仍保留鱼骨“原因结构”、Pareto 主表和多变异“组合统计”的两种原始格式作为实际导出的代表。这里的“等值”不是说两个文件逐字节相同。

## 样例、夹具和来源

| 原目录与可枚举文件名 | 去向与证据 |
| --- | --- |
| `sample_data/{b2,b3,bolts,braces,washer}.pickle`、`sample_data/diameters.txt`、`sample_data/human_age_prediction-Kaggle.csv`（7 件） | 从工作树移出。与上游 `garrydu/Minijmp@c684c7d919294119a563c099eb854c2a841197f9` 的对应 Git blob 相同，`b2`/`b3` 字节相同；未反序列化这些旧工程。前六件可追至上游 `cb1b6de57c9d9b5fc2d89dfc0961ad1df8861080`，Kaggle 样例始于 `6eb5a809ec864198a15db665faa5c929a2ae7041`、后改名。保留相关性旧图的[来源说明](usage/cor.rst)；不要把上游软件许可当成数据集的独立授权。其余 21 件（9 个原始工程、11 个分发样例、1 个手册 CSV）保留。 |
| `tests/fixtures/pandas2_numeric_baseline.json`（1 件） | 历史 pandas 2.2.3 / Tk 表格对照；源自 `c28fa79b14c97f48b4181e46bdd47015c3713c5a`，旧消费者最后可在迁移前提交的 `tests/test_p1_p2_statistical_fixes.py` 查阅。现行严格/宽松工作区行为见 [Web 数值转换测试](../tests/test_web_numeric_conversion_guard.py)。 |
| `tests/fixtures/source_baselines/<原提交>/code/{one_way_ANOVA.py,two_way_anova.py,utilities.py}.txt`（2×3 件） | 两个原提交分别为 `da54ca1bdc1e5e9d197d5a31308b94754a6d0a9f`、`fc9215e0b7bb58d560754ff65607b2241d7ff7dc`；6 个副本逐字节等于对应旧提交的同名 `.py`，其固定夹具入库于 `4fca2c4a4b8221872958e9b0cd50c0645226ef6c`。保留[独立矩阵参照](../tests/test_review003_anova.py)、[ANOVA 报告测试](../tests/test_g3_anova_reports.py)和[预测统计测试](../tests/test_phase3_prediction_statistics.py)，不再靠两份旧实现作权威答案。 |

用于当前数值对标的两个 [Minitab 19 固定输入](../tests/fixtures/minitab19_parity/README.md) 是原研究输入的逐字节副本，有各自来源与 SHA-256。它们属于可脱离 Git 和 `Out/` 运行的测试，是源码包的受控输入，不是新厂商实测结果。根目录 `DESIGN.md` 为用户个人规范，不随源码包分发。

## 如何查看或恢复原件

在含上述历史提交的仓库中运行。先选定单个文件；不要把保护区或整批旧产物还原进正在工作的目录。查看文本、Git blob 标识及解出原始文件是三件事：

```powershell
$snap = '2f8336d1131fca55a0db1fa6d74d80304b94b6fa'
$oldTk = '60dbc2f31311f052113b9a2d2b83c5342362aace'
$path = 'Out/p2_6_doe_function_completion/final-nongui.xml'
git ls-tree -r --name-only $snap -- Out/p2_6_doe_function_completion
git ls-tree $snap -- $path
git show ("${oldTk}:tests/test_pca_dialog.py")
# 文本和二进制都可这样拿回原件，保留原目录结构；不修改工作树
$zip = Join-Path ([IO.Path]::GetTempPath()) ("minijmp-evidence-" + [guid]::NewGuid() + ".zip")
git archive --format=zip "--output=$zip" $snap -- $path
```

批量核对移出清单时，以 [historical-evidence-recovery.csv](historical-evidence-recovery.csv) 为索引：每行给出原路径、分类、基线提交和 blob SHA-1；`git cat-file -e <baseline_blob_sha1>` 可逐件确认对象存在，`git show "<基线提交>:<原路径>"` 可查看原件。清单只是恢复索引，不复制历史文件，也不代表存在 `docs/archived-evidence/` 目录。

源码 ZIP 不含 Git 历史。需要历史原件时，请在有相应提交的检出中查看；不要把原始对标、用户工程或许可未明的数据重新塞进公开包。
