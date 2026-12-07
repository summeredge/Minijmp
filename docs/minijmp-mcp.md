# MiniJMP 本地 MCP

从候选版本对应的源码归档使用项目 Python 运行 `start_mcp.py`。stdio 服务使用统一工作区 API，应用窗口、WebView2 Runtime 和旧 Tk GUI 均无需启动。

- 两水平 DOE 的 `doe_two_level` 可用 `plot_kind="因子立方体图"`、`cube_axes="A;B;C"`、`cube_high="D"`、`cube_fitted=true` 计算固定切片的拟合均值。用 `export_analysis_chart` 输出 PNG 或 PDF。
- 用 `analyze(remember=true)` 保存报告，取返回的 `result_index` 和 `report` 中目标表的零基段落位置。随后用 `export_result_table` 导出该表的 CSV／XLSX／PNG，或用 `result_table_to_dataset` 将全部行写入新工作表。
- `export_time_processing` 使用与 `process_time_dataset` 相同的重采样和滤波参数，直接写入本地 CSV／XLSX。

在开发机器使用项目的 Python 3.11 环境，从项目根目录安装项目依赖和 `requirements-mcp.txt` 中的官方 SDK。

```powershell
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
uv pip install --python $python -r requirements-mcp.txt
& $python start_mcp.py
```

客户端可按以下 JSON 配置启动进程。若换了安装位置，请更新两个绝对路径。

```json
{
  "mcpServers": {
    "minijmp": {
      "command": "C:\\Users\\shaoy\\Documents\\Minijmp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\shaoy\\Documents\\Minijmp\\start_mcp.py"]
    }
  }
}
```

一个 stdio 进程持有一个独立工作区。桌面和 MCP 可以通过保存后的 `.dexpl` 文件交换数据。打开工程会替换 MCP 内存中的当前工作区。工作区数据可以保存在本机文件，进程退出时内存状态即结束。

1. 用 `import_dataset` 或 `open_project` 准备工作表。
2. 用 `list_datasets`、`dataset_schema`、`dataset_page` 确定名称、列索引和数据。
3. 用 `list_analyses` 获取分析方法和参数，再用 `analyze` 执行。列索引从零开始。参数使用 `parameters` 对象，回归列顺序为 X、Y。
4. 用 `export_report` 导出完整 TXT 或单表 XLSX，用 `export_scatter` 导出 PNG 或 PDF，用 `save_project` 保存工程。散点导出可选 `group_column`，并在 `parameters` 中设置轴名、范围、参考线、网格和图例。

`new_dataset` 创建空白工作表。`subset_dataset` 按行号或条件生成子集，`split_dataset` 按一列或多列分类值拆分工作表。`merge_datasets` 按输出列和可选匹配键合并两张工作表，保留同名输出列后缀规则。`copy_dataset` 复制会话内工作表及工程元数据，`remove_dataset` 只移除当前会话中的工作表，不删除源文件。

`define_formula` 按列索引和表达式创建公式列，或覆盖所选列；`link=true` 保留关联，`false` 只写入一次计算结果。`list_formulas` 返回自动计算状态及每列的待更新、错误和来源；`set_formula_auto`、`recalculate_formulas` 和 `delete_formula` 分别切换自动计算、立即重算和解除关联。

`insert_rows` 在零基行号前插入空行，`duplicate=true` 时复制该行。`delete_rows` 删除指定行，`append_column` 追加空白列。这些操作可合并到当前工作表并用 `edit_history` 撤销。

`create_two_level_design` 可生成试验工作表。传入含 `factor_id`、`name`、`low`、`high` 的连续因子对象列表及响应名称。部分因子可传入如 `["D=ABC"]` 的生成元。用 `dataset_schema` 获取响应列位置，由 `edit_cell` 填入响应，再用 `doe_two_level` 运行分析；`export_analysis_chart` 可导出残差图。

工业时序数据可先用 `inspect_time_column` 检查采样间隔和缺口。再用 `process_time_dataset` 指定重采样间隔和逐列滤波，返回新工作表名与处理摘要。空重采样间隔仅执行时间整理和指定滤波。滤波列参数按方法使用 `window`、`tau` 或 `alpha`，列索引从零开始。

响应面二元试验可通过 `predict_doe_binary_probability` 计算事件概率及 Wald 区间。打开含响应面设计的工程，指定事件数和试验数列索引，并在 `settings` 中按因子 ID 提供全部实际设置，例如 `{"A": 0.25, "B": 0, "C": 0}`。置信水平使用 0 到 1 之间的比例，`side` 可取 `two_sided`、`lower` 或 `upper`。

`optimize_doe_binary_response` 可在同一设计上优化概率或满意度。传入目标 `maximize`、`minimize` 或 `target` 和目标概率。最大化需要概率下限，最小化需要概率上限，目标值需要上下限。可按因子 ID 设置允许范围、起点或分类水平。

`create_rsm_design` 支持中心复合与 Box–Behnken 设计。`preview: true` 返回运行数、点类型、前 12 行和超出低高水平的轴点。实际创建时返回新增工作表名称。

`preview_split_plot_design` 和 `create_split_plot_design` 使用带 `randomization_role` 的因子配置。用 `hard_to_change` 指定整区因子，用 `easy_to_change` 指定子区因子。创建后可用 `doe_split_plot` 计算两层误差及方差分析。

`design_modification_options` 返回工作表允许的设计修改操作。`modify_doe_design` 可重排显示、重新随机化、按标准序重编号或增加完整重复。对裂区使用 `replicate` 增加完整区组。传入 `preview: true` 可先对照修改前后的运行数、区组数和运行序。

`list_taguchi_arrays` 列出每个田口正交表的官方列号和水平数。用 `create_taguchi_design` 分配控制、噪声及信号因子。动态设计须有一个升序数值信号因子，控制和噪声因子须指定各自正交表的官方列号。

`predict_doe_continuous_response` 使用响应列索引与全部因子实际值预测连续响应。返回点预测、均值 CI 和单次观测 PI。将 `confidence` 设为空可只计算点预测。

`optimize_doe_continuous_response` 使用响应工作表列名作为 `objectives` 的键。每个目标需要 `mode`、`low`、`high`、`target`、`power_low`、`power_high` 和 `weight`。最大化或最小化时传入空的 `target`。因子约束使用实际单位，分类因子可指定一个水平。

`analyze` 的 `doe_overlay_contours` 方法用于中心复合或 Box–Behnken 设计的响应面叠加等高线。`main_factor` 和 `interaction_factor` 指定两个连续因子，`ranges` 使用 JSON 对象给出至少两个响应的可接受下限和上限，`fixed` 和 `categories` 分别给出其余连续因子编码值与分类水平。结果包含可行网格占比、各响应范围内占比和静态 PNG，供 Web 与 MCP 共用。

用 `export_analysis_chart` 导出连续优化等高线时，`method` 取 `doe_continuous_rsm_optimization`，`columns` 为空数组。在 `parameters` 中提供 JSON 字符串形式的 `objectives` 和可选的 `constraints`。可通过 `plot_response` 指定响应列名，并用 `main_factor`、`interaction_factor` 指定坐标轴的连续因子 ID。

`calculate_worksheet` 支持逆堆叠（`unstack`）、按列抽样（`sample`）、生成随机数据（`random`）与概率分布（`probability`）。新工作表保留在当前 MCP 会话中。概率值可写入当前工作表的新列。`split_column`、`stack_columns` 与 `promote_headers` 在原表执行拆分列、堆叠列与首行提升。`convert_headers` 批量转换列名。`sort_all` 与 `sort_selected` 用 `keys` 和 `ascending` 设置至多三级排序，`sort_selected` 另用 `columns` 选择要重排的列。

`reshape_dataset` 支持 `counts`、`aggregate`、`crosstab`、`pivot` 和 `melt`。结果存入新工作表，返回名称供分页、导出或分析。行分组和列分组用 `rows`、`columns`，汇总输入用 `values` 和 `functions`。

`combine_datasets` 支持按键合并和纵向拼接，可设置左右后缀、连接方式、索引重建和重复索引检查。启用 `replace_left` 可替换左表并撤销。

`transform_worksheet` 支持按选区或整表数值变换、列间逐行计算、滚动与扩展窗口及移位。使用 `edit_history` 撤销或重做工作表修改。

`worksheet_info` 显示数据类型与内存用量，`worksheet_text` 预览格式化文本，`export_worksheet_text` 将原表或选区完整导出到本机 TXT。

`export_sheet_reports` 汇总当前工作表的已保存报告到 TXT，`export_project_graphs` 将工程中已保存的图形快照输出为多页 PDF。导出均使用本机路径。

`analyze` 的 `attribute_agreement` 方法按顺序接收样本、评价员和评价结果列。可在 `parameters` 中指定零起始列索引 `trial_column` 与 `standard_column`、置信水平百分数 `confidence`，或选择 `scale: "有序"` 并在 `order` 中提供逗号分隔的完整类别顺序。省略试次列时按样本和评价员的原始行序推断。

`analyze` 的 `doe_variability` 方法按响应列索引运行因子设计变异性分析。`mode` 取 `同次运行多响应` 时选择同一运行的多条响应列，取 `独立运行单响应` 时只传一个响应列。方法沿用工程的 DOE 元数据和等权 ln(SD) 计算。

`define_custom_design` 接受会话中的源工作表、因子定义、运行列映射和响应列。响应面还需提供模型项。设置 `preview=true` 可检查运行数和模型矩阵秩，确认创建后返回新增工作表名称。

`select_optimal_design` 从已定义的自定义因子或响应面候选工作表选点。默认使用 D-optimal，响应面还可选距离准则。设置 `preview=true` 可检查模型的可估计性和选中运行，确认后创建独立工作表。

`copy_dataset` 复制会话内工作表及 DOE 元数据，便于把同一候选集分别用作父设计和候选设计。`design_improvement_inputs` 返回父运行与候选运行，并标记已执行运行。`improve_design` 保持运行数不变，预览交换摘要，确认后返回新工作表名称。

`design_augmentation_options` 返回候选因子 ID 和分类水平。`augment_design` 接受按因子 ID 映射的候选点和可选的点类型，返回带增补批次的新工作表名称。原有响应保留，新增运行的响应为空。

`search_pi` 和 `import_pi` 使用本机 PIReader。按当前 PI 导入配置或显式指定本机配置文件路径。工具在本地运行，只有发起 PI 查询时才由 PIReader 联系配置的 PI Server。工具返回的数据可被调用它的 MCP 客户端读取，工业数据的使用范围由客户端配置和现场权限决定。

SDK 使用 MIT 许可证。Windows 上的 Python 3.11 通过官方客户端子进程验证了工具发现、导入、分页、统计、图表和报告导出。[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
