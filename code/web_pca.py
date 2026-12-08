"""连接现有 PCA 统计结果、报告及图形。"""


def run(series, parameters, emit):
    import pandas as pd

    from pca_analysis import fit_pca

    names = [str(column.name) for column in series]
    frame = pd.concat([column.rename(name) for column, name in zip(series, names)], axis=1)
    options = {key: value for key, value in parameters.items()
               if key not in ('chart', 'pc_x', 'pc_y', 'confidence')}
    for name in ('n_components', 'cv_folds'):
        value = options[name]
        if value is not None:
            if int(value) != value:
                raise ValueError(f'{name} 必须为整数。')
            options[name] = int(value)
    model = fit_pca(frame, names, **options)
    _report(model, model.training, emit)
    return model


def statistics(model):
    return {'n_components': model.n_components, 'tables': model.tables | model.training.tables,
            'notes': model.training.notes}


def plot(model, options, projection=None):
    from matplotlib.figure import Figure

    from pca_plots import pca_plot

    kind = options.get('chart', 'auto')
    if kind == '无':
        return None
    if kind == 'auto':
        kind = 'score' if model.n_components > 1 else 'scree'
    components = (options.get('pc_x', 1), options.get('pc_y', 2))
    if kind in ('score', 'loading', 'biplot'):
        if any(value != int(value) for value in components):
            raise ValueError('主成分编号必须为整数。')
        components = tuple(map(int, components))
    figure = Figure(figsize=(8, 6))
    pca_plot(model, kind, figure, projection=projection, components=components,
             confidence=float(options.get('confidence', '.95')), labels=options.get('labels'))
    return figure


PCA = dict(label='主成分分析', columns=['变量'], multiple_columns=True, run=run,
           statistics=statistics, plot=plot, parameters=[
    dict(id='n_components', label='主成分数（空白时自动选择）', type='number', default=None),
    dict(id='scaling', label='预处理', type='select', default='autoscale', choices=['autoscale', 'center', 'none']),
    dict(id='variance', label='累计解释方差目标', type='number', default=.95),
    dict(id='cv_folds', label='交叉验证折数', type='number', default=0),
    dict(id='missing', label='缺失值', type='select', default='error', choices=['error', 'drop']),
    dict(id='chart', label='图表', type='select', default='auto',
         choices=['auto', 'score', 'loading', 'biplot', 'scree', 'cumulative', 't2', 'q', '无']),
    dict(id='pc_x', label='横轴主成分', type='number', default=1,
         visible_when=dict(parameter='chart', values=['auto', 'score', 'loading', 'biplot'])),
    dict(id='pc_y', label='纵轴主成分', type='number', default=2,
         visible_when=dict(parameter='chart', values=['auto', 'score', 'loading', 'biplot'])),
    dict(id='confidence', label='轮廓覆盖率', type='select', default='0.95', choices=['0.95', '0.99'],
         visible_when=dict(parameter='chart', values=['auto', 'score', 'biplot', 't2', 'q'])),
])


def _report(model, projection, emit):
    from pca_report import report_table

    for note in projection.notes:
        emit(note)
    for key, table in (model.tables | projection.tables).items():
        if not table.empty:
            emit(report_table(key, table))


def project(model, frame, options, emit):
    projection = model.project(frame, missing=options['missing'])
    _report(model, projection, emit)
    return model, projection


def projection_statistics(result):
    model, projection = result
    return dict(n_components=model.n_components, tables=model.tables | projection.tables,
                notes=projection.notes)


def projection_plot(result, options):
    model, projection = result
    return plot(model, options, projection)


PCA_PROJECTION = dict(label='PCA 新样本投影', columns=[], statistics=projection_statistics,
                      plot=projection_plot, parameters=PCA['parameters'][4:])


def score_coordinates(model, data, dimensions):
    if (not isinstance(dimensions, list) or len(dimensions) != 2
            or any(type(value) is not int or value < 1 or value > model.n_components for value in dimensions)
            or dimensions[0] == dimensions[1]):
        raise ValueError('请选择两个不同的保留主成分。')
    xy = data.scores[:, [value - 1 for value in dimensions]]
    return xy


def exploration_chart(model, frame, options):
    from base64 import b64encode

    data = model.training if frame is None else model.project(frame, missing=options['missing'])
    xy = score_coordinates(model, data, options['components'])
    first, second = options['components']
    return dict(points=b64encode(xy.astype('<f8', copy=False).tobytes()).decode('ascii'),
                count=len(xy), x_label=f'PC{first}', y_label=f'PC{second}',
                source_rows=b64encode(data.source.source_row.to_numpy(dtype='<u4').tobytes()).decode('ascii'))


def explore(model, frame, options, emit):
    import json

    import numpy as np
    import pandas as pd
    from matplotlib.figure import Figure

    from pca_analysis import selection_mask
    from pca_plots import pca_plot
    from pca_report import report_table

    config = json.loads(options['selection'])
    data = model.training if config.get('training', True) else model.project(frame, missing=options['missing'])
    kind = options['kind']
    figure = Figure(figsize=(8, 6))
    if kind == 'compare':
        groups = {}
        selections = {name: config.get(name) for name in ('A', 'B')}
        if any(not isinstance(selection, (list, dict)) for selection in selections.values()):
            raise ValueError('请提供 A、B 两组的样本位置或选区边界。')
        xy = (score_coordinates(model, data, config.get('components', [1, 2]))
              if any(isinstance(selection, dict) for selection in selections.values()) else None)
        for name, selection in selections.items():
            if isinstance(selection, list):
                groups[name] = selection
            else:
                groups[name] = np.flatnonzero(selection_mask(xy, selection.get('bounds'),
                                                           selection.get('geometry', 'rectangle'))).tolist()
        table = model.compare_groups(groups['A'], groups['B'], projection=data)
        rows = pd.concat([data.source.iloc[positions].assign(group=name)
                          for name, positions in groups.items()], ignore_index=True)
        tables = {'selection': rows[['group', 'source_row', 'source_index']], 'groups': table}
        pca_plot(model, 'compare_contribution', figure, projection=data, groups=groups,
                 variable=options['statistic'])
    elif kind == 'variable':
        pca_plot(model, 'single_variable', figure, projection=data, variable=options['variable'])
        column = list(model.columns).index(options['variable'])
        tables = {'contribution': data.source.assign(contribution=data.residuals[:, column] ** 2)}
    else:
        row = config.get('row', 1)
        if type(row) is not int or row < 1:
            raise ValueError('样本位置必须为从 1 开始的整数。')
        table = model.contributions(row - 1, options['statistic'], data)
        emit(f"来源行号 {data.source.iloc[row - 1].source_row}")
        tables = {'contribution': table}
        pca_plot(model, 'contribution_' + options['statistic'], figure, projection=data, contribution_row=row - 1)
    for key, table in tables.items():
        emit(report_table(key, table))
    return dict(figure=figure, tables=tables)


PCA_EXPLORATION = dict(
    label='PCA 样本探索', columns=[], statistics=lambda result: dict(tables=result['tables']),
    plot=lambda result, _: result['figure'],
    parameters=[
        dict(id='kind', label='操作', type='select', default='sample', choices=['sample', 'compare', 'variable']),
        dict(id='statistic', label='贡献指标', type='select', default='q', choices=['q', 't2']),
        dict(id='variable', label='变量', type='text', default=''),
        dict(id='selection', label='样本与选区', type='text', default='{}'),
        PCA['parameters'][-2],
    ],
)
