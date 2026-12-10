"""Capture Phase 3 close-out interactions in a real WebView2 window.

This is a focused evidence helper: it loads the production page with a
synthetic project containing a saved trend result, a multi-figure regression
result, and short/long report tables, then exercises the real chart-options
and table-menu controls.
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


def capture(window, path: Path) -> None:
    from System import Action

    tasks = []
    native = window.native
    native.Invoke(Action(lambda: tasks.append(
        native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot', '{}'))))
    content = json.loads(tasks[0].GetAwaiter().GetResult())
    path.write_bytes(b64decode(content['data']))


def run(output: Path, frontend: Path | None = None) -> dict:
    import webview
    import start_web
    from workspace_api import Workspace
    import pandas as pd

    output.mkdir(parents=True, exist_ok=True)
    project = output / 'closeout.dexpl'
    real_start = webview.start

    # Build the evidence project through the real Workspace APIs. The trend
    # result is saved and reopened so its standard PNG must come from the
    # stored payload, not from session caches or the current worksheet.
    workspace = Workspace()
    workspace._add({'Closeout': pd.DataFrame({
        'Time': pd.date_range('2026-01-01', periods=12, freq='h', tz='Asia/Shanghai'),
        'Small': [1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12.],
        'Large': [1000., 1200., 1100., 1400., 1300., 1600., 1500., 1800., 1700., 2000., 1900., 2200.],
        'X': list(range(1, 13)),
        'Y': [2., 4., 6., 8., 10., 12., 14., 16., 18., 20., 22., 24.],
        'Z': [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2],
    })})
    trend = workspace.create_time_trend_result(
        'Closeout', [1, 2], {'time_column': 'Time', 'mode': '双 Y 轴', 'assignments': '{"Large": 2}'})
    scatter = workspace.create_scatter_result('Closeout', 3, 4, 5, {'grid': True, 'show_legend': True})
    workspace.save_project(project)

    reopened = Workspace()
    reopened.open_project(project)
    trend_before = reopened.result_snapshot(trend)['png']
    trend_styled = reopened.update_chart_style(trend, {'title': '趋势样式验收', 'grid': False,
                                                        'y_min': 0, 'y_max': 15})
    assert reopened.result_snapshot(trend)['figure_editable'] is True
    assert trend_styled['png'] != trend_before
    reopened.save_project(project)

    original_init = start_web.Desktop.__init__

    def prepared_init(self, browser):
        original_init(self, browser)
        self._project_path = str(project)

    def choose_file(*args, **kwargs):
        return str(project)

    start_web.Desktop.__init__ = prepared_init
    start_web.Desktop._file = choose_file
    start_web.Desktop._can_discard = lambda self: True
    report = {}
    failures = []

    def start(**kwargs):
        window, = webview.windows
        js = window.evaluate_js

        def until(expression, limit=30):
            deadline = perf_counter() + limit
            while perf_counter() < deadline:
                if js(expression):
                    return
                sleep(.03)
            raise AssertionError(f'{expression}: {js("document.querySelector(%s)?.innerText" % json.dumps("footer"))}')

        def regression_images():
            js("window.__reviewImages = null; Promise.all([window.pywebview.api.result_snapshot(2),"
               "window.pywebview.api.result_figure(2,'observed'), window.pywebview.api.result_figure(2,'qq')])"
               ".then(([main,first,second])=>window.__reviewImages={main:main.png,kind:main.regression?.chart,first,second})")
            until('!!window.__reviewImages')
            return js('window.__reviewImages')

        def verify():
            try:
                window.events.loaded.wait(20)
                window.resize(1280, 760)
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'")

                # Open the evidence project through the real file menu so
                # the frontend loader populates datasets and result history.
                js("[...document.querySelectorAll('.menu-trigger')].find(el => el.textContent.trim() === '文件')?.click()")
                until("!!document.querySelector('.top-menu')")
                js("[...document.querySelectorAll('.menu-row .menu-command')].find(el => el.textContent.trim().startsWith('打开项目'))?.click()")
                until("!!document.querySelector('.grid-row .grid-cell')", limit=40)
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'", limit=40)
                until("[...document.querySelectorAll('aside .result-name')].some(el => el.textContent.includes('时间序列图'))", limit=40)
                report['result_titles'] = js("[...document.querySelectorAll('aside .result-name')].map(x => x.textContent)")
                assert report['result_titles'] == ['时间序列图', '散点图']

                # Trend result: the saved interactive chart must expose the
                # options dialog and keep the applied title/grid state.
                js("[...document.querySelectorAll('aside .sheet')].find(b => b.querySelector('.result-name')?.textContent.includes('时间序列图'))?.click()")
                until("document.querySelector('.result-heading h2')?.textContent.includes('时间序列图')")
                until("!!document.querySelector('.trend-plot canvas')")
                js("[...document.querySelectorAll('.result-heading button')].find(b => b.textContent.includes('图形选项'))?.click()")
                until("!!document.querySelector('dialog[open].chart-options-dialog')")
                sleep(.35)
                report['chart_modal_target'] = js("""(() => {
                  const d = document.querySelector('dialog[open].chart-options-dialog');
                  const other = [...document.querySelectorAll('aside .sheet')]
                    .find(b => b.querySelector('.result-name')?.textContent.includes('散点图'));
                  const r = other.getBoundingClientRect();
                  const hit = document.elementFromPoint(r.left + 8, r.top + r.height / 2);
                  return {modal: d.matches(':modal'), otherResultHit: other.contains(hit)};
                })()""")
                assert report['chart_modal_target'] == {'modal': True, 'otherResultHit': False}
                report['chart_dialog_drag'] = js("""(() => {
                  const d = document.querySelector('dialog[open].chart-options-dialog');
                  const title = d.querySelector('h2');
                  const r = title.getBoundingClientRect();
                  const x = Math.round(r.left + Math.min(80, r.width / 2));
                  const y = Math.round(r.top + r.height / 2);
                  const event = (type, clientX, clientY) => new PointerEvent(type,
                    {bubbles:true, pointerId:77, isPrimary:true, button:0, clientX, clientY});
                  title.dispatchEvent(event('pointerdown', x, y));
                  document.dispatchEvent(event('pointermove', innerWidth - 1, innerHeight - 1));
                  document.dispatchEvent(event('pointerup', innerWidth - 1, innerHeight - 1));
                  const box = d.getBoundingClientRect();
                  const tl = title.getBoundingClientRect();
                  const action = d.querySelector('button[type=submit]').getBoundingClientRect();
                  return {moved:d.hasAttribute('data-dialog-moved') || Math.abs(tl.left-r.left)>1 || Math.abs(tl.top-r.top)>1,
                    boxFits:box.top >= -1 && box.left >= -1 && box.bottom <= innerHeight+1 && box.right <= innerWidth+1,
                    actionVisible:action.bottom <= innerHeight+1 && action.right <= innerWidth+1,
                    top:box.top, bottom:box.bottom, height:innerHeight};
                })()""")
                assert all(report['chart_dialog_drag'][k] for k in ('moved', 'boxFits', 'actionVisible')), report['chart_dialog_drag']
                report['trend_options'] = js("""(() => {
                  const d = document.querySelector('dialog[open].chart-options-dialog');
                  const labels = [...d.querySelectorAll('label')].map(el => el.textContent.trim().replace(/\s+/g, ' '));
                  const title = d.querySelector('label input[type=text]')?.value ?? '';
                  return {labels, title, hasYAxisName: labels.some(t => t.startsWith('纵轴名')),
                          hasYBounds: labels.some(t => t.startsWith('y 下限'))};
                })()""")
                capture(window, output / 'trend-chart-options.png')
                js("const d = document.querySelector('dialog[open].chart-options-dialog');"
                   "const fields = [...d.querySelectorAll('label')];"
                   "const set = (name, value) => { const f = fields.find(el => el.textContent.trim().startsWith(name));"
                   " const i = f?.querySelector('input, select'); if (!i) throw new Error(name);"
                   " if (i.tagName === 'SELECT') { i.value = value; i.dispatchEvent(new Event('change', {bubbles: true})); }"
                   " else { const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
                   " s.call(i, String(value)); i.dispatchEvent(new Event('input', {bubbles: true})); } };"
                   "set('y 下限', 0); set('y 上限', 15); set('标记形状', 'diamond'); set('线型', 'dashed');"
                   "set('颜色', '#123456');"
                   "document.querySelector('dialog[open] button[type=submit]')?.click()")
                until("!document.querySelector('dialog[open].chart-options-dialog')")
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'")
                report['trend_after_apply'] = js("""(() => {
                  const node = document.querySelector('.trend-plot');
                  return {count: document.querySelectorAll('aside .result-name').length,
                          title: [...document.querySelectorAll('.result-heading h2')].map(x => x.textContent),
                          rendered: node?.dataset.ready === 'true'};
                })()""")
                # pywebview turns a returned Promise into a blocking round
                # trip, so stash the resolved JSON before reading it.
                js("window.__trendSnapshot = null; window.pywebview.api.result_snapshot(0).then(x => { window.__trendSnapshot = x; })")
                until("!!window.__trendSnapshot", limit=20)
                snapshot = js("window.__trendSnapshot")
                report['trend_persisted_style'] = snapshot.get('chart_style') if isinstance(snapshot, dict) else None
                # The snapshot PNG is the persisted standard image that PDF,
                # multi-figure layout and direct export use.
                if isinstance(snapshot, dict) and snapshot.get('png'):
                    standard = output / 'trend-standard.png'
                    standard.write_bytes(b64decode(snapshot['png']))
                    report['trend_standard_png'] = {
                        'bytes': standard.stat().st_size,
                        'changed': snapshot['png'] != trend_before,
                    }
                # Export the updated trend through the real current-view
                # action and verify the file is a PNG without adding results.
                project_before = (output / 'trend-export.png')
                export_saved = start_web.Desktop._file
                start_web.Desktop._file = lambda *args, **kwargs: str(project_before)
                js("[...document.querySelectorAll('.result-heading button')].find(b => b.textContent.trim() === '导出当前视图')?.click()")
                deadline = perf_counter() + 20
                while perf_counter() < deadline and not project_before.exists():
                    sleep(.05)
                start_web.Desktop._file = export_saved
                report['trend_export'] = {
                    'exists': project_before.exists(),
                    'bytes': project_before.stat().st_size if project_before.exists() else 0,
                    'result_count': js("document.querySelectorAll('aside .result-name').length"),
                }

                # Scatter: change title and marker through the real dialog,
                # then verify the live view, export, and persisted count.
                js("[...document.querySelectorAll('aside .sheet')].find(b => b.querySelector('.result-name')?.textContent.includes('散点图'))?.click()")
                until("document.querySelector('.result-heading h2')?.textContent.includes('散点图')")
                until("!!document.querySelector('.scatter canvas')")
                js("[...document.querySelectorAll('.result-heading button')].find(b => b.textContent.includes('图形选项'))?.click()")
                until("!!document.querySelector('dialog[open].chart-options-dialog')")
                report['scatter_initial_flags'] = js("""Object.fromEntries(
                  [...document.querySelectorAll('dialog[open].chart-options-dialog label.checkbox')]
                  .map(label => [label.textContent.trim(), label.querySelector('input').checked]))""")
                assert report['scatter_initial_flags']['显示图例'] and report['scatter_initial_flags']['显示网格']
                js("const d = document.querySelector('dialog[open].chart-options-dialog');"
                   "const fields = [...d.querySelectorAll('label')];"
                   "const set = (name, value) => { const f = fields.find(el => el.textContent.trim().startsWith(name));"
                   " const i = f?.querySelector('input, select'); if (!i) throw new Error(name);"
                   " if (i.tagName === 'SELECT') { i.value = value; i.dispatchEvent(new Event('change', {bubbles: true})); }"
                   " else { const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
                   " s.call(i, String(value)); i.dispatchEvent(new Event('input', {bubbles: true})); } };"
                   "set('标题', '散点标题验收'); set('标记形状', 'rect');"
                   "document.querySelector('dialog[open] button[type=submit]')?.click()")
                until("!document.querySelector('dialog[open].chart-options-dialog')")
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'")
                report['scatter_title_after_apply'] = js("document.querySelector('.result-heading h2')?.textContent")
                scatter_png = output / 'scatter-export.png'
                export_saved = start_web.Desktop._file
                start_web.Desktop._file = lambda *args, **kwargs: str(scatter_png)
                js("[...document.querySelectorAll('.result-heading button')].find(b => b.textContent.trim() === '导出当前视图')?.click()")
                deadline = perf_counter() + 20
                while perf_counter() < deadline and not scatter_png.exists():
                    sleep(.05)
                start_web.Desktop._file = export_saved
                report['scatter_after_apply'] = {
                    'count': js("document.querySelectorAll('aside .result-name').length"),
                    'exportExists': scatter_png.exists(),
                    'exportBytes': scatter_png.stat().st_size if scatter_png.exists() else 0,
                }
                js("window.__scatterSnapshot = null; window.pywebview.api.result_snapshot(1).then(x => { window.__scatterSnapshot = x; })")
                until("!!window.__scatterSnapshot", limit=20)
                snapshot = js("window.__scatterSnapshot")
                report['scatter_persisted_style'] = snapshot.get('chart_style') if isinstance(snapshot, dict) else None
                if isinstance(snapshot, dict) and snapshot.get('png'):
                    standard = output / 'scatter-standard.png'
                    standard.write_bytes(b64decode(snapshot['png']))
                    report['scatter_standard_png'] = {'bytes': standard.stat().st_size}

                # Build the editable regression gallery through the real
                # analysis dialog in this session. Reopening a saved
                # Matplotlib gallery has no fit cache and no edit entry.
                js("[...document.querySelectorAll('.menu-trigger')].find(el => el.textContent.trim() === '统计')?.click()")
                until("!!document.querySelector('.top-menu')")
                js("[...document.querySelectorAll('.menu-row .menu-command')].find(el => el.textContent.trim().startsWith('回归分析'))?.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}))")
                sleep(.15)
                js("[...document.querySelectorAll('.menu-row .menu-command')].find(el => el.textContent.trim().startsWith('完整回归分析'))?.click()")
                until("!!document.querySelector('dialog[open]')", limit=40)
                js("""(() => {
                  const pick = (role, values) => {
                    const root = document.querySelector('dialog[open] [data-phase3-picker]');
                    const headings = [...root.querySelectorAll('[data-picker-role]')];
                    headings.find(b => b.textContent.includes(role))?.click();
                    const list = root.querySelector('[data-picker-library]');
                    for (const option of list.options) option.selected = values.includes(option.textContent);
                    list.dispatchEvent(new Event('change', {bubbles: true}));
                    root.querySelector('[data-picker-assign]').click();
                  };
                  pick('响应 Y', ['C5 · Y · float64']);
                  pick('解释变量', ['C4 · X · int64', 'C6 · Z · int64']);
                })()""")
                js("document.querySelector('dialog[open] [data-multi-chart-toggle]')?.click()")
                until("!!document.querySelector('dialog[open] [data-multi-kind=observed]')", limit=20)
                js("document.querySelector('dialog[open] [data-multi-kind=observed]')?.click()")
                js("document.querySelector('dialog[open] [data-multi-kind=qq]')?.click()")
                until("document.querySelector('dialog[open] [data-multi-kind=observed]')?.checked && document.querySelector('dialog[open] [data-multi-kind=qq]')?.checked", limit=20)
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '运行')?.click()")
                until("!document.querySelector('dialog[open]')", limit=60)
                until("document.querySelector('.result-heading h2')?.textContent.includes('回归')", limit=60)
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'", limit=60)

                # Multi-figure gallery: select the second figure, edit it,
                # then confirm the selection does not jump back.
                js("[...document.querySelectorAll('aside .sheet')].filter(b => b.querySelector('.result-name')).at(-1)?.click()")
                until("document.querySelector('.result-heading h2')?.textContent.includes('回归')")
                until("!!document.querySelector('[data-saved-figures] img')")
                until("document.querySelectorAll('[data-saved-figure]').length >= 2")
                js("[...document.querySelectorAll('[data-saved-figure]')].find(b => b.dataset.figureId === 'qq')?.click()")
                until("document.querySelector('[data-saved-figure][aria-pressed=true]')?.dataset.figureId === 'qq'")
                until("!!document.querySelector('[data-edit-saved-figure]')")
                js("document.querySelector('[data-edit-saved-figure]')?.click()")
                until("!!document.querySelector('dialog[open].chart-options-dialog')")
                sleep(.3)
                report['gallery_options'] = js("""(() => {
                  const d = document.querySelector('dialog[open].chart-options-dialog');
                  return {labels: [...d.querySelectorAll('label')].map(el => el.textContent.trim().replace(/\s+/g, ' '))};
                })()""")
                capture(window, output / 'gallery-chart-options.png')
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '取消')?.click()")
                until("!document.querySelector('dialog[open].chart-options-dialog')")
                report['gallery_selection_after_cancel'] = js(
                    "document.querySelector('[data-saved-figure][aria-pressed=true]')?.dataset.figureId")
                assert report['gallery_selection_after_cancel'] == 'qq'

                # Editing the first archived figure must not replace a different live chart.
                js("document.querySelector('[data-figure-view=live]').click()")
                js("const selector = [...document.querySelectorAll('select')].find(e => "
                   "e.closest('label')?.textContent.trim().startsWith('诊断图') && e.querySelector('option[value=sequence]'));"
                   "selector.value='sequence'; selector.dispatchEvent(new Event('change', {bubbles:true}));")
                until("[...document.querySelectorAll('select')].some(e => e.value === 'sequence' && !e.disabled)")
                before = regression_images()
                assert before['kind'] == 'sequence' and before['main'] != before['first']
                js("document.querySelector('[data-figure-view=saved]').click()")
                js("document.querySelector('[data-figure-id=observed]').click()")
                until("document.querySelector('[data-saved-figure][aria-pressed=true]')?.dataset.figureId === 'observed'")
                js("document.querySelector('[data-edit-saved-figure]').click()")
                until("!!document.querySelector('dialog[open].chart-options-dialog')")
                js("const d = document.querySelector('dialog[open].chart-options-dialog');"
                   "const title = d.querySelector('label input[type=text]'); title.value='仅编辑归档观测图';"
                   "title.dispatchEvent(new Event('input',{bubbles:true})); d.querySelector('button[type=submit]').click();")
                until("!document.querySelector('dialog[open].chart-options-dialog')")
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'")
                after = regression_images()
                report['archive_edit_isolated'] = {
                    'live_unchanged': before['main'] == after['main'] and after['kind'] == 'sequence',
                    'archived_target_updated': before['first'] != after['first'],
                    'archived_sibling_unchanged': before['second'] == after['second'],
                    'selected': js("document.querySelector('[data-saved-figure][aria-pressed=true]')?.dataset.figureId"),
                }
                assert report['archive_edit_isolated'] == {
                    'live_unchanged': True, 'archived_target_updated': True, 'archived_sibling_unchanged': True,
                    'selected': 'observed',
                }, report['archive_edit_isolated']

                archive_png = output / 'gallery-observed-export.png'
                original_chooser = start_web.Desktop._file
                try:
                    start_web.Desktop._file = lambda *args, **kwargs: str(archive_png)
                    until("!!document.querySelector('[data-export-saved-figure]:not(:disabled)')")
                    js("document.querySelector('[data-export-saved-figure]').click()")
                    deadline = perf_counter() + 15
                    while perf_counter() < deadline and not archive_png.exists():
                        sleep(.05)
                finally:
                    start_web.Desktop._file = original_chooser
                report['archive_export_matches'] = archive_png.read_bytes() == b64decode(after['first'])
                assert report['archive_export_matches']

                js("[...document.querySelectorAll('.menu-trigger')].find(el => el.textContent.trim() === '文件')?.click()")
                until("!!document.querySelector('.top-menu')")
                js("[...document.querySelectorAll('.menu-row .menu-command')].find(el => el.textContent.trim() === '保存')?.click()")
                until("document.querySelector('footer [role=status]')?.innerText.includes('工程已保存')", limit=25)
                restored = Workspace()
                restored.open_project(project)
                report['archive_reopen_matches'] = restored.result_figure(2, 'observed') == archive_png.read_bytes()
                assert report['archive_reopen_matches']

                # Report tables: open the first table menu and record whether
                # its button is aligned with the rendered table edge.
                def measure_table_menu(name):
                    js(f"document.querySelectorAll('.report-table .table-actions-toggle')[{name}]?.click()")
                    until("!!document.querySelector('.table-action-menu')")
                    sleep(.25)
                    return js("""(() => {
                      const roots = [...document.querySelectorAll('.report-table')];
                      const root = roots.find(el => el.querySelector('.table-action-menu')) ?? roots[0];
                      const table = root.querySelector('table');
                      const button = root.querySelector('.table-actions-toggle');
                      const menu = root.querySelector('.table-action-menu');
                      const tr = table.getBoundingClientRect(), br = button.getBoundingClientRect();
                      return {
                        items: [...menu.querySelectorAll('button')].map(b => b.textContent.trim()),
                        tableRight: Math.round(tr.right), buttonRight: Math.round(br.right),
                        delta: Math.round(br.right - tr.right),
                        tableWidth: Math.round(tr.width), buttonWidth: Math.round(br.width),
                      };
                    })()""")

                report['table_menu'] = measure_table_menu(0)
                capture(window, output / 'report-table-menu.png')
                js("document.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
                sleep(.2)
                report['table_menu_closed'] = js("!document.querySelector('.table-action-menu')")
                table_count = js("document.querySelectorAll('.report-table table').length")
                report['table_count'] = table_count
                if table_count > 1:
                    # The widest rendered table is the long-table layout;
                    # selecting it by menu index avoids assuming block order.
                    widths = js("[...document.querySelectorAll('.report-table table')].map(t => Math.round(t.getBoundingClientRect().width))")
                    widest = widths.index(max(widths))
                    report['long_table_widths'] = widths
                    report['long_table_menu'] = measure_table_menu(widest)
                    capture(window, output / 'report-long-table-menu.png')
                    js("document.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
                    sleep(.2)
            except Exception as error:
                failures.append(error)
            finally:
                window.destroy()

        real_start(verify, **kwargs)

    webview.start = start
    if frontend is None:
        start_web.main()
    else:
        from unittest.mock import patch

        built_path = ROOT / 'web-ui' / 'dist' / 'index.html'
        read_text = Path.read_text
        with patch.object(Path, 'read_text', lambda path, *args, **kwargs: read_text(
                frontend if path == built_path else path, *args, **kwargs)):
            start_web.main()
    if failures:
        raise failures[0]
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, help='Use an already-built index.html outside the checkout.')
    args = parser.parse_args()
    result = run(args.output, args.frontend)
    (args.output / 'closeout.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
