"""田口设计的工作区分析入口。"""

from doe_taguchi_report import STATIC_LABELS, plot_taguchi, show_taguchi_tables
from web_doe import response_id, statistics


def analyze_taguchi(frame, metadata, column, options, emit, dynamic):
    from doe_taguchi_analysis import analyze_dynamic
    from doe_taguchi_sn import analyze_static
    from stat_table import StatTable

    response = response_id(metadata, column)
    adjusted = options.get('adjusted', False)
    if dynamic:
        reference = None
        if options.get('reference_mode') == '固定参考点':
            reference = (options['signal_reference'], options['response_reference'])
        result = analyze_dynamic(frame, metadata, response, reference, adjusted)
    else:
        result = analyze_static(frame, metadata, response, options.get('sn_kind', 'smaller'),
                                adjusted, options.get('ln_sd', False))
    emit(result['status'])
    emit(result['assumption'])
    show_taguchi_tables(result, lambda title, headers, values: emit(
        StatTable(title=title, headers=headers, values=values)))
    return result


def plot_result(result, _):
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11, 7))
    plot_taguchi(figure, result)
    return figure


ADJUSTED = dict(id='adjusted', label='调整 S/N', type='boolean', default=False)
TAGUCHI_STATIC = dict(
    label='田口静态信噪比分析', columns=['响应列'], statistics=statistics, plot=plot_result,
    parameters=[
        dict(id='sn_kind', label='S/N 类型', type='select', default='smaller',
             choices=list(STATIC_LABELS.values())),
        ADJUSTED,
        dict(id='ln_sd', label='报告 ln(SD)', type='boolean', default=False),
    ],
)
TAGUCHI_DYNAMIC = dict(
    label='田口动态信噪比分析', columns=['响应列'], statistics=statistics, plot=plot_result,
    parameters=[
        dict(id='reference_mode', label='回归方式', type='select', default='自由截距',
             choices=['自由截距', '固定参考点']),
        dict(id='signal_reference', label='信号参考值', type='number', default=0),
        dict(id='response_reference', label='响应参考值', type='number', default=0),
        ADJUSTED,
    ],
)
