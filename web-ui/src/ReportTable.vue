<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { desktop, type Block, type ReportTableFormat } from './bridge'

const props = defineProps<{ block: Extract<Block, { kind: 'table' }>; result?: number; index: number; busy: boolean }>()
const emit = defineEmits<{ error: [message: string]; create: [result: number, index: number];
                          export: [result: number, index: number, format: ReportTableFormat];
                          copy: [result: number, index: number] }>()
const offset = ref(0)
const length = props.block.display.length
const rows = shallowRef(props.block.display)
const loading = ref(false)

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
    <div v-if="result !== undefined" class="result-actions">
      <button :disabled="busy" @click="emit('create', result, index)">另存为工作表</button>
      <button :disabled="busy" @click="emit('export', result, index, 'csv')">导出 CSV</button>
      <button :disabled="busy" @click="emit('export', result, index, 'xlsx')">导出 Excel</button>
      <button :disabled="busy" @click="emit('export', result, index, 'png')">导出 PNG</button>
      <button :disabled="busy" @click="emit('copy', result, index)">复制到 Excel</button>
    </div>
    <table>
      <caption>{{ block.title }}</caption>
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
