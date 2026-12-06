<script setup lang="ts">
import { reactive, ref } from 'vue'
import { desktop, type Column, type ConversionAction, type ConversionOptions, type Dataset, type NewSheet } from './bridge'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const action = ref<ConversionAction>('numeric')
const numericColumns = ref<number[]>([])
const source = ref(0)
const working = ref(false)
const error = ref('')
const defaults = (mode: string): ConversionOptions => ({
  mode, currency: true, remove_text: true, fill_empty: false, output_name: '', prefix: '', bins: '', labels: '',
})
const options = reactive(defaults('float'))

function show(kind: ConversionAction, selection?: { column: number; width: number }) {
  action.value = kind
  source.value = selection?.column ?? 0
  numericColumns.value = selection ? Array.from({ length: selection.width }, (_, index) => source.value + index) : []
  Object.assign(options, defaults(kind === 'numeric' ? 'float' : 'category'))
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  working.value = true
  error.value = ''
  try {
    const ids = action.value === 'numeric' ? numericColumns.value : [source.value]
    const result = await (await desktop()).convert_worksheet_columns(props.active.name, action.value, ids, { ...options })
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
  <dialog ref="dialog" class="worksheet-tools" @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2>{{ action === 'numeric' ? '转换为数值' : '创建分类变量' }}</h2>
      <template v-if="action === 'numeric'">
        <label>转换列（留空使用全部列）
          <select v-model="numericColumns" multiple size="5">
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
        <label>转换类型
          <select v-model="options.mode"><option value="float">浮点数</option><option value="int">整数</option></select>
        </label>
        <label class="checkbox"><input v-model="options.currency" type="checkbox">处理货币格式</label>
        <label class="checkbox"><input v-model="options.remove_text" type="checkbox">移除非数值文本</label>
        <label class="checkbox"><input v-model="options.fill_empty" type="checkbox">空值填零</label>
      </template>
      <template v-else>
        <label>来源列
          <select v-model="source">
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
        <label>输出方式
          <select v-model="options.mode">
            <option value="category">分类变量</option><option value="codes">整数编码</option>
            <option value="dummies">指示列</option><option value="bins">数值分箱</option>
          </select>
        </label>
        <label v-if="options.mode !== 'dummies'">输出列名<input v-model.trim="options.output_name"></label>
        <label v-else>指示列前缀<input v-model.trim="options.prefix"></label>
        <template v-if="options.mode === 'bins'">
          <label>分箱数或逗号分隔的边界<input v-model.trim="options.bins" required></label>
          <label>边界区间名称（逗号分隔）<input v-model.trim="options.labels"></label>
        </template>
      </template>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="working">{{ working ? '正在转换…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>
