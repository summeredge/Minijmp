"""混料试验的工作区建模和预测。"""

import json

from web_doe import response_id


def mixture_analysis(frame, metadata, column, options, emit, method):
    from doe_mixture import restore_mixture_model
    from doe_mixture_analysis import analyze_mixture
    from doe_mixture_predict import predict_mixture
    from doe_mixture_optimize import optimize_mixture
    from doe_mixture_report import show_mixture_fit, show_mixture_optimization, show_mixture_prediction
    from stat_table import StatTable

    doe, mixture = metadata['doe'], metadata['mixture']
    response = response_id(doe, column) if column is not None else None
    degree = options.get('degree')
    terms_text = options.get('terms')
    terms = tuple(item.strip() for item in (terms_text or '').split(';') if item.strip()) or None

    def show_table(title, headers, values):
        emit(StatTable(title=title, headers=headers, values=values))

    if degree is not None:
        if degree not in (1, 2, 3):
            raise ValueError('模型阶次须为 1、2 或 3。')
        degree = int(degree)
    if method in ('doe_mixture_prediction', 'doe_mixture_optimization', 'doe_mixture_plot'):
        saved = metadata.get('mixture_model')
        if saved and degree is None and terms_text is None:
            _, degree, terms = restore_mixture_model(frame, mixture, saved, doe)
    if method == 'doe_mixture_optimization':
        objectives = json.loads(options['objectives'])
        conditions = json.loads(options['settings'])
        if not isinstance(objectives, list) or not objectives:
            raise ValueError('至少选择一个响应目标。')
        if not isinstance(conditions, dict):
            raise ValueError('固定条件须为变量及其数值的映射。')
        result = optimize_mixture(frame, mixture, objectives, conditions, terms=terms,
                                  degree=degree if degree is not None else 2, doe_metadata=doe,
                                  confidence=options['confidence'])
        emit(result['status'] + '；' + result['interval_note'])
        show_mixture_optimization(result, show_table)
        return result

    if method in ('doe_mixture_prediction', 'doe_mixture_plot'):
        spec = mixture['spec']
        settings = json.loads(options['settings'])
        expected = {item['component_id'] for item in spec['components']} | {
            item['variable_id'] for role in ('process_variables', 'amount_variables') for item in spec[role]
        }
        if not isinstance(settings, dict) or settings.keys() != expected:
            raise ValueError('预测设置必须包含全部组分、过程和总量变量。')
        proportions = {item['component_id']: settings[item['component_id']] for item in spec['components']}
        process = {item['variable_id']: settings[item['variable_id']] for item in spec['process_variables']}
        amount = {item['variable_id']: settings[item['variable_id']] for item in spec['amount_variables']}
        if method == 'doe_mixture_plot':
            from matplotlib.figure import Figure
            from doe_mixture_render import plot_mixture

            kind = options['kind']
            limits = []
            if kind == '叠加等高线':
                configured = json.loads(options['limits'])
                if not isinstance(configured, dict) or set(configured) != set(spec['response_names']):
                    raise ValueError('请填写全部响应的上下限。')
                limits = [configured[name] for name in spec['response_names']]
            figure = Figure(figsize=(11, 8))
            status = plot_mixture(figure, frame, mixture, doe, response, kind, proportions,
                                  process | amount, degree if degree is not None else 2, terms,
                                  options['component'], (options['axis_first'], options['axis_second']), limits)
            emit(status or f'Trace · {response}')
            return {'figure': figure, 'kind': kind, 'response': response, 'status': status}
        result = predict_mixture(frame, mixture, response, proportions, process, amount,
                                 terms, degree if degree is not None else 2, doe_metadata=doe,
                                 confidence=options['confidence'])
        emit(result['note'] + '；' + result['status'])
        show_mixture_prediction(result, show_table)
        return result

    result = analyze_mixture(frame, mixture, response, terms, int(degree), doe_metadata=doe)
    emit(f"响应 {result['response']}，{result['n']} 行；{result['status']}；"
         '项平方和为删除项条件检验，混料组分主项不报告独立主效应 p 值；'
         + result['assumption'])
    show_mixture_fit(result, show_table)
    return result


def fit_statistics(result):
    return {key: value for key, value in result.items()
            if key not in {'spec', 'design', 'model', 'term_model', 'rows', 'row_space', 'figure'}}


MIXTURE_FIT = dict(
    label='分析混料设计', columns=['响应列'], statistics=fit_statistics,
    parameters=[dict(id='degree', label='模型阶次', type='number', default=2),
                dict(id='terms', label='模型项（分号分隔）', type='text', default='')],
)
MIXTURE_PREDICTION = dict(
    label='混料响应预测', columns=['响应列'], statistics=fit_statistics,
    parameters=[dict(id='settings', label='实际条件', type='text', default='{}'),
                dict(id='degree', label='模型阶次', type='number', default=None),
                dict(id='terms', label='模型项（分号分隔）', type='text', default=None),
                dict(id='confidence', label='置信水平', type='number', default=.95)],
)

MIXTURE_OPTIMIZATION = dict(
    label='优化混料响应', columns=[],
    parameters=[dict(id='objectives', label='响应目标', type='text', default='[]'),
                *MIXTURE_PREDICTION['parameters']],
)

MIXTURE_PLOT = dict(
    label='混料响应图形', columns=['响应列'], menu='plot', statistics=fit_statistics,
    plot=lambda result, _: result['figure'],
    parameters=[
        dict(id='kind', label='图形', type='select', default='Trace', choices=['Trace', '等高线', '曲面', '叠加等高线']),
        dict(id='component', label='追踪组分', type='text', default=''),
        dict(id='axis_first', label='横轴组分', type='text', default=''),
        dict(id='axis_second', label='纵轴组分', type='text', default=''),
        dict(id='limits', label='响应上下限', type='text', default='{}'),
        *MIXTURE_PREDICTION['parameters'][:3],
    ],
)
