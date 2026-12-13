"""Frozen curves and editable Y axes for the Web line-plot entries."""
from base64 import b64decode, b64encode
import math

import numpy as np
import pandas as pd


def axis_settings(value, names, *, logy=False):
    """Validate one wire format for creation, editing and project reopening."""
    if not isinstance(value, dict) or set(value) - {'mode', 'assignments', 'axes'}:
        raise ValueError('无效的折线图纵轴设置。')
    mode = value.get('mode', 'single')
    maximum = {'single': 1, 'dual': 2, 'multiple': len(names)}.get(mode)
    if maximum is None or (mode != 'single' and len(names) < 2):
        raise ValueError('双／多 Y 轴至少需要两个 Y 变量。')
    assignments, axes = value.get('assignments', {}), value.get('axes', {})
    if not isinstance(assignments, dict) or not isinstance(axes, dict):
        raise ValueError('无效的折线图纵轴设置。')
    if mode != 'single' and set(assignments) - set(names):
        raise ValueError('纵轴分配包含未选择的 Y 变量。')
    assigned = {key: assignments.get(key, 1) if mode != 'single' else 1 for key in names}
    if any(type(axis) is not int or not 1 <= axis <= maximum for axis in assigned.values()):
        raise ValueError('请选择有效的 Y 轴编号。')
    used = set(assigned.values())
    if mode != 'single' and len(used) < 2:
        raise ValueError('请至少将两个 Y 变量分配到不同的纵轴。')
    clean = {}
    for axis in sorted(used):
        raw = axes.get(str(axis), {})
        if not isinstance(raw, dict) or set(raw) - {'title', 'unit', 'min', 'max', 'step'}:
            raise ValueError(f'Y{axis} 的设置无效。')
        item = {}
        for key in ('title', 'unit'):
            text = raw.get(key, '')
            if type(text) is not str or len(text) > 200:
                raise ValueError(f'Y{axis} 的标题或单位无效。')
            item[key] = text
        for key in ('min', 'max', 'step'):
            number = raw.get(key)
            if number is not None and (type(number) not in (int, float) or not math.isfinite(number)):
                raise ValueError(f'Y{axis} 的范围和刻度间隔必须为有限数字。')
            item[key] = number
        low, high, step = item['min'], item['max'], item['step']
        if low is not None and high is not None and low >= high:
            raise ValueError(f'Y{axis} 下限须小于上限。')
        if step is not None and (step <= 0 or logy):
            raise ValueError(f'Y{axis} 固定刻度间隔须为正，仅适用于线性坐标轴。')
        if logy and any(bound is not None and bound <= 0 for bound in (low, high)):
            raise ValueError(f'Y{axis} 对数轴的范围须为正。')
        clean[str(axis)] = item
    return dict(mode=mode, assignments=assigned, axes=clean)


def _pack(values):
    return b64encode(np.asarray(values, dtype='<f8').tobytes()).decode('ascii')


def freeze_line_bands(axes, keys=None):
    """Keep the already-drawn confidence bands of a legacy menu line."""
    from matplotlib.collections import PolyCollection

    # Seaborn creates one collection per observed series, including empty
    # collections for series with no repetitions. Assign before filtering.
    items = [item for item in axes.collections if isinstance(item, PolyCollection)]
    return [dict(vertices=_pack(path.vertices), rgba=item.get_facecolor()[0].tolist(),
                 **({'series': keys[i]} if keys else {}))
            for i, item in enumerate(items) if len(item.get_facecolor())
            for path in item.get_paths() if len(path.vertices)]


def line_groups(keys):
    """Match the original and frozen lines before any aggregation or hue lookup."""
    if len(keys) == 1 and (pd.api.types.is_numeric_dtype(keys[0]) or
                           pd.api.types.is_datetime64_any_dtype(keys[0])):
        # Preserve native ordering, scales and palettes for homogeneous axes.
        return keys[0]
    from scatter_trends import scatter_groups

    codes, labels = scatter_groups(keys)
    # The shared labels are unique even for collisions such as True and "True".
    return pd.Series(pd.Categorical.from_codes(codes, labels), index=keys[0].index)


def menu_line_inputs(series):
    """One row policy for the Seaborn menu line and its editable snapshot."""
    from utilities import is_number, is_void

    def usable(value):
        if pd.isna(value) or is_void(value) or (isinstance(value, str) and not value.strip()):
            return False
        return not pd.api.types.is_number(value) or is_number(value)

    # Missing Y is not plotted but must break an ordered moving-average window.
    rows = [(x, float(y) if is_number(y) else np.nan, *group)
            for x, y, *group in zip(*(column.tolist() for column in series))
            if usable(x) and (not group or usable(group[0]))]
    source = pd.DataFrame(rows, columns=['X', 'Y'] + (['原组'] if len(series) == 3 else []))
    if '原组' in source:
        source['组'] = line_groups([source['原组']])
    valid = source.dropna(subset=['Y']).infer_objects()
    levels = [None]
    if '组' in source:
        levels = list(pd.unique(valid['组']))
        if pd.api.types.is_numeric_dtype(valid['组'].dtype):
            levels.sort()
    return source, valid, levels


def prepare_curves(frame, x, ys, settings, *, group=None, group2=None, group_mean=False,
                   menu=False, options=None, menu_plot=None, wide_axes=None):
    options = options or {}
    names = {f'c{i}': str(frame.columns[i]) for i in ys}
    if len(names) != len(ys) or not names:
        raise ValueError('请选择不同的 Y 变量。')
    clean = axis_settings(settings, names, logy=options.get('logy', False))
    # Generated harmless internal labels avoid collisions with worksheet names
    # (including repeated headers) while retaining the explicit positional roles.
    group_indices = [index for index in (group, group2) if index is not None]
    menu_colors = {}
    single_menu = menu and clean['mode'] == 'single' and len(ys) == 1 and wide_axes is None
    if wide_axes is not None:
        from utilities import is_number

        # The wide menu stacks valid numeric X/Y pairs, then Seaborn takes
        # a mean per X for each Y. Freeze those actual plotted values. Keep
        # valid X with no Y as gaps for the rolling window, not for drawing.
        x_data = pd.Series(sorted({float(v) for v in frame.iloc[:, x] if is_number(v)}))
        y_data = pd.DataFrame({
            key: pd.Series(line.get_ydata(), index=line.get_xdata()).reindex(x_data).to_numpy()
            for key, line in zip(names, wide_axes.lines)
        })
    elif single_menu:
        if menu_plot is None:
            source, valid, _ = menu_line_inputs([frame.iloc[:, i] for i in [x, *ys, *group_indices]])
        else:
            source, valid, menu_colors = menu_plot
        # Category positions follow the observed labels of the original plot.
        # Only numeric/date axes have a meaningful X for a missing observation.
        if not (pd.api.types.is_numeric_dtype(source['X']) or pd.api.types.is_datetime64_any_dtype(source['X'])
                or isinstance(source['X'].dtype, pd.PeriodDtype)):
            source = valid
        x_data = source['X']
        y_data = source[['Y']].rename(columns={'Y': next(iter(names))})
        if group_indices:
            y_data['g'] = source['组']
    else:
        y_data = pd.DataFrame({key: pd.to_numeric(frame.iloc[:, int(key[1:])], errors='coerce').to_numpy(
            dtype=float, na_value=np.nan) for key in names})
        for label in y_data:
            y_data[label] = y_data[label].replace([np.inf, -np.inf], np.nan)
        if not y_data.notna().any().all():
            raise ValueError('每个 Y 列至少需要一个有效值。')
        if group_indices:
            y_data['g'] = line_groups([frame.iloc[:, i] for i in group_indices]).array
        x_data = frame.iloc[:, x] if x is not None else pd.Series(frame.index)
    xlabel = options.get('xlabel') or (str(frame.columns[x]) if x is not None else '样本索引')
    labels = []
    if group_mean:
        categories = y_data.groupby('g', dropna=False, observed=True, sort=False)[list(names)].mean()
        labels = list(map(str, categories.index))
        y_data = categories.reset_index(drop=True)
        positions = np.arange(len(labels), dtype=float)
        group_indices = []
        dated = False
    else:
        from matplotlib.dates import date2num

        dated = (pd.api.types.is_datetime64_any_dtype(x_data.dtype)
                 or isinstance(x_data.dtype, pd.PeriodDtype))
        if dated:
            if isinstance(x_data.dtype, pd.PeriodDtype):
                x_data = x_data.dt.to_timestamp()
            positions = date2num(x_data.to_numpy())
        elif pd.api.types.is_numeric_dtype(x_data.dtype):
            positions = x_data.to_numpy(dtype=float, na_value=np.nan)
        else:
            codes, categories = pd.factorize(x_data, sort=False)
            positions = np.where(codes >= 0, codes, np.nan)
            labels = list(map(str, categories))
    y_data['x'] = positions
    y_data = y_data.loc[np.isfinite(y_data['x'])]
    groups = (y_data.groupby('g', dropna=False, observed=True, sort=False) if group_indices else [(None, y_data)])
    runs = []
    observed = 0
    for group_name, part in groups:
        if menu and wide_axes is None:
            # The existing menu line uses a mean for repeated X and ascending
            # X order; the workbench uses its original worksheet order.
            part = part.groupby('x', sort=True)[list(names)].mean().reset_index()
        columns = {key: _pack(part[key]) for key in names if part[key].notna().any()}
        if not columns:
            continue
        observed += sum(int(part[key].notna().sum()) for key in columns)
        label = str(group_name) if group_name is not None else ''
        run = dict(label=label, count=len(part), x=_pack(part['x']), values=columns)
        if menu_colors:
            if group_name not in menu_colors:
                raise ValueError('无法关联原折线的分组和颜色。')
            run['color'] = menu_colors[group_name]
        runs.append(run)
    if not runs or any(not any(key in run['values'] for run in runs) for key in names):
        raise ValueError('每个 Y 变量至少需要一个具有有效横轴值的观测。')
    style = {key: options[key] for key in (
        'title', 'legend', 'grid', 'xmin', 'xmax', 'xstep', 'logx', 'logy', 'linewidth',
        'markersize', 'marker', 'linestyle', 'colormap', 'alpha', 'fontsize', 'rotate',
        'showxlabels', 'showylabels', 'references', 'reference_labels', 'palette'
    ) if key in options}
    return dict(names=names, runs=runs, labels=labels, dated=bool(dated), options=style,
                order='menu' if menu else 'worksheet',
                **({'connect_valid': True} if single_menu or wide_axes is not None else {}),
                **({'categorical_x': True} if pd.api.types.is_bool_dtype(x_data.dtype) else {}),
                count=observed, xlabel=xlabel, settings=clean)


def read_line_chart(data):
    """Validate lightweight metadata and the shape of each stored vector."""
    try:
        names, runs, labels = data['names'], data['runs'], data['labels']
        bands = data.get('bands', [])
        if (not isinstance(names, dict) or not names
                or not all(type(k) is str and type(v) is str for k, v in names.items())
                or not isinstance(labels, list) or not all(type(label) is str for label in labels)
                or type(data['dated']) is not bool or type(data['xlabel']) is not str
                or not isinstance(data['options'], dict) or not isinstance(runs, list) or not runs
                or type(data.get('connect_valid', False)) is not bool
                or not isinstance(bands, list)
                or not all(isinstance(band, dict) and type(band.get('vertices')) is str
                           and ('series' not in band or band['series'] in names)
                           and isinstance(band.get('rgba'), list) and len(band['rgba']) == 4
                           and all(type(c) in (int, float) and 0 <= c <= 1 for c in band['rgba'])
                           for band in bands)
                or not all(isinstance(run, dict) and type(run['label']) is str and type(run['count']) is int
                           and run['count'] > 0 and isinstance(run['values'], dict) and run['values']
                           and ('color' not in run or (type(run['color']) is str and len(run['color']) == 7
                                and run['color'][0] == '#' and all(c in '0123456789abcdef' for c in run['color'][1:])))
                           and set(run['values']) <= set(names)
                           and all(type(item) is str and len(item) == ((run['count'] * 8 + 2) // 3) * 4
                                   for item in (run['x'], *run['values'].values())) for run in runs)):
            raise ValueError('无效的可编辑折线图。')
        axis_settings(data['settings'], names, logy=data['options'].get('logy', False))
    except (KeyError, TypeError) as error:
        raise ValueError('无效的可编辑折线图。') from error


def render_line(data, settings=None, display=None):
    from matplotlib import colormaps
    from matplotlib.collections import PolyCollection
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
    from matplotlib.figure import Figure
    from chart_style import apply_text_fonts, style_axes
    from project_results import matplotlib_line_style, matplotlib_marker
    from utilities import add_Y_refs

    options, names = data['options'], data['names']
    display = display or {}
    settings = axis_settings(data['settings'] if settings is None else settings, names,
                             logy=options.get('logy', False))
    assigned = settings['assignments']
    used = sorted(set(assigned.values()))
    figure = Figure(figsize=(max(9, 6 + 1.15 * (len(used) - 1)), 5.5), layout='constrained')
    main = figure.add_subplot()
    # Same right-spine spacing as the existing time-series chart.
    axes = {used[0]: main}
    if used[0] != 1:
        main.yaxis.tick_right()
        main.yaxis.set_label_position('right')
        main.spines['left'].set_visible(False)
    for position, axis in enumerate(used[1:], start=int(used[0] != 1)):
        axes[axis] = main.twinx()
        axes[axis].spines['right'].set_position(('outward', position * 70))
    if options.get('palette'):
        from seaborn import color_palette
        colors = color_palette(options['palette'], sum(len(run['values']) for run in data['runs']))
    else:
        cmap_name = options.get('colormap') or 'tab10'
        if cmap_name not in colormaps:
            raise ValueError('请选择有效的配色。')
        cmap = colormaps[cmap_name]
        count = sum(len(run['values']) for run in data['runs'])
        colors = cmap(np.linspace(0, 1, count)) if options.get('colormap') else [cmap(i % 10) for i in range(count)]
    lines = []
    axis_colors = {}
    for run in data['runs']:
        x = np.frombuffer(b64decode(run['x'], validate=True), dtype='<f8')
        for key, values in run['values'].items():
            name = names[key]
            label = f"{run['label']} · {name}" if run['label'] else name
            if len(used) > 1:
                label += f' · Y{assigned[key]}'
            local = {**display, **display.get('series_styles', {}).get(name, {})}
            y = np.frombuffer(b64decode(values, validate=True), dtype='<f8')
            # Seaborn's menu line joins the observed points. Leave the full
            # vector, including its missing Y values, intact for the mean.
            keep = np.isfinite(y) if data.get('connect_valid') else slice(None)
            line, = axes[assigned[key]].plot(
                x[keep], y[keep], label=label, color=local.get('color', run.get('color', colors[len(lines)])),
                linestyle=matplotlib_line_style(local.get('line_style', options.get('linestyle', '-'))),
                linewidth=local.get('line_width', options.get('linewidth', 1.5)),
                marker=matplotlib_marker(local.get('marker', options.get('marker', ''))),
                markersize=local.get('marker_size', options.get('markersize', 5)),
                alpha=local.get('opacity', options.get('alpha', .8)))
            lines.append(line)
            axis_colors.setdefault(assigned[key], []).append(line.get_color())
    main.set_title(display.get('title', options.get('title', '')))
    main.set_xlabel(display.get('xlabel', data['xlabel']))
    main.grid(display.get('grid', options.get('grid', False)))
    if options.get('references'):
        add_Y_refs(main, y_values=options['references'], label=options.get('reference_labels', False))
    for band in data.get('bands', []):
        vertices = np.frombuffer(b64decode(band['vertices'], validate=True), dtype='<f8').reshape(-1, 2)
        ax = axes[assigned[band['series']]] if 'series' in band else main
        ax.add_collection(PolyCollection([vertices], facecolors=[band['rgba']], edgecolors='none'))
    if data.get('line_guides'):
        from line_guides import draw_guides

        draw_guides(data, axes, lines)
    for axis, ax in axes.items():
        item = settings['axes'][str(axis)]
        title = item['title'] or ', '.join(names[key] for key in names if assigned[key] == axis)
        if len(used) > 1:
            title = f'Y{axis} · {title}'
        ax.set_ylabel(f"{title} ({item['unit']})" if item['unit'] else title)
        if options.get('logy'):
            ax.set_yscale('log')
        if item['min'] is not None or item['max'] is not None:
            ax.set_ylim(item['min'], item['max'])
        _step(ax.yaxis, ax.get_ylim(), item['step'])
        style_axes(ax)
        color = axis_colors[axis][0] if len(axis_colors[axis]) == 1 else '#303841'
        ax.yaxis.label.set_color(color)
        ax.tick_params(axis='y', colors=color, labelsize=options.get('fontsize', 10),
                       **{('labelleft' if axis == 1 else 'labelright'): options.get('showylabels', True)})
        ax.spines['left' if axis == 1 else 'right'].set_color(color)
    if data['dated']:
        locator = AutoDateLocator()
        main.xaxis.set_major_locator(locator)
        main.xaxis.set_major_formatter(ConciseDateFormatter(locator))
    elif data['labels']:
        pos = np.arange(len(data['labels']))
        step = max(1, math.ceil(len(pos) / 24))
        main.set_xticks(pos[::step], data['labels'][::step])
    xmin, xmax = display.get('x_min', options.get('xmin')), display.get('x_max', options.get('xmax'))
    if data.get('line_guides'):
        if xmin is not None and xmax is not None and xmin >= xmax:
            raise ValueError('横轴下限须小于上限。')
        if options.get('logx'):
            if any(bound is not None and bound <= 0 for bound in (xmin, xmax)):
                raise ValueError('对数坐标轴的范围须为正。')
            if options.get('xstep') is not None:
                raise ValueError('固定刻度间隔仅用于线性坐标轴。')
    if options.get('logx'):
        main.set_xscale('log')
    main.set_xlim(xmin, xmax)
    _step(main.xaxis, main.get_xlim(), options.get('xstep'))
    main.tick_params(axis='x', labelrotation=options.get('rotate', 0), labelsize=options.get('fontsize', 10),
                     labelbottom=options.get('showxlabels', True))
    if display.get('legend', options.get('legend', True)):
        main.legend(handles=lines)
    apply_text_fonts(figure)
    return figure


def _step(axis, limits, step):
    if step is not None:
        from matplotlib.ticker import MultipleLocator

        if step <= 0 or abs(limits[1] - limits[0]) / step > 200:
            raise ValueError('刻度过密，请增大间隔或缩小坐标轴范围。')
        axis.set_major_locator(MultipleLocator(step))
