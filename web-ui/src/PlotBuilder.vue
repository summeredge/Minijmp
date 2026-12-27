<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { desktop, type Column, type Dataset, type TrendSpecs } from './bridge'
import ScatterTrends from './ScatterTrends.vue'
import LineGuides from './LineGuides.vue'
import DistributionOptions from './DistributionOptions.vue'
import type { DistributionOptions as DistributionDraft } from './bridge'
import type { LineGuides as GuideSettings } from './bridge'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import LineAxesEditor from './LineAxesEditor.vue'
import { defaultLineAxes, lineAxesError, selectedGuides, selectedLineAxes } from './lineAxes'

const props = defineProps<{ columns: Column[] }>()
const emit = defineEmits<{ saved: [index: number] }>()
const dialog = ref<HTMLDialogElement>()
const sheet = ref<Dataset>()
const source = computed(() => sheet.value?.name ?? '')
const selectionRows = ref<[number, number] | null>(null)
const selectionOnly = ref(false)
const rows = computed(() => selectionOnly.value ? selectionRows.value : null)
const inputCount = computed(() => rows.value?.[1] ?? sheet.value?.rows ?? 0)
const viewLabel = computed(() => sheet.value?.filtered ? '筛选视图' : '工作表')
const kind = ref('line')
const x = ref(-1)
const ys = ref<number[]>([])
// Separate from the ordinary multi-series selection: sheet order is not axis order.
const xyzY = ref(-1)
const xyzZ = ref(-1)
const group = ref(-1)
const group2 = ref(-1)
const options = ref({ title: '', xlabel: '', ylabel: '', bins: 20, legend: true, grid: false,
  logx: false, logy: false, stacked: false, alpha: 0.8, linewidth: 1.5, marker: '',
  linestyle: '-', colormap: '', markersize: 5, fontsize: 10, rotate: 0,
  showxlabels: true, showylabels: true, panels: 'none', panel_columns: 2,
  sharex: false, sharey: false, group_mean: false })
const axisFields = {
  xmin: 'X 轴下限', xmax: 'X 轴上限', xstep: 'X 轴刻度间隔',
  ymin: 'Y 轴下限', ymax: 'Y 轴上限', ystep: 'Y 轴刻度间隔',
} as const
const axes = [
  { name: 'X 轴', bounds: ['xmin', 'xmax'], step: 'xstep', log: 'logx' },
  { name: 'Y 轴', bounds: ['ymin', 'ymax'], step: 'ystep', log: 'logy' },
] as const
const scatterFits = ref<TrendSpecs>({})
const guides = ref<GuideSettings>({})
const histogramDraft = ref<DistributionDraft>({})
const boxDraft = ref<DistributionDraft>({})
const barDraft = ref<DistributionDraft>({})
const matrixDraft = ref<DistributionDraft>({})
const lineAxes = ref(defaultLineAxes())
const lineMulti = computed(() => kind.value === 'line' && lineAxes.value.mode !== 'single')
const lineNames = computed(() => Object.fromEntries(ys.value.map(index => ['c' + index, props.columns[index]?.name ?? ''])))
const axisOptions = ref<Record<keyof typeof axisFields, number | ''>>({
  xmin: '', xmax: '', xstep: '', ymin: '', ymax: '', ystep: '',
})
const png = ref('')
const error = ref('')
const busy = ref(false)
const saving = ref(false)
let revision = 0
let refresh: ReturnType<typeof setTimeout> | undefined
const kinds = {
  line: '折线图', scatter: '散点图', bar: '柱形图', barh: '条形图', pie: '饼图', hist: '直方图',
  box: '箱线图', violin: '小提琴图', dot: '点图', heatmap: '热图', area: '面积图', hexbin: '六边形分箱图',
  contour: '等高线图', imshow: '插值图像', kde: '密度图', surface: '三维曲面图', wireframe: '三维线框图',
  '3d_scatter': '三维散点图', '3d_bar': '三维柱形图', scatter_matrix: '散点矩阵', radviz: '径向可视化', venn: '维恩图',
}
const groupMeanKinds = ['line', 'bar', 'barh']
const xyzKinds = ['contour', 'imshow', 'surface', 'wireframe', '3d_scatter', '3d_bar']
const needsXYZ = computed(() => xyzKinds.includes(kind.value))
const guideAxes = computed(() => Object.values(selectedLineAxes(lineAxes.value, lineNames.value).assignments))
const plotYs = computed(() => needsXYZ.value ? [xyzY.value, xyzZ.value] : ys.value)
const hasAxes = computed(() => !['pie', 'venn'].includes(kind.value))
const needsX = computed(() => needsXYZ.value || ['scatter', 'hexbin'].includes(kind.value))
const usesX = computed(() => needsX.value || ['line', 'area', 'bar', 'barh', 'pie'].includes(kind.value))
const usesGroup = computed(() => kind.value !== 'scatter_matrix')
const assigned = computed(() => ({
  x: usesX.value ? [x.value] : [],
  series: plotYs.value,
  group: usesGroup.value ? [group.value] : [],
  group2: usesGroup.value && group.value >= 0 && kind.value !== 'radviz' ? [group2.value] : [],
}))
function takenElsewhere(index: number, role: keyof typeof assigned.value) {
  return Object.entries(assigned.value).some(([key, values]) => key !== role && values.includes(index))
}
const canFacetSeries = computed(() => !needsXYZ.value && !['scatter_matrix', 'radviz', 'venn'].includes(kind.value))
const groupedFacetsOnly = computed(() => group.value >= 0 && (needsXYZ.value ||
  ['heatmap', 'hexbin', 'box', 'violin', 'dot', 'pie', 'venn'].includes(kind.value)))
const panelMode = computed({
  get() {
    if (['radviz', 'scatter_matrix'].includes(kind.value)) return 'none'
    if (groupedFacetsOnly.value) return 'group'
    if ((options.value.panels === 'group' && group.value < 0) ||
        (options.value.panels === 'series' && !canFacetSeries.value)) return 'none'
    return options.value.panels
  },
  set(mode: string) { options.value.panels = mode },
})
const barKind = computed(() => ['bar', 'barh'].includes(kind.value))
const comparisonTimes = ref<number[]>([])
const measuredComparison = computed(() => barKind.value || ['scatter_matrix', 'hist', 'box'].includes(kind.value))
function eligibleSeries(index: number) {
  return !takenElsewhere(index, 'series') && !(measuredComparison.value && comparisonTimes.value.includes(index))
}
const editableDistribution = computed(() => panelMode.value === 'none' &&
  (['hist', 'box', 'scatter_matrix'].includes(kind.value) ||
    (barKind.value && (group.value < 0 || options.value.group_mean))))
const canFit = computed(() => group.value < 0 && ys.value.length === 1)
const distributionDraft = computed<DistributionDraft>(() => kind.value === 'scatter_matrix'
  ? matrixDraft.value
  : barKind.value ? { order: 'original', ...barDraft.value, stacked: options.value.stacked }
  : kind.value === 'hist'
  ? { stat: 'count', ...histogramDraft.value, bins: options.value.bins,
    distribution: canFit.value ? histogramDraft.value.distribution ?? '无' : '无' }
  : { whiskers: '1.5', ...boxDraft.value })
function setDistribution(settings: DistributionDraft) {
  if (kind.value === 'hist') {
    histogramDraft.value = settings
    options.value.bins = Number(settings.bins)
  } else if (barKind.value) {
    barDraft.value = settings
    options.value.stacked = !!settings.stacked
  } else if (kind.value === 'scatter_matrix') matrixDraft.value = settings
  else boxDraft.value = settings
}
const seriesLabel = computed(() => kind.value === 'venn' ? '集合列' : kind.value === 'radviz' ? '特征列'
  : kind.value === 'pie' ? '扇区大小（Y）' : 'Y 列')
const roleHint = computed(() => {
  if (needsXYZ.value) return '分别指定 X、Y、Z 三个不同的数值列。坐标轴按指定角色绘制，不受工作表列序影响。'
  switch (kind.value) {
    case 'pie': return '每张饼图选择一个非负数值列作为扇区大小。可用 X 列提供扇区名称。'
    case 'hexbin': return '每张图选择一个数值 X 列和一个数值 Y 列。'
    case 'scatter': return '选择数值 X 列，再选择一个或多个不同的数值 Y 列。'
    case 'venn': return '选择两列或三列集合作为比较对象，每列的非空值构成一个集合。'
    case 'radviz': return '选择至少两个数值列作为特征，并选择一个不同的分类列。'
    case 'scatter_matrix': return '选择 2–12 个数值列，按每对变量的有效行绘制散点矩阵。'
    case 'hist': case 'kde': return '选择一个或多个数值列，比较各列的分布。'
    default: return usesX.value ? '先选择一个或多个数值 Y 列。未指定 X 列时，使用行索引。'
      : '选择一个或多个数值列作为绘图数据。'
  }
})
const rolePrompt = computed(() => {
  if (!props.columns.length) return '当前工作表没有数据列。请先在工作表中添加或导入数据。'
  if (measuredComparison.value && ys.value.some(i => comparisonTimes.value.includes(i)))
    return '请从 Y 列移除日期时间或时间差，先转换为经过时间（如秒）。'
  if (!plotYs.value.length || (needsX.value && x.value < 0)
      || (needsXYZ.value && (plotYs.value.some(i => i < 0) || new Set([x.value, ...plotYs.value]).size !== 3))
      || (kind.value === 'venn' && ![2, 3].includes(ys.value.length))
      || (kind.value === 'scatter_matrix' && (ys.value.length < 2 || ys.value.length > 12))
      || (kind.value === 'radviz' && (group.value < 0 || ys.value.length < 2))
      || (['pie', 'hexbin'].includes(kind.value) && panelMode.value !== 'series' && ys.value.length !== 1))
    return roleHint.value
  if (lineMulti.value) {
    const error = lineAxesError(lineAxes.value, lineNames.value, options.value.logy)
    if (error) return error
  }
  const used = Object.values(assigned.value).flat().filter(i => i >= 0)
  if (new Set(used).size !== used.length) return '同一列不能同时用作坐标、绘图数据或分组。请移除重复的分配。'
  return ''
})


function open(dataset: Dataset, selection: { row: number; height: number; column: number; width: number } | undefined,
              temporal: number[], useSelection: boolean) {
  sheet.value = dataset
  comparisonTimes.value = temporal
  selectionRows.value = selection ? [selection.row, selection.height] : null
  selectionOnly.value = !!selection && useSelection
  x.value = group.value = group2.value = -1
  xyzY.value = xyzZ.value = -1
  options.value.panels = 'none'
  scatterFits.value = {}
  guides.value = {}
  histogramDraft.value = {}
  boxDraft.value = {}
  barDraft.value = {}
  matrixDraft.value = {}
  lineAxes.value = defaultLineAxes()
  ys.value = selection
    ? Array.from({ length: selection.width }, (_, index) => selection.column + index)
    : props.columns.length ? [0] : []
  png.value = error.value = ''
  dialog.value?.showModal()
  schedulePreview()
}

function cancelPreview() {
  revision++
  clearTimeout(refresh)
}

function schedulePreview() {
  cancelPreview()
  if (!dialog.value?.open) return
  png.value = error.value = ''
  if (rolePrompt.value) return
  refresh = setTimeout(() => {
    if (!busy.value && dialog.value?.open && dialog.value.querySelector('form')?.checkValidity()) void render(false)
  }, 220)
}

// Series keys follow the plotted order, not the worksheet column number.
watch([kind, x, plotYs, group, group2, panelMode], () => { scatterFits.value = {} }, { deep: true })
watch([x, ys, group, group2, () => options.value.group_mean], () => { guides.value = {} }, { deep: true })
watch([rows, kind, x, plotYs, group, group2, options, axisOptions, lineAxes, scatterFits, guides, histogramDraft, boxDraft, barDraft, matrixDraft], schedulePreview, { deep: true })
onUnmounted(cancelPreview)

function plotSettings() {
  const roles = { x: !usesX.value || x.value < 0 ? null : x.value,
    group: !usesGroup.value || group.value < 0 ? null : group.value, ys: [...plotYs.value] }
  const secondGroup = roles.group !== null && group2.value >= 0 && kind.value !== 'radviz' ? group2.value : null
  const editableLine = kind.value === 'line' && panelMode.value === 'none'
  const settings = { ...options.value, panels: panelMode.value, group2: secondGroup,
    ...(kind.value === 'line' && inputCount.value === 1 && !options.value.marker ? { marker: 'o' } : {}),
    ...(editableLine ? { line_axes: selectedLineAxes(lineAxes.value, lineNames.value, options.value.logy) } : {}),
    group_mean: options.value.group_mean && roles.group !== null && panelMode.value !== 'group'
      && groupMeanKinds.includes(kind.value),
    ...Object.fromEntries(
    Object.entries(axisOptions.value).map(([key, value]) => [
      key, ['pie', 'venn'].includes(kind.value) || (lineMulti.value && key.startsWith('y')) || value === ''
        || (key === 'xstep' && options.value.logx) || (key === 'ystep' && options.value.logy) ? null : value,
    ]),
  ) }
  return { roles, secondGroup, editableLine, settings }
}

function builderRequest() {
  const { roles, settings } = plotSettings()
  return { mode: 'builder', name: source.value, rows: rows.value, ...roles, options: settings }
}

async function render(save: boolean) {
  cancelPreview()
  const request = revision
  busy.value = true
  saving.value = save
  error.value = ''
  const { roles, secondGroup, editableLine, settings: options } = plotSettings()
  const settings = kind.value === 'scatter' ? { ...options, trendlines: scatterFits.value }
    : editableLine ? { ...options, line_guides: selectedGuides(guides.value, guideAxes.value) }
    : editableDistribution.value ? { ...options, distribution_options: distributionDraft.value } : options
  try {
    const api = await desktop()
    const image = save && png.value ? png.value
      : await api.preview_plot_builder(source.value, rows.value, kind.value, roles.x, roles.ys, roles.group, settings)
    if (request !== revision || !dialog.value?.open) return
    png.value = image
    if (save) {
      const columns = [roles.x, ...roles.ys, roles.group, secondGroup].filter((index): index is number => index !== null)
      const index = await api.save_plot_builder(source.value, columns, { ...settings, kind: kind.value,
        rows: rows.value?.join(',') ?? '', x: roles.x, group: roles.group }, png.value,
        editableLine || kind.value === 'scatter' || editableDistribution.value ? { rows: rows.value, x: roles.x, ys: roles.ys, group: roles.group } : undefined)
      dialog.value?.close()
      emit('saved', index)
    }
  } catch (failure) {
    if (request === revision) {
      png.value = ''
      error.value = (failure as Error).message ?? String(failure)
    }
  } finally {
    busy.value = false
    saving.value = false
    if (request !== revision && dialog.value?.open) schedulePreview()
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="plot-workbench" aria-labelledby="plot-builder-title"
          @cancel="saving && $event.preventDefault()" @close="cancelPreview">
    <form @submit.prevent="!busy && !rolePrompt && render(true)">
      <h2 id="plot-builder-title">通用绘图器</h2>
      <div class="plot-body" :inert="saving">
        <aside class="plot-panel" aria-label="图形参数">
          <h3>数据角色</h3>
          <label>图形类型<select v-model="kind">
            <option v-for="(label, value) in kinds" :key="value" :value="value">{{ label }}</option>
          </select></label>
          <p id="plot-role-hint" class="role-hint">{{ roleHint }}</p>
          <p v-if="kind === 'line' && inputCount === 1" class="role-hint">只有一行输入，折线以单点显示。</p>
          <label v-if="usesX">{{ kind === 'pie' ? '扇区名称（X）' : 'X 列' }}<select v-model="x">
            <option :value="-1">{{ needsX ? '请选择数值 X 列' : '使用行索引' }}</option>
            <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="takenElsewhere(index, 'x')">{{ column.name }}</option>
          </select></label>
          <template v-if="needsXYZ">
            <label>Y 列<select v-model="xyzY" aria-describedby="plot-role-hint">
              <option :value="-1">请选择数值 Y 列</option>
              <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="index === xyzZ || takenElsewhere(index, 'series')">{{ column.name }}</option>
            </select></label>
            <label>Z 列<select v-model="xyzZ" aria-describedby="plot-role-hint">
              <option :value="-1">请选择数值 Z 列</option>
              <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="index === xyzY || takenElsewhere(index, 'series')">{{ column.name }}</option>
            </select></label>
          </template>
          <Phase3VariablePicker v-else compact :columns="columns" :sheet-name="source"
            :roles="[{ id: 'series', label: seriesLabel, multiple: true, orderMatters: true, required: true,
              eligible: (_, i) => eligibleSeries(i),
              hint: measuredComparison && comparisonTimes.length ? '日期时间或时间差请先转换为经过时间（如秒）。' : undefined }]"
            :selections="{ series: ys }" @assign="(_, indices) => ys = indices" />
          <LineAxesEditor v-if="kind === 'line'" v-model="lineAxes" :series="lineNames"
            :unavailable="panelMode !== 'none'" :logy="options.logy" />
          <p v-if="lineMulti && group >= 0" class="role-hint">同一 Y 变量的各组曲线共用其指定纵轴。</p>
          <h3 v-if="['line', 'scatter', 'bar', 'barh', 'area', 'hist', 'kde', 'hexbin', 'scatter_matrix'].includes(kind)">图形类型选项</h3>
          <label v-if="kind === 'hist' || kind === 'hexbin'">分箱数<input v-model.number="options.bins" type="number" min="1" max="200" required></label>
          <label v-if="kind === 'line' || kind === 'kde'">线宽<input v-model.number="options.linewidth" type="number" min="0.1" max="20" step="0.1" required></label>
          <label v-if="kind === 'line' || kind === 'kde'">线型<select v-model="options.linestyle">
            <option value="-">实线</option><option value="--">虚线</option>
            <option value="-.">点划线</option><option value=":">点线</option>
          </select></label>
          <DistributionOptions v-if="editableDistribution" :method="'builder_' + kind"
            :initial="distributionDraft" :can-fit="canFit" :disabled="!!rolePrompt || saving"
            :request="() => ({ ...builderRequest(), method: 'builder_' + kind })" @apply="setDistribution" />
          <p v-else-if="barKind" class="role-hint">分面或原始分组叠图仅保存静态图。使用无分组单图或按组均值可编辑排序和标签。</p>
          <p v-else-if="kind === 'hist' || kind === 'box'" class="role-hint">分面仅保存静态图。切回单图可恢复图形参数。</p>
          <LineGuides v-if="kind === 'line' && panelMode === 'none'" v-model="guides" :request="builderRequest"
            :axis-ids="guideAxes" :disabled="!!rolePrompt || saving" />
          <p v-else-if="kind === 'line'" class="role-hint">分面仅保存静态图。工艺线与移动平均只用于单图，切回单图可恢复设置。</p>
          <ScatterTrends v-if="kind === 'scatter'" v-model="scatterFits" :request="builderRequest"
                         :disabled="!!rolePrompt || saving" />
          <label v-if="kind === 'scatter'">标记大小<input v-model.number="options.markersize" type="number" min="0.1" max="50" step="0.1" required></label>
          <label v-if="kind === 'line' || kind === 'scatter'">标记<select v-model="options.marker">
            <option value="">默认</option>
            <option v-for="symbol in ['o', 's', '^', '+', 'x', '.']" :key="symbol">{{ symbol }}</option>
          </select></label>

          <div v-if="['bar', 'barh', 'area', 'hist'].includes(kind)" class="plot-checks">
            <label><input v-model="options.stacked" type="checkbox"> 堆叠</label>
          </div>
          <h3 v-if="usesGroup">分组与子图</h3>
          <label v-if="usesGroup">{{ kind === 'radviz' ? '分类列' : '分组列' }}<select v-model="group">
            <option :value="-1">无</option>
            <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="takenElsewhere(index, 'group')">{{ column.name }}</option>
          </select></label>
          <label v-if="usesGroup && group >= 0 && kind !== 'radviz'">第二分组列<select v-model="group2">
            <option :value="-1">无</option>
            <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="takenElsewhere(index, 'group2')">{{ column.name }}</option>
          </select></label>

          <label v-if="usesGroup && kind !== 'radviz'">子图方式<select v-model="panelMode" :disabled="groupedFacetsOnly || lineMulti" :title="lineMulti ? '双／多 Y 轴用于单图' : ''">
            <option value="none">单图</option>
            <option value="group" :disabled="group < 0">按组分面</option>
            <option value="series" :disabled="!canFacetSeries">按 Y 列分面</option>
          </select></label>
          <p v-if="groupedFacetsOnly" class="role-hint">此图形按分组分别绘制，每组一个子图。</p>
          <label v-if="panelMode !== 'none'">每行子图数<input v-model.number="options.panel_columns" type="number" min="1" max="6" required></label>
          <div v-if="panelMode !== 'none' || (group >= 0 && groupMeanKinds.includes(kind))" class="plot-checks">
            <label v-if="panelMode !== 'none'"><input v-model="options.sharex" type="checkbox"> 共享 X 轴</label>
            <label v-if="panelMode !== 'none'"><input v-model="options.sharey" type="checkbox"> 共享 Y 轴</label>
            <label v-if="group >= 0 && panelMode !== 'group' && groupMeanKinds.includes(kind)">
              <input v-model="options.group_mean" type="checkbox"> 显示各组均值</label>
          </div>

          <details v-if="hasAxes" class="plot-fold"><summary>坐标轴</summary>
          <label>X 轴标签<input v-model="options.xlabel"></label>
          <label v-if="!lineMulti">Y 轴标签<input v-model="options.ylabel"></label>
            <div class="plot-checks">
            <label><input v-model="options.showxlabels" type="checkbox"> 显示 X 轴刻度标签</label>
            <label><input v-model="options.showylabels" type="checkbox"> 显示 Y 轴刻度标签</label>
              <label><input v-model="options.logx" type="checkbox"> X 轴采用对数刻度</label>
              <label><input v-model="options.logy" type="checkbox"> Y 轴采用对数刻度</label>
            </div>
            <fieldset v-for="axis in (lineMulti ? axes.slice(0, 1) : axes)" :key="axis.name" class="plot-axis-group">
              <legend>{{ axis.name }}范围与刻度</legend>
              <div class="plot-axis-grid">
                <label v-for="key in axis.bounds" :key="key">{{ axisFields[key] }}
                  <input v-model.number="axisOptions[key]" type="number" step="any">
                </label>
              </div>
              <label>{{ axisFields[axis.step] }}
                <input v-model.number="axisOptions[axis.step]" type="number" step="any" :disabled="options[axis.log]"
                       :aria-describedby="options[axis.log] ? `plot-${axis.step}-hint` : undefined">
              </label>
              <p v-if="options[axis.log]" :id="`plot-${axis.step}-hint`" class="role-hint axis-step-hint">对数刻度不使用固定刻度间隔。</p>
            </fieldset>
            <label>刻度字号<input v-model.number="options.fontsize" type="number" min="6" max="30" required></label>
            <label>刻度旋转角度<input v-model.number="options.rotate" type="number" min="-90" max="90" required></label>
          </details>
          <details class="plot-fold"><summary>外观</summary>
          <label>标题<input v-model="options.title"></label>
          <label>不透明度<input v-model.number="options.alpha" type="number" min="0.05" max="1" step="0.05" required></label>
          <label>配色<select v-model="options.colormap">
            <option value="">默认</option>
            <option value="viridis">Viridis</option><option value="plasma">Plasma</option>
            <option value="coolwarm">Coolwarm</option><option value="Spectral">Spectral</option>
          </select></label>
          <div class="plot-checks">
            <label><input v-model="options.legend" type="checkbox"> 显示图例</label>
            <label><input v-model="options.grid" type="checkbox"> 显示网格</label>
          </div>

          </details>
        </aside>
        <section class="plot-stage" aria-label="图形预览">
          <p v-if="error" role="alert" class="error">{{ error }}</p>
          <p v-else-if="busy" class="plot-status" role="status">正在更新预览</p>
          <p v-else-if="!png" class="plot-status">{{ rolePrompt || roleHint }}</p>
          <img v-if="png" class="plot-preview" :src="`data:image/png;base64,${png}`" alt="预览图">
        </section>
      </div>
      <footer class="dialog-actions">
        <label v-if="selectionRows" class="plot-scope" :title="source">取数范围
          <select v-model="selectionOnly" :disabled="saving">
            <option :value="false">{{ viewLabel }}全部 {{ sheet?.rows.toLocaleString() }} 行</option>
            <option :value="true">{{ viewLabel }}选区：第 {{ selectionRows[0] + 1 }}–{{ selectionRows[0] + selectionRows[1] }} 行（{{ selectionRows[1].toLocaleString() }} 行）</option>
          </select>
        </label>
        <span v-else class="plot-scope" :title="source">取数范围：{{ viewLabel }}全部 {{ inputCount.toLocaleString() }} 行</span>
        <button type="button" :disabled="saving" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="busy || !!rolePrompt" @click="render(false)">预览</button>
        <button class="primary" :disabled="busy || !!rolePrompt">确认图形</button>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
dialog { width: min(1320px, 96vw); height: min(86vh, 780px); max-height: 92dvh; overflow: hidden; }
.plot-workbench form { height: 100%; min-height: 0; gap: 0; }
.plot-workbench h2 { flex: 0 0 auto; }
.plot-body { display: grid; grid-template-columns: minmax(320px, 360px) minmax(0, 1fr); gap: 14px;
  flex: 1 1 auto; min-height: 0; overflow: hidden; }
.plot-panel { min-width: 0; min-height: 0; overflow: auto; padding-right: 12px;
  border-right: 1px solid var(--ui-border); display: flex; flex-direction: column; gap: 8px; }
.plot-panel h3 { margin: 2px 0 0; font-size: 12px; font-weight: 600; color: var(--ui-text-muted); }
.plot-panel h3:not(:first-child) { margin-top: 6px; padding-top: 8px; border-top: 1px solid var(--ui-border); }
.plot-panel label { grid-template-columns: var(--ui-field-label) minmax(0, 1fr); }
.plot-fold { border-top: 1px solid var(--ui-border); padding-top: 6px; }
.plot-fold summary { display: list-item; list-style: revert; cursor: pointer; font-weight: 600; }
.plot-fold summary::-webkit-details-marker { display: revert; }
.plot-fold[open] > :not(summary) { margin-top: 6px; }
.plot-checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 2px 10px; }
.plot-checks label { display: flex; align-items: center; gap: 7px; min-height: 26px; }
.plot-axis-group { grid-template-columns: minmax(0, 1fr); }
.axis-step-hint { overflow-wrap: anywhere; }
.plot-axis-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--ui-row-gap) var(--ui-col-gap); }
.plot-axis-grid label { grid-template-columns: 1fr; gap: 4px; }
.plot-stage { display: grid; place-items: center; min-width: 0; min-height: 0; overflow: hidden;
  background: var(--paper); border: 1px solid var(--ui-border); border-radius: var(--ui-radius-panel); padding: 10px; }
.plot-preview { display: block; width: 100%; height: 100%; object-fit: contain; margin: auto; }
.role-hint, .plot-status { margin: 0; color: var(--ui-text-muted); }
.plot-workbench .plot-scope { display: flex; align-items: center; gap: 6px; margin-right: auto;
  min-width: 0; max-width: 100%; font-size: 12px; color: var(--ui-text-secondary); }
.plot-scope select { width: auto; min-width: 0; max-width: 100%; }
/* The shared sticky footer uses negative side margins for full-bleed; inside a
   fixed-height workbench that extra height must not push the dialog over. */
.plot-workbench footer { position: static; margin: 0; padding: 10px 0 12px; flex: 0 0 auto; }
@media (max-width: 900px) {
  dialog { height: 92dvh; }
  .plot-body { display: flex; flex-direction: column; gap: 10px; height: auto; overflow-y: auto;
    overscroll-behavior: contain; }
  .plot-panel { border-right: 0; padding-right: 0; overflow: visible; flex: 0 0 auto; }
  .plot-stage { flex: 0 0 auto; min-height: 320px; }
}
@media (max-height: 480px) {
  dialog { height: 96dvh; max-height: 96dvh; }
  .plot-stage { min-height: 240px; }
}
</style>
