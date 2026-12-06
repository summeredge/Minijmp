<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { desktop, type CalculationAction, type CalculationOptions, type Column,
  type Dataset, type NewSheet } from './bridge'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [output: NewSheet] }>()
const titles = { unstack: '逆堆叠列', sample: '从列随机抽样', random: '生成随机数据', probability: '概率分布',
  split_column: '拆分数据列', stack_columns: '堆叠所选列', promote_headers: '首行提升为列名' }
const distributions = {
  normal: { label: '正态', fields: ['均值', '标准差'], defaults: ['0', '1'] },
  uniform: { label: '均匀', fields: ['下限', '上限'], defaults: ['0', '1'] },
  binomial: { label: '二项', fields: ['试验次数', '成功概率'], defaults: ['10', '0.5'] },
  poisson: { label: '泊松', fields: ['平均发生次数'], defaults: ['1'] },
}
const dialog = ref<HTMLDialogElement>()
const action = ref<CalculationAction>('unstack')
const usesPair = computed(() => action.value === 'unstack' || action.value === 'split_column')
const usesSelection = computed(() => action.value === 'sample' || action.value === 'stack_columns')
const error = ref('')
const working = ref(false)
const seed = ref('')
const source = ref(-1)
const group = ref(1)
const defaults = (): CalculationOptions => ({
  columns: [], distribution: 'normal', parameters: ['0', '1'], count: 10,
  seed: null, replace: false, operation: 'density', constant: 0,
  output_column: '概率分布结果', current_sheet: false,
})
const options = reactive(defaults())

function show(mode: CalculationAction) {
  action.value = mode
  Object.assign(options, defaults())
  seed.value = ''
  source.value = usesPair.value ? 0 : -1
  group.value = 1
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  working.value = true
  error.value = ''
  try {
    const columns = usesPair.value ? [source.value, group.value]
      : action.value === 'probability' && source.value >= 0 ? [source.value] : [...options.columns]
    const result = await (await desktop()).calculate_worksheet(props.active.name, action.value,
      { ...options, columns, parameters: [...options.parameters], seed: seed.value === '' ? null : seed.value })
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
      <h2>{{ titles[action] }}</h2>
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
        <label>{{ action === 'sample' ? '抽样列' : '堆叠列' }}<select v-model="options.columns" multiple required>
          <option v-for="(col, i) in columns" :key="i" :value="i">{{ col.name }}</option>
        </select></label>
        <label v-if="action === 'sample'" class="checkbox"><input v-model="options.replace" type="checkbox">有放回</label>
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
        <button class="primary" type="submit" :disabled="working">{{ working ? '计算中…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>
