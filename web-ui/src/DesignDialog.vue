<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { CategoricalFactor, ContinuousFactor } from './bridge'

const emit = defineEmits<{
  create: [factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
           centerPoints: number, generators: string[]]
  createGeneral: [factors: CategoricalFactor[], responses: string[], seed: number,
                  replicates: number, blockReplicates: boolean]
  createPb: [factors: (ContinuousFactor | CategoricalFactor)[], responses: string[], runCount: number,
             seed: number, replicates: number, centerPoints: number, blockReplicates: boolean]
  createDsd: [factors: (ContinuousFactor | CategoricalFactor)[], responses: string[],
              seed: number, replicates: number, blocks: number, centerPoints: number]
}>()
const dialog = ref<HTMLDialogElement>()
const factorCount = ref(2)
const factors = ref(Array.from({ length: 48 }, (_, index) => {
  const id = index < 26 ? String.fromCharCode(65 + index) : `F${index + 1}`
  return { factor_id: id, name: id, low: -1, high: 1, levels: '低;高',
    level_type: 'text' as 'text' | 'numeric', categorical: false }
}))
const responses = ref('Y')
const seed = ref(0)
const replicates = ref(1)
const centers = ref(0)
const family = ref('full')
const blocked = ref(false)
const generators = ref('')
const runCount = ref(12)
const blocks = ref(1)
const screening = computed(() => family.value === 'pb' || family.value === 'dsd')
const factorLimit = computed(() => family.value === 'pb' ? runCount.value - 1 : family.value === 'dsd' ? 48
  : family.value === 'general' ? 10 : 6)
watch(factorLimit, limit => { factorCount.value = Math.min(factorCount.value, limit) })

function categoricalSpec(factor: typeof factors.value[number], id = factor.factor_id): CategoricalFactor {
  const { name, levels, level_type } = factor
  return { factor_id: id, name, level_type, levels: levels.split(/[;；]/).map(text => {
    const label = text.trim()
    return level_type === 'numeric' && label ? Number(label) : label
  }) }
}

function submit() {
  dialog.value?.close()
  const selected = factors.value.slice(0, factorCount.value)
  const names = responses.value.split(/[,，]/).map(text => text.trim())
  if (family.value === 'general') {
    emit('createGeneral', selected.map(factor => categoricalSpec(factor)),
         names, seed.value, replicates.value, blocked.value)
    return
  }
  if (screening.value) {
    const definitions = selected.map((factor, index) => {
      const id = `F${index + 1}`
      return factor.categorical ? categoricalSpec(factor, id)
        : { factor_id: id, name: factor.name, low: factor.low, high: factor.high }
    })
    if (family.value === 'pb') emit('createPb', definitions, names, runCount.value, seed.value,
                                    replicates.value, centers.value, blocked.value)
    else emit('createDsd', definitions, names, seed.value, replicates.value, blocks.value, centers.value)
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
          <select v-model="family">
            <option value="full">两水平全因子</option>
            <option value="fractional">正规部分因子</option>
            <option value="general">一般全因子</option>
            <option value="pb">Plackett–Burman</option>
            <option value="dsd">确定性筛选设计</option>
          </select>
        </label>
        <label>因子数
          <select v-model="factorCount">
            <option v-for="index in factorLimit - 1" :key="index" :value="index + 1">{{ index + 1 }}</option>
          </select>
        </label>
        <label v-if="family === 'pb'">基础运行数
          <select v-model="runCount">
            <option v-for="count in [12, 20, 24, 28, 32, 36, 40, 44, 48]" :key="count" :value="count">{{ count }}</option>
          </select>
        </label>
      </div>
      <div v-for="(factor, index) in factors.slice(0, factorCount)" :key="factor.factor_id" class="paired-fields">
        <label>{{ screening ? `F${index + 1}` : factor.factor_id }} 名称 <input v-model="factor.name" required></label>
        <label v-if="screening">因子类型
          <select v-model="factor.categorical"><option :value="false">连续</option><option :value="true">分类</option></select>
        </label>
        <template v-if="family === 'general' || (screening && factor.categorical)">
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
        <label v-if="family !== 'general'">{{ family === 'pb' ? '每重复及分类组合中心点数' : family === 'dsd' ? '每重复额外中心点数' : '中心点数' }}
          <input v-model.number="centers" type="number" min="0" required>
        </label>
        <label v-if="family === 'dsd'">区组数 <input v-model.number="blocks" type="number" min="1" required></label>
      </div>
      <label v-if="family === 'general' || family === 'pb'" class="checkbox">
        <input v-model="blocked" type="checkbox"> 每个完整重复作为一个区组
      </label>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary">创建</button>
      </div>
    </form>
  </dialog>
</template>
