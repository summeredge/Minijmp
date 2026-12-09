<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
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

function open(name: string, selection?: { row: number; height: number; column: number; width: number }) {
  source.value = name
  rows.value = selection ? [selection.row, selection.height] : null
  x.value = group.value = group2.value = -1
  options.value.panels = 'none'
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
  if (!dialog.value?.open || !ys.value.length) return
  png.value = error.value = ''
  refresh = setTimeout(() => {
    if (!busy.value && dialog.value?.open && dialog.value.querySelector('form')?.checkValidity()) void render(false)
  }, 220)
}

watch([kind, x, ys, group, group2, options, axisOptions], schedulePreview, { deep: true })
onUnmounted(cancelPreview)

async function render(save: boolean) {
  cancelPreview()
  const request = revision
  busy.value = true
  saving.value = save
  error.value = ''
  const roles = { x: x.value < 0 ? null : x.value, group: group.value < 0 ? null : group.value, ys: [...ys.value] }
  const secondGroup = group.value >= 0 && group2.value >= 0 && kind.value !== 'radviz' ? group2.value : null
  const settings = { ...options.value, group2: secondGroup,
    group_mean: options.value.group_mean && group.value >= 0 && options.value.panels !== 'group'
      && groupMeanKinds.includes(kind.value),
    ...Object.fromEntries(
    Object.entries(axisOptions.value).map(([key, value]) => [
      key, ['pie', 'venn'].includes(kind.value) || value === ''
        || (key === 'xstep' && options.value.logx) || (key === 'ystep' && options.value.logy) ? null : value,
    ]),
  ) }
  try {
    const api = await desktop()
    const image = save && png.value ? png.value
      : await api.preview_plot_builder(source.value, rows.value, kind.value, roles.x, roles.ys, roles.group, settings)
    if (request !== revision || !dialog.value?.open) return
    png.value = image
    if (save) {
      const columns = [roles.x, ...roles.ys, roles.group, secondGroup].filter((index): index is number => index !== null)
      const index = await api.save_plot_builder(source.value, columns, { ...settings, kind: kind.value,
        rows: rows.value?.join(',') ?? '', x: roles.x, group: roles.group }, png.value)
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
    <form @submit.prevent="!busy && render(true)">
      <h2 id="plot-builder-title">通用绘图器</h2>
      <div class="plot-body" :disabled="saving">
        <aside class="plot-panel" aria-label="图形参数">
          <h3>数据角色</h3>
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
          <label v-if="group >= 0 && kind !== 'radviz'">第二分组列<select v-model="group2">
            <option :value="-1">无</option>
            <option v-for="(column, index) in columns" :key="index" :value="index" :disabled="index === group">{{ column.name }}</option>
          </select></label>

          <h3>分组与子图</h3>
          <label>子图方式<select v-model="options.panels">
            <option value="none">单图</option>
            <option value="group" :disabled="group < 0">按组分面</option>
            <option value="series">按 Y 列分面</option>
          </select></label>
          <label v-if="options.panels !== 'none'">每行子图数<input v-model.number="options.panel_columns" type="number" min="1" max="6" required></label>
          <div v-if="options.panels !== 'none' || (group >= 0 && groupMeanKinds.includes(kind))" class="plot-checks">
            <label v-if="options.panels !== 'none'"><input v-model="options.sharex" type="checkbox"> 共享 X 轴</label>
            <label v-if="options.panels !== 'none'"><input v-model="options.sharey" type="checkbox"> 共享 Y 轴</label>
            <label v-if="group >= 0 && options.panels !== 'group' && groupMeanKinds.includes(kind)">
              <input v-model="options.group_mean" type="checkbox"> 显示各组均值</label>
          </div>

          <h3>标题与外观</h3>
          <label>标题<input v-model="options.title"></label>
          <label>X 轴标签<input v-model="options.xlabel"></label>
          <label>Y 轴标签<input v-model="options.ylabel"></label>
          <label>不透明度<input v-model.number="options.alpha" type="number" min="0.05" max="1" step="0.05" required></label>
          <label>配色<select v-model="options.colormap">
            <option value="">默认</option>
            <option value="viridis">Viridis</option><option value="plasma">Plasma</option>
            <option value="coolwarm">Coolwarm</option><option value="Spectral">Spectral</option>
          </select></label>
          <div class="plot-checks">
            <label><input v-model="options.legend" type="checkbox"> 显示图例</label>
            <label><input v-model="options.grid" type="checkbox"> 显示网格</label>
            <label v-if="['bar', 'barh', 'area', 'hist'].includes(kind)"><input v-model="options.stacked" type="checkbox"> 堆叠</label>
            <label><input v-model="options.showxlabels" type="checkbox"> 显示 X 轴刻度标签</label>
            <label><input v-model="options.showylabels" type="checkbox"> 显示 Y 轴刻度标签</label>
          </div>

          <h3>图形类型选项</h3>
          <label v-if="kind === 'hist' || kind === 'hexbin'">分箱数<input v-model.number="options.bins" type="number" min="1" max="200" required></label>
          <label v-if="kind === 'line' || kind === 'kde'">线宽<input v-model.number="options.linewidth" type="number" min="0.1" max="20" step="0.1" required></label>
          <label v-if="kind === 'line' || kind === 'kde'">线型<select v-model="options.linestyle">
            <option value="-">实线</option><option value="--">虚线</option>
            <option value="-.">点划线</option><option value=":">点线</option>
          </select></label>
          <label v-if="kind === 'scatter'">标记大小<input v-model.number="options.markersize" type="number" min="0.1" max="50" step="0.1" required></label>
          <label v-if="kind === 'line' || kind === 'scatter'">标记<select v-model="options.marker">
            <option value="">默认</option>
            <option v-for="symbol in ['o', 's', '^', '+', 'x', '.']" :key="symbol">{{ symbol }}</option>
          </select></label>

          <h3 v-if="kind !== 'pie' && kind !== 'venn'">坐标轴</h3>
          <template v-if="kind !== 'pie' && kind !== 'venn'">
            <div class="plot-checks">
              <label><input v-model="options.logx" type="checkbox"> X 轴采用对数刻度</label>
              <label><input v-model="options.logy" type="checkbox"> Y 轴采用对数刻度</label>
            </div>
            <div class="plot-axis-grid">
              <label v-for="(label, key) in axisFields" :key="key">{{ label }}
                <input v-model.number="axisOptions[key]" type="number" step="any"
                       :disabled="(key === 'xstep' && options.logx) || (key === 'ystep' && options.logy)">
              </label>
            </div>
            <label>刻度字号<input v-model.number="options.fontsize" type="number" min="6" max="30" required></label>
            <label>刻度旋转角度<input v-model.number="options.rotate" type="number" min="-90" max="90" required></label>
          </template>
        </aside>
        <section class="plot-stage" aria-label="图形预览">
          <p v-if="error" role="alert" class="error">{{ error }}</p>
          <p v-else-if="busy" class="plot-status" role="status">正在更新预览</p>
          <p v-else-if="!png" class="plot-status">选择数据列后自动生成预览</p>
          <img v-if="png" class="plot-preview" :src="`data:image/png;base64,${png}`" alt="预览图">
        </section>
      </div>
      <footer class="dialog-actions">
        <span class="plot-hint">{{ source }}{{ rows ? ` · 第 ${rows[0] + 1}–${rows[0] + rows[1]} 行` : '' }}</span>
        <button type="button" :disabled="saving" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="busy || !ys.length" @click="render(false)">预览</button>
        <button class="primary" :disabled="busy || !ys.length">确认图形</button>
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
.plot-checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 2px 10px; }
.plot-checks label { display: flex; align-items: center; gap: 7px; min-height: 26px; }
.plot-axis-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--ui-row-gap) var(--ui-col-gap); }
.plot-axis-grid label { grid-template-columns: 1fr; gap: 4px; }
.plot-stage { display: grid; place-items: center; min-width: 0; min-height: 0; overflow: hidden;
  background: var(--paper); border: 1px solid var(--ui-border); border-radius: var(--ui-radius-panel); padding: 10px; }
.plot-preview { display: block; width: 100%; height: 100%; object-fit: contain; margin: auto; }
.plot-status { color: var(--ui-text-muted); }
.plot-hint { margin-right: auto; align-self: center; color: var(--ui-text-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* The shared sticky footer uses negative side margins for full-bleed; inside a
   fixed-height workbench that extra height must not push the dialog over. */
.plot-workbench footer { position: static; margin: 0; padding: 10px 0 12px; flex: 0 0 auto; }
@media (max-width: 900px) {
  dialog { height: 92dvh; }
  .plot-body { display: flex; flex-direction: column; gap: 10px; height: auto; overflow-y: auto;
    overscroll-behavior: contain; }
  .plot-panel { border-right: 0; padding-right: 0; overflow: visible; flex: 0 0 auto; }
  .plot-stage { flex: 0 0 auto; min-height: 320px; }
  .plot-hint { display: none; }
}
@media (max-height: 480px) {
  dialog { height: 96dvh; max-height: 96dvh; }
  .plot-stage { min-height: 240px; }
}
</style>
