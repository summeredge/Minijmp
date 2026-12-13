"""Plain-data snapshots for project reports and completed Matplotlib figures."""

import io
import json
import math
from numbers import Integral, Real

from PIL import Image

from stat_table import StatTable


MAX_CHART_BYTES = 64 * 1024**2
MAX_REPORT_BYTES = 64 * 1024**2
MAX_RESULT_FIGURE_BYTES = 16 * 1024**2
MULTI_CHART_METHODS = frozenset({
    'pca', 'pca_projection',
    'regression_ols', 'regression_wls', 'regression_logistic',
    'regression_poisson', 'regression_nominal', 'regression_ordinal',
    'regression_pls', 'regression_nonlinear', 'regression_fixed_effects',
    'time_series', 'dated_time_series',
})
_V5_FIGURE_KINDS = frozenset({
    'scree', 'cumulative', 'score', 'loading', 'biplot', 't2', 'q',
    'observed', 'residual', 'sequence', 'coefficients', 'prediction',
    'influence', 'qq',
})
_RESULT_FIGURE_KINDS = _V5_FIGURE_KINDS | frozenset({
    'comparison', 'roc', 'probabilities', 'confusion', 'cv', 'scores', 'loadings', 'vip',
    'series', 'acf', 'pacf', 'ccf', 'trend', 'decomposition',
    'residual_qq', 'forecast', 'smoothing',
})
_MAX_RESULT_FIGURES = 10
_ECHARTS_MARKERS = {
    'circle': 'o', 'rect': 's', 'square': 's', 'diamond': 'D',
    'triangle': '^', 'pin': 'P', 'arrow': '>', 'cross': '+', '+': '+',
    'none': 'none',
}


def matplotlib_marker(marker, *, collection=False):
    """Translate a dialog token to the marker a Matplotlib artist accepts."""
    if marker is None:
        return None
    token = _ECHARTS_MARKERS.get(marker, marker)
    if token in ('none', ''):
        return '' if collection else 'none'
    return token


def matplotlib_line_style(style):
    return {'solid': '-', 'dashed': '--', 'dotted': ':', 'dashdot': '-.'}.get(style, style)


def apply_collection_marker(collection, marker):
    from matplotlib.markers import MarkerStyle

    style = MarkerStyle(marker)
    collection.set_paths([style.get_path().transformed(style.get_transform())])

def validate_chart_style(style):
    if style is None:
        return None
    if not isinstance(style, dict):
        raise ValueError("无效的图形显示设置。")
    allowed = {
        'title': (str, 200), 'xlabel': (str, 200), 'ylabel': (str, 200),
        'color': (str, 32), 'line_style': (str, 16), 'marker': (str, 16),
        'legend': (bool, None), 'grid': (bool, None),
    }
    clean = {}
    _SERIES_AXIS_KEYS = ('x_min', 'x_max', 'y_min', 'y_max')
    for key, value in style.items():
        if key in ('line_width', 'marker_size', 'opacity'):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("无效的图形显示设置。")
            limits = {'line_width': (0.5, 8.0), 'marker_size': (1.0, 30.0), 'opacity': (0.05, 1.0)}[key]
            clean[key] = min(max(float(value), limits[0]), limits[1])
        elif key in ('x_min', 'x_max', 'y_min', 'y_max'):
            if value is None:
                clean[key] = None
            elif type(value) in (int, float) and math.isfinite(value):
                clean[key] = float(value)
            else:
                raise ValueError("无效的图形显示设置。")
        elif key in allowed:
            kind, limit = allowed[key]
            if type(value) is not kind or (limit is not None and len(value) > limit):
                raise ValueError("无效的图形显示设置。")
            clean[key] = value
        elif key == 'series_styles':
            if not isinstance(value, dict) or len(value) > 64:
                raise ValueError("无效的图形显示设置。")
            series_clean = {}
            for series_name, item in value.items():
                validated = validate_chart_style(item)
                if validated is None:
                    continue
                # Axis bounds are Figure-level settings in this contract.
                # Rejecting them here prevents the dialog from implying a
                # per-series range that neither renderer can apply.
                if any(axis_key in validated for axis_key in _SERIES_AXIS_KEYS):
                    raise ValueError("无效的图形显示设置。")
                series_clean[str(series_name)[:100]] = validated
            clean[key] = series_clean
        else:
            raise ValueError("无效的图形显示设置。")
    return clean


def apply_chart_style(figure, style):
    if figure is None or not style:
        return figure
    from matplotlib.collections import PathCollection

    series_styles = style.get('series_styles') or {}
    for axes_index, axes in enumerate(figure.axes):
        if 'xlabel' in style: axes.set_xlabel(style['xlabel'])
        if 'ylabel' in style and axes_index == 0: axes.set_ylabel(style['ylabel'])
        if 'x_min' in style or 'x_max' in style:
            low, high = axes.get_xlim()
            axes.set_xlim(style.get('x_min') if style.get('x_min') is not None else low,
                          style.get('x_max') if style.get('x_max') is not None else high)
        if axes_index == 0 and ('y_min' in style or 'y_max' in style):
            low, high = axes.get_ylim()
            axes.set_ylim(style.get('y_min') if style.get('y_min') is not None else low,
                          style.get('y_max') if style.get('y_max') is not None else high)
        if 'grid' in style: axes.grid(bool(style['grid']))
        for line in axes.get_lines():
            merged = {**style, **series_styles.get(line.get_label(), {})}
            if 'color' in merged: line.set_color(merged['color'])
            if 'line_width' in merged: line.set_linewidth(merged['line_width'])
            if 'line_style' in merged: line.set_linestyle(matplotlib_line_style(merged['line_style']))
            if 'marker' in merged: line.set_marker(matplotlib_marker(merged['marker']))
            if 'marker_size' in merged: line.set_markersize(merged['marker_size'])
            if 'opacity' in merged: line.set_alpha(merged['opacity'])
        for collection in axes.collections:
            merged = {**style, **series_styles.get(getattr(collection, 'get_label', lambda: '')(), {})}
            if 'color' in merged:
                try: collection.set_color(merged['color'])
                except Exception: pass
            # Only scatter-style collections carry marker offsets; replacing
            # paths on box/errorbar patches would corrupt their geometry.
            if 'marker' in merged and isinstance(collection, PathCollection):
                try: apply_collection_marker(collection, matplotlib_marker(merged['marker'], collection=True))
                except Exception: pass
            if 'marker_size' in merged:
                try: collection.set_sizes([merged['marker_size'] ** 2] * len(collection.get_offsets()))
                except Exception: pass
            if 'opacity' in merged: collection.set_alpha(merged['opacity'])
        if 'legend' in style:
            legend = axes.get_legend()
            if legend is not None:
                legend.set_visible(bool(style['legend']))
            elif style['legend'] and axes.get_legend_handles_labels()[0]:
                axes.legend()
    if 'title' in style and figure.axes:
        figure.axes[0].set_title(style['title'])
    return figure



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


def read_chart(chart, *, version=11):
    """Validate the stored payload for an interactive ECharts result."""
    if not isinstance(chart, dict) or chart.get("kind") not in ("scatter", "time_trend", "line_axes", "builder_scatter", "distribution", "comparison"):
        raise ValueError("无效的交互图形结果。")
    data = chart.get("data")
    if not isinstance(data, dict) or type(data.get("count")) is not int or data["count"] < 0:
        raise ValueError("无效的交互图形结果。")
    if any(key in data and not isinstance(data[key], str) for key in ("source", "source_snapshot")):
        raise ValueError("无效的交互图形来源。")
    if "style" in data:
        data["style"] = validate_chart_style(data["style"])
    guided = "line_guides" in data or "guide_means" in data
    if guided and (version < 9 or chart["kind"] not in ("time_trend", "line_axes")):
        raise ValueError("当前工程版本或图形不支持工艺线和移动平均。")
    if chart["kind"] == "comparison":
        from comparison_plots import read_comparison

        if version < 11:
            raise ValueError("当前工程版本不支持可编辑柱条图、计数图或散点矩阵。")
        read_comparison(data)
        return chart
    if chart["kind"] == "distribution":
        from distribution_plots import read_distribution

        if version < 10:
            raise ValueError("当前工程版本不支持可编辑直方图和箱线图。")
        read_distribution(data)
        return chart
    if chart["kind"] == "builder_scatter" or (chart["kind"] == "scatter" and "trendlines" in data):
        from scatter_trends import read_scatter

        if version < 8:
            raise ValueError("当前工程版本不支持可编辑散点图趋势线。")
        read_scatter(chart)
        if chart["kind"] == "builder_scatter":
            return chart
    if chart["kind"] == "line_axes":
        from line_axes import read_line_chart

        if version < 7:
            raise ValueError("当前工程版本不支持可编辑折线图。")
        read_line_chart(data)
    elif chart["kind"] == "scatter":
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
        if 'axis_ids' in data:
            ids = data['axis_ids']
            if (not isinstance(ids, list) or len(ids) != len(data['axes'])
                    or not all(type(i) is int and i > 0 for i in ids) or ids != sorted(set(ids))):
                raise ValueError('无效的时间序列纵轴编号。')
    if guided:
        from line_guides import read_guides

        read_guides(data)
    return chart


def _restore_trend_axes(data, parameters):
    """Legacy charts kept compact indices. Recover IDs only on a complete match."""
    if 'axis_ids' in data or 'line_guides' in data or not parameters.get('assignments'):
        return
    try:
        assigned = json.loads(parameters['assignments'])
    except (ValueError, RecursionError):
        return
    series = data['series']
    names = [s['name'] for s in series]
    if not isinstance(assigned, dict) or set(assigned) != set(names) or len(assigned) != len(names):
        return
    maximum = {'单 Y 轴': 1, '双 Y 轴': 2}.get(parameters.get('mode'), len(names))
    if not all(type(n) is int and 1 <= n <= maximum for n in assigned.values()):
        return
    ids = sorted(set(assigned.values()))
    if (len(ids) == len(data['axes']) and all(ids[s['axis']] == assigned[s['name']] for s in series)
            and ids != list(range(1, len(ids) + 1))):
        data['axis_ids'] = ids


def _check_result_figures(figures, content_key):
    if not isinstance(figures, list) or not 2 <= len(figures) <= _MAX_RESULT_FIGURES:
        raise ValueError("工程附图数量无效。")
    used = set()
    for figure in figures:
        if (not isinstance(figure, dict) or not {"id", "kind", content_key} <= set(figure)
                or not set(figure) <= {"id", "kind", content_key, "style"}
                or type(figure["id"]) is not str or type(figure["kind"]) is not str
                or figure["id"] != figure["kind"] or figure["kind"] not in _RESULT_FIGURE_KINDS
                or figure["id"] in used):
            raise ValueError("工程附图标识无效。")
        if "style" in figure:
            validate_chart_style(figure["style"])
        used.add(figure["id"])


def valid_result_id(value):
    return (type(value) is str and len(value) == 32
            and all(char in '0123456789abcdef' for char in value))


def valid_layout_figure_id(value):
    return valid_result_id(value) or (type(value) is str and value in _RESULT_FIGURE_KINDS)


def needs_v6_figures(figures):
    """The original v5 reader had a smaller whitelist and no figure styles."""
    return len(figures) > 7 or any('style' in figure or figure['kind'] not in _V5_FIGURE_KINDS
                                  for figure in figures)


def report_bytes(blocks, title):
    """Use the archive's exact uncompressed byte budget before committing a result."""
    content = json.dumps(blocks, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(content) > MAX_REPORT_BYTES:
        raise ValueError(f'“{title}”统计报告超过工程单报告容量限制。请缩小数据范围或减少输出后重试。')
    return content


def write_results(archive, records, *, prefix="results", linked_result_ids=None):
    entries = []
    for i, record in enumerate(records, 1):
        metadata = {key: value for key, value in record.items()
                    if key not in ("png", "chart", "figures", "_live_figure_id", "_source_frame", "_plot_revision")}
        if linked_result_ids is not None and metadata.get('result_id') not in linked_result_ids:
            metadata.pop('result_id', None)
            metadata.pop('live_snapshot_id', None)
        if metadata.get("blocks"):
            path = f"{prefix}/report_{i:04d}.json"
            content = report_bytes(metadata["blocks"], metadata.get("title", "统计结果"))
            archive.writestr(path, content)
            metadata["blocks"] = {"file": path}
        if "png" in record:
            path = f"{prefix}/figure_{i:04d}.png"
            archive.writestr(path, record["png"])
            metadata["image"] = path
        if isinstance(record.get("chart_style"), dict):
            validate_chart_style(record["chart_style"])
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
        if "figures" in record:
            figures = record["figures"]
            _check_result_figures(figures, "png")
            metadata["figures"] = []
            for slot, figure in enumerate(figures, 1):
                payload = figure["png"]
                if not isinstance(payload, bytes) or len(payload) > MAX_RESULT_FIGURE_BYTES:
                    raise ValueError("工程附图超过单图容量限制。")
                png_image(payload, verify=True)
                path = f"{prefix}/figure_{i:04d}_{slot:02d}.png"
                archive.writestr(path, payload)
                saved = dict(id=figure["id"], kind=figure["kind"], image=path)
                if "style" in figure:
                    saved["style"] = validate_chart_style(figure["style"])
                metadata["figures"].append(saved)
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
    result_ids = set()
    for i, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise ValueError("无效的工程结果。")
        if 'result_id' in entry:
            identity = entry['result_id']
            if version < 6 or not valid_result_id(identity) or identity in result_ids:
                raise ValueError('无效或重复的工程结果标识。')
            result_ids.add(identity)
        if 'live_snapshot_id' in entry and ('result_id' not in entry or not valid_result_id(entry['live_snapshot_id'])):
            raise ValueError('无效的当前图形标识。')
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
        if "chart_style" in entry:
            entry["chart_style"] = validate_chart_style(entry["chart_style"])
        if "figures" in entry:
            if version < 5:
                raise ValueError("当前工程版本不支持附图。")
            figures = entry["figures"]
            _check_result_figures(figures, "image")
            for slot, figure in enumerate(figures, 1):
                path = f"{prefix}/figure_{i:04d}_{slot:02d}.png"
                if figure["image"] != path or path in paths or archive.getinfo(path).file_size > MAX_RESULT_FIGURE_BYTES:
                    raise ValueError("无效的工程附图路径或容量。")
                read_snapshot(archive, figure, paths, path)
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
                entry["chart"] = read_chart(chart, version=version)
            else:
                # Projects saved before archived charts stored the payload
                # inline; keep reading them unchanged.
                read_chart(chart, version=version)
            if chart['kind'] == 'time_trend':
                _restore_trend_axes(chart['data'], parameters)
    return entries
