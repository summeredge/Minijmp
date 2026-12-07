"""Tk 统计结果表视图。"""
import csv
import io
import math
from numbers import Real
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from worksheet_core.table_export import escape_text
from stat_table import RESULT_BACKGROUND, LABEL_CELL_LIMIT, export_excel, export_png


def configure_result_styles(style):
    """Keep result content white without changing application-wide styles."""
    for name in ('Result.TFrame', 'Result.TLabel', 'Result.TMenubutton'):
        style.configure(name, background=RESULT_BACKGROUND)
        style.map(name, background=[('', RESULT_BACKGROUND)])
    style.configure('Result.Treeview', background=RESULT_BACKGROUND,
                    fieldbackground=RESULT_BACKGROUND, rowheight=26,
                    font=('Microsoft YaHei', 10))


class TableBlock(ttk.Frame):
    def __init__(self, parent, table, *, paginate=False):
        configure_result_styles(ttk.Style(parent))
        super().__init__(parent, padding=8, style='Result.TFrame')
        self.table = table
        self.paged = paginate or (len(table.display)+1)*len(table.headers) > LABEL_CELL_LIMIT
        self.titlebar = titlebar = ttk.Frame(self, style='Result.TFrame')
        titlebar.grid(row=0, column=0, sticky='w')
        self.menu_button = button = ttk.Menubutton(titlebar, text='导出', style='Result.TMenubutton')
        button.grid(row=0, column=1, sticky='e', padx=(8, 0))
        self.title_label = ttk.Label(titlebar, text=table.title, style='Result.TLabel',
                                    font=('Microsoft YaHei', 11, 'bold'))
        self.title_label.grid(row=0, column=0, sticky='ew')
        titlebar.columnconfigure(0, weight=1)
        titlebar.grid_propagate(False)
        self.fit_titlebar(parent.winfo_width())
        self.menu = tk.Menu(button, tearoff=False)
        for kind in ('Excel', 'PNG'):
            self.menu.add_command(label='导出 '+kind, command=lambda k=kind: self.export(k))
        self.menu.add_command(label='复制到 Excel', command=self.copy_to_excel)
        button.configure(menu=self.menu)
        body = ttk.Frame(self, style='Result.TFrame')
        body.grid(row=1, column=0, sticky='w')
        if self.paged:
            self._setup_pages(body)
            return
        for r, row in enumerate([table.headers] + table.display):
            for c, text in enumerate(row):
                ttk.Label(body, text=text, anchor='e' if c else 'w', style='Result.TLabel',
                          font=('Microsoft YaHei', 10, 'bold' if r == 0 else 'normal')).grid(
                    row=r, column=c, sticky='ew', padx=10, pady=3)

    def fit_titlebar(self, width):
        # Text 内嵌宽表仍可横向滚动；标题栏只占当前视口宽度，给菜单保留空间。
        self.titlebar.configure(width=max(1, width - 24),
                               height=max(self.title_label.winfo_reqheight(),
                                          self.menu_button.winfo_reqheight()))

    def copy_to_excel(self):
        output = io.StringIO(newline='')
        writer = csv.writer(output, delimiter='\t', lineterminator='\r\n')
        writer.writerow([escape_text(header) for header in self.table.headers])
        for values, shown in zip(self.table.values, self.table.display):
            # 显示值是格式化后的数字，按原值判断，避免把正常数值写成文本。
            writer.writerow([escape_text(text) if not isinstance(value, Real) else text
                             for value, text in zip(values, shown)])
        try:
            self.clipboard_clear()
            self.clipboard_append(output.getvalue())
        except tk.TclError as error:
            messagebox.showerror('复制失败', str(error), parent=self)

    def _setup_pages(self, body):
        # 同时限制行数与单页单元格数，不向 Tcl 装载整张表。
        self.page_size = min(100, max(1, LABEL_CELL_LIMIT // len(self.table.headers)))
        self.page_count = max(1, math.ceil(len(self.table.display) / self.page_size))
        self.page = 1
        self.page_number = tk.StringVar(self, '1')
        columns = [str(c) for c in range(len(self.table.headers))]
        body.configure(width=640, height=400)
        body.grid_propagate(False)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(body, columns=columns, show='headings',
                                 style='Result.Treeview')
        for c, header in enumerate(self.table.headers):
            self.tree.heading(str(c), text=header)
            self.tree.column(str(c), width=max(100, min(260, len(header)*14+20)),
                             minwidth=40, stretch=False, anchor='e' if c else 'w')
        vertical = ttk.Scrollbar(body, orient='vertical', command=self.tree.yview)
        horizontal = ttk.Scrollbar(body, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        navigation = ttk.Frame(self, style='Result.TFrame')
        navigation.grid(row=2, column=0, sticky='w', pady=(4, 0))
        for text, destination in [('首页', lambda: 1), ('上页', lambda: self.page-1)]:
            ttk.Button(navigation, text=text, width=5,
                       command=lambda target=destination: self.show_page(target())).pack(side='left')
        ttk.Label(navigation, text='第', style='Result.TLabel').pack(side='left')
        self.page_input = ttk.Spinbox(navigation, from_=1, to=self.page_count, width=6,
                                     textvariable=self.page_number,
                                     command=lambda: self.show_page(self.page_number.get()))
        self.page_input.pack(side='left')
        self.page_input.bind('<Return>', lambda event: self.show_page(self.page_number.get()))
        ttk.Label(navigation, text=f'/ {self.page_count} 页', style='Result.TLabel').pack(side='left')
        for text, destination in [('下页', lambda: self.page+1), ('末页', lambda: self.page_count)]:
            ttk.Button(navigation, text=text, width=5,
                       command=lambda target=destination: self.show_page(target())).pack(side='left')
        self.page_status = ttk.Label(navigation, style='Result.TLabel')
        self.page_status.pack(side='left', padx=8)
        for sequence, destination in [('<Prior>', lambda: self.page-1),
                                      ('<Next>', lambda: self.page+1),
                                      ('<Control-Home>', lambda: 1),
                                      ('<Control-End>', lambda: self.page_count)]:
            self.tree.bind(sequence, lambda event, target=destination: self.show_page(target()))
        self.show_page(1)

    def show_page(self, page):
        try:
            page = int(page)
        except ValueError:
            self.page_number.set(str(self.page))
            return 'break'
        self.page = max(1, min(self.page_count, page))
        self.page_number.set(str(self.page))
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        start = (self.page-1)*self.page_size
        stop = min(start+self.page_size, len(self.table.display))
        for index in range(start, stop):
            self.tree.insert('', 'end', iid=str(index), values=self.table.display[index])
        self.tree.yview_moveto(0)
        self.page_status.configure(text=f'{start+1 if stop else 0}–{stop} / '
                                       f'{len(self.table.display)} 行')
        return 'break'

    def destroy(self):
        super().destroy()
        self.table = None

    def export(self, kind):
        extension = '.xlsx' if kind == 'Excel' else '.png'
        filename = filedialog.asksaveasfilename(parent=self, defaultextension=extension,
            filetypes=[(kind, '*'+extension)])
        if not filename:
            return
        try:
            (export_excel if kind == 'Excel' else export_png)(self.table, filename)
        except Exception as error:
            messagebox.showerror('导出失败', str(error), parent=self)
