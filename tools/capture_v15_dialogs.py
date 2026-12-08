"""Render the V1.5.0 Tk dialogs for side-by-side evidence.

The V1.5.0 source is checked out read-only in a separate worktree. This script
imports it there and grabs the real Tk windows with PIL, matching the evidence
method used by the archived V1.5.0 dialog tests.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys


def capture(dialog, path: Path, keep_size: bool = False) -> None:
    from PIL import ImageGrab
    from time import sleep

    window = getattr(dialog, 'main', None) or getattr(dialog, 'window', None)
    if not keep_size:
        window.geometry('640x480+80+80')
    window.attributes('-topmost', True)
    window.deiconify()
    for _ in range(30):
        window.update_idletasks()
        window.update()
        sleep(0.1)
    left, top = window.winfo_rootx(), window.winfo_rooty()
    width, height = window.winfo_width(), window.winfo_height()
    print('  capture', path.name, left, top, width, height, 'mapped', window.winfo_ismapped())
    ImageGrab.grab(bbox=(left, top, left + width, top + height)).save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='V1.5.0 worktree')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.root / 'code'))
    args.output.mkdir(parents=True, exist_ok=True)

    import tkinter as tk
    import numpy as np
    import pandas as pd
    from MiniJMP import Minijmp

    root = tk.Tk()
    # Dialogs are transient to the app window; Tk will not map them while the
    # master is withdrawn, so the app window stays real (dialogs are topmost).
    root.geometry('800x600+0+0')
    root.update()
    Minijmp.start_logging = lambda self: None
    app = Minijmp(parent=root)
    rng = np.random.default_rng(3801)
    data = pd.DataFrame({
        '温度': rng.normal(22, 2, 120), '压力': rng.normal(3, .5, 120),
        '流量': rng.integers(1, 10, 120), '浓度': rng.integers(1, 3, 120),
        '批次': [f'A{index % 4}' for index in range(120)]})
    app.addSheet('ui-sample', data)

    from regression_dialog import RegressionDialog

    def show(title: str, builder) -> None:
        try:
            dialog = builder()
            capture(dialog, args.output / f'v1.5-{title}.png', keep_size=title == 'workspace')
            print(title, 'ok')
        except Exception as error:  # pragma: no cover - evidence helper
            print(title, 'failed:', error)
        finally:
            for widget in root.winfo_children():
                if isinstance(widget, tk.Toplevel):
                    widget.destroy()

    sheets = getattr(app, 'sheets', None)
    source = None
    for attribute in ('sheets', 'worksheets', 'tables', 'table'):
        value = getattr(app, attribute, None)
        if isinstance(value, dict) and value:
            source = next(iter(value.values()))
            break
        if value:
            source = value[0] if isinstance(value, (list, tuple)) else None
            if source:
                break
    if source is None:
        print('no worksheet handle:', sorted(name for name in vars(app) if not name.startswith('_')))
        root.destroy()
        return
    show('regression', lambda: RegressionDialog(source, data, app, model='OLS'))

    from sb_hist_dialog import singleHistoDialog

    def histogram():
        dialog = singleHistoDialog(source, df=data, app=app)
        dialog.xvar.set('温度')
        return dialog

    show('histogram', histogram)

    from pca_dialog import PCADialog
    show('pca', lambda: PCADialog(app=app, df=data))

    from capability_dialog import CapabilityDialog
    show('capability', lambda: CapabilityDialog(app=app, df=data, mode='正态能力'))

    def plot_builder():
        source.plotSelected()
        return source.pf

    show('plot-builder', plot_builder)

    from doe_dialog import CreateDOE
    show('doe-create', lambda: CreateDOE(app, bbd=True))

    def workspace():
        app.main.geometry('1100x700+80+60')
        app.main.update()
        return type('Window', (), {'main': app.main})()

    show('workspace', workspace)

    root.destroy()


if __name__ == '__main__':
    main()
