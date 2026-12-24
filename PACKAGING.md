# MiniJMP Windows 发布

唯一构建入口 `tools/build_windows_release.ps1`。版本由元数据统一声明：`packaging/windows/version_info.txt` 给出产品版本与文件版本，脚本中的 `$releaseVersion`/`$productVersion` 必须与之相同。保留Beta标签和历史构建，禁止覆盖已有目标。

## V2 公开发布与候选包

`.github/workflows/release.yml` 是 V2 公开发布入口。推送对应的 V2 版本 Tag 后，Actions 构建并校验 WebView2 包；只有发布开关启用且通过 `release` 环境规则，才会创建 GitHub Release。手动运行可指定已存在、位于 `main` 历史中的 V2 Tag，仅构建和验证。V1.x 由各历史 Tag 自己的源码和工作流定义。

- 触发后校验 Tag 格式、Tag 指向的提交已在 `origin/main`、与 `version_info.txt` 等版本标识一致，并且检出目录干净。
- CI 使用 `windows-2022`、CPython 3.11 x64、Node.js 24 和 SHA-256 锁定的 Python 发行文件。构建脚本用 npm lock 构建离线前端，PyInstaller 以 WebView2 入口构建；公开、候选、内部模式使用同一桌面壳及原生 Win32 启动等待图，不封装 Tkinter/Tcl/Tk。
- `-Public` 重新构建 MiniJMP 主程序，并复用通过固定输入校验的原版 PIReader。公开候选包通过 CRC/SHA256 复核后才可发布。
- 产物：`MiniJMP-<版本>-Windows-x64-portable.zip`、`MiniJMP-<版本>-Source.zip`、`SHA256SUMS-<版本>.txt`，以及 `SBOM.cdx.json`、`SBOM.csv`、`RUNTIME-CONTENTS.csv`、`BUILD-INFO.txt`、`SOURCE-CODE.txt` 和构建/测试记录。
- 独立校验检查版本/Commit、ZIP CRC 与 SHA-256、EXE 与包内外构建记录、WebView2 启动入口/内嵌前端/等待图、必要的 .NET 桥 DLL，以及 SBOM 和对应源码；PIReader 校验固定摘要、文件版本与 x86 架构。公开 ZIP 只含干净的 PI 模板，不得含 OSIsoft/AVEVA SDK DLL 或本机配置。

GitHub 托管 Windows Runner 重新构建 MiniJMP 主程序，直接复用 `packaging/windows/pireader/PIReader.exe`，无需安装 PI SDK、PI AF SDK、MSBuild 或 .NET Framework 4.8 开发引用。PIReader 当前独立版本为 `1.2.2.1`。构建按相邻 `manifest.json` 校验文件版本和 SHA256，并要求产品名为 `PIReader` 或 `MiniJMP PI Reader`、架构为 I386 / Required32Bit。缺少 EXE 或校验不符时中止构建。

只有 PIReader 自身功能变更时才重新编译、现场验证，并更新固定 EXE 和清单中的版本与 SHA256。MiniJMP 升级无需修改 PIReader 的 `AssemblyInfo.cs`。清单可选记录 `source_commit`、`source_sha256` 和 `field_validation`，按实际掌握的信息填写。公开分发权确认后，将固定 EXE 与清单一并纳入发布 Tag。PIReader 默认优先使用 PI AF SDK（未写 `Sdk`、`Sdk=AF` 或 `Sdk=AUTO`），AF SDK 不可用或调用失败时自动回退到经典 PI SDK；config.txt 设置 `Sdk=PI` 可强制只使用 PI SDK，导入界面“取数引擎”下拉框可切换并保存。目标电脑使用 PI 数据功能时须合法安装兼容的 PI AF Client（AF SDK，默认）或 PI SDK/PIPC（回退或强制 PI）。

公开运行目录为 `MiniJMP.exe`、`_internal/`、`PIReader/PIReader.exe`、`PIReader/config.txt`、`PIReader/tags.txt`。禁入文件包括 `OSIsoft.AFSDK.dll`、`OSIsoft.PISDK.dll`、`OSIsoft.PISDKCommon.dll`、`OSIsoft.PITimeServer.dll` 等 OSIsoft/AVEVA SDK 组件。默认配置始终为程序根目录下的 `PIReader/config.txt`，不选择根目录或当前工作目录的 config.txt；手动选择的其他配置仅在本次运行期间生效，重启后回到默认文件，路径不写入注册表或用户设置文件；`PI_CONFIG` 可预置当前运行的配置路径。模板仅在新构建目录中生成，不覆盖安装目录的用户配置。

主程序均为 WebView2；公开版与企业内部版的区别：

| 项目 | 公开候选包（GitHub Actions） | 企业内部构建（本机） |
| --- | --- | --- |
| PIReader / PI SDK / AF SDK | 复用固定 PIReader；排除所有 OSIsoft/AVEVA SDK DLL | 从源码构建 PIReader 并随包三个 PI SDK DLL；默认 AF SDK 优先并失败回退 PI SDK，`Sdk=PI` 可强制 PI SDK；AF SDK 由目标机 PI AF Client 提供，不随包分发 |
| 代码签名 | 不签名 | `-InternalReview` 不签名；正式模式要求双 EXE 可信签名 |
| 等待与复核 | 无沉降等待，单次 CRC/SHA256 复核 | 120 秒沉降 + 写入后 90 秒复核 |
| 产物位置 | Actions Artifacts；正式发布由独立作业执行 | `dist/` 审核包及 `--finalize` 发布材料 |

## 标准发布流程

1. 更新 MiniJMP 版本信息（`version_info.txt`、脚本中的 `$releaseVersion`/`$productVersion`、关于窗口、README、CHANGES、USAGE），检查发布条件并提交。
2. 确认相同提交已在 `origin/main`，并通过候选检查；获准后才推送对应的 annotated Tag（如 `v2.0.0`）。
3. GitHub Actions 校验 Tag 与版本，构建并上传 Artifacts。开启发布时，独立发布任务复核下载的摘要，再创建 GitHub Release。

仅当仓库变量 `MINIJMP_ENABLE_PUBLISH=true` 时，Tag 推送才进入受 `release` 环境规则约束的发布任务。需要暂停自动发布时，将变量设为 `false`，Tag 推送仍会生成候选包。构建任务使用 `contents: read`，发布任务单独使用 `contents: write`，只发布本次验证通过的资产。已有 Release 受保护，重复发布会失败。

构建失败时在 Actions 运行页面按步骤查看日志：`Check the tag…` 报告 Tag/版本/Commit 问题，`Run the … tests` 报告测试失败，`Build the public candidate` 的 PyInstaller 输出同时作为 artifact 上传，`Verify the candidate…` 列出包内容或校验不一致的具体项。

## 前置检查与冻结

使用 Windows x64 CPython 3.11、Node.js 24 和项目专用 `.venv\Scripts\python.exe`；PyInstaller 版本由锁文件固定。启动冒烟还需要系统安装 Microsoft Edge WebView2 Runtime。

```powershell
& .venv/Scripts/python.exe tools/release_env.py --install-locked
& .venv/Scripts/python.exe tools/release_env.py
& .venv/Scripts/python.exe tools/release_metadata.py
powershell -NoProfile -ExecutionPolicy Bypass -File tools/check_windows_release_ready.ps1 -CertificateThumbprint '<证书指纹>'
```

`requirements-py311.lock` 与 `requirements-py311-hashed.lock` 同时固定 Web 依赖及传递依赖的版本和官方 PyPI 发行文件的 SHA-256。除仅发布源码包的 `matplotlib-venn` 与 `proxy-tools` 外均使用 wheel；两份源码包经 SHA-256 验证后使用同一锁中的 setuptools 构建，不让 pip 拉取未锁定的构建工具。

创建 wheelhouse 并由 pip 原生校验下载哈希：

```powershell
& .venv/Scripts/python.exe tools/release_env.py --download-wheelhouse dist/release-wheelhouse
```

需要离线安装时，从该 wheelhouse 重装锁定发行文件：

```powershell
& .venv/Scripts/python.exe tools/release_env.py --install-wheelhouse dist/release-wheelhouse
```

在线和离线安装均在专用环境记录 pip 安装报告；预检核对报告中的包名、版本和输入 SHA-256。源码包记录的是原始源码包摘要，不是本机构建出来的 wheel 摘要。无报告时，版本匹配不能证明原安装文件已经过哈希验证。

公开构建需要干净的 Git 工作区，HEAD 等于产品 Tag 指向的提交并已位于 `origin/main` 历史。内部构建的 Git 工作区须为干净 `main`，且 `origin/main` 为 HEAD 祖先。对应源码 ZIP 不带 Git 数据或固定的 PIReader.exe；可依 `SOURCE-BUNDLE-INFO.txt`、双锁和 npm lock 复现程序基础构建，PIReader 本身须另备合法的构建依赖。无 Git 的源码重建不能作为公开候选或正式审核记录。

正式发布前，使用 `-UnreleasedCandidate` 从干净的 `main` 构建本地候选包。该模式保留 `version_info.txt` 的产品版本，不创建或移动标签；运行包、源码包及审核目录在版本名后附加构建提交的短 SHA，`BUILD-INFO.txt` 和 SBOM 将候选标记为未发布。该包用于本地验收，不是已批准的正式发行包。

## 构建与产物

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_windows_release.ps1 -CertificateThumbprint '<证书指纹>'
```

`-CertificateThumbprint` 指定用于签名的代码签名证书，也可通过 `MINIJMP_SIGNING_THUMBPRINT` 环境变量提供；`-CertificateStore` 可选 `CurrentUser` 或 `LocalMachine`，默认 `CurrentUser`。`-PiSdkDirectory` 指定三个合法 PI SDK 编译引用的目录，默认项目 `PIReader` 目录（`OSIsoft.PISDK.dll`、`OSIsoft.PISDKCommon.dll`、`OSIsoft.PITimeServer.dll`）。`-AfSdkDirectory` 指定包含合法 `OSIsoft.AFSDK.dll` 的目录，默认 `C:\Program Files (x86)\PIPC\AF\PublicAssemblies\4.0`。PIReader 直接由 .NET Framework 4.8 自带的 `csc.exe` 编译，同时引用 PI SDK 与 AF SDK 程序集，不需要 MSBuild 或额外参考程序集包。`-SignToolPath` 可选，用于指定 `signtool.exe` 路径。

内部送审使用 `-InternalReview`，可在没有企业证书时跳过签名；正式模式保持双 EXE 可信验签要求。不要使用测试自签名冒充企业签名。

本地未发布候选沿用同一 WebView2 构建入口，不附带旧 Tk 试验绘图组件：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_windows_release.ps1 -UnreleasedCandidate
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/check_windows_release_ready.ps1 -InternalReview -PiSdkDirectory '<PI SDK目录>' -AfSdkDirectory '<AF SDK目录>'
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_windows_release.ps1 -InternalReview -PiSdkDirectory '<PI SDK目录>' -AfSdkDirectory '<AF SDK目录>'
```

代码签名状态：暂未实施，企业审批及替代控制说明由申请人另行提供。内部送审技术构建成功不代表批准部署，其他完整性、版本、DLP 和启动检查仍执行。

## PI组件与许可证边界

PIReader/ 源码由 MiniJMP 项目自研，按项目 GPL-3.0-or-later 许可。公开包的 BUILD-INFO 和 SBOM 标明复用来源，记录实际文件版本和 SHA256。源码包保留原始版权、项目源码和固定输入记录，排除 EXE、SDK DLL、本机配置和缓存。

三个 OSIsoft/AVEVA PI SDK DLL 及 AF SDK DLL 仍是专有第三方组件，不属于 MiniJMP 自研代码或 GPL 许可，其再分发授权仍未确认。内部构建使用 `-PiSdkDirectory` 指定的三个 PI SDK DLL 作为编译引用并复制到运行目录 `PIReader/`，同时使用 `-AfSdkDirectory` 指定的 `OSIsoft.AFSDK.dll` 作为编译引用；AF SDK 不随包分发，运行时由目标机安装的 PI AF Client 提供。PIReader 默认优先使用 AF SDK，失败时自动回退 PI SDK；`Sdk=PI` 强制 PI SDK。公开模式不复制任何 OSIsoft/AVEVA SDK DLL，也不自动安装或注册这些组件；目标机须自行具备合法的 PI AF Client（AF SDK，默认）或 PI SDK/PIPC（回退或强制 PI）运行环境。

SOURCE-PROVENANCE 记录源码来源。维护者确认 PI-Data-Viewer 适配器、PIReader C# 程序及编译产物均为自研，纳入 MiniJMP GPL v3。公开包继续复用固定 PIReader.exe。Hoeffding D 的独立实现和 Hmisc 移植依据见来源清单。SBOM记录实际依赖、二进制、未知版本/许可与排除组件，不以requirements清单代替实际打包核对。

## 对应源码的输入边界

工作树只按 Git 索引列出文件名，复制当前工作树内容；未跟踪文件、忽略的探针输出、整个 `Out/`、本机配置、SDK DLL 和两份未获确认再分发许可的第三方 PDF 不进入公开源码包。新增正式文件应经正常评审纳入版本控制。README 中英文版、Git 属性、Read the Docs 配置、测试夹具和上游许可随源分发；运行包的 11 个示例由构建脚本单独列出。保留源工程中的原始示例不表示 Web 入口允许打开旧 pickle。

从无 Git 的解压源码重建时，按原始 `SOURCE-MANIFEST.txt` 选择并验证源码摘要；缺失清单、列出的源码缺失、摘要不符、非规范或重复路径均拒绝。需先确认下载来源和包摘要，清单本身不能证明作者身份。重建生成的说明文件按当前构建重新生成，不把目录中额外的文件当成源码。

## 一致性与冒烟

工具复用make_zip的DLP文件头扫描、CRC、全文件hash与EXE条目hash比较。ZIP落盘后等待120秒沉降，间隔读取一致才写hash，之后再等待90秒复核；不调整Defender/DLP策略。构建目录与新解压目录分别启动冒烟，90 秒内要看到“MiniJMP · 工作区”；启动等待窗口不算成功。工具写SHA256SUMS时不计算其自身，BUILD-INFO不自包含其自身摘要。

```powershell
& .venv/Scripts/python.exe tools/make_zip.py inspect dist/MiniJMP-V<版本>-Release/MiniJMP-V<版本>-Windows-x64.zip --entry MiniJMP-V<版本>/MiniJMP.exe
& .venv/Scripts/python.exe tools/smoke_launch.py dist/MiniJMP-V<版本>/MiniJMP.exe 90 --ready-title 'MiniJMP · 工作区'
```

**源码工作区的人工验收**（在 Windows 上先构建前端）：运行 `python tools/smoke_web_ui.py [--output 结果目录]`；旧的 `tools/verify_ux_behavior.py` 入口调用同一检查。默认结果放入系统临时目录；显式输出目录不能已有同名报告，所有测试工作表、日志和浏览器数据使用临时路径。正常结束才写 `behavior.json`，业务断言失败返回非零。可加 `--large-scatter`（25 万点）、`--large-trend`（10 万行）或 `--screenshot 新文件.png`。不读写用户剪贴板；旧 `--skip-system-clipboard` 不再需要且不是有效参数。真实出包的启动检查仍用上面的 `smoke_launch.py`。

| 原探针场景 | 保留的核对方式 |
|---|---|
| 打开工程、跨工作表、键盘编辑/撤销、保存重开、来源与回读 | 统一探针：真实 WebView2 菜单和可见单元格，交叉核对 JS 桥与保存后的结果 |
| 散点图、趋势、大数据可视化、画面截取 | 统一探针：ECharts 完成渲染；大数据及截图为显式选项 |
| 数值约束或操作失败 | 统一探针：相反的上下限必须得到错误且可取消；探针线程的异常使进程返回非零 |
| 工程、表操作、导入导出、公式、结果与图形的数据契约 | `tests/test_workspace_api.py`、`test_web_project.py`、`test_worksheet_formulas.py`、`test_web_result_gallery.py`、`test_web_line_axes.py`；统计/DOE 另有专题测试。这些不等于对每个菜单、原生剪贴板、主题或性能指标的实际桌面验收。 |

对应源码保留GPL、原始署名、构建说明；SOURCE-MANIFEST记录源码包逐项摘要。检查SOURCE-BUNDLE-INFO的Commit与BUILD-INFO及annotated tag一致。审核材料中的Commit/hash由release_metadata.py --finalize从冻结源码及实际ZIP填写。

企业目标机Defender/DLP、普通权限、离线帮助实屏和PI连接仍待现场验收；本机启动冒烟不能替代这些验收。不启动额外统计回归或Minitab对标。


V1.2 导入资源与路径要求

- 文件不超过 256 MiB；单表不超过 200 万行、16384 列，各表总计不超过 1000 万单元格。多表文件最多 256 张表；ZIP 容器最多 4096 项、解压后总计 512 MiB；工程 manifest 最大 16 MiB。解析后的表格数据总内存上限 1 GiB。这些上限不是全部进程内存承诺；导入有额外解析开销。超限请按行/表拆分，不会替换当前工作表。
- 完整解压到不超过 80 个字符的本地受控运行目录，例如 C:\Apps\MiniJMP-V1.2；构建仓库路径同样不超过 80 个字符。程序会提示过长的运行目录。正式运行包检查各文件路径与 80 字符安装目录的合计不超过 240 字符；不依赖系统长路径开关，解压前由 IT 确认目标路径。
- 安装目录须由 IT 设置为普通用户只读，禁止从下载目录或多人可写共享盘运行。PIReader 固定路径并不防止文件被替换；部署方须在首次运行及更新前核验全包 SHA256SUMS，并使用 EDR 持续监控 EXE/DLL/PYD 的基线完整性。启动前的完整性替代控制须由 IT 审批及留存证据，当前应用没有签名/哈希自校验。

增量 CSV、Excel XML 预检及 Parquet 批次解析设 60 秒协作式时间预算；在下一记录/批次检查并拒绝。底层 pandas、xlrd、Arrow 的单次调用无法在同步入口中强制中断，不保证严格的 60 秒进程级超时；文件/展开尺寸和批次资源限制用于减少大文件阻塞。

## WebView2 桌面构建与运行

普通分支推送不自动打包，仓库检查仍按原有路径规则运行。需要 Windows 测试包时，在 GitHub Actions 中选择 **MiniJMP V2.0 Windows candidate → Run workflow**，分支选 `main`。`.github/workflows/build-v2-release-candidate.yml` 仅手动触发，使用 `-UnreleasedCandidate` 构建触发时的确切提交，产物名带短提交号；不创建 Tag 或 GitHub Release。正式构建使用 `-Public`，文件名只带版本号。

启动时显示旧版等待图片，由原生 Win32 窗口承载；WebView2 首屏就绪后关闭。系统预装 Microsoft Edge WebView2 Runtime；前端随 PyInstaller 封装，最终用户无需 Node.js 或 Python。MCP 服务从对应源码启动，客户端配置见 [本地 MCP 文档](docs/minijmp-mcp.md)。

`proxy-tools==0.1.0` 的 PyPI 源码包未包含许可证文本。其源码头部引用 BSD，PyPI 元数据声明 MIT。V2 包随附上游固定提交中的完整版权与 BSD 声明，并在 SBOM 保留这一差异。[上游许可证](https://github.com/jtushman/proxy_tools/blob/db43f1e35d4f90a65c5a4d56d9e9af88212ec6e6/LICENSE.txt)

pywebview 随附的 WebView2 Core、WinForms 和各架构 Loader DLL 与 Microsoft WebView2 SDK 1.0.3856.49 的 NuGet 文件逐个比对 SHA-256 一致。V2 包附 SDK 的 BSD 许可和 NOTICE；WebView2 Runtime 使用目标系统的安装副本。[SDK 发行包](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49) [Microsoft 部署说明](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution)
