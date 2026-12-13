<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { desktop, type DistributionOptions } from './bridge'

const props = defineProps<{
  method: string; initial: DistributionOptions; request: () => Record<string, unknown>
  saved?: boolean; canFit?: boolean; disabled?: boolean; error?: string
}>()
const emit = defineEmits<{ apply: [options: DistributionOptions]; close: [] }>()
const launcher = ref<HTMLButtonElement>()
const dialog = ref<HTMLDialogElement>()
const draft = ref<DistributionOptions>({})
const matrix = computed(() => props.method.endsWith('scatter_matrix'))
const counted = computed(() => props.method.startsWith('count_'))
const bars = computed(() => counted.value || ['bar', 'builder_bar', 'builder_barh'].includes(props.method))
const histogram = computed(() => props.method.startsWith('histogram') || props.method === 'builder_hist')
const grouped = computed(() => ['histogram_wide', 'histogram_grouped'].includes(props.method))
const builder = computed(() => props.method.startsWith('builder_'))
const fit = computed(() => props.method === 'histogram' || (props.method === 'builder_hist' && props.canFit))
const density = computed({
  get: () => draft.value.kde_only ? 'only' : draft.value.kde ? 'overlay' : 'off',
  set: (v: string) => { draft.value.kde = v === 'overlay'; draft.value.kde_only = v === 'only' },
})
const pending = ref(false)
const png = ref('')
const message = ref('')
const extras = computed(() => (bars.value && !!props.initial.order && props.initial.order !== 'original') ||
  ['goal', 'spec_lower', 'spec_upper', 'show_n', 'show_mean', 'show_r', 'show_value', 'show_percent', 'stacked']
  .some(k => props.initial[k] != null && props.initial[k] !== false))
let request: Record<string, unknown>
let generation = 0
let timer: ReturnType<typeof setTimeout>
function clear() {
  generation++
  clearTimeout(timer)
}
function changeNumber(key: string, event: Event) {
  const field = event.target as HTMLInputElement
  draft.value[key] = field.value === '' ? null : field.valueAsNumber
}
function schedule(delay = 180) {
  clear()
  const id = generation
  message.value = ''
  pending.value = true
  timer = setTimeout(async () => {
    try {
      if (!dialog.value?.querySelector('form')?.checkValidity()) throw new Error('请检查输入的数值和范围。')
      const api = await desktop()
      if (id !== generation) return
      const image = await api.preview_distribution(request, { ...draft.value })
      if (id === generation) png.value = image
    } catch (e) {
      if (id === generation) {
        png.value = ''
        message.value = (e as Error).message ?? String(e)
      }
    } finally {
      if (id === generation) pending.value = false
    }
  }, delay)
}
watch(draft, () => { if (dialog.value?.open) schedule() }, { deep: true, flush: 'sync' })
async function open() {
  request = props.request()
  draft.value = { ...props.initial }
  png.value = ''
  await nextTick()
  dialog.value?.showModal()
  schedule(0)
}
onMounted(() => { if (props.saved) void open() })
onBeforeUnmount(clear)
function cancel() {
  if (props.disabled) return
  clear()
  dialog.value?.close()
  launcher.value?.focus()
  emit('close')
}
function apply() {
  if (props.disabled || pending.value || message.value || !png.value) return
  emit('apply', { ...draft.value })
  if (!props.saved) cancel()
}
</script>

<template>
  <button v-if="!saved" ref="launcher" type="button" class="open-distribution" :disabled="disabled" @click="open">图形参数与预览…{{ extras ? '（已设）' : '' }}</button>
  <Teleport to="body">
    <dialog ref="dialog" class="distribution-options" aria-labelledby="distribution-title" @cancel.prevent="cancel">
      <form @submit.prevent="apply">
        <h2 id="distribution-title">{{ saved ? '图形选项' : '图形参数与预览' }} · {{ matrix ? '散点矩阵' : counted ? '计数图' : bars ? '柱形 / 条形图' : histogram ? '直方图' : '箱线图' }}</h2>
        <div class="dist-body">
          <div class="dist-controls">
            <template v-if="matrix">
              <h3>单元格标注</h3>
              <div class="dist-pair">
                <label class="checkbox"><input v-model="draft.show_r" type="checkbox">Pearson r</label>
                <label class="checkbox"><input v-model="draft.show_n" type="checkbox">有效样本数 n</label>
              </div>
              <p>{{ builder ? '逐对剔除缺失值，每格使用该对变量的有效行。' : '仅使用所有所选列均有效的完整行。' }}常量列或有效点不足 2 个时，相关系数不适用。</p>
              <p>生成后，点击非对角格可用相同样本新建散点图。</p>
            </template>
            <template v-else-if="bars">
              <h3>分类与排列</h3>
              <div class="dist-pair">
                <label>排序<select v-model="draft.order">
                  <option value="original">原顺序</option>
                  <option value="category_asc">分类升序</option><option value="category_desc">分类降序</option>
                  <option value="value_asc">数值升序</option><option value="value_desc">数值降序</option>
                </select></label>
                <label v-if="counted">计数尺度<select v-model="draft.stat">
                  <option value="count">频数</option><option value="probability">概率</option>
                  <option value="proportion">比例</option><option value="percent">百分比</option>
                </select></label>
                <label class="checkbox"><input v-model="draft.stacked" type="checkbox">堆叠系列</label>
                <label v-if="method === 'bar'" class="checkbox"><input v-model="draft.horizontal" type="checkbox">水平条形</label>
              </div>
              <p>按数值排序时，比较每类的系列合计；并列保持原顺序。正负值分别堆叠。</p>
              <h3>数据标签</h3>
              <div class="dist-pair">
                <label class="checkbox"><input v-model="draft.show_value" type="checkbox">数值标签</label>
                <label class="checkbox"><input v-model="draft.show_percent" type="checkbox">百分比标签</label>
              </div>
              <p v-if="counted">以全部有效观测为分母。按百分比显示时相同标签只标一次。</p>
              <p v-else>占比以全部有效柱值之和为分母，仅适用于非负且总和大于 0 的数据。按组均值作图时表示均值占比，不是样本占比。</p>
            </template>
            <template v-else-if="histogram">
              <h3>分箱与尺度</h3>
              <div class="dist-pair">
                <label>组数<input type="number" step="1" min="1" :max="builder ? 200 : 10000" :required="builder"
                  :value="draft.bins ?? ''" placeholder="自动" @input="changeNumber('bins', $event)"></label>
                <label>组距<input type="number" step="any" :value="draft.binwidth ?? ''" placeholder="优先使用"
                  @input="changeNumber('binwidth', $event)"></label>
              </div>
              <div class="dist-pair">
                <label>尺度<select v-model="draft.stat">
                  <option value="count">频数</option><option value="frequency">频数 / 组距</option>
                  <option value="proportion">比例</option><option value="percent">百分比</option>
                  <option value="density">密度</option>
                </select></label>
                <label v-if="fit">拟合分布<select v-model="draft.distribution">
                  <option value="无">无</option><option value="Normal">正态</option><option value="Student's t">Student t</option>
                  <option>Gamma</option><option value="Lognormal">对数正态</option>
                  <option value="Exponential">指数</option><option>Weibull</option>
                </select></label>
                <label v-if="grouped">核密度<select v-model="density">
                  <option value="off">关闭</option><option value="overlay">叠加</option><option value="only">仅曲线</option>
                </select></label>
              </div>
              <div v-if="grouped" class="dist-pair">
                <label>多组显示<select v-model="draft.multiple">
                  <option value="layer">叠加</option><option value="stack">堆叠</option>
                  <option value="dodge">并列</option><option value="fill">填充</option>
                </select></label>
                <label>图形样式<select v-model="draft.element">
                  <option value="bars">柱形</option><option value="step">阶梯</option><option value="poly">折线</option>
                </select></label>
              </div>
              <p>组距优先于组数，末箱含右端点。<template v-if="fit">拟合使用有效样本，曲线与柱高同尺度。</template></p>
              <p v-if="!fit">各组共用组界。<template v-if="grouped && draft.stat === 'frequency'">沿用分组权重：频数 ÷ 组距 × 组样本数 / 总样本数。</template>
                <template v-if="draft.multiple === 'fill'">按箱显示组间构成，非空箱合计 1。</template>
                <template v-else-if="['proportion', 'percent', 'density'].includes(String(draft.stat))">以全部有效观测为分母。</template></p>
            </template>
            <template v-else>
              <h3>箱须与样本</h3>
              <label>须长<input type="text" v-model="draft.whiskers" required placeholder="如 1.5 或 5,95"></label>
              <p>输入 IQR 倍数（如 1.5），或上下百分位（如 5,95）。</p>
              <div class="dist-pair">
                <label class="checkbox"><input v-model="draft.swarm" type="checkbox" :disabled="!!draft.swarm_only">叠加蜂群散点</label>
                <label class="checkbox"><input v-model="draft.swarm_only" type="checkbox">仅显示蜂群</label>
                <label class="checkbox"><input v-model="draft.show_n" type="checkbox">各组有效 n</label>
                <label class="checkbox"><input v-model="draft.show_mean" type="checkbox">均值标记 ◇</label>
              </div>
              <label class="checkbox"><input type="checkbox" v-model="draft.hide_outliers">隐藏须外异常点</label>
              <p>隐藏仅影响显示。样本量、均值和箱须仍使用完整有效样本。</p>
            </template>
            <template v-if="!bars && !matrix">
            <h3>规格参考</h3>
            <div class="dist-pair">
              <label>规格下限<input type="number" step="any" :value="draft.spec_lower ?? ''" @input="changeNumber('spec_lower', $event)"></label>
              <label>规格上限<input type="number" step="any" :value="draft.spec_upper ?? ''" @input="changeNumber('spec_upper', $event)"></label>
              <label v-if="histogram">目标值<input type="number" step="any" :value="draft.goal ?? ''" @input="changeNumber('goal', $event)"></label>
            </div>
            <p>留空关闭。规格线不是控制限，不计算过程能力。</p>
            </template>
            <p v-if="saved">使用生成时的数据；应用后同步更新图形和报告。</p>
            <div v-if="message || error" role="alert">{{ message || error }}</div>
          </div>
          <div class="dist-preview" :aria-busy="pending">
            <img v-if="png" :src="'data:image/png;base64,' + png" alt="图形预览">
          </div>
        </div>
        <footer class="dialog-actions">
          <span role="status">{{ pending ? '预览中…' : '' }}</span>
          <button type="submit" class="primary" :disabled="disabled || pending || !!message || !png">{{ saved ? '应用到图形' : '确定' }}</button>
          <button type="button" :disabled="disabled" @click="cancel">取消</button>
        </footer>
      </form>
    </dialog>
  </Teleport>
</template>

<style scoped>
.open-distribution { align-self: start; justify-self: start; }
.distribution-options { width: min(1060px, 95vw); overflow: hidden; }
.distribution-options form { max-height: 89dvh; display: grid; grid-template-rows: auto minmax(0, 1fr) auto; }
.distribution-options h2, .distribution-options .dialog-actions { position: static; }
.dist-body { display: grid; grid-template-columns: minmax(0, 366px) minmax(0, 1fr); gap: var(--ui-col-gap);
  overflow: auto; min-height: 0; padding: 3px; }
.dist-controls { --ui-field-label: 74px; display: flex; flex-direction: column; gap: var(--ui-row-gap); min-width: 0; }
.dist-pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--ui-row-gap) var(--ui-col-gap); }
.dist-controls h3 { margin: 0; font-size: 13px; }
.dist-controls h3:not(:first-child) { border-top: 1px solid var(--ui-border); padding-top: 10px; }
.dist-controls :is(input[type=number], input[type=text], select) { width: 100%; min-width: 0; }
.dist-pair .checkbox { align-self: end; min-height: 28px; }
.dist-controls p { margin: 0; color: var(--ui-text-muted); }
.dist-controls [role=alert] { color: var(--ui-danger); overflow-wrap: anywhere; }
.dist-preview { align-self: start; min-height: min(320px, 40vh); border: 1px solid var(--ui-border); background: var(--ui-surface-alt); }
.dist-preview img { display: block; width: 100%; }
.dist-preview:has(img) { min-height: 0; }
.dist-preview[aria-busy=true] img { opacity: .5; }
.dialog-actions span { margin-right: auto; align-self: center; color: var(--ui-text-muted); }
@media (max-height: 360px) {
  .distribution-options h2 { padding: 6px 0 0; }
  .distribution-options .dialog-actions { padding-block: 6px; }
}
@media (max-width: 800px) {
  .dist-body { grid-template-columns: minmax(0, 1fr); }
  .dist-controls { max-width: 366px; }
}
@media (max-width: 400px) {
  .dist-pair { grid-template-columns: minmax(0, 1fr); }
  .dist-pair label:not(.checkbox) { max-width: 200px; }
  .dialog-actions span { font-size: 12px; }
}
</style>
