<script setup lang="ts">
import { ref } from 'vue'
import type { CategoricalFactor, ContinuousFactor } from './bridge'

const emit = defineEmits<{
  create: [factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
           centerPoints: number, generators: string[]]
  createGeneral: [factors: CategoricalFactor[], responses: string[], seed: number,
                  replicates: number, blockReplicates: boolean]
}>()
const dialog = ref<HTMLDialogElement>()
const factorCount = ref(2)
const factors = ref(Array.from({ length: 10 }, (_, index) => {
  const id = String.fromCharCode(65 + index)
  return { factor_id: id, name: id, low: -1, high: 1, levels: '低;高', level_type: 'text' as 'text' | 'numeric' }
}))
const responses = ref('Y')
const seed = ref(0)
const replicates = ref(1)
const centers = ref(0)
const family = ref('full')
const blocked = ref(false)
const generators = ref('')

function submit() {
  dialog.value?.close()
  const selected = factors.value.slice(0, factorCount.value)
  const names = responses.value.split(/[,，]/).map(text => text.trim())
  if (family.value === 'general') {
    emit('createGeneral', selected.map(({ factor_id, name, levels, level_type }) => ({
      factor_id, name, level_type,
      levels: levels.split(/[;；]/).map(text => {
        const label = text.trim()
        return level_type === 'numeric' && label ? Number(label) : label
      }),
    })), names, seed.value, replicates.value, blocked.value)
    return
  }
  emit('create', selected.map(({ factor_id, name, low, high }) => ({ factor_id, name, low, high })),
    names, seed.value, replicates.value, centers.value,
    family.value === 'fractional' ? generators.value.split(/[;；]/).map(text => text.trim().toUpperCase()) : [])
}

defineExpose({ open: () => dialog.value?.showModal() })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools">
    <form @submit.prevent="submit">
      <h2>创建因子试验</h2>
      <div class="paired-fields">
        <label>设计类型
          <select v-model="family" @change="factorCount = Math.min(factorCount, family === 'general' ? 10 : 6)">
            <option value="full">两水平全因子</option>
            <option value="fractional">正规部分因子</option>
            <option value="general">一般全因子</option>
          </select>
        </label>
        <label>因子数
          <select v-model="factorCount">
            <option v-for="index in (family === 'general' ? 9 : 5)" :key="index" :value="index + 1">{{ index + 1 }}</option>
          </select>
        </label>
      </div>
      <div v-for="factor in factors.slice(0, factorCount)" :key="factor.factor_id" class="paired-fields">
        <label>{{ factor.factor_id }} 名称 <input v-model="factor.name" required></label>
        <template v-if="family === 'general'">
          <label>水平类型 <select v-model="factor.level_type"><option value="text">文字</option><option value="numeric">数值</option></select></label>
          <label>水平（分号分隔） <input v-model="factor.levels" required></label>
        </template>
        <template v-else>
          <label>低水平 <input v-model.number="factor.low" type="number" step="any" required></label>
          <label>高水平 <input v-model.number="factor.high" type="number" step="any" required></label>
        </template>
      </div>
      <label v-if="family === 'fractional'">生成元（如 D=ABC，多个用分号） <input v-model="generators" required></label>
      <label>响应名称（多个用逗号） <input v-model="responses" required></label>
      <div class="paired-fields">
        <label>随机种子 <input v-model.number="seed" type="number" required></label>
        <label>重复数 <input v-model.number="replicates" type="number" min="1" required></label>
        <label v-if="family !== 'general'">中心点数 <input v-model.number="centers" type="number" min="0" required></label>
      </div>
      <label v-if="family === 'general'"><input v-model="blocked" type="checkbox"> 每个完整重复作为一个区组</label>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary">创建</button>
      </div>
    </form>
  </dialog>
</template>
