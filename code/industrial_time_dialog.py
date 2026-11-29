"""当前工作表的工业时序检查和处理。"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from industrial_filter import DEFAULT_PARAMS, METHOD_LABELS, METHODS, NONE, finite_numeric
from industrial_time import (
    AGGREGATIONS, PRESET_RULES, ProcessConfig, VariableConfig, detect_time_column,
    inspect_quality, inspect_time, numeric_like_frame, process_data, timestamps,
)
from pandastable_local import import_limits, util
from pandastable_local.dialogs import apply_dialog_theme
from time_series import time_series_plot
from worksheet_formulas import column_labels


CHECK = "时间戳与采样周期检查"
RESAMPLE = "时间对齐与重采样"
CLEAN = "缺失值与异常值处理"
FILTER = "时序滤波"
AGGREGATION_LABELS = ("均值", "求和", "计数", "最大值", "最小值", "标准差", "首值", "末值")


class IndustrialTimeDialog(tk.Toplevel):
    def __init__(self, app, mode):
        super().__init__(app.main)
        self.app = app
        self.mode = mode
        self.table = app.getCurrentTable()
        self.source_name = app.getCurrentSheet()
        self.frame = self.table.model.df
        self._last_result = None
        self.title(f"{mode} · {self.source_name}")
        self.transient(app.main)

        if mode == CLEAN:
            self._build_summary(self)
            self._show(inspect_quality(self.frame, numeric_like_frame(self.frame))
                       or ["未发现缺失、空白或数值变量中的不可转换值"])
            buttons = ttk.Frame(self, padding=8)
            buttons.pack(fill="x")
            ttk.Button(buttons, text="打开数据清洗", command=self._clean).pack(side="left")
            ttk.Button(buttons, text="关闭", command=self.destroy).pack(side="right")
        else:
            self._build_time_selector()
            if mode == CHECK:
                self._build_summary(self)
                ttk.Button(self, text="关闭", command=self.destroy).pack(pady=8)
            else:
                self._build_processing()
            self._change_time()
        apply_dialog_theme(self)
        self.bind("<Escape>", lambda event: self.destroy())
        self.grab_set()

    def _clean(self):
        self.destroy()
        self.table.cleanData()

    def _build_time_selector(self):
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text="时间列").pack(side="left")
        labels = column_labels(self.frame)
        self.columns = list(self.frame.columns)
        detected = detect_time_column(self.frame)
        if isinstance(self.frame.index, pd.DatetimeIndex):
            index_label = "（日期时间索引）"
            while index_label in labels:
                index_label += " "
            labels.append(index_label)
            self.columns.append(None)
        self.time = ttk.Combobox(bar, values=labels, state="readonly", width=24)
        self.time.pack(side="left", padx=6)
        if detected in self.columns:
            self.time.current(self.columns.index(detected))
        self.time.bind("<<ComboboxSelected>>", self._change_time)
        if self.mode != CHECK:
            ttk.Label(bar, text="采样周期").pack(side="left")
            self.rule = ttk.Combobox(bar, values=("不重采样", *PRESET_RULES), width=12)
            self.rule.set("1min" if self.mode == RESAMPLE else "不重采样")
            self.rule.pack(side="left", padx=6)
            ttk.Label(bar, text="聚合").pack(side="left")
            self.aggregation = ttk.Combobox(bar, values=AGGREGATION_LABELS, state="readonly", width=8)
            self.aggregation.current(0)
            self.aggregation.pack(side="left", padx=6)

    def _build_summary(self, parent):
        area = ttk.Frame(parent, padding=8)
        area.pack(fill="both", expand=True)
        self.summary = tk.Text(area, width=76, height=10, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(area, command=self.summary.yview)
        self.summary.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.summary.pack(side="left", fill="both", expand=True)

    def _show(self, lines):
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("1.0", "\n".join(lines))
        self.summary.configure(state="disabled")

    def _build_processing(self):
        controls = ttk.Frame(self, padding=(8, 0))
        controls.pack(fill="x")
        self.method = ttk.Combobox(controls, values=list(METHOD_LABELS.values()), state="readonly", width=16)
        self.method.current(0)
        self.method.pack(side="left")
        self.method.bind("<<ComboboxSelected>>", self._default_parameter)
        self.parameter_label = ttk.Label(controls, width=8)
        self.parameter_label.pack(side="left", padx=(6, 0))
        self.parameter = ttk.Entry(controls, width=10)
        self.parameter.pack(side="left")
        self._default_parameter()
        ttk.Button(controls, text="应用到选中变量", command=self._apply).pack(side="left", padx=6)
        ttk.Button(controls, text="全选", command=lambda: self.variables.selection_set(
            self.variables.get_children())).pack(side="left")

        panes = ttk.Panedwindow(self, orient="vertical")
        panes.pack(fill="both", expand=True, padx=8, pady=6)
        upper = ttk.Frame(panes)
        panes.add(upper, weight=1)
        self.variables = ttk.Treeview(upper, columns=("method", "parameter"), height=5)
        self.variables.heading("#0", text="变量")
        self.variables.heading("method", text="滤波方式")
        self.variables.heading("parameter", text="参数")
        self.variables.column("#0", width=220)
        self.variables.column("method", width=150)
        self.variables.column("parameter", width=100)
        scroll = ttk.Scrollbar(upper, command=self.variables.yview)
        self.variables.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.variables.pack(fill="both", expand=True)

        tabs = ttk.Notebook(panes)
        panes.add(tabs, weight=3)
        details, trend = ttk.Frame(tabs), ttk.Frame(tabs)
        tabs.add(details, text="处理摘要")
        tabs.add(trend, text="趋势")
        self.tabs, self.trend = tabs, trend
        self._build_summary(details)
        self.figure = Figure(figsize=(6, 2.6), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=trend)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        ttk.Label(self, text="滤波临时插值可能使用后续观测值，属于离线处理，不保证严格因果性。").pack(anchor="w", padx=8)
        buttons = ttk.Frame(self, padding=8)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="预览选中变量趋势", command=self.preview).pack(side="left")
        ttk.Button(buttons, text="查看处理摘要", command=self._process).pack(side="left", padx=6)
        ttk.Button(buttons, text="关闭", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="写入新工作表", command=self.write).pack(side="right", padx=6)

    def _time_column(self):
        if self.time.current() < 0:
            raise ValueError("请选择时间列")
        return self.columns[self.time.current()]

    def _change_time(self, event=None):
        if self.mode != CHECK:
            self.variables.delete(*self.variables.get_children())
            self.configs = {}
            self._last_result = None
            self.variable_columns = []
            self.figure.clear()
            self.canvas.draw()
        try:
            column = self._time_column()
            index = timestamps(self.frame, column)
            lines = inspect_time(index)
            if self.mode != CHECK:
                data = self.frame.loc[index.notna()].drop(columns=[] if column is None else [column])
                numeric = numeric_like_frame(data)
                self.variable_columns = list(numeric.columns)
                for i, label in enumerate(column_labels(numeric)):
                    self.variables.insert("", "end", iid=str(i), text=label,
                                          values=(METHOD_LABELS[NONE], ""))
        except (ValueError, TypeError) as exc:
            lines = [str(exc)]
        self._show(lines)

    def _selected_method(self):
        return METHODS[self.method.current()]

    def _default_parameter(self, event=None):
        defaults = DEFAULT_PARAMS[self._selected_method()]
        self.parameter.configure(state="normal")
        self.parameter.delete(0, "end")
        key, value = next(iter(defaults.items()), ("", ""))
        self.parameter_label.configure(text=key)
        self.parameter.insert(0, str(value))
        if not defaults:
            self.parameter.configure(state="disabled")

    def _apply(self):
        method = self._selected_method()
        key = next(iter(DEFAULT_PARAMS[method]), None)
        value = self.parameter.get().strip()
        params = {key: value} if key and value else {}
        for item in self.variables.selection():
            self.configs[self.variable_columns[int(item)]] = VariableConfig(True, method, params)
            self.variables.item(item, values=(METHOD_LABELS[method], value))

    def _process(self):
        self.tabs.select(0)
        config = ProcessConfig(self.rule.get(), dict(self.configs), AGGREGATIONS[self.aggregation.current()])
        try:
            if self.table.model.df is not self.frame:
                raise ValueError("来源工作表已变化，请重新打开时序处理窗口")
            column = self._time_column()
            cached = self._last_result
            if cached is not None and (column, config) == cached[:2] and self._matches_source(cached[2]):
                result = cached[3]
            else:
                result = process_data(self.frame, column, config)
                self._last_result = (column, config, self.frame.copy(deep=False), result)
        except (ValueError, TypeError, OverflowError) as exc:
            self._show([str(exc)])
            return None
        self._show(result.messages)
        return result

    def _matches_source(self, snapshot):
        # pandas equality treats equal-valued object scalars such as 1 and 1.0 alike.
        return self.frame.equals(snapshot) and all(
            type(current) is type(previous)
            for column, dtype in self.frame.dtypes.items() if pd.api.types.is_object_dtype(dtype)
            for current, previous in zip(self.frame[column], snapshot[column])
        )

    def preview(self):
        selected = self.variables.selection()
        if len(selected) != 1:
            self.tabs.select(0)
            self._show(["请选择一个变量预览趋势"])
            return
        result = self._process()
        if result is None:
            return
        column = self.variable_columns[int(selected[0])]
        columns = {"滤波前": column}
        if column in result.pairs:
            raw, filtered = result.pairs[column]
            columns = {"滤波前": raw, "滤波后": filtered}
        values = {
            label: finite_numeric(result.frame[name]).to_numpy(dtype=float, na_value=float("nan"))
            for label, name in columns.items()
        }
        time = result.frame.iloc[:, 0]
        time_series_plot(self.figure, result.frame, list(values), time_column=time.name,
                         title=str(column), ylabels={1: str(column)}, prepared=(time.to_numpy(), values))
        self.canvas.draw()
        self.tabs.select(self.trend)

    def write(self):
        result = self._process()
        if result is None:
            return
        try:
            frames = {name: self.app._full_frame(table) for name, table in self.app.sheets.items()}
            import_limits.check_frames({**frames, None: result.frame})
        except ValueError as exc:
            detail = f"新增结果后工程将超出保存容量：{exc}"
            self._show([detail, *result.messages])
            if messagebox.askyesno("工程容量不足", detail + "\n是否将结果另行导出？", parent=self):
                self._export_result(result.frame)
            return
        if messagebox.askokcancel("写入新工作表", "请确认处理摘要后写入。", parent=self):
            self.app.addSheet(self.source_name[:67] + " 时序", result.frame, finish_edits=False)
            self.destroy()

    def _export_result(self, frame):
        filename = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv"), ("Excel", "*.xlsx")],
        )
        if filename:
            try:
                with util.atomic_output(filename) as temporary:
                    util.save_frame(frame, temporary, index=False)
            except Exception as exc:
                messagebox.showerror("导出失败", str(exc), parent=self)
