"""层次聚类对话框和来源工作表输出。"""

import tkinter as tk
from tkinter import messagebox, ttk

import pandas as pd

from help_link import open_help
from multivariate_cluster import hierarchical_cluster
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from cluster_report import render_hierarchical, report_hierarchical


class HierarchicalDialog:
    def __init__(self, parent, df, app, mode):
        self.app = SheetApp(app, app.getCurrentTable())
        self.df = df.copy(deep=True)
        self.mode = mode
        self.result = None
        observations = mode == 'observations'
        self.title = '观测聚类' if observations else '变量聚类'
        self.main = tk.Toplevel(parent)
        self.main.title(self.title)
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.help_topic = 'stats.cluster_observations' if observations else 'stats.cluster_variables'
        self.main.bind('<F1>', self.help)
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='both', expand=True)
        ttk.Label(controls, text='数值变量').grid(row=0, column=0, sticky='w')
        self.columns = tk.Listbox(controls, height=9, selectmode='extended', exportselection=False)
        self.columns.grid(row=1, column=0, rowspan=6, sticky='nsew')
        scrollbar = ttk.Scrollbar(controls, command=self.columns.yview)
        scrollbar.grid(row=1, column=1, rowspan=6, sticky='ns')
        self.columns.configure(yscrollcommand=scrollbar.set)
        self.names = list(df.select_dtypes(include='number', exclude='complex').columns)
        for name in self.names:
            self.columns.insert('end', str(name))
        self.metrics = ({'欧氏距离': 'euclidean', '曼哈顿距离': 'cityblock'} if observations
                        else {'1 − r': 'pearson', '1 − |r|': 'absolute_pearson'})
        self.methods = {'单连接': 'single', '完全连接': 'complete', '平均连接': 'average'}
        if observations:
            self.methods = {'Ward 法': 'ward', **self.methods}
        self.metric = self.field(controls, 1, '距离', self.metrics)
        self.method = self.field(controls, 2, '连接方法', self.methods)
        self.cut = self.field(controls, 3, '切割方式', ['聚类数', '切割高度'])
        self.threshold = self.field(controls, 4, '切割值', default='2')
        self.scale = tk.BooleanVar(self.main, value=observations)
        if observations:
            ttk.Checkbutton(controls, text='Z-score 标准化', variable=self.scale).grid(
                row=5, column=2, columnspan=2, sticky='w', padx=8)
        buttons = ttk.Frame(self.main, padding=8)
        buttons.pack(fill='x')
        self.run_button = ttk.Button(buttons, text='开始分析', command=self.run)
        self.run_button.pack(side='left')
        if observations:
            self.store_button = ttk.Button(buttons, text='写入聚类编号', command=self.store, state='disabled')
            self.store_button.pack(side='left', padx=6)
        ttk.Button(buttons, text='关闭', command=self.main.destroy).pack(side='right')

        ttk.Button(buttons, text='帮助', command=self.help).pack(side='right', padx=6)

    def help(self, event=None):
        open_help(self.help_topic, parent=self.main)
        return 'break'

    def field(self, parent, row, title, choices=(), default=''):
        ttk.Label(parent, text=title).grid(row=row, column=2, sticky='w', padx=8)
        value = tk.StringVar(self.main, value=next(iter(choices), default))
        widget = (ttk.Combobox(parent, textvariable=value, values=list(choices), state='readonly')
                  if choices else ttk.Entry(parent, textvariable=value))
        widget.grid(row=row, column=3, sticky='ew')
        return value

    def run(self):
        self.result = None
        if self.mode == 'observations':
            self.store_button.state(['disabled'])
        columns = [self.names[i] for i in self.columns.curselection()]
        try:
            self.app.require_current_data(self.df)
            threshold = self.threshold.get()
            cut = (dict(clusters=int(threshold)) if self.cut.get() == '聚类数'
                   else dict(height=float(threshold)))
            result = hierarchical_cluster(self.df, columns, mode=self.mode,
                                          metric=self.metrics[self.metric.get()],
                                          method=self.methods[self.method.get()],
                                          scale=self.scale.get(), **cut)
            parameters = {'连接方法': self.method.get(), '距离': self.metric.get(),
                          self.cut.get(): threshold}
            if self.mode == 'observations':
                parameters['标准化'] = 'Z-score' if self.scale.get() else '原始量纲'
            self.app.run_analysis(self.title, list(map(str, columns)), parameters,
                                  lambda: self.publish(result, columns, parameters, cut))
            self.result = result
            if self.mode == 'observations':
                self.store_button.state(['!disabled'])
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)

    def publish(self, result, columns, parameters, cut):
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            render_hierarchical(viewer.fig, result, columns, cut, self.mode, self.title)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise

        report_hierarchical(result, columns, parameters, self.mode, self.title, self.app.print)

    def store(self):
        try:
            table = self.app.getCurrentTable()
            frame = table.model.df
            if not frame.equals(self.df):
                raise ValueError('来源工作表已变更，请重新打开对话框并执行分析。')
            name = '聚类编号'
            suffix = 2
            while name in frame.columns:
                name = f'聚类编号_{suffix}'
                suffix += 1
            values = pd.array([pd.NA] * len(frame), dtype='Int64')
            values[self.result.valid] = self.result.labels
            table.storeCurrent()
            frame[name] = values
            table.redraw()
            table.tableChanged()
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)
