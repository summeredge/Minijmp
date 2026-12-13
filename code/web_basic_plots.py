"""工作区基本图形，复用原 Matplotlib 与 Seaborn 绘图。"""
from functools import partial

from distribution_plots import BOX_FIELDS as BOX_DISPLAY
from comparison_plots import BAR_FIELDS, MATRIX_FIELDS


def _basic(frame, columns, options, emit, *, kind):
    import numpy as np
    import pandas as pd
    from chart_style import style_axes
    from matplotlib import colormaps
    from matplotlib.figure import Figure
    from worksheet_core.plot_data import dotplot, mesh_data

    data = frame.loc[:, columns].apply(pd.to_numeric, errors='raise').astype(float)
    data = data.replace([np.inf, -np.inf], np.nan)
    keep = data.notna().all(axis=1)
    if kind == 'dotplot':
        if data.notna().sum().eq(0).any():
            raise ValueError('每个数值列至少需要一个有限数值。')
    else:
        data = data.loc[keep]
    if data.empty:
        raise ValueError('没有可绘制的完整有限数值行。')
    labels = options.get('labels')
    if labels:
        if labels not in frame.columns or labels in columns:
            raise ValueError('标签列必须是所选数值列之外的有效列。')
        data.index = frame.loc[keep, labels].fillna('').astype(str).to_numpy()
    figure = Figure(figsize=(10, 6), layout='constrained')
    ax = figure.add_subplot(projection='3d' if kind in ('scatter3d', 'surface') else None)
    if kind == 'pie':
        if data.lt(0).any().any() or data.sum().iloc[0] <= 0:
            raise ValueError('饼图数值必须非负，且合计大于零。')
        data.iloc[:, 0].plot.pie(ax=ax, autopct='%1.1f%%')
    elif kind in ('bar', 'area'):
        data.plot(kind='barh' if options.get('horizontal') else kind, ax=ax, stacked=False)
    elif kind == 'scatter_matrix':
        if data.shape[1] < 2 or len(data) < 2 or data.nunique().lt(2).any():
            raise ValueError('矩阵图至少需要两列，每列至少需要两个不同数值。')
        pd.plotting.scatter_matrix(data, ax=ax, diagonal='hist', marker='o')
    elif kind == 'dotplot':
        dotplot(data, ax, {'marker': 'o', 'colormap': 'Spectral', 'ms': 5,
                           'linewidth': 1, 'alpha': .9, 'logy': False})
    elif kind == 'scatter3d':
        ax.scatter(*data.to_numpy().T, color=colormaps['Spectral'](2 / 3),
                   edgecolor='black', linewidth=1, alpha=.9, marker='o', s=30, label=str(columns[2]))
        ax.legend()
    else:
        x, y, z = mesh_data(*data.to_numpy().T)
        artist = (ax.contourf(x, y, z, 15, cmap='Spectral') if kind == 'contour'
                  else ax.plot_surface(x, y, z, cmap='Spectral'))
        figure.colorbar(artist, ax=ax)
    if kind in ('contour', 'scatter3d', 'surface'):
        ax.set(xlabel=str(columns[0]), ylabel=str(columns[1]))
        if kind != 'contour':
            ax.set_zlabel(str(columns[2]))
    for axis in figure.axes:
        style_axes(axis)
    emit(f'有效观测数：{len(data)}')
    return figure, dict(data=data, labels=data.index.tolist(), valid_count=len(data))


def _line(series, options, emit, *, wide):
    import pandas as pd
    from matplotlib.figure import Figure
    from sb_misc import line_plot
    from utilities import stack_df_num_cols

    if wide:
        series = [column.rename(str(column.name)) for column in series]
        frame = pd.concat(series, axis=1)
        if not frame.columns.is_unique:
            raise ValueError('请选择名称不同的工作表列。')
        x = frame.columns[0]
        if x in ('Values', 'Labels'):
            key = next(f'X {i}' for i in range(len(frame.columns)) if f'X {i}' not in frame.columns)
            frame = frame.rename(columns={x: key})
            x = key
        data = stack_df_num_cols(frame, list(frame.columns[1:]), x=x)
        y, hue = 'Values', 'Labels'
    else:
        hue = '组' if len(series) == 3 else None
        x, y = 'X', 'Y'
        from line_axes import menu_line_inputs

        source, data, levels = menu_line_inputs(series)
    if data.empty:
        raise ValueError('没有可绘制的有效观测。')
    figure = Figure(figsize=(10, 6), layout='constrained')
    lower, upper = options['y_min'], options['y_max']
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('纵轴下限须小于上限。')
    line_plot(data=data, x=x, y=y, hue=hue, xlabel=options['xlabel'] or str(series[0].name),
              ylabel=options['ylabel'] or (y if wide else str(series[1].name)),
              y_min=lower, y_max=upper, ax=figure.add_subplot(), y_ref=options['references'],
              show_y_ref_label=options['reference_labels'], legend='auto' if options['legend'] else False,
              grid=options['grid'], palette=options['palette'] if hue is not None else None,
              seed=options.get('seed'), hue_order=levels if hue and not wide else None)
    emit(f'有效观测数：{len(data)}')
    if wide:
        return figure, dict(valid_count=len(data), groups=list(pd.unique(data[hue])))
    groups = data.loc[~data[hue].duplicated(), '原组'].tolist() if hue else []
    stats = dict(valid_count=len(data), groups=groups)
    # Use the same explicit hue identities to pair each observed line with
    # its actual color. Legend handles and references follow the data lines.
    from matplotlib.colors import to_hex

    colors = {key: to_hex(line.get_color()) for key, line in zip(levels, figure.axes[0].lines)}
    return figure, stats, (source, data, colors)


LABELS = dict(id='labels', label='标签列名称（默认行索引）', type='text', default=None)
LINE_FIELDS = [
    dict(id='xlabel', label='横轴名称', type='text', default=''),
    dict(id='ylabel', label='纵轴名称', type='text', default=''),
    dict(id='y_min', label='纵轴下限', type='number', default=None),
    dict(id='y_max', label='纵轴上限', type='number', default=None),
    dict(id='references', label='纵轴参考线', type='text', default=''),
    dict(id='reference_labels', label='显示参考线标签', type='boolean', default=False),
    dict(id='legend', label='图例', type='boolean', default=True),
    dict(id='grid', label='网格线', type='boolean', default=False),
    dict(id='palette', label='配色', type='text', default='deep'),
]


ANALYSES = {}
for kind, label in [('bar', '条形图'), ('area', '区域图'), ('pie', '饼图')]:
    fields = [LABELS]
    if kind == 'bar':
        fields.append(dict(id='horizontal', label='水平条形', type='boolean', default=False))
        fields.extend(BAR_FIELDS)
    ANALYSES[kind] = dict(label=label, columns=['数值列'], multiple_columns=kind != 'pie', parameters=fields,
                          run_frame=partial(_basic, kind=kind), plot=lambda result, _: result[0],
                          statistics=lambda result: result[1])
for kind, label, roles, multiple in [
    ('dotplot', '点图', ['数值列'], True),
    ('scatter_matrix', '散点矩阵', ['数值列'], True),
    ('contour', '等值线图', ['X 数据列', 'Y 数据列', 'Z 数据列'], False),
    ('scatter3d', '三维散点图', ['X 数据列', 'Y 数据列', 'Z 数据列'], False),
    ('surface', '三维曲面图', ['X 数据列', 'Y 数据列', 'Z 数据列'], False),
]:
    ANALYSES[kind] = dict(label=label, columns=roles, multiple_columns=multiple,
                          parameters=MATRIX_FIELDS if kind == 'scatter_matrix' else [],
                          run_frame=partial(_basic, kind=kind), plot=lambda result, _: result[0],
                          statistics=lambda result: result[1])
for wide in (False, True):
    ANALYSES['line_wide' if wide else 'line'] = dict(
        label='多列折线图' if wide else '折线图',
        columns=['X 数据列', 'Y 数据列'] if wide else ['X 数据列', 'Y 数据列', '分组列'],
        optional_columns=0 if wide else 1, multiple_columns=wide, parameters=LINE_FIELDS,
        run=partial(_line, wide=wide), plot=lambda result, _: result[0], statistics=lambda result: result[1])


def _categorical(series, options, emit, *, kind, wide, hue_only=False):
    from distribution_plots import box_positions, box_notes, whiskers
    import pandas as pd
    from matplotlib.figure import Figure
    from sb_boxplot import multi_boxplot, single_boxplot
    from sb_misc import count_plot
    from utilities import filter_voids, is_number, stack_df_num_cols

    value, group, sub = '值', None, None
    if wide:
        columns = [str(column.name) for column in series]
        if len(set(columns)) != len(columns):
            raise ValueError('请选择名称不同的工作表列。')
        frame = pd.concat([column.rename(name) for column, name in zip(series, columns)], axis=1)
        data = stack_df_num_cols(frame, columns)
        value, group = 'Values', 'Labels'
    else:
        flags = ['值', '子组'] if hue_only else ['值', '组', '子组'][:len(series)]
        group = '组' if '组' in flags else None
        sub = '子组' if '子组' in flags else None
        rows = list(zip(*filter_voids([column.tolist() for column in series])))
        if kind == 'box':
            rows = [(float(row[0]), *row[1:]) for row in rows if is_number(row[0])]
        data = pd.DataFrame(rows, columns=flags)
    if data.empty:
        raise ValueError('没有可绘制的有效观测。')
    lower, upper = options['y_min'], options['y_max']
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('纵轴下限须小于上限。')
    figure = Figure(figsize=(10, 6), layout='constrained')
    common = dict(data=data, ax=figure.add_subplot(), y_min=lower, y_max=upper,
                  legend='auto' if options['legend'] else False, grid=options['grid'],
                  y_ref=options['references'], show_y_ref_label=options['reference_labels'])
    if kind == 'count':
        count_plot(x=value, hue=group, stat=options['stat'], palette=options['palette'] if group else None,
                   xlabel=options['xlabel'] or str(series[0].name),
                   ylabel=options['ylabel'] or None, **common)
        counts = data.groupby([value, group] if group else [value], sort=False, observed=True).size()
        statistics = {'frequency': counts.rename('频数').reset_index()}
    else:
        whis = whiskers(options['whiskers'])
        if options['log_y'] and ((data[value] <= 0).any() or any(
                bound is not None and bound <= 0 for bound in (lower, upper))):
            raise ValueError('对数纵轴的样本和坐标范围须为正数。')
        if not 0 <= options['gap'] < 1:
            raise ValueError('箱体间距须大于等于 0 且小于 1。')
        stats, dots, order, hue_order = box_positions(data, value, group, sub, options)
        if group:
            common['order'] = order
        if sub:
            common['hue_order'] = hue_order
        if options['hide_outliers'] and (options['swarm'] or options['swarm_only']):
            common['swarm_data'] = dots
        hide_box = options['swarm_only']
        kwargs = dict(x=group, y=value, xlabel=options['xlabel'] or
                      ('Labels' if wide else str(series[1].name) if group else None),
                      ylabel=options['ylabel'] or ('Values' if wide else str(series[0].name)),
                      whis=whis, fliersize=0 if options['hide_outliers'] else None,
                      add_swarm=hide_box or options['swarm'], hide_box=hide_box,
                      log_scale=(False, options['log_y']), native_scale=options['native_scale'], gap=options['gap'])
        if wide:
            single_boxplot(**kwargs, **common)
        else:
            multi_boxplot(**kwargs, hue=sub, palette=options['palette'] if sub else None,
                          swarm_size=options['swarm_size'] if options['swarm_size'] > 0 else 5,
                          swarm_dodge=options['dodge'], **common)
        box_notes(common['ax'], stats, options, emit)
        statistics = {'groups': list(pd.unique(data[group])) if group else []}
    count = len(data)
    emit(f'有效观测数：{count}')
    return figure, dict(valid_count=count, **statistics)


BOX_FIELDS = [
    *BOX_DISPLAY,
    dict(id='swarm', label='显示蜂群散点', type='boolean', default=False),
    dict(id='swarm_only', label='仅显示蜂群散点', type='boolean', default=False),
    dict(id='hide_outliers', label='隐藏异常值', type='boolean', default=False),
    dict(id='log_y', label='纵轴对数刻度', type='boolean', default=False),
    dict(id='native_scale', label='保留横轴原始刻度', type='boolean', default=False),
    dict(id='whiskers', label='须长度或百分位数对', type='text', default='1.5'),
    dict(id='gap', label='箱体间距比例', type='number', default=.1),
]
for kind, label in [('box', '箱线图'), ('count', '计数图')]:
    for wide in (False, True):
        roles = ['数据列'] if wide else ['数据列', '分组列']
        fields = [dict(field, default=False) if field['id'] == 'legend' else field for field in LINE_FIELDS]
        if kind == 'box':
            fields += BOX_FIELDS
            if wide:
                fields = [field for field in fields if field['id'] != 'palette']
            else:
                roles.append('子分组列')
                fields += [dict(id='swarm_size', label='蜂群点大小', type='number', default=5),
                           dict(id='dodge', label='分开显示各子组', type='boolean', default=True)]
        else:
            fields.extend(BAR_FIELDS)
            fields.append(dict(id='stat', label='计数尺度', type='select', default='count',
                               choices=['count', 'probability', 'proportion', 'percent']))
        ANALYSES[kind + ('_wide' if wide else '_grouped')] = dict(
            label=('多列' if wide else '分组') + label, columns=roles, optional_columns=len(roles) - 1,
            multiple_columns=wide, parameters=fields,
            run=partial(_categorical, kind=kind, wide=wide),
            plot=lambda result, _: result[0], statistics=lambda result: result[1])

ANALYSES['box_hue'] = dict(ANALYSES['box_grouped'], label='按颜色分组的箱线图',
                          columns=['数据列', '子分组列'], optional_columns=0,
                          run=partial(_categorical, kind='box', wide=False, hue_only=True))


def _trend(frame, columns, parameters, emit):
    import json
    import numpy as np
    import pandas as pd
    from time_series import axis_assignments, default_time_column, prepare_time_series

    options = dict(parameters)
    time_column = options.pop('time_column') or None
    if options.pop('sample_order'):
        time_column = None
    elif time_column is not None:
        matches = [column for column in frame.columns if str(column) == time_column]
        if len(matches) != 1:
            raise ValueError('请选择唯一的时间列名称。')
        time_column = matches[0]
    elif frame.columns.is_unique:
        time_column = default_time_column(frame)

    def mapping(key):
        text = options.pop(key)
        try:
            data = json.loads(text) if text else {}
        except ValueError as exc:
            raise ValueError('坐标轴设置须为 JSON 对象。') from exc
        if not isinstance(data, dict):
            raise ValueError('坐标轴设置须为 JSON 对象。')
        return data

    applied = mapping('assignments')
    assignments = axis_assignments(columns, {column: applied[str(column)] for column in columns
                                             if str(column) in applied}, options['mode'])
    label_map = mapping('ylabels')
    ylabels = {axis: str(label_map[str(axis)]) for axis in set(assignments.values())
               if str(axis) in label_map}
    prepared = prepare_time_series(frame, columns, time_column)
    if time_column is None:
        source_rows = np.arange(1, len(frame) + 1, dtype='<u4')
    else:
        from time_series import time_values

        source_rows = np.argsort(time_values(frame[time_column]).to_numpy(), kind='stable') + 1
    gaps = {str(column): int(pd.isna(values).sum()) for column, values in prepared[1].items()}
    emit(f'观测数：{len(prepared[0])}；曲线缺口：{sum(gaps.values())}。')
    return dict(frame=frame, columns=columns, time_column=time_column, assignments=assignments,
                ylabels=ylabels, prepared=prepared, gaps=gaps, source_rows=source_rows, **options)


def _trend_plot(result, _options):
    from matplotlib.figure import Figure
    from time_series import time_series_plot

    figure = Figure(figsize=(10, 6), layout='constrained')
    time_series_plot(figure, result['frame'], result['columns'], result['time_column'],
                     result['assignments'], result['mode'], result['title'], result['xlabel'],
                     result['ylabels'], result['legend'], result['grid'], prepared=result['prepared'])
    return figure


def _trend_statistics(result):
    x, readings = result['prepared']
    return dict(x=x.tolist() if result['time_column'] is None else [str(value) for value in x],
                readings=readings, gaps=result['gaps'], axes=result['assignments'])


def trend_chart_data(result):
    from base64 import b64encode

    import numpy as np
    import pandas as pd

    x, readings = result['prepared']
    dated = result['time_column'] is not None
    if dated:
        times = pd.DatetimeIndex(x)
        factors = {'s': 1000., 'ms': 1., 'us': .001, 'ns': .000001}
        x = times.asi8.astype(float) * factors[times.unit]
    columns = result['columns']
    assigned = result['assignments']
    used = sorted(set(assigned.values()))
    points = np.empty((len(x), len(columns) + 1), dtype='<f8')
    points[:, 0] = x
    for i, column in enumerate(columns, start=1):
        points[:, i] = pd.Series(readings[column], copy=False).to_numpy(dtype=float, na_value=np.nan)
    return dict(data=b64encode(points.tobytes()).decode('ascii'), count=len(x), dated=dated,
                # Series use compact ECharts indexes; retain sparse user IDs (e.g. Y1/Y3).
                **({'axis_ids': used} if used != list(range(1, len(used) + 1)) else {}),
                source_rows=b64encode(result['source_rows'].astype('<u4', copy=False).tobytes()).decode('ascii'),
                title=result['title'], xlabel=result['xlabel'] or
                (str(result['time_column']) if dated else '样本序号'),
                legend=result['legend'], grid=result['grid'],
                series=[dict(name=str(column), axis=used.index(assigned[column])) for column in columns],
                axes=[result['ylabels'].get(axis) or ', '.join(str(column) for column in columns
                                                              if assigned[column] == axis) for axis in used])


ANALYSES['time_trend'] = dict(
    label='时间序列图', columns=['Y 数值列'], multiple_columns=True,
    run_frame=_trend, statistics=_trend_statistics, plot=_trend_plot, parameters=[
        dict(id='time_column', label='时间列名称（留空自动识别）', type='text', default=None),
        dict(id='sample_order', label='使用样本序号', type='boolean', default=False),
        dict(id='mode', label='纵轴模式', type='select', default='单 Y 轴',
             choices=['单 Y 轴', '双 Y 轴', '多 Y 轴']),
        dict(id='assignments', label='列名与纵轴编号（JSON）', type='text', default=None),
        dict(id='ylabels', label='纵轴编号与标题（JSON）', type='text', default=None),
        dict(id='title', label='图形标题', type='text', default=''),
        dict(id='xlabel', label='横轴名称', type='text', default=''),
        dict(id='legend', label='图例', type='boolean', default=True),
        dict(id='grid', label='网格线', type='boolean', default=True),
    ])
