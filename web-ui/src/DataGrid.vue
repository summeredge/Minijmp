<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useVirtualizer } from '@tanstack/vue-virtual'
import { desktop, type CellSearch, type Column, type Dataset, type DisplaySettings, type GridOperation, type GridPage, type IndexOperation } from './bridge'

const props = defineProps<{ dataset: Dataset; columns: Column[]; revision: number; busy: boolean
  queryMark?: { bits: Uint8Array; color: string }; widths?: Record<string, number>; zoom?: number
  wrapHeaders?: boolean; cellSearch?: CellSearch; rowHeight?: number; baseColumnWidth?: number
  numberPrecision?: number; thousandsSeparator?: boolean }>()
const emit = defineEmits<{
  find: []; error: [message: string]; edit: [row: number, column: number, value: string]
  editValue: [row: number, column: number, value: string]
  rangeAction: [operation: GridOperation, row: number, column: number, height: number, width: number, wholeColumns: boolean]
  resize: [column: number, width: number]
  rowAction: [operation: 'insert-rows' | 'duplicate-selected-rows' | 'delete-rows' | 'append-rows' | 'append-column']
  columnAction: [operation: 'filter' | 'formula' | 'rename-column', column: number]
  convertNumeric: [selection: { column: number; width: number }]
  sort: [ascending: boolean]
  indexAction: [operation: IndexOperation, value?: boolean | string]
  plot: []
  history: [redo: boolean]
  displayChange: [name: string, settings: DisplaySettings]
  worksheetText: [mode: 'info' | 'text']
}>()
const zoomFactor = computed(() => props.zoom ?? 1)
const ROW = computed(() => Math.round((props.rowHeight ?? 27) * zoomFactor.value))
const header = ref<HTMLElement>()
const measuredHeader = ref(0)
const HEADER = computed(() => measuredHeader.value || ROW.value)
// One measurement for the currently rendered (virtualized) header. Its actual
// height is also the start offset used by the virtual rows.
watch(header, (element, _, onCleanup) => {
  if (!element) return
  const measure = () => { measuredHeader.value = element.getBoundingClientRect().height }
  const observer = new ResizeObserver(measure)
  observer.observe(element)
  onCleanup(() => observer.disconnect())
  measure()
}, { flush: 'post' })
const INDEX = computed(() => Math.round(68 * zoomFactor.value))
const SEGMENT = 250_000
const scroller = ref<HTMLElement | null>(null)
const segment = ref(0)
const segmentCount = computed(() => Math.ceil(props.dataset.rows / SEGMENT))
const rowOffset = computed(() => segment.value * SEGMENT)
const rowCount = computed(() => Math.min(props.dataset.rows - rowOffset.value, SEGMENT))
const rowVirtual = useVirtualizer(computed(() => ({
  count: rowCount.value, getScrollElement: () => scroller.value, estimateSize: () => ROW.value,
  overscan: 10, paddingStart: HEADER.value, scrollPaddingStart: HEADER.value,
})))
const colVirtual = useVirtualizer(computed(() => ({
  count: props.columns.length, getScrollElement: () => scroller.value,
  estimateSize: index => columnWidth(index), overscan: 2, horizontal: true,
  paddingStart: INDEX.value, scrollPaddingStart: INDEX.value,
})))
const visibleRows = computed(() => rowVirtual.value.getVirtualItems())
const visibleCols = computed(() => colVirtual.value.getVirtualItems())
const gridSize = computed(() => ({
  height: `${rowVirtual.value.getTotalSize()}px`, width: `${colVirtual.value.getTotalSize()}px`,
  '--grid-row-height': `${ROW.value}px`, '--grid-index-width': `${INDEX.value}px`,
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
const page = shallowRef<GridPage & { row: number; col: number; revision: number }>()
const formatRevision = ref(0)
function columnWidth(index: number) {
  return Math.max(60, (props.widths?.[props.columns[index]?.name] ?? (props.baseColumnWidth ?? 148)) * zoomFactor.value)
}

watch([range, () => props.revision, formatRevision, () => props.cellSearch], ([key, revision, , search], _, onCleanup) => {
  if (!key) return
  let current = true
  const request = window.setTimeout(async () => {
    const [row, rows, col, cols] = key.split(':').map(Number)
    try {
      const data = await (await desktop()).grid_page(props.dataset.name, row, rows, col, cols, search)
      if (current) page.value = { row, col, revision, ...data }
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

function cellColor(row: number, col: number) {
  const data = page.value
  return data?.colors[row + rowOffset.value - data.row]?.[col - data.col]
}

function cellMatches(row: number, col: number) {
  const data = page.value
  return props.cellSearch && data?.matches?.[row + rowOffset.value - data.row]?.[col - data.col]
}

function rowLabel(row: number) {
  return page.value?.index_labels?.[row - page.value.row] ?? (row + 1).toLocaleString()
}

function edit(row: number, col: number) {
  if (!props.busy && !props.dataset.filtered) {
    emit('edit', row + rowOffset.value, col, String(cell(row, col) ?? ''))
  }
}

function displayCell(value: unknown) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return value
  const precision = Math.max(0, Math.min(12, props.numberPrecision ?? 3))
  if (Number.isInteger(value)) {
    return props.thousandsSeparator ? value.toLocaleString('en-US') : String(value)
  }
  if (precision === 0) return String(value)
  if (Math.abs(value) < 1) return value.toPrecision(precision)
  if (props.thousandsSeparator) {
    return value.toLocaleString('en-US', { minimumFractionDigits: precision, maximumFractionDigits: precision })
  }
  return value.toFixed(precision)
}

type Position = { row: number; column: number }
const anchor = ref<Position>()
const endpoint = ref<Position>()
type SelectionKind = 'cell' | 'row' | 'column'
const selectionKind = ref<SelectionKind>('cell')
type GridViewState = { anchor?: Position; endpoint?: Position; selectionKind: SelectionKind
  segment: number; scrollTop: number; scrollLeft: number }
const wholeColumns = computed(() => selectionKind.value === 'column')
const context = ref<{ kind: SelectionKind; row: number; column: number; x: number; y: number }>()
const columnNameDialog = ref<HTMLDialogElement>()
const columnNameInput = ref<HTMLTextAreaElement>()
const fullColumnName = ref('')
const colorDialog = ref<HTMLDialogElement>()
type FormatMode = 'color' | 'values' | 'align'
const colorMode = ref<FormatMode>('color')
const formatLabels = { color: '设置颜色', values: '按值配色', align: '设置对齐方式' }
const cellFill = ref('#dcf1fc')
const palette = ref('jet')
const alignment = ref('left')
const indexDialog = ref<HTMLDialogElement>()
const indexMode = ref<'rename' | 'reset'>('rename')
const indexName = ref('')
const dropIndex = ref(false)

function runIndex(operation: IndexOperation) {
  closeContext()
  if (operation === 'rename' || operation === 'reset') {
    indexMode.value = operation
    indexName.value = page.value?.index_name ?? ''
    dropIndex.value = false
    indexDialog.value?.showModal()
  } else {
    emit('indexAction', operation)
  }
}

function submitIndex() {
  indexDialog.value?.close()
  emit('indexAction', indexMode.value, indexMode.value === 'reset' ? dropIndex.value : indexName.value)
}

function openColors(mode: FormatMode) {
  closeContext()
  colorMode.value = mode
  colorDialog.value?.showModal()
}

async function applyColors(mode: FormatMode | 'clear') {
  const box = selection.value
  if (!box || props.busy || props.dataset.filtered) return
  closeContext()
  colorDialog.value?.close()
  try {
    const name = props.dataset.name
    const settings = await (await desktop()).format_cells(name, box.row, box.column, box.height, box.width,
      mode, mode === 'color' ? cellFill.value : mode === 'values' ? palette.value : mode === 'align' ? alignment.value : undefined)
    if (mode === 'clear') emit('displayChange', name, settings)
    formatRevision.value++
  } catch (failure) {
    emit('error', (failure as Error).message || String(failure))
  }
}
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

const editing = ref<{ row: number; column: number; value: string; original: string }>()

// While a virtual page is loading, keep the typed text for just this cell.
// Never create an apparently empty editor (or commit) without its original value.
const pendingWarning = '等待加载时的后续按键未生效，请在就绪后重新输入。'
let pendingEdit: (Position & { selectText: boolean; initial?: string; enter?: boolean; rejected?: boolean }) | undefined

function cancelPendingEdit() {
  pendingEdit = undefined
}
watch([anchor, endpoint, () => props.revision], cancelPendingEdit, { flush: 'sync' })
watch(page, () => {
  const request = pendingEdit
  cancelPendingEdit()
  if (!request || !scroller.value?.contains(document.activeElement)) return
  const { row, column, selectText, initial } = request
  if (cell(row - rowOffset.value, column) === undefined) return
  beginCellEdit(row, column, selectText, initial)
  if (request.enter) void commitCellEdit('down')
  // Starting the original save clears the status bar; keep rejected input visible.
  if (request.rejected) emit('error', pendingWarning)
})

function beginCellEdit(row: number, column: number, selectText = false, initial?: string) {
  if (props.busy || props.dataset.filtered) return
  // Both pointer and keyboard targets are absolute. Only cell() takes a segment-local row.
  const value = page.value?.revision === props.revision ? cell(row - rowOffset.value, column) : undefined
  if (value === undefined) {
    if (initial !== undefined && pendingEdit?.row === row && pendingEdit.column === column) {
      initial = (pendingEdit.initial ?? '') + initial
    }
    pendingEdit = { row, column, selectText, initial }
    return
  }
  cancelPendingEdit()
  const original = String(value ?? '')
  editing.value = { row, column, value: initial ?? original, original }
  void nextTick(() => {
    // Exactly one cell is editing. A template ref inside v-for is an array.
    const input = scroller.value?.querySelector<HTMLInputElement>('.cell-editor')
    if (!input) return
    input.focus({ preventScroll: true })
    if (selectText) input.select()
    else input.setSelectionRange(input.value.length, input.value.length)
  })
}

async function commitCellEdit(move?: 'up' | 'down' | 'left' | 'right' | 'previous' | 'next') {
  const state = editing.value
  if (!state) return
  editing.value = undefined
  if (state.value !== state.original) emit('editValue', state.row, state.column, state.value)
  else scroller.value?.focus({ preventScroll: true })
  if (move === 'previous' || move === 'next') await moveByTab(move === 'previous')
  else if (move) await moveActive(
    move === 'up' ? -1 : move === 'down' ? 1 : 0,
    move === 'left' ? -1 : move === 'right' ? 1 : 0,
  )
}

function cancelCellEdit() {
  editing.value = undefined
  scroller.value?.focus({ preventScroll: true })
}

function editorKey(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === 'Enter') {
    event.preventDefault()
    void commitCellEdit('down')
  } else if (event.key === 'Tab') {
    const state = editing.value
    const canMove = state && (event.shiftKey
      ? state.row > 0 || state.column > 0
      : state.row + 1 < props.dataset.rows || state.column + 1 < props.columns.length)
    if (canMove) {
      event.preventDefault()
      void commitCellEdit(event.shiftKey ? 'previous' : 'next')
    } else {
      void commitCellEdit()
    }
  } else if (event.key === 'Escape') {
    event.preventDefault()
    cancelCellEdit()
  } else if (event.key.startsWith('Arrow')) {
    event.preventDefault()
    void commitCellEdit(event.key === 'ArrowUp' ? 'up' : event.key === 'ArrowDown' ? 'down'
      : event.key === 'ArrowLeft' ? 'left' : 'right')
  }
}

function beginCellFromEnter(event: KeyboardEvent, row: number, column: number) {
  if (event.isComposing || event.keyCode === 229) return
  if (pendingEdit) handleKey(event)
  else {
    event.preventDefault()
    beginCellEdit(row, column)
  }
}

function activeCell(): Position {
  return endpoint.value ?? anchor.value ?? {
    row: locatedRows.value.values().next().value ?? rowOffset.value, column: 0,
  }
}

async function revealCell(row: number, column: number) {
  const target = Math.floor(row / SEGMENT)
  if (target !== segment.value) {
    segment.value = target
    await nextTick()
  }
  rowVirtual.value.scrollToIndex(row - rowOffset.value, { align: 'auto' })
  colVirtual.value.scrollToIndex(column, { align: 'auto' })
  scroller.value?.focus({ preventScroll: true })
}

async function moveActive(deltaRow: number, deltaColumn: number, extend = false) {
  if (!props.dataset.rows || !props.columns.length) return
  const from = activeCell()
  const row = Math.max(0, Math.min(props.dataset.rows - 1, from.row + deltaRow))
  const column = Math.max(0, Math.min(props.columns.length - 1, from.column + deltaColumn))
  if (extend) {
    if (!anchor.value) anchor.value = { ...from }
    endpoint.value = { row, column }
  } else {
    anchor.value = endpoint.value = { row, column }
  }
  selectionKind.value = 'cell'
  await revealCell(row, column)
}

async function moveByTab(backward: boolean) {
  const current = activeCell()
  if (backward) {
    if (current.column > 0) return moveActive(0, -1)
    if (current.row > 0) {
      const row = current.row - 1
      anchor.value = endpoint.value = { row, column: props.columns.length - 1 }
      selectionKind.value = 'cell'
      return revealCell(row, props.columns.length - 1)
    }
    return
  }
  if (current.column + 1 < props.columns.length) return moveActive(0, 1)
  if (current.row + 1 < props.dataset.rows) {
    const row = current.row + 1
    anchor.value = endpoint.value = { row, column: 0 }
    selectionKind.value = 'cell'
    return revealCell(row, 0)
  }
}

function viewState(): GridViewState {
  return {
    anchor: anchor.value ? { ...anchor.value } : undefined,
    endpoint: endpoint.value ? { ...endpoint.value } : undefined,
    selectionKind: selectionKind.value,
    segment: segment.value,
    scrollTop: scroller.value?.scrollTop ?? 0,
    scrollLeft: scroller.value?.scrollLeft ?? 0,
  }
}

async function restoreView(state?: GridViewState) {
  if (!state) return
  const valid = (position?: Position): position is Position => !!position && position.row < props.dataset.rows
    && position.column < props.columns.length
  selectionKind.value = 'cell'
  anchor.value = endpoint.value = undefined
  if (valid(state.anchor) && valid(state.endpoint)) {
    selectionKind.value = state.selectionKind
    anchor.value = { ...state.anchor }
    endpoint.value = { ...state.endpoint }
  }
  segment.value = Math.min(state.segment, Math.max(0, segmentCount.value - 1))
  await nextTick()
  if (!scroller.value) return
  scroller.value.scrollTop = state.scrollTop
  scroller.value.scrollLeft = state.scrollLeft
  scroller.value.focus({ preventScroll: true })
}

function selectAll() {
  closeContext()
  if (!props.dataset.rows || !props.columns.length) return
  selectionKind.value = 'cell'
  anchor.value = { row: 0, column: 0 }
  endpoint.value = { row: props.dataset.rows - 1, column: props.columns.length - 1 }
}

function startSelection(event: PointerEvent, row: number, column: number) {
  if (event.button !== 0) return
  selectionKind.value = 'cell'
  const cell = { row, column }
  if (!event.shiftKey || !anchor.value) anchor.value = cell
  endpoint.value = cell
  scroller.value?.focus({ preventScroll: true })
}

function extendSelection(event: PointerEvent, row: number, column: number) {
  if (event.buttons === 1 && anchor.value && selectionKind.value === 'cell') endpoint.value = { row, column }
}

function selectRow(event: PointerEvent, row: number) {
  if (event.button !== 0 || !props.columns.length) return
  selectionKind.value = 'row'
  if (!event.shiftKey || !anchor.value) anchor.value = { row, column: 0 }
  else anchor.value = { row: anchor.value.row, column: 0 }
  endpoint.value = { row, column: props.columns.length - 1 }
  scroller.value?.focus({ preventScroll: true })
}

function selectColumn(event: PointerEvent, column: number) {
  if (event.button !== 0 || !props.dataset.rows) return
  selectionKind.value = 'column'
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
  const operation = op === 'paste' && selectionKind.value !== 'cell' ? 'paste-exact' : op
  emit('rangeAction', operation, box?.row ?? 0, box?.column ?? 0, box?.height ?? 1, box?.width ?? 1,
    wholeColumns.value)
}

function openContext(point: { clientX: number; clientY: number }, kind: SelectionKind, row: number, column: number) {
  if (props.busy || !props.dataset.rows || !props.columns.length) return
  const box = selection.value
  const keep = kind === 'cell' ? selected(row, column)
    : kind === 'row' ? !wholeColumns.value && box?.width === props.columns.length && selected(row, 0)
    : wholeColumns.value && selected(0, column)
  if (!keep) {
    anchor.value = { row, column }
    endpoint.value = {
      row: kind === 'column' ? props.dataset.rows - 1 : row,
      column: kind === 'row' ? props.columns.length - 1 : column,
    }
  }
  if (kind !== 'cell' || !keep) selectionKind.value = kind
  context.value = { kind, row, column, x: point.clientX, y: point.clientY }
  void nextTick(() => {
    const menu = contextMenu.value
    if (!menu || !context.value) return
    context.value.x = Math.max(0, Math.min(context.value.x, window.innerWidth - menu.offsetWidth))
    context.value.y = Math.max(0, Math.min(context.value.y, window.innerHeight - menu.offsetHeight))
    menu.focus({ preventScroll: true })
  })
}

const contextMenu = ref<HTMLElement>()
function closeContext() {
  context.value = undefined
  scroller.value?.focus({ preventScroll: true })
}

function showColumnName(column: number) {
  fullColumnName.value = props.columns[column]?.name ?? ''
  closeContext()
  columnNameDialog.value?.showModal()
  void nextTick(() => columnNameInput.value?.focus({ preventScroll: true }))
}

function contextRange(op: GridOperation) {
  closeContext()
  runRange(op)
}

function handleKey(event: KeyboardEvent) {
  if (editing.value || event.isComposing || event.keyCode === 229) return
  const key = event.key.toLowerCase()
  if (pendingEdit) {
    if (key === 'escape') {
      event.preventDefault()
      cancelPendingEdit()
      return
    }
    // Enter seals this cell's value. Never merge a second entry into the first
    // while waiting for its original value. Esc or moving away still cancels.
    if (pendingEdit.enter && (event.key.length === 1 || ['enter', 'f2', 'backspace', 'delete'].includes(key))) {
      event.preventDefault()
      pendingEdit.rejected = true
      emit('error', pendingWarning)
      return
    }
    if (key === 'enter' || key === 'f2' || key === 'backspace' || key === 'delete') {
      event.preventDefault()
      if (key === 'enter') pendingEdit.enter = true
      if (key === 'backspace' && pendingEdit.initial) pendingEdit.initial = pendingEdit.initial.slice(0, -1)
      return
    }
  }
  if (key === 'contextmenu' || (event.shiftKey && key === 'f10')) {
    if (!props.columns.length) return
    event.preventDefault()
    const { row, column } = activeCell()
    if (!props.dataset.rows) {
      showColumnName(column)
      return
    }
    const bounds = scroller.value?.querySelector(`.grid-header [aria-colindex="${column + 2}"]`)?.getBoundingClientRect()
      ?? scroller.value?.getBoundingClientRect()
    if (bounds) openContext({ clientX: bounds.left, clientY: bounds.bottom }, wholeColumns.value ? 'column' : 'cell', row, column)
    return
  }
  if ((event.ctrlKey || event.metaKey) && (key === 'z' || key === 'y')) {
    if (props.busy || props.dataset.filtered) return
    event.preventDefault()
    emit('history', key === 'y' || event.shiftKey)
    return
  }
  if ((event.ctrlKey || event.metaKey) && key === 'f') {
    event.preventDefault()
    emit('find')
    return
  }
  if (key === 'tab') {
    const current = activeCell()
    const canMove = event.shiftKey
      ? current.row > 0 || current.column > 0
      : current.row + 1 < props.dataset.rows || current.column + 1 < props.columns.length
    if (!canMove) return
    event.preventDefault()
    void moveByTab(event.shiftKey)
    return
  }
  if (key.startsWith('arrow')) {
    event.preventDefault()
    const row = key === 'arrowup' ? -1 : key === 'arrowdown' ? 1 : 0
    const column = key === 'arrowleft' ? -1 : key === 'arrowright' ? 1 : 0
    void moveActive(row, column, event.shiftKey)
    return
  }
  if (key === 'enter' || key === 'f2') {
    event.preventDefault()
    const current = activeCell()
    beginCellEdit(current.row, current.column, key === 'f2')
    return
  }
  if (!event.ctrlKey && !event.metaKey && !event.altKey && event.key.length === 1) {
    event.preventDefault()
    const current = activeCell()
    beginCellEdit(current.row, current.column, false, event.key)
    return
  }
  const operations = { c: 'copy', v: 'paste', x: 'cut', d: 'fill' } as const
  const op = (event.ctrlKey || event.metaKey)
    ? operations[key as keyof typeof operations] : key === 'delete' ? 'clear' : undefined
  if (!op || !selection.value || (op === 'fill' && selection.value.height < 2)) return
  event.preventDefault()
  runRange(op)
}

const locatedRows = shallowRef(new Set<number>())

async function locateRow(row: number) {
  await locateRows([row])
}

async function locateRows(rows: number[], column?: number) {
  const row = rows[0]
  if (row === undefined) return
  cancelPendingEdit()
  anchor.value = endpoint.value = column === undefined ? undefined : { row, column }
  selectionKind.value = 'cell'
  segment.value = Math.floor(row / SEGMENT)
  locatedRows.value = new Set(rows)
  await nextTick()
  rowVirtual.value.scrollToIndex(row - rowOffset.value, { align: 'center' })
  if (column !== undefined) colVirtual.value.scrollToIndex(column, { align: 'center' })
  scroller.value?.focus({ preventScroll: true })
}

async function locateCell(row: number, column: number) {
  await locateRows([row], column)
}

defineExpose({ locateRow, locateRows, locateCell, runRange, selection, viewState, restoreView })

function queryColor(row: number) {
  const mark = props.queryMark
  return mark && (mark.bits[row >> 3] & (1 << (row & 7))) ? mark.color : undefined
}

function changeSegment() {
  cancelPendingEdit()
  // Only the manual range picker resets an old selection. Keep deliberate
  // multi-row/column ranges that also cover rows in the new segment.
  const box = selection.value
  if (box && (box.row + box.height <= rowOffset.value || box.row >= rowOffset.value + rowCount.value)) {
    anchor.value = endpoint.value = undefined
    selectionKind.value = 'cell'
  }
  locatedRows.value = new Set()
  if (scroller.value) scroller.value.scrollTop = 0
}

const resizing = shallowRef<{ column: number; startX: number; startWidth: number; width: number }>()

function startResize(event: PointerEvent, column: number, width: number) {
  if (event.button !== 0) return
  event.preventDefault()
  resizing.value = { column, startX: event.clientX, startWidth: width, width }
  window.addEventListener('pointermove', resizeColumn)
  window.addEventListener('pointerup', finishResize, { once: true })
}

function resizeColumn(event: PointerEvent) {
  const state = resizing.value
  if (!state) return
  state.width = Math.max(60, Math.min(10000, Math.round(state.startWidth + event.clientX - state.startX)))
  // Size both the cells and every following virtual column, even mid-drag.
  colVirtual.value.resizeItem(state.column, state.width)
}

function finishResize() {
  const state = resizing.value
  resizing.value = undefined
  window.removeEventListener('pointermove', resizeColumn)
  window.removeEventListener('pointerup', finishResize)
  if (state && state.width !== state.startWidth) emit('resize', state.column, Math.round(state.width / zoomFactor.value))
}

onUnmounted(() => {
  window.removeEventListener('pointermove', resizeColumn)
  window.removeEventListener('pointerup', finishResize)
})
watch(() => [props.widths, props.zoom, props.baseColumnWidth, props.columns], () => colVirtual.value.measure(), { deep: true })
watch(ROW, () => rowVirtual.value.measure())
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
       @keydown="handleKey" @blur="cancelPendingEdit" aria-label="数据表格" aria-keyshortcuts="Shift+F10">
    <div class="grid" :style="gridSize" role="table" :aria-rowcount="dataset.rows + 1" :aria-colcount="columns.length + 1">
      <div ref="header" class="grid-header" role="row" aria-rowindex="1">
        <span class="index" role="columnheader" :title="page?.index_labels ? page.index_name : undefined">
          <span class="index-title">{{ page?.index_labels ? page.index_name || '索引' : '行' }}</span>
        </span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="columnheader" @pointerdown.prevent="selectColumn($event, col.index)"
              @contextmenu.prevent="openContext($event, 'column', 0, col.index)"
              :aria-colindex="col.index + 2" :style="{ marginLeft: col.start + 'px', width: col.size + 'px' }"
              :title="columns[col.index].name + ' · ' + columns[col.index].dtype">
          <span class="column-title">{{ columns[col.index].name }}</span>
          <span class="resize" aria-hidden="true" @pointerdown.stop="startResize($event, col.index, col.size)"></span>
        </span>
      </div>
      <div v-for="row in visibleRows" :key="row.index" class="grid-row" role="row"
           :aria-rowindex="row.index + rowOffset + 2" :style="{ top: row.start + 'px', '--query-row-color': queryColor(row.index + rowOffset) }"
           :class="{ queried: !!queryColor(row.index + rowOffset), located: locatedRows.has(row.index + rowOffset) }">
        <span class="index" role="rowheader" @pointerdown.prevent="selectRow($event, row.index + rowOffset)"
              :title="rowLabel(row.index + rowOffset)"
              @contextmenu.prevent="openContext($event, 'row', row.index + rowOffset, 0)">{{ rowLabel(row.index + rowOffset) }}</span>
        <span v-for="col in visibleCols" :key="col.index" class="grid-cell" role="cell"
              :aria-colindex="col.index + 2" :style="{ left: col.start + 'px', width: col.size + 'px',
                '--cell-fill': cellColor(row.index, col.index) || undefined,
                textAlign: page?.alignments[col.index - page.col] || undefined }"
              :class="{ numeric: typeof cell(row.index, col.index) === 'number', selected: selected(row.index + rowOffset, col.index),
                        'search-match': cellMatches(row.index, col.index) }"
              @pointerdown.prevent="startSelection($event, row.index + rowOffset, col.index)"
              @contextmenu.prevent="openContext($event, 'cell', row.index + rowOffset, col.index)"
              @pointerenter="extendSelection($event, row.index + rowOffset, col.index)"
              :title="String(displayCell(cell(row.index, col.index)) ?? '')"
              :tabindex="row.index === 0 && col.index === 0 ? 0 : -1"
              @dblclick="beginCellEdit(row.index + rowOffset, col.index)"
              @keydown.enter.stop="beginCellFromEnter($event, row.index + rowOffset, col.index)">
          <input v-if="editing && editing.row === row.index + rowOffset && editing.column === col.index"
                 v-model="editing.value" class="cell-editor"
                 @keydown.stop="editorKey" @pointerdown.stop @dblclick.stop @blur="commitCellEdit()">
          <template v-else>{{ displayCell(cell(row.index, col.index)) }}</template>
        </span>
      </div>
    </div>
  </div>
  <Teleport to="body">
    <div v-if="context" class="grid-context-backdrop" @pointerdown.self="closeContext" @contextmenu.prevent
         @keydown.esc.stop="closeContext">
      <div ref="contextMenu" class="grid-context" tabindex="-1" aria-label="工作表右键操作"
           :style="{ left: context.x + 'px', top: context.y + 'px' }">
        <button @click="contextRange('copy')">{{ { cell: '复制所选', row: '复制整行', column: '复制整列' }[context.kind] }}</button>
        <button v-if="context.kind !== 'cell'" :disabled="dataset.filtered" @click="contextRange('paste-exact')">
          {{ context.kind === 'row' ? '粘贴整行' : '粘贴整列' }}
        </button>
        <button v-if="context.kind !== 'row'" @click="showColumnName(context.column)">查看完整列名…</button>
        <template v-if="context.kind === 'cell'">
          <button :disabled="dataset.filtered" @click="edit(context.row - rowOffset, context.column); closeContext()">编辑单元格</button>
          <button :disabled="dataset.filtered" @click="contextRange('cut')">剪切</button>
          <button :disabled="dataset.filtered" @click="contextRange('paste')">粘贴</button>
          <button :disabled="dataset.filtered || (selection?.height ?? 0) < 2" @click="contextRange('fill')">向下填充</button>
          <button :disabled="dataset.filtered" @click="contextRange('clear')">清除所选</button>
          <button :disabled="dataset.filtered" @click="contextRange('up')">删除所选并上移</button>
          <button @click="selectAll">全选</button>
          <button @click="emit('worksheetText', 'info'); closeContext()">表格信息</button>
          <button @click="emit('worksheetText', 'text'); closeContext()">显示为文本</button>
          <button @click="emit('find'); closeContext()">查找/替换</button>
        </template>
        <template v-else-if="context.kind === 'row'">
          <button :disabled="dataset.filtered" @click="runIndex('sort')">按索引排序</button>
          <button :disabled="dataset.filtered" @click="runIndex('reset')">重置索引</button>
          <button @click="runIndex('toggle')">{{ page?.index_labels ? '隐藏索引' : '显示索引' }}</button>
          <button :disabled="dataset.filtered" @click="runIndex('copy')">复制索引到列</button>
          <button :disabled="dataset.filtered" @click="runIndex('rename')">重命名索引</button>
          <button :disabled="dataset.filtered" @click="emit('rowAction', 'insert-rows'); closeContext()">插入行</button>
          <button :disabled="dataset.filtered" @click="emit('rowAction', 'append-rows'); closeContext()">在末尾添加行</button>
          <button :disabled="dataset.filtered" @click="emit('rowAction', 'duplicate-selected-rows'); closeContext()">复制行</button>
          <button :disabled="dataset.filtered" @click="emit('rowAction', 'delete-rows'); closeContext()">删除行</button>
        </template>
        <template v-else>
          <button :disabled="dataset.filtered" @click="emit('sort', true); closeContext()">按所选列升序排序全表</button>
          <button :disabled="dataset.filtered" @click="emit('sort', false); closeContext()">按所选列降序排序全表</button>
          <button @click="emit('columnAction', 'filter', context.column); closeContext()">筛选列</button>
          <button :disabled="dataset.filtered" @click="emit('columnAction', 'rename-column', context.column); closeContext()">重命名列</button>
          <button :disabled="dataset.filtered" @click="emit('rowAction', 'append-column'); closeContext()">添加列</button>
          <button :disabled="dataset.filtered" @click="emit('columnAction', 'formula', context.column); closeContext()">编辑列公式</button>
          <button :disabled="dataset.filtered || !dataset.rows" @click="emit('convertNumeric', selection ?? { column: context.column, width: 1 }); closeContext()">转换为数值…</button>
          <button :disabled="dataset.filtered" @click="openColors('align')">设置对齐方式</button>
          <button :disabled="dataset.filtered" @click="contextRange('up')">删除所选列</button>
        </template>
        <button :disabled="dataset.filtered" @click="openColors('color')">设置颜色</button>
        <button :disabled="dataset.filtered" @click="openColors('values')">按值配色</button>
        <button :disabled="dataset.filtered" @click="applyColors('clear')">清除格式</button>
        <button @click="emit('plot'); closeContext()">绘制选区</button>
      </div>
    </div>
  </Teleport>
  <dialog ref="columnNameDialog" aria-labelledby="column-name-dialog-title"
          @close="scroller?.focus({ preventScroll: true })">
    <form method="dialog">
      <h2 id="column-name-dialog-title">完整列名</h2>
      <textarea ref="columnNameInput" class="full-column-name" aria-label="完整列名" :value="fullColumnName" readonly autofocus rows="3"></textarea>
      <footer><button>关闭</button></footer>
    </form>
  </dialog>
  <dialog ref="indexDialog" aria-labelledby="index-dialog-title">
    <form @submit.prevent="submitIndex">
      <h2 id="index-dialog-title">{{ indexMode === 'rename' ? '重命名索引' : '重置索引' }}</h2>
      <label v-if="indexMode === 'rename'">索引名称 <input v-model="indexName" required></label>
      <label v-else><input v-model="dropIndex" type="checkbox"> 丢弃原索引</label>
      <footer>
        <button type="button" @click="indexDialog?.close()">取消</button>
        <button class="primary">应用</button>
      </footer>
    </form>
  </dialog>
  <dialog ref="colorDialog" aria-labelledby="color-dialog-title">
    <form @submit.prevent="applyColors(colorMode)">
      <h2 id="color-dialog-title">{{ formatLabels[colorMode] }}</h2>
      <label v-if="colorMode === 'color'">背景色 <input v-model="cellFill" type="color"></label>
      <label v-else-if="colorMode === 'values'">色图<select v-model="palette">
        <option value="jet">Jet</option>
        <option value="viridis">Viridis</option>
        <option value="plasma">Plasma</option>
        <option value="coolwarm">Coolwarm</option>
      </select></label>
      <label v-else>对齐方式<select v-model="alignment">
        <option value="left">左对齐</option>
        <option value="center">居中</option>
        <option value="right">右对齐</option>
      </select></label>
      <footer>
        <button type="button" @click="colorDialog?.close()">取消</button>
        <button class="primary">应用</button>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
.grid-row.queried, .grid-row.queried :deep(.index) { background: var(--query-row-color); }
.grid-cell.selected { background: var(--selected-cell); }
.cell-editor { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0;
  padding: 0 7px; border: 1px solid var(--accent); border-radius: 0; text-align: inherit;
  background: var(--paper); color: inherit; }
.grid-cell.search-match { box-shadow: inset 0 0 0 2px var(--accent); }
.grid-row .grid-cell:not(.selected) { background-color: var(--cell-fill, transparent); }
.grid-row.located, .grid-row.located :deep(.index) { background: var(--selected-cell); }
.grid-scroller { overflow-anchor: none; }
.grid-row { height: var(--grid-row-height); }
.index { width: var(--grid-index-width); }
.grid-header {
  display: grid; grid-template-columns: minmax(0, 1fr);
  height: auto; min-height: var(--grid-row-height);
}
.grid-header > span {
  /* Shared track: the tallest rendered label sets one aligned header height. */
  grid-area: 1 / 1; height: auto; min-width: 0;
  display: flex; align-items: center;
}
.grid-header .grid-cell { position: relative; overflow: visible; }
.grid-header .index { z-index: 4; justify-content: flex-end; }
.column-title, .grid-header .index-title {
  min-width: 0; overflow: hidden; text-overflow: ellipsis; line-height: 1.3;
}
.wrap-headers .column-title {
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 4;
  white-space: pre-wrap; overflow-wrap: anywhere;
}
@media (max-height: 260px) {
  .wrap-headers .column-title { -webkit-line-clamp: 2; }
}
.full-column-name { min-width: 0; width: 100%; resize: vertical; overflow-wrap: anywhere; }
.resize { position: absolute; top: 0; right: -3px; width: 7px; height: 100%; cursor: col-resize; z-index: 3; }
.grid-context-backdrop { position: fixed; inset: 0; z-index: 50; }
.grid-context {
  position: fixed; display: grid; width: 180px; padding: 4px;
  max-height: 100vh; overflow: auto; background: var(--surface);
  color: var(--text); border: 1px solid var(--line); border-radius: 6px;
  box-shadow: 0 4px 18px #0003;
}
.grid-context button { text-align: left; }
</style>
