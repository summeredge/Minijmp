"""Editable 1-D histograms and box plots: freeze samples, not worksheet references."""
import ast
from base64 import b64decode, b64encode
import json
import math

import numpy as np
import pandas as pd


HISTOGRAMS = ('histogram', 'histogram_grouped', 'histogram_wide')
BOXES = ('box_grouped', 'box_hue', 'box_wide')
MENU = HISTOGRAMS + BOXES
BUILDERS = ('builder_hist', 'builder_box')
SCALES = {'count': '频数', 'frequency': '频数 / 组距', 'proportion': '比例',
          'percent': '百分比', 'density': '概率密度'}
LIMITS = [dict(id='spec_lower', label='规格下限', type='number', default=None),
          dict(id='spec_upper', label='规格上限', type='number', default=None)]
HIST_FIELDS = [*LIMITS, dict(id='goal', label='目标值', type='number', default=None)]
BOX_FIELDS = [*LIMITS, dict(id='show_n', label='有效样本数', type='boolean', default=False),
              dict(id='show_mean', label='均值标记', type='boolean', default=False)]


def _spec(method):
    from web_basic_plots import ANALYSES as plots
    from web_distributions import ANALYSES as distributions

    if method in HISTOGRAMS:
        return distributions[method]
    if method in BOXES:
        return plots[method]
    raise ValueError('此图形没有可编辑的分布参数。')


def fields(method):
    if method in MENU:
        return _spec(method)['parameters']
    if method == 'builder_hist':
        return [field for field in _spec('histogram')['parameters']
                if field['id'] in ('bins', 'stat', 'binwidth', 'distribution', 'spec_lower', 'spec_upper', 'goal')]
    if method == 'builder_box':
        return [field for field in _spec('box_wide')['parameters']
                if field['id'] in ('swarm', 'swarm_only', 'hide_outliers', 'whiskers',
                                   'show_n', 'show_mean', 'spec_lower', 'spec_upper')]
    raise ValueError('此图形不支持分布选项。')


def _validate(method, options):
    known = {field['id']: field for field in fields(method)}
    if not isinstance(options, dict) or set(options) != set(known):
        raise ValueError('分布图形参数无效。')
    for key, value in options.items():
        field = known[key]
        if value is None and field['default'] is None:
            continue
        if ((field['type'] == 'number' and (type(value) not in (int, float) or not math.isfinite(value)))
                or (field['type'] == 'boolean' and type(value) is not bool)
                or (field['type'] == 'text' and type(value) is not str)
                or (field['type'] == 'select' and value not in field['choices'])):
            raise ValueError(f"请检查{field['label']}。")
    lo, hi = options['spec_lower'], options['spec_upper']
    if lo is not None and hi is not None and lo >= hi:
        raise ValueError('规格下限须小于规格上限。')
    if 'whiskers' in options:
        whiskers(options['whiskers'])


def whiskers(value):
    try:
        whis = ast.literal_eval(value.strip())
    except (SyntaxError, ValueError):
        whis = None
    def finite(x):
        return type(x) in (int, float) and math.isfinite(x)

    if finite(whis) and whis >= 0:
        return whis
    if (isinstance(whis, (list, tuple)) and len(whis) == 2 and all(map(finite, whis))
            and 0 <= whis[0] <= whis[1] <= 100):
        return whis
    raise ValueError('须长为非负 IQR 倍数，或 0 至 100 间升序百分位对，如 5,95。')


def _pack(values, dtype='<f8'):
    return b64encode(np.asarray(values, dtype=dtype).tobytes()).decode('ascii')


def _groups(column):
    from scatter_trends import scatter_groups

    valid = column.notna() & column.map(lambda v: (not isinstance(v, str) or bool(v.strip()))
                                      and (not isinstance(v, (float, np.floating)) or math.isfinite(v)))
    clean = column[valid]
    if pd.api.types.is_numeric_dtype(clean):
        codes, levels = pd.factorize(clean, sort=False)
        labels = levels.tolist()
    elif pd.api.types.is_datetime64_any_dtype(clean):
        codes, levels = pd.factorize(clean, sort=False)
        labels = [item.isoformat() for item in levels]
    else:
        codes, labels = scatter_groups([clean])
    vector = np.full(len(column), -1, dtype='<i4')
    vector[valid.to_numpy(dtype=bool)] = codes
    group = dict(labels=labels, dates=pd.api.types.is_datetime64_any_dtype(clean), codes=_pack(vector, '<i4'))
    if group['dates']:
        tz = clean.dt.tz
        zone = getattr(tz, 'key', None) or getattr(tz, 'zone', None)
        if zone:
            group['timezone'] = zone
    return group


def freeze(method, series, options, *, builder=None):
    from utilities import is_number

    size = len(series[0])
    if method in BUILDERS:
        from comparison_plots import check_measurements

        check_measurements(series)
        options = {**{item['id']: item['default'] for item in fields(method)}, **options}
    _validate(method, options)
    numeric = len(series) if method in BUILDERS or method.endswith('_wide') else 1
    vectors = []
    for column in series[:numeric]:
        if method in BUILDERS:
            column = pd.to_numeric(column.mask(column.isna(), np.nan), errors='coerce')
        if column.dtype.kind in 'biuf':
            vector = column.to_numpy(dtype=float, na_value=np.nan)
        else:
            vector = [float(v) if is_number(v) else np.nan for v in column]
        vectors.append(_pack(vector))
    data = dict(method=method, count=size, options=options, names=[str(s.name) for s in series],
                values=vectors, groups=[_groups(s) for s in series[numeric:]])
    if builder is not None:
        data['builder'] = builder
    return data


def _samples(data):
    n = data['count']
    def vector(text, dtype):
        values = np.frombuffer(b64decode(text, validate=True), dtype=dtype)
        if len(values) != n:
            raise ValueError('冻结样本数量不一致。')
        return values

    numeric = [pd.Series(vector(text, '<f8')).replace([np.inf, -np.inf], np.nan) for text in data['values']]
    columns = list(numeric)
    valid = np.ones(n, dtype=bool)
    for group in data['groups']:
        labels, codes = group['labels'], vector(group['codes'], '<i4')
        if (not isinstance(labels, list) or not all(type(v) in (str, float, int, bool) for v in labels)
                or (codes < -1).any() or (codes >= len(labels)).any()):
            raise ValueError('冻结分组无效。')
        # A menu group code of -1 invalidates the whole row, including its
        # measurement, before computing bins or n. Builder keeps blank groups.
        if data['method'] in MENU:
            valid &= codes >= 0
        levels = labels
        if group['dates']:
            zone = group.get('timezone')
            if zone is not None:
                from zoneinfo import ZoneInfo

                # Local ISO offsets can differ either side of a DST boundary.
                levels = pd.to_datetime(labels, format='ISO8601', utc=True).tz_convert(ZoneInfo(zone))
            else:
                try:
                    levels = pd.to_datetime(labels, format='ISO8601')
                except ValueError:
                    # Older v10 records have no zone id. Keep distinct instants.
                    levels = pd.to_datetime(labels, format='ISO8601', utc=True)
        columns.append(pd.Series(pd.Categorical.from_codes(codes, levels)))
    if not valid.all():
        columns = [column[valid].reset_index(drop=True) for column in columns]
    return [column.rename(name) for name, column in zip(data['names'], columns)]


def read_distribution(data):
    try:
        method = data['method']
        _validate(method, data['options'])
        ns, ng = len(data['values']), len(data['groups'])
        if (not data['count'] or not ns or not isinstance(data['names'], list)
                or len(data['names']) != ns + ng or not all(type(name) is str for name in data['names'])
                or method in ('histogram', 'histogram_grouped', 'box_grouped', 'box_hue') and ns != 1
                or ng > {'box_grouped': 2, 'box_hue': 1, 'histogram_grouped': 1, 'builder_hist': 1}.get(method, 0)
                or method == 'box_hue' and ng != 1):
            raise ValueError
        if method in BUILDERS:
            _validate_builder(data['builder'])
        elif 'builder' in data:
            raise ValueError
        _samples(data)
    except (IndexError, KeyError, TypeError, OverflowError, ValueError) as exc:
        raise ValueError('无效的直方图或箱线图冻结数据。') from exc


def chart_payload(data, kind='distribution'):
    from project_results import MAX_CHART_BYTES

    chart = dict(kind=kind, data=data)
    if len(json.dumps(chart, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode('utf8')) > MAX_CHART_BYTES:
        raise ValueError('冻结样本超过工程单图容量，请缩小绘图范围。')
    return chart


def edges_for(values, bins, width, *, maximum=10000):
    if bins is not None and (bins < 1 or bins != int(bins)):
        raise ValueError('直方图组数须为正整数。')
    x = np.asarray(values, dtype=float)
    lo, hi = float(x.min()), float(x.max())
    span = hi - lo
    if not math.isfinite(span):
        raise ValueError('直方图数值跨度过大，请先换算单位。')
    if width is not None:
        if width <= 0:
            raise ValueError('直方图组距须为正数。')
        if span / width > maximum:
            raise ValueError(f'组距过小，分箱数不能超过 {maximum}。')
        # User-entered decimal breakpoints (e.g. 0.1 + 2 × 0.1) must put
        # an exact 0.3 in its own left-closed bin, not in the preceding one.
        from decimal import Decimal

        step = Decimal(str(width))
        start = Decimal(str(lo)) if span else Decimal(str(lo)) - step / 2
        size = max(1, math.ceil((Decimal(str(hi)) - start) / step))
        edges = np.array([float(start + i * step) for i in range(size + 1)])
        edges[-1] = max(edges[-1], hi)
    else:
        if bins is None:
            # Guard a near-zero IQR before NumPy allocates its FD edge array.
            iqr = np.diff(np.percentile(x, [25, 75]))[0]
            step = 2 * iqr / np.cbrt(len(x))
            if step > 0 and span / step > maximum:
                raise ValueError(f'自动分箱超过 {maximum} 组，请指定组数或组距。')
        elif bins > maximum:
            raise ValueError(f'组数不能超过 {maximum}。')
        edges = np.histogram_bin_edges(x, bins='auto' if bins is None else int(bins))
    if not np.isfinite(edges).all() or (np.diff(edges) <= 0).any():
        raise ValueError('组距低于当前数据的可表示精度，请调整组数或单位。')
    return edges


def fit_histogram(values, distribution, emit):
    from dist_fit import compare_dist

    if distribution == '无':
        return None
    if len(values) < 2 or min(values) == max(values):
        raise ValueError('拟合分布需要至少两个不同的有效观测。')
    fitted = compare_dist(values, selected=[distribution], print_out=True, print_port=emit)
    if not fitted:
        raise ValueError(f'{distribution} 拟合失败，请检查样本量和适用范围。')
    return fitted[0][2]


def hist_scale(stat, n, width):
    return {'count': 1, 'frequency': 1 / width, 'proportion': 1 / n,
            'percent': 100 / n, 'density': 1 / (n * width)}[stat]


def histogram_note(axis, options, values, edges, emit, fit=None, *, grouped=False, builder=None):
    stat, n = options['stat'], len(values)
    width = options.get('binwidth') or float(edges[1] - edges[0])
    scale = SCALES[stat]
    if grouped and options.get('multiple') == 'fill':
        scale = '各箱内各组构成比例（每个非空箱合计 1）'
        axis.set_ylabel('Proportion')
    elif grouped and stat in ('proportion', 'percent', 'density'):
        scale += '（全部有效观测为分母，各组共用组界）'
    if grouped and stat == 'frequency' and 'multiple' in options:
        scale += '（沿用分组权重：频数 ÷ 组距 × 组样本数 / 总样本数）'
    emit(f'有效 n={n}；{len(edges)-1} 组，组距 {width:.10g}；尺度：{scale}。末箱含右端点。')
    _limits(axis, options, True, builder or {}, emit)
    if fit:
        # Sample the fitted model once on the final viewport. Plotting the
        # curve must not autoscale X again; Y remains free to include its peak.
        lower, upper = axis.get_xlim()
        axis.set_xlim(lower, upper)
        grid = np.geomspace if axis.get_xscale() == 'log' else np.linspace
        x = grid(lower, upper, 512)
        y = fit['rv'].pdf(x) * (hist_scale(stat, n, width) * n * width)
        if not np.isfinite(y).any() or not np.any(y[np.isfinite(y)] > 0):
            raise ValueError('拟合曲线在当前横轴范围内无有效高度，请检查分布及坐标范围。')
        axis.plot(x, np.where(np.isfinite(y), y, np.nan), color='black', linewidth=2,
                  label='拟合分布 (' + options['distribution'] + ')', zorder=3)
        emit(f"拟合：{options['distribution']}；曲线按相同尺度显示。")


def _limits(ax, options, hist, builder, emit):
    lines = [('spec_lower', 'LSL', '#a63820', '--'), ('spec_upper', 'USL', '#a63820', '--')]
    if hist:
        lines.append(('goal', '目标', '#176c45', '-.'))
    draw = ax.axvline if hist else ax.axhline
    get, set_range = (ax.get_xlim, ax.set_xlim) if hist else (ax.get_ylim, ax.set_ylim)
    lower, upper = get()
    left, right = ('xmin', 'xmax') if hist else ('ymin', 'ymax')
    low = builder.get(left, options.get('x_min' if hist else 'y_min'))
    high = builder.get(right, options.get('x_max' if hist else 'y_max'))
    log = (ax.get_xscale() if hist else ax.get_yscale()) == 'log'
    labels = []
    for key, name, color, fmt in lines:
        value = options.get(key)
        if value is None:
            continue
        if log and value <= 0:
            raise ValueError('对数轴的目标值和规格限必须大于零。')
        draw(value, color=color, linestyle=fmt, linewidth=1.3, zorder=5)
        text = str(value).removesuffix('.0') if value else '0'
        labels.append(f'{name}={text}')
        lower, upper = min(lower, value), max(upper, value)
    if not labels:
        if low is not None or high is not None:
            set_range(low, high)
        return
    a, b = (np.log([lower, upper]) if log else (lower, upper))
    pad = (b - a) * .035
    lower, upper = (np.exp([a - pad, b + pad]) if log else (a - pad, b + pad))
    set_range(low if low is not None else lower, high if high is not None else upper)
    text = '   '.join(labels)
    ax.text(.99, 1.015, text, ha='right', va='bottom', transform=ax.transAxes, fontsize=9)
    emit(f'{text}（显示参考，不是控制限，不计算过程能力）。')


def box_positions(data, value, group, sub, options):
    """Match seaborn's x-order and dodge offsets; keep statistics on the raw Y scale."""
    from matplotlib.cbook import boxplot_stats
    from matplotlib.dates import date2num

    def levels(key):
        if key is None:
            return [None]
        values = data[key].drop_duplicates().tolist()
        # Datetime categories and hues retain first appearance. Only a
        # native horizontal date axis is ordered by the real timestamps.
        if pd.api.types.is_numeric_dtype(data[key]) or (
                key == group and options['native_scale'] and pd.api.types.is_datetime64_any_dtype(data[key])):
            values.sort()
        return values

    xs, hues = levels(group), levels(sub)
    centers = np.arange(len(xs), dtype=float)
    if options['native_scale'] and group:
        if pd.api.types.is_numeric_dtype(data[group]):
            centers = np.asarray(xs, dtype=float)
        elif pd.api.types.is_datetime64_any_dtype(data[group]):
            centers = date2num(xs)
    unit = np.diff(centers).min() if len(centers) > 1 else 1
    dodge = sub and (options['dodge'] if options['swarm_only'] else
                     not group or data[[group, sub]].drop_duplicates().shape[0] > len(xs))
    stats = []
    visible = np.ones(len(data), dtype=bool)
    keys = [k for k in (group, sub) if k]
    groups = data.groupby(keys, sort=False, observed=True) if keys else [((), data)]
    positions = dict(zip(xs, centers))
    offsets = {h: .8 * unit * ((i + .5) / len(hues) - .5) for i, h in enumerate(hues)}
    for key, sample in groups:
        x = positions[key[0] if group else None]
        offset = offsets[key[-1]] if sub else 0
        values = sample[value].to_numpy(dtype=float)
        label = ' · '.join(map(str, key)) or '全部'
        stats.append((x + (offset if dodge else 0), x + offset, label, values))
        if options['hide_outliers'] and (options['swarm'] or options['swarm_only']):
            projected = np.log10(values) if options['log_y'] else values
            whisker = boxplot_stats(projected, whis=whiskers(options['whiskers']))[0]
            visible[sample.index] = (projected >= whisker['whislo']) & (projected <= whisker['whishi'])
    if options['swarm_only'] and not visible.any():
        raise ValueError('隐藏须外点后没有可显示的蜂群点，请调整须长或显示异常点。')
    return stats, data.loc[visible], xs, hues


def box_notes(ax, stats, options, emit):
    if not options['show_mean'] and not options['show_n']:
        return
    for center, tick, name, values in stats:
        notes = []
        if options['show_n']:
            notes.append(f'n={len(values)}')
            ax.text(tick, .985, notes[0], ha='center', va='top', transform=ax.get_xaxis_transform(),
                    clip_on=True, fontsize=9, bbox=dict(facecolor='white', alpha=.8, edgecolor='none', pad=1))
        if options['show_mean']:
            average = float(np.mean(values))
            if not np.isfinite(average):
                raise ValueError('均值超出范围，请先换算单位。')
            notes.append(f'均值={average:.10g}')
            ax.plot([center], [average], marker='D', color='#15465d', markerfacecolor='white',
                    markersize=6, linestyle='none', zorder=5)
        emit(f"{name}：{'，'.join(notes)}")


def _validate_builder(builder):
    allowed = {'title', 'xlabel', 'ylabel', 'legend', 'grid', 'logx', 'logy', 'alpha', 'stacked',
               'colormap', 'fontsize', 'rotate', 'showxlabels', 'showylabels',
               'xmin', 'xmax', 'xstep', 'ymin', 'ymax', 'ystep'}
    if not isinstance(builder, dict) or builder.keys() - allowed:
        raise ValueError('无效的通用绘图器设置。')
    for key, value in builder.items():
        if key in ('title', 'xlabel', 'ylabel', 'colormap'):
            valid = isinstance(value, str)
        elif key in ('grid', 'legend', 'stacked', 'logx', 'logy', 'showxlabels', 'showylabels'):
            valid = isinstance(value, bool)
        else:
            valid = (value is None and key[1:] in ('min', 'max', 'step')
                     or type(value) in (int, float) and math.isfinite(value))
        if not valid:
            raise ValueError('无效的通用绘图器设置。')


def freeze_builder(frame, kind, ys, group, opts):
    from scatter_trends import scatter_groups

    other = opts.get('group2')
    roles = [*ys, *(i for i in (group, other) if i is not None)]
    if (not ys or len(set(roles)) != len(roles) or (other is not None and group is None)
            or (kind == 'box' and group is not None) or opts.get('panels', 'none') != 'none'):
        raise ValueError('请使用独立变量和单图设置；分组箱线图请从图形菜单进入。')
    settings = dict(opts.get('distribution_options', {}))
    if kind == 'hist':
        settings.setdefault('bins', opts.get('bins', 20))
    names = [str(name) for name in frame]
    if len(set(names)) != len(names):
        names = [f'C{i + 1} · {name}' for i, name in enumerate(names)]
    series = [frame.iloc[:, i].rename(names[i]) for i in ys]
    skip = {'bins', 'linewidth', 'marker', 'linestyle', 'markersize', 'panels', 'panel_columns',
            'sharex', 'sharey', 'group2', 'group_mean', 'distribution_options'}
    builder = {key: value for key, value in opts.items() if key not in skip}
    _validate_builder(builder)
    data = freeze('builder_' + kind, series, settings, builder=builder)
    if group is not None:
        # PlotBuilder retains blank and missing categories. Do not feed
        # display names back through the menu's missing-value filter.
        codes, labels = scatter_groups([frame.iloc[:, i] for i in (group, other) if i is not None])
        data['names'].append('组')
        data['groups'].append(dict(labels=labels, dates=False, codes=_pack(codes, '<i4')))
    return data


def draw_builder(ax, frame, columns, group, options, emit, builder, *, hist, stacked, alpha, colormap, logx, logy, legend):
    """Use the same PlotBuilder canvas, styles, bounds and export path."""
    from matplotlib import colormaps

    samples, labels = [], []
    for key, part in (frame.groupby(group, sort=False, observed=True) if group is not None else [(None, frame)]):
        for column in columns:
            sample = part[column].dropna().to_numpy(dtype=float)
            if sample.size:
                samples.append(sample)
                labels.append(f'{key} · {column}' if group else column)
    if not samples:
        raise ValueError('没有可供绘图的有效观测。')
    if hist:
        values = np.concatenate(samples)
        if logx and values.min() <= 0:
            raise ValueError('对数横轴需使用正数样本。')
        edges = edges_for(values, options['bins'], options['binwidth'], maximum=200)
        factor = hist_scale(options['stat'], len(values), edges[1] - edges[0])
        colors = colormaps[colormap](np.linspace(0, 1, len(samples))) if colormap else [None] * len(samples)
        weights = [np.full(len(sample), factor) for sample in samples]
        if stacked:
            ax.hist(samples, bins=edges, weights=weights, label=labels, stacked=True,
                    alpha=alpha, color=colors if colormap else None)
        else:
            for sample, label, color, weight in zip(samples, labels, colors, weights):
                ax.hist(sample, bins=edges, weights=weight, label=label, color=color, alpha=alpha)
        ax.set_ylabel(SCALES[options['stat']])
        if options['distribution'] != '无' and (group is not None or len(samples) != 1):
            raise ValueError('分布拟合仅支持单列、无分组直方图。')
        fit = fit_histogram(values.tolist(), options['distribution'], emit)
        if logx:
            ax.set_xscale('log')
        histogram_note(ax, options, values, edges, emit, fit, grouped=len(samples) > 1, builder=builder)
        if legend:
            ax.legend()
        return
    if logy and any(x.min() <= 0 for x in samples):
        raise ValueError('对数纵轴需使用正数样本。')
    whis = whiskers(options['whiskers'])
    swarm = options['swarm'] or options['swarm_only']
    stats = [(i, i, label, sample) for i, (label, sample) in enumerate(zip(labels, samples), 1)]
    if not options['swarm_only']:
        ax.boxplot(samples, tick_labels=labels, whis=whis, showfliers=not (options['hide_outliers'] or swarm))
    if swarm:
        from matplotlib.cbook import boxplot_stats
        from seaborn import swarmplot

        dots = []
        for i, _, _, sample in stats:
            if options['hide_outliers']:
                bounds = boxplot_stats(sample, whis=whis)[0]
                sample = sample[(sample >= bounds['whislo']) & (sample <= bounds['whishi'])]
            dots.extend((i, v) for v in sample)
        if options['swarm_only'] and not dots:
            raise ValueError('隐藏须外点后没有可显示的蜂群点，请调整须长或显示异常点。')
        if dots:
            swarmplot(data=pd.DataFrame(dots, columns=['x', 'y']), x='x', y='y', color='black',
                      native_scale=True, ax=ax, zorder=3)
        ax.set_xticks(range(1, len(labels) + 1), labels)
        ax.set(xlabel='', ylabel='')
    emit(f'有效观测数：{sum(map(len, samples))}')
    box_notes(ax, stats, options, emit)


def render(data, emit):
    from chart_style import apply_text_fonts

    method, options = data['method'], data['options']
    _validate(method, options)
    series = _samples(data)
    builder = data.get('builder', {})
    if method in BUILDERS:
        from web_plot_builder import plot_builder, apply_plot_limits

        names = list(data['names'])
        n = len(data['values'])
        if data['groups']:
            names[-1] = '_group'
            while names[-1] in names[:-1]:
                names[-1] += '_'
        frame = pd.concat(series, axis=1)
        frame.columns = names
        figure = plot_builder(frame, method[8:], None, list(range(n)), n if data['groups'] else None,
                              distribution=(options, emit, builder), defer_limits=True, **builder)
        statistics = {}
    else:
        figure, statistics = _spec(method)['run'](series, options, emit)
    ax = figure.axes[0]
    if method in BOXES or method == 'builder_box':
        _limits(ax, options, False, builder, emit)
    if method in BUILDERS:
        apply_plot_limits(ax, *(builder.get(key) for key in ('xmin', 'xmax', 'xstep', 'ymin', 'ymax', 'ystep')))
    apply_text_fonts(figure)
    return figure, statistics, data
