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
  const labels = [...dialog.querySelectorAll('label')]
  const stretched = labels.filter(label => {
    const control = label.querySelector('input:not([type=checkbox]), select')
    if (!control) return false
    const lr = label.getBoundingClientRect(), cr = control.getBoundingClientRect()
    return cr.width > lr.width - 4 && lr.width > 500 && control.tagName === 'INPUT'
      && control.type !== 'text'
  }).length
  const actionBar = dialog.querySelector('.dialog-actions')
  const controls = [...dialog.querySelectorAll('label')].map(label => {
    const control = label.querySelector('input:not([type=checkbox]):not([type=radio]), select, textarea')
    if (!control) return null
    const r = control.getBoundingClientRect()
    return {left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width),
            height: Math.round(r.height), label: label.textContent.trim().slice(0, 18)}
  }).filter(Boolean)
  const columnEdges = new Set(controls.filter(item => item.width >= 220)
    .map(item => `${item.left}:${item.right}`))
  const misaligned = []
  for (const item of controls) {
    if (item.width < 220) continue
    const aligned = [...columnEdges].some(key => {
      const [left, right] = key.split(':').map(Number)
      return Math.abs(left - item.left) <= 1 && Math.abs(right - item.right) <= 1
    })
    if (!aligned) misaligned.push(item)
  }
  return {
    open: true,
    title: dialog.querySelector('h2')?.textContent.trim(),
    width: Math.round(box.width), height: Math.round(box.height),
    viewport: [innerWidth, innerHeight],
    dialogScrolls: dialog.scrollHeight > dialog.clientHeight + 1,
    documentScrolls: document.documentElement.scrollHeight > innerHeight + 1,
    formScrolls: form ? form.scrollHeight > form.clientHeight + 1 : false,
    checkboxSizes: checks.length ? [Math.max(...checks.map(c => c[0])), Math.max(...checks.map(c => c[1]))] : null,
    stretchedNumberInputs: stretched,
    actionsVisible: actionBar ? actionBar.getBoundingClientRect().bottom <= box.bottom + 1 : null,
    controls: dialog.querySelectorAll('input, select, textarea').length,
    fieldControls: controls.length,
    controlWidths: [...new Set(controls.map(item => item.width))].sort((a, b) => a - b),
    misalignedFullWidthControls: misaligned,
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


SCENES = [
    ('histogram', '单列直方图', [('图形', None), ('分布图', None), ('直方图与分布拟合', 'dialog')]),
    ('plot-builder', '通用绘图器', [('图形', None), ('通用绘图器', 'dialog')]),
    ('regression', '完整回归', [('统计', None), ('回归分析', None), ('完整回归分析', 'dialog')]),
    ('pca', 'PCA', [('统计', None), ('多变量分析', None), ('主成分分析', 'dialog')]),
    ('capability', '过程能力', [('质量', None), ('过程能力分析', None), ('正态过程能力（完整）', 'dialog')]),
    ('doe-create', 'Box-Behnken 创建', [('统计', None), ('试验设计（DOE）', None), ('响应面设计', None),
                                          ('创建 Box-Behnken 设计', 'dialog')]),
    ('doe-rsm', '响应面分析', [('统计', None), ('试验设计（DOE）', None), ('设计分析', None),
                                 ('分析因子与响应面设计', 'dialog')]),
    ('filter', '筛选行', [('数据', None), ('筛选与拆分', None), ('筛选行', 'dialog')]),
    ('find-replace', '查找与替换', [('编辑', None), ('查找/替换', 'dialog')]),
    ('preferences', '首选项', [('编辑', None), ('首选项', 'dialog')]),
    ('csv-import', 'CSV 导入', [('文件', None), ('导入', None), ('高级导入', 'dialog')]),
]


def run(output: Path, width: int, height: int, scenes: list[str]) -> dict:
    import webview
    import start_web

    dataset = output / 'ui-sample.csv'
    rows = ['温度,压力,流量,浓度,批次']
    for index in range(1, 121):
        rows.append(f'{20 + (index % 7)},{2 + (index % 5)},{index % 11},{1 + (index % 3)},A{index % 4}')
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
    frame['响应'] = [12 + index % 5 for index in range(len(frame))]
    sample = DataFrame({column: values for column, values in zip(
        ['温度', '压力', '流量', '浓度', '批次'],
        [[20 + index % 7 for index in range(1, 121)], [2 + index % 5 for index in range(1, 121)],
         [index % 11 for index in range(1, 121)], [1 + index % 3 for index in range(1, 121)],
         [f'A{index % 4}' for index in range(1, 121)]])})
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
                js(HELPERS)
                until('window.__uiReady()')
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
                    if name in {'pca', 'histogram', 'plot-builder', 'regression', 'capability'}:
                        js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('ui-sample'))?.click()")
                        until("document.querySelector('.pane-header h1')?.textContent === 'ui-sample'", limit=40)
                        until('window.__uiReady()')
                    if name in {'filter', 'find-replace', 'preferences', 'csv-import'}:
                        js("[...document.querySelectorAll('aside .sheet')].find(b => b.textContent.includes('ui-sample'))?.click()")
                        until("document.querySelector('.pane-header h1')?.textContent === 'ui-sample'", limit=40)
                        until('window.__uiReady()')
                    if name == 'doe-rsm':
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
                    if name == 'plot-builder':
                        until("!!document.querySelector('dialog[open] .plot-preview') || "
                              "!!document.querySelector('dialog[open] [role=alert]')", limit=40)
                    if name in {'regression', 'capability', 'pca'}:
                        if name == 'regression':
                            js("window.__uiSet('响应 Y', 0)")
                        if name == 'regression':
                            js("const list = [...document.querySelectorAll('dialog[open] select[multiple]')][0]; "
                               "list.options[0].selected = false; list.options[1].selected = list.options[2].selected = true; "
                               "list.dispatchEvent(new Event('change', {bubbles: true}))")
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
                        sleep(.35)
                    geometry = js(GEOMETRY)
                    extra = js(PREVIEW) if name == 'plot-builder' else {}
                    if name in {'histogram', 'regression', 'pca', 'capability'}:
                        geometry['focus'] = js('window.__uiFocus()')
                        geometry['narrow'] = js('window.__uiNarrow()')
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
                js("window.__ui.openGroup('分布图')")
                sleep(.05)
                js("window.__ui.run('直方图与分布拟合')")
                until("!!document.querySelector('dialog[open]')", limit=40)
                sleep(.35)
                narrow = js(GEOMETRY)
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
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = run(args.output, args.width, args.height, args.scene)
    # The Windows console is GBK; write the geometry report as UTF-8 instead.
    (args.output / 'geometry.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'geometry: {args.output / "geometry.json"} ({len(report)} scenes)')
