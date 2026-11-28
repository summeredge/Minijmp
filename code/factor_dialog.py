"""探索性因子分析的输入、报告和图形。"""

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from factor_analysis import fit_factors
from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from stat_table import StatTable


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
            scree, loading, heatmap, scores = viewer.fig.subplots(2, 2).ravel()
            scree.plot(range(1, len(columns)+1), result.eigenvalues, marker='o')
            scree.set(title='相关矩阵碎石图', xlabel='序号', ylabel='特征值')
            two = len(names) > 1
            loading_y = result.rotated[:, 1] if two else np.zeros(len(columns))
            loading.scatter(result.rotated[:, 0], loading_y)
            for x, y, name in zip(result.rotated[:, 0], loading_y, columns):
                loading.annotate(name, (x, y))
            loading.set(title='因子载荷图', xlabel=names[0], xlim=(-1.1, 1.1),
                        ylabel=names[1] if two else '', ylim=(-1.1, 1.1))
            if not two:
                loading.set_yticks([])
            image = heatmap.imshow(result.rotated, aspect='auto', cmap='RdBu_r', vmin=-1, vmax=1)
            heatmap.set(title='载荷热力图', xticks=range(len(names)), xticklabels=names,
                        yticks=range(len(columns)), yticklabels=columns)
            viewer.fig.colorbar(image, ax=heatmap)
            if two:
                scores.scatter(result.scores[:, 0], result.scores[:, 1], s=10)
                scores.set(title='因子得分散点图', xlabel=names[0], ylabel=names[1])
            else:
                scores.hist(result.scores[:, 0])
                scores.set(title='因子得分分布', xlabel=names[0], ylabel='频数')
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, columns, names, parameters)

    def report(self, result, columns, names, parameters):
        rows = np.flatnonzero(result.valid) + 1
        p = len(columns)
        summary = {'有效观测数': len(rows), '排除观测数': len(result.valid)-len(rows),
                   **parameters, '模型状态': '已收敛', '总体 KMO': result.kmo,
                   'Bartlett 卡方': result.bartlett_statistic, 'Bartlett 自由度': result.bartlett_df,
                   'Bartlett p 值': result.bartlett_p, '得分方法': '回归法（样本相关矩阵）'}
        for title, headers, values in [
            (self.title, ['项目', '结果'], list(summary.items())),
            ('相关矩阵', ['变量', *columns], [[c, *row] for c, row in zip(columns, result.correlation)]),
            ('相关矩阵特征值', ['序号', '特征值'], list(enumerate(result.eigenvalues, 1))),
            ('初始因子载荷', ['变量', *names], [[c, *row] for c, row in zip(columns, result.loadings)]),
            ('最终因子载荷', ['变量', *names], [[c, *row] for c, row in zip(columns, result.rotated)]),
            ('共同度与特殊方差', ['变量', '共同度', '特殊方差', 'KMO'],
             list(zip(columns, result.communalities, result.uniqueness, result.variable_kmo))),
            ('因子解释方差', ['因子', '旋转前', '最终', '最终占总方差比例'],
             list(zip(names, (result.loadings**2).sum(0), (result.rotated**2).sum(0),
                      (result.rotated**2).sum(0)/p))),
            ('得分系数', ['变量', *names], [[c, *row] for c, row in zip(columns, result.score_coefficients)]),
            ('因子得分', ['来源行号', *names], [[i, *score] for i, score in zip(rows, result.scores)]),
        ]:
            self.app.print(StatTable(title=title, headers=headers, values=values))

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
