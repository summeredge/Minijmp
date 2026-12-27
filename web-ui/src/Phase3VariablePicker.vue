<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import type { Column } from './bridge'
import { appendColumns, conflictsFor, type VariableRoleSpec, type VariableSelections } from './phase3VariableRoles'

const props = defineProps<{
  columns: readonly Column[]
  roles: readonly VariableRoleSpec[]
  selections: VariableSelections
  sheetName?: string
  compact?: boolean
  disabled?: boolean
}>()
const emit = defineEmits<{ assign: [roleId: string, indices: number[]] }>()

const root = ref<HTMLElement | null>(null)
const library = ref<HTMLSelectElement | null>(null)
const query = ref('')
const roleId = ref('')
const active = computed(() => props.roles.find(role => role.id === roleId.value) ?? props.roles[0])
const selected = (id: string) => props.selections[id] ?? []
const highlight = ref<Record<string, number>>({})
const pickerId = useId()
const optionId = (id: string, column: number) => `${pickerId}-${id}-${column}`
const highlightedPosition = (id: string) => selected(id).indexOf(highlight.value[id])
const ordered = (role: VariableRoleSpec) => !!(role.multiple && role.orderMatters)
const pending = ref<number[]>([])
const pendingSet = computed(() => new Set(pending.value))
const dragging = ref<number[]>([])
const announcement = ref('')
const blocked = computed(() => new Map(props.roles.map(role => [role.id, conflictsFor(role, props.roles, props.selections)])))
const invalid = (role: VariableRoleSpec, index: number) => {
  const col = props.columns[index]
  if (!col) return '对应列不存在'
  if (role.eligible && !role.eligible(col, index)) return '不符合此角色的变量条件'
  const other = blocked.value.get(role.id)?.get(index)
  return other ? '已用作' + other : ''
}
const available = computed(() => {
  if (!active.value) return []
  const role = active.value, used = new Set(selected(role.id)), term = query.value.trim().toLocaleLowerCase()
  return props.columns.flatMap((col, i) =>
    !used.has(i) && !invalid(role, i) && (!term || ('C' + (i + 1) + ' ' + col.name + ' ' + col.dtype).toLocaleLowerCase().includes(term))
      ? [i] : [])
})
const canAssign = computed(() => Boolean(active.value && pending.value.length &&
  (active.value.multiple || pending.value.length === 1) && !props.disabled))

function clearPending() {
  pending.value = []
  dragging.value = []
  if (library.value) library.value.selectedIndex = -1
}
watch(() => active.value?.id, clearPending)
watch(() => props.sheetName, () => {
  query.value = ''; roleId.value = ''; clearPending(); highlight.value = {}; announcement.value = ''
})
watch(() => props.selections, () => {
  for (const id of Object.keys(highlight.value)) {
    if (highlightedPosition(id) === -1) delete highlight.value[id]
  }
}, { deep: true })
watch(available, values => {
  const valid = new Set(values)
  pending.value = pending.value.filter(i => valid.has(i))
})

function preventSearchSubmit(event: KeyboardEvent) {
  if (!event.isComposing && event.keyCode !== 229) event.preventDefault()
}

function readPending() {
  if (library.value) pending.value = Array.from(library.value.selectedOptions, opt => Number(opt.value))
}
function accepts(role: VariableRoleSpec, incoming: number[]) {
  return !props.disabled && incoming.length > 0 && (!!role.multiple || incoming.length === 1)
    && incoming.every(i => !invalid(role, i) && !selected(role.id).includes(i))
}
function commit(role: VariableRoleSpec, incoming: number[]) {
  if (!accepts(role, incoming)) return
  emit('assign', role.id, appendColumns(selected(role.id), incoming, !!role.multiple))
  announcement.value = role.label + '已分配 ' + incoming.length + ' 列'
  clearPending()
}
function assign() {
  if (!active.value) return
  readPending()
  const visible = new Set(available.value)
  commit(active.value, pending.value.filter(i => visible.has(i)))
}
function startDrag(event: DragEvent, index?: number) {
  readPending()
  dragging.value = index !== undefined && !pending.value.includes(index) ? [index] : [...pending.value]
  if (!dragging.value.length || !event.dataTransfer || props.disabled) { event.preventDefault(); return }
  event.dataTransfer.effectAllowed = 'copy'
  event.dataTransfer.setData('application/x-minijmp-columns', dragging.value.join(','))
}
function dragOver(event: DragEvent, role: VariableRoleSpec) {
  if (accepts(role, dragging.value)) { event.preventDefault(); if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy' }
}
function drop(event: DragEvent, role: VariableRoleSpec) {
  event.preventDefault()
  if (!accepts(role, dragging.value)) return
  roleId.value = role.id
  commit(role, dragging.value)
}
function roleElement(id: string) {
  return Array.from(root.value?.querySelectorAll<HTMLElement>('[data-role-id]') ?? [])
    .find(el => el.dataset.roleId === id)
}
function revealHighlight(id: string, restoreFocus = false) {
  void nextTick(() => {
    const section = roleElement(id)
    const list = section?.querySelector<HTMLElement>('[data-picker-assigned]')
    if (restoreFocus) (list ?? section?.querySelector<HTMLElement>('[data-picker-role]')
      ?? root.value?.querySelector<HTMLElement>('[data-picker-search]'))?.focus()
    const row = list?.querySelector('[aria-selected="true"]')
    if (!list || !row) return
    const viewport = list.getBoundingClientRect(), item = row.getBoundingClientRect()
    if (item.top < viewport.top) list.scrollTop += item.top - viewport.top
    else if (item.bottom > viewport.bottom) list.scrollTop += item.bottom - viewport.bottom
  })
}
function selectRow(role: VariableRoleSpec, column: number, list?: HTMLElement | null) {
  if (props.disabled || !selected(role.id).includes(column)) return
  highlight.value[role.id] = column
  list?.focus({ preventScroll: true })
  revealHighlight(role.id)
}
function navigateRows(event: KeyboardEvent, role: VariableRoleSpec) {
  if (props.disabled || event.altKey || event.ctrlKey || event.metaKey) return
  const rows = selected(role.id), pos = highlightedPosition(role.id)
  let dest: number
  if (event.key === 'ArrowDown') dest = Math.min(pos + 1, rows.length - 1)
  else if (event.key === 'ArrowUp') dest = pos < 0 ? rows.length - 1 : Math.max(0, pos - 1)
  else if (event.key === 'Home') dest = 0
  else if (event.key === 'End') dest = rows.length - 1
  else if (event.key === 'Enter' || event.key === ' ') dest = Math.max(pos, 0)
  else return
  event.preventDefault()
  event.stopPropagation()
  if (dest >= 0 && dest < rows.length) selectRow(role, rows[dest])
}
function remove(role: VariableRoleSpec, invokingButton?: HTMLButtonElement) {
  const pos = highlightedPosition(role.id)
  if (props.disabled || pos < 0) return
  const next = [...selected(role.id)]
  next.splice(pos, 1)
  if (next.length) highlight.value[role.id] = next[Math.min(pos, next.length - 1)]
  else delete highlight.value[role.id]
  emit('assign', role.id, next)
  announcement.value = role.label + '剩余 ' + next.length + ' 列'
  const focusedMove = invokingButton?.matches(':focus') && invokingButton.hasAttribute('data-picker-move')
  revealHighlight(role.id, !next.length || focusedMove)
}
function canMove(role: VariableRoleSpec, dir: number) {
  const pos = highlightedPosition(role.id), dest = pos + dir
  return !props.disabled && ordered(role) && pos >= 0 && dest >= 0 && dest < selected(role.id).length
}
function move(role: VariableRoleSpec, dir: number, invokingButton?: HTMLButtonElement) {
  if (!canMove(role, dir)) return
  const pos = highlightedPosition(role.id)
  const next = [...selected(role.id)], dest = pos + dir
  ;[next[pos], next[dest]] = [next[dest], next[pos]]
  emit('assign', role.id, next)
  announcement.value = role.label + '：已移至第 ' + (dest + 1) + ' 位'
  const focusedMove = invokingButton?.matches(':focus') ? invokingButton.dataset.pickerMove : undefined
  revealHighlight(role.id, focusedMove === 'up' && dest === 0 || focusedMove === 'down' && dest === next.length - 1)
}
function assignedShortcut(event: KeyboardEvent, role: VariableRoleSpec) {
  if (event.ctrlKey || event.metaKey) return
  const button = event.target instanceof HTMLButtonElement ? event.target : undefined
  if (event.key === 'Delete' && !event.altKey) remove(role, button)
  else if (event.altKey && event.key === 'ArrowUp') move(role, -1, button)
  else if (event.altKey && event.key === 'ArrowDown') move(role, 1, button)
  else return
  event.preventDefault()
  event.stopPropagation()
}
</script>

<template>
  <section v-if="active" ref="root" class="phase3-variable-picker" :class="{compact}" data-phase3-picker aria-label="变量分配">
    <div class="variable-library" @dragend="dragging = []">
      <div class="library-heading"><strong>可选变量</strong><span v-if="sheetName" :title="sheetName">{{ sheetName }}</span></div>
      <input v-model="query" type="search" data-picker-search aria-label="搜索变量名称、列号或类型"
             placeholder="搜索名称、列号或类型" :disabled="disabled" @keydown.enter="preventSearchSubmit" />
      <select ref="library" data-picker-library :key="active.id" :multiple="!!active.multiple" :size="compact ? 4 : 5"
              :aria-label="'可分配给' + active.label + '的变量'" :disabled="disabled || !available.length"
              :title="active.multiple ? 'Ctrl / Shift 多选，双击或 Enter 添加' : '双击或 Enter 分配所选列'"
              @change="readPending" @dblclick.prevent="assign" @keydown.enter.prevent.stop="assign">
        <option v-for="i in available" :key="i" :value="i" :selected="pendingSet.has(i)" :draggable="!disabled" @dragstart="startDrag($event,i)"
                :title="'C' + (i+1) + ' · ' + columns[i].name + ' · ' + columns[i].dtype">C{{ i+1 }} · {{ columns[i].name }} · {{ columns[i].dtype }}</option>
        <option v-if="!available.length" disabled>{{ query.trim() ? '没有匹配的可选变量' : '此角色暂无可添加的变量' }}</option>
      </select>
      <div class="library-actions">
        <button type="button" data-picker-assign :disabled="!canAssign" :draggable="canAssign" title="点击添加，或拖到其他兼容角色"
                @dragstart="startDrag($event)" @click="assign">
          {{ !active.multiple && selected(active.id).length ? '替换' : '添加到' }}「{{ active.label }}」</button>
        <span>{{ available.length }} 列可选</span>
      </div>
    </div>
    <div class="variable-roles" aria-label="角色与已选变量">
      <div v-for="role in roles" :key="role.id" class="variable-role" :data-role-id="role.id"
           :data-active="role.id === active.id" :class="{droppable: dragging.length && accepts(role, dragging)}"
           @dragover="dragOver($event,role)" @drop="drop($event,role)">
        <div v-if="compact && roles.length === 1" class="role-heading static-heading">
          <strong>{{ role.label }}</strong><span>已选 {{ selected(role.id).length }} 列</span>
        </div>
        <button v-else type="button" class="role-heading" data-picker-role :aria-pressed="role.id === active.id"
                :disabled="disabled" :title="'选择分配目标：' + role.label" @click="roleId = role.id">
          <strong>{{ role.label }}</strong><span>{{ role.required ? '必选' : '可选' }} · {{ selected(role.id).length }} 列</span>
        </button>
        <span v-if="role.hint" class="role-hint">{{ role.hint }}</span>
        <div class="assigned-role" @keydown="assignedShortcut($event, role)">
          <ul v-if="selected(role.id).length" class="assigned-list" data-picker-assigned role="listbox"
              :tabindex="disabled ? -1 : 0" :aria-disabled="disabled || undefined" :aria-label="role.label + '已选变量'"
              :aria-activedescendant="highlightedPosition(role.id) < 0 ? undefined : optionId(role.id, highlight[role.id])"
              @keydown="navigateRows($event, role)">
            <li v-for="i in selected(role.id)" :id="optionId(role.id, i)" :key="i" :data-column-index="i"
                role="option" :aria-selected="highlight[role.id] === i"
                :title="'C' + (i+1) + ' · ' + (columns[i]?.name ?? '') + ' · ' + (columns[i]?.dtype ?? '')"
                @click="selectRow(role, i, ($event.currentTarget as HTMLElement).parentElement)">
              <span class="selected-indicator" aria-hidden="true">{{ highlight[role.id] === i ? '✓' : '' }}</span>
              <span class="column-name" :class="{invalid: !!invalid(role, i)}">
                C{{ i+1 }} · {{ columns[i]?.name ?? '未知列' }}<small v-if="invalid(role, i)">（{{ invalid(role, i) }}）</small>
              </span>
            </li>
          </ul>
          <span v-else class="assigned-empty">未分配变量</span>
          <div class="assigned-actions" role="group" :aria-label="role.label + '已选变量操作'">
            <template v-if="ordered(role)">
              <button type="button" data-picker-move="up" :disabled="!canMove(role, -1)" :aria-label="'在' + role.label + '中上移高亮变量'"
                      title="上移 (Alt+↑)" aria-keyshortcuts="Alt+ArrowUp" @click="move(role, -1, $event.currentTarget as HTMLButtonElement)">↑</button>
              <button type="button" data-picker-move="down" :disabled="!canMove(role, 1)" :aria-label="'在' + role.label + '中下移高亮变量'"
                      title="下移 (Alt+↓)" aria-keyshortcuts="Alt+ArrowDown" @click="move(role, 1, $event.currentTarget as HTMLButtonElement)">↓</button>
            </template>
            <button type="button" data-picker-remove :disabled="disabled || highlightedPosition(role.id) < 0"
                    :aria-label="'从' + role.label + '移除高亮变量'" title="移除 (Delete)" aria-keyshortcuts="Delete"
                    @click="remove(role, $event.currentTarget as HTMLButtonElement)">×</button>
          </div>
        </div>
      </div>
    </div>
    <span class="picker-announcement" role="status">{{ announcement }}</span>
  </section>
</template>

<style scoped>
.phase3-variable-picker { grid-column: 1/-1; display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--ui-row-gap) var(--ui-col-gap); align-items: start; min-width: 0; }
.variable-library, .variable-roles { display: grid; gap: 4px; min-width: 0; }
.library-heading, .library-actions, .role-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; }
.library-heading span, .library-actions span, .role-heading span, .role-hint { color: var(--ui-text-muted); font-size: 12px; }
.library-heading span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.variable-library input, .variable-library select { width: 100%; }
.variable-library select { height: 13.5em; max-width: 100%; }
.library-actions { flex-wrap: wrap; }
.library-actions button, .role-heading strong { overflow-wrap: anywhere; }
.variable-role { min-width: 0; border-bottom: 1px solid var(--ui-border); padding-bottom: 2px; }
.variable-role.droppable { outline: 1px dashed var(--ui-primary); outline-offset: -1px; }
.role-heading { width: 100%; min-height: 26px; padding: 3px 8px; text-align: left; background: var(--ui-surface-alt); }
.role-heading span { flex: none; }
.variable-role[data-active=true] .role-heading { border-color: var(--ui-primary); background: var(--ui-surface-selected); }
.phase3-variable-picker.compact { grid-template-columns: minmax(0,1fr); }
.compact .variable-library select { height: 10em; }
.compact .variable-role .static-heading { background: none; }
.role-hint { display: block; margin-top: 2px; }
.assigned-role { display: grid; grid-template-columns: minmax(0,1fr) 28px; gap: 4px; align-items: start; padding: 2px; }
.assigned-list { overflow: auto; max-height: 13.5em; list-style: none; margin: 2px 0 0; padding: 0 2px; line-height: 1.35; }
.assigned-list:focus { outline: 2px solid var(--ui-focus-outer); outline-offset: 0; box-shadow: inset 0 0 0 2px var(--ui-focus-inner); }
.assigned-list li { display: grid; grid-template-columns: 1em minmax(0,1fr); align-items: start; gap: 3px; padding: 2px; min-width: 0; cursor: default; }
.assigned-list li[aria-selected=true] { background: var(--ui-surface-selected); }
.selected-indicator { color: var(--ui-primary); font-weight: 600; }
.column-name { min-width: 0; overflow-wrap: anywhere; }
.column-name.invalid { color: var(--ui-danger); }
.assigned-empty { padding: 3px 2px; color: var(--ui-text-muted); font-size: 12px; }
.assigned-actions { display: grid; gap: 3px; }
.assigned-actions button { min-height: 28px; padding: 1px; }
.library-actions button { min-height: 26px; padding: 2px 8px; }
.picker-announcement { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 760px) { .phase3-variable-picker { grid-template-columns: minmax(0,1fr); } }
</style>
