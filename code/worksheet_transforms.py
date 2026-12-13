"""Shared worksheet calculations for NumPy functions and pandas windows."""
import numpy as np
import pandas as pd

from df_combine import _nullable_dtype, needs_exact_integers
from worksheet_columns import verifyNewColName

TRANSFORMS = ('log', 'exp', 'log10', 'log2', 'round', 'floor', 'ceil', 'trunc',
              'subtract', 'divide', 'mod', 'negative', 'power', 'sin', 'cos',
              'tan', 'degrees', 'radians')
REDUCTIONS = ('mean', 'std', 'max', 'min', 'sum')
BINARY = ('subtract', 'divide', 'mod', 'remainder', 'convolve', 'power')
ROW_FUNCTIONS = (*REDUCTIONS, *TRANSFORMS, 'remainder', 'convolve', 'sign')
WINDOW_FUNCTIONS = ('mean', 'sum', 'median', 'min', 'max', 'std')
WINDOW_TYPES = ('', 'boxcar', 'triang', 'blackman', 'hamming', 'bartlett', 'parzen',
                'bohman', 'blackmanharris', 'nuttall', 'barthann')


def transform_cells(frame, function, constant=1, *, rows=None, columns=None):
    if function not in TRANSFORMS:
        raise ValueError('请选择支持的数值变换。')
    operation = getattr(np, function)
    if function in ('subtract', 'divide', 'mod', 'power', 'round'):
        argument = int(float(constant)) if function == 'round' else float(constant)
        op = lambda value: operation(value, argument)
    else:
        op = operation
    if rows is None:
        return frame.map(op)
    updated = frame.copy(deep=False)
    for column in columns:
        flat = frame.iloc[:, column].reset_index(drop=True)
        mapped = flat.iloc[rows].map(op)
        keep = np.ones(len(flat), dtype=bool)
        keep[rows] = False
        remaining = flat[keep]
        if mapped.dtype != flat.dtype and needs_exact_integers(remaining):
            remaining, mapped = remaining.astype(object), mapped.astype(object)
        values = pd.concat([remaining, mapped]).sort_index()
        updated.isetitem(column, values.set_axis(frame.index))
    return updated


def _write_result(updated, name, values, position, *, inplace):
    if name in updated.columns:
        if not inplace:
            raise ValueError(f'结果列“{name}”已存在，请更改列名或后缀。')
        updated[name] = values
    else:
        updated.insert(position, name, values)


def apply_row_function(frame, columns, function, *, name='', suffix='_x', inplace=False):
    if not len(columns) or function not in ROW_FUNCTIONS:
        raise ValueError('请选择参与计算的列和函数。')
    labels = frame.columns[list(columns)]
    operation = getattr(np, function)
    updated = frame.copy(deep=False)
    after = int(columns[-1]) + 1
    if function in BINARY:
        if len(columns) != 2:
            raise ValueError('该函数需要两列。')
        left, right = (frame.iloc[:, index] for index in columns)
        if function == 'convolve':
            values = left.combine(right, func=lambda a, b: np.convolve(a, b).item())
        else:
            values = left.combine(right, func=operation)
        target = labels[0] if inplace else name or f'{labels[0]} {function} {labels[1]}'
        _write_result(updated, target, values, after, inplace=inplace)
    elif function in REDUCTIONS:
        values = frame.iloc[:, list(columns)].apply(operation, axis=1)
        default = f' {len(labels)} cols' if len(labels) > 3 else f"({','.join(map(str, labels))[:20]})"
        _write_result(updated, labels[0] if inplace else name or function + default, values, after, inplace=inplace)
    elif len(columns) == 1:
        source = frame.iloc[:, columns[0]]
        target = labels[0] if inplace else name or f'{function}({str(labels[0])[:20]})'
        _write_result(updated, target, source.map(operation), after, inplace=inplace)
    else:
        for column in columns:
            source = frame.iloc[:, column]
            target = source.name if inplace else verifyNewColName(f'{source.name}{suffix}', updated.columns)
            _write_result(updated, target, source.map(operation), after, inplace=inplace)
            after += not inplace
    return updated


def apply_window(frame, column, operation, *, function='mean', window=2, window_type='',
                 suffix='_1', inplace=False, after=None):
    if operation not in ('rolling window', 'expanding', 'shift'):
        raise ValueError('请选择窗口操作。')
    if function not in WINDOW_FUNCTIONS or window_type not in WINDOW_TYPES:
        raise ValueError('请选择支持的窗口函数和类型。')
    source = frame.iloc[:, column]
    if operation == 'rolling window':
        if window < 1:
            raise ValueError('窗口大小必须为正整数。')
        values = getattr(source.rolling(window=window, win_type=window_type or None, center=True), function)()
    elif operation == 'expanding':
        values = source.expanding(2).apply(getattr(np, function))
    else:
        nullable = _nullable_dtype(source.dtype)
        values = (source.astype(nullable) if nullable else source).shift(periods=1)
    updated = frame.copy(deep=False)
    target = source.name if inplace else f'{source.name}{suffix}'
    _write_result(updated, target, values, (column if after is None else after) + 1, inplace=inplace)
    return updated
