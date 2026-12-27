"""因子分析报告与 Matplotlib 图形。"""

import numpy as np

from stat_table import StatTable


def render_factor(figure, result, columns, names):
    scree, loading, heatmap, scores = figure.subplots(2, 2).ravel()
    scree.plot(range(1, len(columns)+1), result.eigenvalues, marker='o')
    scree.set(title='相关矩阵碎石图', xlabel='序号', ylabel='特征值')
    two = len(names) > 1
    loading_y = result.rotated[:, 1] if two else np.zeros(len(columns))
    loading.scatter(result.rotated[:, 0], loading_y)
    for x, y, name in zip(result.rotated[:, 0], loading_y, columns):
        loading.annotate(name, (x, y))
    loading.set(title='因子载荷图', xlabel=names[0], xlim=(-1.1, 1.1),
                ylabel=names[1] if two else '', ylim=(-1.1, 1.1))
    if not two:
        loading.set_yticks([])
    image = heatmap.imshow(result.rotated, aspect='auto', cmap='RdBu_r', vmin=-1, vmax=1)
    heatmap.set(title='载荷热力图', xticks=range(len(names)), xticklabels=names,
                yticks=range(len(columns)), yticklabels=columns)
    figure.colorbar(image, ax=heatmap)
    if two:
        scores.scatter(result.scores[:, 0], result.scores[:, 1], s=10)
        scores.set(title='因子得分散点图', xlabel=names[0], ylabel=names[1])
    else:
        scores.hist(result.scores[:, 0])
        scores.set(title='因子得分分布', xlabel=names[0], ylabel='频数')


def report_factor(result, columns, names, parameters, emit, rows=None):
    if rows is None:
        rows = np.flatnonzero(result.valid) + 1
    p = len(columns)
    summary = {'有效观测数': len(rows), '排除观测数': len(result.valid)-len(rows),
               **parameters, '模型状态': '已收敛', '总体 KMO': result.kmo,
               'Bartlett 卡方': result.bartlett_statistic, 'Bartlett 自由度': result.bartlett_df,
               'Bartlett p 值': result.bartlett_p, '得分方法': '回归法（样本相关矩阵）'}
    for title, headers, values in [
        ('因子分析', ['项目', '结果'], list(summary.items())),
        ('相关矩阵', ['变量', *columns], [[c, *row] for c, row in zip(columns, result.correlation)]),
        ('相关矩阵特征值', ['序号', '特征值'], list(enumerate(result.eigenvalues, 1))),
        ('初始因子载荷', ['变量', *names], [[c, *row] for c, row in zip(columns, result.loadings)]),
        ('最终因子载荷', ['变量', *names], [[c, *row] for c, row in zip(columns, result.rotated)]),
        ('共同度与特殊方差', ['变量', '共同度', '特殊方差', 'KMO'],
         list(zip(columns, result.communalities, result.uniqueness, result.variable_kmo))),
        ('因子解释方差', ['因子', '旋转前', '最终', '最终占总方差比例'],
         list(zip(names, (result.loadings**2).sum(0), (result.rotated**2).sum(0),
                  (result.rotated**2).sum(0)/p))),
        ('得分系数', ['变量', *names], [[c, *row] for c, row in zip(columns, result.score_coefficients)]),
    ]:
        emit(StatTable(title=title, headers=headers, values=values))
    emit(StatTable(title='因子得分', headers=['来源行号', *names],
                   values=[[i, *score] for i, score in zip(rows, result.scores)],
                   result_role='factor_scores'))
