<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type Column } from './bridge'

const props = defineProps<{ columns: Column[] }>()
const emit = defineEmits<{ saved: [index: number] }>()
const dialog = ref<HTMLDialogElement>()
const source = ref('')
const rows = ref<[number, number] | null>(null)
const kind = ref('line')
const x = ref(-1)
const ys = ref<number[]>([])
const group = ref(-1)
const options = ref({ title: '', xlabel: '', ylabel: '', bins: 20, legend: true, grid: false,
  logx: false, logy: false, stacked: false, alpha: 0.8, linewidth: 1.5, marker: '' })
const axisFields = {
  xmin: 'X 轴下限', xmax: 'X 轴上限', xstep: 'X 轴刻度间隔',
  ymin: 'Y 轴下限', ymax: 'Y 轴上限', ystep: 'Y 轴刻度间隔',
} as const
const axisOptions = ref<Record<keyof typeof axisFields, number | ''>>({
  xmin: '', xmax: '', xstep: '', ymin: '', ymax: '', ystep: '',
})
const png = ref('')
const error = ref('')
const busy = ref(false)
const kinds = {
  line: '折线图', scatter: '散点图', bar: '柱形图', barh: '条形图', pie: '饼图', hist: '直方图',
  box: '箱线图', violin: '小提琴图', dot: '点图', heatmap: '热图', area: '面积图', hexbin: '六边形分箱图',
  contour: '等高线图', imshow: '插值图像', kde: '密度图', surface: '三维曲面图', wireframe: '三维线框图',
  '3d_scatter': '三维散点图', '3d_bar': '三维柱形图', scatter_matrix: '散点矩阵', radviz: '径向可视化',
}

function open(name: string, selection?: { row: number; height: number; column: number; width: number }) {
  source.value = name
  rows.value = selection ? [selection.row, selection.height] : null
  x.value = group.value = -1
  ys.value = selection
    ? Array.from({ length: selection.width }, (_, index) => selection.column + index)
    : props.columns.length ? [0] : []
  png.value = error.value = ''
  dialog.value?.showModal()
}

async function render(save: boolean) {
  busy.value = true
  error.value = ''
  const roles = { x: x.value < 0 ? null : x.value, group: group.value < 0 ? null : group.value, ys: [...ys.value] }
  const settings = { ...options.value, ...Object.fromEntries(
    Object.entries(axisOptions.value).map(([key, value]) => [
      key, kind.value === 'pie' || value === ''
        || (key === 'xstep' && options.value.logx) || (key === 'ystep' && options.value.logy) ? null : value,
    ]),
  ) }
  try {
    const api = await desktop()
    png.value = await api.preview_plot_builder(source.value, rows.value, kind.value, roles.x, roles.ys, roles.group, settings)
    if (save) {
      const columns = [roles.x, ...roles.ys, roles.group].filter((index): index is number => index !== null)
      const index = await api.save_plot_builder(source.value, columns, { ...settings, kind: kind.value,
        rows: rows.value?.join(',') ?? '', x: roles.x, group: roles.group }, png.value)
      dialog.value?.close()
      emit('saved', index)
    }
  } catch (failure) {
    png.value = ''
    error.value = (failure as Error).message ?? String(failure)
  } finally {
    busy.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" @cancel="busy && $event.preventDefault()">
    <form @submit.prevent="render(true)" @input="png = ''">
      <h2>通用绘图器</h2>
      <fieldset :disabled="busy" class="plot-controls">
        <label>图形类型<select v-model="kind">
          <option v-for="(label, value) in kinds" :key="value" :value="value">{{ label }}</option>
        </select></label>
        <label>X 列<select v-model="x">
          <option :value="-1">使用行索引／无</option>
          <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
        </select></label>
        <label>Y 列<select v-model="ys" multiple size="4" required>
          <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
        </select></label>
        <label>分组列<select v-model="group">
          <option :value="-1">无</option>
          <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
        </select></label>
        <label>标题<input v-model="options.title"></label>
        <label>X 轴标签<input v-model="options.xlabel"></label>
        <label>Y 轴标签<input v-model="options.ylabel"></label>
        <label v-if="kind === 'hist' || kind === 'hexbin'">分箱数<input v-model.number="options.bins" type="number" min="1" max="200" required></label>
        <label>不透明度<input v-model.number="options.alpha" type="number" min="0.05" max="1" step="0.05" required></label>
        <label><input v-model="options.legend" type="checkbox"> 显示图例</label>
        <label><input v-model="options.grid" type="checkbox"> 显示网格</label>
        <label v-if="kind === 'line' || kind === 'kde'">线宽<input v-model.number="options.linewidth" type="number" min="0.1" max="20" step="0.1" required></label>
        <label v-if="kind === 'line' || kind === 'scatter'">标记<select v-model="options.marker">
          <option value="">默认</option>
          <option v-for="symbol in ['o', 's', '^', '+', 'x', '.']" :key="symbol">{{ symbol }}</option>
        </select></label>
        <label v-if="['bar', 'barh', 'area', 'hist'].includes(kind)"><input v-model="options.stacked" type="checkbox"> 堆叠</label>
        <template v-if="kind !== 'pie'">
          <label><input v-model="options.logx" type="checkbox"> X 轴采用对数刻度</label>
          <label><input v-model="options.logy" type="checkbox"> Y 轴采用对数刻度</label>
          <label v-for="(label, key) in axisFields" :key="key">{{ label }}
            <input v-model.number="axisOptions[key]" type="number" step="any"
                   :disabled="(key === 'xstep' && options.logx) || (key === 'ystep' && options.logy)">
          </label>
        </template>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <img v-if="png" class="plot-preview" :src="`data:image/png;base64,${png}`" alt="预览图">
      <footer>
        <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="busy || !ys.length" @click="render(false)">预览</button>
        <button class="primary" :disabled="busy || !ys.length">确认图形</button>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
dialog { width: min(760px, 92vw); }
.plot-controls { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; border: 0; padding: 0; }
.plot-preview { display: block; max-width: 100%; max-height: 42vh; margin: auto; }
</style>
