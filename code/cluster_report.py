"""聚类计算入口、报告与图形。"""

import numpy as np
from scipy.cluster.hierarchy import dendrogram

from chart_style import apply_text_fonts
from multivariate_cluster import complete_numeric, kmeans_cluster
from stat_table import StatTable


def render_hierarchical(figure, result, columns, cut, mode, title, rows=None):
    if rows is None:
        rows = np.flatnonzero(result.valid) + 1
    observations = mode == 'observations'
    labels = list(map(str, rows if observations else columns))
    ax = figure.add_subplot()
    dendrogram(result.tree, labels=labels, ax=ax,
               leaf_rotation=90, truncate_mode='lastp' if len(labels) > 60 else None,
               p=60, color_threshold=cut.get('height', 0))
    if 'height' in cut:
        ax.axhline(cut['height'], color='gray', linestyle='--')
    ax.set(title=title + '树状图', ylabel='合并距离',
           xlabel=('来源行号' if observations else '变量') +
           ('（括号为折叠组成员数）' if len(labels) > 60 else ''))
    apply_text_fonts(figure)
    figure.tight_layout()


def report_hierarchical(result, columns, parameters, mode, title, emit, rows=None):
    if rows is None:
        rows = np.flatnonzero(result.valid) + 1
    observations = mode == 'observations'
    labels = list(map(str, rows if observations else columns))
    summary = {'有效观测数': len(rows), '排除观测数': len(result.valid) - len(rows),
               '实际聚类数': len(result.sizes), **parameters}
    emit(StatTable(title=title, headers=['项目', '结果'], values=list(summary.items())))
    emit(StatTable(title='聚类成员数', headers=['聚类编号', '成员数'],
                             values=list(result.sizes.items())))
    emit(StatTable(title='聚类归属', headers=['来源行号' if observations else '变量', '聚类编号'],
                             values=list(zip(rows.tolist() if observations else labels, result.labels.tolist())),
                             result_role='cluster_assignments' if observations else None))
    if observations:
        emit(StatTable(title='聚类均值（原始量纲）', headers=['聚类编号', *map(str, columns)],
                                 values=list(result.means.itertuples(index=True, name=None))))
    else:
        emit(StatTable(title='Pearson 相关矩阵', headers=['变量', *labels],
                                 values=list(result.correlation.itertuples(index=True, name=None))))
    emit(StatTable(title='合并过程（叶节点按输入次序编号）',
                             headers=['新节点', '左节点', '右节点', '距离', '成员数'],
                             values=[(i + len(labels) + 1, int(a) + 1, int(b) + 1, d, int(n))
                                     for i, (a, b, d, n) in enumerate(result.tree)]))

def fit_kmeans(frame, cols, k, options, limit, silhouette):
    raw, _ = complete_numeric(frame, cols)
    if limit is not None:
        if not 2 <= limit <= 50:
            raise ValueError('K 评价上限必须介于 2 和 50 之间。')
        total_k = limit * (limit + 1) // 2 + (k if k > limit else 0)
        starts = options['starts']
        work = raw.size * total_k * starts * (options['max_iter'] + 1)
        if starts * limit > 500 or work > 3_000_000_000:
            raise ValueError('K 评价工作量过大，请减少 K 上限、初始化次数、迭代上限或数据规模。')
        if limit > len(np.unique(raw, axis=0)):
            raise ValueError('K 评价上限不能超过不同有效观测的数量。')
    result = kmeans_cluster(frame, cols, k, silhouette=silhouette, **options)
    elbow = []
    if limit is not None:
        elbow = [(i, (result if i == k else kmeans_cluster(
            frame, cols, i, **options)).total_sse) for i in range(1, limit + 1)]
    return result, raw, elbow


def render_kmeans(fig, result, raw, cols, x, y, elbow, parameters):
    rows = 2 if elbow or result.silhouette is not None else 1
    scatter = fig.add_subplot(rows, 2, 1)
    profile = fig.add_subplot(rows, 2, 2)
    names = list(map(str, cols))
    for i, center in enumerate(result.centers, start=1):
        points = raw[result.labels == i]
        scatter.scatter(points[:, x], points[:, y], s=10, label=str(i))
        profile.plot(names, center, marker='o', label=str(i))
    scatter.set(xlabel=names[x], ylabel=names[y], title='聚类散点图')
    profile.set(title='聚类中心', ylabel=parameters['计算空间'])
    profile.tick_params(axis='x', labelrotation=35)
    scatter.legend()
    profile.legend()
    if elbow:
        ax = fig.add_subplot(rows, 2, 3)
        ax.plot(*zip(*elbow), marker='o')
        ax.set(xlabel='K', ylabel='总簇内平方和', title='K 值评价')
    if result.silhouette is not None:
        ax = fig.add_subplot(rows, 2, 4 if elbow else 3)
        start = 0
        for i in range(1, len(result.sizes) + 1):
            score = np.sort(result.silhouette[result.labels == i])
            ax.fill_betweenx(np.arange(start, start + len(score) + 1),
                             np.r_[score, score[-1]], step='post', label=str(i))
            start += len(score)
        ax.axvline(result.silhouette.mean(), color='black', linestyle='--')
        ax.set(xlim=(-1, 1), xlabel='轮廓系数', title='轮廓图')
        ax.legend()
    apply_text_fonts(fig)
    fig.tight_layout()


def report_kmeans(result, cols, parameters, silhouette, emit, rows=None):
    n = len(result.labels)
    summary = {'有效观测数': n, '排除观测数': len(result.valid) - n, **parameters,
               '所选解迭代次数': result.iterations,
               '收敛状态': '已收敛' if result.converged else '达到迭代上限',
               '弃用初始化次数': result.rejected_starts, '总簇内平方和': result.total_sse}
    if result.silhouette is not None:
        summary['平均轮廓系数'] = float(result.silhouette.mean())
    elif silhouette:
        summary['轮廓系数'] = '要求 2 ≤ K < 有效观测数 ≤ 5000'
    groups = range(1, len(result.sizes) + 1)
    emit(StatTable(title='K-means 聚类', headers=['项目', '结果'], values=list(summary.items())))
    emit(StatTable(title='簇摘要', headers=['聚类编号', '样本数', '占比', '簇内平方和'],
                             values=list(zip(groups, result.sizes, result.sizes / n, result.sums_of_squares))))
    emit(StatTable(title='聚类中心（计算空间）', headers=['聚类编号', *map(str, cols)],
                             values=[(i, *center) for i, center in zip(groups, result.centers)]))
    emit(StatTable(title='聚类均值（原始量纲）', headers=['聚类编号', *map(str, cols)],
                             values=[(i, *center) for i, center in zip(groups, result.raw_centers)]))
    if rows is None:
        rows = np.flatnonzero(result.valid) + 1
    emit(StatTable(title='聚类归属', headers=['来源行号', '聚类编号', '中心距离'],
                             values=list(zip(rows, result.labels, result.distances)),
                             result_role='cluster_assignments'))
