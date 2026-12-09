<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import type { Dataset, ResultItem } from './bridge'

defineProps<{ datasets: Dataset[]; results: ResultItem[]; selected?: string; resultIndex?: number; busy: boolean }>()
const emit = defineEmits<{ select: [item: Dataset]; result: [index: number]; deleteSheet: [name: string];
  deleteResult: [index: number]; width: [pixels: number] }>()
const storageKey = 'minijmp.workspace.navigatorWidth'
const available = ref(window.innerWidth)
const preferred = ref<number>()
const minWidth = 124
const maxPreference = 480
const maxWidth = computed(() => Math.max(minWidth, Math.min(maxPreference, Math.floor(available.value * .48))))
const width = computed(() => Math.max(minWidth, Math.min(maxWidth.value,
  preferred.value ?? Math.min(210, Math.round(available.value * .16)))))
watch(width, value => emit('width', value), { immediate: true })
const measure = () => { available.value = window.innerWidth }
const validPreference = (n: number | null): n is number => n !== null && Number.isInteger(n) && n >= minWidth && n <= maxPreference
let touched = false
let saveQueue = Promise.resolve()
async function restoreNativeWidth() {
  try {
    const n = await window.pywebview?.api.navigator_width?.()
    if (!touched && n !== undefined && validPreference(n)) preferred.value = n
  } catch { /* no preference available */ }
}
onMounted(() => {
  try { const n = Number(localStorage.getItem(storageKey)); if (validPreference(n)) preferred.value = n } catch { /* WebView2 HTML may lack origin storage */ }
  if (window.pywebview?.api) void restoreNativeWidth()
  else window.addEventListener('pywebviewready', restoreNativeWidth, { once: true })
  window.addEventListener('resize', measure)
})
onUnmounted(() => {
  window.removeEventListener('resize', measure)
  window.removeEventListener('pywebviewready', restoreNativeWidth)
})
function save() {
  const pixels = width.value
  try { localStorage.setItem(storageKey, String(pixels)) } catch { /* optional browser fallback */ }
  // The offline desktop can load on about:blank, which has no reliable localStorage.
  saveQueue = saveQueue.then(async () => { await window.pywebview?.api.set_navigator_width?.(pixels) }).catch(() => {})
}
let drag: { id: number; x: number; width: number } | undefined
function begin(e: PointerEvent) {
  if (e.button !== 0) return
  drag = { id: e.pointerId, x: e.clientX, width: width.value }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function setWidth(n: number) { touched = true; preferred.value = Math.round(Math.max(minWidth, Math.min(maxWidth.value, n))) }
function move(e: PointerEvent) { if (drag?.id === e.pointerId) setWidth(drag.width + e.clientX - drag.x) }
function end() { if (drag) { drag = undefined; save() } }
function resizeKey(e: KeyboardEvent) {
  const n = ({ ArrowLeft: width.value - 12, ArrowRight: width.value + 12, Home: minWidth, End: maxWidth.value } as Record<string, number>)[e.key]
  if (n !== undefined) { e.preventDefault(); setWidth(n); save() }
}
type Target = { kind: 'sheet'; name: string } | { kind: 'result'; name: string; index: number }
const menu = ref<{ target: Target; x: number; y: number; opener: HTMLElement }>()
const menuButton = ref<HTMLButtonElement>()
function context(e: MouseEvent | KeyboardEvent, target: Target) {
  e.preventDefault()
  const opener = e.currentTarget as HTMLElement
  const rect = opener.getBoundingClientRect()
  const mouse = e instanceof MouseEvent && (e.clientX !== 0 || e.clientY !== 0)
  menu.value = { target, opener, x: mouse ? e.clientX : rect.left, y: mouse ? e.clientY : rect.bottom }
  void nextTick(() => {
    if (!menu.value || !menuButton.value) return
    const box = menuButton.value.parentElement!.getBoundingClientRect()
    menu.value.x = Math.max(0, Math.min(menu.value.x, window.innerWidth - box.width))
    menu.value.y = Math.max(0, Math.min(menu.value.y, window.innerHeight - box.height))
    menuButton.value.focus()
  })
}
function close() { const opener = menu.value?.opener; menu.value = undefined; opener?.focus() }
function remove() {
  const target = menu.value?.target
  close()
  if (target?.kind === 'sheet') emit('deleteSheet', target.name)
  if (target?.kind === 'result') emit('deleteResult', target.index)
}
</script>

<template>
  <aside id="workspace-navigator" aria-label="工作表列表">
    <h2>工作表 <span>{{ datasets.length }}</span></h2>
    <button v-for="item in datasets" :key="item.name" class="sheet" :title="item.name" :disabled="busy"
            :aria-current="selected === item.name ? 'true' : undefined" @click="emit('select', item)"
            @contextmenu="context($event, {kind:'sheet', name:item.name})"
            @keydown.shift.f10="context($event, {kind:'sheet', name:item.name})">
      <span class="sheet-mark" aria-hidden="true"></span>{{ item.name }}
    </button>
    <template v-if="results.length">
      <h2 class="sidebar-section">结果 <span>{{ results.length }}</span></h2>
      <button v-for="item in results" :key="item.index" class="sheet" :disabled="busy"
              :aria-current="resultIndex === item.index ? 'true' : undefined"
              :title="`${item.source} · ${item.time}`" @click="emit('result', item.index)"
              @contextmenu="context($event, {kind:'result', name:item.title, index:item.index})"
              @keydown.shift.f10="context($event, {kind:'result', name:item.title, index:item.index})">
        <span class="result-name">{{ item.title }}</span>
        <span class="result-source">{{ item.source }}<template v-if="item.prediction_sheet"> · 预测 {{ item.prediction_sheet }}</template></span>
      </button>
    </template>
  </aside>
  <div class="navigator-splitter" role="separator" tabindex="0" aria-label="调整导航栏宽度"
       aria-orientation="vertical" aria-controls="workspace-navigator" :aria-valuemin="minWidth"
       :aria-valuemax="maxWidth" :aria-valuenow="width" title="拖动或用左右方向键调整导航栏宽度"
       @pointerdown="begin" @pointermove="move" @pointerup="end" @lostpointercapture="end" @keydown="resizeKey" />
  <Teleport to="body">
    <div v-if="menu" class="nav-menu-backdrop" @pointerdown.self="close" @contextmenu.prevent.self="close" @keydown.esc.prevent="close">
      <div class="nav-menu" :style="{left:menu.x+'px', top:menu.y+'px'}" role="group" :aria-label="menu.target.name">
        <button ref="menuButton" :disabled="busy" @click="remove">删除{{ menu.target.kind === 'sheet' ? '工作表' : '结果' }}…</button>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.navigator-splitter { cursor: col-resize; touch-action: none; background: var(--line); }
.navigator-splitter:hover, .navigator-splitter:focus-visible { background: var(--ui-primary); }
.nav-menu-backdrop { position: fixed; inset: 0; z-index: 60; }
.nav-menu { position: absolute; padding: 4px; background: var(--surface); border: 1px solid var(--line); border-radius: 4px; }
.nav-menu button { text-align: left; min-width: 115px; }
</style>
