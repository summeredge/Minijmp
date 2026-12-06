"""Web adapters for quality analyses that already have a Tk entry point."""

from collections.abc import Callable

import pandas as pd


def _run_pareto(series: list[pd.Series], parameters: dict, emit: Callable, *, grouped=False) -> dict:
    names = (['类别', '分组', '频数'] if grouped else ['类别', '频数'])[:len(series)]
    data = pd.concat([column.rename(name) for column, name in zip(series, names)], axis=1)
    from quality_tools import pareto_chart

    result = pareto_chart(
        data,
        category='类别',
        frequency='频数' if '频数' in names else None,
        group='分组' if grouped else None,
        threshold=parameters.get('threshold', 95),
        max_categories=parameters.get('max_categories'),
    )

    emit('帕累托图（来源工作表快照）')
    return _emit_quality(result, emit)


class Type1GageResult(dict):
    def __init__(self, statistics, observations):
        super().__init__(statistics)
        self.observations = observations


def _run_type1_gage(series: list[pd.Series], parameters: dict, emit: Callable) -> dict:
    if len(series) != 1:
        raise ValueError('1 型量具研究需要一个测量列。')

    from GRR import type1_gage
    from stat_table import StatTable
    from utilities import hypothesis_conclusion

    alpha = parameters.get('alpha')
    if alpha is None:
        alpha = 0.05
    result = type1_gage(
        series[0],
        reference=parameters['reference'],
        tolerance=parameters['tolerance'],
        percent=parameters['percent'],
        multiplier=parameters['multiplier'],
        alpha=alpha,
    )
    emit(
        f'偏倚为零的检验（α={alpha:.6g}）：'
        f'{hypothesis_conclusion(result["bias_p"], alpha)}。'
        '结合偏倚区间与规格公差评估实际影响。'
    )
    labels = [
        '测量数', '参考值', '均值', '偏倚', '重复性标准差', '研究变差', '允许变差',
        '重复性占公差（%）', 'Cg', 'Cgk', '偏倚 t', '偏倚 p 值', '偏倚置信下限', '偏倚置信上限',
    ]
    emit(StatTable(
        title='Type 1 量具研究',
        headers=['统计量', '数值'],
        values=list(zip(labels, result.values())),
    ))
    return Type1GageResult(result, series[0])


def _plot_type1(result, _parameters):
    from gage_plots import plot_type1_gage
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 5), layout='constrained')
    plot_type1_gage(figure.add_subplot(), result.observations, result)
    return figure


def _run_linearity(series, parameters, emit):
    from GRR import gage_linearity
    from stat_table import StatTable
    from utilities import hypothesis_conclusion

    alpha = parameters['alpha']
    frame, coefficients, parts, band = gage_linearity(*series, alpha)
    emit(f'偏倚随参考值改变的斜率检验（α={alpha:.6g}）：'
         f'{hypothesis_conclusion(coefficients[1][-1], alpha)}。'
         '结合各标准件偏倚与区间评估实际误差。')
    emit(StatTable(title='偏倚回归', headers=['模型项', '估计', '标准误', '置信下限', '置信上限', 'p 值'],
                   values=coefficients))
    emit(StatTable(title='各标准件偏倚', headers=['标准件', '参考值', '重复数', '偏倚', '置信下限', '置信上限', 'p 值'],
                   values=parts))
    return frame, coefficients, parts, band


def _linearity_stats(result):
    frame, coefficients, parts, band = result
    return dict(observations=frame, coefficients=coefficients, parts=parts,
                confidence_band=dict(zip(('references', 'fitted', 'lower', 'upper'), band)))


def _plot_linearity(result, parameters):
    from gage_plots import plot_gage_linearity
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 5), layout='constrained')
    plot_gage_linearity(figure.add_subplot(), result[0], result[3], parameters.get('alpha', .05))
    return figure


def _run_grr(series, parameters, emit, *, nested=False):
    from GRR import grr_master, grr_nested, prepare_grr_measurements

    measurements, parts, operators = prepare_grr_measurements(*series)
    emit(f'分析变量：{series[0].name}；零件列：{series[1].name}；'
         f'操作者列：{series[2].name if operators is not None else "未提供"}。')
    options = dict(parameters)
    label = options.pop('ylabel', '') or str(series[0].name)
    if not nested:
        for name in ('hist_std', 'spec_gap'):
            if options[name] is not None and options[name] < 0:
                options[name] = None
        if options['alpha'] > .5:
            options['alpha'] = .05
    core = grr_nested if nested else grr_master
    result = core(y=measurements, part=parts, op=operators, print_out=True, print_port=emit, **options)
    return result, (measurements, parts, operators, label)


def _plot_grr(result, _parameters):
    from grr_plot import grr_plot
    from matplotlib.figure import Figure

    measurements, parts, operators, label = result[1]
    figure = Figure(figsize=(11, 6), layout='constrained')
    grr_plot(measurements, parts, operators, ax=figure.add_subplot(), ylabel=label)
    return figure


def _emit_quality(result, emit):
    from quality_tools import quality_stat_table

    for warning in result['warnings']:
        emit(warning)
    for title, frame in result['tables'].items():
        emit(quality_stat_table(title, frame))
    return result


def _run_chart(frame, columns, options, emit):
    from quality_tools import run_chart

    measurement, *subgroup = columns
    result = run_chart(frame, measurement, subgroup=subgroup[0] if subgroup else None,
                       size=1 if subgroup else options['size'], statistic=options['statistic'],
                       alpha=options['alpha'])
    return _emit_quality(result, emit)


def _multi_vari(frame, columns, _options, emit):
    from quality_tools import multi_vari, multi_vari_plot_warning

    response, *factors = columns
    result = multi_vari(frame, response, factors)
    if warning := multi_vari_plot_warning(result['levels']):
        result['warnings'].append(warning)
    return _emit_quality(result, emit)


def _cause_effect(series, options, emit):
    import csv
    from io import StringIO
    from quality_tools import CAUSE_CATEGORIES, cause_effect

    if len(series) == 1:
        raise ValueError('从工作表导入时请选择类别和原因列。')
    keys = ['类别', '原因', '子原因']
    rows = []
    if options['causes'].strip():
        for row in csv.reader(StringIO(options['causes']), strict=True):
            if not row or not any(value.strip() for value in row):
                continue
            if len(row) > 3:
                raise ValueError('每行须包含类别，以及可选的原因和子原因。')
            rows.append(row + [''] * (3 - len(row)))
    else:
        rows = [[category, '', ''] for category in CAUSE_CATEGORIES]
    data = pd.DataFrame(rows, columns=keys)
    if series:
        imported = pd.concat([item.rename(key) for item, key in zip(series, keys)], axis=1)
        data = pd.concat([data, imported.reindex(columns=keys)], ignore_index=True)
    return _emit_quality(cause_effect(data, options['problem']), emit)


def _attribute_agreement(frame, columns, options, emit):
    from attribute_agreement import attribute_agreement

    roles = dict(zip(('sample', 'appraiser', 'response'), columns))
    for role, label in (('trial', '试次'), ('standard', '标准答案')):
        column = options[f'{role}_column']
        if column is not None:
            if column != int(column) or not 0 <= column < frame.shape[1]:
                raise ValueError(f'请选择有效的{label}列。')
            roles[role] = frame.columns[int(column)]
    if len(set(roles.values())) != len(roles):
        raise ValueError('属性一致性各角色必须选择不同列。')
    selected = frame.loc[:, list(roles.values())].set_axis(list(roles), axis=1)
    order = None
    if options['scale'] == '有序':
        if not options['order'].strip():
            raise ValueError('有序类别必须明确填写类别顺序。')
        order = [value.strip() for value in options['order'].replace('，', ',').split(',')]
    cancel = options.get('cancel_event')
    try:
        result = attribute_agreement(selected, 'sample', 'appraiser', 'response',
                                     trial='trial' if 'trial' in roles else None,
                                     standard='standard' if 'standard' in roles else None,
                                     order=order, confidence=options['confidence'] / 100, cancel_event=cancel)
    except ValueError as error:
        if cancel is not None and cancel.is_set():
            raise InterruptedError('属性一致性分析已取消。') from error
        raise
    return _emit_quality(result, emit)


def _plot_quality(result, options):
    from quality_tools import multi_vari_plot_warning
    from quality_tools_plots import plot_quality

    if result['kind'] == 'multi_vari' and multi_vari_plot_warning(result['levels']):
        return None
    return plot_quality(result, **{key: options[key] for key in ('title', 'xlabel', 'ylabel', 'raw', 'legend')
                                  if key in options})


_QUALITY_LABELS = [
    dict(id='title', label='图形标题', type='text', default=''),
    dict(id='xlabel', label='横轴标签', type='text', default=''),
    dict(id='ylabel', label='纵轴标签', type='text', default=''),
]


_GRR_COLUMNS = ['测量列', '部件列', '操作员列']
_HISTORICAL_STD = dict(id='hist_std', label='历史标准差', type='number', default=None)


ANALYSES = {
    'attribute_agreement': dict(label='属性一致性分析', columns=['样本编号列', '评价员列', '评价结果列'],
                                run_frame=_attribute_agreement, plot=_plot_quality, parameters=[
                                    dict(id='trial_column', label='试次列（可空）', type='number', default=None),
                                    dict(id='standard_column', label='标准答案列（可空）', type='number', default=None),
                                    dict(id='scale', label='类别尺度', type='select', default='名义', choices=['名义', '有序']),
                                    dict(id='order', label='有序类别顺序（逗号分隔）', type='text', default=''),
                                    dict(id='confidence', label='置信水平 %', type='number', default=95),
                                    *_QUALITY_LABELS]),
    'run_chart': dict(label='运行图', columns=['测量列（原顺序）', '子组 ID 列'], optional_columns=1,
                      run_frame=_run_chart, plot=_plot_quality, parameters=[
                          dict(id='size', label='固定子组大小', type='number', default=1),
                          dict(id='statistic', label='子组统计量', type='select', default='mean',
                               choices=['mean', 'median']),
                          dict(id='alpha', label='显著性水平（α）', type='number', default=.05),
                          *_QUALITY_LABELS]),
    'multi_vari': dict(label='多变异图', columns=['连续响应 Y', '因子 1', '因子 2', '因子 3', '因子 4'],
                       optional_columns=3, run_frame=_multi_vari, plot=_plot_quality,
                       statistics=lambda result: {key: value for key, value in result.items() if key != 'observations'},
                       parameters=[
                           dict(id='raw', label='显示原始观测', type='boolean', default=True),
                           dict(id='legend', label='显示图例', type='boolean', default=True), *_QUALITY_LABELS]),
    'cause_effect': dict(label='因果图', columns=['类别列', '原因列', '子原因列'], optional_columns=3,
                         run=_cause_effect, plot=_plot_quality, parameters=[
                             dict(id='problem', label='问题或结果', type='text', default=None, required=True),
                             dict(id='causes', label='原因（每行：类别,原因,子原因）', type='text', default=''),
                             _QUALITY_LABELS[0]]),
    'pareto': {
        'label': '帕累托图',
        'columns': ['缺陷类别列', '频数列'],
        'optional_columns': 1,
        'parameters': [
            {'id': 'threshold', 'label': '合并阈值 %（空白不合并）', 'type': 'number', 'default': 95, 'required': False},
            {'id': 'max_categories', 'label': '显示类别数（空白不限）', 'type': 'number', 'default': None, 'required': False},
        ],
        'run': _run_pareto,
    },
    'type1_gage': {
        'label': '量具研究（1 型）',
        'columns': ['测量列'],
        'parameters': [
            {'id': 'reference', 'label': '参考值', 'type': 'number', 'default': None, 'required': True},
            {'id': 'tolerance', 'label': '全公差宽度', 'type': 'number', 'default': None, 'required': True},
            {'id': 'percent', 'label': '用于 Cg 的公差比例（%）', 'type': 'number', 'default': None, 'required': True},
            {'id': 'multiplier', 'label': '研究变差倍数', 'type': 'number', 'default': None, 'required': True},
            {'id': 'alpha', 'label': '显著性水平（α）', 'type': 'number', 'default': .05, 'required': False},
        ],
        'run': _run_type1_gage,
        'plot': _plot_type1,
    },
    'gage_linearity': {
        'label': '量具线性与偏倚',
        'columns': ['测量列', '参考值列', '标准件列'],
        'parameters': [{'id': 'alpha', 'label': '显著性水平（α）', 'type': 'number', 'default': .05}],
        'run': _run_linearity,
        'statistics': _linearity_stats,
        'plot': _plot_linearity,
    },
    'gage_rr_crossed': dict(
        label='量具 R&R（交叉）', columns=_GRR_COLUMNS, optional_columns=1,
        parameters=[
            dict(id='mode', label='分析方法', type='select', default='AIAG (ANOVA)',
                 choices=['AIAG (ANOVA)', 'EMP (ANOVA)', 'XBAR/R']),
            dict(id='inter', label='交互作用', type='select', default='Auto', choices=['Auto', 'On', 'Off']),
            _HISTORICAL_STD,
            dict(id='spec_gap', label='规格宽度', type='number', default=None),
            dict(id='alpha', label='交互作用筛选显著性水平', type='number', default=.05),
            dict(id='ylabel', label='纵轴名称', type='text', default=''),
        ],
        run=_run_grr, statistics=lambda result: result[0], plot=_plot_grr),
    'gage_rr_nested': dict(
        label='量具 R&R（嵌套）', columns=_GRR_COLUMNS, parameters=[_HISTORICAL_STD],
        run=lambda series, parameters, emit: _run_grr(series, parameters, emit, nested=True)[0]),
}

ANALYSES['pareto_grouped'] = {
    **ANALYSES['pareto'],
    'label': '帕累托图（分组）',
    'columns': ['缺陷类别列', '分组列', '频数列'],
    'run': lambda series, parameters, emit: _run_pareto(series, parameters, emit, grouped=True),
}
