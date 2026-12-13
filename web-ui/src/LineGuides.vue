<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { desktop, type GuidePreview, type LineGuides, type MovingSpec, type ProcessAxis } from './bridge'
import { selectedGuides } from './lineAxes'

const props = defineProps<{ request: () => Record<string, unknown>; disabled?: boolean; axisIds?: number[] }>()
const settings = defineModel<LineGuides>({ default: () => ({}) })
const dialog = ref<HTMLDialogElement>()
const launcher = ref<HTMLButtonElement>()
const axisSelect = ref<HTMLSelectElement>()
const axes = ref<Record<string, ProcessAxis>>({})
const averages = ref<Record<string, MovingSpec>>({})
const axis = ref('')
const series = ref('')
const preview = ref<GuidePreview>()
const bounds = computed(() => axes.value[axis.value] ?? {})
const curve = computed(() => preview.value?.curves.find(item => item.key === series.value))
const average = computed(() => averages.value[series.value])
const active = computed(() => Object.keys(selectedGuides(settings.value, props.axisIds)).length > 0)
const pending = ref(false)
const error = ref('')
let revision = 0
let timer: ReturnType<typeof setTimeout>
let request: Record<string, unknown>

function setBound(key: 'target' | 'lower' | 'upper', event: Event) {
  const input = event.target as HTMLInputElement
  const item = { ...bounds.value }
  if (input.value === '') delete item[key]
  else item[key] = input.valueAsNumber
  if (item.lower == null || item.upper == null) delete item.band
  if (Object.keys(item).length) axes.value[axis.value] = item
  else delete axes.value[axis.value]
}
function toggleAverage(event: Event) {
  if ((event.target as HTMLInputElement).checked) averages.value[series.value] = { window: 3 }
  else delete averages.value[series.value]
}
function setGap(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.value === '') delete average.value.gap
  else average.value.gap = input.valueAsNumber
}
function reset() {
  axes.value = {}
  averages.value = {}
}
function invalidate() {
  revision++
  clearTimeout(timer)
}
function schedule(delay: number) {
  invalidate()
  const token = revision
  error.value = ''
  pending.value = true
  timer = setTimeout(async () => {
    try {
      const specs = selectedGuides({ axes: axes.value, averages: averages.value }, props.axisIds)
      const result = await (await desktop()).preview_line_guides(request, specs)
      if (token !== revision) return
      if (!Object.hasOwn(result.axes, axis.value)) axis.value = Object.keys(result.axes)[0]
      if (!result.curves.some(item => item.key === series.value)) series.value = result.curves[0]?.key ?? ''
      const initial = !preview.value
      preview.value = result
      error.value = result.error ?? ''
      if (initial) await nextTick(() => { if (token === revision) axisSelect.value?.focus() })
    } catch (reason) {
      if (token === revision) {
        if (preview.value) preview.value.png = undefined
        error.value = (reason as Error).message ?? String(reason)
      }
    } finally {
      if (token === revision) pending.value = false
    }
  }, delay)
}
watch([axes, averages], () => { if (dialog.value?.open) schedule(180) }, { deep: true, flush: 'sync' })
onBeforeUnmount(invalidate)
function open() {
  request = props.request()
  axes.value = JSON.parse(JSON.stringify(settings.value.axes ?? {}))
  averages.value = JSON.parse(JSON.stringify(settings.value.averages ?? {}))
  axis.value = Object.keys(axes.value)[0] ?? ''
  series.value = Object.keys(averages.value)[0] ?? ''
  preview.value = undefined
  dialog.value?.showModal()
  schedule(0)
}
function cancel() {
  invalidate()
  dialog.value?.close()
  launcher.value?.focus()
}
function confirm() {
  if (pending.value || error.value || !preview.value?.png) return
  settings.value = selectedGuides({ axes: axes.value, averages: averages.value })
  cancel()
}
</script>

<template>
  <button ref="launcher" type="button" class="open-guides" :disabled="disabled" @click="open">工艺线与移动平均…{{ active ? '（已设）' : '' }}</button>
  <Teleport to="body">
    <dialog ref="dialog" class="line-guides" aria-label="工艺线与移动平均" @cancel.prevent="cancel">
      <form @submit.prevent="confirm">
        <h2>工艺线与移动平均</h2>
        <div class="guide-body">
          <!-- Axis and curve selectors show the full role, variable names and status; numeric fields share half tracks. -->
          <div class="guide-controls" data-field-matrix>
            <label>纵轴
              <select ref="axisSelect" v-model="axis" :disabled="!preview" :title="preview?.axes[axis]">
                <option v-for="(name, key) in preview?.axes" :key="key" :value="String(key)">
                  Y{{ key }} · {{ name }}{{ axes[key] ? '（已设）' : '' }}
                </option>
              </select>
            </label>
            <div class="guide-pair">
              <label>工艺下限<input type="number" step="any" :value="bounds.lower" placeholder="不显示"
                :disabled="!preview" @input="setBound('lower', $event)"></label>
              <label>工艺上限<input type="number" step="any" :value="bounds.upper" placeholder="不显示"
                :disabled="!preview" @input="setBound('upper', $event)"></label>
              <label>目标值<input type="number" step="any" :value="bounds.target" placeholder="不显示"
                :disabled="!preview" @input="setBound('target', $event)"></label>
              <label class="checkbox"><input type="checkbox" v-model="bounds.band"
                :disabled="bounds.lower == null || bounds.upper == null">区间色带</label>
            </div>
            <p>上下限为工艺参考值，不是 SPC 控制限。手动轴范围优先。</p>
            <label class="guide-series">曲线
              <select v-model="series" :disabled="!preview" :title="curve?.name">
                <option v-for="(item, i) in preview?.curves" :key="item.key" :value="item.key">
                  {{ i + 1 }}. {{ item.name }} · Y{{ item.axis }}{{ averages[item.key] ? '（已设）' : '' }}
                </option>
              </select>
            </label>
            <div class="guide-pair">
              <label class="checkbox"><input type="checkbox" :checked="!!average"
                :disabled="!curve || (!!curve.reason && !average)" @change="toggleAverage">移动平均</label>
              <label>窗口（点）<input v-if="average" v-model.number="average.window" type="number" min="2" step="1" required>
                <input v-else type="number" disabled></label>
              <label v-if="preview?.dated && average">最大间隔（分钟）
                <input type="number" step="any" placeholder="不限制" :value="average.gap" @input="setGap">
              </label>
            </div>
            <p v-if="curve?.reason">{{ curve.reason }}</p>
            <p v-else-if="preview">
              <template v-if="preview.order === 'menu'">按 X 排序，相同 X 取均值，缺 X 跳过。</template>
              <template v-else-if="preview.order === 'worksheet'">按原行顺序，缺 X 跳过，X 须严格递增。</template>
              <template v-else-if="preview.order === 'trend'">{{ preview.dated ? '按时间排序。' : '按样本序号。' }}</template>
              <template v-else>按原图顺序。</template>
              仅叠加最近 N 个连续有效点的等权均值，缺 Y 重新计数。<template v-if="preview.dated">时间不加权，仅超过设定间隔时断段。</template>
            </p>
            <div v-if="error" role="alert">{{ error }}</div>
          </div>
          <div v-if="preview?.png || pending" class="guide-preview" :aria-busy="pending">
            <img v-if="preview?.png" :src="'data:image/png;base64,' + preview.png" alt="工艺线与移动平均预览">
          </div>
        </div>
        <footer class="dialog-actions">
          <button type="button" :disabled="!preview" @click="reset">全部清除</button>
          <span role="status">{{ pending ? '预览中…' : '' }}</span>
          <button type="submit" class="primary" :disabled="pending || !!error || !preview?.png">确定</button>
          <button type="button" @click="cancel">取消</button>
        </footer>
      </form>
    </dialog>
  </Teleport>
</template>

<style scoped>
.open-guides { align-self: start; justify-self: start; }
.line-guides { width: min(1060px, 95vw); overflow: hidden; }
.line-guides form { max-height: 89dvh; display: grid; grid-template-rows: auto minmax(0, 1fr) auto; }
.line-guides h2, .line-guides .dialog-actions { position: static; }
.guide-body { display: grid; grid-template-columns: minmax(0, 366px) minmax(0, 1fr); gap: var(--ui-col-gap);
  overflow: auto; min-height: 0; padding: 3px; }
.guide-controls { --ui-field-label: 74px; display: flex; flex-direction: column; gap: var(--ui-row-gap); min-width: 0; }
.guide-pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--ui-row-gap) var(--ui-col-gap); }
.guide-series { margin-top: 4px; border-top: 1px solid var(--ui-border); padding-top: 12px; }
.guide-controls :is(input[type=number], select) { width: 100%; min-width: 0; }
.guide-pair .checkbox { align-self: end; min-height: 28px; }
.guide-controls p { margin: 0; color: var(--ui-text-muted); }
.guide-controls [role=alert] { color: var(--ui-danger); overflow-wrap: anywhere; }
.guide-preview { align-self: start; min-height: min(320px, 40vh); border: 1px solid var(--ui-border); background: var(--ui-surface-alt); }
.guide-preview img { display: block; width: 100%; }
.guide-preview:has(img) { min-height: 0; }
.guide-preview[aria-busy=true] img { opacity: .5; }
.dialog-actions span { margin-right: auto; align-self: center; color: var(--ui-text-muted); }
@media (max-height: 360px) {
  .line-guides h2 { padding: 6px 0 0; }
  .line-guides .dialog-actions { padding-block: 6px; }
}
@media (max-width: 800px) {
  .guide-body { grid-template-columns: minmax(0, 1fr); }
  .guide-controls { max-width: 366px; }
}
@media (max-width: 400px) {
  .guide-pair { grid-template-columns: minmax(0, 1fr); }
  .guide-pair label:not(.checkbox) { max-width: 200px; }
  .dialog-actions span { font-size: 12px; }
}
</style>
