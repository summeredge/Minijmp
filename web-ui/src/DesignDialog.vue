<script setup lang="ts">
import { ref } from 'vue'
import type { ContinuousFactor } from './bridge'

const emit = defineEmits<{
  create: [factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
           centerPoints: number, generators: string[]]
}>()
const dialog = ref<HTMLDialogElement>()
const factorCount = ref(2)
const factors = ref(Array.from({ length: 6 }, (_, index) => {
  const id = String.fromCharCode(65 + index)
  return { factor_id: id, name: id, low: -1, high: 1 }
}))
const responses = ref('Y')
const seed = ref(0)
const replicates = ref(1)
const centers = ref(0)
const fractional = ref(false)
const generators = ref('')

function submit() {
  dialog.value?.close()
  emit('create', factors.value.slice(0, factorCount.value),
    responses.value.split(/[,，]/).map(text => text.trim()), seed.value, replicates.value, centers.value,
    fractional.value ? generators.value.split(/[;；]/).map(text => text.trim().toUpperCase()) : [])
}

defineExpose({ open: () => dialog.value?.showModal() })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools">
    <form @submit.prevent="submit">
      <h2>创建两水平因子试验</h2>
      <div class="paired-fields">
        <label>设计类型
          <select v-model="fractional">
            <option :value="false">全因子</option>
            <option :value="true">正规部分因子</option>
          </select>
        </label>
        <label>因子数
          <select v-model="factorCount">
            <option v-for="count in [2, 3, 4, 5, 6]" :key="count" :value="count">{{ count }}</option>
          </select>
        </label>
      </div>
      <div v-for="factor in factors.slice(0, factorCount)" :key="factor.factor_id" class="paired-fields">
        <label>{{ factor.factor_id }} 名称 <input v-model="factor.name" required></label>
        <label>低水平 <input v-model.number="factor.low" type="number" step="any" required></label>
        <label>高水平 <input v-model.number="factor.high" type="number" step="any" required></label>
      </div>
      <label v-if="fractional">生成元（如 D=ABC，多个用分号） <input v-model="generators" required></label>
      <label>响应名称（多个用逗号） <input v-model="responses" required></label>
      <div class="paired-fields">
        <label>随机种子 <input v-model.number="seed" type="number" required></label>
        <label>重复数 <input v-model.number="replicates" type="number" min="1" required></label>
        <label>中心点数 <input v-model.number="centers" type="number" min="0" required></label>
      </div>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary">创建</button>
      </div>
    </form>
  </dialog>
</template>
