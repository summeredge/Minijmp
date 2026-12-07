<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { desktop, type Column, type Dataset, type Cell, type GridOperation } from './bridge'

const props = defineProps<{ dataset: Dataset; columns: Column[]; revision: number; busy: boolean
  queryMark?: { bits: Uint8Array; color: string }; widths?: Record<string, number>; zoom?: number
  wrapHeaders?: boolean }>()
const emit = defineEmits<{
  find: []; error: [message: string]; edit: [row: number, column: number, value: string]
  rangeAction: [operation: GridOperation, row: number, column: number, height: number, width: number, wholeColumns: boolean]
  resize: [column: number, width: number]
}>()
const zoomFactor = computed(() => props.zoom ?? 1)
const ROW = computed(() => Math.round(27 * zoomFactor.value))
const HEADER = computed(() => Math.round((props.wrapHeaders ? 52 : 27) * zoomFactor.value))
const COL = 148
const INDEX = computed(() => Math.round(68 * zoomFactor.value))
const SEGMENT = 250_000
const scroller = ref<HTMLElement | null>(null)
const segment = ref(0)
const segmentCount = computed(() => Math.ceil(props.dataset.rows / SEGMENT))
const rowOffset = computed(() => segment.value * SEGMENT)
const rowCount = computed(() => Math.min(props.dataset.rows - rowOffset.value, SEGMENT))
const rowVirtual = useVirtualizer(computed(() => ({
  count: rowCount.value, getScrollElement: () => scroller.value, estimateSize: () => ROW.value,
  overscan: 10, paddingStart: HEADER.value,
})))
const colVirtual = useVirtualizer(computed(() => ({
  count: props.columns.length, getScrollElement: () => scroller.value,
  estimateSize: index => columnWidth(index), overscan: 2, horizontal: true, paddingStart: INDEX.value,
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
const renderWidths = ref<Record<number, number>>({})

function columnWidth(index: number) {
  return renderWidths.value[index]
    ?? Math.max(60, (props.widths?.[props.columns[index]?.name] ?? COL) * zoomFactor.value)
}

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

type Position = { row: number; column: number }
const anchor = ref<Position>()
const endpoint = ref<Position>()
const wholeColumns = ref(false)
const selection = computed(() => {
  const a = anchor.value, b = endpoint.value
  if (!a || !b) return undefined
  return {
    row: Math.min(a.row, b.row), column: Math.min(a.column, b.column),
    height: Math.abs(a.row - b.row) + 1, width: Math.abs(a.column - b.column) + 1,
  }
})

function selected(row: number, column: number) {
  const box = selection.value
  return !!box && row >= box.row && row < box.row + box.height
    && column >= box.column && column < box.column + box.width
}

function startSelection(event: PointerEvent, row: number, column: number) {
  if (event.button !== 0) return
  wholeColumns.value = false
  const cell = { row, column }
  if (!event.shiftKey || !anchor.value) anchor.value = cell
  endpoint.value = cell
  scroller.value?.focus({ preventScroll: true })
}

function extendSelection(event: PointerEvent, row: number, column: number) {
  if (event.buttons === 1 && anchor.value && !wholeColumns.value) endpoint.value = { row, column }
}

function selectRow(event: PointerEvent, row: number) {
  if (event.button !== 0 || !props.columns.length) return
  wholeColumns.value = false
  if (!event.shiftKey || !anchor.value) anchor.value = { row, column: 0 }
  else anchor.value = { row: anchor.value.row, column: 0 }
  endpoint.value = { row, column: props.columns.length - 1 }
  scroller.value?.focus({ preventScroll: true })
}

function selectColumn(event: PointerEvent, column: number) {
  if (event.button !== 0 || !props.dataset.rows) return
  wholeColumns.value = true
  if (!event.shiftKey || !anchor.value) anchor.value = { row: 0, column }
  else anchor.value = { row: 0, column: anchor.value.column }
  endpoint.value = { row: props.dataset.rows - 1, column }
  scroller.value?.focus({ preventScroll: true })
}

function runRange(op: GridOperation) {
  const box = selection.value
  if (props.busy) return
  if (props.dataset.filtered && op !== 'copy') {
    emit('error', '请先关闭筛选，再修改选区。')
    return
  }
  if (!box && op !== 'header') {
    emit('error', '请先选择单元格范围。')
    return
  }
  emit('rangeAction', op, box?.row ?? 0, box?.column ?? 0, box?.height ?? 1, box?.width ?? 1,
    wholeColumns.value)
}

function handleKey(event: KeyboardEvent) {
  const key = event.key.toLowerCase()
  if ((event.ctrlKey || event.metaKey) && key === 'f') {
    event.preventDefault()
    emit('find')
    return
  }
  const operations = { c: 'copy', v: 'paste', x: 'cut' } as const
  const op = (event.ctrlKey || event.metaKey)
    ? operations[key as keyof typeof operations] : key === 'delete' ? 'clear' : undefined
  if (!op || !selection.value) return
  event.preventDefault()
  runRange(op)
}

const locatedRows = shallowRef(new Set<number>())

async function locateRow(row: number) {
  await locateRows([row])
}

async function locateRows(rows: number[]) {
  const row = rows[0]
  if (row === undefined) return
  segment.value = Math.floor(row / SEGMENT)
  locatedRows.value = new Set(rows)
  await nextTick()
  rowVirtual.value.scrollToIndex(row - rowOffset.value, { align: 'center' })
  scroller.value?.focus({ preventScroll: true })
}

async function locateCell(row: number, column: number) {
  anchor.value = endpoint.value = { row, column }
  wholeColumns.value = false
  await locateRow(row)
  colVirtual.value.scrollToIndex(column, { align: 'center' })
}

defineExpose({ locateRow, locateRows, locateCell, runRange, selection })

function queryColor(row: number) {
  const mark = props.queryMark
  return mark && (mark.bits[row >> 3] & (1 << (row & 7))) ? mark.color : undefined
}

function changeSegment() {
  if (scroller.value) scroller.value.scrollTop = 0
}

const resizing = ref<{ column: number; startX: number; startWidth: number }>()

function startResize(event: PointerEvent, column: number) {
  if (event.button !== 0) return
  event.preventDefault()
  resizing.value = { column, startX: event.clientX, startWidth: columnWidth(column) / zoomFactor.value }
  window.addEventListener('pointermove', resizeColumn)
  window.addEventListener('pointerup', finishResize, { once: true })
}

function resizeColumn(event: PointerEvent) {
  const state = resizing.value
  if (!state) return
  renderWidths.value = {
    ...renderWidths.value,
    [state.column]: Math.max(60, Math.min(10000,
      Math.round((state.startWidth + (event.clientX - state.startX) / zoomFactor.value) * zoomFactor.value))),
  }
}

function finishResize() {
  const state = resizing.value
  resizing.value = undefined
  window.removeEventListener('pointermove', resizeColumn)
  if (state) emit('resize', state.column, Math.round(columnWidth(state.column) / zoomFactor.value))
}

watch(() => [props.widths, props.zoom, props.columns], () => colVirtual.value.measure(), { deep: true })
watch(() => props.widths, () => { renderWidths.value = {} }, { deep: true })
watch(() => props.wrapHeaders, () => nextTick(() => rowVirtual.value.measure()))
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
  <div ref="scroller" class="grid-scroller" :class="{ 'wrap-headers': wrapHeaders }" tabindex="0"
       @keydown="handleKey" aria-label="数据表格">
    <div class="grid" :style="gridSize" role="table" :aria-rowcount="dataset.rows + 1" :aria-colcount="columns.length + 1">
      <div class="grid-header" role="row" :style="{ height: HEADER + 'px' }">
        <span class="index" role="columnheader">行</span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="columnheader" @pointerdown.prevent="selectColumn($event, col.index)"
              :aria-colindex="col.index + 2" :style="{ left: col.start + 'px', width: columnWidth(col.index) + 'px' }"
              :title="columns[col.index].name + ' · ' + columns[col.index].dtype">
          {{ columns[col.index].name }}
          <span class="resize" aria-hidden="true" @pointerdown.stop="startResize($event, col.index)"></span>
        </span>
      </div>
      <div v-for="row in visibleRows" :key="row.index" class="grid-row" role="row"
           :aria-rowindex="row.index + rowOffset + 2" :style="{ top: row.start + 'px', '--query-row-color': queryColor(row.index + rowOffset) }"
           :class="{ queried: !!queryColor(row.index + rowOffset), located: locatedRows.has(row.index + rowOffset) }">
        <span class="index" role="rowheader" @pointerdown.prevent="selectRow($event, row.index + rowOffset)">{{ (row.index + rowOffset + 1).toLocaleString() }}</span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="cell"
              :aria-colindex="col.index + 2" :style="{ left: col.start + 'px', width: columnWidth(col.index) + 'px' }"
              :class="{ numeric: typeof cell(row.index, col.index) === 'number', selected: selected(row.index + rowOffset, col.index) }"
              @pointerdown.prevent="startSelection($event, row.index + rowOffset, col.index)"
              @pointerenter="extendSelection($event, row.index + rowOffset, col.index)"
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
.grid-row.queried, .grid-row.queried :deep(.index) { background: var(--query-row-color); }
.grid-cell.selected { background: var(--selected-cell); }
.grid-row.located, .grid-row.located :deep(.index) { background: var(--selected-cell); }
.grid-header .grid-cell { overflow: visible; }
.grid-scroller.wrap-headers .grid-header .grid-cell {
  display: flex; align-items: center; white-space: normal; overflow: hidden; line-height: 1.15;
}
.resize { position: absolute; top: 0; right: -3px; width: 7px; height: 100%; cursor: col-resize; z-index: 3; }
</style>
