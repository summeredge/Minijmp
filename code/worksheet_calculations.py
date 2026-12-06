"""Unstack, random sampling/generation, and probability distribution tools."""
import tkinter as tk
from tkinter import messagebox, ttk

import pandas as pd

from pandastable_local.dialogs import apply_dialog_theme
from worksheet_formulas import column_labels


from worksheet_calculation_core import (DISTRIBUTIONS, OPERATIONS, distribution_parameters,
                                        distribution_values, probability_input, random_values,
                                        sample_rows, unstack_columns)


class WorksheetCalculationDialog:
    def __init__(self, app, mode):
        self.app = app
        self.table = app.getCurrentTable()
        self.df = self.table.model.df
        self.mode = mode
        self.main = tk.Toplevel(app.main)
        self.main.transient(app.main)
        self.main.title(mode)
        self.main.resizable(False, False)
        apply_dialog_theme(self.main, app.main)
        self.body = ttk.Frame(self.main, padding=10)
        self.body.pack(fill='both', expand=True)
        self.body.columnconfigure(1, weight=1)
        self.fields = {}
        self.columns = column_labels(self.df)
        self.row = 0

        if mode == '逆堆叠列':
            self.field('data', '数据列', '', self.columns)
            self.field('group', '分组列', '', self.columns)
        elif mode == '从列随机抽样':
            ttk.Label(self.body, text='抽样列').grid(row=self.row, column=0, sticky='nw')
            self.selection = tk.Listbox(self.body, height=6, selectmode='extended',
                                        exportselection=False)
            self.selection.insert('end', *self.columns)
            self.selection.grid(row=self.row, column=1, sticky='ew')
            self.row += 1
            self.field('replace', '抽样方式', '无放回', ('无放回', '有放回'))
        else:
            choices = [name for name, spec in DISTRIBUTIONS.items() if mode == '生成随机数据' or spec[1] is not None]
            distribution = self.field('distribution', '分布', choices[0], choices)
            distribution.bind('<<ComboboxSelected>>', self.set_parameters)
            self.parameters = [self.field(f'p{i}', '', '') for i in range(2)]
            self.set_parameters()
        if mode in ('生成随机数据', '从列随机抽样'):
            self.field('count', '样本量', '10')
            self.field('seed', '随机种子（可选）', '')
        if mode == '概率分布':
            self.field('operation', '计算', next(iter(OPERATIONS)), tuple(OPERATIONS))
            self.field('input', '输入', '常数', ['常数', *self.columns])
            self.field('constant', '常数值', '0')
            self.field('output', '输出位置', '新工作表', ('新工作表', '当前工作表新列'))
            self.field('name', '结果列名', '概率分布结果')
        buttons = ttk.Frame(self.body)
        buttons.grid(row=self.row, column=0, columnspan=2, sticky='e', pady=(8, 0))
        ttk.Button(buttons, text='确定', command=self.apply).pack(side='left', padx=(0, 4))
        ttk.Button(buttons, text='取消', command=self.main.destroy).pack(side='left')
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.grab_set()

    def field(self, key, label, value, choices=None):
        caption = ttk.Label(self.body, text=label)
        caption.grid(row=self.row, column=0, sticky='w', padx=(0, 8), pady=2)
        var = self.fields[key] = tk.StringVar(self.main, value)
        widget = (ttk.Entry(self.body, textvariable=var, width=27) if choices is None else
                  ttk.Combobox(self.body, textvariable=var, values=choices, state='readonly', width=25))
        widget.grid(row=self.row, column=1, sticky='ew', pady=2)
        widget.caption = caption
        self.row += 1
        return widget

    def set_parameters(self, event=None):
        spec = DISTRIBUTIONS[self.fields['distribution'].get()]
        for i, widget in enumerate(self.parameters):
            if i < len(spec[2]):
                widget.caption.configure(text=spec[2][i])
                self.fields[f'p{i}'].set(spec[3][i])
                widget.caption.grid()
                widget.grid()
            else:
                widget.caption.grid_remove()
                widget.grid_remove()

    def result(self, fields):
        if self.mode == '逆堆叠列':
            if not fields['data'] or not fields['group'] or fields['data'] == fields['group']:
                raise ValueError('请选择不同的数据列和分组列。')
            return unstack_columns(*(self.df.iloc[:, self.columns.index(fields[key])] for key in ('data', 'group')))
        if self.mode != '从列随机抽样':
            distribution = DISTRIBUTIONS[fields['distribution']][0]
            pars = distribution_parameters(distribution, [fields['p0'], fields['p1']])
        if self.mode == '概率分布':
            name = fields['name'].strip()
            if not name:
                raise ValueError('请输入结果列名。')
            constant = fields['input'] == '常数'
            source = fields['constant'] if constant else self.df.iloc[:, self.columns.index(fields['input'])]
            output = distribution_values(distribution, pars, OPERATIONS[fields['operation']], probability_input(source))
            if fields['output'] == '新工作表':
                return pd.DataFrame({name: output})
            self.table.add_calculation_column(name, output, broadcast=constant)
            return None
        count = int(fields['count'])
        seed = int(fields['seed']) if fields['seed'] else None
        if seed is not None and seed < 0:
            raise ValueError('随机种子须为非负整数。')
        if self.mode == '生成随机数据':
            return pd.DataFrame({fields['distribution']: random_values(distribution, pars, count, seed)})
        selection = list(self.selection.curselection())
        if not selection:
            raise ValueError('请至少选择一列。')
        return sample_rows(self.df.iloc[:, selection], count, seed, fields['replace'] == '有放回')

    def apply(self):
        try:
            if self.app.getCurrentTable() is not self.table or self.table.model.df is not self.df:
                raise ValueError('来源工作表已变化，请重新打开工具。')
            frame = self.result({key: value.get() for key, value in self.fields.items()})
            if frame is not None:
                self.app.addSheet(self.mode, frame, finish_edits=False)
        except (ValueError, TypeError, OverflowError, MemoryError) as exc:
            messagebox.showerror(self.mode, f'无法计算，请检查输入。\n{exc}', parent=self.main)
            return
        self.main.destroy()
