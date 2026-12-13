<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import type { ChartStyle } from './bridge'
import ScatterTrends from './ScatterTrends.vue'
import LineGuides from './LineGuides.vue'
import LineAxesEditor from './LineAxesEditor.vue'
import { defaultLineAxes, lineAxesError, selectedGuides, selectedLineAxes } from './lineAxes'

const props = defineProps<{
  open: boolean
  title: string
  mode: 'matplotlib' | 'scatter' | 'trend' | 'line'
  seriesNames?: string[]
  initial?: ChartStyle | null
  dated?: boolean
  lineSeries?: Record<string, string>
  lineLogy?: boolean
  scatterTarget?: { index: number; result_id: string; figure_token: string }
  busy?: boolean
  error?: string
}>()
const emit = defineEmits<{ close: []; apply: [style: ChartStyle] }>()
const draft = reactive<ChartStyle>({})
const local = reactive<Record<string, ChartStyle>>({})
const selectedSeries = defineModel<string>({ default: '' })
const dialog = ref<HTMLDialogElement>()
watch(() => props.open, async () => {
  await nextTick()
  const element = dialog.value
  if (element && props.open && !element.open) element.showModal()
  else if (element?.open && !props.open) element.close()
}, { immediate: true })
async function nativeClose() {
  // WebView2 queues the native close event; an older close must not cancel a
  // modal already reopened for another figure.
  await nextTick()
  if (props.open && dialog.value && !dialog.value.open) emit('close')
}
function clone(value: ChartStyle | null | undefined): ChartStyle {
  return value ? JSON.parse(JSON.stringify(value)) as ChartStyle : {}
}
watch(() => props.open, open => {
  if (!open) return
  const base = clone(props.initial)
  Object.keys(draft).forEach(key => delete draft[key as keyof ChartStyle])
  Object.assign(draft, base)
  Object.keys(local).forEach(key => delete local[key])
  for (const [name, value] of Object.entries(base.series_styles ?? {})) local[name] = clone(value)
  selectedSeries.value = ''
}, { immediate: true })
const active = computed<ChartStyle & Record<string, unknown>>(() => selectedSeries.value ? (local[selectedSeries.value] ??= {}) as ChartStyle & Record<string, unknown> : draft as ChartStyle & Record<string, unknown>)
const seriesOptions = computed(() => props.seriesNames ?? [])
const isScatter = computed(() => props.mode === 'scatter')
const isTrend = computed(() => props.mode === 'trend')
const isLine = computed(() => props.mode === 'line')
const axisSettings = computed({
  get: () => draft.line_axes ?? defaultLineAxes(),
  set: value => { draft.line_axes = value },
})
const guideAxes = computed(() => isLine.value
  ? Object.values(selectedLineAxes(axisSettings.value, props.lineSeries ?? {}).assignments) : undefined)
const axisError = computed(() => isLine.value && lineAxesError(axisSettings.value, props.lineSeries ?? {}, props.lineLogy))
// Matplotlib lines/collections accept marker names like 'o', 's', 'D', '^',
// '+'; ECharts accepts 'circle', 'rect', 'diamond', 'triangle', 'pin', 'arrow'.
// Map the dialog's Chinese labels to the token each renderer expects.
const markerValues = computed(() => isScatter.value || isTrend.value
  ? { circle: '圆形', rect: '方形', diamond: '菱形', triangle: '三角形', pin: '定位针', arrow: '箭头', none: '无标记' }
  : { o: '圆形', s: '方形', D: '菱形', '^': '三角形', '+': '十字', none: '无特殊标记' })
const markerModel = computed({
  get: () => active.value.marker ?? '',
  set: (value: string) => {
    active.value.marker = value || undefined
  },
})
// A native color input shows black when the model value is empty, so only
// copy a color into the applied style after the user has touched it. A
// stored color still round-trips through the draft.
const colorTouched = reactive<Record<string, boolean>>({})
watch(() => props.open, open => {
  if (!open) return
  for (const key of Object.keys(colorTouched)) delete colorTouched[key]
  if (draft.color) colorTouched['__main__'] = true
  for (const [name, value] of Object.entries(local)) if (value.color) colorTouched[name] = true
}, { immediate: true })
function markColorTouched() {
  colorTouched[selectedSeries.value || '__main__'] = true
}
function cleanStyle() {
  const out: ChartStyle = { ...draft }
  if (out.line_guides) out.line_guides = selectedGuides(out.line_guides, guideAxes.value)
  if (isLine.value) out.line_axes = selectedLineAxes(axisSettings.value, props.lineSeries ?? {}, props.lineLogy)
  // A cleared number input yields '' (or NaN through v-model.number); both
  // mean "keep the original value" rather than an invalid style payload.
  const numeric = ['line_width', 'marker_size', 'opacity', 'x_min', 'x_max', 'y_min', 'y_max'] as const
  for (const key of numeric) {
    const value = (out as Record<string, unknown>)[key]
    if (value === '' || (typeof value === 'number' && !Number.isFinite(value))) delete out[key]
  }
  // Unchecked boxes emit false only when the user actually toggled them via
  // the draft's initial value; a stored false must round-trip, and an
  // untouched undefined must stay absent rather than becoming a forced off.
  for (const key of ['legend', 'grid'] as const) {
    if (out[key] === undefined) delete out[key]
  }
  if (!colorTouched['__main__']) delete out.color
  const series: Record<string, ChartStyle> = {}
  for (const [name, value] of Object.entries(local)) {
    const clean = Object.fromEntries(Object.entries(value).filter(([key, item]) =>
      item !== undefined && item !== '' && item !== null
      && !(typeof item === 'number' && !Number.isFinite(item))
      && !(key === 'color' && !colorTouched[name]))) as ChartStyle
    if (Object.keys(clean).length) series[name] = clean
  }
  if (Object.keys(series).length) out.series_styles = series
  for (const key of ['title', 'xlabel', 'ylabel', 'color', 'line_style', 'marker'] as const) {
    if (out[key] === '') delete out[key]
  }
  if (isScatter.value) {
    delete out.line_style; delete out.line_width
    for (const value of Object.values(out.series_styles ?? {})) { delete value.line_style; delete value.line_width }
  }
  if (isTrend.value) {
    // Trend series carry their own axis names; a single ylabel override
    // would be ambiguous, so keep only the shared axes bounds.
    delete out.ylabel
  }
  return out
}
function savedRequest() {
  const style = cleanStyle()
  delete style.trendlines
  delete style.line_guides
  return { mode: 'saved', ...props.scatterTarget, style }
}
function apply() {
  if (!props.busy && !axisError.value) emit('apply', cleanStyle())
}
</script>

<template>
  <dialog ref="dialog" class="chart-options-dialog" aria-labelledby="chart-options-title"
          @cancel.prevent="!busy && emit('close')" @close="nativeClose">
    <form @submit.prevent="apply">
      <h2 id="chart-options-title">{{ title }}</h2>
      <label v-if="seriesOptions.length > 1">对象
        <select v-model="selectedSeries">
          <option value="">全部系列</option>
          <option v-for="name in seriesOptions" :key="name" :value="name">{{ name }}</option>
        </select>
      </label>
      <label>标题 <input v-model="draft.title" type="text" placeholder="保持原标题"></label>
      <label>横轴名 <input v-model="draft.xlabel" type="text" placeholder="保持原横轴名"></label>
      <label v-if="!isTrend && !isLine">纵轴名 <input v-model="draft.ylabel" type="text" placeholder="保持原纵轴名"></label>
      <div class="analysis-grid chart-options-grid">
        <label>颜色 <input v-model="active.color" type="color" @input="markColorTouched"></label>
        <label v-if="!isScatter">线宽 <input v-model.number="active.line_width" type="number" min="0.5" max="8" step="0.5"></label>
        <label v-if="!isScatter">线型
          <select v-model="active.line_style">
            <option value="">保持原线型</option><option value="solid">实线</option>
            <option value="dashed">虚线</option><option value="dotted">点线</option>
          </select>
        </label>
        <label>标记形状
          <select v-model="markerModel">
            <option value="">保持原标记</option>
            <option v-for="(label, value) in markerValues" :key="value" :value="value">{{ label }}</option>
          </select>
        </label>
        <label v-if="props.mode !== 'matplotlib'">标记大小 <input v-model.number="active.marker_size" type="number" min="1" max="30" step="1"></label>
        <label>透明度 <input v-model.number="active.opacity" type="number" min="0.05" max="1" step="0.05"></label>
        <template v-if="!selectedSeries">
          <label v-if="!isLine || !dated">{{ dated ? 'x 下限（Unix 毫秒）' : 'x 下限' }} <input v-model.number="draft.x_min" type="number" step="any" placeholder="自动"></label>
          <label v-if="!isLine || !dated">{{ dated ? 'x 上限（Unix 毫秒）' : 'x 上限' }} <input v-model.number="draft.x_max" type="number" step="any" placeholder="自动"></label>
          <label v-if="!isLine">y 下限 <input v-model.number="draft.y_min" type="number" step="any" placeholder="自动"></label>
          <label v-if="!isLine">y 上限 <input v-model.number="draft.y_max" type="number" step="any" placeholder="自动"></label>
        </template>
        <label class="checkbox"><input v-model="draft.legend" type="checkbox">显示图例</label>
        <label class="checkbox"><input v-model="draft.grid" type="checkbox">显示网格</label>
      </div>
      <ScatterTrends v-if="isScatter" v-model="draft.trendlines" :request="savedRequest" :disabled="busy"
                     :initial-series="seriesOptions.indexOf(selectedSeries)" />
      <LineAxesEditor v-if="isLine" v-model="axisSettings" :series="lineSeries ?? {}"
        :logy="lineLogy" :busy="busy" show-single-settings />
      <LineGuides v-if="isLine || isTrend" v-model="draft.line_guides" :request="savedRequest"
        :axis-ids="guideAxes" :disabled="busy || !!axisError" />
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <p v-if="isScatter">趋势线基于绘图时的散点，不读取工作表的新值；取消不会改变原图。</p>
      <p v-else>仅修改图形显示，不重新计算统计结果；取消不会改变图形。</p>
      <div class="dialog-actions">
        <button type="button" :disabled="busy" @click="emit('close')">取消</button>
        <button type="submit" class="primary" :disabled="busy || !!axisError">应用到图形</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.chart-options-dialog { width: min(560px, 95vw); }
.chart-options-dialog form { display: grid; gap: 8px; }
.chart-options-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
</style>

