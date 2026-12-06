"""K-means 分析对话框。"""

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np
import pandas as pd

from help_link import open_help
from cluster_report import fit_kmeans, render_kmeans, report_kmeans
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp


class KMeansDialog:
    def __init__(self, parent, df, app):
        self.app = SheetApp(app, app.getCurrentTable())
        self.df = df.copy(deep=True)
        self.main = tk.Toplevel(parent)
        self.main.title('K-means 聚类')
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)
        self.result = None
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='x')
        ttk.Label(controls, text='数值变量').grid(row=0, column=0, sticky='w')
        self.columns = tk.Listbox(controls, height=10, selectmode='extended', exportselection=False)
        self.columns.grid(row=1, column=0, rowspan=8, sticky='nsew')
        scrollbar = ttk.Scrollbar(controls, command=self.columns.yview)
        scrollbar.grid(row=1, column=1, rowspan=8, sticky='ns')
        self.columns.configure(yscrollcommand=scrollbar.set)
        self.names = list(df.select_dtypes(include='number', exclude='complex').columns)
        for col in self.names:
            self.columns.insert('end', str(col))
        self.fields = {}
        for row, (key, label, default) in enumerate([
            ('clusters', '聚类数 K', '2'), ('starts', '初始化次数', '10'),
            ('max_iter', '迭代上限', '100'), ('tolerance', '收敛容差', '0.000001'),
            ('seed', '随机种子（可选）', ''), ('elbow', 'K 评价上限（可选）', ''),
        ], start=1):
            ttk.Label(controls, text=label).grid(row=row, column=2, padx=8, sticky='w')
            value = self.fields[key] = tk.StringVar(self.main, value=default)
            ttk.Entry(controls, textvariable=value, width=16).grid(row=row, column=3, sticky='ew')
        self.scale = tk.BooleanVar(self.main, value=True)
        self.silhouette = tk.BooleanVar(self.main)
        ttk.Checkbutton(controls, text='Z-score 标准化', variable=self.scale).grid(row=7, column=2, sticky='w')
        ttk.Checkbutton(controls, text='计算轮廓系数', variable=self.silhouette).grid(row=8, column=2, sticky='w')
        axes = ttk.Frame(self.main, padding=8)
        axes.pack(fill='x')
        self.axes = []
        for label in ('散点图 X', 'Y'):
            ttk.Label(axes, text=label).pack(side='left', padx=3)
            box = ttk.Combobox(axes, state='readonly', width=16)
            box.pack(side='left')
            self.axes.append(box)
        self.columns.bind('<<ListboxSelect>>', self.update_axes)
        buttons = ttk.Frame(self.main, padding=8)
        buttons.pack(fill='x')
        self.run_button = ttk.Button(buttons, text='开始分析', command=self.run)
        self.run_button.pack(side='left')
        self.store_button = ttk.Button(buttons, text='写入编号和距离', command=self.store, state='disabled')
        self.store_button.pack(side='left', padx=6)
        ttk.Button(buttons, text='关闭', command=self.main.destroy).pack(side='right')
        ttk.Button(buttons, text='帮助', command=self.help).pack(side='right', padx=6)

    def help(self, event=None):
        open_help('stats.kmeans', parent=self.main)
        return 'break'

    def update_axes(self, event=None):
        names = [str(self.names[i]) for i in self.columns.curselection()]
        for i, box in enumerate(self.axes):
            previous = box.current()
            old = box.get()
            box.configure(values=names)
            if old in names and previous >= 0:
                box.current(names.index(old))
            elif len(names) > i:
                box.current(i)
            else:
                box.set('')

    def run(self):
        self.result = None
        self.store_button.state(['disabled'])
        cols = [self.names[i] for i in self.columns.curselection()]
        self.update_axes()
        x, y = [box.current() for box in self.axes]
        try:
            self.app.require_current_data(self.df)
            if min(x, y) < 0 or x == y:
                raise ValueError('请选择两个不同的散点图坐标变量。')
            fields = {key: value.get().strip() for key, value in self.fields.items()}
            options = dict(starts=int(fields['starts']), max_iter=int(fields['max_iter']),
                           tolerance=float(fields['tolerance']), scale=self.scale.get(),
                           seed=int(fields['seed']) if fields['seed'] else None)
            k = int(fields['clusters'])
            limit = int(fields['elbow']) if fields['elbow'] else None
            result, raw, elbow = fit_kmeans(self.df, cols, k, options, limit, self.silhouette.get())
            parameters = {'聚类数': k, '初始化次数': options['starts'], '迭代上限': options['max_iter'],
                          '容差': options['tolerance'], '随机种子': fields['seed'],
                          '计算空间': 'Z-score' if options['scale'] else '原始量纲'}
            self.app.run_analysis('K-means 聚类', list(map(str, cols)), parameters,
                                  lambda: self.publish(result, raw, cols, x, y, elbow, parameters))
            self.result = result
            self.store_button.state(['!disabled'])
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror('K-means 聚类', str(exc), parent=self.main)

    def publish(self, result, raw, cols, x, y, elbow, parameters):
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            render_kmeans(viewer.fig, result, raw, cols, x, y, elbow, parameters)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, cols, parameters)

    def report(self, result, cols, parameters):
        report_kmeans(result, cols, parameters, self.silhouette.get(), self.app.print)

    def store(self):
        try:
            table = self.app.getCurrentTable()
            frame = table.model.df
            if not frame.equals(self.df):
                raise ValueError('来源工作表已变更，请重新打开对话框并执行分析。')
            labels = pd.array([pd.NA] * len(frame), dtype='Int64')
            distances = np.full(len(frame), np.nan)
            labels[self.result.valid] = self.result.labels
            distances[self.result.valid] = self.result.distances
            table.storeCurrent()
            for base, values in [('K-means 聚类编号', labels), ('K-means 中心距离', distances)]:
                name, suffix = base, 2
                while name in frame.columns:
                    name = f'{base}_{suffix}'
                    suffix += 1
                frame[name] = values
            table.redraw()
            table.tableChanged()
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror('K-means 聚类', str(exc), parent=self.main)
