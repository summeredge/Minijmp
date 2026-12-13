# Windows 运行与发布可靠性审查

**当前结论：ITERATE。** 在 Windows x64 上复现了一个启动前故障和一个独立检查器的漏检。前者会让日志写入失败中止应用，后者不代表已有包损坏。没有本次新构建的 EXE，不能把源码试验、模拟冻结路径或 CI 脚本存在等同于发行验收。

基线：`main` / `origin/main` = `77e43d215f673e1a90b2cbecf147c1b2f1de0c96`。取该提交的独立副本，复用项目 Python 环境，临时重定向用户配置、缓存及临时路径。只用合成数据；未读取真实 PI 配置，未运行企业连接、重新安装依赖或构建发布包。测试总数和失败项见 [测试体系](test-quality-review.md)。

## 1. 覆盖矩阵

| 审查范围 | 已检查 | 已验证 | 发现或边界 | 未验证 |
|---|---|---|---|---|
| 启动与 WebView2 | BAT/VBS、Python 主入口、打包入口、首帧回调 | 日志失败、桥等待和恢复的隔离探针；下列源代码路径 | RT-01；桥永不就绪另列风险 | 全新终端缺少 WebView2 或 CLR 时的实际弹窗 |
| 冻结与依赖 | 入口、资源定位、PyInstaller 排除项、离线前端、包后校验 | 锁定环境、固定 reader 输入、依赖文件长度、禁用旧 GUI 的代表性工作流 | RT-02；实际 EXE 不能由该工作流代替 | 冻结 EXE、签名、离线净机、故障 DLL 现场加载 |
| 标题栏、任务栏与等待图 | 源码与冻结分支、ICO 资源、Win32 等待图 | ICO 历史资源字节一致、7 个尺寸，PNG 560×220 | 源码直接进入 WebView2，冻结入口另起原生等待窗 | 资源管理器缓存、固定快捷方式、实际任务栏及多屏 DPI |
| 用户路径、权限与日志 | 写日志、导航偏好、同目录临时文件、配置切换 | 路径分流、同名文件阻塞、模拟拒绝/失败后原件保留 | 不能从可写开发工作区推导办公终端权限 | 真实标准账户、受管目录、Defender、DLP/透明加密 |
| 异常退出、工程保存 | 关闭拦截、脏状态、临时归档、同步、原子替换 | 中文含空格目录保存重开，拒绝最后替换时旧文件完整 | 保护上次保存的原件不等于恢复未保存操作 | 突然断电、强制杀进程、网络盘、磁盘耗尽和底层文件系统故障 |

## 2. 已复现缺陷

### RT-01 · P2 · 日志不可写会阻断桌面入口

- **模块与位置**：`start_web.py:1367–1377`（`main`）、`code/application_log.py:10–15,35–50`（`application_log_path/configure_error_log`）、`packaging/windows_web_entrypoint.py:20–29`。
- **具体问题与触发**：创建日志目录和打开轮转文件在窗口启动的异常处理块之前，是硬前置条件。源码目录只读、已有同名普通文件挡住日志目录，或终端策略仅禁止写日志时均可能触发。
- **实际与预期**：日志路径异常会直接抛出，窗口创建次数为 0；外层启动错误提示不能恢复工作。预期非必要诊断记录失败时清晰告知无法落盘，但仍允许建立工作区。真实 GUI 初始化错误仍应传递给用户。
- **复现和证据**：在独立进程中仅以计数桩替换 `_run_window`，正常临时路径调 `main()` 一次，计数 1。将 `LOCALAPPDATA` 指向临时目录，模拟 `sys.frozen=True`，在 `MiniJMP/log` 创建普通文件后调 `main()`：实际 `FileExistsError [WinError 183]`，计数 0。另在正常临时目录对文件处理器的打开动作注入 `PermissionError(13)`，同样计数 0。前者用真实文件系统，后者是受控故障；不是生产终端权限实测。
- **范围与置信度**：两入口共用 `main`；只在日志不可用时发生，不推断正常配置下启动失败。有运行与源码证据，**高**。
- **最小修复与验证**：仅在安装日志处理器处捕获预期的 `OSError`，保留空处理器状态和一次可见提示，不能把真正的启动错误一并吞掉。分别验证目录冲突、拒写、正常轮转及其后真实启动异常的可见性。

### RT-02 · P3 · 独立 ZIP 校验无法区分空的关键 DLL 与可用文件

- **模块与位置**：`tools/verify_public_release.py:35–41,50–66,291–308,335–345`；`tests/test_public_release_verify.py:187–203,264–271`；对照 `PACKAGING.md:13`。
- **具体问题与触发**：当必需 DLL 在压缩前已经是 0 字节，并据此生成有效 ZIP、CRC 与摘要时，文件名仍满足校验。归档校验检查名称及 CRC，另外核对主 EXE 和 PIReader 摘要，但没有排除关键 DLL 的空载荷。
- **实际与预期**：以必需文件名集合构造内存 ZIP，令 `_internal/pythonnet/runtime/Python.Runtime.dll` 为空，其余为占位字节。17 个条目时 `testzip()` 返回 `None`，`archive_problems(..., 'runtime', web_preview=True)` 返回 `[]`；移除该 DLL 后 16 个条目时才报告缺失。应明确拒绝缺失或空的必需 DLL。
- **复现与证据边界**：使用 `RUNTIME_FILES + WEB_RUNTIME_FILES` 加单一顶层目录即可复现上述检查层。现有完整候选测试的正常夹具也为这些 DLL 写入空文本，PE 检查由桩替换。**未**声称用占位 ZIP 跑通实际 PE、SBOM、打包或启动；也未对任何真实包做破坏试验。
- **影响与置信度**：仅为独立校验盲点，**高**。正常脚本会做两次真实启动烟测，是有效的额外保护；CI 不带 `-SkipSmoke`。此项不能说明现有发布包损坏，也检测不到有效包在通过校验后、本地解压时才出现的截断。
- **最小修复与验证**：在持有 ZIP 句柄时，逐个检查四个必需 DLL 的 `ZipInfo.file_size > 0`，错误中给出相对路径。补“缺失、存在但空、存在且非空”三种夹具；保留原 CRC、SHA 和启动检查。非空也不保证位数、版本或完整性正确。

## 3. 运行链与受控实测

### 开发与冻结入口

- `README.md:49–77`、`win_start.bat:4–22`、`win_start_no_cmd_win.vbs:1–17`：依脚本目录解析项目解释器及前端产物；日常启动不安装依赖、不重新构建，前端源码变更需先构建。VBS 运行同一 BAT。旧 `start.py` 并非 V2 发行入口。
- `start_web.py:11–20,1380–1410`：检查 WinForms 渲染器为 `edgechromium`，原生边框，`http_server=False`。源码读取 `web-ui/dist/index.html`，设置 AppUserModelID 和 `icon/icon_big.ico`；冻结版用 `minijmp_web_assets.HTML`，由 EXE 提供图标。`git rev-parse HEAD:icon/icon_big.ico 6572719:icon/icon_big.ico` 两次均得 `217c10c7aded7fa12eaa12bb3cdcf2e095fc9de0`；Pillow 读到 16/24/32/48/64/128/256 像素。仅核对指定图标资源，不把旧版本作为功能基准。
- `packaging/windows_web_entrypoint.py:6–29`、`code/web_startup_splash.py:29–41,62–95`、`web-ui/src/App.vue:3599–3614`、`start_web.py:881–892`：冻结入口限制安装目录不超过 80 字符，先启用等待窗并选 Agg；Vue 取得目录并完成绘制后上报就绪或失败，Python 设置对应标题并收掉等待窗。外层异常有原生报错。构建端另检 80 字符根目录加内部路径的 240 字符预算（`tools/build_windows_release.ps1:520–525`）。
- **潜在风险，非已复现的桌面挂死**：`web-ui/src/bridge.ts:545–550` 在没有 API 时等待一次 `pywebviewready`，没有超时路径；若桥从未注入，Vue 也无法通过该桥关闭等待窗。用 Node 导入实际 TS、以 `EventTarget` 替代 window，在 500 ms 观察点仍 pending，延迟提供 API 并触发事件即正常返回。500 ms 只是观察点，不是产品超时标准。未发生真实 WebView2 注入失败，建议在受控终端做“桥未就绪”专项故障演练。

### 依赖、离线与打包

| 只读命令或检查 | 本次结果 |
|---|---|
| 项目 Python `-B tools/release_env.py` | 退出 0；CPython 3.11.9 x64、PyInstaller 6.22.3、pip check 通过；51 个版本与锁文件一致，哈希锁与版本锁一致。**警告**：现有安装缺少可验证的安装输入哈希证据，不能从版本相同推断安装来源已核验。 |
| `tools.release_metadata` 的 `release_titles()/check()` | V2.0、v2.0.0、2.0.0.0 标识一致。仅元数据；未校验/创建正式 Tag。 |
| 项目 Python `-B tools/verify_public_release.py --check-reader-input` | 退出 0。核了固定 PIReader 输入的 SHA、PE 版本、产品名和 32 位要求（检查器第 192–209、228–240 行），没有执行 reader。 |
| 项目环境 DLL 体积 | Python.Runtime.dll 451,584 B；Microsoft.Web.WebView2.Core.dll 649,800 B；Microsoft.Web.WebView2.WinForms.dll 39,016 B；x64 WebView2Loader.dll 161,864 B。是开发环境输入，不是新 EXE 实测。 |
| 离线前端与体积 | 隔离构建得到约 1.28 MB 单页，低于脚本内嵌前的 2²¹ 字节上限。未发现需远程加载的脚本/外链样式表。不能据此推出所有系统依赖在离线净机均齐全。 |

`tools/build_windows_release.ps1:236–288,645–654` 采用 onedir、无控制台、独立 `_internal`、内嵌前端、原生 BMP，排除 Tk、旧表格和其他 GUI 后端。普通构建与发布端需要预装环境或按锁文件安装；用户运行发行目录不应依赖开发用 Node/Python，仍要求 WebView2 Runtime。公开模式与依赖企业 PI SDK 的内部模式不同。文档 `docs/web-ui-migration.md:176–180` 与该分层相符。

**独立工作流探针**：在新 Python 进程以导入拦截器拒绝 Tk、TkAgg、旧表格、Plotly、tkwry、pythoncom、win32com 等排除项，设 Agg 后创建真实 `Desktop(None)` 和 Workspace。取得 176 个分析方法；导入中文、含空格目录中的临时 CSV，列为时间/A/B，四行依次为同日 00:02/1/8、00:01/故障/2、00:01/3/5、00:03/4/7。执行 `time_trend`，双 Y 轴，B 分配到 2，保留结果。得到 A=[空,3,1,4]、B=[2,5,8,7]，轴 A=1/B=2，PNG 的 Base64 为 75,644 字符。保存 54,358 字节的中文名工程，新 Workspace 重开返回原名、4 行 3 列。所列排除模块均未被请求加载。该例验证了代表性业务路径，不是对完整 PyInstaller 依赖闭包或真实渲染的证明。

正式构建会先后从 dist 和临时解压目录启动，`tools/smoke_launch.py:95–110,140–162` 匹配精确就绪标题而非仅检测进程；命中后终止其所属测试进程树。这不是一次执行分析、优雅退出或工程恢复验收。本轮没有执行正式包脚本、Actions 或发布。

### 配置、异常退出和原件保护

- `code/application_log.py:10–50`：源码日志在项目 `log/error.log`，冻结版在 `%LOCALAPPDATA%/MiniJMP/log/error.log`；1 MiB 轮转、3 份备份，带路径和常见凭据格式脱敏。与 `start_web.py:18–20,40–62` 的可选导航宽度设置、用户选择的工程文件分离。没有对任意错误文本的敏感字段做穷举保证。
- `code/pi_reader.py:50–57,234–263`、`start_web.py:1263–1314`：冻结根取 EXE 旁而非 `_internal`；显式配置 > 进程选择 > `PI_CONFIG` > 应用旁 `PIReader/config.txt`。替换进程路径后解析出的确是模拟安装根下的该文件。只读安装场景应选可写文件。现有 Windows 配置文件替换依赖 PowerShell（`code/pi_config.py:59–82`），策略禁止时不能承诺能保存。合成配置 Server=A，注入替换步骤拒绝后原值仍为 A，无残留临时文件；未操作真实企业策略。
- `start_web.py:73–119,157–170`：关窗锁忙则拒绝关闭，未保存时有保存/放弃/取消；保存异常不会在该分支确认关闭。`code/workspace_api.py:2259–2266`、`code/worksheet_io.py:627–653,744–757`：同目录写临时归档、检查、flush 和 fsync 后替换。实测将 X/Y=(1,10),(2,11) 保存，再把首个 Y 改为 99，仅对最终 `os.replace` 注入一次 PermissionError。保存抛错，旧文件 SHA-256 全值相同（前缀 `ad08d2c05f`），重新读取 Y=10，残留 `.tmp` 数 0。该结果不覆盖断电时的文件系统语义，也不是自动保存承诺。

**后续验收边界**：在获准构建的候选上，核对下载摘要、全新短路径解压后的关键 DLL、普通用户下的启动及读写、已安装运行时的离线启动、缺失依赖失败提示、任务栏图标、未保存关闭与工程恢复。企业 DLP/Defender、真实 PI SDK/PIPC 与服务器、代码签名仍需现场或专用环境，不纳入本轮通过项。
