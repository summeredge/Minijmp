<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type Column, type CombineOptions, type Dataset, type NewSheet, type SubsetCondition } from './bridge'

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
const keys = ref<[number[], number[]]>([[], []])
const defaults = (): CombineOptions => ({
  method: 'merge', how: 'inner', left_keys: [], right_keys: [], suffixes: ['_1', '_2'],
  ignore_index: false, verify_integrity: false, replace_left: false,
})
const combine = ref(defaults())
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
  if (tool === 'merge' || tool === 'combine') {
    combine.value = defaults()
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
    } else if (mode.value === 'combine') {
      result = await api.combine_datasets(props.active.name, otherName.value, {
        ...combine.value, left_keys: keys.value[0], right_keys: keys.value[1],
      })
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
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="worksheet-tools-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="worksheet-tools-title">{{ names[mode] }}</h2>
      <template v-if="mode === 'merge' || mode === 'combine'">
        <label>右表<select v-model="otherName" :disabled="working" @change="readOther">
          <option v-for="item in datasets.filter(item => item.name !== active.name)" :key="item.name">{{ item.name }}</option>
        </select></label>
        <template v-if="mode === 'combine'">
          <label>操作<select v-model="combine.method" @change="combine.how = 'inner'; keys = [[], []]">
            <option value="merge">按键合并</option><option value="concat">纵向拼接</option>
          </select></label>
          <label>连接方式<select v-model="combine.how">
            <option value="inner">内连接</option><option value="outer">全外连接</option>
            <option v-if="combine.method === 'merge'" value="left">左连接</option>
            <option v-if="combine.method === 'merge'" value="right">右连接</option>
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
          <div class="paired-fields">
            <label>左表匹配键<select v-model="keys[0]" multiple :required="mode === 'merge'">
              <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
            </select></label>
            <label>右表匹配键<select v-model="keys[1]" multiple :required="mode === 'merge'">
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
      <div v-if="mode !== 'combine'" class="paired-fields">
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
        <button class="primary" :disabled="working">{{ working ? '处理中…' : mode === 'combine' && combine.replace_left ? '替换当前工作表' : '创建工作表' }}</button>
      </div>
    </form>
  </dialog>
</template>
