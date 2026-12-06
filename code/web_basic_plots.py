"""工作区基本图形，复用原 Matplotlib 与 Seaborn 绘图。"""
from functools import partial


def _basic(frame, columns, options, emit, *, kind):
    import numpy as np
    import pandas as pd
    from chart_style import style_axes
    from matplotlib import colormaps
    from matplotlib.figure import Figure
    from pandastable_local.plot_data import dotplot, mesh_data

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
    from utilities import filter_voids, is_number, stack_df_num_cols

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
        fields = [x, y] + ([hue] if hue else [])
        rows = [(row[0], float(row[1]), *row[2:])
                for row in zip(*filter_voids([column.tolist() for column in series])) if is_number(row[1])]
        data = pd.DataFrame(rows, columns=fields)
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
              grid=options['grid'], palette=options['palette'] if hue is not None else None)
    emit(f'有效观测数：{len(data)}')
    return figure, dict(valid_count=len(data), groups=list(pd.unique(data[hue])) if hue else [])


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
    ANALYSES[kind] = dict(label=label, columns=roles, multiple_columns=multiple, parameters=[],
                          run_frame=partial(_basic, kind=kind), plot=lambda result, _: result[0],
                          statistics=lambda result: result[1])
for wide in (False, True):
    ANALYSES['line_wide' if wide else 'line'] = dict(
        label='多列折线图' if wide else '折线图',
        columns=['X 数据列', 'Y 数据列'] if wide else ['X 数据列', 'Y 数据列', '分组列'],
        optional_columns=0 if wide else 1, multiple_columns=wide, parameters=LINE_FIELDS,
        run=partial(_line, wide=wide), plot=lambda result, _: result[0], statistics=lambda result: result[1])
