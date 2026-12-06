"""Compare desktop startup and worksheet interaction with the same CSV on Windows."""
import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter, sleep

from benchmark_f3_3 import _memory_bytes, generate_csv
from smoke_web_ui import memory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'code')]
ROWS, COLUMNS = 100_000, 20
SCROLL_ROW = 1_000
FILTER_FROM = 50_000


def elapsed(start):
    return round((perf_counter() - start) * 1000, 2)


def tk_worker(source, started):
    import tkinter as tk

    from basic_dialogs import DescribeDialog
    from MiniJMP import Minijmp

    Minijmp.start_logging = lambda self: None
    root = tk.Tk()
    root.geometry('1260x800')
    app = Minijmp(parent=root)
    errors = []
    root.report_callback_exception = lambda _, error, trace: errors.append(str(error))
    output = {}

    def paint():
        root.update_idletasks()
        root.update()
        if errors:
            raise RuntimeError('; '.join(errors))

    def cell_visible(table, position, expected):
        items = table.find_withtag(f'celltext0_{position}')
        return bool(items) and table.itemcget(items[0], 'text') == str(expected)

    try:
        paint()
        assert root.winfo_viewable()
        output['ready_ms'] = elapsed(started)
        output['ready_mib'] = round(_memory_bytes()[0] / 2**20, 2)
        tick = perf_counter()
        assert app.import_csv(filename=str(source))
        paint()
        table = app.getCurrentTable()
        assert cell_visible(table, 0, 1)
        output['import_ms'] = elapsed(tick)
        output['loaded_mib'] = round(_memory_bytes()[0] / 2**20, 2)
        tick = perf_counter()
        table.set_yviews('moveto', SCROLL_ROW / ROWS)
        paint()
        assert cell_visible(table, SCROLL_ROW, SCROLL_ROW + 1)
        output['scroll_ms'] = elapsed(tick)
        table.queryBar()
        table.qframe.queryvar.set(f'列1 >= {FILTER_FROM}')
        tick = perf_counter()
        table.qframe.query()
        table.set_yviews('moveto', 0)
        paint()
        assert cell_visible(table, 0, FILTER_FROM)
        output['filter_ms'] = elapsed(tick)
        table.qframe.close()
        paint()
        dialog = DescribeDialog(table, app=app, df=table.model.df, title='Stats Summary')
        dialog.xvar.set('列1')
        tick = perf_counter()
        dialog.apply()
        paint()
        assert table.tOut is not None and table.tOut.main.winfo_viewable()
        output['describe_ms'] = elapsed(tick)
        return output
    finally:
        root.destroy()


def web_worker(source, started):
    import webview
    import start_web

    start_web.Desktop._file = lambda *args, **kwargs: str(source)
    start_web.Desktop._can_discard = lambda self: True
    real_start = webview.start
    output, errors = {}, []

    def start(**kwargs):
        window, = webview.windows
        js = window.evaluate_js

        def until(expression):
            deadline = perf_counter() + 20
            while perf_counter() < deadline:
                if js(expression):
                    return
                sleep(.01)
            status = js("document.querySelector('footer')?.innerText")
            raise AssertionError(f'{expression}: {status}')

        def click(selector):
            js(f'document.querySelector({json.dumps(selector)}).click()')

        def verify():
            try:
                assert window.events.loaded.wait(20)
                first = "document.querySelector('.grid-row .grid-cell')?.textContent.trim()"
                until("document.querySelector('footer [role=status]')?.innerText === '就绪'")
                output['ready_ms'] = elapsed(started)
                output['ready_mib'] = memory(window)['total']
                tick = perf_counter()
                click('.toolbar button:first-child')
                until(first + " === '1'")
                output['import_ms'] = elapsed(tick)
                output['loaded_mib'] = memory(window)['total']
                tick = perf_counter()
                js(f"document.querySelector('.grid-scroller').scrollTop = {SCROLL_ROW * 27}")
                until(f"[...document.querySelectorAll('.grid-row .grid-cell')].some(el => el.textContent.trim() === '{SCROLL_ROW + 1}')")
                output['scroll_ms'] = elapsed(tick)
                js("""[...document.querySelectorAll('nav details button')]
                    .find(el => el.textContent.trim() === '高级查询…').click()""")
                js(f"""
                    const input = document.querySelector('dialog[open] input');
                    input.value = '列1 >= {FILTER_FROM}';
                    input.dispatchEvent(new Event('input'));
                """)
                tick = perf_counter()
                click('dialog[open] .primary')
                until(first + f" === '{FILTER_FROM}'")
                output['filter_ms'] = elapsed(tick)
                js("""[...document.querySelectorAll('nav details button')]
                    .find(el => el.textContent.trim() === '清除筛选').click()""")
                until(first + " === '1'")
                click('.toolbar button:nth-of-type(4)')
                tick = perf_counter()
                click('dialog[open] .primary')
                until("document.querySelector('.report-table td')?.textContent.trim() === '列1'")
                output['describe_ms'] = elapsed(tick)
            except Exception as error:
                errors.append(error)
            finally:
                window.destroy()

        real_start(verify, **kwargs)

    webview.start = start
    start_web.main()
    if errors:
        raise errors[0]
    return output


def run(repeats):
    samples = {'tk': [], 'web': []}
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory, 'benchmark.csv')
        generate_csv(source, ROWS, COLUMNS)
        sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
        for trial in range(repeats):
            for mode in (('tk', 'web') if trial % 2 == 0 else ('web', 'tk')):
                command = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()),
                           '--worker', mode, '--source', str(source), '--started']
                completed = subprocess.run([*command, str(perf_counter())], cwd=ROOT,
                                           capture_output=True, text=True, encoding='utf-8', timeout=90)
                if completed.returncode:
                    raise RuntimeError(f'{mode} 测量失败：\n{completed.stderr or completed.stdout}')
                samples[mode].append(json.loads(completed.stdout.splitlines()[-1]))
    medians = {
        mode: {key: round(statistics.median(sample[key] for sample in results), 2) for key in results[0]}
        for mode, results in samples.items()
    }
    return dict(platform=platform.platform(), rows=ROWS, columns=COLUMNS,
                sha256=sha256, samples=samples, medians=medians)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--worker', choices=('tk', 'web'), help=argparse.SUPPRESS)
    parser.add_argument('--source', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--started', type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    workers = {'tk': tk_worker, 'web': web_worker}
    result = workers[args.worker](args.source, args.started) if args.worker else run(args.repeats)
    print(json.dumps(result, ensure_ascii=False, indent=None if args.worker else 2))
