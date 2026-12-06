"""Web adapters for quality analyses that already have a Tk entry point."""

from collections.abc import Callable

import pandas as pd


def _run_pareto(series: list[pd.Series], parameters: dict, emit: Callable, *, grouped=False) -> dict:
    names = (['类别', '分组', '频数'] if grouped else ['类别', '频数'])[:len(series)]
    data = pd.concat([column.rename(name) for column, name in zip(series, names)], axis=1)
    from quality_tools import pareto_chart, quality_stat_table

    result = pareto_chart(
        data,
        category='类别',
        frequency='频数' if '频数' in names else None,
        group='分组' if grouped else None,
        threshold=parameters.get('threshold', 95),
        max_categories=parameters.get('max_categories'),
    )

    emit('帕累托图（来源工作表快照）')
    for warning in result['warnings']:
        emit(warning)
    for title, frame in result['tables'].items():
        emit(quality_stat_table(title, frame))
    return result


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
    return result


ANALYSES = {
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
    },
}

ANALYSES['pareto_grouped'] = {
    **ANALYSES['pareto'],
    'label': '帕累托图（分组）',
    'columns': ['缺陷类别列', '分组列', '频数列'],
    'run': lambda series, parameters, emit: _run_pareto(series, parameters, emit, grouped=True),
}
