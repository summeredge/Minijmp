<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { desktop, type Column, type Dataset, type NewSheet, type TimeFilter, type TimeOptions } from './bridge'

const props = defineProps<{ dataset: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [sheet: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const options = shallowRef<TimeOptions>()
const timeColumn = ref<number | null>(null)
const numericColumns = ref<number[]>([])
const rule = ref('')
const aggregation = ref('mean')
const filters = ref<TimeFilter[]>([])
const messages = ref<string[]>([])
const png = ref('')
const error = ref('')
const busy = ref(false)
const variable = ref<number>(-1)
const mode = ref<'process' | 'inspect'>('process')

async function action(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    busy.value = false
  }
}

async function inspect() {
  png.value = ''
  filters.value = []
  numericColumns.value = []
  const result = await (await desktop()).inspect_time_column(props.dataset.name, timeColumn.value)
  messages.value = result.messages
  numericColumns.value = result.numeric_columns
  variable.value = result.numeric_columns[0] ?? -1
}

function open(kind: 'process' | 'inspect' = 'process') {
  mode.value = kind
  dialog.value?.showModal()
  void action(async () => {
    options.value = await (await desktop()).time_processing_options(props.dataset.name)
    timeColumn.value = options.value.time_column
    await inspect()
  })
}

function setMethod(column: number, method: string) {
  const defaults = options.value?.methods.find(item => item.id === method)?.defaults
  filters.value = filters.value.filter(filter => filter.column !== column)
  if (method !== 'none') filters.value.push({ column, method, parameters: { ...defaults } })
}

function addFilter() {
  if (variable.value >= 0 && !filters.value.some(filter => filter.column === variable.value)) {
    setMethod(variable.value, 'moving_average')
  }
}

function preview(showPlot: boolean) {
  void action(async () => {
    const result = await (await desktop()).preview_time_processing(
      props.dataset.name, timeColumn.value, rule.value, aggregation.value, filters.value,
      showPlot && variable.value >= 0 ? variable.value : undefined)
    messages.value = result.messages
    png.value = result.png ? `data:image/png;base64,${result.png}` : ''
  })
}

function write() {
  void action(async () => {
    const result = await (await desktop()).process_time_dataset(
      props.dataset.name, timeColumn.value, rule.value, aggregation.value, filters.value)
    dialog.value?.close()
    emit('created', result)
  })
}

function exportResult(format: 'csv' | 'xlsx') {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  void action(async () => {
    const summary = await (await desktop()).export_time_processing(
      props.dataset.name, timeColumn.value, rule.value, aggregation.value, filters.value, format)
    if (summary) messages.value = ['处理结果已导出。', ...summary]
  })
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="time-processing-title">
    <form @submit.prevent="write">
      <h2 id="time-processing-title">{{ mode === 'inspect' ? '时间戳与采样周期检查' : '时间序列预处理' }}</h2>
      <label>时间来源
        <select v-model="timeColumn" :disabled="busy" @change="action(inspect)">
          <option :value="null">工作表索引</option>
          <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
        </select>
      </label>
      <template v-if="mode !== 'inspect'">
      <div class="paired-fields">
        <label>重采样间隔
          <input v-model.trim="rule" list="time-presets" placeholder="留空时不重采样" :disabled="busy">
          <datalist id="time-presets"><option v-for="item in options?.rules" :key="item" :value="item" /></datalist>
        </label>
        <label>聚合方式
          <select v-model="aggregation" :disabled="busy || !rule">
            <option v-for="item in options?.aggregations" :key="item">{{ item }}</option>
          </select>
        </label>
      </div>
      <div class="paired-fields">
        <label>测量变量
          <select v-model="variable" :disabled="busy">
            <option v-for="index in numericColumns" :key="index" :value="index">{{ columns[index].name }}</option>
          </select>
        </label>
        <button type="button" :disabled="busy || variable < 0" @click="addFilter">添加滤波</button>
        <button type="button" :disabled="busy || variable < 0" @click="preview(true)">预览趋势</button>
      </div>
      <div v-for="filter in filters" :key="filter.column" class="paired-fields">
        <label>{{ columns[filter.column].name }}
          <select :value="filter.method" :disabled="busy"
                  @change="setMethod(filter.column, ($event.target as HTMLSelectElement).value)">
            <option v-for="method in options?.methods" :key="method.id" :value="method.id">{{ method.label }}</option>
          </select>
        </label>
        <label v-for="(_, key) in filter.parameters" :key="key">{{ key }}
          <input v-model.trim="filter.parameters[key]" :disabled="busy" required>
        </label>
      </div>
      </template>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <pre v-if="messages.length" class="time-summary">{{ messages.join('\n') }}</pre>
      <img v-if="png" class="result-image" :src="png" alt="处理前后趋势">
      <div class="dialog-actions">
        <button type="button" :disabled="busy" @click="dialog?.close()">关闭</button>
        <template v-if="mode !== 'inspect'">
        <button type="button" :disabled="busy || !options" @click="preview(false)">查看处理摘要</button>
        <button type="button" :disabled="busy || !options" @click="exportResult('csv')">导出 CSV</button>
        <button type="button" :disabled="busy || !options" @click="exportResult('xlsx')">导出 Excel</button>
        <button class="primary" :disabled="busy || !options">写入新工作表</button>
        </template>
      </div>
    </form>
  </dialog>
</template>
