<script setup lang="ts">
import { computed, nextTick, ref, useId } from 'vue'
import type { Column } from './bridge'

const props = defineProps<{ columns: readonly Column[] }>()
const expression = defineModel<string>({ required: true })
const editor = ref<HTMLInputElement>()
const list = ref<HTMLElement>()
const listId = useId()
const query = ref('')
const open = ref(false)
const active = ref(-1)
const pageSize = 50
const limit = ref(pageSize)
const matches = computed(() => {
  const term = query.value.trim().toLowerCase()
  const result: number[] = []
  props.columns.forEach((col, i) => {
    const token = 'c' + (i + 1)
    if (term === token) result.unshift(i)
    else if (token.includes(term) || col.name.toLowerCase().includes(term)) result.push(i)
  })
  return result
})
const optionId = (index: number) => `${listId}-${index}`

function search() {
  open.value = true
  active.value = 0
  limit.value = pageSize
  if (list.value) list.value.scrollTop = 0
}
function close() {
  open.value = false
  query.value = ''
  active.value = -1
  limit.value = pageSize
}
function insert(i: number) {
  const field = editor.value
  if (!field || !props.columns[i]) return
  field.setRangeText('C' + (i + 1), field.selectionStart ?? field.value.length,
    field.selectionEnd ?? field.value.length, 'end')
  expression.value = field.value
  close()
  field.focus()
}
function more() {
  const el = list.value
  if (el && el.scrollTop + el.clientHeight >= el.scrollHeight - 4 && limit.value < matches.value.length)
    limit.value += pageSize
}
function keydown(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === 'Escape' && !open.value) return
  if (!['ArrowDown', 'ArrowUp', 'Enter', 'Escape'].includes(event.key)) return
  event.preventDefault()
  event.stopPropagation()
  if (event.key === 'Escape') { close(); return }
  if (event.key === 'Enter') {
    if (open.value && matches.value.length) insert(matches.value[Math.max(0, active.value)])
    else if (!open.value) search()
    return
  }
  open.value = true
  active.value = Math.min(matches.value.length - 1, Math.max(0, active.value + (event.key === 'ArrowDown' ? 1 : -1)))
  limit.value = Math.max(limit.value, active.value + 1)
  void nextTick(() => document.getElementById(optionId(matches.value[active.value]))?.scrollIntoView({block: 'nearest'}))
}
</script>

<template>
  <div class="formula-lookup" @focusout="!($event.currentTarget as HTMLElement).contains($event.relatedTarget as Node | null) && close()">
    <label>插入列<input v-model="query" role="combobox" aria-autocomplete="list" autocomplete="off"
      :aria-expanded="open" :aria-controls="open ? listId : undefined"
      :aria-activedescendant="open && active >= 0 && active < matches.length ? optionId(matches[active]) : undefined"
      placeholder="搜索列名或编号" @focus="open = true" @click="open = true" @input="search" @keydown="keydown"></label>
    <ul v-if="open" :id="listId" ref="list" role="listbox" aria-label="可插入的列" @scroll.passive="more">
      <li v-for="(i, pos) in matches.slice(0, limit)" :id="optionId(i)" :key="i" role="option"
          :aria-selected="pos === active" :aria-posinset="pos + 1" :aria-setsize="matches.length"
          @mousedown.prevent @click="insert(i)">
        <span>C{{ i + 1 }}</span>{{ columns[i].name }}
      </li>
      <li v-if="!matches.length" role="option" aria-disabled="true">没有匹配的列</li>
    </ul>
  </div>
  <label>表达式（例如 C1 * 2）<input ref="editor" v-model="expression" required></label>
</template>

<style scoped>
.formula-lookup ul {
  margin: 4px 0 0 calc(var(--ui-field-label) + var(--ui-field-gap)); padding: 0; list-style: none;
  max-height: min(148px, 25dvh); overflow: auto; overscroll-behavior: contain;
  border: 1px solid var(--ui-border-strong); border-radius: var(--ui-radius-control); background: var(--ui-surface);
}
.formula-lookup label[data-field-stack] + ul { margin-inline-start: 0; }
.formula-lookup li { padding: 4px 8px; overflow-wrap: anywhere; cursor: pointer; }
.formula-lookup li > span { color: var(--ui-text-muted); margin-inline-end: 8px; font-variant-numeric: tabular-nums; }
.formula-lookup li:hover { background: var(--ui-surface-hover); }
.formula-lookup li[aria-selected="true"] { background: var(--ui-surface-selected); outline: 1px solid var(--ui-primary); outline-offset: -1px; }
.formula-lookup li[aria-disabled="true"] { background: none; color: var(--ui-text-muted); cursor: default; }
</style>
