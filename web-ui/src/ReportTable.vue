<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { desktop, type Block, type ReportTableFormat } from './bridge'

const props = defineProps<{ block: Extract<Block, { kind: 'table' }>; result?: number; index: number; busy: boolean; hideCaption?: boolean }>()
const emit = defineEmits<{ error: [message: string]; create: [result: number, index: number];
                          export: [result: number, index: number, format: ReportTableFormat];
                          copy: [result: number, index: number] }>()
const offset = ref(0)
const length = props.block.display.length
const rows = shallowRef(props.block.display)

function cellText(value: string, row: number, column: number) {
  // The report can store a rounded display string alongside the numeric p
  // value. Read the latter only for on-screen presentation, not table output.
  if (offset.value !== 0 || !/^p\s*值$/i.test(props.block.headers[column]?.trim() ?? '')
      || !/^0(?:\.0+)?$/.test(value.trim())) return value
  const probability = props.block.rows?.[row]?.[column]
  return typeof probability === 'number' && probability > 0 && probability < .001
    ? probability.toExponential(2) : value
}
const loading = ref(false)
const showActions = ref(false)
const heading = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)

function closeActions() {
  showActions.value = false
}
function onOutside(event: PointerEvent) {
  if (!showActions.value) return
  const root = heading.value?.parentElement
  if (root && !root.contains(event.target as Node)) closeActions()
}
function onKeydown(event: KeyboardEvent) {
  if (!showActions.value || event.key !== 'Escape') return
  event.preventDefault()
  closeActions()
  toggle.value?.focus()
}
onMounted(() => {
  document.addEventListener('pointerdown', onOutside)
  document.addEventListener('keydown', onKeydown, true)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onOutside)
  document.removeEventListener('keydown', onKeydown, true)
})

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
    <div ref="heading" class="table-heading">
      <strong v-if="!hideCaption">{{ block.title }}</strong>
      <div v-if="result !== undefined" class="table-actions-wrap">
      <button ref="toggle" type="button" class="table-actions-toggle" :disabled="busy"
              :aria-expanded="showActions" :aria-controls="`table-actions-${result}-${index}`"
              aria-haspopup="menu"
              :aria-label="`${block.title || '当前表'}：表格操作`" @click="showActions = !showActions">
        表格操作 {{ showActions ? '▴' : '▾' }}
      </button>
      <div v-if="showActions" :id="`table-actions-${result}-${index}`"
           class="table-action-menu" role="menu" :aria-label="`${block.title}：仅操作此表`">
        <button type="button" role="menuitem" :disabled="busy" @click="closeActions(); emit('create', result, index)">另存为工作表</button>
        <button type="button" role="menuitem" :disabled="busy" @click="closeActions(); emit('copy', result, index)">复制到 Excel</button>
        <button type="button" role="menuitem" :disabled="busy" @click="closeActions(); emit('export', result, index, 'csv')">导出 CSV</button>
        <button type="button" role="menuitem" :disabled="busy" @click="closeActions(); emit('export', result, index, 'xlsx')">导出 Excel</button>
        <button type="button" role="menuitem" :disabled="busy" @click="closeActions(); emit('export', result, index, 'png')">导出 PNG</button>
      </div>
      </div>
    </div>
    <table :aria-label="block.title || '报告表格'">
      <thead><tr><th v-for="(label, i) in block.headers" :key="i">{{ label }}</th></tr></thead>
      <tbody><tr v-for="(row, r) in rows" :key="r">
        <td v-for="(value, c) in row" :key="c">{{ cellText(value, r, c) }}</td>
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
/* The heading row spans the table itself, so the actions button sits at
   the table's right edge for short and long tables alike. The table is
   inline-block so the heading width above it tracks the rendered table
   width instead of the whole result area. */
.report-table { position: relative; width: fit-content; max-width: 100%; }
.report-table :deep(table) { display: block; width: max-content; max-width: 100%; }
.table-heading { display: flex; align-items: center; gap: 8px; width: 100%; margin-bottom: 4px; }
.table-heading strong { min-width: 0; flex: 1 1 auto; }
.table-actions-wrap { position: relative; flex: none; margin-inline-start: auto; }
.table-actions-toggle { min-height: 26px; padding: 2px 8px; white-space: nowrap; }
.table-action-menu { position: absolute; top: calc(100% + 4px); inset-inline-end: 0; z-index: 20; display: grid; min-width: 148px; padding: 4px; border: 1px solid var(--ui-border-strong); border-radius: var(--ui-radius-panel); background: var(--ui-surface); box-shadow: var(--ui-shadow-floating); }
.table-action-menu button { min-height: 28px; justify-content: flex-start; padding: 3px 8px; border: 0; background: transparent; text-align: left; white-space: nowrap; }
.table-action-menu button:hover:not(:disabled) { background: var(--ui-surface-hover); }
</style>
