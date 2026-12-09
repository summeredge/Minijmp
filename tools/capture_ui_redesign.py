"""Capture representative MiniJMP dialogs in a real WebView2 window.

Opens the production page with a small synthetic worksheet, walks the real menu
entries for the Phase 2 representative screens, saves page screenshots and
reports layout geometry so visual review and geometry checks stay separate.
"""
from __future__ import annotations

import argparse
import json
from base64 import b64decode
from pathlib import Path
import sys
from time import perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


HELPERS = r"""
window.__ui = {
  top(label) {
    return [...document.querySelectorAll('.menu-trigger')]
      .find(el => el.textContent.trim() === label)
  },
  openTop(label) {
    const trigger = this.top(label)
    if (!trigger) throw new Error('top menu ' + label)
    trigger.click()
  },
  openGroup(label) {
    const row = [...document.querySelectorAll('.menu-row .menu-command')]
      .find(el => el.textContent.trim().startsWith(label))
    if (!row) throw new Error('menu group ' + label)
    row.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}))
  },
  run(label) {
    const button = [...document.querySelectorAll('.menu-row .menu-command')]
      .find(el => el.textContent.trim().startsWith(label))
    if (!button) throw new Error('menu command ' + label)
    button.click()
  },
}
window.__uiReady = () => document.querySelector('footer [role=status]')?.innerText === '就绪'
window.__uiFocus = () => {
  const dialog = document.querySelector('dialog[open]')
  const first = dialog?.querySelector('input, select, textarea')
  if (!first) return null
  first.focus()
  const ring = getComputedStyle(first).outline || getComputedStyle(document.activeElement).outline
  return {tag: first.tagName.toLowerCase(), active: document.activeElement === first,
          outline: ring, outlineWidth: getComputedStyle(first).outlineWidth}
}

window.__uiNarrow = () => {
  const dialog = document.querySelector('dialog[open]')
  if (!dialog) return null
  const form = dialog.querySelector('form')
  const columns = form ? getComputedStyle(form).gridTemplateColumns : ''
  const grid = dialog.querySelector('.analysis-grid')
  const before = dialog.getBoundingClientRect()
  const saved = dialog.style.width
  dialog.style.width = '720px'
  dialog.getBoundingClientRect()
  const after = dialog.getBoundingClientRect()
  const controls = [...dialog.querySelectorAll('label input:not([type=checkbox]), label select')]
  const edges = new Set(controls.map(el => Math.round(el.getBoundingClientRect().left)))
  const right = new Set(controls.map(el => Math.round(el.getBoundingClientRect().right)))
  const gridStyle = grid ? getComputedStyle(grid).gridTemplateColumns : ''
  dialog.style.width = saved
  return {beforeWidth: Math.round(before.width), narrowedWidth: Math.round(after.width),
          overflow: dialog.scrollWidth > dialog.clientWidth + 1,
          gridColumnsAtNarrow: gridStyle, formColumns: columns,
          distinctLeftEdges: [...edges].sort((a, b) => a - b),
          distinctRightEdges: [...right].sort((a, b) => a - b),
  }
}
window.__uiSet = (label, value) => {
  const dialog = document.querySelector('dialog[open]')
  const field = [...dialog.querySelectorAll('label')].find(el => el.textContent.trim().startsWith(label))
  if (!field) throw new Error('field ' + label)
  const control = field.querySelector('select, input, textarea')
  if (control.tagName === 'SELECT') {
    control.value = String(value)
    control.dispatchEvent(new Event('change', {bubbles: true}))
  } else {
    control.value = String(value)
    control.dispatchEvent(new Event('input', {bubbles: true}))
  }
}
window.__uiCheck = (label) => {
  const field = [...document.querySelector('dialog[open]').querySelectorAll('label')]
    .find(el => el.textContent.trim().startsWith(label))
  if (!field) throw new Error('field ' + label)
  const box = field.querySelector('input[type=checkbox]')
  if (!box) throw new Error('checkbox ' + label)
  if (!box.checked) box.click()
}
window.__uiNarrowTo = (width) => {
  const dialog = document.querySelector('dialog[open]')
  const saved = dialog.dataset.savedWidth ?? ''
  dialog.dataset.savedWidth = dialog.style.width
  dialog.style.width = width + 'px'
  return getComputedStyle(dialog).gridTemplateColumns
}
window.__uiRestoreWidth = () => {
  const dialog = document.querySelector('dialog[open]')
  dialog.style.width = dialog.dataset.savedWidth ?? ''
}
window.__uiSheets = () => [...document.querySelectorAll('aside .sheet')].map(b => b.textContent.trim())
window.__uiDebug = () => {
  const d = document.querySelector('dialog[open]')
  return {
    html: d ? d.innerHTML.length : null,
    chart: !!d?.querySelector('.scatter'),
    alert: d?.querySelector('[role=alert]')?.textContent,
    loading: d?.textContent.includes('正在') ?? false,
    text: d?.innerText.slice(0, 500),
  }
}
"""

GEOMETRY = r"""
(() => {
  const dialog = document.querySelector('dialog[open]')
  if (!dialog) return {open: false}
  const box = dialog.getBoundingClientRect()
  const form = dialog.querySelector('form')
  const checks = [...dialog.querySelectorAll('input[type=checkbox]')].map(el => {
    const r = el.getBoundingClientRect()
    return [Math.round(r.width), Math.round(r.height)]
  })
  const px = value => Number.parseFloat(value) || 0
  const number = value => Math.round(value * 10) / 10
  const tracksOf = text => text.split(/\s+/).filter(Boolean).map(Number.parseFloat)
    .filter(Number.isFinite)
  const matrices = new Map()
  let matrixId = 0
  const special = '.query-condition, .pi-config-row, .pi-search-row, .pi-connection, .pi-times,'
    + '.pi-config-row label, .field-inline, .plot-checks, .pi-tag, .dialog-actions'

  function matrixOf(label) {
    const parent = label.parentElement
    if (!parent || label.closest(special)) return null
    const style = getComputedStyle(parent)
    const labelRect = label.getBoundingClientRect()
    const rect = parent.getBoundingClientRect()
    const left = rect.left + px(style.borderLeftWidth) + px(style.paddingLeft)
    const right = rect.right - px(style.borderRightWidth) - px(style.paddingRight)
    if (style.display.includes('grid')) {
      const tracks = tracksOf(style.gridTemplateColumns)
      if (!tracks.length || !tracks.every(width => width >= 0)) return null
      const gap = px(style.columnGap)
      const bounds = []
      let start = left
      tracks.forEach((width, index) => {
        bounds.push([start, start + width])
        start += width + (index < tracks.length - 1 ? gap : 0)
      })
      let key = matrices.get(parent)
      if (!key) {
        key = `matrix-${++matrixId}`
        matrices.set(parent, key)
      }
      return { key, element: parent, gaps: gap, tracks, bounds,
               name: String(parent.className || parent.tagName.toLowerCase()).slice(0, 36) }
    }
    if (style.display.includes('flex') && style.flexDirection.startsWith('column')) {
      let key = matrices.get(parent)
      if (!key) {
        key = `matrix-${++matrixId}`
        matrices.set(parent, key)
      }
      // A flex column is one full-width track per row, not a single track for
      // the entire form. Each label is its own row, so its cell is that row.
      return { key, element: parent, gaps: 0, tracks: [labelRect.width],
               bounds: [[labelRect.left, labelRect.right]], name: String(parent.className || parent.tagName.toLowerCase()).slice(0, 36),
               flexColumn: true }
    }
    return null
  }

  function trackIndex(matrix, edge, side) {
    const index = matrix.bounds.findIndex(bounds => Math.abs(bounds[side] - edge) <= 2)
    return index
  }

  const failures = []
  const controls = []
  const labels = [...dialog.querySelectorAll('label')]
  for (const label of labels) {
    if (label.classList.contains('checkbox') || label.querySelector('button')) continue
    const candidates = [...label.querySelectorAll('input, select, textarea')]
      .filter(el => el.tagName !== 'INPUT' || !['checkbox', 'radio', 'color', 'range', 'file'].includes(el.type))
    if (candidates.length !== 1) continue
    const control = candidates[0]
    if (control.tagName === 'TEXTAREA' || (control.tagName === 'SELECT' && control.multiple)) continue
    const lr = label.getBoundingClientRect()
    const cr = control.getBoundingClientRect()
    const style = getComputedStyle(label)
    // Only genuinely hidden fields may be skipped. A field that is rendered
    // but collapses to zero width is a layout failure, not an exemption.
    const labelVisible = style.display !== 'none' && style.visibility !== 'hidden'
      && label.offsetParent !== null
    if (!labelVisible) continue
    if (!style.display.includes('grid')) continue
    const matrix = matrixOf(label)
    if (!matrix) continue
    const start = trackIndex(matrix, lr.left, 0)
    const end = trackIndex(matrix, lr.right, 1)
    const labelTracks = tracksOf(style.gridTemplateColumns)
    if (labelTracks.length < 2) continue
    const labelGap = px(style.columnGap)
    const labelPadding = px(style.paddingLeft)
    const expectedLeft = lr.left + labelPadding + (labelTracks[0] ?? 0) + (labelTracks.length > 1 ? labelGap : 0)
    const expectedRight = lr.right - px(style.paddingRight)
    const item = {
      label: label.textContent.trim().slice(0, 18), tag: control.tagName.toLowerCase(),
      type: control.type || '', left: number(cr.left), right: number(cr.right), width: number(cr.width),
      matrix: matrix.key, matrixName: matrix.name, column: start, span: start >= 0 && end >= start ? end - start + 1 : 0,
      expectedLeft: number(expectedLeft), expectedRight: number(expectedRight),
    }
    controls.push(item)
    if (cr.width < 1 || cr.height < 1) {
      failures.push({ ...item, problem: 'visible-control-zero-size' })
      continue
    }
    if (start < 0 || end < start) {
      failures.push({ ...item, problem: 'cell-not-on-grid' })
      continue
    }
    if (Math.abs(cr.left - expectedLeft) > 1 || Math.abs(cr.right - expectedRight) > 1) {
      failures.push({ ...item, problem: 'control-does-not-fill-label-cell' })
    }
    if (cr.width < 80) failures.push({ ...item, problem: 'regular-control-too-narrow' })
  }

  // Same grid track: left and right edges must agree. Run this separately from
  // the per-cell fill check so one narrow field cannot hide beside itself.
  const groups = new Map()
  for (const item of controls) {
    if (!item.span) continue
    const key = `${item.matrix}:${item.column}:${item.span}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(item)
  }
  for (const items of groups.values()) {
    if (items.length < 2) continue
    const left = items[0].left, right = items[0].right
    if (items.some(item => Math.abs(item.left - left) > 1 || Math.abs(item.right - right) > 1)) {
      failures.push(...items.map(item => ({ ...item, problem: 'grid-track-edges-differ' })))
    }
  }

  // Equal-width matrix tracks (paired limits, factor rows, axis grids) must
  // yield equal control widths across columns as well as within one column.
  const perMatrix = new Map()
  for (const matrix of matrices.keys()) {
    const items = controls.filter(item => item.matrix === matrices.get(matrix) && item.span === 1)
    if (items.length < 2) continue
    const style = getComputedStyle(matrix)
    const tracks = tracksOf(style.gridTemplateColumns)
    if (tracks.length > 1 && tracks.every(width => Math.abs(width - tracks[0]) <= 1)) {
      perMatrix.set(matrices.get(matrix), items)
    }
  }
  for (const items of perMatrix.values()) {
    const width = items[0].width
    if (items.some(item => Math.abs(item.width - width) > 1)) {
      failures.push(...items.map(item => ({ ...item, problem: 'equal-column-widths-differ' })))
    }
  }

  // A cell that spans columns must end on the outer grid edge, never halfway.
  for (const item of controls) {
    if (item.span < 2) continue
    const matrix = [...matrices.entries()].find(([, key]) => key === item.matrix)?.[0]
    if (!matrix) continue
    const tracks = tracksOf(getComputedStyle(matrix).gridTemplateColumns)
    const style = getComputedStyle(matrix)
    const rect = matrix.getBoundingClientRect()
    const left = rect.left + px(style.borderLeftWidth) + px(style.paddingLeft)
    const gap = px(style.columnGap)
    const start = item.column
    const end = start + item.span - 1
    const startEdge = left + tracks.slice(0, start).reduce((sum, width) => sum + width + gap, 0)
    const endEdge = startEdge + tracks.slice(start, end + 1).reduce((sum, width) => sum + width, 0) + gap * (item.span - 1)
    if (Math.abs(item.expectedRight - endEdge) > 1 || Math.abs(item.right - endEdge) > 1) {
      failures.push({ ...item, problem: 'span-does-not-follow-outer-grid' })
    }
  }

  const unique = new Map()
  for (const item of failures) unique.set(`${item.problem}:${item.label}:${item.left}:${item.right}`, item)
  const actionBar = dialog.querySelector('.dialog-actions')
  return {
    open: true,
    title: dialog.querySelector('h2')?.textContent.trim(),
    width: Math.round(box.width), height: Math.round(box.height),
    viewport: [innerWidth, innerHeight],
    dialogScrolls: dialog.scrollHeight > dialog.clientHeight + 1,
    documentScrolls: document.documentElement.scrollHeight > innerHeight + 1,
    formScrolls: form ? form.scrollHeight > form.clientHeight + 1 : false,
    checkboxSizes: checks.length ? [Math.max(...checks.map(c => c[0])), Math.max(...checks.map(c => c[1]))] : null,
    actionsVisible: actionBar ? actionBar.getBoundingClientRect().bottom <= box.bottom + 1 : null,
    controls: dialog.querySelectorAll('input, select, textarea').length,
    fieldControls: controls.length,
    controlWidths: [...new Set(controls.map(item => item.width))].sort((a, b) => a - b),
    fieldLabel: dialog.getAttribute('data-field-label'),
    labelColumn: getComputedStyle(dialog).getPropertyValue('--ui-field-label').trim(),
    matrixCount: matrices.size,
    matrixNames: [...new Set([...matrices.keys()].map(el => String(el.className || el.tagName.toLowerCase()).slice(0, 36)))],
    misalignedFullWidthControls: [...unique.values()],
    roleGrid: [...dialog.querySelectorAll('.role-fields, .selection-roles')].map(el => {
      const style = getComputedStyle(el)
      return {columns: style.gridTemplateColumns, display: style.display,
              labels: [...el.querySelectorAll('label')].map(label => {
                const r = label.getBoundingClientRect()
                return {text: label.textContent.trim().slice(0, 14), left: Math.round(r.left),
                        top: Math.round(r.top), width: Math.round(r.width)}
              })}
    }),
    gridCells: [...dialog.querySelectorAll('.analysis-grid > *, .selection-roles > *, .role-fields > *')].map(el => {
      const r = el.getBoundingClientRect()
      return {tag: el.tagName.toLowerCase(), text: el.textContent.trim().slice(0, 16),
              left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width),
              top: Math.round(r.top)}
    }),
  }
})()
"""

PREVIEW = r"""
(() => {
  const preview = document.querySelector('dialog[open] .plot-preview')
  const stage = document.querySelector('dialog[open] .plot-stage')
  const panel = document.querySelector('dialog[open] .plot-panel')
  if (!stage) return {workbench: false}
  const s = stage.getBoundingClientRect(), p = panel?.getBoundingClientRect()
  return {workbench: true, imageWidth: preview?.naturalWidth ?? 0,
          imageHeight: preview?.naturalHeight ?? 0,
          panelWidth: p ? Math.round(p.width) : 0,
          stageWidth: Math.round(s.width), stageHeight: Math.round(s.height),
          sideBySide: p ? p.right <= s.left + 1 : false}
})()
"""

RESULT = r"""
(() => {
  const heading = document.querySelector('.result-heading h2')?.textContent.trim()
  const actions = [...document.querySelectorAll('.result-actions button')].map(b => b.textContent.trim())
  const charts = [...document.querySelectorAll('.result-actions select')].map(s => s.closest('label')?.textContent.trim())
  const image = document.querySelector('.result-image')
  const tables = document.querySelectorAll('.report-table table').length
  return {heading, actions, charts, tables, imageWidth: image?.naturalWidth ?? 0,
          imageHeight: image?.naturalHeight ?? 0,
          toolbarVisible: !!document.querySelector('.result-heading .result-actions'),
          documentScrolls: document.documentElement.scrollHeight > innerHeight + 1}
})()
"""


def analyse(js, until, dialog_label: str, dialog_button: str) -> None:
    js(f"window.__uiSet('响应 Y', 0)")
    js("const list = [...document.querySelectorAll('dialog[open] select[multiple]')][0]; "
       "list.options[0].selected = false; list.options[1].selected = list.options[2].selected = true; "
       "list.dispatchEvent(new Event('change', {bubbles: true}))")
    js("const d = document.querySelector('dialog[open]'); "
       f"[...d.querySelectorAll('button')].find(b => b.textContent.trim() === {dialog_button!r}).click()")
    until("!document.querySelector('dialog[open]')", limit=60)
    until("document.querySelector('.result-heading h2')", limit=60)
    until('window.__uiReady()', limit=60)


def capture(window, path: Path) -> None:
    from System import Action

    tasks = []
    native = window.native
    native.Invoke(Action(lambda: tasks.append(
        native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot', '{}'))))
    content = json.loads(tasks[0].GetAwaiter().GetResult())
    path.write_bytes(b64decode(content['data']))


def set_css_viewport(window, width: int, height: int) -> None:
    """Apply a CSS viewport smaller than the host window allows."""
    from System import Action

    payload = json.dumps({'width': width, 'height': height, 'deviceScaleFactor': 1,
                          'mobile': False})
    tasks = []
    native = window.native
    native.Invoke(Action(lambda: tasks.append(
        native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
            'Emulation.setDeviceMetricsOverride', payload))))
    tasks[0].GetAwaiter().GetResult()


def wait_labels(js, until) -> None:
    """Wait for this opening's measured label column, not just `open`.

    fieldGrid.ts removes `data-field-label` when a dialog closes, so a stale
    value from the previous opening can never satisfy the wait.
    """
    until("(() => { const d = document.querySelector('dialog[open]'); "
          "return !d || !!d.getAttribute('data-field-label') })()", limit=40)


SCENES = [
    ('histogram', '单列直方图', [('图形', None), ('直方图与分布拟合', 'dialog')]),
    ('plot-builder', '通用绘图器', [('图形', None), ('通用绘图器', 'dialog')]),
    ('regression', '完整回归', [('统计', None), ('回归分析', None), ('完整回归分析', 'dialog')]),
    ('pca', 'PCA', [('统计', None), ('多变量分析', None), ('主成分分析', 'dialog')]),
    ('capability', '过程能力', [('质量', None), ('过程能力分析', None), ('正态过程能力（完整）', 'dialog')]),
    ('two-level-create', '两水平全因子创建', [('统计', None), ('试验设计（DOE）', None), ('因子设计', None),
                                             ('创建两水平全因子设计', 'dialog')]),
    ('doe-create', 'Box-Behnken 创建', [('统计', None), ('试验设计（DOE）', None), ('响应面设计', None),
                                          ('创建 Box-Behnken 设计', 'dialog')]),
    ('doe-rsm', '响应面分析', [('统计', None), ('试验设计（DOE）', None), ('设计分析', None),
                                 ('分析因子与响应面设计', 'dialog')]),
    ('doe-optimize', '响应面优化', [('统计', None), ('试验设计（DOE）', None), ('响应面设计', None),
                                    ('优化响应面（DOE-4）', 'dialog')]),
    ('pca-explore', 'PCA 样本探索', [('统计', None), ('多变量分析', None), ('PCA 样本探索', 'dialog')]),
    ('filter', '筛选行', [('数据', None), ('筛选与拆分', None), ('筛选行', 'dialog')]),
    ('find-replace', '查找与替换', [('编辑', None), ('查找/替换', 'dialog')]),
    ('preferences', '首选项', [('编辑', None), ('首选项', 'dialog')]),
    ('csv-import', 'CSV 导入', [('文件', None), ('导入', None), ('高级导入', 'dialog')]),
]


def run(output: Path, width: int, height: int, scenes: list[str],
        css_size: tuple[int, int] | None = None) -> dict:
    import webview
    import start_web

    dataset = output / 'ui-sample.csv'
    rows = ['温度,压力,流量,浓度,批次,响应A']
    for index in range(1, 121):
        rows.append(f'{20 + (index % 7) + (index % 13)},{2 + (index % 5) + (index % 3)},{index % 11 + (index % 4)},'
                    f'{1 + (index % 3) + (index % 7)},A{index % 4},'
                    f'{12 + index % 5}')
    dataset.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    report = {}
    real_start = webview.start

    def choose_file(*args, **kwargs):
        return str(dataset)

    start_web.Desktop._file = choose_file
    start_web.Desktop._can_discard = lambda self: True

    # Preload one sheet through the real Workspace so screenshots do not depend
    # on the native file picker.
    original_init = start_web.Desktop.__init__

    def prepared_init(self, browser):
        original_init(self, browser)
        self._workspace.import_file(str(dataset))
        self._workspace.activate_sheet(self._workspace.list_datasets()[0]['name'])

    start_web.Desktop.__init__ = prepared_init
    project = output / 'ui-sample.dexpl'
    from workspace_api import Workspace

    seed = Workspace()
    seed.import_file(str(dataset))
    from pandas import DataFrame
    from doe_bbd import create_bbd
    from doe_core import DesignSpec, FactorSpec
    from worksheet_io import write_project_file

    factors = tuple(FactorSpec(key, key, -1, 1) for key in 'ABC')
    design = DesignSpec('binary', factors, ('响应',), seed=37, design_type='box_behnken')
    frame, metadata = create_bbd(design)
    frame[metadata['column_map']['responses']['响应']] = [12 + index % 5 for index in range(len(frame))]
    sample = DataFrame({column: values for column, values in zip(
        ['温度', '压力', '流量', '浓度', '批次', '响应A'],
        [[20 + (index % 7) + (index % 13) for index in range(1, 121)],
         [2 + (index % 5) + (index % 3) for index in range(1, 121)],
         [(index % 11) + (index % 4) for index in range(1, 121)],
         [1 + (index % 3) + (index % 7) for index in range(1, 121)],
         [f'A{index % 4}' for index in range(1, 121)], [12 + index % 5 for index in range(1, 121)]])})
    write_project_file(project, {'ui-sample': {'table': sample, 'meta': {}},
                                 'BBD设计': {'table': frame, 'meta': {'doe': metadata}}})
    def choose_path(self, filters, *args, **kwargs):
        text = filters if isinstance(filters, str) else ' '.join(map(str, filters))
        return str(project) if 'dexpl' in text.lower() else str(dataset)

    start_web.Desktop._file = lambda *args, **kwargs: choose_path(*args, **kwargs)

    def start(**kwargs):
        window, = webview.windows
        js = window.evaluate_js

        def until(expression, limit=25):
            deadline = perf_counter() + limit
            while perf_counter() < deadline:
                if js(expression):
                    return
                sleep(.03)
            status = js("document.querySelector('footer')?.innerText")
            raise AssertionError(f'{expression}: {status}')

        def verify():
            try:
                window.events.loaded.wait(20)
                window.resize(width, height)
                if css_size:
                    set_css_viewport(window, *css_size)
                js(HELPERS)
                until('window.__uiReady()')
                if css_size:
                    until(f'innerWidth === {css_size[0]} && innerHeight === {css_size[1]}')
                js("window.__ui.openTop('文件')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ui.run('打开项目')")
                until("!!document.querySelector('.grid-row .grid-cell')", limit=40)
                until('window.__uiReady()')
                js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('BBD'))?.click()")
                until("document.querySelector('.pane-header h1')?.textContent.includes('BBD')", limit=40)
                until('window.__uiReady()')
                design_sheet = js("document.querySelector('.pane-header h1')?.textContent")
                for name, title, steps in SCENES:
                    if scenes and name not in scenes:
                        continue
                    print('scene', name, flush=True)
                    if name in {'pca', 'pca-explore', 'histogram', 'plot-builder', 'regression', 'capability',
                                'two-level-create'}:
                        js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('ui-sample'))?.click()")
                        until("document.querySelector('.pane-header h1')?.textContent === 'ui-sample'", limit=40)
                        until('window.__uiReady()')
                    if name in {'filter', 'find-replace', 'preferences', 'csv-import'}:
                        js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('ui-sample'))?.click()")
                        until("document.querySelector('.pane-header h1')?.textContent === 'ui-sample'", limit=40)
                        until('window.__uiReady()')
                    if name in {'doe-rsm', 'doe-optimize'}:
                        js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('BBD'))?.click()")
                        until("document.querySelector('.pane-header h1')?.textContent.includes('BBD')", limit=40)
                        until('window.__uiReady()')
                    js(f"window.__ui.openTop({json.dumps(steps[0][0])})")
                    until("!!document.querySelector('.top-menu')")
                    for group, _kind in steps[1:-1]:
                        js(f"window.__ui.openGroup({json.dumps(group)})")
                        sleep(.05)
                    js(f"window.__ui.run({json.dumps(steps[-1][0])})")
                    until("!!document.querySelector('dialog[open]')", limit=40)
                    wait_labels(js, until)
                    if name == 'plot-builder':
                        until("!!document.querySelector('dialog[open] .plot-preview') || "
                              "!!document.querySelector('dialog[open] [role=alert]')", limit=40)
                    if name in {'regression', 'capability', 'pca'}:
                        if name == 'regression':
                            # Public picker: assign the first numeric column as
                            # the response, then activate predictors and assign
                            # the next two numeric columns.
                            js("const pick = (role, values) => {"
                               "  const root = document.querySelector('dialog[open] [data-phase3-picker]');"
                               "  const headings = [...root.querySelectorAll('[data-picker-role]')];"
                               "  headings.find(b => b.textContent.includes(role))?.click();"
                               "  const list = root.querySelector('[data-picker-library]');"
                               "  for (const option of list.options) option.selected = values.includes(option.textContent);"
                               "  list.dispatchEvent(new Event('change', {bubbles: true}));"
                               "  root.querySelector('[data-picker-assign]').click(); };"
                               "pick('响应 Y', ['C1 · 温度 · int64']);"
                               "pick('解释变量', ['C2 · 压力 · int64', 'C3 · 流量 · int64'])")
                        if name == 'pca':
                            # Keep three components so the score map and sample
                            # explorer are genuinely available for this scene.
                            # Drive the public picker and the retention fields
                            # through the same DOM paths a user hits, waiting
                            # after each step until the rendered state really
                            # The screenshot at the end of this scene is taken
                            # after the run, when the dialog is reopened fresh;
                            # so the values set here only need to let the run
                            # itself succeed. Use the picker exactly like the
                            # regression scene does, and set the retention
                            # fields through their native setters + events,
                            # waiting until the rendered DOM shows them.
                            js("const f = [...document.querySelector('dialog[open]').querySelectorAll('label')].find(el => el.textContent.trim().startsWith('保留成分'));"
                               "const s = f.querySelector('select'); s.focus();"
                               "const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;"
                               "setter.call(s, 'count');"
                               "s.dispatchEvent(new Event('input', {bubbles: true}));"
                               "s.dispatchEvent(new Event('change', {bubbles: true}))")
                            until("document.querySelector('dialog[open]')?.textContent.includes('主成分数')", limit=10)
                            until("!!document.querySelector('dialog[open] label input[type=number]')", limit=10)
                            js("const input = document.querySelector('dialog[open] label input[type=number]');"
                               "input.focus();"
                               "const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
                               "setter.call(input, '3');"
                               "input.dispatchEvent(new Event('input', {bubbles: true}))")
                            until("document.querySelector('dialog[open] label input[type=number]')?.valueAsNumber === 3", limit=10)
                            sleep(.35)
                            def assign_option(text):
                                js(f"const list = document.querySelector('dialog[open] [data-picker-library]');"
                                   f"const option = [...list.options].find(o => o.textContent.includes('{text}'));"
                                   f"list.focus(); option.selected = true;"
                                   f"list.dispatchEvent(new Event('change', {{bubbles: true}}))")
                                sleep(.4)
                                js("document.querySelector('dialog[open] [data-picker-assign]')?.click()")
                                sleep(.6)
                            assign_option('压力')
                            assign_option('流量')
                            until("document.querySelectorAll('dialog[open] [data-role-id] .assigned-list li').length >= 3", limit=10)
                        if name == 'capability':
                            js("window.__uiSet('规格下限 LSL', 18)")
                            js("window.__uiSet('规格上限 USL', 28)")
                        js("const d = document.querySelector('dialog[open]'); "
                           "[...d.querySelectorAll('button')].find(b => b.textContent.trim() === '运行').click()")
                        until("!document.querySelector('dialog[open]')", limit=60)
                        until("document.querySelector('.result-heading h2')", limit=60)
                        until('window.__uiReady()', limit=60)
                        sleep(.4)
                        result = js(RESULT)
                        result_image = output / f'{name}-result.png'
                        capture(window, result_image)
                        report[f'{name}-result'] = {'title': title, 'result': result,
                                                   'image': str(result_image)}
                        js("document.querySelector('.pane-tabs button:first-child')?.click()")
                        until('window.__uiReady()')
                    if name == 'two-level-create':
                        # Two factorial factors at two levels: the factor rows
                        # stay paired and the dynamic columns update the label
                        # column before the shot.
                        js("window.__uiSet('因子数', 2)")
                        js("window.__uiSet('响应名称（多个用逗号）', '响应')")
                        wait_labels(js, until)
                        js("const d = document.querySelector('dialog[open]'); "
                           "[...d.querySelectorAll('button')].find(b => b.textContent.trim() === '创建').click()")
                        until("!document.querySelector('dialog[open]')", limit=60)
                        until('window.__uiReady()', limit=60)
                        print('sheets after create', js('window.__uiSheets()'), flush=True)
                        js("[...document.querySelectorAll('aside .sheet')]"
                           ".filter(b => !['ui-sample', 'BBD设计'].includes(b.textContent.trim())).at(-1)?.click()")
                        until("document.querySelector('.shape')", limit=40)
                        until('window.__uiReady()')
                        # A result tab may carry focus from the previous scene;
                        # reset to data so the created sheet is visible.
                        js("[...document.querySelectorAll('.pane-tabs button')]"
                           ".find(b => b.textContent.trim() === '数据')?.click()")
                        until("!!document.querySelector('.grid-row .grid-cell')", limit=40)
                        until('window.__uiReady()')
                        sleep(.35)
                        report['two-level-worksheet'] = {
                            'title': js("document.querySelector('.pane-header h1')?.textContent"),
                            'rows': js("Number(document.querySelector('.shape')?.textContent.match(/^([\\d,]+)/)?.[1].replaceAll(',', '') || 0)"),
                        }
                        image = output / 'two-level-worksheet.png'
                        capture(window, image)
                        report['two-level-worksheet']['image'] = str(image)
                        # Creation closes the dialog; reopen it so the geometry
                        # and screenshot below describe the actual form.
                        js(f"window.__ui.openTop({json.dumps(steps[0][0])})")
                        until("!!document.querySelector('.top-menu')")
                        for group, _kind in steps[1:-1]:
                            js(f"window.__ui.openGroup({json.dumps(group)})")
                            sleep(.05)
                        js(f"window.__ui.run({json.dumps(steps[-1][0])})")
                        until("!!document.querySelector('dialog[open]')", limit=40)
                        wait_labels(js, until)
                    if name == 'doe-optimize':
                        # The optimizer starts with the first response enabled;
                        # give it explicit targets so the run is deterministic.
                        js("const d = document.querySelector('dialog[open]'); "
                           "const card = d.querySelector('.optimization-factor'); "
                           "for (const [label, value] of [['低阈值', 10], ['高阈值', 20]]) {"
                           "  const field = [...card.querySelectorAll('label')].find(el => el.textContent.trim().startsWith(label)); "
                           "  const input = field?.querySelector('input'); "
                           "  if (input) { input.value = String(value); input.dispatchEvent(new Event('input', {bubbles: true})) }"
                           "}")
                        wait_labels(js, until)
                        js("const d = document.querySelector('dialog[open]'); "
                           "[...d.querySelectorAll('button')].find(b => b.textContent.trim() === '运行').click()")
                        until("!document.querySelector('dialog[open]')", limit=90)
                        until("document.querySelector('.result-heading h2')", limit=90)
                        until('window.__uiReady()', limit=90)
                        sleep(.4)
                        result = js(RESULT)
                        result_image = output / 'doe-optimize-result.png'
                        capture(window, result_image)
                        report['doe-optimize-result'] = {'title': title, 'result': result,
                                                        'image': str(result_image)}
                        js("document.querySelector('.pane-tabs button:first-child')?.click()")
                        until('window.__uiReady()')
                        js(f"window.__ui.openTop({json.dumps(steps[0][0])})")
                        until("!!document.querySelector('.top-menu')")
                        for group, _kind in steps[1:-1]:
                            js(f"window.__ui.openGroup({json.dumps(group)})")
                            sleep(.05)
                        js(f"window.__ui.run({json.dumps(steps[-1][0])})")
                        until("!!document.querySelector('dialog[open]')", limit=40)
                        wait_labels(js, until)
                    if name == 'pca-explore':
                        # Uses the PCA result from the pca scene above; the
                        # explorer must show the active model and score chart.
                        until("!!document.querySelector('dialog[open] .scatter')", limit=25)
                    sleep(.35)
                    if name in {'regression', 'capability', 'pca'} and not js("!!document.querySelector('dialog[open]')"):
                        # Result screenshots come from a run; reopen the parameter
                        # dialog for its own geometry capture.
                        js(f"window.__ui.openTop({json.dumps(steps[0][0])})")
                        until("!!document.querySelector('.top-menu')")
                        for group, _kind in steps[1:-1]:
                            js(f"window.__ui.openGroup({json.dumps(group)})")
                            sleep(.05)
                        js(f"window.__ui.run({json.dumps(steps[-1][0])})")
                        until("!!document.querySelector('dialog[open]')", limit=40)
                        wait_labels(js, until)
                        sleep(.35)
                    geometry = js(GEOMETRY)
                    extra = js(PREVIEW) if name == 'plot-builder' else {}
                    if name in {'histogram', 'regression', 'pca', 'capability'}:
                        geometry['focus'] = js('window.__uiFocus()')
                        geometry['narrow'] = js('window.__uiNarrow()')
                    if name in {'histogram', 'pca', 'doe-rsm', 'two-level-create', 'pca-explore'}:
                        # Close and reopen through the same menu: the measured
                        # label column and geometry must survive a second show.
                        before = js("document.querySelector('dialog[open]')?.getAttribute('data-field-label')")
                        js("const d = document.querySelector('dialog[open]'); "
                           "[...d.querySelectorAll('button')].find(b => ['取消', '关闭'].includes(b.textContent.trim()) && !b.disabled).click()")
                        until("!document.querySelector('dialog[open]')")
                        until('window.__uiReady()')
                        js(f"window.__ui.openTop({json.dumps(steps[0][0])})")
                        until("!!document.querySelector('.top-menu')")
                        for group, _kind in steps[1:-1]:
                            js(f"window.__ui.openGroup({json.dumps(group)})")
                            sleep(.05)
                        js(f"window.__ui.run({json.dumps(steps[-1][0])})")
                        until("!!document.querySelector('dialog[open]')", limit=40)
                        wait_labels(js, until)
                        sleep(.2)
                        reopened = js(GEOMETRY)
                        report[f'{name}-reopen'] = {'title': title, 'geometry': reopened, 'firstLabel': before}
                    image = output / f'{name}.png'
                    capture(window, image)
                    report[name] = {'title': title, 'geometry': geometry, 'extra': extra,
                                    'image': str(image)}
                    js("const d = document.querySelector('dialog[open]'); "
                       "const target = [...d.querySelectorAll('button')].find(b => "
                       "['取消', '关闭'].includes(b.textContent.trim()) && !b.disabled); "
                       "(target ?? d.closest('dialog')).click()")
                    until("!document.querySelector('dialog[open]')")
                    until('window.__uiReady()')
                # Main workspace at the same viewport.
                capture(window, output / 'workspace.png')
                report['workspace'] = {
                    'rows': js("document.querySelectorAll('.grid-row').length"),
                    'sidebar': js("Math.round(document.querySelector('aside').getBoundingClientRect().width)"),
                    'gridHeight': js("Math.round(document.querySelector('.grid-scroller').getBoundingClientRect().height)"),
                    'menubarHeight': js("Math.round(document.querySelector('.menubar').getBoundingClientRect().height)"),
                    'documentScrolls': js("document.documentElement.scrollHeight > innerHeight + 1"),
                }
                # Narrow-window degradation: reopen the histogram at 820×700 and
                # verify the grid collapses to one column without horizontal
                # overflow or clipped labels.
                window.resize(820, 700)
                until("innerWidth <= 840")
                js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('ui-sample'))?.click()")
                until('window.__uiReady()')
                js("window.__ui.openTop('图形')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ui.run('直方图与分布拟合')")
                until("!!document.querySelector('dialog[open]')", limit=40)
                wait_labels(js, until)
                sleep(.35)
                narrow = js(GEOMETRY)
                # Exercise dynamic visibility inside the reopened dialog.
                js("window.__uiSet('拟合分布', 'normal')")
                wait_labels(js, until)
                sleep(.2)
                narrow['afterDistribution'] = js(GEOMETRY)
                capture(window, output / 'histogram-narrow.png')
                report['histogram-narrow'] = {'geometry': narrow, 'image': str(output / 'histogram-narrow.png')}
                js("const d = document.querySelector('dialog[open]'); "
                   "[...d.querySelectorAll('button')].find(b => b.textContent.trim() === '取消').click()")
                until("!document.querySelector('dialog[open]')")
            finally:
                window.destroy()

        real_start(verify, **kwargs)

    webview.start = start
    start_web.main()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=760)
    parser.add_argument('--scene', action='append', default=[])
    parser.add_argument('--css-width', type=int)
    parser.add_argument('--css-height', type=int)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    css_size = ((args.css_width, args.css_height)
                if args.css_width and args.css_height else None)
    report = run(args.output, args.width, args.height, args.scene, css_size)
    # The Windows console is GBK; write the geometry report as UTF-8 instead.
    (args.output / 'geometry.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'geometry: {args.output / "geometry.json"} ({len(report)} scenes)')
    def all_failures(value):
        if isinstance(value, dict):
            yield from value.get('misalignedFullWidthControls', [])
            for child in value.values():
                yield from all_failures(child)
        elif isinstance(value, list):
            for child in value:
                yield from all_failures(child)

    failures = list(all_failures(report))
    if failures:
        print(f'geometry failures: {len(failures)}')
        for item in failures[:20]:
            print(' ', item['label'], item['matrixName'], item['problem'],
                  item['left'], item['right'], 'expected', item['expectedLeft'], item['expectedRight'])
        raise SystemExit('Geometry check failed; see geometry.json.')
    print('geometry check: all measured fields align')
