# 测试体系与实际执行

> 阶段记录：原命令与通过数只适用于文中验收版本，不是当前 Web 版复跑步骤。退役 Tk 测试可在迁移前提交 60dbc2f 查阅；现行入口和未覆盖项见[历史证据与现行复验](../../repository-evidence.md)。

**结论：ITERATE。** 本次对指定提交做了一次隔离测试。全部安全可执行项的结果和主动排除的例外分开列示。测试并不等价于业务正确性，尤其不能用旧 Tk 菜单、Python 模型对象、布局纯函数或标题栏检查，代替 WebView2 中真实用户的编辑和判断。

版本 `main` / `origin/main` = `77e43d215f673e1a90b2cbecf147c1b2f1de0c96`。方法参照 `AGENTS.md`、`CODING_STANDARDS.md:5–7`、`CONTRIBUTING.md`、`PACKAGING.md`、`web-ui/DESIGN.md:109–123` 及现有测试、发布工作流。历史缺陷参考 `docs/reviews/2026-12-09-v2-source-remediation.md`，未把旧测试结果继承为本次通过。

## 1. 执行范围、结果和例外

- Windows x64；项目 Python 3.11.9，pytest 9.1.1，NumPy 2.4.6，pandas 3.0.6；Node 24.22.2，Vue 3.5.47，TypeScript 5.9.3，vue-tsc 3.4.0，Vite 7.3.8。
- 使用 `git archive` 提取固定 SHA 的独立测试副本，未复制用户的工程、PI 连接或 Git 工作目录。Python 解释器来自项目环境；前端另以同 SHA 副本、已有依赖的独立副本离线执行，避免写入项目 dist 和依赖缓存。AppData、用户主目录、临时文件与 Matplotlib 缓存重定向至独立路径。未下载依赖，未连接真实 PI。
- 不引入插件或测试框架，禁用第三方 pytest 插件自动加载、pytest 持久缓存及 pyc；OPENBLAS、OMP、MKL 的线程数限制为 1。测试时间不能用于评估正常软件响应指标。
- 先检查涉及 Git、文件写入、网络、Tk、剪贴板、启动与打包的副作用。按用户限制不创建临时 Git 历史、不接管真实剪贴板；与现场共享设备交互的例外见下。Tk 根窗默认隐藏（`tests/conftest.py:30–36`），部分 GUI 用例会显式显示自己的合成窗口并请求焦点，例如 `tests/test_doe_fractional_gui.py:170,182`、`tests/test_g14_rendering.py:125–163`。并非独立 Windows 桌面，不能保证完全无短暂焦点切换；未向用户既有应用发送键鼠。测试内创建/更新其独立临时样例，未修改仓库源码、配置和测试。

### 1.1 Python

首次使用以下命令，换行用于阅读；`python` 为项目解释器，`<临时目录>` 为独立的结果目录。

```text
python -B -m pytest tests -p no:cacheprovider -q -rsf --tb=short --durations=10
  --deselect tests/test_release_workflow.py::test_checkout_commit_validation
  --deselect tests/test_windows_packaging.py::test_release_precheck_reports_clean_and_dirty_worktrees
  --deselect tests/test_graph_layout.py::test_windows_layout_clipboard
  --deselect tests/test_six_sigma_metrics.py::test_six_sigma_gui
  --deselect tests/test_g8_tables.py::test_copy_to_excel_uses_full_display_and_only_this_table
  --junitxml=<临时目录>/result.xml
```

以同样选择条件另作 `--collect-only` 盘点，不重跑测试。246 个测试文件，7,550 个用例（含参数化），主动排除 13 项，实际进入执行队列 7,537 项。主动排除不等于框架 skip，更不计作通过。

| 排除项 | 数量 | 理由 |
|---|---:|---|
| `test_release_workflow.py:27–88` | 8 | 真实创建临时 Git 仓库、提交、Tag、切换检出；即使是合成场景，本轮也不做。 |
| `test_windows_packaging.py:142–199` | 1 | 在临时仓库实际提交、推送到本地裸仓库、克隆及抓取。不是远端产品仓库操作，仍不执行。 |
| `test_graph_layout.py:266–281` | 1 | Windows 图像剪贴板真实写入。 |
| `test_six_sigma_metrics.py:38–58` | 1 | 写入并回读系统剪贴板。 |
| `test_g8_tables.py:254–287` | 2 | 虽已替换局部表格的 clipboard 方法，结尾仍执行真实 `viewer.copy()` 并回读。 |


#### Python 结果账本

**首轮与接续按节点去重：7,510 通过、22 失败、5 跳过。** 另将中断前的 6 个失败重跑一次，按每项最后一次记录为 **7,511 通过、21 失败、5 跳过**。这不是单进程全绿，复测没有追加到分母；重跑也不抹去首次异常退出。

| 阶段 | 计入范围（收集清单，从 1 起） | 通过 | 失败 | 跳过 | 进程与时间 |
|---|---|---:|---:|---:|---|
| 初次运行完整输出行 | 1–5,832 | 5,825 | 6 | 1 | 异常退出 −2147483645，未完成汇总 |
| 接续 A | 5,833–6,476 | 631 | 13 | 0 | 状态 1，65.82 s，13 条警告 |
| 接续 B | 6,477–6,984 | 505 | 0 | 3 | 状态 0，49.63 s |
| 接续 C | 6,985–7,537 | 549 | 3 | 1 | 状态 1，126.66 s，11 条警告 |
| 仅初次运行的失败复测 | 既有 6 个节点，不增加用例总数 | 1 | 5 | 0 | 状态 1，6.89 s |

- **中断及接续方法**：Windows 异常 `0x80000003` 的调用栈在 `tests/test_regression_dialog.py:292,18` 创建旧 Tk 对话框，途经 `code/MiniJMP.py:41,377`、`code/pandastable_local/app.py:368` 的建菜单操作。初次运行没有完整 JUnit/警告汇总；只取完整进度行按同条件收集顺序对应，不采信中断时的残行。该进程退出后使用新进程复跑前段 6 个失败，再从首个无完整记录的节点接续。调用 `python -B -m pytest -p no:cacheprovider -v -rsf --tb=short --durations=5 --junitxml=<各段文件> <该段模块或节点>`，保留各段适用的排除条件。合并前段记录与后三段逐项输出，顺序与 7,537 项收集清单一致，无遗漏、无重复计入。中断附近 Poisson、Nominal、Ordinal、PLS 四个最小窗口用例在接续进程均通过；异常根因未明，不能归因为 V2.0 WebView2 崩溃。
- **复测转绿**：`tests/test_plot_window_lifecycle.py:349–453` 的 `test_animation_mainloop_stop_restart_updates_sheet_and_video` 首次失败，独立批次通过。该测试有 Tk 事件循环和定时器，首段中断未留完整失败栈，**只记录不稳定现象**，不将原因归给视频导出或机器负载。
- **明确复现的 5 个失败**：旧指纹 1 项、Sterne 精确相等断言 4 项，见 TQ-01、TQ-02。其余 16 项细分见下表，未混算为软件缺陷。未因隔离副本缺少 `.git` 而把未执行的 Git 检查计入失败。
- **5 项跳过**：`tests/test_pi_reader.py:409–416` 需 C# 编译器和本地 PI SDK 引用程序集，副本不含 SDK（1）；`tests/test_table_regressions.py:337–339` 未安装可选 numexpr（3）；`tests/test_windows_packaging.py:76–85` 锁定依赖不附带 `pkg_resources/_vendor/appdirs.py`（1）。
- **警告**：接续合计 24 条，非全套警告总数。A 有秩亏、近常数相关、Poisson 链接函数定义域、相同轴端点、SciPy 无效除法；C 有聚类图布局、Seaborn 旧参数、相同轴端点及图例无标签等。分别见 `code/two_way_anova.py:47,72`、`tests/test_review_p1_utilities.py:57`、`code/generalized_regression.py:179`、`code/cluster_report.py:26,102`、`code/linear_plot.py:158–159`、`code/binomial.py:126`、`code/poisson.py:154`。这些警告是边界检查线索，不因 pytest 给出警告便断定计算出错。

| 另外 16 个失败的分类 | 数量 | 具体观察与验收边界 |
|---|---:|---|
| 夹具未能建立 | 10 | `tests/test_startup.py:125–127,178–179`，8 个启动器退出码、2 个环境安装桩例在 `cmd.exe ... mklink /J` 返回 1 时即失败，尚未执行目标逻辑。未确定是路径、环境还是权限所致，不应判断安装逻辑或 BAT 有缺陷。 |
| 环境：VBS 脚本宿主 | 2 | `tests/test_startup.py:157,221,259`，缺前端、缺环境的启动报错框均未出现。同一执行条件另查 `cscript.exe //NoLogo //?`，已报加载配置被拒绝。需在允许脚本宿主的隔离账户重测提示与退出码。 |
| 环境：暂存脚本 | 1 | `tests/test_release_workflow.py:139–142`，运行提取的发布暂存代码时遇到 `AuthorizationManager check failed / UnauthorizedAccess`，不能据此判断模板及 SDK 的真实发行包内容。未变更安全策略。 |
| 夹具：临时用户目录长度 | 1 | `tests/test_windows_release_tools.py:602–605`，重定向后的深层 `Path.home()` 拼接固定旧版本目录为 100 字符，断言要求 ≤80；代入合成 `C:\Users\Audit` 则为 60。实际脚本 `tools/build_windows_release.ps1:649–653` 用 TEMP 与当前版本，并未在本次解压发行包。需在目标短路径和实际长路径各验一次。 |
| 待判明：依赖的目录查询 | 1 | `tests/test_windows_packaging.py:76–89`，在禁用 win32com 的用例里，Seaborn 所带 appdirs 的 ctypes 对 `CSIDL_LOCAL_APPDATA` 返回空字符串，非绝对路径。未确认真实账户及冻结应用有此现象。 |
| 待判明：测试子进程收尾 | 1 | `tests/test_windows_release_tools.py:266–280`，测试自建 Tk 窗口后，在 finally 里执行进程树清理，不校验返回码；第 279 行 wait(10s) 超时。后查已无匹配测试标题的 Python 窗口。无法从该错误确认先前识窗断言是否完成，不能证明产品无法关闭。 |

抽查结果映射：`test_workspace_api.py` 220、`test_web_project.py` 48、`test_web_result_gallery.py` 20、`test_web_line_axes.py` 8、`test_web_equivalence.py` 46、`test_web_startup_splash.py` 6、`test_public_release_verify.py` 49 项均通过。它们已计入上表，不另加总。

### 1.2 前端与发布环境

| 检查 | 结果 | 证据边界 |
|---|---|---|
| `node --test web-ui/tests/analysisFormLayout.test.mjs` | 退出 0，7 通过、0 失败。目录检查涉及 176 个分析、1,190 个参数字段、18 个带显式业务行规则的方法、147 个传统带参数方法，38 组配对、3 个跨列理由。 | 核心是 ID、顺序、可见性、占轨、例外分组及目录契约。未挂载完整 Vue 页面，不代表 176 个窗口逐一完成全流程。 |
| `npm --prefix web-ui run build` | 退出 0，`web-ui/package.json:5–7` 串行的 `vue-tsc --noEmit` 与 `vite build` 均完成，721 模块，4.85 秒；index.html 约 1,280.76 kB，gzip 408.66 kB。 | 仅在隔离副本构建前端。Vite 提示 `.vite/license.md` 非内嵌条目，不是类型检查或编译失败。未组装 Windows 包。 |
| 项目依赖与资源 | `tools/release_env.py`、版本元数据检查、`tools/verify_public_release.py --check-reader-input` 均通过。 | 已有安装的哈希来源缺少可核实记录，详见 [Windows 运行卷](runtime-review.md)。 |

隔离重建的 `index.html` SHA-256 为 `AA713B2C0D047F232032AE268D544F08920EED9739009DF13A18F1FACB8AF7C3`；与本轮 [真实 WebView2 审查](ui-ux-review.md) 记录的入口一致。该比对只证明入口文件相同，不替代其余静态资产、冻结 EXE 或离线净机验证。

## 2. 经过复现的测试缺陷

### TQ-01 · P3 · Tk 子组过程能力对话框仍锁定旧 AST

- **模块与位置**：`tests/test_dialog_translation.py:423–442`，`tests/fixtures/dialog_analysis_ast.json:46`；实际方法 `code/qc_dialog.py:460–484`，新工具 `code/utilities.py:572`。
- **问题及触发**：全套运行或单独调用 `test_menu_dialog_analysis_matches_reviewed_baseline` 时，夹具仍要求子组按旧代码组织，和已修改的 `CpkSubDialog.apply` 不再一致。
- **实际与预期**：断言 `actual == baseline[module]` 在 `qc_dialog` 失败。正确的保护应能识别已经审核过的“按原始行位置成组，再在组内去除无效测量值”，同时保留后续回归防护。
- **复现与证据**：用 Python 3.11 对 `git show <版本>:code/qc_dialog.py` 中该方法计算 `SHA256(ast.dump(method, include_attributes=False).encode())`。在 `7aed60a^` 得 `99ecc807fd35…`，与失败夹具相同；`7aed60a` 以及本基线均为 `da0a4101321f…`。对比该提交只在该方法的固定子组分支改用了 `fixed_measurement_subgroups`。另经 `tests/source_baselines.py` 的列记忆归一化，现值 `9a9f9e156406…` 已匹配 `tests/fixtures/p2_guard_nodes.json:3`。两种指纹输入不同，不能互换。
- **影响与置信度**：测试基准漂移使全套出现非业务红灯。**高**，属于测试维护缺陷，不是据此认定 V2.0 的 Cpk 数值出错；统计卷另列有独立样本证据的问题。
- **最小修复与验证**：先核实 `tests/test_review_final_round.py:74–104` 的缺失行、固定分组及两条入口的行为证据，只确认/更新该方法的原始指纹；不要重录全库或回退业务逻辑。然后复测该翻译基准与行为反例。


### TQ-02 · P3 · 单比率回归断言要求 Sterne 结果逐位等于旧求和实现

- **模块与位置**：`tests/test_p1_p2_statistical_fixes.py:22–29,385–393`；`code/proportion_test.py:150–156,185–189,224–225,282–289`。
- **问题、触发与复现**：运行 `test_single_proportion_normal_tail_and_other_results`，n=20、p₀=0.4，事件数 k=3、8，分别用 α=0.05、0.10，形成 4 个失败。k=14 是相邻对照。第 391 行独立 erfc 正态尾断言成立；移除 `p norm` 后第 393 行还要求整份字典精确等于历史源码输出。
- **实际与预期**：直接比较返回键，只有 `p Sterne` 不同，且只在双精度尾数。现实现使用二项双侧概率排序；应按独立定义和紧容差判断，不应要求复制旧算法大于 1 的结果。
- **证据**：以整数质量 `wᵢ=C(20,i)·2ⁱ·3^(20−i)` 求 `Σ(wᵢ ≤ wₖ 时的 wᵢ)/5²⁰`。k=3 参考 0.02242703814204326，当前 0.02242703814204327，旧值 0.022427038142043273；k=8 参考与当前均 1，旧值 1.000000000000001。k=14 当前与旧值同为 0.010077347411163885，独立参考 0.010077347411163872。α 两档结果一致。
- **范围与置信度**：4 个失败是一个测试问题，不是 4 个统计错误。**高**。真实的另一种 p 值错算见下项。
- **最小修复与验证**：仅分离 `p Sterne`，以独立概率排序、0–1 范围及本例绝对容差 1e−14 复测，其他键仍精确比较。沿用 `tests/test_review_final_round.py:19–36` 的分数参照思路，不整体放宽测试。

## 3. 测试会漏掉的统计错误（计入统计卷，仅计一次）

### STA-10 · P1 · 单比率检验 Blaker 精确法漏计另一侧并列事件，可改变显著性判断

- **模块与位置**：单比率检验 `proportion_1`。注册及业务调用 `code/web_hypothesis_analyses.py:665–683,378–397` → `code/proportion_test.py:121–147` 的 `_p_blaker`、第 224–247、282–289 行的结果与报告。测试盲点在 `tests/test_p1_p2_statistical_fixes.py:246–260,407–413`。
- **触发与具体问题**：对称二项分布中，内部观测值与另一尾有数学上完全相等的尾概率。内部点分支对左尾累加 PMF，对右尾用 1 减左尾，再用浮点 `<=` 选取匹配端点。两端计算误差不同，会剔除本应计入的并列质量，且交换事件/非事件会给出不同结果。不是单纯的末位显示误差。
- **独立参照**：本例仅取 p₀=1/2。枚举 i=0…n，令 `wᵢ=C(n,i)`，`gᵢ=min(Σⱼ≤ᵢ wⱼ, Σⱼ≥ᵢ wⱼ)`。所有比较均为精确整数，最后才除以 2ⁿ：双侧 p = `Σ_{i:gᵢ≤gₖ} wᵢ/2ⁿ`。n=8、k=1 时 g₁=g₇=9，应取 {0,1,7,8}，质量和为 1+8+8+1=18；遗漏 7 即只取 10/256。下表按绝对容差 1e−12 判定，非用项目另一种算法作参照。

| n | 事件数 k | 独立期望 | Workspace“Blaker 精确”数值 | 报告显示 | α=0.05 |
|---:|---:|---:|---:|---:|---|
| 8 | 1 | 0.0703125 | 0.039062500000000326 | 0.039 | 应不拒绝，按该行会误拒绝 |
| 8 | 7 | 0.0703125 | 0.07031250000000033 | 0.070 | 镜像对照正确 |
| 8 | 0 / 8 | 0.0078125 | 均 0.0078125 | 0.008 | 端点对照正确 |
| 5 | 1 / 4 | 均 0.375 | 0.2187500000000004 / 0.3750000000000004 | 0.219 / 0.375 | 不改变此阈值的判断，第一项数值仍错 |
| 16 | 4 / 12 | 均 0.076812744140625 | 0.04904174804687522 / 0.07681274414062522 | 0.049 / 0.077 | 第一项再次改变显著性判断 |

- **复现及证据**：任意合成工作表，在 `Workspace.analyze(name, 'proportion_1', [], parameters={'events_1': 1, 'trials_1': 8, 'p0': 0.5, 'alpha': 0.05}, remember=True)` 读取 `statistics['p Blaker']`、标题“检验结果”中 `rows[2]` 与 `display[2]`；再取 k=7，保存至临时 `.dexpl`，新 Workspace 重开。两条历史表分别仍为 0.0390625…、0.0703125…。另行的“Sterne 精确”和“调整 Blaker 精确”在第一个例子中分别是 0.0703125 与 0.0703115464…，未把它们混同“Blaker 精确”或作为参照。已执行真实业务函数、报告及工程往返，未声称手工点击 UI。
- **影响范围与置信度**：可使同一批样本仅因事件方向变化就在 5% 水平得出相反判断，错误值随历史报告保存。**高**。仅确认上述精确检验行及可复现输入，不外推至所有比例算法或端点。
- **为何既有测试可通过**：第 411–413 行用 n=5、p₀=0.5 的内部点仅对比历史实现，历史实现恰有同一问题；第 407–409 行的镜像并列检查只针对端点。已有 `blaker_reference` 定义足够提示这个区别，但该内部点测试没用它。
- **最小修复与验证**：在该检验内部点用稳定的 CDF/SF 构造两尾，按浮点误差尺度识别数学并列，避免宽泛容差吞掉真正不等的概率。以本表逐项核对，另纳入 p₀ 略偏离 1/2 的非并列对照、极小尾值和 0/n 端点；覆盖 `_p_blaker`、Workspace 数值、报告行及工程重开。不改其他检验定义。


## 4. 测试究竟证明了什么

| 审查范围 | 已检查的实质性断言 | 不能由这类测试证明的事项 |
|---|---|---|
| 统计参照 | `tests/test_mj_a01_a06_numerics.py:15–42` 由双样本极差矩推 d₂ 并校核量具重复性；`tests/test_distribution_plots.py:34–48` 写明手算频数、样本标准差与密度缩放；`tests/test_scatter_trends.py:355–374` 用精确有理数检验 2⁵² 基线下受约束和自由截距的 R²。 | 这些算例只覆盖对应方法。散点趋势线的中心化保护不证明另一套完整回归、描述统计或 PCA 同样稳定，见 [统计卷](statistics-review.md)。 |
| 同源与快照 | `tests/test_web_equivalence.py:7–24` 检查混杂设计默认 III 型、报告列和序列化，与本项目的 `analyze_factorial` 对照；`tests/test_g12_inventory.py:169–186` 检查生产点清单，`tests/test_dialog_translation.py:423–442` 检查函数指纹。 | 这些是接线、默认值和变更警报，不是独立统计基准。上下游共享错误时可能一起通过；正确改动也可能使旧指纹报错。 |
| 数据进出与工程 | `tests/test_workspace_api.py:2210–2258,2430–2446` 核对 int64 极值、JS 安全整数边界的表示、复制与重开；`tests/test_web_project.py:331` 起验证保存失败时设计降级不提前生效。 | 已构造正确 dtype 的 DataFrame 不代表文本转整数、Excel 混合列、新建表粘贴或编辑整列时的精度和保存能力，见 [数据卷](data-integrity-review.md)。 |
| 历史与结果切换 | `tests/test_workspace_api.py:160–180,631–655` 重取重命名后的快照，显式指定新预测目标；`tests/test_web_project.py:902–934` 覆盖失败后历史不变、重新预测及旧目标删除；`tests/test_web_result_gallery.py:39` 起检查一次拟合和图库归档。 | 显式把新名称传给 Workspace 绕过了 Vue 已缓存的旧选择。不能替代保留当前图形、实际改名、再建立同名工作表后直接操作的路径，见 [ARCH-01](architecture-review.md)。 |
| PI 与取消 | `tests/test_web_project.py:387–413,585–615,810–869` 覆盖空白密码、当前路径、迟到结果及提交前后边界。PI 读取替身使用事件控制返回顺序，能检查过期任务没有新增工作表。 | 没有真实 PI SDK、服务器、网络故障或现场 ACL；线程协调成立不代表 WinForms/JS 完整端到端取消可用。 |
| Windows 入口 | `tests/test_startup.py:110–139` 在含中文和空格的目录运行真实 BAT/VBS，但入口只是返回指定退出码的桩；`tests/test_web_startup_splash.py:13–108` 测标题、失败清理、图标参数。 | 没有从这些桩启动真实工作区；不能证明冻结包能加载 DLL、标题栏图像正确或桥一直可用。独立检查器的空 DLL 盲区只计 [RT-02](runtime-review.md) 一次。 |
| 实际键盘交互 | `web-ui/tests/analysisFormLayout.test.mjs:117–169` 会调用真实 Python 目录，按字段和配对验证布局；真实编辑、键盘、分页及历史行为由本轮单独 WebView2 检查提供证据。 | `vue-tsc` 和 Node 布局测试不能捕捉 F2 未输入清空、翻页后旧选区仍被 Delete 操作等问题。不能把构建通过当成真实交互通过。 |

## 5. CI 选择与最小回归建议

**以下是风险边界和建议，不另计产品缺陷。**

- `.github/workflows/repository-checks.yml:3–28,49–50` 的普通推送/PR 检查有路径过滤，仅选择 4 个测试文件。只改 `web-ui/**` 或根目录 `start_web.py` 不匹配这组 paths。没有自动生成 Windows 包是现有策略，不建议改回每次推送打包。
- `.github/workflows/build-v2-release-candidate.yml:6,89–105` 仅手动触发，显式选 11 个 Python 测试文件并跑布局测试；`.github/workflows/release.yml:96–109` 选 21 个完整文件和 2 个具体节点，另排除 `test_pi_reader_top_level_error_output`。两者正常构建还有启动烟测；不是本次在云端执行过的流水线。
- 对照本次收集清单，`test_industrial_anomalies.py` 42、`test_scatter_trends.py` 44、`test_line_guides.py` 37、`test_distribution_plots.py` 40、`test_comparison_plots.py` 28，合计 191 个参数化用例均未被这三条 YAML 的 pytest 选择器直接纳入。Web 项目与 Workspace 用例有部分重叠，不能说五个模块完全没有 CI。建议在候选/正式检查中按变更纳入高风险专测，不要求每次普通推送跑完整 GUI 套件。
- **首轮修复应带的回归证据**：① 独立公式校验大偏置小波动、退化分布、零组内波动、SPC 边界等，分别断言数值与结论文案；② 从文本/Excel/剪贴板开始到编辑、保存、重开，比对数值、类型、索引和未选中单元格，不只检查能否保存；③ 在真实 WebView2 上执行 F2 空操作、跨段选区删除、改名后仍显示旧图时再选点；④ 故障注入后比对先前模型、来源和历史是否原样保留。按各卷反例选最小集，不重写框架。
- **验收顺序**：先让反例在现基线上可以失败，再以修复分支的新快照复测同一反例及邻近正常路径。业务断言单独留存，AST 基线仅按已确认变化更新。最后在专用 Windows 环境补剪贴板、完整 Git 工作流和发行候选烟测；不要把没有执行的项目标作通过。
