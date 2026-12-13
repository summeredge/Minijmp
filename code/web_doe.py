"""现有因子试验设计的工作区入口。"""


def create_two_level(factors, responses, seed, replicates, center_points, generators,
                     block_replicates=False, confounded=''):
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from doe_fractional import create_fractional

    family = 'two_level_fractional' if generators else 'two_level_full'
    factors = tuple(FactorSpec(**factor) for factor in factors)
    block_terms = []
    if confounded.strip():
        if generators or block_replicates or replicates != 1 or center_points:
            raise ValueError('混杂区组只用于无中心点的单次两水平全因子试验，且不能与完整重复区组同时使用。')
        ids = [factor.factor_id for factor in factors]
        for raw in confounded.replace('；', ';').split(';'):
            term = raw.strip().upper()
            if len(term) < 2 or len(set(term)) != len(term) or any(name not in ids for name in term):
                raise ValueError('混杂生成元必须是不同因子组成的高阶交互，例如 ABC。')
            block_terms.append(tuple(name for name in ids if name in term))
        if len(set(block_terms)) != len(block_terms):
            raise ValueError('混杂生成元不得重复。')
    spec = DesignSpec(
        'DOE', factors, tuple(responses), seed=seed, design_type=family, generators=tuple(generators),
        block_count=2**len(block_terms) if block_terms else replicates if block_replicates else None,
        confounded_block_generators=tuple(block_terms), construction_version='v2' if block_terms else 'v1',
        randomization_unit='confounded_block' if block_terms else 'block' if block_replicates else 'run',
    )
    create = create_fractional if generators else create_factorial
    return create(spec, replicates, center_points)


def analyze(frame, metadata, column, options, emit):
    from doe_analysis import analyze_factorial
    from doe_diagnostics import contract
    from doe_fractional_analysis import analyze_fractional
    from stat_table import StatTable

    family = metadata['design']['design_type']
    response = response_id(metadata, column)
    order = options['order']
    if int(order) != order:
        raise ValueError('最高交互阶数必须是整数。')
    if family == 'two_level_full':
        ss_type = 'III' if metadata['design'].get('confounded_block_generators') else options['ss_type']
        result = analyze_factorial(frame, metadata, response, int(order), ss_type=ss_type)
    elif family == 'two_level_fractional' and options['ss_type'] == 'I':
        result = analyze_fractional(frame, metadata, response, int(order))
    elif family == 'two_level_fractional':
        raise ValueError('正规部分因子分析使用 Type I 平方和。')
    else:
        raise ValueError('此入口需要两水平全因子或正规部分因子试验。')
    if options['plot_kind'] == '因子立方体图':
        from doe_analysis import cube_plot_points

        factors = [factor.factor_id for factor in result['design'].spec.factors]
        axes = [item.strip() for item in options['cube_axes'].split(';') if item.strip()] or factors[:2]
        high = {item.strip() for item in options['cube_high'].split(';') if item.strip()}
        fixed = {factor: 1 if factor in high else -1 for factor in factors if factor not in axes}
        if not high <= fixed.keys():
            raise ValueError('固定高水平的因子须在显示因子之外。')
        fitted = options['cube_fitted']
        result['cube'] = dict(axes=axes, fixed=fixed, fitted=fitted, points=cube_plot_points(result, axes, fixed, fitted))
    elif options['plot_kind'] == '因子分析图':
        result['plot_factors'] = plot_factors(result, options)
    emit(result['status'])
    emit(result['assumption'])
    emit(StatTable(title='诊断', headers=['项目', '值', '说明'],
                   values=[[row['item'], row['value'], row['note']] for row in contract(result, family)['rows']]))
    inference = result['inference']
    if family == 'two_level_fractional':
        groups = result['alias_groups']
        aliases = {group['representative']: group['label'] for group in groups if group['representative']}
        emit(StatTable(title='系数与别名组效应',
                       headers=['代表项', '完整别名组', '系数', '别名组效应', 'SE', 't', 'p', 'CI低', 'CI高'],
                       values=[[name, aliases.get(name, name), result['coefficients'][i], result['effects'][i],
                                *[inference[key][i] if inference else None
                                  for key in ('se', 't', 'p', 'ci_low', 'ci_high')]]
                               for i, name in enumerate(result['names'])]))
        emit(StatTable(title='别名与代表项', headers=['当前代表项', '别名组', '状态'],
                       values=[[group['representative'] or '', group['label'],
                                '截距' if group['representative'] == '截距' else
                                '已纳入当前模型' if group['representative'] else '未纳入当前模型']
                               for group in groups]))
    else:
        emit(StatTable(title='系数与效应', headers=['项', '系数', '效应', 'SE', 't', 'p'],
                       values=[[name, result['coefficients'][i], result['effects'][i],
                                *[inference[key][i] if inference else None for key in ('se', 't', 'p')]]
                               for i, name in enumerate(result['names'])]))
    type_iii = result.get('ss_type') == 'III'
    emit(StatTable(title='方差分析（Type III）' if type_iii else '方差分析',
                   headers=['来源', '平方和', '自由度', '均方', 'F', 'p'] + (['可估计性'] if type_iii else []),
                   values=[[row.get(key) for key in ('term', 'ss', 'df', 'ms', 'f', 'p')]
                           + ([row.get('status', '可估计')] if type_iii else []) for row in result['anova']]))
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
    response = response_id(metadata, column)
    order = options['order']
    if int(order) != order:
        raise ValueError('最高交互阶数必须是整数。')
    result = analyze_general_factorial(frame, metadata, response, int(order), options['ss_type'])
    result['plot_factors'] = plot_factors(result, options, options['interaction_plot'])
    emit(result['status'])
    emit(result['assumption'])
    emit(result['ss_method'])
    emit(StatTable(title='模型', headers=['运行数', '秩', '模型自由度', '残差自由度', 'SSE'],
                   values=[[result['n'], result['rank'], result['rank'] - 1, result['df'], result['sse']]]))
    type_iii = result['ss_type'] == 'III'
    emit(StatTable(title='分类因子 ANOVA（Type III）' if type_iii else '分类因子 ANOVA',
                   headers=['来源', '偏平方和', '自由度', '均方', 'F', 'p'] + (['可估计性'] if type_iii else []),
                   values=[[row.get(key) for key in ('term', 'ss', 'df', 'ms', 'f', 'p')]
                           + ([row.get('status', '可估计')] if type_iii else []) for row in result['anova']]))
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


def response_id(metadata, column):
    for key, label in metadata['column_map']['responses'].items():
        if label == column:
            return key
    raise ValueError('请选择设计定义中的响应列。')


def fold_design(frame, metadata, factors, preview):
    from doe_foldover import create_foldover, foldover_summary

    family = metadata['design']['design_type']
    details = {}
    if family == 'two_level_fractional':
        folded, updated = create_foldover(frame, metadata, factors)
        if preview:
            before = foldover_summary(frame, metadata)
            after = foldover_summary(folded, updated)
            old_aliases = {group['label'] for group in before['alias_groups']}
            new_aliases = {group['label'] for group in after['alias_groups']}
            details = dict(resolution=[before['resolution'], after['resolution']],
                           rank=[before['model_rank'], after['model_rank']],
                           removed_aliases=sorted(old_aliases - new_aliases),
                           added_aliases=sorted(new_aliases - old_aliases))
    elif family == 'plackett_burman':
        from doe_pb_foldover import create_pb_foldover

        folded, updated, summary = create_pb_foldover(frame, metadata, factors)
        before, after = summary['before'], summary['after']
        details = dict(main_rank=[before['main_rank'], after['main_rank']],
                       joint_rank=[before['joint_rank'], after['joint_rank']],
                       confounding_reduced=summary['confounding_reduced'])
        for key in ('complete', 'partial', 'estimable', 'unestimable'):
            details[key] = [len(before[key]), len(after[key])]
    elif family == 'split_plot':
        from doe_splitplot import create_split_plot_foldover

        folded, updated = create_split_plot_foldover(frame, metadata, factors)
        rank = 1 << len(metadata['design']['factors'])
        details = dict(blocks=[metadata['design']['block_count'], updated['design']['block_count']],
                       rank=[rank, rank])
    else:
        raise ValueError('请选择正规两水平部分因子、Plackett–Burman 或裂区设计。')
    if preview:
        lineage = updated['design']['foldover_lineage']
        source_id, added_id = lineage['run_map'][0]
        columns = metadata['column_map']
        run_column = columns['run_id']
        source = frame.loc[frame[run_column] == source_id].iloc[0]
        added = folded.loc[folded[run_column] == added_id].iloc[0]
        return dict(rows=[len(frame), len(folded)], source_run=source_id, added_run=added_id,
                    settings=[dict(factor=key, before=source[column], after=added[column])
                              for key, column in columns['factors'].items() if key in lineage['folded_factors']],
                    **details)
    return folded, updated


def plot_factors(result, options, interaction=True):
    factor_ids = [factor.factor_id for factor in result['design'].spec.factors]
    first = options['main_factor'].strip() or factor_ids[0]
    if first not in factor_ids:
        raise ValueError('请选择主效应因子。')
    second = None
    if interaction:
        second = options['interaction_factor'].strip() or next(factor for factor in factor_ids if factor != first)
        if second not in factor_ids or second == first:
            raise ValueError('交互图需要选择两个不同的因子。')
    return [first, second]


def create_plackett_burman(factors, responses, run_count, seed, replicates, center_points, block_replicates):
    from doe_core import DesignSpec
    from doe_pb import create_pb, pb_matrix_identity

    specs = screening_factors(factors)
    spec = DesignSpec('DOE', specs, tuple(responses), seed=seed,
                      design_type='plackett_burman', screening_matrix=pb_matrix_identity(run_count))
    return create_pb(spec, run_count, replicates, center_points=center_points, block_replicates=block_replicates)


def screening_factors(factors):
    from doe_core import FactorSpec

    return tuple(FactorSpec(low=None, high=None, factor_type='categorical', **factor)
                 if 'levels' in factor else FactorSpec(**factor) for factor in factors)


def create_definitive_screening(factors, responses, seed, replicates, blocks, center_points):
    from doe_core import DesignSpec
    from doe_dsd import create_dsd, dsd_matrix_identity

    specs = screening_factors(factors)
    spec = DesignSpec('DOE', specs, tuple(responses), seed=seed,
                      design_type='definitive_screening', screening_matrix=dsd_matrix_identity(specs))
    return create_dsd(spec, replicates, blocks=blocks, center_points=center_points)


def screening_report(result, emit, *, definitive):
    from stat_table import StatTable

    response = result['response']
    emit(result['status'])
    emit(result['assumption'])
    inference = result['inference']
    emit(StatTable(title='系数与效应', headers=['项', '系数', '效应', 'SE', 't', 'p'],
                   values=[[name, result['coefficients'][i], result['effects'][i],
                            *[inference[key][i] if inference else None for key in ('se', 't', 'p')]]
                           for i, name in enumerate(result['names'])]))
    emit(StatTable(title='模型', headers=['运行数', '项数', '秩', '残差自由度', 'SSE'],
                   values=[[result[key] for key in ('n', 'p', 'rank', 'df', 'sse')]]))
    if not definitive:
        curvature = result['curvature'] or {}
        emit(StatTable(title='纯误差与曲率', headers=['纯误差自由度', '纯误差平方和', '中心点偏差', 'F（残差）', 'p'],
                       values=[[result['pure_error_df'], result['pure_error_sse'],
                                curvature.get('difference'), curvature.get('f'), curvature.get('p')]]))
    if result.get('lenth'):
        emit(StatTable(title='Lenth PSE', headers=['PSE', '参考线', '自由度'],
                       values=[[result['lenth'][key] for key in ('pse', 'margin', 'df')]]))
    if inference and result['rank'] > 1:
        emit(StatTable(title='方差分析', headers=['来源', '平方和', '自由度', '均方', 'F', 'p'],
                       values=[['模型', result['ssr'], result['rank'] - 1, result['ssr'] / (result['rank'] - 1),
                                inference['f'], inference['model_p']],
                               ['残差', result['sse'], result['df'], inference['mse'], None, None],
                               ['总计', result['sst'], result['n'] - 1, None, None, None]]))
    emit(StatTable(title='混杂投影', headers=['线性项', '二阶项', '投影系数'],
                   values=[[item[key] for key in ('main', 'interaction', 'projection')]
                           for item in result['projections']]))
    alias = result['alias_matrix']
    if alias['rows'] and alias['columns']:
        emit(StatTable(title='别名矩阵', headers=['模型项', *alias['columns']],
                       values=[[name, *row] for name, row in zip(alias['rows'], alias['values'])]))
    if result['alias_relations']:
        emit(StatTable(title='混杂关系', headers=['模型项', '候选项', '系数', '状态'],
                       values=[[item.get('main', item.get('model_term')), item.get('interaction', item.get('effect')),
                                item.get('coefficient', item.get('projection')),
                                '可估计' if item.get('estimable', True) else '不可唯一估计']
                               for item in result['alias_relations']]))
    emit(StatTable(title='拟合与残差', headers=['运行ID', '响应', '拟合值', '残差'],
                   values=[[run.run_id, run.responses[response], result['fitted'][i], result['residuals'][i]]
                           for i, run in enumerate(result['design'].runs)]))
    if definitive:
        emit(StatTable(title='可估计性', headers=['项', '状态'],
                       values=[[name, '可估计' if estimable else '不可单独估计']
                               for name, estimable in zip(result['names'], result['estimable'])]))
        if len(result['nullspace']):
            emit(StatTable(title='零空间', headers=['序号', '模型项权重'],
                           values=[[index, '；'.join(f'{name}={weight:.6g}' for name, weight in zip(result['names'], row)
                                                     if abs(weight) > 1e-10)]
                                   for index, row in enumerate(result['nullspace'], 1)]))
        if result['nonlinear_projections']:
            emit(StatTable(title='平方与交互投影', headers=['平方项', '交互项', '投影系数'],
                           values=[[item[key] for key in ('square', 'interaction', 'projection')]
                                   for item in result['nonlinear_projections']]))


def analyze_plackett_burman(frame, metadata, column, options, emit):
    from doe_screening_analysis import analyze_pb

    result = analyze_pb(frame, metadata, response_id(metadata, column))
    result['plot_factors'] = plot_factors(result, options)
    screening_report(result, emit, definitive=False)
    return result


def screening_terms(text):
    text = text.strip().replace('；', ';')
    if not text:
        return None
    terms = []
    for term in (item.strip() for item in text.split(';')):
        if term.endswith(('^2', '²')):
            factor = term.removesuffix('^2').removesuffix('²').strip()
            terms.append([factor, factor])
        elif term:
            terms.append([factor.strip() for factor in term.split('*')])
    if not terms:
        raise ValueError('模型项不能只包含分隔符。')
    return terms


def analyze_definitive_screening(frame, metadata, column, options, emit):
    from doe_screening_analysis import analyze_dsd, named_screening_contrast
    from stat_table import StatTable

    response = response_id(metadata, column)
    method = options.get('selection_method')
    if method:
        from doe_selection_report import show_selection_tables
        from doe_stepwise import select_dsd_stepwise

        max_steps = options['max_steps']
        if int(max_steps) != max_steps:
            raise ValueError('最大步骤数必须是正整数。')
        selection = select_dsd_stepwise(
            frame, metadata, response, method=method,
            criterion=options['criterion'] if method == 'information_criteria' else None,
            candidates=screening_terms(options['candidates']),
            initial=screening_terms(options['initial']) if method != 'backward' else None,
            forced=screening_terms(options['forced']),
            alpha_enter=options['alpha_enter'] if method in ('stepwise', 'forward') else .15,
            alpha_remove=options['alpha_remove'] if method in ('stepwise', 'backward') else .15,
            max_steps=int(max_steps))
        result = selection.pop('analysis')
        result['selection'] = selection
        show_selection_tables(selection, lambda title, headers, values: emit(
            StatTable(title=title, headers=headers, values=values)))
    else:
        terms = screening_terms(options['terms'])
        if options.get('screening_model') == '主效应与平方':
            factors = metadata['design']['factors']
            terms = [(factor['factor_id'],) for factor in factors]
            terms += [(factor['factor_id'],) * 2 for factor in factors if factor['factor_type'] == 'continuous']
        elif options.get('screening_model') == '自定义' and terms is None:
            raise ValueError('请填写自定义模型项。')
        result = analyze_dsd(frame, metadata, response, terms=terms)
    result['plot_factors'] = plot_factors(result, options)
    screening_report(result, emit, definitive=True)
    if options['contrast'].strip():
        contrast = named_screening_contrast(result, options['contrast'])
        result['contrast'] = contrast
        state = '可估计' if contrast['estimable'] else '不可估计'
        values = [contrast[key] for key in ('estimate', 'se', 't', 'p')]
        emit(StatTable(title='指定对比', headers=['状态', '估计值', 'SE', 't', 'p'],
                       values=[[state, *values]]))
    return result


def statistics(result):
    return {key: value for key, value in result.items() if key not in {'design', 'observed_runs', '_fit_details'}}


def plot(result, _):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_factorial, plot_factorial_cube, plot_residuals

    if 'cube' in result:
        figure = Figure(figsize=(8, 6), layout='tight')
        plot_factorial_cube(figure.add_subplot(), result, **result['cube'])
        return figure
    if 'plot_factors' in result:
        figure = Figure(figsize=(12, 8), layout='tight')
        plot_factorial(figure, result, *result['plot_factors'], 'Pareto')
        return figure
    figure = Figure(figsize=(11, 4))
    plot_residuals(figure.subplots(1, 3), result)
    return figure


FACTORIAL_MODEL_FIELDS = [
    dict(id='order', label='最高交互阶数', type='number', default=2),
    dict(id='ss_type', label='平方和类型', type='select', default='I', choices=['I', 'III']),
]

MAIN_FACTOR = dict(id='main_factor', label='主效应因子 ID', type='text', default='')
INTERACTION_FACTOR = dict(id='interaction_factor', label='交互因子 ID', type='text', default='')

TWO_LEVEL = dict(label='两水平因子试验分析', columns=['响应列'], statistics=statistics, plot=plot,
                 parameters=[*FACTORIAL_MODEL_FIELDS,
                     dict(id='plot_kind', label='图形', type='select', default='因子分析图',
                          choices=['因子分析图', '残差图', '因子立方体图']),
                     *[dict(field, visible_when=dict(parameter='plot_kind', values=['因子分析图']))
                       for field in (MAIN_FACTOR, INTERACTION_FACTOR)],
                     dict(id='cube_axes', label='显示因子 ID（2 或 3 个，分号分隔）', type='text', default='',
                          visible_when=dict(parameter='plot_kind', values=['因子立方体图'])),
                     dict(id='cube_high', label='固定高水平因子 ID（分号分隔）', type='text', default='',
                          visible_when=dict(parameter='plot_kind', values=['因子立方体图'])),
                     dict(id='cube_fitted', label='使用拟合均值', type='boolean', default=False,
                          visible_when=dict(parameter='plot_kind', values=['因子立方体图'])),
                 ])


def plot_general(result, _):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_general_factorial

    figure = Figure(figsize=(12, 8))
    plot_general_factorial(figure, result, *result['plot_factors'])
    return figure


GENERAL = {**TWO_LEVEL, 'label': '一般全因子试验分析', 'plot': plot_general,
           'parameters': [*FACTORIAL_MODEL_FIELDS,
                          MAIN_FACTOR,
                          dict(id='interaction_plot', label='绘制交互作用图', type='boolean', default=True),
                          INTERACTION_FACTOR]}


def analyze_custom(frame, metadata, response, options, emit):
    from doe_custom_analysis import analyze_custom as fit
    from doe_diagnostics import contract
    from stat_table import StatTable

    kind = metadata['design']['design_type']
    if kind not in ('custom_factorial', 'custom_screening'):
        raise ValueError('请选择自定义因子或筛选设计工作表。')
    factor_count = len(metadata['design']['factors'])
    order = options.get('order') or min(2, factor_count)
    if int(order) != order or not 1 <= order <= factor_count:
        raise ValueError('最高交互阶数必须为 1 到因子数之间的整数。')
    response = response_id(metadata, response)
    result = fit(frame, metadata, response, int(order))
    emit(StatTable(title='诊断合同', headers=['项目', '值', '说明'], values=[
        [row['item'], row['value'], row['note']] for row in contract(result, kind)['rows']
    ]))
    fields = [('运行数', 'n'), ('项数', 'p'), ('秩', 'rank'), ('残差自由度', 'df'), ('SSE', 'sse')]
    if kind == 'custom_factorial':
        fields += [('纯误差自由度', 'pure_error_df'), ('失拟自由度', 'lack_of_fit_df'), ('条件数', 'condition')]
    emit(StatTable(title='模型', headers=[label for label, _ in fields],
                   values=[[result[key] for _, key in fields]]))
    inference = result['inference']
    columns = ['项', '系数', '效应']
    values = [[name, coef, effect] for name, coef, effect
              in zip(result['names'], result['coefficients'], result['effects'])]
    if kind == 'custom_factorial':
        columns += ['SE', 't', 'p']
        for i, row in enumerate(values):
            row.extend(inference[key][i] if inference else None for key in ('se', 't', 'p'))
    emit(StatTable(title='系数与效应', headers=columns, values=values))
    if result.get('anova'):
        emit(StatTable(title='项平方和', headers=['来源', '平方和', '自由度', '均方', 'F', 'p'], values=[
            [row.get('source', row.get('term')), row['ss'], row['df'], row['ms'], row['f'], row['p']]
            for row in result['anova']
        ]))
    emit(StatTable(title='拟合与残差', headers=['运行ID', '响应', '拟合值', '残差'], values=[
        [run.run_id, run.responses[response], fitted, residual]
        for run, fitted, residual in zip(result['design'].runs, result['fitted'], result['residuals'])
    ]))
    return result


def plot_custom(result, options):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_custom_screening, plot_factorial

    figure = Figure(figsize=(12, 8))
    spec = result['design'].spec
    if spec.design_type == 'custom_factorial':
        if len(spec.factors) == 1:
            return plot(result, options)
        plot_factorial(figure, result, *plot_factors(result, options), '')
        return figure
    plot_custom_screening(figure, result)
    return figure


CUSTOM_FACTORIAL = dict(label='自定义因子设计分析', columns=['响应列'], statistics=statistics,
                        plot=plot_custom, parameters=[
                            dict(id='order', label='最高交互阶数（0 使用默认值）', type='number', default=0),
                            MAIN_FACTOR, INTERACTION_FACTOR])
CUSTOM_SCREENING = dict(label='自定义筛选设计分析', columns=['响应列'], statistics=statistics,
                        plot=plot_custom, parameters=[])


def plot_plackett_burman(result, options):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_alias_heatmap, plot_factorial

    mode = options.get('effect_plot', 'Pareto')
    if mode == '别名热图':
        return plot_alias_heatmap(result['alias_matrix'])
    figure = Figure(figsize=(10, 8))
    plot_factorial(figure, result, *result['plot_factors'], mode)
    return figure


PLACKETT_BURMAN = {**TWO_LEVEL, 'label': 'Plackett–Burman 设计分析', 'plot': plot_plackett_burman,
                   'parameters': [MAIN_FACTOR, INTERACTION_FACTOR,
                                  dict(id='effect_plot', label='效应图类型', type='select',
                                       default='Pareto', choices=['Pareto', '正态', '半正态', '别名热图'])]}


def plot_definitive_screening(result, options):
    from matplotlib.figure import Figure

    from doe_residual_plot import plot_alias_heatmap, plot_dsd

    mode = options.get('effect_plot', 'Pareto')
    if mode == '别名热图':
        return plot_alias_heatmap(result['alias_matrix'])
    figure = Figure(figsize=(10, 8))
    plot_dsd(figure, result, result['plot_factors'], mode)
    return figure


DEFINITIVE_SCREENING = {**PLACKETT_BURMAN, 'label': '确定性筛选设计分析', 'plot': plot_definitive_screening,
                        'parameters': [dict(id='screening_model', label='模型', type='select', default='主效应',
                                            choices=['主效应', '主效应与平方', '自定义']),
                                       dict(id='terms', label='模型项（如 F1;F2;F1*F2）', type='text', default='',
                                            visible_when=dict(parameter='screening_model', values=['自定义'])),
                                       dict(id='contrast', label='系数对比（如 F1=1;F2=-1）', type='text', default=''),
                                       *PLACKETT_BURMAN['parameters']]}

DSD_SELECTION = {**DEFINITIVE_SCREENING, 'label': '确定性筛选设计自动选模',
                 'parameters': [
                     dict(id='selection_method', label='选模方法', type='select', default='stepwise',
                          choices=['stepwise', 'forward', 'backward', 'information_criteria']),
                     dict(id='criterion', label='信息准则', type='select', default='AICc', choices=['AICc', 'BIC']),
                     dict(id='alpha_enter', label='进入 α', type='number', default=.15),
                     dict(id='alpha_remove', label='移除 α', type='number', default=.15),
                     dict(id='candidates', label='候选项（分号分隔）', type='text', default=''),
                     dict(id='initial', label='初始项（分号分隔）', type='text', default=''),
                     dict(id='forced', label='强制项（分号分隔）', type='text', default=''),
                     dict(id='max_steps', label='最大步骤数', type='number', default=200),
                     *DEFINITIVE_SCREENING['parameters'][2:],
                 ]}


def analyze_split_plot(frame, metadata, column, options, emit):
    from doe_diagnostics import contract
    from doe_residual_plot import show_split_plot_tables
    from doe_splitplot_analysis import analyze_split_plot as fit
    from stat_table import StatTable

    result = fit(frame, metadata, response_id(metadata, column))
    result['plot_factors'] = plot_factors(result, options)
    emit(result['status'])
    emit(result['assumption'])
    emit(StatTable(title='诊断', headers=['项目', '值', '说明'],
                   values=[[row['item'], row['value'], row['note']] for row in contract(result, 'split_plot')['rows']]))
    show_split_plot_tables(result, lambda title, headers, values: emit(StatTable(title=title, headers=headers, values=values)))
    return result


def plot_split_plot_result(result, _):
    from matplotlib.figure import Figure
    from doe_residual_plot import plot_split_plot

    figure = Figure(figsize=(10, 7))
    plot_split_plot(figure, result, *result['plot_factors'])
    return figure


SPLIT_PLOT = dict(label='裂区设计分析', columns=['响应列'], statistics=statistics, plot=plot_split_plot_result,
                  parameters=[{**MAIN_FACTOR, 'label': '交互图 X 因子'},
                              {**INTERACTION_FACTOR, 'label': '交互图 Y 因子'}])


def binary_default_order(design_type):
    return 2 if design_type in ('two_level_full', 'general_full_factorial', 'central_composite', 'box_behnken') else 1


def fit_binary(frame, metadata, columns, options):
    from doe_binary_analysis import BINARY_FAMILIES, analyze_binary_doe
    design = metadata['design']
    design_type = design['design_type']
    family = next((key for key, types in BINARY_FAMILIES.items() if design_type in types), None)
    if family is None:
        raise ValueError('请选择支持二元响应的 DOE 工作表。')
    default_order = binary_default_order(design_type)
    order = options['order']
    if order is not None and order not in (1, 2):
        raise ValueError('模型阶次只支持 1 或 2。')
    terms = None
    if family == 'screening':
        model = options['screening_model']
        if model == '主效应与平方':
            factors = design['factors']
            terms = [(factor['factor_id'],) for factor in factors]
            terms += [(factor['factor_id'],) * 2 for factor in factors if factor['factor_type'] == 'continuous']
        elif model == '自定义':
            terms = screening_terms(options['terms'])
            if not terms:
                raise ValueError('自定义模型至少需要一个模型项。')
    result = analyze_binary_doe(frame, metadata, *columns, family,
                                model_order=int(order or default_order), selected_terms=terms)
    result['model_order'] = int(order or default_order)
    return result


def _binary_plot_axes(ids, options):
    if len(ids) < 2:
        return None
    first = options.get('main_factor') or next(f for f in ids if f != options.get('interaction_factor'))
    second = options.get('interaction_factor') or next(factor for factor in ids if factor != first)
    if first not in ids or second not in ids or first == second:
        raise ValueError('概率响应图需要两个不同的连续因子。')
    return first, second


def analyze_binary(frame, metadata, columns, options, emit):
    from doe_binary_report import show_binary_tables
    from stat_table import StatTable

    from doe_binary_analysis import BINARY_FAMILIES

    design = metadata['design']
    if design['design_type'] in BINARY_FAMILIES['rsm']:
        _binary_plot_axes([factor['factor_id'] for factor in design['factors']
                           if factor['factor_type'] == 'continuous'], options)
    result = fit_binary(frame, metadata, columns, options)
    emit(result['fit_status'])
    emit(result['assumption'])
    show_binary_tables(result, lambda title, headers, values: emit(StatTable(title=title, headers=headers, values=values)))
    return result


def binary_statistics(result):
    return {key: value for key, value in result.items() if key not in {'design', 'detail', 'matrix'}}


def plot_binary(result, options):
    if result['family'] != 'rsm':
        return None
    from doe_binary_report import plot_binary_probability

    ids = [factor.factor_id for factor in result['design'].spec.factors if factor.factor_type == 'continuous']
    axes = _binary_plot_axes(ids, options)
    return plot_binary_probability(result, *axes) if axes else None


BINARY = dict(label='DOE 二元响应分析', columns=['事件数', '试验数'], statistics=binary_statistics, plot=plot_binary,
              parameters=[dict(id='order', label='模型阶次', type='number', default=None),
                          dict(id='screening_model', label='DSD 模型', type='select', default='主效应',
                               choices=['主效应', '主效应与平方', '自定义']),
                          dict(id='terms', label='模型项（分号分隔）', type='text', default=''),
                          {**MAIN_FACTOR, 'label': '概率图 X 因子'},
                          {**INTERACTION_FACTOR, 'label': '概率图 Y 因子'}])


def predict_binary(frame, metadata, columns, options, emit, *, model=None):
    import json

    from doe_binary_analysis import BINARY_FAMILIES, predict_binary_probability
    from doe_binary_report import probability_table

    if metadata['design']['design_type'] not in BINARY_FAMILIES['rsm']:
        raise ValueError('请选择响应面设计工作表。')
    try:
        settings = json.loads(options['settings'])
    except json.JSONDecodeError as error:
        raise ValueError('因子设置必须是有效的 JSON 对象。') from error
    if model is None:
        model = fit_binary(frame, metadata, columns, {'order': options.get('order')})
    factors = model['design'].spec.factors
    if isinstance(settings, dict):
        for factor in factors:
            value = settings.get(factor.factor_id)
            if factor.level_type == 'numeric' and isinstance(value, str):
                settings[factor.factor_id] = next((level for level in factor.levels if str(level) == value), value)
    result = predict_binary_probability(model, settings, options['confidence'], options['side'])
    emit(probability_table(result, factors))
    return result


BINARY_PREDICTION = dict(
    label='响应面二元概率预测', columns=BINARY['columns'],
    parameters=[dict(id='order', label='模型阶次', type='number', default=2),
                dict(id='settings', label='因子设置', type='text', default=''),
                dict(id='confidence', label='置信水平（0–1）', type='number', default=.95),
                dict(id='side', label='区间方向', type='select', default='two_sided',
                     choices=['two_sided', 'lower', 'upper'])])


def optimize_binary(frame, metadata, columns, options, emit, cancel=None, *, model=None):
    import json

    from doe_binary_analysis import BINARY_FAMILIES
    from doe_binary_report import binary_optimization_rows
    from doe_optimize import optimize_binary_rsm
    from stat_table import StatTable

    if metadata['design']['design_type'] not in BINARY_FAMILIES['rsm']:
        raise ValueError('请选择响应面设计工作表。')
    try:
        constraints = json.loads(options['constraints'] or '{}')
    except json.JSONDecodeError as error:
        raise ValueError('因子约束必须是有效的 JSON 对象。') from error
    if not isinstance(constraints, dict) or constraints.keys() - {'bounds', 'categories', 'start'}:
        raise ValueError('因子约束只接受 bounds、categories 和 start。')
    if model is None:
        model = fit_binary(frame, metadata, columns, {'order': options.get('order')})
    factors = model['design'].spec.factors
    categories = constraints.get('categories')
    if isinstance(categories, dict):
        for factor in factors:
            levels = categories.get(factor.factor_id)
            if factor.level_type == 'numeric' and isinstance(levels, list):
                numeric = {str(level): level for level in factor.levels}
                categories[factor.factor_id] = [numeric.get(level, level) if isinstance(level, str) else level
                                                for level in levels]
    controls = {key: options[key] for key in ('goal', 'criterion', 'lower', 'target', 'upper', 'weight')}
    result = optimize_binary_rsm(model, **controls, **constraints, cancel=cancel)
    emit(StatTable(title='二元响应优化结果', headers=['项目', '值'],
                   values=binary_optimization_rows(result, factors)))
    return result


BINARY_OPTIMIZATION = dict(
    label='响应面二元响应优化', columns=BINARY['columns'],
    parameters=[dict(id='order', label='模型阶次', type='number', default=2),
                dict(id='goal', label='目标', type='select', default='maximize',
                     choices=['maximize', 'minimize', 'target']),
                dict(id='criterion', label='标准', type='select', default='probability',
                     choices=['probability', 'desirability']),
                dict(id='lower', label='概率下限 L', type='number', default=None),
                dict(id='target', label='目标概率 T', type='number', default=None, required=True),
                dict(id='upper', label='概率上限 U', type='number', default=None),
                dict(id='weight', label='权重', type='number', default=1.0),
                dict(id='constraints', label='因子约束', type='text', default='')])


RSM_FAMILIES = ('central_composite', 'box_behnken', 'custom_rsm')


def rsm_terms(spec, omitted):
    from doe_rsm_model import TermModel

    excluded = {term.strip() for term in omitted.replace('；', ';').split(';') if term.strip()}
    if not excluded:
        return None
    full = TermModel(spec.factors, spec.model_terms if spec.design_type == 'custom_rsm' else None).terms
    unknown = excluded - set(full)
    if unknown:
        raise ValueError('排除项不在当前模型中：' + '、'.join(sorted(unknown)))
    return [term for term in full if term not in excluded]


def analyze_continuous_rsm(frame, metadata, column, options, emit):
    from doe_core import DesignSpec
    from doe_custom_analysis import analyze_custom_rsm
    from doe_rsm import analyze_rsm
    from doe_rsm_report import show_rsm_tables
    from stat_table import StatTable

    spec = DesignSpec.from_dict(metadata['design'])
    if spec.design_type not in RSM_FAMILIES:
        raise ValueError('请选择响应面设计工作表。')
    fit = analyze_custom_rsm if spec.design_type == 'custom_rsm' else analyze_rsm
    result = fit(frame, metadata, response_id(metadata, column),
                 rsm_terms(spec, options['omit_terms']), options['use_blocks'])
    emit(result['status'])
    emit(result['assumption'])
    show_rsm_tables(result, lambda title, headers, values: emit(StatTable(title=title, headers=headers, values=values)))
    return result


def rsm_statistics(result):
    internal = {'design', 'term_model', 'matrix', '_response_offset', '_local_intercept'}
    return {key: value for key, value in result.items() if key not in internal}


def plot_continuous_rsm(result, options):
    import json
    from matplotlib.figure import Figure

    from doe_rsm_report import plot_rsm

    factors = result['design'].spec.factors
    positions = {factor.factor_id: i for i, factor in enumerate(factors) if factor.factor_type == 'continuous'}
    if len(positions) < 2:
        return None
    first = options.get('main_factor') or next(iter(positions))
    second = options.get('interaction_factor') or next(factor for factor in positions if factor != first)
    if first not in positions or second not in positions or first == second:
        raise ValueError('响应面绘图需要选择两个不同的连续因子。')
    try:
        fixed = json.loads(options.get('fixed') or '{}')
    except json.JSONDecodeError as error:
        raise ValueError('固定因子设置必须是 JSON 对象。') from error
    if not isinstance(fixed, dict) or fixed.keys() - {factor.factor_id for factor in factors}:
        raise ValueError('固定设置必须使用设计中的因子 ID。')
    for factor in factors:
        value = fixed.get(factor.factor_id)
        if factor.level_type == 'numeric' and isinstance(value, str):
            fixed[factor.factor_id] = next((level for level in factor.levels if str(level) == value), value)
    figure = Figure(figsize=(10, 8))
    plot_rsm(figure, result, positions[first], positions[second], fixed)
    return figure


CONTINUOUS_RSM = dict(
    label='连续响应面分析', columns=['响应列'], statistics=rsm_statistics, plot=plot_continuous_rsm,
    parameters=[dict(id='use_blocks', label='将区组纳入模型', type='boolean', default=True),
                dict(id='omit_terms', label='排除模型项（分号分隔）', type='text', default=''),
                {**MAIN_FACTOR, 'label': '响应面 X 因子'}, {**INTERACTION_FACTOR, 'label': '响应面 Y 因子'},
                dict(id='fixed', label='固定因子设置（编码值或分类水平）', type='text', default='')])


def predict_continuous_rsm(frame, metadata, column, options, emit):
    import json

    from doe_core import DesignSpec
    from doe_predict import predict_point
    from doe_rsm_report import point_prediction_table

    spec = DesignSpec.from_dict(metadata['design'])
    if spec.design_type not in RSM_FAMILIES:
        raise ValueError('请选择响应面设计工作表。')
    try:
        settings = json.loads(options['settings'])
    except json.JSONDecodeError as error:
        raise ValueError('因子设置必须是有效的 JSON 对象。') from error
    if not isinstance(settings, dict):
        raise ValueError('因子设置必须是 JSON 对象。')
    for factor in spec.factors:
        value = settings.get(factor.factor_id)
        if factor.level_type == 'numeric' and isinstance(value, str):
            settings[factor.factor_id] = next((level for level in factor.levels if str(level) == value), value)
    result = predict_point(frame, metadata, response_id(metadata, column), settings,
                           terms=rsm_terms(spec, options['omit_terms']), blocks=options['use_blocks'],
                           confidence=options['confidence'] if options['show_intervals'] else None,
                           side=options['side'])
    emit(point_prediction_table(result))
    if result['block'] is not None:
        emit(f"区组参考：{result['block']}")
    return {key: value for key, value in result.items() if key not in {'model', 'design'}}


CONTINUOUS_RSM_PREDICTION = dict(
    label='连续响应面点预测', columns=['响应列'],
    parameters=[*CONTINUOUS_RSM['parameters'][:2], BINARY_PREDICTION['parameters'][1],
                dict(id='show_intervals', label='计算 CI 和 PI', type='boolean', default=True),
                *BINARY_PREDICTION['parameters'][2:]])


def optimize_continuous_rsm(frame, metadata, options, emit):
    import json
    from fractions import Fraction

    from doe_core import DesignSpec
    from doe_optimize import actual_rsm_bounds, optimize_rsm
    from stat_table import StatTable

    spec = DesignSpec.from_dict(metadata['design'])
    if spec.design_type not in RSM_FAMILIES[:2]:
        raise ValueError('请选择中心复合或 Box–Behnken 设计工作表。')
    try:
        raw = json.loads(options['objectives'])
        constraints = json.loads(options['constraints'] or '{}')
    except json.JSONDecodeError as error:
        raise ValueError('优化目标和因子约束必须是有效的 JSON 对象。') from error
    if not isinstance(raw, dict) or not isinstance(constraints, dict) or constraints.keys() - {'bounds', 'categories'}:
        raise ValueError('优化约束只接受 bounds 和 categories。')
    objectives = {response_id(metadata, label): objective for label, objective in raw.items()}
    continuous = [factor for factor in spec.factors if factor.factor_type == 'continuous']
    bounds, actual = actual_rsm_bounds(continuous, constraints.get('bounds'))
    categories = constraints.get('categories')
    if isinstance(categories, dict):
        for factor in spec.factors:
            level = categories.get(factor.factor_id)
            if factor.level_type == 'numeric' and isinstance(level, str):
                categories[factor.factor_id] = next((value for value in factor.levels if str(value) == level), level)
    result = optimize_rsm(frame, metadata, objectives, bounds, categories)
    best = result['best']
    emit(result['reason'] or '搜索完成。可安排确认试验验证模型预测。')
    emit(StatTable(title='优化摘要', headers=['项目', '值'],
                   values=[['状态', result['status']], ['方法', result['method']], ['来源快照', result['snapshot_id']],
                           ['参考区组', result['block']], ['起点数', result['solver_starts']],
                           ['函数评价数', result['solver_evaluations']],
                           ['未收敛起点', len(result['solver_failures'])]]))
    if best is not None and result['status'] != 'solver_failure':
        if any(not Fraction(low) <= Fraction(best['factor_levels'][factor]) <= Fraction(high)
               for factor, (low, high) in actual.items()):
            raise ValueError('优化候选超出实际因子边界。')
        emit(StatTable(title='优化建议', headers=['因子', '编码', '实际设置', '实际下限', '实际上限', '单位'],
                       values=[[factor.name, best['coded'][factor.factor_id], best['factor_levels'][factor.factor_id],
                                *actual[factor.factor_id], factor.unit] for factor in continuous] +
                              [[factor.name, None, result['categories'][factor.factor_id], None, None, factor.unit]
                               for factor in spec.factors if factor.factor_type == 'categorical']))
        emit(StatTable(title='响应预测', headers=['响应', '预测', '目标', '低阈值', '高阈值', '单响应期望度', '综合期望度'],
                       values=[[name, best['predictions'][name], config['target'], config['low'], config['high'],
                                best['desirabilities'][name], best['composite_desirability']]
                               for name, config in objectives.items()]))
    emit(StatTable(title='搜索候选', headers=['序号', '候选来源', '可行', '目标函数值', 'D', '编码点', '状态'],
                   values=[[index, candidate['candidate_type'], '是' if candidate['feasible'] else '否',
                            candidate['objective_value'], candidate['composite_desirability'],
                            ', '.join(f'{key}={value:g}' for key, value in candidate['coded'].items()),
                            candidate['status']] for index, candidate in enumerate(result['candidates'], 1)]))
    for limitation in result['limitations']:
        emit(limitation)
    block_column = metadata['column_map'].get('block')
    result['_contour'] = (
        spec.factors, bounds, frame[block_column].nunique() if block_column is not None else 0,
        {label: response_id(metadata, label) for label in raw},
    )
    return result


def optimization_statistics(result):
    return {key: value for key, value in result.items() if key != '_contour'}


def plot_continuous_optimization(result, options):
    from matplotlib.figure import Figure

    from doe_rsm_model import TermModel
    from doe_rsm_report import plot_optimization_contour

    if result['status'] not in ('success', 'infeasible'):
        return None
    factors, bounds, block_count, response_names = result['_contour']
    free = [factor for factor, (low, high) in bounds.items() if low < high]
    if len(free) < 2:
        return None
    label = options.get('plot_response')
    if label and label not in response_names:
        raise ValueError('请选择参与优化的响应绘图。')
    response = response_names[label] if label else next(iter(result['models']))
    first = options.get('main_factor') or free[0]
    second = options.get('interaction_factor') or next(factor for factor in free if factor != first)
    figure = Figure(figsize=(8, 6))
    model = TermModel(factors, result['terms'][response], blocks=block_count)
    plot_optimization_contour(figure, result, model, bounds, response, first, second)
    return figure


CONTINUOUS_RSM_OPTIMIZATION = dict(
    label='连续响应面优化', columns=[], statistics=optimization_statistics, plot=plot_continuous_optimization,
    parameters=[dict(id='objectives', label='响应目标', type='text', default=''),
                dict(id='constraints', label='因子约束', type='text', default=''),
                dict(id='plot_response', label='等高线响应', type='text', default=''),
                {**MAIN_FACTOR, 'label': '等高线 X 因子'}, {**INTERACTION_FACTOR, 'label': '等高线 Y 因子'}])


def overlay_report(frame, metadata, options, emit):
    import json

    import numpy as np
    import pandas as pd

    from doe_core import DesignSpec, restore_design_result
    from doe_overlay import overlay_contours
    from stat_table import StatTable

    spec = DesignSpec.from_dict(metadata['design'])
    if spec.design_type not in ('central_composite', 'box_behnken'):
        raise ValueError('叠加等高线仅支持中心复合设计或 Box–Behnken 设计。')

    def read_object(name, label):
        try:
            value = json.loads(options[name] or '{}')
        except json.JSONDecodeError as error:
            raise ValueError(f'{label}必须是有效 JSON 对象。') from error
        if not isinstance(value, dict):
            raise ValueError(f'{label}必须是 JSON 对象。')
        return value

    ranges = read_object('ranges', '响应可接受范围')
    if not ranges:
        design = restore_design_result(frame, metadata)
        for response in spec.response_names[:2]:
            label = metadata['column_map']['responses'][response]
            values = pd.to_numeric(frame[label], errors='coerce').dropna()
            values = values[np.isfinite(values)]
            if len(values) and float(values.min()) < float(values.max()):
                ranges[response] = [float(values.min()), float(values.max())]
    if len(ranges) < 2:
        raise ValueError('至少需要两个响应的可接受范围；请在 JSON 中提供下限和上限。')
    fixed = read_object('fixed', '其余连续因子固定值')
    categories = read_object('categories', '分类因子水平')
    grid = options['grid']
    if int(grid) != grid:
        raise ValueError('网格数必须是整数。')
    result = overlay_contours(
        frame, metadata, ranges, options['main_factor'], options['interaction_factor'],
        fixed, categories, int(grid))
    emit(f"快照 {result['snapshot_id']}；可行网格占比 {result['feasible_fraction']:.1%}。")
    if result['feasible_fraction'] == 0:
        emit('可行区域为空：没有一个网格点同时满足全部响应范围。')
    else:
        emit('绿色区域为全部响应同时可接受的交集，范围包含端点。')
    emit(StatTable(
        title='叠加等高线摘要',
        headers=['项目', '值'],
        values=[
            ['设计类型', result['design_type']],
            ['横轴因子', result['factors'][0]],
            ['纵轴因子', result['factors'][1]],
            ['快照', result['snapshot_id']],
            ['可行网格占比', result['feasible_fraction']],
            ['参考区组', result['block']],
        ]))
    emit(StatTable(
        title='响应可行范围',
        headers=['响应', '下限', '上限', '范围内网格占比'],
        values=[[name, *result['limits'][name], result['inside_fraction'][name]]
                for name in result['limits']],
        number_formats=['General', 'General', 'General', '0.00%']))
    if result['fixed']:
        names = {factor.factor_id: factor.name for factor in spec.factors}
        emit(StatTable(
            title='固定因子',
            headers=['因子', '名称', '设置'],
            values=[[key, names.get(key, ''), value] for key, value in result['fixed'].items()]))
    return result


def overlay_statistics(result):
    return {key: value for key, value in result.items()
            if key not in {'xx', 'yy', 'z', 'feasible'}}


def plot_overlay_contours(result, _options):
    from doe_overlay import plot_overlay

    figure, _ = plot_overlay(result)
    return figure


OVERLAY = dict(
    label='多响应叠加等高线', columns=[], run_frame=overlay_report,
    statistics=overlay_statistics, plot=plot_overlay_contours,
    parameters=[
        {**MAIN_FACTOR, 'label': '等高线 X 因子'},
        {**INTERACTION_FACTOR, 'label': '等高线 Y 因子'},
        dict(id='ranges', label='响应可接受范围（JSON）', type='text', default=''),
        dict(id='fixed', label='其余连续因子固定编码值（JSON）', type='text', default=''),
        dict(id='categories', label='分类因子水平（JSON）', type='text', default=''),
        dict(id='grid', label='网格数', type='number', default=60),
    ])


POWER = dict(label='试验设计功效与样本量', columns=[], parameters=[
    dict(id='main_factor', label='目标因子', type='text', default=''),
    dict(id='alpha', label='显著性水平（α）', type='number', default=.05),
    dict(id='delta', label='效应 δ（高－低）', type='number', default=1),
    dict(id='sigma', label='误差标准差 σ', type='number', default=1),
    dict(id='mode', label='计算方式', type='select', default='固定重复次数', choices=['固定重复次数', '目标功效']),
    dict(id='repeats', label='固定重复次数', type='number', default=2),
    dict(id='target_power', label='目标功效', type='number', default=.8),
])


def evaluate_design(frame, metadata, emit):
    from doe_core import restore_design_result
    from doe_custom import design_evaluation
    from stat_table import StatTable

    result = design_evaluation(restore_design_result(frame, metadata))
    rows = [['设计', result['design_id']], ['类型', result['design_type']], ['运行数', result['runs']]]
    metrics = result['metrics']
    if metrics is not None:
        rows.append(['模型项', '；'.join(result['terms'])])
        labels = [('参数数', 'p'), ('矩阵秩', 'rank'), ('条件数', 'condition'),
                  ("logdet(X'X)", 'logdet'), ("det(X'X)", 'det_xtx'),
                  ('最小平方间距', 'min_squared_distance')]
        rows.extend([label, metrics[key]] for label, key in labels)
    rows.append(['说明', result['note']])
    emit(StatTable(title='设计评价', headers=['项目', '值'], values=rows))
    return result


DESIGN_EVALUATION = dict(label='评价试验设计', columns=[], parameters=[])


def analyze_power(frame, metadata, options, emit):
    from doe_core import restore_design_result
    from doe_power import calculate_power, power_design_matrix
    from stat_table import StatTable

    design = restore_design_result(frame, metadata)
    points, factors = power_design_matrix(frame, metadata, design)
    factor = options['main_factor'] or factors[0]
    if options['mode'] == '固定重复次数':
        repeats = options['repeats']
        if int(repeats) != repeats:
            raise ValueError('固定重复次数必须为整数。')
        solve = {'fixed_replicates': int(repeats)}
    else:
        solve = {'target_power': options['target_power']}
    delta, sigma, alpha = (options[key] for key in ('delta', 'sigma', 'alpha'))
    result = calculate_power(points, factors, factor, delta, sigma, alpha, **solve)
    df = result['df']
    emit(StatTable(
        title='试验设计功效与样本量',
        headers=['目标因子', '设计点', '重复次数', '总运行数', '功效', '模型自由度', '检验自由度', '误差自由度'],
        values=[(factor, len(points), result['replicates'], result['total_runs'], result['power'],
                 df['model'], df['test'], df['error'])],
        number_formats=['General', '0', '0', '0', '0.00%', '0', '0', '0'],
    ))
    emit(f"方法：{result['method']}。")
    emit(f'效应假设：δ（高－低）={delta:g}；主效应系数 β=δ/2={delta / 2:g}。')
    emit(f'噪声假设：误差标准差 σ={sigma:g}；显著性水平 α={alpha:g}。')
    for assumption in result['assumptions']:
        emit(assumption)
    return result
