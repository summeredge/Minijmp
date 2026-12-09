<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type CustomDesign, type CustomDesignSummary, type NewSheet } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const fields = {
  run_id: '运行ID', standard_order: '标准序', run_order: '运行序',
  point_type: '点类型', replicate: '重复', block: '区组',
}
const summaryLabels: Record<string, string> = {
  complete_factorial: '完整因子设计', center_rows: '中心点数', replicates: '重复数',
  main_orthogonal: '主效应正交', main_two_factor_orthogonal: '主效应与二因子交互正交',
  has_zeros: '包含零水平', continuous_factors: '连续因子', categorical_factors: '分类因子',
  condition: '条件数',
}
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const sources = ref<string[]>([])
const available = ref<string[]>([])
const kind = ref<CustomDesign['design_type']>('custom_factorial')
const designId = ref('')
const response = ref('')
const terms = ref('')
const mappings = ref<Record<string, string>>({})
const factors = ref<ReturnType<typeof factor>[]>([])
const error = ref('')
const summary = ref<CustomDesignSummary>()
const running = ref(false)

function factor(id: string) {
  const column = available.value.find(label => label === id || label === '设定_' + id) ?? ''
  return { id, name: '', column, categorical: false, low: '', high: '', levels: '' }
}

function mapColumns(columns: string[]) {
  available.value = columns
  response.value = columns.includes(response.value) ? response.value : columns.at(-1) ?? ''
  mappings.value = Object.fromEntries(Object.entries(fields).map(
    ([key, label]) => [key, columns.includes(label) ? label : '']))
  factors.value.forEach(row => { row.column = factor(row.id).column })
  summary.value = undefined
}

function open(sheet: string, columns: string[], sheets: string[], preset: CustomDesign['design_type'] = 'custom_factorial') {
  name.value = sheet
  sources.value = sheets
  kind.value = preset
  designId.value = ''
  response.value = ''
  terms.value = ''
  factors.value = [factor('X1'), factor('X2')]
  mapColumns(columns)
  error.value = ''
  dialog.value?.showModal()
}

async function changeSource(event: Event) {
  const select = event.target as HTMLSelectElement
  const source = select.value
  select.value = name.value
  if (source === name.value) return
  running.value = true
  error.value = ''
  try {
    const schema = await (await desktop()).schema(source)
    name.value = source
    mapColumns(schema.map(column => column.name))
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    running.value = false
  }
}

async function submit(preview: boolean) {
  running.value = true
  error.value = ''
  try {
    const settings: CustomDesign = {
      design_type: kind.value, design_id: designId.value.trim() || kind.value.replace('_', '-'),
      response: response.value, columns: mappings.value,
      model_terms: kind.value === 'custom_rsm'
        ? (terms.value.trim() || factors.value.map(row => row.id).join(';')).split(/[;；]/).map(term => term.trim()).filter(Boolean)
        : [],
      factors: factors.value.map(row => {
        const factor_id = row.id.trim()
        const base = { factor_id, name: row.name.trim() || factor_id, column: row.column }
        if (!row.categorical) return { ...base, low: Number(row.low), high: Number(row.high) }
        const levels = row.levels.split(';').map(level => level.trim()).filter(Boolean)
        if (levels.length !== 2) throw new Error('每个两水平分类因子需要两个分类水平')
        return { ...base, low: null, high: null, levels, factor_type: 'categorical',
          level_type: levels.every(level => !Number.isFinite(Number(level))) ? 'text' : 'numeric' }
      }),
    }
    const api = await desktop()
    if (preview) {
      summary.value = await api.define_custom_design(name.value, settings, true)
    } else {
      const result = await api.define_custom_design(name.value, settings)
      dialog.value?.close()
      emit('created', result)
    }
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    running.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="custom-design-title"
          @cancel.prevent="!running && dialog?.close()">
    <form @submit.prevent="submit(false)" @input="summary = undefined">
      <h2 id="custom-design-title">定义自定义设计</h2>
      <fieldset :disabled="running">
        <label>来源工作表
          <select :value="name" @change="changeSource">
            <option v-for="sheet in sources" :key="sheet">{{ sheet }}</option>
          </select>
        </label>
        <label>设计类型
          <select v-model="kind">
            <option value="custom_factorial">自定义因子设计</option>
            <option value="custom_screening">自定义筛选设计</option>
            <option value="custom_rsm">自定义响应面设计</option>
          </select>
        </label>
        <label>设计 ID <input v-model="designId" :placeholder="kind.replace('_', '-')"></label>
        <label>响应
          <select v-model="response" required>
            <option v-for="column in available" :key="column">{{ column }}</option>
          </select>
        </label>
        <label v-if="kind === 'custom_rsm'">模型项（以分号分隔）
          <input v-model="terms" :placeholder="factors.map(row => row.id).join(';')">
        </label>
        <fieldset>
          <legend>列映射</legend>
          <label v-for="(label, key) in fields" :key="key">{{ label }}
            <select v-model="mappings[key]" :required="key !== 'block'">
              <option value="">—</option>
              <option v-for="column in available" :key="column">{{ column }}</option>
            </select>
          </label>
        </fieldset>
        <fieldset v-for="(row, index) in factors" :key="index">
          <legend>因子 {{ index + 1 }}</legend>
          <label>ID <input v-model="row.id" required></label>
          <label>名称 <input v-model="row.name"></label>
          <label>设定列
            <select v-model="row.column" required>
              <option value="">—</option>
              <option v-for="column in available" :key="column">{{ column }}</option>
            </select>
          </label>
          <label><input v-model="row.categorical" type="checkbox">两水平分类</label>
          <label v-if="row.categorical">分类水平（以分号分隔）<input v-model="row.levels" required></label>
          <template v-else>
            <label>低 <input v-model="row.low" type="number" step="any" required></label>
            <label>高 <input v-model="row.high" type="number" step="any" required></label>
          </template>
          <button type="button" :disabled="factors.length === 1" @click="factors.splice(index, 1); summary = undefined">删除因子</button>
        </fieldset>
        <button type="button" @click="factors.push(factor('')); summary = undefined">添加因子</button>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="summary" role="status">
        <div>运行数 {{ summary.n }}　因子数 {{ summary.factor_count }}<span v-if="summary.rank !== undefined">　矩阵秩 {{ summary.rank }} / {{ summary.p }}</span></div>
        <div v-if="summary.terms?.length">模型项 {{ summary.terms.join('；') }}</div>
        <template v-for="(value, key) in summary" :key="key">
          <div v-if="summaryLabels[key]">{{ summaryLabels[key] }}　{{ typeof value === 'boolean' ? value ? '是' : '否' : value }}</div>
        </template>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="running" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="running" @click="($event.currentTarget as HTMLButtonElement).form?.reportValidity() && submit(true)">预览</button>
        <button class="primary" :disabled="running">确认定义</button>
      </div>
    </form>
  </dialog>
</template>
