"""对应分析报告、明细及图形。"""

import numpy as np

from worksheet_core.table_export import escape_text
from stat_table import StatTable

def _frequency_headers(columns):
    headers = ['行标签']
    used = set(headers)
    for label in map(str, columns):
        candidate = label
        suffix = 2
        while candidate in used:
            candidate = f'{label} ({suffix})'
            suffix += 1
        headers.append(candidate)
        used.add(candidate)
    return headers



def render_correspondence(fig, result, mode):
    rank = len(result.eigenvalues)
    cols = list(map(str, result.frequencies.columns))
    rows = list(map(str, result.frequencies.index))
    if mode == 'mca':
        cols = [f'{variable}={level}' for variable, level in result.frequencies.columns]
    nplots = 1 if rank == 0 else (2 if mode == 'mca' else 4)
    axes = iter(fig.subplots(1 if nplots < 4 else 2, min(nplots, 2), squeeze=False).ravel())
    scree = next(axes)
    scree.plot(range(1, rank+1), result.eigenvalues, 'o-')
    scree.set(title='惯量碎石图' if rank else '惯量为零，无有效坐标轴',
              xlabel='维度', ylabel='惯量')
    if rank == 0:
        scree.axhline(0, color='gray')
    elif mode == 'mca':
        map_points(next(axes), '类别坐标图（类别主坐标）', result, [(cols, result.column_principal)])
    else:
        root = np.sqrt(np.sqrt(result.eigenvalues))
        map_points(next(axes), '行列对称双标图', result,
                        [(rows, result.row_standard * root), (cols, result.column_standard * root)])
        map_points(next(axes), '行主坐标图（列为标准坐标）', result,
                        [(rows, result.row_principal), (cols, result.column_standard)])
        map_points(next(axes), '列主坐标图（行为标准坐标）', result,
                        [(rows, result.row_standard), (cols, result.column_principal)])


def write_details(writer, result):
    writer.writerow(['类型', '来源行号', '变量', '水平', '质量', '维度',
                     '主坐标', '标准坐标', '贡献度', 'cos²'])
    for kind, labels, mass, principal, standard, contribution, cos2 in [
        ('个体', result.frequencies.index, result.row_mass, result.row_principal,
         result.row_standard, result.row_contribution, result.row_cos2),
        ('类别', result.frequencies.columns, result.column_mass, result.column_principal,
         result.column_standard, result.column_contribution, result.column_cos2),
    ]:
        for i, label in enumerate(labels):
            identity = (label, '', '') if kind == '个体' else ('', *map(escape_text, label))
            for axis, values in enumerate(zip(principal[i], standard[i], contribution[i], cos2[i]), 1):
                writer.writerow([kind, *identity, mass[i], axis, *values])

def map_points(ax, title, result, series):
    for (labels, values), marker in zip(series, ['o', '^']):
        x = values[:, 0]
        y = values[:, 1] if values.shape[1] > 1 else np.zeros(len(values))
        points = ax.scatter(x, y, marker=marker)
        color = points.get_facecolors()[0]
        for name, a, b in zip(labels, x, y):
            ax.annotate(name, (a, b), color=color)
    ax.axvline(0, color='gray', alpha=.4)
    if len(result.eigenvalues) > 1:
        ax.axhline(0, color='gray', alpha=.4)
        ax.set_ylabel(f'维度 2 ({result.explained[1]:.1%})')
        ax.set_aspect('equal', adjustable='datalim')
    else:
        ax.set_yticks([])
    ax.set(title=title, xlabel=f'维度 1 ({result.explained[0]:.1%})')

def report_correspondence(result, parameters, mode, title):
    mca = mode == 'mca'
    freq = result.frequencies
    rows = list(map(str, freq.index))
    cols = ([f'{variable}={level}' for variable, level in freq.columns]
            if mca else list(map(str, freq.columns)))
    rank = len(result.eigenvalues)
    shown_dims = min(rank, 5) if mca else rank
    summary = {**parameters, '总惯量': result.inertia, '有效维度': rank}
    if mca:
        summary.update({
            '明细展示': (f'前 {shown_dims}/{rank} 维、前 {min(len(rows), 100)}/{len(rows)} 个体、'
                         f'前 {min(len(cols), 200)}/{len(cols)} 类别'),
            '省略范围': '超出上述范围的明细可在分析窗口导出；下表保留全部维度的惯量。',
        })
    if result.valid is not None:
        summary['有效观测数'] = int(result.valid.sum())
        summary['排除观测数'] = int((~result.valid).sum())
    else:
        summary['总频数'] = freq.to_numpy(dtype=float).sum()
        summary['零边际行'] = '、'.join(map(str, result.zero_rows)) or '无'
        summary['零边际列'] = '、'.join(map(str, result.zero_columns)) or '无'
    blocks = [StatTable(title=title, headers=['项目', '结果'], values=list(summary.items()))]
    if not mca:
        blocks.append(StatTable(title='有效频数列联表', headers=_frequency_headers(freq.columns),
                                values=[(label, *row) for label, row in zip(rows, freq.to_numpy())]))
    blocks.append(StatTable(title='维度惯量', headers=['维度', '奇异值', '特征值', '惯量比例'],
                            values=zip(range(1, rank+1), np.sqrt(result.eigenvalues),
                                       result.eigenvalues, result.explained)))
    dims = range(1, shown_dims+1)
    headers = ['标签', '质量', *[f'主坐标 {i}' for i in dims], *[f'贡献度 {i}' for i in dims],
               *[f'cos² {i}' for i in dims]]
    for name, labels, mass, coord, contrib, cos2 in [
        ('个体' if mca else '行', rows[:100] if mca else rows, result.row_mass,
         result.row_principal, result.row_contribution, result.row_cos2),
        ('类别' if mca else '列', cols[:200] if mca else cols, result.column_mass,
         result.column_principal, result.column_contribution, result.column_cos2),
    ]:
        blocks.append(StatTable(
            title=f'{name}坐标及表示质量', headers=headers,
            values=[(label, weight, *xy[:shown_dims], *ct[:shown_dims], *cs[:shown_dims])
                    for label, weight, xy, ct, cs in zip(labels, mass, coord, contrib, cos2)]))
    return blocks
