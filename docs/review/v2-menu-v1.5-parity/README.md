# V1.5.0 菜单与 PI 导入对照

> 阶段记录：原命令与通过数只适用于文中验收版本，不是当前 Web 版复跑步骤。退役 Tk 测试可在迁移前提交 60dbc2f 查阅；现行入口和未覆盖项见[历史证据与现行复验](../../repository-evidence.md)。

对照日期为 2026-12-07。V1.5.0 基准为 `6572719`；V2.0 截图来自当前 `next/web-ui` 构建后的实际 WebView2 窗口。

WebView2 验收从 `start_web.py` 和最终 `web-ui/dist` 启动。深菜单核对展开后的实际 `top`/`bottom` 与视口边界；留档截图使用 WebView2/CDP 页面截图。CUA 展示图只用于交互观察，其缩放比例不等同于窗口坐标。

## 对照图

- [文件菜单对照](menu-comparison.png)
- [PI 数据导入对照](pi-import-comparison.png)
- [V2.0 文件菜单](v2-file-menu.png)
- [V2.0 PI 数据导入](v2-pi-import.png)

## 菜单验收

- 顶级菜单为文件、编辑、视图、工作表、数据、计算、统计、质量、图形、帮助，分组与顺序按 V1.5.0 保留；V2.0 功能进入现有统计、DOE、质量和图形分组。
- 实际 WebView2 验证一级菜单互斥、悬停切换、父菜单保留、同级子菜单互斥、外部点击与 Esc 关闭。悬停展开子菜单后再次点击父项会继续保持展开。
- 编辑菜单快捷键只显示一次。统计 → 试验设计（DOE）→ 设计分析的第三级菜单实测边界为 `top=153`、`bottom=757`，视口高度为 `761`。

## PI 导入验收

- 使用现有 PIReader 桥接接口和 WebView2 测试替身，验证搜索、勾选、批量添加、配置切换、服务器保存与取消流程。
- 挂起查询返回前点击取消或按 Esc，关闭对话框并丢弃结果；随后完成测试替身查询，工作区仍为 0 个工作表。
- 切换配置文件后旧 Tag 结果与勾选被清空；保存不同的 PI Server 后旧结果被清空；重新打开对话框恢复默认时间范围、采样间隔和空查询状态。
- 查询期间禁用配置路径、浏览、服务器、用户、密码、保存、搜索和导入，取消按钮保持可用；密码不回传浏览器，留空保存沿用原密码。真实 PI Server 留待企业现场验收。

## 验证记录

- `npm run build`：Vue 类型检查及 Vite 构建通过，674 modules。
- `python -m pytest -q tests/test_pi_import.py tests/test_pi_reader.py tests/test_web_project.py tests/test_menu_localization.py`：207 passed。
