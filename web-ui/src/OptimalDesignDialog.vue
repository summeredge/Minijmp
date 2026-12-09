<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type NewSheet, type OptimalCriterion, type OptimalDesignPreview } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const rows = ref(0)
const count = ref(1)
const seed = ref(1)
const terms = ref('')
const criterion = ref<OptimalCriterion>('d_optimal')
const preview = ref<OptimalDesignPreview>()
const error = ref('')
const running = ref(false)

function open(sheet: string, rowCount: number) {
  name.value = sheet
  rows.value = rowCount
  count.value = rowCount
  seed.value = 1
  terms.value = ''
  criterion.value = 'd_optimal'
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
}

async function submit(form: HTMLFormElement, inspect: boolean) {
  if (!form.reportValidity()) return
  running.value = true
  error.value = ''
  try {
    const api = await desktop()
    const model = terms.value.split(/[;；]/).map(term => term.trim()).filter(Boolean)
    if (inspect) {
      preview.value = await api.select_optimal_design(name.value, count.value, criterion.value, seed.value, model, true)
    } else {
      const result = await api.select_optimal_design(name.value, count.value, criterion.value, seed.value, model)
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
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="optimal-design-title"
          @cancel.prevent="!running && dialog?.close()">
    <form @submit.prevent="submit($event.currentTarget as HTMLFormElement, false)" @input="preview = undefined">
      <h2 id="optimal-design-title">选择最优试验设计</h2>
      <fieldset :disabled="running">
        <legend>{{ name }}</legend>
        <label>准则
          <select v-model="criterion">
            <option value="d_optimal">D-optimal</option>
            <option value="distance">距离（响应面）</option>
          </select>
        </label>
        <label>目标运行数 <input v-model.number="count" type="number" min="1" :max="rows" required></label>
        <label>随机种子 <input v-model.number="seed" type="number" min="0" required></label>
        <label>模型项（以分号分隔） <input v-model="terms"></label>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="preview" role="status">
        <div>候选数 {{ preview.summary.candidates }}　已选数 {{ preview.summary.count }}</div>
        <div>矩阵秩 {{ preview.summary.rank }} / {{ preview.summary.p }}　logdet {{ preview.summary.logdet ?? '—' }}</div>
        <div>{{ preview.summary.estimable ? '模型可估计' : '模型不可估计' }}</div>
        <div v-if="preview.summary.evaluations !== undefined">
          已评价子集 {{ preview.summary.evaluations }}　搜索预算 {{ preview.summary.exact_budget ?? '—' }}
          {{ preview.summary.stop_reason }}
        </div>
        <div>{{ preview.summary.global_optimum_proven ? '已证明全局最优' : '未证明全局最优' }}</div>
        <div style="overflow: auto">
          <table>
            <thead><tr><th v-for="column in preview.columns" :key="column">{{ column }}</th></tr></thead>
            <tbody><tr v-for="(row, index) in preview.sample" :key="index">
              <td v-for="(cell, column) in row" :key="column">{{ cell }}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="running" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="running" @click="submit(($event.currentTarget as HTMLButtonElement).form!, true)">预览</button>
        <button class="primary" :disabled="running">创建最优设计</button>
      </div>
    </form>
  </dialog>
</template>
