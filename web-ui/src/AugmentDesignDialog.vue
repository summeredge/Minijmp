<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type AugmentationOptions, type DesignPoint, type NewSheet, type OptimalCriterion } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const options = ref<AugmentationOptions>()
const candidates = ref('')
const count = ref(1)
const batch = ref('AUG1')
const criterion = ref<OptimalCriterion | 'manual'>('d_optimal')
const point = ref<DesignPoint>('factorial')
const running = ref(false)
const error = ref('')

function open(sheet: string, details: AugmentationOptions) {
  name.value = sheet
  options.value = details
  candidates.value = details.factors.map(factor => factor.levels[0] ?? factor.low).join(', ')
  count.value = 1
  batch.value = 'AUG1'
  criterion.value = 'd_optimal'
  point.value = 'factorial'
  error.value = ''
  dialog.value?.showModal()
}

async function submit() {
  if (!options.value) return
  running.value = true
  error.value = ''
  try {
    const factors = options.value.factors
    const rows = candidates.value.split(/\r?\n/).filter(line => line.trim()).map((line, row) => {
      const values = line.split(/[,，]/).map(value => value.trim())
      if (values.length !== factors.length) throw new Error(`第 ${row + 1} 行设置数必须等于因子数。`)
      return Object.fromEntries(factors.map((factor, column) => {
        const value = values[column]
        const setting = factor.levels.length
          ? factor.levels.find(level => String(level) === value)
          : value ? Number(value) : NaN
        if (setting === undefined || (typeof setting === 'number' && !Number.isFinite(setting))) {
          throw new Error(`第 ${row + 1} 行因子 ${factor.id} 的设置无效。`)
        }
        return [factor.id, setting]
      }))
    })
    if (!rows.length) throw new Error('请至少输入一组候选设置。')
    const result = await (await desktop()).augment_design(
      name.value, rows, count.value, batch.value.trim() || 'AUG1', criterion.value, rows.map(() => point.value))
    dialog.value?.close()
    emit('created', result)
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    running.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="augment-design-title"
          @cancel.prevent="!running && dialog?.close()">
    <form @submit.prevent="submit">
      <h2 id="augment-design-title">增补试验运行</h2>
      <fieldset :disabled="running">
        <legend>{{ name }}</legend>
        <label>候选设置（每行一组，按因子顺序用逗号分隔）
          <span>{{ options?.factors.map(factor => factor.id).join('，') }}</span>
          <textarea v-model="candidates" rows="5" required></textarea>
        </label>
        <label>新增数量 <input v-model.number="count" type="number" min="1" required></label>
        <label>批次 ID <input v-model="batch"></label>
        <label>准则
          <select v-model="criterion">
            <option value="d_optimal">D-optimal</option>
            <option v-if="options?.design_type === 'custom_rsm'" value="distance">距离</option>
            <option value="manual">按输入顺序</option>
          </select>
        </label>
        <label>点类型
          <select v-model="point">
            <option value="factorial">因子点</option>
            <option value="center">中心点</option>
            <option value="axial">轴点</option>
            <option value="edge">边界点</option>
          </select>
        </label>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="running" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="running">增加运行</button>
      </div>
    </form>
  </dialog>
</template>
