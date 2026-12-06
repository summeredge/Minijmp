"""DOE 变异性分析的工作区、Web 与 MCP 共用入口。"""
from math import isfinite, log
from statistics import fmean


def analyze_variability(frame, metadata, columns, options, emit):
    from doe_core import restore_design_result
    from doe_variability import analyze_variability as calculate
    from stat_table import StatTable
    from web_doe import response_id

    mode = {
        '同次运行多响应': 'within_run',
        '独立运行单响应': 'independent_runs',
    }[options['mode']]
    responses = tuple(response_id(metadata, column) for column in columns)
    result = calculate(frame, metadata, responses, mode=mode)
    design = restore_design_result(frame, metadata)
    result['main_effects'], result['omitted_plot_groups'] = _main_effects(result, design)

    emit(f"变异性推断：{result['status_message']}。")
    emit(StatTable(
        title='摘要',
        headers=['因子设定', '区组', 'Mean', 'SD', 'N', 'missing', 'run IDs'],
        values=[[', '.join(f'{name}={value}' for name, value in row['settings'].items()),
                 row['block'], row['mean'], row['sd'], row['n'], row['missing'],
                 ', '.join(map(str, row['run_ids']))]
                for row in result['summaries']],
    ))

    fit = result['fit']
    rows = [['推断状态', result['status_message']]]
    if fit is None:
        rows.append(['模型', '未拟合'])
    else:
        rows.extend([
            ['截距', fit['intercept']], ['SSE', fit['sse']],
            ['模型秩', fit['rank']], ['误差自由度', fit['df_error']], ['MSE', fit['mse']],
        ])
        if fit['block_effects']:
            rows.append(['参考区组', fit['block_reference']])
            rows.extend([f'区组 {level} 效应', effect]
                        for level, effect in fit['block_effects'].items())
    emit(StatTable(title='拟合', headers=['统计量', '值'], values=rows))

    if fit is not None:
        emit(StatTable(
            title='主效应检验',
            headers=['因子', '系数', '高-低效应', 'SE', '调整 SS', 'F', 'p'],
            values=[[name, term['coefficient'], term['effect_high_minus_low'],
                     term['standard_error'], term['adjusted_ss'], term['f'], term['p']]
                    for name, term in fit['terms'].items()],
        ))
    return result


def _main_effects(result, design):
    effects = []
    omitted = sum(row['sd'] is None or row['sd'] <= 0 or not isfinite(row['sd'])
                  for row in result['summaries'])
    for factor in design.spec.factors:
        logged = {-1: [], 1: []}
        for row in result['summaries']:
            sd = row['sd']
            if sd is None or sd <= 0 or not isfinite(sd):
                continue
            value = row['settings'][factor.factor_id]
            level = (factor.to_coded(value) if factor.factor_type == 'continuous'
                     else -1 if value == factor.levels[0] else 1)
            if level in logged:
                logged[level].append(log(sd))
        if logged[-1] and logged[1]:
            effects.append((factor.factor_id, fmean(logged[-1]), fmean(logged[1])))
    return effects, omitted


def plot_variability(result, _options):
    from matplotlib.figure import Figure

    from chart_style import style_axes

    effects = result['main_effects']
    if not effects:
        return None
    figure = Figure(figsize=(6.5, 4))
    axis = figure.add_subplot(111)
    for factor, low, high in effects:
        axis.plot(('低', '高'), (low, high), marker='o', label=factor)
    title = 'ln(SD) 主效应图（可用组均值）'
    if result['omitted_plot_groups']:
        title += f"；排除 {result['omitted_plot_groups']} 个 SD 不可用组"
    axis.set_title(title)
    axis.set_xlabel('因子水平')
    axis.set_ylabel('平均 ln(SD)')
    axis.grid(axis='y', alpha=.25)
    axis.legend(title='因子')
    style_axes(axis)
    figure.tight_layout()
    return figure


VARIABILITY = dict(
    label='因子设计变异性分析',
    columns=['响应列'],
    multiple_columns=True,
    plot=plot_variability,
    parameters=[
        dict(id='mode', label='重复结构', type='select', default='同次运行多响应',
             choices=['同次运行多响应', '独立运行单响应']),
    ],
)
