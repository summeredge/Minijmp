"""运行真实 WebView2，并用合成数据验证桌面入口和 JS 桥。"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter, sleep
import traceback

from benchmark_f3_3 import generate_csv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(screenshot):
    imports_started = perf_counter()
    import webview
    import start_web
    import_seconds = perf_counter() - imports_started

    elapsed = {}
    failures = []
    real_start = webview.start
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        data, project, report = (root / name for name in ('demo.csv', 'demo.dexpl', 'report.txt'))
        generate_csv(data, 100_000, 20)
        started = perf_counter()
        paths = iter([data, report, project, project])
        start_web.Desktop._file = lambda *args, **kwargs: str(next(paths))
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
                    assert js("location.href") == 'about:blank'
                    tick = perf_counter()
                    click('.toolbar button:first-child')
                    until(first_cell + " === '1'")
                    elapsed['import_to_grid_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    elapsed['rendered_rows'] = js("document.querySelectorAll('.grid-row').length")
                    assert elapsed['rendered_rows'] < 100
                    tick = perf_counter()
                    js("document.querySelector('.grid-scroller').scrollTop = 27000")
                    until(f'Number({first_cell}) > 950')
                    elapsed['scroll_to_values_ms'] = round((perf_counter() - tick) * 1_000, 2)
                    click('.toolbar button:nth-of-type(4)')
                    click('dialog[open] .primary')
                    until("document.querySelector('.report-table td')?.textContent.trim() === '列1'")
                    click('.result-heading button')
                    until(ready)
                    assert report.stat().st_size > 0
                    click('.toolbar button:nth-of-type(5)')
                    js("const node = document.querySelectorAll('dialog[open] select')[1]; "
                       "node.value='3'; node.dispatchEvent(new Event('change'))")
                    click('dialog[open] .primary')
                    until("!!document.querySelector('.scatter canvas')")
                    click('.toolbar button:nth-of-type(3)')
                    until(ready)
                    assert project.stat().st_size > 0
                    click('.toolbar button:nth-of-type(2)')
                    until(first_cell + " === '1'")
                    window.resize(760, 480)
                    until("innerWidth <= 780")
                    assert js("document.documentElement.scrollWidth === innerWidth")
                    assert js("document.querySelector('footer').getBoundingClientRect().bottom <= innerHeight")
                    window.resize(1260, 800)
                    until("innerWidth > 1000")
                    if screenshot:
                        capture(window, screenshot)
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


def capture(window, filename):
    from base64 import b64decode
    from System import Action

    tasks = []
    native = window.native
    native.Invoke(Action(lambda: tasks.append(
        native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot', '{}'))))
    content = json.loads(tasks[0].GetAwaiter().GetResult())
    filename.write_bytes(b64decode(content['data']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshot', type=Path)
    run(parser.parse_args().screenshot)
