<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { desktop, type Column, type Dataset, type Cell } from './bridge'

const props = defineProps<{ dataset: Dataset; columns: Column[]; revision: number; busy: boolean }>()
const emit = defineEmits<{ error: [message: string]; edit: [row: number, column: number, value: string] }>()
const ROW = 27
const COL = 148
const INDEX = 68
const SEGMENT = 250_000
const scroller = ref<HTMLElement | null>(null)
const segment = ref(0)
const segmentCount = computed(() => Math.ceil(props.dataset.rows / SEGMENT))
const rowOffset = computed(() => segment.value * SEGMENT)
const rowCount = computed(() => Math.min(props.dataset.rows - rowOffset.value, SEGMENT))
const rowVirtual = useVirtualizer(computed(() => ({
  count: rowCount.value, getScrollElement: () => scroller.value, estimateSize: () => ROW,
  overscan: 10, paddingStart: ROW,
})))
const colVirtual = useVirtualizer(computed(() => ({
  count: props.columns.length, getScrollElement: () => scroller.value, estimateSize: () => COL,
  overscan: 2, horizontal: true, paddingStart: INDEX,
})))
const visibleRows = computed(() => rowVirtual.value.getVirtualItems())
const visibleCols = computed(() => colVirtual.value.getVirtualItems())
const gridSize = computed(() => ({
  height: `${rowVirtual.value.getTotalSize()}px`, width: `${colVirtual.value.getTotalSize()}px`,
}))
const range = computed(() => {
  if (!visibleRows.value.length || !visibleCols.value.length) return null
  const row = Math.floor(visibleRows.value[0].index / 64) * 64
  const col = Math.floor(visibleCols.value[0].index / 16) * 16
  const lastRow = visibleRows.value.at(-1)!.index
  const lastCol = visibleCols.value.at(-1)!.index
  const rows = Math.min(rowCount.value - row, Math.ceil((lastRow + 1 - row) / 64) * 64)
  const cols = Math.min(props.columns.length - col, Math.ceil((lastCol + 1 - col) / 16) * 16)
  return [row + rowOffset.value, rows, col, cols].join(':')
})
const page = shallowRef<{ row: number; col: number; cells: Cell[][] }>()

watch([range, () => props.revision], ([key], _, onCleanup) => {
  if (!key) return
  let current = true
  const request = window.setTimeout(async () => {
    const [row, rows, col, cols] = key.split(':').map(Number)
    try {
      const cells = await (await desktop()).page(props.dataset.name, row, rows, col, cols)
      if (current) page.value = { row, col, cells }
    } catch (error) {
      if (current) emit('error', (error as Error).message)
    }
  }, 12)
  onCleanup(() => { current = false; clearTimeout(request) })
}, { flush: 'post', immediate: true })

function cell(row: number, col: number) {
  const data = page.value
  return data?.cells[row + rowOffset.value - data.row]?.[col - data.col]
}

function edit(row: number, col: number) {
  if (!props.busy && !props.dataset.filtered) {
    emit('edit', row + rowOffset.value, col, String(cell(row, col) ?? ''))
  }
}

const locatedRow = ref<number>()

async function locateRow(row: number) {
  segment.value = Math.floor(row / SEGMENT)
  locatedRow.value = row
  await nextTick()
  rowVirtual.value.scrollToIndex(row - rowOffset.value, { align: 'center' })
  scroller.value?.focus({ preventScroll: true })
}

defineExpose({ locateRow })

function changeSegment() {
  if (scroller.value) scroller.value.scrollTop = 0
}
</script>

<template>
  <div v-if="segmentCount > 1" class="range-picker">
    <label>行范围
      <select v-model="segment" @change="changeSegment">
        <option v-for="part in segmentCount" :key="part" :value="part - 1">
          {{ ((part - 1) * SEGMENT + 1).toLocaleString() }}–{{ Math.min(part * SEGMENT, dataset.rows).toLocaleString() }}
        </option>
      </select>
    </label>
  </div>
  <div ref="scroller" class="grid-scroller" tabindex="0" aria-label="数据表格">
    <div class="grid" :style="gridSize" role="table" :aria-rowcount="dataset.rows + 1" :aria-colcount="columns.length + 1">
      <div class="grid-header" role="row">
        <span class="index" role="columnheader">行</span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="columnheader"
              :aria-colindex="col.index + 2" :style="{ left: col.start + 'px', width: COL + 'px' }"
              :title="columns[col.index].name + ' · ' + columns[col.index].dtype">
          {{ columns[col.index].name }}
        </span>
      </div>
      <div v-for="row in visibleRows" :key="row.index" class="grid-row" role="row"
           :class="{ located: row.index + rowOffset === locatedRow }"
           :aria-rowindex="row.index + rowOffset + 2" :style="{ top: row.start + 'px' }">
        <span class="index" role="rowheader">{{ (row.index + rowOffset + 1).toLocaleString() }}</span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="cell"
              :aria-colindex="col.index + 2" :style="{ left: col.start + 'px', width: COL + 'px' }"
              :class="{ numeric: typeof cell(row.index, col.index) === 'number' }"
              :title="String(cell(row.index, col.index) ?? '')"
              :tabindex="row.index === 0 && col.index === 0 ? 0 : -1"
              @dblclick="edit(row.index, col.index)" @keydown.enter="edit(row.index, col.index)">
          {{ cell(row.index, col.index) }}
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.grid-row.located, .grid-row.located :deep(.index) { background: #d9efe9; }
</style>
