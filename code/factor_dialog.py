"""探索性因子分析的输入、报告和图形。"""

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from factor_analysis import fit_factors
from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from factor_report import render_factor, report_factor


class FactorDialog:
    title = '因子分析'

    def __init__(self, parent, df, app):
        self.app = SheetApp(app, app.getCurrentTable())
        self.df = df.copy(deep=True)
        self.result = None
        self.main = tk.Toplevel(parent)
        self.main.title(self.title)
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='both', expand=True)
        ttk.Label(controls, text='数值变量').grid(row=0, column=0, sticky='w')
        self.columns = tk.Listbox(controls, height=8, selectmode='extended', exportselection=False)
        self.columns.grid(row=1, column=0, rowspan=3, sticky='nsew')
        scrollbar = ttk.Scrollbar(controls, command=self.columns.yview)
        scrollbar.grid(row=1, column=1, rowspan=3, sticky='ns')
        self.columns.configure(yscrollcommand=scrollbar.set)
        self.names = list(df.select_dtypes(include='number', exclude='complex').columns)
        for col in self.names:
            self.columns.insert('end', str(col))
        self.method = self.field(controls, 1, '提取方法', ['主轴因子法', '最大似然因子法'])
        self.factors = self.field(controls, 2, '因子数', default='2')
        self.rotation = self.field(controls, 3, '旋转', ['Varimax', '不旋转'])
        buttons = ttk.Frame(self.main, padding=8)
        buttons.pack(fill='x')
        self.run_button = ttk.Button(buttons, text='开始分析', command=self.run)
        self.run_button.pack(side='left')
        self.store_button = ttk.Button(buttons, text='写入因子得分', command=self.store, state='disabled')
        self.store_button.pack(side='left', padx=6)
        ttk.Button(buttons, text='关闭', command=self.main.destroy).pack(side='right')
        ttk.Button(buttons, text='帮助', command=self.help).pack(side='right', padx=6)

    def field(self, parent, row, label, choices=(), default=''):
        ttk.Label(parent, text=label).grid(row=row, column=2, sticky='w', padx=8)
        value = tk.StringVar(self.main, value=next(iter(choices), default))
        widget = (ttk.Combobox(parent, textvariable=value, values=choices, state='readonly')
                  if choices else ttk.Entry(parent, textvariable=value))
        widget.grid(row=row, column=3, sticky='ew')
        return value

    def help(self, event=None):
        open_help('stats.factor', parent=self.main)
        return 'break'

    def run(self):
        self.result = None
        self.store_button.state(['disabled'])
        columns = [self.names[i] for i in self.columns.curselection()]
        try:
            self.app.require_current_data(self.df)
            method = 'pa' if self.method.get() == '主轴因子法' else 'ml'
            rotation = 'varimax' if self.rotation.get() == 'Varimax' else 'none'
            factors = int(self.factors.get())
            result = fit_factors(self.df, columns, factors, method=method, rotation=rotation)
            parameters = {'提取方法': self.method.get(), '因子数': factors, '旋转': self.rotation.get()}
            names = list(map(str, columns))
            self.app.run_analysis(self.title, names, parameters,
                                  lambda: self.publish(result, names, parameters))
            self.result = result
            self.store_button.state(['!disabled'])
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)

    def publish(self, result, columns, parameters):
        names = [f'因子{i+1}' for i in range(result.loadings.shape[1])]
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            render_factor(viewer.fig, result, columns, names)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, columns, names, parameters)

    def report(self, result, columns, names, parameters):
        report_factor(result, columns, names, parameters, self.app.print)

    def store(self):
        try:
            table = self.app.getCurrentTable()
            frame = table.model.df
            if not frame.equals(self.df):
                raise ValueError('来源工作表已变更，请重新打开对话框并执行分析。')
            table.storeCurrent()
            for i, score in enumerate(self.result.scores.T, start=1):
                base = f'因子{i}得分'
                name, suffix = base, 2
                while name in frame.columns:
                    name = f'{base}_{suffix}'
                    suffix += 1
                values = np.full(len(frame), np.nan)
                values[self.result.valid] = score
                frame[name] = values
            table.redraw()
            table.tableChanged()
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)
