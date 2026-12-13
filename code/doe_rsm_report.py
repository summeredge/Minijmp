"""响应面图形与报告。"""

import numpy as np


def plot_rsm(figure, result, first, second, fixed):
    from matplotlib import font_manager
    from scipy import stats
    factors = result['design'].spec.factors
    spec = result['design'].spec
    if (first == second or not 0 <= first < len(factors)
            or not 0 <= second < len(factors)
            or factors[first].factor_type != 'continuous'
            or factors[second].factor_type != 'continuous'):
        raise ValueError('响应面绘图需要选择两个不同的连续因子。')
    if spec.design_type == 'central_composite':
        alpha = spec.ccd_alpha
    else:
        # 自定义响应面：轴点范围取实际编码最大值，不使用未声明的 alpha。
        from doe_custom import coded_value
        alpha = max([1.0] + [
            abs(coded_value(factor, run.settings[factor.factor_id],
                            run.point_type))
            for factor in factors if factor.factor_type == 'continuous'
            for run in result['design'].runs if run.point_type == 'axial'])
    axis_ids = {factors[first].factor_id, factors[second].factor_id}
    fixed_continuous = {}
    categorical = {}
    for factor in factors:
        if factor.factor_type == 'categorical':
            level = fixed.get(factor.factor_id, factor.levels[0])
            if level not in factor.levels:
                raise ValueError(f'分类因子 {factor.factor_id} 必须选择已声明水平。')
            categorical[factor.factor_id] = level
        elif factor.factor_id not in axis_ids:
            try:
                value = float(fixed.get(factor.factor_id, 0))
            except (TypeError, ValueError) as error:
                raise ValueError(f'因子 {factor.factor_id} 固定值必须是有限数值。') from error
            if not np.isfinite(value) or abs(value) > alpha:
                raise ValueError('固定编码水平必须位于轴点范围内')
            fixed_continuous[factor.factor_id] = value
    axis = np.linspace(-alpha, alpha, 50)
    xx, yy = np.meshgrid(axis, axis)
    model = result['term_model']
    block = result['blocks'][0] if model.blocks and result['blocks'] else None
    rows = []
    for x_value, y_value in zip(xx.ravel(), yy.ravel()):
        values = dict(fixed_continuous)
        values[factors[first].factor_id] = x_value
        values[factors[second].factor_id] = y_value
        values.update(categorical)
        rows.append(model.row(values, block))
    from doe_rsm import local_model
    origin, coefficients = local_model(result)
    zz = (origin + np.vstack(rows) @ coefficients).reshape(xx.shape)
    contour = figure.add_subplot(221)
    surface = figure.add_subplot(222, projection='3d')
    residual = figure.add_subplot(223)
    normal = figure.add_subplot(224)
    contour.contourf(xx, yy, zz, levels=15)
    fixed_outside = any(abs(value) > 1 for value in fixed_continuous.values())
    outside = (abs(xx) > 1) | (abs(yy) > 1) | fixed_outside
    if spec.design_type == 'central_composite' and alpha > 1:
        outside |= (xx**2 + yy**2 > alpha**2)
    if outside.any():
        contour.contourf(xx, yy, outside.astype(float), levels=[.5, 1.5],
                         colors='none', hatches=['///'])
    if alpha > 1:
        from matplotlib.patches import Rectangle
        contour.add_patch(Rectangle((-1, -1), 2, 2, fill=False,
                                    color='white', linestyle='--'))
    contour.set_title('等高线（斜线为因子点范围外）')
    surface.plot_surface(xx, yy, np.where(outside, np.nan, zz), cmap='viridis')
    if outside.any():
        surface.plot_surface(xx, yy, np.where(outside, zz, np.nan),
                             color='indianred', alpha=.55)
    surface.set_title('响应面（红色为因子点范围外）')
    for ax in (contour, surface):
        ax.set_xlabel(factors[first].factor_id)
        ax.set_ylabel(factors[second].factor_id)
    residual.scatter(result['fitted'], result['residuals'])
    residual.axhline(0, color='black')
    residual.set_title('残差与拟合值')
    stats.probplot(result['residuals'], dist='norm', plot=normal)
    normal.set_title('残差正态概率图')
    normal.set_xlabel('理论分位数')
    normal.set_ylabel('残差分位数')
    fixed_text = ', '.join(
        f'{factor_id}={value:g}'
        for factor_id, value in fixed_continuous.items()) or '无'
    categories_text = ', '.join(
        f'{factor.factor_id}={categorical[factor.factor_id]}'
        for factor in factors if factor.factor_type == 'categorical')
    title = [f"响应 {result['response']}",
             f'{factors[first].factor_id} × {factors[second].factor_id}',
             f'固定连续编码 {fixed_text}']
    if categories_text:
        title.append(f'分类水平 {categories_text}')
    if block is not None:
        title.append(f'参考区组={block}')
    title.append('分析快照')
    from chart_style import font_families
    font = font_manager.FontProperties(family=font_families('Microsoft YaHei'))
    figure.suptitle('；'.join(title), fontproperties=font)
    for ax in (contour, surface, residual, normal):
        ax.title.set_fontproperties(font)
        ax.xaxis.label.set_fontproperties(font)
        ax.yaxis.label.set_fontproperties(font)
    figure.tight_layout()


def show_rsm_tables(result, show_table):
    design = result['design']
    inference = result['inference']
    show_table('因子编码', ['因子', '名称', '低水平', '高水平', '单位'],
               [[f.factor_id, f.name, f.low, f.high, f.unit or ''] for f in design.spec.factors])
    show_table('系数', ['项', '系数', 'SE', 't', 'p', 'CI低', 'CI高'],
               [[name, result['coefficients'][i], *[inference[key][i] if inference else None
                                                    for key in ('se', 't', 'p', 'ci_low', 'ci_high')]]
                for i, name in enumerate(result['names'])])
    if result['blocks']:
        show_table('区组', ['区组', '运行数'],
                   [[block, sum(run.block == block for run in design.runs)] for block in result['blocks']])
    show_table('模型', ['n', '项数', '秩', '残差自由度', 'SSE', 'SSR', 'SST', 'R²', '调整R²', 'F', '模型p'],
               [[*[result[key] for key in ('n', 'p', 'rank', 'df', 'sse', 'ssr', 'sst', 'r2', 'adjusted_r2')],
                 inference['f'] if inference else None, inference['model_p'] if inference else None]])
    if result['anova']:
        show_table('项平方和', ['来源', '平方和', '自由度', '均方', 'F', 'p'],
                   [[row[key] for key in ('source', 'ss', 'df', 'ms', 'f', 'p')] for row in result['anova']])
        show_diagnostic_availability(result, show_table)
    lof = result['lack_of_fit'] or {}
    show_table('纯误差与失拟', ['来源', '平方和', '自由度', 'F', 'p'],
               [['纯误差', result['pure_error_sse'], result['pure_error_df'], None, None],
                ['失拟', result['lack_of_fit_sse'], result['lack_of_fit_df'], lof.get('f'), lof.get('p')]])
    if result['curvature']:
        show_table('中心点曲率', ['中心点偏移', '对比平方和', '自由度', 'F', 'p'],
                   [[result['curvature'][key] for key in ('difference', 'ss', 'df', 'f', 'p')]])
    show_table('拟合与残差', ['运行ID', '运行序', '响应', '拟合值', '残差'],
               [[run.run_id, run.run_order, run.responses[result['response']], result['fitted'][i], result['residuals'][i]]
                for i, run in enumerate(design.runs)])
    show_table('逐点影响诊断',
               ['运行ID', '运行序', '杠杆', '标准化残差', '删除残差', '删除学生化残差', "Cook's D", 'DFITS', '状态'],
               [[*[row[key] for key in ('run_id', 'run_order', 'leverage', 'standardized_residual',
                                         'deleted_residual', 'studentized_residual', 'cooks_distance', 'dfits')],
                 row['note'] or '可用'] for row in result['diagnostics']])


def show_diagnostic_availability(result, show_table):
    show_table('诊断可用性', ['项目', '状态', '说明'], [
        ['系数估计', '可用', '基于当前响应快照的普通最小二乘。'],
        ['系数 SE / t / p / CI', '可用' if result['inference'] else '不可用',
         ('残差自由度 %d，纯误差自由度 %d。' % (result['df'], result['pure_error_df']))
         if result['inference'] else
         '残差自由度或正纯误差不足，不能估计误差均方。'],
        ['项平方和', '可用', '逐项按完整模型对照的平方和与自由度。'],
        ['项 F / p', '可用' if result['inference'] else '不可用',
         '使用模型残差均方；不要求纯误差。' if result['inference']
         else '缺少可用误差均方。'],
        ['纯误差', '可用' if result['pure_error_df'] > 0 else '不可用',
         ('同一设定独立重复 %d 个额外自由度。' % result['pure_error_df'])
         if result['pure_error_df'] > 0 else '没有相同设定的独立重复。'],
        ['失拟', '可用' if result['lack_of_fit'] else '不可用',
         ('失拟 F=%.6g，p=%.6g。' % (result['lack_of_fit']['f'],
                                      result['lack_of_fit']['p']))
         if result['lack_of_fit'] else
         '纯误差或失拟自由度不足，或纯误差为零。'],
        ['曲率', ('可用' if result['curvature']['f'] is not None else '仅差值')
         if result['curvature'] else '不可用',
         ('中心与因子点均值差 %.6g；%s。' % (
             result['curvature']['difference'],
             'F=%.6g，p=%.6g。' % (result['curvature']['f'],
                                   result['curvature']['p'])
             if result['curvature']['f'] is not None
             else '区组效应未调整或纯误差不可估计，只报告差值。'))
         if result['curvature'] else '缺少中心点或外圈点。'],
        ['残差图', '可用', '只辅助诊断，不证明独立、同方差或正态。'],
    ])


def point_prediction_table(result):
    from stat_table import StatTable

    headers = ('项目', '值')
    values = [[f'{factor.factor_id} {factor.name}',
               result['settings'][factor.factor_id]] for factor in result['design'].spec.factors]
    values.append(['预测响应', result['prediction']])
    intervals = result.get('intervals')
    if intervals is not None:
        fmt = lambda value: '—' if value is None else f'{value:.10g}'
        ci_label = '拟合均值 CI' if intervals['side'] != 'lower' else '拟合均值 CI 下限'
        if intervals['side'] == 'upper':
            ci_label = '拟合均值 CI 上限'
        pi_label = '单次观测 PI' if intervals['side'] != 'lower' else '单次观测 PI 下限'
        if intervals['side'] == 'upper':
            pi_label = '单次观测 PI 上限'
        ci = (f"[{fmt(intervals['ci_low'])}, {fmt(intervals['ci_high'])}]"
              if intervals['side'] == 'two_sided' else
              fmt(intervals['ci_low'] if intervals['side'] == 'lower'
                  else intervals['ci_high']))
        pi = (f"[{fmt(intervals['pi_low'])}, {fmt(intervals['pi_high'])}]"
              if intervals['side'] == 'two_sided' else
              fmt(intervals['pi_low'] if intervals['side'] == 'lower'
                  else intervals['pi_high']))
        values.extend([
            ['SE Fit', fmt(intervals['se_fit'])],
            [ci_label, ci], [pi_label, pi],
            ['区间状态', intervals['reason'] or
             f"可用；df={intervals['df']}，置信度={intervals['confidence']:.0%}；"
             + intervals['assumption']],
        ])
    values.append(['模型项', '、'.join(result['terms'])])
    values.append(['快照', result['snapshot_id']])
    values.append(['外推状态', result['extrapolation_note']])
    values.append(['说明', result['note']])
    return StatTable(title='点预测', headers=headers, values=values)


def plot_optimization_contour(figure, result, model, bounds, response, first_id, second_id):
    from matplotlib import font_manager

    ids = list(bounds)
    if first_id == second_id or first_id not in ids or second_id not in ids:
        raise ValueError('请选择两个不同的因子。')
    best = result['best']
    if (bounds[first_id][0] == bounds[first_id][1] or
            bounds[second_id][0] == bounds[second_id][1]):
        raise ValueError('等高线需要两个未固定的因子。')
    x = np.linspace(*bounds[first_id], 60)
    y = np.linspace(*bounds[second_id], 60)
    xx, yy = np.meshgrid(x, y)
    coefficients = result['models'][response]['coefficients']
    reference_block = result['block']
    block = 1 if model.blocks > 1 else None
    settings = {fid: float(best['coded'][fid]) for fid in ids}
    settings.update(result['categories'])
    rows = []
    for x_value, y_value in zip(xx.ravel(), yy.ravel()):
        point = dict(settings)
        point[first_id] = x_value
        point[second_id] = y_value
        rows.append(model.row(point, block))
    zz = (np.vstack(rows) @ coefficients).reshape(xx.shape)
    axis = figure.add_subplot(111)
    contour = axis.contourf(xx, yy, zz, levels=16, cmap='viridis')
    colorbar = figure.colorbar(contour, ax=axis)
    colorbar.set_label(response)
    axis.scatter([best['coded'][first_id]], [best['coded'][second_id]],
                 marker='*', s=130, color='red', edgecolor='white',
                 label='建议点')
    axis.set_xlabel(f'{first_id} 编码值')
    axis.set_ylabel(f'{second_id} 编码值')
    axis.legend()
    fixed = ', '.join(
        f'{fid}={float(best["coded"][fid]):.6g}' for fid in ids
        if fid not in (first_id, second_id)) or '无'
    categories = ', '.join(f'{factor}={level}' for factor, level in result['categories'].items())
    if categories:
        fixed = f'{fixed}，分类水平 {categories}'
    block_text = f'，参考区组 {reference_block}' if reference_block is not None else ''
    figure.suptitle(
        f'{response} 预测等高线，固定其余因子：{fixed}{block_text}，快照 {result["snapshot_id"]}')
    from chart_style import font_families
    font = font_manager.FontProperties(family=font_families('Microsoft YaHei'))
    figure._suptitle.set_fontproperties(font)
    axis.xaxis.label.set_fontproperties(font)
    axis.yaxis.label.set_fontproperties(font)
    for label in axis.get_xticklabels() + axis.get_yticklabels():
        label.set_fontproperties(font)
    for label in colorbar.ax.get_yticklabels():
        label.set_fontproperties(font)
    colorbar.ax.yaxis.label.set_fontproperties(font)
    legend = axis.get_legend()
    if legend is not None:
        for label in legend.get_texts():
            label.set_fontproperties(font)
