# MiniJMP V2.0 Web 候选验收

验收日期：2026-12-06。分支：`next/web-ui`。本记录不表示已发布 V2.0.0，也未合并 `main`。

## 当前结论

WebView2 桌面入口、统一 Python 工作区 API 和 stdio MCP Server 已达到 V2.0.0 候选验收范围。现有 MiniJMP 的分析与工作表入口已在 Web 提供对应操作，包括响应面多响应叠加等高线；少量原有 Matplotlib 图仍以静态快照展示。原 Tk 入口和 PandasTable 作为旧入口与静态交互兼容层继续保留。

| 验收项 | 证据 | 状态 |
| --- | --- | --- |
| 架构解耦 | `code/workspace_api.py` 为 GUI 无关的共享入口；Tk、Web 和 MCP 共用既有统计模块 | 已验证 |
| 数值一致性 | 既有 DOE、统计和工作区参考测试；修改过的自定义 DOE 流程有工程重开、分析与导出验证 | 已覆盖本次修改，未宣称全部算法重新核验 |
| MCP | `tests/test_mcp_stdio.py` 启动官方 SDK 客户端和真实 stdio 子进程 | 通过 |
| WebView2 | `tools/smoke_web_ui.py` 执行导入、工作表、分析、DOE 和导出流程 | 通过；系统剪贴板单独测试 |
| 前端构建 | `npm --prefix web-ui run build`，Vue 类型检查和 Vite 单文件离线构建 | 通过 |
| Windows 包 | `WebPreview-71ca5ee` 的归档校验、CRC、哈希、清单和 Web 窗口启动；高级导入、列公式、行操作、分组散点及 `--tk` 旧入口沿用 `6c409d7` 包内 EXE 实测 | 通过 |
| 企业部署 | Defender、TsdEncrypt/DLP、普通用户权限和真实 PI Server | 待目标办公电脑验证 |

## 回归基线

本次提交范围内运行：

```text
python -m pytest -q --disable-warnings <tests/test_*.py，每个文件独立进程>
233 files, 7,073 passed, 4 skipped, 0 failed
python -m pytest -q tests/test_workspace_api.py::test_workspace_overlay_contours_matches_core_and_plots tests/test_doe_overlay.py tests/test_mcp_stdio.py
8 passed
python -m pytest -q tests/test_workspace_api.py tests/test_web_project.py tests/test_web_hypothesis_analyses.py tests/test_web_quality_analyses.py tests/test_mcp_stdio.py
184 passed, 8 warnings
npm --prefix web-ui run build
vue-tsc and Vite build passed, 670 modules
```

全量单进程在约 76% 遇到 Tk 菜单创建时的 Windows 原生中断 `0x80000003`，未形成可用汇总。按测试文件隔离后 233 个进程全部成功退出，覆盖 7,073 个通过用例和 4 个平台相关跳过；隔离运行的警告来自既有 Matplotlib 图例、布局及 seaborn 弃用提示，未发现计算失败。

WebView2 冒烟以跳过系统剪贴板的方式完成。`71ca5ee` 最新完整流程窗口 1,207 ms 就绪，导入 100,000 × 20 示例到网格 1,132 ms，虚拟表格实际挂载 31 行，纵向滚动 27 ms，筛选 64 ms，描述统计报告 112 ms，两响应叠加等高线从执行到报告和图片可见 474 ms。就绪工作集 629 MiB，导入后 729 MiB。数据为单次本机记录，不作为企业现场承诺。

## 发布包

本地目录 `dist/MiniJMP-WebPreview-71ca5ee-Release/` 包含：

- `MiniJMP-WebPreview-71ca5ee-Windows-x64-portable.zip`，126,420,465 字节，SHA-256 `83F85E3628ED764ACEAF810BDD9AF1E472B593D60EFB74AB0E6258617E81449D`。
- `MiniJMP-WebPreview-71ca5ee-Source.zip`，18,382,312 字节，SHA-256 `59501D167A6D1A0AC6915E46D6126CCBDC6C3DC4673FA631B8F12D3B5C5DD75F`。
- SBOM、SHA-256 清单、运行文件清单及构建日志。

包对应提交 `71ca5ee`。运行归档含 2,280 个文件，源码归档含 1,191 个文件，SBOM 记录 419 个组件。独立校验器通过 CRC、EXE 条目散列、版本一致性、离线前端嵌入及 PI SDK 排除检查。新包已实际启动 Web 工作区和 `MiniJMP.exe --tk` 旧入口。高级文本导入参数页、32 行示例导入、列公式、插入行及 8 组分组散点来自前一个 `6c409d7` 包内 EXE 实测；本次两文件差异由更新后的源码入口 WebView2 冒烟覆盖。运行包需要系统 WebView2 Runtime，用户无需安装 Node.js 或 TypeScript。

运行包须完整解压到不超过 80 个字符的本地路径。短路径解压实测可约 3 秒进入工作区；约 109 个字符的临时路径会显示安装路径过长提示，这是现有入口保护。

## 已知限制

- 原有 Matplotlib 图仍以静态图像展示，三维旋转、图上选点和部分来源行回溯没有全部改为 Web 交互；这是候选阶段保留的图形差异。
- Tk 和 PandasTable 作为旧入口及静态 Matplotlib 交互兼容层保留，新 Web 与 `--tk` 入口仍可独立启动。
- 系统剪贴板、多图布局图片剪贴板、真实 PI Server、企业透明加密和普通用户权限安装流程仍需现场验证。
- 运行包解压路径受 80 字符入口限制，部署时应选择较短本地目录。
- 性能记录来自开发机单次测试。发布包内的完整业务流程与同等数据集的 Tk 对比仍需独立复核。
- 新分支未合并 `main`，未创建 V2.0.0 正式标签或对外发布。
