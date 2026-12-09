<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type Column, type QueryCondition, type QueryResult } from './bridge'

defineProps<{ columns: Column[] }>()
const emit = defineEmits<{ apply: [result: QueryResult, color: string] }>()
const dialog = ref<HTMLDialogElement>()
const sheet = ref('')
const expression = ref('')
const conditions = ref<QueryCondition[]>([])
const showOnly = ref(true)
const color = ref('#dcf1fc')
const busy = ref(false)
const error = ref('')
const operators = ['=', '≠', '>', '≥', '<', '≤', '区间', '为空', '非空', '包含文本', '不含文本',
  '匹配正则', '不匹配正则', '开头是', '结尾是', '长度大于', '数字字符', '小写', '大写']
const noValue = ['为空', '非空', '数字字符', '小写', '大写']

function open(name: string) {
  if (name !== sheet.value) {
    expression.value = ''
    conditions.value = []
  }
  sheet.value = name
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  busy.value = true
  error.value = ''
  try {
    const result = await (await desktop()).query_sheet(sheet.value, expression.value, conditions.value, showOnly.value)
    dialog.value?.close()
    emit('apply', result, color.value)
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    busy.value = false
  }
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools query-dialog" aria-labelledby="query-dialog-title"
          @cancel.prevent="!busy && dialog?.close()">
    <form @submit.prevent="apply">
      <h2 id="query-dialog-title">高级查询</h2>
      <label>布尔表达式 <input v-model="expression" :disabled="busy" placeholder="`温度 °C` >= 20"></label>
      <fieldset :disabled="busy" class="query-conditions">
        <legend>条件</legend>
        <div v-for="(item, index) in conditions" :key="index" class="query-condition">
          <label>连接
            <select v-model="item[4]">
              <option value="AND">且</option><option value="OR">或</option><option value="NOT">异或</option>
            </select>
          </label>
          <label>列
            <select v-model="item[0]"><option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option></select>
          </label>
          <label>运算 <select v-model="item[1]"><option v-for="op in operators" :key="op">{{ op }}</option></select></label>
          <label v-if="!noValue.includes(item[1])">值 <input v-model="item[2]"></label>
          <label v-if="item[1] === '区间'">上限 <input v-model="item[3]"></label>
          <button type="button" :aria-label="`删除条件 ${index + 1}`" @click="conditions.splice(index, 1)">删除</button>
        </div>
        <button type="button" @click="conditions.push([0, '=', '', '', 'AND'])">添加条件</button>
      </fieldset>
      <div class="paired-fields">
        <label class="checkbox"><input v-model="showOnly" :disabled="busy" type="checkbox">只显示匹配行</label>
        <label v-if="!showOnly">高亮颜色 <input v-model="color" :disabled="busy" type="color"></label>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="busy">应用</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.query-dialog { width: min(680px, 92vw); }
.query-conditions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 18px; }
.query-condition { display: flex; grid-column: 1 / -1; flex-wrap: wrap; gap: 8px; align-items: end;
  padding: 8px 0; border-bottom: 1px solid var(--ui-border); }
.query-condition label { grid-template-columns: max-content minmax(96px, 1fr); }
</style>
