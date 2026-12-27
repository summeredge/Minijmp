export type CellMatchPage = { total: number; matches: { row: number; column: number; value: Cell }[] }
export type CellSearch = { query: string; caseSensitive: boolean }
export type DuplicateRows = { name: string | null; count: number; removed: boolean; datasets: Dataset[] }
export type HeaderPreview = { total: number; columns: { current: string; value: string | null; proposed: string }[] }
export type SheetCleaning = {
  method: '' | 'fill scalar' | 'interpolate' | 'ffill' | 'bfill'; symbol: string | number;
  limit: number; drop_columns: boolean; drop_rows: boolean; how: 'all' | 'any'; subset: number[];
  drop_duplicate_rows: boolean; drop_duplicate_columns: boolean; decimals: number
}
export type ConversionAction = 'numeric' | 'categorical' | 'string' | 'datetime'
export type ConversionOptions = { mode: string; currency: boolean; remove_text: boolean; fill_empty: boolean; reject_invalid_numeric?: boolean;
  output_name: string; prefix: string; bins: string; labels: string; separator: string; start: number; end: number;
  pattern: string; replacement: string; inplace: boolean; date_format: string; component: string; force: boolean }
export type GridOperation = 'copy' | 'paste' | 'paste-exact' | 'clear' | 'cut' | 'header' | 'up' | 'fill'
export type IndexOperation = 'sort' | 'reset' | 'toggle' | 'copy' | 'rename'
export type GridPage = {
  cells: Cell[][]; colors: string[][]; alignments: ('' | 'left' | 'center' | 'right')[]
  index_name: string; index_labels: string[] | null
  matches?: boolean[][]
}
export type Cell = string | number | boolean | null
export type Dataset = { name: string; rows: number; columns: number; filtered: boolean }
export type Column = { name: string; dtype: string }
export type CsvOptions = {
  encoding: string; delimiter: string; header: boolean | number | null | 'custom'; advanced?: boolean
  decimal?: string; comment?: string; skipinitialspace?: boolean; skiprows?: number
  skip_blank_lines?: boolean; numbers_as_string?: boolean; parse_dates?: boolean
  date_format?: string; rowsperfile?: number | null; names?: string[]
}
export type Block = { kind: 'text'; text: string } |
  { kind: 'table'; title: string; headers: string[]; rows?: unknown[][]; display: string[][]; total_rows: number }
type PredictionContext = { prediction_sheet?: string; prediction_weight?: string | null }
type RegressionControls = PredictionContext & { chart: string; charts: string[]; weighted: boolean }
type TimeSeriesChart = { chart: string; charts: string[] }
export type PcaChartOptions = { chart: string; pc_x: number; pc_y: number; confidence: string; color: number | null }
export type OptimizationChartOptions = { plot_response: string; main_factor: string; interaction_factor: string }
type DoeResultControls = {
  taguchi_followup?: { source: string; column: string; actions: Record<string, Record<string, ParameterValue>> } | null
  binary_followup?: { source: string; columns: string[]; order: number } | null; optimization_chart?: {
  options: OptimizationChartOptions; factors: DesignFactor[]; responses: string[]
} | null }
type PcaChartControls = { options: PcaChartOptions; charts: string[]; components: number; columns: string[] }
export type SavedResultFigure = { id: string; kind: string; style?: ChartStyle }
export type LineAxisMode = 'single' | 'dual' | 'multiple'
export type LineAxisOptions = { title?: string; unit?: string; min?: number | null; max?: number | null; step?: number | null }
export type LineAxes = { mode: LineAxisMode; assignments: Record<string, number>; axes: Record<string, LineAxisOptions> }
export type ProcessAxis = { lower?: number; upper?: number; target?: number; band?: boolean }
export type MovingSpec = { window: number; gap?: number }
export type LineGuides = { axes?: Record<string, ProcessAxis>; averages?: Record<string, MovingSpec> }
export type GuidePreview = {
  axes: Record<string, string>; curves: { key: string; axis: number; name: string; reason: string }[]
  dated: boolean; order: string; png?: string; error?: string
}
type LinePlotRequest = { rows: [number, number] | null; x: number | null; ys: number[]; group: number | null }
export type TrendSpec = {
  kind: 'linear' | 'exp' | 'log' | 'poly' | 'power'; degree?: number; intercept?: number
  equation: boolean; rsquared: boolean
}
export type TrendSpecs = Record<string, TrendSpec>
export type ScatterPreview = { names: string[]; counts: number[]; errors: string[]; excluded: number; png: string }
export type DistributionOptions = Record<string, ParameterValue>
export type ChartStyle = {
  distribution_options?: DistributionOptions
  trendlines?: TrendSpecs; line_guides?: LineGuides
  title?: string; xlabel?: string; ylabel?: string; color?: string
  line_width?: number; line_style?: string; marker?: string; marker_size?: number
  opacity?: number; legend?: boolean; grid?: boolean
  x_min?: number | null; x_max?: number | null; y_min?: number | null; y_max?: number | null
  series_styles?: Record<string, ChartStyle>; line_axes?: LineAxes
}
export type ChartStyleControls = {
  mode: 'matplotlib' | 'scatter' | 'trend' | 'line' | 'distribution'; initial: ChartStyle; series_names: string[]
  method?: string; can_fit?: boolean
  dated: boolean; figure_token: string; line_series?: Record<string, string>; line_logy?: boolean
}
type SavedResultFigures = {
  figures?: SavedResultFigure[]; result_id?: string
  matrix?: { names: string[]; cells: [number, number, number, number][]; figure_token: string }
}
export type Analysis = DoeResultControls & PredictionContext & SavedResultFigures & { report: Block[]; result_index: number; png: string | null; chart?: StoredChart | null; rotatable?: boolean; pickable?: boolean; confirmation_snapshot?: string; cluster_writeback?: boolean; cluster_plot?: boolean; factor_writeback?: boolean; mca_export?: boolean; regression?: RegressionControls | null; discriminant_prediction?: boolean; pca_chart?: PcaChartControls | null; time_series_chart?: TimeSeriesChart | null; chart_style?: ChartStyle | null; figure_editable?: boolean }
export type ReportTableFormat = 'csv' | 'xlsx' | 'png'
export type ResultSource = { label: string; status: 'current' | 'historical' | 'missing' | 'unknown' }
export type ResultItem = PredictionContext & { index: number; title: string; source: string; sheet: string | null; time: string; has_report: boolean; has_graph: boolean }
export type Snapshot = DoeResultControls & PredictionContext & SavedResultFigures & { title: string; source: string; png: string | null; chart?: StoredChart | null; report: Block[]; cluster_writeback?: boolean; cluster_plot?: boolean; factor_writeback?: boolean; mca_export?: boolean; regression?: RegressionControls | null; rotatable?: boolean; pickable?: boolean; discriminant_prediction?: boolean; pca_chart?: PcaChartControls | null; time_series_chart?: TimeSeriesChart | null; chart_style?: ChartStyle | null; figure_editable?: boolean }
export type ParameterValue = number | boolean | string | null
export type Parameter = { id: string; label: string; type: 'number' | 'boolean' | 'select' | 'text'; default: ParameterValue; required?: boolean; choices?: string[]; visible_when?: { parameter: string; values: string[] } }
export type MixtureOperation = 'select' | 'evaluate' | 'augment' | 'improve'
export type MixtureRun = { id: string | number; protected: boolean; responses: Record<string, Cell> }
export type MixtureModification = {
  parent?: string; count?: number; criterion: 'd_optimal' | 'distance'; degree: number
  terms: string[]; distance_variables: string[]; allow_repeats: boolean; batch_id?: string
  locked_run_ids?: MixtureRun['id'][]; replaceable_run_ids?: MixtureRun['id'][]
  candidate_run_ids?: MixtureRun['id'][]; seed?: number; evaluation_budget?: number
}
export type MixtureModificationPreview = {
  snapshot?: string; summary: Record<string, unknown>; rows?: number; columns?: string[]; sample?: Cell[][]
}
export type MixtureComponent = { component_id: string; name: string; lower: number; upper: number }
export type MixtureVariable = { variable_id: string; name: string; low: number; high: number; unit: string | null }
export type MixtureOptions = {
  design_type: string; degree: number; process: MixtureVariable[]
  amount: (MixtureVariable & { fixed: number; levels: number[] | null }) | null
  constraints: string; seed: number; replicates: number
}
export type MixturePreview = { rows: number; counts: Record<string, number>; columns: string[]; sample: Cell[][] }
export type AnalysisGuide = Record<string, Record<string, { label: string; destinations: string[]; reason: string }[]>>
export type AnalysisOption = { id: string; label: string; columns: string[]; parameters: Parameter[]; optional_columns?: number; multiple_columns?: boolean; menu?: 'plot' }
export type ChartGroup = { label: string; points: string; rows: string }
export type ChartData = {
  trendlines?: Record<string, { settings: TrendSpec; curve: [number, number][]; text: string; count: number; r2: number | null }>
  x_label: string; y_label: string; points?: string; count: number; groups?: ChartGroup[]
  x_min?: number | null; x_max?: number | null; y_min?: number | null; y_max?: number | null
  x_ref?: number | null; y_ref?: number | null; grid?: boolean; show_legend?: boolean
  source_rows?: string; source?: string; source_snapshot?: string; style?: ChartStyle }
export type TrendData = { axis_ids?: number[]; guide_colors?: string[]; reference_colors?: Record<string, [string, string]>
  line_guides?: LineGuides; guide_means?: Record<string, string>
  data: string; count: number; dated: boolean; title: string; xlabel: string;
  legend: boolean; grid: boolean; axes: string[]; series: { name: string; axis: number }[]
  source_rows: string; source?: string; source_snapshot?: string; style?: ChartStyle }
export type StoredChart = { kind: 'scatter'; data: ChartData } | { kind: 'time_trend'; data: TrendData }
export type DisplaySettings = { column_widths: Record<string, number> }
export type CalculationAction = 'unstack' | 'sample' | 'random' | 'probability' | 'split_column' | 'stack_columns' | 'promote_headers'
  | 'sort_all' | 'sort_selected' | 'convert_headers'
export type CalculationOptions = {
  columns: number[]
  distribution: 'normal' | 'uniform' | 'binomial' | 'poisson'
  parameters: string[]
  count: number
  seed: string | null
  replace: boolean
  operation: 'density' | 'cdf' | 'ppf'
  constant: number
  output_column: string
  current_sheet: boolean
  keys: number[]
  ascending: boolean[]
  pattern: string
  replacement: string
  prefix: string
  case: 'keep' | 'lower' | 'upper'
}

export type ReshapeAction = 'counts' | 'aggregate' | 'crosstab' | 'pivot' | 'melt'
export type ReshapeOptions = {
  rows: number[]
  columns: number[]
  values: number[]
  functions: string[]
  mapped: boolean
  group_index: boolean
  margins: boolean
  variable: string
}
export type CombineOptions = {
  method: 'merge' | 'concat'
  left_keys: number[]
  right_keys: number[]
  suffixes: [string, string]
  how: 'inner' | 'outer' | 'left' | 'right'
  ignore_index: boolean
  verify_integrity: boolean
  replace_left: boolean
}
export type TransformAction = 'cells' | 'row' | 'window'
export type TransformOptions = {
  columns: number[]
  cells: [number, number, number, number] | null
  constant: number
  output_name: string
  suffix: string
  inplace: boolean
  window: number
  window_type: string
  operation: 'rolling window' | 'expanding' | 'shift'
}
export type WorksheetTextOptions = {
  cells: [number, number, number, number] | null
  justify: 'left' | 'right'
  header: boolean
  index: boolean
  sparsify: boolean
  na_rep: string
  max_cols: number
}
export type WorksheetTextPreview = {
  text: string
  rows: number
  columns: number
  preview_rows: number
  preview_columns: number
}
export type FormulaItem = { column: string; expression: string; stale: boolean; error: string;
  warning: string; sources: string[] }
export type FormulaInfo = { auto: boolean; items: FormulaItem[] }
export type PiConfigInfo = { config_path: string; loaded: boolean; exists: boolean; server: string; user: string;
  password_set: boolean; sdk: string; missing: boolean; connection_revision: string | null }
export type LayoutSettings = {
  name: string; title: string; width: number; height: number; margin: number
  gap_x: number; gap_y: number; background: string; numbered: boolean; rows: number; columns: number
}
export type LayoutState = LayoutSettings & { cells: Record<string, string>; preview: string; bounds: [number, number, number, number][] }
export type LayoutOptions = { names: string[]; graphs: ResultItem[]; defaults: LayoutSettings
  page_sizes: Record<string, [number, number]>; grid_sizes: [number, number][] }
export type PlotSource = { kind: 'pca'; name: string; snapshot: string }
  | { kind: 'chart' | 'cluster' | 'image'; index: number; id: string; snapshot?: string }
export type NewSheet = { name: string; datasets: Dataset[] }
export type DesignFactor = { id: string; name: string }
export type DesignOperation = 'reorder' | 'rerandomize' | 'renumber' | 'replicate'
export type DesignModificationOptions = { seed: number | null; can_reorder: boolean; can_rerandomize: boolean
  can_renumber: boolean; can_replicate: boolean; design_type: string; unavailable_reason: string | null; runs: number }
export type DesignModification = { order?: 'standard' | 'run'; seed?: number; count?: number }
export type DesignModificationPreview = { rows: number[]; blocks: (number | null)[]; changed: number
  before: [string, number][]; after: [string, number][] }
export type PredictionFactor = DesignFactor & {
  low: number | string | null; high: number | string | null; unit: string | null
  levels: (number | string)[]; default: number | string
}
export type CustomDesign = {
  design_type: 'custom_factorial' | 'custom_screening' | 'custom_rsm'
  factors: { factor_id: string; name: string; column: string; low: number | null; high: number | null;
    factor_type?: 'categorical'; levels?: string[]; level_type?: 'text' | 'numeric' }[]
  response: string
  columns: Record<string, string>
  design_id?: string
  model_terms: string[]
}
export type ImprovementRun = { id: string | number; protected: boolean }
export type ImprovementInputs = { parent_design_id: string; runs: ImprovementRun[]; candidates: ImprovementRun[] }
export type ImprovementPreview = { parent_design_id: string; candidate_design_id: string;
  parent_n: number; current_n: number; locked_n: number; replaceable_n: number; replaced_n: number;
  parent_rank: number; rank: number; p: number; parent_logdet: number; current_logdet: number;
  evaluations: number; evaluation_budget: number; stop_reason: string; seed: number
  candidate_to_replaced_parent: (string | number)[][] }
export type AugmentationOptions = {
  design_type: string
  factors: { id: string; name: string; low: number | null; levels: (number | string)[] }[]
}
export type DesignPoint = 'factorial' | 'center' | 'axial' | 'edge'
export type OptimalCriterion = 'd_optimal' | 'distance'
export type OptimalDesignPreview = {
  summary: { candidates: number; count: number; method?: string; rank: number; p: number;
    logdet: number | null; evaluations?: number; exact_budget?: number; stop_reason?: string;
    estimable: boolean; global_optimum_proven?: boolean }
  columns: string[]; sample: Cell[][]
}
export type CustomDesignSummary = {
  n: number; factor_count: number; rank?: number; p?: number; terms?: string[]
}

export type FoldoverPreview = {
  rows: number[]; source_run: string; added_run: string
  settings: { factor: string; before: Cell; after: Cell }[]
  resolution?: (number | null)[]; rank?: number[]; blocks?: number[]
  main_rank?: number[]; joint_rank?: number[]; confounding_reduced?: boolean
  complete?: number[]; partial?: number[]; estimable?: number[]; unestimable?: number[]
  removed_aliases?: string[]; added_aliases?: string[]
}
export type ContinuousFactor = { factor_id: string; name: string; low: number; high: number; unit?: string }
export type CategoricalFactor = {
  factor_id: string; name: string; level_type: 'text' | 'numeric'; levels: (string | number)[]; unit?: string
}
export type RsmDesignFamily = 'central_composite' | 'box_behnken'
export type SplitPlotFactor = (ContinuousFactor | CategoricalFactor) & {
  randomization_role: 'hard_to_change' | 'easy_to_change'
}
export type TaguchiFactor = CategoricalFactor & { role: 'control' | 'noise' | 'signal'; column?: number }
export type TaguchiArray = { id: string; runs: number; columns: { number: number; levels: number }[] }
export type TaguchiOptions = { array_id: string; kind: 'static' | 'dynamic'; noise_array_id: string | null
  seed: number; replicates: number }
export type TaguchiPreview = { rows: number; control_runs: number; columns: string[]; sample: Cell[][] }
export type RsmDesignOptions = {
  seed: number; replicates: number; center_points: number | null; blocks: number | null;
  ccd_type: 'CCF' | 'CCC'; fraction: 'full' | 'half' | 'quarter' | 'eighth'; measured: boolean
}
export type RsmDesignPreview = {
  rows: number; alpha: number | null; blocks: number | null; points: Record<string, number>
  axial: { factor: string; unit: string | null; levels: (number | string)[] }[]
  columns: string[]; sample: Cell[][]
  whole_plots?: number; subplots?: number; whole_df?: number; subplot_df?: number
  resolution?: number | null; relations?: string[]; aliases?: string[]; confounded_effects?: string[]
}
export type AnomalyOptions = {
  mode: 'mark' | 'blank' | 'interpolate'
  limit?: number | ''
  spike?: { amplitude: number | ''; minutes: number | ''; tolerance: number | '' }
  segment?: { zero?: number; lower?: number; upper?: number; minutes: number | ''
    before: number | ''; after: number | ''; merge: number | '' }
  freeze?: { tolerance: number | ''; minutes: number | '' }
}
export type AnomalyPreview = {
  token: string; png: string; summary: string; outputs: string[]; flagged: number; filled: number; utc: boolean
  sample: { row: number; time: string; raw: number; marker: string; value: number | null }[]
}
export type AnomalyWrite = NewSheet & { summary: string; outputs: string[] }
export type TimeFilter = { column: number; method: string; parameters: Record<string, string | number> }
export type TimeOptions = { time_column: number | null; rules: string[]; aggregations: string[];
  methods: { id: string; label: string; defaults: Record<string, string | number> }[] }
export type QueryCondition = [number, string, string, string, 'AND' | 'OR' | 'NOT']
export type QueryResult = { count: number; first?: number | null; row_mask?: string; datasets: Dataset[] }
export type SubsetCondition = [number, string, string, string]

export interface DesktopApi {
  datasets(): Promise<Dataset[]>
  exit_app(): Promise<boolean>
  navigator_width?(): Promise<number | null>
  set_navigator_width?(width: number): Promise<boolean>
  discriminant_model_info(): Promise<{ columns: string[]; method: string }>
  pca_model_available(): Promise<boolean>
  pca_model_info(): Promise<{ columns: string[]; n_components: number }>
  pca_score_chart(name: string, training: boolean, components: number[], missing: string): Promise<
    ChartData & { source_rows: string; source?: string; source_snapshot?: string }>
  pca_source_row(name: string, snapshot: string, row: number): Promise<number>
  load_pca_model(): Promise<{ columns: string[]; n_components: number } | null>
  save_pca_model(): Promise<boolean>
  new_project(): Promise<boolean>
  open_project(): Promise<Dataset[] | null>
  active_sheet(): Promise<string | null>
  proportion_fit_levels(name: string, columns: number[], summarized: boolean): Promise<{ label: string; count: number | string }[]>
  regression_response_levels(name: string, column: number): Promise<string[]>
  project_navigation(): Promise<{ visible: boolean; selected: number | null }>
  save_project(saveAs?: boolean, activeSheet?: string, navigation?: { visible: boolean; selected: number | null }): Promise<boolean>
  choose_import(advanced?: boolean, kind?: 'csv' | 'excel'): Promise<{ csv: CsvOptions | null } | null>
  import_file(options: CsvOptions | null): Promise<Dataset[] | { csv: CsvOptions }>
  csv_preview(options: CsvOptions): Promise<{ headers: string[]; rows: Cell[][] }>
  export_dataset(name: string, format: string): Promise<boolean>
  export_dataset_dialog(name: string): Promise<boolean>
  schema(name: string): Promise<Column[]>
  display_settings(name: string, activate?: boolean): Promise<DisplaySettings>
  set_column_widths(name: string, widths: Record<string, number>): Promise<DisplaySettings>
  query_sheet(name: string, expression: string, conditions: QueryCondition[], showOnly: boolean): Promise<QueryResult>
  filter_sheet(name: string, column: number, text: string, operator?: string, upper?: string): Promise<Dataset[]>
  sort_sheet(name: string, column: number | number[], ascending: boolean): Promise<void>
  rename_column(name: string, column: number, newName: string): Promise<Column[]>
  duplicate_selected_rows(name: string, row: number, count: number): Promise<Dataset[]>
  find_cells(name: string, query: string, caseSensitive: boolean, offset: number, limit: number): Promise<CellMatchPage>
  replace_cells(name: string, query: string, replacement: string, caseSensitive: boolean): Promise<number>
  copy_cells(name: string, row: number, column: number, height: number, width: number): Promise<void>
  copy_table(name: string): Promise<void>
  paste_cells(name: string, row: number, column: number, height: number, width: number, exact?: boolean): Promise<Column[]>
  paste_with_header(name: string, column: number): Promise<Dataset[]>
  delete_cells_up(name: string, row: number, column: number, height: number, width: number,
                  wholeColumns: boolean): Promise<Dataset[] | null>
  clear_cells(name: string, row: number, column: number, height: number, width: number): Promise<Column[]>
  fill_down(name: string, row: number, column: number, height: number, width: number): Promise<Column[]>
  design_analysis_method(name: string, entry: string): Promise<string>
  preview_plot_builder(name: string, rows: [number, number] | null, kind: string,
    x: number | null, ys: number[], group: number | null, options: Record<string, ParameterValue | LineAxes | TrendSpecs | LineGuides | DistributionOptions>): Promise<string>
  save_plot_builder(name: string, columns: number[], options: Record<string, ParameterValue | LineAxes | TrendSpecs | LineGuides | DistributionOptions>, encoded: string, request?: LinePlotRequest): Promise<number>
  preview_distribution(request: Record<string, unknown>, options: DistributionOptions): Promise<string>
  matrix_scatter(index: number, resultId: string, token: string, row: number, column: number): Promise<number>
  preview_line_guides(request: Record<string, unknown>, specs: LineGuides): Promise<GuidePreview>
  create_line_plot(name: string, columns: number[], options: Record<string, ParameterValue | LineGuides>, settings: LineAxes): Promise<number>
  edit_cell(name: string, row: number, column: number, value: string): Promise<Column[]>
  insert_rows(name: string, row: number, count: number, duplicate: boolean): Promise<Dataset[]>
  delete_rows(name: string, row: number, count: number): Promise<Dataset[]>
  append_column(name: string, newName: string): Promise<{ datasets: Dataset[]; columns: Column[] }>
  edit_history(name: string, redo: boolean): Promise<boolean>
  define_formula(name: string, column: number, newColumn: string, expression: string, link: boolean): Promise<Dataset[]>
  formula_info(name: string): Promise<FormulaInfo>
  delete_formula(name: string, column: string): Promise<FormulaInfo>
  set_formula_auto(name: string, auto: boolean): Promise<FormulaInfo>
  recalculate_formulas(name: string): Promise<FormulaInfo>
  rename_sheet(name: string, newName: string): Promise<Dataset[]>
  remove_sheet(name: string): Promise<Dataset[] | null>
  new_sheet(copyFrom?: string): Promise<NewSheet>
  create_two_level_design(factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
                          centerPoints: number, generators: string[], blockReplicates?: boolean,
                          confounded?: string): Promise<NewSheet>
  preview_two_level_design(factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
                           centerPoints: number, generators: string[], blockReplicates: boolean,
                           confounded: string): Promise<RsmDesignPreview>
  create_general_factorial_design(factors: CategoricalFactor[], responses: string[], seed: number,
                                  replicates: number, blockReplicates: boolean): Promise<NewSheet>
  create_plackett_burman_design(factors: (ContinuousFactor | CategoricalFactor)[], responses: string[],
                               runCount: number, seed: number, replicates: number, centerPoints: number,
                               blockReplicates: boolean): Promise<NewSheet>
  create_definitive_screening_design(factors: (ContinuousFactor | CategoricalFactor)[], responses: string[],
                                     seed: number, replicates: number, blocks: number, centerPoints: number): Promise<NewSheet>
  preview_general_factorial_design(...args: Parameters<DesktopApi['create_general_factorial_design']>): Promise<RsmDesignPreview>
  preview_plackett_burman_design(...args: Parameters<DesktopApi['create_plackett_burman_design']>): Promise<RsmDesignPreview>
  preview_definitive_screening_design(...args: Parameters<DesktopApi['create_definitive_screening_design']>): Promise<RsmDesignPreview>
  create_rsm_design(family: RsmDesignFamily, factors: (ContinuousFactor | CategoricalFactor)[],
                    responses: string[], options: RsmDesignOptions): Promise<NewSheet | null>
  preview_rsm_design(family: RsmDesignFamily, factors: (ContinuousFactor | CategoricalFactor)[],
                     responses: string[], options: RsmDesignOptions): Promise<RsmDesignPreview>
  create_split_plot_design(factors: SplitPlotFactor[], responses: string[], seed: number, blocks: number): Promise<NewSheet>
  preview_split_plot_design(factors: SplitPlotFactor[], responses: string[], seed: number, blocks: number): Promise<RsmDesignPreview>
  taguchi_arrays(): Promise<TaguchiArray[]>
  preview_taguchi_design(factors: TaguchiFactor[], responses: string[], options: TaguchiOptions): Promise<TaguchiPreview>
  create_taguchi_design(factors: TaguchiFactor[], responses: string[], options: TaguchiOptions): Promise<NewSheet>
  mixture_design_sources(): Promise<string[]>
  mixture_design_inputs(name: string): Promise<{ variables: string[]; runs: MixtureRun[] }>
  modify_mixture_design(candidate: string, operation: MixtureOperation, options: MixtureModification): Promise<MixtureModificationPreview>
  modify_mixture_design(candidate: string, operation: MixtureOperation, options: MixtureModification, snapshot: string): Promise<NewSheet>
  preview_mixture_design(components: MixtureComponent[], responses: string[], options: MixtureOptions): Promise<MixturePreview>
  create_mixture_design(components: MixtureComponent[], responses: string[], options: MixtureOptions): Promise<NewSheet>
  create_taguchi_confirmation(name: string, column: number, parameters: Record<string, ParameterValue>,
                              snapshot: string): Promise<NewSheet>
  design_analysis_options(name: string, family: string): Promise<{
    factors: DesignFactor[]; responses: string[]; design_type?: string; model_order?: number
    ss_types?: string[]
    prediction_factors?: PredictionFactor[]
    mixture_components?: string[]
    mixture_objectives?: Record<string, [number, number]>
    mixture_model?: { response: string; degree: number; terms: string }
    taguchi_interactions?: [string, string][]
    taguchi_kind?: 'static' | 'dynamic'
    taguchi_analysis?: Record<string, ParameterValue>
    overlay_ranges?: Record<string, [number, number]>
    overlay_responses?: string[]
    overlay_fixed?: Record<string, number>
    overlay_categories?: Record<string, string | number>
  }>
  design_augmentation_options(name: string): Promise<AugmentationOptions>
  augment_design(name: string, candidates: Record<string, string | number>[], count: number,
    batchId: string, criterion: OptimalCriterion | 'manual', pointTypes: DesignPoint[]): Promise<NewSheet>
  design_improvement_options(): Promise<string[]>
  design_improvement_inputs(name: string): Promise<ImprovementInputs>
  improve_design(parent: string, candidate: string, locked: ImprovementRun['id'][], replaceable: ImprovementRun['id'][],
    candidates: ImprovementRun['id'][], seed: number, budget: number, preview: true): Promise<ImprovementPreview>
  improve_design(parent: string, candidate: string, locked: ImprovementRun['id'][], replaceable: ImprovementRun['id'][],
    candidates: ImprovementRun['id'][], seed: number, budget: number, preview?: false): Promise<NewSheet>
  select_optimal_design(name: string, count: number, criterion: OptimalCriterion, seed: number, terms: string[], preview: true): Promise<OptimalDesignPreview>
  select_optimal_design(name: string, count: number, criterion: OptimalCriterion, seed: number, terms: string[], preview?: false): Promise<NewSheet>
  define_custom_design(name: string, settings: CustomDesign, preview: true): Promise<CustomDesignSummary>
  define_custom_design(name: string, settings: CustomDesign, preview?: false): Promise<NewSheet>
  foldover_options(name: string): Promise<DesignFactor[]>
  foldover_preview(name: string, factors: string[]): Promise<FoldoverPreview>
  foldover_design(name: string, factors: string[]): Promise<NewSheet>
  design_modification_options(name: string): Promise<DesignModificationOptions>
  preview_design_modification(name: string, operation: DesignOperation,
                              options: DesignModification): Promise<DesignModificationPreview>
  modify_design(name: string, operation: DesignOperation, options: DesignModification): Promise<NewSheet>
  time_processing_options(name: string): Promise<TimeOptions>
  inspect_time_column(name: string, column: number | null, anomalies?: boolean): Promise<{ messages: string[]; numeric_columns: number[] }>
  time_anomalies(name: string, column: number | null, variable: number, options: AnomalyOptions): Promise<AnomalyPreview>
  time_anomalies(name: string, column: number | null, variable: number, options: AnomalyOptions,
    preview_token: string): Promise<AnomalyWrite>
  preview_time_processing(name: string, column: number | null, rule: string, aggregation: string,
                          filters: TimeFilter[], variable?: number): Promise<{ messages: string[]; png: string | null }>
  process_time_dataset(name: string, column: number | null, rule: string, aggregation: string,
                       filters: TimeFilter[]): Promise<NewSheet & { messages: string[] }>
  export_time_processing(name: string, column: number | null, rule: string, aggregation: string,
                         filters: TimeFilter[], format: 'csv' | 'xlsx'): Promise<string[] | null>
  subset_sheet(name: string, columns: number[], rows: string | null, conditions: SubsetCondition[],
               matchAll: boolean, exclude: boolean): Promise<NewSheet>
  worksheet_info(name: string): Promise<string>
  worksheet_text(name: string, options: WorksheetTextOptions): Promise<WorksheetTextPreview>
  export_worksheet_text(name: string, options: WorksheetTextOptions): Promise<string | null>
  worksheet_quality(name: string): Promise<string[]>
  clean_dataset(name: string, options: SheetCleaning, preview: boolean): Promise<NewSheet & { rows: number; columns: number }>
  convert_worksheet_columns(name: string, action: ConversionAction, columns: number[], options: ConversionOptions): Promise<NewSheet>
  transform_worksheet(name: string, action: TransformAction, method: string, options: TransformOptions): Promise<NewSheet>
  find_duplicate_rows(name: string, columns: number[], keep: 'first' | 'last', remove: boolean): Promise<DuplicateRows>
  reshape_dataset(name: string, action: ReshapeAction, options: ReshapeOptions): Promise<NewSheet>
  preview_promoted_headers(name: string): Promise<HeaderPreview>
  calculate_worksheet(name: string, action: CalculationAction, options: CalculationOptions): Promise<NewSheet>
  split_sheet(name: string, columns: number[]): Promise<NewSheet>
  combine_datasets(left: string, right: string, options: CombineOptions): Promise<NewSheet>
  merge_sheets(left: string, right: string, leftColumns: number[], rightColumns: number[],
               keys: [number[], number[]] | null, how: string): Promise<NewSheet & { counts: number[] }>
  page(name: string, row: number, rows: number, col: number, cols: number): Promise<Cell[][]>
  cause_columns_csv(name: string, columns: number[]): Promise<string>
  grid_page(name: string, row: number, rows: number, col: number, cols: number, search?: CellSearch): Promise<GridPage>
  worksheet_index(name: string, operation: IndexOperation, value?: string | boolean): Promise<Dataset[]>
  format_cells(name: string, row: number, col: number, rows: number, cols: number,
    mode: 'color' | 'values' | 'clear' | 'align', color?: string): Promise<DisplaySettings>
  open_help(): Promise<void>
  error_log(): Promise<string>
  license_text(): Promise<string>
  analysis_guide(): Promise<AnalysisGuide>
  analysis_options(): Promise<AnalysisOption[]>
  workspace_displayed(ready: boolean): Promise<void>
  analyze(name: string, method: string, columns: number[], parameters: Record<string, ParameterValue | LineGuides>,
          fitIndex?: number): Promise<Analysis | null>
  analyze_with_charts(name: string, method: string, columns: number[], parameters: Record<string, ParameterValue>,
                     chartKinds: string[]): Promise<Analysis | null>
  rotate_result(index: number, azimuthDelta: number, elevationDelta: number): Promise<string>
  pick_result(index: number, x: number, y: number): Promise<{ name: string; rows: number[] } | null>
  cancel_analysis(): Promise<boolean>
  scatter(name: string, x: number, y: number, group?: number | null,
          options?: Record<string, ParameterValue>): Promise<ChartData>
  preview_scatter_trends(request: Record<string, unknown>, specs: TrendSpecs): Promise<ScatterPreview>
  create_scatter(name: string, x: number, y: number, group?: number | null,
                 options?: Record<string, ParameterValue | TrendSpecs>): Promise<number>
  plot_region_rows(index: number, id: string, bounds: number[]): Promise<{ rows: number[]; snapshot: string }>
  plot_rows_to_sheet(source: PlotSource, rows: number[], exclude: boolean): Promise<NewSheet>
  plot_source_row(name: string, snapshot: string, row: number): Promise<number>
  result_plot_source(index: number, resultId: string, snapshot: string, row: number): Promise<{ name: string; row: number }>
  save_scatter(name: string, x: number, y: number, png: string, group?: number | null,
               parameters?: Record<string, ParameterValue>): Promise<number>
  time_trend(name: string, columns: number[], parameters: Record<string, ParameterValue>): Promise<TrendData>
  create_time_trend(name: string, columns: number[], parameters: Record<string, ParameterValue | LineGuides>): Promise<number>
  comparison_time_columns(name: string): Promise<number[]>
  time_trend_options(name: string): Promise<{ time_column: string | null; numeric_columns: number[] }>
  save_time_trend(name: string, columns: number[], parameters: Record<string, ParameterValue>, png: string): Promise<number>
  layout_options(): Promise<LayoutOptions>
  layout_state(name: string): Promise<LayoutState>
  configure_layout(name: string | null, settings: LayoutSettings): Promise<string>
  edit_layout_cell(name: string, action: 'add' | 'move' | 'remove', target: number, source?: number): Promise<void>
  remove_layout(name: string): Promise<void>
  copy_layout(name: string, dpi: number): Promise<void>
  export_layout(name: string, dpi: number, format: 'pdf' | 'png'): Promise<string | null>
  remove_result(index: number): Promise<ResultItem[]>
  export_sheet_reports(name: string): Promise<string | null>
  export_project_graphs(): Promise<string | null>
  result_history(): Promise<ResultItem[]>
  clear_graphs(): Promise<ResultItem[]>
  write_factor_scores(index: number): Promise<NewSheet>
  export_mca_result(index: number): Promise<boolean>
  write_cluster_assignments(index: number): Promise<NewSheet>
  cluster_plot_data(index: number): Promise<ChartData>
  cluster_plot_locate(index: number, row: number): Promise<{ name: string; row: number }>
  result_snapshot(index: number): Promise<Snapshot>
  result_source?(index: number): Promise<ResultSource>
  result_figure(index: number, figureId: string): Promise<string>
  export_result_figure(index: number, figureId: string): Promise<boolean>
  update_regression_result(index: number, chart: string, predictionSheet: string | null, predictionWeight: string | null): Promise<Snapshot>
  update_pca_chart(index: number, options: PcaChartOptions): Promise<Snapshot>
  update_optimization_chart(index: number, options: OptimizationChartOptions): Promise<Snapshot>
  update_time_series_chart(index: number, chart: string): Promise<Snapshot>
  chart_style_controls(index: number, figureId: string, resultId: string): Promise<ChartStyleControls>
  update_result_figure_style(index: number, figureId: string, style: ChartStyle, resultId?: string,
                             figureToken?: string): Promise<Snapshot>
  update_chart_style(index: number, style: ChartStyle, resultId?: string, figureToken?: string): Promise<Snapshot>
  result_table_page(index: number, block: number, offset: number, limit: number): Promise<string[][]>
  export_result_table(index: number, block: number, format: ReportTableFormat): Promise<string | null>
  copy_result_table(index: number, block: number): Promise<void>
  result_table_to_dataset(index: number, block: number): Promise<NewSheet>
  export_result(index: number, image: boolean): Promise<boolean>
  export_chart_image(encoded: string): Promise<boolean>
  pi_config(): Promise<string>
  pi_config_info(): Promise<PiConfigInfo>
  save_pi_connection(server: string, user: string, password: string, configPath?: string, sdk?: string): Promise<PiConfigInfo>
  set_pi_config(configPath: string): Promise<PiConfigInfo>
  choose_pi_config(): Promise<string | null>
  import_pi(tags: string[], start: string, end: string, interval: string): Promise<Dataset[]>
  read_pi(requestId: string, tags: string[], start: string, end: string, interval: string, configPath?: string): Promise<boolean>
  commit_pi(requestId: string): Promise<Dataset[] | null>
  cancel_pi(requestId: string): Promise<boolean>
  search_pi(mask: string, configPath?: string): Promise<{ tags: string[]; count: number; truncated: boolean; message: string }>
}

declare global {
  interface Window {
    pywebview?: { api: DesktopApi }
  }
}

export async function desktop() {
  if (!window.pywebview?.api) {
    await new Promise<void>(resolve => window.addEventListener('pywebviewready', () => resolve(), { once: true }))
  }
  return window.pywebview!.api
}
