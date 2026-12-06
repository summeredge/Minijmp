"""田口设计的工作区分析入口。"""

from doe_taguchi_report import (STATIC_LABELS, plot_taguchi, show_best_tables, show_noise_model_tables,
                                show_noise_tables, show_taguchi_tables)
from web_doe import response_id, statistics


def analyze_taguchi(frame, metadata, column, options, emit, method):
    from doe_taguchi_analysis import (
        analyze_dynamic, best_settings, noise_response_model, noise_robustness, predict_taguchi_model,
    )
    from doe_taguchi_sn import analyze_static
    from stat_table import StatTable

    response = response_id(metadata, column)
    adjusted = options.get('adjusted', False)
    show_tables = show_taguchi_tables
    if method in ('doe_taguchi_best', 'doe_taguchi_prediction'):
        import json

        raw_terms = options.get('terms', '')
        terms = [term.strip() for term in raw_terms.split(';') if term.strip()] or None
        confidence = options.get('confidence', .95)
        if method == 'doe_taguchi_best':
            metric = options.get('metric', 'sn_maximum')
            selection = metric if metric in {'sn_maximum', 'robust_then_target'} else None
            if options.get('use_model') and terms is None:
                terms = list(metadata['design']['taguchi']['columns'])
            result = best_settings(frame, metadata, response, 'sn' if selection else metric,
                                   options.get('target'), options.get('observed'), options.get('tolerance'),
                                   selection_mode=selection, sn_threshold=options.get('sn_threshold'),
                                   model_terms=terms if options.get('use_model') else None, confidence=confidence)
            show_tables = show_best_tables
        else:
            settings = json.loads(options.get('settings', '{}'))
            result = predict_taguchi_model(frame, metadata, response, settings, terms, confidence)
            interval = result['intervals']
            emit(StatTable(title='指定设置预测', headers=['预测均值', '置信水平', 'CI 下限', 'CI 上限', '状态'],
                           values=[[result['prediction'], confidence, interval.get('ci_low'),
                                    interval.get('ci_high'), interval.get('reason', interval['status'])]]))
            emit(result['assumption'])
            return result
    elif method == 'doe_taguchi_noise_model':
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

CONFIDENCE = dict(id='confidence', label='置信水平', type='number', default=.95)
TERMS = dict(id='terms', label='模型项（A;B;A*B）', type='text', default='')
TAGUCHI_BEST = dict(
    label='田口最佳设置', columns=['响应列'], statistics=statistics,
    parameters=[
        dict(id='metric', label='优化依据', type='select', default='sn_maximum',
             choices=['sn_maximum', 'robust_then_target', 'mean', 'sd', 'slope']),
        dict(id='target', label='目标值', type='number', default=None),
        dict(id='sn_threshold', label='最低 S/N', type='number', default=None),
        dict(id='observed', label='确认实测响应', type='number', default=None),
        dict(id='tolerance', label='确认容差', type='number', default=None),
        dict(id='use_model', label='使用分类 OLS 模型', type='boolean', default=False),
        TERMS, CONFIDENCE,
    ],
)
TAGUCHI_PREDICTION = dict(
    label='田口指定设置预测', columns=['响应列'], statistics=statistics,
    parameters=[dict(id='settings', label='控制设置', type='text', default='{}'), TERMS, CONFIDENCE],
)
