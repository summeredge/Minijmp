"""完整过程能力窗口；后台拟合，结果固定在来源工作表快照。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import pandas as pd
from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk

from pandastable_local.dialogs import apply_dialog_theme
from pandastable_local.util import atomic_output, save_frame
from improvement_chart import SPLITS
from sheet_context import SheetApp, export_source_labels
from stat_table import StatTable, TableBlock, display_value


MODES = ['正态能力', '非正态能力', '变换诊断', '正态 Sixpack', '非正态 Sixpack']
DISTRIBUTIONS = {'Weibull': 'weibull', 'Lognormal': 'lognormal', 'Gamma': 'gamma'}
TRANSFORMS = {'无': None, 'Box-Cox': 'boxcox', 'Johnson SU': 'johnson'}
COMPARE_MODES = [mode for mode in MODES if mode != '变换诊断']
COMPARE_LABEL = '启用阶段对比（改善前/改善后）'
SPLIT_LABELS = {name: key for key, name in SPLITS.items()}


class CapabilityToolbar(NavigationToolbar2Tk):
    toolitems = (
        ('复位', '复位视图', 'home', 'home'),
        ('后退', '返回上个视图', 'back', 'back'),
        ('前进', '前进到下个视图', 'forward', 'forward'),
        ('平移', '拖动平移坐标', 'move', 'pan'),
        ('缩放', '框选区域缩放', 'zoom_to_rect', 'zoom'),
    )


class CapabilityDialog:
    def __init__(self, parent=None, df=None, app=None, mode='正态能力'):
        source = parent if hasattr(parent, 'model') else app.getCurrentTable()
        self.app = SheetApp(app, source)
        self.df = df.copy(deep=True)
        self.result = self.future = None
        self.tables, self.blocks = {}, {}
        self.cancel_event = Event()
        self._closed = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='capability')
        self.main = tk.Toplevel(parent)
        self.main.title('过程能力分析与 Sixpack')
        self.main.geometry('900x680')
        self.main.minsize(760, 580)
        apply_dialog_theme(self.main)
        self.main.protocol('WM_DELETE_WINDOW', self.close)
        self.main.bind('<Destroy>', self.close, add='+')
        self.main.bind('<Escape>', lambda event: self.cancel())
        self.main.bind('<F1>', self.help)
        controls = ttk.Frame(self.main, padding=6)
        controls.pack(fill='x')
        controls.columnconfigure(1, weight=1)
        controls.columnconfigure(3, weight=1)
        self.fields = {}
        columns = list(self.df.columns)
        labels = (columns if all(isinstance(c, str) and c for c in columns) else
                  [f'[{i+1}] {c} ({type(c).__name__})' for i, c in enumerate(columns)])
        self.column_map = dict(zip(labels, columns))
        specs = [
            (('measurement', '测量列', '', labels), ('mode', '分析类型', mode, MODES)),
            (('lsl', '规格下限 LSL（可空）', '', None), ('usl', '规格上限 USL（可空）', '', None)),
            (('target', '目标 Target（可空）', '', None), ('confidence', '置信水平（%）', '95', None)),
            (('subgroup', '子组 ID 列（优先）', '', [''] + labels), ('size', '连续子组大小', '1', None)),
            (('distribution', '非正态分布', 'Weibull', list(DISTRIBUTIONS)), ('transform', '正态化变换', 'Box-Cox' if mode == '变换诊断' else '无', list(TRANSFORMS))),
            (('lambda', '固定 λ（空白为估计）', '', None), ('k', '能力总宽 Kσ', '6', None)),
            (('missing', '缺失值', '报错', ['报错', '删除不完整行']), ('recent', '最近子组图数量', '25', None)),
        ]
        for row, pair in enumerate(specs):
            for col, (key, label, default, choices) in zip((0, 2), pair):
                ttk.Label(controls, text=label).grid(row=row, column=col, sticky='w', padx=4, pady=2)
                var = self.fields[key] = tk.StringVar(self.main, default)
                widget = (ttk.Entry(controls, textvariable=var) if choices is None else
                          ttk.Combobox(controls, textvariable=var, values=choices, state='readonly'))
                widget.grid(row=row, column=col+1, sticky='ew', padx=4, pady=2)
        self.stage_compare = tk.BooleanVar(self.main, False)
        ttk.Checkbutton(controls, text=COMPARE_LABEL, variable=self.stage_compare,
                        command=self.toggle_compare).grid(
                            row=len(specs), column=0, columnspan=4, sticky='w', padx=4, pady=2)
        self.compare_frame = ttk.LabelFrame(self.main, text='阶段对比设置', padding=4)
        self.compare_split = tk.StringVar(self.main, SPLITS['stage'])
        self.compare_stage = tk.StringVar(self.main, '')
        self.compare_time = tk.StringVar(self.main, '')
        self.compare_cutoff = tk.StringVar(self.main, '')
        rows = [(('compare_split', '阶段划分', list(SPLIT_LABELS), self.compare_split),
                 ('compare_stage', '阶段标识列', [''] + labels, self.compare_stage)),
                (('compare_time', '时间列', [''] + labels, self.compare_time),
                 ('compare_cutoff', '分界时间', None, self.compare_cutoff))]
        self.compare_widgets = {}
        for index, pair in enumerate(rows):
            for col, (key, label, choices, var) in zip((0, 2), pair):
                ttk.Label(self.compare_frame, text=label).grid(
                    row=index, column=col, sticky='w', padx=4, pady=2)
                widget = (ttk.Entry(self.compare_frame, textvariable=var) if choices is None
                          else ttk.Combobox(self.compare_frame, textvariable=var,
                                            values=choices, state='readonly'))
                widget.grid(row=index, column=col+1, sticky='ew', padx=4, pady=2)
                self.compare_widgets[key] = widget
        self.compare_frame.columnconfigure(1, weight=1)
        self.compare_frame.columnconfigure(3, weight=1)
        ttk.Label(self.compare_frame, wraplength=800, text=(
            '两阶段共用当前测量列、LSL/USL/Target、子组、分布、置信水平与 K；'
            '在原始测量尺度比较，不支持两阶段分别拟合 Box-Cox 或 Johnson 后比较能力指数。')).grid(
                row=2, column=0, columnspan=4, sticky='w', padx=4, pady=(2, 0))
        self.compare_split.trace_add('write', lambda *_: self.compare_mode_state())
        actions = ttk.Frame(self.main, padding=6)
        actions.pack(fill='x')
        self.actions = actions
        self.fit_button = ttk.Button(actions, text='分析', command=self.fit)
        self.fit_button.pack(side='left')
        self.cancel_button = ttk.Button(actions, text='取消计算', command=self.cancel, state='disabled')
        self.cancel_button.pack(side='left', padx=4)
        ttk.Button(actions, text='打开图形', command=self.plot).pack(side='left')
        ttk.Button(actions, text='完整报告', command=self.report).pack(side='left', padx=4)
        ttk.Button(actions, text='帮助', command=self.help).pack(side='right')
        ttk.Button(actions, text='关闭', command=self.close).pack(side='right', padx=4)
        self.progress = ttk.Progressbar(self.main, mode='indeterminate')
        self.progress.pack(fill='x', padx=6)
        self.status = tk.StringVar(self.main, '按打开时快照分析；规格限至少填一侧，变换诊断可不填。')
        ttk.Label(self.main, textvariable=self.status, wraplength=740).pack(fill='x', padx=6)
        outputs = ttk.Frame(self.main, padding=6)
        outputs.pack(side='bottom', fill='x')
        ttk.Button(outputs, text='当前表写入新工作表', command=self.to_sheet).pack(side='left')
        ttk.Button(outputs, text='导出当前表 CSV / Excel', command=self.export).pack(side='left', padx=4)
        self.notebook = ttk.Notebook(self.main)
        self.notebook.pack(fill='both', expand=True, padx=6, pady=4)
        self.poll_id = self.main.after(100, self.poll)

    def toggle_compare(self):
        """默认不勾选；勾选后才创建/显示对比设置，普通流程不变。"""
        if self.stage_compare.get():
            self.compare_frame.pack(fill='x', padx=6, pady=(0, 4), before=self.actions)
            self.compare_mode_state()
        else:
            self.compare_frame.pack_forget()

    def compare_mode_state(self):
        by_stage = self.split_mode() == 'stage'
        self.compare_widgets['compare_stage'].configure(
            state='readonly' if by_stage else 'disabled')
        for key in ('compare_time', 'compare_cutoff'):
            self.compare_widgets[key].configure(state='disabled' if by_stage else 'normal')

    def split_mode(self):
        """下拉框显示名映射到 stage/time；未知选项报错，不隐式当作时间模式。"""
        label = self.compare_split.get()
        if label not in SPLIT_LABELS:
            raise ValueError('未知的阶段划分方式：%s；请选择阶段列或时间分界点。' % label)
        return SPLIT_LABELS[label]

    def comparison(self):
        """阶段对比设置；测量列、规格、子组、分布与 K 沿用同一窗口的字段。"""
        fields = {key: var.get().strip() for key, var in self.fields.items()}
        if fields['measurement'] not in self.column_map:
            raise ValueError('请选择测量列。')
        if fields['mode'] not in COMPARE_MODES:
            raise ValueError('变换诊断不支持改善前后对比；请选择能力或 Sixpack 分析类型。')
        if TRANSFORMS[fields['transform']] is not None:
            raise ValueError('改善前后对比在原始测量尺度比较，不支持两阶段分别拟合 '
                             'Box-Cox 或 Johnson；请将正态化变换设为“无”。')
        if not fields['lsl'].strip() and not fields['usl'].strip():
            raise ValueError('改善前后对比至少需要一侧规格限。')
        by_stage = self.split_mode() == 'stage'
        stage = (self.column_map[self.compare_stage.get()]
                 if by_stage and self.compare_stage.get() else None)
        if stage is None and by_stage:
            raise ValueError('请选择阶段标识列。')
        time = (self.column_map[self.compare_time.get()]
                if not by_stage and self.compare_time.get() else None)
        if time is None and not by_stage:
            raise ValueError('请选择时间列。')
        optional = lambda key: float(fields[key]) if fields[key] else None
        return dict(
            measurement=self.column_map[fields['measurement']],
            split=self.split_mode(), stage=stage, time=time,
            cutoff=None if by_stage else (self.compare_cutoff.get().strip() or None),
            lsl=optional('lsl'), usl=optional('usl'), target=optional('target'),
            subgroup_size=1 if fields['subgroup'] else int(fields['size']),
            subgroup_ids=(self.df[self.column_map[fields['subgroup']]].copy()
                          if fields['subgroup'] else None),
            distribution=DISTRIBUTIONS[fields['distribution']]
            if fields['mode'].startswith('非正态') else 'normal',
            confidence=float(fields['confidence'])/100, k=float(fields['k']),
            missing='drop' if fields['missing'] == '删除不完整行' else 'error')

    def options(self):
        fields = {key: var.get().strip() for key, var in self.fields.items()}
        if fields['measurement'] not in self.column_map:
            raise ValueError('请选择测量列。')
        column = self.column_map[fields['measurement']]
        mode = fields['mode']
        nonnormal = mode.startswith('非正态')
        transform = TRANSFORMS[fields['transform']]
        if nonnormal and transform is not None:
            raise ValueError('非正态拟合使用原尺度；请将正态化变换设为“无”。')
        if mode == '变换诊断' and transform is None:
            raise ValueError('请选择 Box-Cox 或 Johnson SU。')
        recent = int(fields['recent'])
        if recent < 1:
            raise ValueError('最近子组数必须为正整数。')
        optional = lambda key: float(fields[key]) if fields[key] else None
        options = dict(lsl=optional('lsl'), usl=optional('usl'), target=optional('target'),
                       confidence=float(fields['confidence'])/100, k=float(fields['k']),
                       subgroup_size=1 if fields['subgroup'] else int(fields['size']),
                       distribution=DISTRIBUTIONS[fields['distribution']] if nonnormal else 'normal',
                       transform=transform, fixed_lambda=optional('lambda'),
                       allow_no_specs=mode == '变换诊断',
                       missing='drop' if fields['missing'] == '删除不完整行' else 'error')
        if fields['subgroup']:
            options['subgroup_ids'] = self.df[self.column_map[fields['subgroup']]].copy()
        return column, mode, recent, options

    def fit(self):
        if self.future is not None:
            return
        try:
            self.app.getCurrentTable()
            if self.stage_compare.get():
                from capability_compare import analyze_capability_comparison
                self.pending = ('阶段对比', '阶段对比', 0)
                self.cancel_event.clear()
                self.future = self.executor.submit(
                    analyze_capability_comparison, self.df.copy(deep=True),
                    **self.comparison())
                self.fit_button.configure(state='disabled')
                self.cancel_button.configure(state='normal')
                self.progress.start()
                self.status.set('正在分别估计两阶段能力…取消将丢弃本次结果，保留上次结果。')
                return
            column, mode, recent, options = self.options()
            from capability import analyze_capability
            self.pending = (column, mode, recent)
            self.cancel_event.clear()
            self.future = self.executor.submit(analyze_capability, self.df[column].copy(), **options)
            self.fit_button.configure(state='disabled')
            self.cancel_button.configure(state='normal')
            self.progress.start()
            self.status.set('正在估计与诊断…取消将丢弃本次结果，保留上次结果。')
        except Exception as exc:
            self.error(exc)

    def cancel(self):
        if self.future is not None:
            self.cancel_event.set()
            self.status.set('正在取消；等待当前拟合结束后丢弃结果。')

    def poll(self):
        if self._closed:
            return
        if self.future is not None and self.future.done():
            future, self.future = self.future, None
            self.progress.stop()
            self.fit_button.configure(state='normal')
            self.cancel_button.configure(state='disabled')
            try:
                if self.cancel_event.is_set():
                    self.status.set('已取消，上次结果保留。')
                else:
                    self.app.getCurrentTable()
                    result = future.result()
                    self.publish(result)
            except Exception as exc:
                self.error(exc)
        self.poll_id = self.main.after(100, self.poll)

    def publish(self, result):
        if self.pending[1] == '阶段对比':
            self.publish_comparison(result)
            return
        from capability_plots import control_diagnostics
        controls = control_diagnostics(result)
        result['tables']['控制图诊断'] = controls.rename(columns={
            'chart': '控制图', 'subgroup': '子组序号', 'size': '子组大小',
            'statistic': '统计量', 'center': '中心线', 'lcl': '下控制限',
            'ucl': '上控制限', 'outside': '超控制限', 'method': '控制限方法'})
        if controls['outside'].fillna(False).any():
            result['warnings'].append('存在超控制限点：过程可能不稳定，能力指数不能替代稳定性诊断。')
        self.result = result
        self.result_settings = self.pending
        self.tables = {title: frame.copy(deep=True)
                       for title, frame in result['tables'].items()}
        self.sync_tabs()
        self.status.set('分析完成。' + '；'.join(result.get('warnings', [])))

    def publish_comparison(self, result):
        """阶段对比结果与普通结果共用表格页、导出与工作表写入。"""
        self.result = result
        self.result_settings = self.pending
        self.tables = {title: frame.copy(deep=True)
                       for title, frame in result.tables.items()}
        self.sync_tabs()
        self.status.set('阶段对比完成。' + '；'.join(result.notes[:2]))

    def sync_tabs(self):
        for tab in self.notebook.winfo_children():
            tab.destroy()
        self.blocks = {}
        for title, frame in self.tables.items():
            tab = ttk.Frame(self.notebook)
            self.notebook.add(tab, text=title)
            table = self.stat_table(title, frame)
            block = TableBlock(tab, table, paginate=True)
            block.pack(fill='both', expand=True)
            block.rowconfigure(1, weight=1)
            block.columnconfigure(0, weight=1)
            block.tree.master.grid(sticky='nsew')
            tab.bind('<Configure>', lambda event, block=block: block.fit_titlebar(event.width))
            self.blocks[str(tab)] = title

    @staticmethod
    def stat_table(title, frame):
        shown = export_source_labels(frame)
        values = shown.astype(object).where(pd.notna(shown), None).values.tolist()
        return StatTable(title=title, headers=[str(c) for c in shown.columns],
                         values=values, display=[['NA' if value is None else display_value(value, str(column))
                             for column, value in zip(shown.columns, row)] for row in values])

    def current_table(self):
        self.app.getCurrentTable()
        title = self.blocks.get(self.notebook.select())
        if title is None:
            raise ValueError('请先分析并选择结果表。')
        return title, self.tables[title]

    def export(self):
        try:
            _, frame = self.current_table()
            path = filedialog.asksaveasfilename(parent=self.main, defaultextension='.xlsx',
                       filetypes=[('Excel', '*.xlsx'), ('CSV', '*.csv')])
            if path:
                frame = export_source_labels(frame)
                with atomic_output(path) as temporary:
                    save_frame(frame, temporary)
        except Exception as exc:
            self.error(exc)

    def to_sheet(self):
        try:
            title, frame = self.current_table()
            self.app.addSheet(name='能力_' + title, dataframe=export_source_labels(frame))
        except Exception as exc:
            self.error(exc)

    def report(self):
        try:
            self.app.getCurrentTable()
            if self.result is None:
                raise ValueError('请先分析。')
            if self.result_settings[1] == '阶段对比':
                from capability_compare import print_report
                print_report(self.result, self.app.print)
                return
            self.app.print('过程能力分析：' + self.result_settings[0] + '（来源工作表快照）')
            for note in self.result.get('warnings', []):
                self.app.print(note)
            indices = self.result.get('indices', {})
            if any(indices.get(key) is not None for key in ('Cp', 'Cpk')):
                self.app.print('Cp 和 Cpk 基于组内变异，Cpk 同时反映过程位置距最近规格限的裕量。')
            if any(indices.get(key) is not None for key in ('Pp', 'Ppk')):
                self.app.print('Pp 和 Ppk 描述总体表现，Ppk 取较受限一侧的指标。先检查相应期间的过程稳定性。')
            for title, frame in self.tables.items():
                self.app.print(self.stat_table(title, frame))
        except Exception as exc:
            self.error(exc)

    def plot(self):
        try:
            self.app.getCurrentTable()
            if self.result is None:
                raise ValueError('请先分析。')
            from capability_plots import plot_capability, plot_capability_comparison
            viewer = self.app.showPlotViewer(deferred=True, figsize=(12, 9))
            try:
                _, mode, recent = self.result_settings
                if mode == '阶段对比':
                    plot_capability_comparison(self.result, viewer.fig)
                else:
                    plot_capability(self.result, figure=viewer.fig,
                                    sixpack='Sixpack' in mode, recent=recent)
                #chart navigation sits above the canvas, never inside the options dock
                viewer.navigation = CapabilityToolbar(viewer.canvas, viewer.plot_tools)
                viewer.canvas.draw()
                self.app.replacePlotViewer(viewer)
                viewer.main.deiconify()
            except Exception:
                viewer.close()
                raise
        except Exception as exc:
            self.error(exc)

    def error(self, exc):
        self.status.set('失败：' + str(exc))
        messagebox.showerror('过程能力分析', str(exc), parent=self.main)

    def help(self, event=None):
        from help_link import open_help
        open_help('quality.capability_analysis', parent=self.main)
        return 'break'

    def close(self, event=None):
        if event is not None and event.widget is not self.main:
            return
        if self._closed:
            return
        self._closed = True
        self.cancel_event.set()
        if self.future is not None:
            self.future.cancel()
        if self.poll_id is not None:
            try:
                self.main.after_cancel(self.poll_id)
            except tk.TclError:
                pass
            self.poll_id = None
        self.executor.shutdown(wait=False, cancel_futures=True)
        if event is None:
            self.main.destroy()


class BinomialCapabilityDialog:
    def __init__(self, source, app):
        self.app = SheetApp(app, source)
        self.df = source.model.df.copy(deep=True)
        self.main = tk.Toplevel(source)
        self.main.title('二项过程能力')
        self.main.geometry('820x480')
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)

        controls = ttk.Frame(self.main, padding=6)
        controls.pack(fill='x')
        controls.columnconfigure(1, weight=1)
        self.labels = [f'[{i + 1}] {name}' for i, name in enumerate(self.df.columns)]
        self.fields = {}
        for row, (key, label, default, choices) in enumerate([
            ('defects', '不合格品数列', '', self.labels),
            ('sizes', '检验总数列（可空）', '', [''] + self.labels),
            ('fixed', '固定检验总数（未选列时）', '', None),
            ('confidence', '置信水平（%）', '95', None),
        ]):
            ttk.Label(controls, text=label).grid(row=row, column=0, sticky='w', padx=4, pady=2)
            var = self.fields[key] = tk.StringVar(self.main, default)
            widget = (ttk.Entry(controls, textvariable=var) if choices is None else
                      ttk.Combobox(controls, textvariable=var, values=choices, state='readonly'))
            widget.grid(row=row, column=1, sticky='ew', padx=4, pady=2)
        actions = ttk.Frame(self.main, padding=6)
        actions.pack(fill='x')
        ttk.Button(actions, text='分析', command=self.fit).pack(side='left')
        ttk.Button(actions, text='帮助', command=self.help).pack(side='right')
        ttk.Button(actions, text='关闭', command=self.main.destroy).pack(side='right', padx=4)
        self.status = tk.StringVar(self.main, '按打开时的工作表快照和行顺序分析。')
        ttk.Label(self.main, textvariable=self.status, wraplength=760).pack(fill='x', padx=8)
        self.notebook = ttk.Notebook(self.main)
        self.notebook.pack(fill='both', expand=True, padx=6, pady=4)

    def fit(self):
        from capability import analyze_binomial_capability
        from chart_style import style_axes
        from control_chart import p_np_plot
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        for tab in self.notebook.winfo_children():
            tab.destroy()
        fields = {key: var.get() for key, var in self.fields.items()}
        try:
            self.app.getCurrentTable()
            if not fields['defects']:
                raise ValueError('请选择不合格品数列。')
            defects = self.df.iloc[:, self.labels.index(fields['defects'])]
            sizes = (self.df.iloc[:, self.labels.index(fields['sizes'])] if fields['sizes']
                     else fields['fixed'].strip())
            confidence = float(fields['confidence']) / 100
            summary, groups = analyze_binomial_capability(defects, sizes, confidence)
        except (ValueError, RuntimeError) as exc:
            self.status.set(str(exc))
            return

        figure = Figure(figsize=(9, 6), layout='constrained')
        p_ax, cumulative_ax = figure.subplots(2, 1)
        events = p_np_plot(p=groups['不合格率'].tolist(), n=groups['检验总数'].tolist(),
                           xLabels=groups['子组'].tolist(), xlabel='子组', ylabel='不合格率',
                           ax=p_ax, detect_rules=True)
        p_ax.set_title('P 控制图')
        cumulative_ax.plot(groups['子组'], groups['累计不合格率'], marker='o')
        cumulative_ax.set_xlim(.5, len(groups) + .5)
        cumulative_ax.set(xlabel='子组', ylabel='累计不合格率')
        style_axes(cumulative_ax)
        if len(groups) == 1 or summary.iloc[0, 1] in (0, 1):
            stability = '子组不足或控制限退化，无法据此评估稳定性。'
        elif events:
            stability = f'P 图检出 {len(events)} 个规则信号，请先调查过程稳定性。'
        else:
            stability = 'P 图规则 1–4 未检出信号。'
        self.status.set(
            f'双侧 Clopper–Pearson 精确区间，置信水平 {confidence:.6%}。'
            f'{stability} 能力估计基于共同不合格率与独立检验；本分析未设目标，不判定是否达标。')
        for title, frame in [('二项能力统计', summary), ('子组明细', groups)]:
            tab = ttk.Frame(self.notebook)
            self.notebook.add(tab, text=title)
            values = list(frame.itertuples(index=False, name=None))
            table = StatTable(title=title, headers=list(frame.columns), values=values,
                              display=[[f'{value:.8g}' if isinstance(value, float) else str(value)
                                        for value in row] for row in values])
            TableBlock(tab, table, paginate=True).pack(fill='both', expand=True)
        graph = ttk.Frame(self.notebook)
        self.notebook.add(graph, text='稳定性与累计图')
        canvas = FigureCanvasTkAgg(figure, master=graph)
        CapabilityToolbar(canvas, graph)
        canvas.get_tk_widget().pack(fill='both', expand=True)
        canvas.draw()

    def help(self, event=None):
        from help_link import open_help
        open_help('quality.binomial_capability', parent=self.main)
        return 'break'


class PoissonCapabilityDialog:
    def __init__(self, source, app):
        self.app = SheetApp(app, source)
        self.df = source.model.df.copy(deep=True)
        self.main = tk.Toplevel(source)
        self.main.title('泊松过程能力')
        self.main.geometry('900x650')
        apply_dialog_theme(self.main)
        self.main.bind('<Escape>', lambda event: self.main.destroy())
        self.main.bind('<F1>', self.help)

        controls = ttk.Frame(self.main, padding=6)
        controls.pack(fill='x')
        controls.columnconfigure(1, weight=1)
        self.labels = [f'[{i + 1}] {name}' for i, name in enumerate(self.df.columns)]
        self.fields = {}
        for row, (key, label, default, choices) in enumerate([
            ('defects', '缺陷数列', '', self.labels),
            ('sizes', '检验单位数列（可空）', '', [''] + self.labels),
            ('fixed', '固定检验单位数（未选列时）', '', None),
            ('confidence', '置信水平（%）', '95', None),
            ('target', '目标 DPU（可空）', '', None),
        ]):
            ttk.Label(controls, text=label).grid(row=row, column=0, sticky='w', padx=4, pady=2)
            var = self.fields[key] = tk.StringVar(self.main, default)
            widget = (ttk.Entry(controls, textvariable=var) if choices is None else
                      ttk.Combobox(controls, textvariable=var, values=choices, state='readonly'))
            widget.grid(row=row, column=1, sticky='ew', padx=4, pady=2)
        actions = ttk.Frame(self.main, padding=6)
        actions.pack(fill='x')
        ttk.Button(actions, text='分析', command=self.fit).pack(side='left')
        ttk.Button(actions, text='帮助', command=self.help).pack(side='right')
        ttk.Button(actions, text='关闭', command=self.main.destroy).pack(side='right', padx=4)
        self.status = tk.StringVar(self.main)
        ttk.Label(self.main, textvariable=self.status, wraplength=850).pack(fill='x', padx=8)
        self.notebook = ttk.Notebook(self.main)
        self.notebook.pack(fill='both', expand=True, padx=6, pady=4)

    def fit(self):
        from capability import analyze_poisson_capability
        from capability_plots import plot_poisson_capability
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        for tab in self.notebook.winfo_children():
            tab.destroy()
        fields = {key: var.get() for key, var in self.fields.items()}
        try:
            self.app.getCurrentTable()
            if not fields['defects']:
                raise ValueError('请选择缺陷数列。')
            defects = self.df.iloc[:, self.labels.index(fields['defects'])]
            sizes = (self.df.iloc[:, self.labels.index(fields['sizes'])] if fields['sizes']
                     else fields['fixed'])
            try:
                confidence = float(fields['confidence']) / 100
                target = float(fields['target']) if fields['target'].strip() else None
            except ValueError:
                raise ValueError('请输入数值形式的置信水平和目标 DPU。') from None
            summary, groups = analyze_poisson_capability(defects, sizes, confidence, target)
        except (ValueError, RuntimeError) as exc:
            self.status.set(str(exc))
            return

        figure = Figure(figsize=(9, 5), layout='constrained')
        events = plot_poisson_capability(summary, groups, figure)
        if len(groups) == 1 or summary.iloc[0, 1] == 0:
            stability = '单个子组或全零缺陷，无法据此评估稳定性。'
        elif events:
            stability = f'U 图检出 {len(events)} 个规则信号，请先调查过程稳定性。'
        else:
            stability = 'U 图规则 1–4 未检出信号。'
        unit = fields['sizes'] or '固定输入采用的计量单位'
        self.status.set(
            f'DPU 单位：缺陷数／检验单位（{unit}）。双侧精确泊松区间 {confidence:.6%}，'
            f'假设子组相互独立且具有共同缺陷率。{stability}')
        for title, frame in [('泊松能力统计', summary), ('子组明细', groups)]:
            tab = ttk.Frame(self.notebook)
            self.notebook.add(tab, text=title)
            values = list(frame.itertuples(index=False, name=None))
            table = StatTable(title=title, headers=list(frame.columns), values=values,
                              display=[['' if value is None else
                                        f'{value:.8g}' if isinstance(value, float) else str(value)
                                        for value in row] for row in values])
            TableBlock(tab, table, paginate=True).pack(fill='both', expand=True)
        graph = ttk.Frame(self.notebook)
        self.notebook.add(graph, text='稳定性与诊断图')
        canvas = FigureCanvasTkAgg(figure, master=graph)
        CapabilityToolbar(canvas, graph)
        canvas.get_tk_widget().pack(fill='both', expand=True)
        canvas.draw()

    def help(self, event=None):
        from help_link import open_help
        open_help('quality.poisson_capability', parent=self.main)
        return 'break'
