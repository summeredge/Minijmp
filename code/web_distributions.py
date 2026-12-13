"""工作区分布拟合与直方图，复用原分析和绘图入口。"""
from functools import partial

from distribution_plots import HIST_FIELDS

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
    from matplotlib.figure import Figure
    from sb_histo import histo_n_fit, add_fig_legend_best_loc
    from distribution_plots import edges_for, fit_histogram, histogram_note
    from utilities import number_list

    column, = series
    values = number_list(column, col_name=str(column.name), print_out=True, print_port=emit)
    if not values:
        raise ValueError('没有可供绘图的数值观测值。')
    settings = _histogram_settings(options)
    edges = edges_for(values, options['bins'], options['binwidth'])
    fit = fit_histogram(values, options['distribution'], emit)
    figure = Figure(figsize=(10, 6), layout='constrained')
    ax = figure.add_subplot()
    if options['binwidth'] is not None:
        settings.update(bins=edges.tolist(), binwidth=None)
    if min(values) == max(values) or edges[-1] > max(values):
        margin = (edges[-1] - edges[0]) * options['margin']
        if settings['x_min'] is None:
            settings['x_min'] = edges[0] - margin
        if settings['x_max'] is None:
            settings['x_max'] = edges[-1] + margin
    legend = settings.pop('legend')
    histo_n_fit(df=pd.DataFrame({'values': values}), xkey='values',
                xlabel=options['xlabel'] or str(column.name), stat=options['stat'], ax=ax, **settings)
    histogram_note(ax, options, values, edges, emit, fit)
    if legend:
        add_fig_legend_best_loc(ax, figure)
    return figure, dict(valid_count=len(values), excluded_count=len(column) - len(values),
                        fitted_parameters=fit['fits'] if fit else None)


def _histogram_settings(options):
    bins, width = options['bins'], options['binwidth']
    lower, upper = options['x_min'], options['x_max']
    if bins is not None and (bins < 1 or bins != int(bins)):
        raise ValueError('直方图组数须为正整数。')
    if width is not None and width <= 0:
        raise ValueError('直方图组距须为正数。')
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('横轴下限须小于上限。')
    return dict(x_min=lower, x_max=upper, bins='auto' if bins is None else int(bins),
                binwidth=width, legend=options['legend'], grid=options['grid'], ax_margin=options['margin'])


def _grouped_histogram(series, options, emit, *, layout):
    import pandas as pd
    from matplotlib.figure import Figure
    from sb_histo import histo_full, histo_xy
    from utilities import filter_voids, is_number, stack_df_num_cols

    x, hue = 'X', '组'
    xy = layout == 'xy'
    if layout == 'wide':
        labels = [str(column.name) for column in series]
        frame = pd.concat([column.rename(label) for column, label in zip(series, labels)], axis=1)
        if not frame.columns.is_unique:
            raise ValueError('请选择名称不同的工作表列。')
        data = stack_df_num_cols(frame, labels)
        x, hue = 'Values', 'Labels'
    else:
        if len(series) == (2 if xy else 1):
            hue = None
        numeric = 2 if xy else 1
        headers = [x, 'Y'] if xy else [x]
        if hue is not None:
            headers.append(hue)
        rows = [tuple(float(value) for value in row[:numeric]) + row[numeric:]
                for row in zip(*filter_voids([column.tolist() for column in series]))
                if all(is_number(value) for value in row[:numeric])]
        data = pd.DataFrame(rows, columns=headers)
    if data.empty:
        raise ValueError('没有可供绘图的有效观测。')
    settings = _histogram_settings(options)
    figure = Figure(figsize=(10, 6), layout='constrained')
    xlabel = options['xlabel'] or (x if layout == 'wide' else str(series[0].name))
    common = dict(data=data, x=x, hue=hue, xlabel=xlabel, ax=figure.add_subplot(), **settings)
    if hue is not None:
        common['palette'] = options['palette']
    if xy:
        lower, upper = options['y_min'], options['y_max']
        if lower is not None and upper is not None and lower >= upper:
            raise ValueError('纵轴下限须小于上限。')
        histo_xy(y='Y', ylabel=options['ylabel'] or str(series[1].name),
                 y_min=lower, y_max=upper, **common)
    else:
        from distribution_plots import edges_for, histogram_note

        kde_only = options['kde_only']
        if hue is None and options['multiple'] == 'fill':
            raise ValueError('按箱填充须先选择分组列。')
        edges = edges_for(data[x], options['bins'], options['binwidth'])
        common.update(bins=edges.tolist(), binwidth=None)
        if options['kde'] or kde_only:
            samples = [part for _, part in data.groupby(hue, observed=True)] if hue else [data]
            if any(sample[x].nunique() < 2 for sample in samples):
                raise ValueError('核密度估计要求每组至少有两个不同的有效观测。')
        histo_full(stat=options['stat'], kde=options['kde'] or kde_only, fill=not kde_only,
                   linewidth=0 if kde_only else 1,
                   element=options['element'], multiple=options['multiple'], **common)
        histogram_note(common['ax'], options, data[x], edges, emit, grouped=hue is not None)
    count = len(data)
    emit(f'有效观测数：{count}')
    return figure, dict(valid_count=count, groups=list(pd.unique(data[hue])) if hue else [])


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


def _probability_chart(_series, options, emit, *, compare=False):
    from cont_plot import PROBABILITY_CHART_DISTRIBUTIONS, cont_dist, distribution_comparison_legend
    from matplotlib.figure import Figure

    show = compare or options['show_plot']
    figure = Figure(figsize=(9, 6), layout='constrained') if show else None
    axis = figure.add_subplot() if show else None
    output = []
    for slot, color in enumerate(('blue', 'green') if compare else ('black',), 1):
        distribution = options[f'distribution_{slot}']
        args = {name: options[f'{_CHART_FIELDS[name][0]}_{slot}']
                for name in PROBABILITY_CHART_DISTRIBUTIONS[distribution]}
        if None in args.values():
            raise ValueError(f'请输入第 {slot} 个分布的全部参数。')
        for key, value in args.items():
            if key == 'Number of trials' and (value < 0 or int(value) != value):
                raise ValueError('试验次数须为非负整数。')
            if key == 'Event probability' and not 0 <= value <= 1:
                raise ValueError('事件概率须介于 0 和 1 之间。')
            if key.endswith('degrees of freedom') or key in ('Degrees of freedom', 'Standard deviation', 'Scale'):
                if value <= 0:
                    raise ValueError(f'{_CHART_FIELDS[key][1]}须为正数。')
        if distribution == 'Poisson' and args['Mean'] < 0:
            raise ValueError('泊松分布的均值须为非负数。')
        x, p = (None, None) if compare else (options['x'], options['probability'])
        if x is not None or p is not None and not 0 < p < 1:
            p = None
        result = cont_dist(dist=distribution, x=x, p=p, plot_out=show,
                           print_out=True, print_port=emit, ax=axis, color=color, **args)
        output.append(dict(distribution=distribution, statistics=result))
    if compare:
        distribution_comparison_legend(axis)
    return figure, dict(distributions=output)


_CHART_FIELDS = {
    'Mean': ('mean', '均值'),
    'Standard deviation': ('std', '标准差'),
    'Degrees of freedom': ('df', '自由度'),
    'Numerator degrees of freedom': ('df_num', '分子自由度'),
    'Denominator degrees of freedom': ('df_den', '分母自由度'),
    'Scale': ('scale', '尺度'),
    'Number of trials': ('trials', '试验次数'),
    'Event probability': ('event_probability', '事件概率'),
}


def _probability_chart_fields(slot):
    from cont_plot import PROBABILITY_CHART_DISTRIBUTIONS

    name = f'distribution_{slot}'
    return [
        dict(id=name, label=f'分布 {slot}', type='select', default='Normal',
             choices=list(PROBABILITY_CHART_DISTRIBUTIONS)),
        *(dict(id=f'{key}_{slot}', label=f'分布 {slot} {label}', type='number', default=None,
               visible_when=dict(parameter=name, values=[distribution for distribution, arguments
                                                        in PROBABILITY_CHART_DISTRIBUTIONS.items()
                                                        if argument in arguments]))
          for argument, (key, label) in _CHART_FIELDS.items()),
    ]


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

histogram_fields = [field for field in ANALYSES['histogram']['parameters'] if field['id'] not in {'distribution', 'stat'}]
ANALYSES['histogram']['parameters'].extend(HIST_FIELDS)
palette = dict(id='palette', label='配色', type='select', default='deep',
               choices=['deep', 'muted', 'pastel', 'bright', 'dark', 'colorblind',
                        'Blues', 'BuGn', 'BuPu', 'GnBu', 'Greens', 'Greys', 'Oranges',
                        'Purples', 'Reds', 'YlGn', 'YlGnBu', 'YlOrBr', 'YlOrRd',
                        'BrBG', 'PiYG', 'PRGn', 'PuOr', 'RdBu', 'RdGy', 'RdYlBu', 'RdYlGn', 'Spectral'])
group_fields = [
    ANALYSES['histogram']['parameters'][0],
    dict(id='multiple', label='多组显示方式', type='select', default='layer',
         choices=['layer', 'dodge', 'stack', 'fill']),
    dict(id='element', label='图形样式', type='select', default='bars', choices=['bars', 'step', 'poly']),
    dict(id='kde', label='核密度估计', type='boolean', default=False),
    dict(id='kde_only', label='仅显示核密度曲线', type='boolean', default=False),
]
for layout, label, roles in [
    ('grouped', '分组直方图', ['数据列', '分组列']),
    ('wide', '多列直方图', ['数据列']),
    ('xy', '二维直方图', ['X 数据列', 'Y 数据列', '分组列']),
]:
    fields = group_fields if layout != 'xy' else [
        dict(id='ylabel', label='纵轴名称', type='text', default=''),
        dict(id='y_min', label='纵轴下限', type='number', default=None),
        dict(id='y_max', label='纵轴上限', type='number', default=None),
    ]
    ANALYSES[f'histogram_{layout}'] = dict(
        label=label, columns=roles, optional_columns=int(layout != 'wide'), multiple_columns=layout == 'wide',
        run=partial(_grouped_histogram, layout=layout),
        plot=lambda result, _: result[0], statistics=lambda result: result[1],
        parameters=[*fields, *histogram_fields, palette, *(HIST_FIELDS if layout != 'xy' else [])])

ANALYSES['distribution_probability_chart'] = dict(
    label='概率图', columns=[], run=_probability_chart,
    plot=lambda result, _: result[0], statistics=lambda result: result[1], parameters=[
        *_probability_chart_fields(1),
        dict(id='probability', label='指定概率', type='number', default=None),
        dict(id='x', label='指定 X 值（优先使用）', type='number', default=None),
        dict(id='show_plot', label='显示图形', type='boolean', default=True),
    ])
ANALYSES['distribution_probability_comparison'] = dict(
    label='概率图对比', columns=[], run=partial(_probability_chart, compare=True),
    plot=lambda result, _: result[0], statistics=lambda result: result[1],
    parameters=[*_probability_chart_fields(1), *_probability_chart_fields(2)])
