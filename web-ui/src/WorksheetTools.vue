<script setup lang="ts">
import { computed, ref } from 'vue'
import { desktop, type Column, type CombineOptions, type Dataset, type NewSheet, type SubsetCondition } from './bridge'

import WorksheetPairGrid from './WorksheetPairGrid.vue'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

type Tool = 'subset' | 'split' | 'merge' | 'combine'
const props = defineProps<{ datasets: Dataset[]; active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [output: NewSheet] }>()
const names = { subset: '子集化工作表', split: '拆分工作表', merge: '合并项目工作表', combine: '合并或拼接表' }
const dialog = ref<HTMLDialogElement>()
const mode = ref<Tool>('subset')
const rows = ref('')
const byRows = ref(true)
const exclude = ref(false)
const matchAll = ref(true)
const conditions = ref<SubsetCondition[]>([])
const selected = ref<number[]>([])
const otherName = ref('')
const otherColumns = ref<Column[]>([])
const otherSelected = ref<number[]>([])
const join = ref('outer')
const byKey = ref(true)
let nextPairId = 0
const newPair = () => ({ id: ++nextPairId, left: -1, right: -1 })
const pairs = ref<ReturnType<typeof newPair>[]>([])
const usesKeys = computed(() => mode.value === 'merge' ? byKey.value : mode.value === 'combine' && combine.value.method === 'merge')
const incompleteKeys = computed(() => usesKeys.value && (pairs.value.some(row => row.left < 0 || row.right < 0)
  || (mode.value === 'merge' && !pairs.value.length)))
const defaults = (): CombineOptions => ({
  method: 'merge', how: 'inner', left_keys: [], right_keys: [], suffixes: ['_1', '_2'],
  ignore_index: false, verify_integrity: false, replace_left: false,
})
const combine = ref(defaults())
const concatColumns = ref<'inner' | 'outer'>('inner')
const reselectRightKey = computed(() => usesKeys.value && pairs.value.some(row => row.left >= 0 && row.right < 0))
const outputRoles = (label: string, required: boolean): VariableRoleSpec[] =>
  [{ id: 'columns', label, multiple: true, required }]
function assignSelected(_role: string, indices: number[]) { selected.value = indices }
function assignOther(_role: string, indices: number[]) { otherSelected.value = indices }
const error = ref('')
const working = ref(false)

async function readOther(keepKeys = false) {
  const revalidate = keepKeys && mode.value === 'combine'
  const priorKeys = revalidate ? new Map(pairs.value.map(row => [row.id, otherColumns.value[row.right]?.name])) : undefined
  working.value = true
  error.value = ''
  otherColumns.value = []
  otherSelected.value = []
  if (revalidate) pairs.value.forEach(row => { row.right = -1 })
  else pairs.value = mode.value === 'merge' ? [newPair()] : []
  try {
    otherColumns.value = await (await desktop()).schema(otherName.value)
    otherSelected.value = otherColumns.value.map((_, i) => i)
    if (priorKeys) pairs.value.forEach(row => {
      // Match a saved key by name, never by its position on another sheet.
      const name = priorKeys.get(row.id)
      if (name !== undefined) row.right = otherColumns.value.findIndex(column => column.name === name)
    })
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

function show(tool: Tool) {
  mode.value = tool
  rows.value = ''
  byRows.value = true
  matchAll.value = true
  exclude.value = false
  conditions.value = [[0, '=', '', '']]
  selected.value = tool === 'split' ? [] : props.columns.map((_, i) => i)
  error.value = ''
  if (tool === 'merge' || tool === 'combine') {
    combine.value = defaults()
    concatColumns.value = 'inner'
    otherName.value = props.datasets.find(item => item.name !== props.active.name)?.name ?? ''
    join.value = 'outer'
    byKey.value = true
    void readOther()
  }
  dialog.value?.showModal()
}

async function apply() {
  if (working.value || incompleteKeys.value) return
  const keys: [number[], number[]] = [pairs.value.map(row => row.left), pairs.value.map(row => row.right)]
  working.value = true
  error.value = ''
  try {
    const api = await desktop()
    let result: NewSheet
    if (mode.value === 'split') {
      result = await api.split_sheet(props.active.name, selected.value)
    } else if (mode.value === 'subset') {
      result = await api.subset_sheet(props.active.name, selected.value, byRows.value ? rows.value : null,
        conditions.value, matchAll.value, exclude.value)
    } else if (mode.value === 'combine') {
      result = await api.combine_datasets(props.active.name, otherName.value, {
        ...combine.value,
        how: usesKeys.value ? combine.value.how : concatColumns.value,
        left_keys: usesKeys.value ? keys[0] : [], right_keys: usesKeys.value ? keys[1] : [],
      })
    } else {
      result = await api.merge_sheets(props.active.name, otherName.value, selected.value, otherSelected.value,
        byKey.value ? keys : null, join.value)
    }
    dialog.value?.close()
    emit('created', result)
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="worksheet-tools-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="worksheet-tools-title">{{ names[mode] }}</h2>
      <template v-if="mode === 'merge' || mode === 'combine'">
        <p v-if="active.filtered || datasets.some(item => item.name === otherName && item.filtered)">
          左、右表均只使用当前筛选可见的行。需要全表时请先取消筛选。
        </p>
        <label>右表<select v-model="otherName" :disabled="working" @change="readOther(true)">
          <option v-for="item in datasets.filter(item => item.name !== active.name)" :key="item.name">{{ item.name }}</option>
        </select></label>
        <template v-if="mode === 'combine'">
          <label>操作<select v-model="combine.method">
            <option value="merge">按键合并</option><option value="concat">纵向拼接</option>
          </select></label>
          <label v-if="combine.method === 'merge'">连接方式<select v-model="combine.how">
            <option value="inner">内连接</option><option value="outer">全外连接</option>
            <option value="left">左连接</option>
            <option value="right">右连接</option>
          </select></label>
          <label v-else>列保留方式<select v-model="concatColumns">
            <option value="inner">保留两表共有列</option><option value="outer">保留全部列</option>
          </select></label>
          <div v-if="combine.method === 'merge'" class="paired-fields">
            <label>左表同名列后缀<input v-model="combine.suffixes[0]"></label>
            <label>右表同名列后缀<input v-model="combine.suffixes[1]"></label>
          </div>
          <template v-else>
            <label class="checkbox"><input v-model="combine.ignore_index" type="checkbox">重建连续索引</label>
            <label class="checkbox"><input v-model="combine.verify_integrity" type="checkbox">检查重复索引</label>
          </template>
          <label>输出位置<select v-model="combine.replace_left">
            <option :value="false">新工作表</option>
            <option :value="true" :disabled="active.filtered">替换当前工作表</option>
          </select></label>
        </template>
        <label v-else class="checkbox"><input v-model="byKey" type="checkbox">按键匹配</label>
        <template v-if="mode === 'merge' ? byKey : combine.method === 'merge'">
          <label v-if="mode === 'merge'">连接方式<select v-model="join">
            <option value="outer">全外连接</option><option value="inner">内连接</option>
            <option value="left">左连接</option><option value="right">右连接</option>
          </select></label>
          <WorksheetPairGrid title="匹配键" left-label="左表匹配键" right-label="右表匹配键" :has-rows="!!pairs.length">
            <p v-if="!pairs.length">未指定时，使用两表全部同名列匹配。</p>
            <p v-if="reselectRightKey" role="status">请选择对应的右表匹配键。</p>
            <div v-for="(row, n) in pairs" :key="row.id" class="worksheet-pair-row join-key-row">
              <select v-model="row.left" :aria-label="`第 ${n + 1} 对左表匹配键`">
                <option :value="-1" disabled>选择左表列</option>
                <option v-for="(col, i) in columns" :key="i" :value="i"
                  :disabled="pairs.some(other => other !== row && other.left === i)">{{ col.name }}</option>
              </select>
              <select v-model="row.right" :aria-label="`第 ${n + 1} 对右表匹配键`">
                <option :value="-1" disabled>选择右表列</option>
                <option v-for="(col, i) in otherColumns" :key="i" :value="i"
                  :disabled="pairs.some(other => other !== row && other.right === i)">{{ col.name }}</option>
              </select>
              <button type="button" :aria-label="`移除第 ${n + 1} 对匹配键`"
                :disabled="mode === 'merge' && pairs.length === 1" @click="pairs.splice(n, 1)">移除</button>
            </div>
            <button type="button" :disabled="working || pairs.length >= Math.min(columns.length, otherColumns.length)"
              @click="pairs.push(newPair())">添加匹配键</button>
          </WorksheetPairGrid>
        </template>
      </template>
      <template v-if="mode === 'subset'">
        <label>选行方式<select v-model="byRows">
          <option :value="true">按行号</option><option :value="false">按条件</option>
        </select></label>
        <label v-if="byRows">行号或范围<input v-model="rows" placeholder="1-10,15,20-30" required></label>
        <template v-else>
          <label>条件组合<select v-model="matchAll">
            <option :value="true">满足所有条件</option><option :value="false">满足任一条件</option>
          </select></label>
          <div v-for="(condition, n) in conditions" :key="n" class="paired-fields">
            <select v-model="condition[0]" aria-label="条件列">
              <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
            </select>
            <select v-model="condition[1]" aria-label="比较方式">
              <option v-for="op in ['=', '≠', '>', '≥', '<', '≤', '区间', '为空', '非空']" :key="op">{{ op }}</option>
            </select>
            <input v-if="!['为空', '非空'].includes(condition[1])" v-model="condition[2]" aria-label="比较值">
            <input v-if="condition[1] === '区间'" v-model="condition[3]" aria-label="区间上限">
            <button type="button" :disabled="conditions.length === 1" @click="conditions.splice(n, 1)">移除</button>
          </div>
          <button type="button" @click="conditions.push([0, '=', '', ''])">添加条件</button>
        </template>
        <label class="checkbox"><input v-model="exclude" type="checkbox">排除匹配行</label>
      </template>
      <div v-if="mode !== 'combine'" class="paired-fields">
        <Phase3VariablePicker compact :columns="columns" :sheet-name="active.name"
                              :roles="outputRoles(mode === 'split' ? '分类列' : mode === 'merge' ? '左表输出列' : '输出列', mode !== 'merge')"
                              :selections="{ columns: selected }" :disabled="working" @assign="assignSelected" />
        <Phase3VariablePicker v-if="mode === 'merge'" compact :columns="otherColumns" :sheet-name="otherName"
                              :roles="outputRoles('右表输出列', false)" :selections="{ columns: otherSelected }"
                              :disabled="working || !otherColumns.length" @assign="assignOther" />
      </div>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="working || incompleteKeys || ((mode === 'merge' || mode === 'combine') && !otherColumns.length)">{{ working ? '处理中…' : mode === 'combine' && combine.replace_left ? '替换当前工作表' : '创建工作表' }}</button>
      </div>
    </form>
  </dialog>
</template>
