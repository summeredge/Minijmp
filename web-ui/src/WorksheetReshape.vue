<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { desktop, type Column, type Dataset, type DuplicateRows, type NewSheet, type ReshapeAction, type ReshapeOptions } from './bridge'

import WorksheetPairGrid from './WorksheetPairGrid.vue'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [output: NewSheet]; duplicates: [output: DuplicateRows] }>()
const titles = { counts: '取值计数', aggregate: '分组聚合', crosstab: '交叉表', pivot: '透视表', melt: '逆透视表', duplicates: '查找重复项' }
const functions = { mean: '均值', median: '中位数', sum: '求和', size: '行数', count: '非空数',
  std: '标准差', first: '首个有效值', last: '末个有效值', min: '最小值', max: '最大值', var: '方差' }
const pivotFunctions = ['mean', 'sum', 'count', 'max', 'min', 'std', 'first', 'last']
const dialog = ref<HTMLDialogElement>()
const mode = ref<ReshapeAction | 'duplicates'>('counts')
const keepDuplicate = ref<'first' | 'last'>('first')
const removeDuplicates = ref(false)
const defaults = (): ReshapeOptions => ({
  rows: [], columns: [], values: [], functions: [], mapped: false, group_index: false, margins: false, variable: 'var',
})
const options = reactive(defaults())
let nextRowId = 0
const newMapping = () => ({ id: ++nextRowId, column: -1, fn: 'mean' })
const mappings = ref([newMapping()])
const isMapped = computed(() => mode.value === 'aggregate' && options.mapped)
const incompleteMapping = computed(() => isMapped.value && mappings.value.some(row => row.column < 0))
const firstColumn = ref(0)
const scalarValue = ref(-1)
const pivotFunction = ref('mean')
const working = ref(false)
const error = ref('')
const totals = computed(() => mode.value === 'aggregate' || mode.value === 'crosstab')
const totalsRoles = computed<VariableRoleSpec[]>(() => mode.value === 'aggregate'
  ? [role('分组列', { id: 'rows' }), ...(!isMapped.value ? [role('汇总列', { id: 'values' })] : [])]
  : [role('行分组列', { id: 'rows' }), role('列分组列')])
const scalarRow = computed(() => mode.value === 'pivot' || mode.value === 'melt')
function assignList(key: 'rows' | 'columns' | 'values', _role: string, indices: number[]) { options[key] = indices }
function assignTotalRole(key: string, indices: number[]) {
  if (key === 'rows' || key === 'columns' || key === 'values') options[key] = indices
}
function role(label: string, opts: Partial<VariableRoleSpec> = {}): VariableRoleSpec {
  return { id: 'columns', label, multiple: true, required: true, ...opts }
}

function show(action: ReshapeAction | 'duplicates') {
  mode.value = action
  Object.assign(options, defaults())
  mappings.value = [newMapping()]
  firstColumn.value = 0
  scalarValue.value = -1
  pivotFunction.value = 'mean'
  keepDuplicate.value = 'first'
  removeDuplicates.value = false
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  if (incompleteMapping.value) return
  working.value = true
  error.value = ''
  try {
    if (mode.value === 'duplicates') {
      const result = await (await desktop()).find_duplicate_rows(
        props.active.name, options.columns, keepDuplicate.value, removeDuplicates.value)
      dialog.value?.close()
      emit('duplicates', result)
      return
    }
    const payload = { ...options, rows: scalarRow.value ? [firstColumn.value] : options.rows,
      values: isMapped.value ? mappings.value.map(row => row.column) : mode.value === 'crosstab' ? (scalarValue.value < 0 ? [] : [scalarValue.value]) : options.values,
      functions: isMapped.value ? mappings.value.map(row => row.fn) : mode.value === 'pivot' ? [pivotFunction.value]
        : mode.value === 'crosstab' && scalarValue.value < 0 ? [] : options.functions }
    const result = await (await desktop()).reshape_dataset(props.active.name, mode.value, payload)
    dialog.value?.close()
    emit('created', result)
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}
defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="worksheet-reshape-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="worksheet-reshape-title">{{ titles[mode] }}</h2>
      <template v-if="mode === 'duplicates'">
        <Phase3VariablePicker compact :columns="columns" :sheet-name="active.name"
                              :roles="[role('比较列', { required: false, hint: '留空使用全部列。' })]"
                              :selections="{ columns: options.columns }" :disabled="working"
                              @assign="(r, ids) => assignList('columns', r, ids)" />
        <label>保留
          <select v-model="keepDuplicate">
            <option value="first">首次出现的行</option><option value="last">末次出现的行</option>
          </select>
        </label>
        <label class="checkbox"><input v-model="removeDuplicates" type="checkbox" :disabled="active.filtered">从原表移除重复行</label>
      </template>
      <label v-if="scalarRow">{{ mode === 'melt' ? '标识列' : '索引列' }}
        <select v-model="firstColumn">
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select>
      </label>
      <Phase3VariablePicker v-if="totals" :key="mode" :columns="columns" :sheet-name="active.name"
                            :roles="totalsRoles" :selections="{ rows: options.rows, columns: options.columns, values: options.values }"
                            :disabled="working" @assign="assignTotalRole" />
      <div v-else-if="mode !== 'duplicates'" class="paired-fields">
        <Phase3VariablePicker v-if="mode === 'counts' || mode === 'pivot'" compact
                              :columns="columns" :sheet-name="active.name"
                              :roles="[role(mode === 'counts' ? '计数列' : '透视列')]"
                              :selections="{ columns: options.columns }" :disabled="working"
                              @assign="(r, ids) => assignList('columns', r, ids)" />
        <Phase3VariablePicker v-if="scalarRow" compact :columns="columns" :sheet-name="active.name"
                              :roles="[role('值列', { id: 'values', required: false, hint: '留空使用其余列。', eligible: (_c, i) => i !== firstColumn })]"
                              :selections="{ values: options.values }" :disabled="working"
                              @assign="(r, ids) => assignList('values', r, ids)" />
      </div>
      <label v-if="mode === 'crosstab'">数值列
        <select v-model="scalarValue">
          <option :value="-1">频数</option>
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select>
      </label>
      <label v-if="(mode === 'aggregate' && !isMapped) || (mode === 'crosstab' && scalarValue >= 0)">汇总函数
        <select v-model="options.functions" multiple size="5" required>
          <option v-for="(label, id) in functions" :key="id" :value="id">{{ label }}</option>
        </select>
      </label>
      <label v-if="mode === 'pivot'">汇总函数
        <select v-model="pivotFunction">
          <option v-for="id in pivotFunctions" :key="id" :value="id">{{ functions[id as keyof typeof functions] }}</option>
        </select>
      </label>
      <template v-if="mode === 'aggregate'">
        <label class="checkbox"><input v-model="options.mapped" type="checkbox">逐列指定函数</label>
        <WorksheetPairGrid v-if="isMapped" title="列与函数映射" left-label="汇总列" right-label="汇总函数" :has-rows="true">
          <div v-for="(row, n) in mappings" :key="row.id" class="worksheet-pair-row aggregate-map-row">
            <select v-model="row.column" :aria-label="`第 ${n + 1} 行汇总列`">
              <option :value="-1" disabled>选择汇总列</option>
              <option v-for="(col, i) in columns" :key="i" :value="i"
                :disabled="mappings.some(other => other !== row && other.column === i)">{{ col.name }}</option>
            </select>
            <select v-model="row.fn" :aria-label="`第 ${n + 1} 行汇总函数`">
              <option v-for="(label, id) in functions" :key="id" :value="id">{{ label }}</option>
            </select>
            <button type="button" :aria-label="`移除第 ${n + 1} 行映射`" :disabled="mappings.length === 1"
              @click="mappings.splice(n, 1)">移除</button>
          </div>
          <button type="button" :disabled="mappings.length >= columns.length" @click="mappings.push(newMapping())">添加映射</button>
        </WorksheetPairGrid>
        <label class="checkbox"><input v-model="options.group_index" type="checkbox">将分组列作为索引计算</label>
      </template>
      <label v-if="mode === 'crosstab'" class="checkbox"><input v-model="options.margins" type="checkbox">添加行列合计</label>
      <label v-if="mode === 'melt'">变量列名<input v-model.trim="options.variable" required></label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" type="submit" :disabled="working || incompleteMapping">{{ working ? '计算中…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>
