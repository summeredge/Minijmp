"""工作区过程能力入口，沿用统计核心、诊断和报告。"""
from functools import partial


def _continuous(series, parameters, emit):
    from capability import analyze_capability, print_capability_report
    from capability_plots import add_control_diagnostics

    options = dict(parameters)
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
    add_control_diagnostics(result)
    print_capability_report(result, series[0].name, emit)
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
    options = dict(parameters)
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
    print_report(result, emit)
    return result


def _compare_statistics(result):
    return {'tables': result.tables, 'notes': result.notes, 'diagnostics': result.plot['diagnostics']}


def _compare_plot(result, _parameters):
    from capability_plots import plot_capability_comparison

    return plot_capability_comparison(result)


ANALYSES = {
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
