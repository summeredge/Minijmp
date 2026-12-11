import type { AnalysisOption } from './bridge'

type Field = AnalysisOption['parameters'][number]
type CheckRow = { ids: readonly string[]; checks: string }
type SemanticRow = string | readonly [string, string] | {
  ids: readonly string[]; checks?: string; wideReason?: string
}
const checks = (label: string, ...ids: string[]): CheckRow => ({ ids, checks: label })
const wide = (id: string, reason: string): SemanticRow => ({ ids: [id], wideReason: reason })
type Layout = [title: string, rows: readonly SemanticRow[], collapsible?: boolean, explicitRows?: boolean]
const rows = (title: string, ...entries: SemanticRow[]): Layout => [title, entries, false, true]

const density = rows('密度显示', 'kde', 'kde_only')
const bins = rows('分箱', ['bins', 'binwidth'])
const xAxis = rows('横轴', 'xlabel', ['x_min', 'x_max'], 'margin')
const legendGrid = checks('图例与网格', 'legend', 'grid')
const shownLegendGrid = checks('图例与网格', 'show_legend', 'grid')
// These confirmed legacy charts have one legend and one grid on the same chart.
// Leave all other fields in the legacy flow, including time/axis conditions.
const legacyPlotDisplay: Readonly<Record<string, CheckRow | undefined>> = {
  time_trend: legendGrid,
  plot_ecdf: legendGrid,
  plot_bubble: legendGrid,
  orthogonal_fit: shownLegendGrid,
  linear_fit: shownLegendGrid,
}
const histogramStyle = rows('样式', legendGrid, 'palette')
const groupedHistogram = [
  rows('数据呈现', 'stat', ['multiple', 'element']), bins, density, xAxis, histogramStyle,
]
const axisLabels = ['xlabel', 'ylabel'] as const
const yBounds = ['y_min', 'y_max'] as const
const xBounds = ['x_min', 'x_max'] as const
const referenceLabels = checks('参考线标注', 'reference_labels')
const plotDisplay = checks('参考线与图形显示', 'reference_labels', 'legend', 'grid')
const categoryAxes = rows('坐标轴与参考线', axisLabels, yBounds,
  wide('references', '可输入多条参考线的数值序列'), referenceLabels, 'log_y', 'native_scale')
const categoryStyle = rows('图形样式', legendGrid, 'palette')
const categoricalCount = [
  rows('计数设置', 'stat'), rows('坐标轴与参考线', axisLabels, yBounds, 'references', plotDisplay, 'palette'),
]
const lineLayout = [rows('图形', axisLabels, yBounds, 'references', plotDisplay, 'palette')]
const boxAppearance = rows('箱体、须与异常值', 'whiskers', 'hide_outliers', 'gap')
const swarm: Layout = ['蜂群散点', [checks('蜂群散点显示', 'swarm', 'swarm_only'), 'swarm_size', 'dodge'], true, true]

const regression: Layout[] = [
  ['模型项', ['categorical', 'selection', 'criterion', 'degree', 'interactions', 'terms', 'reference', 'order', 'link', 'n_components', 'max_components', 'cv', 'scale', 'formula', 'initial']],
  ['拟合设置', ['alpha', 'missing']],
  ['诊断与图形', ['diagnostics', 'chart'], true],
  ['预测数据', ['prediction_dataset', 'prediction_weight'], true],
]
const regressionDisclosures: Layout[] = [
  ['拟合设置', ['alpha', 'missing'], true],
  ['诊断与图形', ['diagnostics', 'chart'], true],
  ['预测数据', ['prediction_dataset', 'prediction_weight'], true],
]
const regressionPilot: Layout[] = [
  ['响应类别与链接', ['reference', 'order', 'link']],
  ['模型项', ['categorical', 'selection', 'criterion', 'degree', 'interactions', 'terms', 'n_components', 'max_components', 'cv', 'scale'], true],
  ...regressionDisclosures,
]
const control: Layout[] = [
  ['数据与子组设置', ['input_kind', 'missing']],
  ['基线与控制限', ['baseline', 'mean', 'sigma', 'k', 'span', 'estimate', 'pooled', 'ewma_lambda', 'ewma_width', 'cusum_k', 'cusum_h', 'confidence', 'width', 'probability', 'distribution', 'scale', 'shape', 'chart', 'limit_mode', 'alpha']],
  ['图形显示', ['xlabel', 'max_labels', 'ylabel', 'ylabel2', 'references', 'references2', 'all_lines']],
  ['判异规则', ['rules']],
]
const capability: Layout[] = [
  ['数据与子组设置', ['subgroup_size', 'cutoff', 'missing']],
  ['规格限', ['lsl', 'usl', 'target']],
  ['分布与变换', ['distribution', 'transform', 'fixed_lambda', 'allow_no_specs']],
  ['估计', ['confidence', 'k']],
  ['图形', ['sixpack', 'recent']],
]
const layouts: Record<string, Layout[]> = {
  histogram: [rows('数据呈现与拟合', ['stat', 'distribution']), bins, xAxis, histogramStyle],
  histogram_grouped: groupedHistogram,
  histogram_wide: groupedHistogram,
  histogram_xy: [bins, xAxis, rows('纵轴', 'ylabel', yBounds), histogramStyle],
  scatter: [rows('坐标轴与参考线', axisLabels, xBounds, yBounds, ['x_ref', 'y_ref'],
    shownLegendGrid)],
  one_way_anova: [['检验设置', ['alpha', 'comp_mean']], ['图形', ['show_plot', 'show_grid'], true],
    ['坐标轴与参考线', ['xlabel', 'ylabel', 'y_min', 'y_max', 'y_ref', 'y_ref_label'], true]],
  one_way_anova_columns: [['检验设置', ['alpha', 'comp_mean']], ['图形', ['show_plot', 'show_grid'], true],
    ['坐标轴与参考线', ['xlabel', 'ylabel', 'y_min', 'y_max', 'y_ref', 'y_ref_label'], true]],
  multi_variance: [['检验设置', ['bartlett', 'mc', 'alpha']]],
  describe_multiple: [
    rows('统计量 · 样本规模与总量', ['N', 'Sum']),
    rows('统计量 · 位置与分位数', ['Mean', 'Median'], ['Minimum', 'Maximum'],
      ['First Quartile', 'Third Quartile'], ['Mode', 'N of Mode']),
    rows('统计量 · 离散与均值精度', ['Standard Deviation', 'Variance'],
      ['Range', 'Interquartile Range'], ['Coefficient of Variation', 'SE of Mean']),
    rows('统计量 · 分布形状', ['Skewness', 'Kurtosis']),
  ],
  correlation: [
    rows('相关系数', checks('相关计算方法', 'pearson', 'spearman', 'kendall', 'hoeffding'), 'alpha'),
    rows('图形与坐标轴', 'scatter', checks('椭圆显示', 'ellipse', 'red_ellipse'), 'ax_margin',
      axisLabels, xBounds, yBounds, shownLegendGrid),
  ],
  correlation_matrix: [['相关系数', ['pearson', 'spearman', 'kendall', 'hoeffding', 'alpha', 'ellipse', 'red_ellipse']],
    ['图形标注', ['ax_margin', 'ylabel_0deg', 'xlabel_45deg', 'xtick_45deg'], true]],
  cluster_observations: [['聚类设置', ['metric', 'method', 'cut', 'threshold', 'scale']]],
  cluster_variables: [['聚类设置', ['metric', 'method', 'cut', 'threshold', 'scale']]],
  factor_analysis: [['因子设置', ['factors', 'method', 'rotation']]],
  discriminant_analysis: [['判别设置', ['method', 'prior', 'loo']]],
  correspondence: [['输入', ['input', 'row_label']]],
  gage_rr_crossed: [['量具 R&R 设置', ['mode', 'inter', 'alpha', 'hist_std', 'spec_gap']], ['图形', ['ylabel'], true]],
  gage_rr_nested: [['量具 R&R 设置', ['hist_std']]],
  attribute_agreement: [['一致性设置', ['trial_column', 'standard_column', 'scale', 'order', 'confidence']],
    ['图形标注', ['title', 'xlabel', 'ylabel'], true]],
  multi_vari: [['图形', ['raw', 'legend', 'title', 'xlabel', 'ylabel']]],
  run_chart: [['判异与图形', ['size', 'statistic', 'alpha', 'title', 'xlabel', 'ylabel']]],
  pareto: [['阈值与图形', ['threshold', 'max_categories', 'reference', 'title', 'xlabel', 'ylabel']]],
  box_wide: [categoryAxes, categoryStyle, boxAppearance, swarm],
  spc_xbar_wide: control, spc_r_wide: control, spc_s_wide: control, spc_xbar_r_wide: control,
  spc_xbar_s_wide: control, spc_median_wide: control, spc_t2: control,
  count_grouped: categoricalCount, count_wide: categoricalCount,
  line: lineLayout, line_wide: lineLayout,
  pca: [['模型', ['scaling']], ['选项', ['missing', 'cv_folds'], true], ['图形', ['chart', 'confidence', 'pc_x', 'pc_y'], true]],
  pca_projection: [['投影', ['missing']]],
  cpk: [['规格限', ['lsl', 'usl', 'target']], ['显示', ['show_within', 'xlabel', 'show_spec', 'show_legend']]],
  doe_two_level: [['模型', ['order']], ['图形', ['plot_kind']]],
  doe_continuous_rsm: [['模型项', ['use_blocks']], ['图形', ['main_factor']]],
  doe_binary: [['模型', ['order']], ['图形', ['main_factor']]],
  doe_dsd_selection: [['自动选择模型', ['selection_method', 'criterion', 'alpha_enter', 'alpha_remove', 'candidates', 'initial', 'forced', 'max_steps']],
    ['图形', ['contrast', 'main_factor', 'interaction_factor', 'effect_plot']]],
  two_sample_t: [['检验设置', ['d0', 'alpha', 'pooled']]],
  box_grouped: [categoryAxes, categoryStyle, boxAppearance, swarm],
  box_hue: [categoryAxes, categoryStyle, boxAppearance, swarm],
}

type FormRow = {
  kind: 'legacy' | 'standard' | 'wide' | 'checks'
  fields: Field[]
  checkLabel?: string
  wideReason?: string
}
type FormGroup = {
  title: string; fields: Field[]; rows: FormRow[]; collapsible: boolean; placement: Record<string, string>
}

function legacyGroup(title: string, fields: Field[], collapsible = false, display?: CheckRow): FormGroup {
  const members = display?.ids.flatMap(id => fields.filter(field => field.id === id && field.type === 'boolean')) ?? []
  if (!members.length) return { title, fields, rows: [{ kind: 'legacy', fields }], collapsible, placement: {} }
  const ordinary = fields.filter(field => !members.includes(field))
  const rows: FormRow[] = ordinary.length ? [{ kind: 'legacy', fields: ordinary }] : []
  rows.push({ kind: 'checks', fields: members, checkLabel: display?.checks })
  return { title, fields: [...ordinary, ...members], rows, collapsible, placement: {} }
}

function rowDescription(entry: SemanticRow): { ids: readonly string[]; checks?: string; wideReason?: string } {
  if (typeof entry === 'string') return { ids: [entry] }
  if ('ids' in entry) return entry
  return { ids: entry }
}

export function analysisFormGroups(method: string, fields: Field[]): FormGroup[] {
  if (method === 'distribution_probability_comparison') {
    const left = fields.filter(field => field.id.endsWith('_1'))
    const right = fields.filter(field => field.id.endsWith('_2'))
    return [legacyGroup('对比分布', Array.from({ length: Math.max(left.length, right.length) },
      (_, row) => [left[row], right[row]]).flat().filter(Boolean))]
  }
  const layout: Layout[] | undefined = method === 'spc_i_mr' ? [
    ['基线与控制限', ['mean', 'sigma', 'k', 'span'], true],
    ['图形显示', ['xlabel', 'max_labels', 'ylabel', 'ylabel2', 'references', 'references2', 'all_lines'], true],
  ] : method.startsWith('spc_') ? control
    : method === 'regression_fixed_effects' ? regression
      : method === 'regression_nonlinear' ? [
        ['非线性模型', ['formula', 'initial', 'criterion']],
        ...regressionDisclosures,
      ] : method.startsWith('regression_') && method !== 'regression_residuals' ? regressionPilot
        : method === 'process_capability' ? [
          ['规格限', ['lsl', 'usl', 'target']],
          ['分布与变换', ['distribution', 'transform']],
          ['输出', ['sixpack']],
          ['估计与变换选项', ['confidence', 'k', 'missing', 'fixed_lambda', 'allow_no_specs'], true],
          ['Sixpack 设置', ['recent'], true],
        ] : method.startsWith('capability_compare_') ? capability
          : layouts[method]
  const remaining = new Map(fields.map(field => [field.id, field]))
  const groups = (layout ?? []).flatMap(([title, entries, collapsible = false, explicitRows = false]) => {
    const placement: Record<string, string> = {}
    const resolved = entries.flatMap(entry => {
      const row = rowDescription(entry)
      const fields = row.ids.flatMap((id, column) => {
        const field = remaining.get(id)
        if (!field) return []
        remaining.delete(id)
        if (explicitRows && !row.checks) placement[id] = row.wideReason
          ? 'analysis-wide' : column === 0 ? 'analysis-column-one' : 'analysis-column-two'
        return [field]
      })
      const kind = row.checks ? 'checks' : row.wideReason ? 'wide' : 'standard'
      return fields.length ? [{ kind, fields, checkLabel: row.checks, wideReason: row.wideReason } satisfies FormRow] : []
    })
    const fields = resolved.flatMap(row => row.fields)
    if (!fields.length) return []
    return [explicitRows ? { title, fields, rows: resolved, collapsible, placement }
      : legacyGroup(title, fields, collapsible)]
  })
  if (remaining.size) {
    const fields = [...remaining.values()]
    groups.push(layout?.some(([, , , explicit]) => explicit)
      ? { title: '', fields, rows: fields.map(field => ({ kind: 'standard', fields: [field] })),
          collapsible: false, placement: Object.fromEntries(fields.map(field => [field.id, 'analysis-column-one'])) }
      // Legacy methods retain their existing order/density until their own
      // relationships are audited; the catalog check reports this boundary.
      : legacyGroup('', fields, false, legacyPlotDisplay[method]))
  }
  return groups
}
