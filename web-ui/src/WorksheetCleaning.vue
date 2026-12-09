<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { desktop, type Column, type Dataset, type NewSheet, type SheetCleaning } from './bridge'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const working = ref(false)
const error = ref('')
const messages = ref<string[]>([])
const preview = ref<{ rows: number; columns: number }>()
const scalarKind = ref<'text' | 'number'>('text')
const scalarNumber = ref(0)
const defaults = (): SheetCleaning => ({
  method: '', symbol: '', limit: 10, drop_columns: false, drop_rows: false,
  how: 'all', subset: [], drop_duplicate_rows: false, drop_duplicate_columns: false, decimals: 0,
})
const options = reactive(defaults())
const subsetRoles: VariableRoleSpec[] = [{ id: 'subset', label: '检查列', multiple: true, hint: '留空使用全部列。' }]
function assignSubset(_role: string, indices: number[]) { options.subset = indices }
watch([options, scalarKind, scalarNumber], () => { preview.value = undefined }, { deep: true })

async function show() {
  Object.assign(options, defaults())
  scalarKind.value = 'text'
  scalarNumber.value = 0
  messages.value = []
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
  working.value = true
  try {
    messages.value = await (await desktop()).worksheet_quality(props.active.name)
    if (!messages.value.length) messages.value = ['未发现缺失、空白或不可转换的数值。']
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

async function run(previewOnly: boolean) {
  working.value = true
  error.value = ''
  try {
    const result = await (await desktop()).clean_dataset(props.active.name, {
      ...options, symbol: scalarKind.value === 'number' ? scalarNumber.value : options.symbol,
    }, previewOnly)
    if (previewOnly) {
      preview.value = result
    } else {
      dialog.value?.close()
      emit('created', result)
    }
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="worksheet-cleaning-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="run(true)">
      <h2 id="worksheet-cleaning-title">缺失值与异常值处理</h2>
      <ul v-if="messages.length" class="quality-summary" aria-label="数据质量摘要">
        <li v-for="message in messages" :key="message">{{ message }}</li>
      </ul>
      <fieldset :disabled="working || active.filtered">
        <legend>填补缺失值</legend>
        <label :class="{ 'full-row': options.method === 'fill scalar' }">填补方式
          <select v-model="options.method">
            <option value="">无</option><option value="fill scalar">填入常数</option>
            <option value="interpolate">线性插值</option><option value="ffill">使用上一个有效值</option>
            <option value="bfill">使用下一个有效值</option>
          </select>
        </label>
        <template v-if="options.method === 'fill scalar'">
          <label>常数类型
            <select v-model="scalarKind"><option value="text">文本</option><option value="number">数值</option></select>
          </label>
          <label>填充值
            <input v-if="scalarKind === 'number'" v-model.number="scalarNumber" type="number" step="any" required>
            <input v-else v-model="options.symbol">
          </label>
        </template>
        <label v-if="options.method === 'ffill' || options.method === 'bfill'">最大连续填补数
          <input v-model.number="options.limit" type="number" min="1" required>
        </label>
      </fieldset>
      <fieldset :disabled="working || active.filtered">
        <legend>删除缺失行列</legend>
        <label class="checkbox"><input v-model="options.drop_columns" type="checkbox">删除缺失列</label>
        <label class="checkbox"><input v-model="options.drop_rows" type="checkbox">删除缺失行</label>
        <label v-if="options.drop_columns || options.drop_rows">删除条件
          <select v-model="options.how"><option value="all">全部缺失</option><option value="any">任一缺失</option></select>
        </label>
        <Phase3VariablePicker v-if="options.drop_rows" compact :columns="columns" :sheet-name="active.name"
                              :roles="subsetRoles" :selections="{ subset: options.subset }"
                              :disabled="working || active.filtered" @assign="assignSubset" />
      </fieldset>
      <fieldset :disabled="working || active.filtered">
        <legend>去重</legend>
        <label class="checkbox"><input v-model="options.drop_duplicate_rows" type="checkbox">删除重复行</label>
        <label class="checkbox"><input v-model="options.drop_duplicate_columns" type="checkbox">删除重名列</label>
      </fieldset>
      <fieldset :disabled="working || active.filtered">
        <legend>数值精度</legend>
        <label>舍入位数（0 为跳过）<input v-model.number="options.decimals" type="number" required></label>
      </fieldset>
      <p v-if="preview" role="status">清洗后 {{ preview.rows }} 行 · {{ preview.columns }} 列</p>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">关闭</button>
        <button :disabled="working || active.filtered">预览</button>
        <button class="primary" type="button" :disabled="working || !preview || active.filtered" @click="run(false)">应用</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.quality-summary { max-height: 8rem; overflow: auto; margin: 0; padding-left: 1.4em; }
fieldset { padding-top: var(--ui-row-gap); border-top: 1px solid var(--ui-border); }
fieldset > label:has(select[multiple]), .full-row { grid-column: 1 / -1; }
</style>
