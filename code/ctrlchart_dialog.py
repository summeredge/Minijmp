
from tkinter import ttk
import tkinter as tk
from tkinter import TOP, LEFT, X, BOTH, RIGHT
###################################
#  from pandastable_local.dialogs import addListBox
########### Own Modules ###########
from dialog import Dialogs, addListBox
from utilities import is_number, number_list, filter_voids, get_number
from control_chart import x_plot, p_np_plot, cu_plot, plot_median_chart, spc_subgroups
import stage_compare


# 只有这三类控制图支持阶段对比；I、MR 与属性图保持原窗口。
STAGE_CHARTS = {'IMRDialog': 'I-MR', 'XBRDialog': 'Xbar-R', 'XBSDialog': 'Xbar-S'}


class IMRDialog(Dialogs):
    column_roles = (('xvar', True), ('xlabelID', False))

    def createWidgets(self, m):
        self.input_data(m)
        self.more_settings(m)
        self.ctrl_chart_setting(m)
        if type(self).__name__ in STAGE_CHARTS:
            stage_compare.settings(self, m)
        #  self.mr_range = tk.IntVar(value=2)
        return

    def ctrl_chart_setting(self, m):
        f = tk.LabelFrame(m, text='历史参数（可选）')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.mean = tk.StringVar(value="")
        self.sigma = tk.StringVar(value="")

        if getattr(self, 'kind', None) not in ('R', 'S'):
            w = tk.Label(f, text='过程均值')
            w.pack(side=LEFT, fill=X, padx=2)
            w = tk.Entry(f, textvariable=self.mean,
                         bg='white', width=15)
            w.pack(side=LEFT, padx=2, pady=2)
        w = tk.Label(f, text='过程标准差')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(f, textvariable=self.sigma,
                     bg='white', width=15)
        w.pack(side=LEFT, padx=2, pady=2)

        f = tk.LabelFrame(m, text='其他设置')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.pooled_SD(f)
        self.all_lines = tk.BooleanVar(value=False)
        w = tk.Checkbutton(f, text='显示所有标准差线',
                           variable=self.all_lines)
        w.pack(side=LEFT, padx=2, pady=2)

        return

    def pooled_SD(self, m):
        self.pooled = tk.BooleanVar(value=False)
        w = tk.Checkbutton(m, text='合并标准差',
                           variable=self.pooled)
        w.pack(side=LEFT, padx=2, pady=2)
        w.config(state="disabled")
        return

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='观测值')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.mr_range = tk.StringVar(value="2")
        w = tk.Label(f, text='移动极差长度')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(f, textvariable=self.mr_range,
                     bg='white', width=5)
        w.pack(side=LEFT, padx=2, pady=2)

        return

    def more_settings(self, m):
        self.x_options(m)
        self.y_options(m, label1="",  # "Individual Values",
                       label2="")  # Moving Range (n=2)")
        self.y_refs(m, label1=" ",
                    label2=" ")
        self.one_chart = False
        self.chart_two_only = False
        self.plot_type = "x_mR"
        return

    def y_refs(self, m, label1=None, label2=None):
        master = tk.LabelFrame(m, text='Y 轴参考线（可选）')
        master.pack(side=TOP, fill=BOTH, padx=2)
        self.y1ref = tk.StringVar(value=label1)
        self.y2ref = tk.StringVar(value=label2)

        w = tk.Label(master, text='Y 轴位置（逗号分隔）')
        w.pack(side=LEFT, fill=X, padx=2)
        if label1 is None:
            w = tk.Entry(master, textvariable=self.y2ref,
                         bg='white', width=13)
        else:
            w = tk.Entry(master, textvariable=self.y1ref,
                         bg='white', width=13)
        w.pack(side=LEFT, padx=2, pady=2)
        if label2 is None or label1 is None:
            return
        w = tk.Label(master, text='第二张图的 Y 轴位置')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(master, textvariable=self.y2ref,
                     bg='white', width=13)
        w.pack(side=LEFT, padx=2, pady=2)
        return

    def y_options(self, m, label1=None, label2=None):
        master = tk.LabelFrame(m, text='Y 轴设置（可选）')
        master.pack(side=TOP, fill=BOTH, padx=2)
        self.y1label = tk.StringVar(value=label1)
        self.y2label = tk.StringVar(value=label2)

        w = tk.Label(master, text='Y 轴标签')
        w.pack(side=LEFT, fill=X, padx=2)
        if label1 is None:
            w = tk.Entry(master, textvariable=self.y2label,
                         bg='white', width=15)
        else:
            w = tk.Entry(master, textvariable=self.y1label,
                         bg='white', width=15)
        w.pack(side=LEFT, padx=2, pady=2)
        if label2 is None or label1 is None:
            return
        w = tk.Label(master, text='第二张图的 Y 轴标签')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(master, textvariable=self.y2label,
                     bg='white', width=15)
        w.pack(side=LEFT, padx=2, pady=2)
        return

    def x_options(self, m):
        master = tk.LabelFrame(m, text='X 轴设置（可选）')
        master.pack(side=TOP, fill=BOTH, padx=2)
        self.max_x_labels = tk.DoubleVar(value=25)
        self.xlabel = tk.StringVar(value="")
        self.xlabelID = tk.StringVar(value="")

        slave = tk.Frame(master)
        slave.pack(side=TOP, fill=X)
        w = tk.Label(slave, text='X 轴标签')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(slave, textvariable=self.xlabel,
                     bg='white', width=15)
        w.pack(side=LEFT, padx=2, pady=2)

        w = tk.Label(slave, text='坐标轴标签列')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            slave, values=self.cols, textvariable=self.xlabelID,
            width=14)
        w.pack(side=LEFT, padx=2)
        slave = tk.Frame(master)
        slave.pack(side=TOP, fill=X)
        #  slave.pack(side=TOP)
        w = tk.Label(slave, text='最大刻度标签数')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(slave, textvariable=self.max_x_labels,
                     bg='white', width=15)
        w.pack(side=LEFT, padx=2, pady=2)
        return

    def get_data(self):
        xlabels = None
        if self.xlabelID.get() == "":
            data = number_list(self.df[self.xvar.get()])
            xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            x = self.df[self.xvar.get()]
            [x, ids] = filter_voids([x, ids])
            data, xlabels = [], []
            for i, j in zip(x, ids):
                if is_number(i):
                    data.append(float(i))
                    xlabels.append(j)
        fig, ax, axs = self.get_axs()
        return data, xlabels, fig, ax, axs

    def get_axs(self):
        pf = self.app.showPlotViewer()
        fig = pf.fig
        ax1 = fig.add_subplot(2, 1, 1)  # 2 rows, 1 column, first plot
        ax2 = fig.add_subplot(2, 1, 2)  # 2 rows, 1 column, second plot
        return fig, None, [ax1, ax2]

    def apply(self):
        if getattr(self, 'stage_compare', None) is not None and self.stage_compare.get():
            try:
                stage_compare.run(self, STAGE_CHARTS[type(self).__name__])
            except Exception as exc:
                self.error(str(exc))
            return
        result = self.get_data()
        if result is None:
            return
        data, xlabels, fig, ax, axs = result
        if (("BAR" not in self.plot_type.upper() and len(data) < 2)
                or not data
                or ("BAR" in self.plot_type.upper() and any(
                    len(g) < 2 or ("R" in self.plot_type.upper().replace("BAR", "") and len(g) > 25)
                    for g in data))):
            self.error('控制图的每个极差至少需要两个观测值；Xbar-R 子组大小须为 2 至 25。')
            return
        mr_range = 2
        if "BAR" not in self.plot_type.upper():
            maximum = min(len(data), 25)
            try:
                span = float(self.mr_range.get())
                if not span.is_integer() or not 2 <= span <= maximum:
                    raise ValueError
                mr_range = int(span)
            except (TypeError, ValueError, tk.TclError):
                self.error(f'移动极差跨度须为 2 至 {maximum} 的整数。')
                return

        x_plot(
            data, xLabels=xlabels,
            mean=get_number(self.mean),
            sigma=get_number(self.sigma),
            pooled=self.pooled.get(),
            all_SD_lines=self.all_lines.get(),
            xlabel=self.xvar.get() if self.xlabel.get() == "" else self.xlabel.get(),
            ylabel1=None if self.y1label.get() == "" else self.y1label.get(),
            ylabel2=None if self.y2label.get() == "" else self.y2label.get(),
            max_label_num=self.max_x_labels.get(),
            one_chart=self.one_chart,
            chart_two_only=self.chart_two_only,
            refY1=self.y1ref.get(), refY2=self.y2ref.get(),
            print_out=True, plot_type=self.plot_type,
            mr_range=mr_range,  # self.mr_range.get(),
            fig=fig, ax=ax, axs=axs,
            detect_rules=True,
            print_port=self.app.print)

        self.remember_columns()
        return


class IDialog(IMRDialog):
    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='观测值')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.mr_range = tk.StringVar(value="2")
        return

    def more_settings(self, m):
        self.x_options(m)
        self.y_options(m, label1="")
        self.y_refs(m, label1=" ")
        self.one_chart = True
        self.chart_two_only = False
        self.plot_type = "x_mR"
        return

    def get_axs(self):
        pf = self.app.showPlotViewer()
        fig = pf.fig
        pf.ax = pf.fig.add_subplot(111)
        return fig, pf.ax, None


class MRDialog(IMRDialog):

    def more_settings(self, m):
        self.x_options(m)
        self.y_options(m,  # label1="",  # "Individual Values",
                       label2="")  # Moving Range (n=2)")
        self.y_refs(m,  # label1=" ",
                    label2=" ")
        self.one_chart = False
        self.chart_two_only = True
        self.plot_type = "x_mR"
        return

    def get_axs(self):
        pf = self.app.showPlotViewer()
        fig = pf.fig
        pf.ax = pf.fig.add_subplot(111)
        return fig, pf.ax, None


class XBRDialog(IMRDialog):
    column_roles = (('xvar', True), ('gid', False), ('xlabelID', False))

    def pooled_SD(self, m):
        self.pooled = tk.BooleanVar(value=False)
        w = tk.Checkbutton(m, text='合并标准差',
                           variable=self.pooled)
        w.pack(side=LEFT, padx=2, pady=2)
        #  w.config(state="disabled")
        return

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='观测值')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        ff = tk.LabelFrame(f, text='子组划分方式')
        ff.pack(side=RIGHT, fill=X, padx=2)
        self.gsize = tk.StringVar(value="")
        self.gid = tk.StringVar(value="")
        w = tk.Label(ff, text='子组大小')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(ff, textvariable=self.gsize,
                     bg='white', width=5)
        w.pack(side=LEFT, padx=2, pady=2)
        w = tk.Label(ff, text='子组标识列')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            ff, values=self.cols, textvariable=self.gid,
            width=14)
        w.pack(side=LEFT, padx=2)

        return

    def r_or_s(self):
        self.plot_type = "XBAR_R"
        return

    def get_data(self):
        self.r_or_s()
        result = self.subgroup_data()
        if result is None:
            return
        data, xlabels = result
        fig, ax, axs = self.get_axs()
        return data, xlabels, fig, ax, axs

    def subgroup_data(self):
        gsize = get_number(self.gsize)
        xid = self.xvar.get()
        if xid not in list(self.df):
            self.error('无法获取数据。')
            return
        if gsize is None:
            gid = self.gid.get()
            if gid not in list(self.df):
                self.error('无法获取有效的子组划分方式。')
                return
            data, keys = spc_subgroups(self.df[xid], self.df[gid],
                                       require_complete=getattr(self, 'kind', '') == '中位数')
        else:
            gsize = int(gsize)
            if gsize < 2:
                self.error('子组大小至少为 2。')
                return
            l = list(self.df[xid])
            if gsize > 0:
                data = [l[i:i + gsize] for i in range(0, len(l), gsize)]

        if self.xlabelID.get() == "":
            if gsize is None:
                xlabels = keys
            else:
                xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            [ids] = filter_voids([ids])
            xlabels = list(range(1, len(data) + 1))
            for i, v in enumerate(ids):
                try:
                    xlabels[i] = v
                except BaseException:
                    pass

        return data, xlabels


class XBSDialog(XBRDialog):
    def r_or_s(self):
        self.plot_type = "XBAR_S"
        return


class SubgroupChartDialog(XBRDialog):
    column_roles = (*XBRDialog.column_roles, ('wide', True))
    analysis_parameters = (('gsize', '固定子组大小'), ('estimate_by', '估计法'),
                           ('sigma', '历史标准差'), ('mean', '历史均值'), ('k', '控制限倍数'))

    def __init__(self, parent, df, app, kind):
        self.kind = kind
        super().__init__(parent, df, f'控制图 {kind}', app)

    def input_data(self, master):
        super().input_data(master)
        frame, self.wide = addListBox(
            master, [column for column in self.cols if self._column_valid(column, True)],
            width=24, height=4, label='每行一个子组（所选测量列优先）',
        )
        frame.pack(fill=X)
        self.wide.configure(exportselection=False)

    def more_settings(self, master):
        self.x_options(master)
        if self.kind in ('Xbar', '中位数'):
            self.y_options(master, label1='')
            self.y_refs(master, label1='')
        else:
            self.y_options(master, label2='')
            self.y_refs(master, label2='')

    def ctrl_chart_setting(self, master):
        if self.kind == '中位数':
            self.mean, self.sigma = tk.StringVar(), tk.StringVar()
            self.k = tk.StringVar(value='3')
            self.estimate_by = tk.StringVar(value='极差')
            self.pooled, self.all_lines = tk.BooleanVar(), tk.BooleanVar()
            return
        super().ctrl_chart_setting(master)
        row = ttk.Frame(master)
        row.pack(fill=X)
        self.estimate_by = tk.StringVar(value='极差' if self.kind != 'S' else '标准差')
        if self.kind == 'Xbar':
            ttk.Label(row, text='过程标准差估计').pack(side=LEFT)
            ttk.Combobox(row, textvariable=self.estimate_by, values=('极差', '标准差'),
                         width=8, state='readonly').pack(side=LEFT, padx=3)
        self.k = tk.StringVar(value='3')
        ttk.Label(row, text='控制限倍数').pack(side=LEFT)
        ttk.Entry(row, textvariable=self.k, width=6).pack(side=LEFT, padx=3)

    def ok(self):
        if self.apply():
            self.quit()

    def analysis_column_selection(self):
        selection = super().analysis_column_selection()
        if selection['wide']:
            return {key: selection[key] for key in ('wide', 'xlabelID')}
        if self.gsize.get().strip():
            return {key: selection[key] for key in ('xvar', 'xlabelID')}
        return selection

    def apply(self):
        import numpy as np
        import pandas as pd

        columns = self.wide.getSelectedItem()
        is_range = self.estimate_by.get() == '极差'
        try:
            if columns:
                if len(columns) < 2:
                    raise ValueError('每行子组需要至少两列测量值。')
                data = self.df[columns].to_numpy(dtype=float, na_value=np.nan)
                label = self.xlabelID.get()
                labels = list(self.df[label]) if label in self.cols else list(range(1, len(data)+1))
            else:
                if self.gsize.get().strip():
                    size = get_number(self.gsize)
                    if size is None or not np.isfinite(size) or size < 2 or int(size) != size:
                        raise ValueError('固定子组大小须为至少 2 的整数。')
                result = self.subgroup_data()
                if result is None:
                    return False
                data, labels = result
            clean = []
            retained = []
            for group, name in zip(data, labels):
                values = pd.Series(group).to_numpy(dtype=float, na_value=np.nan)
                if self.kind == '中位数' and not np.isfinite(values).all():
                    raise ValueError('中位数控制图要求完整、有限的子组观测。')
                values = values[np.isfinite(values)].tolist()
                if values:
                    clean.append(values)
                    retained.append(name)
            if (len(clean) < 2 or any(len(group) < 2 or (is_range and len(group) > 25) for group in clean)):
                raise ValueError('至少需要两个有效子组，每组不少于 2 个观测。极差法每组最多 25 个。')
            mean, sigma, k, label_count = map(get_number, (self.mean, self.sigma, self.k, self.max_x_labels))
            if self.mean.get().strip() and (mean is None or not np.isfinite(mean)):
                raise ValueError('历史均值须为有限数。')
            if self.sigma.get().strip() and (sigma is None or not np.isfinite(sigma) or sigma <= 0):
                raise ValueError('历史标准差须为有限正数。')
            if k is None or not np.isfinite(k) or k <= 0:
                raise ValueError('控制限倍数须为有限正数。')
            if label_count is None or not np.isfinite(label_count) or label_count < 1:
                raise ValueError('最大标签数须为正数。')
        except (ValueError, TypeError, KeyError) as exc:
            self.error(str(exc))
            return False

        viewer = self.app.showPlotViewer(deferred=True)
        try:
            axis = viewer.fig.add_subplot(111)
            if self.kind == '中位数':
                try:
                    plot_median_chart(clean, axis, self.app.print, labels=retained,
                                      xlabel=self.xlabel.get() or ('子组' if columns else self.xvar.get()),
                                      ylabel=self.y1label.get(), max_labels=int(label_count),
                                      references=self.y1ref.get())
                except ValueError as exc:
                    viewer.close()
                    self.error(str(exc))
                    return False
                self.app.replacePlotViewer(viewer)
                viewer.main.deiconify()
                self.remember_columns()
                return True
            x_plot(
                clean, xLabels=retained, mean=mean, sigma=sigma, k=k,
                pooled=self.pooled.get(), all_SD_lines=self.all_lines.get(),
                xlabel=self.xlabel.get() or (self.xvar.get() if not columns else '子组'),
                ylabel1=self.y1label.get() or None, ylabel2=self.y2label.get() or None,
                max_label_num=int(label_count), refY1=self.y1ref.get(), refY2=self.y2ref.get(),
                plot_type='XBAR_R' if is_range else 'XBAR_S',
                one_chart=self.kind == 'Xbar', chart_two_only=self.kind != 'Xbar',
                ax=axis, fig=viewer.fig, print_out=True, print_port=self.app.print, detect_rules=True,
            )
            axis.set_title(self.kind)
            viewer.canvas.draw()
            self.app.replacePlotViewer(viewer)
            viewer.main.deiconify()
        except Exception:
            viewer.close()
            raise
        self.remember_columns()
        return True


class NPDialog(IMRDialog):
    column_roles = (('xvar', True), ('xlabelID', False))

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='不合格品数（Y）')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.N = tk.IntVar(value=200)
        w = tk.Label(f, text='试验次数')
        w.pack(side=LEFT, fill=X, padx=2)
        w = tk.Entry(f, textvariable=self.N,
                     bg='white', width=10)
        w.pack(side=LEFT, padx=2, pady=2)

        self.plot_type = "NP"
        return

    def more_settings(self, m):
        self.x_options(m)
        self.y_options(m, label1="")
        self.y_refs(m, label1=" ")
        self.one_chart = False
        self.chart_two_only = False
        return

    def get_axs(self):
        pf = self.app.showPlotViewer()
        fig = pf.fig
        pf.ax = pf.fig.add_subplot(111)
        return fig, pf.ax, None

    def get_data(self):
        xlabels = None
        if self.xlabelID.get() == "":
            data = number_list(self.df[self.xvar.get()])
            xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            x = self.df[self.xvar.get()]
            [x, ids] = filter_voids([x, ids])
            data, xlabels = [], []
            for i, j in zip(x, ids):
                if is_number(i):
                    data.append(float(i))
                    xlabels.append(j)
        fig, ax, _ = self.get_axs()
        n = float(self.N.get())
        return data, xlabels, fig, ax, n

    def apply(self):
        data, xlabels, fig, ax, n = self.get_data()
        NP = ("NP" == self.plot_type)
        if self.y1label.get() == "":
            if NP:
                ylabel = "Count (" + self.xvar.get() + ")"
            else:
                ylabel = "Proportion (" + self.xvar.get() + ")"
        else:
            ylabel = self.y1label.get()
        if self.xlabel.get() == "":
            if self.xlabelID.get() == "":
                xlabel = "Subgroup"
            else:
                xlabel = self.xlabelID.get()
        else:
            xlabel = self.xlabel.get()
        p_np_plot(
            counts=data, xLabels=xlabels,
            xlabel=xlabel,
            #  "Subgroup" if self.xlabel.get() == "" else self.xlabel.get(),
            ylabel=ylabel,
            #  "NP" if self.y1label.get() == "" else self.y1label.get(),
            max_label_num=self.max_x_labels.get(),
            refY=self.y1ref.get(),
            print_out=True,
            n=n, NP=NP,
            fig=fig, ax=ax,
            print_port=self.app.print,
            detect_rules=True)

        self.remember_columns()
        return


class PDialog(NPDialog):
    column_roles = (('xvar', True), ('N', True), ('xlabelID', False))

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='不合格品数（Y）')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.N = tk.StringVar(value="")
        w = tk.Label(f, text='试验次数')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.N,
            width=14)
        w.pack(side=LEFT, padx=2)

        self.plot_type = "P"
        return

    def get_data(self):
        xlabels = None
        if self.xlabelID.get() == "":
            #  data = number_list(self.df[self.xvar.get()])
            x = self.df[self.xvar.get()]
            n = self.df[self.N.get()]
            [x, n] = filter_voids([x, n])
            n_list, data = [], []
            for i, k in zip(x, n):
                if is_number(i) and is_number(k):
                    data.append(float(i))
                    n_list.append(float(k))
            xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            x = self.df[self.xvar.get()]
            n = self.df[self.N.get()]
            [x, ids, n] = filter_voids([x, ids, n])
            n_list, data, xlabels = [], [], []
            for i, j, k in zip(x, ids, n):
                if is_number(i) and is_number(k):
                    data.append(float(i))
                    xlabels.append(j)
                    n_list.append(float(k))

        fig, ax, _ = self.get_axs()
        return data, xlabels, fig, ax, n_list


class CDialog(NPDialog):
    column_roles = (('xvar', True), ('xlabelID', False))

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='缺陷数（Y）')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.plot_type = "C"
        return

    def get_data(self):
        xlabels = None
        if self.xlabelID.get() == "":
            data = number_list(self.df[self.xvar.get()])
            xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            x = self.df[self.xvar.get()]
            [x, ids] = filter_voids([x, ids])
            data, xlabels = [], []
            for i, j in zip(x, ids):
                if is_number(i):
                    data.append(float(i))
                    xlabels.append(j)
        fig, ax, _ = self.get_axs()
        return data, xlabels, fig, ax, 1

    def apply(self):
        data, xlabels, fig, ax, n = self.get_data()
        C = ("C" == self.plot_type)
        if self.y1label.get() == "":
            if C:
                ylabel = "Count (" + self.xvar.get() + ")"
            else:
                ylabel = "Count per unit for " + self.xvar.get()
        else:
            ylabel = self.y1label.get()
        if self.xlabel.get() == "":
            if self.xlabelID.get() == "":
                xlabel = "Subgroup"
            else:
                xlabel = self.xlabelID.get()
        else:
            xlabel = self.xlabel.get()
        cu_plot(
            c=data, xLabels=xlabels,
            xlabel=xlabel,
            #  "Subgroup" if self.xlabel.get() == "" else self.xlabel.get(),
            ylabel=ylabel,
            #  "NP" if self.y1label.get() == "" else self.y1label.get(),
            max_label_num=self.max_x_labels.get(),
            refY=self.y1ref.get(),
            print_out=True,
            n=n, C=C,
            fig=fig, ax=ax,
            print_port=self.app.print,
            detect_rules=True)

        self.remember_columns()
        return


class UDialog(CDialog):
    column_roles = (('xvar', True), ('N', True), ('xlabelID', False))

    def input_data(self, m):
        f = tk.LabelFrame(m, text='输入列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='缺陷数（Y）')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.N = tk.StringVar(value="")
        w = tk.Label(f, text='单位大小')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.N,
            width=14)
        w.pack(side=LEFT, padx=2)

        self.plot_type = "U"
        return

    def get_data(self):
        xlabels = None
        if self.xlabelID.get() == "":
            #  data = number_list(self.df[self.xvar.get()])
            x = self.df[self.xvar.get()]
            n = self.df[self.N.get()]
            [x, n] = filter_voids([x, n])
            n_list, data = [], []
            for i, k in zip(x, n):
                if is_number(i) and is_number(k):
                    data.append(float(i))
                    n_list.append(float(k))
            xlabels = list(range(1, len(data) + 1))
        else:
            ids = self.df[self.xlabelID.get()]
            x = self.df[self.xvar.get()]
            n = self.df[self.N.get()]
            [x, ids, n] = filter_voids([x, ids, n])
            n_list, data, xlabels = [], [], []
            for i, j, k in zip(x, ids, n):
                if is_number(i) and is_number(k):
                    data.append(float(i))
                    xlabels.append(j)
                    n_list.append(float(k))

        fig, ax, _ = self.get_axs()
        return data, xlabels, fig, ax, n_list
