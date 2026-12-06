"""Column operations shared by the desktop interfaces."""
from math import isnan

import pandas as pd

from df_combine import _extend, df_combine


def is_void(x):
    if len(str(x).replace(" ", "")) == 0:
        return True
    try:
        if isnan(x):
            return True
    except (TypeError, ValueError):
        pass
    return False


def verifyNewColName(newName, cols):
    cnt = 0
    res = newName
    while res in cols:
        cnt += 1
        res = f"{newName}_{cnt}"
    return res


def promote_first_row(frame):
    headers = []
    if frame.empty:
        raise ValueError('工作表没有可用的首行。')
    for position, label in enumerate(frame.columns):
        value = frame.iat[0, position]
        headers.append(verifyNewColName(label if is_void(value) or pd.isna(value) else value, headers))
    return frame.set_axis(headers, axis='columns')


def split_data_column(frame, data, group):
    groups = {}
    source = frame.iloc[:, data]
    for position, (value, key) in enumerate(zip(source, frame.iloc[:, group])):
        if not (is_void(value) or is_void(key) or pd.isna(value) or pd.isna(key)):
            groups.setdefault(key, []).append(position)
    updated = frame.copy(deep=False)
    for key, positions in groups.items():
        label = verifyNewColName(str(key), updated.columns)
        updated[label] = _extend(source.iloc[positions], len(frame)).set_axis(frame.index)
    return updated


def stack_data_columns(frame, columns):
    labels = list(frame.columns)
    if not columns:
        raise ValueError('请至少选择一列。')
    keys, values = [], []
    for column in columns:
        label = labels[column]
        for value in frame.iloc[:, column]:
            if not (is_void(label) or pd.isna(label) or is_void(value) or pd.isna(value)):
                keys.append(label)
                values.append(value)
    updated = frame.copy(deep=False)
    for base in ('Stk Keys', 'Stk Data'):
        updated[verifyNewColName(base, updated.columns)] = pd.Series(index=frame.index, dtype=object)
    pairs = pd.DataFrame({'key': keys, 'value': values}, dtype=object)
    return df_combine(updated, pairs, ins_x=len(labels))



def convert_column_names(frame, pattern='', replacement='', prefix='', case='keep'):
    if case not in ('keep', 'lower', 'upper'):
        raise ValueError('请选择列名大小写转换方式。')
    labels = []
    for original in frame.columns:
        label = original
        if prefix or pattern or case != 'keep':
            label = prefix + str(label)
            if pattern:
                label = label.replace(pattern, replacement)
            if case == 'lower':
                label = label.lower()
            elif case == 'upper':
                label = label.upper()
        labels.append(verifyNewColName(label, labels))
    return frame.set_axis(labels, axis='columns')


def sort_columns(frame, keys, ascending, selected=()):
    if not 1 <= len(keys) <= 3 or len(ascending) != len(keys) or len(set(keys)) != len(keys):
        raise ValueError('请选择一至三个不同的排序键，并分别指定顺序。')
    if selected and not set(keys).issubset(selected):
        raise ValueError('排序键必须属于所选列。')
    values = frame.iloc[:, list(keys)].set_axis(range(len(keys)), axis='columns').reset_index(drop=True)
    order = values.sort_values(list(values.columns), ascending=list(ascending), kind='stable').index
    if not selected:
        return frame.iloc[order]
    updated = frame.copy(deep=False)
    for column in selected:
        updated.isetitem(column, frame.iloc[order, column].array)
    return updated
