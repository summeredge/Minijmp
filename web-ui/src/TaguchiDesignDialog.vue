<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { desktop, type TaguchiArray, type TaguchiFactor, type TaguchiOptions, type TaguchiPreview } from './bridge'

const emit = defineEmits<{ create: [factors: TaguchiFactor[], responses: string[], options: TaguchiOptions] }>()
const dialog = ref<HTMLDialogElement>()
const arrays = ref<TaguchiArray[]>([])
const arrayId = ref('L9(3^4)')
const noiseId = ref('')
const kind = ref<TaguchiOptions['kind']>('static')
const count = ref(3)
const seed = ref(1)
const replicates = ref(1)
const responses = ref('Y')
const factors = ref(Array.from({ length: 23 }, (_, index) => {
  const id = String.fromCharCode(65 + index)
  return { factor_id: id, name: id, role: 'control' as TaguchiFactor['role'],
    level_type: 'numeric' as TaguchiFactor['level_type'], levelsText: '1;2;3', column: index + 1 }
}))
const preview = ref<TaguchiPreview>()
const error = ref('')
const loading = ref(false)
const control = computed(() => arrays.value.find(array => array.id === arrayId.value))
const noise = computed(() => arrays.value.find(array => array.id === noiseId.value))
const visible = computed(() => factors.value.slice(0, count.value))
watch(control, array => { if (array) count.value = Math.min(count.value, array.columns.length) })

function columnsFor(factor: typeof factors.value[number]) {
  return (factor.role === 'noise' ? noise.value : control.value)?.columns ?? []
}

function request(): [TaguchiFactor[], string[], TaguchiOptions] {
  const definitions = visible.value.map(({ factor_id, name, role, level_type, levelsText, column }) => ({
    factor_id, name: name.trim(), role, level_type, column: role === 'signal' ? undefined : column,
    levels: levelsText.split(/[;；]/).map(text => {
      const label = text.trim()
      return level_type === 'numeric' && label ? Number(label) : label
    }),
  }))
  return [definitions, responses.value.split(/[,，]/).map(text => text.trim()), {
    array_id: arrayId.value, kind: kind.value, noise_array_id: noiseId.value || null,
    seed: seed.value, replicates: replicates.value,
  }]
}

function clearPreview() {
  preview.value = undefined
  error.value = ''
}

async function showPreview() {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  loading.value = true
  clearPreview()
  try {
    preview.value = await (await desktop()).preview_taguchi_design(...request())
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

function submit() {
  dialog.value?.close()
  emit('create', ...request())
}

function open(catalog: TaguchiArray[], preset: 'static' | 'dynamic' = 'static') {
  arrays.value = catalog
  kind.value = preset
  clearPreview()
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" @cancel.prevent="!loading && dialog?.close()">
    <form @submit.prevent="submit" @input="clearPreview" @change="clearPreview">
      <h2>创建田口设计</h2>
      <fieldset :disabled="loading" class="design-fields">
        <div class="paired-fields">
          <label>设计类型
            <select v-model="kind"><option value="static">静态</option><option value="dynamic">动态</option></select>
          </label>
          <label>控制正交表
            <select v-model="arrayId">
              <option v-for="array in arrays" :key="array.id" :value="array.id">{{ array.id }}</option>
            </select>
          </label>
          <label>噪声正交表
            <select v-model="noiseId">
              <option value="">无</option>
              <option v-for="array in arrays" :key="array.id" :value="array.id">{{ array.id }}</option>
            </select>
          </label>
          <label>因子数
            <select v-model="count">
              <option v-for="index in Math.max(0, (control?.columns.length ?? 1) - 1)" :key="index" :value="index + 1">{{ index + 1 }}</option>
            </select>
          </label>
        </div>
        <div v-for="factor in visible" :key="factor.factor_id" class="paired-fields">
          <label>{{ factor.factor_id }} 名称 <input v-model="factor.name" required></label>
          <label>角色
            <select v-model="factor.role">
              <option value="control">控制</option><option value="noise">噪声</option>
              <option value="signal" :disabled="kind === 'static'">信号</option>
            </select>
          </label>
          <label v-if="factor.role !== 'signal'">官方列号
            <select v-model="factor.column" required>
              <option v-for="entry in columnsFor(factor)" :key="entry.number" :value="entry.number">
                {{ entry.number }}（{{ entry.levels }} 水平）
              </option>
            </select>
          </label>
          <label>水平类型
            <select v-model="factor.level_type"><option value="text">文字</option><option value="numeric">数值</option></select>
          </label>
          <label>水平（分号分隔） <input v-model="factor.levelsText" required></label>
        </div>
        <label>响应名称（逗号分隔） <input v-model="responses" required></label>
        <div class="paired-fields">
          <label>随机种子 <input v-model.number="seed" type="number" required></label>
          <label>完整重复数 <input v-model.number="replicates" type="number" min="1" required></label>
        </div>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="preview" class="report-table">
        <p>运行数 {{ preview.rows }} · 控制运行 {{ preview.control_runs }}</p>
        <table>
          <caption>运行预览（前 {{ preview.sample.length }} 行）</caption>
          <thead><tr><th v-for="column in preview.columns" :key="column">{{ column }}</th></tr></thead>
          <tbody><tr v-for="(row, index) in preview.sample" :key="index">
            <td v-for="(cell, position) in row" :key="position">{{ cell }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="loading" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="loading" @click="showPreview">{{ loading ? '正在预览…' : '预览' }}</button>
        <button class="primary" :disabled="loading">创建</button>
      </div>
    </form>
  </dialog>
</template>
