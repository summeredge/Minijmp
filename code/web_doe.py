"""现有因子试验设计的工作区入口。"""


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


def create_general(factors, responses, seed, replicates, block_replicates):
    from doe_core import DesignSpec, FactorSpec
    from doe_general_factorial import create_general_factorial

    block_count = replicates if block_replicates else None
    spec = DesignSpec('DOE', tuple(FactorSpec(low=None, high=None, factor_type='categorical', **factor)
                                   for factor in factors), tuple(responses), seed=seed,
                      design_type='general_full_factorial', block_count=block_count,
                      randomization_unit='block' if block_count else 'run')
    return create_general_factorial(spec, replicates=replicates)


def analyze_general(frame, metadata, column, options, emit):
    from doe_general_factorial_analysis import analyze_general_factorial
    from stat_table import StatTable

    if metadata['design']['design_type'] != 'general_full_factorial':
        raise ValueError('请选择一般全因子试验工作表。')
    response = next((key for key, label in metadata['column_map']['responses'].items()
                     if label == column), None)
    if response is None:
        raise ValueError('请选择设计定义中的响应列。')
    order = options['order']
    if int(order) != order:
        raise ValueError('最高交互阶数必须是整数。')
    result = analyze_general_factorial(frame, metadata, response, int(order), options['ss_type'])
    factor_ids = [factor.factor_id for factor in result['design'].spec.factors]
    first = options['main_factor'].strip() or factor_ids[0]
    second = None
    if options['interaction_plot']:
        second = options['interaction_factor'].strip() or next(factor for factor in factor_ids if factor != first)
    if first not in factor_ids:
        raise ValueError('请选择主效应因子。')
    if second is not None and (second not in factor_ids or second == first):
        raise ValueError('交互图需要选择两个不同的因子。')
    result['plot_factors'] = [first, second]
    emit(result['status'])
    emit(result['assumption'])
    emit(result['ss_method'])
    emit(StatTable(title='模型', headers=['运行数', '秩', '模型自由度', '残差自由度', 'SSE'],
                   values=[[result['n'], result['rank'], result['rank'] - 1, result['df'], result['sse']]]))
    emit(StatTable(title='分类因子 ANOVA', headers=['来源', '偏平方和', '自由度', '均方', 'F', 'p', '可估计性'],
                   values=[[row.get(key) for key in ('term', 'ss', 'df', 'ms', 'f', 'p', 'status')]
                           for row in result['anova']]))
    emit(StatTable(title='边际均值', headers=['因子', '水平', '均值', '运行数'],
                   values=[[row[key] for key in ('factor_id', 'level', 'mean', 'n')]
                           for row in result['marginal_means']]))
    emit(StatTable(title='组合均值', headers=['因子水平组合', '均值', '运行数'],
                   values=[['；'.join(f'{key}={value}' for key, value in row['levels'].items()), row['mean'], row['n']]
                           for row in result['cell_means']]))
    lof = result['lack_of_fit'] or {}
    emit(StatTable(title='纯误差与失拟', headers=['来源', '平方和', '自由度', 'F', 'p'],
                   values=[['纯误差', result['pure_error_sse'], result['pure_error_df'], None, None],
                           ['区组×处理误差', result['block_error_sse'], result['block_error_df'], None, None],
                           ['失拟', result['lack_of_fit_sse'], result['lack_of_fit_df'], lof.get('f'), lof.get('p')]]))
    emit(StatTable(title='拟合与残差', headers=['运行ID', '响应', '拟合值', '残差'],
                   values=[[run.run_id, run.responses[response], result['fitted'][i], result['residuals'][i]]
                           for i, run in enumerate(result['observed_runs'])]))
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
def plot_general(result, _):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_general_factorial

    figure = Figure(figsize=(12, 8))
    plot_general_factorial(figure, result, *result['plot_factors'])
    return figure


GENERAL = {**TWO_LEVEL, 'label': '一般全因子试验分析', 'plot': plot_general,
           'parameters': [*TWO_LEVEL['parameters'],
                          dict(id='main_factor', label='主效应因子 ID', type='text', default=''),
                          dict(id='interaction_plot', label='绘制交互作用图', type='boolean', default=True),
                          dict(id='interaction_factor', label='交互因子 ID', type='text', default='')]}
