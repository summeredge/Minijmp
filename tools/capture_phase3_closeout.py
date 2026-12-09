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


def run(output: Path) -> dict:
    import webview
    import start_web
    from workspace_api import Workspace
    import pandas as pd
    from worksheet_io import write_project_file

    output.mkdir(parents=True, exist_ok=True)
    project = output / 'closeout.dexpl'
    real_start = webview.start

    # Build the evidence project through the real Workspace APIs. The trend
    # result is saved and reopened so its standard PNG must come from the
    # stored payload, not from session caches or the current worksheet.
    workspace = Workspace()
    workspace._add({'Closeout': pd.DataFrame({
        'Time': pd.date_range('2026-01-01', periods=12, freq='h', tz='Asia/Shanghai'),
        'A': [1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12.],
        'B': [50., 60., 55., 70., 65., 80., 75., 90., 85., 100., 95., 110.],
        'X': list(range(1, 13)),
        'Y': [2., 4., 6., 8., 10., 12., 14., 16., 18., 20., 22., 24.],
        'Z': [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2],
    })})
    trend = workspace.create_time_trend_result(
        'Closeout', [1, 2], {'time_column': 'Time', 'mode': '双 Y 轴', 'assignments': '{"B": 2}'})
    workspace.save_project(project)

    reopened = Workspace()
    reopened.open_project(project)
    trend_before = reopened.result_snapshot(trend)['png']
    trend_styled = reopened.update_chart_style(trend, {'title': '趋势样式验收', 'grid': False})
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

                # Trend result: the saved interactive chart must expose the
                # options dialog and keep the applied title/grid state.
                js("[...document.querySelectorAll('aside .sheet')].find(b => b.querySelector('.result-name')?.textContent.includes('时间序列图'))?.click()")
                until("document.querySelector('.result-heading h2')?.textContent.includes('时间序列图')")
                until("!!document.querySelector('.trend-plot canvas')")
                js("[...document.querySelectorAll('.result-heading button')].find(b => b.textContent.includes('图形选项'))?.click()")
                until("!!document.querySelector('dialog[open].chart-options-dialog')")
                sleep(.35)
                report['trend_options'] = js("""(() => {
                  const d = document.querySelector('dialog[open].chart-options-dialog');
                  const labels = [...d.querySelectorAll('label')].map(el => el.textContent.trim().replace(/\s+/g, ' '));
                  const title = d.querySelector('label input[type=text]')?.value ?? '';
                  return {labels, title, hasYAxisName: labels.some(t => t.startsWith('纵轴名')),
                          hasYBounds: labels.some(t => t.startsWith('y 下限'))};
                })()""")
                capture(window, output / 'trend-chart-options.png')
                js("[...document.querySelectorAll('dialog[open] button')].find(b => b.textContent.trim() === '取消')?.click()")
                until("!document.querySelector('dialog[open].chart-options-dialog')")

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
            finally:
                window.destroy()

        real_start(verify, **kwargs)

    webview.start = start
    start_web.main()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    (args.output / 'closeout.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
