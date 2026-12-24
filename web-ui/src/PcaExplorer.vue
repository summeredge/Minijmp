<script setup lang="ts">
import { ref, watch } from 'vue'
import { desktop, type ChartData, type Dataset, type ParameterValue } from './bridge'
import ScatterPlot from './ScatterPlot.vue'
import PlotSelection from './PlotSelection.vue'

const emit = defineEmits<{ run: [name: string, parameters: Record<string, ParameterValue>];
  created: [sheet: import('./bridge').NewSheet]; locate: [name: string, row: number] }>()
defineProps<{ datasets: Dataset[] }>()
const dialog = ref<HTMLDialogElement>()
const scatter = ref<InstanceType<typeof ScatterPlot>>()
const sheet = ref('')
const projectionSheet = ref('')
const model = ref<{ columns: string[]; n_components: number }>()
const chart = ref<ChartData & { source_rows: string; source?: string; source_snapshot?: string }>()
const training = ref(true)
const missing = ref('error')
const kind = ref('sample')
const statistic = ref('q')
const variable = ref('')
const pcx = ref(1)
const pcy = ref(2)
const row = ref(1)
const shape = ref('rectangle')
const group = ref<'A' | 'B'>('A')
const regions = ref<Partial<Record<'A' | 'B', { bounds: number[]; geometry: string }>>>({})
const loading = ref(false)
const error = ref('')

watch([model, training, projectionSheet, missing, pcx, pcy, dialog], async (_, __, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  chart.value = undefined
  regions.value = {}
  row.value = 1
  error.value = ''
  if (!model.value || model.value.n_components < 2 || pcx.value === pcy.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const result = await (await desktop()).pca_score_chart(
      training.value ? sheet.value : projectionSheet.value, training.value, [pcx.value, pcy.value], missing.value)
    if (current) chart.value = result
  } catch (reason) {
    if (current) error.value = (reason as Error).message || String(reason)
  } finally {
    if (current) loading.value = false
  }
})

function selectRegion(which: 'A' | 'B') {
  group.value = which
  scatter.value?.selectRegion()
}

function saveRegion(bounds: number[]) {
  if (bounds[0] < bounds[1] && bounds[2] < bounds[3]) {
    regions.value[group.value] = { bounds, geometry: shape.value }
  }
}

async function locateSample() {
  const current = chart.value
  if (!current?.source || !current.source_snapshot) return
  loading.value = true
  error.value = ''
  try {
    const raw = atob(current.source_rows)
    const offset = (row.value - 1) * 4
    const number = raw.charCodeAt(offset) + 256 * raw.charCodeAt(offset + 1)
      + 65536 * raw.charCodeAt(offset + 2) + 16777216 * raw.charCodeAt(offset + 3)
    const position = await (await desktop()).pca_source_row(current.source, current.source_snapshot, number)
    emit('locate', current.source, position)
    dialog.value?.close()
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

function submit() {
  emit('run', training.value ? sheet.value : projectionSheet.value, {
    kind: kind.value, statistic: statistic.value, variable: variable.value, missing: missing.value,
    selection: JSON.stringify({
      training: training.value, row: row.value, components: [pcx.value, pcy.value], ...regions.value,
    }),
  })
  dialog.value?.close()
}

function open(name: string, info: { columns: string[]; n_components: number }) {
  sheet.value = name
  projectionSheet.value = name
  model.value = info
  variable.value = info.columns[0]
  pcx.value = 1
  pcy.value = 2
  kind.value = 'sample'
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="pca-explorer-title"
          @cancel.prevent="dialog?.close()">
    <form @submit.prevent="submit">
      <h2 id="pca-explorer-title">PCA 样本探索</h2>
      <div class="paired-fields">
        <label>样本来源
          <select v-model="training"><option :value="true">建模样本</option><option :value="false">投影样本</option></select>
        </label>
        <label v-if="!training">投影工作表
          <select v-model="projectionSheet">
            <option v-for="target in datasets" :key="target.name" :value="target.name">{{ target.name }}</option>
          </select>
        </label>
        <label v-if="!training">缺失值
          <select v-model="missing"><option value="error">报错</option><option value="drop">跳过</option></select>
        </label>
        <label>操作
          <select v-model="kind">
            <option value="sample">单样本贡献</option><option value="variable">单变量残差贡献</option>
            <option v-if="(model?.n_components ?? 0) > 1" value="compare">A/B 选区对比</option>
          </select>
        </label>
        <label v-if="kind !== 'variable'">贡献指标
          <select v-model="statistic"><option value="q">Q 残差</option><option value="t2">T²</option></select>
        </label>
        <label v-if="kind === 'sample'">有效样本序号
          <input v-model.number="row" type="number" min="1" :max="chart?.count" required>
        </label>
        <label v-if="kind === 'variable'">变量
          <select v-model="variable"><option v-for="name in model?.columns" :key="name">{{ name }}</option></select>
        </label>
      </div>
      <template v-if="(model?.n_components ?? 0) > 1">
        <div class="paired-fields">
          <label>横轴 <select v-model="pcx"><option v-for="pc in model?.n_components" :key="pc" :value="pc" :disabled="pc === pcy">PC{{ pc }}</option></select></label>
          <label>纵轴 <select v-model="pcy"><option v-for="pc in model?.n_components" :key="pc" :value="pc" :disabled="pc === pcx">PC{{ pc }}</option></select></label>
          <label v-if="kind === 'compare'">选区形状
            <select v-model="shape"><option value="rectangle">矩形</option><option value="ellipse">椭圆</option></select>
          </label>
        </div>
        <div v-if="kind === 'compare'" class="dialog-actions">
          <button type="button" :disabled="!chart" @click="selectRegion('A')">{{ regions.A ? '重选 A 区' : '框选 A 区' }}</button>
          <button type="button" :disabled="!chart" @click="selectRegion('B')">{{ regions.B ? '重选 B 区' : '框选 B 区' }}</button>
          <button type="button" :disabled="!regions.A && !regions.B" @click="regions = {}">清除选区</button>
        </div>
        <ScatterPlot v-if="chart" ref="scatter" :data="chart" selectable class="pca-score"
                     @point="row = $event + 1" @region="saveRegion" />
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">关闭</button>
        <PlotSelection v-if="chart?.source && chart.source_snapshot && kind !== 'compare'"
          :source="{kind: 'pca', name: chart.source, snapshot: chart.source_snapshot}"
          :target="() => scatter?.plotTarget()" @created="dialog?.close(); emit('created', $event)" />
        <button v-if="kind === 'sample' && chart?.source" type="button"
                :disabled="loading || row < 1 || row > chart.count"
                @click="locateSample">定位来源行</button>
        <button class="primary" :disabled="loading || !!error || (kind === 'compare' && (!regions.A || !regions.B))">计算</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.pca-score { height: 300px; min-height: 300px; width: 100%; }
</style>
