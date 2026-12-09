# MiniJMP V2.0 Web 候选验收


## 2026-12-10 图形属性编辑收尾候选（4378627）

- 构建基线：next/web-ui@4378627（Honor chart legend toggle in scatter PNG）。构建时工作区干净，Git HEAD 与构建输入一致；未合并 main、未推送、未打正式标签。
- 本轮关闭：趋势多纵轴公共范围只作用于第一轴，其余轴保持自动，各系列轴和轴标题保持原值；补齐 ECharts 标记（circle/rect/diamond/triangle/pin/arrow/none）与线型到 Matplotlib 的枚举转换，修正散点分组颜色、标题和标记形状未进入标准 PNG；`none` 在交互图与标准 PNG 都表示不画标记。修正清空数值控件或输入 NaN 时误提交无效配置。
- 结果管理：样式修改只重绘标准 PNG，不重跑统计/拟合、不新增结果；散点标题中文字体沿用共用字体回退；散点“显示图例”的显式选择优先于结果原有设置；样式更新后，含该结果的多图布局副本同步替换为同一张新图，PDF、布局与直接导出保持一致；工程保存重开后样式、可编辑标记与标准 PNG 均恢复。
- 固定角色复核：已核对 App.vue 的 analysisPilot、genericRoles 与专用分支。双样本 t、判别预测、因果图及单列/汇总输入继续使用专用模板；未发现明确属于 B 类而遗漏的固定角色入口，本轮不再迁移。
- 验证：前端生产构建通过（705 modules）；定向测试 tests/test_web_result_gallery.py、tests/test_workspace_api.py、tests/test_web_project.py 共 277 passed。真实 WebView2 窗口对双纵轴趋势应用 0–15 第一轴范围、菱形、虚线与颜色，对散点应用标题与方形标记；确认交互图、当前视图导出与标准快照 PNG 均更新，结果数保持 2，第二纵轴自动范围，标准 PNG 另行人工查看。证据在本机 PythonEnvs/minijmp-phase3-evidence/graph-style-fix-4378627/。
- 候选内容：运行包与源码包各 1,322 项，CRC ok，加密文件 0；SBOM 384 组件；公开候选一致性校验与候选 EXE 启动冒烟通过（约 5 秒出现工作区窗口）。内嵌前端与 web-ui/dist/index.html 均为 1,165,934 字节、SHA-256 0D91297348DDFA8EFA2E39C4A49A924431DBEE5A5BA00C72173EDBB7B9FBE5D3，逐字节一致。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| MiniJMP-WebPreview-4378627-Windows-x64-portable.zip | 117,861,226 | E7EAB796E10FC8708F8D643AF4358E998E2A6D12C1BC5E086CB23896D67B2EEC |
| MiniJMP-WebPreview-4378627-Source.zip | 22,294,080 | 3E54C94875B904124AD224AB2BD7633403A0E2A11F9D980666406F8C56D2B93A |
| SBOM.cdx.json | 618,330 | 39E7476E7803BDB6BAA21712FC4C9925B3C8530126A6CC33F732B80BCFFA8A6F |

- 交付目录：dist/MiniJMP-WebPreview-4378627-Release；可运行目录 dist/MiniJMP-WebPreview-4378627。
- 剩余现场项：真实 PI Server、企业 Defender/DLP、普通用户部署、系统剪贴板与原生窗口按钮仍未验证。当前分支为 next/web-ui，等待人工验收；未经确认不合并 main、不创建正式标签、不发布。

验收记录更新于 2026-12-10。当前候选为 WebPreview-4378627；此前 WebPreview-3772ae8、WebPreview-4cfe5e6、WebPreview-7aed60a 与 WebPreview-3ae643f 等候选保留为历史记录。

## 2026-12-10 Phase 3 收尾候选（4cfe5e6）

- 构建基线：next/web-ui@4cfe5e6（Close Phase 3 interaction fixes）。构建时工作区干净，未合并 main、未推送、未打正式标签。
- 本轮关闭：修复主图与第一张附图样式同步、非交互主图样式回读、多图编辑后选中保持与当前图刷新、散点/Matplotlib 标记枚举和颜色未触摸误写入、按系列轴范围无效配置；工作表普通列多选统一接入公共变量选择器，报告表操作按钮贴齐实际表格右边缘。
- UI-15 实际范围：散点和时间趋势从已保存交互数据修改样式并同步标准 PNG，重开工程后仍可编辑；回归、PCA、PCA 投影和时间序列图集在当前会话缓存存在时可编辑。直方图、箱线图、SPC、过程能力、通用绘图器及其他仅保存 PNG 的 Matplotlib 图没有可安全重建的纯绘图描述，不显示编辑入口，仍正常读取、显示和导出；不重跑统计、不依赖当前工作表、不新增结果记录。
- 验证：前端生产构建 705 modules；定向测试 tests/test_web_result_gallery.py、tests/test_workspace_api.py、tests/test_web_project.py 共 274 passed。真实 WebView2 的 26 个代表场景几何检查通过；专注证据显示趋势选项无共享纵轴名且有纵轴范围、第二张 QQ 图取消后仍保持选中、短表与最宽长表按钮右边缘误差均为 0px，菜单五项完整。
- 候选内容：运行包与源码包各 1,322 项，CRC ok，加密文件 0；SBOM 384 组件；构建脚本的公开候选一致性校验与候选 EXE 启动冒烟通过。内嵌前端与 web-ui/dist/index.html 均为 1,165,733 字节、SHA-256 B2C60CF2126A92D0351F2FCABF348A027CB075A957F122EC3FC2F7E6EED31732，逐字节一致。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| MiniJMP-WebPreview-4cfe5e6-Windows-x64-portable.zip | 117,858,175 | 6386DF10926CC31E11C9E493841C30174DB2D01A9725BD450C340CFD97B3B82A |
| MiniJMP-WebPreview-4cfe5e6-Source.zip | 22,286,912 | E819CC090C1F0B300663EFF78DD49D8C7488B21A2ECFFABE39111C6432B2CDE3 |
| SBOM.cdx.json | 618,330 | D488F9A573D692DC1AEFDB9C98C7C69A827A45865DA8354E250DDF73BE224489 |

- 交付目录：dist/MiniJMP-WebPreview-4cfe5e6-Release；可运行目录 dist/MiniJMP-WebPreview-4cfe5e6。
- 剩余现场项：真实 PI Server、企业 Defender/DLP、普通用户部署、系统剪贴板与原生窗口按钮仍未验证。当前分支为 next/web-ui，等待人工验收；未经确认不合并 main、不创建正式标签、不发布。

验收记录更新于 2026-12-10。该阶段历史候选为 WebPreview-4cfe5e6，图形属性编辑的后续修复已并入 WebPreview-3772ae8；此前 WebPreview-7aed60a 与 WebPreview-3ae643f 等候选保留为历史记录。

## 2026-12-09 Phase 3 全局交互候选（3ae643f）

- **构建基线**：next/web-ui@3ae643f（Complete MiniJMP V2 Phase 3 global interactions）。构建时工作区干净，未合并 main、未推送、未打正式标签。
- **覆盖**：逐入口范围见 reviews/2026-12-09-v2-phase3-acceptance.md（UI-02/03/05/06/08/12/13/14/15）。多图由目录 chart choices 派生并排除无/auto；时间序列只接受当前可用图种。图形选项只对可重绘图件显示，历史 PNG-only 图不显示无效入口。
- **验证**：npm run build 通过（705 modules）；定向 pytest：test_web_result_gallery.py 9 passed，test_workspace_api.py + test_web_project.py + test_web_quality_analyses.py 269 passed；真实 WebView2 全场景 26 场景几何全对齐，窄窗 9 场景复核通过，关键截图在仓库外证据目录。
- **候选内容**：运行包 testzip 正常，CRC ok，加密文件 0；SBOM 384 组件；内嵌前端与 web-ui/dist/index.html 均为 1,165,278 字节、SHA-256 50A48807E31A1E2AF57DADC9C8328F32247329CADA253D4274BDEC61F2E2AEC4，逐字节一致。候选 EXE 启动冒烟通过（约 6 秒出现工作区窗口后手动关闭）。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| MiniJMP-WebPreview-3ae643f-Windows-x64-portable.zip | 117,853,589 | C079A35E9EDB0C91D2D6F312967A8A4FFBF8BF10DA735DDDBE700FA482ABDDBB |
| MiniJMP-WebPreview-3ae643f-Source.zip | 22,276,645 | FCCD2C1C98E661549A7D0C10C49BD6BF182923EAB7BFA73A0E2DFDCB115B5DB0 |
| SBOM.cdx.json | 618,330 | 779BD8A83312BD962466183FE24C0FC720744900A363CE80D73FAF395CD344F8 |

- 交付目录：dist/MiniJMP-WebPreview-3ae643f-Release；可运行目录 dist/MiniJMP-WebPreview-3ae643f。
- **剩余现场项**：真实 PI Server、企业 Defender/DLP、普通用户部署、系统剪贴板与原生窗口按钮仍未验证；该历史候选的趋势图布局/PDF 标准 PNG 不同步问题已由后续 4cfe5e6 收尾候选关闭。

验收记录更新于 2026-12-09。分支为 `next/web-ui`，当前最终本地候选为 `WebPreview-7aed60a`，源码提交为 `7aed60aa73dd3934a763fdf83de3e07c5849d57b`；包内产品版本沿用候选构建的 V1.5.0 / 1.5.0.0 标识。此前的 `WebPreview-1f3698c`、`WebPreview-1ce0681`、`WebPreview-5ac4878` 等候选保留为历史记录，不再作为最终验收基线。

## 2026-12-09 V2.0 最终候选统一构建（7aed60a）

- **构建基线**：`next/web-ui` 的 `7aed60aa73dd3934a763fdf83de3e07c5849d57b`（提交说明：`Fix MiniJMP V2 statistical and project review findings`）。构建时本地 HEAD 与 `origin/next/web-ui` 一致，Git 工作区干净。
- **构建环境**：使用 `PythonEnvs/minijmp-release-validation`，Python 3.11.9；锁依赖、43 个 wheel 的 SHA-256、`pip check` 与 PyInstaller 6.22.3 校验通过。命令为 `tools\build_windows_release.ps1 -WebPreview -PythonPath <release-env>\Scripts\python.exe`。
- **构建时间**：`2026-12-09T17:58:23.1533969+08:00`（BUILD-INFO 记录）；打包与校验完成于 17:59。构建模式为未签名公开候选，onedir，内嵌 WebView2 前端，复用 PIReader 1.0.0.0，不含 PI SDK。
- **前端构建**：`npm ci`、`vue-tsc --noEmit` 与 Vite 生产构建通过，679 modules，`web-ui/dist/index.html` 为 1,080,110 字节。从候选 EXE 的 `PYZ.pyz` 提取的 `minijmp_web_assets` 常量和生产页面均为 1,080,110 字节，逐字节一致，SHA-256 均为 `3370B79679FE9F2A1DC24A6FFFB3F34343B96F1198793E1BB846F045DD92EC66`。
- **测试记录**：整改期间已记录的 563 项定向测试保留为提交前历史基线，本次不重跑；另补充当时未纳入批次的直接相关测试 `tests/test_review_final_round.py tests/test_g16_statistics.py tests/test_g9_tables.py`，结果为 **260 passed、0 failed、27 warnings**。本次未重跑全量回归，不能将上述数字解释为完整回归总数。
- **候选内容与校验**：运行归档 1,322 项、源码归档 1,308 项、SBOM 384 项组件；运行包 `testzip()` 正常，公开候选一致性校验 `PASS`，同一提交的 BUILD-INFO、运行包与源码包一致。运行包无测试目录、缓存、虚拟环境、`node_modules`、临时文件或三个专有 PI SDK DLL；加密文件为 0。
- **启动与冒烟**：构建脚本完成构建目录和独立解压目录两次 EXE 启动，均在约 4 秒出现 `MiniJMP · 工作区`。本次另在候选 EXE 中打开 5 行×3 列 `Smoke` 工程，确认工作表单元格显示；运行描述性统计并进入结果页，确认 `X` 的 N=5、均值 3.000、中位数 3.000、结果记录 1 条；保存后关闭并重启候选，重新打开同一 `.dexpl`，工作表、结果记录及统计内容均保留。该冒烟使用临时工程，不进入候选包。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-7aed60a-Windows-x64-portable.zip` | 117,813,589 | `7E7BB996759397406DDA13583D3B4F633728D1D579F8BF3A0790535337A92A1E` |
| `MiniJMP-WebPreview-7aed60a-Source.zip` | 22,221,622 | `39754F3C3710C8C0AEB1FE480A53E7412C0B5025E79F2040CE9F49A627F2EF77` |
| `SBOM.cdx.json` | 618,330 | `AC9632B6B7595FBE06A10F90819890921D6EF6C12EB4855A0752C71FB5AEC38E` |
| `BUILD-INFO.txt` | 1,555 | `33A90E5CCD208D0A490F14B11F3891FE7F696EEAAC78D7991DC5F269B418F1A7` |

- 交付目录：`dist\MiniJMP-WebPreview-7aed60a-Release`，内含两个 ZIP、`SBOM.cdx.json`、`SHA256SUMS-WebPreview-7aed60a.txt`、`BUILD-INFO.txt`、构建日志与输入清单；同一 `BUILD-INFO.txt` 也是可运行目录 `dist\MiniJMP-WebPreview-7aed60a` 的随包文件。
- **剩余现场项**：真实 PI Server、企业 Defender/加密/DLP、普通用户部署、系统剪贴板、Windows 200% 缩放及人工完整业务验收仍未由本次候选执行。未合并 main、未推送新增提交、未创建正式标签、未发布 GitHub Release；等待人工验收及 V2.0 正式固化授权。

## 2026-12-09 第三、四轮复审整改（历史记录，已并入 7aed60a）

### 第四轮补充（RR-08a、RR-02a/b/c、RR-03、RR-04、RR-07、RR-08）

- 多层索引按内容决定版本：缺失码整数/日期层、复制后的元组或时间戳标签、超过 1 MiB 的索引副本写 v4，旧版显式拒绝而不是静默改值；普通多层整数索引仍为 v1。日期+整数复制、混合精度日期层可精确保存重开；索引内联改全工程 8 MiB 预算。
- 田口动态回归先减参考观测再中心化，`mse_floor` 用偏移坐标的 spacing 与斜率传播；高信号偏移零残差拒绝，`10^15` 基线与低基线真实小残差保留，16.9897 dB 保持。
- 旧预测目标在 `open_project` 一次性解析，失效旧参数清除，同名新表不复活。
- 定向 pytest 合计 563 项通过；真实 WebView2 复跑 PASS。真实 V1.5.0 读取器实测：v1 内联图、v3 纯布局可读，外置 chart 的 v1/v2/v3 报结构无效，v4 报版本不支持；两份说明已按此改写。整改当时尚未重建候选包、未做 EXE 冒烟，最终由 `7aed60a` 统一候选关闭。

- 整改当时基于 `7b2271a` 就地修改 `code/worksheet_io.py`、`code/workspace_api.py`、`code/doe_taguchi_sn.py`、`code/web_control_charts.py` 及两份随包说明；这些修改最终并入 `7aed60a`。逐项根因、反例与验证见 [源码整改报告](reviews/2026-12-09-v2-source-remediation.md#第三轮复审整改rr-01rr-08已并入-7aed60a)。
- 定向验证：workspace/web_project/worksheets 300 项、质量图 92 项、田口动态 19 项、工程与发行守卫 140 项，合计 551 项通过；`npm run build` 679 modules。真实 WebView2 生产页面通过 RR-02 复制与重开、RR-04 两种取消时序、RR-05 `NaT` 标签、RR-06 PLS 拒绝保持与成功切换，证据 `webview-rr/webview.json`。
- 本轮当时未构建 Windows 候选包、未做候选 EXE 冒烟；后续已由 `7aed60a` 完成提交、推送与统一构建，未合并 main、未创建正式标签。

## 2026-12-09 第二轮独立复审整改候选（R-01～R-07）

- 修复 R-01 计数控制图标签丢失观测、R-02 多层整数索引插行保存、R-03 最小 int64 桥接、R-04 取消提交边界、R-05 OLS 预测来源、R-06 动态田口高基线、R-07 外置图版本。逐项根因、反例与验证见 [源码整改报告](reviews/2026-12-09-v2-source-remediation.md#第二轮独立复审整改r-01r-07)。
- 定向验证：`tests/test_workspace_api.py` 206 passed；`tests/test_web_project.py` 32 passed；工程/工作表/布局/DOE/安全批次 162 passed；质量图、田口、高级回归与报告批次 279 passed；`npm run build` 通过，679 modules。真实 WebView2 生产页面与 Desktop/Workspace 验证标签不变性、六个整数边界的单元格与剪贴板、MultiIndex 插入保存重开、OLS A→B→C 来源及提交前后两种取消时序。
- 候选由当前干净提交 `1f3698c` 构建：`dist/MiniJMP-WebPreview-1f3698c-Release/`。运行归档 1,322 文件、源码归档 1,307 文件，SBOM 384 项组件；归档 CRC、公开候选一致性校验和路径长度保护后的独立解压启动通过。内嵌 HTML 与 `web-ui/dist/index.html` 均为 1,080,110 字节、SHA-256 `3370B796…EC66`。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-1f3698c-Windows-x64-portable.zip` | 117,800,169 | `4380B878E0ADC77A6788EE3D32610863A82845D6AF04CCD583032663B74C2647` |
| `MiniJMP-WebPreview-1f3698c-Source.zip` | 22,197,491 | `7A54DC4E8956316CEE4FB515E46A86135C585FB2FB3E58A95A661E24CCE9FE5C` |
| `SBOM.cdx.json` | 618,330 | `358FC1AAC5B7B51AAC4ABE222F2CACFFD49CA64F0D86435F4856C50AB1B5000D` |

## 2026-12-09 独立源码审查整改候选

- `WebPreview-707f5e4` 本地包、固定产品源码及工程验收记录见 [源码整改报告](reviews/2026-12-09-v2-source-remediation.md)。
- WLS 的预测权重控件随目标工作表显隐和切换。真实 WebView2 在 1230×747 双列及 744×620 单列均测得零处控件边界错位，标签列均为 127px。窄窗使用内容区滚动，底部操作按钮保持可达。

## 2026-12-09 独立 UI/UX 审查缺陷修复候选

- UX-01～UX-14 的根因、修改位置、验证与剩余现场项见 [缺陷闭合清单](reviews/2026-12-09-v2-ux-remediation.md)。散点 A→B→A 画布哈希、工作表键盘与视图恢复、SPC/时间序列角色显隐、失败参数草稿、高级 CSV 与公共 Token 均有真实 WebView2 证据。
- `npm run build`（`vue-tsc --noEmit` + Vite）通过，679 modules。`tests/test_web_project.py tests/test_workspace_api.py tests/test_pi_reader.py tests/test_web_quality_analyses.py` 为 272 passed；新增七张各 10 万点散点的工程归档、取消迟到结果、CSV 文本表头、PI 路径与能力取消检查点测试。
- 候选由干净提交 `1ce0681` 构建。运行归档 1,322 文件、源码归档 1,305 文件、SBOM 384 项组件；无加密文件、无 PI SDK 组件，归档 CRC 与公开候选校验通过。包内实际加载的 `minijmp_web_assets.HTML` 与 `web-ui/dist/index.html` 字节一致（1,078,393 字节），SHA-256 均为 `971B43417DF627AE0F3F012C99BC177B34FBCF6870AFD164ACE0EB3E21E4987D`。
- 实际候选 EXE：启动冒烟 2 秒出现 `MiniJMP · 工作区`；通过 WebView2 CDP 在候选进程内核对十项菜单、新增工作表 20×20/100 单元格、方向键与行内编辑 `9`+Tab 提交右移、菜单右移/下移、子菜单 `导入 CSV` 焦点进入与 Esc 归还触发器，以及当前表无结果的空状态。新修复的“查看统计结果后返回数据页恢复视图”也在候选内复验：选区仍为第 10 行第 3 列；候选默认窗口下 20 行未产生纵向滚动，scrollTop 往返为 0，滚动位置恢复以源码 WebView2 的 140 证据为准。候选内未重做需要原生文件选择器的散点 A→B→A 与 CSV 全链路；这些已在与包内 HTML 字节一致的源码 WebView2 中验证。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-1ce0681-Windows-x64-portable.zip` | 117,787,624 | `5002782CF403449E5AB52541F1E7B026648C683D50DEAE3183BCABD79636C236` |
| `MiniJMP-WebPreview-1ce0681-Source.zip` | 22,166,884 | `632D661ACA3B1D4C3C3EBA46224C8E91202017F9E45804AB747D327E8EA36430` |
| `SBOM.cdx.json` | 618,330 | `F362F58ADFB1E9423AB2D2C83AC53857B9504D35BE516AD8AE77766EED297B3B` |

未验证：Windows 实际 200% 显示缩放、真实 PI Server、企业 Defender/DLP、普通用户部署、系统剪贴板与原生窗口按钮；单图 SVG/PDF 矢量导出和三维连续拖动旋转保留用户决策。

## 2026-12-09 Phase 2 收尾：Field Matrix 与几何验收

- 源码整改 SRC-08 在现有回归参数网格内恢复「预测权重列」，仅在 WLS 选定预测工作表时显示，沿用统一标签列和网格控件宽高。结果页在原诊断工具栏提供同一选项，按目标表读取列名；切换目标会清除旧权重选择。

- 标签列测量从“监听 `dialog.open`”改为捕获阶段 `toggle` 监听：`showModal()` 后先等 Vue 完成渲染，再测量真实标签列；关闭时断开 MutationObserver，重开重新连接并重新测量，字段显隐、文本和结构变化继续按帧重算。同一表单只有一条观察器，不轮询。
- `tools/capture_ui_redesign.py` 的 `misalignedFullWidthControls` 改为按 DOM 网格轨道检查：控件须从标签列后的控件轨道开始并填满单元、同列左右边界一致、等宽列控件等宽、跨列控件止于外层网格最后一列；取消 `width>=220` 过滤，常规控件小于 80px 直接失败。检查同时输出 `fieldLabel`、`labelColumn`、`matrixCount` 和矩阵名，便于复核。
- 检查实际发现并修复 BBD 优化目标卡片三列造成约 49px 的窄控件，改为两列后常规控件 122/368px；这是本轮唯一的布局缺陷修复，未扩展到其他未验收界面。
- 代表性场景补齐：两水平全因子创建并生成 4 次运行工作表；BBD 响应面分析与优化（4 张报告表、880×660 等高线图、重绘等高线入口）；PCA 3 主成分建模及 PCA 样本探索得分图；直方图、PCA、BBD 分析和两水平创建的关闭重开；窄窗 806×686 下直方图切拟合分布后的动态几何。
- 26 个采集场景全部通过几何检查，且无对话框滚动；直方图标签列 114px（190/522px 控件）、回归 133px（331/823px）、PCA 179px（285px）、两水平创建 220px（224/696px）、BBD 分析 153px（311/803px）、BBD 优化 96px（122/368px）、PCA 样本探索 96px（248px）。截图与 `geometry.json` 在 [V2.0 UI 重构记录](review/v2-ui-redesign/README.md)。
- `npm run build`（`vue-tsc --noEmit` + Vite）通过，679 modules。`pytest tests/test_web_project.py tests/test_web_quality_analyses.py` 为 25 passed。原质量分析失败系测试仍断言旧帕累托参数表且缺 `required` 键；运行图恢复标题与轴标签后新增三个可选文本参数，已按实际元数据修正断言，统计逻辑未改。
- `AGENTS.md` 固化 Web UI/CSS/布局/交互修改必须先读 `web-ui/DESIGN.md`，并保留 Field Matrix 强制约束；`DESIGN.md` 同步清理写死标签列宽、补充触发时机、测量范围、几何检查规则。
- 候选从干净提交 `5ac4878` 构建。原 `minijmp` 项目环境与 `packaging/windows/requirements-py311.lock` 版本不符且缺 PyInstaller；为不修改测试环境，使用独立 `PythonEnvs/minijmp-release-validation`，按 `release_env.py --download-wheelhouse/--install-wheelhouse` 从 43 个 SHA-256 校验的 Windows wheel 安装。构建脚本的版本、哈希锁、pip check、PyInstaller 及版本标识检查均通过；构建日志在候选目录。
- 候选运行归档 1,322 个文件、源码归档 1,250 个文件，SBOM 384 项组件，无加密文件、无 PI SDK 组件；归档 CRC、公开候选一致性与解压 EXE 的实际 WebView2 启动 `MiniJMP · 工作区` 通过。包内 `minijmp_web_assets.HTML` 与截图所用 `web-ui/dist/index.html` 字节一致（均为 1,064,729 字节，SHA-256 `DBF37AF66A83CC6990C8F590CD9FDF9185360CCE66CFBA81A19CF6A58EAC7D26`）。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-5ac4878-Windows-x64-portable.zip` | 117,782,920 | `8F26C348904BF96C0F83FFCE25017FDE844947ACE298631E95DE473B4506797A` |
| `MiniJMP-WebPreview-5ac4878-Source.zip` | 20,778,291 | `2CC790E517B219138BBE5CB3500D4C5DD61B6C2F8F6E9F7D4241E48BA12F09A6` |
| `SBOM.cdx.json` | 618,330 | `104F568B7CD6BD1B30E2C46EC0966C5F22D829DD7B3DD4F11A996461CEB4C915` |


## 2026-12-09 时间序列图与散点图结果管理

- 时间序列图和散点图生成后由 Workspace 直接登记结果，前端刷新左侧结果列表并选中新结果；原先的“保存图形快照”按钮及菜单入口已移除，结果生成不再依赖手动快照。
- 结果记录同时保存 ECharts 数据（编码点位、来源行、坐标轴、分组、显示参数）和用于 PDF/多图布局的 PNG 表示。结果导航优先恢复交互图形，旧工程仅有静态 PNG 时继续按原方式显示。
- 工程读取校验新增交互图形结构检查；源工作表后续修改不会改变已保存图形数据，来源行定位仍按原快照校验。
- 工作表重命名同步结果记录及交互图形来源；删除来源表后历史结果仍保留图形与报告，交互图形清除来源引用，来源行定位入口随之停用。保存快照与修改时点不变。
- 散点图和时间序列图的直接导出改用 ECharts 当前画布快照，缩放范围与图例状态随导出内容生效；工程记录的 PNG 继续用于 PDF 报告和多图布局。
- 定向回归：前轮 `tests/test_workspace_api.py` 183 passed；本轮新增来源关联与导出定向 2 passed；`tests/test_web_project.py` 18 passed 沿用。Vue 类型检查与 Vite 构建通过，679 modules。
- 真实 WebView2 流程：导入 12 行测试表后依次生成单列直方图、散点图、时间序列图，左侧自动出现 3 条结果；在三条结果间切换后数量仍为 3，散点图和时间序列图均为 ECharts canvas 而非静态图片。
- 真实 WebView2 交互：通过 WebView2 CDP 滚轮事件缩放散点图，canvas 内容改变且结果数量不变；点击“导出图形”写出 12,277 字节 PNG，结果数量仍为 3。
- 工程保存并重新打开后仍为 3 条结果，散点图和时间序列图可继续交互；修改源工作表单元格后，历史散点图仍可打开且交互正常。
- 真实 WebView2 来源与导出复核：散点图和时间序列图缩放后再次导出，PNG 分别保持 1017×596、1017×568 的画布尺寸且像素内容变化；两次导出前后结果数量不变。
- 重命名来源表后现状来源行定位返回第 1 行，散点图继续交互；删除来源表后两条结果仍可打开，散点图和时间序列图画布保持交互，来源引用为空。
- 通用绘图器预览后取消不新增结果（3→3），确认后只新增一条（3→4）；删除当前散点图后其余结果保留，时间序列图继续交互。
- 本轮未单独打包；现有 `WebPreview-6f1694f` 与 `WebPreview-5114414` 均不含此改动，需与 Phase 2 其他收尾修改统一构建下一候选。

## 2026-12-08 全局 UI/UX 重构 Phase 0–2 候选

- 本轮来源为 `next/web-ui` 的 `51144141007393b7f39ada4be74868298165bc97`；该历史提交现已包含在 `7aed60a` 中，仍未合并 main、未打正式标签。改动集中在对话框公共网格：标签列按表单最长标签测量（`web-ui/src/fieldGrid.ts`），同一控件列内的输入框、数值框与下拉框等宽等高，关联参数并排，复选框 14×14；直方图、完整回归、PCA、过程能力、DOE 创建与响应面分析、通用绘图器、CSV 导入、首选项按业务分区重排，`count` 等后端枚举显示为中文而提交值不变。统计计算、Workspace API、MCP 与工程格式未改。
- 真实 WebView2（1266×746）GEOMETRY 复测：12 个界面 `misalignedFullWidthControls` 均为 0，对话框均无滚动；直方图 680×474、绘图器 1215×642（预览 990×605，参数栏 360 与预览并排）、回归 1000×657、PCA 1000×456、过程能力 1000×582、BBD 创建 960×638、BBD 分析 1000×324、CSV 导入 760×636。窄窗口 806×686 下直方图仍为 680×474 两列且无滚动。证据与对照截图见 [V2.0 UI 重构记录](review/v2-ui-redesign/README.md)。
- `npm run build`（`vue-tsc --noEmit` + Vite）通过，679 modules。定向 `pytest tests/test_web_project.py tests/test_web_quality_analyses.py` 为 24 passed / 1 failed；失败项 `test_quality_analysis_metadata_matches_tk_defaults_and_roles` 在未修改的回退状态同样失败（读取不存在的 `required` 键），属既有基线问题。
- `web-ui/DESIGN.md` 为本轮新写的规范产物，仓库此前没有该文件；其内容依据任务书与实测尺寸推导，若存在用户原始版本应以原件为准。
- 候选从干净提交 `5114414` 构建，归档 CRC、公开候选一致性与 WebView2 启动冒烟通过；运行归档 1,352 个文件、源码归档 1,245 个文件，SBOM 记录 413 项组件，无 PI SDK 组件、无加密文件。
- 包内嵌页面与截图所用的 `web-ui/dist/index.html` 逐字节一致（SHA-256 均为 `C53C1A3F139C9EF67FE4DA99724A826055F9B6A0E8E07C77F47330FF071EBC1A`），因此上表几何与截图证据对应候选包内的实际界面，而不只是工作区源码。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-5114414-Windows-x64-portable.zip` | 122,024,827 | `D934DD0D3C599E3AAE889EF7E4A5C9B5DA512F30662A13B8F442FCE74828D94F` |
| `MiniJMP-WebPreview-5114414-Source.zip` | 20,453,150 | `F17BF104D0B667D4A550161F5701CF304EBA25EDFCCF119205767AA571B31A33` |
| `SBOM.cdx.json` | 650,444 | `1672C29A4AA42E694CA877F017825E0E221C0FA017A7A39487870EA742A2E6CA` |

未验证：真实窗口系统按钮（最小化/最大化/拖拽）、V1.5.0 的 BBD 分析窗口对照、企业环境（Defender/DLP、普通用户部署、真实 PI Server）。

## 2026-12-08 PI 取消修复与候选包

- Web PI 导入先由 `Workspace.read_pi()` 读取，并暂存于真实 `Desktop`；前端请求仍有效时才调用 `commit_pi()`。取消或迟到读取会清除/丢弃待提交数据，不新增工作表，也不将工程标记为未保存。`Workspace.import_pi()` 仍按原同步语义执行读取并立即提交。
- `tests/test_web_project.py` 只替换底层 `pi_reader.read_pi_data()`，通过真实 `Desktop` 和 `Workspace` 覆盖正常提交、读取期间取消、结果暂存后取消及同步 `Workspace.import_pi()`；8 项定向测试通过。Vue/TypeScript 检查与 Vite 构建通过，共 674 modules。
- Windows 候选从提交 `6f1694f` 的干净 `next/web-ui` 检出构建。归档 CRC、公开候选一致性检查及构建脚本的 WebView2 启动冒烟通过；运行归档 1,351 个文件，源码归档 1,205 个文件，SBOM 记录 412 项组件。
- 本机复制目录为 `dist/MiniJMP-WebPreview-6f1694f-Release/`。候选文件摘要如下：

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-6f1694f-Windows-x64-portable.zip` | 121,885,480 | `BCD4E8885C312E1730BC3D1B4AEDB493D6691DC56AD11A70FBF8046E73481765` |
| `MiniJMP-WebPreview-6f1694f-Source.zip` | 19,270,335 | `827C26D7434B6D94201C7F7B8211F24457B4AC88DF5F88BBC4493998EF90ACA8` |
| `SBOM.cdx.json` | 649,078 | `C74C2E955799575433F31407F269491593CA5CCA42306A63E8978E54B3FE998B` |

- 真实窗口的最小化、最大化/还原、关闭确认、拖动、双击及边缘尺寸调整未完成验收。Computer Use 在重新选择桌面后仍返回 `GetCursorPos failed: 拒绝访问 (0x80070005)`，因此没有对现有窗口进行输入操作；启动冒烟不代表这些交互通过。
- 构建只包含已提交的 PI 修复。共享工作区里随后出现的 PCA 草稿保留在原处，未纳入本候选。

## 开发与验收结果

| 项目 | 本轮结果 |
| --- | --- |
| 独立运行 | Web EXE 使用 WebView2 和 Matplotlib Agg。独立校验通过，运行归档及内嵌模块中无 Tkinter、Tcl/Tk、TkAgg、PandasTable GUI 或旧工作区入口。工作表数据处理、导入和安全导出由共享模块提供，保留适用署名和许可 |
| 三维与来源回溯 | 解压 EXE 通过按钮和实际指针拖动旋转三维散点，更新后的视角可保存。真实源码 WebView2 点击回归点定位到第 2 行。工作区验证高级 SPC 跳过缺失后定位到第 3 行，以及时间序列重复时间合并后定位两条来源行 |
| DOE | 两水平全因子和正规部分因子的立方体图支持显示 2 或 3 个因子、固定其余因子的水平、实测或拟合均值。全因子及部分因子工程重开的系数、方差分析和切片均值通过核心对照。旧入口共享同一立方体渲染实现 |
| 结果导出与写回 | 分页结果可完整导出 CSV、XLSX、PNG，或写入新工作表。时序预处理支持工程容量不足时直接导出结果。剪贴板文本沿用旧版的 Excel 格式和公式注入保护 |
| 解压 EXE 业务流程 | WebView2 网络仿真置为离线，入口为内嵌 `about:blank`。通过 100,000 × 20 CSV 导入、滚动、筛选、趋势及散点、描述统计、TXT 报告、CSV／PNG 统计表导出、工程保存重开、时序 CSV 和三维旋转 |
| MCP | 使用对应源码归档与官方 SDK stdio 客户端，显式阻断 Tkinter 和 PandasTable 模块。通过新建表、导入、描述统计、结果写回、PNG 报告表和时序 XLSX 导出。安装及客户端参数见 [本地 MCP](minijmp-mcp.md) |

## 本轮菜单与 PI 导入修复

菜单按 V1.5.0（`6572719`）恢复为文件、编辑、视图、工作表、数据、计算、统计、质量、图形、帮助十项顶级菜单，保留原有分组、名称、顺序和命令映射。V2.0 新增功能进入现有统计（含 DOE）、质量和图形分组；顶级菜单和子菜单均未展平。菜单由 Vue 统一管理展开状态，支持一级菜单互斥、悬停切换、父菜单保留、同级子菜单互斥、外部点击和 Esc 关闭，禁用项不执行命令。

PI 导入沿用 V1.5.0 的窗口分区和操作流程：配置路径、连接参数、位号搜索与勾选、已选位号列表、时间范围和采样参数、导入和状态反馈。查询或导入期间取消、关闭窗口或按 Esc 会丢弃挂起结果；切换配置文件或保存不同的 PI Server 后清空旧查询结果和勾选；重新打开窗口恢复空查询及默认时间参数；查询期间按原版禁用配置、连接、浏览、保存、搜索和导入，取消保持可用。密码不回传浏览器，留空保存沿用原密码。

对照材料见 [V1.5.0 菜单与 PI 导入对照](review/v2-menu-v1.5-parity/README.md)，包含菜单和 PI 导入的并排截图及单项截图。留档截图使用 WebView2/CDP 页面截图；CUA 展示图只用于交互观察，其像素比例不等同于窗口坐标。深菜单按展开后的实际 `top`/`bottom` 与视口边界核对，第三级 DOE 菜单实测为 `top=153`、`bottom=757`，视口高度为 `761`。

在最终 `web-ui/dist` 的 WebView2 窗口中完成菜单交互和 PI 测试替身验证：`TAG*` 搜索返回 `TAG.A`/`TAG.B`，勾选及批量添加正常；切换配置文件和保存不同服务器后旧结果清空；导入挂起时取消或按 Esc，随后替身返回，工作区仍为 0 个工作表；重新打开后查询、勾选、时间范围和采样间隔恢复默认。真实 PI Server 查询留待企业现场验收。

## 回归证据

复用 `71ca5ee` 基线的按文件隔离结果，共 233 个测试文件、7,073 项通过、4 项跳过。历史单进程运行的 Tk 原生中断 `0x80000003` 留在迁移记录。

- 共享模块抽取后，工作区 161 项通过。工程、公式注入、数据安全、工作表计算、合并、公式和工程兼容分别为 4、10、30、11、12、44、51 项通过。Web 质量分析 7 项通过。
- 交互和 DOE 修改后，16 项专项及旧 DOE 入口 10 项通过。随后补测 205 行工程重开后的分页、完整表导出和写回，以及容量超限后的时序 CSV／XLSX 回读。公式注入 10 项、生产报告清单 15 项、MCP stdio 通过。
- Windows 发布工具、SBOM、公开包校验专项分别为 30、8、41 项通过。最终 Vue 类型检查与 Vite 构建通过，共 674 modules。
- 菜单、PI 导入、PIReader、Web 工程及菜单本地化定向测试为 207 项通过；定向测试覆盖现有 PIReader 与 Web 桥接接口，未改动统计计算核心。
- 源码 WebView2 完整冒烟覆盖大表、工程和报告、Box–Behnken 多响应等高线、大散点及趋势，隔离了系统剪贴板。最终解压 EXE 实测范围见上表。

## Windows x64 onedir 候选包

本地目录为 `dist/MiniJMP-WebPreview-33e0f0b-Release/`。独立验证确认 ZIP CRC、EXE 和 PIReader 条目散列、版本、运行清单、内嵌前端、专有 PI SDK 排除及归档内容。解压后的 EXE 已实际启动至 `MiniJMP · 工作区`。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MiniJMP-WebPreview-33e0f0b-Windows-x64-portable.zip` | 121,884,366 | `94B8CAB7514500F11E4A7E465B2A3187478C96BA45E28751B1B949B3CA8E8648` |
| `MiniJMP-WebPreview-33e0f0b-Source.zip` | 19,276,177 | `F17884BE873715696B887325606F519C4DCBCA555802E4D96E08A3FAC3808442` |
| `SBOM.cdx.json` | 649,078 | `EE98C74F395B2FE80CEAF61FE6A5F4A162802D7AD966C1AE8F547B46A20B6052` |

运行归档 1,351 个文件，源码归档 1,205 个文件，SBOM 记录 412 项组件。V1.5.0 正式归档为 120,023,761 字节和 2,218 个运行文件。V2 删除 Tcl/Tk 启动图及 GUI 运行栈，纳入内嵌 Web 前端、pywebview 及 WebView2 SDK 组件。应用使用系统 WebView2 Runtime，PIReader 沿用固定公开输入。安装路径上限为 80 字符。构建流程见 [打包说明](../PACKAGING.md)。

## 同机性能记录

设备为 Intel i9-13905H、31.7 GiB 内存、Windows 构建 26300。启动及内存由两个解压后的 onedir EXE 交替运行三轮，计时至应用工作区标题出现，未清除系统文件缓存。工作集汇总应用进程树，WebView2 进程之间可能共享内存页。

| 指标 | V1.5.0 正式 EXE 中位数（范围） | V2.0 候选 EXE 中位数（范围） |
| --- | ---: | ---: |
| 启动至就绪（ms） | 2398.82（2314.09–2504.62） | 2192.49（2159.58–2213.61） |
| 就绪工作集（MiB） | 227.91（227.88–228.26） | 610.03（608.49–617.86） |
| 就绪私有提交内存（MiB） | 1399.15（1398.88–1399.43） | 1619.07（1618.60–1626.14） |

下表使用相同的 100,000 × 20 CSV，SHA-256 为 `aefb2de922c8bd623e0150f35b49c2bae1c0783ab47a053428dae6a408479f26`。趋势与散点采用列 1 和列 4，散点有效配对数为 98,969。每端为单次测量。V1.5.0 业务操作来自正式源码归档的 Tk 基准。V2.0 使用解压 EXE，通过浏览器界面观察目标数据和图表完成。V2 导入计时包含自动填写原生文件选择器的时间，两端使用各自渲染和交互入口。完整的双 EXE 业务性能对照仍待补测。

| 指标（ms） | V1.5.0 正式源码 Tk | V2.0 候选 EXE |
| --- | ---: | ---: |
| 导入至表格可见 | 1266.66 | 1924.33 |
| 纵向跳转约 1,000 行 | 37.96 | 62.76 |
| 筛选列 1 ≥ 50,000 | 76.14 | 78.59 |
| 描述统计 | 377.87 | 146.24 |
| 两序列趋势 | 658.65 | 830.92 |
| 散点 | 615.62 | 318.78 |

### 发布包补测

用上述同一 CSV 和两份已核对 SHA-256 的发布 ZIP，计时均从提交原生文件选择器开始。V1.5.0 以标题切换至数据工作表为终点，V2 以首单元格可见为终点。两端为近似就绪信号，样本按版本顺序采集。结果暂未显示本样本中的 V2 导入退化，精确同终点对照仍待完成。

| 指标 | V1.5.0 正式 EXE | V2 候选 EXE |
| --- | --- | --- |
| 导入三轮（ms） | 4924.64 / 2273.57 / 3045.21 | 2058.73 / 2365.76 / 3795.86 |
| 导入中位数（ms） | 3045.21 | 2365.76 |
| 连续跳转滚动 30 步 | 待取得可核验的原生网格内容 | 总耗时 1370.90 / 1788.50 / 1740.80 ms，步间隔 P95 为 54.90 / 107.30 / 75.10 ms。每步到位计数为 30 / 24 / 0 |

V2 每步跨 200 行，计划间隔 40 ms，检查目标行首列文字。另一次探测为 30/30 到位、总耗时 1375.20 ms、P95 50.80 ms，最后一步读到第 6,003 行的值。既有双 EXE 启动、内存及导入数据继续有效。

### 连续滚动异常定位

在较早的 `WebPreview-9f0d275` WebView2 中追踪四轮各 30 步；本轮未改动分页与滚动路径，该证据继续适用于现行候选。目标第 6,003 行对应 ARIA 行号 6004，首列对应 ARIA 列号 2，返回分页按零基偏移切片。到位数为 7／12／11／19，未到位的 71 步中，19 步在采样时尚未发出覆盖目标的分页请求，52 步仍在等待桥接返回。没有读到错误数值。

117 个分页请求均返回正确行范围及列数，轮内无重复范围。同一时刻最多 2／2／3／2 个请求，末尾全部结束，四轮均显示第 6,003 行的值 6003。桥接往返中位数为 10.2–16.1 ms，最慢 268.2 ms。同范围单独调用 Python Workspace 的轮内中位数约 2.3 ms，最慢 8.27 ms。独立 Python 计时用于核查切片开销，桥接往返还包含包内线程调度和序列化。

旧指标把下一跳时的暂时空白作为未到位。高速连续跳转下确有短暂显示延迟，现有追踪指向请求发出时序和桥接长尾。当前证据未显示错行、重复加载、请求持续积压或 Python 切片瓶颈。修正基准脚本后，测试按实测行高定位，分别统计截止时未挂载与空白，并在 1.5 秒内确认最终值，任何非空错值均判失败。源码 Web 基准专项复测 29/30 步到位，1 步暂时空白，最终值正确。生产代码未变，沿用现行候选包。

### 人工双 EXE 性能验收

V1.5.0 正式 EXE 的后台自动化能打开菜单和对话框，Tk 自绘控件的操作及结果读取仍需可交互的 Windows 桌面。同机以本节同一 CSV 运行两个解压包，记录以下统一起止点。上表混合口径只作历史参考。

| 项目 | 人工操作与计时终点 |
| --- | --- |
| 连续滚动 | 同一窗口尺寸，等节奏滚动至同一目标行。记录过程中空白、最终目标值和停止后补齐耗时 |
| 筛选 | 提交列 1 ≥ 50,000，记录至首个匹配行可见 |
| 描述统计 | 提交列 1 的默认统计，记录至报告可见 |
| 趋势 | 提交列 1 和列 4 的样本序号趋势，记录至两曲线可见 |
| 散点 | 提交列 1 和列 4 的散点，记录至 98,969 个有效配对完成绘制 |

### 三维交互的实施代价

测量现有工作区同一张图在五次增量旋转后的 Agg 重绘和 PNG 编码。4 点图中位数 89.15 ms，98,969 个有效点的三维散点中位数 2134.84 ms（2018.45–2760.47 ms）。计时不含桥接、图像传输及浏览器显示。逐指针事件调用现有路径会争用工作区锁，大图无法及时更新。

用户可选择保留释放后重绘，或授权单独开发拖动预览。轻量预览仍需在浏览器维护降采样投影和视角状态，并只在释放时由 Python 生成完整图。若要求散点、网格曲面及 DOE 图同时连续旋转并保留着色、遮挡和标注，则需引入三维渲染层并验证两套输出的一致性。当前候选继续使用完整 Matplotlib 图。

## 待验收与差异

- 企业办公环境待验真实 PI Server、Defender、TsdEncrypt／DLP、普通用户权限、系统剪贴板及多图布局图片剪贴板。报告表的剪贴板文本构造已测。
- 三维视角在拖动结束后重绘，工程重开后显示保存的图形快照。该交互与 Tk 的拖动中连续旋转有差异，等待用户实用验收。
- 本轮已覆盖列出的交互、统计选项及 DOE 流程。原版所有参数组合和业务路径的逐项对等性尚待验收。当前没有经用户确认可保留的功能缺口。
