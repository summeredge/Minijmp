<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { desktop, type MixtureModification, type MixtureModificationPreview,
  type MixtureOperation, type MixtureRun, type NewSheet } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const sources = ref<string[]>([])
const candidate = ref('')
const parent = ref('')
const operation = ref<MixtureOperation>('select')
const criterion = ref<MixtureModification['criterion']>('d_optimal')
const degree = ref(2)
const count = ref(6)
const terms = ref('')
const repeats = ref(false)
const batch = ref('AUG1')
const seed = ref(0)
const budget = ref(200000)
const variables = ref<string[]>([])
const distance = ref<string[]>([])
const parentRuns = ref<MixtureRun[]>([])
const candidateRuns = ref<MixtureRun[]>([])
const replaceable = ref<MixtureRun['id'][]>([])
const selectedCandidates = ref<MixtureRun['id'][]>([])
const preview = ref<MixtureModificationPreview>()
const error = ref('')
const loading = ref(false)
const reading = ref(false)
const needsParent = computed(() => operation.value === 'augment' || operation.value === 'improve')
const improving = computed(() => operation.value === 'improve')
const parentChoices = computed(() => sources.value.filter(name => !improving.value || name !== candidate.value))
const summaryLabels: Record<string, string> = {
  criterion: '准则', method: '方法', n: '运行数', candidate_count: '候选数', selected_n: '入选数',
  initial_n: '原有运行数', added_n: '新增运行数', rank: '秩', p: '参数数',
  selected_rank: '选点秩', condition: '条件数', logdet: '对数行列式', min_squared_distance: '最小平方距离',
  evaluations: '评价次数', stop_reason: '停止原因', global_optimum_proven: '已证明全局最优',
  parent_rank: '父设计秩', parent_logdet: '父设计对数行列式', current_rank: '改善后秩',
  current_logdet: '改善后对数行列式', replaced_n: '替换运行数',
  candidate_to_replaced_parent: '候选 → 新运行 → 被替换父运行',
}

watch([sources, candidate, parent, operation], async (_, __, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  preview.value = undefined
  error.value = ''
  if (!candidate.value) return
  if (needsParent.value && !parentChoices.value.includes(parent.value)) {
    const next = parentChoices.value[0] ?? ''
    if (parent.value !== next) {
      parent.value = next
      return
    }
  }
  reading.value = true
  variables.value = []
  distance.value = []
  parentRuns.value = []
  candidateRuns.value = []
  replaceable.value = []
  selectedCandidates.value = []
  try {
    const api = await desktop()
    const sourceName = candidate.value
    const parentName = improving.value ? parent.value : ''
    const [source, original] = await Promise.all([
      api.mixture_design_inputs(sourceName), parentName ? api.mixture_design_inputs(parentName) : undefined,
    ])
    if (!current) return
    variables.value = source.variables
    if (original) {
      parentRuns.value = original.runs
      candidateRuns.value = source.runs.filter(run => !run.protected)
      selectedCandidates.value = candidateRuns.value.map(run => run.id)
    }
  } catch (reason) {
    if (current) error.value = (reason as Error).message || String(reason)
  } finally {
    if (current) reading.value = false
  }
})

function options(): MixtureModification {
  const data: MixtureModification = {
    criterion: improving.value ? 'd_optimal' : criterion.value,
    degree: degree.value, terms: terms.value.split(';').map(term => term.trim()).filter(Boolean),
    distance_variables: !improving.value && criterion.value === 'distance' ? distance.value : [],
    allow_repeats: !improving.value && criterion.value === 'd_optimal' && repeats.value,
  }
  if (needsParent.value) data.parent = parent.value
  if (operation.value === 'select' || operation.value === 'augment') data.count = count.value
  if (operation.value === 'augment') data.batch_id = batch.value
  if (improving.value) {
    data.locked_run_ids = parentRuns.value.map(run => run.id).filter(id => !replaceable.value.includes(id))
    data.replaceable_run_ids = replaceable.value
    data.candidate_run_ids = selectedCandidates.value
    data.seed = seed.value
    data.evaluation_budget = budget.value
  }
  return data
}

async function run(create = false) {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  const snapshot = preview.value?.snapshot
  loading.value = true
  error.value = ''
  try {
    const api = await desktop()
    if (create && snapshot) {
      emit('created', await api.modify_mixture_design(candidate.value, operation.value, options(), snapshot))
      dialog.value?.close()
    } else {
      preview.value = undefined
      preview.value = await api.modify_mixture_design(candidate.value, operation.value, options())
    }
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

function open(names: string[], active?: string, preset: MixtureOperation = 'select') {
  sources.value = names
  candidate.value = active && names.includes(active) ? active : names[0]
  parent.value = candidate.value
  operation.value = preset
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="mixture-modification-title"
          @cancel.prevent="!loading && dialog?.close()">
    <form @submit.prevent="run(true)" @input="preview = undefined" @change="preview = undefined">
      <h2 id="mixture-modification-title">混料最优设计</h2>
      <fieldset :disabled="loading" class="paired-fields">
        <legend>操作与数据源</legend>
        <label>操作
          <select v-model="operation">
            <option value="select">选点</option><option value="evaluate">评价</option>
            <option value="augment">增补</option><option value="improve">改善</option>
          </select>
        </label>
        <label>候选工作表
          <select v-model="candidate"><option v-for="name in sources" :key="name">{{ name }}</option></select>
        </label>
        <label v-if="needsParent">父设计
          <select v-model="parent" required><option v-for="name in parentChoices" :key="name">{{ name }}</option></select>
        </label>
      </fieldset>
      <fieldset :disabled="loading" class="paired-fields">
        <legend>模型与准则</legend>
        <label>模型阶次 <input v-model.number="degree" required type="number" min="1" max="3"></label>
        <label>模型项（分号分隔） <input v-model="terms"></label>
        <label v-if="!improving">准则
          <select v-model="criterion"><option value="d_optimal">D-optimal</option><option value="distance">Distance-based</option></select>
        </label>
        <label v-if="!improving && criterion === 'd_optimal' && operation !== 'evaluate'" class="checkbox">
          <input v-model="repeats" type="checkbox">允许重复点
        </label>
        <label v-if="!improving && criterion === 'distance'">距离变量
          <select v-model="distance" multiple :size="Math.max(1, Math.min(variables.length, 5))">
            <option v-for="variable in variables" :key="variable">{{ variable }}</option>
          </select>
        </label>
      </fieldset>
      <fieldset v-if="operation === 'select' || operation === 'augment'" :disabled="loading" class="paired-fields">
        <legend>运行设置</legend>
        <label>运行数 <input v-model.number="count" required type="number" min="1" max="10000"></label>
        <label v-if="operation === 'augment'">批次 <input v-model="batch" required></label>
      </fieldset>
      <fieldset v-if="improving" :disabled="loading" class="paired-fields improve-runs">
        <legend>待替换运行与候选</legend>
        <div class="run-selection">
          <label>可替换父运行
            <select v-model="replaceable" multiple size="5" required>
              <option v-for="run in parentRuns" :key="run.id" :value="run.id" :disabled="run.protected">
                {{ run.id }}{{ run.protected ? '（已保护）' : '' }}
                {{ Object.entries(run.responses).map(([name, value]) => `${name}=${value}`).join('；') }}
              </option>
            </select>
          </label>
          <label>候选运行
            <select v-model="selectedCandidates" multiple size="5" required>
              <option v-for="run in candidateRuns" :key="run.id" :value="run.id">{{ run.id }}</option>
            </select>
          </label>
          <div class="candidate-actions">
            <button type="button" :disabled="!candidateRuns.length"
                    @click="selectedCandidates = candidateRuns.map(run => run.id); preview = undefined">全选候选</button>
            <button type="button" :disabled="!selectedCandidates.length"
                    @click="selectedCandidates = []; preview = undefined">清空候选</button>
          </div>
        </div>
        <label>随机种子 <input v-model.number="seed" required type="number"></label>
        <label>评价预算 <input v-model.number="budget" required type="number" min="1" max="200000"></label>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="preview">
        <dl class="summary"><template v-for="(value, key) in preview.summary" :key="key">
          <dt>{{ summaryLabels[key] ?? key }}</dt><dd>{{ value }}</dd>
        </template></dl>
        <div v-if="preview.sample" class="preview-grid">
          <table>
            <thead><tr><th v-for="column in preview.columns" :key="column">{{ column }}</th></tr></thead>
            <tbody><tr v-for="(row, index) in preview.sample" :key="index">
              <td v-for="(value, column) in row" :key="column">{{ value }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
      <div class="dialog-actions">
        <button type="button" :disabled="loading" @click="dialog?.close()">关闭</button>
        <button type="button" :disabled="loading || reading" @click="run()">{{ operation === 'evaluate' ? '评价' : '预览' }}</button>
        <button v-if="operation !== 'evaluate'" class="primary" :disabled="loading || !preview?.snapshot">创建</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.run-selection { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--ui-row-gap) var(--ui-col-gap); }
.run-selection label { grid-template-columns: minmax(0, 1fr); }
.candidate-actions { grid-column: 2; display: flex; flex-wrap: wrap; gap: var(--ui-row-gap); }
@media (max-width: 760px) {
  .run-selection { grid-template-columns: minmax(0, 1fr); }
  .candidate-actions { grid-column: 1; }
}
.preview-grid, .summary { max-height: 12rem; overflow: auto; }
.summary { display: grid; grid-template-columns: minmax(8rem, auto) 1fr; gap: 3px 12px; }
.summary dd { margin: 0; overflow-wrap: anywhere; }
</style>
