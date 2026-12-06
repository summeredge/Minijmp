"""现有两水平试验设计的工作区入口。"""


def create_two_level(factors, responses, seed, replicates, center_points, generators):
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from doe_fractional import create_fractional

    family = 'two_level_fractional' if generators else 'two_level_full'
    spec = DesignSpec('DOE', tuple(FactorSpec(**factor) for factor in factors),
                      tuple(responses), seed=seed, design_type=family, generators=tuple(generators))
    create = create_fractional if generators else create_factorial
    return create(spec, replicates, center_points)


def analyze(frame, metadata, column, options, emit):
    from doe_analysis import analyze_factorial
    from doe_diagnostics import contract
    from doe_fractional_analysis import analyze_fractional
    from stat_table import StatTable

    family = metadata['design']['design_type']
    response = next((key for key, label in metadata['column_map']['responses'].items()
                     if label == column), None)
    if response is None:
        raise ValueError('请选择设计定义中的响应列。')
    order = options['order']
    if int(order) != order:
        raise ValueError('最高交互阶数必须是整数。')
    if family == 'two_level_full':
        result = analyze_factorial(frame, metadata, response, int(order), ss_type=options['ss_type'])
    elif family == 'two_level_fractional' and options['ss_type'] == 'I':
        result = analyze_fractional(frame, metadata, response, int(order))
    elif family == 'two_level_fractional':
        raise ValueError('正规部分因子分析使用 Type I 平方和。')
    else:
        raise ValueError('此入口需要两水平全因子或正规部分因子试验。')
    emit(result['status'])
    emit(result['assumption'])
    emit(StatTable(title='诊断', headers=['项目', '值', '说明'],
                   values=[[row['item'], row['value'], row['note']] for row in contract(result, family)['rows']]))
    emit(StatTable(title='系数与效应', headers=['项', '系数', '效应', 'SE', 't', 'p'],
                   values=[[name, result['coefficients'][i], result['effects'][i],
                            *[result['inference'][key][i] if result['inference'] else None
                              for key in ('se', 't', 'p')]]
                           for i, name in enumerate(result['names'])]))
    emit(StatTable(title='方差分析', headers=['来源', '平方和', '自由度', '均方', 'F', 'p'],
                   values=[[row.get(key) for key in ('term', 'ss', 'df', 'ms', 'f', 'p')]
                           for row in result['anova']]))
    runs = result.get('observed_runs', result['design'].runs)
    emit(StatTable(title='拟合与残差', headers=['运行ID', '响应', '拟合值', '残差'],
                   values=[[run.run_id, run.responses[response], result['fitted'][i], result['residuals'][i]]
                           for i, run in enumerate(runs)]))
    return result


def statistics(result):
    return {key: value for key, value in result.items() if key not in {'design', 'observed_runs'}}


def plot(result, _):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_residuals

    figure = Figure(figsize=(11, 4))
    plot_residuals(figure.subplots(1, 3), result)
    return figure


TWO_LEVEL = dict(label='两水平因子试验分析', columns=['响应列'], statistics=statistics, plot=plot,
                 parameters=[
                     dict(id='order', label='最高交互阶数', type='number', default=2),
                     dict(id='ss_type', label='平方和类型', type='select', default='I', choices=['I', 'III']),
                 ])
