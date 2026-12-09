<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { desktop, type SavedResultFigure } from './bridge'

const props = defineProps<{
  index: number
  figures: SavedResultFigure[]
  labels: Record<string, string>
  busy?: boolean
  editable?: boolean
}>()
const emit = defineEmits<{ edit: [figureId: string] }>()

const current = ref('')
const image = ref('')
const loading = ref(false)
const exporting = ref(false)
const error = ref('')
const notice = ref('')
const retry = ref(0)
const active = computed(() => props.figures.find(figure => figure.id === current.value))

watch([() => props.index, () => props.figures], ([index, figures], previous) => {
  // A style edit returns a fresh figures array for the same result; keep
  // the user's selection in that case instead of jumping back to the first
  // figure. Only a new result (or a vanished figure) resets the selection.
  if (!previous || previous[0] !== index || !figures.some(figure => figure.id === current.value))
    current.value = figures[0]?.id ?? ''
}, { immediate: true })

const activeStyle = computed(() => active.value?.style ? JSON.stringify(active.value.style) : '')
watch([() => props.index, current, retry, activeStyle], async ([index, id], _, onCleanup) => {
  image.value = error.value = notice.value = ''
  loading.value = !!id
  if (!id) return
  let disposed = false
  onCleanup(() => { disposed = true })
  try {
    const bytes = await (await desktop()).result_figure(index, id)
    if (disposed) return
    if (!bytes) throw new Error('此图没有可读取的 PNG 快照。')
    image.value = `data:image/png;base64,${bytes}`
  } catch (reason) {
    if (!disposed) error.value = (reason as Error).message ?? String(reason)
  } finally {
    if (!disposed) loading.value = false
  }
}, { immediate: true })

async function exportFigure() {
  const index = props.index, figure = active.value
  if (!figure || exporting.value) return
  exporting.value = true
  error.value = notice.value = ''
  try {
    const saved = await (await desktop()).export_result_figure(index, figure.id)
    if (saved && props.index === index && current.value === figure.id) notice.value = '已导出所选图形'
  } catch (reason) {
    if (props.index === index && current.value === figure.id) error.value = (reason as Error).message ?? String(reason)
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <section class="saved-figures" data-saved-figures aria-label="已保存图形">
    <div class="saved-figure-actions" role="group" aria-label="选择保存的图形">
      <button v-for="figure in figures" :key="figure.id" type="button"
              :data-saved-figure="figure.kind" :data-figure-id="figure.id"
              :aria-pressed="figure.id === current" :disabled="busy || exporting"
              @click="current = figure.id">{{ labels[figure.kind] ?? figure.kind }}</button>
      <button v-if="active" type="button" data-export-saved-figure :disabled="busy || exporting || !image"
              @click="exportFigure">导出所选图形</button>
      <button v-if="active && editable" type="button" data-edit-saved-figure :disabled="busy || exporting"
              @click="emit('edit', active.id)">图形选项…</button>
    </div>
    <p v-if="loading" role="status" class="figure-message">正在读取已保存图形…</p>
    <p v-else-if="error" role="alert" class="error figure-message">
      {{ error }} <button v-if="!image" type="button" :disabled="busy" @click="retry++">重新读取</button>
    </p>
    <p v-else-if="notice" role="status" class="figure-message">{{ notice }}</p>
    <img v-if="image && active" class="result-image" data-saved-figure-image
         :src="image" :alt="labels[active.kind] ?? active.kind" draggable="false">
  </section>
</template>

<style scoped>
.saved-figures { display: grid; gap: var(--ui-row-gap); min-width: 0; }
.saved-figure-actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.saved-figure-actions button[aria-pressed="true"] { background: var(--ui-surface-selected); border-color: var(--ui-primary); }
.figure-message { margin: 0; }
</style>
