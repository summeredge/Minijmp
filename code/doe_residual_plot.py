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
