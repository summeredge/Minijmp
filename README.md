# MiniJMP — 开源统计分析软件（二次开发版）

> 本仓库基于原作者 G.Du 发布的 [Minijmp](https://github.com/garrydu/Minijmp) 开源项目进行二次开发，并非原作者的官方发布版本。

![原项目主界面截图](docs/images/main.png)

MiniJMP 是使用 Python 开发的桌面统计分析软件，提供电子表格工作区、统计检验、回归分析、过程质量工具和数据可视化。原项目借鉴了 Minitab Express 与 JMP 的部分功能；本版本主要扩展高级统计、中文界面、绘图、工业 PI 数据导入及 Windows 使用体验。

**当前版本：V2.0.1；产品版本标识：** `v2.0.1`。本文根据本仓库 **2026 年 12 月**的源码整理；截图可能来自原项目，具体界面以当前版本为准。

V2.0.1 的 Windows x64 正式构建使用 WebView2 桌面工作区，内含 Vue 界面、PI 导入入口和离线帮助。源码和发布包均只保留 Web 工作区。迁移记录见 [Web UI 迁移](docs/web-ui-migration.md)。

## 原始项目、版权与许可证

- **原始项目：** [garrydu/Minijmp](https://github.com/garrydu/Minijmp)，作者 **G.Du**，保留原始署名 `Copyright (C) G.Du 2024-`。
- **工作表处理代码来源（不含上游 GUI）：** [PandasTable](https://github.com/dmnfarrell/pandastable) / DataExplore，作者 **Damien Farrell**，保留适用的上游版权与许可信息（程序“关于”页注明 `Copyright (C) Damien Farrell 2014-`）。
- **二次开发项目：** [summeredge/Minijmp](https://github.com/summeredge/Minijmp)。本仓库自 2026 年 10 月起对界面、统计模块、数据操作、绘图和工业数据接入进行修改；这些变更由本仓库维护者负责，不代表原作者为其结果背书。
- **许可协议：** 本项目延续 **GNU GPL v3** 开源许可，完整文本见 [LICENSE](LICENSE)。分发修改版时，应保留适用的原版权及第三方声明、标明修改，并遵守 GPL 对许可证及相应源代码提供的要求。

软件按“现状”提供，不提供任何明示或默示担保。Minitab、JMP 是各自权利人的产品或商标，本项目与其官方厂商无隶属关系。

## 功能概览

### 原项目核心功能

- 多工作表编辑、CSV/Excel 数据处理、变换与图表展示。
- 描述性统计、分布拟合、相关性、t/Z 检验、ANOVA、列联表与卡方检验。
- 线性和正交回归、量具 R&R、Cpk 及常用控制图。

### 本仓库新增与增强的主要功能

| 模块 | 已实现功能 |
| --- | --- |
| 中文界面与交互 | 中文菜单、可搜索的离线中文帮助/F1；常用分析和绘图的列选择记忆；右键表格与工作表操作增强。 |
| 高级回归 | OLS、WLS、二元 Logistic、非线性回归、变量筛选、诊断与预测；新增 Poisson、名义多分类 Logistic、有序 Logistic/Probit 和单/多响应 PLS。 |
| PCA | 主成分得分与载荷、解释方差、Hotelling T²、Q/SPE、变量贡献、模型保存与新样本投影。 |
| 时间序列 | ACF/PACF/CCF、趋势和季节分解、ADF/KPSS、ARIMA/SARIMA 建模与预测。 |
| 过程能力 | 正态及非正态能力分析、Box-Cox/Johnson 变换、正态/非正态 Sixpack。 |
| 高级 SPC | EWMA、CUSUM、Nelson 八规则、多变量 Hotelling T²；保留原有 I-MR、Xbar-R/S、NP/P/C/U 等控制图。 |
| 质量工具 | 帕累托图、运行图、因果（鱼骨）图、多变异图、属性一致性分析。 |
| 绘图 | “通用绘图器”和独立图形入口；扩展条形、区域、矩阵、等值线、三维散点/曲面、气泡、边际、ECDF、区间、概率图等。 |
| 工业数据 | 配合外部 PIReader（默认 AF SDK，失败回退 PI SDK），通过 Tag 或 Tag Mask 查询 PI 历史数据并导入当前工作表。 |
| 工程与分析历史 | 保存和恢复多工作表工程、DOE 状态、分析报告、结构化结果及 Matplotlib 图形；可按工作表查找、重开和导出历史结果。 |
| 多图布局 | 将不同工作表的已有 Matplotlib 图形快照排成网格，导出 PNG、PDF 或复制整页。布局可随工程保存，保留添加时的图形和实际源分辨率。含布局的工程使用 v3 格式，当前版本同时支持打开 v1/v2。 |
| 数据与部署 | 分块导入大型 CSV、恢复 Excel 高精度数值、保护导出文件；提供 Windows 64 位 PyInstaller `onedir` 构建方案及内嵌图标。 |

不同软件的算法选择、统计默认值及适用条件可能存在差异；以上功能不表示与 Minitab/JMP 的所有选项或数值逐项一致。部分统计方法具有近似性或特定前提，请阅读对应帮助。

## 安装与运行

### 从源码运行（推荐开发方式）

推荐使用 **Windows x64、CPython 3.11 和 Node.js 24**，与发布构建一致。下面的 SHA-256 锁定安装适用于 Windows x64 的 Python 3.11。原项目涉及 Linux/macOS，但该二次开发版尚未宣称完成跨平台等效验证。

Windows 首次使用可运行 `setup_env.bat` 安装锁定依赖并构建前端。之后双击 `win_start.bat` 启动 V2.0.1，或用 `win_start_no_cmd_win.vbs` 隐藏命令行。启动时不重装依赖、不重新构建；修改前端源码后请先运行 `npm --prefix web-ui run build`。

也可以在项目根目录打开 PowerShell 手动执行：

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe tools/release_env.py --install-locked
npm --prefix web-ui ci
npm --prefix web-ui run build
.\.venv\Scripts\python.exe start_web.py
~~~

已具备锁定依赖的 `.venv` 无需重复创建；构建前端使用 Node.js 24，运行桌面需要系统预装 Microsoft Edge WebView2 Runtime。兼容命令 `python start.py` 启动同一个 Web 工作区。本地 MCP Server 使用 `start_mcp.py`，配置见 [MCP 使用说明](docs/minijmp-mcp.md)。

### Windows 打包程序

仓库提供 [Windows 构建脚本](tools/build_windows_release.ps1)、[打包操作卡](PACKAGING.md) 和锁定依赖文件，采用 PyInstaller **`onedir` 目录模式**。这代表具备构建方案，并不保证每次源码修改都有经过验收的 EXE 发布包。公开正式包以 GitHub Releases 页面实际发布为准；未发布候选以提交短哈希区分。终端须预装 Microsoft Edge WebView2 Runtime，不必安装 Node.js 或 Python。先用随包 SHA256SUMS 核对，再完整解压压缩包，保留 `MiniJMP.exe`、`_internal` 和 `PIReader` 等依赖文件夹。

企业 Defender、TsdEncrypt/DLP 透明加密及其他安全策略可能影响启动或导出，需要在目标终端单独验证。

## PI 历史数据导入（可选）

使用 **文件 → 导入 PI 数据**。程序固定从应用根目录的 `PIReader/PIReader.exe` 查询数据；默认使用应用根目录的 `PIReader/config.txt`，另行选择的配置文件仅当前运行期间有效。成功查询会新建并选中 PI 数据工作表，原工作表保留。公开 Windows 包提供固定 reader 和空白配置模板；企业内部构建从源码编译 PIReader，并随包提供三个指定 PI SDK DLL。PIReader 默认优先使用 PI AF SDK（未写 `Sdk`、`Sdk=AF` 或 `Sdk=AUTO`），AF SDK 不可用或调用失败时自动回退到经典 PI SDK；导入界面的“取数引擎”下拉框可切换并保存 `Sdk=AF`/`Sdk=PI`，`Sdk=PI` 强制只使用 PI SDK。AF SDK 由目标机安装的 PI AF Client 提供，不随包分发。PI 数据导入功能须在已取得相应授权、安装并正确配置 PI AF Client（AF SDK）或 PI SDK/PIPC 运行环境，且具有 PI Server 访问权限的企业办公终端上使用。公开 Git、源码 ZIP 和公开 Windows 包均排除 OSIsoft/AVEVA SDK DLL。

详细操作、约束与错误处理见 [PI 数据导入文档](docs/PI-data-import.md)。普通统计功能不依赖 PI SDK 或 AF SDK。

## 帮助与技术文档

- [离线中文帮助](help/index.html)（在软件中按 F1 打开）
- [高级统计分析（回归、PCA、时间序列、SPC）](docs/advanced-statistics.md)
- [扩展回归模型与统计约定](docs/REGRESSION_EXTENSIONS.md)
- [完整过程能力分析](docs/capability-analysis.md)
- [质量工具扩展](docs/quality-tools-extension.md)
- [数据列预选与记忆](docs/column-selection-memory.md)
- [原项目在线文档](https://minijmp.readthedocs.io/)（可能未覆盖本二次开发版）

![原项目菜单截图（仅供参考）](docs/images/menu.gif)

## 开发工具与致谢

本软件使用 **Python** 与 Vue / WebView2，统计和数据处理使用 pandas、NumPy、SciPy、statsmodels、Matplotlib、Seaborn 等库。部分代码分析、功能实现、调试、测试和文档维护使用 **ChatGPT、Codex** 等 AI 辅助工具，所有修改由项目维护者审查、整合并决定是否采用。

感谢 **G.Du** 开源 Minijmp，以及 **Damien Farrell** 开源 PandasTable/DataExplore。原项目与第三方组件的版权归各自权利人所有。

---

**[GNU GPL v3 许可](LICENSE)** · **[原始项目](https://github.com/garrydu/Minijmp)** · **[当前二次开发仓库](https://github.com/summeredge/Minijmp)**
