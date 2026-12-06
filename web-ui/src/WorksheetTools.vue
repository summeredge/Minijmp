<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type Column, type Dataset, type NewSheet, type SubsetCondition } from './bridge'

type Tool = 'subset' | 'split' | 'merge'
const props = defineProps<{ datasets: Dataset[]; active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [output: NewSheet] }>()
const names = { subset: '子集化工作表', split: '拆分工作表', merge: '合并工作表' }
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
const keys = ref<[number[], number[]]>([[], []])
const error = ref('')
const working = ref(false)

async function readOther() {
  working.value = true
  error.value = ''
  try {
    otherColumns.value = await (await desktop()).schema(otherName.value)
    otherSelected.value = otherColumns.value.map((_, i) => i)
    keys.value[1] = []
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
  if (tool === 'merge') {
    otherName.value = props.datasets.find(item => item.name !== props.active.name)?.name ?? ''
    join.value = 'outer'
    byKey.value = true
    keys.value = [[], []]
    void readOther()
  }
  dialog.value?.showModal()
}

async function apply() {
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
    } else {
      result = await api.merge_sheets(props.active.name, otherName.value, selected.value, otherSelected.value,
        byKey.value ? keys.value : null, join.value)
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
  <dialog ref="dialog" class="worksheet-tools" @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2>{{ names[mode] }}</h2>
      <template v-if="mode === 'merge'">
        <label>右表<select v-model="otherName" :disabled="working" @change="readOther">
          <option v-for="item in datasets.filter(item => item.name !== active.name)" :key="item.name">{{ item.name }}</option>
        </select></label>
        <label class="checkbox"><input v-model="byKey" type="checkbox">按键匹配</label>
        <template v-if="byKey">
          <label>连接方式<select v-model="join">
            <option value="outer">全外连接</option><option value="inner">内连接</option>
            <option value="left">左连接</option><option value="right">右连接</option>
          </select></label>
          <div class="paired-fields">
            <label>左表匹配键<select v-model="keys[0]" multiple required>
              <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
            </select></label>
            <label>右表匹配键<select v-model="keys[1]" multiple required>
              <option v-for="(col, i) in otherColumns" :key="i" :value="i">{{ col.name }}</option>
            </select></label>
          </div>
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
      <div class="paired-fields">
        <label>{{ mode === 'split' ? '分类列' : mode === 'merge' ? '左表输出列' : '输出列' }}
          <select v-model="selected" multiple :required="mode !== 'merge'">
            <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
          </select>
        </label>
        <label v-if="mode === 'merge'">右表输出列<select v-model="otherSelected" multiple>
          <option v-for="(col, i) in otherColumns" :key="i" :value="i">{{ col.name }}</option>
        </select></label>
      </div>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="working">{{ working ? '处理中…' : '创建工作表' }}</button>
      </div>
    </form>
  </dialog>
</template>
