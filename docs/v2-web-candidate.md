# MiniJMP V2.0 Web 候选验收

验收日期：2026-12-06。分支：`next/web-ui`。本记录不表示已发布 V2.0.0，也未合并 `main`。

## 当前结论

WebView2 桌面入口、统一 Python 工作区 API 和 stdio MCP Server 已可用于候选验收。原 Tk 入口和 PandasTable 运行依赖继续保留，供尚待逐项核对的旧功能使用。

| 验收项 | 证据 | 状态 |
| --- | --- | --- |
| 架构解耦 | `code/workspace_api.py` 为 GUI 无关的共享入口；Tk、Web 和 MCP 共用既有统计模块 | 已验证 |
| 数值一致性 | 既有 DOE、统计和工作区参考测试；修改过的自定义 DOE 流程有工程重开、分析与导出验证 | 已覆盖本次修改，未宣称全部算法重新核验 |
| MCP | `tests/test_mcp_stdio.py` 启动官方 SDK 客户端和真实 stdio 子进程 | 通过 |
| WebView2 | `tools/smoke_web_ui.py` 执行导入、工作表、分析、DOE 和导出流程 | 通过；系统剪贴板单独测试 |
| 前端构建 | `npm --prefix web-ui run build`，Vue 类型检查和 Vite 单文件离线构建 | 通过 |
| Windows 包 | `WebPreview-e3bafa0` 的归档校验、CRC、哈希、清单、Web 窗口启动、CSV 导入、描述统计及 `--tk` 旧入口启动 | 通过 |
| 企业部署 | Defender、TsdEncrypt/DLP、普通用户权限和真实 PI Server | 待目标办公电脑验证 |

## 回归基线

本次提交范围内运行：

```text
python -m pytest -q tests/test_workspace_api.py tests/test_mcp_stdio.py
152 passed, 8 warnings in 67.46s
python -m pytest -q tests/test_doe_custom_gui.py tests/test_doe_optimal_improvement.py tests/test_doe_augment.py
27 passed, 3 warnings in 10.22s
```

警告来自既有 Matplotlib 图例、布局及 seaborn 弃用提示，未发现计算失败。

WebView2 冒烟以跳过系统剪贴板的方式完成。最新默认流程窗口 2,499 ms 就绪，导入 100,000 行示例到网格 1,977 ms，纵向滚动 104 ms，筛选 175 ms，描述统计报告 280 ms。同一流程包含大数据的运行中，10 万行双序列趋势绘制 861 ms，25 万点散点绘制 628 ms。数据为单次本机记录，不作为企业现场承诺。

## 发布包

本地目录 `dist/MiniJMP-WebPreview-e3bafa0-Release/` 包含：

- `MiniJMP-WebPreview-e3bafa0-Windows-x64-portable.zip`，126,394,518 字节，SHA-256 `A22BF5F7C5D1FCF35655C8C69F1F5E6049C759935D9C310B127DE3F7A9B9600D`。
- `MiniJMP-WebPreview-e3bafa0-Source.zip`，18,358,512 字节，SHA-256 `B2D3B5926F7774089CF2F4B3493792519BC72EB472F404959F1A261203DD5795`。
- SBOM、SHA-256 清单、运行文件清单及构建日志。

包对应提交 `e3bafa0a030626624781d77e0f85476b505980c8`。归档含 2,280 个运行文件，校验器通过 CRC、EXE 条目散列、版本一致性、离线前端嵌入及 PI SDK 排除检查。包内 EXE 已实际启动并完成 103 × 14 CSV 导入和描述统计；独立执行 `MiniJMP.exe --tk` 后约 6 秒仍保持响应，并显示“未命名项目 — 工作表1 - Minijmp”。运行包需要系统 WebView2 Runtime，用户无需安装 Node.js 或 TypeScript。

运行包须完整解压到不超过 80 个字符的本地路径。短路径解压实测可约 3 秒进入工作区；约 109 个字符的临时路径会显示安装路径过长提示，这是现有入口保护。

## 已知限制

- 本记录是 V2.0.0 候选证据，未完成全部旧菜单与新界面的逐项人工对照，也未移除 Tk 和 PandasTable 依赖。
- 系统剪贴板、多图布局图片剪贴板、真实 PI Server、企业透明加密和普通用户权限安装流程仍需现场验证。
- 运行包解压路径受 80 字符入口限制，部署时应选择较短本地目录。
- 性能记录来自开发机单次测试。发布包内的完整业务流程与同等数据集的 Tk 对比仍需独立复核。
- 新分支未合并 `main`，未创建 V2.0.0 正式标签或对外发布。
