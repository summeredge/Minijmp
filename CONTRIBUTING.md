# MiniJMP 贡献说明

Windows 使用已确认可用的项目 Python。以下示例从仓库根目录运行，测试记录用 UTF-8。

```powershell
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:PYTHONIOENCODING = 'utf-8'
& $python -c "import sys; print(sys.executable); print(sys.version)"
& $python tools/build_help_index.py  # 修改离线帮助后重建索引
```

菜单、帮助和生产报告清单的可执行检查及测试入口见 [CI](.github/workflows/repository-checks.yml)。新增报告生产位置时复核对应的 [G12 清单](tests/fixtures/g12_table_inventory.json)。

- 数据和工程改动保留列顺序、名称、标识符精度、缺失值、时间索引与格式语义。批量新增工作表时复用整工程容量限制，验证累计超限、限额内生成和保存重开。筛选表按完整数据计入。[时序测试](tests/test_industrial_time.py)
- Web 界面改动从实际入口核对菜单回调、取消、反馈、状态及来源工作表。桌面入口与工作区边界分别见 [启动测试](tests/test_startup.py) 和 [工作区测试](tests/test_workspace_api.py)。
- WebView2 改动用 `start_web.py` 加载最终 `web-ui/dist` 后验收。深菜单核对展开后的实际 `top`/`bottom` 与视口边界；留档截图使用 WebView2/CDP 页面截图，CUA 展示图的缩放比例不等同于窗口坐标。
- 维护上游组件时保留适用署名与许可。PI 自研来源及固定二进制依据见 [发布溯源](docs/release/SOURCE-PROVENANCE.md)。
