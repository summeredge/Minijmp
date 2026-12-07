"""Compare desktop startup, worksheet interaction and chart rendering on Windows."""
import argparse
import hashlib
import json
from math import ceil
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
SCATTER_ROWS = 250_000
HISTOGRAM_BINS = 50

SCROLL_STEPS = 30
SCROLL_STRIDE = 200
SCROLL_INTERVAL_MS = 40


def scroll_metrics(durations, ready, settle):
    ordered = sorted(durations)
    return dict(scroll_filled_pct=round(100 * ready / len(ordered), 2),
                scroll_tick_p95_ms=round(ordered[ceil(.95 * len(ordered)) - 1], 2),
                scroll_total_ms=round(sum(durations), 2),
                scroll_end_ms=round(settle, 2))


def elapsed(start):
    return round((perf_counter() - start) * 1000, 2)


def tk_worker(source, started):
    import tkinter as tk

    import dialog as dialog_module

    from basic_dialogs import DescribeDialog
    from MiniJMP import Minijmp

    dialog_module._write_column_history = lambda *args: None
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
        intervals = []
        visible = 0
        last = perf_counter()

        def scroll_tick(step, target):
            nonlocal visible, last
            now = perf_counter()
            if step:
                intervals.append((now - last) * 1000)
                visible += cell_visible(table, target, target + 1)
            if step == SCROLL_STEPS:
                root.quit()
                return
            last = now
            top = (step + 1) * SCROLL_STRIDE
            table.set_yviews('moveto', top / ROWS)
            root.after(max(0, round(SCROLL_INTERVAL_MS - elapsed(now))), scroll_tick, step + 1, top + 2)

        root.after(0, scroll_tick, 0, 0)
        root.mainloop()
        if errors:
            raise RuntimeError('; '.join(errors))
        assert len(intervals) == SCROLL_STEPS and cell_visible(table, SCROLL_STEPS * SCROLL_STRIDE + 2,
                                                              SCROLL_STEPS * SCROLL_STRIDE + 3)
        output.update(scroll_metrics(intervals, visible, 0))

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
        dialog.main.destroy()
        from sb_hist_dialog import singleHistoDialog
        from sb_misc_dialog import dotPlotDialog
        from time_series_dialog import TimeSeriesDialog

        def measure_plot(key, settings, verify):
            paint()
            tick = perf_counter()
            settings.preview()
            paint()
            viewer = app.getCurrentTable().pf
            assert viewer.main.winfo_viewable()
            output[key + '_ms'] = elapsed(tick)
            assert verify(viewer.ax), key
            output[key + '_mib'] = round(_memory_bytes()[0] / 2**20, 2)
            viewer.close()
            settings.main.destroy()
            paint()

        trend = TimeSeriesDialog(table, app=app, df=table.model.df, title='时间序列图')
        trend.engine.set('Matplotlib')
        trend.sample_mode.set(True)
        trend.ylist.selection_clear(0, 'end')
        for label in ('列1', '列4'):
            trend.ylist.selection_set(trend.ylist.get(0, 'end').index(label))
        trend.update_variables()
        measure_plot('trend', trend, lambda ax: [len(line.get_xdata()) for line in ax.lines] == [ROWS, ROWS])

        hist = singleHistoDialog(table, app=app, df=table.model.df, title='单列直方图')
        hist.xvar.set('列1')
        hist.bins.set(str(HISTOGRAM_BINS))
        measure_plot('histogram', hist, lambda ax: len(ax.patches) == HISTOGRAM_BINS
                     and round(sum(patch.get_height() for patch in ax.patches)) == ROWS)

        assert app.import_csv(filename=str(source.with_name('scatter.csv')))
        paint()
        table = app.getCurrentTable()
        scatter = dotPlotDialog(table, app=app, df=table.model.df, title='Dot Plot with Groups')
        scatter.yvar.set('X')
        scatter.xvar.set('Y')
        scatter.grouping.set('')
        scatter.grpvar.selection_clear(0, 'end')
        scatter.engine.set('Matplotlib')
        measure_plot('scatter', scatter, lambda ax: len(ax.collections[0].get_offsets()) == SCATTER_ROWS)
        return output
    finally:
        root.destroy()


def web_worker(source, started):
    import webview
    import start_web

    inputs = iter([source, source.with_name('scatter.csv')])
    start_web.Desktop._file = lambda *args, **kwargs: str(next(inputs))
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
                js(f"""
                    (() => {{
                      const scroller = document.querySelector('.grid-scroller');
                      const rowHeight = scroller.querySelector('.grid-row').offsetHeight;
                      const intervals = [], frames = [];
                      let ready = 0, absent = 0, blank = 0, mismatches = 0;
                      let last = performance.now(), step = 0, target = 0, ended = false;
                      let previousFrame;
                      function sampleFrame(time) {{
                        if (ended) return;
                        if (previousFrame !== undefined) frames.push(time - previousFrame);
                        previousFrame = time;
                        requestAnimationFrame(sampleFrame);
                      }}
                      requestAnimationFrame(sampleFrame);
                      const value = () => scroller.querySelector(
                        `[aria-rowindex="${{target + 2}}"] [aria-colindex="2"]`
                      )?.textContent.trim();
                      function move() {{
                        const now = performance.now();
                        if (step) {{
                          intervals.push(now - last);
                          const shown = value();
                          if (shown === String(target + 1)) ready++;
                          else if (shown === undefined) absent++;
                          else if (shown === '') blank++;
                          else mismatches++;
                        }}
                        if (step === {SCROLL_STEPS}) {{
                          ended = true;
                          const filledAtTick = value() === String(target + 1);
                          const finish = () => {{
                            const shown = value();
                            const elapsed = performance.now() - now;
                            if (shown === String(target + 1) || elapsed >= 1500) {{
                              window.benchmarkScroll = {{
                                intervals, ready, absent, blank, mismatches, expected: String(target + 1),
                                final: shown ?? null, settle: filledAtTick ? 0 : elapsed, frames,
                              }};
                            }} else setTimeout(finish, 10);
                          }};
                          finish();
                          return;
                        }}
                        last = now;
                        const top = ++step * {SCROLL_STRIDE};
                        target = top + 2;
                        scroller.scrollTop = top * rowHeight;
                        setTimeout(move, Math.max(0, {SCROLL_INTERVAL_MS} - (performance.now() - now)));
                      }}
                      move();
                    }})()
                """)
                until("!!window.benchmarkScroll")
                scrolling = js("window.benchmarkScroll")
                assert scrolling['final'] == scrolling['expected'] and not scrolling['mismatches'], scrolling
                output.update(scroll_metrics(scrolling['intervals'], scrolling['ready'], scrolling['settle']))
                output['scroll_absent_at_tick'] = scrolling['absent']
                output['scroll_blank_at_tick'] = scrolling['blank']
                frames = sorted(scrolling['frames'])
                assert len(frames) > 1
                output['scroll_raf_hz'] = round(1000 * len(frames) / sum(frames), 2)
                output['scroll_raf_p95_ms'] = round(frames[ceil(.95 * len(frames)) - 1], 2)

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

                def graph_menu(title):
                    js(f"[...document.querySelectorAll('nav details button')]"
                       f".find(el => el.textContent.trim() === {json.dumps(title)}).click()")

                def graph(key, complete):
                    tick = perf_counter()
                    click('dialog[open] .primary')
                    until(complete)
                    output[key + '_ms'] = elapsed(tick)
                    output[key + '_mib'] = memory(window)['total']

                graph_menu('时间序列图…')
                js("""
                    const dialog = document.querySelector('dialog[open]');
                    const columns = dialog.querySelector('select[multiple]');
                    for (const option of columns.options) option.selected = ['列1', '列4'].includes(option.textContent.trim());
                    columns.dispatchEvent(new Event('change'));
                    [...dialog.querySelectorAll('label')].find(el => el.textContent.trim() === '使用样本序号')
                        .querySelector('input').click();
                """)
                graph('trend', "document.querySelector('.trend-plot')?.dataset.ready === 'true'")
                graph_menu('单列直方图…')
                js(f"""
                    const input = [...document.querySelectorAll('dialog[open] label')]
                        .find(el => el.textContent.trim() === '组数（空白自动）').querySelector('input');
                    input.value = '{HISTOGRAM_BINS}';
                    input.dispatchEvent(new Event('input'));
                """)
                graph('histogram', "document.querySelector('.result-image[alt=单列直方图]')?.naturalWidth > 0")
                click('.toolbar button:first-child')
                until("document.querySelector('h1').textContent === 'scatter'")
                click('.toolbar button:nth-of-type(5)')
                graph('scatter', "document.querySelector('.scatter')?.dataset.ready === 'true'")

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
        import numpy as np
        import pandas as pd

        scatter_source = source.with_name('scatter.csv')
        pd.DataFrame({'X': np.arange(SCATTER_ROWS), 'Y': np.random.default_rng(20261126).normal(size=SCATTER_ROWS)}
                     ).to_csv(scatter_source, index=False)
        sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
        scatter_sha256 = hashlib.sha256(scatter_source.read_bytes()).hexdigest()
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
                sha256=sha256, scatter_sha256=scatter_sha256, samples=samples, medians=medians)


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
