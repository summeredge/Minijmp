<script setup lang="ts">
import { computed, ref } from 'vue'
import { desktop, type DesignFactor, type FoldoverPreview } from './bridge'

const emit = defineEmits<{ create: [name: string, factors: string[]] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const factors = ref<DesignFactor[]>([])
const selected = ref<string[]>([])
const preview = ref<FoldoverPreview>()
const loading = ref(false)
const error = ref('')
const comparisons = computed(() => {
  const result = preview.value
  if (!result) return []
  return [
    ['运行数', result.rows], ['区组数', result.blocks], ['分辨度', result.resolution],
    ['模型秩', result.rank], ['主效应秩', result.main_rank], ['主效应及二因子交互秩', result.joint_rank],
    ['完全混杂交互', result.complete], ['部分混杂交互', result.partial],
    ['可单独估计交互', result.estimable], ['不可估计交互', result.unestimable],
  ] as const
})

function open(sheet: string, available: DesignFactor[]) {
  name.value = sheet
  factors.value = available
  selected.value = available.map(factor => factor.id)
  preview.value = undefined
  error.value = ''
  dialog.value?.showModal()
}

async function showPreview() {
  loading.value = true
  error.value = ''
  try {
    preview.value = await (await desktop()).foldover_preview(name.value, selected.value)
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    loading.value = false
  }
}

function submit() {
  dialog.value?.close()
  emit('create', name.value, selected.value)
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="foldover-title"
          @cancel.prevent="!loading && dialog?.close()">
    <form @submit.prevent="submit">
      <h2 id="foldover-title">折叠试验设计</h2>
      <label>折叠因子
        <select v-model="selected" multiple :size="Math.min(8, factors.length)" :disabled="loading"
                @change="preview = undefined; error = ''">
          <option v-for="factor in factors" :key="factor.id" :value="factor.id">{{ factor.name }} ({{ factor.id }})</option>
        </select>
      </label>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="preview">
        <template v-for="[label, values] in comparisons" :key="label">
          <div v-if="values">{{ label }}　{{ values.map(value => value ?? '无非平凡定义关系').join(' → ') }}</div>
        </template>
        <div v-if="preview.confounding_reduced !== undefined">
          {{ preview.confounding_reduced ? '折叠减少混杂' : '折叠未减少混杂' }}
        </div>
        <div>{{ preview.source_run }} → {{ preview.added_run }}</div>
        <div v-for="setting in preview.settings" :key="setting.factor">
          {{ setting.factor }}　{{ setting.before }} → {{ setting.after }}
        </div>
        <div v-for="alias in preview.removed_aliases" :key="alias">− {{ alias }}</div>
        <div v-for="alias in preview.added_aliases" :key="alias">+ {{ alias }}</div>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="loading" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="loading || !selected.length" @click="showPreview">
          {{ loading ? '正在预览…' : '预览' }}
        </button>
        <button class="primary" :disabled="loading || !selected.length">创建折叠工作表</button>
      </div>
    </form>
  </dialog>
</template>
