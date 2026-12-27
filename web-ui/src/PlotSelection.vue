<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef } from 'vue'
import { desktop, type NewSheet, type PlotSource } from './bridge'
import { mergeRows, type PlotTarget } from './plotRows'

const props = defineProps<{ source: PlotSource; target: () => PlotTarget | HTMLElement | undefined; disabled?: boolean }>()
const emit = defineEmits<{ created: [sheet: NewSheet] }>()
const active = shallowRef<PlotTarget | HTMLElement>()
const rect = shallowRef<DOMRect>()
const clipPath = ref('')
const rows = shallowRef<number[]>()
const bounds = ref<number[]>()
const boxes = ref<number[][]>([])
let append = false
const visibleBoxes = computed(() => {
  if (!bounds.value) return boxes.value
  return append ? [...boxes.value, bounds.value] : [bounds.value]
})
const pending = ref(false)
const error = ref('')
let snapshot: string | undefined
let start: number[] | undefined
let observer: ResizeObserver | undefined
const element = computed(() => active.value instanceof HTMLElement ? active.value : active.value?.element)
function position() {
  const target = element.value
  if (!target) return
  const r = rect.value = target.getBoundingClientRect()
  let left = r.left, top = r.top, right = r.right, bottom = r.bottom
  for (const parent of [target.closest('.trend-frame'), target.closest('.results, dialog')]) {
    if (!parent) continue
    const box = parent.getBoundingClientRect()
    left = Math.max(left, box.left)
    top = Math.max(top, box.top)
    right = Math.min(right, box.left + parent.clientWidth)
    bottom = Math.min(bottom, box.top + parent.clientHeight)
  }
  clipPath.value = `inset(${top-r.top}px ${r.right-right}px ${r.bottom-bottom}px ${left-r.left}px)`
}
function cancel() {
  observer?.disconnect()
  window.removeEventListener('scroll', position, true)
  window.removeEventListener('resize', position)
  window.removeEventListener('keydown', escape, true)
  active.value = rect.value = rows.value = bounds.value = start = undefined
  boxes.value = []
  error.value = ''
}
function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || pending.value) return
  event.preventDefault()
  event.stopPropagation()
  cancel()
}
onBeforeUnmount(cancel)
async function toggle() {
  if (active.value) return cancel()
  active.value = props.target()
  await nextTick()
  if (!element.value) return
  position()
  observer = new ResizeObserver(position)
  observer.observe(element.value)
  window.addEventListener('scroll', position, true)
  window.addEventListener('resize', position)
  window.addEventListener('keydown', escape, true)
}
function point(e: PointerEvent) {
  const r = rect.value!
  return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]
    .map(v => Math.min(1, Math.max(0, v)))
}
function begin(e: PointerEvent) {
  if (pending.value || e.button !== 0 || !e.isPrimary) return
  const layer = e.currentTarget as HTMLElement
  layer.setPointerCapture(e.pointerId)
  start = point(e)
  append = e.ctrlKey
  error.value = ''
}
function move(e: PointerEvent) {
  if (!start || !e.isPrimary) return
  const [x, y] = point(e)
  bounds.value = [Math.min(x, start[0]), Math.min(y, start[1]), Math.max(x, start[0]), Math.max(y, start[1])]
}
async function finish(e: PointerEvent) {
  if (!start || !active.value || !e.isPrimary) return
  move(e)
  start = undefined
  const box = bounds.value!
  const source = props.source
  pending.value = true
  try {
    let hits: number[]
    if (source.kind === 'image') {
      const result = await (await desktop()).plot_region_rows(source.index, source.id, box)
      hits = result.rows
      snapshot = result.snapshot
    } else {
      if (active.value instanceof HTMLElement) return
      hits = active.value.rows(box)
    }
    rows.value = mergeRows(rows.value, hits, append)
    boxes.value = append ? [...boxes.value, box] : [box]
  } catch (reason) { error.value = (reason as Error).message }
  finally { bounds.value = undefined; pending.value = false }
}
async function create(exclude: boolean) {
  if (!rows.value?.length || pending.value) return
  pending.value = true
  try {
    const source = props.source.kind === 'image' ? { ...props.source, snapshot } : props.source
    const sheet = await (await desktop()).plot_rows_to_sheet(source, rows.value, exclude)
    cancel()
    emit('created', sheet)
  } catch (reason) { error.value = (reason as Error).message }
  finally { pending.value = false }
}
</script>

<template>
  <button type="button" :disabled="disabled || pending" @click="toggle">{{ active ? '取消框选' : '框选数据' }}</button>
  <template v-if="active">
    <span role="status" class="selection-count">已选 {{ rows?.length ?? 0 }} 行</span>
    <span class="brush-hint">拖动替换，Ctrl+拖动追加。</span>
    <button type="button" :disabled="disabled || pending || !rows?.length" @click="create(false)">选中行新建表</button>
    <button type="button" :disabled="disabled || pending || !rows?.length" @click="create(true)">剔除选中行并新建表</button>
  </template>
  <span v-if="error" role="alert">{{ error }}</span>
  <Teleport v-if="rect && element" :to="element.closest('dialog') ?? 'body'">
    <div class="plot-brush" :style="{ clipPath, left: rect.left+'px', top: rect.top+'px', width: rect.width+'px', height: rect.height+'px' }"
         @pointerdown.prevent="begin" @pointermove="move" @pointerup="finish" @pointercancel="start = bounds = undefined">
      <div v-for="(box, i) in visibleBoxes" :key="i" :style="{left: box[0]*100+'%', top: box[1]*100+'%',
        width: (box[2]-box[0])*100+'%', height: (box[3]-box[1])*100+'%'}" />
    </div>
  </Teleport>
</template>

<style scoped>
.selection-count, .brush-hint { align-self: center; }
.selection-count { white-space: nowrap; font-variant-numeric: tabular-nums; }
.brush-hint { color: var(--ui-text-secondary); font-size: 12px; }
.plot-brush { position: fixed; z-index: 20; cursor: crosshair; touch-action: none; }
.plot-brush > div { position: absolute; border: 2px dashed #087f74; background: #087f7426; pointer-events: none; }
</style>
