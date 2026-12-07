<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch, watchEffect } from 'vue'
import FindReplaceDialog from './FindReplaceDialog.vue'
import QueryDialog from './QueryDialog.vue'
import DataGrid from './DataGrid.vue'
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
import ScatterPlot from './ScatterPlot.vue'
import TrendPlot from './TrendPlot.vue'
import WorksheetCleaning from './WorksheetCleaning.vue'
import WorksheetCalculation from './WorksheetCalculation.vue'
import WorksheetReshape from './WorksheetReshape.vue'
import WorksheetTransform from './WorksheetTransform.vue'
import WorksheetText from './WorksheetText.vue'
import WorksheetTools from './WorksheetTools.vue'
import TimeProcessingDialog from './TimeProcessingDialog.vue'
import { desktop, type Analysis, type Block, type ChartData, type Column, type DisplaySettings,
  type Cell, type CategoricalFactor, type ContinuousFactor, type CsvOptions, type Dataset, type DuplicateRows, type AnalysisOption, type ParameterValue, type GridOperation, type QueryResult, type MixtureComponent, type MixtureOptions,
  type DesignModification, type DesignOperation, type NewSheet, type PredictionFactor, type ResultItem, type RsmDesignFamily, type RsmDesignOptions,
  type SplitPlotFactor, type TaguchiFactor, type TaguchiOptions, type TrendData, type FormulaInfo,
  type PiConfigInfo, type ReportTableFormat } from './bridge'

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
const wrapHeaders = ref(false)
watchEffect(() => {
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
})
const busy = ref('')
const error = ref('')
const notice = ref('')
const connected = ref(false)
const panel = ref<'data' | 'result'>('data')
const findReplace = ref<InstanceType<typeof FindReplaceDialog>>()
const queryDialog = ref<InstanceType<typeof QueryDialog>>()
const queryMark = shallowRef<{ bits: Uint8Array; color: string }>()
watch(revision, () => { queryMark.value = undefined })
const dataGrid = ref<InstanceType<typeof DataGrid>>()
const graphLayouts = ref<InstanceType<typeof GraphLayouts>>()
const pcaExplorer = ref<InstanceType<typeof PcaExplorer>>()
const method = shallowRef<AnalysisOption>()
const analysisColumns = ref<number[]>([])
const analysisMultiple = ref<number[]>([])
const discriminantPredictors = ref<string[]>([])
const parameters = ref<Record<string, ParameterValue>>({})
const taguchiInteractions = ref<[string, string][]>([])
const selectedTaguchiInteractions = ref<string[]>([])
const designFactors = ref<{ id: string; name: string }[]>([])
const binaryDesignType = ref('')
const binaryResponses = ref<string[]>([])
const predictionFactors = ref<PredictionFactor[]>([])
const predictionSettings = ref<Record<string, string | number>>({})
const optimizationBounds = ref<Record<string, (string | number | null)[]>>({})
const optimizationCategories = ref<Record<string, (string | number)[]>>({})
const optimizationStart = ref<Record<string, string | number>>({})
type ResponseObjective = {
  enabled: boolean; mode: string; low: number | ''; high: number | ''; target: number | ''
  power_low: number; power_high: number; weight: number
}
const responseObjectives = ref<Record<string, ResponseObjective>>({})
const factorPlotFamilies: Record<string, string> = {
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
const visibleParameters = computed(() => method.value?.parameters.filter(field => {
  const visibility = field.visible_when
  if (visibility) return visibility.values.includes(String(parameters.value[visibility.parameter]))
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
    if (field.id === 'order') return type === 'two_level_full' || type === 'general_full_factorial'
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
const analysisMenu = computed(() => methods.value.filter(method => method.menu !== 'plot'))
const plotMenu = computed(() => methods.value.filter(method => method.menu === 'plot'))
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
const dialog = ref<HTMLDialogElement>()
const report = shallowRef<Omit<Analysis, 'png' | 'result_index'> & Partial<Pick<Analysis, 'result_index'>>>()
const scatter = shallowRef<ChartData>()
const scatterPlot = ref<InstanceType<typeof ScatterPlot>>()
const scatterRequest = shallowRef<{ name: string; x: number; y: number; group?: number
  parameters: Record<string, ParameterValue> }>()
const trend = shallowRef<TrendData>()
const trendRevision = ref(0)
const trendPlot = ref<InstanceType<typeof TrendPlot>>()
const trendRequest = shallowRef<{ name: string; columns: number[]; parameters: Record<string, ParameterValue> }>()
const resultTitle = ref('')
const resultSource = ref('')
const results = ref<ResultItem[]>([])
const resultIndex = ref<number>()
const taguchiConfirmation = ref<{
  result: number; name: string; column: number; parameters: Record<string, ParameterValue>; snapshot: string
}>()
const resultImage = ref('')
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
const tableAction = ref<'filter' | 'edit' | 'rename' | 'formula' | 'insert-rows' | 'copy-rows' | 'delete-rows' | 'append-column'>('filter')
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
const csvPreview = shallowRef<{ headers: string[]; rows: Cell[][] }>()
const csvError = ref('')
const configPath = ref('')
const piConfigInfo = shallowRef<PiConfigInfo>()
const piServer = ref('')
const piUser = ref('')
const piPassword = ref('')
const tags = ref('')
const start = ref('*-1h')
const end = ref('*')
const interval = ref('1m')
const tagMask = ref('')
const foundTags = ref<string[]>([])
const tagStatus = ref('')
const title = computed(() => selected.value?.name ?? '工作区')
const hasResults = computed(() => Boolean(report.value || scatter.value || trend.value || resultImage.value))
const summarizedTSamples = computed(() => method.value?.id === 'two_sample_t'
  ? [1, 2].map(group => ['n', 'u', 's'].every(key => typeof parameters.value[`${key}${group}`] === 'number'))
  : [])
const selectedAnalysisColumns = computed(() =>
  [...analysisColumns.value.filter((_, index) => !summarizedTSamples.value[index]), ...analysisMultiple.value]
    .filter(index => index >= 0))
const validColumns = computed(() => {
  if (method.value?.id === 'doe_continuous_rsm_optimization' || method.value?.id === 'doe_mixture_optimization') {
    return Object.values(responseObjectives.value).some(objective => objective.enabled)
  }
  const chosen = selectedAnalysisColumns.value
  if (method.value?.id === 'discriminant_prediction') {
    return chosen.length === discriminantPredictors.value.length && new Set(chosen).size === chosen.length
  }
  if (method.value?.id === 'doe_variability' && parameters.value.mode === '独立运行单响应') {
    return chosen.length === 1
  }
  const minimum = method.value?.id === 'two_sample_t'
    ? summarizedTSamples.value.filter(summarized => !summarized).length
    : (method.value?.columns.length ?? 0) - (method.value?.optional_columns ?? 0)
  return chosen.length >= minimum && new Set(chosen).size === chosen.length
})

watch([csvOptions, csvNames], ([options], _, onCleanup) => {
  csvPreview.value = undefined
  csvError.value = ''
  if (!csv.value?.open) return
  let current = true
  const refresh = window.setTimeout(async () => {
    try {
      const names = csvNames.value.split(',').map(name => name.trim()).filter(Boolean)
      const preview = await (await desktop()).csv_preview({
        ...options, header: options.advanced ? options.header : options.header ?? false,
        ...(names.length ? { names } : {}),
      })
      if (current) csvPreview.value = preview
    } catch (reason) {
      if (current) csvError.value = (reason as Error).message
    }
  }, 40)
  onCleanup(() => { current = false; clearTimeout(refresh) })
}, { deep: true })

async function action(label: string, fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = label
  error.value = ''
  notice.value = ''
  try {
    await fn()
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    busy.value = ''
  }
}

async function select(item: Dataset | undefined) {
  const api = await desktop()
  columns.value = item ? await api.schema(item.name) : []
  display.value = item ? await api.display_settings(item.name) : undefined
  selected.value = item
  queryMark.value = undefined
  gridInstance.value++
  panel.value = 'data'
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
  dark.value = !dark.value
  try {
    window.localStorage.setItem('minijmp-theme', dark.value ? 'dark' : 'light')
  } catch {
    // The embedded about:blank page may not expose a storage origin.
  }
}

function toggleHeaderWrap() {
  wrapHeaders.value = !wrapHeaders.value
}

async function replace(items: Dataset[], last = false) {
  datasets.value = items
  await select(last ? items.at(-1) : items[0])
}

function importData() {
  void action('正在检查数据文件…', async () => {
    const api = await desktop()
    const choice = await api.choose_import()
    if (!choice) return
    if (choice.csv) {
      csvOptions.value = choice.csv
      csv.value?.showModal()
      return
    }
    await replace(await api.import_file(null), true)
  })
}

function importAdvancedData() {
  void action('正在检查数据文件…', async () => {
    const api = await desktop()
    const choice = await api.choose_import(true)
    if (!choice) return
    if (!choice.csv) {
      await replace(await api.import_file(null), true)
      return
    }
    csvOptions.value = {
      ...choice.csv, advanced: true,
      header: typeof choice.csv.header === 'boolean' ? (choice.csv.header ? 0 : null) : choice.csv.header,
      decimal: '.', comment: '', skipinitialspace: false, skiprows: 0,
      skip_blank_lines: true, numbers_as_string: false, parse_dates: true,
      date_format: '', rowsperfile: null,
    }
    csvNames.value = ''
    csv.value?.showModal()
  })
}

function finishCsv() {
  if (!csvOptions.value.advanced && csvOptions.value.header === null) return
  csv.value?.close()
  void action('正在导入数据…', async () => {
    const names = csvNames.value.split(',').map(name => name.trim()).filter(Boolean)
    await replace(await (await desktop()).import_file({ ...csvOptions.value, ...(names.length ? { names } : {}) }), true)
  })
}

function openProject() {
  void action('正在打开工程…', async () => {
    const items = await (await desktop()).open_project()
    if (items) {
      await replace(items)
      report.value = scatter.value = undefined
      trend.value = undefined
      resultImage.value = ''
      resultIndex.value = undefined
      results.value = await (await desktop()).result_history()
    }
  })
}

function loadPcaModel() {
  void action('正在加载 PCA 模型…', async () => {
    const model = await (await desktop()).load_pca_model()
    if (model) notice.value = `已加载 PCA 模型 · ${model.n_components} 个主成分`
  })
}

function savePcaModel() {
  void action('正在保存 PCA 模型…', async () => {
    if (await (await desktop()).save_pca_model()) notice.value = 'PCA 模型已保存'
  })
}

function newProject() {
  void action('正在新建工程…', async () => {
    if (!await (await desktop()).new_project()) return
    datasets.value = []
    selected.value = undefined
    columns.value = []
    display.value = undefined
    queryMark.value = undefined
    results.value = []
    report.value = scatter.value = undefined
    trend.value = undefined
    resultImage.value = ''
    resultIndex.value = undefined
    panel.value = 'data'
    gridInstance.value++
    notice.value = '已新建工程'
  })
}

function saveProject(saveAs = false) {
  void action(saveAs ? '正在另存工程…' : '正在保存工程…', async () => {
    if (await (await desktop()).save_project(saveAs)) notice.value = '工程已保存'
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

function openAnalysis(which: string) {
  if (which === 'pca_explore') {
    const name = selected.value!.name
    void action('正在读取 PCA 模型…', async () => {
      const model = await (await desktop()).pca_model_info()
      pcaExplorer.value?.open(name, model)
    })
    return
  }
  const option = which === 'scatter' ? scatterOption : methods.value.find(item => item.id === which)
  if (!selected.value || !option || columns.value.length < option.columns.length - (option.optional_columns ?? 0)) return
  predictionFactors.value = []
  responseObjectives.value = {}
  method.value = option
  const required = option.columns.length - (option.optional_columns ?? 0)
  const fixed = option.multiple_columns ? option.columns.slice(0, -1) : option.columns
  analysisColumns.value = fixed.map((_, i) => i < required || ['t_test', 'two_sample_t'].includes(option.id)
    ? Math.min(i, columns.value.length - 1) : -1)
  analysisMultiple.value = option.multiple_columns ? [fixed.length] : []
  parameters.value = Object.fromEntries(option.parameters.map(field => [field.id, field.default]))
  if (which === 'discriminant_prediction') {
    void action('正在读取判别模型…', async () => {
      const model = await (await desktop()).discriminant_model_info()
      discriminantPredictors.value = model.columns
      analysisColumns.value = model.columns.map(name => columns.value.findIndex(column => column.name === name))
      analysisMultiple.value = []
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
      if (family === 'overlay_contours') {
        parameters.value.main_factor = designFactors.value[0]?.id ?? ''
        parameters.value.interaction_factor = designFactors.value[1]?.id ?? ''
        parameters.value.ranges = JSON.stringify(options.overlay_ranges ?? {})
        parameters.value.fixed = JSON.stringify(options.overlay_fixed ?? {})
        parameters.value.categories = JSON.stringify(options.overlay_categories ?? {})
        analysisColumns.value = []
        analysisMultiple.value = []
      }
      if (family === 'power') {
        parameters.value.main_factor = designFactors.value[0]?.id ?? ''
        dialog.value?.showModal()
        return
      }
      if (family === 'mixture' || family === 'mixture_optimization' || family === 'mixture_plot') {
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        const saved = options.mixture_model
        const response = saved?.response ?? options.responses[0]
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
        taguchiInteractions.value = options.taguchi_interactions ?? []
        selectedTaguchiInteractions.value = []
        predictionFactors.value = options.prediction_factors ?? []
        predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        analysisColumns.value = [columns.value.findIndex(column => column.name === options.responses[0])]
      }
      if (family === 'binary' || family === 'binary_prediction') {
        binaryResponses.value = options.responses
        binaryDesignType.value = options.design_type ?? ''
        if (options.model_order !== undefined) parameters.value.order = options.model_order
        analysisColumns.value = options.responses.slice(0, 2).map(label =>
          columns.value.findIndex(column => column.name === label))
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
        analysisColumns.value[0] = columns.value.findIndex(column => options.responses.includes(column.name))
        if (['continuous_rsm', 'continuous_rsm_prediction', 'continuous_rsm_optimization'].includes(family)) {
          predictionFactors.value = options.prediction_factors ?? []
          predictionSettings.value = Object.fromEntries(predictionFactors.value.map(factor => [factor.id, factor.default]))
        }
        if (family === 'continuous_rsm_optimization') {
          optimizationBounds.value = Object.fromEntries(predictionFactors.value.filter(factor => !factor.levels.length)
            .map(factor => [factor.id, [factor.low, factor.high]]))
          responseObjectives.value = Object.fromEntries(options.responses.map((label, index) => [label, {
            enabled: index === 0, mode: 'maximize', low: '', high: '', target: '', power_low: 1, power_high: 1, weight: 1,
          }]))
        }
      }
      dialog.value?.showModal()
    })
    return
  }
  dialog.value?.showModal()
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

function locatePlotSource(name: string, snapshot: string, row: number) {
  void action('正在定位来源行…', async () => {
    const verified = await (await desktop()).plot_source_row(name, snapshot, row)
    await locateSourceRow(name, verified)
  })
}

function locatePcaSource(name: string, row: number) {
  void action('正在定位来源行…', () => locateSourceRow(name, row))
}

const clusterDialog = ref<HTMLDialogElement>()
const clusterChart = shallowRef<ChartData>()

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
    const name = await (await desktop()).cluster_plot_locate(index, row)
    await locateSourceRow(name, row)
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
    panel.value = 'result'
  })
}

function runAnalysis() {
  const name = selected.value!.name
  const choice = method.value!
  const indices = selectedAnalysisColumns.value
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
  }
  dialog.value?.close()
  const status = choice.id === 'doe_binary_optimization' ? '正在优化二元响应…'
    : choice.id === 'attribute_agreement' ? '正在计算属性一致性…' : '正在计算…'
  void action(status, async () => {
    const api = await desktop()
    if (choice.id === 'scatter') {
      const [x, y, group] = indices
      const request = { name, x, y, group, parameters: { ...parameters.value } }
      scatter.value = await api.scatter(request.name, request.x, request.y, request.group, request.parameters)
      scatterRequest.value = request
      trend.value = undefined
      report.value = undefined
      resultIndex.value = undefined
      resultImage.value = ''
    } else if (choice.id === 'time_trend') {
      const request = { name, columns: indices, parameters: { ...parameters.value } }
      trend.value = await api.time_trend(request.name, request.columns, request.parameters)
      trendRevision.value++
      trendRequest.value = request
      scatter.value = report.value = undefined
      resultIndex.value = undefined
      resultImage.value = ''
    } else {
      const result = await api.analyze(name, choice.id, indices, parameters.value)
      if (!result) {
        notice.value = choice.id === 'doe_binary_optimization' ? '二元响应优化已取消' : '属性一致性分析已取消'
        return
      }
      report.value = result
      taguchiConfirmation.value = result.confirmation_snapshot ? {
        result: result.result_index, name, column: indices[0], parameters: { ...parameters.value },
        snapshot: result.confirmation_snapshot,
      } : undefined
      resultIndex.value = result.result_index
      resultImage.value = result.png ? `data:image/png;base64,${result.png}` : ''
      results.value = await api.result_history()
      scatter.value = undefined
      trend.value = undefined
    }
    resultTitle.value = choice.label
    resultSource.value = name
    panel.value = 'result'
  })
}

const cancelableAnalysis = computed(() => ['正在优化二元响应…', '正在计算属性一致性…'].includes(busy.value))

const canRotate = computed(() => resultIndex.value !== undefined
  && report.value?.result_index === resultIndex.value && report.value?.rotatable)
const canPick = computed(() => resultIndex.value !== undefined
  && report.value?.result_index === resultIndex.value && report.value?.pickable)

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
    await (await desktop()).export_result(index, image)
  })
}

function exportSheetReports() {
  const name = selected.value?.name
  if (!name) return
  void action('正在导出工作表报告…', async () => {
    if (await (await desktop()).export_sheet_reports(name)) notice.value = '工作表报告已导出'
  })
}

function exportProjectGraphs() {
  void action('正在导出工程图形…', async () => {
    if (await (await desktop()).export_project_graphs()) notice.value = '工程图形已导出'
  })
}

function clearGraphs() {
  void action('正在清除已保存图形…', async () => {
    results.value = await (await desktop()).clear_graphs()
    resultIndex.value = undefined
    report.value = scatter.value = trend.value = undefined
    resultImage.value = ''
    notice.value = '已清除工程图形快照，文本报告已保留'
  })
}

function removeResult() {
  const index = resultIndex.value
  if (index === undefined || !window.confirm(`删除“${resultTitle.value}”及其报告和图形？`)) return
  void action('正在删除工程结果…', async () => {
    results.value = await (await desktop()).remove_result(index)
    resultIndex.value = undefined
    report.value = scatter.value = trend.value = undefined
    resultImage.value = ''
    resultTitle.value = resultSource.value = ''
    taguchiConfirmation.value = undefined
    panel.value = 'data'
  })
}

function saveScatter() {
  const png = scatterPlot.value?.snapshot()
  const request = scatterRequest.value
  if (!png || !request) return
  void action('正在保存图形快照…', async () => {
    const api = await desktop()
    resultIndex.value = await api.save_scatter(request.name, request.x, request.y, png,
      request.group, request.parameters)
    results.value = await api.result_history()
    scatter.value = undefined
    resultImage.value = `data:image/png;base64,${png}`
  })
}

function saveTrend() {
  const png = trendPlot.value?.snapshot()
  const request = trendRequest.value
  if (!png || !request) return
  void action('正在保存图形快照…', async () => {
    const api = await desktop()
    resultIndex.value = await api.save_time_trend(request.name, request.columns, request.parameters, png)
    results.value = await api.result_history()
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
  void action('正在读取工程结果…', async () => {
    const snapshot = await (await desktop()).result_snapshot(index)
    report.value = snapshot
    scatter.value = undefined
    trend.value = undefined
    resultImage.value = snapshot.png ? `data:image/png;base64,${snapshot.png}` : ''
    resultTitle.value = snapshot.title
    resultSource.value = snapshot.source
    resultIndex.value = index
    panel.value = 'result'
  })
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

function showRowAction(kind: 'insert-rows' | 'copy-rows' | 'delete-rows' | 'append-column') {
  tableAction.value = kind
  tableRow.value = (dataGrid.value?.selection?.row ?? 0) + 1
  rowCount.value = 1
  tableText.value = ''
  tableDialog.value?.showModal()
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
    if (operation === 'paste') await api.paste_cells(name, row, column, height, width)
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
                      centerPoints: number, generators: string[]) {
  void action('正在生成试验…', async () => {
    const result = await (await desktop()).create_two_level_design(factors, responses, seed, replicates,
                                                                   centerPoints, generators)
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

function openTaguchiDesign() {
  void action('正在读取田口正交表…', async () => {
    taguchiDesignDialog.value?.open(await (await desktop()).taguchi_arrays())
  })
}

function createTaguchiDesign(factors: TaguchiFactor[], responses: string[], options: TaguchiOptions) {
  void action('正在生成田口设计…', async () => {
    const result = await (await desktop()).create_taguchi_design(factors, responses, options)
    await updateDataset(result.datasets, result.name)
  })
}

function openMixtureModification() {
  void action('正在读取混料设计…', async () => {
    const sources = await (await desktop()).mixture_design_sources()
    if (!sources.length) throw new Error('请先创建混料候选工作表。')
    mixtureModificationDialog.value?.open(sources, selected.value?.name)
  })
}

function createMixtureDesign(components: MixtureComponent[], responses: string[], options: MixtureOptions) {
  void action('正在生成混料设计…', async () => {
    const result = await (await desktop()).create_mixture_design(components, responses, options)
    await updateDataset(result.datasets, result.name)
  })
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
    } else {
      await updateDataset(await api.rename_sheet(name, tableText.value), tableText.value)
      results.value = await api.result_history()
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
        revision.value++
      }
    }
  })
}

function removeSheet() {
  const name = selected.value!.name
  void action('正在删除工作表…', async () => {
    const api = await desktop()
    const items = await api.remove_sheet(name)
    if (items) {
      await updateDataset(items, name)
      results.value = await api.result_history()
    }
  })
}

function openSettings() {
  void action('正在读取设置…', async () => {
    piConfigInfo.value = await (await desktop()).pi_config_info()
    configPath.value = piConfigInfo.value.config_path
    piServer.value = piConfigInfo.value.server
    piUser.value = piConfigInfo.value.user
    piPassword.value = ''
    settings.value?.showModal()
  })
}

function choosePiConfig() {
  void action('正在选择 PI 配置…', async () => {
    const path = await (await desktop()).choose_pi_config()
    if (path !== null) {
      configPath.value = path
      piConfigInfo.value = await (await desktop()).pi_config_info()
      piServer.value = piConfigInfo.value.server
      piUser.value = piConfigInfo.value.user
      piPassword.value = ''
    }
  })
}

function savePiConnection() {
  void action('正在保存 PI 配置…', async () => {
    piConfigInfo.value = await (await desktop()).save_pi_connection(
      piServer.value, piUser.value, piPassword.value)
    piPassword.value = ''
    notice.value = 'PI 配置已保存'
  })
}

function importPi() {
  pi.value?.close()
  void action('正在读取 PI 数据…', async () => {
    const list = tags.value.split(/[\n,]/).map(tag => tag.trim()).filter(Boolean)
    await replace(await (await desktop()).import_pi(list, start.value, end.value, interval.value), true)
  })
}

function searchPi() {
  void action('正在搜索 PI 标签…', async () => {
    const found = await (await desktop()).search_pi(tagMask.value)
    foundTags.value = found.tags
    tagStatus.value = found.message || `${found.count} 项${found.truncated ? '（已截断）' : ''}`
  })
}

function appendTag(event: Event) {
  const select = event.target as HTMLSelectElement
  const next = select.value
  if (next && !tags.value.split(/[\n,]/).map(tag => tag.trim()).includes(next)) {
    tags.value = [tags.value.trim(), next].filter(Boolean).join('\n')
  }
  select.value = ''
}

function closeMenu(event: Event) {
  const button = event.currentTarget as HTMLButtonElement
  button.closest('details')?.removeAttribute('open')
}

function exportData(format: string) {
  const name = selected.value?.name
  if (!name) return
  void action('正在导出工作表…', async () => { await (await desktop()).export_dataset(name, format) })
}

function copyTable() {
  const name = selected.value?.name
  if (!name) return
  void action('正在复制整表…', async () => {
    await (await desktop()).copy_table(name)
    notice.value = '整表已复制到剪贴板'
  })
}

function lines(block: Block) {
  return block.kind === 'text' ? block.text.trim() : ''
}

onUnmounted(() => window.removeEventListener('keydown', helpShortcut))
onMounted(async () => {
  window.addEventListener('keydown', helpShortcut)
  await action('正在启动…', async () => {
    methods.value = await (await desktop()).analysis_options()
    connected.value = true
  })
})
</script>

<template>
  <header class="menubar">
    <div class="brand"><span aria-hidden="true"></span>MiniJMP</div>
    <nav aria-label="应用菜单">
      <details>
        <summary>文件</summary>
        <div class="menu">
          <button :disabled="!!busy || !connected" @click="closeMenu($event); newProject()">新建工程…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openProject()">打开工程…</button>
          <button :disabled="!!busy || !datasets.length" @click="closeMenu($event); saveProject()">保存工程…</button>
          <button :disabled="!!busy || !datasets.length" @click="closeMenu($event); saveProject(true)">工程另存为…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); loadPcaModel()">打开 PCA 模型…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); savePcaModel()">保存 PCA 模型…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); importData()">导入数据…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); importAdvancedData()">高级导入…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); pi?.showModal()">导入 PI 数据…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); exportData('csv')">导出 CSV…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); exportData('xlsx')">导出 Excel…</button>
        </div>
      </details>
      <details>
        <summary>工作表</summary>
        <div class="menu">
          <button :disabled="!!busy || !columns.length"
                  @click="closeMenu($event); worksheetCleaning?.show()">缺失值与异常值处理…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered"
                  @click="closeMenu($event); columnConversion?.show('string', dataGrid?.selection)">字符串处理…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered"
                  @click="closeMenu($event); columnConversion?.show('datetime', dataGrid?.selection)">日期和时间转换…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered"
                  @click="closeMenu($event); columnConversion?.show('numeric', dataGrid?.selection)">转换为数值…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered"
                  @click="closeMenu($event); columnConversion?.show('categorical', dataGrid?.selection)">创建分类变量…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('duplicates')">查找重复项…</button>
          <button :disabled="!!busy || !selected || !results.some(item => item.sheet === selected?.name && item.has_report)"
                  @click="closeMenu($event); exportSheetReports()">导出工作表报告…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); timeProcessingDialog?.open()">时间序列预处理…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); newSheet()">新建工作表</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); newSheet(true)">复制工作表</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); copyTable()">复制整表</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetTools?.show('subset')">子集化…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetTools?.show('split')">拆分…</button>
          <button :disabled="!!busy || datasets.length < 2" @click="closeMenu($event); worksheetTools?.show('merge')">合并…</button>
          <button :disabled="!!busy || datasets.length < 2" @click="closeMenu($event); worksheetTools?.show('combine')">合并或拼接表…</button>
          <button :disabled="!!busy || columns.length < 2" @click="closeMenu($event); worksheetCalculation?.show('unstack')">逆堆叠列…</button>
          <button :disabled="!!busy || columns.length < 2 || selected?.filtered" @click="closeMenu($event); worksheetCalculation?.show('split_column')">拆分数据列…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetCalculation?.show('stack_columns')">堆叠所选列…</button>
          <button :disabled="!!busy || !selected?.rows || selected.filtered" @click="closeMenu($event); worksheetCalculation?.show('promote_headers')">首行提升为列名…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetCalculation?.show('sample')">从列随机抽样…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); worksheetCalculation?.show('random')">生成随机数据…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); worksheetCalculation?.show('probability')">概率分布…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); showTableAction('filter')">筛选…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); queryDialog?.open(selected!.name)">高级查询…</button>
          <button :disabled="!!busy || (!selected?.filtered && !queryMark)" @click="closeMenu($event); clearFilter()">清除筛选</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetCalculation?.show('sort_all')">全部列排序…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetCalculation?.show('sort_selected')">所选列排序…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetCalculation?.show('convert_headers')">转换列名…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('counts')">取值计数…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('aggregate')">分组聚合…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('crosstab')">交叉表…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('pivot')">透视表…</button>
          <button :disabled="!!busy || !columns.length" @click="closeMenu($event); worksheetReshape?.show('melt')">逆透视表…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); worksheetText?.show('info')">表格信息…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); worksheetText?.show('text', dataGrid?.selection)">表格转换为文本…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); openFormulaDialog()">列公式…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); recalculateFormulas()">重新计算公式</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); showRowAction('insert-rows')">在当前行前插入行…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); showRowAction('copy-rows')">复制当前行…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); showRowAction('delete-rows')">删除行…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); showRowAction('append-column')">追加空列…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetTransform?.show('row', dataGrid?.selection)">应用函数…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetTransform?.show('cells', dataGrid?.selection)">数值变换…</button>
          <button :disabled="!!busy || !columns.length || selected?.filtered" @click="closeMenu($event); worksheetTransform?.show('window', dataGrid?.selection)">滚动窗口、扩展窗口与移位…</button>
          <button :disabled="!!busy || panel !== 'data' || !selected" @click="closeMenu($event); openFindReplace()">查找与替换…</button>
          <button :disabled="!!busy || panel !== 'data' || !selected" @click="closeMenu($event); dataGrid?.runRange('copy')">复制选区</button>
          <button :disabled="!!busy || panel !== 'data' || !selected || selected.filtered" @click="closeMenu($event); dataGrid?.runRange('paste')">粘贴（不含表头）</button>
          <button :disabled="!!busy || panel !== 'data' || !selected || selected.filtered" @click="closeMenu($event); dataGrid?.runRange('header')">粘贴（含表头）</button>
          <button :disabled="!!busy || panel !== 'data' || !selected || selected.filtered" @click="closeMenu($event); dataGrid?.runRange('up')">删除所选并上移…</button>
          <button :disabled="!!busy || panel !== 'data' || !selected || selected.filtered" @click="closeMenu($event); dataGrid?.runRange('clear')">清除所选</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); editHistory(false)">撤销</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); editHistory(true)">重做</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); showTableAction('rename')">重命名…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); removeSheet()">删除…</button>
        </div>
      </details>
      <details>
        <summary>视图</summary>
        <div class="menu">
          <button :disabled="!!busy || !selected" @click="closeMenu($event); setZoom(zoom + .1)">放大</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); setZoom(zoom - .1)">缩小</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); setZoom(1)">实际大小</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); toggleHeaderWrap()">
            {{ wrapHeaders ? '取消列名换行' : '列名自动换行' }}
          </button>
          <button @click="closeMenu($event); toggleTheme()">{{ dark ? '浅色主题' : '深色主题' }}</button>
        </div>
      </details>
      <details>
        <summary>分析</summary>
        <div class="menu">
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openAnalysisGuide()">统计分析指南…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); designDialog?.open()">创建因子试验…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openTaguchiDesign()">创建田口设计…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); mixtureDesignDialog?.open()">创建混料设计…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openMixtureModification()">混料最优设计…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); customDesignDialog?.open(selected!.name, columns.map(column => column.name))">定义自定义设计…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); optimalDesignDialog?.open(selected!.name, selected!.rows)">选择最优试验设计…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openImproveDesign()">改善 D-optimal 设计…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); openAugmentDesign()">增补试验运行…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); openFoldover()">折叠试验设计…</button>
          <button :disabled="!!busy || !selected || selected.filtered" @click="closeMenu($event); openModifyDesign()">修改试验设计…</button>
          <button v-for="option in analysisMenu" :key="option.id"
                  :disabled="!!busy || !selected || columns.length < option.columns.length - (option.optional_columns ?? 0)"
                  @click="closeMenu($event); openAnalysis(option.id)">{{ option.label }}…</button>
        </div>
      </details>
      <details>
        <summary>图形</summary>
        <div class="menu">
          <button :disabled="!!busy || !connected" @click="closeMenu($event); graphLayouts?.show()">多图布局…</button>
          <button :disabled="!!busy || !results.some(item => item.has_graph)"
                  @click="closeMenu($event); exportProjectGraphs()">工程图形 PDF 报告…</button>
          <button :disabled="!!busy || !results.some(item => item.has_graph)"
                  @click="closeMenu($event); clearGraphs()">清除已保存图形…</button>
          <button :disabled="!!busy || columns.length < 2" @click="closeMenu($event); openAnalysis('scatter')">散点图…</button>
          <button v-for="option in plotMenu" :key="option.id"
                  :disabled="!!busy || !selected || columns.length < option.columns.length - (option.optional_columns ?? 0)"
                  @click="closeMenu($event); openAnalysis(option.id)">{{ option.label }}…</button>
        </div>
      </details>
      <details>
        <summary>帮助</summary>
        <div class="menu">
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openHelp()">帮助文档</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); readSupport('log')">查看错误日志…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); worksheetText?.show('text')">查看数据框文本…</button>
          <button @click="closeMenu($event); showSupport('关于 MiniJMP')">关于…</button>
        </div>
      </details>
      <button class="menu-button" :disabled="!!busy || !connected" @click="openSettings">设置</button>
    </nav>
  </header>

  <div class="toolbar" aria-label="工作区工具栏">
    <button class="primary" :disabled="!!busy || !connected" @click="importData">导入数据</button>
    <button :disabled="!!busy || !connected" @click="openProject">打开工程</button>
    <button :disabled="!!busy || !datasets.length" @click="saveProject()">保存工程</button>
    <span class="separator" aria-hidden="true"></span>
    <button :disabled="!!busy || !columns.length" @click="openAnalysis('describe')">描述性统计</button>
    <button :disabled="!!busy || columns.length < 2" @click="openAnalysis('scatter')">散点图</button>
  </div>

  <div class="workspace">
    <aside aria-label="工作表列表">
      <h2>工作表 <span>{{ datasets.length }}</span></h2>
      <button v-for="item in datasets" :key="item.name" class="sheet"
              :aria-current="selected?.name === item.name ? 'true' : undefined"
              :title="item.name" :disabled="!!busy"
              @click="action('正在切换工作表…', () => select(item))">
        <span class="sheet-mark" aria-hidden="true"></span>{{ item.name }}
      </button>
      <template v-if="results.length">
        <h2 class="sidebar-section">结果 <span>{{ results.length }}</span></h2>
        <button v-for="item in results" :key="item.index" class="sheet"
                :aria-current="panel === 'result' && resultIndex === item.index ? 'true' : undefined"
                :title="`${item.source} · ${item.time}`" :disabled="!!busy" @click="showResult(item.index)">
          {{ item.title }}
        </button>
      </template>
    </aside>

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
        <button class="primary" :disabled="!!busy || !connected" @click="importData">导入数据</button>
      </div>
      <DataGrid ref="dataGrid" v-else-if="panel === 'data' && selected" :key="gridInstance" :dataset="selected"
                :columns="columns" :revision="revision" :busy="!!busy" :query-mark="queryMark"
                :widths="display?.column_widths" :zoom="zoom" :wrap-headers="wrapHeaders"
                @error="error = $event" @edit="editCell" @range-action="gridRangeAction" @find="openFindReplace"
                @resize="setColumnWidth" />
      <section v-else class="results" aria-label="分析结果">
        <div class="result-heading">
          <div><h2>{{ resultTitle }}</h2><p>{{ resultSource }}</p></div>
          <div class="result-actions" v-if="resultIndex !== undefined || scatter || trend">
            <button v-if="scatter" :disabled="!!busy" @click="saveScatter">保存图形快照</button>
            <button v-if="trend" :disabled="!!busy" @click="saveTrend">保存图形快照</button>
            <button v-if="report?.report.length" :disabled="!!busy" @click="exportReport()">导出报告</button>
            <button v-if="report?.factor_writeback" :disabled="!!busy" @click="writeFactorScores">写回因子得分</button>
            <button v-if="report?.mca_export" :disabled="!!busy" @click="exportMcaDetails">导出完整 CSV 明细</button>
            <button v-if="report?.cluster_plot" :disabled="!!busy" @click="openClusterPlot">交互聚类散点</button>
            <button v-if="report?.cluster_writeback" :disabled="!!busy" @click="writeClusterAssignments">写回聚类归属</button>
            <button v-if="report?.confirmation_snapshot && taguchiConfirmation?.result === resultIndex"
                    :disabled="!!busy" @click="createTaguchiConfirmation">创建确认试验工作表</button>
            <button v-if="resultImage && resultIndex !== undefined" :disabled="!!busy"
                    @click="graphLayouts?.show(resultIndex)">加入多图布局</button>
            <button v-if="resultImage || (trend && resultIndex !== undefined)" :disabled="!!busy" @click="exportReport(true)">导出图形</button>
            <button v-if="resultIndex !== undefined" :disabled="!!busy" @click="removeResult">删除结果</button>
          </div>
        </div>
        <ScatterPlot v-if="scatter" ref="scatterPlot" :data="scatter"
                     @source-row="row => scatter?.source && scatter.source_snapshot && locatePlotSource(scatter.source, scatter.source_snapshot, row)" />
        <TrendPlot v-if="trend" :key="trendRevision" ref="trendPlot" :trend="trend"
                   @source-row="row => trend?.source && trend.source_snapshot && locatePlotSource(trend.source, trend.source_snapshot, row)" />
        <div v-if="resultImage && canRotate" role="group" aria-label="三维图旋转">
          <button :disabled="!!busy" @click="rotateResult(-15, 0)">向左旋转</button>
          <button :disabled="!!busy" @click="rotateResult(15, 0)">向右旋转</button>
          <button :disabled="!!busy" @click="rotateResult(0, 15)">抬高视角</button>
          <button :disabled="!!busy" @click="rotateResult(0, -15)">降低视角</button>
        </div>
        <img v-if="resultImage" class="result-image" :src="resultImage" :alt="resultTitle"
          :style="canRotate ? { cursor: 'grab', touchAction: 'none' } : canPick ? { cursor: 'crosshair' } : undefined"
          draggable="false" @pointerdown="beginRotation" @pointerup="finishRotation"
          @lostpointercapture="rotationStart = undefined" @click="pickResult">
        <template v-if="!scatter && report">
          <template v-for="(block, idx) in report.report" :key="idx">
            <p v-if="block.kind === 'text' && lines(block)">{{ lines(block) }}</p>
            <ReportTable v-else-if="block.kind === 'table'" :key="`${resultIndex}-${idx}`"
                         :block="block" :result="resultIndex" :index="idx" :busy="!!busy"
                         @error="error = $event" @create="resultToSheet" @export="exportResultTable" @copy="copyResultTable" />
          </template>
        </template>
      </section>
    </main>
  </div>
  <footer>
    <span role="status">{{ busy || notice || (connected ? '就绪' : '正在启动…') }}</span>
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
  <dialog ref="supportDialog" class="worksheet-tools support-dialog">
    <form @submit.prevent>
      <h2>{{ supportTitle }}</h2>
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
  <FindReplaceDialog ref="findReplace" :columns="columns" @replaced="refreshAfterReplace"
                     @locate="(row, column) => dataGrid?.locateCell(row, column)" />
  <dialog ref="clusterDialog" class="cluster-dialog" @close="clusterChart = undefined">
    <h2>聚类散点图</h2>
    <ScatterPlot v-if="clusterChart" :data="clusterChart" @source-row="locateClusterSource" />
    <div class="dialog-actions"><button @click="clusterDialog?.close()">关闭</button></div>
  </dialog>
  <GraphLayouts ref="graphLayouts" />
  <PcaExplorer ref="pcaExplorer" @run="runPcaExploration" @locate="locatePcaSource" />
  <MixtureModificationDialog ref="mixtureModificationDialog" @created="updateDataset($event.datasets, $event.name)" />
  <MixtureDesignDialog ref="mixtureDesignDialog" @create="createMixtureDesign" />
  <TaguchiDesignDialog ref="taguchiDesignDialog" @create="createTaguchiDesign" />
  <TimeProcessingDialog v-if="selected" :key="gridInstance" ref="timeProcessingDialog"
                        :dataset="selected" :columns="columns" @created="showCreated" />

  <dialog ref="dialog" :class="{ 'worksheet-tools': method?.id === 'doe_binary_optimization' || method?.id === 'doe_continuous_rsm_optimization' }">
    <form @submit.prevent="runAnalysis">
      <h2>{{ method?.label }}</h2>
      <label v-for="(role, index) in method?.multiple_columns ? method.columns.slice(0, -1) : method?.columns"
             :key="role">{{ role }}
        <select v-model="analysisColumns[index]" :disabled="summarizedTSamples[index]">
          <option v-if="index >= method!.columns.length - (method?.optional_columns ?? 0)" :value="-1">无</option>
          <template v-for="(column, i) in columns" :key="i">
            <option v-if="!binaryMethod || binaryResponses.includes(column.name)" :value="i">{{ column.name }}</option>
          </template>
        </select>
      </label>
      <template v-if="method?.id === 'discriminant_prediction'">
        <label v-for="(predictor, index) in discriminantPredictors" :key="predictor">{{ predictor }}
          <select v-model="analysisColumns[index]">
            <option :value="-1" disabled>请选择对应列</option>
            <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
          </select>
        </label>
      </template>
      <label v-else-if="method?.multiple_columns">{{ method.columns.at(-1) }}
        <select v-model="analysisMultiple" multiple size="8">
          <option v-for="(column, i) in columns" :key="i" :value="i"
                  :disabled="method.id === 'discriminant_analysis' && analysisColumns[0] === i">{{ column.name }}</option>
        </select>
      </label>
      <template v-for="field in visibleParameters" :key="field.id">
        <div v-if="(method?.id === 'doe_binary_prediction' || method?.id === 'doe_continuous_rsm_prediction'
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
        <div v-else-if="method?.id === 'doe_continuous_rsm' && field.id === 'fixed'" class="paired-fields">
          <label v-for="factor in surfaceFixedFactors" :key="factor.id">
            {{ factor.name }} ({{ factor.id }}){{ factor.levels.length ? '' : ' 编码值' }}
            <select v-if="factor.levels.length" v-model="predictionSettings[factor.id]">
              <option v-for="level in factor.levels" :key="level" :value="level">{{ level }}</option>
            </select>
            <input v-else v-model.number="predictionSettings[factor.id]" type="number" step="any" required>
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
        <label v-else-if="method?.id === 'correspondence' && field.id === 'row_label'">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option :value="null">行索引</option>
            <option v-for="(column, index) in columns" :key="index" :value="index"
                    :disabled="selectedAnalysisColumns.includes(index)">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="method?.id === 'kmeans' && (field.id === 'x' || field.id === 'y')">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option v-for="(column, index) in selectedAnalysisColumns" :key="column" :value="index + 1">
              {{ columns[column]?.name }}
            </option>
          </select>
        </label>
        <label v-else-if="field.type === 'boolean'" class="checkbox">
          <input v-model="parameters[field.id]" type="checkbox">{{ field.label }}
        </label>
        <label v-else-if="field.type === 'select'">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option v-for="choice in field.choices" :key="choice" :value="choice"
                    :disabled="method?.id === 'doe_mixture_plot' && field.id === 'kind'
                      && designFactors.length < 3 && choice !== 'Trace'">
              {{ field.id === 'selection_method' ? selectionLabels[choice] ?? choice
                : field.id === 'side' ? predictionSides[choice] ?? choice : optimizationLabels[choice] ?? choice }}
            </option>
          </select>
        </label>
        <label v-else-if="method && factorPlotFamilies[method.id]
                           && (field.id === 'main_factor' || field.id === 'interaction_factor')"
               v-show="field.id === 'main_factor' || parameters.interaction_plot !== false">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option value="">自动</option>
            <option v-for="factor in designFactors" :key="factor.id" :value="factor.id">{{ factor.name }} ({{ factor.id }})</option>
          </select>
        </label>
        <fieldset v-else-if="method?.id === 'doe_taguchi_noise_model' && field.id === 'interactions'">
          <legend>控制×噪声项</legend>
          <label v-for="[control, noise] in taguchiInteractions" :key="control + ':' + noise" class="checkbox">
            <input v-model="selectedTaguchiInteractions" type="checkbox" :value="control + ':' + noise">
            {{ control }} × {{ noise }}
          </label>
        </fieldset>
        <label v-else-if="method?.id === 'attribute_agreement' &&
                          ['trial_column', 'standard_column'].includes(field.id) ||
                          ['six_sigma_metrics', 'proportion_1', 'proportion_2', 'chi_square_contingency_summary'].includes(method?.id ?? '') && field.id.endsWith('_column')">{{ field.label }}
          <select v-model="parameters[field.id]">
            <option :value="null">不指定</option>
            <option v-for="(column, index) in columns" :key="index" :value="index"
                    :disabled="selectedAnalysisColumns.includes(index)">{{ column.name }}</option>
          </select>
        </label>
        <label v-else-if="['causes', 'stages', 'probabilities'].includes(field.id)">{{ field.label }}
          <textarea :value="String(parameters[field.id] ?? '')" rows="5"
                    @input="parameters[field.id] = ($event.target as HTMLTextAreaElement).value"></textarea>
        </label>
        <label v-else-if="field.type === 'text'">{{ field.label }}
          <input v-model="parameters[field.id]" type="text"
                 :required="field.required ?? (field.default !== null && field.default !== '')">
        </label>
        <label v-else>{{ field.label }}<input type="number" step="any"
          :required="field.required ?? field.default !== null" :value="parameters[field.id] ?? ''"
          @input="parameters[field.id] = ($event.target as HTMLInputElement).value === '' ? null : ($event.target as HTMLInputElement).valueAsNumber">
        </label>
      </template>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="!validColumns">运行</button>
      </div>
    </form>
  </dialog>

  <dialog ref="csv" class="worksheet-tools">
    <form @submit.prevent="finishCsv">
      <h2>{{ csvOptions.advanced ? '高级文本导入' : 'CSV 导入' }}</h2>
      <label>编码<select v-model="csvOptions.encoding">
        <option>utf-8-sig</option><option>utf-16</option><option>gb18030</option><option>cp1252</option>
      </select></label>
      <label>分隔符<select v-model="csvOptions.delimiter">
        <option value=",">逗号</option><option value=";">分号</option>
        <option :value="'\t'">制表符</option><option value="|">竖线</option>
      </select></label>
      <label v-if="!csvOptions.advanced">首行<select v-model="csvOptions.header">
        <option :value="null" disabled>请选择</option>
        <option :value="true">用作表头</option><option :value="false">用作数据</option>
      </select></label>
      <label v-else>表头<select v-model="csvOptions.header">
        <option :value="0">第 1 行</option><option :value="1">第 2 行</option>
        <option :value="2">第 3 行</option><option :value="3">第 4 行</option>
        <option :value="null">无表头</option>
      </select></label>
      <template v-if="csvOptions.advanced">
        <label>小数符号<select v-model="csvOptions.decimal">
          <option>.</option><option>,</option>
        </select></label>
        <label>注释符<input v-model="csvOptions.comment" maxlength="1"></label>
        <label>跳过行数<input v-model.number="csvOptions.skiprows" type="number" min="0"></label>
        <label>读取行数<input v-model.number="csvOptions.rowsperfile" type="number" min="1" placeholder="全部"></label>
        <label>日期格式<input v-model="csvOptions.date_format" placeholder="infer 或 %Y-%m-%d"></label>
        <label>自定义列名<input v-model="csvNames" placeholder="以逗号分隔"></label>
        <label class="checkbox"><input v-model="csvOptions.skipinitialspace" type="checkbox">跳过前导空格</label>
        <label class="checkbox"><input v-model="csvOptions.skip_blank_lines" type="checkbox">跳过空行</label>
        <label class="checkbox"><input v-model="csvOptions.numbers_as_string" type="checkbox">数字按文本读取</label>
        <label class="checkbox"><input v-model="csvOptions.parse_dates" type="checkbox">解析日期时间</label>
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

  <dialog ref="settings">
    <form @submit.prevent="savePiConnection">
      <h2>设置</h2>
      <label>PIReader 配置<input :value="configPath" readonly placeholder="默认路径"></label>
      <button type="button" :disabled="!!busy" @click="choosePiConfig">选择配置文件…</button>
      <label>PI Server<input v-model="piServer" required></label>
      <label>用户<input v-model="piUser"></label>
      <label>密码<input v-model="piPassword" type="password" autocomplete="off"
        :placeholder="piConfigInfo?.password_set ? '已保存，留空保持不变' : '未设置'"></label>
      <div class="dialog-actions">
        <button type="button" @click="settings?.close()">关闭</button>
        <button class="primary" :disabled="!!busy || !piServer.trim()">保存配置</button>
      </div>
    </form>
  </dialog>

  <dialog ref="pi">
    <form @submit.prevent="importPi">
      <h2>导入 PI 数据</h2>
      <label>标签搜索
        <span class="input-action"><input v-model="tagMask" placeholder="标签匹配条件">
          <button type="button" :disabled="!!busy || !tagMask.trim()" @click="searchPi">搜索</button>
        </span>
      </label>
      <p v-if="tagStatus" role="status">{{ tagStatus }}</p>
      <label v-if="foundTags.length">搜索结果
        <select @change="appendTag">
          <option selected value="">选择并添加标签</option>
          <option v-for="tag in foundTags" :key="tag">{{ tag }}</option>
        </select>
      </label>
      <label>标签，每行一个<textarea v-model="tags" required rows="4"></textarea></label>
      <label>开始时间<input v-model="start" required></label>
      <label>结束时间<input v-model="end" required></label>
      <label>采样间隔<select v-model="interval">
        <option v-for="choice in ['1m', '5m', '10m', '30m', '1h']" :key="choice">{{ choice }}</option>
      </select></label>
      <div class="dialog-actions">
        <button type="button" @click="pi?.close()">取消</button>
        <button class="primary">导入</button>
      </div>
    </form>
  </dialog>
  <dialog ref="tableDialog">
    <form @submit.prevent="applyTableAction">
      <h2>{{ { filter: '筛选工作表', edit: '编辑单元格', rename: '重命名工作表', formula: '列公式',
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
      <label v-if="['filter', 'edit', 'rename', 'formula'].includes(tableAction) &&
                    (tableAction !== 'filter' || !['为空', '非空'].includes(filterOperator))">{{ tableAction === 'filter' ? '比较值' : tableAction === 'rename' ? '工作表名称' : tableAction === 'formula' ? '表达式（例如 C1 * 2）' : `第 ${tableRow + 1} 行 · ${columns[tableColumn]?.name}` }}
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
.support-dialog pre { margin: 0; white-space: pre-wrap; overflow: auto; max-height: 50vh; }
</style>
