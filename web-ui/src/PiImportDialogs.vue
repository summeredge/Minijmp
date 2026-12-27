<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { desktop, type Dataset, type DesktopApi, type PiConfigInfo } from './bridge'

const props = defineProps<{
  busy: boolean
  runAction: (label: string, work: () => Promise<void>, recover?: (reason: Error) => void) => Promise<void>
  acceptDatasets: (items: Dataset[]) => Promise<void>
}>()
const emit = defineEmits<{ notice: [message: string] }>()

const settings = ref<HTMLDialogElement>()
const pi = ref<HTMLDialogElement>()
const configPath = ref('')
const piConfigInfo = shallowRef<PiConfigInfo>()
const piConfigConfirmed = ref(false)
let piConfigEdit = 0
const piConfigEditable = computed(() => piConfigConfirmed.value
  && (piConfigInfo.value?.loaded || piConfigInfo.value?.missing)
  && configPath.value.trim() === piConfigInfo.value.config_path)
const piConfigQueryable = computed(() => piConfigEditable.value && piConfigInfo.value?.exists)
const piServer = ref('')
const piUser = ref('')
const piPassword = ref('')
const piSdk = ref('AF')
const tags = ref('')
const start = ref('*-1d')
const end = ref('*')
const interval = ref('1m')
const customPiInterval = ref('')
const tagMask = ref('')
const foundTags = ref<string[]>([])
const checkedTags = ref<string[]>([])
const tagStatus = ref('')
const piBusy = ref(false)
const piCommitting = ref(false)
let piRequestId = 0
const piImportSession = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
let activePiImportId: string | null = null

function showPiConfig(info: PiConfigInfo, keepDraft = false) {
  const previous = piConfigInfo.value
  const changed = previous?.config_path !== info.config_path
    || previous?.connection_revision !== info.connection_revision
  piConfigInfo.value = info
  configPath.value = info.config_path
  piConfigConfirmed.value = true
  if (!keepDraft || changed) {
    piServer.value = info.server
    piUser.value = info.user
    piPassword.value = ''
    piSdk.value = info.sdk === 'PI' ? 'PI' : 'AF'
  }
  if (changed) {
    foundTags.value = []
    checkedTags.value = []
  }
  tagStatus.value = info.missing ? 'PI 配置文件不存在，请填写连接信息后保存。'
    : !info.loaded ? '无法读取 PI 配置文件，请检查路径后重试。'
    : info.exists ? '已加载 PI 配置。' : '已读取配置文件，请先填写并保存 PI Server。'
}

function openSettings() {
  void props.runAction('正在读取设置…', async () => {
    showPiConfig(await (await desktop()).pi_config_info())
    settings.value?.showModal()
  })
}

function openPi() {
  piRequestId += 1
  piBusy.value = false
  void props.runAction('正在读取 PI 配置…', async () => {
    showPiConfig(await (await desktop()).pi_config_info())
    tagMask.value = ''
    tags.value = ''
    start.value = '*-1d'
    end.value = '*'
    interval.value = '1m'
    customPiInterval.value = ''
    foundTags.value = []
    checkedTags.value = []
    pi.value?.showModal()
  })
}

function choosePiConfig() {
  const edit = piConfigEdit
  void props.runAction('正在选择 PI 配置…', async () => {
    const api = await desktop()
    const path = await api.choose_pi_config()
    if (path !== null && edit === piConfigEdit && (pi.value?.open || settings.value?.open)) {
      await loadPiConfig(api, path)
    }
  })
}

async function loadPiConfig(api: DesktopApi, path: string) {
  const edit = ++piConfigEdit
  configPath.value = path
  piConfigConfirmed.value = false
  tagStatus.value = '正在加载所选 PI 配置…'
  const info = await api.set_pi_config(path)
  if (edit !== piConfigEdit || (!pi.value?.open && !settings.value?.open)) return
  showPiConfig(info, true)
}

function editPiConfig(event: Event) {
  const path = (event.target as HTMLInputElement).value
  if (path !== configPath.value) {
    configPath.value = path
    piConfigConfirmed.value = false
    piConfigEdit++
    tagStatus.value = path.trim() ? '请加载输入的 PI 配置后再操作。' : '请先选择 PI 配置文件。'
  }
}

function applyPiConfig() {
  const path = configPath.value.trim()
  if (!path) {
    tagStatus.value = '请先选择 PI 配置文件。'
    return
  }
  const edit = piConfigEdit
  void props.runAction('正在加载 PI 配置…', async () => {
    const api = await desktop()
    if (edit === piConfigEdit && (pi.value?.open || settings.value?.open)) await loadPiConfig(api, path)
  }, reason => { tagStatus.value = reason.message || String(reason) })
}

function activePiPath(forQuery = false) {
  const ready = forQuery ? piConfigQueryable.value : piConfigEditable.value
  if (ready) return piConfigInfo.value?.config_path
  tagStatus.value = !configPath.value.trim() ? '请先选择 PI 配置文件。'
    : '请先加载有效的 PI 配置文件并保存 PI Server。'
  return undefined
}

function savePiConnection() {
  if (props.busy || piBusy.value) return
  const path = activePiPath()
  if (!path) return
  const edit = piConfigEdit
  const [server, user, password, sdk] = [piServer.value, piUser.value, piPassword.value, piSdk.value]
  void props.runAction('正在保存 PI 配置…', async () => {
    const info = await (await desktop()).save_pi_connection(server, user, password, path, sdk)
    if (edit !== piConfigEdit || (!pi.value?.open && !settings.value?.open)) return
    showPiConfig(info)
    emit('notice', 'PI 配置已保存')
    tagStatus.value = 'PI 配置已保存。'
  }, reason => { tagStatus.value = reason.message || String(reason) })
}

function normalizePiTags(values: string[]) {
  const seen = new Set<string>()
  const normalized: string[] = []
  for (const value of values) {
    const tag = value.trim()
    if (tag && !tag.startsWith('#') && !seen.has(tag.toLowerCase())) {
      normalized.push(tag)
      seen.add(tag.toLowerCase())
    }
  }
  if (!normalized.length) throw new Error('请至少提供一个位号')
  if (normalized.length > 30) throw new Error('位号数量不能超过30个')
  return normalized
}

function estimatePiPoints(list: string[], begin: string, finish: string, rule: string) {
  const match = /^([0-9]{1,12})([smhdw])$/.exec(rule)
  const units: Record<string, number> = { s: 1, m: 60, h: 3600, d: 86400, w: 604800 }
  const seconds = match ? Number(match[1]) * units[match[2]] : 0
  if (seconds <= 0 || seconds > 922337203685) {
    throw new Error('采样间隔请输入正整数和单位 s、m、h、d 或 w，例如 45s')
  }
  const now = Date.now()
  const timestamp = (value: string) => {
    const relative = /^\*(?:-(\d+)([smhd]))?$/.exec(value)
    if (relative) {
      const unit = { s: 1000, m: 60000, h: 3600000, d: 86400000 }[relative[2] as 's' | 'm' | 'h' | 'd'] ?? 1000
      return now - (relative[1] ? Number(relative[1]) * unit : 0)
    }
    if (value.startsWith('*')) return null
    const parsed = new Date(value).getTime()
    return Number.isFinite(parsed) ? parsed : null
  }
  const first = timestamp(begin)
  const last = timestamp(finish)
  if (first === null || last === null) return null
  if (last <= first) throw new Error('结束时间必须晚于开始时间')
  const step = seconds * 1000
  return (Math.floor((last - first) / step) + 1) * list.length
}

function toggleCheckedTag(tag: string) {
  checkedTags.value = checkedTags.value.includes(tag)
    ? checkedTags.value.filter(item => item !== tag)
    : [...checkedTags.value, tag]
}

function addCheckedTags() {
  try {
    const next = normalizePiTags([...tags.value.split('\n'), ...checkedTags.value])
    tags.value = next.join('\n')
    checkedTags.value = []
    tagStatus.value = '已添加 ' + next.length + ' 个位号。'
  } catch (reason) {
    tagStatus.value = (reason as Error).message
  }
}

function piConnectionDirty() {
  return Boolean(piConfigInfo.value) && (piServer.value !== piConfigInfo.value!.server
    || piUser.value !== piConfigInfo.value!.user || Boolean(piPassword.value)
    || piSdk.value !== (piConfigInfo.value!.sdk === 'PI' ? 'PI' : 'AF'))
}

function searchPiOnEnter(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void searchPi()
}

async function searchPi() {
  if (props.busy || piBusy.value) return
  const path = activePiPath(true)
  if (!path) return
  if (piConnectionDirty()) {
    tagStatus.value = '连接参数有未保存的修改，请先点击「保存配置」。'
    return
  }
  const request = ++piRequestId
  piBusy.value = true
  tagStatus.value = '正在查询…（最多等待 300 秒）'
  try {
    const found = await (await desktop()).search_pi(tagMask.value, path)
    if (request !== piRequestId) return
    foundTags.value = [...found.tags]
    checkedTags.value = []
    tagStatus.value = '找到 ' + found.count + ' 个 Tag。' + (found.message
      || (found.truncated ? '结果已截断，请缩小 Mask。' : ''))
  } catch (reason) {
    if (request !== piRequestId) return
    tagStatus.value = '查询失败：' + ((reason as Error).message || String(reason))
  } finally {
    if (request === piRequestId) piBusy.value = false
  }
}

async function importPi() {
  if (props.busy || piBusy.value) return
  const path = activePiPath(true)
  if (!path) return
  if (piConnectionDirty()) {
    tagStatus.value = '连接参数有未保存的修改，请先点击「保存配置」。'
    return
  }
  const request = ++piRequestId
  const requestId = `${piImportSession}-${request}`
  let committed = false
  piBusy.value = true
  try {
    const list = normalizePiTags(tags.value.split(/[\n,]/))
    const rule = interval.value === 'custom' ? customPiInterval.value.trim().toLowerCase() : interval.value
    const size = estimatePiPoints(list, start.value.trim(), end.value.trim(), rule)
    if (size === null || size > 1_000_000) {
      const text = size === null ? '无法估算该 PI 时间表达式的数据量。'
        : '预计约 ' + size.toLocaleString() + ' 个数据点。'
      if (!window.confirm(text + '\n大查询可能耗时且占用较多内存，是否继续？')) return
    }
    tags.value = list.join('\n')
    tagStatus.value = '正在查询…（最多等待 300 秒）'
    const api = await desktop()
    if (request !== piRequestId) return
    activePiImportId = requestId
    const ready = await api.read_pi(
      requestId, list, start.value.trim(), end.value.trim(), rule, path)
    if (request !== piRequestId) return
    if (!ready) throw new Error('PI 查询结果已取消。')
    piCommitting.value = true
    tagStatus.value = '正在写入工作区…'
    const items = await api.commit_pi(requestId)
    if (request !== piRequestId) return
    if (!items) throw new Error('PI 导入已取消。')
    committed = true
    activePiImportId = null
    try {
      await props.acceptDatasets(items)
    } finally {
      pi.value?.close()
    }
    emit('notice', 'PI 数据已导入')
    tagStatus.value = ''
  } catch (reason) {
    if (request !== piRequestId) return
    const detail = (reason as Error).message || String(reason)
    if (committed) emit('notice', 'PI 数据已导入，但工作表刷新失败：' + detail)
    else tagStatus.value = '查询失败：' + detail
  } finally {
    if (request === piRequestId) {
      if (activePiImportId === requestId) activePiImportId = null
      piCommitting.value = false
      piBusy.value = false
    }
  }
}

function cancelPi() {
  if (piCommitting.value) return
  const requestId = activePiImportId
  activePiImportId = null
  piRequestId += 1
  piBusy.value = false
  if (requestId) void desktop().then(api => api.cancel_pi(requestId))
  pi.value?.close()
}

defineExpose({ openPi, openSettings })
</script>

<template>
  <dialog ref="settings" aria-labelledby="settings-dialog-title">
    <form @submit.prevent="savePiConnection">
      <h2 id="settings-dialog-title">首选项</h2>
      <slot />
      <h3 class="analysis-section">PI 连接</h3>
      <label class="wide">PIReader 配置<span class="field-inline">
        <input :value="configPath" :disabled="!!busy" @input="editPiConfig" @change="applyPiConfig" placeholder="PIReader config.txt">
        <button type="button" :disabled="!!busy" @click="choosePiConfig">选择…</button>
      </span></label>
      <div class="paired-fields">
        <label>PI Server<input :value="piConfigEditable ? piServer : ''" @input="piServer = ($event.target as HTMLInputElement).value" :disabled="!!busy || !piConfigEditable" required></label>
        <label>用户<input :value="piConfigEditable ? piUser : ''" @input="piUser = ($event.target as HTMLInputElement).value" :disabled="!!busy || !piConfigEditable"></label>
        <label>密码<input :value="piConfigEditable ? piPassword : ''" @input="piPassword = ($event.target as HTMLInputElement).value" type="password" autocomplete="off" :disabled="!!busy || !piConfigEditable"
          :placeholder="piConfigEditable && piConfigInfo?.password_set ? '已保存，留空保持不变' : '未设置'"></label>
        <label>取数引擎<select v-model="piSdk" :disabled="!!busy || !piConfigEditable">
          <option value="AF">AF SDK（默认，失败回退 PI SDK）</option>
          <option value="PI">PI SDK</option>
        </select></label>
      </div>
      <p v-if="tagStatus" role="status">{{ tagStatus }}</p>
      <div class="dialog-actions">
        <button type="button" @click="settings?.close()">关闭</button>
        <button class="primary" :disabled="!!busy || !piConfigEditable || !piServer.trim()">保存 PI 连接</button>
      </div>
    </form>
  </dialog>

  <dialog ref="pi" class="pi-import" aria-labelledby="pi-dialog-title" @cancel.prevent="cancelPi">
    <form @submit.prevent="importPi">
      <h2 id="pi-dialog-title">导入 PI 数据</h2>
      <div class="pi-config-row">
        <label>config.txt<input :value="configPath" :disabled="!!busy || piBusy"
          @input="editPiConfig" @change="applyPiConfig" placeholder="PIReader config.txt"></label>
        <button type="button" :disabled="!!busy || piBusy" @click="choosePiConfig">浏览…</button>
      </div>
      <div class="pi-connection">
        <label>PI Server<input :value="piConfigEditable ? piServer : ''" @input="piServer = ($event.target as HTMLInputElement).value" :disabled="!!busy || piBusy || !piConfigEditable" required></label>
        <label>用户<input :value="piConfigEditable ? piUser : ''" @input="piUser = ($event.target as HTMLInputElement).value" :disabled="!!busy || piBusy || !piConfigEditable"></label>
        <label>密码<input :value="piConfigEditable ? piPassword : ''" @input="piPassword = ($event.target as HTMLInputElement).value" type="password" autocomplete="off"
          :disabled="!!busy || piBusy || !piConfigEditable"
          :placeholder="piConfigEditable && piConfigInfo?.password_set ? '已保存，留空保持不变' : '未设置'"></label>
        <label>取数引擎<select v-model="piSdk" :disabled="!!busy || piBusy || !piConfigEditable">
          <option value="AF">AF SDK（默认）</option>
          <option value="PI">PI SDK</option>
        </select></label>
        <button type="button" :disabled="!!busy || piBusy || !piConfigEditable || !piServer.trim()" @click="savePiConnection">保存配置</button>
      </div>
      <div class="pi-search-row">
        <label>Tag 搜索<input v-model="tagMask" placeholder="标签匹配条件" @keydown.enter="searchPiOnEnter"></label>
        <button type="button" :disabled="!!busy || piBusy || !piConfigQueryable" @click="searchPi">搜索</button>
      </div>
      <div class="pi-times">
        <label>开始时间<input v-model="start" required></label>
        <label>结束时间<input v-model="end" required></label>
        <label>采样间隔<select v-model="interval">
          <option v-for="choice in ['30s', '1m', '5m', '10m', '30m', '1h']" :key="choice">{{ choice }}</option>
          <option value="custom">自定义</option>
        </select></label>
        <label v-if="interval === 'custom'" class="pi-custom-interval">
          自定义间隔<input v-model="customPiInterval" placeholder="45s" required>
        </label>
      </div>
      <div class="pi-selected-header">
        <span>已查询位号</span>
        <button type="button" :disabled="!!busy" @click="addCheckedTags">添加勾选 Tag</button>
      </div>
      <div class="pi-tags" role="group" aria-label="已查询位号">
        <div class="pi-tag-header"><span>勾选</span><span>Tag</span></div>
        <div class="pi-tag-list">
          <label v-for="tag in foundTags" :key="tag" class="pi-tag">
            <input type="checkbox" :checked="checkedTags.includes(tag)" @change="toggleCheckedTag(tag)">
            <span>{{ tag }}</span>
          </label>
        </div>
      </div>
      <label class="pi-batch">待导入 Tag（每行一个，最多 30 个）
        <textarea v-model="tags" rows="8"></textarea>
      </label>
      <div class="pi-footer">
        <span v-if="tagStatus" class="pi-status" role="status" :title="tagStatus">{{ tagStatus }}</span>
        <div class="dialog-actions">
          <button class="primary" :disabled="!!busy || piBusy || !piConfigQueryable">导入数据</button>
          <button type="button" :disabled="piCommitting" @click="cancelPi">取消</button>
        </div>
      </div>
    </form>
    <div class="dialog-resize" aria-hidden="true"></div>
  </dialog>
</template>
