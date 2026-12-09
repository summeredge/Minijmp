<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { desktop, type Column, type Dataset, type NewSheet, type TransformAction, type TransformOptions } from './bridge'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

type Selection = { row: number; column: number; height: number; width: number }
const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [result: NewSheet] }>()
const titles = { cells: '数值变换', row: '应用函数', window: '滚动窗口、扩展窗口与移位' }
const functions = ['log', 'exp', 'log10', 'log2', 'round', 'floor', 'ceil', 'trunc', 'subtract',
  'divide', 'mod', 'negative', 'power', 'sin', 'cos', 'tan', 'degrees', 'radians']
const rowFunctions = ['mean', 'std', 'max', 'min', 'sum', ...functions, 'remainder', 'convolve', 'sign']
const windowFunctions = ['mean', 'sum', 'median', 'min', 'max', 'std']
const windowTypes = ['boxcar', 'triang', 'blackman', 'hamming', 'bartlett', 'parzen',
  'bohman', 'blackmanharris', 'nuttall', 'barthann']
const dialog = ref<HTMLDialogElement>()
const action = ref<TransformAction>('cells')
const fn = ref('log')
const source = ref(0)
const selection = ref<Selection>()
const selectedOnly = ref(false)
const working = ref(false)
const error = ref('')
const options = reactive<TransformOptions>({
  columns: [], cells: null, constant: 1, output_name: '', suffix: '_x',
  inplace: false, window: 2, window_type: '', operation: 'rolling window',
})
const choices = computed(() => action.value === 'cells' ? functions : action.value === 'row' ? rowFunctions : windowFunctions)
const inputRoles: VariableRoleSpec[] = [{ id: 'columns', label: '输入列', multiple: true, required: true }]
function assignColumns(_role: string, indices: number[]) { options.columns = indices }

function show(mode: TransformAction, gridSelection?: Selection) {
  action.value = mode
  fn.value = mode === 'cells' ? 'log' : 'mean'
  selection.value = gridSelection
  source.value = gridSelection?.column ?? 0
  selectedOnly.value = !!gridSelection
  Object.assign(options, {
    columns: gridSelection ? Array.from({ length: gridSelection.width }, (_, i) => gridSelection.column + i) : [],
    constant: 1, output_name: '', suffix: mode === 'window' ? '_1' : '_x',
    inplace: false, window: 2, window_type: '', operation: 'rolling window',
  })
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  working.value = true
  error.value = ''
  try {
    const box = selection.value
    const cells: TransformOptions['cells'] = selectedOnly.value && box ? [box.row, box.column, box.height, box.width] : null
    const result = await (await desktop()).transform_worksheet(props.active.name, action.value, fn.value, {
      ...options, cells, columns: action.value === 'window' ? [source.value] : options.columns,
    })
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
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="worksheet-transform-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="worksheet-transform-title">{{ titles[action] }}</h2>
      <template v-if="action === 'window'">
        <label>列<select v-model="source">
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select></label>
        <label>操作<select v-model="options.operation">
          <option value="rolling window">滚动窗口</option><option value="expanding">扩展窗口</option>
          <option value="shift">移位一行</option>
        </select></label>
      </template>
      <Phase3VariablePicker v-if="action === 'row'" compact :columns="columns" :sheet-name="active.name"
                            :roles="inputRoles" :selections="{ columns: options.columns }"
                            :disabled="working" @assign="assignColumns" />
      <label v-if="action !== 'window' || options.operation !== 'shift'">函数<select v-model="fn">
        <option v-for="name in choices" :key="name">{{ name }}</option>
      </select></label>
      <template v-if="action === 'window' && options.operation === 'rolling window'">
        <label>窗口大小<input v-model.number="options.window" type="number" min="1" required></label>
        <label>窗口类型<select v-model="options.window_type">
          <option value="">不加权</option><option v-for="kind in windowTypes" :key="kind">{{ kind }}</option>
        </select></label>
      </template>
      <template v-if="action === 'cells'">
        <label v-if="['subtract', 'divide', 'mod', 'power', 'round'].includes(fn)">常数
          <input v-model.number="options.constant" type="number" step="any" required>
        </label>
        <label>范围<select v-model="selectedOnly">
          <option :value="false">整张工作表</option>
          <option v-if="selection" :value="true">选区（{{ selection.height }} 行 × {{ selection.width }} 列）</option>
        </select></label>
      </template>
      <template v-else>
        <label class="checkbox"><input v-model="options.inplace" type="checkbox">就地更新</label>
        <template v-if="!options.inplace">
          <label v-if="action === 'row'">结果列名<input v-model="options.output_name"></label>
          <label>新列后缀<input v-model="options.suffix"></label>
        </template>
      </template>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" type="submit" :disabled="working">{{ working ? '计算中…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>
