"""独立统计图形：沿用 SBDialog 和工作表绑定的图形窗口。"""
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox

import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats

from dialog import addListBox
from sbplot_dialog import PLOT_ENGINES, SBDialog
from chart_style import style_axes
from sb_misc import interval_plot, plotly_scatter
from stat_plot_data import mean_interval, prepare_stat_plot, stem_leaf


TITLES = {'bubble': '气泡图', 'ecdf': '经验累积分布函数图',
          'individual': '单值图', 'interval': '区间图',
          'marginal': '边际图', 'stem': '茎叶图', 'probability': '样本概率图'}




class StatPlotDialog(SBDialog):
    def __init__(self, parent=None, df=None, app=None, kind='ecdf'):
        self.kind = kind
        super().__init__(parent, df=df, app=app, title=TITLES[kind])

    def field(self, master, label, default='', choices=None):
        row = ttk.Frame(master)
        row.pack(fill=tk.X, padx=4, pady=2)
        ttk.Label(row, text=label, width=20).pack(side=tk.LEFT)
        var = tk.StringVar(self.main, value=default)
        widget = (ttk.Entry(row, textvariable=var) if choices is None else
                  ttk.Combobox(row, textvariable=var, values=choices, state='readonly'))
        widget.pack(side=tk.LEFT, fill=tk.X, expand=True)
        return var

    def createWidgets(self, m):
        if self.kind in ('bubble', 'marginal'):
            self.xyz = [self.field(m, label, choices=self.cols)
                        for label in (('X 数据列', 'Y 数据列', '面积数据列')
                                      if self.kind == 'bubble' else ('X 数据列', 'Y 数据列'))]
        else:
            frame, self.variables = addListBox(m, values=self.cols,
                                             label='选择一列数值' if self.kind in ('stem', 'probability') else '数值列（可多选）')
            frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        if self.kind in ('bubble', 'ecdf', 'individual', 'interval'):
            self.group = self.field(m, '分类列（可选）', choices=[''] + self.cols)
        if self.kind == 'stem':
            self.exponent = self.field(m, '叶单位指数', '自动')
            return
        if self.kind == 'marginal':
            self.bins = self.field(m, '直方图分箱数', '10')
        if self.kind == 'interval':
            self.confidence = self.field(m, '置信水平（%）', '95')
        self.plot_title = self.field(m, '标题', TITLES[self.kind])
        self.xlabel = self.field(m, 'X 轴标签')
        self.ylabel = self.field(m, 'Y 轴标签')
        self.yref = self.field(m, '水平参考值（可选）')
        self.grid = tk.BooleanVar(self.main, value=True)
        self.show_legend = tk.BooleanVar(self.main, value=True)
        if self.kind == 'bubble':
            self.plot_engine_selector(m).pack(fill=tk.X, padx=4, pady=2)
        ttk.Checkbutton(m, text='显示网格', variable=self.grid).pack(side=tk.LEFT)
        if self.kind in ('bubble', 'ecdf'):
            ttk.Checkbutton(m, text='显示图例', variable=self.show_legend).pack(side=tk.LEFT)

    def help(self, event=None):
        from help_link import open_help
        open_help('plots.' + self.kind, parent=self.main)
        return 'break'

    def prepare(self):
        cols = ([v.get() for v in self.xyz] if self.kind in ('bubble', 'marginal')
                else self.variables.getSelectedItem())
        if not cols or any(c not in self.df.columns for c in cols):
            raise ValueError('请选择有效的数值列。')
        if len(set(cols)) != len(cols):
            raise ValueError('请选择不同的数值列。')
        if self.kind in ('stem', 'probability') and len(cols) != 1:
            raise ValueError('请选择一列数值。')
        group = self.group.get() if hasattr(self, 'group') else ''
        if group and (group not in self.df.columns or group in cols):
            raise ValueError('分类列必须是数值列之外的有效列。')
        return prepare_stat_plot(self.df, cols, self.kind, group)

    def apply(self):
        try:
            self.app.getCurrentTable()
            cols, data, labels = self.prepare()
            if self.kind == 'stem':
                result = stem_leaf(data[0][1], self.exponent.get().strip())
                self.app.print(result)
                self.remember_columns()
                return
            arrays = [data[col].to_numpy() for col in cols] if self.kind in ('bubble', 'marginal') else [v for _, v in data]
            with np.errstate(over='ignore', invalid='ignore'):
                for values in arrays:
                    low, high = np.min(values), np.max(values)
                    span = high - low
                    padding = span * .05 if span else abs(high) * .05 + .05
                    if not np.isfinite([span, low - padding, high + padding]).all():
                        raise ValueError('数据范围过大，无法生成有限坐标，请调整数据尺度。')
            ref = float(self.yref.get()) if self.yref.get().strip() else None
            if ref is not None and not np.isfinite(ref):
                raise ValueError('参考值必须是有限数值。')
            confidence = float(self.confidence.get()) / 100 if self.kind == 'interval' else .95
            if not 0 < confidence < 1:
                raise ValueError('置信水平必须在 0 与 100 之间。')
            if self.kind == 'interval' and any(len(v) < 2 for _, v in data):
                raise ValueError('均值置信区间要求每组至少两个有效观测。')
            def mean_ci(values):
                limits = mean_interval(values, confidence)
                self.remember_columns()
                return limits
            if self.kind == 'interval' and not all(np.isfinite(mean_ci(v)).all() for _, v in data):
                raise ValueError('数据范围过大，无法计算有限的均值置信区间。')
            if self.kind == 'probability' and len(data[0][1]) < 2:
                raise ValueError('样本概率图至少需要两个有效观测。')
            if self.kind == 'probability':
                (quantiles, ordered), (slope, intercept, _) = stats.probplot(data[0][1], dist='norm')
                fitted = slope * quantiles + intercept
                if not np.isfinite(fitted).all():
                    raise ValueError('数据范围过大，无法计算有限的概率图参考线。')
            bins = int(self.bins.get()) if self.kind == 'marginal' else 10
            if not 1 <= bins <= 200:
                raise ValueError('分箱数必须是 1 到 200 的整数。')
            if self.kind == 'marginal':
                edges = [np.histogram_bin_edges(data[col], bins=bins) for col in cols]
                if not all(np.isfinite(edge).all() and np.all(np.diff(edge) > 0) for edge in edges):
                    raise ValueError('数据范围无法分箱，请调整数据尺度或分箱数。')
        except RuntimeError as error:
            messagebox.showerror('无法绘图', str(error), parent=self.main)
            return
        except (ValueError, TypeError, OverflowError) as error:
            self.error('输入无效：' + str(error))
            return
        if self.kind == 'bubble' and self.engine.get() == PLOT_ENGINES[1]:
            try:
                figure = plotly_scatter(
                    data, cols[0], cols[1], labels=labels, area=cols[2],
                    title=self.plot_title.get(), xlabel=self.xlabel.get(), ylabel=self.ylabel.get(),
                    grid=self.grid.get(), legend=self.show_legend.get(),
                    refs=() if ref is None else (ref,))
                self.show_plotly_preview('bubble', figure)
                self.remember_columns()
            except ImportError:
                self.error('Plotly 试验引擎需要 Plotly、tkwry 和 WebView2 Runtime。')
            return

        pf = self.showPlotViewer()
        if self.kind == 'marginal':
            layout = pf.fig.add_gridspec(2, 2, width_ratios=(4, 1), height_ratios=(1, 4))
            pf.ax = ax = pf.fig.add_subplot(layout[1, 0])
            top = pf.fig.add_subplot(layout[0, 0], sharex=ax)
            right = pf.fig.add_subplot(layout[1, 1], sharey=ax)
            ax.scatter(data.iloc[:, 0], data.iloc[:, 1])
            top.hist(data.iloc[:, 0], bins=edges[0])
            right.hist(data.iloc[:, 1], bins=edges[1], orientation='horizontal')
            top.tick_params(labelbottom=False)
            right.tick_params(labelleft=False)
            top.set_ylabel('频数')
            right.set_xlabel('频数')
            ax.set(xlabel=cols[0], ylabel=cols[1])
        else:
            pf.ax = ax = pf.fig.add_subplot(111)
        if self.kind == 'bubble':
            maximum = data.iloc[:, 2].max()
            masks = [(str(k), labels.eq(k).to_numpy()) for k in pd.unique(labels)] if labels is not None else [('', np.ones(len(data), dtype=bool))]
            for label, mask in masks:
                subset = data.iloc[mask]
                ax.scatter(subset.iloc[:, 0], subset.iloc[:, 1],
                           s=subset.iloc[:, 2] / maximum * 500, alpha=.6, label=label or cols[2])
            ax.text(.01, .99, f'面积 ∝ {cols[2]}；最大值 {maximum:g} = 500 pt²；零值不可见',
                    transform=ax.transAxes, va='top', fontsize=9)
            ax.set(xlabel=cols[0], ylabel=cols[1])
        elif self.kind == 'ecdf':
            for label, values in data:
                sns.ecdfplot(x=values, ax=ax, label=label)
            ax.set(xlabel='观测值', ylabel='累计概率', ylim=(0, 1))
        elif self.kind == 'individual':
            for i, (label, values) in enumerate(data):
                sns.stripplot(x=[label] * len(values), y=values, order=[k for k, _ in data],
                              jitter=.15, ax=ax, color=f'C{i % 10}')
            ax.set(xlabel='数值列 / 分类', ylabel='观测值')
        elif self.kind == 'interval':
            # 只给新入口指定 t 区间，不改变 ANOVA 现有的自定义区间路径。
            frame = pd.concat([pd.DataFrame({'组': label, '值': values}) for label, values in data], ignore_index=True)
            interval_plot(data=frame, x='组', y='值', ax=ax, errorbar=mean_ci, linestyle='none')
            ax.set(xlabel='数值列 / 分类', ylabel=f'均值及 {confidence:.1%} t 置信区间')
        elif self.kind == 'probability':
            ax.plot(quantiles, ordered, 'o')
            ax.plot(quantiles, fitted, '-')
            ax.set(xlabel='标准正态理论分位数', ylabel=cols[0])
        ax.set_title(self.plot_title.get())
        if self.xlabel.get():
            ax.set_xlabel(self.xlabel.get())
        if self.ylabel.get():
            ax.set_ylabel(self.ylabel.get())
        if ref is not None:
            ax.axhline(ref, color='gray', linestyle='--')
        if self.show_legend.get() and self.kind in ('bubble', 'ecdf'):
            ax.legend()
        for axis in pf.fig.axes:
            style_axes(axis)
        ax.grid(self.grid.get())
        pf.canvas.draw()
        self.remember_columns()
