<script setup lang="ts">
import { computed, useId } from 'vue'
import type { LineAxes, LineAxisMode, LineAxisOptions } from './bridge'
import { assignedLineAxis, lineAxesError, lineAxisLimit, selectedLineAxes } from './lineAxes'

const model = defineModel<LineAxes>({ required: true })
const props = defineProps<{
  series: Record<string, string>
  section?: 'mode' | 'details'
  showSingleSettings?: boolean
  logy?: boolean
  unavailable?: boolean
  busy?: boolean
}>()
const labelId = useId()
const entries = computed(() => Object.entries(props.series))
const limit = computed(() => lineAxisLimit(model.value.mode, entries.value.length))
const used = computed(() => Object.keys(selectedLineAxes(model.value, props.series).axes))
const error = computed(() => lineAxesError(model.value, props.series, props.logy))
const modes = { single: '单 Y 轴', dual: '双 Y 轴', multiple: '多 Y 轴' } as const
function mode(value: LineAxisMode) {
  model.value = { ...model.value, mode: value }
}
function assign(key: string, axis: number) {
  model.value = { ...model.value, assignments: { ...model.value.assignments, [key]: axis } }
}
function changeAxis(axis: string, patch: Partial<LineAxisOptions>) {
  model.value = { ...model.value, axes: { ...model.value.axes, [axis]: { ...model.value.axes[axis], ...patch } } }
}
function numeric(event: Event) {
  const value = (event.target as HTMLInputElement).valueAsNumber
  return Number.isFinite(value) ? value : null
}
</script>

<template>
  <label v-if="section !== 'details'" class="line-mode">纵轴模式
    <select data-line-axis-mode :value="model.mode" :disabled="unavailable || busy"
            :aria-describedby="unavailable ? labelId : undefined"
            @change="mode(($event.target as HTMLSelectElement).value as LineAxisMode)">
      <option v-for="(label, value) in modes" :key="value" :value="value"
              :disabled="showSingleSettings && value !== 'single' && entries.length < 2">{{ label }}</option>
    </select>
  </label>
  <p v-if="section !== 'details' && unavailable" :id="labelId" class="axis-hint">双／多 Y 轴用于叠在同一绘图区的曲线。请先选择「单图」。</p>
  <div v-if="section !== 'mode' && !unavailable && (model.mode !== 'single' || showSingleSettings)" class="line-axis-details">
    <fieldset v-if="model.mode !== 'single' && entries.length" data-line-axis-assignments>
      <legend>纵轴分配</legend>
      <label v-for="([key, name], index) in entries" :key="key">{{ name }}
        <select :data-line-series="key" :value="assignedLineAxis(model, key, index, entries.length)"
                :disabled="busy" @change="assign(key, Number(($event.target as HTMLSelectElement).value))">
          <option v-for="axis in limit" :key="axis" :value="axis">Y{{ axis }}</option>
        </select>
      </label>
    </fieldset>
    <p v-if="error" class="axis-hint" role="status">{{ error }}</p>
    <fieldset v-for="axis in used" :key="axis" :data-line-axis-settings="axis">
      <legend>Y{{ axis }} 轴</legend>
      <div class="line-axis-fields">
        <label>标题<input maxlength="200" placeholder="自动使用变量名称" :value="model.axes[axis]?.title ?? ''" :disabled="busy"
                        data-line-axis-field="title" @input="changeAxis(axis, {title: ($event.target as HTMLInputElement).value})"></label>
        <label>单位<input maxlength="200" placeholder="可留空" :value="model.axes[axis]?.unit ?? ''" :disabled="busy"
                        data-line-axis-field="unit" @input="changeAxis(axis, {unit: ($event.target as HTMLInputElement).value})"></label>
        <label>下限<input type="number" step="any" placeholder="自动" :value="model.axes[axis]?.min ?? ''" :disabled="busy"
                        data-line-axis-field="min" @input="changeAxis(axis, {min: numeric($event)})"></label>
        <label>上限<input type="number" step="any" placeholder="自动" :value="model.axes[axis]?.max ?? ''" :disabled="busy"
                        data-line-axis-field="max" @input="changeAxis(axis, {max: numeric($event)})"></label>
        <label>刻度间隔<input type="number" step="any" placeholder="自动" :value="model.axes[axis]?.step ?? ''" :disabled="busy || logy"
                            data-line-axis-field="step" @input="changeAxis(axis, {step: numeric($event)})"></label>
      </div>
      <p v-if="logy" class="axis-hint">对数轴的刻度自动生成。</p>
    </fieldset>
  </div>
</template>

<style scoped>
.line-axis-details, .axis-hint { grid-column: 1 / -1; min-width: 0; }
.line-mode { min-width: 0; }
.line-axis-details { display: grid; gap: var(--ui-row-gap); }
.line-axis-details fieldset { min-width: 0; display: grid; gap: var(--ui-row-gap); }
.line-axis-details label { white-space: normal; overflow-wrap: anywhere; }
.line-axis-fields { display: grid; grid-template-columns: 1fr 1fr; gap: var(--ui-row-gap) var(--ui-col-gap); }
.line-axis-fields label { grid-template-columns: 1fr; gap: 3px; }
.axis-hint { margin: 0; color: var(--ui-text-muted); }
@media (max-width: 500px) { .line-axis-fields { grid-template-columns: minmax(0, 1fr); } }
</style>
