<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { desktop, type Block } from './bridge'

const props = defineProps<{ block: Extract<Block, { kind: 'table' }>; result?: number; index: number }>()
const emit = defineEmits<{ error: [message: string] }>()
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
