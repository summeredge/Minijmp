<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { desktop, type LayoutOptions, type LayoutSettings, type LayoutState } from './bridge'

const dialog = ref<HTMLDialogElement>()
const options = shallowRef<LayoutOptions>()
const view = shallowRef<LayoutState>()
const settings = ref<LayoutSettings>()
const active = ref('')
const cell = ref(0)
const graph = ref(-1)
const destination = ref(0)
const dragSource = ref<number>()
const dpi = ref(300)
const format = ref<'png' | 'pdf'>('png')
const working = ref(false)
const error = ref('')
const saved = ref('')
const positions = computed(() => view.value ? view.value.rows * view.value.columns : 0)

async function execute(operation: () => Promise<void>) {
  working.value = true
  error.value = ''
  saved.value = ''
  try {
    await operation()
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}

async function select(name: string) {
  active.value = name
  view.value = name ? await (await desktop()).layout_state(name) : undefined
  if (view.value) {
    const { cells: _cells, preview: _preview, bounds: _bounds, ...configuration } = view.value
    settings.value = configuration
  } else if (options.value) {
    settings.value = { ...options.value.defaults }
  }
  cell.value = destination.value = 0
}

function show(result?: number) {
  dialog.value?.showModal()
  void execute(async () => {
    options.value = await (await desktop()).layout_options()
    graph.value = options.value.graphs.find(item => item.index === result)?.index ?? options.value.graphs.at(-1)?.index ?? -1
    await select(options.value.names[0] ?? '')
  })
}

function configure() {
  if (!settings.value) return
  const updated = { ...settings.value }
  void execute(async () => {
    const api = await desktop()
    const name = await api.configure_layout(active.value || null, updated)
    options.value = await api.layout_options()
    await select(name)
  })
}

function edit(action: 'add' | 'move' | 'remove',
              target = action === 'move' ? destination.value : cell.value,
              source = action === 'move' ? cell.value : graph.value) {
  void execute(async () => {
    const api = await desktop()
    await api.edit_layout_cell(active.value, action, target, source)
    view.value = await api.layout_state(active.value)
    cell.value = target
  })
}

function remove() {
  if (!window.confirm(`删除布局“${active.value}”？`)) return
  void execute(async () => {
    const api = await desktop()
    await api.remove_layout(active.value)
    options.value = await api.layout_options()
    await select(options.value.names[0] ?? '')
  })
}

function exportPage() {
  void execute(async () => {
    saved.value = await (await desktop()).export_layout(active.value, dpi.value, format.value) ?? ''
  })
}

function applyPreset(event: Event, kind: 'page' | 'grid') {
  const field = event.target as HTMLSelectElement
  if (!options.value || !settings.value || !field.value) return
  if (kind === 'page') {
    [settings.value.width, settings.value.height] = options.value.page_sizes[field.value]
  } else {
    [settings.value.rows, settings.value.columns] = options.value.grid_sizes[Number(field.value)]
  }
  field.value = ''
}

function copyPage() {
  void execute(async () => {
    await (await desktop()).copy_layout(active.value, dpi.value)
    saved.value = '页面已复制'
  })
}

function startDrag(event: DragEvent, index: number) {
  if (working.value || !view.value?.cells[index]) {
    event.preventDefault()
    return
  }
  dragSource.value = index
  event.dataTransfer?.setData('text/plain', String(index))
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}

function drop(index: number) {
  if (dragSource.value !== undefined && dragSource.value !== index && !working.value) {
    edit('move', index, dragSource.value)
  }
  dragSource.value = undefined
}

function label(index: number) {
  return `${index + 1} · ${view.value?.cells[index] ?? '空白'}`
}

defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="layout-dialog" :class="{ 'layout-new': !view }" aria-labelledby="layout-dialog-title"
          @cancel="working && $event.preventDefault()">
    <h2 id="layout-dialog-title">多图布局</h2>
    <div v-if="settings && options" class="layout-body">
      <section class="layout-controls">
        <label>布局<select :value="active" :disabled="working"
          @change="execute(() => select(($event.target as HTMLSelectElement).value))">
          <option value="">新建布局</option>
          <option v-for="name in options.names" :key="name">{{ name }}</option>
        </select></label>
        <form @submit.prevent="configure">
          <fieldset class="paired-fields"><legend>布局信息</legend>
            <label>布局名称<input v-model.trim="settings.name" required></label>
            <label>页面标题<input v-model="settings.title"></label>
          </fieldset>
          <fieldset class="paired-fields"><legend>页面设置</legend>
            <label>页面规格<select @change="applyPreset($event, 'page')">
              <option value="">选择规格</option>
              <option v-for="(_, name) in options.page_sizes" :key="name" :value="name">{{ name }}</option>
            </select></label>
            <label>背景颜色<input v-model.trim="settings.background" required></label>
            <label>宽度（mm）<input v-model.number="settings.width" type="number" min="1" step="any" required></label>
            <label>高度（mm）<input v-model.number="settings.height" type="number" min="1" step="any" required></label>
          </fieldset>
          <fieldset class="paired-fields"><legend>网格设置</legend>
            <label>网格规格<select @change="applyPreset($event, 'grid')">
              <option value="">选择规格</option>
              <option v-for="([rows, columns], index) in options.grid_sizes" :key="index" :value="index">
                {{ rows }} × {{ columns }}
              </option>
            </select></label>
            <label>页边距（mm）<input v-model.number="settings.margin" type="number" min="0" step="any" required></label>
            <label>行数<input v-model.number="settings.rows" type="number" min="1" required></label>
            <label>列数<input v-model.number="settings.columns" type="number" min="1" required></label>
            <label>水平间距（mm）<input v-model.number="settings.gap_x" type="number" min="0" step="any" required></label>
            <label>垂直间距（mm）<input v-model.number="settings.gap_y" type="number" min="0" step="any" required></label>
          </fieldset>
          <label class="checkbox"><input v-model="settings.numbered" type="checkbox">添加图序号</label>
          <button :disabled="working">{{ active ? '应用页面设置' : '创建布局' }}</button>
        </form>
        <p v-if="!view" class="layout-note">创建布局后，可将工程图形放入各位置并预览整页。</p>
        <template v-if="view">
          <label>编辑位置<select v-model.number="cell">
            <option v-for="position in positions" :key="position" :value="position - 1">{{ label(position - 1) }}</option>
          </select></label>
          <label>工程图形<select v-model.number="graph">
            <option :value="-1">选择图形</option>
            <option v-for="item in options.graphs" :key="item.index" :value="item.index">{{ item.title }} · {{ item.source }}</option>
          </select></label>
          <button :disabled="working || graph < 0 || !!view.cells[cell]" @click="edit('add')">放入所选位置</button>
          <div class="paired-fields">
            <label>移到<select v-model.number="destination">
              <option v-for="position in positions" :key="position" :value="position - 1">{{ label(position - 1) }}</option>
            </select></label>
            <button :disabled="working || !view.cells[cell] || cell === destination" @click="edit('move')">移动</button>
            <button :disabled="working || !view.cells[cell]" @click="edit('remove')">移除图形</button>
          </div>
        </template>
      </section>
      <section v-if="view" class="layout-preview">
        <div class="layout-page">
          <img :src="`data:image/png;base64,${view.preview}`" alt="页面预览">
          <button v-for="([left, top, width, height], index) in view.bounds" :key="index"
            class="layout-slot" type="button" :title="label(index)" :aria-pressed="cell === index"
            :style="{ left: `${left * 100}%`, top: `${top * 100}%`,
              width: `${width * 100}%`, height: `${height * 100}%` }"
            :disabled="working" :draggable="!!view.cells[index]"
            @click="cell = index" @dragstart="startDrag($event, index)" @dragend="dragSource = undefined"
            @dragover.prevent @drop.prevent="drop(index)"
          >{{ view.cells[index] ? '' : index + 1 }}</button>
        </div>
        <div class="paired-fields">
          <label>分辨率（DPI）<input v-model.number="dpi" type="number" min="1"></label>
          <label>格式<select v-model="format"><option value="png">PNG</option><option value="pdf">PDF</option></select></label>
          <button :disabled="working || dpi <= 0" @click="exportPage">导出…</button>
          <button :disabled="working || dpi <= 0" @click="copyPage">复制整页</button>
        </div>
        <button :disabled="working" @click="remove">删除布局</button>
      </section>
    </div>
    <p v-if="saved" role="status">{{ saved }}</p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <div class="dialog-actions"><button :disabled="working" @click="dialog?.close()">关闭</button></div>
  </dialog>
</template>

<style scoped>
.layout-dialog { width: min(1050px, 95vw); }
.layout-dialog.layout-new { width: min(760px, 94vw); }
.layout-body { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: var(--ui-col-gap); }
.layout-new .layout-body { grid-template-columns: minmax(0, 1fr); }
.layout-note { margin: 0; color: var(--ui-text-muted); }
.layout-body > section { container-type: inline-size; }
@container (max-width: 34rem) {
  .layout-body section .paired-fields { grid-template-columns: minmax(0, 1fr); }
}
.layout-body section { display: grid; align-content: start; gap: 7px; min-width: 0; }
.layout-page { position: relative; justify-self: center; width: fit-content; max-width: 100%; outline: 1px solid #c7d3d0; }
.layout-page img { display: block; max-width: 100%; max-height: 54vh; }
.layout-slot { position: absolute; border: 1px dashed #9aadaa; background: transparent; color: #476360; padding: 0; }
.layout-slot[aria-pressed="true"] { border: 2px solid #087f74; }
.layout-slot[draggable="true"] { cursor: grab; }
@media (max-width: 760px) { .layout-body { grid-template-columns: 1fr; } }
</style>
