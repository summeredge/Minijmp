"""运行真实 WebView2，并用合成数据验证桌面入口和 JS 桥。"""
import argparse
import csv
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter, sleep
import traceback

from smoke_launch import process_tree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def generate_csv(path, rows, columns):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(f'列{i + 1}' for i in range(columns))
        for index in range(rows):
            values = (index + 1, date(2020, 1, 1) + timedelta(days=index % 365),
                      f'类别{index % 8}', '' if index % 97 == 0 else round((index % 1000) / 10, 1),
                      '' if index % 113 == 0 else f'样本-{index % 100}')
            writer.writerow(values[i % 5] for i in range(columns))


def run(screenshot, large_scatter, large_trend=False, *, skip_system_clipboard=False):
    imports_started = perf_counter()
    import webview
    import start_web
    import_seconds = perf_counter() - imports_started

    elapsed = {'system_clipboard_skipped': skip_system_clipboard}
    failures = []
    real_start = webview.start
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        data, project, report = (root / name for name in ('demo.csv', 'demo.dexpl', 'report.txt'))
        generate_csv(data, 100_000, 20)
        paths = [data, report, project, project]
        if large_scatter:
            import numpy as np
            import pandas as pd

            xy = pd.DataFrame({'X': np.arange(250_000), 'Y': np.random.default_rng(20261126).normal(size=250_000)})
            source = root / 'large-scatter.csv'
            xy.to_csv(source, index=False)
            paths.append(source)
        multivariate = root / 'multivariate.csv'
        rows = ('1,5,6\n', '4,4,2\n', '2,7,4\n', '6,1,9\n', '7,2,1\n', '3,8,4\n')
        multivariate.write_text('A,B,C\n' + ''.join(rows[i % len(rows)] for i in range(205)),
                                encoding='utf-8')
        paths.append(multivariate)
        time_data = root / 'time-processing.csv'
        time_data.write_text('时间,X\n' + ''.join(f'2026-03-01 00:0{i}:00,{i + 1}\n' for i in range(8)),
                             encoding='utf-8')
        paths.append(time_data)
        from doe_bbd import create_bbd
        from doe_core import DesignSpec, FactorSpec
        import doe_optimize
        from worksheet_io import write_project_file

        factors = tuple(FactorSpec(key, key, -1, 1) for key in 'ABC')
        design = DesignSpec('binary', factors, ('Events', 'Trials'), seed=37, design_type='box_behnken')
        frame, metadata = create_bbd(design)
        frame['响应_Events'] = [8 + i % 3 + int(value > 0) for i, value in enumerate(frame['设定_A'])]
        frame['响应_Trials'] = 20
        binary_project = root / 'binary.dexpl'
        write_project_file(binary_project, {'meta': {}, '响应面': {'table': frame, 'meta': {'doe': metadata}}})
        paths.append(binary_project)
        ratings = root / 'ratings.csv'
        ratings.write_text('Sample,Rater,Rating,Trial,Standard\n' + ''.join(
            f'{sample},{rater},{sample % 3},{trial},{sample % 3}\n'
            for sample in range(1, 5) for rater in ('A', 'B') for trial in (1, 2)), encoding='utf-8')
        paths.append(ratings)
        from workspace_api import Workspace

        candidate = root / 'candidate.csv'
        candidate.write_text(
            'ID,Standard,Order,Point,Repeat,A,B,Y\n'
            'R1,1,1,factorial,1,low,low,10\n'
            'R2,2,2,factorial,1,high,low,14\n'
            'R3,3,3,factorial,1,low,high,12\n'
            'R4,4,4,factorial,1,high,high,20\n', encoding='utf-8')
        workspace = Workspace()
        name, = workspace.import_file(candidate)
        workspace.define_custom_design(
            name, 'custom_factorial',
            [dict(factor_id=key, name=key, column=key, low=None, high=None,
                  factor_type='categorical', levels=['low', 'high']) for key in 'AB'],
            'Y', dict(run_id='ID', standard_order='Standard', run_order='Order',
                      point_type='Point', replicate='Repeat'))
        optimal_project = root / 'candidate.dexpl'
        workspace.save_project(optimal_project)
        paths.append(optimal_project)
        import help_link
        import logging

        help_urls = []
        help_link.webbrowser.open = lambda url, **kwargs: help_urls.append(url) or True
        start_web.application_log_path = lambda: root / 'error.log'
        optimize_binary_rsm = doe_optimize.optimize_binary_rsm

        def wait_for_cancel(analysis, **kwargs):
            if kwargs['target'] == .61:
                assert kwargs['cancel'].wait(10), '未收到 Web 优化取消请求'
            return optimize_binary_rsm(analysis, **kwargs)

        doe_optimize.optimize_binary_rsm = wait_for_cancel
        started = perf_counter()
        choices = iter(paths)
        text_output = root / 'worksheet-text.txt'
        sheet_reports = root / 'sheet-reports.txt'
        graph_report = root / 'graph-report.pdf'
        exports = {'工作表.txt': text_output, '工作表报告.txt': sheet_reports, '工程图形.pdf': graph_report}

        def choose_file(*args, **kwargs):
            chosen = exports.get(kwargs.get('save_as'))
            return str(chosen if chosen is not None else next(choices))

        start_web.Desktop._file = choose_file
        start_web.Desktop._can_discard = lambda self: True

        def start(**kwargs):
            window, = webview.windows
            js = window.evaluate_js

            def until(expression):
                deadline = perf_counter() + 20
                while perf_counter() < deadline:
                    if js(expression):
                        return
                    sleep(.02)
                status = js("document.querySelector('footer')?.innerText")
                raise AssertionError(f'{expression}: {status}')

            def click(selector):
                js(f'document.querySelector({json.dumps(selector)}).click()')

            def verify():
                try:
                    window.events.loaded.wait(20)
                    ready = "document.querySelector('footer [role=status]')?.innerText === '就绪'"
                    first_cell = "document.querySelector('.grid-row .grid-cell')?.textContent.trim()"
                    until(ready)
                    elapsed['window_ready_ms'] = round((perf_counter() - started + import_seconds) * 1_000, 2)
                    elapsed['ready_memory_mib'] = memory(window)
                    assert js("location.href") == 'about:blank'
                    tick = perf_counter()
                    click('.toolbar button:first-child')
                    until(first_cell + " === '1'")
                    elapsed['import_to_grid_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    elapsed['loaded_memory_mib'] = memory(window)
                    elapsed['rendered_rows'] = js("document.querySelectorAll('.grid-row').length")
                    assert elapsed['rendered_rows'] < 100
                    tick = perf_counter()
                    js("document.querySelector('.grid-scroller').scrollTop = 27000")
                    until(f'Number({first_cell}) > 950')
                    elapsed['scroll_to_values_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '筛选…').click()")
                    js("const dialog = document.querySelector('dialog[open]'); const op = dialog.querySelectorAll('select')[1]; "
                       "op.value='≥'; op.dispatchEvent(new Event('change')); const input = dialog.querySelector('input'); "
                       "input.value='50000'; input.dispatchEvent(new Event('input'))")
                    tick = perf_counter()
                    click('dialog[open] .primary')
                    until(first_cell + " === '50000'")
                    elapsed['filter_to_values_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '清除筛选').click()")
                    until(first_cell + " === '1'")
                    if large_trend:
                        js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '时间序列图…').click()")
                        js("const form = document.querySelector('dialog[open]'); "
                           "const list = form.querySelector('select[multiple]'); "
                           "list.options[3].selected = true; list.dispatchEvent(new Event('change')); "
                           "[...form.querySelectorAll('label')].find(el => el.textContent.trim() === '使用样本序号').querySelector('input').click();")
                        tick = perf_counter()
                        click('dialog[open] .primary')
                        until("document.querySelector('.trend-plot')?.dataset.ready === 'true'")
                        elapsed['large_trend_to_ready_ms'] = round((perf_counter() - tick) * 1_000, 2)
                        elapsed['large_trend_memory_mib'] = memory(window)
                        click('.pane-tabs button:first-child')
                        until(first_cell + " === '1'")
                    click('.toolbar button:nth-of-type(4)')
                    tick = perf_counter()
                    click('dialog[open] .primary')
                    until("document.querySelector('.report-table td')?.textContent.trim() === '列1'")
                    elapsed['describe_to_report_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    click('.result-heading button')
                    until(ready)
                    assert report.stat().st_size > 0
                    click('.toolbar button:nth-of-type(5)')
                    js("const nodes = document.querySelectorAll('dialog[open] select'); "
                       "nodes[1].value='3'; nodes[1].dispatchEvent(new Event('change')); "
                       "const fields = [...document.querySelectorAll('dialog[open] label')]; "
                       "const grid = fields.find(el => el.textContent.trim() === '显示网格').querySelector('input'); "
                       "grid.click();")
                    click('dialog[open] .primary')
                    until("!!document.querySelector('.scatter canvas')")
                    click('.toolbar button:nth-of-type(3)')
                    until("document.querySelector('footer [role=status]')?.innerText.includes('工程已保存')")
                    assert project.stat().st_size > 0
                    click('.toolbar button:nth-of-type(2)')
                    until(first_cell + " === '1'")
                    assert js("document.querySelectorAll('aside .sheet').length === 2")
                    if large_scatter:
                        click('.toolbar button:first-child')
                        until("document.querySelector('h1').textContent === 'large-scatter'")
                        click('.toolbar button:nth-of-type(5)')
                        tick = perf_counter()
                        click('dialog[open] .primary')
                        until("document.querySelector('.scatter')?.dataset.ready === 'true'")
                        elapsed['large_scatter_to_ready_ms'] = round((perf_counter() - tick) * 1_000, 2)
                        elapsed['large_scatter_memory_mib'] = memory(window)
                        click('.pane-tabs button:first-child')
                        until(first_cell + " === '0'")
                    window.resize(760, 480)
                    until("innerWidth <= 780")
                    assert js("document.documentElement.scrollWidth === innerWidth")
                    assert js("document.querySelector('footer').getBoundingClientRect().bottom <= innerHeight")
                    window.resize(1260, 800)
                    until("innerWidth > 1000")
                    if screenshot:
                        capture(window, screenshot)
                    click('.toolbar button:first-child')
                    until("document.querySelector('h1').textContent === 'multivariate'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '在当前行前插入行…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '插入行'")
                    click('dialog[open] .primary')
                    until("document.querySelector('footer .shape')?.textContent.includes('206 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("document.querySelector('footer .shape')?.textContent.includes('205 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '复制当前行…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '复制行'")
                    click('dialog[open] .primary')
                    until("document.querySelector('footer .shape')?.textContent.includes('206 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("document.querySelector('footer .shape')?.textContent.includes('205 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '删除行…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '删除行'")
                    click('dialog[open] .primary')
                    until("document.querySelector('footer .shape')?.textContent.includes('204 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("document.querySelector('footer .shape')?.textContent.includes('205 行')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '追加空列…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '追加空列'")
                    js("const input = document.querySelector('dialog[open] input'); "
                       "input.value = '临时列'; input.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === '临时列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("![...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === '临时列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '列公式…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '列公式'")
                    js("const form = document.querySelector('dialog[open]'); "
                       "const labels = [...form.querySelectorAll('label')]; "
                       "const target = labels.find(el => el.textContent.trim().startsWith('或新建列')).querySelector('input'); "
                       "target.value = '公式列'; target.dispatchEvent(new Event('input')); "
                       "const expression = labels.find(el => el.textContent.trim().startsWith('表达式')).querySelector('input'); "
                       "expression.value = 'C1 * 2'; expression.dispatchEvent(new Event('input'));")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === '公式列')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '列公式…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '列公式'")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = String(select.options.length - 1); select.dispatchEvent(new Event('change'))")
                    until("document.querySelector('dialog[open] .formula-status')?.textContent.includes('当前列已关联公式')")
                    click('dialog[open] .dialog-actions button:first-child')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("![...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === '公式列')")
                    js("window.groupedScatter = false; (async () => { "
                       "const data = await window.pywebview.api.scatter('multivariate', 0, 1, 2, {show_legend: true}); "
                       "window.groupedCount = data.count; window.groupedScatter = data.groups?.length; })()")
                    until("window.groupedScatter === 5 && window.groupedCount === 205")
                    click('.toolbar button:nth-of-type(5)')
                    js("const nodes = document.querySelectorAll('dialog[open] select'); "
                       "nodes[2].value='2'; nodes[2].dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('.scatter')?.dataset.ready === 'true'")
                    click('.pane-tabs button:first-child')
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '正态性检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '正态性检验'")
                    js("const form = document.querySelector('dialog[open]'); "
                       "const method = [...form.querySelectorAll('label')].find(el => el.textContent.startsWith('检验方法')).querySelector('select'); "
                       "method.value = 'KS'; method.dispatchEvent(new Event('change')); "
                       "[...form.querySelectorAll('label')].find(el => el.textContent.trim() === '显示 QQ 图').querySelector('input').click();")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-heading h2')?.textContent === '正态性检验'")
                    until("document.querySelector('.result-image[alt=正态性检验]')?.naturalWidth > 0")
                    click('.pane-tabs button:first-child')
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '帕累托图…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '帕累托图'")
                    js("[...document.querySelectorAll('dialog[open] label')].find(el => el.textContent.trim() === '显示 80% 参考线').querySelector('input').click()")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=帕累托图]')?.naturalWidth > 0")
                    click('.pane-tabs button:first-child')
                    until(ready)
                    if not skip_system_clipboard:
                        clipboard_roundtrip(window, js, until, ready)
                    find_replace_roundtrip(js, click, until, ready)
                    advanced_query_roundtrip(js, click, until, ready)
                    worksheet_probability_roundtrip(js, click, until, ready)
                    worksheet_sort_roundtrip(js, click, until, first_cell)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '运行图…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '运行图'")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=运行图]')?.naturalWidth > 0")
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '运行图数据')")
                    click('.pane-tabs button:first-child')
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '表格信息…').click()")
                    until("document.querySelector('dialog[open] pre')?.textContent.includes('memory usage:')")
                    click('dialog[open] button')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '表格转换为文本…').click()")
                    until("document.querySelector('dialog[open] [role=status]')?.textContent.includes('200')")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('dialog[open] [role=status]')].some(el => el.textContent.includes('worksheet-text.txt'))")
                    assert len(text_output.read_text(encoding='utf-8').splitlines()) == 206
                    click('dialog[open] .dialog-actions button:first-child')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim().startsWith('滚动窗口、扩展窗口')).click()")
                    until("document.querySelector('dialog[open] h2')?.textContent.startsWith('滚动窗口')")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === 'A_1')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("![...document.querySelectorAll('.grid-header .grid-cell')].some(el => el.textContent.trim() === 'A_1')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '取值计数…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '取值计数'")
                    js("""
                        const choices = document.querySelector('dialog[open] select');
                        choices.options[0].selected = true;
                        choices.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === '取值计数'")
                    until("document.querySelector('.grid-row .grid-cell:nth-of-type(3)')?.textContent.trim() === '35'")
                    click('.sheet[title="multivariate"]')
                    until("document.querySelector('h1').textContent === 'multivariate'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '合并或拼接表…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '合并或拼接表'")
                    js("""
                        const fields = document.querySelectorAll('dialog[open] select');
                        fields[0].value = '取值计数';
                        fields[0].dispatchEvent(new Event('change'));
                        fields[1].value = 'concat';
                        fields[1].dispatchEvent(new Event('change'));
                    """)
                    until("!document.querySelector('dialog[open] .primary')?.disabled")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === '拼接结果'")
                    until("document.querySelector('footer .shape')?.textContent.includes('211 行')")
                    click('.sheet[title="multivariate"]')
                    until("document.querySelector('h1').textContent === 'multivariate'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '拆分数据列…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '拆分数据列'")
                    click('dialog[open] .primary')
                    until("document.querySelector('footer .shape')?.textContent.includes('9 列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("document.querySelector('footer .shape')?.textContent.includes('3 列')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '条形图…').click()")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=条形图]')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '多图布局…').click()")
                    until("!!document.querySelector('.layout-dialog[open] input')")
                    js("""
                        const name = document.querySelector('.layout-dialog input');
                        name.value = '验收布局';
                        name.dispatchEvent(new Event('input'));
                    """)
                    click('.layout-dialog form button')
                    until("document.querySelector('.layout-dialog .layout-preview img')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('.layout-dialog button')].find(el => el.textContent === '放入所选位置').click()")
                    until("[...document.querySelectorAll('.layout-dialog option')].some(el => el.textContent.trim() === '1 · 条形图')")
                    js("""
                        const slots = document.querySelectorAll('.layout-dialog .layout-slot');
                        const dataTransfer = new DataTransfer();
                        slots[0].dispatchEvent(new DragEvent('dragstart', { dataTransfer, bubbles: true }));
                        slots[1].dispatchEvent(new DragEvent('drop', { dataTransfer, bubbles: true }));
                    """)
                    until("document.querySelectorAll('.layout-dialog .layout-slot')[1]?.title === '2 · 条形图'")
                    click('.layout-dialog .dialog-actions button')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '工程图形 PDF 报告…').click()")
                    until("document.querySelector('footer [role=status]')?.innerText === '工程图形已导出'")
                    assert graph_report.read_bytes().startswith(b'%PDF')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '导出工作表报告…').click()")
                    until("document.querySelector('footer [role=status]')?.innerText === '工作表报告已导出'")
                    assert '条形图' in sheet_reports.read_text(encoding='utf-8')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '普通最小二乘回归…').click()")
                    js("""const form = document.querySelector('dialog[open]');
                        const response = form.querySelector('select');
                        response.selectedIndex = 2;
                        response.dispatchEvent(new Event('change'));
                        const predictors = form.querySelector('select[multiple]');
                        for (const [i, item] of Array.from(predictors.options).entries()) item.selected = i < 2;
                        predictors.dispatchEvent(new Event('change'));""")
                    form_state = js("""(() => {
                      const form = document.querySelector('dialog[open] form');
                      return {disabled: form.querySelector('.primary').disabled,
                        invalid: Array.from(form.querySelectorAll(':invalid'), node => node.outerHTML),
                        selection: Array.from(form.querySelectorAll('select'), node => Array.from(node.selectedOptions, option => option.textContent))};
                    })()""")
                    assert not form_state['disabled'] and not form_state['invalid'], form_state
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '系数')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '主成分分析…').click()")
                    js("const list = document.querySelector('dialog[open] select[multiple]'); "
                       "for (const item of list.options) item.selected = true; "
                       "list.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '特征值与贡献率')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'PCA 新样本投影…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === 'PCA 新样本投影'")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    score = "[...document.querySelectorAll('.report-table')].find(el => el.querySelector('caption')?.textContent === '得分')"
                    assert js(f"({score}).querySelectorAll('tbody tr').length") == 100
                    js(f"({score}).querySelector('.result-actions:last-child button:last-child').click()")
                    until(f"({score}).querySelector('[role=status]').textContent.includes('101–200')")
                    js(f"({score}).querySelector('.result-actions:last-child button:last-child').click()")
                    until(f"({score}).querySelectorAll('tbody tr').length === 5")
                    js(f"({score}).querySelector('button').click()")
                    until("document.querySelector('h1').textContent === '得分'")
                    until("document.querySelector('footer .shape')?.textContent.includes('205 行')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'PCA 样本探索…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === 'PCA 样本探索'")
                    until("document.querySelector('dialog[open] .pca-score')?.dataset.ready === 'true'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '样本贡献')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'PCA 样本探索…').click()")
                    until("document.querySelector('dialog[open] .pca-score')?.dataset.ready === 'true'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const operation = [...dialog.querySelectorAll('select')].find(el => [...el.options].some(option => option.value === 'compare'));
                        operation.value = 'compare';
                        operation.dispatchEvent(new Event('change'));
                    """)
                    for group in ('A', 'B'):
                        js(f"[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '框选 {group} 区').click()")
                        bounds = js("""
                            const box = document.querySelector('dialog[open] .pca-score canvas').getBoundingClientRect();
                            [box.left + 75, box.top + 28, box.right - 42, box.bottom - 95];
                        """)
                        drag(window, bounds)
                        until(f"[...document.querySelectorAll('dialog[open] button')].some(el => el.textContent.trim() === '重选 {group} 区')")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === 'A/B 变量统计')")
                    until(ready)

                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'PCA 样本探索…').click()")
                    until("document.querySelector('dialog[open] .pca-score')?.dataset.ready === 'true'")
                    js("""
                        const input = document.querySelector('dialog[open] input[type="number"]');
                        input.value = '187';
                        input.dispatchEvent(new Event('input'));
                        [...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '定位来源行').click();
                    """)
                    until("document.querySelector('h1')?.textContent === 'multivariate'")
                    until("document.querySelector('.grid-row.located')?.getAttribute('aria-rowindex') === '188'")
                    until(ready)
                    js("[...document.querySelectorAll('aside button')].find(el => el.textContent.trim() === 'multivariate').click()")
                    until("document.querySelector('h1')?.textContent === 'multivariate'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'K-means 聚类…').click()")
                    js("""
                        const choices = document.querySelector('dialog[open] select[multiple]');
                        for (const option of choices.options) option.selected = true;
                        choices.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '聚类归属')")
                    js("[...document.querySelectorAll('.result-actions button')].find(el => el.textContent === '交互聚类散点').click()")
                    until("document.querySelector('.cluster-dialog .scatter')?.dataset.ready === 'true'")
                    point = js("""(() => {
                        const canvas = document.querySelector('.cluster-dialog canvas').getBoundingClientRect();
                        // Sample (4, 4), with fixture axes spanning [1, 7] and [1, 8].
                        return [Math.round(canvas.left + 72 + (canvas.width - 110) / 2),
                            Math.round(canvas.top + 52 + (canvas.height - 142) * 4 / 7)];
                    })()""")
                    drag(window, [*point, *point])
                    until("""[...document.querySelectorAll('.grid-row.located .grid-cell')]
                        .slice(0, 2).map(cell => cell.textContent.trim()).join(',') === '4,4'""")
                    click('.pane-tabs button:nth-child(2)')
                    until(ready)
                    js("[...document.querySelectorAll('.result-actions button')].find(el => el.textContent.trim() === '写回聚类归属').click()")
                    until("document.querySelector('footer .shape')?.textContent.includes('5 列')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '简单对应分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '简单对应分析'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '有效频数列联表')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '判别分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '判别分析'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const response = dialog.querySelector('select');
                        response.value = [...response.options].find(option => option.textContent === 'K-means 聚类编号').value;
                        response.dispatchEvent(new Event('change'));
                        const predictors = dialog.querySelector('select[multiple]');
                        for (const option of predictors.options) option.selected = ['A','B'].includes(option.textContent);
                        predictors.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '回代混淆矩阵')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '判别分析新观测预测…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '判别分析新观测预测'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '判别分析新观测预测')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const input = document.querySelector('dialog[open] input[type=number][min=\"1\"]'); "
                       "input.value='2'; input.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE'")
                    js("""window.doeReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const columns = await api.schema('DOE');
                          const idx = columns.findIndex(col => col.name === '响应_Y');
                          for (let row = 0; row < 8; row++) {
                            await api.edit_cell('DOE', row, idx, String([5, 9, 6, 8, 4, 5, 8, 9][row]));
                          }
                          window.doeReady = true;
                        })()""")
                    until("window.doeReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '定义自定义设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '定义自定义设计'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const set = (input, value, event = 'input') => {
                          input.value = value;
                          input.dispatchEvent(new Event(event));
                        };
                        for (const [index, key] of ['A', 'B'].entries()) {
                          const field = dialog.querySelectorAll('fieldset fieldset')[index + 1];
                          set(field.querySelector('input'), key);
                          set(field.querySelector('select'), '设定_' + key, 'change');
                          const [low, high] = field.querySelectorAll('input[type=number]');
                          set(low, '-1');
                          set(high, '1');
                        }
                        set(dialog.querySelector('select:nth-of-type(1)[required]'), '响应_Y', 'change');
                        [...dialog.querySelectorAll('button')].find(el => el.textContent.trim() === '预览').click();
                    """)
                    until("document.querySelector('dialog[open] [role=status]')?.textContent.includes('矩阵秩 3 / 3')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE 自定义'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '自定义因子设计分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '自定义因子设计分析'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '诊断合同')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '评价试验设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '评价试验设计'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '设计评价')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '增补试验运行…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '增补试验运行'")
                    js("const point = document.querySelectorAll('dialog[open] select')[1]; "
                       "point.value = 'center'; point.dispatchEvent(new Event('change')); "
                       "const rows = document.querySelector('dialog[open] textarea'); "
                       "rows.value = '0,0'; rows.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE 自定义 增补'")
                    until(ready)
                    click('aside button[title="DOE 自定义"]')
                    until("document.querySelector('h1').textContent === 'DOE 自定义'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '复制工作表').click()")
                    until("document.querySelector('aside button[title=\"DOE 自定义 副本\"]') !== null")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '改善 D-optimal 设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '改善 D-optimal 设计'")
                    until("document.querySelector('dialog[open] fieldset fieldset')?.textContent.includes('R')")
                    until("document.querySelectorAll('dialog[open] fieldset fieldset input[type=checkbox]').length > 0")
                    click('dialog[open] button')
                    until("!document.querySelector('dialog[open]')")
                    click('aside button[title="DOE"]')
                    until("document.querySelector('h1').textContent === 'DOE'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '试验设计功效与样本量…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '试验设计功效与样本量'")
                    js("""
                        const fields = [...document.querySelectorAll('dialog[open] label')];
                        const factor = fields.find(el => el.textContent.trim().startsWith('目标因子')).querySelector('select');
                        factor.value = 'B';
                        factor.dispatchEvent(new Event('change'));
                        const mode = fields.find(el => el.textContent.trim().startsWith('计算方式')).querySelector('select');
                        mode.value = '目标功效';
                        mode.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '试验设计功效与样本量')")
                    until("document.querySelector('.report-table tbody tr td').textContent.trim() === 'B'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '两水平因子试验分析…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.selectedIndex = [...select.options].findIndex(option => option.textContent === '响应_Y'); "
                       "select.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '方差分析')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = 'general'; select.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE (2)'")
                    js("""window.generalReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const columns = await api.schema('DOE (2)');
                          const idx = columns.findIndex(col => col.name === '响应_Y');
                          for (let row = 0; row < 8; row++) {
                            await api.edit_cell('DOE (2)', row, idx, String([5, 9, 6, 8, 4, 5, 8, 9][row]));
                          }
                          window.generalReady = true;
                        })()""")
                    until("window.generalReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '一般全因子试验分析…').click()")
                    until("document.querySelector('dialog[open] select')?.selectedOptions[0]?.textContent === '响应_Y'")
                    js("const label = [...document.querySelectorAll('dialog[open] label')].find(el => el.textContent.includes('主效应因子 ID')); "
                       "const select = label.querySelector('select'); select.value = 'B'; select.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '边际均值')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = 'pb'; select.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE (3)'")
                    js("""window.pbReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const name = 'DOE (3)';
                          const columns = await api.schema(name);
                          const idx = columns.findIndex(col => col.name === '响应_Y');
                          const shape = (await api.datasets()).find(sheet => sheet.name === name);
                          window.pbRows = shape.rows;
                          for (let row = 0; row < shape.rows; row++) {
                            await api.edit_cell(name, row, idx, String(row % 7 + 4));
                          }
                          window.pbReady = true;
                        })()""")
                    until("window.pbReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'Plackett–Burman 设计分析…').click()")
                    until("document.querySelector('dialog[open] select')?.selectedOptions[0]?.textContent === '响应_Y'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '纯误差与曲率')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '折叠试验设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '折叠试验设计'")
                    js("const select = document.querySelector('dialog[open] select'); select.options[1].selected = false; "
                       "select.dispatchEvent(new Event('change')); "
                       "[...document.querySelectorAll('dialog[open] button')].find(button => button.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open]')?.textContent.includes(`${window.pbRows} → ${window.pbRows * 2}`)")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE (3) Foldover'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = 'dsd'; select.dispatchEvent(new Event('change')); "
                       "const field = [...document.querySelectorAll('dialog[open] label')].find(label => label.textContent.includes('响应名称')); "
                       "const input = field.querySelector('input'); input.value = 'Y,Trials'; input.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'DOE (4)'")
                    js("""window.dsdReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const name = 'DOE (4)';
                          const columns = await api.schema(name);
                          const idx = columns.findIndex(col => col.name === '响应_Y');
                          const trials = columns.findIndex(col => col.name === '响应_Trials');
                          const shape = (await api.datasets()).find(sheet => sheet.name === name);
                          for (let row = 0; row < shape.rows; row++) {
                            await api.edit_cell(name, row, idx, String(row % 7 + 4));
                            await api.edit_cell(name, row, trials, '20');
                          }
                          window.dsdReady = true;
                        })()""")
                    until("window.dsdReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '确定性筛选设计分析…').click()")
                    until("document.querySelector('dialog[open] select')?.selectedOptions[0]?.textContent === '响应_Y'")
                    js("const [terms, contrast] = document.querySelectorAll('dialog[open] input[type=text]'); "
                       "terms.value = 'F1;F2;F1*F2'; terms.dispatchEvent(new Event('input')); "
                       "contrast.value = 'F1=1;F2=-1'; contrast.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '可估计性')")
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '指定对比')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '确定性筛选设计自动选模…').click()")
                    until("document.querySelector('dialog[open] select')?.selectedOptions[0]?.textContent === '响应_Y'")
                    js("const select = document.querySelectorAll('dialog[open] select')[1]; "
                       "select.value = 'information_criteria'; select.dispatchEvent(new Event('change'))")
                    until("[...document.querySelectorAll('dialog[open] select')].some(select => select.value === 'AICc')")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '选模汇总')")
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '信息准则路径')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === 'DOE 二元响应分析…').click()")
                    until("document.querySelectorAll('dialog[open] select')[1]?.selectedOptions[0]?.textContent === '响应_Trials'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '运行概率')")
                    click('.toolbar button:first-child')
                    until("document.querySelector('h1').textContent === 'time-processing'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '日期和时间转换…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '日期和时间转换'")
                    js("""
                        const form = document.querySelector('dialog[open]');
                        const format = form.querySelector('input[list]');
                        format.value = '%Y-%m-%d %H:%M:%S';
                        format.dispatchEvent(new Event('input'));
                        [...form.querySelectorAll('label')].find(el => el.textContent.trim() === '覆盖来源列')
                            .querySelector('input').click();
                    """)
                    click('dialog[open] .primary')
                    until("!document.querySelector('dialog[open]')")
                    js("window.convertedDate = ''; window.pywebview.api.schema('time-processing').then(schema => window.convertedDate = schema[0].dtype)")
                    until("window.convertedDate.startsWith('datetime64')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '时间序列预处理…').click()")
                    until("document.querySelector('dialog[open] .time-summary')?.textContent.includes('有效时间戳 8')")
                    js("const input = document.querySelector('dialog[open] input[list]'); "
                       "input.value='2min'; input.dispatchEvent(new Event('input')); "
                       "[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '添加滤波').click()")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'time-processing 时序'")
                    until("document.querySelector('footer .shape')?.textContent.includes('4 行 · 3 列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '时间序列图…').click()")
                    js("const list = document.querySelector('dialog[open] select[multiple]'); "
                       "for (const [i, option] of Array.from(list.options).entries()) option.selected = i > 0; "
                       "list.dispatchEvent(new Event('change'));")
                    click('dialog[open] .primary')
                    until("document.querySelector('.trend-plot')?.dataset.ready === 'true'")
                    js("""const canvas = document.querySelector('.trend-plot canvas');
                        window.trendBefore = canvas.toDataURL();
                        const box = canvas.getBoundingClientRect();
                        canvas.dispatchEvent(new WheelEvent('wheel', {deltaY: -120, clientX: box.x + box.width / 2,
                          clientY: box.y + box.height / 2, bubbles: true, cancelable: true}));""")
                    until("document.querySelector('.trend-plot canvas').toDataURL() !== window.trendBefore")
                    click('.result-heading button')
                    until("[...document.querySelectorAll('.result-heading button')].some(el => el.textContent === '导出图形')")
                    click('.toolbar button:nth-of-type(2)')
                    until("document.querySelector('h1')?.textContent === '响应面'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '响应面二元概率预测…').click()")
                    until("document.querySelectorAll('dialog[open] input[type=number]').length === 5")
                    js("const dialog = document.querySelector('dialog[open]'); "
                       "const field = [...dialog.querySelectorAll('label')]"
                       ".find(el => el.textContent.trim().startsWith('A (A)')).querySelector('input[type=number]'); "
                       "field.value = '.25'; field.dispatchEvent(new Event('input')); "
                       "const side = [...dialog.querySelectorAll('select')].at(-1); "
                       "side.value = 'upper'; side.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '事件概率估计')")
                    until("[...document.querySelectorAll('.report-table td')].some(el => el.textContent.includes('单侧上限'))")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '响应面二元响应优化…').click()")
                    until("document.querySelectorAll('dialog[open] .optimization-factor').length === 3")
                    js("const nums = document.querySelectorAll('dialog[open] input[type=number]'); "
                       "nums[1].value = '0'; nums[1].dispatchEvent(new Event('input')); "
                       "nums[2].value = '.6'; nums[2].dispatchEvent(new Event('input'));")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '二元响应优化结果')")
                    until(ready)
                    js("window.optimizationResults = document.querySelectorAll('aside button.sheet[title*=\" · \"]').length; "
                       "[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '响应面二元响应优化…').click()")
                    until("document.querySelectorAll('dialog[open] .optimization-factor').length === 3")
                    js("const nums = document.querySelectorAll('dialog[open] input[type=number]'); "
                       "nums[1].value = '0'; nums[1].dispatchEvent(new Event('input')); "
                       "nums[2].value = '.61'; nums[2].dispatchEvent(new Event('input'));")
                    click('dialog[open] .primary')
                    until("document.querySelector('footer button')?.textContent === '取消优化'")
                    click('footer button')
                    until("document.querySelector('footer [role=status]')?.textContent.includes('优化已取消')")
                    until("window.optimizationResults > 0 && "
                          "document.querySelectorAll('aside button.sheet[title*=\" · \"]').length === window.optimizationResults")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = 'central_composite'; select.dispatchEvent(new Event('change'))")
                    until("document.querySelector('dialog[open]')?.textContent.includes('CCD 类型')")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open] caption')?.textContent.includes('运行预览')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'DOE'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const select = document.querySelector('dialog[open] select'); "
                       "select.value = 'box_behnken'; select.dispatchEvent(new Event('change')); "
                       "const responses = [...document.querySelectorAll('dialog[open] label')]"
                       ".find(el => el.textContent.includes('响应名称')).querySelector('input'); "
                       "responses.value = 'Y,Z'; responses.dispatchEvent(new Event('input'))")
                    until("document.querySelectorAll('dialog[open] input[placeholder=\"自动\"]').length === 1")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'DOE (2)'")
                    until(ready)
                    js("""window.rsmReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const name = 'DOE (2)';
                          const columns = await api.schema(name);
                          const response = columns.findIndex(col => col.name === '响应_Y');
                          const second = columns.findIndex(col => col.name === '响应_Z');
                          const shape = (await api.datasets()).find(sheet => sheet.name === name);
                          for (let row = 0; row < shape.rows; row++) {
                            await api.edit_cell(name, row, response, String(row % 7 + 4));
                            await api.edit_cell(name, row, second, String(20 - row % 5 * 2));
                          }
                          window.rsmReady = true;
                        })()""")
                    until("window.rsmReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '连续响应面分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '连续响应面分析'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '逐点影响诊断')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '连续响应面点预测…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '连续响应面点预测'")
                    js("const side = [...document.querySelectorAll('dialog[open] select')].at(-1); "
                       "side.value = 'lower'; side.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table td')].some(el => el.textContent === '单次观测 PI 下限')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '连续响应面优化…').click()")
                    tick = perf_counter()
                    until("document.querySelector('dialog[open] .objective-enable input')?.checked")
                    js("const group = document.querySelector('dialog[open] .objective-enable').parentElement; "
                       "const [low, high] = group.querySelectorAll('input[type=number]'); "
                       "low.value = '0'; low.dispatchEvent(new Event('input')); "
                       "high.value = '20'; high.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '优化建议')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until("[...document.querySelectorAll('.result-actions button')].some(el => el.textContent.trim() === '导出图形')")
                    until(ready)
                    js("document.querySelector('aside button.sheet[title=\"DOE (2)\"]')?.click()")
                    until("document.querySelector('h1')?.textContent === 'DOE (2)'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '多响应叠加等高线…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '多响应叠加等高线'")
                    until("JSON.parse(document.querySelector('dialog[open] input[type=text]').value).Y !== undefined")
                    js("const fields = [...document.querySelectorAll('dialog[open] label')]; "
                       "const range = fields.find(el => el.textContent.includes('可接受范围')).querySelector('input'); "
                       "const fixed = fields.find(el => el.textContent.includes('固定编码值')).querySelector('input'); "
                       "const values = JSON.parse(fixed.value); delete values.A; delete values.B; "
                       "fixed.value = JSON.stringify(values); fixed.dispatchEvent(new Event('input')); "
                       "range.value = JSON.stringify({Y: [4, 10], Z: [10, 20]}); range.dispatchEvent(new Event('input'))")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '叠加等高线摘要')")
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '响应可行范围')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    elapsed['overlay_contours_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建因子试验…').click()")
                    js("const family = document.querySelector('dialog[open] select'); "
                       "family.value = 'split_plot'; family.dispatchEvent(new Event('change'))")
                    until("document.querySelectorAll('dialog[open] select')[1]?.querySelector('option[value=\"2\"]') !== null")
                    js("const count = document.querySelectorAll('dialog[open] select')[1]; "
                       "count.value = '2'; count.dispatchEvent(new Event('change'))")
                    until("document.querySelectorAll('dialog[open] select option[value=hard_to_change]').length === 2")
                    js("const form = document.querySelector('dialog[open]'); "
                       "const factor = [...form.querySelectorAll('label')].filter(el => el.textContent.startsWith('因子类型'))[1].querySelector('select'); "
                       "factor.selectedIndex = 1; factor.dispatchEvent(new Event('change')); "
                       "[...form.querySelectorAll('button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open]')?.textContent.includes('整区误差 df 2')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'DOE (3)'")
                    js("""window.splitReady = false;
                        (async () => {
                          const api = window.pywebview.api;
                          const name = 'DOE (3)';
                          const columns = await api.schema(name);
                          const response = columns.findIndex(col => col.name === '响应_Y');
                          for (let row = 0; row < 12; row++) {
                            await api.edit_cell(name, row, response, String(row % 7 + 4));
                          }
                          window.splitReady = true;
                        })()""")
                    until("window.splitReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '裂区设计分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '裂区设计分析'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '裂区方差分析')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '修改试验设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '修改试验设计'")
                    js("const dialog = document.querySelector('dialog[open]'); const select = dialog.querySelector('select'); "
                       "select.value = 'replicate'; select.dispatchEvent(new Event('change')); "
                       "[...dialog.querySelectorAll('button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open]')?.textContent.includes('区组数 3 → 4')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'DOE (3) 增加完整区组'")
                    until("document.querySelector('footer .shape')?.textContent.includes('16 行')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建田口设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '创建田口设计'")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open]')?.textContent.includes('运行数 9')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'Taguchi'")
                    until("document.querySelector('footer .shape')?.textContent.includes('9 行')")
                    js("""
                        (async () => {
                          const api = window.pywebview.api;
                          const columns = await api.schema('Taguchi');
                          const response = columns.findIndex(col => col.name === '响应_Y');
                          for (let row = 0; row < 9; row++) {
                            await api.edit_cell('Taguchi', row, response, String(row + 1));
                          }
                          window.taguchiReady = true;
                        })()""")
                    until("window.taguchiReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '田口静态信噪比分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '田口静态信噪比分析'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === 'S/N响应表')")
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '田口最佳设置…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '田口最佳设置'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '推荐水平')")
                    until(ready)
                    js("[...document.querySelectorAll('.result-actions button')].find(el => el.textContent.trim() === '创建确认试验工作表').click()")
                    until("document.querySelector('h1')?.textContent === 'Taguchi 确认实验'")
                    until("document.querySelector('footer .shape')?.textContent.includes('10 行')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建混料设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '创建混料设计'")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open]')?.textContent.includes('6 次运行')")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === '混料设计'")
                    until("document.querySelector('footer .shape')?.textContent.includes('6 行')")
                    until(ready)
                    js("""
                        (async () => {
                          const api = window.pywebview.api;
                          const columns = await api.schema('混料设计');
                          const response = columns.findIndex(col => col.name === '响应_Y');
                          for (let row = 0; row < 6; row++) {
                            await api.edit_cell('混料设计', row, response, String(10 + row));
                          }
                          window.mixtureReady = true;
                        })()""")
                    until("window.mixtureReady")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '分析混料设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '分析混料设计'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '拟合与残差')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '混料响应预测…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '混料响应预测'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '预测区间')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '优化混料响应…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '优化混料响应'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '最优组分')")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '混料响应图形…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '混料响应图形'")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image')?.naturalWidth > 0")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '混料最优设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '混料最优设计'")
                    until("[...document.querySelectorAll('dialog[open] button')].some(el => el.textContent.trim() === '预览' && !el.disabled)")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open] .primary')?.disabled === false")
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === '混料最优设计'")
                    until(ready)
                    click('.toolbar button:first-child')
                    until("document.querySelector('h1').textContent === 'ratings'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '统计分析指南…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '统计分析指南'")
                    js("""
                        const purpose = document.querySelector('dialog[open] select');
                        purpose.value = '比较总体均值';
                        purpose.dispatchEvent(new Event('change'));
                    """)
                    until("document.querySelectorAll('dialog[open] select')[1]?.options.length === 5")
                    js("""
                        const structure = document.querySelectorAll('dialog[open] select')[1];
                        structure.value = '两个独立样本';
                        structure.dispatchEvent(new Event('change'));
                    """)
                    until("[...document.querySelectorAll('dialog[open] button')].some(el => el.textContent.trim() === '双样本 t 检验')")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '双样本 t 检验').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双样本 t 检验'")
                    js("document.querySelector('dialog[open]').close()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '统计分析指南…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '统计分析指南'")
                    js("""
                        const purpose = document.querySelector('dialog[open] select');
                        purpose.value = '筛选及优化试验因素';
                        purpose.dispatchEvent(new Event('change'));
                    """)
                    until("[...document.querySelectorAll('dialog[open] button')].some(el => el.textContent.trim() === '两水平部分因子设计')")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '两水平部分因子设计').click()")
                    until("document.querySelector('dialog[open] select')?.value === 'fractional'")
                    js("document.querySelector('dialog[open]').close()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '属性一致性分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '属性一致性分析'")
                    js("""
                        const fields = [...document.querySelectorAll('dialog[open] label')];
                        const standard = fields.find(el => el.textContent.trim().startsWith('标准答案列')).querySelector('select');
                        standard.value = '4';
                        standard.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=属性一致性分析]')?.naturalWidth > 0")
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '正确评价比例')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '六西格玛质量指标（单工序）…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '六西格玛质量指标（单工序）'")
                    js("""
                        const fields = [...document.querySelectorAll('dialog[open] label')];
                        const units = fields.find(el => el.textContent.startsWith('检查单位数列')).querySelector('select');
                        units.value = '0';
                        units.dispatchEvent(new Event('change'));
                        const defects = fields.find(el => el.textContent.startsWith('缺陷数汇总数')).querySelector('input');
                        defects.value = '1';
                        defects.dispatchEvent(new Event('input'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '六西格玛质量指标')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '六西格玛质量指标（多工序）…').click()")
                    until("!!document.querySelector('dialog[open] textarea')")
                    js(r"""
                        const stages = document.querySelector('dialog[open] textarea');
                        stages.value = 'A,20,19\nB,0.8';
                        stages.dispatchEvent(new Event('input'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.result-image')].some(el => el.alt.includes('多工序') && el.naturalWidth > 0)")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '统计容差区间…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '统计容差区间'")
                    js("""
                        const sample = document.querySelector('dialog[open] select');
                        sample.value = '0';
                        sample.dispatchEvent(new Event('change'));
                        const method = [...document.querySelectorAll('dialog[open] label')]
                            .find(el => el.textContent.trim().startsWith('方法')).querySelector('select');
                        method.value = '非参数';
                        method.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '统计容差区间（非参数方法）')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '置信区间…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '置信区间'")
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '置信区间')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '双因子方差分析…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双因子方差分析'")
                    js("""
                        const selects = document.querySelectorAll('dialog[open] select');
                        for (const [index, column] of [1, 3, 0].entries()) {
                            selects[index].value = String(column);
                            selects[index].dispatchEvent(new Event('change'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '方差分析表')")
                    until("document.querySelector('.results').textContent.includes('Rater*Trial')")
                    for label, fields in (
                        ('单样本 Z 检验', {'已知总体标准差': '5', '汇总样本均值': '2', '汇总样本量': '25'}),
                        ('单样本标准差检验', {'假设总体标准差': '4', '汇总样本标准差': '5', '汇总样本量': '25'}),
                    ):
                        menu_label = json.dumps(label + '…', ensure_ascii=False)
                        js(f"[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === {menu_label}).click()")
                        until(f"document.querySelector('dialog[open] h2')?.textContent === {json.dumps(label)}")
                        js(f"""
                            const fields = [...document.querySelectorAll('dialog[open] label')];
                            for (const [name, value] of Object.entries({json.dumps(fields, ensure_ascii=False)})) {{
                                const input = fields.find(el => el.textContent.trim() === name).querySelector('input');
                                input.value = value;
                                input.dispatchEvent(new Event('input'));
                            }}
                        """)
                        click('dialog[open] .primary')
                        until(f"document.querySelector('.result-heading h2')?.textContent === {json.dumps(label)}")
                        until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '检验结果')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '双比率检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双比率检验'")
                    js("""
                        const fields = [...document.querySelectorAll('dialog[open] label')];
                        const column = fields.find(el => el.textContent.trim().startsWith('样本 2 数据列')).querySelector('select');
                        column.value = '1';
                        column.dispatchEvent(new Event('change'));
                        for (const [name, value] of [['样本 1 汇总事件数', '3'], ['样本 1 汇总试验次数', '11'], ['样本 2 事件名称', 'A']]) {
                            const input = fields.find(el => el.textContent.trim() === name).querySelector('input');
                            input.value = value;
                            input.dispatchEvent(new Event('input'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-heading h2')?.textContent === '双比率检验' && !!document.querySelector('.report-table')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '双样本泊松率检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双样本泊松率检验'")
                    js("""
                        const fields = [...document.querySelectorAll('dialog[open] label')];
                        for (const [name, value] of [['样本 1 事件数', '30'], ['样本 1 暴露量', '15'], ['样本 2 事件数', '10'],
                                                     ['样本 2 暴露量', '10'], ['暴露量单位', '小时']]) {
                            const input = fields.find(el => el.textContent.trim() === name).querySelector('input');
                            input.value = value;
                            input.dispatchEvent(new Event('input'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.results')?.textContent.includes('2 事件/小时')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '双样本离散度检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双样本离散度检验'")
                    js("""
                        const selects = document.querySelectorAll('dialog[open] select');
                        for (const [index, value] of ['0', '1', '数值列和分组列'].entries()) {
                            selects[index].value = value;
                            selects[index].dispatchEvent(new Event('change'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '样本离散度')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '多样本标准差检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '多样本标准差检验'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const list = dialog.querySelector('select[multiple]');
                        for (const option of list.options) option.selected = ['2', '3'].includes(option.value);
                        list.dispatchEvent(new Event('change'));
                        const comparison = [...dialog.querySelectorAll('label')]
                            .find(el => el.textContent.trim().startsWith('附加图形多重比较')).querySelector('input');
                        comparison.click();
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=多样本标准差检验]')?.naturalWidth > 0")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '列联表与卡方检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '列联表与卡方检验'")
                    click('dialog[open] .primary')
                    until("document.querySelector('.results').textContent.includes('卡方独立性检验')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '比率卡方检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '比率卡方检验'")
                    js(r"""
                        const dialog = document.querySelector('dialog[open]');
                        const column = dialog.querySelector('select');
                        column.value = '1';
                        column.dispatchEvent(new Event('change'));
                        const probabilities = dialog.querySelector('textarea');
                        probabilities.value = 'B,0.6\nA,0.4';
                        probabilities.dispatchEvent(new Event('input'));
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '各水平概率')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '基础功效与样本量…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '基础功效与样本量'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const method = dialog.querySelector('select');
                        method.value = '双样本 t';
                        method.dispatchEvent(new Event('change'));
                        const labels = [...dialog.querySelectorAll('label')];
                        for (const [name, value] of [['目标功效', '.8'], ['效应（均值差或组均值偏差 RMS）', '.5']]) {
                            const input = labels.find(el => el.textContent.trim() === name).querySelector('input');
                            input.value = value;
                            input.dispatchEvent(new Event('input'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=基础功效与样本量]')?.naturalWidth > 0")
                    until("[...document.querySelectorAll('.report-table tbody tr')].some(row => row.cells[3]?.textContent.includes('64'))")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '双样本 t 检验…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '双样本 t 检验'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const fields = [...dialog.querySelectorAll('label')];
                        const second = dialog.querySelectorAll('select')[1];
                        second.value = '2';
                        second.dispatchEvent(new Event('change'));
                        for (const [name, value] of [['样本 1 汇总样本量', '9'], ['样本 1 汇总均值', '3'], ['样本 1 汇总标准差', '2']]) {
                            const input = fields.find(el => el.textContent.trim() === name).querySelector('input');
                            input.value = value;
                            input.dispatchEvent(new Event('input'));
                        }
                    """)
                    until("document.querySelector('dialog[open] select').disabled")
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-heading h2')?.textContent === '双样本 t 检验'")
                    until("[...document.querySelectorAll('.report-table tbody tr')].some(row => row.cells[0]?.textContent === '样本 1' && row.cells[1]?.textContent === '9')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '单因子方差分析（多列）…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '单因子方差分析（多列）'")
                    js("""
                        const dialog = document.querySelector('dialog[open]');
                        const groups = dialog.querySelector('select[multiple]');
                        for (const option of groups.options) option.selected = ['2', '3'].includes(option.value);
                        groups.dispatchEvent(new Event('change'));
                        const option = [...dialog.querySelectorAll('label')].find(el => el.textContent.trim() === '逐对比较（t 检验）');
                        option.querySelector('input').click();
                    """)
                    click('dialog[open] .primary')
                    until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '均值逐对比较')")
                    until("[...document.querySelectorAll('.result-image')].some(el => el.alt === '单因子方差分析（多列）' && el.naturalWidth > 0)")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '概率图对比…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '概率图对比'")
                    js("""
                        const fields = document.querySelectorAll('dialog[open] select');
                        fields[0].value = 't';
                        fields[0].dispatchEvent(new Event('change'));
                        fields[1].value = 'Poisson';
                        fields[1].dispatchEvent(new Event('change'));
                    """)
                    until("[...document.querySelectorAll('dialog[open] label')].some(el => el.textContent.trim() === '分布 1 自由度')")
                    js("""
                        const labels = [...document.querySelectorAll('dialog[open] label')];
                        for (const [name, value] of [['分布 1 自由度', '8'], ['分布 2 均值', '3']]) {
                            const input = labels.find(el => el.textContent.trim() === name).querySelector('input');
                            input.value = value;
                            input.dispatchEvent(new Event('input'));
                        }
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('.result-image[alt=概率图对比]')?.naturalWidth > 0")
                    until("document.querySelector('.results').textContent.includes('Poisson')")
                    logging.getLogger('minijmp.smoke').warning('诊断测试：password=temporary-test-value')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '查看错误日志…').click()")
                    until("document.querySelector('dialog[open] pre')?.textContent.includes('诊断测试：password=[redacted]')")
                    js("document.querySelector('dialog[open]').close()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '关于…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '关于 MiniJMP'")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '查看许可文本').click()")
                    until("document.querySelector('dialog[open] pre')?.textContent.includes('GNU GENERAL PUBLIC LICENSE')")
                    js("document.querySelector('dialog[open]').close()")
                    js("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'F1', cancelable: true}))")
                    until(ready)
                    assert help_urls and help_urls[-1].endswith('/help/index.html')
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '查找重复项…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '查找重复项'")
                    js("""
                        const form = document.querySelector('dialog[open]');
                        const list = form.querySelector('select[multiple]');
                        list.options[0].selected = true;
                        list.dispatchEvent(new Event('change'));
                        form.querySelector('input[type=checkbox]').click();
                    """)
                    click('dialog[open] .primary')
                    until("document.querySelector('h1')?.textContent === 'ratings 重复项'")
                    click('.sheet[title="ratings"]')
                    until("document.querySelector('h1')?.textContent === 'ratings'")
                    until("document.body.textContent.includes('4 行 · 5 列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
                    until("document.body.textContent.includes('16 行 · 5 列')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '转换为数值…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '转换为数值'")
                    js("""
                        const list = document.querySelector('dialog[open] select[multiple]');
                        for (const option of list.options) option.selected = option.value === '4';
                        list.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until(ready)
                    until("!document.querySelector('dialog[open]')")
                    js("window.convertedDtype = ''; window.pywebview.api.schema('ratings').then(schema => window.convertedDtype = schema[4].dtype)")
                    until("window.convertedDtype === 'float64'")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '创建分类变量…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '创建分类变量'")
                    js("""
                        const [source, mode] = document.querySelectorAll('dialog[open] select');
                        source.value = '1';
                        source.dispatchEvent(new Event('change'));
                        mode.value = 'dummies';
                        mode.dispatchEvent(new Event('change'));
                    """)
                    click('dialog[open] .primary')
                    until("document.body.textContent.includes('16 行 · 7 列')")
                    for label in ('相关分析', '相关系数矩阵'):
                        js(f"[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === {json.dumps(label + '…')}).click()")
                        until(f"document.querySelector('dialog[open] h2')?.textContent === {json.dumps(label)}")
                        js("""
                            const dialog = document.querySelector('dialog[open]');
                            const second = dialog.querySelectorAll('select')[1];
                            if (second.multiple) {
                                for (const option of second.options) option.selected = ['2', '3'].includes(option.value);
                            } else {
                                second.value = '2';
                            }
                            second.dispatchEvent(new Event('change'));
                            [...dialog.querySelectorAll('label')].find(el => el.textContent.trim() === 'Spearman 等级相关')
                                .querySelector('input').click();
                        """)
                        click('dialog[open] .primary')
                        until(f"document.querySelector('.result-image')?.alt === {json.dumps(label)} && document.querySelector('.result-image').naturalWidth > 0")
                        until("document.querySelector('.results').textContent.includes('Spearman')")
                    for label in ('正交回归', '残差图', '单样本等效性检验', '双独立样本等效性检验', '配对样本等效性检验'):
                        menu_label = json.dumps(label + '…', ensure_ascii=False)
                        js(f"[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === {menu_label}).click()")
                        until(f"document.querySelector('dialog[open] h2')?.textContent === {json.dumps(label)}")
                        js("""
                            const dialog = document.querySelector('dialog[open]');
                            const second = dialog.querySelectorAll('select')[1];
                            if (second && [...second.options].some(option => option.textContent === 'Rating')) {
                                second.value = '2';
                                second.dispatchEvent(new Event('change'));
                            }
                            const fields = [...dialog.querySelectorAll('label')];
                            for (const [name, value] of [['等效下限', '-5'], ['等效上限', '5']]) {
                                const input = fields.find(el => el.textContent.trim() === name)?.querySelector('input');
                                if (input) {
                                    input.value = value;
                                    input.dispatchEvent(new Event('input'));
                                }
                            }
                            const direction = fields.find(el => el.textContent.trim().startsWith('差值方向'))?.querySelector('select');
                            if (direction) {
                                direction.value = '第一列减第二列';
                                direction.dispatchEvent(new Event('change'));
                            }
                            const residuals = fields.find(el => el.textContent.trim() === '逐观测残差表')?.querySelector('input');
                            residuals?.click();
                        """)
                        click('dialog[open] .primary')
                        until(f"document.querySelector('.result-image')?.alt === {json.dumps(label)} && document.querySelector('.result-image').naturalWidth > 0")
                        if label == '正交回归':
                            until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '逐观测诊断')")
                        elif '等效性' in label:
                            until("[...document.querySelectorAll('.report-table caption')].some(el => el.textContent === '等效性区间及结论')")
                            if label != '单样本等效性检验':
                                until("document.querySelector('.results').textContent.includes('Sample − Rating')")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '字符串处理…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '字符串处理'")
                    js("""
                        const form = document.querySelector('dialog[open]');
                        const [mode, source] = form.querySelectorAll('select');
                        mode.value = 'lower';
                        mode.dispatchEvent(new Event('change'));
                        source.value = '1';
                        source.dispatchEvent(new Event('change'));
                        form.querySelector('input[type=checkbox]').click();
                    """)
                    click('dialog[open] .primary')
                    until("!document.querySelector('dialog[open]')")
                    js("window.convertedText = ''; window.pywebview.api.page('ratings', 0, 1, 2, 1).then(page => window.convertedText = page[0][0])")
                    until("window.convertedText === 'a'")
                    js("window.missingCell = false; window.pywebview.api.edit_cell('ratings', 0, 5, '').then(() => window.missingCell = true)")
                    until("window.missingCell")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '缺失值与异常值处理…').click()")
                    until("document.querySelector('.quality-summary')?.textContent.includes('Standard：缺失或空白 1')")
                    js("""
                        const form = document.querySelector('dialog[open]');
                        const method = form.querySelector('select');
                        method.value = 'fill scalar';
                        method.dispatchEvent(new Event('change'));
                    """)
                    until("document.querySelectorAll('dialog[open] select').length === 2")
                    js("""
                        const kind = document.querySelectorAll('dialog[open] select')[1];
                        kind.value = 'number';
                        kind.dispatchEvent(new Event('change'));
                    """)
                    js("""
                        const input = [...document.querySelectorAll('dialog[open] label')]
                            .find(el => el.textContent.trim() === '填充值').querySelector('input');
                        input.value = '15';
                        input.dispatchEvent(new Event('input'));
                        [...document.querySelectorAll('dialog[open] button')].find(button => button.textContent.trim() === '预览').click();
                    """)
                    until("document.querySelector('dialog[open] [role=status]')?.textContent.includes('清洗后 16 行 · 8 列')")
                    click('dialog[open] .primary')
                    until("!document.querySelector('dialog[open]')")
                    js("window.filledCell = null; window.pywebview.api.page('ratings', 0, 1, 5, 1).then(page => window.filledCell = page[0][0])")
                    until("window.filledCell === 15")
                    click('.toolbar button:nth-child(2)')
                    until("document.querySelector('aside button[title=\"candidate 自定义\"]') !== null")
                    until(ready)
                    click('aside button[title="candidate 自定义"]')
                    until("document.querySelector('h1').textContent === 'candidate 自定义'")
                    until(ready)
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '选择最优试验设计…').click()")
                    until("document.querySelector('dialog[open] h2')?.textContent === '选择最优试验设计'")
                    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '预览').click()")
                    until("document.querySelector('dialog[open] [role=status]')?.textContent.includes('模型可估计')")
                    assert js("document.querySelector('dialog[open] tbody').rows.length") == 4
                    click('dialog[open] .primary')
                    until("document.querySelector('h1').textContent === 'candidate 自定义 最优'")
                    until(ready)
                    js("[...document.querySelectorAll('nav summary')].find(el => el.textContent.trim() === '视图').click()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '列名自动换行').click()")
                    until("document.querySelector('.grid-header')?.getBoundingClientRect().height > 40")
                    js("[...document.querySelectorAll('nav summary')].find(el => el.textContent.trim() === '视图').click()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '取消列名换行').click()")
                    until("document.querySelector('.grid-header')?.getBoundingClientRect().height <= 40")
                    js("[...document.querySelectorAll('nav summary')].find(el => el.textContent.trim() === '图形').click()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '清除已保存图形…').click()")
                    js("window.graphsCleared = false; window.pywebview.api.result_history().then(items => window.graphsCleared = items.every(item => !item.has_graph))")
                    until("window.graphsCleared")
                    js("[...document.querySelectorAll('nav summary')].find(el => el.textContent.trim() === '文件').click()")
                    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '新建工程…').click()")
                    until("document.querySelector('h1').textContent === '工作区'")
                    assert js("document.querySelectorAll('aside .sheet').length === 0")
                except BaseException as error:
                    traceback.print_exc()
                    failures.append(error)
                finally:
                    window.destroy()

            real_start(verify, **kwargs)

        webview.start = start
        start_web.main()
    if failures:
        raise failures[0]
    print(json.dumps(elapsed, ensure_ascii=False))


def worksheet_sort_roundtrip(js, click, until, first_cell):
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '全部列排序…').click()")
    until("document.querySelector('dialog[open] h2')?.textContent === '全部列排序'")
    js("""
        const fields = document.querySelectorAll('dialog[open] select')
        fields[1].selectedIndex = 1
        fields[1].dispatchEvent(new Event('change'))
        fields[2].selectedIndex = 2
        fields[2].dispatchEvent(new Event('change'))
    """)
    click('dialog[open] .primary')
    until(first_cell + " === '7'")
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
    until(first_cell + " === '1'")


def worksheet_probability_roundtrip(js, click, until, ready):
    menu = "[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '概率分布…')"
    js(f"{menu}.click()")
    until("document.querySelector('dialog[open] h2')?.textContent === '概率分布'")
    js("""
        const selects = document.querySelectorAll('dialog[open] select')
        selects[2].selectedIndex = 1
        selects[2].dispatchEvent(new Event('change'))
        selects[3].selectedIndex = 1
        selects[3].dispatchEvent(new Event('change'))
    """)
    click('dialog[open] .primary')
    until("[...document.querySelectorAll('.grid-header')].some(el => el.textContent.includes('概率分布结果'))")
    until("document.querySelector('.grid-row')?.textContent.includes('0.5')")
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
    until("![...document.querySelectorAll('.grid-header')].some(el => el.textContent.includes('概率分布结果'))")
    until(ready)


def advanced_query_roundtrip(js, click, until, ready):
    menu = "[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '高级查询…')"
    js(f"{menu}.click()")
    until("document.querySelector('dialog[open] h2')?.textContent === '高级查询'")
    js("""
        const input = document.querySelector('dialog[open] input');
        input.value = 'A >= 4';
        input.dispatchEvent(new Event('input'));
        [...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '添加条件').click();
    """)
    until("!!document.querySelector('dialog[open] .query-condition')")
    js("""
        const condition = document.querySelector('.query-condition');
        const operator = condition.querySelectorAll('select')[2];
        operator.value = '<';
        operator.dispatchEvent(new Event('change'));
        const value = condition.querySelector('input');
        value.value = '7';
        value.dispatchEvent(new Event('input'));
    """)
    click('dialog[open] .primary')
    until("document.querySelector('footer .shape')?.textContent.includes('68 行')")
    until("document.querySelector('footer [role=status]')?.innerText === '匹配 68 行'")
    js(f"{menu}.click()")
    click('dialog[open] input[type="checkbox"]')
    click('dialog[open] .primary')
    until("document.querySelector('footer .shape')?.textContent.includes('205 行')")
    until("document.querySelector('.grid-row.queried')?.getAttribute('aria-rowindex') === '3'")
    until("document.querySelector('footer [role=status]')?.innerText === '匹配 68 行'")
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '清除筛选').click()")
    until("!document.querySelector('.grid-row.queried')")
    until(ready)


def find_replace_roundtrip(js, click, until, ready):
    js("""
        document.querySelector('.grid-scroller').dispatchEvent(
          new KeyboardEvent('keydown', {bubbles:true, key:'f', ctrlKey:true}));
    """)
    until("document.querySelector('dialog[open] h2')?.textContent === '查找与替换'")
    js("""
        const input = document.querySelector('dialog[open] input');
        input.value = '1';
        input.dispatchEvent(new Event('input'));
    """)
    click('dialog[open] .primary')
    until("!!document.querySelector('dialog[open] .match-list tbody button')")
    click('dialog[open] .match-list tbody button')
    until("document.querySelector('.grid-row.located .grid-cell.selected')?.textContent.trim() === '1'")
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '查找与替换…').click()")
    js("""
        const input = document.querySelectorAll('dialog[open] input')[1];
        input.value = '17';
        input.dispatchEvent(new Event('input'));
        [...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '全部替换').click();
    """)
    until("document.querySelector('dialog[open] [role=status]')?.textContent.includes('已替换')")
    js("[...document.querySelectorAll('dialog[open] button')].find(el => el.textContent.trim() === '关闭').click()")
    until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '17'")
    js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
    until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '1'")
    until(ready)


def clipboard_roundtrip(window, js, until, ready):
    from System import Action
    from System.Windows.Forms import Clipboard

    native = window.native
    original = []
    native.Invoke(Action(lambda: original.append(Clipboard.GetDataObject())))
    try:
        until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '1'")
        js("""
            const first = document.querySelector('.grid-row .grid-cell');
            first.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, button:0}));
            first.nextElementSibling.dispatchEvent(new PointerEvent('pointerdown', {
              bubbles:true, button:0, shiftKey:true,
            }));
            document.querySelector('.grid-scroller').dispatchEvent(
              new KeyboardEvent('keydown', {bubbles:true, key:'c', ctrlKey:true}));
        """)
        until(ready)
        copied = []
        native.Invoke(Action(lambda: copied.append(Clipboard.GetText())))
        assert copied[0].strip() == '1\t5'
        native.Invoke(Action(lambda: Clipboard.SetText('12\t13')))
        js("""
            document.querySelector('.grid-scroller').dispatchEvent(
              new KeyboardEvent('keydown', {bubbles:true, key:'v', ctrlKey:true}));
        """)
        until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '12'")
        js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
        until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '1'")
        until(ready)
        native.Invoke(Action(lambda: Clipboard.SetText('替换列\tB\n77\t88')))
        js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '粘贴（含表头）').click()")
        until("document.querySelector('.grid-header .grid-cell')?.textContent.trim() === '替换列'")
        until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '77'")
        js("[...document.querySelectorAll('nav details button')].find(el => el.textContent.trim() === '撤销').click()")
        until("document.querySelector('.grid-header .grid-cell')?.textContent.trim() === 'A'")
        until("document.querySelector('.grid-row .grid-cell')?.textContent.trim() === '1'")
        until(ready)
    finally:
        def restore():
            if original[0] is None:
                Clipboard.Clear()
            else:
                Clipboard.SetDataObject(original[0], True)

        native.Invoke(Action(restore))


def drag(window, bounds):
    from System import Action

    left, top, right, bottom = bounds
    native = window.native
    for event, x, y, buttons in (
        ('mouseMoved', left, top, 0), ('mousePressed', left, top, 1),
        ('mouseMoved', right, bottom, 1), ('mouseReleased', right, bottom, 0),
    ):
        tasks = []
        payload = json.dumps(dict(type=event, x=x, y=y, buttons=buttons,
                                  button='none' if event == 'mouseMoved' else 'left', clickCount=1))
        native.Invoke(Action(lambda: tasks.append(
            native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Input.dispatchMouseEvent', payload))))
        tasks[0].GetAwaiter().GetResult()


def capture(window, filename):
    from base64 import b64decode
    from System import Action

    tasks = []
    native = window.native
    native.Invoke(Action(lambda: tasks.append(
        native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot', '{}'))))
    content = json.loads(tasks[0].GetAwaiter().GetResult())
    filename.write_bytes(b64decode(content['data']))


def memory(window):
    from System import Action, ArgumentException, InvalidOperationException
    from System.Diagnostics import Process

    def working_set(pid):
        process = Process.GetProcessById(pid)
        try:
            return int(process.WorkingSet64)
        finally:
            process.Dispose()

    browser_ids = []
    native = window.native
    native.Invoke(Action(lambda: browser_ids.append(int(native.webview.CoreWebView2.BrowserProcessId))))
    app = working_set(os.getpid())
    browser = 0
    for pid in process_tree(browser_ids[0]):
        try:
            browser += working_set(pid)
        except (ArgumentException, InvalidOperationException):
            pass  # The child exited between enumeration and sampling.
    return {'python': round(app / 2**20, 2), 'webview2': round(browser / 2**20, 2),
            'total': round((app + browser) / 2**20, 2)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshot', type=Path)
    parser.add_argument('--large-scatter', action='store_true')
    parser.add_argument('--large-trend', action='store_true')
    parser.add_argument('--skip-system-clipboard', action='store_true',
                        help='单独隔离系统剪贴板测试，其余 WebView2 测试照常运行')
    args = parser.parse_args()
    run(args.screenshot, args.large_scatter, args.large_trend,
        skip_system_clipboard=args.skip_system_clipboard)
