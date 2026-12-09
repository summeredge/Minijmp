<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { desktop, type CalculationAction, type CalculationOptions, type Column,
  type Dataset, type HeaderPreview, type NewSheet } from './bridge'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [output: NewSheet] }>()
const titles = { unstack: '逆堆叠列', sample: '从列随机抽样', random: '生成随机数据', probability: '概率分布',
  split_column: '拆分数据列', stack_columns: '堆叠所选列', promote_headers: '首行提升为列名',
  sort_all: '全部列排序', sort_selected: '所选列排序', convert_headers: '转换列名' }
const distributions = {
  normal: { label: '正态', fields: ['均值', '标准差'], defaults: ['0', '1'] },
  uniform: { label: '均匀', fields: ['下限', '上限'], defaults: ['0', '1'] },
  binomial: { label: '二项', fields: ['试验次数', '成功概率'], defaults: ['10', '0.5'] },
  poisson: { label: '泊松', fields: ['平均发生次数'], defaults: ['1'] },
}
const dialog = ref<HTMLDialogElement>()
const action = ref<CalculationAction>('unstack')
const usesPair = computed(() => action.value === 'unstack' || action.value === 'split_column')
const usesSelection = computed(() => action.value === 'sample' || action.value === 'stack_columns' || action.value === 'sort_selected')
const sortsColumns = computed(() => action.value === 'sort_all' || action.value === 'sort_selected')
const keyPositions = [0, 1, 2]
const error = ref('')
const working = ref(false)
const preview = ref<HeaderPreview>()
const seed = ref('')
const source = ref(-1)
const group = ref(1)
const defaults = (): CalculationOptions => ({
  columns: [], distribution: 'normal', parameters: ['0', '1'], count: 10,
  seed: null, replace: false, operation: 'density', constant: 0,
  output_column: '概率分布结果', current_sheet: false,
  keys: [0, -1, -1], ascending: [true, true, true],
  pattern: '', replacement: '', prefix: '', case: 'keep',
})
const options = reactive(defaults())
const selectionRoles: VariableRoleSpec[] = [{ id: 'columns', label: '所选列', multiple: true, required: true, orderMatters: true }]
function assignColumns(_role: string, indices: number[]) { options.columns = indices }

async function show(mode: CalculationAction) {
  action.value = mode
  Object.assign(options, defaults())
  if (mode === 'sort_selected') options.keys[0] = -1
  seed.value = ''
  source.value = usesPair.value ? 0 : -1
  group.value = 1
  error.value = ''
  preview.value = undefined
  dialog.value?.showModal()
  if (mode === 'promote_headers') {
    working.value = true
    try {
      preview.value = await (await desktop()).preview_promoted_headers(props.active.name)
    } catch (reason) {
      error.value = (reason as Error).message
    } finally {
      working.value = false
    }
  }
}

async function apply() {
  working.value = true
  error.value = ''
  try {
    const columns = usesPair.value ? [source.value, group.value]
      : action.value === 'probability' && source.value >= 0 ? [source.value] : [...options.columns]
    const chosenKeys = keyPositions.filter(i => options.keys[i] >= 0)
    const result = await (await desktop()).calculate_worksheet(props.active.name, action.value,
      { ...options, columns, parameters: [...options.parameters], seed: seed.value === '' ? null : seed.value,
        keys: chosenKeys.map(i => options.keys[i]), ascending: chosenKeys.map(i => options.ascending[i]) })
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
  <dialog ref="dialog" class="worksheet-tools" :class="{ 'header-confirm': action === 'promote_headers' }" aria-labelledby="worksheet-calculation-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="worksheet-calculation-title">{{ titles[action] }}</h2>
      <template v-if="action === 'promote_headers'">
        <p>将工作表「{{ active.name }}」的首行用作列名。<strong>首行仍保留为数据。</strong></p>
        <template v-if="preview">
          <div class="header-preview-scroll">
            <table aria-label="列名变更预览">
              <thead><tr><th>当前列名</th><th>首行值</th><th>新列名</th></tr></thead>
              <tbody><tr v-for="(column, i) in preview.columns" :key="i">
                <td>{{ column.current }}</td><td>{{ column.value === null || column.value.trim() === '' ? '（空白）' : column.value }}</td>
                <td>{{ column.proposed }}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-if="preview.total > preview.columns.length">预览前 {{ preview.columns.length }} 列，确认后对全部 {{ preview.total }} 列生效。</p>
        </template>
        <p v-else-if="working" role="status">正在读取首行…</p>
      </template>
      <label v-if="usesPair || action === 'probability'">{{ usesPair ? '数据列' : '输入' }}
        <select v-model="source">
          <option v-if="action === 'probability'" :value="-1">常数</option>
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select>
      </label>
      <label v-if="usesPair">分组列
        <select v-model="group">
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select>
      </label>
      <template v-if="usesSelection">
        <Phase3VariablePicker compact :columns="columns" :sheet-name="active.name"
                              :roles="[{ ...selectionRoles[0], label: action === 'sample' ? '抽样列' : action === 'sort_selected' ? '参与排序的列' : '堆叠列', orderMatters: action !== 'stack_columns' }]"
                              :selections="{ columns: options.columns }" :disabled="working" @assign="assignColumns" />
        <label v-if="action === 'sample'" class="checkbox"><input v-model="options.replace" type="checkbox">有放回</label>
      </template>
      <template v-if="sortsColumns">
        <div v-for="i in keyPositions" :key="i" class="paired-fields">
          <label>{{ ['第一排序键', '第二排序键', '第三排序键'][i] }}
            <select v-model="options.keys[i]" :required="i === 0">
              <option :value="-1" :disabled="i === 0">无</option>
              <option v-for="(col, n) in columns" :key="n" :value="n"
                :disabled="(action === 'sort_selected' && !options.columns.includes(n)) ||
                  options.keys.some((key, index) => key === n && index !== i)">{{ col.name }}</option>
            </select>
          </label>
          <label>顺序<select v-model="options.ascending[i]" :disabled="options.keys[i] < 0">
            <option :value="true">升序</option><option :value="false">降序</option>
          </select></label>
        </div>
      </template>
      <template v-if="action === 'convert_headers'">
        <label>前缀<input v-model="options.prefix"></label>
        <label>查找文本<input v-model="options.pattern"></label>
        <label>替换为<input v-model="options.replacement" :disabled="!options.pattern"></label>
        <label>大小写<select v-model="options.case">
          <option value="keep">保留原样</option><option value="lower">小写</option><option value="upper">大写</option>
        </select></label>
      </template>
      <template v-if="action === 'random' || action === 'probability'">
        <label>分布<select v-model="options.distribution" @change="options.parameters = [...distributions[options.distribution].defaults]">
          <template v-for="(item, key) in distributions" :key="key">
            <option v-if="action === 'random' || key !== 'uniform'" :value="key">{{ item.label }}</option>
          </template>
        </select></label>
        <label v-for="(field, i) in distributions[options.distribution].fields" :key="field">
          {{ field }}<input v-model.trim="options.parameters[i]" required>
        </label>
      </template>
      <template v-if="action === 'sample' || action === 'random'">
        <label>样本量<input v-model.number="options.count" type="number" min="1" required></label>
        <label>随机种子（可选）<input v-model="seed" inputmode="numeric" pattern="[0-9]+"></label>
      </template>
      <template v-if="action === 'probability'">
        <label>计算<select v-model="options.operation">
          <option value="density">概率密度 / 质量（PDF / PMF）</option>
          <option value="cdf">累积概率（CDF）</option>
          <option value="ppf">逆累积概率（逆 CDF）</option>
        </select></label>
        <label v-if="source === -1">常数值<input v-model.number="options.constant" type="number" step="any" required></label>
        <label>结果列名<input v-model.trim="options.output_column" required></label>
        <label>输出位置<select v-model="options.current_sheet">
          <option :value="false">新工作表</option>
          <option :value="true" :disabled="active.filtered">当前工作表新列</option>
        </select></label>
      </template>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" type="submit" :disabled="working || (action === 'promote_headers' && !preview)">{{ action === 'promote_headers' ? '更新列名' : working ? '计算中…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.header-confirm { width: min(580px, 94vw); }
.header-confirm p { margin: 0; }
.header-preview-scroll { max-height: 35vh; overflow: auto; }
.header-confirm table { width: 100%; border-collapse: collapse; table-layout: fixed; }
.header-confirm td, .header-confirm th { text-align: left; white-space: pre-wrap; overflow-wrap: anywhere;
  padding: 3px 6px; border-bottom: 1px solid var(--ui-border); }
.header-confirm th { position: sticky; top: 0; background: var(--paper); }
</style>
