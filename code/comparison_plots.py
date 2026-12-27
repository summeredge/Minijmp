"""Freeze bar heights or matrix samples. No worksheet access during a redraw."""
from base64 import b64decode
from datetime import date, time, timedelta
import math

import numpy as np
import pandas as pd

from distribution_plots import _pack, _validate_builder

COUNTS = ('count_grouped', 'count_wide')
MATRICES = ('scatter_matrix', 'builder_scatter_matrix')
MENU = ('bar', 'scatter_matrix', *COUNTS)
BUILDERS = ('builder_bar', 'builder_barh', 'builder_scatter_matrix')
BAR_FIELDS = [
    dict(id='order', label='排序', type='select', default='original',
         choices=['original', 'category_asc', 'category_desc', 'value_asc', 'value_desc']),
    dict(id='stacked', label='堆叠', type='boolean', default=False),
    dict(id='show_value', label='数值标签', type='boolean', default=False),
    dict(id='show_percent', label='百分比标签', type='boolean', default=False),
]
MATRIX_FIELDS = [dict(id='show_r', label='Pearson r', type='boolean', default=False),
                 dict(id='show_n', label='有效样本数', type='boolean', default=False)]


def _fields(method):
    if method in MENU:
        from web_basic_plots import ANALYSES
        return ANALYSES[method]['parameters']
    if method in BUILDERS:
        return MATRIX_FIELDS if method in MATRICES else BAR_FIELDS
    raise ValueError('未知的比较图。')


def _validate(method, options):
    fields = _fields(method)
    if not isinstance(options, dict) or set(options) != {p['id'] for p in fields}:
        raise ValueError('图形选项不完整。')
    for p in fields:
        v = options[p['id']]
        if v is None and p['default'] is None:
            continue
        if ((p['type'] == 'boolean' and type(v) is not bool)
                or (p['type'] == 'select' and v not in p['choices'])
                or (p['type'] == 'text' and not isinstance(v, str))
                or (p['type'] == 'number' and (type(v) not in (int, float) or not math.isfinite(v)))):
            raise ValueError(f"无效的{p['label']}。")


def _sort_key(v):
    if pd.isna(v):
        return 3, ''
    if pd.api.types.is_bool(v):
        return 1, int(v)
    if pd.api.types.is_number(v) and not isinstance(v, complex):
        return 0, v
    return 2, str(v).casefold()


def _keys(columns, *, count=False):
    """Keep typed identity before assigning display names and sort ranks."""
    from scatter_trends import scatter_groups

    codes, labels = scatter_groups(columns)
    first = np.flatnonzero(~pd.Series(codes).duplicated())
    keys = list(zip(*(col.iloc[first] for col in columns)))
    order = sorted(range(len(labels)), key=lambda i: tuple(map(_sort_key, keys[i])))
    ranks = np.argsort(order)
    if count and pd.api.types.is_numeric_dtype(columns[0]):
        # Preserve Seaborn's original numeric category order.
        return ranks[codes], [labels[i] for i in order], np.arange(len(order))
    return codes, labels, ranks


def temporal_role(column):
    """A temporal column is a valid category, never a measured bar or matrix value."""
    dtype = column.dtype
    if dtype.kind in 'Mm' or isinstance(dtype, pd.PeriodDtype):
        return True
    if isinstance(dtype, pd.CategoricalDtype):
        return temporal_role(pd.Series(column.cat.categories))
    if dtype.kind != 'O' or isinstance(dtype, pd.StringDtype):
        return False
    types = (date, time, timedelta, np.datetime64, np.timedelta64, pd.Period)
    return any(isinstance(v, types) and not pd.isna(v) for v in column)


def check_measurements(columns):
    for column in columns:
        if temporal_role(column):
            raise ValueError(f'“{column.name}”为日期时间或时间差，不能直接作为数值。请先转换为经过时间（如秒）。')


def _count_data(method, selected):
    from utilities import filter_voids, stack_df_num_cols

    if method == 'count_wide':
        check_measurements(selected)
        names = [str(s.name) for s in selected]
        table = stack_df_num_cols(pd.concat(selected, axis=1).set_axis(names, axis=1), names)
        value, group = 'Values', 'Labels'
    else:
        value, group = '值', '组' if len(selected) > 1 else None
        columns = [value, group] if group else [value]
        # filter_voids handles blank strings; Seaborn and the old frequency
        # table also excluded actual missing categories (e.g. object None).
        table = pd.DataFrame(dict(zip(columns, filter_voids([s.tolist() for s in selected])))).dropna()
    if table.empty:
        raise ValueError('没有可统计的有效分类。')
    rows, categories, ranks = _keys([table[value]], count=True)
    groups, names = (_keys([table[group]], count=True)[:2] if group else
                     (np.zeros(len(rows), dtype=int), ['频数']))
    if len(names) * len(categories) > 100000:
        raise ValueError('分类组合过多，请先筛选或合并类别。')
    counts = np.zeros((len(categories), len(names)), dtype=float)
    np.add.at(counts, (rows, groups), 1)
    return dict(categories=categories, names=names, value=value, group=group, xlabel=str(selected[0].name),
                rank=_pack(ranks, '<u4'), values=_pack(counts), count=len(table))


def _numbers(frame, ys, builder):
    selected = frame.iloc[:, ys]
    check_measurements(s for _, s in selected.items())
    # A lone NaT in an otherwise numeric object column is just a missing
    # observation. Never send temporal storage or its iNaT sentinel to a fit.
    selected = selected.mask(selected.isna(), np.nan)
    values = selected.apply(pd.to_numeric, errors='coerce' if builder else 'raise')
    values = values.astype(float).replace([np.inf, -np.inf], np.nan)
    keep = np.ones(len(values), dtype=bool) if builder else values.notna().all(axis=1).to_numpy()
    values = values.iloc[keep]
    if values.empty or values.notna().sum().eq(0).any():
        raise ValueError('没有可绘制的有效数值，请检查每列及完整行。')
    return values, keep


def _bars(frame, ys, label, group, *, builder):
    values, keep = _numbers(frame, ys, builder)
    if group:
        ids, categories, ranks = _keys([frame.iloc[:, i] for i in group])
        values = values.groupby(ids, sort=False).mean()
    else:
        keys = pd.Series(values.index.to_list()) if label is None else frame.iloc[keep, label]
        ids, names, rank = _keys([keys])
        categories = [names[i] for i in ids]
        ranks = rank[ids]
    # Pandas labels the categorical axis from the index name.
    label_ids = group or ([] if label is None else [label])
    axis_name = ','.join(str(frame.columns[i]) for i in label_ids) if builder else ''
    return dict(categories=categories, rank=_pack(ranks, '<u4'), names=list(map(str, values.columns)), axis_name=axis_name,
                count=len(values), values=_pack(values.to_numpy()), mean=bool(group))


def _matrix(frame, ys, source, offset, *, builder):
    from worksheet_core.snapshot import snapshot_id

    if len(ys) < 2 or (builder and len(ys) > 12):
        raise ValueError('散点矩阵至少需要两列，通用绘图器最多 12 列。')
    values, keep = _numbers(frame, ys, builder)
    rows = np.arange(offset + 1, offset + len(frame) + 1, dtype='<u4')[keep]
    return dict(names=list(map(str, values.columns)), values=_pack(values.to_numpy()), count=len(values),
                source_rows=_pack(rows, '<u4'), source_count=len(source), source_snapshot=snapshot_id(source, {}))


def render_menu(frame, method, columns, options, emit):
    if len({str(frame.columns[c]) for c in columns}) != len(columns):
        raise ValueError('请选择名称不同的工作表列。')
    if method in COUNTS:
        frozen = _count_data(method, [frame.iloc[:, i] for i in columns])
    elif method in MATRICES:
        frozen = _matrix(frame, columns, frame, 0, builder=False)
    else:
        label = None
        if options.get('labels'):
            matches = [i for i, name in enumerate(frame) if str(name) == options['labels']]
            if len(matches) != 1 or matches[0] in columns:
                raise ValueError('标签列必须是所选数值列之外的有效列。')
            label = matches[0]
        frozen = _bars(frame, columns, label, [], builder=False)
    result = render(dict(method=method, options=options, **frozen), emit)
    if method == 'scatter_matrix':
        # Keep the original worksheet index in the analysis response. The
        # clickable row reference is the one-based position, not this label.
        labels = frame.index.take(_indices(frozen, 'source_rows') - 1)
        result[1]['data'].index = labels
        result[1]['labels'] = labels.tolist()
    return result


def builder_data(frame, kind, x, ys, group, options, source, offset):
    method = 'builder_' + kind
    opts = dict(options)
    groups = [i for i in (group, opts.get('group2')) if i is not None]
    roles = [*ys, *groups] + ([] if x is None else [x])
    if (not ys or len(set(roles)) != len(roles) or (group is None and groups)
            or bool(groups) != bool(opts.get('group_mean')) or opts.get('panels', 'none') != 'none'
            or (method in MATRICES and (groups or x is not None))):
        raise ValueError('请检查比较图的分组和数据角色。')
    if len({str(column) for column in frame}) != len(frame.columns):
        frame = frame.set_axis([f'C{i + 1} · {name}' for i, name in enumerate(frame)], axis=1)
    settings = {p['id']: p['default'] for p in _fields(method)}
    if method not in MATRICES:
        settings['stacked'] = opts.get('stacked', False)
    settings.update(opts.pop('distribution_options', {}))
    skip = {'bins', 'linewidth', 'marker', 'linestyle', 'markersize', 'panels', 'panel_columns',
            'sharex', 'sharey', 'group2', 'group_mean', 'stacked'}
    style = {k: v for k, v in opts.items() if k not in skip}
    _validate_builder(style)
    if method in MATRICES:
        frozen = _matrix(frame, ys, source, offset, builder=True)
    else:
        frozen = _bars(frame, ys, x, groups, builder=True)
    return dict(method=method, options=settings, builder=style, **frozen)


def _array(data):
    nrows = data['count'] if data['method'] in MATRICES else len(data['categories'])
    return np.frombuffer(b64decode(data['values'], validate=True), dtype='<f8').reshape(nrows, len(data['names']))


def _indices(data, key):
    return np.frombuffer(b64decode(data[key], validate=True), dtype='<u4')


def read_comparison(data):
    try:
        method = data['method']
        _validate(method, data['options'])
        if method in BUILDERS:
            _validate_builder(data['builder'])
        elif 'builder' in data:
            raise ValueError
        names = data['names']
        if (not isinstance(names, list) or not names or not all(isinstance(s, str) for s in names)
                or len(names) != len(set(names)) or data['count'] <= 0):
            raise ValueError
        a = _array(data)
        if np.isinf(a).any():
            raise ValueError
        if method in MATRICES:
            rows = _indices(data, 'source_rows')
            cells = data['cells']
            if (len(names) < 2 or len(rows) != len(a) or not rows[0]
                    or (rows[1:] <= rows[:-1]).any() or type(data['source_count']) is not int
                    or rows[-1] > data['source_count'] or not isinstance(data['source_snapshot'], str)
                    or (method == 'scatter_matrix' and np.isnan(a).any())
                    or not isinstance(cells, list) or len(cells) != len(names) ** 2
                    or not all(isinstance(cell, list) and len(cell) == 4
                               and all(type(v) in (int, float) and 0 <= v <= 1 for v in cell)
                               and cell[0] < cell[2] and cell[1] < cell[3] for cell in cells)):
                raise ValueError
        else:
            if (not isinstance(data['categories'], list) or not all(isinstance(s, str) for s in data['categories'])
                    or len(_indices(data, 'rank')) != len(a) or not len(a)):
                raise ValueError
            if method in COUNTS:
                if (not isinstance(data['xlabel'], str) or data['value'] not in ('值', 'Values')
                        or data['group'] not in (None, '组', 'Labels')
                        or not np.isfinite(a).all() or (a < 0).any() or not np.equal(a, np.floor(a)).all()
                        or a.sum() != data['count']):
                    raise ValueError
            elif len(a) != data['count'] or type(data['mean']) is not bool or not isinstance(data['axis_name'], str):
                raise ValueError
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError('无效的柱条图、计数图或矩阵冻结数据。') from exc


def _counts(data, raw, categories):
    from matplotlib.figure import Figure
    from seaborn import color_palette
    from utilities import add_Y_refs

    options = data['options']
    lo, hi = options['y_min'], options['y_max']
    if lo is not None and hi is not None and lo >= hi:
        raise ValueError('纵轴下限须小于上限。')
    stat = options['stat']
    shown = raw if stat == 'count' else raw * ((100 if stat == 'percent' else 1) / data['count'])
    figure = Figure(figsize=(10, 6), layout='constrained')
    ax = figure.add_subplot()
    n = len(data['names'])
    colors = color_palette(options['palette'] if data['group'] else None, n, desat=.75)
    starts = np.zeros(len(shown))
    stacked = options['stacked']
    width = .8 if stacked or (raw > 0).sum(axis=1).max() == 1 else .8 / n
    for i, name in enumerate(data['names']):
        shift = (i - (n - 1) / 2) * width if width < .8 else 0
        ax.bar(np.arange(len(raw)) + shift, shown[:, i], width, bottom=starts, color=colors[i],
               label=name, zorder=3)
        if stacked:
            starts = starts + shown[:, i]
    ax.set_xticks(range(len(categories)), categories)
    ax.set_xlim(-.5, len(raw) - .5)
    ax.set(xlabel=options['xlabel'] or data['xlabel'], ylabel=options['ylabel'] or stat)
    if data['group'] and options['legend']:
        ax.legend(title=data['group'])
    if options['grid']:
        ax.grid(True, zorder=1)
    add_Y_refs(ax, y_values=options['references'], label=options['reference_labels'])
    return figure, shown


def _display_numbers(shown, calculated):
    # Keep input integers exact. For calculated fractions and means start
    # compactly, then increase precision only if distinct heights collide.
    values = np.unique(shown[np.isfinite(shown)])
    for digits in range(6 if calculated else 15, 18):
        labels = {v: str(int(v)) if v.is_integer() and abs(v) < 1e16 else f'{v:.{digits}g}'
                  for v in values}
        if len(set(labels.values())) == len(labels):
            break
    return labels


def _share_label(value, total, multiple):
    fraction = value / total
    if value > 0 and fraction < .0001:
        return '<0.01%'
    if multiple and fraction > .9999:
        return '>99.99%'
    return f'{fraction:.2%}'


def _separate_stacks(ax, annotations, names, horizontal):
    # bar_label's automatic midpoint can disappear for sub-pixel patches.
    # Use the true data coordinates and measure only once, after axis limits.
    from chart_style import apply_text_fonts

    for container, series in zip(ax.containers, annotations):
        for patch, label in zip(container, series):
            label.xycoords = 'data'
            label.xy = patch.get_center()
            label.set_in_layout(False)
            label.set_annotation_clip(True)
    apply_text_fonts(ax.figure)
    ax.figure.draw_without_rendering()
    axis = 0 if horizontal else 1
    lower, upper = ax.bbox.get_points()[:, axis]
    for row in zip(*annotations):
        visible = [(label, name, label.get_window_extent()) for name, label in zip(names, row)
                   if label.get_text() and ax.bbox.contains(*ax.transData.transform(label.xy))]
        groups = []
        edge = -np.inf
        for item in sorted(visible, key=lambda item: item[2].min[axis]):
            if item[2].min[axis] >= edge:
                groups.append([])
            groups[-1].append(item)
            edge = max(edge, item[2].max[axis])
        for group in groups:
            first, _, bounds = group[0]
            if len(group) > 1:
                first.set_text('\n'.join(f'{name}: {label.get_text()}' for label, name, _ in group))
                for label, _, _ in group[1:]:
                    label.set_visible(False)
            if len(group) > 1 or bounds.min[axis] < lower or bounds.max[axis] > upper:
                if len(group) == 1 and len(names) > 1:
                    first.set_text(f'{group[0][1]}: {first.get_text()}')
                start = bounds.min[axis] + bounds.max[axis] < lower + upper
                offset = 3 if start else -3
                if horizontal:
                    first.set_ha('left' if start else 'right')
                    first.set_position((offset, 0))
                else:
                    first.set_va('bottom' if start else 'top')
                    first.set_position((0, offset))


def _labels(ax, options, raw, shown, counted, data, horizontal, emit):
    total = np.nansum(raw)
    if options['show_percent']:
        if (raw < 0).any() or not math.isfinite(total) or total <= 0:
            raise ValueError('百分比仅适用于非负且合计大于 0 的数据。请关闭百分比标签。')
        if not counted:
            emit('百分比标签以所有组均值之和为分母，不是样本占比。' if data['mean']
                 else '百分比标签以全部有效柱值之和为分母。')
    stacked = options['stacked']
    percent_scale = options.get('stat') == 'percent'
    calculated = options.get('stat', 'count') != 'count' or data.get('mean', False)
    numbers = _display_numbers(shown, calculated) if options['show_value'] and not percent_scale else {}
    multiple = np.count_nonzero(raw > 0) > 1
    annotations = []
    for j, container in enumerate(ax.containers):
        labels = []
        for value, height in zip(raw[:, j], shown[:, j]):
            if not math.isfinite(value) or (not value and (counted or stacked)):
                labels.append('')
                continue
            parts = []
            if options['show_value'] and not percent_scale:
                parts.append(numbers[height])
            if options['show_percent'] or percent_scale:
                parts.append(_share_label(value, total, multiple))
            labels.append(' · '.join(parts))
        annotations.append(ax.bar_label(container, labels=labels, label_type='center' if stacked else 'edge',
                                        padding=0 if stacked else 3, fontsize=9))
    ax.margins(**({'x': .18} if horizontal else {'y': .12}))
    return annotations


def _bar_figure(data, emit):
    from chart_style import style_axes
    from matplotlib.figure import Figure
    from web_plot_builder import apply_plot_limits, plot_builder

    method, options = data['method'], data['options']
    values = _array(data)
    sort = options['order']
    order = list(range(len(values)))
    if sort != 'original':
        scores = np.nansum(values, axis=1) if sort.startswith('value') else _indices(data, 'rank')
        order.sort(key=scores.__getitem__, reverse=sort.endswith('desc'))
        if sort.startswith('value'):
            emit('按各类别的有效系列数值之和排序；并列保持原顺序。')
    raw = values[order]
    categories = [data['categories'][i] for i in order]
    names = data['names']
    counted = method in COUNTS
    horizontal = options.get('horizontal', method == 'builder_barh')
    stacked = options['stacked']
    builder = data.get('builder', {})
    stats = dict(valid_count=data['count'])
    if counted:
        figure, shown = _counts(data, raw, categories)
        row, col = np.nonzero(raw)
        freq = {data['value']: [categories[i] for i in row]}
        if data['group']:
            freq[data['group']] = [names[i] for i in col]
        stats['frequency'] = pd.DataFrame({**freq, '频数': raw[row, col].astype(int)})
        unit = {'count': '频数', 'proportion': '比例', 'probability': '概率', 'percent': '百分比'}[options['stat']]
        valid = '各数值列独立取有效数值' if method == 'count_wide' else '剔除分类或分组缺失、空白行'
        emit(f"计数尺度：{unit}；{valid}，全部有效观测 n={data['count']}，比例及百分比以此为分母。")
    else:
        shown = raw
        table = pd.DataFrame(raw, index=pd.Index(categories, name=data['axis_name'] or None), columns=names)
        kind = 'barh' if horizontal else 'bar'
        if method == 'bar':
            figure = Figure(figsize=(10, 6), layout='constrained')
            table.plot(kind=kind, ax=figure.add_subplot(), stacked=stacked)
            emit(f"有效观测数：{len(table)}（所选数值列完整行）。")
        else:
            figure = plot_builder(table, kind, None, list(range(len(names))), None,
                                  stacked=stacked, defer_limits=True, **builder)
            emit('按组、逐列取有效值的均值。' if data['mean'] else '按原始行显示，不合并相同分类。')
            if np.isnan(raw).any():
                emit('缺失值不计入排序合计和占比，也不标数值。')
        stats.update(data=table, labels=categories)
    ax = figure.axes[0]
    if method in MENU:
        style_axes(ax)
    annotations = None
    if options['show_percent'] or options['show_value']:
        annotations = _labels(ax, options, raw, shown, counted, data, horizontal, emit)
        # A tiny stacked segment can become Matplotlib's sticky lower edge
        # instead of zero. Preserve the baseline before explicit axis limits.
        axis = ax.xaxis if horizontal else ax.yaxis
        if stacked and axis.get_scale() == 'linear':
            low, high = axis.get_view_interval()
            if low > 0 or high < 0:
                (ax.set_xlim if horizontal else ax.set_ylim)(min(low, 0), max(high, 0))
    if counted:
        ax.set_ylim(options['y_min'], options['y_max'])
    elif method in BUILDERS:
        apply_plot_limits(ax, *(builder.get(k) for k in ('xmin', 'xmax', 'xstep', 'ymin', 'ymax', 'ystep')))
    if annotations and stacked:
        _separate_stacks(ax, annotations, names, horizontal)
    return figure, stats


def _pair(values, row, col):
    pair = values[:, [col, row]]
    keep = np.isfinite(pair).all(axis=1)
    return pair[keep], keep


def _correlation(pair):
    if len(pair) < 2 or np.any(pair.min(axis=0) == pair.max(axis=0)):
        return None
    # Translate before centering to preserve variation on a large baseline.
    with np.errstate(over='ignore'):
        centered = pair - pair[0]
    if not np.isfinite(centered).all():
        centered = pair / np.abs(pair).max(axis=0)
    centered /= np.abs(centered).max(axis=0)
    centered -= centered.mean(axis=0)
    unit = centered / np.linalg.norm(centered, axis=0)
    return float(np.clip(unit[:, 0] @ unit[:, 1], -1, 1))


def _caption(points, options):
    parts = []
    if options['show_r']:
        r = _correlation(points)
        parts.append('r=不适用' if r is None else f'r={r:.5g}')
    if options['show_n']:
        parts.append(f'n={len(points)}')
    return '\n'.join(parts)


def _matrix_figure(data, emit):
    from chart_style import style_axes
    from matplotlib.figure import Figure
    from web_plot_builder import plot_builder

    names = data['names']
    values = _array(data)
    table = pd.DataFrame(values, columns=names)
    n = len(names)
    options = data['options']
    if data['method'] == 'builder_scatter_matrix':
        style = data['builder']
        if (style.get('logx') or style.get('logy')) and (values <= 0).any():
            raise ValueError('对数矩阵不能显示非正样本，请取消对数刻度。')
        figure = plot_builder(table, 'scatter_matrix', None, list(range(n)), None, **style)
        emit('逐对剔除缺失及非有限值。各单元格的 n 和 Pearson r 使用该对变量的有效行。')
    else:
        figure = Figure(figsize=(10, 6), layout='constrained')
        axes = figure.subplots(n, n, squeeze=False)
        pd.plotting.scatter_matrix(table, ax=axes, diagonal='hist', marker='o')
        for ax in figure.axes:
            style_axes(ax)
        emit(f'有效观测数：{len(values)}（所有所选列共用完整有限行）。')
    if options['show_r'] or options['show_n']:
        figure.set_size_inches(max(figure.get_figwidth(), 1.65 * n), max(figure.get_figheight(), 1.25 * n))
        for row in range(n):
            for col in range(row):
                points, _ = _pair(values, row, col)
                label = _caption(points, options)
                for i in (row * n + col, col * n + row):
                    figure.axes[i].text(.035, .96, label, transform=figure.axes[i].transAxes, va='top',
                                        fontsize=9, bbox=dict(facecolor='white', alpha=.77, edgecolor='none', pad=1))
    if options['show_r']:
        emit('Pearson r 基于原始数值；常量列或不足两个有效点时不适用。')

    # Constrained layout depends on the actual export DPI and tick labels.
    # Store normalized PNG rectangles after draw, not an evenly divided grid.
    def capture(_event=None):
        data['cells'] = [[float(b.x0), float(1 - b.y1), float(b.x1), float(1 - b.y0)]
                         for b in (ax.get_position() for ax in figure.axes)]
    capture()
    figure.canvas.mpl_connect('draw_event', capture)
    return figure, dict(data=table, labels=table.index.tolist(), valid_count=len(values))


def render(data, emit):
    from chart_style import apply_text_fonts

    _validate(data['method'], data['options'])
    figure, statistics = (_matrix_figure(data, emit) if data['method'] in MATRICES else _bar_figure(data, emit))
    apply_text_fonts(figure)
    return figure, statistics, data


def matrix_scatter(data, row, column):
    names = data['names']
    if (data['method'] not in MATRICES or row == column
            or any(type(i) is not int or not 0 <= i < len(names) for i in (row, column))):
        raise ValueError('请选择一个非对角线散点单元格。')
    points, mask = _pair(_array(data), row, column)
    if not len(points):
        raise ValueError('所选变量没有成对有效观测。')
    return dict(x_label=names[column], y_label=names[row], points=_pack(points), count=len(points),
                source_rows=_pack(_indices(data, 'source_rows')[mask], '<u4'), source_snapshot=data['source_snapshot'],
                source_count=data['source_count'], grid=False, show_legend=False,
                x_min=None, x_max=None, y_min=None, y_max=None, x_ref=None, y_ref=None)
