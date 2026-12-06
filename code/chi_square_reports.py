"""列联表汇总输入和比例卡方报告，由 Tk、Web 与 MCP 共用。"""
from math import isfinite

from chi_sq import chi_square
from stat_table import StatTable
from utilities import format_stat, gen_table, is_void


def contingency_counts(columns, labels, emit):
    with_labels = labels is not None
    data, rKeys = [], []
    cKeys = list(columns.columns)
    for index, row in enumerate(columns.itertuples(index=False, name=None)):
        counts = []
        valid = True
        for col, value in zip(cKeys, row):
            try:
                count = float(value)
            except (TypeError, ValueError, OverflowError):
                valid = False
                counts.append(None)
                continue
            if count < 0:
                label = labels.iloc[index] if with_labels else None
                row_label = (f'（行标签“{label}”）'
                             if with_labels and not is_void(label) else '')
                raise ValueError(f'频数不能为负数：原表第{index + 1}行{row_label}、列“{col}”。')
            if not isfinite(count):
                valid = False
            counts.append(count)
        label = labels.iloc[index] if with_labels else None
        if valid and (not with_labels or not is_void(label)):
            data.append(counts)
            if with_labels:
                rKeys.append(label)
    if not with_labels:
        rKeys = [chr(65 + i) for i in range(len(data))]
    excluded = len(columns) - len(data)
    if data:
        emit('Received %d cols of data. Found %d rows valid.' %
                       (len(cKeys), len(data)))
    if excluded and data:
        fields = '频数或行标签' if with_labels else '频数'
        emit(f'汇总数据排除 {excluded} 行：{fields}缺失、非数值或非有限。')
    return data, rKeys, cKeys


def chi_square_fit(cnts, rKeys, res, emit):
    ratio = sum(cnts) * 1e9
    pseudo_data = [_ * ratio for _ in res]

    result = chi_square([cnts, pseudo_data], print_out=False,
                        print_port=emit,
                        print_table=False)
    emit("\n---- 卡方拟合优度检验 ----")
    emit('原假设 H0：各水平的总体概率等于指定的假设概率。')
    emit('备择假设 H1：至少一个水平的总体概率不同于假设概率。')
    emit('方法：沿用观测频数与大样本参考行构成的列联表近似，未作连续性校正。')
    rows = [['水平', '观测频数', '估计概率', '假设概率']]
    values = []
    for i in range(len(cnts)):
        values.append([rKeys[i], cnts[i], cnts[i] / sum(cnts), res[i]])
        rows.append([rKeys[i], cnts[i], format_stat(cnts[i] / sum(cnts)),
                     format_stat(res[i])])
    table = gen_table(rows)
    table.align = 'r'
    table.align[table.field_names[0]] = 'l'
    emit(StatTable(table, '各水平概率', table.field_names, values,
        display=[[str(cell) for cell in row] for row in table.rows],
        number_formats=['General', 'General', '0.000', '0.000']))
    emit('当前返回结果未提供各水平的期望频数；不另行推算。')
    emit('检验结果')
    values = [['Pearson', result['chi sq Pearson'], result['df'], result['p Pearson']],
              ['似然比', result['chi sq LR'], result['df'], result['p LR']]]
    table = gen_table([['方法', '卡方统计量', '自由度', 'p 值'],
                       ['Pearson', format_stat(result['chi sq Pearson']), result['df'], format_stat(result['p Pearson'])],
                       ['似然比', format_stat(result['chi sq LR']), result['df'], format_stat(result['p LR'])]])
    table.align = 'r'
    table.align[table.field_names[0]] = 'l'
    emit(StatTable(table, '检验结果', table.field_names, values,
        display=[[str(cell) for cell in row] for row in table.rows]))
    emit('适用条件：观测独立，期望频数应足够大；本报告未对小期望频数作自动判断。')
    emit('p 值是在 H0 及检验模型成立时，得到当前或更极端统计量的概率，不是 H0 成立的概率。')
    emit('p 值保留三位小数，0.000 为舍入显示，不代表概率严格为零；* 表示不可用。')
    return result
