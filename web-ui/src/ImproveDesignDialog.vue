<script setup lang="ts">
import { computed, ref } from 'vue'
import { desktop, type ImprovementInputs, type ImprovementPreview, type NewSheet } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const sheets = ref<string[]>([])
const parent = ref('')
const candidate = ref('')
const parentInputs = ref<ImprovementInputs>()
const candidateInputs = ref<ImprovementInputs>()
const locked = ref<Set<string | number>>(new Set())
const selectedCandidates = ref<Set<string | number>>(new Set())
const seed = ref(0)
const budget = ref(200000)
const preview = ref<ImprovementPreview>()
const error = ref('')
const running = ref(false)
const replaceable = computed(() => (parentInputs.value?.runs ?? []).filter(run => !locked.value.has(run.id)))
const stopText: Record<string, string> = {
  no_improving_exchange: '无进一步改善交换', evaluation_budget: '达到评价预算',
  sweep_limit: '达到交换轮数上限', no_replaceable_runs: '没有可替换运行',
}

async function loadParent() {
  if (!parent.value) return
  parentInputs.value = await (await desktop()).design_improvement_inputs(parent.value)
  locked.value = new Set(parentInputs.value.runs.filter(run => run.protected).map(run => run.id))
  preview.value = undefined
}

async function loadCandidate() {
  if (!candidate.value) return
  candidateInputs.value = await (await desktop()).design_improvement_inputs(candidate.value)
  selectedCandidates.value = new Set(candidateInputs.value.candidates.filter(run => !run.protected).map(run => run.id))
  preview.value = undefined
}

async function open(current: string) {
  sheets.value = await (await desktop()).design_improvement_options()
  parent.value = current
  candidate.value = sheets.value.find(name => name !== current) ?? ''
  seed.value = 0
  budget.value = 200000
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
  try {
    await Promise.all([loadParent(), loadCandidate()])
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  }
}

function toggle(target: Set<string | number>, id: string | number, protectedRun: boolean): Set<string | number> {
  const next = new Set(target)
  if (protectedRun) return next
  if (next.has(id)) next.delete(id)
  else next.add(id)
  return next
}

async function submit(inspect: boolean) {
  running.value = true
  error.value = ''
  try {
    const api = await desktop()
    const lockedIds = [...locked.value]
    const replaceableIds = replaceable.value.map(run => run.id)
    const candidates = [...selectedCandidates.value]
    if (inspect) {
      preview.value = await api.improve_design(parent.value, candidate.value, lockedIds, replaceableIds,
                                               candidates, seed.value, budget.value, true)
    } else {
      const result = await api.improve_design(parent.value, candidate.value, lockedIds, replaceableIds,
                                              candidates, seed.value, budget.value)
      dialog.value?.close()
      emit('created', result)
    }
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    running.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="improve-design-title"
          @cancel.prevent="!running && dialog?.close()">
    <form @submit.prevent="submit(false)" @input="preview = undefined">
      <h2 id="improve-design-title">改善 D-optimal 设计</h2>
      <fieldset :disabled="running">
        <label>父设计
          <select v-model="parent" @change="loadParent">
            <option v-for="name in sheets" :key="name">{{ name }}</option>
          </select>
        </label>
        <label>候选设计
          <select v-model="candidate" @change="loadCandidate">
            <option v-for="name in sheets" :key="name">{{ name }}</option>
          </select>
        </label>
        <div class="improve-runs">
          <fieldset>
            <legend>父运行（点击切换锁定）</legend>
            <label v-for="run in parentInputs?.runs" :key="run.id">
              <input type="checkbox" :checked="locked.has(run.id)" :disabled="run.protected"
                     @change="locked = toggle(locked, run.id, run.protected)">
              {{ run.id }} {{ run.protected ? '已执行' : locked.has(run.id) ? '锁定' : '可替换' }}
            </label>
          </fieldset>
          <fieldset>
            <legend>未执行候选</legend>
            <label v-for="run in candidateInputs?.candidates.filter(run => !run.protected)" :key="run.id">
              <input type="checkbox" :checked="selectedCandidates.has(run.id)"
                     @change="selectedCandidates = toggle(selectedCandidates, run.id, false)">
              {{ run.id }}
            </label>
          </fieldset>
        </div>
        <label>随机种子 <input v-model.number="seed" type="number" required></label>
        <label>评价预算 <input v-model.number="budget" type="number" min="1" max="200000" required></label>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="preview" role="status">
        <div>运行数 {{ preview.parent_n }} → {{ preview.current_n }}　实际替换 {{ preview.replaced_n }}</div>
        <div>矩阵秩 {{ preview.parent_rank }} / {{ preview.p }} → {{ preview.rank }} / {{ preview.p }}</div>
        <div>logdet {{ preview.parent_logdet }} → {{ preview.current_logdet }}</div>
        <div>评价 {{ preview.evaluations }} / {{ preview.evaluation_budget }}</div>
        <div>{{ stopText[preview.stop_reason] ?? preview.stop_reason }}</div>
        <div v-for="(mapping, index) in preview.candidate_to_replaced_parent" :key="index">{{ mapping.join(' → ') }}</div>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="running" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="running || parent === candidate" @click="submit(true)">预览</button>
        <button class="primary" :disabled="running || parent === candidate">创建新工作表</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.improve-runs { display: flex; gap: 1rem; }
.improve-runs fieldset { max-height: 12rem; overflow: auto; flex: 1; }
</style>
