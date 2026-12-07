"""将现有时序核心接入桌面和 MCP 的工作区分析协议。"""
from functools import partial


def run(series, parameters, emit, *, dated):
    import pandas as pd

    from time_series_analysis import analyze_time_series
    from time_series_report import report_table

    data = pd.concat([column.rename(i) for i, column in enumerate(series)], axis=1)
    other = (2 if dated else 1) if len(series) > (2 if dated else 1) else None
    options = dict(parameters)
    options.pop('chart')
    options['arima_boxcox'] = options['arima_boxcox'] or None
    if options['analysis'] not in ('correlation', 'all'):
        other = None
    for name in ('order', 'seasonal_order'):
        try:
            options[name] = tuple(int(value.strip()) for value in options[name].split(','))
        except ValueError as exc:
            raise ValueError('模型阶数需要用英文逗号分隔的整数。') from exc
    for name in ('lags', 'period', 'forecast_steps', 'window', 'origin'):
        value = options[name]
        if value is not None:
            if int(value) != value:
                raise ValueError(f'{name} 必须为整数。')
            options[name] = int(value)
    result = analyze_time_series(data, 0, time=1 if dated else None, other=other, **options)
    for note in result.notes:
        emit(note)
    for key, frame in result.tables.items():
        if not frame.empty:
            emit(report_table(key, frame))
    return {'tables': result.tables, 'notes': result.notes, 'series': result.series}


def plot(result, options, *, on_pick=None):
    from types import SimpleNamespace
    from matplotlib.figure import Figure

    from time_series_analysis_plots import time_series_analysis_plot

    kind = options.get('chart', 'series')
    if kind == '无':
        return None
    figure = Figure(figsize=(9, 6))
    time_series_analysis_plot(SimpleNamespace(**result), kind, figure, on_pick=on_pick)
    return figure


def field(id, label, kind, default, **extra):
    return dict(id=id, label=label, type=kind, default=default, **extra)


PARAMETERS = [
    field('analysis', '分析方法', 'select', 'all', choices=[
        'all', 'correlation', 'decomposition', 'stationarity', 'ARIMA', 'SARIMA',
        'auto_arima', 'moving_average', 'single_exponential', 'double_exponential', 'winters']),
    field('interval', '采样间隔', 'text', '1s'),
    field('missing', '缺失值', 'select', 'error', choices=['error', 'drop']),
    field('duplicates', '重复时间', 'select', 'error', choices=['error', 'first', 'last', 'mean']),
    field('irregular', '不规则时间', 'select', 'error', choices=['error', 'sequence']),
    field('lags', '最大滞后阶数', 'number', 20),
    field('period', '周期', 'number', None),
    field('decomposition', '季节分解', 'select', 'additive', choices=['additive', 'multiplicative']),
    field('order', 'ARIMA 阶数 (p,d,q)', 'text', '1,0,0'),
    field('seasonal_order', '季节阶数 (P,D,Q,s)', 'text', '0,0,0,0'),
    field('forecast_steps', '预测步数', 'number', 10),
    field('alpha', '显著性水平', 'number', .05),
    field('window', '移动平均窗口', 'number', 3),
    field('level_weight', '水平权重', 'number', .2),
    field('trend_weight', '趋势权重', 'number', .2),
    field('seasonal_weight', '季节权重', 'number', .2),
    field('centered', '居中移动平均', 'boolean', False),
    field('smoothing_interval', '平滑预测区间', 'boolean', False),
    field('origin', '预测起点', 'number', None),
    field('winters_init', 'Winters 初始化', 'select', 'two_cycle', choices=['two_cycle', 'regression']),
    field('arima_criterion', 'ARIMA 比较准则', 'select', 'AICc', choices=['AICc', 'AIC', 'BIC']),
    field('arima_constant', 'ARIMA 常数项', 'select', 'default', choices=['default', 'search', 'include', 'exclude']),
    field('arima_boxcox', '自动 ARIMA Box–Cox', 'text', None),
    field('chart', '图表', 'select', 'series', choices=[
        'series', 'acf', 'pacf', 'ccf', 'trend', 'decomposition', 'residual',
        'residual_qq', 'forecast', 'smoothing', '无']),
]

ANALYSES = {
    'time_series': dict(label='时间序列分析', columns=['观测列', '配对列'],
                        optional_columns=1, parameters=PARAMETERS,
                        run=partial(run, dated=False), plot=plot, pickable=True),
    'dated_time_series': dict(label='按日期分析时间序列', columns=['观测列', '日期时间列', '配对列'],
                              optional_columns=1, parameters=PARAMETERS,
                              run=partial(run, dated=True), plot=plot, pickable=True),
}
