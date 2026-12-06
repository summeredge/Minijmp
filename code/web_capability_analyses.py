"""工作区过程能力入口，沿用统计核心、诊断和报告。"""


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


ANALYSES = {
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
