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
from pandastable_local.util import atomic_output, escape_text
from project_results import report_block
from sheet_context import SheetApp
from stat_table import StatTable


def _frequency_headers(columns):
    headers = ['行标签']
    used = set(headers)
    for label in map(str, columns):
        candidate = label
        suffix = 2
        while candidate in used:
            candidate = f'{label} ({suffix})'
            suffix += 1
        headers.append(candidate)
        used.add(candidate)
    return headers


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
            fig = viewer.fig
            rank = len(result.eigenvalues)
            cols = list(map(str, result.frequencies.columns))
            rows = list(map(str, result.frequencies.index))
            if self.mode == 'mca':
                cols = [f'{variable}={level}' for variable, level in result.frequencies.columns]
            nplots = 1 if rank == 0 else (2 if self.mode == 'mca' else 4)
            axes = iter(fig.subplots(1 if nplots < 4 else 2, min(nplots, 2), squeeze=False).ravel())
            scree = next(axes)
            scree.plot(range(1, rank+1), result.eigenvalues, 'o-')
            scree.set(title='惯量碎石图' if rank else '惯量为零，无有效坐标轴',
                      xlabel='维度', ylabel='惯量')
            if rank == 0:
                scree.axhline(0, color='gray')
            elif self.mode == 'mca':
                self.map_points(next(axes), '类别坐标图（类别主坐标）', result, [(cols, result.column_principal)])
            else:
                root = np.sqrt(np.sqrt(result.eigenvalues))
                self.map_points(next(axes), '行列对称双标图', result,
                                [(rows, result.row_standard * root), (cols, result.column_standard * root)])
                self.map_points(next(axes), '行主坐标图（列为标准坐标）', result,
                                [(rows, result.row_principal), (cols, result.column_standard)])
                self.map_points(next(axes), '列主坐标图（行为标准坐标）', result,
                                [(rows, result.row_standard), (cols, result.column_principal)])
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

    @staticmethod
    def write_details(writer, result):
        writer.writerow(['类型', '来源行号', '变量', '水平', '质量', '维度',
                         '主坐标', '标准坐标', '贡献度', 'cos²'])
        for kind, labels, mass, principal, standard, contribution, cos2 in [
            ('个体', result.frequencies.index, result.row_mass, result.row_principal,
             result.row_standard, result.row_contribution, result.row_cos2),
            ('类别', result.frequencies.columns, result.column_mass, result.column_principal,
             result.column_standard, result.column_contribution, result.column_cos2),
        ]:
            for i, label in enumerate(labels):
                identity = (label, '', '') if kind == '个体' else ('', *map(escape_text, label))
                for axis, values in enumerate(zip(principal[i], standard[i], contribution[i], cos2[i]), 1):
                    writer.writerow([kind, *identity, mass[i], axis, *values])

    def map_points(self, ax, title, result, series):
        for (labels, values), marker in zip(series, ['o', '^']):
            x = values[:, 0]
            y = values[:, 1] if values.shape[1] > 1 else np.zeros(len(values))
            points = ax.scatter(x, y, marker=marker)
            color = points.get_facecolors()[0]
            for name, a, b in zip(labels, x, y):
                ax.annotate(name, (a, b), color=color)
        ax.axvline(0, color='gray', alpha=.4)
        if len(result.eigenvalues) > 1:
            ax.axhline(0, color='gray', alpha=.4)
            ax.set_ylabel(f'维度 2 ({result.explained[1]:.1%})')
            ax.set_aspect('equal', adjustable='datalim')
        else:
            ax.set_yticks([])
        ax.set(title=title, xlabel=f'维度 1 ({result.explained[0]:.1%})')

    def report(self, result, parameters):
        mca = self.mode == 'mca'
        freq = result.frequencies
        rows = list(map(str, freq.index))
        cols = ([f'{variable}={level}' for variable, level in freq.columns]
                if mca else list(map(str, freq.columns)))
        rank = len(result.eigenvalues)
        shown_dims = min(rank, 5) if mca else rank
        summary = {**parameters, '总惯量': result.inertia, '有效维度': rank}
        if mca:
            summary.update({
                '明细展示': (f'前 {shown_dims}/{rank} 维、前 {min(len(rows), 100)}/{len(rows)} 个体、'
                             f'前 {min(len(cols), 200)}/{len(cols)} 类别'),
                '省略范围': '超出上述范围的明细可在分析窗口导出；下表保留全部维度的惯量。',
            })
        if result.valid is not None:
            summary['有效观测数'] = int(result.valid.sum())
            summary['排除观测数'] = int((~result.valid).sum())
        else:
            summary['总频数'] = freq.to_numpy(dtype=float).sum()
            summary['零边际行'] = '、'.join(map(str, result.zero_rows)) or '无'
            summary['零边际列'] = '、'.join(map(str, result.zero_columns)) or '无'
        blocks = [StatTable(title=self.title, headers=['项目', '结果'], values=list(summary.items()))]
        if not mca:
            blocks.append(StatTable(title='有效频数列联表', headers=_frequency_headers(freq.columns),
                                    values=[(label, *row) for label, row in zip(rows, freq.to_numpy())]))
        blocks.append(StatTable(title='维度惯量', headers=['维度', '奇异值', '特征值', '惯量比例'],
                                values=zip(range(1, rank+1), np.sqrt(result.eigenvalues),
                                           result.eigenvalues, result.explained)))
        dims = range(1, shown_dims+1)
        headers = ['标签', '质量', *[f'主坐标 {i}' for i in dims], *[f'贡献度 {i}' for i in dims],
                   *[f'cos² {i}' for i in dims]]
        for name, labels, mass, coord, contrib, cos2 in [
            ('个体' if mca else '行', rows[:100] if mca else rows, result.row_mass,
             result.row_principal, result.row_contribution, result.row_cos2),
            ('类别' if mca else '列', cols[:200] if mca else cols, result.column_mass,
             result.column_principal, result.column_contribution, result.column_cos2),
        ]:
            blocks.append(StatTable(
                title=f'{name}坐标及表示质量', headers=headers,
                values=[(label, weight, *xy[:shown_dims], *ct[:shown_dims], *cs[:shown_dims])
                        for label, weight, xy, ct, cs in zip(labels, mass, coord, contrib, cos2)]))
        return blocks
