"""Column operations shared by the desktop interfaces."""
from math import isnan

import pandas as pd

from df_combine import _extend, df_combine, needs_exact_integers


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


def sort_columns(frame, keys, ascending, selected=(), *, return_order=False):
    if not keys or len(ascending) != len(keys) or len(set(keys)) != len(keys):
        raise ValueError('请选择不同的排序键，并分别指定顺序。')
    if selected and not set(keys).issubset(selected):
        raise ValueError('排序键必须属于所选列。')
    values = frame.iloc[:, list(keys)].set_axis(range(len(keys)), axis='columns').reset_index(drop=True)
    order = values.sort_values(list(values.columns), ascending=list(ascending), kind='stable').index
    if not selected:
        updated = frame.iloc[order]
        return (updated, order) if return_order else updated
    updated = frame.copy(deep=False)
    for column in selected:
        updated.isetitem(column, frame.iloc[order, column].array)
    return (updated, order) if return_order else updated


def _integer_value(value):
    """Truncate the original token toward zero without a float64 intermediate."""
    from decimal import Decimal, InvalidOperation

    if pd.isna(value):
        return pd.NA
    try:
        number = Decimal(value.strip()) if isinstance(value, str) else int(value)
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return pd.NA
    if isinstance(number, Decimal) and not number.is_finite():
        return pd.NA
    if not -(2**63) - 1 < number < 2**63:
        raise ValueError('整数超出 64 位有符号整数范围，未修改任何列。')
    return int(number)


def numeric_column(source, dtype, *, currency=True, remove_text=True, fill_empty=False):
    if dtype not in ('float', 'int'):
        raise ValueError('请选择整数或浮点数。')
    values = source.astype(object).fillna(0) if fill_empty else source
    if currency:
        values = values.replace(r'[\$\£\€,)]', '', regex=True).replace('[(]', '-', regex=True)
    if remove_text:
        # Strip units around a single numeric token, never its exponent or sign.
        token = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
        values = values.replace(r'^[^\d.+\-]*(' + token + r')[^\d.+\-]*$', r'\1', regex=True)
    if dtype == 'float':
        return pd.to_numeric(values, errors='coerce').astype(float)
    parsed = [_integer_value(value) for value in values]
    return pd.Series(parsed, index=source.index, name=source.name,
                     dtype='Int64' if any(v is pd.NA for v in parsed) else 'int64')


def categorical_columns(frame, column, mode='category', *, name='', prefix='', bins='', labels=''):
    import string

    source = frame.iloc[:, column]
    if mode == 'dummies':
        values = pd.get_dummies(source, prefix=prefix or None)
        updated = frame.copy(deep=False)
        for label, series in values.items():
            updated.insert(len(updated.columns), verifyNewColName(str(label), updated.columns), series)
        return updated
    if mode == 'codes':
        values = pd.Categorical(source).codes
    elif mode == 'bins':
        try:
            edges = [int(value.strip()) for value in bins.split(',')]
        except ValueError as error:
            raise ValueError('请输入正整数分箱数，或用逗号分隔的整数边界。') from error
        if len(edges) == 1:
            edges, = edges
            bin_labels = list(string.ascii_uppercase[:edges])
        else:
            bin_labels = [label.strip() for label in labels.split(',')]
        values = pd.cut(source, edges, labels=bin_labels)
        if not name or name == source.name:
            name = verifyNewColName(f'{source.name}_binned', frame.columns)
    elif mode == 'category':
        values = source.astype('category')
    else:
        raise ValueError('请选择分类变量的输出方式。')
    updated = frame.copy(deep=False)
    target = name or source.name
    if target in updated.columns:
        updated[target] = values
    else:
        updated.insert(column + 1, target, values)
    return updated


STRING_OPERATIONS = ('split', 'strip', 'lstrip', 'lower', 'upper', 'title', 'swapcase', 'len', 'slice', 'replace', 'concat')
DATE_COMPONENTS = ('day', 'month', 'hour', 'minute', 'second', 'year', 'dayofyear', 'weekofyear', 'quarter')


def text_columns(frame, columns, mode, *, separator=',', start=0, end=1,
                 pattern='', replacement='', inplace=True):
    if mode not in STRING_OPERATIONS or len(columns) != (2 if mode == 'concat' else 1):
        raise ValueError('请选择字符串操作所需的列。')
    first = columns[0]
    source = frame.iloc[:, first]
    updated = frame.copy(deep=False)
    if mode == 'split':
        if not separator:
            raise ValueError('请输入拆分分隔符。')
        pieces = source.str.split(separator).apply(pd.Series)
        for index, values in pieces.items():
            name = verifyNewColName(f'{source.name}_{index}', updated.columns)
            updated.insert(len(updated.columns), name, values)
        return updated
    if mode == 'lstrip':
        values = source.str.lstrip(pattern)
    elif mode == 'slice':
        values = source.str.slice(start, end)
    elif mode == 'replace':
        values = source.replace(pattern, replacement, regex=True)
    elif mode == 'concat':
        values = source.str.cat(frame.iloc[:, columns[1]].astype(str), sep=separator)
    else:
        values = getattr(source.str, mode)()
    if inplace:
        updated.isetitem(first, values)
    else:
        name = verifyNewColName(f'{source.name}_{mode}', updated.columns)
        updated.insert(first + 1, name, values)
    return updated


def datetime_values(source, *, date_format='infer', component=None, force=False):
    if component is None:
        return pd.to_datetime(source, format=None if date_format in ('', 'infer') else date_format,
                              errors='coerce' if force else 'raise')
    if component not in DATE_COMPONENTS or not pd.api.types.is_datetime64_any_dtype(source.dtype):
        raise ValueError('请选择日期时间列及有效的日期部件。')
    return source.dt.isocalendar().week if component == 'weekofyear' else getattr(source.dt, component)


def datetime_columns(frame, columns, mode, *, date_format='infer', component='day',
                     force=False, output_name='', inplace=False):
    if mode == 'parts':
        if len(columns) < 3 or inplace:
            raise ValueError('组装日期需选择至少三列年、月、日部件，并写入结果列。')
        source = frame.iloc[:, list(columns)]
        default_name = '-'.join(str(name) for name in source.columns)
    elif mode in ('parse', 'extract') and len(columns) == 1:
        source = frame.iloc[:, columns[0]]
        default_name = component if mode == 'extract' else f'{source.name}_日期'
    else:
        raise ValueError('请选择所需的日期数据列。')
    values = datetime_values(source, date_format=date_format,
                             component=component if mode == 'extract' else None, force=force)
    updated = frame.copy(deep=False)
    if inplace:
        updated.isetitem(columns[0], values)
    else:
        target = output_name or verifyNewColName(default_name, updated.columns)
        if target in updated.columns:
            raise ValueError('结果列已存在，请输入不同的列名。')
        updated.insert(columns[-1] + 1, target, values)
    return updated


def _interpolate_exact_integers(source):
    """Fill integer gaps without casting the original anchors to floats."""
    result = source.copy()
    start = None
    for end, value in enumerate(source):
        if pd.isna(value):
            continue
        if start is not None and end > start + 1:
            left, width = int(source.iloc[start]), end - start
            step, remainder = divmod(int(value) - left, width)
            if remainder:
                raise ValueError(f'列“{source.name}”含大整数，无法无损插值为小数。')
            result.iloc[start + 1:end] = [left + i * step for i in range(1, width)]
        start = end
    if start is not None:
        result.iloc[start + 1:] = source.iloc[start]
    return result


def clean_worksheet(frame, *, method='', symbol='', limit=10, drop_columns=False,
                    drop_rows=False, how='all', subset=None, drop_duplicate_rows=False,
                    drop_duplicate_columns=False, decimals=0, formula_targets=()):
    if method not in ('', 'fill scalar', 'interpolate', 'ffill', 'bfill') or how not in ('all', 'any'):
        raise ValueError('请选择有效的清洗方式。')
    if method in ('ffill', 'bfill') and limit < 1:
        raise ValueError('最大连续填补数须为正整数。')
    updated = frame
    if drop_columns:
        updated = updated.dropna(axis=1, how=how)
    if drop_rows:
        if subset and any(label not in updated.columns for label in subset):
            raise ValueError('用于删除缺失行的列已被删除。')
        updated = updated.dropna(axis=0, how=how, subset=subset)
    if method:
        if formula_targets:
            editable = [column for column in updated.columns if column not in formula_targets]
            values = updated.loc[:, editable]
        else:
            values = updated
        if method == 'fill scalar':
            filled = values.fillna(symbol)
        elif method == 'interpolate':
            filled = values.copy(deep=False)
            numeric = filled.select_dtypes(include='number').columns
            for label in numeric:
                source = values[label]
                filled[label] = (_interpolate_exact_integers(source)
                                 if needs_exact_integers(source) else source.interpolate())
        else:
            filled = getattr(values, method)(limit=limit)
        if formula_targets:
            updated = updated.copy(deep=False)
            updated[editable] = filled
        else:
            updated = filled
    if drop_duplicate_rows:
        updated = updated.drop_duplicates()
    if drop_duplicate_columns:
        updated = updated.loc[:, ~updated.columns.duplicated()]
    if decimals:
        precision = {column: decimals for column in updated.columns if column not in formula_targets}
        updated = updated.round(precision)
    return updated
