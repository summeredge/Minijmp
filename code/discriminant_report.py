"""判别模型评估、预测报告及图形。"""

import numpy as np
from stat_table import StatTable


def confusion_matrices(result):
    model, training = result.model, result.training
    assessments = [('回代', training)]
    if result.cross_validation is not None:
        assessments.append(('留一交叉验证', result.cross_validation))
    matrices = []
    for label, prediction in assessments:
        confusion = np.array([[(prediction.predicted[result.actual == a] == b).sum()
                               for b in model.classes] for a in model.classes])
        matrices.append((label, prediction, confusion))
    return matrices


def render_discriminant(fig, result, columns, matrices):
    model, training = result.model, result.training
    has_axes = model.directions is not None and model.directions.shape[1] > 0
    axes = iter(fig.subplots(2, 2).ravel())
    scatter = next(axes)
    for item in model.classes:
        mask = training.predicted == item
        scatter.scatter(*result.values[mask, :2].T, s=12, label=str(item))
    scatter.set(title='回代分类散点图', xlabel=columns[0], ylabel=columns[1])
    scatter.legend()
    if has_axes:
        ax = next(axes)
        coords = model.coordinates(result.values)
        for item in model.classes:
            points = coords[result.actual == item]
            ordinate = points[:, 1] if coords.shape[1] > 1 else np.zeros(len(points))
            ax.scatter(points[:, 0], ordinate, s=12, label=str(item))
        ax.set(title='线性判别得分', xlabel='判别轴 1')
        if coords.shape[1] > 1:
            ax.set_ylabel('判别轴 2')
        else:
            ax.set_yticks([])
        ax.legend()
    for label, _, confusion in matrices:
        ax = next(axes)
        ax.imshow(confusion, cmap='Blues')
        for (i, j), count in np.ndenumerate(confusion):
            ax.text(j, i, str(count), ha='center', va='center',
                    color='white' if count > confusion.max() / 2 else 'black')
        names = list(map(str, model.classes))
        ax.set(title=label + '混淆矩阵', xlabel='预测类别', ylabel='实际类别',
               xticks=range(len(names)), xticklabels=names, yticks=range(len(names)), yticklabels=names)
    for unused in axes:
        fig.delaxes(unused)


def report_discriminant(result, columns, parameters, matrices, emit):
    model = result.model
    classes = list(map(str, model.classes))
    rows = np.flatnonzero(result.training.valid) + 1
    summary = {**parameters, '有效观测数': len(rows), '排除观测数': len(result.training.valid) - len(rows)}
    emit(StatTable(title='判别分析', headers=['项目', '结果'], values=list(summary.items())))
    emit(StatTable(title='类别摘要', headers=['类别', '样本数', '先验', *columns],
                             values=[(c, n, p, *m) for c, n, p, m in zip(classes, model.counts, model.priors, model.means)]))
    emit(StatTable(title='判别函数中心化基准', headers=columns, values=[model.origin.tolist()]))
    coefficient_rows = []
    for c, (intercept, linear, quadratic) in zip(classes, model.coefficients()):
        coefficient_rows.append((c, '常数', intercept))
        coefficient_rows.extend((c, f'中心化 {name}', beta) for name, beta in zip(columns, linear))
        if quadratic is not None:
            for i in range(len(columns)):
                for j in range(i, len(columns)):
                    coefficient_rows.append((c, f'中心化 {columns[i]} × {columns[j]}',
                                             quadratic[i, j] * (1 if i == j else 2)))
    emit(StatTable(title='判别函数系数', headers=['类别', '项', '系数'], values=coefficient_rows))
    for label, prediction, confusion in matrices:
        emit(StatTable(title=label + '混淆矩阵', headers=['实际类别', *[f'预测：{c}' for c in classes]],
                                 values=[(c, *row) for c, row in zip(classes, confusion)]))
        emit(StatTable(title=label + '正确率', headers=['类别', '正确率'],
                                 values=[*zip(classes, confusion.diagonal()/model.counts),
                                         ('总体', confusion.trace()/len(rows))]))
        emit(StatTable(title=label + '分类结果', headers=['来源行号', '实际类别', '预测类别',
                                                                   *[f'后验概率：{c}' for c in classes]],
                                 values=[(i, str(a), str(b), *p) for i, a, b, p in
                                         zip(rows, result.actual, prediction.predicted, prediction.posterior)]))


def report_prediction(result, classes, emit):
    rows = [(i, None, *[None] * len(classes)) for i in range(1, len(result.valid)+1)]
    for i, name, posterior in zip(np.flatnonzero(result.valid), result.predicted, result.posterior):
        rows[i] = (int(i) + 1, str(name), *posterior)
    emit(StatTable(title='判别分析新观测预测', headers=['来源行号', '预测类别',
                           *[f'后验概率：{c}' for c in classes]], values=rows))
