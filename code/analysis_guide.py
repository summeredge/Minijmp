"""Offline statistical method selection using existing application entry points."""
import tkinter as tk
from tkinter import ttk

from help_link import open_help
from pandastable_local.dialogs import apply_dialog_theme


from analysis_guide_catalog import GUIDE


class AnalysisGuide:
    def __init__(self, app):
        from doe_dialog import CreateDOE
        from doe_optimize_dialog import OptimizeRSM
        from doe_power_dialog import DOEPowerDialog

        self.app = app
        self.doe_actions = {'fractional': lambda: CreateDOE(app, fractional=True),
                            'ccd': lambda: CreateDOE(app, ccd=True),
                            'optimize': lambda: OptimizeRSM(app),
                            'doe_power': lambda: DOEPowerDialog(app)}
        self.main = tk.Toplevel(app.main)
        self.main.title('统计分析指南')
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', lambda event: open_help('stats.analysis_guide', parent=self.main))
        self.main.minsize(620, 300)
        form = ttk.Frame(self.main, padding=12)
        form.pack(fill='both', expand=True)
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text='分析目的').grid(row=0, column=0, sticky='w')
        self.purpose = ttk.Combobox(form, state='readonly', values=list(GUIDE))
        self.purpose.grid(row=0, column=1, sticky='ew', padx=8)
        ttk.Label(form, text='数据结构').grid(row=1, column=0, sticky='w')
        self.structure = ttk.Combobox(form, state='readonly')
        self.structure.grid(row=1, column=1, sticky='ew', padx=8, pady=6)
        self.options = ttk.Frame(form)
        self.options.grid(row=2, columnspan=2, sticky='nsew', pady=8)
        self.options.columnconfigure(1, weight=1)
        self.purpose.bind('<<ComboboxSelected>>', self.select_purpose)
        self.structure.bind('<<ComboboxSelected>>', self.show_methods)
        self.purpose.current(0)
        self.select_purpose()

    def select_purpose(self, event=None):
        self.structure.configure(values=list(GUIDE[self.purpose.get()]))
        self.structure.current(0)
        self.show_methods()

    def show_methods(self, event=None):
        for child in self.options.winfo_children():
            child.destroy()
        methods = GUIDE[self.purpose.get()][self.structure.get()]
        for row, (label, action, reason) in enumerate(methods):
            ttk.Button(self.options, text=label, command=lambda action=action: self.launch(action)).grid(
                row=row, column=0, sticky='ew', pady=4)
            ttk.Label(self.options, text=reason, wraplength=350).grid(row=row, column=1, sticky='w', padx=8)

    def launch(self, action):
        if action in self.doe_actions:
            return self.doe_actions[action]()
        if isinstance(action, tuple):
            method, *args = action
            return getattr(self.app, method)(*args)
        return getattr(self.app, action)()
