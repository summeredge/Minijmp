<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import type { AnalysisGuide, AnalysisOption } from './bridge'

const props = defineProps<{ methods: AnalysisOption[]; columnCount: number; hasSheet: boolean }>()
const emit = defineEmits<{ launch: [destination: string] }>()
const dialog = ref<HTMLDialogElement>()
const guide = shallowRef<AnalysisGuide>({})
const purpose = ref('')
const structure = ref('')
const structures = computed(() => guide.value[purpose.value] ?? {})

function selectPurpose() {
  structure.value = Object.keys(structures.value)[0] ?? ''
}
function destinationAvailable(id: string) {
  if (id === 'create_fractional' || id === 'create_ccd') return true
  const method = props.methods.find(option => option.id === id)
  return props.hasSheet && method && props.columnCount >= method.columns.length - (method.optional_columns ?? 0)
}
function launch(id: string) {
  dialog.value?.close()
  emit('launch', id)
}
function open(content: AnalysisGuide) {
  guide.value = content
  purpose.value = Object.keys(content)[0] ?? ''
  selectPurpose()
  dialog.value?.showModal()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="analysis-guide-title">
    <form @submit.prevent>
      <h2 id="analysis-guide-title">统计分析指南</h2>
      <label>分析目的
        <select v-model="purpose" @change="selectPurpose">
          <option v-for="item in Object.keys(guide)" :key="item">{{ item }}</option>
        </select>
      </label>
      <label>数据结构
        <select v-model="structure">
          <option v-for="item in Object.keys(structures)" :key="item">{{ item }}</option>
        </select>
      </label>
      <section v-for="method in structures[structure]" :key="method.label" class="guide-option">
        <div class="guide-actions">
          <button v-for="id in method.destinations" :key="id" type="button" :disabled="!destinationAvailable(id)"
                  @click="launch(id)">
            {{ method.destinations.length === 1 ? method.label : (methods.find(option => option.id === id)?.label ?? id) }}
          </button>
        </div>
        <p>{{ method.reason }}</p>
      </section>
      <div class="dialog-actions"><button type="button" @click="dialog?.close()">关闭</button></div>
    </form>
  </dialog>
</template>

<style scoped>
.guide-option { display: grid; grid-template-columns: minmax(8em, auto) 1fr; gap: 12px; align-items: start; }
.guide-actions { display: flex; flex-wrap: wrap; gap: 6px; }
.guide-option p { margin: 4px 0; }
</style>
