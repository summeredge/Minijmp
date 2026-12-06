"""连接现有 PCA 统计结果、报告及图形。"""


def run(series, parameters, emit):
    import pandas as pd

    from pca_analysis import fit_pca

    names = [str(column.name) for column in series]
    frame = pd.concat([column.rename(name) for column, name in zip(series, names)], axis=1)
    options = {key: value for key, value in parameters.items() if key != 'chart'}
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
    figure = Figure(figsize=(8, 6))
    pca_plot(model, kind, figure, projection=projection)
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
                      plot=projection_plot, parameters=PCA['parameters'][-2:])
