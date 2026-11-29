"""Graph layout geometry, project archive and real Tk/Windows clipboard workflow."""

from io import BytesIO
import json
import os
import time
from unittest.mock import Mock
import zipfile

import pandas as pd
from PIL import Image, ImageGrab
import pytest

from graph_layout import (copy_page, export_page, geometry, move_graph, new_layout, recommended_grid,
                          render_page, resize_grid)
from worksheets import read_project_file, write_project_file
from test_csv_import import csv_app
from test_menu_localization import pulldown


def graph(color="red"):
    with BytesIO() as stream:
        Image.new("RGB", (90, 45), color).save(stream, format="PNG")
        return dict(name=color, source="旧工作表", analysis="测试图形", png=stream.getvalue())


def test_grid_render_and_export(tmp_path):
    red, blue = graph(), graph("blue")
    layout = dict(new_layout(), cells={0: red, 3: blue})
    move_graph(layout["cells"], 0, 3)
    assert layout["cells"] == {0: blue, 3: red}
    with pytest.raises(ValueError, match="无法保留"):
        resize_grid(layout, 1, 4)
    assert resize_grid(layout, 2, 3)["cells"] == {0: blue, 4: red}
    assert recommended_grid(3, 297, 210) == (2, 2)
    assert recommended_grid(6, 210, 297) == (3, 2)
    assert len(geometry(layout)) == 4

    for dpi in (50, 300):
        image, boxes = render_page(layout, dpi)
        left, top, right, bottom = boxes[0]
        assert image.getpixel((left, top)) == (255, 255, 255)
        assert image.getpixel(((left + right) // 2, (top + bottom) // 2)) == (0, 0, 255)
        from PIL import ImageChops
        bounds = ImageChops.difference(image.crop(boxes[0]), Image.new(
            "RGB", (right - left, bottom - top), "white")).getbbox()
        assert bounds[2] - bounds[0] == pytest.approx((bounds[3] - bounds[1]) * 2, abs=1)

    png, pdf = tmp_path / "layout.png", tmp_path / "layout.pdf"
    export_page(layout, 150, png)
    export_page(layout, 150, pdf)
    with Image.open(png) as image:
        assert image.size == (1754, 1240)
        assert image.info["dpi"] == pytest.approx((150, 150), abs=.013)
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert b"/MediaBox [ 0 0 841.92 595.2 ]" in pdf.read_bytes()


def test_project_versions_and_layout_budget(tmp_path, monkeypatch):
    from pandastable_local import import_limits

    path = tmp_path / "worksheets.dexpl"
    frame = pd.DataFrame({"data": [1, 2]})
    data = {"留存工作表": {"table": frame}, "meta": {"active": "留存工作表"}}
    for version in (1, 2, 3):
        if version == 2:
            frame = pd.DataFrame({"data": [1, "坏值"]})
            data["留存工作表"]["table"] = frame
        if version == 3:
            red = graph()
            data["meta"]["layouts"] = [
                dict(new_layout(), name="一", cells={0: red, 2: red}),
                dict(new_layout(), name="二", cells={1: graph("blue")}),
            ]
        write_project_file(path, data)
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["version"] == version
            if version == 3:
                assert sum(name.endswith(".png") for name in archive.namelist()) == 2
                total = sum(member.file_size for member in archive.infolist())
        loaded = read_project_file(path)
        pd.testing.assert_frame_equal(loaded["留存工作表"]["table"], frame)
        assert loaded["meta"].get("layouts") == data["meta"].get("layouts")

    original = path.read_bytes()
    monkeypatch.setattr(import_limits, "MAX_EXPANDED_BYTES", total - 1)
    with pytest.raises(ValueError, match="资源上限"):
        write_project_file(path, data)
    assert path.read_bytes() == original


@pytest.mark.skipif(os.name != "nt", reason="Windows Tk 验收")
def test_windows_layout_workflow(csv_app, tk_root, tmp_path, monkeypatch):
    from capability_dialog import CapabilityDialog
    from fit_dialog import LinearFitDialog
    from graph_layout_editor import PageSettings, filedialog, messagebox, simpledialog
    from test_capability_dialog import finish
    import numpy as np

    app, error = csv_app
    # The shared fixture hides the Tk root. The layout editor is a transient window.
    tk_root.deiconify()
    x = np.arange(1., 81.)
    frame = pd.DataFrame({"x": x, "y": 2 * x + np.sin(x)})
    first = app.addSheet("回归数据", frame)
    fit = LinearFitDialog(first, df=frame, app=app, title="线性拟合")
    fit.xvar.set("x")
    fit.yvar.set("y")
    fit.run_analysis()
    tk_root.update()

    frame = pd.DataFrame({"测量": np.random.default_rng(239).lognormal(1, .25, 80)})
    second = app.addSheet("能力数据", frame)
    capability = CapabilityDialog(second, frame, app, mode="正态 Sixpack")
    capability.error = Mock()
    capability.fields["measurement"].set("测量")
    capability.fields["lsl"].set("1")
    capability.fields["usl"].set("6")
    capability.fit()
    finish(tk_root, capability)
    capability.plot()
    capability.close()
    tk_root.update()
    assert len(first.pf.fig.axes) == 1 and len(second.pf.fig.axes) == 6
    figures = [table.pf.fig for table in (first, second)]
    state = [(tuple(fig.get_size_inches()), fig.dpi, tuple(ax.get_xlim() for ax in fig.axes))
             for fig in figures]
    app.addPlot(table=second)
    app.addPlot(table=second)
    saved_labels = set(app.plots)
    assert len(saved_labels) == 2

    menu = pulldown(app, "图形 → 图形管理")
    command = next(i for i in range(menu.index("end") + 1) if menu.entrycget(i, "label").strip() == "多图布局")
    menu.invoke(command)
    editor = app.graph_layout_editor
    editor.update()
    tree = editor.source_list
    groups = {tree.item(group, "text"): group for group in tree.get_children()}
    assert set(groups) == {"回归数据", "能力数据"}
    tree.selection_set(groups["能力数据"])
    editor.add_selected()
    assert not editor.layout["cells"]
    ids = {name: tree.get_children(group)[-1] for name, group in groups.items()}
    editor.source_list.selection_set([ids["回归数据"], ids["能力数据"]])
    editor.add_selected()
    editor.update()
    assert set(editor.layout["cells"]) == {0, 1}
    assert {g["source"] for g in editor.layout["cells"].values()} == {"回归数据", "能力数据"}
    assert {g["analysis"] for g in editor.layout["cells"].values() if g["source"] == "回归数据"} == {"线性拟合"}
    assert [(tuple(fig.get_size_inches()), fig.dpi, tuple(ax.get_xlim() for ax in fig.axes))
            for fig in figures] == state

    def point(cell):
        left, top, right, bottom = editor.preview_boxes[cell]
        return {"x": (left + right) // 2, "y": (top + bottom) // 2}

    def drag(source, target):
        editor.canvas.event_generate("<ButtonPress-1>", **point(source))
        editor.canvas.event_generate("<ButtonRelease-1>", **point(target))
        editor.update()

    first_graph = editor.layout["cells"][0]
    drag(0, 1)
    assert editor.layout["cells"][1] is first_graph
    drag(1, 3)
    assert editor.layout["cells"][3] is first_graph
    warning = []
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: warning.append(a))
    editor.grid_choice.set("1×2")
    editor.grid_choice.event_generate("<<ComboboxSelected>>")
    assert warning and editor.layout["cells"][3] is first_graph
    drag(3, 2)
    editor.remove_selected()
    editor.source_list.selection_set(ids["回归数据"])
    editor.add_selected()
    editor.add_selected()
    editor.add_selected()
    assert editor.layout["cells"][2] is editor.layout["cells"][3]

    def fill(dialog, parent):
        focus = original_body(dialog, parent)
        dialog.values["title"].set("跨表统计图")
        dialog.values["gap_x"].set("7")
        dialog.numbered.set(True)
        dialog.after(50, dialog.ok)
        return focus

    original_body = PageSettings.body
    monkeypatch.setattr(PageSettings, "body", fill)
    editor.page_settings()
    assert editor.layout["title"] == "跨表统计图" and editor.layout["numbered"]
    names = iter(["对照页", "取样页", "恢复后重命名"])
    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: next(names))
    monkeypatch.setattr(simpledialog, "askinteger", lambda *a, **k: 150)
    assert editor.save()
    editor.update()
    editor.canvas.event_generate("<ButtonPress-1>", **point(0))
    editor.canvas.event_generate("<ButtonRelease-1>", **point(0))
    editor.update()
    assert len(editor.canvas.find_withtag("cell-border")) == 4
    assert editor.preview_status.cget("text") == "A4 横向 · 2×2 · 4 张图形"
    ImageGrab.grab(window=editor.winfo_id()).save(tmp_path / "editor.png")
    min_width, min_height = editor.minsize()
    editor.geometry(f"{min_width}x{min_height}")
    editor.update()
    assert editor.grid_choice.winfo_ismapped() and editor.saved_choice.winfo_ismapped()
    assert editor.preview.width() > 0 and len(editor.canvas.find_withtag("cell-border")) == 4
    for suffix in ("png", "pdf"):
        path = tmp_path / f"page.{suffix}"
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(path))
        editor.export()
        assert path.stat().st_size > 1000
    editor.new()
    editor.source_list.selection_set(ids["能力数据"])
    editor.add_selected()
    assert editor.save() and editor.close()
    path = tmp_path / "project.dexpl"
    assert app._save_project(path)
    assert app.load_file(path)
    assert list(layout["name"] for layout in app.graph_layouts) == ["对照页", "取样页"]
    assert saved_labels <= set(app.plots)
    app.toggle_result_navigation()
    nav = app.result_navigation
    item = next(item for item, (record, kind) in nav.by_item.items()
                if kind == "layout" and record["name"] == "对照页")
    nav.tree.selection_set(item)
    editor = nav.open_selected()
    editor.update()
    assert len(editor.layout["cells"]) == 4
    tree = editor.source_list
    assert saved_labels <= {tree.item(item, "text")
                            for group in tree.get_children() for item in tree.get_children(group)}
    assert all(figure is None for _, figure in editor.sources)
    editor.rename()
    assert editor.save() and editor.close()

    for record in app.project_results[:1]:
        app.delete_result(record)
    app.updatePlotsMenu()
    app.nb.select(app.sheetframes["能力数据"])
    tk_root.update()
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    assert app.deleteSheet()
    editor = app.open_graph_layout(app.graph_layouts[0])
    editor.update()
    assert len(editor.source_list.get_children()) == 0
    assert len(editor.layout["cells"]) == 4 and editor.preview.width() > 100
    drag(0, 1)
    assert editor.save()
    path = tmp_path / "independent.png"
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(path))
    editor.export()
    assert path.stat().st_size > 1000
    editor.saved_choice.current(1)
    editor.delete_saved()
    assert [layout["name"] for layout in app.graph_layouts] == ["恢复后重命名"]
    assert editor.close()
    assert app.save_file() and app.load_file(app.filename)
    assert len(app.graph_layouts[0]["cells"]) == 4
    error.assert_not_called()
    tk_root.withdraw()


@pytest.mark.skipif(os.name != "nt", reason="Windows 图像剪贴板验收")
def test_windows_layout_clipboard(tk_root):
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.OpenClipboard.argtypes = (wintypes.HWND,)
    hwnd = tk_root.winfo_id()
    if not user.OpenClipboard(hwnd):
        error = ctypes.get_last_error()
        if error == 5:
            pytest.skip("当前 Windows 会话拒绝打开剪贴板（WinError 5）")
        raise ctypes.WinError(error)
    user.CloseClipboard()
    layout = dict(new_layout(), cells={0: graph()})
    copy_page(layout, 150, hwnd)
    deadline = time.monotonic() + 2
    while True:
        try:
            clipboard = ImageGrab.grabclipboard()
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.05)
    page, _ = render_page(layout, 150)
    assert clipboard.size == page.size and clipboard.convert("RGB").tobytes() == page.tobytes()


@pytest.mark.skipif(os.name != "nt", reason="Windows Tk 图形右键菜单验收")
def test_windows_graph_layout_context_menu(csv_app, tk_root, tmp_path, monkeypatch):
    import tkinter as tk
    import numpy as np

    from basic_plot_dialog import BasicPlotDialog
    from capability_dialog import CapabilityDialog
    from graph_layout_editor import messagebox, simpledialog
    from project_results import figure_png
    from test_capability_dialog import finish

    app, error = csv_app
    tk_root.deiconify()
    historical = dict(source=None, source_label="历史工作表", title="历史分析",
                      time="", blocks=[], png=graph("blue")["png"])
    app.project_results.append(historical)
    path = tmp_path / "history.dexpl"
    assert app._save_project(path) and app.load_file(path)

    def menu_for(viewer, *, drag=False, locked=False):
        widget = viewer.canvas.get_tk_widget()
        viewer.main.lift()
        tk_root.update()
        menu, = [child for child in widget.winfo_children() if isinstance(child, tk.Menu)]
        x_root, y_root = widget.winfo_rootx(), widget.winfo_rooty()
        with monkeypatch.context() as patch:
            # Windows posts native popup menus in a blocking loop.
            popup = Mock()
            patch.setattr(menu, "tk_popup", popup)
            widget.event_generate("<Button-3>", x=8, y=8, rootx=x_root + 8, rooty=y_root + 8)
            x = 32 if drag else 8
            widget.event_generate("<ButtonRelease-3>", x=x, y=8, rootx=x_root + x, rooty=y_root + 8)
            tk_root.update()
        assert popup.call_count == (0 if drag or locked else 1)
        if not (drag or locked):
            assert menu.entrycget(0, "label") == "多图布局"
            menu.unpost()
            menu.invoke(0)
            tk_root.update()

    data = pd.DataFrame({"测量": np.random.default_rng(239).lognormal(1, .25, 80)})
    stats = app.addSheet("过程能力来源", data)
    capability = CapabilityDialog(stats, data, app, mode="正态 Sixpack")
    capability.error = Mock()
    capability.fields["measurement"].set("测量")
    capability.fields["lsl"].set("1")
    capability.fields["usl"].set("6")
    capability.fit()
    finish(tk_root, capability)
    capability.plot()
    capability.close()
    tk_root.update()

    viewer = stats.pf
    assert len(viewer.fig.axes) == 6
    before = (tuple(viewer.fig.get_size_inches()), viewer.fig.dpi,
              [ax.get_position().bounds for ax in viewer.fig.axes])
    viewer.navigation.zoom()
    menu_for(viewer, locked=True)
    viewer.navigation.zoom()
    menu_for(viewer, drag=True)
    assert not getattr(app, "graph_layout_editor", None)
    from copy import deepcopy
    expected = figure_png(deepcopy(viewer.fig), dpi=300, tight=True)
    menu_for(viewer)
    editor = app.graph_layout_editor
    cells = editor.layout["cells"]
    assert list(cells) == [0]
    assert cells[0]["source"] == "过程能力来源"
    assert cells[0]["png"] == expected
    assert before == (tuple(viewer.fig.get_size_inches()), viewer.fig.dpi,
                      [ax.get_position().bounds for ax in viewer.fig.axes])
    assert editor.grab_current() is None

    table = app.addSheet("普通绘图来源", data)
    dialog = BasicPlotDialog(table, app=app, df=data, kind="bar")
    monkeypatch.setattr(dialog.variables, "getSelectedItem", lambda: ["测量"])
    dialog.run_analysis()
    tk_root.update()
    menu_for(table.pf)
    assert app.graph_layout_editor is editor
    assert cells[0]["png"] == expected and cells[1]["source"] == "普通绘图来源"

    app.toggle_result_navigation()
    nav = app.result_navigation
    item = next(item for item, (record, _) in nav.by_item.items()
                if record.get("title") == "历史分析")
    nav.tree.selection_set(item)
    snapshot = nav.open_selected()
    menu_for(snapshot)
    menu_for(snapshot)
    assert cells[2]["png"] == cells[3]["png"] == historical["png"]
    assert cells[2]["source"] == "历史工作表" and cells[2]["analysis"] == "历史分析"
    warning = Mock()
    monkeypatch.setattr(messagebox, "showwarning", warning)
    full = cells.copy()
    menu_for(snapshot)
    warning.assert_called_once()
    assert warning.call_args.args[0] == "网格空间不足"
    assert cells == full

    menu = pulldown(app, "图形 → 图形管理")
    command = next(i for i in range(menu.index("end") + 1)
                   if menu.entrycget(i, "label").strip() == "多图布局")
    menu.invoke(command)
    assert app.graph_layout_editor is editor
    monkeypatch.setattr(simpledialog, "askstring", lambda *args, **kwargs: "右键布局")
    assert editor.save()
    assert app.graph_layouts[0]["cells"] == full
    assert editor.close()
    snapshot.close()
    error.assert_not_called()
    tk_root.withdraw()
