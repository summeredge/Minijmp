"""Pandas operations shared by worksheet summaries and reshaping tools."""
import pandas as pd

from worksheet_columns import verifyNewColName


FUNCTIONS = ('mean', 'median', 'sum', 'size', 'count', 'std', 'first', 'last', 'min', 'max', 'var')
PIVOT_FUNCTIONS = ('mean', 'sum', 'count', 'max', 'min', 'std', 'first', 'last')


def value_counts(frame, columns):
    if not columns:
        raise ValueError('请选择取值计数列。')
    if len(columns) == 1:
        return frame[columns[0]].value_counts().to_frame()
    return frame.pivot_table(index=columns[0], columns=columns[1:], aggfunc='size',
                             fill_value=0, observed=False).T


def aggregate(frame, groups, values, functions, *, mapped=False, group_index=False):
    if not groups or not values or not functions or not set(functions).issubset(FUNCTIONS):
        raise ValueError('请选择分组列、汇总列和汇总函数。')
    if mapped and len(values) != len(functions):
        raise ValueError('逐列映射时，汇总列和函数的数量须相同。')
    if mapped:
        operations = dict(zip(values, functions))
    else:
        operations = dict.fromkeys(values, functions[0] if len(functions) == 1 else functions)
    return frame.groupby(groups, as_index=group_index, observed=False).agg(operations)


def cross_tab(frame, rows, columns, values=None, functions=(), margins=False):
    if not rows or not columns:
        raise ValueError('请选择交叉表的行分组列和列分组列。')
    if values is not None and (not functions or not set(functions).issubset(FUNCTIONS)):
        raise ValueError('请选择数值列的汇总函数。')
    row_data = [frame[row] for row in rows]
    column_data = [frame[column] for column in columns]
    if values is None:
        return pd.crosstab(row_data, column_data, margins=margins)
    tables = {function: pd.crosstab(row_data, column_data, values=frame[values],
                                    aggfunc=function, margins=margins) for function in functions}
    return pd.concat(tables, axis=1)


def pivot_table(frame, index, columns, values=None, function='mean'):
    if function not in PIVOT_FUNCTIONS:
        raise ValueError('请选择透视表汇总函数。')
    return pd.pivot_table(frame, index=index, columns=columns, values=values,
                          aggfunc=function, observed=False)


def unpivot(frame, identifier, values=None, variable='var'):
    if not variable.strip() or variable == 'value' or identifier == variable:
        raise ValueError('变量列名须非空，且与标识列和值列不同。')
    return pd.melt(frame, id_vars=identifier, value_vars=values, var_name=variable, value_name='value')


def flatten_result(result, *, show_index):
    result = result.copy(deep=False)
    labels = []
    if show_index:
        for level, name in enumerate(result.index.names):
            labels.append(verifyNewColName(str(name) if name is not None else f'索引 {level + 1}', labels))
    for label in result.columns:
        title = ' / '.join(str(part) for part in label if part != '') if isinstance(result.columns, pd.MultiIndex) else str(label)
        labels.append(verifyNewColName(title, labels))
    if show_index:
        depth = result.index.nlevels
        result.columns = labels[depth:]
        result.index.names = labels[:depth]
        return result.reset_index()
    result.columns = labels
    return result
