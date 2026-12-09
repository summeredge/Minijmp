<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { desktop, type CategoricalFactor, type ContinuousFactor, type RsmDesignFamily,
         type RsmDesignOptions, type RsmDesignPreview, type SplitPlotFactor } from './bridge'

const emit = defineEmits<{
  create: [factors: ContinuousFactor[], responses: string[], seed: number, replicates: number,
           centerPoints: number, generators: string[], blockReplicates: boolean, confounded: string]
  createGeneral: [factors: CategoricalFactor[], responses: string[], seed: number,
                  replicates: number, blockReplicates: boolean]
  createPb: [factors: (ContinuousFactor | CategoricalFactor)[], responses: string[], runCount: number,
             seed: number, replicates: number, centerPoints: number, blockReplicates: boolean]
  createDsd: [factors: (ContinuousFactor | CategoricalFactor)[], responses: string[],
              seed: number, replicates: number, blocks: number, centerPoints: number]
  createRsm: [family: RsmDesignFamily, factors: (ContinuousFactor | CategoricalFactor)[],
              responses: string[], options: RsmDesignOptions]
  createSplit: [factors: SplitPlotFactor[], responses: string[], seed: number, blocks: number]
}>()
const dialog = ref<HTMLDialogElement>()
const factorCount = ref(2)
const factors = ref(Array.from({ length: 48 }, (_, index) => {
  const id = index < 26 ? String.fromCharCode(65 + index) : `F${index + 1}`
  return { factor_id: id, name: id, low: 0, high: 1, unit: '', levels: '低;高',
    level_type: 'text' as 'text' | 'numeric', categorical: false,
    role: (index === 0 ? 'hard_to_change' : 'easy_to_change') as SplitPlotFactor['randomization_role'] }
}))
const responses = ref('Y')
const seed = ref(1)
const replicates = ref(1)
const centers = ref(0)
const family = ref('full')
const blocked = ref(false)
const generators = ref('')
const fractionalPresets = [
  { count: 3, generators: 'C=AB' }, { count: 4, generators: 'D=ABC' },
  { count: 5, generators: 'E=ABCD' }, { count: 5, generators: 'D=AB;E=AC' },
]
const fractionalPreset = computed(() => fractionalPresets.findIndex(preset =>
  preset.count === factorCount.value && preset.generators === generators.value))
const twoLevel = computed(() => family.value === 'full' || family.value === 'fractional')
const confounded = ref('')
const runCount = ref(12)
const blocks = ref(1)
const splitBlocks = ref(3)
const splitSeed = ref(1)
const screening = computed(() => family.value === 'pb' || family.value === 'dsd')
const responseNames = computed(() => responses.value.split(/[,，]/).map(text => text.trim()))
const selectedFactors = computed(() => factors.value.slice(0, factorCount.value))
const rsm = computed(() => family.value === 'central_composite' || family.value === 'box_behnken')
const bbd = computed(() => family.value === 'box_behnken')
const rsmCenters = ref<number | ''>('')
const rsmBlocks = ref<number | null>(null)
const ccdType = ref<RsmDesignOptions['ccd_type']>('CCF')
const fraction = ref<RsmDesignOptions['fraction']>('full')
const measured = ref(false)
const preview = ref<RsmDesignPreview>()
const previewError = ref('')
const previewBusy = ref(false)
const factorCounts = computed(() => {
  if (family.value === 'box_behnken') return [3, 4, 5, 6, 7, 9, 10]
  const limit = family.value === 'pb' ? runCount.value - 1 : family.value === 'dsd' ? 48
    : family.value === 'general' || rsm.value ? 10 : family.value === 'split_plot' ? 8 : 6
  const minimum = family.value === 'fractional' ? 3 : 2
  return Array.from({ length: limit - minimum + 1 }, (_, index) => index + minimum)
})
const rsmBlockChoices = computed(() => {
  if (family.value === 'central_composite') return ccdType.value === 'CCC' ? [2, 3, 5] : []
  const continuous = factors.value.slice(0, factorCount.value).filter(factor => !factor.categorical).length
  const choices: Record<number, number[]> = { 3: [1], 4: [1, 3], 5: [1, 2], 6: [1, 2], 7: [1, 2], 9: [1, 5, 10], 10: [1, 2] }
  return choices[continuous] ?? []
})
watch(factorCounts, counts => {
  if (!counts.includes(factorCount.value)) factorCount.value = counts.find(count => count >= factorCount.value) ?? counts.at(-1)!
})
watch(rsmBlockChoices, choices => {
  if (rsmBlocks.value !== null && !choices.includes(rsmBlocks.value)) rsmBlocks.value = null
})

function categoricalSpec(factor: typeof factors.value[number], id = factor.factor_id): CategoricalFactor {
  const { name, levels, level_type } = factor
  return { factor_id: id, name, level_type, levels: levels.split(/[;；]/).map(text => {
    const label = text.trim()
    return level_type === 'numeric' && label ? Number(label) : label
  }) }
}

function rsmRequest(): [RsmDesignFamily, (ContinuousFactor | CategoricalFactor)[], string[], RsmDesignOptions] {
  const definitions = factors.value.slice(0, factorCount.value).map(factor => {
    const { factor_id, name, low, high } = factor
    const unit = factor.unit.trim() || undefined
    return factor.categorical ? { ...categoricalSpec(factor), unit } : { factor_id, name, low, high, unit }
  })
  return [family.value as RsmDesignFamily, definitions, responses.value.split(/[,，]/).map(text => text.trim()), {
    seed: seed.value, replicates: replicates.value, center_points: rsmCenters.value === '' ? null : rsmCenters.value,
    blocks: rsmBlocks.value, ccd_type: ccdType.value, fraction: fraction.value, measured: measured.value,
  }]
}

function splitRequest(): [SplitPlotFactor[], string[], number, number] {
  const definitions = factors.value.slice(0, factorCount.value).map(factor => {
    const { factor_id, name, low, high, role } = factor
    const definition = factor.categorical ? categoricalSpec(factor) : { factor_id, name, low, high }
    return { ...definition, randomization_role: role }
  })
  return [definitions, responses.value.split(/[,，]/).map(text => text.trim()), splitSeed.value, splitBlocks.value]
}

function generalRequest(): [CategoricalFactor[], string[], number, number, boolean] {
  return [selectedFactors.value.map(factor => categoricalSpec(factor)), responseNames.value,
    seed.value, replicates.value, blocked.value]
}

function screeningFactors() {
  return selectedFactors.value.map((factor, index) => {
    const id = `F${index + 1}`
    return factor.categorical ? categoricalSpec(factor, id)
      : { factor_id: id, name: factor.name, low: factor.low, high: factor.high }
  })
}

function pbRequest(): [(ContinuousFactor | CategoricalFactor)[], string[], number, number, number, number, boolean] {
  return [screeningFactors(), responseNames.value, runCount.value, seed.value, replicates.value, centers.value, blocked.value]
}

function dsdRequest(): [(ContinuousFactor | CategoricalFactor)[], string[], number, number, number, number] {
  return [screeningFactors(), responseNames.value, seed.value, replicates.value, blocks.value, centers.value]
}

async function previewDesign() {
  if (!dialog.value?.querySelector('form')?.reportValidity()) return
  const signature = () => JSON.stringify([family.value, selectedFactors.value, responseNames.value, seed.value,
    replicates.value, centers.value, blocked.value, generators.value, confounded.value, runCount.value, blocks.value,
    splitSeed.value, splitBlocks.value, rsmCenters.value, rsmBlocks.value, ccdType.value, fraction.value, measured.value])
  const requested = signature()
  previewBusy.value = true
  preview.value = undefined
  previewError.value = ''
  try {
    const api = await desktop()
    const result = twoLevel.value ? await api.preview_two_level_design(...twoLevelRequest())
      : family.value === 'split_plot' ? await api.preview_split_plot_design(...splitRequest())
      : family.value === 'general' ? await api.preview_general_factorial_design(...generalRequest())
      : family.value === 'pb' ? await api.preview_plackett_burman_design(...pbRequest())
      : family.value === 'dsd' ? await api.preview_definitive_screening_design(...dsdRequest())
      : await api.preview_rsm_design(...rsmRequest())
    if (requested === signature()) preview.value = result
  } catch (reason) {
    if (requested === signature()) previewError.value = (reason as Error).message
  } finally {
    previewBusy.value = false
  }
}

function applyFractionalPreset(event: Event) {
  const preset = fractionalPresets[Number((event.target as HTMLSelectElement).value)]
  if (!preset) return
  factorCount.value = preset.count
  generators.value = preset.generators
}

function twoLevelRequest(): [ContinuousFactor[], string[], number, number, number, string[], boolean, string] {
  return [
    factors.value.slice(0, factorCount.value).map(({ factor_id, name, low, high }) => ({ factor_id, name, low, high })),
    responses.value.split(/[,，]/).map(text => text.trim()), seed.value, replicates.value, centers.value,
    family.value === 'fractional' ? generators.value.split(/[;；]/).map(text => text.trim().toUpperCase()) : [],
    blocked.value, family.value === 'full' ? confounded.value : '',
  ]
}

function submit() {
  dialog.value?.close()
  if (family.value === 'general') {
    emit('createGeneral', ...generalRequest())
    return
  }
  if (rsm.value) {
    emit('createRsm', ...rsmRequest())
    return
  }
  if (family.value === 'split_plot') {
    emit('createSplit', ...splitRequest())
    return
  }
  if (screening.value) {
    if (family.value === 'pb') emit('createPb', ...pbRequest())
    else emit('createDsd', ...dsdRequest())
    return
  }
  emit('create', ...twoLevelRequest())
}

defineExpose({ open: (preset?: string) => {
  if (preset) family.value = preset
  if (preset === 'fractional') factorCount.value = 4
  if (preset === 'pb') factorCount.value = 3
  if (preset === 'dsd') factorCount.value = 6
  if (preset === 'general') factorCount.value = 2
  if (preset === 'central_composite' || preset === 'split_plot') factorCount.value = 2
  if (preset === 'box_behnken') factorCount.value = 3
  preview.value = undefined
  previewError.value = ''
  dialog.value?.showModal()
} })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools design-dialog" aria-labelledby="design-dialog-title"
          @cancel.prevent="!previewBusy && dialog?.close()">
    <form @submit.prevent="submit" @input="preview = undefined; previewError = ''" @change="preview = undefined; previewError = ''">
      <h2 id="design-dialog-title">创建因子试验</h2>
      <div class="paired-fields">
        <label>设计类型
          <select v-model="family">
            <option value="full">两水平全因子</option>
            <option value="fractional">正规部分因子</option>
            <option value="general">一般全因子</option>
            <option value="pb">Plackett–Burman</option>
            <option value="dsd">确定性筛选设计</option>
            <option value="central_composite">中心复合设计</option>
            <option value="box_behnken">Box–Behnken</option>
            <option value="split_plot">裂区设计</option>
          </select>
        </label>
        <label>因子数
          <select v-model="factorCount">
            <option v-for="count in factorCounts" :key="count" :value="count">{{ count }}</option>
          </select>
        </label>
        <label v-if="family === 'pb'">基础运行数
          <select v-model="runCount">
            <option v-for="count in [12, 20, 24, 28, 32, 36, 40, 44, 48]" :key="count" :value="count">{{ count }}</option>
          </select>
        </label>
      </div>
      <template v-if="bbd">
        <section class="bbd-group" aria-labelledby="bbd-factor-title">
          <h3 id="bbd-factor-title">因子与水平</h3>
          <div class="bbd-table-scroll" tabindex="0" aria-label="因子表，可横向滚动">
            <table class="bbd-factors">
              <thead><tr><th scope="col">因子</th><th scope="col">名称</th><th scope="col">类型</th>
                <th scope="col">低水平 / 水平类型</th><th scope="col">高水平 / 分类水平</th><th scope="col">单位</th></tr></thead>
              <tbody><tr v-for="factor in selectedFactors" :key="factor.factor_id">
                <th scope="row">{{ factor.factor_id }}</th>
                <td><input v-model="factor.name" :aria-label="factor.factor_id + ' 名称'" required></td>
                <td><select v-model="factor.categorical" :aria-label="factor.factor_id + ' 因子类型'">
                  <option :value="false">连续</option><option :value="true">分类</option>
                </select></td>
                <template v-if="factor.categorical">
                  <td><select v-model="factor.level_type" :aria-label="factor.factor_id + ' 水平类型'">
                    <option value="text">文字</option><option value="numeric">数值</option>
                  </select></td>
                  <td><input v-model="factor.levels" :aria-label="factor.factor_id + ' 分类水平（分号分隔）'" placeholder="用分号分隔" required></td>
                </template>
                <template v-else>
                  <td><input v-model.number="factor.low" :aria-label="factor.factor_id + ' 低水平'" type="number" step="any" required></td>
                  <td><input v-model.number="factor.high" :aria-label="factor.factor_id + ' 高水平'" type="number" step="any" required></td>
                </template>
                <td><input v-model="factor.unit" :aria-label="factor.factor_id + ' 单位'"></td>
              </tr></tbody>
            </table>
          </div>
          <small v-if="selectedFactors.some(factor => factor.categorical)" class="bbd-preview-hint">分类水平用分号分隔，连续因子填写低、高水平。</small>
        </section>
        <section class="bbd-group" aria-labelledby="bbd-response-title">
          <h3 id="bbd-response-title">响应与运行</h3>
          <label>响应名称<input v-model="responses" placeholder="多个响应用逗号分隔" required></label>
          <div class="paired-fields">
            <label>重复数<input v-model.number="replicates" type="number" min="1" required></label>
            <label>中心点数<input v-model.number="rsmCenters" type="number" min="0" placeholder="自动"></label>
            <label v-if="rsmBlockChoices.length">区组数<select v-model="rsmBlocks"><option :value="null">自动</option>
              <option v-for="count in rsmBlockChoices" :key="count" :value="count">{{ count }}</option>
            </select></label>
          </div>
        </section>
        <details class="bbd-group bbd-options">
          <summary>复现与输出选项</summary>
          <div class="paired-fields"><label>随机种子<input v-model.number="seed" type="number" required></label>
            <label class="checkbox"><input v-model="measured" type="checkbox">添加实测水平列</label></div>
        </details>
        <h3 class="bbd-preview-title">设计预览</h3>
        <p v-if="!preview && !previewError" class="bbd-preview-hint" role="status">{{ previewBusy ? '正在生成预览…' : '点击「预览」检查当前设置的运行数、点型和运行表。' }}</p>
      </template>
      <template v-else>
      <div v-for="(factor, index) in selectedFactors" :key="factor.factor_id" class="paired-fields factor-row">
        <label>{{ screening ? `F${index + 1}` : factor.factor_id }} 名称 <input v-model="factor.name" required></label>
        <label v-if="screening || rsm || family === 'split_plot'">因子类型
          <select v-model="factor.categorical"><option :value="false">连续</option><option :value="true">分类</option></select>
        </label>
        <template v-if="family === 'general' || ((screening || rsm || family === 'split_plot') && factor.categorical)">
          <label>水平类型 <select v-model="factor.level_type"><option value="text">文字</option><option value="numeric">数值</option></select></label>
          <label>水平（分号分隔） <input v-model="factor.levels" required></label>
        </template>
        <template v-else>
          <label>低水平 <input v-model.number="factor.low" type="number" step="any" required></label>
          <label>高水平 <input v-model.number="factor.high" type="number" step="any" required></label>
        </template>
        <label v-if="rsm">单位 <input v-model="factor.unit"></label>
        <label v-if="family === 'split_plot'">角色
          <select v-model="factor.role"><option value="hard_to_change">整区因子</option><option value="easy_to_change">子区因子</option></select>
        </label>
      </div>
      <label v-if="family === 'fractional'">部分因子预设
        <select :value="fractionalPreset" @change="applyFractionalPreset">
          <option :value="-1">自定义</option>
          <option v-for="(preset, index) in fractionalPresets" :key="preset.generators" :value="index">
            {{ preset.count }} 因子（{{ preset.generators }}）
          </option>
        </select>
      </label>
      <label v-if="family === 'fractional'">生成元（如 D=ABC，多个用分号） <input v-model="generators" required></label>
      <label v-if="family === 'full'">混杂生成元（如 ABC，多个用分号）
        <input v-model="confounded" :disabled="blocked">
      </label>
      <label>响应名称（多个用逗号） <input v-model="responses" required></label>
      <div v-if="family === 'split_plot'" class="paired-fields">
        <label>随机种子 <input v-model.number="splitSeed" type="number" required></label>
        <label>完整重复区组 <input v-model.number="splitBlocks" type="number" min="2" required></label>
      </div>
      <div v-else class="paired-fields">
        <label>随机种子 <input v-model.number="seed" type="number" required></label>
        <label>重复数 <input v-model.number="replicates" type="number" min="1" required></label>
        <label v-if="family !== 'general' && !rsm">{{ family === 'pb' ? '每重复及分类组合中心点数' : family === 'dsd' ? '每重复额外中心点数' : '中心点数' }}
          <input v-model.number="centers" type="number" min="0" required>
        </label>
        <label v-if="family === 'dsd'">区组数 <input v-model.number="blocks" type="number" min="1" required></label>
      </div>
      <div v-if="rsm" class="paired-fields">
        <label v-if="family === 'central_composite'">CCD 类型
          <select v-model="ccdType"><option>CCF</option><option>CCC</option></select>
        </label>
        <label v-if="family === 'central_composite'">设计分数
          <select v-model="fraction">
            <option value="full">全因子</option><option value="half">1/2</option>
            <option value="quarter">1/4</option><option value="eighth">1/8</option>
          </select>
        </label>
        <label>中心点数 <input v-model.number="rsmCenters" type="number" min="0" placeholder="自动"></label>
        <label v-if="rsmBlockChoices.length">区组数
          <select v-model="rsmBlocks">
            <option :value="null">{{ family === 'box_behnken' ? '自动' : '无区组' }}</option>
            <option v-for="count in rsmBlockChoices" :key="count" :value="count">{{ count }}</option>
          </select>
        </label>
      </div>
      <label v-if="rsm" class="checkbox"><input v-model="measured" type="checkbox"> 添加实测水平列</label>
      </template>
      <p v-if="previewError" role="alert">{{ previewError }}</p>
      <div v-if="preview" class="report-table">
        <p>运行数 {{ preview.rows }}{{ preview.alpha === null ? '' : ` · α = ${preview.alpha.toPrecision(8)}` }}{{ preview.blocks ? ` · 区组数 ${preview.blocks}` : '' }}</p>
        <p v-if="screening && (preview.points.center || preview.points.pseudo_center)">
          <span v-if="preview.points.center">中心点 {{ preview.points.center }} </span>
          <span v-if="preview.points.pseudo_center">伪中心点 {{ preview.points.pseudo_center }}</span>
        </p>
        <p v-if="family === 'central_composite'">
          因子点 {{ preview.points.factorial ?? 0 }} · 轴点 {{ preview.points.axial ?? 0 }} · 中心点 {{ preview.points.center ?? 0 }}
        </p>
        <p v-if="family === 'box_behnken'">
          边点 {{ preview.points.edge ?? 0 }} · 中心点 {{ preview.points.center ?? 0 }}
        </p>
        <p v-if="preview.alpha !== null && preview.alpha > 1" role="status">轴点超出低高水平</p>
        <template v-if="preview.resolution">
          <p>分辨度 {{ preview.resolution }} · 定义字 {{ preview.relations?.join('；') }}</p>
          <p v-if="preview.aliases?.length">别名组 {{ preview.aliases.join('；') }}</p>
        </template>
        <p v-if="preview.confounded_effects?.length">与区组混杂 {{ preview.confounded_effects.join('、') }}</p>
        <p v-if="preview.whole_plots !== undefined">
          整区 {{ preview.whole_plots }} · 每整区 {{ preview.subplots }} 子区 · 整区误差 df {{ preview.whole_df }} · 子区误差 df {{ preview.subplot_df }}
        </p>
        <p v-for="entry in preview.axial" :key="entry.factor">{{ entry.factor }} {{ entry.levels.join(' / ') }} {{ entry.unit }}</p>
        <table>
          <caption>运行预览（前 {{ preview.sample.length }} 行）</caption>
          <thead><tr><th v-for="column in preview.columns" :key="column">{{ column }}</th></tr></thead>
          <tbody><tr v-for="(row, index) in preview.sample" :key="index">
            <td v-for="(cell, position) in row" :key="position">{{ cell }}</td>
          </tr></tbody>
        </table>
      </div>
      <label v-if="['general', 'pb', 'full', 'fractional'].includes(family)" class="checkbox">
        <input v-model="blocked" type="checkbox" :disabled="family === 'full' && !!confounded.trim()"> 每个完整重复作为一个区组
      </label>
      <div class="dialog-actions">
        <button type="button" :disabled="previewBusy" @click="dialog?.close()">取消</button>
        <button type="button" :disabled="previewBusy" @click="previewDesign">{{ previewBusy ? '正在预览…' : '预览' }}</button>
        <button class="primary" :disabled="previewBusy">创建</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.design-dialog { width: min(960px, 94vw); }
.factor-row { padding-top: 8px; border-top: 1px solid var(--ui-border); }
.factor-row:first-of-type { border-top: 0; padding-top: 0; }
.bbd-group { min-width: 0; display: grid; gap: var(--ui-row-gap); }
.bbd-group h3, .bbd-preview-title { margin: 4px 0 0; font-size: 13px; }
.bbd-table-scroll { overflow: auto; }
.bbd-factors { width: 100%; min-width: 575px; table-layout: fixed; border-collapse: collapse; }
.bbd-factors th, .bbd-factors td { text-align: start; padding: 3px 5px; border-bottom: 1px solid var(--ui-border); }
.bbd-factors th { font-weight: 600; }
.bbd-factors th:first-child { width: 7%; }
.bbd-factors th:nth-child(2) { width: 23%; }
.bbd-factors th:nth-child(3), .bbd-factors th:last-child { width: 14%; }
.bbd-factors input, .bbd-factors select { min-width: 0; }
.bbd-options { display: block; }
.bbd-options summary { display: list-item; list-style: revert; width: fit-content; cursor: pointer; font-weight: 600; }
.bbd-options summary::-webkit-details-marker { display: revert; }
.bbd-options[open] .paired-fields { margin-top: var(--ui-row-gap); }
.bbd-preview-hint { margin: 0; color: var(--ui-text-muted); }
</style>
