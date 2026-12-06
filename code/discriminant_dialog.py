"""判别分析、报告和跨工作表预测。"""

import tkinter as tk
from tkinter import messagebox, ttk

from discriminant_analysis import fit_discriminant
from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme
from sheet_context import SheetApp
from discriminant_report import (confusion_matrices, render_discriminant,
                                   report_discriminant, report_prediction)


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
        matrices = confusion_matrices(result)
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            render_discriminant(viewer.fig, result, columns, matrices)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.report(result, columns, parameters, matrices)

    def report(self, result, columns, parameters, matrices):
        report_discriminant(result, columns, parameters, matrices, self.app.print)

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
        report_prediction(result, self.model.classes, target.print)
