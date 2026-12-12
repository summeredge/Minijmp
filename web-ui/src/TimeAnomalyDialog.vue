<script setup lang="ts">
import { computed, nextTick, reactive, ref, shallowRef, watch } from 'vue'
import { desktop, type AnomalyOptions, type AnomalyPreview, type AnomalyWrite, type Column, type Dataset } from './bridge'

const props = defineProps<{ dataset: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [sheet: AnomalyWrite] }>()
const dialog = ref<HTMLDialogElement>()
const feedback = ref<HTMLElement>()
const timeColumn = ref<number | null>(null)
const variable = ref(-1)
const numericColumns = ref<number[]>([])
const busy = ref(false)
const error = ref('')
const result = shallowRef<AnomalyPreview>()
// 修改预览参数时保持左右面板原位，避免输入焦点随窗口收缩跳动。
const expanded = ref(false)
const mode = ref<AnomalyOptions['mode']>('mark')
const limit = ref<number | ''>(10)
const enabled = reactive({ spike: false, segment: true, freeze: false })
const spike = reactive<Required<AnomalyOptions>['spike']>({ amplitude: '', minutes: 2, tolerance: 0 })
const segment = reactive<Record<'zero' | 'lower' | 'upper' | 'minutes' | 'before' | 'after' | 'merge', number | ''>>({
  zero: 0, lower: '', upper: '', minutes: 3, before: 0, after: 0, merge: 0,
})
const freeze = reactive<Required<AnomalyOptions>['freeze']>({ tolerance: 0, minutes: 30 })
const options = computed<AnomalyOptions>(() => {
  const value: AnomalyOptions = { mode: mode.value }
  if (mode.value === 'interpolate') value.limit = limit.value
  if (enabled.spike) value.spike = { ...spike }
  if (enabled.segment) {
    const { zero, lower, upper, ...time } = segment
    value.segment = { ...time }
    if (zero !== '') value.segment.zero = zero
    if (lower !== '') value.segment.lower = lower
    if (upper !== '') value.segment.upper = upper
  }
  if (enabled.freeze) value.freeze = { ...freeze }
  return value
})
const noRule = computed(() => !enabled.spike && !enabled.segment && !enabled.freeze)

watch([timeColumn, variable, options], () => {
  result.value = undefined
  error.value = ''
}, { flush: 'sync' })

async function run(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (cause) {
    result.value = undefined
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    busy.value = false
    await nextTick()
    if (result.value || error.value) feedback.value?.scrollIntoView({ block: 'nearest' })
  }
}

async function inspect(preferred = variable.value) {
  numericColumns.value = []
  variable.value = -1
  const info = await (await desktop()).inspect_time_column(props.dataset.name, timeColumn.value, true)
  numericColumns.value = info.numeric_columns
  variable.value = info.numeric_columns.includes(preferred) ? preferred : info.numeric_columns[0] ?? -1
  if (variable.value < 0) error.value = '请检查时间来源和测量列，未找到适用的数值。'
}

function open(preferred?: number) {
  result.value = undefined
  expanded.value = false
  mode.value = 'mark'
  dialog.value?.showModal()
  void run(async () => {
    const config = await (await desktop()).time_processing_options(props.dataset.name)
    timeColumn.value = config.time_column
    await inspect(preferred)
  })
}

function preview() {
  void run(async () => {
    result.value = await (await desktop()).time_anomalies(props.dataset.name, timeColumn.value, variable.value, options.value)
    expanded.value = true
  })
}

function write() {
  const token = result.value?.token
  if (!token || !dialog.value?.querySelector('form')?.reportValidity()) return
  void run(async () => {
    const saved = await (await desktop()).time_anomalies(
      props.dataset.name, timeColumn.value, variable.value, options.value, token)
    dialog.value?.close()
    emit('created', saved)
  })
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="time-anomaly" :class="{ previewed: expanded }" aria-labelledby="anomaly-title"
          @cancel="busy && $event.preventDefault()">
    <form @submit.prevent="preview">
      <h2 id="anomaly-title">时序数据异常值处理</h2>
      <div class="anomaly-body" :inert="busy">
        <div class="settings" data-field-matrix>
          <label>时间来源
            <select v-model="timeColumn" :title="timeColumn === null ? '工作表索引' : columns[timeColumn]?.name"
                    @change="run(() => inspect())">
              <option :value="null">工作表索引</option>
              <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
            </select>
          </label>
          <label>测量变量
            <select v-model="variable" :title="columns[variable]?.name">
              <option v-for="i in numericColumns" :key="i" :value="i">{{ columns[i].name }}</option>
            </select>
          </label>
          <p>时间须严格递增。时长单位为分钟，可填小数。原始缺失或无效值断开区间。</p>
          <section>
            <label class="checkbox"><input v-model="enabled.spike" type="checkbox">尖峰</label>
            <template v-if="enabled.spike">
              <div class="paired-fields">
                <label>最小跳变<input v-model.number="spike.amplitude" type="number" min="0" step="any" required></label>
                <label>恢复容差<input v-model.number="spike.tolerance" type="number" min="0" step="any" required></label>
                <label>最长时长<input v-model.number="spike.minutes" type="number" min="0" step="any" required></label>
              </div>
              <p>从跳变点起计时，须回到跳变前的数值附近；相邻间隔超过最长时长则断开。</p>
            </template>
          </section>
          <section>
            <label class="checkbox"><input v-model="enabled.segment" type="checkbox">连续异常段</label>
            <template v-if="enabled.segment">
              <div class="paired-fields">
                <label>低于下限<input v-model.number="segment.lower" type="number" step="any" placeholder="不限制"></label>
                <label>高于上限<input v-model.number="segment.upper" type="number" step="any" placeholder="不限制"></label>
                <label>归零容差<input v-model.number="segment.zero" type="number" min="0" step="any" placeholder="不判归零"></label>
                <label>最短时长<input v-model.number="segment.minutes" type="number" min="0" step="any" required></label>
              </div>
              <p>任一条件命中即计入，归零指绝对值不超过容差。留空关闭该条件，最短时长填 0 允许单点。</p>
              <div class="paired-fields">
                <label>向前扩展<input v-model.number="segment.before" type="number" min="0" step="any" required></label>
                <label>向后扩展<input v-model.number="segment.after" type="number" min="0" step="any" required></label>
                <label>合并间隔<input v-model.number="segment.merge" type="number" min="0" step="any" required></label>
              </div>
              <p>仅扩展或合并已达标的段，间隔按前段末点至后段首点计算。填 0 关闭。</p>
            </template>
          </section>
          <section>
            <label class="checkbox"><input v-model="enabled.freeze" type="checkbox">数据冻结</label>
            <template v-if="enabled.freeze">
              <div class="paired-fields">
                <label>极差容差<input v-model.number="freeze.tolerance" type="number" min="0" step="any" required></label>
                <label>最短时长<input v-model.number="freeze.minutes" type="number" min="0" step="any" required></label>
              </div>
              <p>段内最大值与最小值之差不超过容差。稳定工况不一定是冻结。</p>
            </template>
          </section>
          <section class="output">
            <div class="paired-fields">
              <label>处理方式
                <select v-model="mode">
                  <option value="mark">仅标记</option>
                  <option value="blank">标记并置空</option>
                  <option value="interpolate">标记并按时间插值</option>
                </select>
              </label>
              <label v-if="mode === 'interpolate'">两端最大间隔
                <input v-model.number="limit" type="number" min="0" step="any" required>
              </label>
            </div>
            <p v-if="mode === 'interpolate'">按两侧有效点做时间线性插值。边缘、紧邻缺失或超限的可疑段置空。</p>
            <p>只写入新列，不覆盖原值。按相邻观测推断，稀疏采样或真实工况变化也可能触发，请先核实。</p>
          </section>
          <p v-if="noRule" role="alert">请至少启用一条规则。</p>
        </div>
        <div v-if="error || expanded" ref="feedback" class="feedback" aria-live="polite">
          <p v-if="error" role="alert" class="error">{{ error }}</p>
          <p v-else-if="!result && !busy">参数已更改，请重新预览后再写入。</p>
          <template v-if="result">
            <strong>{{ result.summary }}</strong>
            <p v-if="result.utc">时间已转为 UTC 显示，原始时间列或索引不变。</p>
            <p v-if="mode === 'interpolate'">已插值 {{ result.filled }} 行，其余可疑点置空 {{ result.flagged - result.filled }} 行。</p>
            <img :src="'data:image/png;base64,' + result.png" :alt="mode === 'mark' ? '原始趋势与可疑点' : '原始趋势、可疑点与处理结果'">
            <p>新列：{{ result.outputs.join('、') }}</p>
            <div v-if="result.sample.length" class="samples">
              <strong>可疑点{{ result.flagged > result.sample.length ? '（前 8 行）' : '' }}</strong>
              <div v-for="item in result.sample" :key="item.row">
                第 {{ item.row }} 行 · {{ item.time }} · {{ item.marker }} · {{ item.raw }}
                <template v-if="mode !== 'mark'">→ {{ item.value ?? '空' }}</template>
              </div>
            </div>
          </template>
        </div>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
        <button type="submit" :disabled="busy || noRule || variable < 0">{{ busy ? '处理中…' : '预览' }}</button>
        <button type="button" class="primary" :disabled="busy || !result" @click="write">写入新列</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.time-anomaly { width: min(600px, 96vw); overflow: hidden; }
.time-anomaly form { max-height: 89dvh; }
.time-anomaly h2, .dialog-actions { flex: none; }
.anomaly-body { display: grid; grid-template-columns: minmax(0, 1fr); min-height: 0;
  align-items: start; gap: var(--ui-col-gap); overflow: auto; }
.settings, section, .feedback { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--ui-row-gap); }
section { border-top: 1px solid var(--ui-border); padding-top: 4px; }
section .checkbox { font-weight: 600; }
.output { padding-top: 8px; }
p, .samples { margin: 0; line-height: 1.45; overflow-wrap: anywhere; }
p:not(.error) { color: var(--ui-text-secondary); }
.feedback img { display: block; width: 100%; }
@media (min-width: 1090px) {
  .time-anomaly.previewed { width: min(1180px, 96vw); }
  .previewed .anomaly-body { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
}
@media (max-height: 350px) {
  .time-anomaly h2, .dialog-actions { padding-block: 4px; }
  .time-anomaly form { gap: 4px; }
}
</style>
