<script setup lang="ts">
import { reactive, ref } from 'vue'
import { desktop, type Dataset, type WorksheetTextOptions, type WorksheetTextPreview } from './bridge'

type Selection = { row: number; column: number; height: number; width: number }
const props = defineProps<{ active: Dataset }>()
const dialog = ref<HTMLDialogElement>()
const mode = ref<'info' | 'text'>('info')
const selection = ref<Selection>()
const onlySelected = ref(false)
const working = ref(false)
const error = ref('')
const info = ref('')
const preview = ref<WorksheetTextPreview>()
const saved = ref('')
const options = reactive<WorksheetTextOptions>({
  cells: null, justify: 'left', header: true, index: true, sparsify: false, na_rep: '', max_cols: 0,
})

async function run(save = false) {
  working.value = true
  error.value = ''
  saved.value = ''
  try {
    const api = await desktop()
    const box = selection.value
    const cells: WorksheetTextOptions['cells'] = onlySelected.value && box
      ? [box.row, box.column, box.height, box.width] : null
    if (mode.value === 'info') {
      info.value = await api.worksheet_info(props.active.name)
    } else if (save) {
      saved.value = await api.export_worksheet_text(props.active.name, { ...options, cells }) ?? ''
    } else {
      preview.value = await api.worksheet_text(props.active.name, { ...options, cells })
    }
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

function show(kind: typeof mode.value, box?: Selection) {
  mode.value = kind
  selection.value = box
  onlySelected.value = false
  info.value = ''
  preview.value = undefined
  dialog.value?.showModal()
  void run()
}
defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools worksheet-text" aria-labelledby="worksheet-text-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="run()">
      <h2 id="worksheet-text-title">{{ mode === 'info' ? '表格信息' : '表格转换为文本' }}</h2>
      <template v-if="mode === 'text'">
        <div class="paired-fields">
          <label>对齐方式<select v-model="options.justify">
            <option value="left">左对齐</option><option value="right">右对齐</option>
          </select></label>
          <label>缺失值显示<input v-model="options.na_rep"></label>
          <label>最大列数<input v-model.number="options.max_cols" type="number" min="0" required></label>
        </div>
        <div class="text-flags">
          <label class="checkbox"><input v-model="options.header" type="checkbox">列名</label>
          <label class="checkbox"><input v-model="options.index" type="checkbox">索引</label>
          <label class="checkbox"><input v-model="options.sparsify" type="checkbox">折叠重复的多级索引</label>
          <label v-if="selection" class="checkbox"><input v-model="onlySelected" type="checkbox">仅选区</label>
        </div>
      </template>
      <pre tabindex="0">{{ mode === 'info' ? info : preview?.text }}</pre>
      <p v-if="mode === 'text' && preview &&
        (preview.preview_rows < preview.rows || preview.preview_columns < preview.columns)" role="status">
        预览前 {{ preview.preview_rows }} 行、{{ preview.preview_columns }} 列
      </p>
      <p v-if="saved" role="status">{{ saved }}</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">关闭</button>
        <template v-if="mode === 'text'">
          <button :disabled="working">刷新预览</button>
          <button class="primary" type="button" :disabled="working" @click="run(true)">保存 TXT…</button>
        </template>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.worksheet-text { width: min(760px, 92vw); }
pre { margin: 0; padding: 8px; overflow: auto; max-height: 45vh; min-height: 4em; }
.text-flags { display: flex; gap: 12px; flex-wrap: wrap; }
</style>
