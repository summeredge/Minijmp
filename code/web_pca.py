"""连接现有 PCA 统计结果、报告及图形。"""


def run(series, parameters, emit):
    import pandas as pd

    from pca_analysis import fit_pca
    from pca_report import report_table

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
    for note in model.training.notes:
        emit(note)
    tables = model.tables | model.training.tables
    for key, table in tables.items():
        if not table.empty:
            emit(report_table(key, table))
    return model


def statistics(model):
    return {'n_components': model.n_components, 'tables': model.tables | model.training.tables,
            'notes': model.training.notes}


def plot(model, options):
    from matplotlib.figure import Figure

    from pca_plots import pca_plot

    kind = options.get('chart', 'auto')
    if kind == '无':
        return None
    if kind == 'auto':
        kind = 'score' if model.n_components > 1 else 'scree'
    figure = Figure(figsize=(8, 6))
    pca_plot(model, kind, figure)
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
