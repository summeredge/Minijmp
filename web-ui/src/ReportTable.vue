<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { desktop, type Block, type ReportTableFormat } from './bridge'

const props = defineProps<{ block: Extract<Block, { kind: 'table' }>; result?: number; index: number; busy: boolean; hideCaption?: boolean }>()
const emit = defineEmits<{ error: [message: string]; create: [result: number, index: number];
                          export: [result: number, index: number, format: ReportTableFormat];
                          copy: [result: number, index: number] }>()
const offset = ref(0)
const length = props.block.display.length
const rows = shallowRef(props.block.display)
const loading = ref(false)
const showActions = ref(false)

async function move(target: number) {
  if (props.result === undefined || loading.value) return
  loading.value = true
  try {
    rows.value = target === 0 ? props.block.display :
      await (await desktop()).result_table_page(props.result, props.index, target, length)
    offset.value = target
  } catch (error) {
    emit('error', error instanceof Error ? error.message : String(error))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="report-table">
    <div class="table-heading">
      <strong v-if="!hideCaption">{{ block.title }}</strong>
      <button v-if="result !== undefined" type="button" class="table-actions-toggle" :disabled="busy"
              :aria-expanded="showActions" :aria-controls="`table-actions-${result}-${index}`"
              :aria-label="`${block.title || '当前表'}：表格操作`" @click="showActions = !showActions">
        表格操作 {{ showActions ? '▴' : '▾' }}
      </button>
    </div>
    <div v-if="result !== undefined && showActions" :id="`table-actions-${result}-${index}`"
         class="result-actions table-action-list" role="group" :aria-label="`${block.title}：仅操作此表`"
         @keydown.esc.prevent="showActions = false; ($event.currentTarget as HTMLElement).previousElementSibling?.querySelector('button')?.focus()">
      <button :disabled="busy" @click="showActions = false; emit('create', result, index)">另存为工作表</button>
      <button :disabled="busy" @click="showActions = false; emit('copy', result, index)">复制到 Excel</button>
      <span class="format-group">
        <button :disabled="busy" @click="showActions = false; emit('export', result, index, 'csv')">导出 CSV</button>
        <button :disabled="busy" @click="showActions = false; emit('export', result, index, 'xlsx')">导出 Excel</button>
        <button :disabled="busy" @click="showActions = false; emit('export', result, index, 'png')">导出 PNG</button>
      </span>
    </div>
    <table :aria-label="block.title || '报告表格'">
      <thead><tr><th v-for="(label, i) in block.headers" :key="i">{{ label }}</th></tr></thead>
      <tbody><tr v-for="(row, r) in rows" :key="r">
        <td v-for="(value, c) in row" :key="c">{{ value }}</td>
      </tr></tbody>
    </table>
    <div v-if="block.total_rows > length && result !== undefined" class="result-actions">
      <button :disabled="loading || offset === 0" @click="move(offset - length)">上一页</button>
      <span role="status">{{ offset + 1 }}–{{ offset + rows.length }} / {{ block.total_rows }}</span>
      <button :disabled="loading || offset + length >= block.total_rows" @click="move(offset + length)">下一页</button>
    </div>
  </div>
</template>

<style scoped>
.table-heading, .table-action-list, .format-group { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.table-heading { margin-bottom: 4px; }
.table-actions-toggle { margin-inline-start: auto; }
.table-action-list { margin-bottom: 4px; }
.format-group { border-inline-start: 1px solid var(--line); padding-inline-start: 6px; }
</style>
