<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import type { ChartStyle } from './bridge'

const props = defineProps<{
  open: boolean
  title: string
  mode: 'matplotlib' | 'scatter' | 'trend'
  seriesNames?: string[]
  initial?: ChartStyle | null
}>()
const emit = defineEmits<{ close: []; apply: [style: ChartStyle] }>()
const draft = reactive<ChartStyle>({})
const local = reactive<Record<string, ChartStyle>>({})
const selectedSeries = defineModel<string>({ default: '' })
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
function apply() {
  const out: ChartStyle = { ...draft }
  const series: Record<string, ChartStyle> = {}
  for (const [name, value] of Object.entries(local)) {
    const clean = Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined && item !== '' && item !== null)) as ChartStyle
    if (Object.keys(clean).length) series[name] = clean
  }
  if (Object.keys(series).length) out.series_styles = series
  for (const key of ['title', 'xlabel', 'ylabel', 'color', 'line_style', 'marker'] as const) {
    if (out[key] === '') delete out[key]
  }
  emit('apply', out)
}
</script>

<template>
  <dialog class="chart-options-dialog" :open="open" aria-labelledby="chart-options-title">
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
      <label v-if="!isTrend">纵轴名 <input v-model="draft.ylabel" type="text" placeholder="保持原纵轴名"></label>
      <div class="analysis-grid chart-options-grid">
        <label>颜色 <input v-model="active.color" type="color"></label>
        <label v-if="!isScatter">线宽 <input v-model.number="active.line_width" type="number" min="0.5" max="8" step="0.5"></label>
        <label v-if="!isScatter">线型
          <select v-model="active.line_style">
            <option value="">保持原线型</option><option value="solid">实线</option>
            <option value="dashed">虚线</option><option value="dotted">点线</option>
          </select>
        </label>
        <label>标记形状
          <select v-model="active.marker">
            <option value="">保持原标记</option><option value="circle">圆形</option>
            <option value="square">方形</option><option value="diamond">菱形</option>
            <option value="triangle">三角形</option><option value="cross">十字</option>
          </select>
        </label>
        <label>标记大小 <input v-model.number="active.marker_size" type="number" min="1" max="30" step="1"></label>
        <label>透明度 <input v-model.number="active.opacity" type="number" min="0.05" max="1" step="0.05"></label>
        <label>x 下限 <input v-model.number="active.x_min" type="number" step="any" placeholder="自动"></label>
        <label>x 上限 <input v-model.number="active.x_max" type="number" step="any" placeholder="自动"></label>
        <label v-if="!isTrend">y 下限 <input v-model.number="active.y_min" type="number" step="any" placeholder="自动"></label>
        <label v-if="!isTrend">y 上限 <input v-model.number="active.y_max" type="number" step="any" placeholder="自动"></label>
        <label class="checkbox"><input v-model="draft.legend" type="checkbox">显示图例</label>
        <label class="checkbox"><input v-model="draft.grid" type="checkbox">显示网格</label>
      </div>
      <p>仅修改图形显示，不重新计算统计结果；取消不会改变图形。</p>
      <div class="dialog-actions">
        <button type="button" @click="emit('close')">取消</button>
        <button type="submit" class="primary">应用到图形</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.chart-options-dialog { width: min(560px, 95vw); }
.chart-options-dialog form { display: grid; gap: 8px; }
.chart-options-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
</style>

