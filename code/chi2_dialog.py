from tkinter import ttk
import tkinter as tk
from tkinter import TOP, LEFT, X, BOTH
###################################
from pandastable_local.dialogs import MultipleValDialog
########### Own Modules ###########
from dialog import Dialogs, addListBox
from utilities import count_2factors, filter_voids, count_1factor, number_list
from chi_sq import chi_square
from chi_square_reports import chi_square_fit, contingency_counts


class ProbabilityDialog(MultipleValDialog):
    def buttonbox(self):
        super().buttonbox()
        for frame in self.winfo_children():
            for widget in frame.winfo_children():
                if isinstance(widget, tk.Button):
                    widget.configure(text={'OK': '确定', 'Cancel': '取消'}.get(
                        widget.cget('text'), widget.cget('text')))


class Chi2TableDialog(Dialogs):
    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='原始数据（分类值）')
        f.pack(side=TOP, fill=BOTH, padx=2, pady=2)
        self.xvar = tk.StringVar(value="")
        self.yvar = tk.StringVar(value="")
        w = tk.Label(f, text='行变量')
        w.pack(side=LEFT, fill=X, padx=2, pady=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2, pady=2)
        w = tk.Label(f, text='列变量')
        w.pack(side=LEFT, fill=X, padx=2, pady=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.yvar,
            width=14)
        w.pack(side=LEFT, padx=2, pady=2)

        f = tk.LabelFrame(m, text='双向表汇总数据（优先使用）')
        f.pack(side=TOP, fill=BOTH, padx=2)
        w, self.grpvar = addListBox(
            f, values=self.cols, width=20, label='列')
        w.pack(side=LEFT, fill=X, padx=10)
        self.rvar = tk.StringVar(value="")
        w = tk.Label(f, text='行标签列（可选）')
        w.pack(side=LEFT, fill=X, padx=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.rvar,
            width=14)
        w.pack(side=LEFT, padx=2)

        return

    def ok(self):
        self.grpcols = self.grpvar.getSelectedItem()
        self.quit()
        self.apply()
        return

    def apply(self):

        if len(self.grpcols) > 0:
            label_col = self.rvar.get()
            labels = self.df[label_col] if label_col else None
            try:
                data, rKeys, cKeys = contingency_counts(self.df[self.grpcols], labels, self.app.print)
            except ValueError as error:
                self.error(str(error))
                return
        else:
            data, rKeys, cKeys = count_2factors(
                self.df[self.xvar.get()],
                self.df[self.yvar.get()])

        if len(rKeys) != len(data):
            self.error('行标签数与有效频数行数不一致。')
            return
        if not data:
            self.error('没有可用于分析的有效频数行。')
            return

        try:
            chi_square(data, print_out=True,
                       print_port=self.app.print,
                       print_table=True,
                       cKeys=cKeys, rKeys=rKeys)
        except ValueError as error:
            self.error(str(error))
        return


class Chi2PropDialog(Dialogs):
    def createWidgets(self, m):
        f = tk.LabelFrame(m, text='原始数据（分类值）')
        f.pack(side=TOP, fill=BOTH, padx=2, pady=2)
        self.xvar = tk.StringVar(value="")
        w = tk.Label(f, text='样本')
        w.pack(side=LEFT, fill=X, padx=2, pady=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.xvar,
            width=14)
        w.pack(side=LEFT, padx=2, pady=2)

        f = tk.LabelFrame(m, text='汇总计数（优先使用）')
        f.pack(side=TOP, fill=BOTH, padx=2, pady=2)
        self.rvar = tk.StringVar(value="")
        w = tk.Label(f, text='水平')
        w.pack(side=LEFT, fill=X, padx=2, pady=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.rvar,
            width=14)
        w.pack(side=LEFT, padx=2, pady=2)
        self.cnt = tk.StringVar(value="")
        w = tk.Label(f, text='计数')
        w.pack(side=LEFT, fill=X, padx=2, pady=2)
        w = ttk.Combobox(
            f, values=self.cols, textvariable=self.cnt,
            width=14)
        w.pack(side=LEFT, padx=2, pady=2)

        return

    def apply(self):

        rvar = self.rvar.get()
        cnt = self.cnt.get()
        if len(rvar) > 0 and len(cnt) > 0:
            [rKeys, cnts] = filter_voids([list(self.df[rvar]),
                                          list(self.df[cnt])])
            cnts = number_list(cnts)
        else:
            cnts, rKeys = count_1factor(
                self.df[self.xvar.get()])

        d = ProbabilityDialog(title='假设概率（总和须为 1）',
                              labels=rKeys,
                              initialvalues=[0] * len(rKeys),
                              types=["float"] * len(rKeys),
                              parent=self.parent)
        if d.result is None:
            return
        #  print(d.results)
        res = number_list(d.results)
        #  print(res, sum(res), cnts)
        if len(res) != len(cnts):
            self.error('输入无效。')
            return
        if any(_ <= 0 for _ in res):
            self.error('假设概率必须大于 0 且小于 1。')
            return
        if sum(res) != 1:
            self.error('假设概率总和不为 1，已按比例重新调整。')
            res = [x / sum(res) for x in res]

        chi_square_fit(cnts, rKeys, res, self.app.print)
        return
