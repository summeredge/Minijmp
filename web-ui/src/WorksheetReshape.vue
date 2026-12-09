<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { desktop, type Column, type Dataset, type DuplicateRows, type NewSheet, type ReshapeAction, type ReshapeOptions } from './bridge'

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
const firstColumn = ref(0)
const scalarValue = ref(-1)
const pivotFunction = ref('mean')
const working = ref(false)
const error = ref('')
const totals = computed(() => mode.value === 'aggregate' || mode.value === 'crosstab')
const scalarRow = computed(() => mode.value === 'pivot' || mode.value === 'melt')

function show(action: ReshapeAction | 'duplicates') {
  mode.value = action
  Object.assign(options, defaults())
  firstColumn.value = 0
  scalarValue.value = -1
  pivotFunction.value = 'mean'
  keepDuplicate.value = 'first'
  removeDuplicates.value = false
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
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
      values: mode.value === 'crosstab' ? (scalarValue.value < 0 ? [] : [scalarValue.value]) : options.values,
      functions: mode.value === 'pivot' ? [pivotFunction.value] : options.functions }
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
        <label>比较列（留空使用全部列）
          <select v-model="options.columns" multiple size="5">
            <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
          </select>
        </label>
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
      <div class="paired-fields">
        <label v-if="totals">{{ mode === 'aggregate' ? '分组列' : '行分组列' }}
          <select v-model="options.rows" multiple required size="5">
            <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
          </select>
        </label>
        <label v-if="mode === 'counts' || mode === 'crosstab' || mode === 'pivot'">
          {{ mode === 'counts' ? '计数列' : mode === 'pivot' ? '透视列' : '列分组列' }}
          <select v-model="options.columns" multiple required size="5">
            <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
          </select>
        </label>
        <label v-if="mode === 'aggregate' || scalarRow">{{ mode === 'aggregate' ? '汇总列' : '值列（留空使用其余列）' }}
          <select v-model="options.values" multiple :required="mode === 'aggregate'" size="5">
            <option v-for="(col, i) in columns" :key="i" :value="i"
              :disabled="scalarRow && i === firstColumn">{{ col.name }}</option>
          </select>
        </label>
      </div>
      <label v-if="mode === 'crosstab'">数值列
        <select v-model="scalarValue">
          <option :value="-1">频数</option>
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select>
      </label>
      <label v-if="mode === 'aggregate' || (mode === 'crosstab' && scalarValue >= 0)">汇总函数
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
        <label class="checkbox"><input v-model="options.mapped" type="checkbox">按所列顺序逐一配对函数</label>
        <label class="checkbox"><input v-model="options.group_index" type="checkbox">将分组列作为索引计算</label>
      </template>
      <label v-if="mode === 'crosstab'" class="checkbox"><input v-model="options.margins" type="checkbox">添加行列合计</label>
      <label v-if="mode === 'melt'">变量列名<input v-model.trim="options.variable" required></label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" type="submit" :disabled="working">{{ working ? '计算中…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>
