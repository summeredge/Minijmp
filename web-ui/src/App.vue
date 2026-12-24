<script setup lang="ts">
import { computed, defineComponent, nextTick, onMounted, onUnmounted, ref, shallowRef, watch, watchEffect } from 'vue'
import FindReplaceDialog from './FindReplaceDialog.vue'
import FormulaExpression from './FormulaExpression.vue'
import QueryDialog from './QueryDialog.vue'
import DataGrid from './DataGrid.vue'
import WorkspaceNavigator from './WorkspaceNavigator.vue'
import { presentation } from './reportPresentation'
import PlotBuilder from './PlotBuilder.vue'
import AnalysisGuide from './AnalysisGuide.vue'
import ColumnConversion from './ColumnConversion.vue'
import DesignDialog from './DesignDialog.vue'
import ImproveDesignDialog from './ImproveDesignDialog.vue'
import AugmentDesignDialog from './AugmentDesignDialog.vue'
import OptimalDesignDialog from './OptimalDesignDialog.vue'
import CustomDesignDialog from './CustomDesignDialog.vue'
import FoldoverDialog from './FoldoverDialog.vue'
import ModifyDesignDialog from './ModifyDesignDialog.vue'
import MixtureModificationDialog from './MixtureModificationDialog.vue'
import MixtureDesignDialog from './MixtureDesignDialog.vue'
import TaguchiDesignDialog from './TaguchiDesignDialog.vue'
import ReportTable from './ReportTable.vue'
import GraphLayouts from './GraphLayouts.vue'
import PcaExplorer from './PcaExplorer.vue'
import type { ChartStyle, ChartStyleControls, PcaChartOptions, Snapshot } from './bridge'
import ScatterPlot from './ScatterPlot.vue'
import PlotSelection from './PlotSelection.vue'
import TrendPlot from './TrendPlot.vue'
import WorksheetCleaning from './WorksheetCleaning.vue'
import WorksheetCalculation from './WorksheetCalculation.vue'
import WorksheetReshape from './WorksheetReshape.vue'
import WorksheetTransform from './WorksheetTransform.vue'
import WorksheetText from './WorksheetText.vue'
import WorksheetTools from './WorksheetTools.vue'
import TimeProcessingDialog from './TimeProcessingDialog.vue'
import TimeAnomalyDialog from './TimeAnomalyDialog.vue'
import AppMenu from './AppMenu.vue'
import { installFieldMatrices } from './fieldGrid'
import { analysisFormGroups } from './analysisFormLayout'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import ResultFigureGallery from './ResultFigureGallery.vue'
import ChartOptionsDialog from './ChartOptionsDialog.vue'
import type { TrendSpecs } from './bridge'
import ScatterTrends from './ScatterTrends.vue'
import LineGuides from './LineGuides.vue'
import DistributionOptions from './DistributionOptions.vue'
import type { LineGuides as GuideSettings } from './bridge'
import LineAxesEditor from './LineAxesEditor.vue'
import { defaultLineAxes, lineAxesError, selectedGuides, selectedLineAxes } from './lineAxes'
import { conflictsFor, type VariableRoleSpec } from './phase3VariableRoles'
import { graphSection, type MenuDefinition, type MenuNode } from './menu'
import { desktop, type Analysis, type ChartData, type Column, type DisplaySettings,
  type Cell, type CategoricalFactor, type ContinuousFactor, type CsvOptions, type Dataset, type DuplicateRows, type AnalysisOption, type ParameterValue, type GridOperation, type QueryResult,
  type DesignModification, type DesignOperation, type NewSheet, type PredictionFactor, type ResultItem, type RsmDesignFamily, type RsmDesignOptions,
  type SplitPlotFactor, type TrendData, type FormulaInfo,
  type AnomalyWrite, type DesktopApi, type PiConfigInfo, type ReportTableFormat, type IndexOperation
} from './bridge'

const datasets = ref<Dataset[]>([])
const selected = ref<Dataset>()
const columns = ref<Column[]>([])
const revision = ref(0)
const gridInstance = ref(0)
const display = shallowRef<DisplaySettings>()
const zoom = ref(1)
function readTheme() {
  try {
    return window.localStorage.getItem('minijmp-theme') === 'dark'
  } catch {
    return false
  }
}
const dark = ref(readTheme())
const wrapHeaders = ref(true)
const tableRowHeight = ref(readTableSetting('minijmp-row-height', 27))
const tableCellWidth = ref(readTableSetting('minijmp-cell-width', 148))
const numberPrecision = ref(readNonnegativeSetting('minijmp-number-precision', 3))
const thousandsSeparator = ref(readTableSetting('minijmp-thousands', 0) > 0)
const showResultNavigation = ref(true)
watchEffect(() => {
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
})
const busy = ref('')
const error = ref('')
const notice = ref('')
const analysisError = ref('')
const connected = ref(false)
const panel = ref<'data' | 'result'>('data')
const findReplace = ref<InstanceType<typeof FindReplaceDialog>>()
const queryDialog = ref<InstanceType<typeof QueryDialog>>()
const queryMark = shallowRef<{ bits: Uint8Array; color: string }>()
const cellSearch = shallowRef<{ query: string; caseSensitive: boolean }>()
watch([revision, () => selected.value?.name], () => { queryMark.value = cellSearch.value = undefined })
const dataGrid = ref<InstanceType<typeof DataGrid>>()
type GridViewState = { anchor?: { row: number; column: number }; endpoint?: { row: number; column: number }
  selectionKind: 'cell' | 'row' | 'column'; scrollTop: number; scrollLeft: number }
const sheetViews = new Map<string, GridViewState>()

function saveGridView(name = selected.value?.name, beforePanelChange = false) {
  if (!name || (!beforePanelChange && panel.value !== 'data')) return
  const state = dataGrid.value?.viewState()
  if (state) sheetViews.set(name, state)
}

async function restoreGridView(name = selected.value?.name) {
  if (!name) return
  await nextTick()
  const state = sheetViews.get(name)
  if (state) await dataGrid.value?.restoreView(state)
}

watch(panel, async (next, previous) => {
  if (next === previous) return
  if (next === 'result' && previous === 'data') saveGridView(undefined, true)
  if (next === 'data' && previous === 'result') await restoreGridView()
})
const plotBuilder = ref<InstanceType<typeof PlotBuilder>>()
const graphLayouts = ref<InstanceType<typeof GraphLayouts>>()
const pcaExplorer = ref<InstanceType<typeof PcaExplorer>>()
const pcaModelAvailable = ref(false)
const method = shallowRef<AnalysisOption>()
const analysisColumns = ref<number[]>([])
const analysisMultiple = ref<number[]>([])
const discriminantPredictors = ref<string[]>([])
const discriminantTarget = ref('')
const pcaProjectionTarget = ref('')
const discriminantTargetColumns = shallowRef<Column[]>([])
const parameters = ref<Record<string, ParameterValue>>({})
const taguchiInteractions = ref<[string, string][]>([])
const selectedTaguchiInteractions = ref<string[]>([])
const designFactors = ref<{ id: string; name: string }[]>([])
const binaryDesignType = ref('')
const binaryResponses = ref<string[]>([])
const binaryFitIndex = ref<number>()
const taguchiKind = ref<'static' | 'dynamic'>()
const predictionFactors = ref<PredictionFactor[]>([])
const predictionSettings = ref<Record<string, string | number>>({})
const optimizationBounds = ref<Record<string, (string | number | null)[]>>({})
const rsmOptimization = computed(() => method.value?.id === 'doe_continuous_rsm_optimization')
const freeOptimizationFactors = computed(() => designFactors.value.filter(factor => {
  const [low, high] = optimizationBounds.value[factor.id] ?? []
  return typeof low === 'number' && typeof high === 'number' && low < high
}))
const optimizationCategories = ref<Record<string, (string | number)[]>>({})
const optimizationStart = ref<Record<string, string | number>>({})
type ResponseObjective = {
  enabled: boolean; mode: string; low: number | ''; high: number | ''; target: number | ''
  power_low: number; power_high: number; weight: number
}
const responseObjectives = ref<Record<string, ResponseObjective>>({})
const overlayLimits = ref<Record<string, { enabled: boolean; low: number | ''; high: number | '' }>>({})
const overlayMethod = computed(() => method.value?.id === 'doe_overlay_contours')
const factorialSumsOfSquares = ref<string[]>([])
const designResponses = ref<string[]>([])
const factorialAnalysis = computed(() => method.value?.id === 'doe_two_level' || method.value?.id === 'doe_general_factorial')
const continuousSurface = computed(() => method.value?.id === 'doe_continuous_rsm')
const usesDesignResponse = computed(() => factorialAnalysis.value || [
  'doe_continuous_rsm', 'doe_continuous_rsm_prediction', 'doe_split_plot', 'doe_plackett_burman',
  'doe_definitive_screening', 'doe_dsd_selection', 'doe_custom_factorial', 'doe_custom_screening',
  'doe_mixture_fit', 'doe_mixture_prediction', 'doe_mixture_plot',
  'doe_taguchi_static', 'doe_taguchi_dynamic', 'doe_taguchi_noise', 'doe_taguchi_noise_model',
  'doe_taguchi_best', 'doe_taguchi_prediction',
].includes(method.value?.id ?? ''))
const factorPlotFamilies: Record<string, string> = {
  doe_two_level: 'two_level',
  doe_general_factorial: 'general_full_factorial',
  doe_custom_factorial: 'custom_factorial',
  doe_custom_screening: 'custom_screening',
  doe_plackett_burman: 'plackett_burman',
  doe_definitive_screening: 'definitive_screening',
  doe_dsd_selection: 'definitive_screening',
  doe_binary: 'binary',
  doe_binary_prediction: 'binary_prediction',
  doe_binary_optimization: 'binary_prediction',
  doe_continuous_rsm: 'continuous_rsm',
  doe_continuous_rsm_prediction: 'continuous_rsm_prediction',
  doe_continuous_rsm_optimization: 'continuous_rsm_optimization',
  doe_overlay_contours: 'overlay_contours',
  doe_split_plot: 'split_plot',
  doe_variability: 'variability',
  doe_power: 'power',
  doe_taguchi_static: 'taguchi',
  doe_taguchi_dynamic: 'taguchi',
  doe_taguchi_noise: 'taguchi',
  doe_taguchi_noise_model: 'taguchi',
  doe_taguchi_best: 'taguchi',
  doe_taguchi_prediction: 'taguchi',
  doe_mixture_fit: 'mixture',
  doe_mixture_prediction: 'mixture',
  doe_mixture_optimization: 'mixture_optimization',
  doe_mixture_plot: 'mixture_plot',
}
const binaryMethod = computed(() => ['doe_binary', 'doe_binary_prediction', 'doe_binary_optimization'].includes(method.value?.id ?? ''))
const predictionSides: Record<string, string> = { two_sided: '双侧', lower: '单侧下限', upper: '单侧上限' }
const surfaceFixedFactors = computed(() => {
  const first = parameters.value.main_factor || designFactors.value[0]?.id
  const second = parameters.value.interaction_factor || designFactors.value.find(factor => factor.id !== first)?.id
  return predictionFactors.value.filter(factor => factor.id !== first && factor.id !== second)
})
const optimizationLabels: Record<string, string> = {
  categories: '分类变量', frequencies: '频数列联表', pa: '主轴因子法', ml: '最大似然因子法',
  varimax: 'Varimax', lda: '线性判别', qda: '二次判别', equal: '相等', empirical: '样本比例',
  maximize: '最大化', minimize: '最小化', target: '目标值', probability: '概率', desirability: '满意度',
}
const selectionLabels: Record<string, string> = {
  stepwise: '逐步 F 检验', forward: '前进 F 检验', backward: '后退 F 检验', information_criteria: '前进信息准则',
}
/* Display names for backend enum values; the submitted value stays the key. */
const choiceLabels: Record<string, string> = {
  count: '频数', frequency: '频率', proportion: '比例', percent: '百分比', density: '密度',
  normal: '正态', weibull: 'Weibull', lognormal: '对数正态', gamma: 'Gamma', exponential: '指数',
  boxcox: 'Box-Cox', johnson: 'Johnson', none: '无', autoscale: '自动标准化', center: '中心化',
  error: '报错', drop: '跳过', bars: '柱形', step: '阶梯', poly: '折线',
  layer: '叠加', dodge: '并列', stack: '堆叠', fill: '填充',
  observed: '实测值', fitted: '拟合值', probability: '正态概率图',
  auto: '自动', scree: '碎石图', cumulative: '累计贡献率', t2: 'T² 统计量', q: 'Q 统计量',
  score: '得分图', loading: '载荷图', biplot: '双标图',
}
const olsModelSpec = ref<'automatic' | 'explicit'>('automatic')
const tSampleSources = ref<('column' | 'summary')[]>(['column', 'column'])
const pcaRetention = ref<'auto' | 'count'>('auto')
type ChartBatchDraft = { enabled: boolean; kinds: string[] }
const chartBatch = ref<ChartBatchDraft>({ enabled: false, kinds: [] })
const multiChartMethods = new Set([
  'pca', 'pca_projection', 'regression_ols', 'regression_wls', 'regression_logistic',
  'regression_poisson', 'regression_nominal', 'regression_ordinal', 'regression_pls',
  'regression_nonlinear', 'regression_fixed_effects', 'time_series', 'dated_time_series',
])
const multiChartChoices = computed(() => {
  const spec = method.value
  if (!spec || !multiChartMethods.has(spec.id)) return []
  return (spec.parameters.find(field => field.id === 'chart')?.choices ?? [])
    .filter(kind => kind !== 'auto' && kind !== '无')
})
const multiChartActive = computed(() => !!multiChartChoices.value.length && chartBatch.value.enabled)
const capabilityGrouping = ref<'size' | 'column'>('size')
const capabilityGroupDraft = ref(-1)
const distributionPlot = computed(() => ['histogram', 'histogram_grouped', 'histogram_wide',
  'box_grouped', 'box_hue', 'box_wide', 'count_grouped', 'count_wide', 'bar', 'scatter_matrix'].includes(method.value?.id ?? ''))
const visibleParameters = computed(() => method.value?.parameters.filter(field => {
  if (distributionPlot.value && ['spec_lower', 'spec_upper', 'goal', 'show_n', 'show_mean',
    'show_r', 'order', 'show_value', 'show_percent', 'stacked'].includes(field.id)) return false
  if (lineMulti.value && ['ylabel', 'y_min', 'y_max'].includes(field.id)) return false
  if (method.value?.id === 'doe_taguchi_best') {
    const metric = parameters.value.metric
    const modelAllowed = taguchiKind.value === 'static' && metric === 'mean'
    if (field.id === 'target') return ['robust_then_target', 'mean', 'slope'].includes(String(metric))
    if (field.id === 'sn_threshold') return metric === 'robust_then_target'
    if (field.id === 'use_model') return modelAllowed
    if (field.id === 'terms') return modelAllowed && parameters.value.use_model === true
    if (field.id === 'confidence') return taguchiKind.value !== 'dynamic'
  }
  if (method.value?.id === 'doe_taguchi_dynamic' && ['signal_reference', 'response_reference'].includes(field.id)) {
    return parameters.value.reference_mode === '固定参考点'
  }
  if (method.value?.id === 'doe_taguchi_noise' && field.id === 'sn_kind') return taguchiKind.value !== 'dynamic'
  if (method.value?.id === 'doe_taguchi_noise_model') {
    const constraint = parameters.value.constraint_mode
    if (field.id === 'target') return constraint === '目标均值±容差'
    if (field.id === 'lower') return constraint !== '无'
    if (field.id === 'upper') return constraint === '均值范围'
  }
  if (binaryFitIndex.value !== undefined && field.id === 'order') return false
  if (continuousSurface.value && designFactors.value.length < 2 &&
      ['main_factor', 'interaction_factor', 'fixed'].includes(field.id)) return false
  if (method.value?.id === 'basic_power') {
    const proportion = ['单样本比例', '双样本比例'].includes(String(parameters.value.method))
    if (field.id === 'p0' || field.id === 'p1') return proportion
    if (field.id === 'effect' || field.id === 'sigma') return !proportion
    if (field.id === 'groups') return parameters.value.method === '单因子方差分析'
  }
  if (method.value?.id === 'gage_rr_crossed') {
    const mode = parameters.value.mode
    const hasOperator = (analysisColumns.value[2] ?? -1) >= 0
    if (field.id === 'inter') return hasOperator && mode !== 'XBAR/R'
    if (field.id === 'alpha') return hasOperator && mode !== 'XBAR/R' && parameters.value.inter === 'Auto'
    if (field.id === 'hist_std' || field.id === 'spec_gap') return mode !== 'EMP (ANOVA)'
  }
  if (method.value?.id === 'spc_rare_t' && field.id === 'shape') return parameters.value.distribution === 'weibull'
  if (phaseComparison.value) return field.id === 'size'
  if (method.value?.id === 'pca') {
    if (field.id === 'n_components') return pcaRetention.value === 'count'
    if (field.id === 'variance') return pcaRetention.value === 'auto'
  }
  if (capabilityAnalysis.value) {
    if (field.id === 'subgroup_size') return method.value?.id === 'process_capability'
      ? capabilityGrouping.value === 'size' : !usesCapabilityGroupColumn.value
    if (field.id === 'transform') return parameters.value.distribution === 'normal'
    if (field.id === 'fixed_lambda')
      return parameters.value.distribution === 'normal' && parameters.value.transform === 'boxcox'
    if (field.id === 'allow_no_specs')
      return parameters.value.distribution === 'normal' && parameters.value.transform !== 'none'
    if (field.id === 'recent') return parameters.value.sixpack === true
  }
  if (method.value?.id === 'regression_ols') {
    if (field.id === 'terms') return olsModelSpec.value === 'explicit'
    if (['selection', 'degree', 'interactions'].includes(field.id)) return olsModelSpec.value === 'automatic'
  }
  if (regressionModel.value && field.id === 'criterion' && method.value?.id !== 'regression_nonlinear')
    return parameters.value.selection !== 'none' && !(method.value?.id === 'regression_ols' && olsModelSpec.value === 'explicit')
  if (method.value?.id === 'regression_wls' && field.id === 'prediction_weight') return !!parameters.value.prediction_dataset
  if (method.value?.id === 'two_sample_t' && /^[nus][12]$/.test(field.id)) return false
  if (method.value?.id.startsWith('box_') && field.id === 'swarm_size')
    return parameters.value.swarm === true || parameters.value.swarm_only === true
  if (method.value?.id === 'time_trend' && field.id === 'time_column') return !parameters.value.sample_order
  if (method.value?.id === 'time_series' && ['duplicates', 'irregular'].includes(field.id)) return false
  if (method.value?.id === 'dated_time_series' && field.id === 'interval') return false
  if (method.value?.id === 'correspondence' && field.id === 'input') return false
  if (method.value?.id === 'regression_fixed_effects' && ['categorical', 'terms', 'fixed_roles'].includes(field.id)) return false
  const visibility = field.visible_when
  if (visibility) {
    if (method.value?.id === 'pca' && visibility.parameter === 'chart' && multiChartActive.value)
      return chartBatch.value.kinds.some(kind => visibility.values.includes(kind))
    return visibility.values.includes(String(parameters.value[visibility.parameter]))
  }
  if (method.value?.id === 'doe_power') {
    if (field.id === 'repeats') return parameters.value.mode === '固定重复次数'
    if (field.id === 'target_power') return parameters.value.mode === '目标功效'
  }
  if (method.value?.id === 'correspondence' && field.id === 'row_label') {
    return parameters.value.input === 'frequencies'
  }
  if (method.value?.id === 'doe_mixture_plot') {
    if (field.id === 'component') return parameters.value.kind === 'Trace'
    if (field.id === 'axis_first' || field.id === 'axis_second') {
      return parameters.value.kind !== 'Trace' && designFactors.value.length > 3
    }
    if (field.id === 'limits') return parameters.value.kind === '叠加等高线'
  }
  if (method.value?.id === 'doe_continuous_rsm_prediction' && (field.id === 'confidence' || field.id === 'side')) {
    return parameters.value.show_intervals
  }
  if (method.value?.id === 'doe_binary') {
    const type = binaryDesignType.value
    if (field.id === 'order') return ['two_level_full', 'general_full_factorial', 'central_composite', 'box_behnken'].includes(type)
    if (field.id === 'screening_model') return type === 'definitive_screening'
    if (field.id === 'terms') return type === 'definitive_screening' && parameters.value.screening_model === '自定义'
    return ['central_composite', 'box_behnken', 'custom_rsm'].includes(type) && designFactors.value.length >= 2
  }
  if (method.value?.id !== 'doe_dsd_selection') return true
  const selection = parameters.value.selection_method
  if (field.id === 'criterion') return selection === 'information_criteria'
  if (field.id === 'alpha_enter') return selection === 'stepwise' || selection === 'forward'
  if (field.id === 'alpha_remove') return selection === 'stepwise' || selection === 'backward'
  if (field.id === 'initial') return selection !== 'backward'
  return true
}))
const methods = shallowRef<AnalysisOption[]>([])
/* B/D-class analyses get the wide, sectioned layout; simple forms stay compact. */
const wideAnalyses = new Set([
  'regression_ols', 'regression_wls', 'regression_logistic', 'regression_poisson',
  'regression_nominal', 'regression_ordinal', 'regression_pls', 'regression_nonlinear',
  'regression_fixed_effects', 'pca', 'pca_projection',
  'process_capability', 'capability_compare_stage', 'capability_compare_time',
  'doe_two_level', 'doe_general_factorial', 'doe_continuous_rsm', 'doe_binary',
  'doe_continuous_rsm_optimization', 'doe_binary_optimization',
  'one_way_anova', 'one_way_anova_columns', 'describe_multiple', 'multi_variance',
  'correlation', 'correlation_matrix', 'cluster_observations', 'cluster_variables',
  'factor_analysis', 'discriminant_analysis', 'correspondence',
  'multiple_correspondence', 'time_series', 'dated_time_series', 'time_trend',
  'gage_rr_crossed', 'gage_rr_nested', 'attribute_agreement', 'multi_vari',
  'histogram_wide', 'box_wide', 'spc_xbar_wide', 'spc_r_wide', 'spc_s_wide',
  'spc_xbar_r_wide', 'spc_xbar_s_wide', 'spc_median_wide', 'spc_t2',
  'count_wide', 'line_wide', 'scatter_matrix',
])
const analysisDialogClasses = computed(() => ({ 'analysis-dialog': wideAnalyses.has(method.value?.id ?? '') || spcAnalysis.value,
  'worksheet-tools': method.value?.id === 'doe_binary_optimization' || method.value?.id === 'doe_continuous_rsm_optimization' }))
const hasHistogramDensity = computed(() => ['histogram_grouped', 'histogram_wide'].includes(method.value?.id ?? ''))
const histogramDensity = computed({
  get: () => parameters.value.kde_only ? 'only' : parameters.value.kde ? 'overlay' : 'off',
  set: (mode: string) => {
    parameters.value.kde = mode === 'overlay'
    parameters.value.kde_only = mode === 'only'
  },
})
// Render legacy sections as a fragment so their existing field grid and DOM
// are unchanged; migrated sections own deliberate rows and option clusters.
const FieldFragment = defineComponent({
  inheritAttrs: false,
  setup: (_props, { slots }) => () => slots.default?.(),
})
const analysisGroups = computed(() => analysisFormGroups(method.value?.id ?? '',
  (visibleParameters.value ?? []).filter(field =>
    !(spcAnalysis.value && ['size', 'label_column'].includes(field.id))
    && !(method.value?.id === 'pca' && ['variance', 'n_components'].includes(field.id))
    && !(method.value?.id === 'process_capability' && field.id === 'subgroup_size')
    && !(regressionModel.value && ['weight', 'responses'].includes(field.id)))))
function analysisGroupSummary(title: string) {
  const state = parameters.value
  if (multiChartActive.value && (title === '图形' || title === '诊断与图形'))
    return `已选 ${chartBatch.value.kinds.length} 张`
  if (method.value?.id === 'spc_i_mr' && title === '基线与控制限')
    return `跨度 ${state.span ?? '未设置'} · ±${state.k ?? '未设置'}σ`
  if (regressionModel.value && title === '预测数据') return state.prediction_dataset
  return ''
}
function revealInvalidAnalysisField(event: Event) {
  const disclosure = (event.target as HTMLElement | null)?.closest('details')
  if (disclosure) disclosure.open = true
}
function parameterColumn(id: string) {
  if (method.value?.id === 'distribution_probability_comparison')
    return id.endsWith('_1') ? 'analysis-column-one' : 'analysis-column-two'
  if (method.value?.id === 'pca' && ['pc_x', 'pc_y'].includes(id))
    return id === 'pc_x' ? 'analysis-column-one' : 'analysis-column-two'
  if (spcAnalysis.value && ['mean', 'sigma'].includes(id))
    return id === 'mean' ? 'analysis-column-one' : 'analysis-column-two'
  if (method.value?.id === 'doe_dsd_selection' && parameters.value.selection_method === 'stepwise')
    return id === 'alpha_enter' ? 'analysis-column-one' : id === 'alpha_remove' ? 'analysis-column-two' : ''
  return ''
}
/* A form with one data role uses the full grid: a lone data-source field is
   allowed to span both columns, while several roles each take one column so
   their selects keep identical widths. */
const analysisRoles = computed<{ role: string, index: number }[]>(() => {
  const methodValue = method.value
  if (!methodValue || ['correspondence', 'two_sample_t'].includes(methodValue.id)) return []
  const roles = methodValue.multiple_columns ? methodValue.columns.slice(0, -1) : methodValue.columns
  return roles.map((role, index) => ({ role, index })).filter(({ role }) =>
    !(advancedTimeSeries.value && !usesTimeSeriesPair.value && role === '配对列')
    && !(phaseComparison.value && role === '横轴标识列')
    && !(methodValue.id === 'process_capability' && role === '子组标识列' && capabilityGrouping.value === 'size'))
})
// Only a real single-role source is a one-track group. Temporarily
// hiding one role does not let a remaining role expand into another track.
const singleRoleTrack = computed(() => method.value?.columns.length === 1)
const scatterOption: AnalysisOption = {
  id: 'scatter', label: '散点图', columns: ['X 列', 'Y 列', '分组列'], optional_columns: 1,
  parameters: [
    { id: 'xlabel', label: 'X 轴名称', type: 'text', default: '' },
    { id: 'ylabel', label: 'Y 轴名称', type: 'text', default: '' },
    { id: 'x_min', label: 'X 轴下限', type: 'number', default: null },
    { id: 'x_max', label: 'X 轴上限', type: 'number', default: null },
    { id: 'y_min', label: 'Y 轴下限', type: 'number', default: null },
    { id: 'y_max', label: 'Y 轴上限', type: 'number', default: null },
    { id: 'x_ref', label: 'X 参考线', type: 'number', default: null },
    { id: 'y_ref', label: 'Y 参考线', type: 'number', default: null },
    { id: 'grid', label: '显示网格', type: 'boolean', default: false },
    { id: 'show_legend', label: '显示图例', type: 'boolean', default: true },
  ],
}

type MenuEntry = { id: string; label?: string; presets?: Record<string, ParameterValue> }

function methodOption(id: string) {
  return id === 'scatter' ? scatterOption : methods.value.find(option => option.id === id)
}

function analysisNode(entry: MenuEntry): MenuNode {
  const option = methodOption(entry.id)
  const required = entry.id === 'two_sample_t' ? 0 : (option?.columns.length ?? 0) - (option?.optional_columns ?? 0)
  return {
    label: entry.label ?? option?.label ?? entry.id,
    disabled: !option || !!busy.value
      || (entry.id !== 'pca' && (!selected.value || columns.value.length < required)),
    action: () => openAnalysis(entry.id, entry.presets),
  }
}

function group(label: string, items: MenuNode[]): MenuNode {
  return { label, children: items }
}

const menus = computed<MenuDefinition[]>(() => {
  const option = (id: string, label?: string, presets?: Record<string, ParameterValue>) =>
    analysisNode({ id, label, presets })
  const command = (label: string, action: () => void, disabled = false, shortcut?: string): MenuNode =>
    ({ label, action, disabled, shortcut })
  return [
    {
      label: '文件',
      items: [
        command('新建项目', newProject, !!busy.value || !connected.value),
        command('打开项目', openProject, !!busy.value || !connected.value),
        command('保存', () => saveProject(), !!busy.value || !datasets.value.length),
        command('另存为', () => saveProject(true), !!busy.value || !datasets.value.length),
        group('导入', [
          command('导入 CSV', () => importData('csv'), !!busy.value || !connected.value),
          command('导入 Excel', () => importData('excel'), !!busy.value || !connected.value),
          command('导入 PI 数据', openPi, !!busy.value || !connected.value),
          command('高级导入', importAdvancedData, !!busy.value || !connected.value),
        ]),
        command('导出工作表', exportData, !!busy.value || !selected.value),
        command('退出', exitApp),
      ],
    },
    {
      label: '编辑',
      items: [
        command('撤销', () => editHistory(false),
          !!busy.value || !selected.value || selected.value.filtered, 'Ctrl+Z'),
        command('重做', () => editHistory(true),
          !!busy.value || !selected.value || selected.value.filtered, 'Ctrl+Y'),
        command('粘贴（不含表头）', () => dataGrid.value?.runRange('paste'),
          !!busy.value || panel.value !== 'data' || !selected.value || selected.value.filtered, 'Ctrl+V'),
        command('粘贴（含表头）', () => dataGrid.value?.runRange('header'),
          !!busy.value || panel.value !== 'data' || !selected.value || selected.value.filtered),
        command('复制整表', copyTable, !!busy.value || !selected.value),
        command('复制所选', () => dataGrid.value?.runRange('copy'),
          !!busy.value || panel.value !== 'data' || !selected.value, 'Ctrl+C'),
        command('删除所选并上移', () => dataGrid.value?.runRange('up'),
          !!busy.value || panel.value !== 'data' || !selected.value || selected.value.filtered),
        command('清除所选', () => dataGrid.value?.runRange('clear'),
          !!busy.value || panel.value !== 'data' || !selected.value || selected.value.filtered, 'Del'),
        { separator: true },
        command('查找/替换', openFindReplace,
          !!busy.value || panel.value !== 'data' || !selected.value, 'Ctrl+F'),
        { separator: true },
        command('首选项', openSettings, !!busy.value),
      ],
    },
    {
      label: '视图',
      items: [
        command('放大', () => setZoom(zoom.value + .1), !!busy.value || !selected.value),
        command('缩小', () => setZoom(zoom.value - .1), !!busy.value || !selected.value),
        command(wrapHeaders.value ? '关闭列标题自动换行' : '开启列标题自动换行', toggleHeaderWrap, !!busy.value || !selected.value),
        { separator: true },
        command('深色主题', () => setTheme(true)),
        command('浅色主题', () => setTheme(false)),
        command('查看统计结果', showSheetResult, !!busy.value || !selected.value),
        command('分析导航', () => { showResultNavigation.value = !showResultNavigation.value }, !results.value.length),
        command('隐藏图形', () => { panel.value = 'data' }, !hasGraph.value),
        command('显示图形', () => { panel.value = 'result' }, !hasGraph.value),
        command('实际大小', () => setZoom(1), !!busy.value || !selected.value),
      ],
    },
    {
      label: '工作表',
      items: [
        command('新增工作表', () => newSheet(), !!busy.value || !connected.value),
        command('复制工作表', () => newSheet(true), !!busy.value || !selected.value),
        command('重命名工作表', () => showTableAction('rename'), !!busy.value || !selected.value),
        command('删除工作表', removeSheet, !!busy.value || !selected.value),
        command('合并项目工作表', () => worksheetTools.value?.show('merge'),
          !!busy.value || datasets.value.length < 2),
        command('导出工作表报告', exportSheetReports,
          !!busy.value || !selected.value || !results.value.some(item => item.sheet === selected.value?.name && item.has_report)),
      ],
    },
    {
      label: '数据',
      items: [
        group('数据清洗', [
          command('缺失值与异常值处理', () => worksheetCleaning.value?.show(), !!busy.value || !columns.value.length),
          command('查找重复项', () => worksheetReshape.value?.show('duplicates'), !!busy.value || !columns.value.length),
          command('字符串处理', () => columnConversion.value?.show('string', dataGrid.value?.selection),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
        ]),
        group('类型转换', [
          command('创建分类变量', () => columnConversion.value?.show('categorical', dataGrid.value?.selection),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
          command('转换为数值', () => columnConversion.value?.show('numeric', dataGrid.value?.selection),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
          command('日期/时间转换', () => columnConversion.value?.show('datetime', dataGrid.value?.selection),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
        ]),
        group('筛选与拆分', [
          command('筛选行', () => showTableAction('filter'), !!busy.value || !columns.value.length),
          command('子集化工作表', () => worksheetTools.value?.show('subset'), !!busy.value || !columns.value.length),
          command('按类别拆分工作表', () => worksheetTools.value?.show('split'), !!busy.value || !columns.value.length),
        ]),
        group('列操作与排序', [
          command('拆分数据列', () => worksheetCalculation.value?.show('split_column'),
            !!busy.value || columns.value.length < 2 || !!selected.value?.filtered),
          command('堆叠所选列', () => worksheetCalculation.value?.show('stack_columns'),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
          command('逆堆叠列', () => worksheetCalculation.value?.show('unstack'), !!busy.value || columns.value.length < 2),
          command('转换列名', () => worksheetCalculation.value?.show('convert_headers'),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
          command('首行提升为列名', () => worksheetCalculation.value?.show('promote_headers'),
            !!busy.value || !selected.value?.rows || !!selected.value.filtered),
          command('全部列排序', () => worksheetCalculation.value?.show('sort_all'),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
          command('所选列排序', () => worksheetCalculation.value?.show('sort_selected'),
            !!busy.value || !columns.value.length || !!selected.value?.filtered),
        ]),
        group('汇总与重整', [
          command('取值计数', () => worksheetReshape.value?.show('counts'), !!busy.value || !columns.value.length),
          command('分组聚合', () => worksheetReshape.value?.show('aggregate'), !!busy.value || !columns.value.length),
          command('交叉表', () => worksheetReshape.value?.show('crosstab'), !!busy.value || !columns.value.length),
          command('合并/拼接表', () => worksheetTools.value?.show('combine'), !!busy.value || datasets.value.length < 2),
          command('透视表', () => worksheetReshape.value?.show('pivot'), !!busy.value || !columns.value.length),
          command('逆透视表', () => worksheetReshape.value?.show('melt'), !!busy.value || !columns.value.length),
        ]),
        command('时间戳与采样周期检查', () => timeProcessingDialog.value?.open('inspect'),
          !!busy.value || !selected.value),
        command('时序预处理', () => timeProcessingDialog.value?.open('process'), !!busy.value || !selected.value),
        command('时序数据异常值处理', () => timeAnomalyDialog.value?.open(dataGrid.value?.selection?.column),
          !!busy.value || !selected.value?.rows || !columns.value.length || !!selected.value.filtered),
        command('表格信息', () => worksheetText.value?.show('info'), !!busy.value || !selected.value),
        command('表格转换为文本', () => worksheetText.value?.show('text', dataGrid.value?.selection),
          !!busy.value || !selected.value),
      ],
    },
    {
      label: '计算',
      items: [
        command('列公式', openFormulaDialog,
          !!busy.value || !columns.value.length || !!selected.value?.filtered),
        command('应用函数', () => worksheetTransform.value?.show('row', dataGrid.value?.selection),
          !!busy.value || !columns.value.length || !!selected.value?.filtered),
        command('数值变换', () => worksheetTransform.value?.show('cells', dataGrid.value?.selection),
          !!busy.value || !columns.value.length || !!selected.value?.filtered),
        command('滚动窗口、扩展窗口与移位', () => worksheetTransform.value?.show('window', dataGrid.value?.selection),
          !!busy.value || !columns.value.length || !!selected.value?.filtered),
        command('从列随机抽样', () => worksheetCalculation.value?.show('sample'), !!busy.value || !columns.value.length),
        command('生成随机数据', () => worksheetCalculation.value?.show('random'), !!busy.value || !selected.value),
        command('概率分布', () => worksheetCalculation.value?.show('probability'), !!busy.value || !selected.value),
      ],
    },
    {
      label: '统计',
      items: [
        command('统计分析指南', openAnalysisGuide, !!busy.value || !connected.value),
        group('基本统计', [
          option('describe', '描述性统计'),
          option('describe_multiple', '多变量描述性统计'),
          option('confidence_intervals', '置信区间'),
          option('fit_distributions', '分布拟合'),
        ]),
        group('相关分析', [
          option('correlation', '相关分析'),
          option('correlation_matrix', '相关系数矩阵'),
        ]),
        group('回归分析', [
          option('linear_fit', '线性回归'),
          option('orthogonal_fit', '正交回归'),
          option('regression_ols', '完整回归分析'),
          option('regression_poisson', '泊松回归'),
          option('regression_nominal', '名义多分类 Logistic 回归'),
          option('regression_ordinal', '有序 Logistic 回归'),
          option('regression_pls', '偏最小二乘回归（PLS）'),
          option('regression_residuals', '残差图'),
          option('regression_wls'),
          option('regression_logistic'),
          option('regression_nonlinear'),
        ]),
        group('假设检验', [
          option('normality', '正态性检验'),
          option('t_test', '单样本均值 t 检验'),
          option('z_test', '单样本均值 Z 检验'),
          option('single_std_test', '单样本标准差检验'),
          option('proportion_1', '单比率检验'),
          option('two_sample_t', '双样本 t 检验'),
          option('paired_t', '配对 t 检验'),
          option('proportion_2', '双比率检验'),
          option('variance_ratio', '双样本离散度检验'),
          option('multi_variance', '多样本标准差检验'),
          option('poisson_rates_1', '单样本泊松率检验'),
          option('poisson_rates_2', '双样本泊松率检验'),
          option('chi_square_contingency', '列联表与卡方检验'),
          option('chi_square_proportions', '比率卡方检验'),
        ]),
        group('方差分析', [
          option('one_way_anova', '单因子方差分析'),
          option('two_way_anova', '双因子方差分析'),
          option('regression_fixed_effects', '固定效应一般线性模型'),
          option('anova_mean_comparison'),
        ]),
        group('非参数检验', [
          option('sign', '单样本符号检验'),
          option('wilcoxon', '单样本 Wilcoxon 符号秩检验'),
          option('mann_whitney', 'Mann–Whitney 检验'),
          option('kruskal_wallis_columns', 'Kruskal–Wallis 检验'),
          option('mood_median_columns', 'Mood 中位数检验'),
          option('friedman', 'Friedman 检验'),
          option('runs', '游程检验'),
        ]),
        group('等效性检验', [
          option('equivalence_one', '单样本等效性检验'),
          option('equivalence_independent', '双独立样本等效性检验'),
          option('equivalence_paired', '配对样本等效性检验'),
        ]),
        group('多变量分析', [
          option('pca', '主成分分析'),
          option('cluster_observations', '观测聚类'),
          option('cluster_variables', '变量聚类'),
          option('kmeans', 'K-means 聚类'),
          option('factor_analysis', '因子分析'),
          option('discriminant_analysis', '判别分析'),
          option('correspondence', '简单对应分析'),
          option('multiple_correspondence', '多重对应分析'),
          option('pca_projection'),
          option('pca_explore'),
          option('discriminant_prediction'),
        ]),
        group('时间序列分析', [
          option('time_series'),
        ]),
        group('功效与样本量', [
          option('basic_power', '基础功效与样本量'),
          option('doe_power', '试验设计功效与样本量'),
        ]),
        group('试验设计（DOE）', [
          group('因子设计', [
            command('创建两水平全因子设计', () => designDialog.value?.open('full'), !!busy.value || !connected.value),
            command('创建两水平部分因子设计', () => designDialog.value?.open('fractional'), !!busy.value || !connected.value),
            command('创建一般全因子设计', () => designDialog.value?.open('general'), !!busy.value || !connected.value),
            command('创建多因子裂区设计', () => designDialog.value?.open('split_plot'), !!busy.value || !connected.value),
          ]),
          group('响应面设计', [
            command('创建中心复合设计', () => designDialog.value?.open('central_composite'), !!busy.value || !connected.value),
            command('创建 Box-Behnken 设计', () => designDialog.value?.open('box_behnken'), !!busy.value || !connected.value),
            option('doe_continuous_rsm_optimization', '优化响应面（DOE-4）'),
            option('doe_continuous_rsm_prediction', '响应面预测'),
            option('doe_overlay_contours', '叠加等高线'),
          ]),
          group('筛选设计', [
            command('创建 Plackett–Burman 设计', () => designDialog.value?.open('pb'), !!busy.value || !connected.value),
            command('创建筛选设计（DSD）', () => designDialog.value?.open('dsd'), !!busy.value || !connected.value),
          ]),
          group('混料设计', [
            command('创建混料设计', () => mixtureDesignDialog.value?.open(), !!busy.value || !connected.value),
            command('混料最优设计', openMixtureModification, !!busy.value || !connected.value),
            option('doe_mixture_prediction', '混料预测'),
            option('doe_mixture_optimization', '优化混料响应'),
            option('doe_mixture_plot', '混料图形'),
          ]),
          group('Taguchi 设计', [
            command('创建 Taguchi 设计（静态）', () => openTaguchiDesign('static'), !!busy.value || !connected.value),
            command('创建 Taguchi 设计（动态）', () => openTaguchiDesign('dynamic'), !!busy.value || !connected.value),
          ]),
          group('自定义设计', [
            command('定义自定义因子设计', () => openCustomDesign('custom_factorial'), !!busy.value || !selected.value || !!selected.value.filtered),
            command('定义自定义响应面设计', () => openCustomDesign('custom_rsm'), !!busy.value || !selected.value || !!selected.value.filtered),
            command('定义自定义筛选设计', () => openCustomDesign('custom_screening'), !!busy.value || !selected.value || !!selected.value.filtered),
          ]),
          group('设计管理', [
            command('修改设计', openModifyDesign, !!busy.value || !selected.value || !!selected.value.filtered),
            command('增加运行', openAugmentDesign, !!busy.value || !selected.value || !!selected.value.filtered),
            command('选择最优设计', () => optimalDesignDialog.value?.open(selected.value!.name, selected.value!.rows),
              !!busy.value || !selected.value || !!selected.value.filtered),
            option('doe_evaluate_design', '评价设计'),
            command('折叠两水平部分因子设计', openFoldover, !!busy.value || !selected.value || !!selected.value.filtered),
            command('改善 D-optimal 设计', openImproveDesign, !!busy.value || !selected.value || !!selected.value.filtered),
          ]),
          group('设计分析', [
            command('分析因子与响应面设计', () => openDesignAnalysis('continuous'), !!busy.value || !selected.value),
            command('分析筛选设计', () => openDesignAnalysis('continuous_screening'), !!busy.value || !selected.value),
            option('doe_mixture_fit', '分析混料设计'),
            command('分析 Taguchi 设计', () => openDesignAnalysis('taguchi'), !!busy.value || !selected.value),
            command('因子设计二元响应分析', () => openDesignAnalysis('factorial'), !!busy.value || !selected.value),
            command('筛选设计二元响应分析', () => openDesignAnalysis('screening'), !!busy.value || !selected.value),
            command('响应面二元响应分析', () => openDesignAnalysis('rsm'), !!busy.value || !selected.value),
            option('doe_variability', '因子设计变异性分析'),
            option('doe_dsd_selection'),
            option('doe_taguchi_dynamic'),
            option('doe_taguchi_noise'),
            option('doe_taguchi_noise_model'),
            option('doe_taguchi_best'),
            option('doe_taguchi_prediction'),
            option('doe_binary_prediction'),
            option('doe_binary_optimization'),
          ]),
        ]),
      ],
    },
    {
      label: '质量',
      items: [
        group('测量系统分析', [
          option('gage_rr_crossed', '量具 R&R 研究（交叉）'),
          option('gage_rr_nested', '量具 R&R 研究（嵌套）'),
          option('type1_gage', '量具研究（1 型）'),
          option('gage_linearity', '量具线性与偏倚'),
          option('attribute_agreement', '属性一致性分析'),
        ]),
        group('过程能力分析', [
          option('cpk', '过程能力分析 (Cpk)'),
          option('cpk_subgroup', '含子组的 Cpk'),
          option('process_capability', '正态过程能力（完整）', { distribution: 'normal', sixpack: false }),
          option('process_capability', '非正态过程能力', { distribution: 'weibull' }),
          option('process_capability', 'Box-Cox / Johnson 变换', { transform: 'boxcox', allow_no_specs: true }),
          option('process_capability', '正态能力 Sixpack', { sixpack: true }),
          option('process_capability', '非正态能力 Sixpack', { distribution: 'weibull', sixpack: true }),
          option('binomial_capability', '二项过程能力'),
          option('poisson_capability', '泊松过程能力'),
          option('capability_compare_stage'),
          option('capability_compare_time'),
        ]),
        group('控制图', [
          group('单值控制图', [
            option('spc_i_mr', '控制图 I-MR'),
            option('spc_i', '控制图 I（单值）'),
            option('spc_mr', '控制图 MR（移动极差）'),
          ]),
          group('子组控制图', [
            option('spc_xbar_r', '控制图 Xbar-R'),
            option('spc_xbar_s', '控制图 Xbar-S'),
            option('spc_xbar', '控制图 Xbar'),
            option('spc_r', '控制图 R'),
            option('spc_s', '控制图 S'),
            option('spc_median', '中位数控制图'),
          ]),
          group('计数控制图', [
            option('spc_np', '控制图 NP'),
            option('spc_p', '控制图 P'),
            option('spc_c', '控制图 C'),
            option('spc_u', '控制图 U'),
          ]),
          group('高级控制图', [
            option('spc_ewma', '高级 SPC 控制图'),
            option('spc_rare_g', '罕见事件控制图'),
            option('spc_compare_stage'),
            option('spc_compare_time'),
          ]),
        ]),
        command('容差区间', () => openAnalysis('tolerance_interval'), !!busy.value || !selected.value),
        command('六西格玛质量指标', () => openAnalysis('six_sigma_metrics'), !!busy.value || !selected.value),
        option('six_sigma_yields'),
        group('质量工具', [
          option('pareto', '帕累托图'),
          option('pareto_grouped'),
          option('run_chart', '运行图'),
          option('cause_effect', '因果图'),
          option('multi_vari', '多变异图'),
        ]),
      ],
    },
    {
      label: '图形',
      scrollable: true,
      items: [
        { ...command('通用绘图器', openPlotBuilder, !!busy.value || !selected.value?.rows || !columns.value.length), icon: 'plot' },
        { ...command('多图布局', () => graphLayouts.value?.show(), !!busy.value || !connected.value), icon: 'layout' },
        ...graphSection('distribution', [
          option('histogram', '直方图与分布拟合'),
          option('histogram_grouped', '分组直方图'),
          option('histogram_xy', '二维直方图'),
          option('box_wide', '多变量箱线图'),
          option('dotplot', '点图'),
          option('plot_stem', '茎叶图'),
          option('plot_ecdf', '经验累积分布函数图'),
          option('normal_probability_plot'),
          option('histogram_wide'),
        ]),
        ...graphSection('category', [
          option('box_grouped', '分组箱线图'),
          option('bar', '条形图'),
          option('count_grouped', '分组计数图'),
          option('pie', '饼图'),
          option('plot_individual', '单值图'),
          option('plot_interval', '区间图'),
          option('count_wide'),
          option('box_hue'),
        ]),
        ...graphSection('relation', [
          option('scatter', '散点图'),
          option('scatter_matrix', '矩阵图'),
          option('plot_bubble', '气泡图'),
          option('plot_marginal', '边际图'),
        ]),
        ...graphSection('trend', [
          option('line', '线条图'),
          option('time_trend', '时间序列图'),
          option('area', '区域图'),
          option('line_wide'),
        ]),
        ...graphSection('probability', [
          option('distribution_probability_chart', '概率图'),
          option('distribution_probability_comparison', '概率图对比'),
          option('plot_probability', '样本概率图'),
        ]),
        ...graphSection('surface', [
          option('contour', '等值线图'),
          option('scatter3d', '三维散点图'),
          option('surface', '三维曲面图'),
          option('doe_mixture_plot'),
        ]),
      ],
    },
    {
      label: '帮助',
      items: [
        command('帮助文档', openHelp, !!busy.value || !connected.value, 'F1'),
        command('查看错误日志', () => readSupport('log'), !!busy.value || !connected.value),
        command('打印数据框', () => worksheetText.value?.show('text'), !!busy.value || !selected.value),
        command('关于', () => showSupport('关于 MiniJMP')),
      ],
    },
  ]
})

const dialog = ref<HTMLDialogElement>()
const report = shallowRef<Omit<Analysis, 'png' | 'result_index'> & Partial<Pick<Analysis, 'result_index'>>>()
const pcaChartInput = ref<PcaChartOptions>()
const pcaChartLabels: Record<string, string> = { auto: '自动', score: '得分图', loading: '载荷图',
  biplot: '双标图', scree: '碎石图', cumulative: '累计贡献率', t2: 'T² 统计量', q: 'Q 统计量' }
watch(() => report.value?.pca_chart, chart => {
  pcaChartInput.value = chart ? { ...chart.options } : undefined
})
const pcaScoreAxes = computed(() => ['auto', 'score', 'loading', 'biplot'].includes(pcaChartInput.value?.chart ?? '')
  && (report.value?.pca_chart?.components ?? 0) > 1)
const pcaColorAvailable = computed(() => pcaScoreAxes.value && pcaChartInput.value?.chart !== 'loading')
const scatter = shallowRef<ChartData>()
const scatterPlot = ref<InstanceType<typeof ScatterPlot>>()
const scatterRevision = ref(0)
const trend = shallowRef<TrendData>()
const trendRevision = ref(0)
const trendPlot = ref<InstanceType<typeof TrendPlot>>()
const resultTitle = ref('')
const navigatorWidth = ref(180)
const visibleBlocks = computed(() => presentation(report.value?.report ?? [], resultTitle.value))
const resultSource = ref('')
const results = ref<ResultItem[]>([])
const resultIndex = ref<number>()
const sourceContext = shallowRef<import('./bridge').ResultSource>()
const sourceStatusText = {
  current: '当前来源数据', historical: '历史结果（来源版本已变化）',
  missing: '历史结果（来源工作表已移除）', unknown: '无法核对来源版本',
}
watch([panel, resultIndex, revision, datasets, () => report.value?.prediction_sheet], async ([view, index], _, onCleanup) => {
  sourceContext.value = undefined
  if (view !== 'result' || index === undefined) return
  let active = true
  onCleanup(() => { active = false })
  try {
    const source = await (await desktop()).result_source?.(index)
    if (active) sourceContext.value = source
  } catch {
    // Provenance is optional; an unreadable context is not a current result.
  }
})
const regressionPredictionSheet = ref('')
const regressionPredictionWeight = ref('')
const regressionPredictionRevision = ref(0)
watch(() => report.value?.result_id ?? resultIndex.value, () => {
  regressionPredictionSheet.value = report.value?.prediction_sheet ?? ''
  regressionPredictionWeight.value = report.value?.prediction_weight ?? ''
})

function remapPredictionTarget(oldName: string, newName = '') {
  // A user may have an unsent choice different from the historical report target.
  if (regressionPredictionSheet.value === oldName) {
    regressionPredictionSheet.value = newName
    if (!newName) regressionPredictionWeight.value = ''
  }
}

function predictionColumns(target: () => string) {
  const available = shallowRef<Column[]>([])
  watch(target, async (name, _, onCleanup) => {
    available.value = []
    if (!name) return
    let current = true
    onCleanup(() => { current = false })
    try {
      const fields = await (await desktop()).schema(name)
      if (current) available.value = fields
    } catch (reason) {
      if (current) error.value = (reason as Error).message ?? String(reason)
    }
  })
  return available
}

const resultPredictionColumns = predictionColumns(() =>
  report.value?.regression?.weighted ? regressionPredictionSheet.value : '')
const fitPredictionColumns = predictionColumns(() =>
  method.value?.id === 'regression_wls' ? String(parameters.value.prediction_dataset ?? '') : '')
const regressionCharts: Record<string, string> = {
  observed: '实测与预测', residual: '残差与拟合值', qq: '残差 QQ', sequence: '残差序列',
  influence: '影响点诊断', coefficients: '系数置信区间', comparison: '模型比较',
  prediction: '预测图', roc: 'ROC 曲线', probabilities: '类别概率', confusion: '分类矩阵',
  cv: '交叉验证误差', scores: '潜变量得分', loadings: '潜变量载荷', vip: '变量重要性（VIP）',
}
const taguchiConfirmation = ref<{
  result: number; name: string; column: number; parameters: Record<string, ParameterValue>; snapshot: string
}>()
const resultImage = ref('')
const figureView = ref<'saved' | 'live'>('saved')
const savedFigures = computed(() => report.value?.figures ?? [])
const showSavedFigures = computed(() => figureView.value === 'saved' && savedFigures.value.length > 0)
const figureLabels = { ...regressionCharts, ...pcaChartLabels }
watch(resultIndex, () => { figureView.value = 'saved' }, { flush: 'sync' })
const chartOptions = shallowRef<{
  index: number; resultId: string; figureId: string; controls: ChartStyleControls
}>()
const chartOptionsError = ref('')
const canEditFigure = computed(() => resultIndex.value !== undefined && !!report.value?.result_id
  && !showSavedFigures.value && Boolean(scatter.value || trend.value || (report.value?.figure_editable && resultImage.value)))
function openChartOptions(figureId = '__main__') {
  const index = resultIndex.value, resultId = report.value?.result_id
  if (index === undefined || !resultId) return
  chartOptionsError.value = ''
  void action('正在读取图形选项…', async () => {
    const controls = await (await desktop()).chart_style_controls(index, figureId, resultId)
    if (resultIndex.value === index && report.value?.result_id === resultId)
      chartOptions.value = { index, resultId, figureId, controls }
  })
}
function refreshSnapshot(snapshot: Snapshot, index: number) {
  report.value = { ...snapshot, result_index: index }
  if (snapshot.chart?.kind === 'scatter') {
    scatter.value = snapshot.chart.data
    scatterRevision.value++
    trend.value = undefined
    resultImage.value = ''
  } else if (snapshot.chart?.kind === 'time_trend') {
    scatter.value = undefined
    trend.value = snapshot.chart.data
    trendRevision.value++
    resultImage.value = ''
  } else {
    scatter.value = undefined
    trend.value = undefined
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
  }
}
function applyChartStyle(style: ChartStyle) {
  const target = chartOptions.value
  if (!target || busy.value) return
  const { index, resultId, figureId, controls } = target
  const keepOnFailure = ['line', 'scatter', 'distribution'].includes(controls.mode)
  if (!keepOnFailure) chartOptions.value = undefined
  chartOptionsError.value = ''
  const stillSelected = () => resultIndex.value === index && report.value?.result_id === resultId
  if (!stillSelected()) {
    error.value = '图形所属结果已变化，请重新打开图形选项。'
    return
  }
  void action('正在更新图形…', async () => {
    try {
      const snapshot = await (await desktop()).update_result_figure_style(
        index, figureId, style, resultId, controls.figure_token)
      if (keepOnFailure && chartOptions.value === target) chartOptions.value = undefined
      if (stillSelected() && snapshot.result_id === resultId) refreshSnapshot(snapshot, index)
      results.value = await (await desktop()).result_history()
    } catch (reason) {
      if (!keepOnFailure || chartOptions.value !== target) throw reason
      chartOptionsError.value = (reason as Error).message ?? String(reason)
    }
  })
}
const settings = ref<HTMLDialogElement>()
const pi = ref<HTMLDialogElement>()
const csv = ref<HTMLDialogElement>()
const tableDialog = ref<HTMLDialogElement>()
const worksheetCalculation = ref<InstanceType<typeof WorksheetCalculation>>()
const worksheetReshape = ref<InstanceType<typeof WorksheetReshape>>()
const worksheetTransform = ref<InstanceType<typeof WorksheetTransform>>()
const worksheetText = ref<InstanceType<typeof WorksheetText>>()
const worksheetTools = ref<InstanceType<typeof WorksheetTools>>()
const supportDialog = ref<HTMLDialogElement>()
const supportTitle = ref('')
const supportText = ref('')
const analysisGuide = ref<InstanceType<typeof AnalysisGuide>>()
const worksheetCleaning = ref<InstanceType<typeof WorksheetCleaning>>()
const columnConversion = ref<InstanceType<typeof ColumnConversion>>()
const designDialog = ref<InstanceType<typeof DesignDialog>>()
const improveDesignDialog = ref<InstanceType<typeof ImproveDesignDialog>>()
const augmentDesignDialog = ref<InstanceType<typeof AugmentDesignDialog>>()
const optimalDesignDialog = ref<InstanceType<typeof OptimalDesignDialog>>()
const customDesignDialog = ref<InstanceType<typeof CustomDesignDialog>>()
const foldoverDialog = ref<InstanceType<typeof FoldoverDialog>>()
const modifyDesignDialog = ref<InstanceType<typeof ModifyDesignDialog>>()
const mixtureModificationDialog = ref<InstanceType<typeof MixtureModificationDialog>>()
const mixtureDesignDialog = ref<InstanceType<typeof MixtureDesignDialog>>()
const taguchiDesignDialog = ref<InstanceType<typeof TaguchiDesignDialog>>()
const timeProcessingDialog = ref<InstanceType<typeof TimeProcessingDialog>>()
const timeAnomalyDialog = ref<InstanceType<typeof TimeAnomalyDialog>>()
const tableAction = ref<'filter' | 'edit' | 'rename' | 'rename-column' | 'formula' | 'insert-rows' | 'copy-rows' | 'delete-rows' | 'append-column'>('filter')
const tableColumn = ref(0)
const tableRow = ref(0)
const tableText = ref('')
const rowCount = ref(1)
const filterOperator = ref('包含文本')
const filterUpper = ref('')
const formulaColumn = ref('')
const formulaLink = ref(true)
const formulaInfo = shallowRef<FormulaInfo>()
const formulaAuto = ref(true)
const csvOptions = ref<CsvOptions>({ delimiter: ',', encoding: 'utf-8-sig', header: true })
const csvNames = ref('')
const csvCustomDelimiter = ref('')
const csvCustomEncoding = ref('')
const csvHeaderRow = ref(1)
const csvPreview = shallowRef<{ headers: string[]; rows: Cell[][] }>()
const csvError = ref('')
const configPath = ref('')
const piConfigInfo = shallowRef<PiConfigInfo>()
const piConfigConfirmed = ref(false)
let piConfigEdit = 0
const piConfigEditable = computed(() => piConfigConfirmed.value
  && (piConfigInfo.value?.loaded || piConfigInfo.value?.missing)
  && configPath.value.trim() === piConfigInfo.value.config_path)
const piConfigQueryable = computed(() => piConfigEditable.value && piConfigInfo.value?.exists)
const piServer = ref('')
const piUser = ref('')
const piPassword = ref('')
const piSdk = ref('AF')
const tags = ref('')
const start = ref('*-1d')
const end = ref('*')
const interval = ref('1m')
const customPiInterval = ref('')
const tagMask = ref('')
const foundTags = ref<string[]>([])
const checkedTags = ref<string[]>([])
const tagStatus = ref('')
const piBusy = ref(false)
const piCommitting = ref(false)
let piRequestId = 0
const piImportSession = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
let activePiImportId: string | null = null
const title = computed(() => selected.value?.name ?? '工作区')
const hasResults = computed(() => Boolean(report.value || scatter.value || trend.value || resultImage.value))
const hasGraph = computed(() => Boolean(scatter.value || trend.value || resultImage.value || savedFigures.value.length))
const singleSampleSummaries: Record<string, string[]> = {
  t_test: ['sample_n', 'sample_mean', 'sample_std'],
  z_test: ['sample_n', 'sample_mean'],
  single_std_test: ['sample_n', 'sample_std'],
}
const singleSampleSummary = computed(() =>
  singleSampleSummaries[method.value?.id ?? '']?.every(key => typeof parameters.value[key] === 'number') ?? false)
const varianceSummary = computed(() => method.value?.id === 'variance_ratio' && parameters.value.input_mode === '汇总')
const proportionGroups = computed(() => method.value?.id === 'proportion_2' ? [1, 2]
  : method.value?.id === 'proportion_1' ? [1] : [])
function hasProportionSummary(group: number) {
  return typeof parameters.value[`events_${group}`] === 'number'
    && typeof parameters.value[`trials_${group}`] === 'number'
}
const proportionFit = computed(() => method.value?.id === 'chi_square_proportions'
  || method.value?.id === 'chi_square_proportions_summary')
const probabilityLevels = ref<{ label: string; count: number | string; value: number | '' }[]>([])
const probabilityError = ref('')
const inputModeGroups = [
  { title: '确定性筛选设计分析', choices: { doe_definitive_screening: '指定模型', doe_dsd_selection: '自动选模' } },
  { title: '六西格玛质量指标', choices: { six_sigma_metrics: '单工序指标', six_sigma_yields: '多工序良率' } },
  { title: '高级 SPC 控制图', choices: { spc_ewma: 'EWMA', spc_cusum: 'CUSUM', spc_nelson: 'Nelson', spc_t2: 'Hotelling T²' } },
  { title: '罕见事件控制图', choices: { spc_rare_g: 'G 控制图', spc_rare_t: 'T 控制图' } },
  ...Object.entries({ xbar_r: '控制图 Xbar-R', xbar_s: '控制图 Xbar-S', xbar: '控制图 Xbar',
    r: '控制图 R', s: '控制图 S', median: '中位数控制图' })
    .map(([id, title]) => ({ title, choices: {
      [`spc_${id}`]: '子组标识列', [`spc_${id}_fixed`]: '固定子组大小', [`spc_${id}_wide`]: '每行一个子组',
    } })),
  { title: '时间序列分析', choices: { time_series: '固定周期', dated_time_series: '时间戳列' } },
  { title: 'Mann–Whitney 检验', choices: { mann_whitney: '数据位于不同列', mann_whitney_grouped: '数据与分组列' } },
  { title: 'Kruskal–Wallis 检验', choices: { kruskal_wallis_columns: '数据位于不同列', kruskal_wallis: '数据与分组列' } },
  { title: 'Mood 中位数检验', choices: { mood_median_columns: '数据位于不同列', mood_median: '数据与分组列' } },
  { title: '列联表与卡方检验', choices: { chi_square_contingency: '原始分类数据', chi_square_contingency_summary: '汇总频数' } },
  { title: '比率卡方检验', choices: { chi_square_proportions: '原始分类数据', chi_square_proportions_summary: '汇总计数' } },
  { title: '单因子方差分析', choices: { one_way_anova: '堆叠数据', one_way_anova_columns: '数据位于不同列' } },
]
const regressionModels = {
  regression_ols: '普通最小二乘（OLS）',
  regression_wls: '加权最小二乘（WLS）',
  regression_logistic: '二元 Logistic',
  regression_nonlinear: '非线性',
  regression_poisson: '泊松',
  regression_nominal: '名义 Logistic',
  regression_ordinal: '有序 Logistic',
  regression_pls: '偏最小二乘（PLS）',
}
const regressionModel = computed(() => Object.hasOwn(regressionModels, method.value?.id ?? ''))
const pilotMethods: Record<string, string> = {
  pca: 'pca', spc_i_mr: 'imr', process_capability: 'capability', two_way_anova: 'two-way-anova',
}
const analysisPilot = computed(() => regressionModel.value ? 'regression' : pilotMethods[method.value?.id ?? ''])
const regressionCategorical = ref<number[]>([])
const regressionResponses = ref<number[]>([])
const regressionLevels = ref<string[]>([])
const regressionLevelOrder = ref<(number | null)[]>([])
const regressionReference = ref<number | null>(null)
const regressionLevelError = ref('')
const regressionInputRevision = ref(0)
type RegressionRoleDraft = { categorical: number[]; responses: number[]; levels: string[];
  reference: number | null; order: (number | null)[] }
const classificationResponse = computed(() => ['regression_nominal', 'regression_ordinal'].includes(method.value?.id ?? '')
  ? analysisColumns.value[0] : undefined)
watch([classificationResponse, () => selected.value?.name, regressionInputRevision, () => method.value?.id],
  async ([column, name, _revision, methodId], _, onCleanup) => {
  regressionLevels.value = []
  regressionLevelOrder.value = []
  regressionReference.value = null
  regressionLevelError.value = ''
  if (column === undefined || column < 0 || !name) return
  const saved = inputModeSelections.get(methodId ?? '')
  let current = true
  onCleanup(() => { current = false })
  try {
    const levels = await (await desktop()).regression_response_levels(name, column)
    if (current) {
      regressionLevels.value = levels
      const draft = saved?.columns[0] === column ? saved.regression : undefined
      const stable = draft && draft.levels.length === levels.length && draft.levels.every((level, i) => level === levels[i])
      regressionReference.value = stable ? draft.reference : null
      regressionLevelOrder.value = stable ? [...draft.order] : levels.map(() => null)
    }
  } catch (reason) {
    if (current) regressionLevelError.value = (reason as Error).message ?? String(reason)
  }
})
const nonlinearPresets: Record<string, string> = {
  'a*exp(b*x)+c': '{"a":1,"b":0.1,"c":0}',
  'a*x**b': '{"a":1,"b":1}',
  'a/(1+exp(-b*(x-c)))': '{"a":1,"b":1,"c":0}',
}
const inputModeGroup = computed(() => inputModeGroups.find(group => method.value?.id && method.value.id in group.choices))
const advancedSpc = computed(() => ['spc_ewma', 'spc_cusum', 'spc_nelson', 'spc_t2', 'spc_rare_g', 'spc_rare_t']
  .includes(method.value?.id ?? ''))
const spcAnalysis = computed(() => !!method.value?.id.startsWith('spc_'))
const capabilityAnalysis = computed(() => ['process_capability', 'capability_compare_stage',
  'capability_compare_time'].includes(method.value?.id ?? ''))
const usesCapabilityGroupColumn = computed(() => capabilityAnalysis.value
  && (analysisColumns.value[(method.value?.columns.length ?? 1) - 1] ?? -1) >= 0)
const spcChoiceLabels: Record<string, string> = { between: '间隔', until: '含终点', dates: '事件日期',
  exponential: '指数', weibull: 'Weibull' }
const nelsonRuleLabels = ['单点超出 3σ', '连续 9 点在中心同侧', '连续 6 点严格递增或递减',
  '连续 14 点严格交替升降', '连续 3 点中至少 2 点超 2σ 且同侧',
  '连续 5 点中至少 4 点超 1σ 且同侧', '连续 15 点均在 1σ 内（含边界）', '连续 8 点均在 1σ 外']
const selectedNelsonRules = computed({
  get: () => String(parameters.value.rules ?? '').split(',').filter(Boolean).map(Number),
  set: (rules: number[]) => { parameters.value.rules = rules.join(',') },
})
const inputModeSelections = new Map<string, { columns: number[]; multiple: number[];
  parameters: Record<string, ParameterValue>; olsSpec: 'automatic' | 'explicit'; regression?: RegressionRoleDraft;
  chartBatch: ChartBatchDraft }>()
const phaseChartTypes: Record<string, string> = { spc_i_mr: 'I-MR', spc_xbar_r: 'Xbar-R', spc_xbar_s: 'Xbar-S',
  spc_xbar_r_fixed: 'Xbar-R', spc_xbar_s_fixed: 'Xbar-S' }
const phaseChart = computed(() => phaseChartTypes[method.value?.id ?? ''])
const phaseSettings = ref({ enabled: false, split: 'stage', column: -1, cutoff: '', limitMode: 'independent', alpha: .05 })
const phaseComparison = computed(() => !!phaseChart.value && phaseSettings.value.enabled)
// Only reject columns known to violate an explicitly real-valued role.
// In particular, object/string columns may be valid numeric inputs.
function permitsRealValues(column: Column) {
  return !/^complex\d*(?:\[|$)/i.test(column.dtype)
}
const pilotRoles = computed<VariableRoleSpec[]>(() => {
  if (analysisPilot.value === 'pca')
    return [{ id: 'variables', label: '分析变量', multiple: true, required: true,
      eligible: permitsRealValues, hint: '可选择数值或能转换为数值的文本列。' }]
  if (analysisPilot.value === 'regression') {
    const roles: VariableRoleSpec[] = [
      { id: 'response', label: '响应 Y', required: true, conflicts: ['predictors', 'responses'],
        eligible: ['regression_nominal', 'regression_ordinal'].includes(method.value?.id ?? '') ? undefined : permitsRealValues },
      { id: 'predictors', label: '解释变量 X', required: true, multiple: true, orderMatters: true,
        conflicts: ['response', 'responses'],
        eligible: ['regression_pls', 'regression_nonlinear'].includes(method.value?.id ?? '') ? permitsRealValues : undefined },
    ]
    if (method.value?.id === 'regression_wls') roles.push({ id: 'weight', label: '逆方差权重列', required: true,
      eligible: permitsRealValues, hint: '使用正的逆方差权重。' })
    if ('categorical' in parameters.value) roles.push({ id: 'categorical', label: '分类因子', multiple: true,
      orderMatters: true })
    if (method.value?.id === 'regression_pls') roles.push({ id: 'responses', label: '其他响应列',
      multiple: true, orderMatters: true, conflicts: ['response', 'predictors'], eligible: permitsRealValues })
    return roles
  }
  if (analysisPilot.value === 'imr') return [
    { id: 'measurement', label: '测量列', required: true, conflicts: ['axis', 'phase'] },
    phaseComparison.value ? { id: 'phase', label: phaseSettings.value.split === 'stage' ? '阶段标识列' : '时间列',
      required: true, conflicts: ['measurement'] }
      : { id: 'axis', label: '横轴标识列', conflicts: ['measurement'] },
  ]
  if (analysisPilot.value === 'capability') return [
    { id: 'measurement', label: '测量列', required: true, conflicts: ['subgroup'] },
    ...(capabilityGrouping.value === 'column'
      ? [{ id: 'subgroup', label: '子组标识列', required: true, conflicts: ['measurement'] }] : []),
  ]
  if (analysisPilot.value === 'two-way-anova') return [
    { id: 'anova_response', label: '响应 Y', required: true, conflicts: ['factor_a', 'factor_b'] },
    { id: 'factor_a', label: '因子 A', required: true, conflicts: ['anova_response', 'factor_b'] },
    { id: 'factor_b', label: '因子 B', required: true, conflicts: ['anova_response', 'factor_a'] },
  ]
  return []
})
function roleColumn(index: number | undefined) {
  return index !== undefined && index >= 0 ? [index] : []
}
const pilotSelections = computed<Record<string, number[]>>(() => ({
  variables: analysisMultiple.value, response: roleColumn(analysisColumns.value[0]),
  predictors: analysisMultiple.value, categorical: regressionCategorical.value, responses: regressionResponses.value,
  weight: roleColumn(columns.value.findIndex(column => column.name === parameters.value.weight)),
  measurement: roleColumn(analysisColumns.value[0]), axis: roleColumn(analysisColumns.value[1]),
  phase: roleColumn(phaseSettings.value.column), subgroup: roleColumn(analysisColumns.value[1]),
  anova_response: roleColumn(analysisColumns.value[2]), factor_a: roleColumn(analysisColumns.value[0]),
  factor_b: roleColumn(analysisColumns.value[1]),
}))
function assignPilotVariables(role: string, indices: number[]) {
  const first = indices[0] ?? -1
  if (role === 'variables' || role === 'predictors') analysisMultiple.value = indices
  else if (role === 'categorical') regressionCategorical.value = indices
  else if (role === 'responses') regressionResponses.value = indices
  else if (role === 'weight') parameters.value.weight = columns.value[first]?.name ?? null
  else if (role === 'phase') phaseSettings.value.column = first
  else if (['response', 'measurement', 'factor_a'].includes(role)) analysisColumns.value[0] = first
  else if (['axis', 'subgroup', 'factor_b'].includes(role)) analysisColumns.value[1] = first
  else if (role === 'anova_response') analysisColumns.value[2] = first // Wire order stays [A,B,Y].
}
function updateCapabilityGrouping() {
  if (capabilityGrouping.value === 'column') {
    analysisColumns.value[1] = capabilityGroupDraft.value === analysisColumns.value[0] ? -1 : capabilityGroupDraft.value
  } else {
    capabilityGroupDraft.value = analysisColumns.value[1] ?? -1
    analysisColumns.value[1] = -1
  }
}
/* Generic Phase 3 roles for the remaining multi-column and fixed-role
   analyses. The wire order stays analysisColumns (fixed roles) followed by
   analysisMultiple (the multi tail), exactly as selectedAnalysisColumns
   submits it. Order only matters where the backend treats position as
   meaning (paired X/Y in time-series correlation); symmetric group sets
   keep remove-only rows. */
const orderedPairMethods = new Set(['time_series', 'dated_time_series'])
const unorderedTailMethods = new Set([
  'describe_multiple', 'one_way_anova_columns', 'anova_mean_comparison',
  'multi_variance', 'kruskal_wallis_columns', 'mood_median_columns',
  'chi_square_contingency_summary', 'correlation_matrix', 'histogram_wide',
  'bar', 'area', 'dotplot', 'plot_ecdf', 'plot_individual', 'plot_interval',
  'cluster_observations', 'cluster_variables', 'factor_analysis',
  'multiple_correspondence', 'time_trend', 'spc_xbar_wide', 'spc_r_wide',
  'spc_s_wide', 'spc_xbar_r_wide', 'spc_xbar_s_wide', 'spc_median_wide',
  'spc_t2', 'box_wide', 'count_wide', 'line_wide', 'scatter_matrix',
])
const genericTailLabel = computed(() => method.value?.id === 'correspondence'
  ? (frequencyCorrespondence.value ? '频数列' : '分类变量')
  : method.value?.columns.at(-1) ?? '变量')
const measuredComparison = new Set(['bar', 'scatter_matrix', 'count_wide'])
const comparisonTimes = ref<number[]>([])
function genericTailEligible(column: Column, index: number) {
  const id = method.value?.id ?? ''
  if (measuredComparison.has(id)) return !comparisonTimes.value.includes(index)
  if (id === 'time_trend') return trendNumericColumns.value.includes(index)
  if (id === 'doe_variability') return designResponses.value.includes(column.name)
  return !(clustering.value || frequencyCorrespondence.value
    || id === 'factor_analysis' || id === 'discriminant_analysis')
    || realNumericColumn(column)
}
const genericRoles = computed<VariableRoleSpec[] | null>(() => {
  const m = method.value
  if (!m || analysisPilot.value) return null
  if (['two_sample_t', 'discriminant_prediction', 'cause_effect'].includes(m.id)) return null
  const id = m.id
  if (fixedEffects.value) {
    return [
      { id: 'fixed_response', label: '响应 Y', required: true, eligible: permitsRealValues,
        conflicts: ['fixed_factors', 'fixed_covariates'] },
      { id: 'fixed_factors', label: '固定因子', multiple: true, conflicts: ['fixed_response', 'fixed_covariates'] },
      { id: 'fixed_covariates', label: '连续协变量', multiple: true, orderMatters: true,
        conflicts: ['fixed_response', 'fixed_factors'] },
    ]
  }
  if (id === 'doe_variability') {
    const single = parameters.value.mode === '独立运行单响应'
    return [{ id: 'variables', label: '响应列', multiple: !single, required: true,
      eligible: (_column, index) => designResponses.value.includes(columns.value[index]?.name ?? ''),
      hint: single ? '请选择一个响应列。' : undefined }]
  }
  if (id === 'correspondence') {
    return [{ id: 'variables', label: genericTailLabel.value, multiple: true, required: true,
      eligible: (_column, index) => (frequencyCorrespondence.value
        ? Number(parameters.value.row_label ?? -1) !== index : true),
      hint: frequencyCorrespondence.value ? '第一列为行索引，其余为频数列。' : '选择两个分类变量。' }]
  }
  if (!m.multiple_columns) return null
  const fixedIds = analysisRoles.value.map(entry => `fixed_${entry.index}`)
  const roles: VariableRoleSpec[] = analysisRoles.value.map((entry, position) => ({
    id: `fixed_${entry.index}`,
    label: entry.role,
    required: entry.index < (m.columns.length - (m.optional_columns ?? 0)),
    eligible: binaryMethod.value || usesDesignResponse.value
      ? (column: Column) => (!binaryMethod.value || binaryResponses.value.includes(column.name))
        && (!usesDesignResponse.value || designResponses.value.includes(column.name))
      : undefined,
    conflicts: fixedIds.filter(other => other !== `fixed_${entry.index}` && orderedPairMethods.has(id)),
  }))
  const tail: VariableRoleSpec = {
    id: 'variables',
    label: genericTailLabel.value,
    multiple: true,
    required: true,
    orderMatters: orderedPairMethods.has(id) && !unorderedTailMethods.has(id),
    eligible: genericTailEligible,
    hint: measuredComparison.has(id) && comparisonTimes.value.length ? '日期时间或时间差请先转换为经过时间（如秒）。' : undefined,
    conflicts: fixedIds,
  }
  return [...roles, tail]
})
const genericSelections = computed<Record<string, number[]>>(() => {
  const values: Record<string, number[]> = { variables: analysisMultiple.value }
  if (fixedEffects.value) {
    values.fixed_response = roleColumn(analysisColumns.value[0])
    values.fixed_factors = fixedFactorColumns.value
    values.fixed_covariates = analysisMultiple.value
    return values
  }
  for (const entry of analysisRoles.value)
    values[`fixed_${entry.index}`] = roleColumn(analysisColumns.value[entry.index])
  return values
})
function assignGenericVariables(role: string, indices: number[]) {
  const first = indices[0] ?? -1
  if (role === 'variables') { analysisMultiple.value = indices; return }
  if (role === 'fixed_response') { analysisColumns.value[0] = first; return }
  if (role === 'fixed_factors') { fixedFactorColumns.value = indices; return }
  if (role === 'fixed_covariates') { analysisMultiple.value = indices; return }
  const match = /^fixed_(\d+)$/.exec(role)
  if (match) analysisColumns.value[Number(match[1])] = first
}
const scatterFits = ref<TrendSpecs>({})
const guides = ref<GuideSettings>({})
const multiGuides = ref<GuideSettings>({})
watch(analysisColumns, () => {
  if (method.value?.id === 'scatter') scatterFits.value = {}
}, { deep: true })
function scatterRequest() {
  const [x, y, group] = analysisColumns.value
  return { mode: 'scatter', name: selected.value?.name, x, y, group: group >= 0 ? group : null,
    options: { ...parameters.value } }
}
const lineAxes = ref(defaultLineAxes())
const lineYColumns = ref<number[]>([])
const lineMulti = computed(() => method.value?.id === 'line' && lineAxes.value.mode !== 'single')
const lineNames = computed(() => Object.fromEntries(lineYColumns.value.map(index => ['c' + index, columns.value[index].name])))
const lineRoles: VariableRoleSpec[] = [
  { id: 'line-x', label: 'X 数据列', required: true, conflicts: ['line-y'] },
  { id: 'line-y', label: 'Y 数据列', required: true, multiple: true, orderMatters: true,
    eligible: permitsRealValues, conflicts: ['line-x'] },
]
function assignLineColumns(role: string, indices: number[]) {
  if (role === 'line-y') lineYColumns.value = indices
  else analysisColumns.value[0] = indices[0] ?? -1
}
watch(lineMulti, (multi, wasMulti) => {
  if (multi && !wasMulti && !lineYColumns.value.length && analysisColumns.value[1] >= 0)
    lineYColumns.value = [analysisColumns.value[1]]
})
const useVariablePicker = computed(() => Boolean(lineMulti.value || analysisPilot.value || genericRoles.value))
const advancedTimeSeries = computed(() => ['time_series', 'dated_time_series'].includes(method.value?.id ?? ''))
const usesTimeSeriesPair = computed(() => ['correlation', 'all'].includes(String(parameters.value.analysis)))
const timeSeriesLabels: Record<string, string> = { all: '全部分析', correlation: '相关分析',
  decomposition: '趋势与季节分解', stationarity: '平稳性检验', ARIMA: 'ARIMA 建模',
  SARIMA: 'SARIMA 建模', auto_arima: '自动选择 ARIMA', moving_average: '移动平均',
  single_exponential: '简单指数平滑', double_exponential: '双指数平滑', winters: 'Winters 平滑',
  series: '原始序列', acf: '自相关 ACF', pacf: '偏自相关 PACF', ccf: '交叉相关 CCF',
  trend: '趋势分析', residual: '模型残差', residual_qq: '残差 QQ', forecast: '模型预测', smoothing: '平滑与预测' }
const fixedEffects = computed(() => method.value?.id === 'regression_fixed_effects')
const fixedFactorColumns = ref<number[]>([])
const fixedInteractions = ref<number[][]>([])
const fixedPredictors = computed(() => [...fixedFactorColumns.value, ...analysisMultiple.value])
const summarizedTSamples = computed(() => method.value?.id === 'two_sample_t'
  ? tSampleSources.value.map(source => source === 'summary')
  : [])
const selectedAnalysisColumns = computed(() =>
  [...analysisColumns.value.filter((_, index) => !singleSampleSummary.value && !varianceSummary.value
      && !summarizedTSamples.value[index]
      && !(phaseComparison.value && method.value?.columns[index] === '横轴标识列')
      && !(advancedTimeSeries.value && !usesTimeSeriesPair.value && index === (method.value?.columns.length ?? 0) - 1)),
  ...(fixedEffects.value ? fixedPredictors.value : analysisMultiple.value)]
    .filter(index => index >= 0))
const trendNumericColumns = ref<number[]>([])
const trendAxes = ref<Record<number, number>>({})
const trendAxisTitles = ref<Record<number, string>>({})
const trendAxisCount = computed(() => parameters.value.mode === '单 Y 轴' ? 1
  : parameters.value.mode === '双 Y 轴' ? 2 : Math.max(1, selectedAnalysisColumns.value.length))
function trendAxis(index: number) {
  return Math.min(trendAxes.value[index] ?? 1, trendAxisCount.value)
}
const usedTrendAxes = computed(() => [...new Set(selectedAnalysisColumns.value.map(trendAxis))].sort((a, b) => a - b))
const lineGuideAxes = computed(() => method.value?.id === 'time_trend' ? usedTrendAxes.value
  : lineMulti.value ? Object.values(selectedLineAxes(lineAxes.value, lineNames.value).assignments) : [1])
const guideDraft = computed({
  get: () => lineMulti.value ? multiGuides.value : guides.value,
  set: value => { if (lineMulti.value) multiGuides.value = value; else guides.value = value },
})
// The two menu line modes use different variable pickers. Retain their drafts
// on mode switches, but never carry a per-curve choice to a different data set.
watch(() => method.value?.id === 'time_trend'
  ? JSON.stringify([selectedAnalysisColumns.value, parameters.value.sample_order, parameters.value.time_column])
  : method.value?.id === 'line_wide' ? JSON.stringify(selectedAnalysisColumns.value)
    : method.value?.id === 'line' ? JSON.stringify(analysisColumns.value) : '', () => { guides.value = {} })
watch(() => method.value?.id === 'line' ? JSON.stringify([analysisColumns.value[0], lineYColumns.value]) : '',
  () => { multiGuides.value = {} })
function guideRequest() {
  const trend = method.value?.id === 'time_trend'
  const indices = lineMulti.value ? [analysisColumns.value[0], ...lineYColumns.value] : selectedAnalysisColumns.value
  const options = { ...parameters.value }
  if (trend) {
    options.assignments = JSON.stringify(Object.fromEntries(indices.map(index => [columns.value[index].name, trendAxis(index)])))
    options.ylabels = JSON.stringify(Object.fromEntries(usedTrendAxes.value.map(axis => [axis, trendAxisTitles.value[axis] ?? ''])))
  }
  if (lineMulti.value) for (const key of ['ylabel', 'y_min', 'y_max']) delete options[key]
  return { mode: trend ? 'trend' : method.value?.id, name: selected.value?.name, columns: indices, options,
    settings: selectedLineAxes(lineAxes.value, lineNames.value) }
}
const frequencyCorrespondence = computed(() => method.value?.id === 'correspondence'
  && parameters.value.input === 'frequencies')
const clustering = computed(() => ['cluster_observations', 'cluster_variables', 'kmeans'].includes(method.value?.id ?? ''))
const kmeansAxes = ref<number[]>([])
watch(selectedAnalysisColumns, indices => {
  if (method.value?.id !== 'kmeans') return
  const [x, y] = kmeansAxes.value
  const nextX = indices.includes(x) ? x : indices.find(index => index !== y) ?? -1
  const nextY = indices.includes(y) && y !== nextX ? y : indices.find(index => index !== nextX) ?? -1
  kmeansAxes.value = [nextX, nextY]
})
watch(() => parameters.value.metric, metric => {
  if (method.value?.id === 'cluster_observations' && metric === 'cityblock' && parameters.value.method === 'ward') {
    parameters.value.method = 'single'
  }
})
const clusterLabels: Record<string, string> = {
  euclidean: '欧氏距离', cityblock: '曼哈顿距离', pearson: '1 − r', absolute_pearson: '1 − |r|',
  ward: 'Ward 法', single: '单连接', complete: '完全连接', average: '平均连接',
  clusters: '聚类数', height: '切割高度',
}
function realNumericColumn(column: Column) {
  return /^(?:u?int\d+|float\d+|double|decimal\d+)(?:\[|$)/i.test(column.dtype)
}
watch([proportionFit, method, selectedAnalysisColumns], async ([enabled, option, indices], _, onCleanup) => {
  probabilityLevels.value = []
  probabilityError.value = ''
  const name = selected.value?.name
  if (!enabled || !name || indices.length !== option?.columns.length || new Set(indices).size !== indices.length) return
  let current = true
  onCleanup(() => { current = false })
  try {
    const levels = await (await desktop()).proportion_fit_levels(name, indices, option.id.endsWith('_summary'))
    if (current) probabilityLevels.value = levels.map(level => ({ ...level, value: '' }))
  } catch (reason) {
    if (current) probabilityError.value = (reason as Error).message ?? String(reason)
  }
})
const validColumns = computed(() => {
  if (lineMulti.value) {
    const x = analysisColumns.value[0]
    return x >= 0 && !lineYColumns.value.includes(x) && !lineAxesError(lineAxes.value, lineNames.value)
  }
  if (method.value?.id === 'doe_mixture_plot' && parameters.value.kind !== 'Trace') {
    if (designFactors.value.length < 3 || (designFactors.value.length > 3 &&
        parameters.value.axis_first === parameters.value.axis_second)) return false
    if (parameters.value.kind === '叠加等高线' &&
        Object.values(responseObjectives.value).some(({ low, high }) =>
          typeof low !== 'number' || typeof high !== 'number' || low >= high)) return false
  }
  if (overlayMethod.value) {
    const selected = Object.values(overlayLimits.value).filter(range => range.enabled)
    return designFactors.value.length >= 2 && parameters.value.main_factor !== parameters.value.interaction_factor
      && selected.length >= 2
      && selected.every(({ low, high }) => typeof low === 'number' && typeof high === 'number' && low < high)
  }
  if (rsmOptimization.value) {
    const objectives = Object.values(responseObjectives.value).filter(objective => objective.enabled)
    return objectives.length > 0 && objectives.every(objective => {
      const { low, high, mode, target, power_low, power_high, weight } = objective
      return typeof low === 'number' && typeof high === 'number' && low < high && weight > 0
        && (mode === 'minimize' || power_low > 0) && (mode === 'maximize' || power_high > 0)
        && (mode !== 'target' || (typeof target === 'number' && low < target && target < high))
    }) && predictionFactors.value.every(factor => {
      if (factor.levels.length) return true
      const [low, high] = optimizationBounds.value[factor.id] ?? []
      return typeof low === 'number' && typeof high === 'number' && factor.low !== null && factor.high !== null
        && Number(factor.low) <= low && low <= high && high <= Number(factor.high)
    })
  }
  if (method.value?.id === 'doe_mixture_optimization') {
    const objectives = Object.values(responseObjectives.value).filter(objective => objective.enabled)
    return objectives.length > 0 && objectives.every(({ low, high, target, weight, mode }) =>
      typeof low === 'number' && typeof high === 'number' && low < high && weight > 0
      && (mode !== 'target' || (typeof target === 'number' && low < target && target < high)))
  }
  const chosen = selectedAnalysisColumns.value
  if (multiChartActive.value && chartBatch.value.kinds.length < 2) return false
  if (analysisPilot.value) {
    const roles = pilotRoles.value
    const selections = pilotSelections.value
    if (roles.some(role => {
      const indices = selections[role.id] ?? []
      const conflicts = conflictsFor(role, roles, selections)
      return (role.required && !indices.length) || indices.some(i => !columns.value[i]
        || conflicts.has(i) || (role.eligible && !role.eligible(columns.value[i], i)))
    })) return false
  }
  if (genericRoles.value) {
    const roles = genericRoles.value
    const selections = genericSelections.value
    if (roles.some(role => {
      const indices = selections[role.id] ?? []
      const conflicts = conflictsFor(role, roles, selections)
      return (role.required && !indices.length) || indices.some(i => !columns.value[i]
        || conflicts.has(i) || (role.eligible && !role.eligible(columns.value[i], i)))
    })) return false
  }
  if (method.value?.id === 'doe_taguchi_best') {
    const { metric, target, sn_threshold } = parameters.value
    return chosen.length === 1
      && (!['robust_then_target', 'mean', 'slope'].includes(String(metric)) || typeof target === 'number')
      && (metric !== 'robust_then_target' || typeof sn_threshold === 'number')
  }
  if (continuousSurface.value && designFactors.value.length >= 2 &&
      parameters.value.main_factor === parameters.value.interaction_factor) return false
  if (method.value?.id === 'doe_binary' && parameters.value.main_factor &&
      parameters.value.main_factor === parameters.value.interaction_factor) return false
  if (method.value?.id === 'six_sigma_metrics') {
    return [0, 1, 2, 3].some(index => String(parameters.value[`total_${index}`] ?? '').trim()
      || parameters.value[`count_${index}_column`] != null)
  }
  if (method.value?.id === 'six_sigma_yields') return !!String(parameters.value.stages ?? '').trim()
  if (method.value?.id === 'cause_effect') return chosen.length === 0 || canImportCauses.value
  if (method.value?.id === 'attribute_agreement') {
    const roles = [...chosen, parameters.value.trial_column, parameters.value.standard_column]
      .filter(value => value != null)
    return chosen.length === 3 && new Set(roles).size === roles.length
      && (parameters.value.scale !== '有序' || String(parameters.value.order ?? '').trim().length > 0)
  }
  if (phaseComparison.value) {
    const { column, split, cutoff } = phaseSettings.value
    return column >= 0 && !chosen.includes(column) && (split !== 'time' || !!cutoff.trim())
      && chosen.length >= (phaseChart.value === 'I-MR' || method.value?.id.endsWith('_fixed') ? 1 : 2)
      && new Set(chosen).size === chosen.length
  }
  if (method.value?.id.startsWith('spc_') && method.value.id.endsWith('_wide') && inputModeGroup.value) {
    return chosen.length >= 2 && new Set(chosen).size === chosen.length
  }
  if (method.value?.id === 'correspondence') {
    return frequencyCorrespondence.value ? chosen.length >= 2 && !chosen.includes(Number(parameters.value.row_label ?? -1))
      : chosen.length === 2
  }
  if (method.value?.id === 'multiple_correspondence') return chosen.length >= 2
  if (method.value?.id === 'factor_analysis') {
    const factors = parameters.value.factors
    return chosen.length >= 3 && typeof factors === 'number' && Number.isInteger(factors)
      && factors >= 1 && factors < chosen.length
      && (parameters.value.method !== 'ml' || (chosen.length - factors) ** 2 >= chosen.length + factors)
  }
  if (method.value?.id === 'discriminant_analysis') {
    return chosen.length >= 3 && new Set(chosen).size === chosen.length
  }
  if (clustering.value) {
    return chosen.length >= 2
      && (method.value?.id !== 'kmeans' || (kmeansAxes.value[0] !== kmeansAxes.value[1]
        && kmeansAxes.value.length === 2 && kmeansAxes.value.every(index => chosen.includes(index))))
      && (method.value?.id !== 'cluster_observations' || parameters.value.metric !== 'cityblock'
        || parameters.value.method !== 'ward')
  }
  if (method.value?.id === 'regression_nominal' && regressionReference.value === null) return false
  if (method.value?.id === 'regression_wls' && !columns.value.some(column => column.name === parameters.value.weight))
    return false
  if (method.value?.id === 'regression_ols' && olsModelSpec.value === 'explicit'
      && !String(parameters.value.terms ?? '').trim()) return false
  if (method.value?.id === 'regression_ordinal' && (regressionLevelOrder.value.length < 3
      || regressionLevelOrder.value.some(level => level === null)
      || new Set(regressionLevelOrder.value).size !== regressionLevelOrder.value.length)) return false
  if (method.value?.id === 'pca' && pcaRetention.value === 'count'
      && (typeof parameters.value.n_components !== 'number' || parameters.value.n_components < 1)) return false
  if (method.value?.id === 'process_capability' && capabilityGrouping.value === 'column'
      && !usesCapabilityGroupColumn.value) return false
  if (fixedEffects.value) {
    return chosen.length >= 2 && new Set(chosen).size === chosen.length
      && fixedInteractions.value.every(term => term.length >= 2 && term.every(index => fixedPredictors.value.includes(index)))
  }
  if (proportionFit.value) {
    return probabilityLevels.value.length >= 2
      && probabilityLevels.value.every(level => typeof level.value === 'number' && level.value > 0)
  }
  if (proportionGroups.value.length) {
    return proportionGroups.value.every(group => hasProportionSummary(group)
      || typeof parameters.value[`proportion_${group}_column`] === 'number')
  }
  if (method.value?.id === 'discriminant_prediction') {
    return !!discriminantTarget.value && chosen.length === discriminantPredictors.value.length
      && new Set(chosen).size === chosen.length
  }
  if (method.value?.id === 'doe_variability') {
    return parameters.value.mode === '独立运行单响应' ? chosen.length === 1 : chosen.length > 0
  }
  if (method.value?.id && method.value.id in singleSampleSummaries) {
    if (method.value.id !== 'single_std_test' && typeof parameters.value.target !== 'number') return false
    return singleSampleSummary.value || chosen.length === 1
  }
  if (method.value?.id === 'variance_ratio') {
    if (varianceSummary.value) {
      return ['n_1', 'n_2', 'value_1', 'value_2'].every(key => typeof parameters.value[key] === 'number')
    }
    return chosen.length === 2 && new Set(chosen).size === 2
  }
  if (method.value?.id === 'two_sample_t') {
    const summariesValid = summarizedTSamples.value.every((summarized, sample) =>
      !summarized || ['n', 'u', 's'].every(key => typeof parameters.value[`${key}${sample + 1}`] === 'number'))
    return summariesValid && chosen.length === summarizedTSamples.value.filter(summarized => !summarized).length
      && new Set(chosen).size === chosen.length
  }
  const minimum = (method.value?.columns.length ?? 0) - (method.value?.optional_columns ?? 0)
  return chosen.length >= minimum && new Set(chosen).size === chosen.length
})

function openCsvDraft(options: CsvOptions) {
  csvNames.value = ''
  csvCustomDelimiter.value = ''
  csvCustomEncoding.value = ''
  csvHeaderRow.value = 1
  csvOptions.value = options
  csv.value?.showModal()
}

function effectiveCsvOptions(): CsvOptions {
  const options = { ...csvOptions.value }
  if (options.delimiter === 'custom') {
    if (!csvCustomDelimiter.value) throw new Error('请输入自定义分隔符。')
    options.delimiter = csvCustomDelimiter.value
  }
  if (options.encoding === 'custom') {
    if (!csvCustomEncoding.value.trim()) throw new Error('请输入自定义编码。')
    options.encoding = csvCustomEncoding.value.trim()
  }
  if (options.header === 'custom') {
    options.header = Math.max(0, Math.round(csvHeaderRow.value || 1) - 1)
  }
  if (!options.advanced) {
    return { encoding: options.encoding, delimiter: options.delimiter, header: options.header ?? false }
  }
  const names = csvNames.value.split(',').map(name => name.trim()).filter(Boolean)
  if (names.length) options.names = names
  if (!options.parse_dates) delete options.date_format
  return options
}

watch([csvOptions, csvNames, csvCustomDelimiter, csvCustomEncoding, csvHeaderRow], (_options, _, onCleanup) => {
  csvPreview.value = undefined
  csvError.value = ''
  if (!csv.value?.open) return
  let current = true
  const refresh = window.setTimeout(async () => {
    try {
      const preview = await (await desktop()).csv_preview(effectiveCsvOptions())
      if (current) csvPreview.value = preview
    } catch (reason) {
      if (current) csvError.value = (reason as Error).message
    }
  }, 40)
  onCleanup(() => { current = false; clearTimeout(refresh) })
}, { deep: true })

const canImportCauses = computed(() => {
  const [category, cause, child] = analysisColumns.value
  return category >= 0 && cause >= 0 && category !== cause && child !== category && child !== cause
})

function importCauses() {
  const name = selected.value?.name
  if (!name || !canImportCauses.value) return
  const indices = selectedAnalysisColumns.value
  void action('正在导入原因…', async () => {
    const csv = await (await desktop()).cause_columns_csv(name, indices)
    if (method.value?.id !== 'cause_effect' || selected.value?.name !== name) return
    parameters.value.causes = [String(parameters.value.causes ?? '').trimEnd(), csv.trimEnd()]
      .filter(Boolean).join('\n')
    analysisColumns.value = analysisColumns.value.map(() => -1)
  })
}

async function action(label: string, fn: () => Promise<void>, recover?: (reason: Error) => void) {
  if (busy.value) return
  busy.value = label
  error.value = ''
  notice.value = ''
  try {
    await fn()
  } catch (reason) {
    const failure = reason as Error
    error.value = failure.message || String(reason)
    recover?.(failure)
  } finally {
    busy.value = ''
  }
}

async function select(item: Dataset | undefined) {
  if (selected.value && panel.value === 'data') saveGridView(selected.value.name)
  const api = await desktop()
  columns.value = item ? await api.schema(item.name) : []
  display.value = item ? await api.display_settings(item.name, true) : undefined
  selected.value = item
  queryMark.value = undefined
  gridInstance.value++
  panel.value = 'data'
  await nextTick()
  await restoreGridView(item?.name)
}

function setColumnWidth(column: number, width: number) {
  const name = selected.value?.name
  if (!name) return
  const label = columns.value[column]?.name
  if (!label) return
  display.value = {
    ...display.value,
    column_widths: { ...(display.value?.column_widths ?? {}), [label]: width },
  }
  void desktop().then(api => api.set_column_widths(name, { [label]: width }))
    .catch(reason => { error.value = (reason as Error).message })
}

function setZoom(value: number) {
  zoom.value = Math.max(.75, Math.min(2, Math.round(value * 100) / 100))
}

function toggleTheme() {
  setTheme(!dark.value)
}

function setTheme(value: boolean) {
  dark.value = value
  try {
    window.localStorage.setItem('minijmp-theme', dark.value ? 'dark' : 'light')
  } catch {
    // The embedded about:blank page may not expose a storage origin.
  }
}

function readTableSetting(key: string, fallback: number) {
  try {
    const value = Number(window.localStorage.getItem(key))
    return Number.isFinite(value) && value > 0 ? value : fallback
  } catch {
    return fallback
  }
}

function readNonnegativeSetting(key: string, fallback: number) {
  try {
    const value = Number(window.localStorage.getItem(key))
    return Number.isFinite(value) && value >= 0 ? value : fallback
  } catch {
    return fallback
  }
}

function setTableSetting(key: string, value: number, minimum: number, maximum: number) {
  const bounded = Math.max(minimum, Math.min(maximum, Math.round(value)))
  try {
    window.localStorage.setItem(key, String(bounded))
  } catch {
    // The embedded about:blank page may not expose a storage origin.
  }
  return bounded
}

function setNumberPrecision(value: number) {
  const bounded = Math.max(0, Math.min(12, Math.round(value)))
  try {
    window.localStorage.setItem('minijmp-number-precision', String(bounded))
  } catch {
    // The embedded about:blank page may not expose a storage origin.
  }
  return bounded
}

function setThousands(value: boolean) {
  try {
    window.localStorage.setItem('minijmp-thousands', value ? '1' : '0')
  } catch {
    // The embedded about:blank page may not expose a storage origin.
  }
  return value
}

function toggleHeaderWrap() {
  wrapHeaders.value = !wrapHeaders.value
}

async function replace(items: Dataset[], last = false) {
  datasets.value = items
  await select(last ? items.at(-1) : items[0])
}

function importData(kind?: 'csv' | 'excel') {
  void action('正在检查数据文件…', async () => {
    const api = await desktop()
    const choice = await api.choose_import(false, kind)
    if (!choice) return
    if (choice.csv) {
      openCsvDraft(choice.csv)
      return
    }
    await importSelectedFile(null)
  })
}

function importAdvancedData() {
  void action('正在检查数据文件…', async () => {
    const api = await desktop()
    const choice = await api.choose_import(true, 'csv')
    if (!choice) return
    if (!choice.csv) {
      await importSelectedFile(null)
      return
    }
    openCsvDraft({
      ...choice.csv, advanced: true,
      header: typeof choice.csv.header === 'boolean' ? (choice.csv.header ? 0 : null) : choice.csv.header,
      decimal: '.', comment: '', skipinitialspace: false, skiprows: 0,
      skip_blank_lines: true, numbers_as_string: false, parse_dates: true,
      date_format: '', rowsperfile: null,
    })
  })
}

function finishCsv() {
  if (!csvOptions.value.advanced && csvOptions.value.header === null) return
  csv.value?.close()
  void action('正在导入数据…', async () => {
    await importSelectedFile(effectiveCsvOptions())
  })
}

async function importSelectedFile(options: CsvOptions | null) {
  const result = await (await desktop()).import_file(options)
  if (Array.isArray(result)) await replace(result, true)
  else {
    openCsvDraft(result.csv)
  }
}

function openProject() {
  void action('正在打开工程…', async () => {
    const api = await desktop()
    const items = await api.open_project()
    if (items) {
      const active = await api.active_sheet()
      await updateDataset(items, active ?? '')
      report.value = scatter.value = undefined
      trend.value = undefined
      resultImage.value = ''
      resultIndex.value = undefined
      results.value = await api.result_history()
      const navigation = await api.project_navigation()
      showResultNavigation.value = navigation.visible
      if (navigation.selected !== null) await loadResult(navigation.selected, false)
    }
  })
}

function loadPcaModel() {
  void action('正在加载 PCA 模型…', async () => {
    const model = await (await desktop()).load_pca_model()
    if (model) {
      pcaModelAvailable.value = true
      notice.value = `已加载 PCA 模型 · ${model.n_components} 个主成分`
    }
  })
}

function savePcaModel() {
  void action('正在保存 PCA 模型…', async () => {
    if (await (await desktop()).save_pca_model()) notice.value = 'PCA 模型已保存'
  })
}

function newProject() {
  void action('正在新建工程…', async () => {
    const api = await desktop()
    if (!await api.new_project()) return
    await replace(await api.datasets())
    results.value = []
    report.value = scatter.value = undefined
    trend.value = undefined
    resultImage.value = ''
    resultIndex.value = undefined
    showResultNavigation.value = true
    panel.value = 'data'
    gridInstance.value++
    notice.value = '已新建工程'
  })
}

function saveProject(saveAs = false) {
  void action(saveAs ? '正在另存工程…' : '正在保存工程…', async () => {
    const navigation = { visible: showResultNavigation.value, selected: resultIndex.value ?? null }
    if (await (await desktop()).save_project(saveAs, selected.value?.name, navigation)) notice.value = '工程已保存'
  })
}

function openHelp() {
  void action('正在打开离线帮助…', async () => (await desktop()).open_help())
}

function helpShortcut(event: KeyboardEvent) {
  if (event.key !== 'F1' || !connected.value) return
  event.preventDefault()
  openHelp()
}

function showSupport(title: string, text = '') {
  supportTitle.value = title
  supportText.value = text
  if (!supportDialog.value?.open) supportDialog.value?.showModal()
}

function readSupport(kind: 'log' | 'license') {
  void action('正在读取本地文件…', async () => {
    const api = await desktop()
    if (kind === 'log') showSupport('错误日志', await api.error_log() || '暂无错误日志。')
    else showSupport('GNU GPL v3 许可文本', await api.license_text())
  })
}

function openAnalysisGuide() {
  void action('正在读取分析指南…', async () => {
    analysisGuide.value?.open(await (await desktop()).analysis_guide())
  })
}

function launchGuideDestination(destination: string) {
  if (destination === 'create_fractional') designDialog.value?.open('fractional')
  else if (destination === 'create_ccd') designDialog.value?.open('central_composite')
  else openAnalysis(destination)
}

async function openDesignAnalysis(entry: string) {
  const name = selected.value?.name
  if (!name) return
  let destination: string | undefined
  await action('正在读取试验设计…', async () => {
    destination = await (await desktop()).design_analysis_method(name, entry)
  })
  if (destination && selected.value?.name === name) openAnalysis(destination)
}

function openPlotBuilder() {
  const name = selected.value?.name
  if (!name) return
  const selection = dataGrid.value?.selection
  void action('正在读取绘图变量…', async () => {
    const temporal = await (await desktop()).comparison_time_columns(name)
    plotBuilder.value?.open(name, selection, temporal)
  })
}

async function showSavedPlot(index: number) {
  await action('正在读取图形…', async () => {
    results.value = await (await desktop()).result_history()
  })
  showResult(index)
}

function setupAnalysisInput(option: AnalysisOption, presets: Record<string, ParameterValue> = {}) {
  chartBatch.value = { enabled: false, kinds: [] }
  scatterFits.value = {}
  guides.value = {}
  multiGuides.value = {}
  lineAxes.value = defaultLineAxes()
  lineYColumns.value = []
  method.value = option
  const required = option.columns.length - (option.optional_columns ?? 0)
  const fixed = option.multiple_columns ? option.columns.slice(0, -1) : option.columns
  analysisColumns.value = fixed.map((_, i) => i < required || ['t_test', 'two_sample_t'].includes(option.id)
    ? Math.min(i, columns.value.length - 1) : -1)
  analysisMultiple.value = option.multiple_columns && (option.id !== 'pca' || columns.value.length > 0)
    ? [fixed.length] : []
  parameters.value = { ...Object.fromEntries(option.parameters.map(field => [field.id, field.default])), ...presets }
  if (option.id === 'describe' && !Object.hasOwn(presets, 'percentiles'))
    parameters.value.percentiles = '100, 75, 50, 25, 0'
  if (option.id === 'pca') pcaRetention.value = parameters.value.n_components === null ? 'auto' : 'count'
  if (option.id === 'process_capability') {
    capabilityGrouping.value = 'size'
    capabilityGroupDraft.value = -1
  }
  if (option.id === 'regression_ols') olsModelSpec.value = parameters.value.terms ? 'explicit' : 'automatic'
  if (option.id === 'two_sample_t') {
    tSampleSources.value = [1, 2].map(sample =>
      ['n', 'u', 's'].every(key => typeof parameters.value[`${key}${sample}`] === 'number') ? 'summary' : 'column')
  }
}

function switchAnalysisInput(id: string) {
  const previous = method.value
  const next = methodOption(id)
  if (!previous || !next || previous.id === next.id) return
  const shared = { ...parameters.value }
  const selection = {
    columns: [...analysisColumns.value], multiple: [...analysisMultiple.value], parameters: shared, olsSpec: olsModelSpec.value,
    chartBatch: { enabled: chartBatch.value.enabled, kinds: [...chartBatch.value.kinds] },
    regression: regressionModel.value ? {
      categorical: [...regressionCategorical.value], responses: [...regressionResponses.value],
      levels: [...regressionLevels.value], reference: regressionReference.value, order: [...regressionLevelOrder.value],
    } : undefined,
  }
  inputModeSelections.set(previous.id, selection)
  const saved = inputModeSelections.get(id)
  if (regressionModel.value && Object.hasOwn(regressionModels, id)) {
    // Keep incompatible parameter drafts isolated. A model opened for the
    // first time only inherits the common Y and X roles.
    setupAnalysisInput(next, saved?.parameters)
    analysisColumns.value = [...(saved?.columns ?? selection.columns)]
    analysisMultiple.value = [...(saved?.multiple ?? selection.multiple)]
    regressionCategorical.value = [...(saved?.regression?.categorical ?? [])]
    regressionResponses.value = [...(saved?.regression?.responses ?? [])]
    if (saved) chartBatch.value = { enabled: saved.chartBatch.enabled, kinds: [...saved.chartBatch.kinds] }
    if (id === 'regression_ols' && saved) olsModelSpec.value = saved.olsSpec
    return
  }
  const defaults = Object.fromEntries(next.parameters.flatMap(field => {
    const value = shared[field.id]
    if (!(field.id in shared) || field.id === 'probabilities'
        || (field.choices && (typeof value !== 'string' || !field.choices.includes(value)))) return []
    return [[field.id, value]]
  }))
  setupAnalysisInput(next, { ...saved?.parameters, ...defaults })
  if (saved) {
    analysisColumns.value = saved.columns
    analysisMultiple.value = saved.multiple
    if (id === 'regression_ols') olsModelSpec.value = saved.olsSpec
  } else if (regressionModel.value || previous.id === 'doe_definitive_screening' || previous.id === 'doe_dsd_selection') {
    analysisColumns.value = selection.columns
    analysisMultiple.value = selection.multiple
  } else if (advancedSpc.value) {
    const first = selection.columns[0] ?? selection.multiple[0]
    if (first !== undefined) {
      if (next.multiple_columns) analysisMultiple.value = [first]
      else analysisColumns.value[0] = first
    }
  }
}

async function loadDiscriminantTarget(name: string) {
  const targetColumns = await (await desktop()).schema(name)
  discriminantTargetColumns.value = targetColumns
  discriminantTarget.value = name
  analysisColumns.value = discriminantPredictors.value.map(predictor =>
    targetColumns.findIndex(column => column.name === predictor && realNumericColumn(column)))
}

function changeDiscriminantTarget(event: Event) {
  const select = event.target as HTMLSelectElement
  const name = select.value
  select.value = discriminantTarget.value
  void action('正在读取待预测工作表…', () => loadDiscriminantTarget(name))
}

function openAnalysis(which: string, presets: Record<string, ParameterValue> = {},
                      binaryFit?: NonNullable<Analysis['binary_followup']> & { index: number }, responseColumn?: string) {
  analysisError.value = ''
  binaryFitIndex.value = binaryFit?.index
  if (which === 'pca_explore') {
    explorePcaSamples()
    return
  }
  const option = which === 'scatter' ? scatterOption : methods.value.find(item => item.id === which)
  if ((!selected.value && which !== 'pca') || !option
      || (which !== 'pca' && which !== 'two_sample_t'
        && columns.value.length < option.columns.length - (option.optional_columns ?? 0))) return
  predictionFactors.value = []
  responseObjectives.value = {}
  inputModeSelections.clear()
  phaseSettings.value = { enabled: false, split: 'stage', column: -1, cutoff: '', limitMode: 'independent', alpha: .05 }
  regressionInputRevision.value++
  regressionCategorical.value = []
  regressionResponses.value = []
  fixedFactorColumns.value = []
  fixedInteractions.value = []
  setupAnalysisInput(option, presets)
  if (advancedTimeSeries.value) {
    parameters.value = { ...parameters.value, analysis: 'correlation', interval: '1min', period: 12, ...presets }
  }
  if (option.id === 'pca_projection') pcaProjectionTarget.value = selected.value?.name ?? ''
  if (option.id === 'correspondence' || option.id === 'multiple_correspondence') {
    analysisColumns.value = []
    analysisMultiple.value = []
  }
  if (clustering.value || option.id === 'factor_analysis' || option.id === 'discriminant_analysis') {
    analysisMultiple.value = []
    kmeansAxes.value = []
  }
  if (fixedEffects.value) analysisMultiple.value = []
  if ((which === 't_test' || which === 'z_test') && !Object.hasOwn(presets, 'target')) {
    parameters.value.target = null
  }
  if (measuredComparison.has(which)) {
    void action('正在读取绘图变量…', async () => {
      comparisonTimes.value = await (await desktop()).comparison_time_columns(selected.value!.name)
      analysisMultiple.value = analysisMultiple.value.filter(index => !comparisonTimes.value.includes(index))
      dialog.value?.showModal()
    })
    return
  }
  if (which === 'time_trend') {
    void action('正在读取时间序列变量…', async () => {
      const options = await (await desktop()).time_trend_options(selected.value!.name)
      trendNumericColumns.value = options.numeric_columns
      trendAxes.value = {}
      trendAxisTitles.value = {}
      analysisMultiple.value = []
      parameters.value.time_column = options.time_column
      parameters.value.sample_order = options.time_column === null
      dialog.value?.showModal()
    })
    return
  }
  if (which === 'discriminant_prediction') {
    void action('正在读取判别模型…', async () => {
      const model = await (await desktop()).discriminant_model_info()
      discriminantPredictors.value = model.columns
      analysisMultiple.value = []
      await loadDiscriminantTarget(selected.value!.name)
      dialog.value?.showModal()
    })
    return
  }
  const family = factorPlotFamilies[which]
  if (family) {
    const name = selected.value!.name
    void action('正在读取试验设计…', async () => {
      const options = await (await desktop()).design_analysis_options(name, family)
      designFactors.value = options.factors
      designResponses.value = options.responses
      if (factorialAnalysis.value) {
        factorialSumsOfSquares.value = options.ss_types ?? ['I']
        parameters.value.ss_type = factorialSumsOfSquares.value[0]
        parameters.value.order = options.model_order ?? 2
      }
      if (continuousSurface.value) {
        parameters.value.main_factor = designFactors.value[0]?.id ?? ''
        parameters.value.interaction_factor = designFactors.value[1]?.id ?? ''
      }
      if (family === 'overlay_contours') {
        parameters.value.main_factor = designFactors.value[0]?.id ?? ''
        parameters.value.interaction_factor = designFactors.value[1]?.id ?? ''
        overlayLimits.value = Object.fromEntries((options.overlay_responses ?? []).map((response, index) => [response, {
          enabled: index < 2, low: options.overlay_ranges?.[response]?.[0] ?? '',
          high: options.overlay_ranges?.[response]?.[1] ?? '',
        }]))
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = { ...options.overlay_fixed, ...options.overlay_categories }
        analysisColumns.value = []
        analysisMultiple.value = []
      }
      if (family === 'power') {
        parameters.value.main_factor = designFactors.value[0]?.id ?? ''
        dialog.value?.showModal()
        return
      }
      if (family === 'variability') {
        analysisColumns.value = []
        analysisMultiple.value = []
        dialog.value?.showModal()
        return
      }
      if (family === 'mixture' || family === 'mixture_optimization' || family === 'mixture_plot') {
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        const saved = options.mixture_model
        const response = (which === 'doe_mixture_fit' ? saved?.response : undefined) ?? options.responses[0]
        if (family === 'mixture_plot') {
          const components = options.mixture_components ?? []
          designFactors.value = options.factors.filter(factor => components.includes(factor.id))
          parameters.value.component = components[0] ?? ''
          parameters.value.axis_first = components[0] ?? ''
          parameters.value.axis_second = components[1] ?? ''
        }
        if (family === 'mixture_optimization' || family === 'mixture_plot') {
          responseObjectives.value = Object.fromEntries(Object.entries(options.mixture_objectives ?? {})
            .map(([id, [low, high]], index) => [id, {
              enabled: index === 0, mode: 'maximize', low, high, target: (low + high) / 2,
              power_low: 1, power_high: 1, weight: 1,
            }]))
        }
        if (family !== 'mixture_optimization') {
          analysisColumns.value = [columns.value.findIndex(column => column.name === response)]
        }
        if (saved && which === 'doe_mixture_fit') {
          parameters.value.degree = saved.degree
          parameters.value.terms = saved.terms
        }
      }
      if (family === 'taguchi') {
        taguchiKind.value = options.taguchi_kind
        if (which === 'doe_taguchi_static' || which === 'doe_taguchi_dynamic') {
          Object.assign(parameters.value, options.taguchi_analysis)
        }
        taguchiInteractions.value = options.taguchi_interactions ?? []
        selectedTaguchiInteractions.value = []
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        analysisColumns.value = [columns.value.findIndex(column => column.name === (responseColumn ?? options.responses[0]))]
      }
      if (family === 'binary' || family === 'binary_prediction') {
        binaryResponses.value = options.responses
        binaryDesignType.value = options.design_type ?? ''
        if (options.model_order !== undefined) parameters.value.order = options.model_order
        analysisColumns.value = options.responses.slice(0, 2).map(label =>
          columns.value.findIndex(column => column.name === label))
        if (binaryFit) {
          analysisColumns.value = binaryFit.columns.map(label => columns.value.findIndex(column => column.name === label))
          parameters.value.order = binaryFit.order
        }
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        if (which === 'doe_binary_optimization') {
          optimizationBounds.value = Object.fromEntries(predictionFactors.value.filter(factor => !factor.levels.length)
            .map(factor => [factor.id, [factor.low, factor.high]]))
          optimizationCategories.value = Object.fromEntries(predictionFactors.value.filter(factor => factor.levels.length)
            .map(factor => [factor.id, [...factor.levels]]))
          optimizationStart.value = {}
        }
      } else if (family !== 'overlay_contours' && family !== 'mixture' && family !== 'mixture_optimization'
                 && family !== 'mixture_plot' && family !== 'taguchi') {
        analysisColumns.value[0] = columns.value.findIndex(column => column.name === options.responses[0])
        if (['continuous_rsm', 'continuous_rsm_prediction', 'continuous_rsm_optimization'].includes(family)) {
          predictionFactors.value = options.prediction_factors ?? []
          predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        }
        if (family === 'continuous_rsm_optimization') {
          optimizationBounds.value = Object.fromEntries(predictionFactors.value.filter(factor => !factor.levels.length)
            .map(factor => [factor.id, [Number(factor.low), Number(factor.high)]]))
          responseObjectives.value = Object.fromEntries(options.responses.map((label, index) => [label, {
            enabled: index === 0, mode: 'maximize', low: '', high: '', target: '', power_low: 1, power_high: 1, weight: 1,
          }]))
        }
      }
      dialog.value?.showModal()
    })
    return
  }
  if (which === 'pca') {
    void action('正在读取 PCA 模型…', async () => {
      pcaModelAvailable.value = await (await desktop()).pca_model_available()
      dialog.value?.showModal()
    })
    return
  }
  dialog.value?.showModal()
}

/* The active PCA model may retain only one component while the complete data
   still supports a score map. The explorer is only offered when the model has
   at least two retained components; otherwise the menu entry reports why. */
function explorePcaSamples() {
  const name = selected.value?.name
  if (!name) return
  void action('正在读取 PCA 模型…', async () => {
    const model = await (await desktop()).pca_model_info()
    if (model.n_components < 2) throw new Error('当前 PCA 模型只有 1 个主成分，无法绘制得分图。请重新拟合至少 2 个主成分。')
    pcaExplorer.value?.open(name, model)
  })
}

async function locateSourceRow(name: string, row: number) {
  await locateSourceRows(name, [row])
}

async function locateSourceRows(name: string, rows: number[]) {
  const item = datasets.value.find(sheet => sheet.name === name)
  if (!item) throw new Error('对应工作表已关闭。')
  await select(item)
  await nextTick()
  await dataGrid.value?.locateRows(rows.map(row => row - 1))
}

function locatePlotSource(snapshot: string, row: number) {
  const index = resultIndex.value, id = report.value?.result_id
  if (index === undefined || !id) return
  void action('正在定位来源行…', async () => {
    const point = await (await desktop()).result_plot_source(index, id, snapshot, row)
    if (report.value?.result_id === id) await locateSourceRow(point.name, point.row)
  })
}

function locatePcaSource(name: string, row: number) {
  void action('正在定位来源行…', () => locateSourceRow(name, row))
}

const clusterDialog = ref<HTMLDialogElement>()
const clusterChart = shallowRef<ChartData>()
const clusterPlot = ref<InstanceType<typeof ScatterPlot>>()
const plotImage = ref<HTMLImageElement>()
function currentPlotTarget() {
  return scatterPlot.value?.plotTarget() ?? trendPlot.value?.plotTarget() ?? plotImage.value
}

function openClusterPlot() {
  const index = resultIndex.value
  if (index === undefined) return
  void action('正在读取聚类散点…', async () => {
    clusterChart.value = await (await desktop()).cluster_plot_data(index)
    clusterDialog.value?.showModal()
  })
}

function locateClusterSource(row: number) {
  const index = resultIndex.value
  if (index === undefined) return
  clusterDialog.value?.close()
  void action('正在定位聚类来源行…', async () => {
    const location = await (await desktop()).cluster_plot_locate(index, row)
    await locateSourceRow(location.name, location.row)
  })
}

function runPcaExploration(name: string, options: Record<string, ParameterValue>) {
  void action('正在计算样本贡献…', async () => {
    const api = await desktop()
    const result = await api.analyze(name, 'pca_explore', [], options)
    if (!result) return
    report.value = result
    resultIndex.value = result.result_index
    resultImage.value = result.png ? `data:image/png;base64,${result.png}` : ''
    results.value = await api.result_history()
    scatter.value = trend.value = undefined
    resultTitle.value = 'PCA 样本探索'
    resultSource.value = name
    panel.value = 'result'
  })
}

function runAnalysis() {
  analysisError.value = ''
  const fitIndex = binaryFitIndex.value
  const choice = method.value!
  const requestedCharts = multiChartActive.value ? [...chartBatch.value.kinds] : undefined
  const name = choice.id === 'discriminant_prediction' ? discriminantTarget.value
    : choice.id === 'pca_projection' ? pcaProjectionTarget.value : selected.value!.name
  const indices = selectedAnalysisColumns.value
  const phase = phaseSettings.value
  const phaseRequest = phaseComparison.value ? {
    method: `spc_compare_${phase.split}`,
    columns: [indices[0], phase.column, ...(phaseChart.value !== 'I-MR' && !choice.id.endsWith('_fixed') ? [indices[1]] : [])],
    options: { chart: phaseChart.value, limit_mode: phase.limitMode, alpha: phase.alpha,
      ...(phase.split === 'time' ? { cutoff: phase.cutoff.trim() } : {}),
      ...(choice.id.endsWith('_fixed') ? { subgroup_size: parameters.value.size } : {}) },
  } : null
  if (choice.id === 'kmeans') {
    parameters.value.x = indices.indexOf(kmeansAxes.value[0]) + 1
    parameters.value.y = indices.indexOf(kmeansAxes.value[1]) + 1
  }
  if (regressionModel.value) {
    const columnNames = (positions: number[]) =>
      positions.map(index => '"' + columns.value[index].name.replaceAll('"', '""') + '"').join(',')
    if ('categorical' in parameters.value) {
      parameters.value.categorical = columnNames(regressionCategorical.value.filter(index => analysisMultiple.value.includes(index)))
    }
    if (choice.id === 'regression_pls') {
      parameters.value.responses = columnNames(regressionResponses.value.filter(index => !indices.includes(index)))
    }
    if (choice.id === 'regression_nominal') {
      parameters.value.reference = JSON.stringify({ indices: [regressionReference.value] })
    }
    if (choice.id === 'regression_ordinal') {
      parameters.value.order = JSON.stringify({ indices: regressionLevelOrder.value })
    }
  }
  if (fixedEffects.value) {
    parameters.value.fixed_roles = JSON.stringify({
      factors: fixedFactorColumns.value.map(index => fixedPredictors.value.indexOf(index)),
      interactions: fixedInteractions.value.map(term => term.map(index => fixedPredictors.value.indexOf(index))),
    })
  }
  if (proportionFit.value) {
    parameters.value.probabilities = probabilityLevels.value.map(
      level => `"${level.label.replaceAll('"', '""')}",${level.value}`,
    ).join('\n')
  }
  if (choice.id === 'doe_taguchi_noise_model') {
    parameters.value.interactions = selectedTaguchiInteractions.value.join(';')
  }
  if (choice.id === 'doe_binary_prediction' || choice.id === 'doe_continuous_rsm_prediction' || choice.id === 'doe_taguchi_prediction'
      || choice.id === 'doe_mixture_prediction') {
    parameters.value.settings = JSON.stringify(predictionSettings.value)
  }
  if (choice.id === 'doe_mixture_plot') {
    parameters.value.settings = JSON.stringify(predictionSettings.value)
    parameters.value.limits = JSON.stringify(Object.fromEntries(
      Object.entries(responseObjectives.value).map(([name, objective]) => [name, [objective.low, objective.high]])))
  }
  if (choice.id === 'doe_mixture_optimization') {
    parameters.value.settings = JSON.stringify(predictionSettings.value)
    parameters.value.objectives = JSON.stringify(
      Object.entries(responseObjectives.value).filter(([, objective]) => objective.enabled).map(([response, objective]) => ({
        response, goal: objective.mode, lower: objective.low, upper: objective.high,
        target: objective.mode === 'target' ? objective.target : null, weight: objective.weight,
      })))
  }
  if (choice.id === 'doe_continuous_rsm') parameters.value.fixed = JSON.stringify(predictionSettings.value)
  if (choice.id === 'doe_overlay_contours') {
    parameters.value.ranges = JSON.stringify(Object.fromEntries(Object.entries(overlayLimits.value)
      .filter(([, range]) => range.enabled).map(([name, range]) => [name, [range.low, range.high]])))
    parameters.value.fixed = JSON.stringify(Object.fromEntries(surfaceFixedFactors.value
      .filter(factor => !factor.levels.length).map(factor => [factor.id, predictionSettings.value[factor.id]])))
    parameters.value.categories = JSON.stringify(Object.fromEntries(predictionFactors.value
      .filter(factor => factor.levels.length).map(factor => [factor.id, predictionSettings.value[factor.id]])))
  }
  if (choice.id === 'doe_binary_optimization') {
    parameters.value.constraints = JSON.stringify({
      bounds: optimizationBounds.value, categories: optimizationCategories.value,
      start: Object.fromEntries(Object.entries(optimizationStart.value).filter(([, value]) => value !== '')),
    })
  }
  if (choice.id === 'doe_continuous_rsm_optimization') {
    parameters.value.objectives = JSON.stringify(Object.fromEntries(
      Object.entries(responseObjectives.value).filter(([, objective]) => objective.enabled).map(([name, objective]) => [
        name, { mode: objective.mode, low: objective.low, high: objective.high,
          target: objective.mode === 'target' ? objective.target : null,
          power_low: objective.mode === 'minimize' ? objective.power_high : objective.power_low,
          power_high: objective.mode === 'maximize' ? objective.power_low : objective.power_high, weight: objective.weight },
      ])))
    parameters.value.constraints = JSON.stringify({
      bounds: optimizationBounds.value,
      categories: Object.fromEntries(predictionFactors.value.filter(factor => factor.levels.length)
        .map(factor => [factor.id, predictionSettings.value[factor.id]])),
    })
    const plotResponse = parameters.value.plot_response
    if (typeof plotResponse === 'string' && !responseObjectives.value[plotResponse]?.enabled) {
      parameters.value.plot_response = ''
    }
    const free = freeOptimizationFactors.value.map(factor => factor.id)
    if (!free.includes(String(parameters.value.main_factor))) parameters.value.main_factor = ''
    if (!free.includes(String(parameters.value.interaction_factor))
        || parameters.value.interaction_factor === parameters.value.main_factor) parameters.value.interaction_factor = ''
  }
  dialog.value?.close()
  const fittingRegression = regressionModel.value || fixedEffects.value
  const hoeffdingMatrix = choice.id === 'correlation_matrix' && parameters.value.hoeffding === true
  const [status, canceled] = choice.id === 'doe_binary_optimization' ? ['正在优化二元响应…', '二元响应优化']
    : choice.id === 'attribute_agreement' ? ['正在计算属性一致性…', '属性一致性分析']
      : fittingRegression ? ['正在拟合回归…', '回归拟合'] : choice.id === 'pca' ? ['正在拟合 PCA…', 'PCA 拟合']
        : advancedTimeSeries.value ? ['正在分析时间序列…', '时间序列分析']
          : advancedSpc.value ? ['正在分析控制图…', '控制图分析']
            : capabilityAnalysis.value ? ['正在分析过程能力…', '过程能力分析']
              : hoeffdingMatrix ? ['正在计算相关矩阵…', '相关矩阵分析'] : ['正在计算…', choice.label]
  void action(status, async () => {
    const api = await desktop()
    if (choice.id === 'scatter') {
      const [x, y, group] = indices
      const index = await api.create_scatter(name, x, y, group, { ...parameters.value, trendlines: scatterFits.value })
      results.value = await api.result_history()
      await loadResult(index, false)
    } else if (choice.id === 'time_trend' || choice.id === 'line') {
      const request = guideRequest()
      const lineOptions = { ...request.options, line_guides: selectedGuides(guideDraft.value, lineGuideAxes.value) }
      const index = choice.id === 'time_trend'
        ? await api.create_time_trend(name, request.columns, lineOptions)
        : await api.create_line_plot(name, request.columns, lineOptions, request.settings)
      results.value = await api.result_history()
      await loadResult(index, false)
    } else {
      const options = advancedTimeSeries.value || choice.id === 'basic_power' || choice.id === 'doe_definitive_screening'
        || ['doe_taguchi_best', 'doe_dsd_selection', 'pca', 'distribution_probability_comparison'].includes(choice.id)
        ? Object.fromEntries((visibleParameters.value ?? []).map(field => [field.id, parameters.value[field.id]]))
        : { ...parameters.value }
      // Keep draft values so switching a mode is reversible. Send only values
      // applicable to the active mode; the API supplies the defaults.
      const conditional = capabilityAnalysis.value ? ['subgroup_size', 'transform', 'fixed_lambda', 'allow_no_specs', 'recent']
        : regressionModel.value ? ['criterion', 'terms', 'selection', 'degree', 'interactions', 'prediction_weight']
          : choice.id.startsWith('box_') ? ['swarm_size'] : []
      for (const key of conditional) {
        if (!visibleParameters.value?.some(field => field.id === key)) delete options[key]
      }
      if (choice.id === 'two_sample_t') {
        summarizedTSamples.value.forEach((summary, index) => {
          if (!summary) for (const key of ['n', 'u', 's']) delete options[`${key}${index + 1}`]
        })
      }
      if (choice.id === 'spc_rare_t' && options.distribution !== 'weibull') options.shape = null
      const analysisOptions = choice.id === 'line_wide'
        ? { ...options, line_guides: selectedGuides(guideDraft.value, lineGuideAxes.value) }
        : phaseRequest?.options ?? options
      const result = requestedCharts
        ? await api.analyze_with_charts(name, choice.id, indices, options, requestedCharts)
        : await api.analyze(name, phaseRequest?.method ?? choice.id,
          phaseRequest?.columns ?? indices, analysisOptions, fitIndex)
      if (!result) {
        notice.value = canceled + '已取消'
        return
      }
      if (choice.id === 'pca') pcaModelAvailable.value = true
      report.value = result
      taguchiConfirmation.value = result.confirmation_snapshot ? {
        result: result.result_index, name, column: indices[0], parameters: { ...options },
        snapshot: result.confirmation_snapshot,
      } : undefined
      resultIndex.value = result.result_index
      resultImage.value = result.png ? `data:image/png;base64,${result.png}` : ''
      results.value = await api.result_history()
      scatter.value = undefined
      trend.value = undefined
    }
    resultTitle.value = phaseRequest ? `${phaseRequest.options.chart} 阶段比较` : choice.label
    resultSource.value = name
    panel.value = 'result'
  }, reason => {
    analysisError.value = reason.message || String(reason)
    if (!dialog.value?.open) dialog.value?.showModal()
  })
}

const cancelableAnalysis = computed(() => ['正在优化二元响应…', '正在计算属性一致性…', '正在拟合回归…',
  '正在计算相关矩阵…',
  '正在拟合 PCA…', '正在分析时间序列…', '正在分析控制图…', '正在分析过程能力…'].includes(busy.value))

const canRotate = computed(() => resultIndex.value !== undefined
  && report.value?.result_index === resultIndex.value && report.value?.rotatable)
const canPick = computed(() => resultIndex.value !== undefined
  && report.value?.result_index === resultIndex.value && report.value?.pickable)

const matrixCells = computed(() => {
  const matrix = report.value?.matrix
  if (!matrix || resultIndex.value !== report.value?.result_index) return []
  const n = matrix.names.length
  return matrix.cells.flatMap(([left, top, right, bottom], i) => {
    const row = Math.floor(i / n), column = i % n
    if (row === column) return []
    return [{ row, column, label: '新建散点图：X=' + matrix.names[column] + '，Y=' + matrix.names[row],
      style: { left: left * 100 + '%', top: top * 100 + '%', width: (right - left) * 100 + '%',
        height: (bottom - top) * 100 + '%' } }]
  })
})
function matrixScatter(row: number, column: number) {
  const index = resultIndex.value, id = report.value?.result_id, token = report.value?.matrix?.figure_token
  if (index === undefined || !id || !token || busy.value) return
  void action('正在从矩阵新建散点图…', async () => {
    const api = await desktop()
    const next = await api.matrix_scatter(index, id, token, row, column)
    results.value = await api.result_history()
    await loadResult(next, true)
    notice.value = '已新建散点图。可在图形选项中设置趋势线，原矩阵保留在结果列表中。'
  })
}

function pickResult(event: MouseEvent) {
  const index = resultIndex.value
  if (!canPick.value || busy.value || index === undefined) return
  const image = event.currentTarget as HTMLImageElement
  const bounds = image.getBoundingClientRect()
  const x = (event.clientX - bounds.left) / bounds.width
  const y = (event.clientY - bounds.top) / bounds.height
  void action('正在定位来源行…', async () => {
    const source = await (await desktop()).pick_result(index, x, y)
    if (source) await locateSourceRows(source.name, source.rows)
  })
}

function rotateResult(azimuth: number, elevation: number) {
  const index = resultIndex.value
  if (!canRotate.value || index === undefined) return
  void action('正在旋转图形…', async () => {
    const png = await (await desktop()).rotate_result(index, azimuth, elevation)
    resultImage.value = `data:image/png;base64,${png}`
  })
}

let rotationStart: { x: number; y: number } | undefined

function beginRotation(event: PointerEvent) {
  if (!canRotate.value || busy.value || event.button !== 0 || !event.isPrimary) return
  rotationStart = { x: event.clientX, y: event.clientY }
  const image = event.currentTarget as HTMLElement
  image.setPointerCapture(event.pointerId)
}

function finishRotation(event: PointerEvent) {
  if (!event.isPrimary || !rotationStart) return
  const azimuth = (rotationStart.x - event.clientX) / 3
  const elevation = (event.clientY - rotationStart.y) / 3
  rotationStart = undefined
  if (Math.max(Math.abs(azimuth), Math.abs(elevation)) < 1) return
  rotateResult(Math.max(-180, Math.min(180, azimuth)), Math.max(-90, Math.min(90, elevation)))
}

async function cancelAnalysis() {
  if (await (await desktop()).cancel_analysis() && cancelableAnalysis.value) {
    busy.value = '正在取消…'
  }
}

function exportReport(image = false) {
  const index = resultIndex.value
  if (index === undefined) return
  void action('正在导出报告…', async () => {
    const api = await desktop()
    if (image) {
      const png = scatter.value ? scatterPlot.value?.snapshot() : trend.value ? trendPlot.value?.snapshot() : undefined
      if (png) {
        if (await api.export_chart_image(png)) notice.value = '图形已导出'
        return
      }
    }
    await api.export_result(index, image)
  })
}

function exportSheetReports() {
  const name = selected.value?.name
  if (!name) return
  void action('正在导出工作表报告…', async () => {
    if (await (await desktop()).export_sheet_reports(name)) notice.value = '工作表报告已导出'
  })
}

function removeResult(index = resultIndex.value) {
  const target = results.value.find(item => item.index === index)
  if (index === undefined || !target || busy.value ||
      !window.confirm(`删除“${target.title}”及其报告和图形？\n来源：${target.source} · ${target.time}`)) return
  void action('正在删除工程结果…', async () => {
    results.value = await (await desktop()).remove_result(index)
    const request = taguchiConfirmation.value
    if (request?.result === index) taguchiConfirmation.value = undefined
    else if (request && request.result > index) taguchiConfirmation.value = { ...request, result: request.result - 1 }
    const active = resultIndex.value
    if (active !== index) {
      if (active !== undefined && active > index) {
        resultIndex.value = active - 1
        if (report.value) report.value = { ...report.value, result_index: active - 1 }
      }
      return
    }
    resultIndex.value = undefined
    report.value = scatter.value = trend.value = undefined
    resultImage.value = ''
    resultTitle.value = resultSource.value = ''
    panel.value = 'data'
  })
}

function writeFactorScores() {
  const index = resultIndex.value
  if (index === undefined) return
  void action('正在写回因子得分…', async () => {
    const updated = await (await desktop()).write_factor_scores(index)
    await updateDataset(updated.datasets, updated.name)
  })
}

function exportMcaDetails() {
  const index = resultIndex.value
  if (index === undefined) return
  void action('正在导出多重对应分析明细…', async () => {
    if (await (await desktop()).export_mca_result(index)) notice.value = '明细已导出'
  })
}

function writeClusterAssignments() {
  const index = resultIndex.value
  if (index === undefined) return
  void action('正在写回聚类归属…', async () => {
    const updated = await (await desktop()).write_cluster_assignments(index)
    await updateDataset(updated.datasets, updated.name)
  })
}

function showResult(index: number) {
  void action('正在读取工程结果…', () => loadResult(index, true))
}

function showSheetResult() {
  const sheet = selected.value?.name
  if (!sheet) return
  const current = resultIndex.value === undefined ? undefined
    : results.value.find(item => item.index === resultIndex.value)
  if (current?.sheet === sheet) {
    panel.value = 'result'
    return
  }
  const available = results.value.filter(item => item.sheet === sheet)
  if (available.length) {
    showResult(available[available.length - 1].index)
    return
  }
  report.value = scatter.value = trend.value = undefined
  resultImage.value = ''
  resultIndex.value = undefined
  resultTitle.value = `${sheet} · 暂无统计结果`
  resultSource.value = ''
  panel.value = 'result'
}

function updateRegressionResult(chart: string, predictionSheet: string | null = null) {
  const index = resultIndex.value
  if (index === undefined) return
  void action(predictionSheet ? '正在预测…' : '正在绘制诊断图…', async () => {
    const api = await desktop()
    const weight = predictionSheet ? regressionPredictionWeight.value || null : null
    const snapshot = await api.update_regression_result(index, chart, predictionSheet, weight)
    report.value = { ...snapshot, result_index: index }
    if (predictionSheet) regressionPredictionRevision.value++
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
    results.value = await api.result_history()
  })
}

function changeRegressionChart(event: Event) {
  const select = event.target as HTMLSelectElement
  const chart = select.value
  select.value = report.value?.regression?.chart ?? ''
  updateRegressionResult(chart)
}

const optimizationChartInput = ref<NonNullable<Analysis['optimization_chart']>['options']>()
watch(() => report.value?.optimization_chart, chart => {
  optimizationChartInput.value = chart ? { ...chart.options } : undefined
})

async function openBinaryFollowup(which: 'doe_binary_prediction' | 'doe_binary_optimization') {
  const index = resultIndex.value
  const fit = report.value?.binary_followup
  if (index === undefined || !fit) return
  const sheet = datasets.value.find(item => item.name === fit.source)
  if (!sheet) return
  if (selected.value?.name !== sheet.name) await action('正在定位拟合来源…', () => select(sheet))
  if (selected.value?.name === sheet.name) openAnalysis(which, {}, { ...fit, index })
}

const taguchiActions: Record<string, string> = {
  doe_taguchi_best: '最佳设置', doe_taguchi_noise: '噪声稳健性',
  doe_taguchi_noise_model: '噪声响应模型', doe_taguchi_prediction: '指定设置预测',
}

async function openTaguchiFollowup(which: string) {
  const followup = report.value?.taguchi_followup
  if (!followup || !followup.actions[which]) return
  const sheet = datasets.value.find(item => item.name === followup.source)
  if (!sheet) return
  if (selected.value?.name !== sheet.name) await action('正在定位分析来源…', () => select(sheet))
  if (selected.value?.name === sheet.name) openAnalysis(which, followup.actions[which], undefined, followup.column)
}

function updateOptimizationChart() {
  const index = resultIndex.value
  if (index === undefined || !optimizationChartInput.value) return
  const options = { ...optimizationChartInput.value }
  void action('正在绘制优化等高线…', async () => {
    const api = await desktop()
    const snapshot = await api.update_optimization_chart(index, options)
    report.value = { ...snapshot, result_index: index }
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
    results.value = await api.result_history()
  })
}

function updatePcaChart() {
  const index = resultIndex.value
  if (index === undefined || !pcaChartInput.value) return
  const options = { ...pcaChartInput.value }
  void action('正在绘制 PCA 图…', async () => {
    const api = await desktop()
    const snapshot = await api.update_pca_chart(index, options)
    report.value = { ...snapshot, result_index: index }
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
    results.value = await api.result_history()
  })
}

function changeTimeSeriesChart(event: Event) {
  const index = resultIndex.value
  const current = report.value?.time_series_chart
  if (index === undefined || !current) return
  const dropdown = event.target as HTMLSelectElement
  const chart = dropdown.value
  dropdown.value = current.chart
  void action('正在绘制时间序列图…', async () => {
    const api = await desktop()
    const snapshot = await api.update_time_series_chart(index, chart)
    report.value = { ...snapshot, result_index: index }
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
    results.value = await api.result_history()
  })
}

async function loadResult(index: number, open: boolean, expectedId?: string) {
  const snapshot = await (await desktop()).result_snapshot(index)
  if (expectedId && (snapshot.result_id !== expectedId || report.value?.result_id !== expectedId)) return
  refreshSnapshot(snapshot, index)
  resultTitle.value = snapshot.title
  resultSource.value = snapshot.source
  resultIndex.value = index
  if (open) panel.value = 'result'
}

function showTableAction(kind: typeof tableAction.value) {
  tableAction.value = kind
  tableColumn.value = 0
  tableRow.value = 0
  tableText.value = kind === 'rename' ? title.value : ''
  filterOperator.value = '包含文本'
  filterUpper.value = ''
  formulaColumn.value = ''
  formulaLink.value = true
  tableDialog.value?.showModal()
}

function showRowAction(kind: 'insert-rows' | 'copy-rows' | 'delete-rows' | 'append-column' | 'append-rows' | 'duplicate-selected-rows') {
  if (kind === 'duplicate-selected-rows') {
    const name = selected.value?.name
    const selection = dataGrid.value?.selection
    if (name && selection) {
      void action('正在复制所选行…', async () => {
        await updateDataset(await (await desktop()).duplicate_selected_rows(name, selection.row, selection.height), name)
      })
    }
    return
  }
  tableAction.value = kind === 'append-rows' ? 'insert-rows' : kind
  tableRow.value = (kind === 'append-rows' ? selected.value?.rows ?? 0 : dataGrid.value?.selection?.row ?? 0) + 1
  rowCount.value = kind === 'delete-rows' ? (dataGrid.value?.selection?.height ?? 1) : 1
  tableText.value = ''
  tableDialog.value?.showModal()
}

function showColumnAction(kind: 'filter' | 'formula' | 'rename-column', column: number) {
  showTableAction(kind)
  tableColumn.value = column
  if (kind === 'formula') loadFormulaExpression()
  if (kind === 'rename-column') tableText.value = columns.value[column]?.name ?? ''
}

function sortGridColumns(ascending: boolean) {
  const selection = dataGrid.value?.selection
  if (!selected.value || !selection) return
  const name = selected.value.name
  const keys = Array.from({ length: selection.width }, (_, offset) => selection.column + offset)
  void action('正在排序工作表…', async () => {
    await (await desktop()).sort_sheet(name, keys, ascending)
    revision.value++
  })
}

function changeWorksheetIndex(operation: IndexOperation, value?: string | boolean) {
  const name = selected.value?.name
  if (!name) return
  void action('正在更新工作表索引…', async () => {
    const items = await (await desktop()).worksheet_index(name, operation, value)
    if (operation === 'reset' || operation === 'copy') await updateDataset(items, name)
    else revision.value++
  })
}

function currentFormula() {
  const name = columns.value[tableColumn.value]?.name
  return formulaInfo.value?.items.find(item => item.column === name)
}
const activeFormula = computed(() => currentFormula())

function loadFormulaExpression() {
  const item = currentFormula()
  tableText.value = item?.expression ?? ''
  formulaColumn.value = ''
  formulaLink.value = true
}

function openFormulaDialog() {
  if (!selected.value) return
  const name = selected.value.name
  void action('正在读取列公式…', async () => {
    formulaInfo.value = await (await desktop()).formula_info(name)
    formulaAuto.value = formulaInfo.value.auto
    tableAction.value = 'formula'
    tableColumn.value = 0
    tableRow.value = 0
    filterOperator.value = '包含文本'
    filterUpper.value = ''
    loadFormulaExpression()
    tableDialog.value?.showModal()
  })
}

function changeFormulaAuto(event: Event) {
  if (!selected.value) return
  const name = selected.value.name
  const auto = (event.target as HTMLInputElement).checked
  void action('正在更新公式计算设置…', async () => {
    const api = await desktop()
    formulaInfo.value = await api.set_formula_auto(name, auto)
    formulaAuto.value = formulaInfo.value.auto
    columns.value = await api.schema(name)
    revision.value++
  })
}

function deleteCurrentFormula() {
  const name = selected.value?.name
  const item = currentFormula()
  if (!name || !item) return
  tableDialog.value?.close()
  void action('正在解除列公式…', async () => {
    const api = await desktop()
    formulaInfo.value = await api.delete_formula(name, item.column)
    columns.value = await api.schema(name)
    revision.value++
    tableColumn.value = Math.min(tableColumn.value, Math.max(0, columns.value.length - 1))
    tableDialog.value?.showModal()
  })
}

function recalculateFormulas() {
  if (!selected.value) return
  const name = selected.value.name
  void action('正在重新计算公式…', async () => {
    const api = await desktop()
    formulaInfo.value = await api.recalculate_formulas(name)
    columns.value = await api.schema(name)
    revision.value++
  })
}

function openFindReplace() {
  if (selected.value) findReplace.value?.open(selected.value.name, selected.value.filtered)
}

async function refreshAfterReplace() {
  if (!selected.value) return
  columns.value = await (await desktop()).schema(selected.value.name)
  revision.value++
}

function gridRangeAction(operation: GridOperation, row: number, column: number, height: number, width: number, wholeColumns: boolean) {
  const name = selected.value!.name
  void action('正在处理单元格选区…', async () => {
    const api = await desktop()
    if (operation === 'header') {
      await updateDataset(await api.paste_with_header(name, column), name)
      return
    }
    if (operation === 'up' || (operation === 'clear' && wholeColumns)) {
      const items = await api.delete_cells_up(name, row, column, height, width, wholeColumns)
      if (items) await updateDataset(items, name)
      return
    }
    if (operation === 'copy' || operation === 'cut') await api.copy_cells(name, row, column, height, width)
    if (operation === 'clear' || operation === 'cut') await api.clear_cells(name, row, column, height, width)
    if (operation === 'paste' || operation === 'paste-exact') {
      await api.paste_cells(name, row, column, height, width, operation === 'paste-exact')
    }
    if (operation === 'fill') await api.fill_down(name, row, column, height, width)
    if (operation !== 'copy') {
      columns.value = await api.schema(name)
      revision.value++
    }
  })
}

function editCell(row: number, column: number, value: string) {
  showTableAction('edit')
  tableColumn.value = column
  tableRow.value = row
  tableText.value = value
}

function applyCellEdit(row: number, column: number, value: string) {
  const name = selected.value?.name
  if (!name) return
  void action('正在保存单元格…', async () => {
    const api = await desktop()
    await api.edit_cell(name, row, column, value)
    if (selected.value?.name === name) {
      columns.value = await api.schema(name)
      revision.value++
    }
  })
}

async function updateDataset(items: Dataset[], name: string) {
  datasets.value = items
  await select(items.find(item => item.name === name) || items[0])
}

function newSheet(copy = false) {
  void action('正在创建工作表…', async () => {
    const result = await (await desktop()).new_sheet(copy ? selected.value?.name : undefined)
    await updateDataset(result.datasets, result.name)
  })
}

function showCreated(result: NewSheet) {
  void action('正在加载工作表…', () => updateDataset(result.datasets, result.name))
}

function showAnomalyColumns(result: AnomalyWrite) {
  void action('正在加载工作表…', async () => {
    await updateDataset(result.datasets, result.name)
    results.value = await (await desktop()).result_history()
    notice.value = result.summary + '已写入：' + result.outputs.join('、')
  })
}

function showDuplicates(result: DuplicateRows) {
  void action('正在加载重复项…', async () => {
    if (result.name) await updateDataset(result.datasets, result.name)
    notice.value = result.count ? `找到 ${result.count} 行重复项` : '未找到重复项'
  })
}

function resultToSheet(result: number, index: number) {
  void action('正在写入工作表…', async () => {
    const created = await (await desktop()).result_table_to_dataset(result, index)
    await updateDataset(created.datasets, created.name)
  })
}

function exportResultTable(result: number, index: number, format: ReportTableFormat) {
  void action('正在导出统计表…', async () => {
    const path = await (await desktop()).export_result_table(result, index, format)
    if (path) notice.value = '统计表已导出'
  })
}

function copyResultTable(result: number, index: number) {
  void action('正在复制统计表…', async () => {
    await (await desktop()).copy_result_table(result, index)
    notice.value = '统计表已复制'
  })
}

function createDesign(factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
                      centerPoints: number, generators: string[], blockReplicates: boolean, confounded: string) {
  void action('正在生成试验…', async () => {
    const result = await (await desktop()).create_two_level_design(factors, responses, seed, replicates,
                                                                   centerPoints, generators, blockReplicates, confounded)
    await updateDataset(result.datasets, result.name)
  })
}

function createGeneralDesign(factors: CategoricalFactor[], responses: string[], seed: number, replicates: number,
                             blockReplicates: boolean) {
  void action('正在生成试验…', async () => {
    const result = await (await desktop()).create_general_factorial_design(factors, responses, seed,
                                                                            replicates, blockReplicates)
    await updateDataset(result.datasets, result.name)
  })
}

function createPBDesign(factors: (ContinuousFactor | CategoricalFactor)[], responses: string[], runCount: number,
                        seed: number, replicates: number, centerPoints: number, blockReplicates: boolean) {
  void action('正在生成试验…', async () => {
    const result = await (await desktop()).create_plackett_burman_design(
      factors, responses, runCount, seed, replicates, centerPoints, blockReplicates)
    await updateDataset(result.datasets, result.name)
  })
}

function createRsmDesign(family: RsmDesignFamily, factors: (ContinuousFactor | CategoricalFactor)[],
                         responses: string[], options: RsmDesignOptions) {
  void action('正在生成响应面设计…', async () => {
    const result = await (await desktop()).create_rsm_design(family, factors, responses, options)
    if (result) await updateDataset(result.datasets, result.name)
  })
}

function createSplitDesign(factors: SplitPlotFactor[], responses: string[], seed: number, blocks: number) {
  void action('正在生成裂区设计…', async () => {
    const result = await (await desktop()).create_split_plot_design(factors, responses, seed, blocks)
    await updateDataset(result.datasets, result.name)
  })
}

function openImproveDesign() {
  const name = selected.value!.name
  void action('正在读取自定义设计…', async () => {
    improveDesignDialog.value?.open(name)
  })
}

function openAugmentDesign() {
  const name = selected.value!.name
  void action('正在读取试验设计…', async () => {
    augmentDesignDialog.value?.open(name, await (await desktop()).design_augmentation_options(name))
  })
}

function openFoldover() {
  const name = selected.value!.name
  void action('正在读取试验设计…', async () => {
    foldoverDialog.value?.open(name, await (await desktop()).foldover_options(name))
  })
}

function createDsdDesign(factors: (ContinuousFactor | CategoricalFactor)[], responses: string[], seed: number,
                         replicates: number, blocks: number, centerPoints: number) {
  void action('正在生成试验…', async () => {
    const result = await (await desktop()).create_definitive_screening_design(
      factors, responses, seed, replicates, blocks, centerPoints)
    await updateDataset(result.datasets, result.name)
  })
}

function createFoldover(name: string, factors: string[]) {
  void action('正在创建折叠工作表…', async () => {
    const result = await (await desktop()).foldover_design(name, factors)
    await updateDataset(result.datasets, result.name)
  })
}

function openTaguchiDesign(preset: 'static' | 'dynamic' = 'static') {
  void action('正在读取田口正交表…', async () => {
    taguchiDesignDialog.value?.open(await (await desktop()).taguchi_arrays(), preset)
  })
}

function openMixtureModification() {
  void action('正在读取混料设计…', async () => {
    const sources = await (await desktop()).mixture_design_sources()
    if (!sources.length) throw new Error('请先创建混料候选工作表。')
    mixtureModificationDialog.value?.open(sources, selected.value?.name)
  })
}

function openCustomDesign(preset: 'custom_factorial' | 'custom_rsm' | 'custom_screening') {
  const name = selected.value!.name
  customDesignDialog.value?.open(name, columns.value.map(column => column.name),
    datasets.value.filter(sheet => !sheet.filtered).map(sheet => sheet.name), preset)
}

function exitApp() {
  void action('正在退出…', async () => { await (await desktop()).exit_app() })
}

function createTaguchiConfirmation() {
  const request = taguchiConfirmation.value
  if (!request) return
  void action('正在创建确认试验…', async () => {
    const result = await (await desktop()).create_taguchi_confirmation(
      request.name, request.column, request.parameters, request.snapshot)
    await updateDataset(result.datasets, result.name)
  })
}

function openModifyDesign() {
  const name = selected.value!.name
  void action('正在读取试验设计…', async () => {
    modifyDesignDialog.value?.open(name, await (await desktop()).design_modification_options(name))
  })
}

function createModifiedDesign(name: string, operation: DesignOperation, options: DesignModification) {
  void action('正在修改试验设计…', async () => {
    const result = await (await desktop()).modify_design(name, operation, options)
    await updateDataset(result.datasets, result.name)
  })
}

function applyTableAction() {
  const name = selected.value!.name
  tableDialog.value?.close()
  void action('正在更新工作表…', async () => {
    const api = await desktop()
    if (tableAction.value === 'filter') {
      await updateDataset(await api.filter_sheet(name, tableColumn.value, tableText.value,
        filterOperator.value, filterUpper.value), name)
    } else if (tableAction.value === 'edit') {
      await api.edit_cell(name, tableRow.value, tableColumn.value, tableText.value)
      columns.value = await api.schema(name)
      revision.value++
    } else if (tableAction.value === 'formula') {
      const items = await api.define_formula(name, tableColumn.value, formulaColumn.value.trim(), tableText.value, formulaLink.value)
      await updateDataset(items, name)
      formulaInfo.value = await api.formula_info(name)
      formulaAuto.value = formulaInfo.value.auto
    } else if (tableAction.value === 'insert-rows') {
      await updateDataset(await api.insert_rows(name, tableRow.value - 1, rowCount.value, false), name)
    } else if (tableAction.value === 'copy-rows') {
      await updateDataset(await api.insert_rows(name, tableRow.value - 1, rowCount.value, true), name)
    } else if (tableAction.value === 'delete-rows') {
      await updateDataset(await api.delete_rows(name, tableRow.value - 1, rowCount.value), name)
    } else if (tableAction.value === 'append-column') {
      const result = await api.append_column(name, tableText.value.trim())
      await updateDataset(result.datasets, name)
      columns.value = result.columns
    } else if (tableAction.value === 'rename-column') {
      columns.value = await api.rename_column(name, tableColumn.value, tableText.value)
      display.value = await api.display_settings(name)
      revision.value++
    } else {
      const active = report.value?.result_id, index = resultIndex.value
      const newName = tableText.value
      await updateDataset(await api.rename_sheet(name, newName), newName)
      remapPredictionTarget(name, newName)
      results.value = await api.result_history()
      if (active && index !== undefined) await loadResult(index, false, active)
    }
  })
}

function applyWorksheetQuery(result: QueryResult, color: string) {
  const name = selected.value!.name
  void action('正在显示查询结果…', async () => {
    await updateDataset(result.datasets, name)
    if (result.row_mask) {
      queryMark.value = { bits: Uint8Array.from(atob(result.row_mask), character => character.charCodeAt(0)), color }
      if (result.first !== null && result.first !== undefined) {
        await nextTick()
        await dataGrid.value?.locateRow(result.first)
      }
    }
    notice.value = `匹配 ${result.count.toLocaleString()} 行`
  })
}

function clearFilter() {
  const name = selected.value!.name
  void action('正在清除筛选…', async () => {
    const api = await desktop()
    await updateDataset(await api.filter_sheet(name, 0, ''), name)
  })
}

function editHistory(redo: boolean) {
  const name = selected.value!.name
  void action(redo ? '正在重做…' : '正在撤销…', async () => {
    const api = await desktop()
    if (await api.edit_history(name, redo)) {
      const items = await api.datasets()
      const updated = items.find(item => item.name === name)
      if (updated?.rows !== selected.value?.rows || updated?.columns !== selected.value?.columns) {
        await updateDataset(items, name)
      } else {
        columns.value = await api.schema(name)
        display.value = await api.display_settings(name)
        revision.value++
      }
    }
  })
}

function removeSheet(name = selected.value?.name) {
  if (!name || busy.value) return
  void action('正在删除工作表…', async () => {
    const api = await desktop()
    const keepResultPanel = panel.value === 'result'
    const items = await api.remove_sheet(name)
    if (items) {
      if (selected.value?.name === name) {
        selected.value = undefined
        sheetViews.delete(name)
        await updateDataset(items, '')
      } else {
        datasets.value = items
        sheetViews.delete(name)
      }
      remapPredictionTarget(name)
      if (taguchiConfirmation.value?.name === name) taguchiConfirmation.value = undefined
      results.value = await api.result_history()
      if (resultIndex.value !== undefined) await loadResult(resultIndex.value, keepResultPanel)
    }
  })
}

function showPiConfig(info: PiConfigInfo, keepDraft = false) {
  const previous = piConfigInfo.value
  const changed = previous?.config_path !== info.config_path
    || previous?.connection_revision !== info.connection_revision
  piConfigInfo.value = info
  configPath.value = info.config_path
  piConfigConfirmed.value = true
  if (!keepDraft || changed) {
    piServer.value = info.server
    piUser.value = info.user
    piPassword.value = ''
    piSdk.value = info.sdk === 'PI' ? 'PI' : 'AF'
  }
  if (changed) {
    foundTags.value = []
    checkedTags.value = []
  }
  tagStatus.value = info.missing ? 'PI 配置文件不存在，请填写连接信息后保存。'
    : !info.loaded ? '无法读取 PI 配置文件，请检查路径后重试。'
    : info.exists ? '已加载 PI 配置。' : '已读取配置文件，请先填写并保存 PI Server。'
}

function openSettings() {
  void action('正在读取设置…', async () => {
    showPiConfig(await (await desktop()).pi_config_info())
    settings.value?.showModal()
  })
}

function openPi() {
  piRequestId += 1
  piBusy.value = false
  void action('正在读取 PI 配置…', async () => {
    showPiConfig(await (await desktop()).pi_config_info())
    tagMask.value = ''
    tags.value = ''
    start.value = '*-1d'
    end.value = '*'
    interval.value = '1m'
    customPiInterval.value = ''
    foundTags.value = []
    checkedTags.value = []
    pi.value?.showModal()
  })
}

function choosePiConfig() {
  const edit = piConfigEdit
  void action('正在选择 PI 配置…', async () => {
    const api = await desktop()
    const path = await api.choose_pi_config()
    if (path !== null && edit === piConfigEdit && (pi.value?.open || settings.value?.open)) {
      await loadPiConfig(api, path)
    }
  })
}

async function loadPiConfig(api: DesktopApi, path: string) {
  const edit = ++piConfigEdit
  configPath.value = path
  piConfigConfirmed.value = false
  tagStatus.value = '正在加载所选 PI 配置…'
  const info = await api.set_pi_config(path)
  if (edit !== piConfigEdit || (!pi.value?.open && !settings.value?.open)) return
  showPiConfig(info, true)
}

function editPiConfig(event: Event) {
  const path = (event.target as HTMLInputElement).value
  if (path !== configPath.value) {
    configPath.value = path
    piConfigConfirmed.value = false
    piConfigEdit++
    tagStatus.value = path.trim() ? '请加载输入的 PI 配置后再操作。' : '请先选择 PI 配置文件。'
  }
}

function applyPiConfig() {
  const path = configPath.value.trim()
  if (!path) {
    tagStatus.value = '请先选择 PI 配置文件。'
    return
  }
  const edit = piConfigEdit
  void action('正在加载 PI 配置…', async () => {
    const api = await desktop()
    if (edit === piConfigEdit && (pi.value?.open || settings.value?.open)) await loadPiConfig(api, path)
  }, reason => { tagStatus.value = reason.message || String(reason) })
}

function activePiPath(forQuery = false) {
  const ready = forQuery ? piConfigQueryable.value : piConfigEditable.value
  if (ready) return piConfigInfo.value?.config_path
  tagStatus.value = !configPath.value.trim() ? '请先选择 PI 配置文件。'
    : '请先加载有效的 PI 配置文件并保存 PI Server。'
  return undefined
}

function savePiConnection() {
  if (busy.value || piBusy.value) return
  const path = activePiPath()
  if (!path) return
  const edit = piConfigEdit
  const [server, user, password, sdk] = [piServer.value, piUser.value, piPassword.value, piSdk.value]
  void action('正在保存 PI 配置…', async () => {
    const info = await (await desktop()).save_pi_connection(server, user, password, path, sdk)
    if (edit !== piConfigEdit || (!pi.value?.open && !settings.value?.open)) return
    showPiConfig(info)
    notice.value = 'PI 配置已保存'
    tagStatus.value = 'PI 配置已保存。'
  }, reason => { tagStatus.value = reason.message || String(reason) })
}

function normalizePiTags(values: string[]) {
  const seen = new Set<string>()
  const normalized: string[] = []
  for (const value of values) {
    const tag = value.trim()
    if (tag && !tag.startsWith('#') && !seen.has(tag.toLowerCase())) {
      normalized.push(tag)
      seen.add(tag.toLowerCase())
    }
  }
  if (!normalized.length) throw new Error('请至少提供一个位号')
  if (normalized.length > 30) throw new Error('位号数量不能超过30个')
  return normalized
}

function estimatePiPoints(list: string[], begin: string, finish: string, rule: string) {
  const match = /^([0-9]{1,12})([smhdw])$/.exec(rule)
  const units: Record<string, number> = { s: 1, m: 60, h: 3600, d: 86400, w: 604800 }
  const seconds = match ? Number(match[1]) * units[match[2]] : 0
  if (seconds <= 0 || seconds > 922337203685) {
    throw new Error('采样间隔请输入正整数和单位 s、m、h、d 或 w，例如 45s')
  }
  const now = Date.now()
  const timestamp = (value: string) => {
    const relative = /^\*(?:-(\d+)([smhd]))?$/.exec(value)
    if (relative) {
      const unit = { s: 1000, m: 60000, h: 3600000, d: 86400000 }[relative[2] as 's' | 'm' | 'h' | 'd'] ?? 1000
      return now - (relative[1] ? Number(relative[1]) * unit : 0)
    }
    if (value.startsWith('*')) return null
    const parsed = new Date(value).getTime()
    return Number.isFinite(parsed) ? parsed : null
  }
  const first = timestamp(begin)
  const last = timestamp(finish)
  if (first === null || last === null) return null
  if (last <= first) throw new Error('结束时间必须晚于开始时间')
  const step = seconds * 1000
  return (Math.floor((last - first) / step) + 1) * list.length
}

function toggleCheckedTag(tag: string) {
  checkedTags.value = checkedTags.value.includes(tag)
    ? checkedTags.value.filter(item => item !== tag)
    : [...checkedTags.value, tag]
}

function addCheckedTags() {
  try {
    const next = normalizePiTags([...tags.value.split('\n'), ...checkedTags.value])
    tags.value = next.join('\n')
    checkedTags.value = []
    tagStatus.value = '已添加 ' + next.length + ' 个位号。'
  } catch (reason) {
    tagStatus.value = (reason as Error).message
  }
}

function piConnectionDirty() {
  return Boolean(piConfigInfo.value) && (piServer.value !== piConfigInfo.value!.server
    || piUser.value !== piConfigInfo.value!.user || Boolean(piPassword.value)
    || piSdk.value !== (piConfigInfo.value!.sdk === 'PI' ? 'PI' : 'AF'))
}

async function searchPi() {
  if (busy.value || piBusy.value) return
  const path = activePiPath(true)
  if (!path) return
  if (piConnectionDirty()) {
    tagStatus.value = '连接参数有未保存的修改，请先点击「保存配置」。'
    return
  }
  const request = ++piRequestId
  piBusy.value = true
  tagStatus.value = '正在查询…（最多等待 300 秒）'
  try {
    const found = await (await desktop()).search_pi(tagMask.value, path)
    if (request !== piRequestId) return
    foundTags.value = [...found.tags]
    checkedTags.value = []
    tagStatus.value = '找到 ' + found.count + ' 个 Tag。' + (found.message
      || (found.truncated ? '结果已截断，请缩小 Mask。' : ''))
  } catch (reason) {
    if (request !== piRequestId) return
    tagStatus.value = '查询失败：' + ((reason as Error).message || String(reason))
  } finally {
    if (request === piRequestId) piBusy.value = false
  }
}

async function importPi() {
  if (busy.value || piBusy.value) return
  const path = activePiPath(true)
  if (!path) return
  if (piConnectionDirty()) {
    tagStatus.value = '连接参数有未保存的修改，请先点击「保存配置」。'
    return
  }
  const request = ++piRequestId
  const requestId = `${piImportSession}-${request}`
  let committed = false
  piBusy.value = true
  try {
    const list = normalizePiTags(tags.value.split(/[\n,]/))
    const rule = interval.value === 'custom' ? customPiInterval.value.trim().toLowerCase() : interval.value
    const size = estimatePiPoints(list, start.value.trim(), end.value.trim(), rule)
    if (size === null || size > 1_000_000) {
      const text = size === null ? '无法估算该 PI 时间表达式的数据量。'
        : '预计约 ' + size.toLocaleString() + ' 个数据点。'
      if (!window.confirm(text + '\n大查询可能耗时且占用较多内存，是否继续？')) return
    }
    tags.value = list.join('\n')
    tagStatus.value = '正在查询…（最多等待 300 秒）'
    const api = await desktop()
    if (request !== piRequestId) return
    activePiImportId = requestId
    const ready = await api.read_pi(
      requestId, list, start.value.trim(), end.value.trim(), rule, path)
    if (request !== piRequestId) return
    if (!ready) throw new Error('PI 查询结果已取消。')
    piCommitting.value = true
    tagStatus.value = '正在写入工作区…'
    const items = await api.commit_pi(requestId)
    if (request !== piRequestId) return
    if (!items) throw new Error('PI 导入已取消。')
    committed = true
    activePiImportId = null
    pi.value?.close()
    await replace(items, true)
    notice.value = 'PI 数据已导入'
    tagStatus.value = ''
  } catch (reason) {
    if (request !== piRequestId) return
    const detail = (reason as Error).message || String(reason)
    if (committed) notice.value = 'PI 数据已导入，但工作表刷新失败：' + detail
    else tagStatus.value = '查询失败：' + detail
  } finally {
    if (request === piRequestId) {
      if (activePiImportId === requestId) activePiImportId = null
      piCommitting.value = false
      piBusy.value = false
    }
  }
}

function cancelPi() {
  if (piCommitting.value) return
  const requestId = activePiImportId
  activePiImportId = null
  piRequestId += 1
  piBusy.value = false
  if (requestId) void desktop().then(api => api.cancel_pi(requestId))
  pi.value?.close()
}

function exportData() {
  const name = selected.value?.name
  if (!name) return
  void action('正在导出工作表…', async () => { await (await desktop()).export_dataset_dialog(name) })
}

function copyTable() {
  const name = selected.value?.name
  if (!name) return
  void action('正在复制整表…', async () => {
    await (await desktop()).copy_table(name)
    notice.value = '整表已复制到剪贴板'
  })
}

onUnmounted(() => window.removeEventListener('keydown', helpShortcut))
onMounted(async () => {
  installFieldMatrices()
  window.addEventListener('keydown', helpShortcut)
  let api: DesktopApi | undefined
  await action('正在启动…', async () => {
    api = await desktop()
    methods.value = await api.analysis_options()
    connected.value = true
  })
  if (api) {
    // Let Vue commit the ready/error state and the WebView paint it before
    // asking the desktop to dismiss its startup window.
    await nextTick()
    await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
    await api.workspace_displayed(connected.value)
  }
})
</script>

<template>
  <header class="menubar">
    <AppMenu :menus="menus" />
  </header>

  <div class="workspace" :style="{ gridTemplateColumns: navigatorWidth + 'px 5px minmax(0, 1fr)' }">
    <WorkspaceNavigator :datasets="datasets" :results="showResultNavigation ? results : []" :selected="selected?.name"
                        :result-index="resultIndex" :busy="!!busy" @width="navigatorWidth = $event"
                        @select="item => action('正在切换工作表…', () => select(item))" @result="showResult"
                        @delete-sheet="removeSheet" @delete-result="removeResult" />

    <main>
      <div class="pane-header">
        <h1 :title="title">{{ title }}</h1>
        <div v-if="selected" class="pane-tabs" aria-label="工作区视图">
          <button :aria-pressed="panel === 'data'" @click="panel = 'data'">数据</button>
          <button :aria-pressed="panel === 'result'" :disabled="!hasResults" @click="panel = 'result'">结果</button>
        </div>
      </div>
      <div v-if="!selected && panel === 'data'" class="empty">
        <span class="empty-grid" aria-hidden="true"></span>
        <p>暂无工作表</p>
        <button class="primary" :disabled="!!busy || !connected" @click="importData()">导入数据</button>
      </div>
      <DataGrid ref="dataGrid" v-else-if="panel === 'data' && selected" :key="gridInstance" :dataset="selected"
                :columns="columns" :revision="revision" :busy="!!busy" :query-mark="queryMark"
                :widths="display?.column_widths" :zoom="zoom" :wrap-headers="wrapHeaders" :cell-search="cellSearch"
                @error="error = $event" @edit="editCell" @range-action="gridRangeAction" @find="openFindReplace"
                @edit-value="applyCellEdit"
                @convert-numeric="range => columnConversion?.show('numeric', range)"
                @row-action="showRowAction" @column-action="showColumnAction" @sort="sortGridColumns"
                @index-action="changeWorksheetIndex" @plot="openPlotBuilder" @history="editHistory"
                @display-change="(name, settings) => { if (selected?.name === name) display = settings }"
                @worksheet-text="mode => worksheetText?.show(mode, dataGrid?.selection)"
                @resize="setColumnWidth" :row-height="tableRowHeight" :base-column-width="tableCellWidth"
                :number-precision="numberPrecision" :thousands-separator="thousandsSeparator" />
      <section v-else class="results" aria-label="分析结果">
        <div class="result-heading">
          <div>
            <h2>{{ resultTitle }}</h2>
            <p v-if="resultIndex !== undefined || resultSource">
              <template v-if="sourceContext?.label || resultSource">来源：{{ sourceContext?.label || resultSource }} · </template>
              <span v-if="resultIndex !== undefined" data-result-source-status
                    :data-state="sourceContext?.status ?? 'unknown'">{{ sourceStatusText[sourceContext?.status ?? 'unknown'] }}</span>
              <template v-if="report?.prediction_sheet"> · 预测 {{ report.prediction_sheet }}</template>
            </p>
          </div>
          <div class="result-actions" v-if="resultIndex !== undefined || scatter || trend">
            <button v-if="report?.report.length" :disabled="!!busy" @click="exportReport()">导出报告</button>
            <button v-if="report?.factor_writeback" :disabled="!!busy" @click="writeFactorScores">写回因子得分</button>
            <button v-if="report?.discriminant_prediction" :disabled="!!busy || !selected"
                    @click="openAnalysis('discriminant_prediction')">预测新观测</button>
            <button v-if="report?.mca_export" :disabled="!!busy" @click="exportMcaDetails">导出完整 CSV 明细</button>
            <button v-if="report?.cluster_plot" :disabled="!!busy" @click="openClusterPlot">交互聚类散点</button>
            <button v-if="report?.cluster_writeback" :disabled="!!busy" @click="writeClusterAssignments">写回聚类归属</button>
            <button v-if="report?.confirmation_snapshot && taguchiConfirmation?.result === resultIndex"
                    :disabled="!!busy" @click="createTaguchiConfirmation">创建确认试验工作表</button>
            <button v-if="!showSavedFigures && (resultImage || report?.chart) && resultIndex !== undefined" :disabled="!!busy"
                    @click="graphLayouts?.show(resultIndex)">加入多图布局</button>
            <PlotSelection v-if="!showSavedFigures && report?.result_id && resultIndex !== undefined &&
              ((scatter?.source_snapshot && (scatter.groups || scatter.source_rows)) || trend?.source_snapshot || (canPick && resultImage))"
              :key="report.result_id + ':' + scatterRevision + ':' + trendRevision + ':' + (resultImage ?? '')"
              :source="{kind: scatter || trend ? 'chart' : 'image', id: report.result_id, index: resultIndex,
                snapshot: scatter?.source_snapshot ?? trend?.source_snapshot}"
              :target="currentPlotTarget" :disabled="!!busy" @created="showCreated" />
            <button v-if="canEditFigure" :disabled="!!busy" @click="openChartOptions()">图形选项…</button>
            <button v-if="!showSavedFigures && (report?.chart || resultImage)" :disabled="!!busy" @click="exportReport(true)"
                    :title="scatter || trend
                      ? '导出当前缩放与图例状态；工程登记的标准快照不受影响'
                      : '导出工程登记的标准图形快照'">
              {{ scatter || trend ? '导出当前视图' : '导出图形' }}
            </button>
            <button v-if="resultIndex !== undefined" :disabled="!!busy" @click="removeResult()">删除结果</button>
          </div>
        </div>
        <p v-if="!report && !scatter && !trend && !resultImage" class="result-empty">
          当前工作表暂无可显示的统计结果。可通过“结果”导航打开其他工作表的既有结果。
        </p>
        <div v-if="savedFigures.length && resultImage" class="result-actions" role="group" aria-label="图形查看方式">
          <button type="button" data-figure-view="saved" :aria-pressed="showSavedFigures"
                  @click="figureView = 'saved'">已保存图形（{{ savedFigures.length }}）</button>
          <button type="button" data-figure-view="live" :aria-pressed="!showSavedFigures"
                  @click="figureView = 'live'">当前图</button>
        </div>
        <div v-if="!showSavedFigures && report?.regression" class="result-actions">
          <label>诊断图
            <select :value="report.regression.chart" :disabled="!!busy" @change="changeRegressionChart">
              <option v-for="chart in report.regression.charts" :key="chart" :value="chart">{{ regressionCharts[chart] ?? chart }}</option>
            </select>
          </label>
          <label>预测工作表
            <select v-model="regressionPredictionSheet" :disabled="!!busy" @change="regressionPredictionWeight = ''">
              <option value="">请选择</option>
              <option v-for="sheet in datasets" :key="sheet.name" :value="sheet.name">{{ sheet.name }}</option>
            </select>
          </label>
          <label v-if="report.regression.weighted && regressionPredictionSheet">预测权重列
            <select v-model="regressionPredictionWeight" :disabled="!!busy">
              <option value="">仅点预测与均值区间</option>
              <option v-for="column in resultPredictionColumns" :key="column.name" :value="column.name">{{ column.name }}</option>
            </select>
          </label>
          <button :disabled="!!busy || !regressionPredictionSheet"
                  @click="updateRegressionResult(report.regression.chart, regressionPredictionSheet)">预测</button>
        </div>
        <label v-if="report?.time_series_chart" class="result-actions">图形
          <select :value="report.time_series_chart.chart" :disabled="!!busy" @change="changeTimeSeriesChart">
            <option v-for="chart in report.time_series_chart.charts" :key="chart" :value="chart">
              {{ chart === 'decomposition' ? '季节分解' : timeSeriesLabels[chart] ?? chart }}
            </option>
          </select>
        </label>
        <div v-if="report?.binary_followup" class="result-actions">
          <button type="button" :disabled="!!busy" @click="openBinaryFollowup('doe_binary_prediction')">预测概率</button>
          <button type="button" :disabled="!!busy" @click="openBinaryFollowup('doe_binary_optimization')">优化二元响应</button>
        </div>
        <div v-if="report?.taguchi_followup" class="result-actions">
          <button v-for="(_, id) in report.taguchi_followup.actions" :key="id" type="button" :disabled="!!busy"
                  @click="openTaguchiFollowup(id)">{{ taguchiActions[id] }}</button>
        </div>
        <form v-if="report?.optimization_chart && optimizationChartInput" class="result-actions" @submit.prevent="updateOptimizationChart">
          <label>响应 <select v-model="optimizationChartInput.plot_response">
            <option v-for="response in report.optimization_chart.responses" :key="response">{{ response }}</option>
          </select></label>
          <label>横轴 <select v-model="optimizationChartInput.main_factor">
            <option v-for="factor in report.optimization_chart.factors" :key="factor.id" :value="factor.id">{{ factor.name }}</option>
          </select></label>
          <label>纵轴 <select v-model="optimizationChartInput.interaction_factor">
            <option v-for="factor in report.optimization_chart.factors" :key="factor.id" :value="factor.id">{{ factor.name }}</option>
          </select></label>
          <button :disabled="!!busy || optimizationChartInput.main_factor === optimizationChartInput.interaction_factor">重绘等高线</button>
        </form>
        <form v-if="!showSavedFigures && report?.pca_chart && pcaChartInput" class="result-actions" @submit.prevent="updatePcaChart">
          <label>图形 <select v-model="pcaChartInput.chart">
            <option v-for="chart in report.pca_chart.charts" :key="chart" :value="chart">{{ pcaChartLabels[chart] ?? chart }}</option>
          </select></label>
          <template v-if="pcaScoreAxes">
            <label>横轴 <select v-model="pcaChartInput.pc_x">
              <option v-for="pc in report.pca_chart.components" :key="pc" :value="pc">PC{{ pc }}</option>
            </select></label>
            <label>纵轴 <select v-model="pcaChartInput.pc_y">
              <option v-for="pc in report.pca_chart.components" :key="pc" :value="pc">PC{{ pc }}</option>
            </select></label>
          </template>
          <label v-if="pcaColorAvailable">分类上色 <select v-model="pcaChartInput.color">
            <option :value="null">无</option>
            <option v-for="(column, index) in report.pca_chart.columns" :key="index" :value="index">{{ column }}</option>
          </select></label>
          <label v-if="pcaColorAvailable || ['t2', 'q'].includes(pcaChartInput.chart)">覆盖率
            <select v-model="pcaChartInput.confidence"><option value="0.95">95%</option><option value="0.99">99%</option></select>
          </label>
          <button :disabled="!!busy || (pcaScoreAxes && pcaChartInput.pc_x === pcaChartInput.pc_y)">更新图形</button>
        </form>
        <ScatterPlot v-if="scatter" :key="scatterRevision" ref="scatterPlot" :data="scatter"
                     @source-row="row => scatter?.source && scatter.source_snapshot && locatePlotSource(scatter.source_snapshot, row)" />
        <TrendPlot v-if="trend" :key="trendRevision" ref="trendPlot" :trend="trend"
                   @source-row="row => trend?.source && trend.source_snapshot && locatePlotSource(trend.source_snapshot, row)" />
        <div v-if="!showSavedFigures && resultImage && canRotate" role="group" aria-label="三维图旋转">
          <button :disabled="!!busy" @click="rotateResult(-15, 0)">向左旋转</button>
          <button :disabled="!!busy" @click="rotateResult(15, 0)">向右旋转</button>
          <button :disabled="!!busy" @click="rotateResult(0, 15)">抬高视角</button>
          <button :disabled="!!busy" @click="rotateResult(0, -15)">降低视角</button>
        </div>
        <ResultFigureGallery v-if="showSavedFigures && resultIndex !== undefined" :key="resultIndex"
                             :index="resultIndex" :figures="savedFigures" :labels="figureLabels" :busy="!!busy"
                             :editable="!!report?.figure_editable" @edit="openChartOptions" />
        <template v-else-if="resultImage && matrixCells.length">
          <p class="analysis-field-hint">点击非对角格新建散点图（列为 X，行为 Y）。可在新图的图形选项中设置趋势线。</p>
          <div class="matrix-image">
            <img class="result-image" :src="resultImage" :alt="resultTitle" draggable="false">
            <button v-for="cell in matrixCells" :key="cell.row + ':' + cell.column" type="button"
                    :disabled="!!busy" :aria-label="cell.label" :title="cell.label" :style="cell.style"
                    @click="matrixScatter(cell.row, cell.column)" />
          </div>
        </template>
        <img v-else-if="resultImage" ref="plotImage" class="result-image" :src="resultImage" :alt="resultTitle"
          :style="canRotate ? { cursor: 'grab', touchAction: 'none' } : canPick ? { cursor: 'crosshair' } : undefined"
          draggable="false" @pointerdown="beginRotation" @pointerup="finishRotation"
          @lostpointercapture="rotationStart = undefined" @click="pickResult">
        <DistributionOptions v-if="chartOptions?.controls.mode === 'distribution'" saved
          :method="chartOptions.controls.method!" :initial="chartOptions.controls.initial.distribution_options!"
          :can-fit="chartOptions.controls.can_fit" :disabled="!!busy" :error="chartOptionsError"
          :request="() => ({ mode: 'saved', index: chartOptions!.index, result_id: chartOptions!.resultId,
            figure_token: chartOptions!.controls.figure_token })"
          @close="chartOptions = undefined" @apply="opts => applyChartStyle({ distribution_options: opts })" />
        <ChartOptionsDialog v-else :open="!!chartOptions" title="图形选项"
                            :mode="chartOptions?.controls.mode ?? 'matplotlib'"
                            :series-names="chartOptions?.controls.series_names"
                            :initial="chartOptions?.controls.initial" :dated="chartOptions?.controls.dated"
                            :line-series="chartOptions?.controls.line_series" :line-logy="chartOptions?.controls.line_logy"
                            :scatter-target="chartOptions && { index: chartOptions.index, result_id: chartOptions.resultId,
                              figure_token: chartOptions.controls.figure_token }"
                            :busy="!!busy" :error="chartOptionsError"
                            @close="chartOptions = undefined" @apply="applyChartStyle" />
        <template v-if="!scatter && report">
          <template v-for="(block, idx) in report.report" :key="idx">
            <p v-if="block.kind === 'text' && visibleBlocks[idx]?.text">{{ visibleBlocks[idx]?.text }}</p>
            <ReportTable v-else-if="block.kind === 'table'" :key="`${resultIndex}-${idx}-${regressionPredictionRevision}`"
                         :block="block" :result="resultIndex" :index="idx" :busy="!!busy"
                         :hide-caption="visibleBlocks[idx]?.hideCaption"
                         @error="error = $event" @create="resultToSheet" @export="exportResultTable" @copy="copyResultTable" />
          </template>
        </template>
      </section>
    </main>
  </div>
  <footer>
    <span role="status">{{ busy || notice || (connected ? '就绪' : error ? '启动失败' : '正在启动…') }}</span>
    <button v-if="cancelableAnalysis" @click="cancelAnalysis">{{ busy === '正在优化二元响应…' ? '取消优化' : '取消分析' }}</button>
    <span v-if="error" class="error" role="alert">{{ error }}</span>
    <span v-if="selected" class="shape">{{ selected.rows.toLocaleString() }} 行 · {{ selected.columns.toLocaleString() }} 列{{ selected.filtered ? '（已筛选）' : '' }}</span>
  </footer>
  <WorksheetCalculation v-if="selected" ref="worksheetCalculation" :active="selected"
                        :columns="columns" @created="showCreated" />
  <WorksheetReshape v-if="selected" ref="worksheetReshape" :active="selected" :columns="columns" @created="showCreated" @duplicates="showDuplicates" />
  <WorksheetCleaning v-if="selected" ref="worksheetCleaning" :active="selected" :columns="columns" @created="showCreated" />
  <ColumnConversion v-if="selected" ref="columnConversion" :active="selected" :columns="columns" @created="showCreated" />
  <WorksheetTransform v-if="selected" ref="worksheetTransform" :active="selected" :columns="columns" @created="showCreated" />
  <WorksheetText v-if="selected" ref="worksheetText" :active="selected" />
  <WorksheetTools v-if="selected" ref="worksheetTools" :datasets="datasets" :active="selected"
                  :columns="columns" @created="showCreated" />
  <dialog ref="supportDialog" class="worksheet-tools support-dialog" aria-labelledby="support-dialog-title">
    <form @submit.prevent>
      <h2 id="support-dialog-title">{{ supportTitle }}</h2>
      <pre v-if="supportText" tabindex="0">{{ supportText }}</pre>
      <template v-else>
        <p>MiniJMP Web 开发预览</p>
        <p>基于 G.Du 的 MiniJMP 二次开发。原项目版权 Copyright (C) G.Du 2024–。</p>
        <p>DataExplore 0.13 · Copyright (C) Damien Farrell 2014–。</p>
        <p>本软件以 GNU GPL v3 或更高版本发布，按「现状」提供，无任何明示或默示担保。</p>
      </template>
      <div class="dialog-actions">
        <button v-if="!supportText" :disabled="!!busy" type="button" @click="readSupport('license')">查看许可文本</button>
        <button type="button" @click="supportDialog?.close()">关闭</button>
      </div>
    </form>
  </dialog>
  <AnalysisGuide ref="analysisGuide" :methods="methods" :column-count="columns.length" :has-sheet="!!selected"
                 @launch="launchGuideDestination" />
  <DesignDialog ref="designDialog" @create="createDesign" @create-general="createGeneralDesign"
                @create-pb="createPBDesign" @create-dsd="createDsdDesign" @create-rsm="createRsmDesign"
                @create-split="createSplitDesign" />
  <ImproveDesignDialog ref="improveDesignDialog" @created="result => updateDataset(result.datasets, result.name)" />
  <AugmentDesignDialog ref="augmentDesignDialog" @created="result => updateDataset(result.datasets, result.name)" />
  <OptimalDesignDialog ref="optimalDesignDialog" @created="result => updateDataset(result.datasets, result.name)" />
  <CustomDesignDialog ref="customDesignDialog" @created="result => updateDataset(result.datasets, result.name)" />
  <FoldoverDialog ref="foldoverDialog" @create="createFoldover" />
  <ModifyDesignDialog ref="modifyDesignDialog" @create="createModifiedDesign" />
  <QueryDialog ref="queryDialog" :columns="columns" @apply="applyWorksheetQuery" />
  <FindReplaceDialog ref="findReplace" :columns="columns" @replaced="refreshAfterReplace" @highlight="cellSearch = $event"
                     @locate="(row, column) => dataGrid?.locateCell(row, column)" />
  <dialog ref="clusterDialog" class="cluster-dialog" aria-labelledby="cluster-dialog-title"
          @close="clusterChart = undefined">
    <h2 id="cluster-dialog-title">聚类散点图</h2>
    <ScatterPlot v-if="clusterChart" ref="clusterPlot" :data="clusterChart" @source-row="locateClusterSource" />
    <div class="dialog-actions">
      <PlotSelection v-if="clusterChart && report?.result_id && resultIndex !== undefined"
        :source="{kind: 'cluster', index: resultIndex, id: report.result_id}" :target="() => clusterPlot?.plotTarget()"
        @created="clusterDialog?.close(); showCreated($event)" />
      <button @click="clusterDialog?.close()">关闭</button>
    </div>
  </dialog>
  <GraphLayouts ref="graphLayouts" />
  <PlotBuilder ref="plotBuilder" :columns="columns" @saved="showSavedPlot" />
  <PcaExplorer ref="pcaExplorer" :datasets="datasets" @run="runPcaExploration" @locate="locatePcaSource" @created="showCreated" />
  <MixtureModificationDialog ref="mixtureModificationDialog" @created="updateDataset($event.datasets, $event.name)" />
  <MixtureDesignDialog ref="mixtureDesignDialog" @created="updateDataset($event.datasets, $event.name)" />
  <TaguchiDesignDialog ref="taguchiDesignDialog" @created="updateDataset($event.datasets, $event.name)" />
  <TimeAnomalyDialog v-if="selected" :key="'anomalies-' + gridInstance" ref="timeAnomalyDialog"
                     :dataset="selected" :columns="columns" @created="showAnomalyColumns" />
  <TimeProcessingDialog v-if="selected" :key="gridInstance" ref="timeProcessingDialog"
                        :dataset="selected" :columns="columns" @created="showCreated" />

  <dialog ref="dialog" :class="analysisDialogClasses" :data-method="method?.id" :data-pilot="analysisPilot"
          aria-labelledby="analysis-dialog-title">
    <form @submit.prevent="runAnalysis" @invalid.capture="revealInvalidAnalysisField">
      <h2 id="analysis-dialog-title">{{ inputModeGroup?.title ?? method?.label }}</h2>
      <p v-if="analysisError" class="error analysis-error" role="alert">参数需要修正：{{ analysisError }}</p>
      <div class="role-fields">
      <label v-if="method?.id === 'pca_projection'">投影工作表
        <select v-model="pcaProjectionTarget" required>
          <option v-for="sheet in datasets" :key="sheet.name" :value="sheet.name">{{ sheet.name }}</option>
        </select>
      </label>
      <!-- Model/source switches have their own one-track task region. -->
      <label v-if="regressionModel">模型类型
        <select :value="method?.id" @change="switchAnalysisInput(($event.target as HTMLSelectElement).value)">
          <option v-for="(label, id) in regressionModels" :key="id" :value="id">{{ label }}</option>
        </select>
      </label>
      <label v-if="inputModeGroup">{{ advancedSpc ? '控制图' : '输入方式' }}
        <select :value="method?.id" @change="switchAnalysisInput(($event.target as HTMLSelectElement).value)">
          <option v-for="(label, id) in inputModeGroup.choices" :key="id" :value="id">{{ label }}</option>
        </select>
      </label>
      <label v-if="method?.id === 'correspondence'">输入方式
        <select v-model="parameters.input" @change="analysisMultiple = []; parameters.row_label = null">
          <option value="categories">分类变量</option>
          <option value="frequencies">频数列联表</option>
        </select>
      </label>
      </div>
      <div v-if="analysisPilot === 'imr'" class="paired-fields">
        <label>控制图模式
          <select :value="phaseSettings.enabled ? 'comparison' : 'ordinary'"
                  @change="phaseSettings.enabled = ($event.target as HTMLSelectElement).value === 'comparison'">
            <option value="ordinary">普通控制图</option><option value="comparison">阶段比较</option>
          </select>
        </label>
        <label v-if="phaseComparison">阶段划分
          <select v-model="phaseSettings.split" @change="phaseSettings.column = -1">
            <option value="stage">阶段标识列</option><option value="time">时间分界点</option>
          </select>
        </label>
      </div>
      <div v-if="analysisPilot === 'capability'" class="paired-fields">
        <label>子组来源
          <select v-model="capabilityGrouping" @change="updateCapabilityGrouping">
            <option value="size">按固定子组大小</option><option value="column">按子组标识列</option>
          </select>
        </label>
        <label v-if="capabilityGrouping === 'size'">固定子组大小
          <input v-model.number="parameters.subgroup_size" type="number" min="1" step="1" required>
        </label>
      </div>
      <div v-if="method?.id === 'line'" class="analysis-form-row analysis-form-row-standard" data-field-matrix>
        <LineAxesEditor v-model="lineAxes" :series="lineNames" section="mode" />
      </div>
      <Phase3VariablePicker v-if="lineMulti" :key="`line:${selected?.name ?? ''}`"
        :columns="columns" :sheet-name="selected?.name" :roles="lineRoles"
        :selections="{ 'line-x': roleColumn(analysisColumns[0]), 'line-y': lineYColumns }"
        :disabled="!!busy" @assign="assignLineColumns" />
      <Phase3VariablePicker v-else-if="analysisPilot" :key="`${selected?.name ?? ''}:${method?.id}`"
        :columns="columns" :sheet-name="selected?.name" :roles="pilotRoles" :selections="pilotSelections"
        :disabled="!!busy" @assign="assignPilotVariables" />
      <Phase3VariablePicker v-else-if="genericRoles" :key="`generic:${selected?.name ?? ''}:${method?.id}`"
        :columns="columns" :sheet-name="selected?.name" :roles="genericRoles" :selections="genericSelections"
        :disabled="!!busy" @assign="assignGenericVariables" />
      <LineAxesEditor v-if="lineMulti" v-model="lineAxes" :series="lineNames" section="details" />
      <h3 v-if="!useVariablePicker && (spcAnalysis || capabilityAnalysis || fixedEffects)" class="analysis-section">
        {{ fixedEffects ? '数据角色' : '数据与子组' }}
      </h3>
      <div v-if="!useVariablePicker && analysisRoles.length" class="selection-roles"
           :class="{ 'selection-roles-single': singleRoleTrack }" data-field-matrix>
      <label v-for="entry in analysisRoles"
             v-show="!(phaseComparison && entry.role === '横轴标识列')"
             :key="entry.role">{{ entry.role }}
        <select v-model="analysisColumns[entry.index]" :title="columns[analysisColumns[entry.index]]?.name" :disabled="binaryFitIndex !== undefined || singleSampleSummary || varianceSummary || summarizedTSamples[entry.index]">
          <option v-if="entry.index >= method!.columns.length - (method?.optional_columns ?? 0)" :value="-1">无</option>
          <template v-for="(column, i) in columns" :key="i">
            <option v-if="(!binaryMethod || binaryResponses.includes(column.name))
                         && (!usesDesignResponse || designResponses.includes(column.name))" :value="i"
                    :disabled="fixedEffects && fixedPredictors.includes(i)">{{ column.name }}</option>
          </template>
        </select>
      </label>
      </div>
      <ScatterTrends v-if="method?.id === 'scatter'" v-model="scatterFits" :request="scatterRequest"
                     :disabled="!!busy || !validColumns" />
      <div v-if="method?.id === 'two_sample_t'" class="paired-fields sample-inputs">
        <section v-for="(source, index) in tSampleSources" :key="index" :aria-labelledby="`t-sample-heading-${index}`">
          <h3 :id="`t-sample-heading-${index}`" class="analysis-section">样本 {{ index + 1 }}</h3>
          <label>数据来源
            <select v-model="tSampleSources[index]">
              <option value="column">工作表列</option><option value="summary">汇总统计量</option>
            </select>
          </label>
          <label v-if="source === 'column'">样本 {{ index + 1 }} 数据列
            <select v-model="analysisColumns[index]">
              <option :value="-1" disabled>请选择</option>
              <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
            </select>
          </label>
          <template v-else>
            <label>样本 {{ index + 1 }} 数量
              <input v-model.number="parameters[`n${index + 1}`]" type="number" min="2" step="1" required>
            </label>
            <label>样本 {{ index + 1 }} 均值
              <input v-model.number="parameters[`u${index + 1}`]" type="number" step="any" required>
            </label>
            <label>样本 {{ index + 1 }} 标准差
              <input v-model.number="parameters[`s${index + 1}`]" type="number" min="0" step="any" required>
            </label>
          </template>
        </section>
      </div>
      <label v-if="phaseChart && analysisPilot !== 'imr'" class="checkbox">
        <input v-model="phaseSettings.enabled" type="checkbox">启用阶段对比
      </label>
      <fieldset v-if="phaseComparison && analysisPilot !== 'imr'">
        <legend>阶段划分与控制限</legend>
        <label>阶段划分
          <select v-model="phaseSettings.split" @change="phaseSettings.column = -1">
            <option value="stage">阶段标识列</option><option value="time">时间分界点</option>
          </select>
        </label>
        <label>{{ phaseSettings.split === 'stage' ? '阶段标识列' : '时间列' }}
          <select v-model="phaseSettings.column" required>
            <option :value="-1" disabled>请选择</option>
            <option v-for="(column, i) in columns" :key="i" :value="i"
                    :disabled="selectedAnalysisColumns.includes(i)">{{ column.name }}</option>
          </select>
        </label>
        <label v-if="phaseSettings.split === 'time'">分界时间
          <input v-model="phaseSettings.cutoff" required>
        </label>
        <label>控制限模式
          <select v-model="phaseSettings.limitMode">
            <option value="independent">各阶段独立控制限</option><option value="baseline">改善前固定基线</option>
          </select>
        </label>
        <label>显著性水平 <input v-model.number="phaseSettings.alpha" type="number" step="any" required></label>
      </fieldset>
      <template v-if="method?.id === 'discriminant_prediction'">
        <label>待预测工作表
          <select :value="discriminantTarget" :disabled="!!busy" @change="changeDiscriminantTarget">
            <option v-for="sheet in datasets" :key="sheet.name" :value="sheet.name">{{ sheet.name }}</option>
          </select>
        </label>
        <label v-for="(predictor, index) in discriminantPredictors" :key="predictor">{{ predictor }}
          <select v-model="analysisColumns[index]" :disabled="!!busy">
            <option :value="-1" disabled>请选择对应列</option>
            <template v-for="(column, i) in discriminantTargetColumns" :key="i">
              <option v-if="realNumericColumn(column)" :value="i">{{ column.name }}</option>
            </template>
          </select>
        </label>
      </template>
      <fieldset v-if="fixedEffects" class="analysis-wide">
        <legend>交互项</legend>
        <p>从已选因子与协变量中组合交互项；没有需要时保持为空。</p>
        <div v-for="(_, index) in fixedInteractions" :key="index">
          <label>交互项 {{ index + 1 }}
            <select v-model="fixedInteractions[index]" multiple size="4">
              <option v-for="column in fixedPredictors" :key="column" :value="column">
                {{ columns[column].name }}
              </option>
            </select>
          </label>
          <button type="button" @click="fixedInteractions.splice(index, 1)">移除交互项</button>
        </div>
        <button type="button" :disabled="fixedPredictors.length < 2" @click="fixedInteractions.push([])">添加交互项</button>
      </fieldset>
      <label v-else-if="method?.id === 'doe_variability' && !genericRoles">响应列
        <select v-if="parameters.mode === '独立运行单响应'" v-model="analysisMultiple[0]">
          <option :value="-1">请选择</option>
          <template v-for="(column, i) in columns" :key="i">
            <option v-if="designResponses.includes(column.name)" :value="i">{{ column.name }}</option>
          </template>
        </select>
        <select v-else v-model="analysisMultiple" multiple size="3">
          <template v-for="(column, i) in columns" :key="i">
            <option v-if="designResponses.includes(column.name)" :value="i">{{ column.name }}</option>
          </template>
        </select>
      </label>
      <label v-else-if="!useVariablePicker && method?.multiple_columns">{{ method.id === 'correspondence'
        ? (frequencyCorrespondence ? '频数列' : '分类变量') : method.columns.at(-1) }}
        <select v-model="analysisMultiple" multiple size="4">
          <template v-for="(column, i) in columns" :key="i">
            <option v-if="method.id === 'time_trend' ? trendNumericColumns.includes(i)
                          : !(clustering || frequencyCorrespondence || method.id === 'factor_analysis' || method.id === 'discriminant_analysis')
                            || realNumericColumn(column)" :value="i"
                    :disabled="method.id === 'discriminant_analysis' && analysisColumns[0] === i
                      || frequencyCorrespondence && parameters.row_label === i">{{ column.name }}</option>
          </template>
        </select>
      </label>
      <div v-if="spcAnalysis && method?.parameters.some(field => ['size', 'label_column'].includes(field.id))" class="paired-fields">
        <label v-if="method?.parameters.some(field => field.id === 'size')">
          {{ method.parameters.find(field => field.id === 'size')?.label }}
          <input v-model.number="parameters.size" type="number" step="1" required>
        </label>
        <label v-if="method?.parameters.some(field => field.id === 'label_column')">横轴标识列
          <select v-model="parameters.label_column">
            <option :value="null">子组序号</option>
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
      </div>
      <template v-if="phaseComparison && analysisPilot === 'imr'">
        <h3 class="analysis-section">阶段比较控制限</h3>
        <div class="paired-fields">
          <label>控制限模式
            <select v-model="phaseSettings.limitMode">
              <option value="independent">各阶段独立控制限</option><option value="baseline">改善前固定基线</option>
            </select>
          </label>
          <label v-if="phaseSettings.split === 'time'">分界时间
            <input v-model="phaseSettings.cutoff" required>
          </label>
        </div>
        <details class="analysis-parameter-group">
          <summary class="analysis-section">检验选项</summary>
          <div class="paired-fields">
            <label>显著性水平 <input v-model.number="phaseSettings.alpha" type="number" step="any" required></label>
          </div>
        </details>
      </template>
      <component v-for="section in analysisGroups" :is="section.collapsible ? 'details' : 'div'"
                 :key="`${method?.id}:${section.title}`" class="analysis-parameter-group"
                 :data-analysis-section="section.title || undefined"
                 :open="section.collapsible && section.title === '预测数据' && !!parameters.prediction_dataset">
        <summary v-if="section.collapsible" class="analysis-section-head">
          <span class="analysis-section">
            {{ section.title }}<span v-if="analysisGroupSummary(section.title)" class="analysis-summary">
              {{ analysisGroupSummary(section.title) }}
            </span>
          </span>
          <label v-if="multiChartChoices.length && (section.title === '图形' || section.title === '诊断与图形')"
                 class="checkbox analysis-section-toggle" @click.stop>
            <input v-model="chartBatch.enabled" type="checkbox" data-multi-chart-toggle @click.stop>一次保存多张图
          </label>
        </summary>
        <div v-else class="analysis-section-head">
          <h3 v-if="section.title" class="analysis-section">{{ section.title }}</h3>
          <label v-if="section.title && multiChartChoices.length && (section.title === '图形' || section.title === '诊断与图形')"
                 class="checkbox analysis-section-toggle">
            <input v-model="chartBatch.enabled" type="checkbox" data-multi-chart-toggle>一次保存多张图
          </label>
        </div>
        <p v-if="section.title === '分箱' && method?.id.startsWith('histogram')"
           id="histogram-bin-hint" class="analysis-field-hint">同时指定组数和组距时按组距分箱；填写的组数仍须为正整数。</p>
        <div :class="analysisPilot === 'pca' && section.title === '模型' ? 'analysis-grid-three' : 'analysis-grid'"
             data-field-matrix>
        <template v-if="analysisPilot === 'pca' && section.title === '模型'">
          <label>保留成分
            <select v-model="pcaRetention">
              <option value="auto">按累计解释方差</option><option value="count">指定主成分数</option>
            </select>
          </label>
          <label>保留目标
            <input v-if="pcaRetention === 'auto'" type="number" step="any" required :value="parameters.variance ?? ''"
                   aria-label="累计解释方差目标" title="累计解释方差目标，例如 0.8"
                   @input="parameters.variance = ($event.target as HTMLInputElement).value === '' ? null : ($event.target as HTMLInputElement).valueAsNumber">
            <input v-else type="number" min="1" step="1" required :value="parameters.n_components ?? ''"
                   aria-label="主成分数" title="要保留的主成分数"
                   @input="parameters.n_components = ($event.target as HTMLInputElement).value === '' ? null : ($event.target as HTMLInputElement).valueAsNumber">
          </label>
        </template>
        <label v-if="method?.id === 'regression_ols' && section.title === '模型项'" class="analysis-wide">模型项方式
          <select v-model="olsModelSpec">
            <option value="automatic">按变量与拟合设置</option><option value="explicit">显式模型项（JSON）</option>
          </select>
        </label>
        <component v-for="row in section.rows" :is="row.kind === 'legacy' ? FieldFragment : 'div'"
                   :key="row.fields[0].id" :class="['analysis-form-row', `analysis-form-row-${row.kind}`]"
                   :role="row.checkLabel ? 'group' : undefined" :aria-label="row.checkLabel"
                   :data-analysis-row="row.kind" :data-wide-reason="row.wideReason">
        <template v-for="field in row.fields" :key="field.id">
        <label v-if="method?.id === 'time_trend' && field.id === 'time_column'">时间列
          <select v-model="parameters.time_column" required>
            <option :value="null" disabled>请选择</option>
            <option v-for="column in columns" :key="column.name" :value="column.name">{{ column.name }}</option>
          </select>
        </label>
        <fieldset v-else-if="method?.id === 'time_trend' && field.id === 'assignments' && trendAxisCount > 1">
          <legend>纵轴分配</legend>
          <label v-for="index in selectedAnalysisColumns" :key="index">{{ columns[index].name }}
            <select :value="trendAxis(index)" @change="trendAxes[index] = Number(($event.target as HTMLSelectElement).value)">
              <option v-for="axis in trendAxisCount" :key="axis" :value="axis">Y{{ axis }}</option>
            </select>
          </label>
        </fieldset>
        <template v-else-if="method?.id === 'time_trend' && field.id === 'assignments'"></template>
        <template v-else-if="method?.id === 'time_trend' && field.id === 'ylabels'">
          <label v-for="axis in usedTrendAxes" :key="axis">Y{{ axis }} 轴标题
            <input v-model="trendAxisTitles[axis]">
          </label>
        </template>
        <template v-else-if="regressionModel && (field.id === 'categorical' || (method?.id === 'regression_pls' && field.id === 'responses'))"></template>
        <div v-else-if="(method?.id === 'doe_binary_prediction' || method?.id === 'doe_continuous_rsm_prediction'
                   || method?.id === 'doe_taguchi_prediction' || method?.id === 'doe_mixture_prediction' || method?.id === 'doe_mixture_optimization'
                   || method?.id === 'doe_mixture_plot') && field.id === 'settings'" class="paired-fields">
          <label v-for="factor in predictionFactors" :key="factor.id">
            {{ factor.name }} ({{ factor.id }}){{ factor.unit ? ` · ${factor.unit}` : '' }}
            <select v-if="factor.levels.length" v-model="predictionSettings[factor.id]">
              <option v-for="level in factor.levels" :key="level" :value="level">{{ level }}</option>
            </select>
            <input v-else v-model.number="predictionSettings[factor.id]" type="number" step="any"
                   :min="factor.low ?? undefined" :max="factor.high ?? undefined" required>
          </label>
        </div>
        <label v-else-if="method?.id === 'doe_mixture_plot' && ['component', 'axis_first', 'axis_second'].includes(field.id)">
          {{ field.label }}
          <select v-model="parameters[field.id]">
            <option v-for="factor in designFactors" :key="factor.id" :value="factor.id">{{ factor.name }}</option>
          </select>
        </label>
        <fieldset v-else-if="method?.id === 'doe_mixture_plot' && field.id === 'limits'">
          <legend>响应上下限</legend>
          <div v-for="(objective, name) in responseObjectives" :key="name" class="paired-fields">
            <strong>{{ name }}</strong>
            <label>下限 <input v-model.number="objective.low" type="number" step="any" required></label>
            <label>上限 <input v-model.number="objective.high" type="number" step="any" required></label>
          </div>
        </fieldset>
        <fieldset v-else-if="overlayMethod && field.id === 'ranges'">
          <legend>响应可接受范围</legend>
          <div v-for="(range, name) in overlayLimits" :key="name" class="paired-fields">
            <label class="checkbox"><input v-model="range.enabled" type="checkbox">{{ name }}</label>
            <label>下限 <input v-model.number="range.low" type="number" step="any" :disabled="!range.enabled" required></label>
            <label>上限 <input v-model.number="range.high" type="number" step="any" :disabled="!range.enabled" required></label>
          </div>
        </fieldset>
        <template v-else-if="overlayMethod && field.id === 'categories'"></template>
        <div v-else-if="(continuousSurface || overlayMethod) && field.id === 'fixed'" class="paired-fields">
          <label v-for="factor in surfaceFixedFactors" :key="factor.id">
            {{ factor.name }} ({{ factor.id }}){{ factor.levels.length ? '' : ' 编码值' }}
            <select v-if="factor.levels.length" v-model="predictionSettings[factor.id]">
              <option v-for="level in factor.levels" :key="level" :value="level">{{ level }}</option>
            </select>
            <input v-else v-model.number="predictionSettings[factor.id]" type="number" step="any"
                   :min="overlayMethod ? -1 : undefined" :max="overlayMethod ? 1 : undefined" required>
          </label>
        </div>
        <div v-else-if="(method?.id === 'doe_continuous_rsm_optimization' || method?.id === 'doe_mixture_optimization')
                        && field.id === 'objectives'">
          <div v-for="(objective, name) in responseObjectives" :key="name" class="optimization-factor">
            <label class="objective-enable checkbox"><input v-model="objective.enabled" type="checkbox">{{ name }}</label>
            <template v-if="objective.enabled">
              <label>目标
                <select v-model="objective.mode">
                  <option value="maximize">最大化</option><option value="minimize">最小化</option><option value="target">目标值</option>
                </select>
              </label>
              <label>低阈值 <input v-model.number="objective.low" type="number" step="any" required></label>
              <label>高阈值 <input v-model.number="objective.high" type="number" step="any" required></label>
              <label v-if="objective.mode === 'target'">目标值 <input v-model.number="objective.target" type="number" step="any" required></label>
              <label v-if="method?.id === 'doe_continuous_rsm_optimization' && objective.mode !== 'minimize'">低侧指数 <input v-model.number="objective.power_low" type="number" step="any" required></label>
              <label v-if="method?.id === 'doe_continuous_rsm_optimization' && objective.mode !== 'maximize'">高侧指数 <input v-model.number="objective.power_high" type="number" step="any" required></label>
              <label>权重 <input v-model.number="objective.weight" type="number" step="any" required></label>
            </template>
          </div>
        </div>
        <div v-else-if="(method?.id === 'doe_binary_optimization' || method?.id === 'doe_continuous_rsm_optimization')
                        && field.id === 'constraints'">
          <template v-for="factor in predictionFactors" :key="factor.id">
            <label v-if="factor.levels.length">
              {{ factor.name }} ({{ factor.id }})
              <select v-if="method?.id === 'doe_continuous_rsm_optimization'" v-model="predictionSettings[factor.id]">
                <option v-for="level in factor.levels" :key="level" :value="level">{{ level }}</option>
              </select>
              <select v-else v-model="optimizationCategories[factor.id]" multiple :size="Math.min(5, factor.levels.length)" required>
                <option v-for="level in factor.levels" :key="level" :value="level">{{ level }}</option>
              </select>
            </label>
            <div v-else class="optimization-factor">
              <strong>{{ factor.name }} ({{ factor.id }}){{ factor.unit ? ` · ${factor.unit}` : '' }}</strong>
              <label>下限 <input v-model.number="optimizationBounds[factor.id][0]" type="number" step="any" required></label>
              <label>上限 <input v-model.number="optimizationBounds[factor.id][1]" type="number" step="any" required></label>
              <label v-if="method?.id === 'doe_binary_optimization'">起点 <input v-model.number="optimizationStart[factor.id]" type="number" step="any" :placeholder="String(factor.default)"></label>
            </div>
          </template>
        </div>
        <label v-else-if="method?.id === 'doe_continuous_rsm_optimization' && field.id === 'plot_response'">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option value="">自动</option>
            <template v-for="(objective, name) in responseObjectives" :key="name">
              <option v-if="objective.enabled" :value="name">{{ name }}</option>
            </template>
          </select>
        </label>
        <label v-else-if="advancedSpc && field.id === 'baseline'">历史基线
          <select v-model="parameters.baseline">
            <option :value="null">当前工作表</option>
            <option v-for="sheet in datasets.filter(sheet => sheet.name !== selected?.name)" :key="sheet.name" :value="sheet.name">{{ sheet.name }}</option>
          </select>
        </label>
        <fieldset v-else-if="method?.id === 'spc_nelson' && field.id === 'rules'">
          <legend>Nelson 判异规则</legend>
          <label v-for="(rule, index) in nelsonRuleLabels" :key="rule" class="checkbox">
            <input v-model="selectedNelsonRules" type="checkbox" :value="index + 1">{{ rule }}
          </label>
        </fieldset>
        <label v-else-if="['doe_continuous_rsm_prediction', 'doe_mixture_prediction', 'doe_mixture_optimization',
                            'doe_taguchi_best', 'doe_taguchi_prediction'].includes(method?.id ?? '')
                          && field.id === 'confidence'">置信水平
          <select v-model="parameters.confidence">
            <option v-for="level in [0.9, 0.95, 0.99]" :key="level" :value="level">{{ Math.round(level * 100) }}%</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'spc_t2' && field.id === 'confidence'">{{ field.label }}
          <select v-model="parameters.confidence"><option :value=".95">95%</option><option :value=".99">99%</option></select>
        </label>
        <label v-else-if="method?.id.startsWith('spc_') && method.id.endsWith('_wide') && field.id === 'label_column'">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option :value="null">子组序号</option>
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'correspondence' && field.id === 'row_label'">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option :value="null">行索引</option>
            <option v-for="(column, index) in columns" :key="index" :value="index"
                    :disabled="selectedAnalysisColumns.includes(index)">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'kmeans' && (field.id === 'x' || field.id === 'y')">{{ field.label }}
          <select v-model="kmeansAxes[field.id === 'x' ? 0 : 1]">
            <option v-for="column in selectedAnalysisColumns" :key="column" :value="column">
              {{ columns[column]?.name }}
            </option>
          </select>
        </label>
        <label v-else-if="method?.id === 'regression_nominal' && field.id === 'reference'">参考类别
          <select v-model="regressionReference" required>
            <option :value="null" disabled>请选择</option>
            <option v-for="(level, index) in regressionLevels" :key="index" :value="index">{{ level }}</option>
          </select>
          <span v-if="regressionLevelError" role="alert">{{ regressionLevelError }}</span>
        </label>
        <fieldset v-else-if="method?.id === 'regression_ordinal' && field.id === 'order'">
          <legend>类别顺序（低到高）</legend>
          <p v-if="regressionLevelError" role="alert">{{ regressionLevelError }}</p>
          <label v-for="(_, rank) in regressionLevelOrder" :key="rank">第 {{ rank + 1 }} 级
            <select v-model="regressionLevelOrder[rank]" required>
              <option :value="null" disabled>请选择</option>
              <option v-for="(level, index) in regressionLevels" :key="index" :value="index"
                      :disabled="regressionLevelOrder.some((choice, position) => position !== rank && choice === index)">
                {{ level }}
              </option>
            </select>
          </label>
        </fieldset>
        <label v-else-if="field.id === 'prediction_dataset'">{{ field.label }}
          <select v-model="parameters[field.id]" @change="method?.id === 'regression_wls' && (parameters.prediction_weight = null)">
            <option :value="null">不预测</option>
            <option v-for="sheet in datasets" :key="sheet.name" :value="sheet.name">{{ sheet.name }}</option>
          </select>
        </label>
        <template v-else-if="method?.id === 'regression_wls' && field.id === 'prediction_weight'">
          <label v-if="parameters.prediction_dataset">预测权重列
            <select v-model="parameters[field.id]">
              <option :value="null">仅点预测与均值区间</option>
              <option v-for="column in fitPredictionColumns" :key="column.name" :value="column.name">{{ column.name }}</option>
            </select>
          </label>
        </template>
        <label v-else-if="method?.id === 'regression_wls' && field.id === 'weight'">{{ field.label }}
          <select v-model="parameters[field.id]" required>
            <option :value="null" disabled>请选择</option>
            <option v-for="column in columns" :key="column.name" :value="column.name">{{ column.name }}</option>
          </select>
        </label>
        <template v-else-if="method?.id === 'regression_nonlinear' && field.id === 'formula'">
          <label>曲线预置
            <select :value="Object.hasOwn(nonlinearPresets, String(parameters.formula)) ? parameters.formula : ''"
                    @change="(event) => {
                      const formula = (event.target as HTMLSelectElement).value
                      if (formula) {
                        parameters.formula = formula
                        parameters.initial = nonlinearPresets[formula]
                      }
                    }">
              <option value="">自定义</option>
              <option v-for="(_, formula) in nonlinearPresets" :key="formula" :value="formula">{{ formula }}</option>
            </select>
          </label>
          <label>{{ field.label }} <input v-model="parameters.formula" required></label>
        </template>
        <label v-else-if="method?.id === 'doe_variability' && field.id === 'mode'">{{ field.label }}
          <select v-model="parameters.mode"
                  @change="analysisMultiple = parameters.mode === '独立运行单响应'
                    ? [analysisMultiple[0] ?? -1] : selectedAnalysisColumns">
            <option v-for="choice in field.choices" :key="choice" :value="choice">{{ choiceLabels[choice] ?? choice }}</option>
          </select>
        </label>
        <label v-else-if="hasHistogramDensity && field.id === 'kde'" :class="section.placement[field.id]">核密度曲线
          <select v-model="histogramDensity" data-histogram-density>
            <option value="off">不显示</option>
            <option value="overlay">叠加曲线</option>
            <option value="only">仅曲线</option>
          </select>
        </label>
        <template v-else-if="hasHistogramDensity && field.id === 'kde_only'"></template>
        <label v-else-if="field.type === 'boolean'" class="checkbox" :class="section.placement[field.id]">
          <input v-model="parameters[field.id]" type="checkbox">{{ field.label }}
        </label>
        <template v-else-if="field.id === 'chart' && multiChartChoices.length">
          <label v-if="!multiChartActive">{{ field.label }}
            <select v-model="parameters.chart">
              <option v-for="chart in field.choices" :key="chart" :value="chart">{{ figureLabels[chart] ?? chart }}</option>
            </select>
          </label>
          <fieldset v-else class="analysis-wide" data-multi-chart-options>
            <legend>保存的图形</legend>
            <p class="analysis-summary">请选择至少两种。按勾选顺序保存，第一张也是当前图。</p>
            <div class="chart-kind-grid">
              <label v-for="chart in multiChartChoices" :key="chart" class="checkbox">
                <input v-model="chartBatch.kinds" type="checkbox" :value="chart" :data-multi-kind="chart">
                {{ figureLabels[chart] ?? chart }}
              </label>
            </div>
          </fieldset>
        </template>
        <label v-else-if="field.type === 'select'" :class="section.placement[field.id] ?? parameterColumn(field.id)">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option v-for="choice in field.choices" :key="choice" :value="choice"
                    :disabled="method?.id === 'doe_mixture_plot' && field.id === 'kind'
                      && designFactors.length < 3 && choice !== 'Trace'
                      || method?.id === 'cluster_observations' && field.id === 'method'
                      && choice === 'ward' && parameters.metric === 'cityblock'
                      || method?.id === 'doe_taguchi_best' && field.id === 'metric'
                      && ((choice === 'robust_then_target' && taguchiKind !== 'static')
                          || (choice === 'slope' && taguchiKind !== 'dynamic'))">
              {{ advancedSpc ? spcChoiceLabels[choice] ?? choice
                : advancedTimeSeries ? timeSeriesLabels[choice] ?? optimizationLabels[choice] ?? choice
                : clustering ? clusterLabels[choice] ?? choice
                : method?.id === 'factor_analysis' && field.id === 'method' ? (choice === 'pa' ? '主轴因子法' : '最大似然因子法')
                : method?.id === 'factor_analysis' && field.id === 'rotation' && choice === 'none' ? '不旋转'
                : field.id === 'selection_method' ? selectionLabels[choice] ?? choice
                : method?.id === 'doe_taguchi_best' && field.id === 'metric'
                  ? ({ sn_maximum: '最大 S/N', robust_then_target: '先稳健后目标', mean: '目标均值', sd: '最小 SD', slope: '目标斜率' }[choice] ?? choice)
                : field.id === 'side' ? predictionSides[choice] ?? choice
                : distributionPlot && choice === 'frequency' ? '频数 / 组距'
                : choiceLabels[choice] ?? optimizationLabels[choice] ?? choice }}
            </option>
          </select>
        </label>
        <label v-else-if="method && factorPlotFamilies[method.id]
                           && (field.id === 'main_factor' || field.id === 'interaction_factor')"
               v-show="field.id === 'main_factor' || parameters.interaction_plot !== false">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option v-if="!continuousSurface && !overlayMethod" value="">自动</option>
            <option v-for="factor in rsmOptimization ? freeOptimizationFactors : designFactors" :key="factor.id" :value="factor.id">
              {{ factor.name }} ({{ factor.id }})
            </option>
          </select>
        </label>
        <fieldset v-else-if="method?.id === 'doe_taguchi_noise_model' && field.id === 'interactions'">
          <legend>控制×噪声项</legend>
          <label v-for="[control, noise] in taguchiInteractions" :key="control + ':' + noise" class="checkbox">
            <input v-model="selectedTaguchiInteractions" type="checkbox" :value="control + ':' + noise">
            {{ control }} × {{ noise }}
          </label>
        </fieldset>
        <fieldset v-else-if="proportionFit && field.id === 'probabilities'">
          <legend>假设概率</legend>
          <p v-if="probabilityError" role="alert">{{ probabilityError }}</p>
          <label v-for="(level, index) in probabilityLevels" :key="index">
            {{ level.label }}（频数 {{ level.count }}）
            <input v-model.number="level.value" type="number" step="any" min="0" required>
          </label>
        </fieldset>
        <label v-else-if="factorialAnalysis && field.id === 'ss_type'">{{ field.label }}
          <select v-model="parameters.ss_type" :disabled="factorialSumsOfSquares.length === 1">
            <option v-for="kind in factorialSumsOfSquares" :key="kind" :value="kind">Type {{ kind }}</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'doe_binary' && field.id === 'order'">{{ field.label }}
          <select v-model="parameters.order">
            <option :value="1">1</option><option :value="2">2</option>
          </select>
        </label>
        <label v-else-if="factorialAnalysis && field.id === 'order'">{{ field.label }}
          <select v-model="parameters.order">
            <option v-for="(_, index) in designFactors" :key="index" :value="index + 1">{{ index + 1 }}</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'attribute_agreement' &&
                          ['trial_column', 'standard_column'].includes(field.id)">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option :value="null">不指定</option>
            <option v-for="(column, index) in columns" :key="index" :value="index"
                    :disabled="selectedAnalysisColumns.includes(index) ||
                      parameters[field.id === 'trial_column' ? 'standard_column' : 'trial_column'] === index">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="
                          ['six_sigma_metrics', 'proportion_1', 'proportion_2', 'chi_square_contingency_summary'].includes(method?.id ?? '') && field.id.endsWith('_column')">{{ field.label }}
          <select v-model="parameters[field.id]"
                  :disabled="proportionGroups.some(group => field.id === `proportion_${group}_column` && hasProportionSummary(group))
                    || (method?.id === 'six_sigma_metrics' && !!String(parameters[`total_${field.id.split('_')[1]}`] ?? '').trim())">
            <option :value="null">不指定</option>
            <option v-for="(column, index) in columns" :key="index" :value="index"
                    :disabled="selectedAnalysisColumns.includes(index)">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="['causes', 'stages', 'probabilities'].includes(field.id)">{{ field.label }}
          <textarea :value="String(parameters[field.id] ?? '')" rows="5"
                    @input="parameters[field.id] = ($event.target as HTMLTextAreaElement).value"></textarea>
          <button v-if="field.id === 'causes'" type="button" :disabled="!!busy || !canImportCauses"
                  @click="importCauses">从所选列导入并编辑</button>
        </label>
        <label v-else-if="field.type === 'text'" :class="[section.placement[field.id], {
          'analysis-wide': ['terms', 'formula', 'initial'].includes(field.id) && regressionModel,
        }]">{{ field.label }}
          <input v-model="parameters[field.id]" type="text"
                 :disabled="method?.id === 'six_sigma_metrics' && field.id.startsWith('total_')
                   && parameters[`count_${field.id.slice(6)}_column`] != null"
                 :required="field.required ?? (field.default !== null && field.default !== '')">
        </label>
        <label v-else :class="section.placement[field.id] ?? parameterColumn(field.id)">
          {{ section.title === '分箱' ? field.label.replace('（空白自动）', '') : field.label }}
          <input type="number" step="any" :placeholder="section.title === '分箱' && field.default === null ? '留空自动' : undefined"
          :aria-describedby="section.title === '分箱' ? 'histogram-bin-hint' : undefined"
          :required="field.required ?? field.default !== null" :value="parameters[field.id] ?? ''"
          @input="parameters[field.id] = ($event.target as HTMLInputElement).value === '' ? null : ($event.target as HTMLInputElement).valueAsNumber">
        </label>
        </template>
        </component>
        </div>
      </component>
      <DistributionOptions v-if="distributionPlot" :key="method!.id" :method="method!.id" :initial="parameters"
        :disabled="!!busy || !validColumns"
        :request="() => ({ mode: 'menu', method: method!.id, name: selected!.name, columns: selectedAnalysisColumns })"
        @apply="options => { parameters = options }" />
      <p v-else-if="method?.id === 'histogram_xy'" class="analysis-field-hint">二维直方图为静态图，不提供单变量拟合、规格线或后续改参。</p>
      <LineGuides v-if="method?.id === 'line' || method?.id === 'line_wide' || method?.id === 'time_trend'" v-model="guideDraft"
        :axis-ids="lineGuideAxes" :request="guideRequest" :disabled="!!busy || !validColumns" />
      <div class="dialog-actions">
        <template v-if="method?.id === 'pca'">
          <button type="button" :disabled="!!busy" @click="loadPcaModel">加载模型…</button>
          <button type="button" :disabled="!!busy || !pcaModelAvailable" @click="savePcaModel">保存模型</button>
        </template>
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="!validColumns || !!busy">运行</button>
      </div>
    </form>
  </dialog>

  <dialog ref="csv" class="worksheet-tools csv-import" aria-labelledby="csv-dialog-title">
    <form @submit.prevent="finishCsv">
      <h2 id="csv-dialog-title">{{ csvOptions.advanced ? '高级文本导入' : 'CSV 导入' }}</h2>
      <h3 v-if="csvOptions.advanced" class="analysis-section">文本解析</h3>
      <div class="csv-fields">
      <label>编码<select v-model="csvOptions.encoding">
        <option>utf-8-sig</option><option>utf-16</option><option>gb18030</option><option>cp1252</option>
        <option value="custom">自定义…</option>
      </select></label>
      <label>分隔符<select v-model="csvOptions.delimiter">
        <option value=",">逗号</option><option value=";">分号</option>
        <option :value="'\t'">制表符</option><option value="|">竖线</option>
        <option value="custom">自定义…</option>
      </select></label>
      <label v-if="csvOptions.encoding === 'custom'">自定义编码
        <input v-model="csvCustomEncoding" placeholder="例如 cp936" required></label>
      <label v-if="csvOptions.delimiter === 'custom'">自定义分隔符
        <input v-model="csvCustomDelimiter" maxlength="1" required></label>
      <template v-if="csvOptions.advanced">
        <label>注释符<input v-model="csvOptions.comment" maxlength="1"></label>
        <div class="csv-checks wide">
          <label class="checkbox"><input v-model="csvOptions.skipinitialspace" type="checkbox">跳过前导空格</label>
          <label class="checkbox"><input v-model="csvOptions.skip_blank_lines" type="checkbox">跳过空行</label>
        </div>
      </template>
      <label v-if="!csvOptions.advanced">首行<select v-model="csvOptions.header">
        <option :value="null" disabled>请选择</option>
        <option :value="true">用作表头</option><option :value="false">用作数据</option>
      </select></label>
      </div>
      <template v-if="csvOptions.advanced">
        <h3 class="analysis-section">列名与行范围</h3>
        <div class="csv-fields">
          <label>表头<select v-model="csvOptions.header">
            <option :value="0">第 1 行</option><option :value="1">第 2 行</option>
            <option :value="2">第 3 行</option><option :value="3">第 4 行</option>
            <option value="custom">自定义行号</option>
            <option :value="null">无表头</option>
          </select></label>
          <label v-if="csvOptions.header === 'custom'">表头行号
            <input v-model.number="csvHeaderRow" type="number" min="1" required></label>
          <label class="wide">自定义列名<input v-model="csvNames" placeholder="以逗号分隔"></label>
          <label>跳过行数<input v-model.number="csvOptions.skiprows" type="number" min="0"></label>
          <label>读取行数<input v-model.number="csvOptions.rowsperfile" type="number" min="1" placeholder="全部"></label>
        </div>
        <h3 class="analysis-section">数据类型与日期</h3>
        <div class="csv-fields">
          <label>小数符号<select v-model="csvOptions.decimal">
            <option>.</option><option>,</option>
          </select></label>
          <label class="checkbox"><input v-model="csvOptions.numbers_as_string" type="checkbox">数字按文本读取</label>
          <label class="checkbox"><input v-model="csvOptions.parse_dates" type="checkbox">解析日期时间</label>
          <label v-if="csvOptions.parse_dates">日期格式
            <input v-model="csvOptions.date_format" placeholder="infer 或 %Y-%m-%d">
          </label>
        </div>
        <h3 class="analysis-section">预览</h3>
      </template>
      <p v-if="csvError" class="error" role="alert">{{ csvError }}</p>
      <div v-if="csvPreview?.headers.length" class="report-table">
        <table aria-label="CSV 预览">
          <thead><tr><th v-for="(col, i) in csvPreview.headers" :key="i">{{ col }}</th></tr></thead>
          <tbody><tr v-for="(row, i) in csvPreview.rows" :key="i">
            <td v-for="(cell, j) in row" :key="j">{{ cell }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="dialog-actions">
        <button type="button" @click="csv?.close()">取消</button>
        <button class="primary" :disabled="(!csvOptions.advanced && csvOptions.header === null) || !!csvError">导入</button>
      </div>
    </form>
  </dialog>

  <dialog ref="settings" aria-labelledby="settings-dialog-title">
    <form @submit.prevent="savePiConnection">
      <h2 id="settings-dialog-title">首选项</h2>
      <h3 class="analysis-section">工作表显示（即时生效）</h3>
      <div class="paired-fields">
        <label>行高（像素）<input v-model.number="tableRowHeight" type="number" min="18" max="60" required
          @change="tableRowHeight = setTableSetting('minijmp-row-height', tableRowHeight, 18, 60)"></label>
        <label>基础列宽（像素）<input v-model.number="tableCellWidth" type="number" min="60" max="500" required
          @change="tableCellWidth = setTableSetting('minijmp-cell-width', tableCellWidth, 60, 500)"></label>
        <label>小数显示位数<input v-model.number="numberPrecision" type="number" min="0" max="12" required
          @change="numberPrecision = setNumberPrecision(numberPrecision)"></label>
        <label class="checkbox"><input :checked="thousandsSeparator" type="checkbox"
          @change="thousandsSeparator = setThousands(($event.target as HTMLInputElement).checked)">显示千分位</label>
      </div>
      <h3 class="analysis-section">PI 连接</h3>
      <label class="wide">PIReader 配置<span class="field-inline">
        <input :value="configPath" :disabled="!!busy" @input="editPiConfig" @change="applyPiConfig" placeholder="PIReader config.txt">
        <button type="button" :disabled="!!busy" @click="choosePiConfig">选择…</button>
      </span></label>
      <div class="paired-fields">
        <label>PI Server<input :value="piConfigEditable ? piServer : ''" @input="piServer = ($event.target as HTMLInputElement).value" :disabled="!!busy || !piConfigEditable" required></label>
        <label>用户<input :value="piConfigEditable ? piUser : ''" @input="piUser = ($event.target as HTMLInputElement).value" :disabled="!!busy || !piConfigEditable"></label>
        <label>密码<input :value="piConfigEditable ? piPassword : ''" @input="piPassword = ($event.target as HTMLInputElement).value" type="password" autocomplete="off" :disabled="!!busy || !piConfigEditable"
          :placeholder="piConfigEditable && piConfigInfo?.password_set ? '已保存，留空保持不变' : '未设置'"></label>
        <label>取数引擎<select v-model="piSdk" :disabled="!!busy || !piConfigEditable">
          <option value="AF">AF SDK（默认，失败回退 PI SDK）</option>
          <option value="PI">PI SDK</option>
        </select></label>
      </div>
      <p v-if="tagStatus" role="status">{{ tagStatus }}</p>
      <div class="dialog-actions">
        <button type="button" @click="settings?.close()">关闭</button>
        <button class="primary" :disabled="!!busy || !piConfigEditable || !piServer.trim()">保存 PI 连接</button>
      </div>
    </form>
  </dialog>

  <dialog ref="pi" class="pi-import" aria-labelledby="pi-dialog-title" @cancel.prevent="cancelPi">
    <form @submit.prevent="importPi">
      <h2 id="pi-dialog-title">导入 PI 数据</h2>
      <div class="pi-config-row">
        <label>config.txt<input :value="configPath" :disabled="!!busy || piBusy"
          @input="editPiConfig" @change="applyPiConfig" placeholder="PIReader config.txt"></label>
        <button type="button" :disabled="!!busy || piBusy" @click="choosePiConfig">浏览…</button>
      </div>
      <div class="pi-connection">
        <label>PI Server<input :value="piConfigEditable ? piServer : ''" @input="piServer = ($event.target as HTMLInputElement).value" :disabled="!!busy || piBusy || !piConfigEditable" required></label>
        <label>用户<input :value="piConfigEditable ? piUser : ''" @input="piUser = ($event.target as HTMLInputElement).value" :disabled="!!busy || piBusy || !piConfigEditable"></label>
        <label>密码<input :value="piConfigEditable ? piPassword : ''" @input="piPassword = ($event.target as HTMLInputElement).value" type="password" autocomplete="off"
          :disabled="!!busy || piBusy || !piConfigEditable"
          :placeholder="piConfigEditable && piConfigInfo?.password_set ? '已保存，留空保持不变' : '未设置'"></label>
        <label>取数引擎<select v-model="piSdk" :disabled="!!busy || piBusy || !piConfigEditable">
          <option value="AF">AF SDK（默认）</option>
          <option value="PI">PI SDK</option>
        </select></label>
        <button type="button" :disabled="!!busy || piBusy || !piConfigEditable || !piServer.trim()" @click="savePiConnection">保存配置</button>
      </div>
      <div class="pi-search-row">
        <label>Tag 搜索<input v-model="tagMask" placeholder="标签匹配条件" @keydown.enter.prevent="searchPi"></label>
        <button type="button" :disabled="!!busy || piBusy || !piConfigQueryable" @click="searchPi">搜索</button>
      </div>
      <div class="pi-times">
        <label>开始时间<input v-model="start" required></label>
        <label>结束时间<input v-model="end" required></label>
        <label>采样间隔<select v-model="interval">
          <option v-for="choice in ['30s', '1m', '5m', '10m', '30m', '1h']" :key="choice">{{ choice }}</option>
          <option value="custom">自定义</option>
        </select></label>
        <label v-if="interval === 'custom'" class="pi-custom-interval">
          自定义间隔<input v-model="customPiInterval" placeholder="45s" required>
        </label>
      </div>
      <div class="pi-selected-header">
        <span>已查询位号</span>
        <button type="button" :disabled="!!busy" @click="addCheckedTags">添加勾选 Tag</button>
      </div>
      <div class="pi-tags" role="group" aria-label="已查询位号">
        <div class="pi-tag-header"><span>勾选</span><span>Tag</span></div>
        <div class="pi-tag-list">
          <label v-for="tag in foundTags" :key="tag" class="pi-tag">
            <input type="checkbox" :checked="checkedTags.includes(tag)" @change="toggleCheckedTag(tag)">
            <span>{{ tag }}</span>
          </label>
        </div>
      </div>
      <label class="pi-batch">待导入 Tag（每行一个，最多 30 个）
        <textarea v-model="tags" rows="8"></textarea>
      </label>
      <div class="pi-footer">
        <span v-if="tagStatus" class="pi-status" role="status" :title="tagStatus">{{ tagStatus }}</span>
        <div class="dialog-actions">
          <button class="primary" :disabled="!!busy || piBusy || !piConfigQueryable">导入数据</button>
          <button type="button" :disabled="piCommitting" @click="cancelPi">取消</button>
        </div>
      </div>
    </form>
    <div class="dialog-resize" aria-hidden="true"></div>
  </dialog>
  <dialog ref="tableDialog" aria-labelledby="table-dialog-title">
    <form @submit.prevent="applyTableAction">
      <h2 id="table-dialog-title">{{ { filter: '筛选工作表', edit: '编辑单元格', rename: '重命名工作表', 'rename-column': '重命名列', formula: '列公式',
        'insert-rows': '插入行', 'copy-rows': '复制行', 'delete-rows': '删除行', 'append-column': '追加空列' }[tableAction] }}</h2>
      <label v-if="tableAction === 'filter' || (tableAction === 'formula' && !formulaColumn.trim())">列
        <select v-model="tableColumn" @change="tableAction === 'formula' && loadFormulaExpression()">
          <option v-for="(column, i) in columns" :key="i" :value="i">{{ tableAction === 'formula' ? `C${i + 1} · ` : '' }}{{ column.name }}</option>
        </select>
      </label>
      <label v-if="tableAction === 'filter'">比较方式<select v-model="filterOperator">
        <option v-for="op in ['包含文本', '=', '≠', '>', '≥', '<', '≤', '区间', '为空', '非空']" :key="op">{{ op }}</option>
      </select></label>
      <template v-if="tableAction === 'formula'">
        <label>或新建列<input v-model="formulaColumn"></label>
        <label class="checkbox"><input v-model="formulaLink" type="checkbox">关联公式</label>
        <label class="checkbox"><input :checked="formulaAuto" type="checkbox" @change="changeFormulaAuto">自动计算所有公式</label>
        <p v-if="activeFormula" class="formula-status">
          {{ activeFormula.stale ? '当前公式待更新' : activeFormula.error || activeFormula.warning || '当前列已关联公式' }}
        </p>
      </template>
      <template v-if="['insert-rows', 'copy-rows', 'delete-rows'].includes(tableAction)">
        <label>行号<input v-model.number="tableRow" type="number" min="1" required></label>
        <label>行数<input v-model.number="rowCount" type="number" min="1" max="1000" required></label>
      </template>
      <label v-else-if="tableAction === 'append-column'">列名（可空）<input v-model="tableText"></label>
      <label v-else-if="tableAction === 'rename-column'">列名<input v-model="tableText" required></label>
      <FormulaExpression v-if="tableAction === 'formula'" v-model="tableText" :columns="columns" />
      <label v-else-if="['filter', 'edit', 'rename'].includes(tableAction) &&
                    (tableAction !== 'filter' || !['为空', '非空'].includes(filterOperator))">{{ tableAction === 'filter' ? '比较值' : tableAction === 'rename' ? '工作表名称' : `第 ${tableRow + 1} 行 · ${columns[tableColumn]?.name}` }}
        <input v-model="tableText" :required="tableAction !== 'edit'">
      </label>
      <label v-if="tableAction === 'filter' && filterOperator === '区间'">区间上限<input v-model="filterUpper" required></label>
      <div class="dialog-actions">
        <button type="button" @click="tableDialog?.close()">取消</button>
        <button v-if="tableAction === 'formula' && activeFormula" type="button" @click="deleteCurrentFormula">解除当前列公式</button>
        <button class="primary">应用</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.matrix-image { position: relative; width: fit-content; max-width: 100%; }
.matrix-image button { position: absolute; min-width: 0; min-height: 0; margin: 0; padding: 0;
  border: none; border-radius: 0; background: transparent; box-shadow: none; cursor: pointer; }
.matrix-image button:is(:hover, :focus-visible) { outline: 2px solid var(--ui-primary); outline-offset: -2px; }
.support-dialog pre { margin: 0; white-space: pre-wrap; overflow: auto; max-height: 50vh; }
.analysis-parameter-group > .analysis-section { margin: 0 0 var(--ui-row-gap); }
.analysis-parameter-group > summary { cursor: pointer; min-height: 28px; align-content: center; }
.analysis-parameter-group:not([open]) > summary { margin-bottom: 0; }
.analysis-summary { font-weight: 400; margin-inline-start: var(--ui-field-gap); }
.sample-inputs > section { display: grid; gap: var(--ui-row-gap); align-content: start; min-width: 0; }
@media (min-width: 761px) {
  .analysis-grid > .analysis-column-one { grid-column: 1; }
  .analysis-grid > .analysis-column-two { grid-column: 2; }
}
</style>
