<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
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
watch(() => props.sheetName, () => { query.value = ''; roleId.value = ''; clearPending(); announcement.value = '' })
watch(available, values => {
  const valid = new Set(values)
  pending.value = pending.value.filter(i => valid.has(i))
})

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
function focusAfterRemoval(id: string, position: number) {
  void nextTick(() => {
    const section = Array.from(root.value?.querySelectorAll<HTMLElement>('[data-role-id]') ?? [])
      .find(el => el.dataset.roleId === id)
    if (!section) return
    const rows = section.querySelectorAll<HTMLButtonElement>('[data-picker-remove]')
    ;(rows[Math.min(position, rows.length - 1)] ?? section.querySelector<HTMLButtonElement>('button[data-picker-role]')
      ?? root.value?.querySelector<HTMLInputElement>('[data-picker-search]'))?.focus()
  })
}
function remove(role: VariableRoleSpec, pos: number) {
  if (props.disabled) return
  const next = [...selected(role.id)]
  next.splice(pos, 1)
  emit('assign', role.id, next)
  announcement.value = role.label + '剩余 ' + next.length + ' 列'
  focusAfterRemoval(role.id, pos)
}
function move(role: VariableRoleSpec, pos: number, dir: number) {
  const next = [...selected(role.id)], dest = pos + dir
  if (props.disabled || !role.orderMatters || dest < 0 || dest >= next.length) return
  ;[next[pos], next[dest]] = [next[dest], next[pos]]
  emit('assign', role.id, next)
  announcement.value = role.label + '：已移至第 ' + (dest + 1) + ' 位'
  focusAfterRemoval(role.id, dest)
}
</script>

<template>
  <section v-if="active" ref="root" class="phase3-variable-picker" :class="{compact}" data-phase3-picker aria-label="分析变量分配">
    <div class="variable-library" @dragend="dragging = []">
      <div class="library-heading"><strong>可选变量</strong><span v-if="sheetName" :title="sheetName">{{ sheetName }}</span></div>
      <input v-model="query" type="search" data-picker-search aria-label="搜索变量名称、列号或类型"
             placeholder="搜索名称、列号或类型" :disabled="disabled" @keydown.enter.prevent />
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
           @focusin="roleId = role.id" @dragover="dragOver($event,role)" @drop="drop($event,role)">
        <div v-if="compact && roles.length === 1" class="role-heading static-heading">
          <strong>{{ role.label }}</strong><span>已选 {{ selected(role.id).length }} 列</span>
        </div>
        <button v-else type="button" class="role-heading" data-picker-role :aria-pressed="role.id === active.id"
                :disabled="disabled" :title="'选择分配目标：' + role.label" @click="roleId = role.id">
          <strong>{{ role.label }}</strong><span>{{ role.required ? '必选' : '可选' }} · {{ selected(role.id).length }} 列</span>
        </button>
        <span v-if="role.hint" class="role-hint">{{ role.hint }}</span>
        <ul v-if="selected(role.id).length" class="assigned-list" :aria-label="role.label + '已选变量'">
          <li v-for="(i, pos) in selected(role.id)" :key="i" :data-column-index="i">
            <span class="column-name" :class="{invalid: !!invalid(role, i)}"
                :title="'C' + (i+1) + ' · ' + (columns[i]?.name ?? '') + ' · ' + (columns[i]?.dtype ?? '')">
              C{{ i+1 }} · {{ columns[i]?.name ?? '未知列' }}<small v-if="invalid(role, i)">（{{ invalid(role, i) }}）</small>
            </span>
            <template v-if="role.multiple && role.orderMatters && selected(role.id).length > 1">
              <button type="button" :disabled="disabled || pos === 0" :aria-label="'上移' + columns[i]?.name" title="上移 (Alt+↑)" @click="move(role,pos,-1)">↑</button>
              <button type="button" :disabled="disabled || pos === selected(role.id).length - 1" :aria-label="'下移' + columns[i]?.name" title="下移 (Alt+↓)" @click="move(role,pos,1)">↓</button>
            </template>
            <button type="button" data-picker-remove :disabled="disabled" :aria-label="'从' + role.label + '移除 C' + (i+1)"
                    title="移除 (Delete)" @click="remove(role,pos)" @keydown.delete.prevent.stop="remove(role,pos)"
                    @keydown.alt.up.prevent.stop="move(role,pos,-1)" @keydown.alt.down.prevent.stop="move(role,pos,1)">×</button>
          </li>
        </ul>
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
.assigned-list { overflow: auto; max-height: 13.5em; list-style: none; margin: 2px 0 0; padding: 0 2px; line-height: 1.35; }
.assigned-list li { display: flex; align-items: center; gap: 3px; padding: 0; min-width: 0; }
.column-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.column-name.invalid { color: var(--ui-danger); }
.assigned-list button { flex: none; min-height: 22px; padding: 1px 5px; }
.library-actions button { min-height: 26px; padding: 2px 8px; }
.picker-announcement { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 760px) { .phase3-variable-picker { grid-template-columns: minmax(0,1fr); } }
</style>
