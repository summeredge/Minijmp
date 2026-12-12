<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { desktop, type ScatterPreview, type TrendSpec, type TrendSpecs } from './bridge'

const props = defineProps<{ request: () => Record<string, unknown>; disabled?: boolean; initialSeries?: number }>()
const settings = defineModel<TrendSpecs>({ default: () => ({}) })
const dialog = ref<HTMLDialogElement>()
const series = ref('0')
const draft = ref<TrendSpecs>({})
const active = computed(() => draft.value[series.value])
const models = { linear: '线性', exp: '指数', log: '对数', poly: '多项式', power: '幂函数' }
const canFix = computed(() => ['linear', 'poly', 'exp'].includes(active.value?.kind))
const preview = ref<ScatterPreview>()
const pending = ref(false)
const error = ref('')
let revision = 0
let timer: ReturnType<typeof setTimeout>
let request: Record<string, unknown>

function changeType(event: Event) {
  const kind = (event.target as HTMLSelectElement).value as TrendSpec['kind'] | ''
  if (!kind) {
    delete draft.value[series.value]
    return
  }
  const current = active.value
  const next: TrendSpec = { kind, equation: current?.equation ?? true, rsquared: current?.rsquared ?? true }
  if (kind === 'poly') next.degree = 2
  if (current?.intercept != null && (kind === 'linear' || kind === 'poly' || kind === 'exp'))
    next.intercept = current.intercept
  draft.value[series.value] = next
}
function changeIntercept(event: Event) {
  if ((event.target as HTMLSelectElement).value === 'fixed')
    active.value.intercept = active.value.kind === 'exp' ? 1 : 0
  else delete active.value.intercept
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
      const result = await (await desktop()).preview_scatter_trends(request, draft.value)
      if (token !== revision) return
      preview.value = result
      error.value = result.names.length ? result.errors.join('\n') : '没有可绘制的散点。'
    } catch (reason) {
      if (token === revision) {
        if (preview.value) preview.value.png = ''
        error.value = (reason as Error).message ?? String(reason)
      }
    } finally {
      if (token === revision) pending.value = false
    }
  }, delay)
}
watch(draft, () => { if (dialog.value?.open) schedule(180) }, { deep: true, flush: 'sync' })
onBeforeUnmount(invalidate)
function open() {
  request = props.request()
  draft.value = JSON.parse(JSON.stringify(settings.value))
  series.value = props.initialSeries != null && props.initialSeries >= 0
    ? String(props.initialSeries) : Object.keys(draft.value)[0] ?? '0'
  preview.value = undefined
  dialog.value?.showModal()
  schedule(0)
}
function cancel() {
  invalidate()
  dialog.value?.close()
}
function confirm() {
  if (pending.value || error.value || !preview.value) return
  settings.value = draft.value
  cancel()
}
</script>

<template>
  <button type="button" class="open-trends" :disabled="disabled" @click="open">趋势线…<template
    v-if="Object.keys(settings).length">（{{ Object.keys(settings).length }}）</template></button>
  <Teleport to="body">
    <dialog ref="dialog" class="scatter-trends" aria-label="散点图趋势线" @cancel.prevent="cancel">
      <form @submit.prevent="confirm">
        <h2>散点图趋势线</h2>
        <div class="trend-body">
          <div class="trend-controls" data-field-matrix>
            <label>系列
              <select v-model="series" :disabled="!preview" :title="preview?.names[+series]">
                <option v-for="(name, i) in preview?.names" :key="i" :value="String(i)">
                  {{ name }} · {{ preview?.counts[i] }} 点{{ draft[i] ? ' · ' + models[draft[i].kind] : '' }}
                </option>
              </select>
            </label>
            <label>类型
              <select :value="active?.kind ?? ''" :disabled="!preview" @change="changeType">
                <option value="">关闭</option>
                <option v-for="(name, key) in models" :key="key" :value="key">{{ name }}</option>
              </select>
            </label>
            <template v-if="active">
              <label v-if="active.kind === 'poly'">阶数
                <input v-model.number="active.degree" type="number" min="2" max="6" step="1" title="多项式阶数 2–6" required>
              </label>
              <label>截距
                <select :disabled="!canFix" :value="active.intercept == null ? 'auto' : 'fixed'" @change="changeIntercept">
                  <option value="auto">{{ canFix ? '自动' : '不适用' }}</option>
                  <option value="fixed">指定</option>
                </select>
              </label>
              <label v-if="active.intercept != null">指定值
                <input v-model.number="active.intercept" type="number" step="any" required>
              </label>
              <div class="trend-checks">
                <label class="checkbox"><input type="checkbox" v-model="active.equation">显示公式</label>
                <label class="checkbox"><input type="checkbox" v-model="active.rsquared">显示 R²</label>
              </div>
              <p v-if="active.kind === 'exp'">对 Y 取对数后拟合。Y 和指定截距必须为正。</p>
              <p v-if="active.kind === 'power'">对 X、Y 取对数后拟合。X 和 Y 必须为正。</p>
              <p v-if="active.kind === 'log'">对 X 取自然对数后拟合。X 必须为正。</p>
              <p v-if="active.rsquared">R² 按原始 Y 与其均值计算，可为负；Y 恒定时不适用。</p>
            </template>
            <p v-if="preview?.excluded">已排除 {{ preview.excluded }} 对缺失或无效的散点。</p>
            <div v-if="error" role="alert">{{ error }}</div>
          </div>
          <div class="trend-preview" :aria-busy="pending">
            <img v-if="preview?.png" :src="'data:image/png;base64,' + preview.png" alt="散点图趋势线预览">
          </div>
        </div>
        <footer class="dialog-actions">
          <span role="status">{{ pending ? '正在预览…' : '' }}</span>
          <button type="submit" class="primary" :disabled="pending || !!error || !preview">确定</button>
          <button type="button" @click="cancel">取消</button>
        </footer>
      </form>
    </dialog>
  </Teleport>
</template>

<style scoped>
.open-trends { align-self: flex-start; justify-self: start; }
.scatter-trends { width: min(980px, 95vw); overflow: hidden; }
.scatter-trends form { max-height: 89dvh; display: grid; grid-template-rows: auto minmax(0, 1fr) auto; }
.scatter-trends h2, .scatter-trends .dialog-actions { position: static; }
.trend-body { display: grid; grid-template-columns: minmax(0, 288px) minmax(0, 1fr); gap: var(--ui-col-gap);
  overflow: auto; min-height: 0; padding: 3px; }
.trend-controls { --ui-field-label: 62px; display: flex; flex-direction: column; gap: var(--ui-row-gap); min-width: 0; }
.trend-controls :is(input[type=number], select) { width: 100%; min-width: 0; }
.trend-checks { display: flex; flex-wrap: wrap; column-gap: 14px; }
.trend-controls p { margin: 0; color: var(--ui-text-muted); }
.trend-controls [role=alert] { color: var(--ui-danger); white-space: pre-line; overflow-wrap: anywhere; }
.trend-preview { min-height: min(390px, 45vh); border: 1px solid var(--ui-border); background: var(--ui-surface-alt); }
.trend-preview img { display: block; width: 100%; }
@media (max-height: 360px) {
  .scatter-trends h2 { padding: 6px 0 0; }
  .scatter-trends .dialog-actions { padding-block: 6px; }
}
.trend-preview[aria-busy=true] img { opacity: .5; }
.dialog-actions span { margin-right: auto; align-self: center; color: var(--ui-text-muted); }
@media (max-width: 840px) and (min-width: 640px) {
  .trend-body { grid-template-columns: minmax(0, 236px) minmax(0, 1fr); }
}
@media (max-width: 639px) {
  .trend-body { grid-template-columns: minmax(0, 1fr); }
  .trend-controls label:not(.checkbox) { max-width: 320px; }
}
</style>
