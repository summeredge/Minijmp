"""Verify worksheet keyboard, view restore, display settings and menu focus in WebView2."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'code'))

HELPERS = r"""
window.__ux = {
  top(label) { return [...document.querySelectorAll('.menu-trigger')].find(el => el.textContent.trim() === label) },
  openTop(label) { const t = this.top(label); if (!t) throw new Error('top ' + label); t.click() },
  group(label) {
    const row = [...document.querySelectorAll('.menu-row .menu-command')]
      .find(el => el.textContent.trim().startsWith(label));
    if (!row) throw new Error('group ' + label);
    row.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));
  },
  run(label) {
    const matches = [...document.querySelectorAll('.menu-row .menu-command')]
      .filter(el => el.textContent.trim().startsWith(label));
    const b = matches[matches.length - 1];
    if (!b) throw new Error('command ' + label); b.click();
  },
  sheet(name) {
    const b = [...document.querySelectorAll('aside .sheet')]
      .find(el => el.textContent.trim().startsWith(name));
    if (!b) throw new Error('sheet ' + name); b.click();
  },
  scroll() { return document.querySelector('.grid-scroller') },
  key(key, options = {}) {
    const target = this.scroll();
    target.focus({preventScroll: true});
    target.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true, ...options}));
  },
  pointer(row, column) {
    const cell = [...document.querySelectorAll('.grid-row .grid-cell')]
      .find(el => Number(el.closest('.grid-row').getAttribute('aria-rowindex')) === row + 2
        && Number(el.getAttribute('aria-colindex')) === column + 2);
    if (!cell) throw new Error('cell ' + row + ',' + column);
    cell.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, button: 0, buttons: 1}));
  },
  selection() {
    const cells = [...document.querySelectorAll('.grid-cell.selected')].map(el => ({
      row: Number(el.closest('.grid-row').getAttribute('aria-rowindex')) - 2,
      column: Number(el.getAttribute('aria-colindex')) - 2,
      text: el.textContent.trim(),
    })).sort((a, b) => a.row - b.row || a.column - b.column);
    const scroller = this.scroll();
    return {cells, active: document.activeElement?.className ?? '', scrollTop: scroller?.scrollTop ?? 0,
            scrollLeft: scroller?.scrollLeft ?? 0};
  },
  text(row, column) {
    const cell = [...document.querySelectorAll('.grid-row .grid-cell')]
      .find(el => Number(el.closest('.grid-row').getAttribute('aria-rowindex')) === row + 2
        && Number(el.getAttribute('aria-colindex')) === column + 2);
    return cell?.textContent.trim() ?? null;
  },
  set(label, value) {
    const d = document.querySelector('dialog[open]');
    const field = [...d.querySelectorAll('label')].find(el => el.textContent.trim().startsWith(label));
    if (!field) throw new Error('field ' + label);
    const control = field.querySelector('select, input');
    control.value = String(value);
    control.dispatchEvent(new Event('input', {bubbles: true}));
    control.dispatchEvent(new Event('change', {bubbles: true}));
  },
  runDialog() {
    const d = document.querySelector('dialog[open]');
    [...d.querySelectorAll('button')].find(b => b.textContent.trim() === '运行').click();
  },
  canvas() {
    const c = document.querySelector('.scatter canvas');
    if (!c) return null;
    const s = c.toDataURL();
    let hash = 2166136261;
    for (let i = 0; i < s.length; i += 97) { hash ^= s.charCodeAt(i); hash = Math.imul(hash, 16777619) }
    return {hash: hash >>> 0, length: s.length,
            title: document.querySelector('.result-heading h2')?.textContent.trim(),
            source: document.querySelector('.result-heading p')?.textContent.trim()};
  },
  labels() {
    const d = document.querySelector('dialog[open]');
    return d ? [...d.querySelectorAll('label')].map(el => el.textContent.trim()) : [];
  },
  check(label) {
    const d = document.querySelector('dialog[open]');
    const field = [...d.querySelectorAll('label')].find(el => el.textContent.trim().startsWith(label));
    if (!field) throw new Error('field ' + label);
    const box = field.querySelector('input[type=checkbox]');
    if (!box) throw new Error('checkbox ' + label);
    if (!box.checked) box.click();
  },
  inputValue(label) {
    const d = document.querySelector('dialog[open]');
    const field = [...d.querySelectorAll('label')].find(el => el.textContent.trim().startsWith(label));
    return field?.querySelector('input, select')?.value ?? null;
  },
}
window.__uxReady = () => document.querySelector('footer [role=status]')?.innerText === '就绪'
"""


def run(output: Path) -> dict:
    import pandas as pd
    import webview
    import start_web
    from worksheet_io import write_project_file

    output.mkdir(parents=True, exist_ok=True)
    project = output / 'ux-behavior.dexpl'
    custom_csv = output / 'custom-import.csv'
    custom_csv.write_text('junk|junk\ncode|serial\n001234567890|00042\n007|00099\n',
                          encoding='utf-16')
    one = pd.DataFrame({'A': list(range(1, 41)), 'B': [1234.5678] + [2.0] * 39})
    two = pd.DataFrame({'C': list(range(101, 141)), 'D': list(range(201, 241))})
    write_project_file(project, {'One': {'table': one, 'meta': {}},
                                 'Two': {'table': two, 'meta': {}}})
    report = {}
    real_start = webview.start

    def choose_path(self, filters, *args, **kwargs):
        text = filters if isinstance(filters, str) else ' '.join(map(str, filters))
        if 'csv' in text.lower():
            return str(custom_csv)
        return str(project) if 'dexpl' in text.lower() else None

    start_web.Desktop._file = lambda *args, **kwargs: choose_path(*args, **kwargs)
    start_web.Desktop._can_discard = lambda self: True

    def start(**kwargs):
        window, = webview.windows
        js = window.evaluate_js

        def until(expression, limit=25):
            deadline = perf_counter() + limit
            while perf_counter() < deadline:
                if js(expression):
                    return
                sleep(.03)
            raise AssertionError(expression)

        def verify():
            try:
                window.events.loaded.wait(20)
                window.resize(1266, 746)
                js(HELPERS)
                until('window.__uxReady()')
                js("window.__ux.openTop('文件')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.run('打开项目')")
                until("!!document.querySelector('.grid-row .grid-cell')", limit=40)
                until('window.__uxReady()')
                print('opened', flush=True)

                js("window.__ux.sheet('One')")
                until("document.querySelector('.pane-header h1')?.textContent === 'One'")
                until('window.__uxReady()')
                js("window.__ux.pointer(0, 0)")
                js("window.__ux.key('ArrowDown')")
                js("window.__ux.key('ArrowRight', {shiftKey: true})")
                report['arrows'] = js('window.__ux.selection()')
                print('arrows', report['arrows'], flush=True)

                js("window.__ux.key('9')")
                until("!!document.querySelector('.cell-editor')")
                js("const e=document.querySelector('.cell-editor'); e.value='9'; e.dispatchEvent(new Event('input',{bubbles:true}));"
                   "e.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true}))")
                until("!document.querySelector('.cell-editor')")
                until("window.__ux.text(1,1) === '9'", limit=30)
                report['tabEdit'] = {'text': js('window.__ux.text(1,1)'), 'selection': js('window.__ux.selection()')}
                print('edited', report['tabEdit'], flush=True)

                js("window.__ux.key('ArrowDown'); window.__ux.key('ArrowDown'); window.__ux.key('ArrowRight')")
                js("window.__ux.scroll().scrollTop = 140")
                report['beforeSwitch'] = js('window.__ux.selection()')
                print('before switch', report['beforeSwitch'], flush=True)
                js("window.__ux.sheet('Two')")
                until("document.querySelector('.pane-header h1')?.textContent === 'Two'")
                until('window.__uxReady()')
                js("window.__ux.pointer(5, 1); window.__ux.scroll().scrollTop = 320")
                js("window.__ux.sheet('One')")
                until("document.querySelector('.pane-header h1')?.textContent === 'One'")
                until('window.__uxReady()')
                sleep(.3)
                report['restored'] = js('window.__ux.selection()')
                print('restored', report['restored'], flush=True)
                js("window.__ux.key('7')")
                until("!!document.querySelector('.cell-editor')")
                js("document.querySelector('.cell-editor').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))")
                until("!document.querySelector('.cell-editor')")
                report['cancelEdit'] = js('window.__ux.text(3,1)')
                print('cancel edit', report['cancelEdit'], flush=True)
                js("window.__ux.openTop('视图')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.run('查看统计结果')")
                until("!!document.querySelector('.result-empty')")
                js("[...document.querySelectorAll('.pane-tabs button')].find(b => b.textContent.trim() === '数据').click()")
                until("!!document.querySelector('.grid-row .grid-cell')")
                sleep(.2)
                report['panelRestore'] = js('window.__ux.selection()')
                print('panel restore', report['panelRestore'], flush=True)

                js("window.__ux.openTop('编辑')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.run('首选项')")
                until("!!document.querySelector('dialog[open]')")
                js("const d=document.querySelector('dialog[open]'); const f=[...d.querySelectorAll('label')]"
                   ".find(el=>el.textContent.trim().startsWith('小数显示位数')).querySelector('input');"
                   "f.value='2'; f.dispatchEvent(new Event('input',{bubbles:true})); f.dispatchEvent(new Event('change',{bubbles:true}));"
                   "const t=[...d.querySelectorAll('label')].find(el=>el.textContent.trim().startsWith('显示千分位')).querySelector('input');"
                   "if(!t.checked) t.click();")
                js("[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent.trim()==='关闭').click()")
                until("!document.querySelector('dialog[open]')")
                until('window.__uxReady()')
                report['formatted'] = js('window.__ux.text(0,1)')
                print('formatted', report['formatted'], flush=True)

                js("window.__ux.top('文件').focus()")
                js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
                report['menuRight'] = js('document.activeElement?.textContent.trim()')
                js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}))")
                until("document.activeElement?.classList.contains('menu-command')")
                report['menuDown'] = js('document.activeElement?.textContent.trim()')
                js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
                sleep(.1)
                report['submenuFocus'] = js('({inMenu: !!document.activeElement?.closest("[role=menu]"), text: document.activeElement?.textContent.trim()})')
                js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                report['escapeFocus'] = js('document.activeElement?.textContent.trim()')
                print('menu', report['escapeFocus'], flush=True)
                js("window.__ux.openTop('文件')")
                until("!!document.querySelector('.top-menu')")
                js("const b=[...document.querySelectorAll('.menu-command')]"
                   ".find(el=>el.textContent.trim().startsWith('导入')); b.focus();"
                   "b.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
                sleep(.15)
                report['submenuFocus'] = js("({inSubmenu: !!document.activeElement?.closest('.submenu'), text: document.activeElement?.textContent.trim()})")
                js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                (output / 'behavior.json').write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

                print('view menu', flush=True)
                js("window.__ux.openTop('视图')")
                print('view opened', flush=True)
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.run('查看统计结果')")
                print('view ran', flush=True)
                sleep(.15)
                report['emptyResult'] = js("({empty: !!document.querySelector('.result-empty'), title: document.querySelector('.result-heading h2')?.textContent.trim()})")
                print('view checked', report['emptyResult'], flush=True)

                def scatter(sheet):
                    js(f"window.__ux.sheet('{sheet}')")
                    until(f"document.querySelector('.pane-header h1')?.textContent === '{sheet}'")
                    until('window.__uxReady()')
                    js("window.__ux.openTop('图形')")
                    until("!!document.querySelector('.top-menu')")
                    js("window.__ux.group('关系图')")
                    sleep(.05)
                    js("window.__ux.run('散点图')")
                    until("!!document.querySelector('dialog[open]')")
                    js("window.__ux.set('X 列', 0); window.__ux.set('Y 列', 1); window.__ux.runDialog()")
                    until("!document.querySelector('dialog[open]')", limit=60)
                    until("document.querySelector('.scatter canvas') && document.querySelector('.scatter')?.dataset.ready === 'true'", limit=60)
                    sleep(.2)

                scatter('One')
                report['scatterA'] = js('window.__ux.canvas()')
                print('scatter A', report['scatterA'], flush=True)
                scatter('Two')
                report['scatterB'] = js('window.__ux.canvas()')
                print('scatter B', report['scatterB'], flush=True)
                js("[...document.querySelectorAll('aside .result-name')].filter(el => el.textContent.trim() === '散点图')[0].closest('button').click()")
                sleep(.25)
                until("document.querySelector('.scatter')?.dataset.ready === 'true'", limit=30)
                report['scatterA2'] = js('window.__ux.canvas()')
                print('scatter A2', report['scatterA2'], flush=True)
                report['exportLabel'] = js("(() => { const b=[...document.querySelectorAll('.result-actions button')]"
                   ".find(el => el.textContent.trim().startsWith('导出'));"
                   "return b ? {text: b.textContent.trim(), title: b.title} : null })()")

                js("window.__ux.sheet('One')")
                until('window.__uxReady()')
                js("window.__ux.openTop('质量')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.group('控制图')")
                sleep(.05)
                js("window.__ux.group('子组控制图')")
                sleep(.05)
                js("window.__ux.run('控制图 Xbar-R')")
                until("!!document.querySelector('dialog[open]')")
                report['spcDefault'] = js('window.__ux.labels()')
                js("window.__ux.check('启用阶段对比')")
                sleep(.15)
                report['spcPhase'] = js('window.__ux.labels()')
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '取消').click()")
                until("!document.querySelector('dialog[open]')")

                js("window.__ux.openTop('文件')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.group('导入')")
                sleep(.05)
                js("window.__ux.run('高级导入')")
                until("!!document.querySelector('dialog[open]')")
                js("window.__ux.set('编码', 'custom')")
                until("[...document.querySelectorAll('dialog[open] label')].some(el => el.textContent.trim().startsWith('自定义编码'))")
                js("window.__ux.set('自定义编码', 'utf-16')")
                js("window.__ux.set('分隔符', 'custom')")
                until("[...document.querySelectorAll('dialog[open] label')].some(el => el.textContent.trim().startsWith('自定义分隔符'))")
                js("window.__ux.set('自定义分隔符', '|')")
                js("window.__ux.set('表头', 'custom')")
                until("[...document.querySelectorAll('dialog[open] label')].some(el => el.textContent.trim().startsWith('表头行号'))")
                js("window.__ux.set('表头行号', 2); window.__ux.check('数字按文本读取')")
                until("document.querySelector('dialog[open] .report-table th')?.textContent.trim() === 'code'", limit=30)
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '导入').click()")
                until("!document.querySelector('dialog[open]')", limit=60)
                until('window.__uxReady()', limit=60)
                js("window.__ux.sheet('custom-import')")
                until("document.querySelector('.pane-header h1')?.textContent === 'custom-import'", limit=30)
                until('window.__uxReady()')
                report['advancedCsv'] = {
                    'headers': js("[...document.querySelectorAll('.grid-header .grid-cell')].slice(0,2).map(el=>el.textContent.trim())"),
                    'first': js('window.__ux.text(0,0)'),
                    'second': js('window.__ux.text(1,1)'),
                }
                print('csv', report['advancedCsv'], flush=True)
                js("window.__ux.openTop('编辑')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.run('首选项')")
                until("!!document.querySelector('dialog[open] .primary')")
                report['tokens'] = js("(() => { const root=document.documentElement;"
                   "root.dataset.theme='dark';"
                   "const b=document.createElement('button'); b.className='primary'; document.body.appendChild(b);"
                   "const primary=getComputedStyle(b);"
                   "const dark={color: primary.color, background: primary.backgroundColor};"
                   "b.remove();"
                   "root.dataset.theme='light';"
                   "const input=getComputedStyle(document.querySelector('dialog[open] input'));"
                   "const control={border: input.borderTopColor};"
                   "return {dark, control} })()")
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '关闭').click()")
                until("!document.querySelector('dialog[open]')")
                print('tokens', report['tokens'], flush=True)
                print('spc', report['spcDefault'], report['spcPhase'], flush=True)

                js("window.__ux.openTop('统计')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.group('时间序列分析')")
                sleep(.05)
                js("window.__ux.run('时间序列分析')")
                until("!!document.querySelector('dialog[open]')")
                report['timeDefault'] = js('window.__ux.labels()')
                js("window.__ux.set('分析方法', 'moving_average')")
                sleep(.15)
                report['timeMoving'] = js('window.__ux.labels()')
                js("window.__ux.set('分析方法', 'correlation')")
                sleep(.15)
                report['timeCorrelation'] = js('window.__ux.labels()')
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '取消').click()")
                until("!document.querySelector('dialog[open]')")
                print('time', report['timeDefault'], report['timeMoving'], report['timeCorrelation'], flush=True)

                js("window.__ux.sheet('One')")
                until('window.__uxReady()')
                js("window.__ux.openTop('质量')")
                until("!!document.querySelector('.top-menu')")
                js("window.__ux.group('过程能力分析')")
                sleep(.05)
                js("window.__ux.run('正态过程能力')")
                until("!!document.querySelector('dialog[open]')")
                js("window.__ux.set('测量列', 0); window.__ux.set('规格下限 LSL', 20);"
                   "window.__ux.set('规格上限 USL', 10); window.__ux.runDialog()")
                until("!!document.querySelector('dialog[open] .analysis-error')", limit=40)
                report['analysisFailure'] = {
                    'error': js("document.querySelector('.analysis-error').textContent.trim()"),
                    'lsl': js("window.__ux.inputValue('规格下限 LSL')"),
                    'usl': js("window.__ux.inputValue('规格上限 USL')"),
                }
                print('failure', report['analysisFailure'], flush=True)
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '取消').click()")
                until("!document.querySelector('dialog[open]')")
                (output / 'behavior.json').write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            finally:
                js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                print('destroying', flush=True)
                window.destroy()

        real_start(verify, **kwargs)

    webview.start = start
    start_web.main()
    return report


if __name__ == '__main__':
    args = sys.argv[1:]
    output = Path(args[0]) if args else ROOT / 'docs' / 'review' / 'v2-ui-redesign' / 'ux-behavior'
    result = run(output)
    (output / 'behavior.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
