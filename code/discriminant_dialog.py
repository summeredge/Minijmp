"""判别分析、报告和跨工作表预测。"""

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from discriminant_analysis import fit_discriminant
from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from stat_table import StatTable


class DiscriminantDialog:
    title = '判别分析'

    def __init__(self, parent, df, app):
        self.app = SheetApp(app, app.getCurrentTable())
        self.workbook = app
        self.df = df.copy(deep=True)
        self.result = None
        self.main = tk.Toplevel(parent)
        self.main.title(self.title)
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='x')
        ttk.Label(controls, text='数值预测变量').grid(row=0, column=0, sticky='w')
        self.columns = tk.Listbox(controls, height=8, selectmode='extended', exportselection=False)
        self.columns.grid(row=1, column=0, rowspan=4, sticky='nsew')
        scroll = ttk.Scrollbar(controls, command=self.columns.yview)
        scroll.grid(row=1, column=1, rowspan=4, sticky='ns')
        self.columns.configure(yscrollcommand=scroll.set)
        self.names = list(df.select_dtypes(include='number', exclude='complex').columns)
        for name in self.names:
            self.columns.insert('end', str(name))
        self.response = self.field(controls, 1, '分类响应', list(map(str, df.columns)))
        self.response.set('')
        self.method = self.field(controls, 2, '模型', ['线性判别', '二次判别'])
        self.prior = self.field(controls, 3, '类别先验', ['相等', '样本比例'])
        self.loo = tk.BooleanVar(self.main)
        ttk.Checkbutton(controls, text='留一交叉验证（逐行重拟合）', variable=self.loo).grid(row=4, column=2, padx=6, sticky='w')
        actions = ttk.Frame(self.main, padding=8)
        actions.pack(fill='x')
        self.run_button = ttk.Button(actions, text='开始分析', command=self.run)
        self.run_button.pack(side='left')
        self.predict_button = ttk.Button(actions, text='预测新观测', command=self.open_prediction, state='disabled')
        self.predict_button.pack(side='left', padx=6)
        ttk.Button(actions, text='帮助', command=self.help).pack(side='right')
        ttk.Button(actions, text='关闭', command=self.main.destroy).pack(side='right', padx=6)

    def field(self, parent, row, label, choices, refresh=None):
        ttk.Label(parent, text=label).grid(row=row, column=2, sticky='w', padx=6)
        box = ttk.Combobox(parent, values=choices, state='readonly', postcommand=refresh)
        box.grid(row=row, column=3, sticky='ew')
        if choices:
            box.current(0)
        return box

    def help(self, event=None):
        open_help('stats.discriminant', parent=self.main)
        return 'break'

    def run(self):
        self.result = None
        self.predict_button.state(['disabled'])
        try:
            self.app.require_current_data(self.df)
            if self.response.current() < 0:
                raise ValueError('请选择分类响应列。')
            response = self.df.columns[self.response.current()]
            cols = [self.names[i] for i in self.columns.curselection()]
            method = 'lda' if self.method.current() == 0 else 'qda'
            prior = 'equal' if self.prior.current() == 0 else 'empirical'
            result = fit_discriminant(self.df, response, cols, method=method, prior=prior, loo=self.loo.get())
            parameters = {'模型': self.method.get(), '先验': self.prior.get(), '验证': '留一' if self.loo.get() else '回代'}
            names = list(map(str, cols))
            self.app.run_analysis(self.title, [str(response), *names], parameters,
                                  lambda: self.publish(result, names, parameters))
            self.training_columns = cols
            self.result = result
            self.predict_button.state(['!disabled'])
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)

    def publish(self, result, columns, parameters):
        model, training = result.model, result.training
        assessments = [('回代', training)]
        if result.cross_validation is not None:
            assessments.append(('留一交叉验证', result.cross_validation))
        matrices = []
        for label, prediction in assessments:
            confusion = np.array([[(prediction.predicted[result.actual == a] == b).sum()
                                   for b in model.classes] for a in model.classes])
            matrices.append((label, prediction, confusion))
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            fig = viewer.fig
            has_axes = model.directions is not None and model.directions.shape[1] > 0
            axes = iter(fig.subplots(2, 2).ravel())
            scatter = next(axes)
            for item in model.classes:
                mask = training.predicted == item
                scatter.scatter(*result.values[mask, :2].T, s=12, label=str(item))
            scatter.set(title='回代分类散点图', xlabel=columns[0], ylabel=columns[1])
            scatter.legend()
            if has_axes:
                ax = next(axes)
                coords = model.coordinates(result.values)
                for item in model.classes:
                    points = coords[result.actual == item]
                    ordinate = points[:, 1] if coords.shape[1] > 1 else np.zeros(len(points))
                    ax.scatter(points[:, 0], ordinate, s=12, label=str(item))
                ax.set(title='线性判别得分', xlabel='判别轴 1')
                if coords.shape[1] > 1:
                    ax.set_ylabel('判别轴 2')
                else:
                    ax.set_yticks([])
                ax.legend()
            for label, _, confusion in matrices:
                ax = next(axes)
                ax.imshow(confusion, cmap='Blues')
                for (i, j), count in np.ndenumerate(confusion):
                    ax.text(j, i, str(count), ha='center', va='center',
                            color='white' if count > confusion.max() / 2 else 'black')
                names = list(map(str, model.classes))
                ax.set(title=label + '混淆矩阵', xlabel='预测类别', ylabel='实际类别',
                       xticks=range(len(names)), xticklabels=names, yticks=range(len(names)), yticklabels=names)
            for unused in axes:
                fig.delaxes(unused)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, columns, parameters, matrices)

    def report(self, result, columns, parameters, matrices):
        model = result.model
        classes = list(map(str, model.classes))
        rows = np.flatnonzero(result.training.valid) + 1
        summary = {**parameters, '有效观测数': len(rows), '排除观测数': len(result.training.valid) - len(rows)}
        self.app.print(StatTable(title=self.title, headers=['项目', '结果'], values=list(summary.items())))
        self.app.print(StatTable(title='类别摘要', headers=['类别', '样本数', '先验', *columns],
                                 values=[(c, n, p, *m) for c, n, p, m in zip(classes, model.counts, model.priors, model.means)]))
        self.app.print(StatTable(title='判别函数中心化基准', headers=columns, values=[model.origin.tolist()]))
        coefficient_rows = []
        for c, (intercept, linear, quadratic) in zip(classes, model.coefficients()):
            coefficient_rows.append((c, '常数', intercept))
            coefficient_rows.extend((c, f'中心化 {name}', beta) for name, beta in zip(columns, linear))
            if quadratic is not None:
                for i in range(len(columns)):
                    for j in range(i, len(columns)):
                        coefficient_rows.append((c, f'中心化 {columns[i]} × {columns[j]}',
                                                 quadratic[i, j] * (1 if i == j else 2)))
        self.app.print(StatTable(title='判别函数系数', headers=['类别', '项', '系数'], values=coefficient_rows))
        for label, prediction, confusion in matrices:
            self.app.print(StatTable(title=label + '混淆矩阵', headers=['实际类别', *[f'预测：{c}' for c in classes]],
                                     values=[(c, *row) for c, row in zip(classes, confusion)]))
            self.app.print(StatTable(title=label + '正确率', headers=['类别', '正确率'],
                                     values=[*zip(classes, confusion.diagonal()/model.counts),
                                             ('总体', confusion.trace()/len(rows))]))
            self.app.print(StatTable(title=label + '分类结果', headers=['来源行号', '实际类别', '预测类别',
                                                                       *[f'后验概率：{c}' for c in classes]],
                                     values=[(i, str(a), str(b), *p) for i, a, b, p in
                                             zip(rows, result.actual, prediction.predicted, prediction.posterior)]))

    def open_prediction(self):
        if self.result is not None:
            if getattr(self, 'prediction_window', None) is not None and self.prediction_window.main.winfo_exists():
                self.prediction_window.main.lift()
                return
            self.prediction_window = DiscriminantPredictionDialog(
                self.main, self.workbook, self.result.model, self.training_columns)


class DiscriminantPredictionDialog:
    def __init__(self, parent, app, model, columns):
        self.app, self.model = app, model
        self.columns = columns
        self.main = tk.Toplevel(parent)
        self.main.title('预测新观测')
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='both', expand=True)
        ttk.Label(controls, text='待预测工作表').grid(row=0, column=0, sticky='w', padx=6)
        self.sheet = ttk.Combobox(controls, state='readonly', values=list(app.sheets))
        self.sheet.grid(row=0, column=1, sticky='ew')
        self.sheet.bind('<<ComboboxSelected>>', self.select_sheet)
        self.mapping = []
        for row, name in enumerate(columns, start=1):
            ttk.Label(controls, text=str(name)).grid(row=row, column=0, sticky='w', padx=6)
            box = ttk.Combobox(controls, state='readonly')
            box.grid(row=row, column=1, sticky='ew')
            self.mapping.append(box)
        self.sheet.current(0)
        self.select_sheet()
        self.run_button = ttk.Button(self.main, text='输出预测', command=self.run)
        self.run_button.pack(pady=6)

    def select_sheet(self, event=None):
        table = self.app.sheets.get(self.sheet.get())
        if table is None:
            return
        frame = table.model.df
        self.names = list(frame.select_dtypes(include='number', exclude='complex').columns)
        for source, box in zip(self.columns, self.mapping):
            box.configure(values=list(map(str, self.names)))
            if source in self.names:
                box.current(self.names.index(source))
            else:
                box.set('')

    def run(self):
        try:
            table = self.app.sheets.get(self.sheet.get())
            if table is None:
                raise ValueError('待预测工作表已关闭。')
            current = list(table.model.df.select_dtypes(include='number', exclude='complex').columns)
            if current != self.names:
                self.select_sheet()
                raise ValueError('待预测工作表的数值列已变更，请重新检查变量对应关系。')
            if any(box.current() < 0 for box in self.mapping):
                raise ValueError('请选择所有对应变量列。')
            cols = [self.names[box.current()] for box in self.mapping]
            target = SheetApp(self.app, table)
            result = self.model.predict(table.model.df, cols)
            target.run_analysis('判别分析新观测预测', list(map(str, cols)),
                                {'模型': self.model.method.upper(),
                                 '变量映射': [f'{source} → {dest}' for source, dest in zip(self.columns, cols)]},
                                lambda: self.report(target, result))
        except (ValueError, RuntimeError, KeyError) as exc:
            messagebox.showerror('预测新观测', str(exc), parent=self.main)

    def report(self, target, result):
        rows = [(i, None, *[None] * len(self.model.classes)) for i in range(1, len(result.valid)+1)]
        for i, name, posterior in zip(np.flatnonzero(result.valid), result.predicted, result.posterior):
            rows[i] = (int(i) + 1, str(name), *posterior)
        target.print(StatTable(title='判别分析新观测预测', headers=['来源行号', '预测类别',
                               *[f'后验概率：{c}' for c in self.model.classes]], values=rows))
