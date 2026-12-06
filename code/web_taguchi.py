"""田口设计的工作区分析入口。"""

from doe_taguchi_report import (STATIC_LABELS, plot_taguchi, show_noise_model_tables,
                                show_noise_tables, show_taguchi_tables)
from web_doe import response_id, statistics


def analyze_taguchi(frame, metadata, column, options, emit, method):
    from doe_taguchi_analysis import analyze_dynamic, noise_response_model, noise_robustness
    from doe_taguchi_sn import analyze_static
    from stat_table import StatTable

    response = response_id(metadata, column)
    adjusted = options.get('adjusted', False)
    show_tables = show_taguchi_tables
    if method == 'doe_taguchi_noise_model':
        interactions = [tuple(pair.strip().split(':'))
                        for pair in options.get('interactions', '').split(';') if pair.strip()]
        if any(len(pair) != 2 for pair in interactions):
            raise ValueError('交互项格式为控制因子:噪声因子。')
        mode = options.get('constraint_mode', '无')
        target = options.get('target') if mode == '目标均值±容差' else None
        tolerance = options.get('lower') if mode == '目标均值±容差' else None
        bounds = (options.get('lower'), options.get('upper')) if mode == '均值范围' else None
        result = noise_response_model(frame, metadata, response, interactions, target, tolerance, bounds)
        emit(f"秩 {result['rank']}/{result['parameter_count']}；残差 df={result['residual_df']}；"
             f"{result['search'].get('optimality_scope', result['search']['stop_reason'])}")
        show_tables = show_noise_model_tables
    elif method == 'doe_taguchi_noise':
        kind = ('smaller' if metadata['design']['taguchi']['kind'] == 'dynamic'
                else options.get('sn_kind', 'smaller'))
        result = noise_robustness(frame, metadata, response, kind)
        show_tables = show_noise_tables
    elif method == 'doe_taguchi_dynamic':
        reference = None
        if options.get('reference_mode') == '固定参考点':
            reference = (options['signal_reference'], options['response_reference'])
        result = analyze_dynamic(frame, metadata, response, reference, adjusted)
    else:
        result = analyze_static(frame, metadata, response, options.get('sn_kind', 'smaller'),
                                adjusted, options.get('ln_sd', False))
    emit(result['status'])
    if 'assumption' in result:
        emit(result['assumption'])
    show_tables(result, lambda title, headers, values: emit(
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

TAGUCHI_NOISE = dict(
    label='田口噪声稳健性', columns=['响应列'], statistics=statistics,
    parameters=TAGUCHI_STATIC['parameters'][:1],
)

TAGUCHI_NOISE_MODEL = dict(
    label='田口噪声响应模型', columns=['响应列'], statistics=statistics,
    parameters=[
        dict(id='interactions', label='交互项（A:C;B:C）', type='text', default=''),
        dict(id='constraint_mode', label='均值约束', type='select', default='无',
             choices=['无', '目标均值±容差', '均值范围']),
        dict(id='target', label='目标均值', type='number', default=0),
        dict(id='lower', label='容差或下限', type='number', default=0),
        dict(id='upper', label='上限', type='number', default=0),
    ],
)
