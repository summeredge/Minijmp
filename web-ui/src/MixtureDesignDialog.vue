<script setup lang="ts">
import { ref } from 'vue'
import { desktop, type MixtureComponent, type MixtureOptions, type MixturePreview, type NewSheet } from './bridge'

const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const type = ref('simplex_lattice')
const count = ref(3)
const degree = ref(2)
const processCount = ref(0)
const amountEnabled = ref(false)
const components = ref(Array.from({ length: 12 }, (_, index) => {
  const id = String.fromCharCode(65 + index)
  return { component_id: id, name: id, lower: 0, upper: 1 }
}))
const process = ref(Array.from({ length: 3 }, (_, index) => {
  const id = 'P' + (index + 1)
  return { variable_id: id, name: id, low: -1, high: 1, unit: '' }
}))
const amount = ref({ variable_id: 'T', name: 'T', low: 0, high: 1, unit: '', fixed: 1 })
const amountLevels = ref('')
const constraints = ref('')
const seed = ref(1)
const replicates = ref(1)
const responses = ref('Y')
const preview = ref<MixturePreview>()
const loading = ref(false)
const error = ref('')

function request(): [MixtureComponent[], string[], MixtureOptions] {
  const levels = amountLevels.value.trim()
  const actualLevels = levels ? levels.split(/[,，]/).map(value => value.trim() ? Number(value) : NaN) : null
  if (amountEnabled.value && actualLevels?.some(value => !Number.isFinite(value))) {
    throw new Error('实际总量水平必须是逗号分隔的有限数值。')
  }
  return [
    components.value.slice(0, count.value).map(component => ({ ...component, name: component.name.trim() })),
    responses.value.split(/[,，]/).map(value => value.trim()),
    {
      design_type: type.value, degree: degree.value, constraints: constraints.value,
      process: process.value.slice(0, processCount.value).map(variable => ({
        ...variable, name: variable.name.trim(), unit: variable.unit.trim() || null,
      })),
      amount: amountEnabled.value ? {
        ...amount.value, name: amount.value.name.trim(), unit: amount.value.unit.trim() || null, levels: actualLevels,
      } : null,
      seed: seed.value, replicates: replicates.value,
    },
  ]
}

async function showPreview() {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  loading.value = true
  preview.value = undefined
  error.value = ''
  try {
    preview.value = await (await desktop()).preview_mixture_design(...request())
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const result = await (await desktop()).create_mixture_design(...request())
    dialog.value?.close()
    emit('created', result)
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

function open() {
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="mixture-design-title"
          @cancel.prevent="!loading && dialog?.close()">
    <form @submit.prevent="submit" @input="preview = undefined" @change="preview = undefined">
      <h2 id="mixture-design-title">创建混料设计</h2>
      <fieldset :disabled="loading" class="paired-fields">
        <legend>设计与组分</legend>
        <label>设计类型
          <select v-model="type">
            <option value="simplex_lattice">Simplex Lattice</option>
            <option value="simplex_centroid">Simplex Centroid</option>
            <option value="extreme_vertices">Extreme Vertices</option>
          </select>
        </label>
        <label v-if="type === 'simplex_lattice'">阶数 <input v-model.number="degree" type="number" min="1" max="10" required></label>
        <label>组分数 <input v-model.number="count" type="number" min="2" max="12" required></label>
        <label>过程变量数 <input v-model.number="processCount" type="number" min="0" max="3" required></label>
      </fieldset>
      <fieldset :disabled="loading" class="component-bounds">
        <legend>组分与比例约束</legend>
        <div class="component-scroll"><table>
          <thead><tr><th>组分</th><th>名称</th><th>比例下界</th><th>比例上界</th></tr></thead>
          <tbody><tr v-for="component in components.slice(0, count)" :key="component.component_id">
            <th scope="row">{{ component.component_id }}</th>
            <td><input v-model="component.name" :aria-label="component.component_id + ' 名称'" required></td>
            <td><input v-model.number="component.lower" :aria-label="component.component_id + ' 下界'" type="number" min="0" max="1" step="any" required></td>
            <td><input v-model.number="component.upper" :aria-label="component.component_id + ' 上界'" type="number" min="0" max="1" step="any" required></td>
          </tr></tbody>
        </table></div>
        <label>线性约束 <input v-model="constraints" placeholder="A+B&lt;=0.8"></label>
      </fieldset>
      <fieldset :disabled="loading" v-for="variable in process.slice(0, processCount)" :key="variable.variable_id" class="paired-fields">
        <legend>过程变量 {{ variable.variable_id }}</legend>
        <label>名称 <input v-model="variable.name" required></label>
        <label>单位 <input v-model="variable.unit"></label>
        <label>低水平 <input v-model.number="variable.low" type="number" step="any" required></label>
        <label>高水平 <input v-model.number="variable.high" type="number" step="any" required></label>
      </fieldset>
      <label class="checkbox"><input v-model="amountEnabled" type="checkbox" :disabled="loading">总量变量</label>
      <fieldset :disabled="loading" v-if="amountEnabled" class="paired-fields">
        <legend>总量变量 T</legend>
        <label>名称 <input v-model="amount.name" required></label>
        <label>单位 <input v-model="amount.unit"></label>
        <label>低水平 <input v-model.number="amount.low" type="number" step="any" required></label>
        <label>高水平 <input v-model.number="amount.high" type="number" step="any" required></label>
        <label>设计设定 <input v-model.number="amount.fixed" type="number" step="any" required></label>
        <label>实际总量水平（逗号分隔） <input v-model="amountLevels"></label>
      </fieldset>
      <fieldset :disabled="loading" class="paired-fields">
        <legend>响应与运行</legend>
        <label class="response-name">响应名称（逗号分隔） <input v-model="responses" required></label>
        <label>随机种子 <input v-model.number="seed" type="number" required></label>
        <label>重复数 <input v-model.number="replicates" type="number" min="1" required></label>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="preview">
        <p>{{ preview.rows }} 次运行 · {{ Object.entries(preview.counts).map(([type, count]) => type + ' ' + count).join(' · ') }}</p>
        <div class="preview-grid">
          <table><thead><tr><th v-for="column in preview.columns" :key="column">{{ column }}</th></tr></thead>
            <tbody><tr v-for="(row, index) in preview.sample" :key="index">
              <td v-for="(cell, column) in row" :key="column">{{ cell }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
      <div class="dialog-actions">
        <button type="button" :disabled="loading" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="loading" @click="showPreview">预览</button>
        <button class="primary" :disabled="loading">创建</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.preview-grid { max-height: 15rem; overflow: auto; }
.component-bounds { grid-template-columns: minmax(0, 1fr); }
.component-scroll { overflow-x: auto; }
.component-scroll table { width: 100%; min-width: 22rem; table-layout: fixed; border-collapse: collapse; }
.component-scroll thead th:first-child { width: 12%; }
.component-scroll :is(th, td) { padding: 3px 4px; text-align: left; }
.response-name { grid-column: 1 / -1; }
</style>
