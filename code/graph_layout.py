"""Page geometry, static graph composition and project storage for graph layouts."""

from io import BytesIO
from math import isfinite, isqrt
from pathlib import Path
import os

from PIL import Image, ImageColor, ImageDraw, ImageFont

from worksheet_core import import_limits
from worksheet_core.table_export import atomic_output
from project_results import png_image, read_snapshot, valid_layout_figure_id, valid_result_id, write_results


PAGE_SIZES = {"A4 横向": (297, 210), "A4 纵向": (210, 297), "16:9": (254, 142.875)}
GRID_SIZES = ((1, 2), (2, 1), (2, 2), (2, 3), (3, 2), (3, 3))


def new_layout():
    return dict(name="", title="", width=297, height=210, margin=10, gap_x=5, gap_y=5,
                background="#ffffff", numbered=False, rows=2, columns=2, cells={})


def recommended_grid(count, width, height):
    long = isqrt(max(0, count - 1)) + 1
    short = max(1, -(-count // long))
    return (short, long) if width >= height else (long, short)


def geometry(layout):
    """Return the regular grid in millimetres from the top-left of the page."""
    rows, columns = layout["rows"], layout["columns"]
    if (type(rows) is not int or type(columns) is not int or min(rows, columns) < 1
            or rows * columns > import_limits.MAX_MEMBERS):
        raise ValueError(f"网格须包含 1 至 {import_limits.MAX_MEMBERS} 个单元格。")
    width, height, margin, gap_x, gap_y = (
        layout[key] for key in ("width", "height", "margin", "gap_x", "gap_y"))
    if (any(type(value) not in (int, float) or not isfinite(value) or value < 0
            for value in (width, height, margin, gap_x, gap_y))
            or any(not isinstance(layout[key], str) for key in ("name", "title", "background"))
            or type(layout["numbered"]) is not bool):
        raise ValueError("页面设置无效。")
    ImageColor.getcolor(layout["background"], "RGB")
    top = margin + (9 if layout["title"] else 0)
    cell_width = (width - 2 * margin - (columns - 1) * gap_x) / columns
    cell_height = (height - top - margin - (rows - 1) * gap_y) / rows
    if cell_width <= 0 or cell_height <= (5 if layout["numbered"] else 0):
        raise ValueError("页面空间不足，请调整尺寸、边距、间距或网格。")
    return [(x, y, x + cell_width, y + cell_height)
            for row in range(rows) for col in range(columns)
            for x, y in [(margin + col * (cell_width + gap_x), top + row * (cell_height + gap_y))]]


def resize_grid(layout, rows, columns):
    old_columns = layout["columns"]
    cells = {}
    for index, graph in layout["cells"].items():
        row, col = divmod(index, old_columns)
        if row >= rows or col >= columns:
            raise ValueError("新网格无法保留现有位置。请先移动或移除超出范围的图形。")
        cells[row * columns + col] = graph
    updated = dict(layout, rows=rows, columns=columns, cells=cells)
    geometry(updated)
    return updated


def move_graph(cells, source, destination):
    if source == destination or source not in cells:
        return
    graph = cells.pop(source)
    if destination in cells:
        cells[source] = cells[destination]
    cells[destination] = graph


def _letter(index):
    label = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        label = chr(97 + remainder) + label
        index -= 1
    return f"({label})"


def _font(size):
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for path in (windows / "msyh.ttc", windows / "simsun.ttc"):
        if path.is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def render_page(layout, dpi):
    """Render a page and return the matching pixel rectangles for hit testing."""
    boxes = geometry(layout)
    if type(dpi) not in (int, float) or not isfinite(dpi) or dpi <= 0:
        raise ValueError("DPI 必须为正数。")
    scale = dpi / 25.4
    dimensions = [layout[key] * scale for key in ("width", "height")]
    max_pixels = import_limits.MAX_MEMORY_BYTES // 4
    if (any(not isfinite(value) or value < .5 or value > max_pixels for value in dimensions)
            or round(dimensions[0]) * round(dimensions[1]) > max_pixels):
        raise ValueError("页面像素尺寸超出范围，请调整页面尺寸或 DPI。")
    size = tuple(round(value) for value in dimensions)
    boxes = [tuple(round(value * scale) for value in box) for box in boxes]
    image = Image.new("RGB", size, layout["background"])
    draw = ImageDraw.Draw(image)
    text_color = "white" if sum(ImageColor.getcolor(layout["background"], "RGB")) < 350 else "black"
    if layout["title"]:
        title = " ".join(layout["title"].split())
        font = _font(max(1, round(4.8 * scale)))
        available = round((layout["width"] - 2 * layout["margin"]) * scale)
        if title and draw.textlength(title, font=font) > available:
            left, right = 0, len(title)
            while left < right:
                mid = (left + right + 1) // 2
                if draw.textlength(title[:mid] + "…", font=font) <= available:
                    left = mid
                else:
                    right = mid - 1
            title = title[:left] + "…"
        draw.text((size[0] / 2, round((layout["margin"] + 4) * scale)), title,
                  fill=text_color, font=font, anchor="mm")
    for number, (index, graph) in enumerate(sorted(layout["cells"].items())):
        x, y, right, bottom = boxes[index]
        if layout["numbered"]:
            draw.text((x, y), _letter(number), fill=text_color,
                      font=_font(max(1, round(3.5 * scale))), anchor="lt")
            y += round(5 * scale)
        if right <= x or bottom <= y:
            continue
        source = png_image(graph["png"])
        ratio = min((right - x) / source.width, (bottom - y) / source.height)
        # Pixel replication preserves the limited detail in a low-resolution snapshot.
        source = source.resize((max(1, round(source.width * ratio)),
                                max(1, round(source.height * ratio))),
                               Image.Resampling.LANCZOS if ratio < 1 else Image.Resampling.NEAREST)
        image.paste(source, (x + (right - x - source.width) // 2,
                             y + (bottom - y - source.height) // 2))
    return image, boxes


def export_page(layout, dpi, filename):
    page, _ = render_page(layout, dpi)
    kind = Path(filename).suffix.lower()
    with atomic_output(filename) as temporary:
        if kind == ".pdf":
            page.save(temporary, format="PDF", resolution=dpi, quality=95, subsampling=0)
        elif kind == ".png":
            page.save(temporary, format="PNG", dpi=(dpi, dpi))
        else:
            raise ValueError("请选择 PNG 或 PDF 文件。")


def page_dib(layout, dpi):
    with BytesIO() as stream:
        render_page(layout, dpi)[0].save(stream, format="BMP", dpi=(dpi, dpi))
        return stream.getvalue()[14:]


def copy_page(layout, dpi, hwnd):
    copy_dib(page_dib(layout, dpi), hwnd)


def copy_dib(dib, hwnd):
    """Transfer a DIB to the Windows clipboard; Windows owns the handle on success."""
    import ctypes
    from ctypes import wintypes

    if os.name != "nt":
        raise ValueError("图形剪贴板仅在 Windows 上可用。")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
    kernel.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = (wintypes.HGLOBAL,)
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalFree.restype = wintypes.HGLOBAL
    user.OpenClipboard.argtypes = (wintypes.HWND,)
    user.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
    user.SetClipboardData.restype = wintypes.HANDLE
    handle = kernel.GlobalAlloc(0x0002, len(dib))
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        address = kernel.GlobalLock(handle)
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(address, dib, len(dib))
        finally:
            kernel.GlobalUnlock(handle)
        if not user.OpenClipboard(hwnd):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not user.EmptyClipboard() or not user.SetClipboardData(8, handle):
                raise ctypes.WinError(ctypes.get_last_error())
            handle = None
        finally:
            user.CloseClipboard()
    finally:
        if handle:
            kernel.GlobalFree(handle)


def _check_layout(layout, names):
    if set(layout) != set(new_layout()):
        raise ValueError("工程多图布局字段无效。")
    boxes = geometry(layout)
    name = layout["name"]
    if not name.strip() or name in names:
        raise ValueError("多图布局名称为空或重复。")
    names.add(name)
    for index, graph in layout["cells"].items():
        fields = {"name", "source", "analysis", "png"}
        if (type(index) is not int or not 0 <= index < len(boxes)
                or set(graph) not in (fields, fields | {"result_id", "figure_id"})
                or not all(isinstance(graph[key], str) for key in ("name", "source", "analysis"))
                or not isinstance(graph["png"], bytes)
                or ("result_id" in graph and (not valid_result_id(graph["result_id"])
                                             or not valid_layout_figure_id(graph["figure_id"])))):
            raise ValueError("工程布局图形信息无效。")


def write_layouts(archive, layouts):
    entries, names = [], set()
    for index, layout in enumerate(layouts, 1):
        _check_layout(layout, names)
        graphs, references, placements = [], {}, []
        for position, graph in sorted(layout["cells"].items()):
            key = tuple(graph.get(field) for field in ("name", "source", "analysis", "png", "result_id", "figure_id"))
            if key not in references:
                references[key] = len(graphs)
                png_image(graph["png"], verify=True)
                graphs.append(graph)
            placements.append([position, references[key]])
        entries.append(dict(layout, cells=placements,
                            graphs=write_results(archive, graphs, prefix=f"layouts/{index}")))
    return entries


def read_layouts(archive, entries, paths, *, result_ids=()):
    if not isinstance(entries, list):
        raise ValueError("工程多图布局列表无效。")
    layouts, names = [], set()
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("graphs"), list) or not isinstance(entry.get("cells"), list):
            raise ValueError("工程多图布局无效。")
        graphs = entry.pop("graphs")
        for number, graph in enumerate(graphs, 1):
            if not isinstance(graph, dict) or "image" not in graph or "png" in graph:
                raise ValueError("工程布局图形无效。")
            if "result_id" in graph and (not valid_result_id(graph["result_id"]) or graph["result_id"] not in result_ids):
                raise ValueError("工程布局图形的来源无效。")
            read_snapshot(archive, graph, paths, f"layouts/{index}/figure_{number:04d}.png")
        cells, used = {}, set()
        for pair in entry["cells"]:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(value) is not int for value in pair)
                    or pair[0] in cells or not 0 <= pair[1] < len(graphs)):
                raise ValueError("工程布局单元格无效。")
            cells[pair[0]] = graphs[pair[1]]
            used.add(pair[1])
        if len(used) != len(graphs):
            raise ValueError("工程布局含未使用的图形。")
        layout = dict(entry, cells=cells)
        _check_layout(layout, names)
        layouts.append(layout)
    return layouts
