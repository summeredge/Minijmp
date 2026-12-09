<script setup lang="ts">
import { computed, ref } from 'vue'
import { desktop, type DesignModification, type DesignModificationOptions,
         type DesignModificationPreview, type DesignOperation } from './bridge'

const emit = defineEmits<{ create: [name: string, operation: DesignOperation, options: DesignModification] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const capabilities = ref<DesignModificationOptions>()
const operation = ref<DesignOperation>('reorder')
const order = ref<'standard' | 'run'>('standard')
const seed = ref(1)
const count = ref(1)
const preview = ref<DesignModificationPreview>()
const previewBusy = ref(false)
const error = ref('')
const split = computed(() => capabilities.value?.design_type === 'split_plot')
const options = computed<DesignModification>(() => ({
  ...(operation.value === 'reorder' ? { order: order.value } : {}),
  ...(operation.value === 'rerandomize' ? { seed: seed.value } : {}),
  ...(operation.value === 'replicate' ? { count: count.value } : {}),
}))

function open(sheet: string, available: DesignModificationOptions) {
  name.value = sheet
  capabilities.value = available
  seed.value = available.seed ?? 1
  order.value = 'standard'
  operation.value = 'reorder'
  count.value = 1
  clearPreview()
  dialog.value?.showModal()
}

function clearPreview() {
  preview.value = undefined
  error.value = ''
}

async function showPreview() {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  previewBusy.value = true
  clearPreview()
  try {
    preview.value = await (await desktop()).preview_design_modification(name.value, operation.value, options.value)
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    previewBusy.value = false
  }
}

function submit() {
  dialog.value?.close()
  emit('create', name.value, operation.value, options.value)
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="modify-design-title"
          @cancel.prevent="!previewBusy && dialog?.close()">
    <form @submit.prevent="submit" @input="clearPreview" @change="clearPreview">
      <h2 id="modify-design-title">修改试验设计</h2>
      <div class="paired-fields">
        <label>操作
          <select v-model="operation" :disabled="previewBusy">
            <option value="reorder">重排显示</option>
            <option value="rerandomize" :disabled="!capabilities?.can_rerandomize">重新随机化</option>
            <option value="renumber" :disabled="!capabilities?.can_renumber">按标准序重编号</option>
            <option value="replicate" :disabled="!capabilities?.can_replicate">{{ split ? '增加完整区组' : '增加完整重复' }}</option>
          </select>
        </label>
        <label v-if="operation === 'reorder'">顺序
          <select v-model="order" :disabled="previewBusy">
            <option value="standard">标准序</option><option value="run">运行序</option>
          </select>
        </label>
        <label v-else-if="operation === 'rerandomize'">随机种子
          <input v-model.number="seed" type="number" :disabled="previewBusy" required>
        </label>
        <label v-else-if="operation === 'replicate'">{{ split ? '新增完整区组数' : '新增重复数' }}
          <input v-model.number="count" type="number" min="1" :disabled="previewBusy" required>
        </label>
      </div>
      <p v-if="capabilities?.unavailable_reason">{{ capabilities.unavailable_reason }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="preview" class="report-table">
        <p>运行数 {{ preview.rows.join(' → ') }} · 原运行改序 {{ preview.changed }}</p>
        <p v-if="preview.blocks.every(value => value !== null)">区组数 {{ preview.blocks.join(' → ') }}</p>
        <table>
          <thead><tr><th>修改前</th><th>修改后</th></tr></thead>
          <tbody><tr v-for="(after, index) in preview.after" :key="after[0]">
            <td>{{ preview.before[index]?.join(' @ ') }}</td><td>{{ after.join(' @ ') }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="dialog-actions">
        <button type="button" :disabled="previewBusy" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="previewBusy" @click="showPreview">{{ previewBusy ? '正在预览…' : '预览' }}</button>
        <button class="primary" :disabled="previewBusy">创建工作表</button>
      </div>
    </form>
  </dialog>
</template>
