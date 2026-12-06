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
- Tk 改动从真实入口核对回调、关闭和取消、反馈、状态及来源表。窗口截图按句柄捕获后目视确认。Matplotlib 鼠标序列见 [图窗操作测试](tests/test_capability_dialog.py)。
- 维护上游组件时保留适用署名与许可。PI 自研来源及固定二进制依据见 [发布溯源](docs/release/SOURCE-PROVENANCE.md)。
