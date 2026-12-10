<script setup lang="ts">
import { reactive, ref } from 'vue'
import { desktop, type Column, type ConversionAction, type ConversionOptions, type Dataset, type NewSheet } from './bridge'
import Phase3VariablePicker from './Phase3VariablePicker.vue'
import type { VariableRoleSpec } from './phase3VariableRoles'

const props = defineProps<{ active: Dataset; columns: Column[] }>()
const emit = defineEmits<{ created: [result: NewSheet] }>()
const dialog = ref<HTMLDialogElement>()
const action = ref<ConversionAction>('numeric')
const numericColumns = ref<number[]>([])
const source = ref(0)
const secondSource = ref(1)
const titles = { numeric: '转换为数值', categorical: '创建分类变量',
  string: '字符串处理', datetime: '日期和时间转换' }
const stringOperations = { split: '拆分', strip: '去除首尾空白', lstrip: '去除开头字符',
  lower: '小写', upper: '大写', title: '词首大写', swapcase: '反转大小写', len: '字符数',
  slice: '截取', replace: '正则替换', concat: '拼接' }
const components = { day: '日', month: '月', hour: '小时', minute: '分钟', second: '秒',
  year: '年', dayofyear: '年内日序', weekofyear: 'ISO 周数', quarter: '季度' }
const working = ref(false)
const error = ref('')
const defaults = (mode: string): ConversionOptions => ({
  mode, currency: true, remove_text: true, fill_empty: false, output_name: '', prefix: '', bins: '', labels: '',
  separator: ',', start: 0, end: 1, pattern: '', replacement: '', inplace: false,
  date_format: 'infer', component: 'day', force: false,
})
const options = reactive(defaults('float'))
const numericRoles: VariableRoleSpec[] = [{ id: 'columns', label: '转换列', multiple: true, required: true }]
const partsRoles: VariableRoleSpec[] = [{ id: 'columns', label: '部件列', multiple: true, required: true, hint: '列名使用 year、month、day 等。' }]
function assignNumeric(_role: string, indices: number[]) { numericColumns.value = indices }

function show(kind: ConversionAction, selection?: { column: number; width: number }) {
  action.value = kind
  source.value = selection?.column ?? 0
  numericColumns.value = selection ? Array.from({ length: selection.width }, (_, index) => source.value + index)
    : kind === 'numeric' ? props.columns.map((_, index) => index) : []
  secondSource.value = source.value === 0 ? 1 : 0
  const modes = { numeric: 'float', categorical: 'category', string: 'strip', datetime: 'parse' }
  Object.assign(options, defaults(modes[kind]), { inplace: kind === 'string' })
  error.value = ''
  dialog.value?.showModal()
}

async function apply() {
  working.value = true
  error.value = ''
  try {
    let ids = [source.value]
    if (action.value === 'numeric' || (action.value === 'datetime' && options.mode === 'parts')) {
      ids = numericColumns.value
    } else if (action.value === 'string' && options.mode === 'concat') {
      ids.push(secondSource.value)
    }
    if (action.value === 'numeric' && !ids.length) throw new Error('请选择要转换的列。')
    const result = await (await desktop()).convert_worksheet_columns(props.active.name, action.value, ids, {
      ...options, ...(action.value === 'numeric' ? { reject_invalid_numeric: true } : {}),
      inplace: options.mode !== 'parts' && options.inplace,
    })
    dialog.value?.close()
    emit('created', result)
  } catch (reason) {
    error.value = (reason as Error).message
  } finally {
    working.value = false
  }
}
defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="worksheet-tools" aria-labelledby="column-conversion-title"
          @cancel="working && $event.preventDefault()">
    <form @submit.prevent="apply">
      <h2 id="column-conversion-title">{{ titles[action] }}</h2>
      <template v-if="action === 'numeric'">
        <Phase3VariablePicker compact :columns="columns" :sheet-name="active.name" :roles="numericRoles"
                              :selections="{ columns: numericColumns }" :disabled="working" @assign="assignNumeric" />
        <label>转换类型
          <select v-model="options.mode"><option value="float">浮点数</option><option value="int">整数</option></select>
        </label>
        <label class="checkbox"><input v-model="options.currency" type="checkbox">处理货币格式</label>
        <label class="checkbox"><input v-model="options.remove_text" type="checkbox">移除非数值文本</label>
        <label class="checkbox"><input v-model="options.fill_empty" type="checkbox">空值填零</label>
        <p class="conversion-note">仅转换所选列。如有非空值无法转换，本次不修改任何列。</p>
      </template>
      <template v-else-if="action === 'categorical'">
        <label>来源列
          <select v-model="source">
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
        <label>输出方式
          <select v-model="options.mode">
            <option value="category">分类变量</option><option value="codes">整数编码</option>
            <option value="dummies">指示列</option><option value="bins">数值分箱</option>
          </select>
        </label>
        <label v-if="options.mode !== 'dummies'">输出列名<input v-model.trim="options.output_name"></label>
        <label v-else>指示列前缀<input v-model.trim="options.prefix"></label>
        <template v-if="options.mode === 'bins'">
          <label>分箱数或逗号分隔的边界<input v-model.trim="options.bins" required></label>
          <label>边界区间名称（逗号分隔）<input v-model.trim="options.labels"></label>
        </template>
      </template>
      <template v-else>
        <label>操作
          <select v-model="options.mode">
            <template v-if="action === 'string'">
              <option v-for="(label, mode) in stringOperations" :key="mode" :value="mode"
                      :disabled="mode === 'concat' && columns.length < 2">{{ label }}</option>
            </template>
            <template v-else>
              <option value="parse">解析日期时间</option>
              <option value="parts" :disabled="columns.length < 3">组装年、月、日部件</option>
              <option value="extract">提取日期部件</option>
            </template>
          </select>
        </label>
        <Phase3VariablePicker v-if="action === 'datetime' && options.mode === 'parts'" compact :columns="columns"
                              :sheet-name="active.name" :roles="partsRoles" :selections="{ columns: numericColumns }"
                              :disabled="working" @assign="assignNumeric" />
        <label v-else>来源列
          <select v-model="source">
            <option v-for="(column, index) in columns" :key="index" :value="index">{{ column.name }}</option>
          </select>
        </label>
        <template v-if="action === 'string'">
          <label v-if="options.mode === 'concat'">拼接列
            <select v-model="secondSource">
              <option v-for="(column, index) in columns" :key="index" :value="index"
                      :disabled="index === source">{{ column.name }}</option>
            </select>
          </label>
          <label v-if="['split', 'concat'].includes(options.mode)">分隔符
            <input v-model="options.separator" :required="options.mode === 'split'">
          </label>
          <template v-if="options.mode === 'slice'">
            <label>起始位置<input v-model.number="options.start" type="number" required></label>
            <label>结束位置（不含）<input v-model.number="options.end" type="number" required></label>
          </template>
          <label v-if="options.mode === 'replace' || options.mode === 'lstrip'">
            {{ options.mode === 'replace' ? '正则表达式' : '要移除的字符' }}
            <input v-model="options.pattern" :required="options.mode === 'replace'">
          </label>
          <label v-if="options.mode === 'replace'">替换为<input v-model="options.replacement"></label>
        </template>
        <template v-else>
          <template v-if="options.mode === 'parse'">
          <label class="date-format-input">日期格式
            <input v-model.trim="options.date_format" list="date-conversion-formats" aria-describedby="date-conversion-format-hint">
            <datalist id="date-conversion-formats">
              <option v-for="format in ['infer', '%d/%m/%Y', '%Y/%m/%d', '%Y/%d/%m',
                                        '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M',
                                        '%d-%m-%Y %H:%M:%S', '%d-%m-%Y %H:%M']" :key="format" :value="format" />
            </datalist>
          </label>
          <p id="date-conversion-format-hint" class="date-format-hint">infer 为自动识别；也可选用或填写格式，例如 %Y-%m-%d。</p>
          </template>
          <label v-if="options.mode === 'extract'">日期部件
            <select v-model="options.component">
              <option v-for="(label, id) in components" :key="id" :value="id">{{ label }}</option>
            </select>
          </label>
          <label v-else class="checkbox"><input v-model="options.force" type="checkbox">无效日期转为缺失</label>
          <label v-if="!options.inplace || options.mode === 'parts'">结果列名<input v-model.trim="options.output_name"></label>
        </template>
        <label v-if="!['split', 'parts'].includes(options.mode)" class="checkbox">
          <input v-model="options.inplace" type="checkbox">覆盖来源列
        </label>
      </template>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" :disabled="working" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="working">{{ working ? '正在转换…' : '确定' }}</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.date-format-hint { margin-inline-start: calc(var(--ui-field-label) + var(--ui-field-gap));
  color: var(--ui-text-muted); white-space: normal; overflow-wrap: anywhere; }
.date-format-input[data-field-stack] + .date-format-hint { margin-inline-start: 0; }
</style>
