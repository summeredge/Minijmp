"""简单和多重对应分析的 Tk 输入、图形与报告。"""

import csv
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

from correspondence_analysis import correspondence_categories, correspondence_table, multiple_correspondence
from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme
from pandastable_local.import_limits import MAX_METADATA_BYTES
from pandastable_local.util import atomic_output
from project_results import report_block
from sheet_context import SheetApp
from correspondence_report import render_correspondence, report_correspondence, write_details


class CorrespondenceDialog:
    def __init__(self, parent, df, app, mode):
        self.app = SheetApp(app, app.getCurrentTable())
        self.df = df.copy(deep=True)
        self.mode = mode
        self.result = None
        self.title = '简单对应分析' if mode == 'ca' else '多重对应分析'
        self.main = tk.Toplevel(parent)
        self.main.title(self.title)
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)
        controls = ttk.Frame(self.main, padding=8)
        controls.pack(fill='both', expand=True)
        if mode == 'ca':
            self.input = ttk.Combobox(controls, values=['分类变量', '频数列联表'], state='readonly')
            self.input.pack(fill='x')
            self.input.current(0)
            self.input.bind('<<ComboboxSelected>>', self.update_columns)
        selection = ttk.LabelFrame(controls, text='变量列', padding=5)
        selection.pack(fill='both', expand=True, pady=4)
        self.columns = tk.Listbox(selection, height=8, selectmode='extended', exportselection=False)
        self.columns.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(selection, command=self.columns.yview)
        scrollbar.pack(side='right', fill='y')
        self.columns.configure(yscrollcommand=scrollbar.set)
        if mode == 'ca':
            self.labels_frame = ttk.Frame(controls)
            self.labels_frame.pack(fill='x')
            ttk.Label(self.labels_frame, text='频数行标签').pack(side='left')
            self.labels = ttk.Combobox(self.labels_frame, values=['使用工作表索引', *map(str, df.columns)],
                                       state='readonly')
            self.labels.pack(side='left', padx=4)
            self.labels.current(0)
        self.update_columns()
        actions = ttk.Frame(self.main, padding=8)
        actions.pack(fill='x')
        self.run_button = ttk.Button(actions, text='开始分析', command=self.run)
        self.run_button.pack(side='left')
        if mode == 'mca':
            self.export_button = ttk.Button(actions, text='导出完整明细', command=self.export_details,
                                            state='disabled')
            self.export_button.pack(side='left', padx=6)
        ttk.Button(actions, text='关闭', command=self.main.destroy).pack(side='right')
        ttk.Button(actions, text='帮助', command=self.help).pack(side='right', padx=6)

    def update_columns(self, event=None):
        self.names = list(self.df.columns)
        if self.mode == 'ca':
            if self.input.current() == 1:
                self.labels_frame.pack(fill='x')
                self.names = list(self.df.select_dtypes(include='number', exclude='complex').columns)
            else:
                self.labels_frame.pack_forget()
        self.columns.delete(0, 'end')
        for name in self.names:
            self.columns.insert('end', str(name))

    def help(self, event=None):
        open_help(f'stats.{self.mode}', parent=self.main)
        return 'break'

    def run(self):
        self.result = None
        if self.mode == 'mca':
            self.export_button.state(['disabled'])
        names = [self.names[i] for i in self.columns.curselection()]
        try:
            self.app.require_current_data(self.df)
            if self.mode == 'mca':
                result = multiple_correspondence(self.df, names)
                parameters = {'输入': '分类变量', '惯量口径': '完整指示矩阵原始惯量'}
            elif self.input.current() == 0:
                if len(names) != 2:
                    raise ValueError('简单对应分析请选择两列分类变量。')
                result = correspondence_categories(self.df, *names)
                parameters = {'输入': '分类变量', '行变量': str(names[0]), '列变量': str(names[1])}
            else:
                if len(names) < 2 or len(set(names)) != len(names):
                    raise ValueError('请选择至少两个不同的频数列。')
                table = self.df.loc[:, names].copy()
                if not table.columns.is_unique:
                    raise ValueError('频数列名须唯一。')
                label = self.labels.current()
                if label > 0:
                    source = self.df.columns[label-1]
                    values = self.df.iloc[:, label-1]
                    if source in names or values.isna().any() or not values.is_unique:
                        raise ValueError('行标签须唯一且完整，并与频数列分开。')
                    table.index = values
                result = correspondence_table(table)
                parameters = {'输入': '频数列联表', '行标签': self.labels.get()}
            self.app.run_analysis(self.title, list(map(str, names)), parameters,
                                  lambda: self.publish(result, parameters))
            self.result = result
            if self.mode == 'mca':
                self.export_button.state(['!disabled'])
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)

    def publish(self, result, parameters):
        blocks = self.report(result, parameters)
        if self.mode == 'mca':
            encoded = json.dumps([report_block(block, '\n') for block in blocks], ensure_ascii=False)
            if len(encoded.encode('utf-8')) > MAX_METADATA_BYTES // 2:
                raise ValueError('多重对应分析报告超过单次输出上限，请减少分类水平或标签长度。')
        viewer = self.app.showPlotViewer(deferred=True)
        try:
            render_correspondence(viewer.fig, result, self.mode)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        for block in blocks:
            self.app.print(block)

    def export_details(self):
        filename = filedialog.asksaveasfilename(
            parent=self.main, defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if not filename:
            return
        try:
            with atomic_output(filename) as temporary:
                with open(temporary, 'w', newline='', encoding='utf-8-sig') as stream:
                    self.write_details(csv.writer(stream), self.result)
        except OSError as exc:
            messagebox.showerror(self.title, str(exc), parent=self.main)

    write_details = staticmethod(write_details)

    def report(self, result, parameters):
        return report_correspondence(result, parameters, self.mode, self.title)
