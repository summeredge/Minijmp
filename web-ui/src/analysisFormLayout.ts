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
