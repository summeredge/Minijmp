"""Tk editor for project graph layouts."""

from copy import deepcopy
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from graph_layout import (GRID_SIZES, PAGE_SIZES, copy_page, export_page, geometry,
                          move_graph, new_layout, recommended_grid, render_page, resize_grid)
from project_results import figure_png, png_image


def graph_sources(app):
    app.capture_live_result_plots(copy_figure=True)
    live = {}
    for table in app.sheets.values():
        viewer = getattr(table, "pf", None)
        record = getattr(viewer, "_project_result", None)
        if record is not None and viewer.main.winfo_exists():
            live[id(record)] = viewer.fig
    stored = {id(record): app.plots[label] for label, record in app._plot_records.items()}
    for record in app.project_results:
        if "png" in record:
            figure = stored.get(id(record), live.get(id(record)))
            yield (dict(name=record.get("saved_name", record["title"]), source=record["source_label"],
                        analysis=record["title"], png=record["png"]),
                   None if isinstance(figure, bytes) else figure)


class PageSettings(simpledialog.Dialog):
    fields = (("title", "页面标题"), ("width", "宽度（mm）"), ("height", "高度（mm）"),
              ("margin", "四周边距（mm）"), ("gap_x", "水平间距（mm）"), ("gap_y", "垂直间距（mm）"),
              ("background", "背景颜色（#RRGGBB）"))

    def __init__(self, parent, layout):
        self.layout = layout
        super().__init__(parent, "页面设置")

    def body(self, frame):
        ttk.Label(frame, text="页面预设").grid(row=0, column=0, sticky="w")
        preset = ttk.Combobox(frame, values=(*PAGE_SIZES, "自定义"), state="readonly")
        preset.grid(row=0, column=1, sticky="ew")
        preset.set(next((key for key, size in PAGE_SIZES.items()
                         if size == (self.layout["width"], self.layout["height"])), "自定义"))
        self.values = {}
        for row, (key, label) in enumerate(self.fields, 1):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            value = self.values[key] = tk.StringVar(frame, value=self.layout[key])
            ttk.Entry(frame, textvariable=value).grid(row=row, column=1, sticky="ew")
            if key in ("width", "height"):
                value.trace_add("write", lambda *_: preset.set("自定义"))
        def select_preset(event):
            choice = preset.get()
            if choice in PAGE_SIZES:
                width, height = PAGE_SIZES[choice]
                self.values["width"].set(width)
                self.values["height"].set(height)
                preset.set(choice)
        preset.bind("<<ComboboxSelected>>", select_preset)
        self.numbered = tk.BooleanVar(frame, value=self.layout["numbered"])
        ttk.Checkbutton(frame, text="子图编号", variable=self.numbered).grid(
            row=len(self.fields) + 1, columnspan=2, sticky="w")
        return preset

    def validate(self):
        try:
            candidate = dict(self.layout, numbered=self.numbered.get())
            for key, value in self.values.items():
                candidate[key] = value.get() if key in ("title", "background") else float(value.get())
            geometry(candidate)
        except (ValueError, OverflowError) as error:
            messagebox.showerror("页面设置无效", str(error), parent=self)
            return False
        self.result = candidate
        return True


class GraphLayoutEditor(tk.Toplevel):
    def __init__(self, app, layout=None):
        sources = list(graph_sources(app))
        super().__init__(app.main)
        self.app = app
        self.sources = sources
        self.thumbnails = []
        self.selected_cell = self.drag_origin = None
        self.preview_boxes = []
        self.preview_job = None
        self.title("多图布局")
        self.transient(app.main)
        self.geometry("1050x680")
        self.minsize(870, 440)
        self.protocol("WM_DELETE_WINDOW", self.close)

        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        self.saved_choice = ttk.Combobox(bar, width=16, state="readonly")
        self.saved_choice.pack(side="left", padx=(0, 3))
        for label, action in (("打开", self.open_saved), ("新建", self.new), ("保存布局", self.save),
                              ("重命名", self.rename), ("删除布局", self.delete_saved),
                              ("页面设置", self.page_settings), ("复制整页", self.copy),
                              ("导出…", self.export)):
            ttk.Button(bar, text=label, command=action).pack(side="left", padx=2)

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        sources_pane = ttk.Frame(body)
        preview_pane = ttk.Frame(body)
        body.add(sources_pane, weight=0)
        body.add(preview_pane, weight=1)

        source_panel = ttk.Frame(sources_pane)
        source_panel.pack(fill="both", expand=True)
        style = ttk.Style(self)
        style.configure("GraphLayout.Treeview", rowheight=max(48, int(self.winfo_fpixels("12m"))))
        self.source_list = ttk.Treeview(source_panel, columns=("source", "analysis"),
                                        style="GraphLayout.Treeview", selectmode="extended", height=8)
        for col, label, width in (("#0", "图形", 210), ("source", "工作表", 85), ("analysis", "分析类型", 100)):
            self.source_list.heading(col, text=label)
            self.source_list.column(col, width=width, minwidth=45)
        scrollbar = ttk.Scrollbar(source_panel, command=self.source_list.yview)
        self.source_list.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.source_list.pack(fill="both", expand=True)
        for index, (graph, _) in enumerate(sources):
            thumb = png_image(graph["png"])
            thumb.thumbnail((54, 38), Image.Resampling.LANCZOS)
            image = ImageTk.PhotoImage(thumb, master=self)
            self.thumbnails.append(image)
            self.source_list.insert("", "end", iid=str(index), text=graph["name"], image=image,
                                    values=(graph["source"], graph["analysis"]))
        self.source_list.bind("<Double-1>", lambda event: self.add_selected())
        ttk.Button(sources_pane, text="添加所选图形", command=self.add_selected).pack(anchor="w", pady=4)

        controls = ttk.Frame(preview_pane)
        controls.pack(fill="x", pady=(0, 4))
        choices = [f"{rows}×{cols}" for rows, cols in GRID_SIZES]
        self.grid_choice = ttk.Combobox(controls, width=9, state="readonly",
                                         values=(*choices, "自定义", "推荐网格"))
        self.grid_choice.pack(side="left", padx=(0, 4))
        self.grid_choice.bind("<<ComboboxSelected>>", self.change_grid)
        ttk.Button(controls, text="移除所选图形", command=self.remove_selected).pack(side="left")
        self.canvas = tk.Canvas(preview_pane, background="#dfe3e8", highlightthickness=0, takefocus=True)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.queue_preview())
        self.canvas.bind("<ButtonPress-1>", self.press_cell)
        self.canvas.bind("<ButtonRelease-1>", self.release_cell)
        self.canvas.bind("<Delete>", lambda event: self.remove_selected())
        self.canvas.bind("<Key>", self.navigate_cell)
        self.load(layout)
        self.wait_visibility()
        self.grab_set()
        self.source_list.focus_set()

    def load(self, layout):
        self.saved = layout
        self.layout = deepcopy(layout) if layout is not None else new_layout()
        self.selected_cell = None
        self.sync_choices()
        self.queue_preview()

    def sync_choices(self):
        self.saved_choice["values"] = [layout["name"] for layout in self.app.graph_layouts]
        self.saved_choice.set(self.saved["name"] if self.saved is not None else "")
        self.grid_choice.set(f"{self.layout['rows']}×{self.layout['columns']}")
        self.title(f"多图布局 · {self.layout['name'] or '未命名'}")

    def confirm_draft(self):
        if self.layout == (self.saved if self.saved is not None else new_layout()):
            return True
        answer = messagebox.askyesnocancel("未保存的布局", "保存布局更改到当前工程？", parent=self)
        return self.save() if answer is True else answer is False

    def close(self):
        if self.confirm_draft():
            if self.preview_job is not None:
                self.after_cancel(self.preview_job)
            self.destroy()
            return True
        return False

    def new(self):
        if self.confirm_draft():
            self.load(None)

    def open_saved(self):
        index = self.saved_choice.current()
        if index >= 0:
            target = self.app.graph_layouts[index]
            if target is not self.saved and self.confirm_draft():
                self.load(target)
                return
        self.sync_choices()

    def ask_name(self):
        name = simpledialog.askstring("布局名称", "名称", initialvalue=self.layout["name"], parent=self)
        if name is None:
            return None
        name = name.strip()
        if not name or any(item is not self.saved and item["name"] == name for item in self.app.graph_layouts):
            messagebox.showerror("布局名称无效", "请输入非空且未使用的名称。", parent=self)
            return None
        return name

    def rename(self):
        name = self.ask_name()
        if name is not None:
            self.layout["name"] = name
            self.sync_choices()

    def save(self):
        if not self.layout["name"]:
            name = self.ask_name()
            if name is None:
                return False
            self.layout["name"] = name
        saved = deepcopy(self.layout)
        if self.saved is None:
            self.app.graph_layouts.append(saved)
        else:
            self.app.graph_layouts[self.app.graph_layouts.index(self.saved)] = saved
        self.saved = saved
        self.sync_choices()
        self.app.refresh_result_navigation()
        return True

    def delete_saved(self):
        index = self.saved_choice.current()
        if index < 0:
            return
        target = self.app.graph_layouts[index]
        if messagebox.askyesno("删除布局", f"删除“{target['name']}”及其快照？", parent=self):
            self.app.delete_graph_layout(target)
            if target is self.saved:
                self.load(None)
            else:
                self.sync_choices()

    def change_grid(self, event=None):
        choice = self.grid_choice.get()
        if choice == "推荐网格":
            count = max(len(self.layout["cells"]), 1)
            if self.source_list.selection():
                count = len(self.layout["cells"]) + len(self.source_list.selection())
            rows, cols = recommended_grid(count, self.layout["width"], self.layout["height"])
            for index in self.layout["cells"]:
                row, col = divmod(index, self.layout["columns"])
                rows, cols = max(rows, row + 1), max(cols, col + 1)
        elif choice == "自定义":
            rows = simpledialog.askinteger("自定义网格", "行数", initialvalue=self.layout["rows"],
                                           minvalue=1, parent=self)
            cols = None if rows is None else simpledialog.askinteger(
                "自定义网格", "列数", initialvalue=self.layout["columns"], minvalue=1, parent=self)
            if cols is None:
                self.sync_choices()
                return
        else:
            rows, cols = map(int, choice.split("×"))
        try:
            self.layout = resize_grid(self.layout, rows, cols)
        except ValueError as error:
            messagebox.showwarning("无法调整网格", str(error), parent=self)
        else:
            self.selected_cell = None
            self.queue_preview()
        self.sync_choices()

    def page_settings(self):
        settings = PageSettings(self, self.layout)
        if settings.result is not None:
            self.layout = settings.result
            self.queue_preview()

    def add_selected(self):
        source_indices = sorted(map(int, self.source_list.selection()))
        if not source_indices:
            return
        cells = self.layout["cells"]
        free = [index for index in range(self.layout["rows"] * self.layout["columns"]) if index not in cells]
        if self.selected_cell in cells:
            messagebox.showinfo("添加图形", "请选择空白单元格，或先移除该位置的图形。", parent=self)
            return
        if self.selected_cell is not None and self.selected_cell in free:
            free.remove(self.selected_cell)
            free.insert(0, self.selected_cell)
        if len(source_indices) > len(free):
            messagebox.showwarning("网格空间不足", "请扩展网格或移除图形后再添加。", parent=self)
            return
        additions = {}
        try:
            for position, index in zip(free, source_indices):
                graph, figure = self.sources[index]
                if figure is not None:
                    graph = dict(graph, png=figure_png(deepcopy(figure), dpi=300, tight=True))
                    self.sources[index] = graph, None
                additions[position] = graph
        except Exception as error:
            messagebox.showerror("生成图形快照失败", str(error), parent=self)
            return
        cells.update(additions)
        self.selected_cell = next((index for index in free if index not in cells), None)
        self.queue_preview()

    def remove_selected(self):
        if self.layout["cells"].pop(self.selected_cell, None) is not None:
            self.queue_preview()

    def queue_preview(self):
        if self.preview_job is None:
            self.preview_job = self.after_idle(self.refresh_preview)

    def refresh_preview(self):
        self.preview_job = None
        width, height = self.canvas.winfo_width() - 20, self.canvas.winfo_height() - 20
        if min(width, height) < 1:
            return
        scale = min(width / self.layout["width"], height / self.layout["height"])
        self.canvas.delete("all")
        self.preview_boxes = []
        try:
            page, boxes = render_page(self.layout, scale * 25.4)
        except (ValueError, OSError) as error:
            self.canvas.create_text(10, 10, text=str(error), anchor="nw", width=width)
            return
        self.preview = ImageTk.PhotoImage(page, master=self)
        offset_x, offset_y = (width + 20 - page.width) // 2, (height + 20 - page.height) // 2
        self.canvas.create_image(offset_x, offset_y, image=self.preview, anchor="nw")
        self.preview_boxes = [(l + offset_x, t + offset_y, r + offset_x, b + offset_y) for l, t, r, b in boxes]
        for index, box in enumerate(self.preview_boxes):
            if index == self.selected_cell:
                self.canvas.create_rectangle(*box, outline="#1765a5", width=2)
            elif index not in self.layout["cells"]:
                self.canvas.create_rectangle(*box, outline="#828e9b", dash=(3, 3))

    def cell_at(self, event):
        return next((index for index, (left, top, right, bottom) in enumerate(self.preview_boxes)
                     if left <= event.x < right and top <= event.y < bottom), None)

    def press_cell(self, event):
        self.canvas.focus_set()
        self.drag_origin = self.selected_cell = self.cell_at(event)
        self.queue_preview()

    def release_cell(self, event):
        target = self.cell_at(event)
        if self.drag_origin is not None and target is not None:
            move_graph(self.layout["cells"], self.drag_origin, target)
            self.selected_cell = target
        self.drag_origin = None
        self.queue_preview()

    def navigate_cell(self, event):
        columns = self.layout["columns"]
        steps = {"Left": -1, "Right": 1, "Up": -columns, "Down": columns}
        if event.keysym not in steps:
            return
        last = self.layout["rows"] * columns - 1
        index = 0 if self.selected_cell is None else self.selected_cell + steps[event.keysym]
        self.selected_cell = min(last, max(0, index))
        self.queue_preview()

    def ask_dpi(self):
        return simpledialog.askinteger("输出分辨率", "每英寸像素数（DPI）",
                                       initialvalue=300, minvalue=1, parent=self)

    def export(self):
        kind = tk.StringVar(self, value="PNG")
        filename = filedialog.asksaveasfilename(parent=self, typevariable=kind,
                                                filetypes=[("PNG", "*.png"), ("PDF", "*.pdf")],
                                                initialfile=self.layout["name"] or "多图布局",
                                                initialdir=self.app.defaultsavedir)
        if not filename:
            return
        if not Path(filename).suffix:
            filename += ".pdf" if kind.get() == "PDF" else ".png"
        dpi = self.ask_dpi()
        if dpi is not None:
            try:
                export_page(self.layout, dpi, filename)
            except Exception as error:
                messagebox.showerror("导出失败", str(error), parent=self)

    def copy(self):
        dpi = self.ask_dpi()
        if dpi is not None:
            try:
                copy_page(self.layout, dpi, self.winfo_id())
            except Exception as error:
                messagebox.showerror("复制失败", str(error), parent=self)
