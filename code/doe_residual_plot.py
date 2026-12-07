"""两水平因子试验的共享残差图。"""
import numpy as np


def plot_residuals(axes, result):
    from scipy import stats

    residuals = np.asarray(result['residuals'], dtype=float)
    fitted = np.asarray(result['fitted'], dtype=float)
    axes[0].scatter(fitted, residuals)
    axes[0].axhline(0, color='black')
    axes[0].set_title('残差与拟合值')
    axes[0].set_xlabel('拟合值')
    axes[0].set_ylabel('残差')

    if len(residuals) > 1:
        (quantiles, ordered), _ = stats.probplot(residuals, dist='norm')
        axes[1].scatter(quantiles, ordered)
        axes[1].set_xlabel('正态理论分位数')
        axes[1].set_ylabel('残差')
    axes[1].set_title('残差正态概率图')

    runs = result.get('observed_runs', result['design'].runs)
    run_order = np.asarray([run.run_order for run in runs])
    order = np.argsort(run_order, kind='stable')
    axes[2].scatter(run_order[order], residuals[order])
    axes[2].axhline(0, color='black')
    axes[2].set_title('残差与实际运行顺序')
    axes[2].set_xlabel('运行序')
    axes[2].set_ylabel('残差')


def plot_general_factorial(figure, result, first_id, second_id):
    from matplotlib.font_manager import FontProperties

    from chart_style import font_families

    factor_by_id = {factor.factor_id: factor for factor in result['design'].spec.factors}
    if first_id not in factor_by_id:
        raise ValueError('请选择主效应因子。')
    if second_id and (second_id not in factor_by_id or second_id == first_id):
        raise ValueError('交互图需要选择两个不同的因子。')
    font = FontProperties(family=font_families('Microsoft YaHei'))
    axes = figure.subplots(2, 3)
    first = factor_by_id[first_id]
    first_means = [next(item['mean'] for item in result['marginal_means']
                        if item['factor_id'] == first_id and
                        item['level'] == level)
                   for level in first.levels]
    positions = list(range(len(first.levels)))
    axes[0, 0].plot(positions, first_means, marker='o')
    axes[0, 0].set_xticks(positions, [str(level) for level in first.levels])
    axes[0, 0].set_title(f'{first.name} 主效应图')
    axes[0, 0].set_xlabel('分类水平')
    axes[0, 0].set_ylabel('响应边际均值')

    if second_id:
        second = factor_by_id[second_id]
        cell_means = result['cell_means']
        for second_level in second.levels:
            means = []
            for first_level in first.levels:
                selected = [item['mean'] for item in cell_means
                            if item['levels'][first_id] == first_level
                            and item['levels'][second_id] == second_level]
                means.append(float(np.mean(selected)))
            axes[0, 1].plot(positions, means, marker='o',
                            label=f'{second.name}={second_level}')
        axes[0, 1].set_xticks(positions, [str(level) for level in first.levels])
        axes[0, 1].set_title(f'{first.name} × {second.name} 交互作用图')
        axes[0, 1].set_xlabel(first.name)
        axes[0, 1].set_ylabel('响应均值')
        axes[0, 1].legend(prop=font)
    else:
        axes[0, 1].axis('off')

    effects = [row for row in result['anova']
               if row['term'] not in ('区组', '误差', '总计')]
    effects.sort(key=lambda row: row['ss'])
    axes[0, 2].barh([row['term'] for row in effects], [row['ss'] for row in effects])
    axes[0, 2].set_title('模型项偏平方和')
    axes[0, 2].set_xlabel('偏平方和')
    plot_residuals(axes[1], result)
    figure.suptitle('一般全因子分类模型', fontproperties=font)
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
        for label in (*axis.get_xticklabels(), *axis.get_yticklabels()):
            label.set_fontproperties(font)
    figure.tight_layout()


def plot_screening_effects(axis, result, mode, *, dsd=False):
    from scipy import stats
    inf = result['inference']
    lenth = result.get('lenth')
    if dsd and inf is None:
        axis.text(.5, .5, '标准化效应不可用', ha='center')
        return
    values = [(name, float(inf['t'][i]) if inf else float(effect))
              for i, (name, effect) in enumerate(zip(result['names'], result['effects']))
              if (dsd and i in result['effect_indices'] and inf is not None and np.isfinite(inf['t'][i])) or
                 (not dsd and effect is not None)]
    if not values:
        axis.text(.5, .5, '没有可绘制的效应', ha='center')
        return
    margin = (float(stats.t.ppf(.975, result['df'])) if inf else
              lenth['margin'] if lenth else None)
    scale = '标准化效应' if inf else '效应'
    if mode == 'Pareto':
        values.sort(key=lambda item: abs(item[1]))
        axis.barh([item[0] for item in values], [abs(item[1]) for item in values])
        if len(values) > 20:
            axis.tick_params(axis='y', labelsize=max(4, 220 / len(values)))
        if margin is not None:
            axis.axvline(margin, color='red', linestyle='--')
        axis.set_title(f'{scale} Pareto 图')
    elif mode in ('正态', '半正态'):
        data = sorted(abs(value) if mode == '半正态' else value for _, value in values)
        probabilities = (np.arange(len(data)) + .5) / len(data)
        scores = stats.norm.ppf((1 + probabilities) / 2 if mode == '半正态' else probabilities)
        axis.scatter(data, scores)
        reference_scale = 1 if inf else lenth['pse'] if lenth else None
        if reference_scale:
            limits = [min(data), max(data)]
            axis.plot(limits, np.asarray(limits) / reference_scale, color='black', linewidth=1)
        if margin is not None:
            axis.axvline(margin, color='red', linestyle='--')
            if mode == '正态':
                axis.axvline(-margin, color='red', linestyle='--')
        axis.set_title(f'{scale}{mode}图')
        axis.set_ylabel('正态分位数')
    else:
        raise ValueError('请选择有效的效应图类型。')


def plot_factorial(figure, r, first_id, second_id, effect_mode):
    from matplotlib.font_manager import FontProperties

    from chart_style import font_families

    factors = r['design'].spec.factors
    family = r['design'].spec.design_type
    pb = family == 'plackett_burman'
    fractional = family == 'two_level_fractional'
    ids = [factor.factor_id for factor in factors]
    first_index, second_index = ids.index(first_id), ids.index(second_id)
    font = FontProperties(family=font_families('Microsoft YaHei'))
    axes = figure.subplots(2, 3)
    factorial = np.array([run.point_type == 'factorial' and
                          run.responses[r['response']] is not None
                          for run in r['design'].runs])
    coded = r['coded'][factorial]
    y = np.array([run.responses[r['response']] for run in r['design'].runs],
                 dtype=float)[factorial]
    for i, factor in enumerate(factors):
        if pb and len(factors) > 10 and i not in (first_index, second_index):
            continue
        means = [y[coded[:, i] == v].mean() for v in (-1, 1)]
        label = (factor.factor_id + f' ({factor.levels[0]} / {factor.levels[1]})'
                 if factor.factor_type == 'categorical' else factor.factor_id)
        axes[0, 0].plot([-1, 1], means, marker='o', label=label)
    axes[0, 0].set_title(
        '主效应条件均值（按别名组解释）' if fractional else
        '所选因子的主效应图' if pb and len(factors) > 10 else '主效应图')
    axes[0, 0].legend(prop=font)
    for v in (-1, 1):
        means = [y[(coded[:, first_index] == x) &
                   (coded[:, second_index] == v)].mean() for x in (-1, 1)]
        axes[0, 1].plot([-1, 1], means, marker='o',
                        label=f'{second_id}={v}')
    axes[0, 1].set_title(
        f'{first_id} × {second_id} 交互图（描述性；可能混杂）'
        if fractional or pb else f'{first_id} × {second_id} 交互图')
    axes[0, 1].legend(prop=font)
    if pb:
        plot_screening_effects(axes[1, 0], r, effect_mode)
        effects = None
    elif fractional:
        effect_by_name = dict(zip(r['names'], r['effects']))
        effects = [(group['label'], abs(effect_by_name[group['representative']]))
                   for group in r['alias_groups']
                   if group['representative'] in effect_by_name and
                   effect_by_name[group['representative']] is not None]
    else:
        effects = [(name, abs(effect))
                   for name, effect in zip(r['names'], r['effects'])
                   if effect is not None]
    if effects is not None:
        effects.sort(key=lambda item: item[1])
        axes[1, 0].barh([x[0] for x in effects], [x[1] for x in effects])
        axes[1, 0].set_title('可估计别名组效应绝对值 Pareto 图'
                             if fractional else '效应绝对值 Pareto 图')
    plot_residuals(
        [axes[1, 1], axes[1, 2], axes[0, 2]], r)
    figure.suptitle(f"响应 {r['response']}：上次分析快照，数据修改后请重新分析",
                        fontproperties=font)
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
        for label in axis.texts:
            label.set_fontproperties(font)
    figure.tight_layout()


def plot_alias_heatmap(alias):
    rows, columns, values = alias['rows'], alias['columns'], alias['values']
    if not rows or not columns:
        return None
    matrix = np.asarray([
        [np.nan if value is None else float(value) for value in row]
        for row in values], dtype=float)
    finite = np.isfinite(matrix)
    visible = np.any((np.abs(matrix) > 1e-12) | ~finite, axis=0)
    indices = np.flatnonzero(visible)
    if not len(indices):
        return
    limited = len(indices) > 64
    if limited:
        score = np.nanmax(np.where(finite, np.abs(matrix), 0.0), axis=0)
        indices = np.sort(indices[np.argsort(score[indices])[-64:]])
    shown = matrix[:, indices]
    from matplotlib.figure import Figure
    from chart_style import style_axes

    figure = Figure(figsize=(max(8, min(18, 4 + .22 * len(indices))),
                             max(4, min(12, 2 + .18 * len(rows)))))
    axes = figure.add_subplot(111)
    image = np.ma.masked_invalid(shown)
    bound = max(float(np.nanmax(np.abs(shown))) if np.isfinite(shown).any() else 0, 1e-12)
    from matplotlib import colormaps
    cmap = colormaps['coolwarm'].with_extremes(bad='#d9d9d9')
    heatmap = axes.imshow(image, aspect='auto', cmap=cmap, vmin=-bound, vmax=bound)
    axes.set_xticks(range(len(indices)), [columns[index] for index in indices],
                    rotation=90, fontsize=7)
    axes.set_yticks(range(len(rows)), rows, fontsize=8)
    axes.set_title('灰色表示混杂系数不可唯一估计' +
                   ('；显示绝对值最大的 64 项' if limited else ''))
    colorbar = figure.colorbar(heatmap, ax=axes, label='混杂系数')
    style_axes(axes)
    style_axes(colorbar.ax)
    figure.tight_layout()
    return figure


def plot_dsd(figure, result, factor_ids, mode):
    from matplotlib.font_manager import FontProperties
    from scipy import stats

    from chart_style import font_families

    font = FontProperties(family=font_families('Microsoft YaHei'))
    axes = figure.subplots(2, 2)
    y = np.array([run.responses[result['response']] for run in result['design'].runs], dtype=float)
    selected = set(factor_ids)
    if (len(result['design'].spec.factors) > 10 and
            (len(selected) != 2 or not selected <= {f.factor_id for f in result['design'].spec.factors})):
        raise ValueError('请选择两个不同的因子。')
    for i, factor in enumerate(result['design'].spec.factors):
        if len(result['design'].spec.factors) > 10 and factor.factor_id not in selected:
            continue
        levels = (-1, 1) if factor.factor_type == 'categorical' else (-1, 0, 1)
        means = [y[result['coded'][:, i] == level].mean() for level in levels]
        label = factor.name + (f' ({factor.levels[0]} / {factor.levels[1]})'
                               if factor.factor_type == 'categorical' else '')
        axes[0, 0].plot(levels, means, marker='o', label=label)
    axes[0, 0].set_title('所选因子的主效应条件均值' if len(result['design'].spec.factors) > 10 else '主效应条件均值')
    axes[0, 0].legend(prop=font)
    plot_screening_effects(axes[0, 1], result, mode, dsd=True)
    if result['inference'] is None:
        for axis in axes[1]:
            axis.text(.5, .5, '残差诊断不可用', ha='center')
    else:
        axes[1, 0].scatter(result['fitted'], result['residuals'])
        axes[1, 0].axhline(0, color='black')
        axes[1, 0].set_title('残差与拟合值')
        (quantiles, ordered), _ = stats.probplot(result['residuals'], dist='norm')
        axes[1, 1].scatter(quantiles, ordered)
        axes[1, 1].set_title('残差正态概率图')
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
        for text in axis.texts:
            text.set_fontproperties(font)
    figure.tight_layout()


def plot_split_plot(figure, result, first, second):
    from matplotlib import font_manager
    from doe_core import _two_level_code

    design = result['design']
    factors = design.spec.factors
    factor_by_id = {factor.factor_id: factor for factor in factors}
    x_factor = factor_by_id.get(first)
    y_factor = factor_by_id.get(second)
    if x_factor is None or y_factor is None or x_factor == y_factor:
        raise ValueError('请选择两个不同因子查看交互作用。')
    runs = design.runs
    y = np.asarray([run.responses[result['response']] for run in runs], dtype=float)
    coded_x = np.asarray([_two_level_code(x_factor, run.settings[x_factor.factor_id])
                          for run in runs])
    coded_y = np.asarray([_two_level_code(y_factor, run.settings[y_factor.factor_id])
                          for run in runs])
    from chart_style import font_families
    font = font_manager.FontProperties(family=font_families('Microsoft YaHei'))
    axes = figure.subplots(2, 3)
    by_plot = {}
    for index, run in enumerate(runs):
        by_plot.setdefault(run.whole_plot_id, index)
    plot_indices = list(by_plot.values())
    axes[0, 0].scatter(
        np.arange(len(plot_indices)),
        result['whole_plot_residual_contribution'][plot_indices])
    axes[0, 0].axhline(0, color='black')
    axes[0, 0].set_title('整区误差贡献')
    axes[0, 0].set_xlabel('整区')
    axes[0, 0].set_ylabel('残差贡献')
    axes[0, 1].scatter(result['fitted'], result['subplot_residual_contribution'])
    axes[0, 1].axhline(0, color='black')
    axes[0, 1].set_title('子区误差贡献')
    axes[0, 1].set_xlabel('固定效应拟合值')
    axes[0, 1].set_ylabel('残差贡献')
    x_positions = [-1, 1] if x_factor.levels else [x_factor.low, x_factor.high]
    y_labels = y_factor.levels or (y_factor.low, y_factor.high)
    for y_level, label in zip((-1, 1), y_labels):
        means = [float(y[(coded_x == x_level) & (coded_y == y_level)].mean())
                 for x_level in (-1, 1)]
        axes[1, 0].plot(x_positions, means, marker='o',
                        label=f'{y_factor.name}={label}')
    if x_factor.levels:
        axes[1, 0].set_xticks(x_positions, [str(level) for level in x_factor.levels])
        for label in axes[1, 0].get_xticklabels():
            label.set_fontproperties(font)
    axes[1, 0].set_title(f'{x_factor.name} × {y_factor.name} 交互作用')
    axes[1, 0].set_xlabel(x_factor.name)
    axes[1, 0].set_ylabel('平均响应')
    axes[1, 0].legend(prop=font)
    plot_residuals(
        [axes[1, 1], axes[1, 2], axes[0, 2]], result)
    figure.suptitle(f"响应 {result['response']}：整区/子区描述图",
                        fontproperties=font)
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
    figure.tight_layout()


def show_split_plot_tables(result, show_table):
    labels = {'block': '区组', 'whole_plot_error': '整区误差',
              'subplot_error': '子区误差', 'total': '总计'}
    show_table('裂区方差分析',
                    ['来源', '系数', '效应', '平方和', '自由度', '均方',
                     'F', 'p', '误差层', '误差df', '状态'], [
        [labels.get(row['term'], row['term']), row['coefficient'],
         row['effect'], row['ss'], row['df'], row['ms'], row['f'], row['p'],
         labels.get(row['error_stratum'], row['error_stratum']),
         row.get('error_df'),
         '可用' if row.get('inference_available') else
         row.get('inference_reason') or '不检验']
        for row in result['anova']])
    design = result['design']
    show_table('拟合与残差', ['运行ID', '区组', '整区ID', '子区ID',
                                   '运行序', '响应', '固定效应拟合值',
                                   '整区误差贡献', '子区误差贡献', '整体残差'], [
        [run.run_id, run.block, run.whole_plot_id, run.subplot_id,
         run.run_order, run.responses[result['response']],
         result['fitted'][index],
         result['whole_plot_residual_contribution'][index],
         result['subplot_residual_contribution'][index],
         result['residuals'][index]]
        for index, run in enumerate(design.runs)])


def plot_custom_screening(figure, result):
    from matplotlib.font_manager import FontProperties

    from chart_style import font_families

    font = FontProperties(family=font_families('Microsoft YaHei'))
    axes = figure.subplots(2, 3)
    effects = [(name, abs(effect)) for name, effect in zip(result['names'], result['effects'])
               if effect is not None]
    axes[0, 0].barh([name for name, _ in effects], [effect for _, effect in effects])
    axes[0, 0].set_title('主效应绝对值 Pareto 图')
    axes[0, 0].set_xlabel('|效应|')
    axes[0, 1].axis('off')
    axes[0, 2].axis('off')
    properties = result['properties']
    labels = [('主效应正交', 'main_orthogonal'), ('主效应×二因子交互正交', 'main_two_factor_orthogonal'),
              ('含中心水平', 'has_zeros')]
    axes[0, 1].text(.02, .98, '\n'.join(f"{label}：{'是' if properties[key] else '否'}"
                                         for label, key in labels), va='top', fontproperties=font)
    plot_residuals(axes[1], result)
    figure.suptitle('自定义筛选设计（按实际矩阵）', fontproperties=font)
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
        for label in axis.get_yticklabels():
            label.set_fontproperties(font)
    figure.tight_layout()


def plot_factorial_cube(axis, result, axes, fixed, fitted, points):
    from chart_style import style_axes

    factors = {factor.factor_id: factor for factor in result['design'].spec.factors}
    labels = {key: factor.levels or (factor.low, factor.high)
              for key, factor in factors.items()}
    mode = '拟合均值' if fitted else '实测均值'
    positions = {}
    for corner, value in points:
        depth = 0 if len(corner) == 2 else (corner[2] + 1) * .22
        x, y = positions[corner] = (corner[0] + depth, corner[1] + depth)
        axis.plot(x, y, 'o', color='#3d75a0' if value is not None else '#969696')
        axis.annotate(f'{value:.6g}' if value is not None else '缺少观测',
                      (x, y), xytext=(5, 5), textcoords='offset points')
    for start in positions:
        for end in positions:
            if start < end and sum(a != b for a, b in zip(start, end)) == 1:
                axis.plot(*zip(positions[start], positions[end]), color='#b5bdc4', zorder=0)
    axis.set_xticks((-1, 1), labels[axes[0]])
    axis.set_yticks((-1, 1), labels[axes[1]])
    axis.set(xlabel=axes[0], ylabel=axes[1], aspect='equal')
    if len(axes) == 3:
        key = axes[2]
        axis.text(.02, .97, f'{key}：前面 {labels[key][0]}，后面 {labels[key][1]}',
                  transform=axis.transAxes, va='top')
    slice_text = '，'.join(f'{key}={labels[key][int(level == 1)]}'
                          for key, level in fixed.items())
    caption = f"{result['response']} · {mode}"
    if slice_text:
        caption += f'（{slice_text}）'
    axis.set_title(caption)
    axis.margins(.24)
    style_axes(axis)
