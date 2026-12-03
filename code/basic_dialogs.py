from dialog import display_text
from tkinter import ttk
import tkinter as tk
from tkinter import TOP, LEFT, BOTH, X, W
from scipy.stats import probplot
from math import isfinite
from chart_style import style_axes
########### Own Modules ###########
from dialog import Dialogs, addListBox
from describe import describe, print_descriptive, print_percentiles
from utilities import norm_test, number_list, mean_std_CIs
from dist_fit import compare_dist


class FitDistDialog(Dialogs):
    column_roles = (('xvar', True),)

    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='选择数据列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)

        self.dists = [
            "Normal",
            "Student's t",
            "Gamma",
            "Lognormal",
            "Exponential",
            "Weibull"]
        self.picks = dict()

        notes = ["", "",
                 "：输入值 > 0",
                 "：输入值 > 0",
                 "：输入值 >=0",
                 "：输入值 > 0"]

        f = tk.LabelFrame(m, text='分布模型')
        f.pack(side=TOP, fill=BOTH, padx=2)
        for i, name in enumerate(self.dists):
            self.picks[name] = tk.BooleanVar(value=False)
            w = tk.Checkbutton(f, text=display_text(name) + " " + notes[i],
                               variable=self.picks[name])
            w.pack(side=TOP, anchor=W)
        return

    def apply(self):
        col = self.xvar.get()
        data = number_list(
            self.df[col],
            col_name=col,
            print_out=True,
            print_port=self.app.print)
        selected = []
        for key in self.dists:
            if self.picks[key].get():
                selected.append(key)
        result = compare_dist(data, print_out=True, print_port=self.app.print,
                     selected=selected)
        if result:
            self.remember_columns()
        return


class MultiDescribeDialog(Dialogs):
    column_roles = (('grpvar', True),)

    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='数据')
        f.pack(side=TOP, fill=BOTH, padx=2)
        w, self.grpvar = addListBox(
            f, values=self.cols, width=20, label='列')
        w.pack(side=LEFT, fill=X, padx=10)

        self.picks = dict()
        self.names = ["N", "Mean", "Standard Deviation", "Variance",
                      "Minimum",
                      "First Quartile", "Median", "Third Quartile", "Maximum",
                      "SE of Mean", "Coefficient of Variation", "Sum",
                      "Range", "Interquartile Range",
                      "Skewness", "Kurtosis", "Mode", "N of Mode"]

        f = tk.LabelFrame(m, text='统计量')
        f.pack(side=TOP, fill=BOTH, padx=2)
        for i, name in enumerate(self.names):
            self.picks[name] = tk.BooleanVar(value=True)
            if i % 6 == 0:
                master = ttk.Frame(f)
                master.pack(side=LEFT, padx=2)
            slave = ttk.Frame(master)
            slave.pack(side=TOP, fill=BOTH, padx=2, pady=2)
            w = tk.Checkbutton(slave, text=display_text(name),
                               variable=self.picks[name])
            w.pack(side=LEFT)
        return

    def ok(self):
        self.grpcols = self.grpvar.getSelectedItem()
        self.quit()
        self.apply()
        return

    def apply(self):
        res = dict()
        for col in self.grpcols:
            res[col] = describe(
                number_list(
                    self.df[col],
                    col_name=col,
                    print_out=False,
                    print_port=self.app.print),
                print_out=False)
            if res[col] is None:
                self.error('至少需要两个数值观测值：' + str(col))
                return
        print_descriptive(res, print_port=self.app.print,
                          missing={col: len(self.df[col]) - res[col]['N'] for col in self.grpcols},
                          selected=[name for name in self.names if self.picks[name].get()])
        self.remember_columns()
        return


class DescribeDialog(Dialogs):
    column_roles = (('xvar', True),)

    def createWidgets(self, m):

        f = tk.LabelFrame(m, text='描述性统计')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)

        self.pct = tk.StringVar(
            value="100, 99.5, 97.5, 90, 75, 50,25, 10, 2.5, 0.5, 0")
        f = tk.LabelFrame(m, text='百分位数')
        f.pack(side=TOP, fill=BOTH, padx=2)
        w = tk.Entry(f, textvariable=self.pct,
                     bg='white', width=35)
        w.pack(side=LEFT, padx=2)
        return

    def apply(self):

        x = number_list(self.df[self.xvar.get()],
                        col_name=self.xvar.get(),
                        print_out=False, print_port=self.app.print)
        if len(x) < 2:
            self.error('至少需要两个数值观测值。')
            return
        pct = self.pct.get()
        try:
            pct = [float(i) for i in pct.split(",") if 0 <= float(i) <= 100]
        except BaseException:
            pct = [100, 99.5, 97.5, 90, 75, 50, 25, 10, 2.5, 0.5, 0]
        result = describe(x, print_out=False, percentiles=pct)
        col = self.xvar.get()
        print_descriptive({col: result}, print_port=self.app.print,
                          missing={col: len(self.df[col]) - len(x)})
        print_percentiles(pct, result['quantiles'], print_port=self.app.print)
        self.remember_columns()
        return


class NormTestDialog(Dialogs):
    column_roles = (('xvar', True),)

    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='选择数据列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.method = tk.StringVar(m, 'Shapiro–Wilk / Anderson–Darling')
        ttk.Combobox(f, textvariable=self.method, width=31, state='readonly',
                     values=['Shapiro–Wilk / Anderson–Darling', 'Ryan–Joiner', 'KS']).pack(side=LEFT, padx=4)
        f = tk.LabelFrame(m, text='绘图')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.qq = tk.BooleanVar(value=False)
        w = tk.Checkbutton(f, text='显示 QQ 图',
                           variable=self.qq)
        w.pack(side=LEFT, padx=2, pady=2)
        self.add_alpha(m)
        return

    def apply(self):
        from utilities import get_number, hypothesis_conclusion

        alpha = get_number(self.alpha)
        if alpha is None or not 0 < alpha < 1:
            self.error('显著性水平须介于 0 和 1 之间。')
            return
        x = number_list(self.df[self.xvar.get()],
                        col_name=self.xvar.get(),
                        print_out=True, print_port=self.app.print)
        qq = self.qq.get()

        method = self.method.get()
        if method == 'Shapiro–Wilk / Anderson–Darling':
            result = norm_test(x, print_out=True, print_port=self.app.print)
            statements = [('Shapiro–Wilk', result['shapiro p']), ('Anderson–Darling', result['AD p'])]
        else:
            from utilities import normality_option
            try:
                statistic, pvalue, note = normality_option(x, method)
            except ValueError as exc:
                self.error(str(exc))
                return
            result = {'statistic': statistic, 'p': pvalue}
            self.app.print(f'{method} 正态性检验，统计量 = {statistic:.6g}，p = {pvalue:.6g}。\n'
                           f'原假设为独立同分布的正态总体。{note}')
            statements = [(method, pvalue)]
        for name, pvalue in statements:
            self.app.print(f'{name}（α={alpha:.6g}）：{hypothesis_conclusion(pvalue, alpha)}。')
        self.app.print('未拒绝时，现有数据不足以判定偏离正态。可结合 QQ 图评估偏离程度。')
        if qq:
            pf = self.app.showPlotViewer()
            pf.ax = pf.fig.add_subplot(111)
            #  fit_plot(x, y, ax=pf.ax, print_port=self.app.print,
            probplot(x, dist="norm", plot=pf.ax)
            pf.ax.set_xlabel('Theoretical quantiles')
            pf.ax.set_ylabel(self.xvar.get())
            style_axes(pf.ax)
        if all(isfinite(value) for value in result.values()):
            self.remember_columns()
        return


class CIDialog(Dialogs):
    column_roles = (('xvar', True),)

    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='选择数据列')
        f.pack(side=TOP, fill=BOTH, padx=2)
        self.xvar = tk.StringVar(value="")
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2)
        self.add_alpha(m)
        return

    def apply(self):
        x = number_list(self.df[self.xvar.get()],
                        col_name=self.xvar.get(),
                        print_out=True, print_port=self.app.print)
        alpha = self.alpha.get()
        mean_std_CIs(x, alpha=alpha, print_out=True, print_port=self.app.print)
        self.remember_columns()
        return
