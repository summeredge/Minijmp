<script setup lang="ts">
import { ref, watch } from 'vue'
import { desktop, type CellMatchPage, type CellSearch, type Column } from './bridge'

defineProps<{ columns: Column[] }>()
const emit = defineEmits<{ locate: [row: number, column: number]; replaced: []; highlight: [search?: CellSearch] }>()
const limit = 100
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const filtered = ref(false)
const query = ref('')
const replacement = ref('')
const caseSensitive = ref(false)
const offset = ref(0)
const result = ref<CellMatchPage>()
const busy = ref(false)
const error = ref('')
const count = ref<number>()
watch([query, caseSensitive], () => {
  emit('highlight')
  result.value = undefined
  count.value = undefined
  error.value = ''
})

async function find(start = 0) {
  busy.value = true
  error.value = ''
  count.value = undefined
  try {
    result.value = await (await desktop()).find_cells(name.value, query.value, caseSensitive.value, start, limit)
    emit('highlight', result.value.total ? { query: query.value, caseSensitive: caseSensitive.value } : undefined)
    offset.value = start
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    busy.value = false
  }
}

async function replaceAll() {
  busy.value = true
  error.value = ''
  try {
    count.value = await (await desktop()).replace_cells(name.value, query.value, replacement.value, caseSensitive.value)
    result.value = undefined
    emit('highlight')
    if (count.value) emit('replaced')
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    busy.value = false
  }
}

function locate(row: number, column: number) {
  dialog.value?.close()
  emit('locate', row, column)
}

function open(sheet: string, isFiltered: boolean) {
  name.value = sheet
  filtered.value = isFiltered
  result.value = undefined
  count.value = undefined
  error.value = ''
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="find-replace-title"
          @cancel.prevent="!busy && dialog?.close()">
    <form @submit.prevent="find()">
      <h2 id="find-replace-title">查找与替换</h2>
      <div class="paired-fields">
        <label>查找整格内容 <input v-model="query" :disabled="busy" required autofocus></label>
        <label v-if="!filtered">替换为 <input v-model="replacement" :disabled="busy"></label>
      </div>
      <label class="checkbox"><input v-model="caseSensitive" :disabled="busy" type="checkbox">区分大小写</label>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="count !== undefined" role="status">已替换 {{ count }} 个单元格</p>
      <template v-if="result">
        <p role="status">找到 {{ result.total }} 个单元格</p>
        <div v-if="result.matches.length" class="match-list">
          <table>
            <thead><tr><th>行号</th><th>列</th><th>值</th><th></th></tr></thead>
            <tbody><tr v-for="cell in result.matches" :key="`${cell.row}-${cell.column}`">
              <td>{{ cell.row + 1 }}</td><td>{{ columns[cell.column]?.name }}</td><td>{{ cell.value }}</td>
              <td><button type="button" :disabled="busy" @click="locate(cell.row, cell.column)">定位</button></td>
            </tr></tbody>
          </table>
        </div>
        <div v-if="result.total > limit" class="dialog-actions">
          <button type="button" :disabled="busy || offset === 0" @click="find(offset - limit)">上一页</button>
          <button type="button" :disabled="busy || offset + limit >= result.total" @click="find(offset + limit)">下一页</button>
        </div>
      </template>
      <div class="dialog-actions">
        <button type="button" :disabled="busy" @click="dialog?.close()">关闭</button>
        <button v-if="result?.total" type="button" :disabled="busy" @click="emit('highlight')">清除高亮</button>
        <button v-if="!filtered" type="button" :disabled="busy || !query.trim()" @click="replaceAll">全部替换</button>
        <button class="primary" :disabled="busy || !query.trim()">查找全部</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.match-list { max-height: 14rem; overflow: auto; }
.match-list table { width: 100%; text-align: left; }
</style>
