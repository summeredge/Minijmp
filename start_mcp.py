"""MiniJMP 的本地 stdio MCP 入口。"""
import json
from copy import deepcopy
from pathlib import Path
import sys
from typing import Literal

from mcp.server.mcpserver import MCPServer
from pydantic import JsonValue
from typing_extensions import NotRequired, Required, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parent / 'code'))
from pi_reader import INTERVAL_OPTIONS
from workspace_api import Workspace, analysis_options

server = MCPServer('MiniJMP', instructions='本地 MiniJMP 工作区。列索引从零开始，文件名使用本机绝对路径。')
workspace = Workspace()

Cell = bool | int | float | str | None


class Dataset(TypedDict):
    name: str
    rows: int
    columns: int
    filtered: bool


class Column(TypedDict):
    name: str
    dtype: str


class CsvOptions(TypedDict):
    encoding: str
    delimiter: str
    header: bool | int | None
    advanced: NotRequired[bool]
    decimal: NotRequired[str]
    comment: NotRequired[str]
    skipinitialspace: NotRequired[bool]
    skiprows: NotRequired[int]
    skip_blank_lines: NotRequired[bool]
    numbers_as_string: NotRequired[bool]
    parse_dates: NotRequired[bool]
    date_format: NotRequired[str]
    rowsperfile: NotRequired[int | None]
    names: NotRequired[list[str]]


class ContinuousFactor(TypedDict):
    factor_id: str
    name: str
    low: float
    high: float
    unit: NotRequired[str]


class CategoricalFactor(TypedDict):
    factor_id: str
    name: str
    level_type: Literal['text', 'numeric']
    levels: list[str | float]
    unit: NotRequired[str]


class MixtureComponent(TypedDict):
    component_id: str
    name: str
    lower: float
    upper: float
    unit: NotRequired[str | None]


class MixtureVariable(TypedDict):
    variable_id: str
    name: str
    low: float
    high: float
    unit: NotRequired[str | None]


class MixtureAmount(MixtureVariable):
    fixed: float
    levels: NotRequired[list[float] | None]


class MixtureModification(TypedDict, total=False):
    parent: str
    count: int
    criterion: Literal['d_optimal', 'distance']
    degree: int
    terms: list[str]
    distance_variables: list[str]
    allow_repeats: bool
    batch_id: str
    locked_run_ids: list[int | str]
    replaceable_run_ids: list[int | str]
    candidate_run_ids: list[int | str]
    seed: int
    evaluation_budget: int


class ContinuousObjective(TypedDict):
    mode: Literal['maximize', 'minimize', 'target']
    low: float
    high: float
    target: float | None
    power_low: float
    power_high: float
    weight: float


class SplitPlotContinuous(ContinuousFactor):
    randomization_role: Literal['hard_to_change', 'easy_to_change']


class SplitPlotCategorical(CategoricalFactor):
    randomization_role: Literal['hard_to_change', 'easy_to_change']


class TaguchiFactor(CategoricalFactor):
    role: Literal['control', 'noise', 'signal']
    column: NotRequired[int]


class TimeFilter(TypedDict):
    column: int
    method: Literal['none', 'moving_average', 'first_order_lowpass', 'ewm']
    parameters: NotRequired[dict[str, str | float]]


class TimeProcessingOutput(TypedDict):
    name: str
    messages: list[str]


class TimeInspection(TypedDict):
    messages: list[str]
    numeric_columns: list[int]


class ReportText(TypedDict):
    kind: Literal['text']
    text: str


class ReportTable(TypedDict):
    kind: Literal['table']
    title: str
    headers: list[str]
    rows: list[list[Cell]]
    display: list[list[str]]
    total_rows: int


class Analysis(TypedDict):
    statistics: dict[str, JsonValue]
    report: list[ReportText | ReportTable]
    confirmation_snapshot: NotRequired[str]
    result_index: NotRequired[int]
    cluster_writeback: NotRequired[bool]
    factor_writeback: NotRequired[bool]
    mca_export: NotRequired[bool]


class Parameter(TypedDict, total=False):
    id: str
    label: str
    type: Literal['number', 'boolean', 'select', 'text']
    default: float | bool | str | None
    required: bool
    choices: list[str]
    visible_when: dict[str, str | list[str]]


class AnalysisOption(TypedDict, total=False):
    id: str
    label: str
    columns: list[str]
    parameters: list[Parameter]
    optional_columns: int
    multiple_columns: bool
    menu: Literal['plot']


@server.tool()
async def import_dataset(filename: str, csv_options: CsvOptions | None = None) -> list[str]:
    """导入本地 CSV、TSV、TXT 或 Excel。返回新增的工作表名称。CSV 格式有歧义时提供编码、分隔符和是否有表头。"""
    return workspace.import_file(filename, csv_options=csv_options)


@server.tool()
async def new_dataset() -> str:
    """在当前会话中创建空白工作表，返回工作表名称。"""
    return workspace.new_dataset()


@server.tool()
async def list_datasets() -> list[Dataset]:
    """列出会话内的工作表和行列数。"""
    return workspace.list_datasets()


@server.tool()
async def dataset_schema(name: str) -> list[Column]:
    """按原始列顺序返回列名和 pandas 数据类型。"""
    return workspace.schema(name)


@server.tool()
async def dataset_page(name: str, offset: int = 0, limit: int = 100,
                       column_offset: int = 0, column_limit: int = 40) -> list[list[Cell]]:
    """读取指定区间，起点从零计数。每次最多 500 行和 100 列。超出安全整数范围的整数为字符串。"""
    return workspace.page(name, offset, limit, column_offset, column_limit)


@server.tool()
async def create_two_level_design(factors: list[ContinuousFactor], responses: list[str],
                                  seed: int = 0, replicates: int = 1, center_points: int = 0,
                                  generators: list[str] | None = None) -> str:
    """生成两水平全因子或正规部分因子试验。因子标识使用 A、B 等，生成元例如 D=ABC。返回工作表名称。"""
    return workspace.create_two_level_design(
        factors, responses, seed, replicates, center_points, generators or ())


@server.tool()
async def create_general_factorial_design(factors: list[CategoricalFactor], responses: list[str],
                                          seed: int = 0, replicates: int = 1,
                                          block_replicates: bool = False) -> str:
    """生成混合水平的一般全因子试验。数值水平仍按分类标签分析。返回工作表名称。"""
    return workspace.create_general_factorial_design(factors, responses, seed, replicates, block_replicates)


@server.tool()
async def create_plackett_burman_design(factors: list[ContinuousFactor | CategoricalFactor],
                                       responses: list[str], run_count: int = 12, seed: int = 0,
                                       replicates: int = 1, center_points: int = 0,
                                       block_replicates: bool = False) -> str:
    """生成 PB 筛选设计。分类因子须有两个水平，中心点数按每个重复及分类水平组合指定。"""
    return workspace.create_plackett_burman_design(
        factors, responses, run_count, seed, replicates, center_points, block_replicates)


@server.tool()
async def create_definitive_screening_design(factors: list[ContinuousFactor | CategoricalFactor],
                                             responses: list[str], seed: int = 0, replicates: int = 1,
                                             blocks: int = 1, center_points: int = 0) -> str:
    """创建确定性筛选设计。连续因子排在二水平分类因子之前，区组数须均分完整重复。"""
    return workspace.create_definitive_screening_design(factors, responses, seed, replicates, blocks, center_points)


@server.tool()
async def create_rsm_design(
        family: Literal['central_composite', 'box_behnken'],
        factors: list[ContinuousFactor | CategoricalFactor], responses: list[str],
        seed: int = 1, replicates: int = 1, center_points: int | None = None,
        blocks: int | None = None, ccd_type: Literal['CCF', 'CCC'] = 'CCF',
        fraction: Literal['full', 'half', 'quarter', 'eighth'] = 'full', measured: bool = False,
        preview: bool = False) -> dict[str, JsonValue]:
    """生成响应面设计。preview 返回运行数及超出低高水平的 CCD 轴点，且不会创建工作表。"""
    result = workspace.create_rsm_design(family, factors, responses, seed=seed, replicates=replicates,
                                         center_points=center_points, blocks=blocks, ccd_type=ccd_type,
                                         fraction=fraction, measured=measured, preview=preview)
    return {'name': result} if isinstance(result, str) else result


@server.tool()
async def create_split_plot_design(factors: list[SplitPlotContinuous | SplitPlotCategorical],
                                   responses: list[str], seed: int = 1, blocks: int = 3) -> str:
    """创建完整平衡两水平裂区设计。每个因子须声明整区或子区角色。blocks 是完整重复区组数。"""
    return workspace.create_split_plot_design(factors, responses, seed, blocks)


@server.tool()
async def preview_split_plot_design(factors: list[SplitPlotContinuous | SplitPlotCategorical],
                                    responses: list[str], seed: int = 1, blocks: int = 3) -> dict[str, JsonValue]:
    """预览完整平衡裂区设计的总运行、区组、两层误差自由度和前 12 行。"""
    return workspace.create_split_plot_design(factors, responses, seed, blocks, preview=True)


class CustomFactor(TypedDict):
    factor_id: str
    name: str
    column: str
    low: float | None
    high: float | None
    factor_type: NotRequired[Literal['continuous', 'categorical']]
    levels: NotRequired[list[str]]
    level_type: NotRequired[Literal['text', 'numeric']]


class CustomDesignColumns(TypedDict):
    run_id: str
    standard_order: str
    run_order: str
    point_type: str
    replicate: str
    block: NotRequired[str]


@server.tool()
async def define_custom_design(
    name: str, design_type: Literal['custom_factorial', 'custom_screening', 'custom_rsm'],
    factors: list[CustomFactor], response: str, columns: CustomDesignColumns,
    design_id: str | None = None, model_terms: list[str] | None = None, preview: bool = False,
) -> str | dict[str, JsonValue]:
    """从现有工作表定义自定义 DOE。使用工作表列名映射运行字段和因子设定。响应面必须声明模型项。预览返回设计摘要，确认创建返回新工作表名称。"""
    return workspace.define_custom_design(name, design_type, factors, response, columns,
                                          design_id, model_terms or (), preview=preview)


@server.tool()
async def design_improvement_options() -> list[str]:
    """列出可用于固定运行数 D-optimal Improve 的自定义因子或响应面工作表。"""
    return workspace.design_improvement_options()


@server.tool()
async def copy_dataset(name: str, new_name: str | None = None) -> str:
    """复制当前会话中的工作表，保留 DOE 和工程元数据；返回复制后的工作表名称。"""
    record = workspace._project[name]
    source_table = record['table'].copy(deep=False)
    source_meta = deepcopy(record['meta'])
    desired = new_name or f'{name} 副本'
    target, = workspace._add({desired: source_table})
    workspace._project[target]['meta'] = source_meta
    if new_name:
        return target
    return target


@server.tool()
async def design_improvement_inputs(name: str) -> dict[str, JsonValue]:
    """读取父设计运行和候选运行 ID，protected 表示已执行而不可替换。"""
    return workspace.design_improvement_inputs(name)


@server.tool()
async def improve_design(parent: str, candidate: str, locked_run_ids: list[str | int],
                         replaceable_run_ids: list[str | int],
                         candidate_run_ids: list[str | int], seed: int = 0,
                         evaluation_budget: int = 200_000, preview: bool = False) -> str | dict[str, JsonValue]:
    """固定运行数改善 D-optimality。每个父运行须且只能列入 locked 或 replaceable。预览返回交换摘要，确认返回新工作表名。"""
    return workspace.improve_design(parent, candidate, locked_run_ids, replaceable_run_ids,
                                    candidate_run_ids, seed=seed,
                                    evaluation_budget=evaluation_budget, preview=preview)


@server.tool()
async def select_optimal_design(name: str, count: int,
                                criterion: Literal['d_optimal', 'distance'] = 'd_optimal',
                                seed: int = 1, model_terms: list[str] | None = None,
                                preview: bool = False) -> str | dict[str, JsonValue]:
    """从已定义的自定义因子或响应面候选工作表选点。距离准则仅用于响应面。预览返回选点摘要及最多 12 行，确认返回新工作表名称。"""
    return workspace.select_optimal_design(name, count, criterion, seed, model_terms or (),
                                           preview=preview)


@server.tool()
async def design_augmentation_options(name: str) -> dict[str, JsonValue]:
    """读取 DOE 因子 ID、分类水平及设计类型，供候选运行增补使用。"""
    return workspace.design_augmentation_options(name)


@server.tool()
async def augment_design(name: str, candidates: list[dict[str, float | str]], count: int = 1,
                         batch_id: str = 'AUG1',
                         criterion: Literal['d_optimal', 'manual', 'distance'] = 'd_optimal',
                         point_types: list[Literal['factorial', 'center', 'axial', 'edge']] | None = None) -> str:
    """从候选因子设置增补运行。候选项必须覆盖全部因子 ID；距离准则仅用于自定义响应面。返回新增工作表名。"""
    return workspace.augment_design(name, candidates, count, batch_id=batch_id,
                                   criterion=criterion, point_types=point_types)


@server.tool()
async def preview_design_foldover(name: str, factors: list[str] | None = None) -> dict[str, JsonValue]:
    """预览正规部分因子、Plackett–Burman 或裂区设计折叠。不传因子 ID 时折叠全部因子。"""
    return workspace.foldover_design(name, factors, preview=True)


@server.tool()
async def foldover_design(name: str, factors: list[str] | None = None) -> str:
    """折叠试验设计并返回新增工作表名称。原有观测保留，新增运行响应留空。"""
    return workspace.foldover_design(name, factors)


@server.tool()
async def list_taguchi_arrays() -> list[dict[str, JsonValue]]:
    """列出固定田口正交表、运行数及各官方列号的水平数。"""
    return workspace.taguchi_arrays()


@server.tool()
async def create_taguchi_design(factors: list[TaguchiFactor], responses: list[str], array_id: str,
                                kind: Literal['static', 'dynamic'] = 'static', noise_array_id: str | None = None,
                                seed: int = 1, replicates: int = 1, preview: bool = False) -> dict[str, JsonValue]:
    """预览或生成田口设计。控制与噪声因子须指定官方列号，动态设计须有一个升序数值信号因子。"""
    result = workspace.create_taguchi_design(factors, responses, array_id=array_id, kind=kind,
                                             noise_array_id=noise_array_id, seed=seed, replicates=replicates,
                                             preview=preview)
    return {'name': result} if isinstance(result, str) else result


@server.tool()
async def create_mixture_design(
    components: list[MixtureComponent], responses: list[str],
    design_type: Literal['simplex_lattice', 'simplex_centroid', 'extreme_vertices'] = 'simplex_lattice',
    degree: int = 2, process: list[MixtureVariable] | None = None, amount: MixtureAmount | None = None,
    constraints: str = '', seed: int = 1, replicates: int = 1, preview: bool = False,
) -> dict[str, JsonValue]:
    """创建或预览混料设计。组分比例以 0–1 表示。线性约束示例为 A+B<=0.8。"""
    result = workspace.create_mixture_design(
        components, responses, design_type=design_type, degree=degree, process=process or (), amount=amount,
        constraints=constraints, seed=seed, replicates=replicates, preview=preview)
    return {'name': result} if isinstance(result, str) else result


@server.tool()
async def mixture_design_inputs(name: str) -> dict[str, JsonValue]:
    """查询混料工作表中可用于距离准则的变量、原始运行 ID 及响应保护状态。"""
    return workspace.mixture_design_inputs(name)


@server.tool()
async def modify_mixture_design(candidate: str, operation: Literal['select', 'evaluate', 'augment', 'improve'],
                                options: MixtureModification, snapshot: str | None = None) -> dict[str, JsonValue]:
    """预览选点、增补或改善，或只读评价设计。传回同一预览快照和参数以创建独立工作表。"""
    return workspace.modify_mixture_design(candidate, operation, options, snapshot=snapshot)


@server.tool()
async def create_taguchi_confirmation(name: str, column: int, parameters: dict[str, float | bool | str | None],
                                      snapshot: str) -> dict[str, str]:
    """根据田口最佳设置创建独立确认试验工作表。传入原分析参数和返回的 confirmation_snapshot。"""
    return {'name': workspace.create_taguchi_confirmation(name, column, parameters, snapshot)}


@server.tool()
async def design_modification_options(name: str) -> dict[str, JsonValue]:
    """查询当前设计支持的重排、重新随机化、重编号和完整重复操作。"""
    return workspace.design_modification_options(name)


@server.tool()
async def modify_doe_design(
        name: str, operation: Literal['reorder', 'rerandomize', 'renumber', 'replicate'],
        order: Literal['standard', 'run'] = 'standard', seed: int | None = None,
        count: int = 1, preview: bool = False) -> dict[str, JsonValue]:
    """预览或创建修改后的 DOE 工作表。裂区 replicate 增加完整区组；重新随机化需要 seed。"""
    result = workspace.modify_design(name, operation, order=order, seed=seed, count=count, preview=preview)
    return {'name': result} if isinstance(result, str) else result


@server.tool()
async def query_dataset(
    name: str, expression: str = '',
    conditions: list[tuple[int, str, str, str, Literal['AND', 'OR', 'NOT']]] | None = None,
    show_only: bool = True,
) -> dict[str, JsonValue]:
    """对原始工作表应用布尔表达式与有序条件。条件为零基列、运算、值、上界、连接方式。"""
    return workspace.query_dataset(name, expression, conditions or (), show_only=show_only)


@server.tool()
async def find_cells(name: str, query: str, case_sensitive: bool = False,
                     offset: int = 0, limit: int = 100) -> dict[str, JsonValue]:
    """查找整格匹配，返回可见视图中从零开始的行列位置。默认不区分大小写。"""
    return workspace.find_cells(name, query, case_sensitive=case_sensitive, offset=offset, limit=limit)


@server.tool()
async def replace_cells(name: str, query: str, replacement: str, case_sensitive: bool = False) -> int:
    """按整格匹配批量替换，返回修改数量；类型校验失败时保持工作表原样。"""
    return workspace.replace_cells(name, query, replacement, case_sensitive=case_sensitive)


@server.tool()
async def paste_with_header(name: str, column: int, text: str) -> bool:
    """将含表头的 CSV 或 TSV 从指定零基列覆盖或扩展到工作表，作为一次可撤销修改。"""
    workspace.paste_with_header(name, column, text)
    return True


@server.tool()
async def delete_cells_up(name: str, row: int, column: int, height: int, width: int) -> bool:
    """删除指定矩形内的值并将同列下方单元格上移，行列从零开始。"""
    workspace.delete_cells_up(name, row, column, height, width)
    return True


@server.tool()
async def edit_cells(name: str, row: int, column: int, values: list[list[float | int | bool | str | None]]) -> bool:
    """以零基行列为起点，原子写入二维矩形数据，整次编辑可撤销。"""
    workspace.edit_cells(name, row, column, values)
    return True


@server.tool()
async def edit_cell(name: str, row: int, column: int, value: str) -> bool:
    """修改指定工作表单元格，行列均从零开始。试验设计表允许修改响应列和实测水平列。"""
    workspace.edit_cell(name, row, column, value)
    return True


@server.tool()
async def list_formulas(name: str) -> dict[str, JsonValue]:
    """列出工作表的关联公式、自动计算设置及待更新或错误状态。"""
    return workspace.formula_info(name)


@server.tool()
async def define_formula(name: str, column: int, new_column: str, expression: str,
                         link: bool = True) -> list[Dataset]:
    """为工作表中的列创建公式；new_column 为空时覆盖所选列，link 控制是否保留关联。"""
    workspace.define_formula(name, column, new_column, expression, link)
    return workspace.list_datasets()


@server.tool()
async def delete_formula(name: str, column: str) -> dict[str, JsonValue]:
    """解除指定列的公式关联并保留当前计算结果。"""
    return workspace.delete_formula(name, column)


@server.tool()
async def set_formula_auto(name: str, auto: bool) -> dict[str, JsonValue]:
    """设置源数据变化时是否自动重算公式；启用时立即重算。"""
    return workspace.set_formula_auto(name, auto)


@server.tool()
async def recalculate_formulas(name: str) -> dict[str, JsonValue]:
    """立即按依赖顺序重算工作表的全部关联公式。"""
    return workspace.recalculate_formulas(name)


@server.tool()
async def insert_rows(name: str, row: int, count: int = 1, duplicate: bool = False) -> list[Dataset]:
    """在零基行号前插入空行，或用 duplicate 复制该行；整次操作可撤销。"""
    workspace.insert_rows(name, row, count, duplicate=duplicate)
    return workspace.list_datasets()


@server.tool()
async def delete_rows(name: str, row: int, count: int = 1) -> list[Dataset]:
    """删除从零基行号开始的若干行；整次操作可撤销。"""
    workspace.delete_rows(name, row, count)
    return workspace.list_datasets()


@server.tool()
async def append_column(name: str, new_name: str | None = None) -> list[Column]:
    """在工作表末尾追加空白列，返回更新后的列结构。"""
    workspace.append_column(name, new_name)
    return workspace.schema(name)


@server.tool()
async def inspect_time_column(name: str, column: int | None) -> TimeInspection:
    """检查时间顺序、采样间隔和缺口。传入零基时间列索引，或以 null 使用工作表索引。"""
    return workspace.inspect_time_column(name, column)


@server.tool()
async def export_sheet_reports(name: str, filename: str) -> str:
    """将工作表在当前工程会话中保存的统计报告合并导出到本机 TXT。"""
    return workspace.export_sheet_reports(name, filename)


@server.tool()
async def export_project_graphs(filename: str) -> str:
    """按工程结果顺序将图形快照汇总到本机多页 PDF。"""
    return workspace.export_project_graphs(filename)


@server.tool()
async def edit_history(name: str, redo: bool = False) -> bool:
    """撤销工作表的上次修改，或用 redo 重做。无可用历史时返回 false。"""
    return workspace.edit_history(name, redo=redo)


class WorksheetTextOptions(TypedDict, total=False):
    cells: tuple[int, int, int, int] | None
    justify: Literal['left', 'right']
    header: bool
    index: bool
    sparsify: bool
    na_rep: str
    max_cols: int


class WorksheetTextPreview(TypedDict):
    text: str
    rows: int
    columns: int
    preview_rows: int
    preview_columns: int


@server.tool()
async def worksheet_info(name: str) -> str:
    """查看工作表的索引、数据类型、非空计数及内存用量。"""
    return workspace.worksheet_info(name)


@server.tool()
async def worksheet_text(name: str, options: WorksheetTextOptions) -> WorksheetTextPreview:
    """预览格式化文本，上限 200 行、40 列。cells 可选，格式为零起始行列及行列数。"""
    return workspace.worksheet_text(name, **options)


@server.tool()
async def export_worksheet_text(name: str, filename: str, options: WorksheetTextOptions) -> str:
    """将工作表或所选矩形完整格式化并保存到本机 TXT 文件。"""
    return workspace.export_worksheet_text(name, filename, **options)


class SheetCleaningOptions(TypedDict, total=False):
    method: Literal['', 'fill scalar', 'interpolate', 'ffill', 'bfill']
    symbol: str | float | bool
    limit: int
    drop_columns: bool
    drop_rows: bool
    how: Literal['all', 'any']
    subset: list[int]
    drop_duplicate_rows: bool
    drop_duplicate_columns: bool
    decimals: int


class SheetShape(TypedDict):
    rows: int
    columns: int


@server.tool()
async def worksheet_quality(name: str) -> list[str]:
    """检查工作表各列的缺失、空白、不可转换数值和 PI 质量状态。"""
    return workspace.worksheet_quality(name)


@server.tool()
async def clean_dataset(name: str, options: SheetCleaningOptions, preview: bool = False) -> SheetShape:
    """按选项处理缺失值、删除重复或舍入。subset 是删除缺失行时检查的零起始列索引。
    preview 为真仅返回清洗后的尺寸，实际修改原表后可撤销。"""
    return workspace.clean_dataset(name, preview=preview, **options)


class ColumnConversionOptions(TypedDict, total=False):
    mode: Required[Literal['float', 'int', 'category', 'codes', 'dummies', 'bins',
                           'split', 'strip', 'lstrip', 'lower', 'upper', 'title', 'swapcase',
                           'len', 'slice', 'replace', 'concat', 'parse', 'parts', 'extract']]
    currency: bool
    remove_text: bool
    fill_empty: bool
    output_name: str
    prefix: str
    bins: str
    labels: str

    separator: str
    start: int
    end: int
    pattern: str
    replacement: str
    inplace: bool
    date_format: str
    component: Literal['day', 'month', 'hour', 'minute', 'second', 'year', 'dayofyear', 'weekofyear', 'quarter']
    force: bool


@server.tool()
async def convert_worksheet_columns(
    name: str, action: Literal['numeric', 'categorical', 'string', 'datetime'], columns: list[int], options: ColumnConversionOptions,
) -> str:
    """在原表转换数值或类别、处理字符串、解析或组装日期。列索引从零开始，数值模式留空时转换全部列。
    分类模式选一列，可保留类别、生成整数编码、指示列或按整数边界分箱。
    分箱数和边界填入 bins。连续日期部件列需命名为 year、month、day 等。转换可撤销。"""
    return workspace.convert_worksheet_columns(name, action, columns, **options)


class WorksheetTransformOptions(TypedDict, total=False):
    columns: list[int]
    cells: tuple[int, int, int, int] | None
    constant: float
    output_name: str
    suffix: str | None
    inplace: bool
    window: int
    window_type: str
    operation: Literal['rolling window', 'expanding', 'shift']


@server.tool()
async def transform_worksheet(
    name: str, action: Literal['cells', 'row', 'window'], function: str,
    options: WorksheetTransformOptions,
) -> str:
    """计算并更新工作表。cells 用 [起始行, 起始列, 行数, 列数] 选区，省略时变换整表。
    row 用 columns 指定参与每行计算的列，window 用单列及 operation。
    索引从零开始，结果可撤销。"""
    return workspace.transform_worksheet(name, action, function, **options)


class WorksheetCombineOptions(TypedDict, total=False):
    method: Literal['merge', 'concat']
    left_keys: list[int]
    right_keys: list[int]
    suffixes: tuple[str, str]
    how: Literal['inner', 'outer', 'left', 'right']
    ignore_index: bool
    verify_integrity: bool
    replace_left: bool


@server.tool()
async def combine_datasets(left: str, right: str, options: WorksheetCombineOptions) -> str:
    """按键合并或纵向拼接两个工作表。left_keys 和 right_keys 使用零起始列索引。
    纵向拼接使用 inner 或 outer，按需重建索引或检查重复索引。
    默认创建新工作表。replace_left 为真时替换左表，可撤销。
    返回结果工作表名称。"""
    return workspace.combine_datasets(left, right, **options)


class SubsetCondition(TypedDict):
    column: int
    operator: Literal['=', '≠', '>', '≥', '<', '≤', '区间', '为空', '非空']
    value: str
    upper: NotRequired[str]


@server.tool()
async def subset_dataset(
    name: str, columns: list[int], rows: str | None = None,
    conditions: list[SubsetCondition] | None = None,
    match_all: bool = True, exclude: bool = False,
) -> str:
    """按行号或列条件创建子集工作表。行号如 1-10,15，列索引从零开始。
    条件满足全部或任一项时保留，exclude 可改为排除匹配行。返回新工作表名称。"""
    return workspace.subset_dataset(
        name, columns, rows=rows,
        conditions=[(item['column'], item['operator'], item['value'], item.get('upper', ''))
                    for item in conditions or ()],
        match_all=match_all, exclude=exclude)


@server.tool()
async def split_dataset(name: str, columns: list[int]) -> list[str]:
    """按一列或多列分类值拆分当前工作表，缺失值也参与分组。返回新增工作表名称。"""
    return workspace.split_dataset(name, columns)


@server.tool()
async def merge_datasets(left: str, right: str, left_columns: list[int], right_columns: list[int],
                         keys: tuple[list[int], list[int]] | None = None,
                         how: Literal['inner', 'outer', 'left', 'right'] = 'outer') -> str:
    """按输出列合并两张工作表。keys 是两侧等长的零起始匹配键；省略时按行并列。
    返回新工作表名称。"""
    name, _ = workspace.merge_datasets(left, right, left_columns, right_columns, keys=keys, how=how)
    return name


class DuplicateRows(TypedDict):
    name: str | None
    count: int
    removed: bool


@server.tool()
async def find_duplicate_rows(
    name: str, columns: list[int] | None = None, keep: Literal['first', 'last'] = 'first',
    remove: bool = False,
) -> DuplicateRows:
    """按零起始列索引比较行，留空使用全部列。有重复项时将其复制到新表。
    remove 为真时从原表移除这些行，原表可撤销。没有重复项时不创建工作表。"""
    return workspace.find_duplicate_rows(name, columns or (), keep=keep, remove=remove)


class WorksheetReshapeOptions(TypedDict, total=False):
    rows: list[int]
    columns: list[int]
    values: list[int]
    functions: list[Literal['mean', 'median', 'sum', 'size', 'count', 'std', 'first', 'last', 'min', 'max', 'var']]
    mapped: bool
    group_index: bool
    margins: bool
    variable: str


@server.tool()
async def reshape_dataset(
    name: str, action: Literal['counts', 'aggregate', 'crosstab', 'pivot', 'melt'],
    options: WorksheetReshapeOptions,
) -> str:
    """创建取值计数、分组聚合、交叉表、透视表或逆透视表。列索引从零开始。
    counts 用 columns。aggregate 用 rows 分组，并指定 values 和 functions。
    crosstab 用 rows 和 columns 分组，values 为空时计数。
    pivot 用单个 rows 作为索引，melt 用单个 rows 作为标识列。
    返回新工作表名称。"""
    return workspace.reshape_dataset(name, action, **options)


class WorksheetCalculationOptions(TypedDict, total=False):
    columns: list[int]
    distribution: Literal['normal', 'uniform', 'binomial', 'poisson']
    parameters: list[str]
    count: int
    seed: int | None
    replace: bool
    operation: Literal['density', 'cdf', 'ppf']
    constant: float
    output_column: str
    current_sheet: bool
    keys: list[int]
    ascending: list[bool]
    pattern: str
    replacement: str
    prefix: str
    case: Literal['keep', 'lower', 'upper']


@server.tool()
async def calculate_worksheet(
    name: str, action: Literal['unstack', 'sample', 'random', 'probability', 'split_column',
                               'stack_columns', 'promote_headers', 'sort_all', 'sort_selected', 'convert_headers'],
    options: WorksheetCalculationOptions,
) -> str:
    """逆堆叠用 [数据列, 分组列]，抽样用所选列。概率计算用单列或常数。
    分布参数依次为均值/标准差、下限/上限、试验次数/成功概率或平均发生次数。
    均匀分布用于随机生成。拆分数据列、堆叠所选列和首行提升为列名修改当前表。
    拆分用 [数据列, 分组列]，堆叠按给定顺序处理所选列。排序用 keys 和 ascending，所选列排序另需 columns。
    转换列名依次应用前缀、文本替换和大小写转换。返回结果工作表名称。
    """
    return workspace.calculate_worksheet(name, action, **options)


@server.tool()
async def process_time_dataset(name: str, column: int | None, rule: str = '',
                               aggregation: Literal['mean', 'sum', 'count', 'max', 'min', 'std', 'first', 'last'] = 'mean',
                               filters: list[TimeFilter] | None = None) -> TimeProcessingOutput:
    """把重采样或滤波结果写入新工作表。空规则跳过重采样。滤波参数为 window、tau 或 alpha，按方法使用。"""
    return workspace.process_time_dataset(name, column, rule, aggregation, filters or ())


@server.tool()
async def export_time_processing(name: str, column: int | None, filename: str, rule: str = '',
                                 aggregation: Literal['mean', 'sum', 'count', 'max', 'min', 'std', 'first', 'last'] = 'mean',
                                 filters: list[TimeFilter] | None = None) -> list[str]:
    """将重采样或滤波结果直接导出为 CSV 或 XLSX，返回处理摘要。"""
    return workspace.export_time_processing(name, column, filename, rule, aggregation, filters or ())


@server.tool()
async def remove_dataset(name: str) -> str:
    """从本次会话移除工作表。源文件和已保存的统计快照仍可使用。"""
    workspace.remove_dataset(name)
    return name


@server.tool()
async def predict_doe_binary_probability(name: str, events_column: int, trials_column: int,
                                         settings: dict[str, str | int | float], confidence: float = .95,
                                         side: Literal['two_sided', 'lower', 'upper'] = 'two_sided') -> dict[str, JsonValue]:
    """按实际值设置所有响应面因子，返回事件概率估计及 Wald 区间。列号从零开始。"""
    return workspace.analyze(
        name, 'doe_binary_prediction', [events_column, trials_column],
        parameters={'settings': json.dumps(settings, ensure_ascii=False, allow_nan=False),
                    'confidence': confidence, 'side': side})


@server.tool()
async def predict_doe_continuous_response(
        name: str, response_column: int, settings: dict[str, str | int | float],
        include_blocks: bool = True, confidence: float | None = .95,
        side: Literal['two_sided', 'lower', 'upper'] = 'two_sided',
        omit_terms: list[str] | None = None) -> dict[str, JsonValue]:
    """对标准或自定义响应面预测连续响应。因子使用实际值，列号从零开始。confidence 为空时仅计算点预测。"""
    return workspace.analyze(
        name, 'doe_continuous_rsm_prediction', [response_column],
        parameters=dict(settings=json.dumps(settings, ensure_ascii=False, allow_nan=False),
                        use_blocks=include_blocks, omit_terms=';'.join(omit_terms or ()),
                        show_intervals=confidence is not None, confidence=confidence if confidence is not None else .95,
                        side=side))


@server.tool()
async def optimize_doe_continuous_response(
        name: str, objectives: dict[str, ContinuousObjective],
        bounds: dict[str, tuple[float, float]] | None = None,
        categories: dict[str, str | int | float] | None = None) -> dict[str, JsonValue]:
    """在中心复合或 Box–Behnken 设计上优化一个或多个响应。目标以响应列名为键，范围使用因子的实际单位。"""
    return workspace.analyze(
        name, 'doe_continuous_rsm_optimization', [],
        parameters=dict(objectives=json.dumps(objectives, ensure_ascii=False, allow_nan=False),
                        constraints=json.dumps(dict(bounds=bounds, categories=categories),
                                               ensure_ascii=False, allow_nan=False)))


@server.tool()
async def optimize_doe_binary_response(
        name: str, events_column: int, trials_column: int, target: float,
        goal: Literal['maximize', 'minimize', 'target'] = 'maximize',
        criterion: Literal['probability', 'desirability'] = 'probability',
        lower: float | None = None, upper: float | None = None, weight: float = 1.0,
        bounds: dict[str, tuple[float, float]] | None = None,
        categories: dict[str, list[str | int | float]] | None = None,
        start: dict[str, float] | None = None) -> dict[str, JsonValue]:
    """优化已声明响应面设计的二元事件概率。范围和起点使用因子的实际单位。列号从零开始。"""
    constraints = dict(bounds=bounds, categories=categories, start=start)
    return workspace.analyze(
        name, 'doe_binary_optimization', [events_column, trials_column],
        parameters=dict(goal=goal, criterion=criterion, lower=lower, target=target, upper=upper, weight=weight,
                        constraints=json.dumps(constraints, ensure_ascii=False, allow_nan=False)))


@server.tool()
async def discriminant_model_info() -> dict[str, JsonValue]:
    """查询当前判别模型类别方法和按训练顺序排列的变量。"""
    return workspace.discriminant_model_options()


@server.tool()
async def pca_model_info() -> dict[str, JsonValue]:
    """查询当前 PCA 模型需要的变量和保留的主成分数。"""
    return workspace.pca_model_options()


@server.tool()
async def load_pca_model(filename: str) -> dict[str, JsonValue]:
    """加载 MiniJMP PCA JSON，替换本会话的 PCA 模型。"""
    return workspace.load_pca_model(filename)


@server.tool()
async def save_pca_model(filename: str) -> str:
    """导出最近拟合或加载的 PCA 模型及其训练结果。"""
    workspace.save_pca_model(filename)
    return filename


@server.tool()
async def open_project(filename: str) -> list[Dataset]:
    """打开本地 .dexpl 工程并替换当前会话工作区。"""
    return workspace.open_project(filename)


@server.tool()
async def save_project(filename: str) -> str:
    """将当前工作区保存到本地 .dexpl 工程。"""
    workspace.save_project(filename)
    return filename


@server.tool()
async def export_dataset(name: str, filename: str) -> str:
    """将工作表导出为本地 CSV 或 XLSX。"""
    workspace.export_dataset(name, filename)
    return filename


@server.tool()
async def list_analyses() -> list[AnalysisOption]:
    """列出可用分析方法、按顺序传入的列角色、参数类型和默认值。"""
    return analysis_options()


@server.tool()
async def analyze(name: str, method: str, columns: list[int],
                  parameters: dict[str, float | bool | str | None] | None = None, remember: bool = False) -> Analysis:
    """运行统计方法。按列角色顺序传入零基列索引。remember 可保存工程结果以供聚类写回。"""
    result = workspace.analyze(name, method, columns, parameters=parameters, remember=remember)
    result.pop('png', None)
    return result


@server.tool()
async def write_factor_scores(index: int) -> dict[str, str]:
    """将已保存分析的因子得分写回与计算时一致的来源工作表。"""
    return {'name': workspace.write_factor_scores(index)}


@server.tool()
async def export_mca_details(name: str, columns: list[int], filename: str) -> str:
    """导出当前数据的完整多重对应分析 CSV 明细，columns 使用零基列索引。"""
    workspace.export_correspondence_details(name, columns, filename)
    return filename


@server.tool()
async def write_cluster_assignments(index: int) -> dict[str, str]:
    """将已保存聚类结果的编号及中心距离写回与分析时一致的来源工作表。"""
    return {'name': workspace.write_cluster_assignments(index)}


@server.tool()
async def export_report(name: str, method: str, columns: list[int], filename: str,
                        parameters: dict[str, float | bool | str | None] | None = None) -> str:
    """导出完整 TXT 分析报告，或将单表报告导出为 XLSX。参数与 analyze 一致。"""
    workspace.export_report(name, method, columns, filename, parameters=parameters)
    return filename


@server.tool()
async def export_result_table(index: int, block: int, filename: str) -> str:
    """用零基报告和段落索引，将 remember=True 保存的完整结果表导出为 CSV、XLSX 或 PNG。"""
    return workspace.export_result_table(index, block, filename)


@server.tool()
async def result_table_to_dataset(index: int, block: int) -> str:
    """用零基报告和段落索引，将 remember=True 保存的完整数值表写入新工作表。"""
    return workspace.result_table_to_dataset(index, block)


@server.tool()
async def export_scatter(name: str, x_column: int, y_column: int, filename: str,
                         group_column: int | None = None,
                         parameters: dict[str, float | bool | str | None] | None = None) -> str:
    """绘制两列有效数值并保存 PNG/PDF；可传分组列、轴范围、参考线和图例选项。"""
    workspace.export_scatter(name, x_column, y_column, filename,
                             group_column=group_column, options=parameters)
    return filename


@server.tool()
async def export_analysis_chart(name: str, method: str, columns: list[int], filename: str,
                                parameters: dict[str, float | bool | str | None] | None = None) -> str:
    """导出支持绘图的分析，保存为本地 PNG 或 PDF。"""
    workspace.export_analysis_chart(name, method, columns, filename, parameters=parameters)
    return filename


@server.tool()
async def search_pi(mask: str, config_path: str | None = None) -> dict[str, object]:
    """使用本机 PIReader 搜索标签。省略配置路径时沿用当前用户的设置。"""
    return workspace.search_pi(mask, config_path)


@server.tool(description='导入 PI 历史插值数据。时间参数接受 PIReader 支持的表达式。'
             f'采样间隔可选 {", ".join(INTERVAL_OPTIONS)}。')
async def import_pi(tags: list[str], start: str, end: str, interval: str = '1m',
                    config_path: str | None = None) -> list[str]:
    return workspace.import_pi(tags, start, end, interval, config_path)


if __name__ == '__main__':
    import matplotlib

    matplotlib.use('Agg')  # The stdio process only exports charts.
    server.run(transport='stdio')
