"""工作区过程能力入口，沿用统计核心、诊断和报告。"""
from functools import partial


def _check_cancel(cancel):
    """Cooperative cancellation between analysis stages."""
    if cancel is not None and cancel.is_set():
        raise InterruptedError('分析已取消')


def _legacy_cpk(series, parameters, emit, *, subgrouped):
    from matplotlib.figure import Figure

    from cpk_plot import cpk_plot
    from utilities import grouping_by_labels, is_number, is_void, number_list

    measurement = series[0]
    data = number_list(measurement)
    if len(data) < 2 or len(set(data)) < 2:
        raise ValueError('过程能力分析至少需要两个观测值，且变异大于 0。')
    if subgrouped and len(series) == 2:
        pairs = [(label, float(value)) for label, value in zip(series[1], measurement)
                 if not is_void(label) and is_number(value)]
        emit(f'子组标识与测量值的有效配对数 = {len(pairs)}。')
        labels = [label for label, _ in pairs]
        data = grouping_by_labels([value for _, value in pairs], labels, keys=list(dict.fromkeys(labels)))
    elif subgrouped:
        size = int(parameters['subgroup_size'])
        if size < 2:
            raise ValueError('子组大小输入有误。')
        if len(data) % size:
            emit('警告：子组大小不相等。')
        data = [data[start:start + size] for start in range(0, len(data), size)]
    if subgrouped and (not data or min(map(len, data)) < 2):
        raise ValueError('每个子组至少需要两个观测值，请检查末尾子组或子组标识。')

    lsl, target, usl = (parameters[key] for key in ('lsl', 'target', 'usl'))
    if target == 0 and lsl < usl and not lsl < target < usl:
        emit('未指定目标值，将使用规格下限与规格上限的平均值。')
        target = (lsl + usl) / 2
    if not lsl < target < usl:
        raise ValueError('规格限输入有误。')
    alpha = parameters['significance']
    if not 0 < alpha <= .5:
        alpha = .05
    emit(f'分析变量：{measurement.name}。')
    figure = Figure(layout='constrained')
    result = cpk_plot(
        data, usl, target, lsl, print_out=True, print_port=emit,
        use_range=subgrouped and parameters['use_range'], alpha=alpha,
        xlabel=parameters['xlabel'] or str(measurement.name), ax=figure.add_subplot(),
        show_legend=parameters['show_legend'], show_spec=parameters['show_spec'],
        show_within=subgrouped or parameters['show_within'])
    return result, figure


def _legacy_cpk_spec(*, subgrouped):
    fields = [
        {'id': key, 'label': label, 'type': 'number', 'default': 0}
        for key, label in [('lsl', '规格下限'), ('target', '目标值'), ('usl', '规格上限')]
    ]
    if subgrouped:
        fields.extend([
            {'id': 'subgroup_size', 'label': '固定子组大小', 'type': 'number', 'default': 2},
            {'id': 'use_range', 'label': '用极差估计组内标准差', 'type': 'boolean', 'default': False},
        ])
    else:
        fields.append({'id': 'show_within', 'label': '显示移动极差估计的组内标准差',
                       'type': 'boolean', 'default': False})
    fields.extend([
        {'id': 'xlabel', 'label': 'X 轴标签', 'type': 'text', 'default': ''},
        {'id': 'show_spec', 'label': '显示规格限', 'type': 'boolean', 'default': True},
        {'id': 'show_legend', 'label': '显示图例', 'type': 'boolean', 'default': True},
        {'id': 'significance', 'label': '显著性水平 α', 'type': 'number', 'default': .05},
    ])
    return dict(label='含子组的 Cpk' if subgrouped else '过程能力分析 (Cpk)',
                columns=['测量列', '子组标识列'] if subgrouped else ['测量列'],
                optional_columns=int(subgrouped), parameters=fields,
                run=partial(_legacy_cpk, subgrouped=subgrouped),
                statistics=lambda result: result[0], plot=lambda result, _: result[1])


def _continuous(series, parameters, emit):
    from capability import analyze_capability, print_capability_report
    from capability_plots import add_control_diagnostics

    cancel = parameters.get('cancel')
    _check_cancel(cancel)
    options = dict(parameters)
    options.pop('cancel', None)
    options.pop('sixpack')
    recent = options.pop('recent')
    if recent < 1 or int(recent) != recent:
        raise ValueError('最近子组图数量须为正整数。')
    transform = options.pop('transform')
    if transform != 'none':
        options['transform'] = transform
    size = options.pop('subgroup_size')
    if size < 1 or int(size) != size:
        raise ValueError('子组大小须为正整数。')
    result = analyze_capability(series[0], subgroup_size=1 if len(series) == 2 else int(size),
                                subgroup_ids=series[1] if len(series) == 2 else None, **options)
    _check_cancel(cancel)
    add_control_diagnostics(result)
    print_capability_report(result, series[0].name, emit)
    _check_cancel(cancel)
    return result


def _plot_continuous(result, params):
    from capability_plots import plot_capability

    return plot_capability(result, sixpack=params.get('sixpack', False), recent=int(params.get('recent', 25)))


def _discrete(series, parameters, emit, *, poisson):
    from capability import analyze_binomial_capability, analyze_poisson_capability, discrete_capability_table

    sizes = series[1] if len(series) == 2 else parameters['fixed']
    if sizes is None:
        raise ValueError('请选择检验基数列或输入固定检验基数。')
    confidence = parameters['confidence']
    if poisson:
        summary, groups = analyze_poisson_capability(series[0], sizes, confidence, parameters['target'])
        title = '泊松能力统计'
        emit(f'双侧精确泊松区间，置信水平 {confidence:.6%}。DPU 为缺陷数除以检验单位数。'
             '假设子组相互独立且具有共同缺陷率。')
    else:
        summary, groups = analyze_binomial_capability(series[0], sizes, confidence)
        title = '二项能力统计'
        emit(f'双侧 Clopper–Pearson 精确区间，置信水平 {confidence:.6%}。'
             '能力估计基于共同不合格率与独立检验。')
    emit(discrete_capability_table(title, summary))
    emit(discrete_capability_table('子组明细', groups))
    return {'summary': summary, 'groups': groups}


def _plot_discrete(result, parameters, *, poisson):
    from matplotlib.figure import Figure
    from capability_plots import plot_binomial_capability, plot_poisson_capability

    figure = Figure(figsize=(9, 5 if poisson else 6), layout='constrained')
    if poisson:
        plot_poisson_capability(result['summary'], result['groups'], figure)
    else:
        plot_binomial_capability(result['groups'], figure)
    return figure


def _discrete_spec(*, poisson):
    size_label = '检验单位数' if poisson else '检验总数'
    parameters = [
        {'id': 'fixed', 'label': '固定' + size_label, 'type': 'number', 'default': None},
        {'id': 'confidence', 'label': '置信水平', 'type': 'number', 'default': .95},
    ]
    if poisson:
        parameters.append({'id': 'target', 'label': '目标 DPU', 'type': 'number', 'default': None})
    return dict(label='泊松过程能力' if poisson else '二项过程能力',
                columns=['缺陷数列' if poisson else '不合格品数列', size_label + '列'],
                optional_columns=1, parameters=parameters, run=partial(_discrete, poisson=poisson),
                plot=partial(_plot_discrete, poisson=poisson))


def _compare(series, parameters, emit, *, split):
    import pandas as pd

    from capability_compare import analyze_capability_comparison, print_report

    measurement, boundary = series[:2]
    cancel = parameters.get('cancel')
    _check_cancel(cancel)
    options = dict(parameters)
    options.pop('cancel', None)
    size = options['subgroup_size']
    if len(series) == 3:
        options.update(subgroup_size=1, subgroup_ids=series[2])
    elif size < 1 or int(size) != size:
        raise ValueError('子组大小须为正整数。')
    else:
        options['subgroup_size'] = int(size)
    frame = pd.concat([measurement, boundary], axis=1)
    result = analyze_capability_comparison(frame, measurement.name, split=split,
                                           **{split: boundary.name}, **options)
    _check_cancel(cancel)
    print_report(result, emit)
    return result


def _compare_statistics(result):
    return {'tables': result.tables, 'notes': result.notes, 'diagnostics': result.plot['diagnostics']}


def _compare_plot(result, _parameters):
    from capability_plots import plot_capability_comparison

    return plot_capability_comparison(result)


ANALYSES = {
    'cpk': _legacy_cpk_spec(subgrouped=False),
    'cpk_subgroup': _legacy_cpk_spec(subgrouped=True),
    'binomial_capability': _discrete_spec(poisson=False),
    'poisson_capability': _discrete_spec(poisson=True),
    'process_capability': {
        'label': '过程能力分析',
        'columns': ['测量列', '子组标识列'],
        'optional_columns': 1,
        'parameters': [
            {'id': 'lsl', 'label': '规格下限 LSL', 'type': 'number', 'default': None},
            {'id': 'usl', 'label': '规格上限 USL', 'type': 'number', 'default': None},
            {'id': 'target', 'label': '目标值', 'type': 'number', 'default': None},
            {'id': 'subgroup_size', 'label': '固定子组大小', 'type': 'number', 'default': 1},
            {'id': 'distribution', 'label': '分布', 'type': 'select', 'default': 'normal',
             'choices': ['normal', 'weibull', 'lognormal', 'gamma']},
            {'id': 'transform', 'label': '变换', 'type': 'select', 'default': 'none',
             'choices': ['none', 'boxcox', 'johnson']},
            {'id': 'fixed_lambda', 'label': 'Box-Cox 固定 λ', 'type': 'number', 'default': None},
            {'id': 'allow_no_specs', 'label': '无规格变换诊断', 'type': 'boolean', 'default': False},
            {'id': 'confidence', 'label': '置信水平', 'type': 'number', 'default': .95},
            {'id': 'k', 'label': '研究变差倍数 K', 'type': 'number', 'default': 6},
            {'id': 'missing', 'label': '缺失值', 'type': 'select', 'default': 'error', 'choices': ['error', 'drop']},
            {'id': 'sixpack', 'label': 'Sixpack 图', 'type': 'boolean', 'default': False},
            {'id': 'recent', 'label': '最近子组图数量', 'type': 'number', 'default': 25},
        ],
        'run': _continuous,
        'plot': _plot_continuous,
    },
}

comparison_fields = [field for field in ANALYSES['process_capability']['parameters']
                     if field['id'] in {'lsl', 'usl', 'target', 'subgroup_size',
                                        'distribution', 'confidence', 'k', 'missing'}]
for split, label in [('stage', '阶段列'), ('time', '时间列')]:
    fields = comparison_fields
    if split == 'time':
        fields = [{'id': 'cutoff', 'label': '时间分界点', 'type': 'text',
                   'default': None, 'required': True}, *fields]
    ANALYSES[f'capability_compare_{split}'] = dict(
        label=f'改善前后能力对比（{label}）', columns=['测量列', label, '子组标识列'],
        optional_columns=1, parameters=fields, run=partial(_compare, split=split),
        statistics=_compare_statistics, plot=_compare_plot)
