"""工作区分布拟合与直方图，复用原分析和绘图入口。"""

DISTRIBUTIONS = [
    ('normal', 'Normal', '正态分布'),
    ('student_t', "Student's t", 'Student t 分布'),
    ('gamma', 'Gamma', 'Gamma 分布'),
    ('lognormal', 'Lognormal', '对数正态分布'),
    ('exponential', 'Exponential', '指数分布'),
    ('weibull', 'Weibull', 'Weibull 分布'),
]


def _compare(series, options, emit):
    from dist_fit import compare_dist
    from utilities import number_list

    selected = [name for key, name, _ in DISTRIBUTIONS if options[key]]
    if not selected:
        raise ValueError('请至少选择一种候选分布。')
    column, = series
    values = number_list(column, col_name=str(column.name), print_out=True, print_port=emit)
    if len(values) < 2:
        raise ValueError('分布拟合至少需要两个有效观测。')
    results = compare_dist(values, selected=selected, print_out=True, print_port=emit)
    failed = [name for name in selected if not any(name == item[0] for item in results)]
    return {
        'valid_count': len(values), 'excluded_count': len(column) - len(values), 'failed': failed,
        'fits': [dict(distribution=name, parameters=fit['fits'], aicc=score[1], bic=score[2],
                      minus_twice_log_likelihood=score[0], aicc_weight=weight)
                 for name, score, fit, weight in results],
    }


def _histogram(series, options, emit):
    import pandas as pd
    from dist_fit import compare_dist
    from matplotlib.figure import Figure
    from sb_histo import histo_n_fit
    from utilities import number_list

    column, = series
    values = number_list(column, col_name=str(column.name), print_out=True, print_port=emit)
    if not values:
        raise ValueError('没有可供绘图的数值观测值。')
    fit = None
    if options['distribution'] != '无':
        fitted = compare_dist(values, selected=[options['distribution']], print_out=True, print_port=emit)
        if fitted:
            fit = fitted[0][2]
    bins, width = options['bins'], options['binwidth']
    lower, upper = options['x_min'], options['x_max']
    if bins is not None and (bins < 1 or bins != int(bins)):
        raise ValueError('直方图组数须为正整数。')
    if width is not None and width <= 0:
        raise ValueError('直方图组距须为正数。')
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('横轴下限须小于上限。')
    figure = Figure(figsize=(10, 6), layout='constrained')
    histo_n_fit(df=pd.DataFrame({'values': values}), xkey='values',
                xlabel=options['xlabel'] or str(column.name), x_min=lower, x_max=upper,
                bins='auto' if bins is None else int(bins), binwidth=width,
                stat=options['stat'], rv=fit['rv'] if fit else None, ax=figure.add_subplot(),
                legend=options['legend'], grid=options['grid'], ax_margin=options['margin'])
    return figure, dict(valid_count=len(values), excluded_count=len(column) - len(values),
                        fitted_parameters=fit['fits'] if fit else None)


def _normal_probability(series, _options, emit):
    from chart_style import style_axes
    from matplotlib.figure import Figure
    from scipy.stats import probplot
    from utilities import number_list

    column, = series
    values = number_list(column, col_name=str(column.name), print_out=True, print_port=emit)
    if len(values) < 2:
        raise ValueError('正态 QQ 图至少需要两个有效观测。')
    figure = Figure(figsize=(9, 6), layout='constrained')
    ax = figure.add_subplot()
    (theoretical, ordered), (slope, intercept, correlation) = probplot(values, dist='norm', plot=ax)
    ax.set_xlabel('Theoretical quantiles')
    ax.set_ylabel(str(column.name))
    style_axes(ax)
    return figure, dict(theoretical=theoretical, ordered=ordered, slope=slope,
                        intercept=intercept, correlation=correlation)


ANALYSES = {
    'fit_distributions': dict(label='分布拟合与比较', columns=['数据列'], run=_compare, parameters=[
        dict(id=key, label=label, type='boolean', default=False) for key, _, label in DISTRIBUTIONS
    ]),
    'histogram': dict(label='单列直方图', columns=['数据列'], run=_histogram,
                      plot=lambda result, _: result[0], statistics=lambda result: result[1], parameters=[
        dict(id='stat', label='频数尺度', type='select', default='count',
             choices=['count', 'frequency', 'proportion', 'percent', 'density']),
        dict(id='distribution', label='拟合分布', type='select', default='无',
             choices=['无', *[name for _, name, _ in DISTRIBUTIONS]]),
        dict(id='bins', label='组数（空白自动）', type='number', default=None),
        dict(id='binwidth', label='组距（空白自动）', type='number', default=None),
        dict(id='xlabel', label='横轴名称', type='text', default=''),
        dict(id='x_min', label='横轴下限', type='number', default=None),
        dict(id='x_max', label='横轴上限', type='number', default=None),
        dict(id='margin', label='横轴留白比例', type='number', default=.1),
        dict(id='legend', label='图例', type='boolean', default=False),
        dict(id='grid', label='网格线', type='boolean', default=False),
    ]),
    'normal_probability_plot': dict(label='正态 QQ 图', columns=['数据列'], run=_normal_probability,
                                    plot=lambda result, _: result[0], statistics=lambda result: result[1],
                                    parameters=[]),
}
