"""Plain-data snapshots for project reports and completed Matplotlib figures."""

import io
import json
import math
from numbers import Integral, Real

from PIL import Image

from stat_table import StatTable


MAX_CHART_BYTES = 64 * 1024**2
MAX_REPORT_BYTES = 64 * 1024**2


def _cell(value):
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        number = float(value)
        if math.isinf(number):
            return str(number)
        return None if math.isnan(number) else number
    return str(value)


def report_block(value, end):
    if not isinstance(value, StatTable):
        return {"text": str(value) + end}
    return {"text": str(value), "end": end, "title": value.title,
            "headers": list(value.headers), "display": [list(row) for row in value.display],
            "values": [[_cell(cell) for cell in row] for row in value.values],
            "number_formats": list(value.number_formats)}


def restore_block(block):
    if set(block) == {"text"} and isinstance(block["text"], str):
        return block["text"], ""
    keys = {"text", "end", "title", "headers", "display", "values", "number_formats"}
    if (set(block) != keys or not isinstance(block["text"], str)
            or not isinstance(block["end"], str)
            or not isinstance(block["values"], list)
            or any(not isinstance(row, list) or any(
                type(cell) not in (str, int, float, bool, type(None))
                or (type(cell) is float and not math.isfinite(cell)) for cell in row
            ) for row in block["values"])):
        raise ValueError("统计结果表结构无效。")
    return StatTable(block["text"], block["title"], block["headers"], block["values"],
                     display=block["display"], number_formats=block["number_formats"]), block["end"]


def figure_png(figure, *, dpi=110., tight=False):
    width, height = figure.get_size_inches()
    dpi = min(dpi, 2300. / max(width, height))
    with io.BytesIO() as stream:
        figure.savefig(stream, format="png", dpi=dpi, **({"bbox_inches": "tight"} if tight else {}))
        if tight:
            stream.seek(0)
            with Image.open(stream) as image:
                if max(image.size) > 2300:
                    image.thumbnail((2300, 2300), Image.Resampling.LANCZOS)
                    with io.BytesIO() as cropped:
                        image.save(cropped, format="PNG")
                        return cropped.getvalue()
        return stream.getvalue()


def png_image(data, *, verify=False):
    with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
        if image.width * image.height > 6_000_000:
            raise ValueError("工程图形超过 600 万像素。")
        if verify:
            image.verify()
            return None
        return image.convert("RGB")


def snapshot_figure(png, figure=None):
    from matplotlib.figure import Figure

    image = png_image(png)
    if figure is None:
        figure = Figure(figsize=(image.width/110, image.height/110), dpi=110)
    figure.set_layout_engine('none')
    ax = figure.add_axes((0, 0, 1, 1))
    ax.imshow(image)
    ax.axis('off')
    return figure


def read_chart(chart):
    """Validate the stored payload for an interactive ECharts result."""
    if not isinstance(chart, dict) or chart.get("kind") not in ("scatter", "time_trend"):
        raise ValueError("无效的交互图形结果。")
    data = chart.get("data")
    if not isinstance(data, dict) or type(data.get("count")) is not int or data["count"] < 0:
        raise ValueError("无效的交互图形结果。")
    if any(key in data and not isinstance(data[key], str) for key in ("source", "source_snapshot")):
        raise ValueError("无效的交互图形来源。")
    if chart["kind"] == "scatter":
        if (not isinstance(data.get("x_label"), str) or not isinstance(data.get("y_label"), str)
                or ("points" not in data and "groups" not in data)):
            raise ValueError("无效的散点图结果。")
        groups = data.get("groups")
        if groups is not None and (not isinstance(groups, list) or any(
                not isinstance(group, dict) or not all(isinstance(group.get(key), str)
                                                       for key in ("label", "points", "rows"))
                for group in groups)):
            raise ValueError("无效的散点图分组。")
        if "points" in data and not isinstance(data["points"], str):
            raise ValueError("无效的散点图结果。")
        for key in ("x_min", "x_max", "y_min", "y_max", "x_ref", "y_ref"):
            if data.get(key) is not None and (type(data[key]) not in (int, float) or not math.isfinite(data[key])):
                raise ValueError("无效的散点图坐标设置。")
        if any(key in data and type(data[key]) is not bool for key in ("grid", "show_legend")):
            raise ValueError("无效的散点图显示设置。")
    else:
        if (not all(isinstance(data.get(key), str) for key in ("data", "source_rows", "title", "xlabel"))
                or not isinstance(data.get("axes"), list) or not all(isinstance(axis, str) for axis in data["axes"])
                or not isinstance(data.get("series"), list)
                or not all(isinstance(series, dict) and isinstance(series.get("name"), str)
                           and type(series.get("axis")) is int and 0 <= series["axis"] < len(data["axes"])
                           for series in data["series"])
                or any(type(data.get(key)) is not bool for key in ("dated", "legend", "grid"))):
            raise ValueError("无效的时间序列图结果。")
    return chart


def write_results(archive, records, *, prefix="results"):
    entries = []
    for i, record in enumerate(records, 1):
        metadata = {key: value for key, value in record.items() if key not in ("png", "chart")}
        if metadata.get("blocks"):
            path = f"{prefix}/report_{i:04d}.json"
            content = json.dumps(metadata["blocks"], ensure_ascii=False,
                                 allow_nan=False, separators=(",", ":")).encode("utf-8")
            if len(content) > MAX_REPORT_BYTES:
                raise ValueError("统计报告超过工程单报告容量限制。")
            archive.writestr(path, content)
            metadata["blocks"] = {"file": path}
        if "png" in record:
            path = f"{prefix}/figure_{i:04d}.png"
            archive.writestr(path, record["png"])
            metadata["image"] = path
        if "chart" in record:
            # Interactive chart payloads are large point arrays. Keep them as
            # their own archive members so the manifest stays inside the 16 MiB
            # metadata limit while preserving the chart exactly.
            path = f"{prefix}/chart_{i:04d}.json"
            content = json.dumps(record["chart"], ensure_ascii=False,
                                 allow_nan=False, separators=(",", ":")).encode("utf-8")
            if len(content) > MAX_CHART_BYTES:
                raise ValueError("交互图形超过工程单图容量限制。")
            archive.writestr(path, content)
            metadata["chart"] = {"file": path}
        entries.append(metadata)
    return entries


def read_snapshot(archive, entry, paths, expected):
    image_path = entry.pop("image")
    if image_path != expected or image_path in paths:
        raise ValueError("无效的工程图形路径。")
    paths.add(image_path)
    entry["png"] = archive.read(image_path)
    png_image(entry["png"], verify=True)


def read_results(archive, entries, paths, sheet_names, *, prefix="results", version=1):
    if not isinstance(entries, list):
        raise ValueError("无效的工程结果列表。")
    for i, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise ValueError("无效的工程结果。")
        blocks = entry.get("blocks")
        if version >= 4 and isinstance(blocks, dict) and set(blocks) == {"file"}:
            path = blocks["file"]
            if (path != f"{prefix}/report_{i:04d}.json" or path in paths
                    or archive.getinfo(path).file_size > MAX_REPORT_BYTES):
                raise ValueError("无效的统计报告归档路径或容量。")
            paths.add(path)
            entry["blocks"] = json.loads(archive.read(path))
        source = entry.get("source")
        if (source is not None and (not isinstance(source, str) or source not in sheet_names)
                or not all(isinstance(entry.get(k), str) for k in ("title", "time", "source_label"))
                or ("saved_name" in entry and not isinstance(entry["saved_name"], str))
                or ("prediction_sheet" in entry
                    and (not isinstance(entry["prediction_sheet"], str)
                         or entry["prediction_sheet"] not in sheet_names))
                or not isinstance(entry.get("blocks"), list)):
            raise ValueError("无效的工程结果来源或内容。")
        for block in entry["blocks"]:
            if not isinstance(block, dict):
                raise ValueError("无效的工程报告内容。")
            restore_block(block)
        columns = entry.get("columns", [])
        parameters = entry.get("parameters", {})
        if (not isinstance(columns, list) or not all(isinstance(col, str) for col in columns)
                or not isinstance(parameters, dict)
                or not all(isinstance(value, str) for value in parameters.values())):
            raise ValueError("无效的分析历史参数。")
        if entry.get("image") is not None:
            read_snapshot(archive, entry, paths, f"results/figure_{i:04d}.png")
        else:
            entry.pop("image", None)
        if "chart" in entry:
            chart = entry["chart"]
            if isinstance(chart, dict) and set(chart) == {"file"}:
                path = chart["file"]
                expected = f"{prefix}/chart_{i:04d}.json"
                if path != expected or path in paths or archive.getinfo(path).file_size > MAX_CHART_BYTES:
                    raise ValueError("无效的交互图形归档路径。")
                paths.add(path)
                try:
                    chart = json.loads(archive.read(path))
                except (UnicodeDecodeError, json.JSONDecodeError) as error:
                    raise ValueError("无效的交互图形归档。") from error
                entry["chart"] = read_chart(chart)
            else:
                # Projects saved before archived charts stored the payload
                # inline; keep reading them unchanged.
                read_chart(chart)
    return entries
