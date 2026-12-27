"""验证当前 WebView2 工作区：工程、键盘、撤销、图表、错误反馈和本地 JS 桥。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading
from time import monotonic, sleep
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check_workspace(window, *, large_scatter=False, large_trend=False, screenshot=None, view_png=None):
    """Operate the current UI, then compare the rendered cells with the Python bridge."""
    js = window.evaluate_js

    def until(expression, timeout=15):
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            result = js(expression)
            if result:
                return result
            sleep(.04)
        raise AssertionError(f'{expression}: ' + str(js(
            "document.querySelector('dialog[open]')?.innerText || document.querySelector('footer')?.innerText")))

    def menu(top, *path):
        button = "([...document.querySelectorAll('.menu-trigger')].find(x=>x.textContent.trim()===" + json.dumps(top) + "))"
        until(button + " && !" + button + ".disabled")
        js(button + ".click()")
        for name in path:
            command = ("([...document.querySelectorAll('.menu-command')].find(x=>"
                       "x.querySelector('.menu-label')?.textContent.trim()===" + json.dumps(name) + "))")
            until(command + " && !" + command + ".disabled")
            js(command + ".click()")

    def click_button(label):
        selector = ("([...document.querySelectorAll('dialog[open] button')].find(x=>"
                    "x.textContent.trim()===" + json.dumps(label) + "))")
        until(selector + " && !" + selector + ".disabled")
        js(selector + ".click()")

    def set_value(label, value):
        control = ("([...document.querySelectorAll('dialog[open] label')].find(x=>x.textContent.trim()"
                   ".startsWith(" + json.dumps(label) + "))?.querySelector('input,select'))")
        until("Boolean(" + control + ")")
        js(f"const e={control}; e.value={json.dumps(value)}; "
           "e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}))")

    def read_bridge(expression):
        js("window.__smokeReply=null; Promise.resolve(" + expression + ").then("
           "v=>window.__smokeReply={ok:true,v}, e=>window.__smokeReply={ok:false,error:String(e)})")
        reply = until("window.__smokeReply")
        if not reply['ok']:
            raise RuntimeError(reply['error'])
        return reply['v']

    ready = "document.querySelector('footer [role=status]')?.innerText==='就绪'"
    first = "document.querySelector('.grid-row .grid-cell')"
    scroller = "document.querySelector('.grid-scroller')"
    current_title = "document.querySelector('.pane-header h1')?.textContent.trim()"
    if not window.events.loaded.wait(20):
        raise RuntimeError('WebView2 did not load the frontend.')
    until(ready)
    if js("location.href") != 'about:blank':
        raise AssertionError('The workbench did not load the embedded offline page.')
    menu('文件', '打开项目')
    until(ready + " && !!document.querySelector('aside .sheet')")
    def select_sheet(sheet):
        js("const b=[...document.querySelectorAll('aside .sheet')].find(x=>x.textContent.trim().startsWith("
           + json.dumps(sheet) + ")); b.click()")
        until(current_title + "===" + json.dumps(sheet))
        until(ready)
    select_sheet('Two')
    assert str(read_bridge("window.pywebview.api.page('Two',0,1,0,1)")[0][0]) == '41'
    select_sheet('One')
    assert list(map(str, read_bridge("window.pywebview.api.page('One',0,1,0,2)")[0])) == ['1', '101']
    until(first + "?.textContent.trim()==='1'")
    js(first + ".dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,buttons:1}));"
       + scroller + ".focus(); " + scroller + ".dispatchEvent(new KeyboardEvent('keydown',"
       "{key:'9',bubbles:true,cancelable:true}))")
    cell_editor = "document.querySelector('.cell-editor')"
    until("!!" + cell_editor)
    js(f"const e={cell_editor}; for (const key of ['ArrowDown', 'Enter', 'Escape']) "
       "e.dispatchEvent(new KeyboardEvent('keydown',{key,isComposing:true,bubbles:true,cancelable:true}))")
    assert js(f"!!{cell_editor} && {cell_editor}.value==='9' && {ready}"), 'IME closed the editor'
    js("const e=document.querySelector('.cell-editor'); e.value='9'; e.dispatchEvent(new Event('input',{bubbles:true}));"
       "e.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true}))")
    until(first + "?.textContent.trim()==='9'")
    menu('编辑', '撤销')
    until(first + "?.textContent.trim()==='1'")
    assert str(read_bridge("window.pywebview.api.page('One',0,1,0,1)")[0][0]) == '1'

    # Hold just the first post-edit page while a second edit returns the value
    # to its original value. A stale page must never supply the editor's baseline.
    js("window.readGridPage=window.pywebview.api.grid_page;"
       "window.pywebview.api.grid_page=(...args)=>new Promise(resolve=>{"
       "window.releaseGridPage=()=>resolve(window.readGridPage(...args))})")
    def type_grid(value):
        js(first + ".dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,buttons:1}));"
           + scroller + ".focus(); " + scroller + ".dispatchEvent(new KeyboardEvent('keydown',"
           "{key:" + json.dumps(value) + ",bubbles:true,cancelable:true}))")

    def enter_grid(target):
        js(target + ".dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}))")

    type_grid('2')
    until("!!" + cell_editor)
    enter_grid(cell_editor)
    until("Boolean(window.releaseGridPage) && " + ready)
    type_grid('1')
    enter_grid(scroller)
    assert js("!" + cell_editor), 'The editor opened on a stale page'
    js("window.pywebview.api.grid_page=window.readGridPage; window.releaseGridPage()")
    until(first + "?.textContent.trim()==='1' && " + ready)
    menu('编辑', '撤销')
    until(first + "?.textContent.trim()==='2'")
    menu('编辑', '撤销')
    until(first + "?.textContent.trim()==='1'")

    menu('计算', '列公式')
    set_value('表达式', 'C1 * 2')
    editor = "document.querySelector('dialog[open] input[required]')"
    search = "document.querySelector('dialog[open] [role=combobox]')"
    js(f"{editor}.focus(); {editor}.setSelectionRange(0,2); {search}.focus()")
    set_value('插入列', 'B')
    option = "document.querySelector('dialog[open] [role=option]')"
    until(option + "?.textContent.trim()==='C2B'")
    js(option + ".click()")
    until(f"document.activeElement==={editor} && {editor}.value==='C2 * 2' && {editor}.selectionStart===2")
    click_button('取消')

    # The sheet menu uses all visible rows, while the grid command intentionally plots the selection.
    rows_in_one = next(s['rows'] for s in read_bridge('window.pywebview.api.datasets()') if s['name'] == 'One')
    assert rows_in_one > 1
    js(first + ".dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,buttons:1}))")
    scope = "document.querySelector('dialog[open] .plot-scope select')"
    menu('图形', '通用绘图器')
    until(f"{scope}?.selectedOptions[0]?.textContent.includes('全部 {rows_in_one} 行')")
    click_button('取消')
    js(first + ".dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,button:2}))")
    plot_selection = "Array.from(document.querySelectorAll('.grid-context button')).find(b=>b.textContent.trim()==='绘制选区')"
    until("Boolean(" + plot_selection + ")")
    js(plot_selection + ".click()")
    until(f"{scope}?.selectedOptions[0]?.textContent.includes('第 1–1 行')")
    until("!!document.querySelector('dialog[open] .plot-preview')")
    click_button('取消')

    menu('图形', '散点图')
    until("!!document.querySelector('dialog[open]')")
    click_button('运行')
    until("document.querySelector('.scatter')?.dataset.ready==='true' && !!document.querySelector('.scatter canvas')", 30)
    source = read_bridge("window.pywebview.api.result_snapshot(0).then(s=>s.chart.data.source)")
    assert source == 'One', source
    if screenshot:
        from base64 import b64decode
        from System import Action

        tasks = []
        native = window.native
        native.Invoke(Action(lambda: tasks.append(
            native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot', '{}'))))
        image = b64decode(json.loads(tasks[0].GetAwaiter().GetResult())['data'])
        with Path(screenshot).open('xb') as out:
            out.write(image)

    menu('质量', '过程能力分析', '正态过程能力（完整）')
    set_value('规格下限 LSL', '20')
    set_value('规格上限 USL', '10')
    click_button('运行')
    error = until("document.querySelector('dialog[open] .analysis-error')?.textContent.trim()")
    assert '上限' in error or 'USL' in error.upper(), error
    until("document.activeElement?.classList.contains('analysis-error')")
    click_button('取消')
    until("!document.querySelector('dialog[open]')")
    menu('文件', '另存为')
    until("document.querySelector('footer [role=status]')?.innerText.includes('工程已保存')")
    menu('文件', '打开项目')
    until(ready)
    assert read_bridge("window.pywebview.api.result_snapshot(0).then(s=>s.chart.data.source)") == 'One'
    result_button = ("([...document.querySelectorAll('aside .sheet')].find(x=>"
                     "x.querySelector('.result-name')?.textContent.trim()==='散点图'))")
    until("Boolean(" + result_button + ") && !" + result_button + ".disabled")
    js(result_button + ".click()")
    until("document.querySelector('.scatter')?.dataset.ready==='true' && !!document.querySelector('.scatter canvas')", 30)
    history_before = read_bridge("window.pywebview.api.result_history()")
    datasets_before = read_bridge("window.pywebview.api.datasets()")
    snapshot_before = read_bridge("window.pywebview.api.result_snapshot(0)")

    def visible_button(label):
        selector = ("([...document.querySelectorAll('button')].find(x=>x.textContent.trim()==="
                    + json.dumps(label) + " && !x.disabled && x.offsetParent!==null))")
        until("Boolean(" + selector + ")")
        js(selector + ".click()")

    visible_button('导出当前视图')
    deadline = monotonic() + 20
    while monotonic() < deadline and not (view_png and view_png.is_file() and view_png.stat().st_size):
        sleep(.05)
    if not view_png or not view_png.is_file() or not view_png.stat().st_size:
        raise AssertionError('WebView2 did not export the current view PNG.')
    raw = view_png.read_bytes()
    from PIL import Image
    with Image.open(view_png) as image:
        image.load()
        png_format, png_size, png_mode = image.format, image.size, image.mode
    assert raw[:8] == b'\x89PNG\r\n\x1a\n' and png_format == 'PNG', (raw[:8], png_format)
    assert png_size[0] >= 600 and png_size[1] >= 300, png_size
    until("document.querySelector('footer [role=status]')?.innerText==='图形已导出'", 20)
    canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    assert canonical(read_bridge("window.pywebview.api.result_history()")) == canonical(history_before)
    assert canonical(read_bridge("window.pywebview.api.datasets()")) == canonical(datasets_before)
    assert canonical(read_bridge("window.pywebview.api.result_snapshot(0)")) == canonical(snapshot_before)
    report = {'sheets': ['One', 'Two'], 'initial': 1, 'edited': 9, 'undone': 1,
              'scatter_source': source, 'reopened_chart': True, 'rejected_limits': error,
              'view_png': {'bytes': len(raw), 'format': png_format, 'width': png_size[0],
                           'height': png_size[1], 'mode': png_mode},
              'view_export_preserves_history': True, 'ime_preserves_editor': True,
              'stale_page_edit_preserved': True, 'analysis_error_focused': True}

    js("window.readHistory=window.pywebview.api.result_history;"
       "window.pywebview.api.result_history=()=>Promise.reject(new Error('probe: stale result list'))")
    menu('统计', '基本统计', '描述性统计')
    click_button('运行')
    until(ready + " && document.querySelector('footer [role=alert]')?.textContent.includes('结果刷新失败')")
    assert js("!document.querySelector('dialog[open]') && "
              "document.querySelector('.result-heading h2')?.textContent.trim()==='描述性统计'")
    js("window.pywebview.api.result_history=window.readHistory")
    assert len(read_bridge("window.pywebview.api.result_history()")) == len(history_before) + 1
    report['committed_analysis_kept_on_history_error'] = True

    for enabled, sheet, count, command, selector in (
        (large_scatter, 'Scatter250k', 250_000, '散点图', '.scatter'),
        (large_trend, 'Trend100k', 100_000, '时间序列图', '.trend-plot'),
    ):
        if not enabled:
            continue
        select_sheet(sheet)
        assert read_bridge(f"window.pywebview.api.page('{sheet}',{count - 1},1,0,1)")[0][0] == count
        assert 0 < js("document.querySelectorAll('.grid-row').length") < 100
        menu('图形', command)
        until("!!document.querySelector('dialog[open]')")
        if sheet == 'Trend100k':
            js("const list=document.querySelector('dialog[open] [data-picker-library]'); "
               "for(const option of list.options)option.selected=true; list.dispatchEvent(new Event('change',{bubbles:true}))")
            until("!document.querySelector('dialog[open] [data-picker-assign]').disabled")
            js("document.querySelector('dialog[open] [data-picker-assign]').click()")
            js("const cb=[...document.querySelectorAll('dialog[open] label')].find(x=>"
               "x.textContent.trim()==='使用样本序号').querySelector('input'); if(!cb.checked)cb.click()")
        click_button('运行')
        until(f"!document.querySelector('dialog[open]') && document.querySelector('{selector}')"
              f"?.dataset.ready==='true' && !!document.querySelector('{selector} canvas')", 90)
        report[sheet] = count
    menu('文件', '退出')
    return report


def run(output: Path, check=check_workspace, *, large_scatter=False, large_trend=False, screenshot=None):
    import pandas as pd
    import start_web
    import webview
    from worksheet_io import write_project_file

    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    result = output / 'behavior.json'
    if result.exists():
        raise FileExistsError(f'Refusing to overwrite {result}')
    with tempfile.TemporaryDirectory(prefix='minijmp-smoke-') as folder:
        tmp = Path(folder)
        project = tmp / 'probe.dexpl'
        saved = tmp / 'saved.dexpl'
        view_png = tmp / 'view.png'
        sizes = [('One', 1, 40), ('Two', 41, 40)]
        if large_scatter:
            sizes.append(('Scatter250k', 1, 250_000))
        if large_trend:
            sizes.append(('Trend100k', 1, 100_000))
        write_project_file(project, {name: {'table': pd.DataFrame({'A': range(first, first + n),
            'B': range(101, 101 + n)}), 'meta': {}} for name, first, n in sizes})

        def choose_path(self, filters, **kwargs):
            low = str(filters).lower()
            if 'dexpl' in low:
                return str(saved if kwargs.get('save_as') or saved.is_file() else project)
            if 'png' in low:
                return str(view_png)
            raise AssertionError('Unexpected file chooser in smoke check.')

        completed = []
        failures = []
        closed = threading.Event()
        real_start = webview.start

        def start(**kwargs):
            window, = webview.windows
            window.events.closed += lambda: closed.set()

            def verify():
                try:
                    completed.append(check(window, large_scatter=large_scatter, large_trend=large_trend,
                                           screenshot=screenshot, view_png=view_png))

                    def force_close():
                        if not closed.is_set():
                            failures.append(TimeoutError('WebView2 did not close after 文件→退出.'))
                            window.destroy()
                    watchdog = threading.Timer(15, force_close)
                    watchdog.daemon = True
                    watchdog.start()
                except BaseException as error:
                    failures.append(error)
                    try:
                        window.destroy()
                    except Exception:
                        pass

            real_start(verify, storage_path=str(tmp / 'webview'), private_mode=True, **kwargs)

        with patch.object(start_web.Desktop, '_file', choose_path), \
             patch.object(start_web.Desktop, '_can_discard', lambda self: True), \
             patch.object(start_web, '_navigator_width_path', lambda: tmp / 'width.txt'), \
             patch.object(start_web, 'application_log_path', lambda: tmp / 'error.log'), \
             patch.object(webview, 'start', start):
            start_web.main()
        if failures:
            raise failures[0]
        if len(completed) != 1:
            raise RuntimeError('WebView2 closed before the smoke check completed.')
        if not closed.wait(10):
            raise RuntimeError('WebView2 closed event was not delivered after 文件→退出.')
        completed[0]['main_returned'] = True
        completed[0]['window_closed_event'] = True
        with result.open('x', encoding='utf-8') as out:
            json.dump(completed[0], out, ensure_ascii=False, indent=2)
        return completed[0]


def main(argv=None):
    # Redirected Windows CI pipes may have an ANSI code page which cannot encode our help.
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty() and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='保存验收结果的目录（默认使用系统临时目录）')
    parser.add_argument('--large-scatter', action='store_true', help='额外渲染 25 万点散点图')
    parser.add_argument('--large-trend', action='store_true', help='额外渲染 10 万行趋势图')
    parser.add_argument('--screenshot', type=Path, help='另存真实 WebView2 散点图画面，不覆盖已有文件')
    args = parser.parse_args(argv)
    output = args.output or Path(tempfile.mkdtemp(prefix='minijmp-web-check-'))
    run(output, large_scatter=args.large_scatter, large_trend=args.large_trend, screenshot=args.screenshot)
    print('PASS:', (output / 'behavior.json').resolve())


if __name__ == '__main__':
    main()
