import type { AnalysisOption } from './bridge'

type Field = AnalysisOption['parameters'][number]
type Layout = [title: string, fields: string, collapsible?: boolean]

const regression: Layout[] = [
  ['模型项', 'categorical selection criterion degree interactions terms reference order link n_components max_components cv scale formula initial'],
  ['拟合设置', 'alpha missing'],
  ['诊断与图形', 'diagnostics chart', true],
  ['预测数据', 'prediction_dataset prediction_weight', true],
]
const regressionDisclosures: Layout[] = [
  ['拟合设置', 'alpha missing', true],
  ['诊断与图形', 'diagnostics chart', true],
  ['预测数据', 'prediction_dataset prediction_weight', true],
]
const regressionPilot: Layout[] = [
  ['响应类别与链接', 'reference order link'],
  ['模型项', 'categorical selection criterion degree interactions terms n_components max_components cv scale', true],
  ...regressionDisclosures,
]
const control: Layout[] = [
  ['数据与子组设置', 'input_kind missing'],
  ['基线与控制限', 'baseline mean sigma k span estimate pooled ewma_lambda ewma_width cusum_k cusum_h confidence width probability distribution scale shape chart limit_mode alpha'],
  ['图形显示', 'xlabel max_labels ylabel ylabel2 references references2 all_lines'],
  ['判异规则', 'rules'],
]
const capability: Layout[] = [
  ['数据与子组设置', 'subgroup_size cutoff missing'],
  ['规格限', 'lsl usl target'],
  ['分布与变换', 'distribution transform fixed_lambda allow_no_specs'],
  ['估计', 'confidence k'],
  ['图形', 'sixpack recent'],
]
const layouts: Record<string, Layout[]> = {
  histogram: [['频数与拟合', 'stat distribution'], ['分箱', 'bins binwidth'],
    ['坐标轴', 'xlabel margin x_min x_max'], ['显示', 'legend grid']],
  one_way_anova: [['检验设置', 'alpha comp_mean'], ['图形', 'show_plot show_grid', true],
    ['坐标轴与参考线', 'xlabel ylabel y_min y_max y_ref y_ref_label', true]],
  one_way_anova_columns: [['检验设置', 'alpha comp_mean'], ['图形', 'show_plot show_grid', true],
    ['坐标轴与参考线', 'xlabel ylabel y_min y_max y_ref y_ref_label', true]],
  multi_variance: [['检验设置', 'bartlett mc alpha']],
  describe_multiple: [['统计量', 'N Mean "SE of Mean" "Standard Deviation" Minimum "First Quartile" Median "Third Quartile" Maximum Variance "Coefficient of Variation" Sum Range "Interquartile Range" Skewness Kurtosis Mode "N of Mode"']],
  correlation: [['相关系数', 'pearson spearman kendall hoeffding alpha ellipse red_ellipse'],
    ['图形与坐标轴', 'scatter ax_margin xlabel ylabel x_min x_max y_min y_max show_legend grid']],
  correlation_matrix: [['相关系数', 'pearson spearman kendall hoeffding alpha ellipse red_ellipse'],
    ['图形标注', 'ax_margin ylabel_0deg xlabel_45deg xtick_45deg', true]],
  cluster_observations: [['聚类设置', 'metric method cut threshold scale']],
  cluster_variables: [['聚类设置', 'metric method cut threshold scale']],
  factor_analysis: [['因子设置', 'factors method rotation']],
  discriminant_analysis: [['判别设置', 'method prior loo']],
  correspondence: [['输入', 'input row_label']],
  gage_rr_crossed: [['量具 R&R 设置', 'mode inter alpha hist_std spec_gap'], ['图形', 'ylabel', true]],
  gage_rr_nested: [['量具 R&R 设置', 'hist_std']],
  attribute_agreement: [['一致性设置', 'trial_column standard_column scale order confidence'],
    ['图形标注', 'title xlabel ylabel', true]],
  multi_vari: [['图形', 'raw legend title xlabel ylabel']],
  run_chart: [['判异与图形', 'size statistic alpha title xlabel ylabel']],
  pareto: [['阈值与图形', 'threshold max_categories reference title xlabel ylabel']],
  histogram_wide: [['拟合与分布', 'stat multiple element kde kde_only'], ['分箱', 'bins binwidth'],
    ['坐标轴与显示', 'xlabel x_min x_max margin legend grid palette']],
  box_wide: [['坐标轴与显示', 'xlabel ylabel y_min y_max references reference_labels legend grid palette log_y native_scale whiskers gap hide_outliers'],
    ['蜂群散点', 'swarm swarm_only', true]],
  spc_xbar_wide: control, spc_r_wide: control, spc_s_wide: control, spc_xbar_r_wide: control,
  spc_xbar_s_wide: control, spc_median_wide: control, spc_t2: control,
  count_wide: [['子组与控制限', 'size mean sigma k span'], ['图形显示', 'xlabel ylabel max_labels references all_lines'], ['判异规则', 'rules']],
  line_wide: [['图形', 'title xlabel ylabel legend grid']],
  pca: [['模型', 'scaling'], ['选项', 'missing cv_folds', true], ['图形', 'chart confidence pc_x pc_y', true]],
  pca_projection: [['投影', 'missing']],
  cpk: [['规格限', 'lsl usl target'], ['显示', 'show_within xlabel show_spec show_legend']],
  doe_two_level: [['模型', 'order'], ['图形', 'plot_kind']],
  doe_continuous_rsm: [['模型项', 'use_blocks'], ['图形', 'main_factor']],
  doe_binary: [['模型', 'order'], ['图形', 'main_factor']],
  doe_dsd_selection: [['自动选择模型', 'selection_method criterion alpha_enter alpha_remove candidates initial forced max_steps'],
    ['图形', 'contrast main_factor interaction_factor effect_plot']],
  two_sample_t: [['检验设置', 'd0 alpha pooled']],
  box_grouped: [['坐标轴与显示', 'xlabel ylabel y_min y_max references reference_labels legend grid palette log_y native_scale whiskers gap'],
    ['蜂群散点', 'swarm swarm_only swarm_size dodge']],
  box_hue: [['坐标轴与显示', 'xlabel ylabel y_min y_max references reference_labels legend grid palette log_y native_scale whiskers gap'],
    ['蜂群散点', 'swarm swarm_only swarm_size dodge']],
}

export function analysisFormGroups(method: string, fields: Field[]) {
  if (method === 'distribution_probability_comparison') {
    const left = fields.filter(field => field.id.endsWith('_1'))
    const right = fields.filter(field => field.id.endsWith('_2'))
    return [{ title: '对比分布', fields: Array.from({ length: Math.max(left.length, right.length) },
      (_, row) => [left[row], right[row]]).flat().filter(Boolean), collapsible: false }]
  }
  const layout: Layout[] | undefined = method === 'spc_i_mr' ? [
    ['基线与控制限', 'mean sigma k span', true],
    ['图形显示', 'xlabel max_labels ylabel ylabel2 references references2 all_lines', true],
  ] : method.startsWith('spc_') ? control
    : method === 'regression_fixed_effects' ? regression
      : method === 'regression_nonlinear' ? [
        ['非线性模型', 'formula initial criterion'],
        ...regressionDisclosures,
      ] : method.startsWith('regression_') && method !== 'regression_residuals' ? regressionPilot
        : method === 'process_capability' ? [
          ['规格限', 'lsl usl target'],
          ['分布与变换', 'distribution transform'],
          ['输出', 'sixpack'],
          ['估计与变换选项', 'confidence k missing fixed_lambda allow_no_specs', true],
          ['Sixpack 设置', 'recent', true],
        ] : method.startsWith('capability_compare_') ? capability
          : layouts[method]
  const remaining = new Map(fields.map(field => [field.id, field]))
  const groups = (layout ?? []).flatMap(([title, ids, collapsible = false]) => {
    const group = ids.split(' ').flatMap(id => {
      const field = remaining.get(id)
      remaining.delete(id)
      return field ? [field] : []
    })
    return group.length ? [{ title, fields: group, collapsible }] : []
  })
  if (remaining.size) groups.push({ title: '', fields: [...remaining.values()], collapsible: false })
  return groups
}
