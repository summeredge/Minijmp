"""K-means 分析对话框。"""

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np
import pandas as pd

from help_link import open_help
from multivariate_cluster import complete_numeric, kmeans_cluster
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from stat_table import StatTable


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
            raw, _ = complete_numeric(self.df, cols)
            limit = int(fields['elbow']) if fields['elbow'] else None
            if limit is not None:
                if not 2 <= limit <= 50:
                    raise ValueError('K 评价上限必须介于 2 和 50 之间。')
                total_k = limit * (limit + 1) // 2 + (k if k > limit else 0)
                starts = options['starts']
                work = raw.size * total_k * starts * (options['max_iter'] + 1)
                if starts * limit > 500 or work > 3_000_000_000:
                    raise ValueError('K 评价工作量过大，请减少 K 上限、初始化次数、迭代上限或数据规模。')
                if limit > len(np.unique(raw, axis=0)):
                    raise ValueError('K 评价上限不能超过不同有效观测的数量。')
            result = kmeans_cluster(self.df, cols, k, silhouette=self.silhouette.get(), **options)
            elbow = []
            if limit is not None:
                elbow = [(i, (result if i == k else kmeans_cluster(
                    self.df, cols, i, **options)).total_sse) for i in range(1, limit + 1)]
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
            fig = viewer.fig
            rows = 2 if elbow or result.silhouette is not None else 1
            scatter = fig.add_subplot(rows, 2, 1)
            profile = fig.add_subplot(rows, 2, 2)
            names = list(map(str, cols))
            for i, center in enumerate(result.centers, start=1):
                points = raw[result.labels == i]
                scatter.scatter(points[:, x], points[:, y], s=10, label=str(i))
                profile.plot(names, center, marker='o', label=str(i))
            scatter.set(xlabel=names[x], ylabel=names[y], title='聚类散点图')
            profile.set(title='聚类中心', ylabel=parameters['计算空间'])
            profile.tick_params(axis='x', labelrotation=35)
            scatter.legend()
            profile.legend()
            if elbow:
                ax = fig.add_subplot(rows, 2, 3)
                ax.plot(*zip(*elbow), marker='o')
                ax.set(xlabel='K', ylabel='总簇内平方和', title='K 值评价')
            if result.silhouette is not None:
                ax = fig.add_subplot(rows, 2, 4 if elbow else 3)
                start = 0
                for i in range(1, len(result.sizes) + 1):
                    score = np.sort(result.silhouette[result.labels == i])
                    ax.fill_betweenx(np.arange(start, start + len(score) + 1),
                                     np.r_[score, score[-1]], step='post', label=str(i))
                    start += len(score)
                ax.axvline(result.silhouette.mean(), color='black', linestyle='--')
                ax.set(xlim=(-1, 1), xlabel='轮廓系数', title='轮廓图')
                ax.legend()
            fig.tight_layout()
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, cols, parameters)

    def report(self, result, cols, parameters):
        n = len(result.labels)
        summary = {'有效观测数': n, '排除观测数': len(result.valid) - n, **parameters,
                   '所选解迭代次数': result.iterations,
                   '收敛状态': '已收敛' if result.converged else '达到迭代上限',
                   '弃用初始化次数': result.rejected_starts, '总簇内平方和': result.total_sse}
        if result.silhouette is not None:
            summary['平均轮廓系数'] = float(result.silhouette.mean())
        elif self.silhouette.get():
            summary['轮廓系数'] = '要求 2 ≤ K < 有效观测数 ≤ 5000'
        groups = range(1, len(result.sizes) + 1)
        self.app.print(StatTable(title='K-means 聚类', headers=['项目', '结果'], values=list(summary.items())))
        self.app.print(StatTable(title='簇摘要', headers=['聚类编号', '样本数', '占比', '簇内平方和'],
                                 values=list(zip(groups, result.sizes, result.sizes / n, result.sums_of_squares))))
        self.app.print(StatTable(title='聚类中心（计算空间）', headers=['聚类编号', *map(str, cols)],
                                 values=[(i, *center) for i, center in zip(groups, result.centers)]))
        self.app.print(StatTable(title='聚类均值（原始量纲）', headers=['聚类编号', *map(str, cols)],
                                 values=[(i, *center) for i, center in zip(groups, result.raw_centers)]))
        self.app.print(StatTable(title='聚类归属', headers=['来源行号', '聚类编号', '中心距离'],
                                 values=list(zip(np.flatnonzero(result.valid) + 1, result.labels, result.distances))))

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
