#!/usr/bin/env python
"""
    Worksheet selection and grouping.
    Created Oct 2014
    Copyright (C) Damien Farrell

    This program is free software; you can redistribute it and/or
    modify it under the terms of the GNU General Public License
    as published by the Free Software Foundation; either version 3
    of the License, or (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program; if not, write to the Free Software
    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
"""

import operator
import re
from decimal import Decimal, InvalidOperation

import ast
import csv
import tokenize
import io

import numpy as np
import pandas as pd

from .import_limits import MAX_SHEETS


_SUBSET_COMPARE = {
    '=': operator.eq, '≠': operator.ne, '>': operator.gt,
    '≥': operator.ge, '<': operator.lt, '≤': operator.le,
}


def _subset_condition(series, op, first, last):
    present = series.notna()
    if op == '为空':
        return ~present
    if op == '非空':
        return present

    dtype = series.dtype
    if isinstance(dtype, pd.CategoricalDtype):
        dtype = dtype.categories.dtype
        series = series.astype(object)
    kind = pd.api.types.infer_dtype(series, skipna=True) if dtype == object else None

    def parse(value):
        if pd.api.types.is_datetime64_any_dtype(dtype):
            value = pd.Timestamp(value)
            if pd.isna(value):
                raise ValueError
        elif pd.api.types.is_timedelta64_dtype(dtype):
            value = pd.Timedelta(value)
            if pd.isna(value):
                raise ValueError
        elif pd.api.types.is_bool_dtype(dtype) or kind == 'boolean':
            if op not in ('=', '≠') or value.lower() not in ('true', 'false', '1', '0'):
                raise ValueError
            value = value.lower() in ('true', '1')
        elif pd.api.types.is_integer_dtype(dtype) or kind == 'integer':
            value = Decimal(value)
            if not value.is_finite():
                raise ValueError
        elif pd.api.types.is_float_dtype(dtype) or kind in ('floating', 'mixed-integer-float'):
            value = float(value)
            if not np.isfinite(value):
                raise ValueError
        elif kind == 'string' or isinstance(dtype, pd.StringDtype):
            if op == '区间':
                raise ValueError
        else:
            raise ValueError
        return value

    if pd.api.types.is_integer_dtype(dtype) or kind == 'integer':
        # Compare Python integers to Decimal without rounding large identifiers.
        series = series.astype(object)
    lower = parse(first)
    if op == '区间':
        upper = parse(last)
        if lower > upper:
            raise ValueError('区间下限不能大于上限。')
        matched = series.ge(lower) & series.le(upper)
    else:
        matched = _SUBSET_COMPARE[op](series, lower)
    return present & matched.fillna(False)


def subset_row_mask(frame, *, rows=None, conditions=(), match_all=True, exclude=False):
    """Match against the displayed frame using row and column positions."""
    if rows is not None:
        mask = np.zeros(len(frame), dtype=bool)
        for item in re.split('[,，]', rows):
            parts = re.fullmatch(r'\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?', item)
            if not parts:
                raise ValueError('请输入行号或行号范围，例如 1-10,15,20-30。')
            try:
                start = int(parts[1])
                end = int(parts[2] or parts[1])
            except ValueError:
                raise ValueError('行号过长。') from None
            if not 1 <= start <= end <= len(frame):
                raise ValueError(f'行号范围无效。请输入 1 至 {len(frame)} 之间的行号，且起点不大于终点。'
                                 if len(frame) else '当前工作表没有可选行。')
            mask[start - 1:end] = True
    else:
        if not conditions:
            raise ValueError('请至少添加一个条件。')
        mask = np.full(len(frame), match_all, dtype=bool)
        for position, op, first, last in conditions:
            if not 0 <= position < frame.shape[1] or op not in (*_SUBSET_COMPARE, '区间', '为空', '非空'):
                raise ValueError('请选择条件的列和比较方式。')
            series = frame.iloc[:, position]
            try:
                matched = _subset_condition(series, op, first, last).to_numpy(dtype=bool)
            except (ValueError, TypeError, OverflowError, InvalidOperation) as error:
                reason = '区间下限不能大于上限。' if str(error) == '区间下限不能大于上限。' else '比较方式或输入值与列类型不匹配。'
                raise ValueError(f'列“{series.name}”：{reason}') from None
            if match_all:
                mask &= matched
            else:
                mask |= matched
    return ~mask if exclude else mask


def split_worksheet_groups(frame, columns, existing_names, unique_name):
    """Return (category label, worksheet name, row positions) in first-seen order."""
    if not columns:
        raise ValueError('请至少选择一个分类列。')
    if not len(frame):
        raise ValueError('当前工作表没有可见数据行。')

    names = set(existing_names)
    result = []
    keys = [frame.iloc[:, column] for column in columns]
    positions = pd.Series(np.arange(len(frame)), index=frame.index)
    try:
        groups = positions.groupby(keys, sort=False, dropna=False, observed=True)
        count = groups.ngroups
        if not count:
            raise ValueError('所选分类列没有可生成的分组。')
        if len(names) + count > MAX_SHEETS:
            raise ValueError(f'当前可见 {len(frame)} 行，拆分将生成 {count} 张工作表，超过工程的 {MAX_SHEETS} 张工作表上限。')
        # Group iteration includes missing categorical keys that .indices can omit.
        for values, rows in groups:
            raw_name = '_'.join('缺失' if pd.api.types.is_scalar(value) and pd.isna(value)
                                else str(value) for value in values)
            name = unique_name(raw_name, names)
            names.add(name)
            result.append((raw_name, name, rows.to_numpy()))
    except TypeError as error:
        raise ValueError('所选分类列含有无法分组的值。') from error
    return result


def parse_clipboard(text, expected_shape=None):
    def parse(delimiter):
        return list(csv.reader(io.StringIO(text, newline=''), delimiter=delimiter))

    rows = parse('\t') if text else [['']]
    rows = [row or [''] for row in rows]
    # shortcut: a matching selection disambiguates legacy CSV from comma text in one TSV column.
    if '\t' not in text and ',' in text and expected_shape is not None:
        csv_rows = parse(',')
        shape = (len(csv_rows), len(csv_rows[0]) if csv_rows else 0)
        matches = shape[0] == expected_shape[0]
        if (matches and shape[1] == expected_shape[1]
                and shape != (len(rows), len(rows[0]) if rows else 0)):
            rows = csv_rows
    if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError('剪贴板内容不是规则的二维表格。')
    return [[np.nan if value == '' else value for value in row] for row in rows]


def query_expression_mask(df, s):
    """Evaluate only column comparisons, arithmetic and boolean expressions."""
    from pandas.core.computation.parsing import tokenize_string
    tree = ast.parse(tokenize.untokenize(tokenize_string(s)), mode='eval')
    allowed = (ast.Expression, ast.Name, ast.Load, ast.Constant,
               ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
               ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
               ast.Mod, ast.Pow, ast.BitAnd, ast.BitOr, ast.BitXor,
               ast.Invert, ast.UAdd, ast.USub, ast.Not, ast.And, ast.Or,
               ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
    if any(not isinstance(node, allowed) for node in ast.walk(tree)):
        raise ValueError('仅支持列比较、算术运算和布尔筛选。')
    mask = df.eval(s, engine='python')
    if not isinstance(mask, pd.Series) or not pd.api.types.is_bool_dtype(mask):
        raise ValueError('筛选表达式必须返回布尔列。')
    return mask.fillna(False)


def worksheet_query_mask(frame, expression, conditions):
    """Combine an expression and ordered UI conditions against the original frame."""
    mask = query_expression_mask(frame, expression) if expression.strip() else None
    for column, operation, value, upper, join in conditions:
        if not 0 <= column < frame.shape[1] or join not in ('AND', 'OR', 'NOT'):
            raise ValueError('筛选列或连接方式无效。')
        series = frame.iloc[:, column]
        if operation in (*_SUBSET_COMPARE, '区间', '为空', '非空'):
            matched = _subset_condition(series, operation, value, upper)
        else:
            text = series.astype('string')
            if operation in ('包含文本', '不含文本', '匹配正则', '不匹配正则'):
                matched = text.str.contains(value, regex=operation.endswith('正则'), na=False)
                if operation.startswith('不'):
                    matched = ~matched & series.notna()
            elif operation == '开头是':
                matched = text.str.startswith(value, na=False)
            elif operation == '结尾是':
                matched = text.str.endswith(value, na=False)
            elif operation == '长度大于':
                matched = text.str.len().gt(int(value))
            elif operation == '数字字符':
                matched = text.str.isnumeric()
            elif operation == '小写':
                matched = text.str.islower()
            elif operation == '大写':
                matched = text.str.isupper()
            else:
                raise ValueError('未知筛选运算。')
        matched = matched.fillna(False)
        if mask is None:
            mask = ~matched if join == 'NOT' else matched
        elif join == 'AND':
            mask = mask & matched
        elif join == 'OR':
            mask = mask | matched
        else:
            mask = mask ^ matched
    return mask
