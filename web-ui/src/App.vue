<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import DataGrid from './DataGrid.vue'
import ScatterPlot from './ScatterPlot.vue'
import { desktop, type Analysis, type Block, type ChartData, type Column,
  type CsvOptions, type Dataset, type Method } from './bridge'

const datasets = ref<Dataset[]>([])
const selected = ref<Dataset>()
const columns = ref<Column[]>([])
const revision = ref(0)
const busy = ref('')
const error = ref('')
const connected = ref(false)
const panel = ref<'data' | 'result'>('data')
const method = ref<Method | 'scatter'>('describe')
const x = ref(0)
const y = ref(1)
const target = ref(0)
const alpha = ref(.05)
const dialog = ref<HTMLDialogElement>()
const report = shallowRef<Analysis>()
const scatter = shallowRef<ChartData>()
const resultTitle = ref('')
const resultSource = ref('')
const reportRequest = shallowRef<{ name: string; method: Method; columns: number[]; target: number; alpha: number }>()
const settings = ref<HTMLDialogElement>()
const pi = ref<HTMLDialogElement>()
const csv = ref<HTMLDialogElement>()
const csvOptions = ref<CsvOptions>({ delimiter: ',', encoding: 'utf-8-sig', header: true })
const configPath = ref('')
const tags = ref('')
const start = ref('*-1h')
const end = ref('*')
const interval = ref('1m')
const title = computed(() => selected.value?.name ?? '工作区')
const hasResults = computed(() => Boolean(report.value || scatter.value))
const twoColumns = computed(() => method.value === 'linear_fit' || method.value === 'scatter')
const methods = [
  ['describe', '描述性统计'], ['t_test', '单样本 t 检验'],
  ['linear_fit', '一元线性回归'], ['scatter', '散点图'],
] as const

async function action(label: string, fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = label
  error.value = ''
  try {
    await fn()
  } catch (reason) {
    error.value = (reason as Error).message || String(reason)
  } finally {
    busy.value = ''
  }
}

async function select(item: Dataset | undefined) {
  columns.value = item ? await (await desktop()).schema(item.name) : []
  selected.value = item
  revision.value++
  panel.value = 'data'
}

async function replace(items: Dataset[], last = false) {
  datasets.value = items
  await select(last ? items.at(-1) : items[0])
}

function importData() {
  void action('正在检查数据文件…', async () => {
    const api = await desktop()
    const choice = await api.choose_import()
    if (!choice) return
    if (choice.csv) {
      csvOptions.value = choice.csv
      csv.value?.showModal()
      return
    }
    await replace(await api.import_file(null), true)
  })
}

function finishCsv() {
  if (csvOptions.value.header === null) return
  csv.value?.close()
  void action('正在导入数据…', async () => {
    await replace(await (await desktop()).import_file(csvOptions.value), true)
  })
}

function openProject() {
  void action('正在打开工程…', async () => {
    const items = await (await desktop()).open_project()
    if (items) {
      await replace(items)
      report.value = scatter.value = reportRequest.value = undefined
    }
  })
}

function saveProject() {
  void action('正在保存工程…', async () => { await (await desktop()).save_project() })
}

function openAnalysis(which: Method | 'scatter') {
  if (!columns.value.length) return
  method.value = which
  x.value = 0
  y.value = Math.min(1, columns.value.length - 1)
  dialog.value?.showModal()
}

function runAnalysis() {
  const name = selected.value!.name
  const choice = method.value
  const indices = twoColumns.value ? [x.value, y.value] : [x.value]
  dialog.value?.close()
  void action('正在计算…', async () => {
    const api = await desktop()
    if (choice === 'scatter') {
      scatter.value = await api.scatter(name, x.value, y.value)
      report.value = reportRequest.value = undefined
    } else {
      report.value = await api.analyze(name, choice, indices, target.value, alpha.value)
      scatter.value = undefined
      reportRequest.value = { name, method: choice, columns: indices, target: target.value, alpha: alpha.value }
    }
    resultTitle.value = methods.find(([id]) => id === choice)![1]
    resultSource.value = name
    panel.value = 'result'
  })
}

function exportReport() {
  const request = reportRequest.value
  if (!request) return
  void action('正在导出报告…', async () => {
    await (await desktop()).export_report(request.name, request.method, request.columns, request.target, request.alpha)
  })
}

function openSettings() {
  void action('正在读取设置…', async () => {
    configPath.value = await (await desktop()).pi_config()
    settings.value?.showModal()
  })
}

function choosePiConfig() {
  void action('正在选择 PI 配置…', async () => {
    const path = await (await desktop()).choose_pi_config()
    if (path !== null) configPath.value = path
  })
}

function importPi() {
  pi.value?.close()
  void action('正在读取 PI 数据…', async () => {
    const list = tags.value.split(/[\n,]/).map(tag => tag.trim()).filter(Boolean)
    await replace(await (await desktop()).import_pi(list, start.value, end.value, interval.value), true)
  })
}

function closeMenu(event: Event) {
  const button = event.currentTarget as HTMLButtonElement
  button.closest('details')?.removeAttribute('open')
}

function exportData(format: string) {
  const name = selected.value?.name
  if (!name) return
  void action('正在导出工作表…', async () => { await (await desktop()).export_dataset(name, format) })
}

function lines(block: Block) {
  return block.kind === 'text' ? block.text.trim() : ''
}

onMounted(async () => {
  await desktop()
  connected.value = true
})
</script>

<template>
  <header class="menubar">
    <div class="brand"><span aria-hidden="true"></span>MiniJMP</div>
    <nav aria-label="应用菜单">
      <details>
        <summary>文件</summary>
        <div class="menu">
          <button :disabled="!!busy || !connected" @click="closeMenu($event); openProject()">打开工程…</button>
          <button :disabled="!!busy || !datasets.length" @click="closeMenu($event); saveProject()">保存工程…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); importData()">导入数据…</button>
          <button :disabled="!!busy || !connected" @click="closeMenu($event); pi?.showModal()">导入 PI 数据…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); exportData('csv')">导出 CSV…</button>
          <button :disabled="!!busy || !selected" @click="closeMenu($event); exportData('xlsx')">导出 Excel…</button>
        </div>
      </details>
      <details>
        <summary>分析</summary>
        <div class="menu">
          <button v-for="[id, label] in methods.slice(0, 3)" :key="id" :disabled="!!busy || !columns.length"
                  @click="closeMenu($event); openAnalysis(id)">{{ label }}…</button>
        </div>
      </details>
      <details>
        <summary>图形</summary>
        <div class="menu">
          <button :disabled="!!busy || columns.length < 2" @click="closeMenu($event); openAnalysis('scatter')">散点图…</button>
        </div>
      </details>
      <button class="menu-button" :disabled="!!busy || !connected" @click="openSettings">设置</button>
    </nav>
  </header>

  <div class="toolbar" aria-label="工作区工具栏">
    <button class="primary" :disabled="!!busy || !connected" @click="importData">导入数据</button>
    <button :disabled="!!busy || !connected" @click="openProject">打开工程</button>
    <button :disabled="!!busy || !datasets.length" @click="saveProject">保存工程</button>
    <span class="separator" aria-hidden="true"></span>
    <button :disabled="!!busy || !columns.length" @click="openAnalysis('describe')">描述性统计</button>
    <button :disabled="!!busy || columns.length < 2" @click="openAnalysis('scatter')">散点图</button>
  </div>

  <div class="workspace">
    <aside aria-label="工作表列表">
      <h2>工作表 <span>{{ datasets.length }}</span></h2>
      <button v-for="item in datasets" :key="item.name" class="sheet"
              :aria-current="selected?.name === item.name ? 'true' : undefined"
              :title="item.name" :disabled="!!busy"
              @click="action('正在切换工作表…', () => select(item))">
        <span class="sheet-mark" aria-hidden="true"></span>{{ item.name }}
      </button>
    </aside>

    <main>
      <div class="pane-header">
        <h1 :title="title">{{ title }}</h1>
        <div v-if="selected" class="pane-tabs" aria-label="工作区视图">
          <button :aria-pressed="panel === 'data'" @click="panel = 'data'">数据</button>
          <button :aria-pressed="panel === 'result'" :disabled="!hasResults" @click="panel = 'result'">结果</button>
        </div>
      </div>
      <div v-if="!selected" class="empty">
        <span class="empty-grid" aria-hidden="true"></span>
        <p>暂无工作表</p>
        <button class="primary" :disabled="!!busy || !connected" @click="importData">导入数据</button>
      </div>
      <DataGrid v-else-if="panel === 'data'" :key="revision" :dataset="selected" :columns="columns" @error="error = $event" />
      <section v-else class="results" aria-label="分析结果">
        <div class="result-heading">
          <div><h2>{{ resultTitle }}</h2><p>{{ resultSource }}</p></div>
          <button v-if="reportRequest" :disabled="!!busy" @click="exportReport">导出报告</button>
        </div>
        <ScatterPlot v-if="scatter" :data="scatter" />
        <template v-else-if="report">
          <template v-for="(block, idx) in report.report" :key="idx">
            <p v-if="block.kind === 'text' && lines(block)">{{ lines(block) }}</p>
            <div v-else-if="block.kind === 'table'" class="report-table">
              <table>
                <caption>{{ block.title }}</caption>
                <thead><tr><th v-for="(label, i) in block.headers" :key="i">{{ label }}</th></tr></thead>
                <tbody><tr v-for="(row, r) in block.display" :key="r">
                  <td v-for="(value, c) in row" :key="c">{{ value }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
        </template>
      </section>
    </main>
  </div>
  <footer>
    <span role="status">{{ busy || (connected ? '就绪' : '正在启动…') }}</span>
    <span v-if="error" class="error" role="alert">{{ error }}</span>
    <span v-if="selected" class="shape">{{ selected.rows.toLocaleString() }} 行 · {{ selected.columns.toLocaleString() }} 列</span>
  </footer>

  <dialog ref="dialog">
    <form @submit.prevent="runAnalysis">
      <h2>{{ methods.find(([id]) => id === method)?.[1] }}</h2>
      <label>{{ twoColumns ? 'X 列' : '数据列' }}
        <select v-model="x" required>
          <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
        </select>
      </label>
      <label v-if="twoColumns">Y 列
        <select v-model="y" required>
          <option v-for="(column, i) in columns" :key="i" :value="i">{{ column.name }}</option>
        </select>
      </label>
      <template v-if="method === 't_test'">
        <label>假设均值<input v-model.number="target" required type="number" step="any"></label>
        <label>显著性水平 α<input v-model.number="alpha" required type="number" step="any" min="0" max="1"></label>
      </template>
      <div class="dialog-actions">
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="twoColumns && x === y">运行</button>
      </div>
    </form>
  </dialog>

  <dialog ref="csv">
    <form @submit.prevent="finishCsv">
      <h2>CSV 导入</h2>
      <label>编码<select v-model="csvOptions.encoding">
        <option>utf-8-sig</option><option>utf-16</option><option>gb18030</option><option>cp1252</option>
      </select></label>
      <label>分隔符<select v-model="csvOptions.delimiter">
        <option value=",">逗号</option><option value=";">分号</option>
        <option :value="'\t'">制表符</option><option value="|">竖线</option>
      </select></label>
      <label>首行<select v-model="csvOptions.header">
        <option :value="null" disabled>请选择</option>
        <option :value="true">用作表头</option><option :value="false">用作数据</option>
      </select></label>
      <div class="dialog-actions">
        <button type="button" @click="csv?.close()">取消</button>
        <button class="primary" :disabled="csvOptions.header === null">导入</button>
      </div>
    </form>
  </dialog>

  <dialog ref="settings">
    <form @submit.prevent="settings?.close()">
      <h2>设置</h2>
      <label>PIReader 配置<input :value="configPath" readonly placeholder="默认路径"></label>
      <button type="button" :disabled="!!busy" @click="choosePiConfig">选择配置文件…</button>
      <div class="dialog-actions"><button class="primary">关闭</button></div>
    </form>
  </dialog>

  <dialog ref="pi">
    <form @submit.prevent="importPi">
      <h2>导入 PI 数据</h2>
      <label>标签，每行一个<textarea v-model="tags" required rows="4"></textarea></label>
      <label>开始时间<input v-model="start" required></label>
      <label>结束时间<input v-model="end" required></label>
      <label>采样间隔<input v-model="interval" required></label>
      <div class="dialog-actions">
        <button type="button" @click="pi?.close()">取消</button>
        <button class="primary">导入</button>
      </div>
    </form>
  </dialog>
</template>
