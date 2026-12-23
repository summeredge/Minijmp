"""G17 与 G15 冻结函数对照，兼顾实际覆盖层及 pandas 3。"""
import ast
from decimal import Decimal
import inspect
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import textwrap
import subprocess
import sys
import warnings
from unittest.mock import Mock

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
import pytest

from df_combine import df_combine
from utilities import is_void, number_2Dlist, transpose_2D_list, verifyNewColName
from worksheet_columns import stack_data_columns
from worksheet_editing import paste_header_frame


BEFORE = json.loads((Path(__file__).parent / 'fixtures/g17_before.json').read_text(encoding='utf-8'))


def legacy(key):
    """只执行冻结函数；不导入历史应用或历史环境。"""
    namespace = dict(pd=pd, np=np, transpose_2D_list=transpose_2D_list, is_void=is_void)
    exec(BEFORE[key], namespace)
    return namespace[key.split(':')[-1]]


def assert_same_cells(actual, expected):
    """Compare values positionally; NA representations may differ."""
    assert actual.shape == expected.shape
    assert list(actual.columns) == list(expected.columns)
    assert actual.index.tolist() == expected.index.tolist()
    for row in range(actual.shape[0]):
        for col in range(actual.shape[1]):
            left, right = actual.iat[row, col], expected.iat[row, col]
            assert (pd.isna(left) and pd.isna(right)) or left == right, (row, col)


@pytest.mark.parametrize('offset', [(0, 0), (1, 1), (5, 8), (0, 4), (4, 0), (-1, -1)])
@pytest.mark.parametrize('kind', ['mixed', 'nullable', 'dates', 'empty', 'zero_columns', 'duplicates', 'large_int'])
def test_combine_preserves_g15_values_dtypes_axes_and_inputs(kind, offset):
    frames = {
        'mixed': pd.DataFrame({'a': [1, None, 3], 'b': ['x', '', None], 'c': [True, False, True]}),
        'nullable': pd.DataFrame({'a': pd.Series([1, pd.NA, 3], dtype='Int64'),
                                  'b': pd.Series(['x', pd.NA, ''], dtype='string')}),
        'dates': pd.DataFrame({'a': pd.to_datetime(['2026-01-01', None, '2026-01-03'], utc=True),
                               'b': pd.to_timedelta([1, None, 3], unit='D')}),
        'empty': pd.DataFrame(columns=['a', 'b']),
        'zero_columns': pd.DataFrame(index=[8, 4, 2]),
        'duplicates': pd.DataFrame([[1, 'a'], [2, 'b']], columns=['x', 'x']),
        'large_int': pd.DataFrame({'a': [2**63 + 1, 2**63 + 3], 'b': [1.5, 2.5]}),
    }
    first = frames[kind]
    first.index = pd.Index(range(100, 100 + len(first)), name='source')
    second = pd.DataFrame([[None, 'new'], [2**63 + 5, np.nan]], columns=['other', 'other'])
    original = first.copy(deep=True), second.copy(deep=True)
    x, y = offset
    result = df_combine(first, second, x, y)
    expected = legacy('df_combine.py:df_combine')(first, second, x, y)
    assert result.shape == expected.shape
    assert list(result.columns) == list(expected.columns)
    assert result.index.tolist() == list(range(len(expected)))
    rows = range(y, y + len(second)) if y >= 0 else range(len(first))
    cols = range(x, x + len(second.columns)) if x >= 0 else range(first.shape[1])
    covered = {(row, col) for row in rows for col in cols}
    for row in range(len(first)):
        for col in range(first.shape[1]):
            left, right = result.iat[row, col], first.iat[row, col]
            if (row, col) in covered:
                continue
            assert (pd.isna(left) and pd.isna(right)) or left == right, (row, col)
    for col in range(first.shape[1]):
        if not any(column == col for _, column in covered):
            before, after = first.iloc[:, col].dtype, result.iloc[:, col].dtype
            # Row expansion may use the nullable twin; it must not become object/float.
            assert after == before or getattr(after, 'numpy_dtype', None) == before
    assert_frame_equal(first, original[0])
    assert_frame_equal(second, original[1])


@pytest.mark.parametrize('first,second', [(pd.DataFrame(), pd.DataFrame()),
    (pd.DataFrame(columns=['a']), pd.DataFrame(columns=['b', 'c'])),
    (pd.DataFrame({'a': [1, 2]}), pd.DataFrame(index=range(3)))])
def test_combine_empty_blocks(first, second):
    result = df_combine(first, second, 2, 3)
    expected = legacy('df_combine.py:df_combine')(first, second, 2, 3)
    assert result.shape == expected.shape
    assert list(result.columns) == list(expected.columns)
    assert_same_cells(result, expected)


def test_empty_patch_does_not_validate_unused_negative_column_offset():
    first = pd.DataFrame({'a': [1, 2]})
    empty = pd.DataFrame(columns=['p'])
    for x, y in [(-2, 0), (-100, -1), (-3, 4)]:
        result = df_combine(first, empty, x, y)
        assert result.index.tolist() == list(range(len(result)))
        assert result['a'].iloc[:len(first)].tolist() == first['a'].tolist()


@pytest.mark.parametrize('dtype', ['int8', 'int16', 'int32', 'uint8', 'uint32', 'uint64',
                                 'float16', 'float32', 'complex64', 'complex128'])
def test_combine_preserves_numpy_scalar_dtype(dtype):
    first = pd.DataFrame({'narrow': pd.Series([1, 2, 3], dtype=dtype), 'other': ['a', 'b', 'c']})
    for patch, x, y in [(pd.DataFrame(), 0, 0), (pd.DataFrame({'text': ['x']}), 2, 0),
                         (pd.DataFrame({'number': pd.Series([4], dtype=dtype)}), 0, 1),
                         (pd.DataFrame({'number': [np.nan]}), 0, 3)]:
        result = df_combine(first, patch, x, y)
        expected = legacy('df_combine.py:df_combine')(first, patch, x, y)
        assert result.shape == expected.shape
        assert result.iloc[:len(first), 0].tolist() == expected.iloc[:len(first), 0].tolist()
        assert result.iloc[:len(first), 1].tolist() == expected.iloc[:len(first), 1].tolist()
        assert result.iloc[len(first):, :].isna().all().all()


def test_combine_keeps_large_integers_when_writing_into_columns():
    exact = 9007199254740993
    patch = pd.DataFrame({'v': [9007199254740995]})
    result = df_combine(pd.DataFrame({'v': [exact]}), patch, 0, 1)
    assert result['v'].tolist() == [exact, 9007199254740995]
    # A float column cannot represent the value; keep digits rather than round.
    result = df_combine(pd.DataFrame({'v': [1.5]}), patch, 0, 1)
    assert result['v'].tolist() == [1.5, 9007199254740995]


@pytest.mark.parametrize('dtype', ['complex64', 'complex128'])
def test_number_cleaning_keeps_numpy_complex_conversion_and_warning(dtype):
    frame = pd.DataFrame({'a': pd.Series([1 + 0j, 2 + 3j, np.nan], dtype=dtype)})
    with warnings.catch_warnings(record=True) as before_warnings:
        warnings.simplefilter('always')
        expected = legacy('utilities.py:number_2Dlist')(frame, ['a'])
    with warnings.catch_warnings(record=True) as after_warnings:
        warnings.simplefilter('always')
        assert number_2Dlist(frame, ['a']) == expected == [[1., 2.]]
    assert [(w.category, str(w.message)) for w in after_warnings] == [
        (w.category, str(w.message)) for w in before_warnings]


@pytest.mark.parametrize('cols', [['a', 'b'], ['b', 'a'], ['a', 'a'], ['a'], ['bad'], ['duplicate']])
def test_number_cleaning_preserves_float_semantics_and_complete_rows(cols):
    frame = pd.DataFrame({
        'a': ['1_000', '１２', Decimal('1.25'), True, 'nan', None, '3.5', '4.5', ' 2 ', pd.NA],
        'b': [2, 'bad', '3', False, 4, 5, 6, 7, 8, 9], 'bad': ['bad'] * 10,
        'duplicate': range(10), 'other': range(10)})
    frame.columns = ['a', 'b', 'bad', 'duplicate', 'duplicate']
    frame.index = [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]
    expected_log, actual_log = [], []
    expected = legacy('utilities.py:number_2Dlist')(frame, cols, True, expected_log.append)
    assert number_2Dlist(frame, cols, True, actual_log.append) == expected
    assert actual_log == expected_log


def test_number_2dlist_excludes_nonfinite_values_from_complete_rows():
    frame = pd.DataFrame({
        'a': [1, np.inf, -np.inf, np.nan, 2],
        'b': [10, 20, 30, 40, 50],
    })
    assert number_2Dlist(frame, ['a', 'b']) == [[1.0, 2.0], [10.0, 50.0]]


def test_number_cleaning_empty_and_invalid_selection():
    assert number_2Dlist(pd.DataFrame(columns=['a']), ['a']) == []
    with pytest.raises(IndexError):
        number_2Dlist(pd.DataFrame({'a': [1]}), [])
    with pytest.raises(KeyError):
        number_2Dlist(pd.DataFrame({'a': [1]}), ['missing'])


def test_combine_writes_values_the_target_dtype_cannot_hold_exactly():
    narrow = pd.DataFrame({'v': pd.Series([1.5, 2.5], dtype='float32'),
                           'keep': [1, 2]})
    result = df_combine(narrow, pd.DataFrame({'v': [16777217]}), 0, 2)
    # float32 rounds 16777217 to 16777216; the value must survive as written.
    assert result['v'].tolist() == [1.5, 2.5, 16777217]
    assert int(result['v'].iloc[2]) == 16777217
    assert result['keep'].iloc[:2].tolist() == [1, 2]
    assert pd.api.types.is_integer_dtype(result['keep'].dtype)


def test_combine_keeps_integer_dtype_when_it_fits_the_new_value():
    first = pd.DataFrame({'v': [1, 2], 'keep': ['a', 'b']})
    result = df_combine(first, pd.DataFrame({'v': [9007199254740993]}), 0, 2)
    assert result['v'].tolist() == [1, 2, 9007199254740993]
    assert pd.api.types.is_integer_dtype(result['v'].dtype)
    assert result['keep'].dtype == first['keep'].dtype


def test_combine_overwrites_nullable_float64_column():
    first = pd.DataFrame({'v': pd.Series([1.25, pd.NA], dtype='Float64')})
    result = df_combine(first, pd.DataFrame({'v': [2.75]}), 0, 0)
    assert result['v'].dtype == 'Float64'
    assert result.at[0, 'v'] == 2.75
    assert result.at[1, 'v'] is pd.NA


def test_combine_keeps_nullable_float32_when_value_fits():
    first = pd.DataFrame({'v': pd.Series([1.25, pd.NA], dtype='Float32')})
    result = df_combine(first, pd.DataFrame({'v': [2.5]}), 0, 0)
    assert result['v'].dtype == 'Float32'
    assert result.at[0, 'v'] == 2.5
    assert result.at[1, 'v'] is pd.NA


def test_combine_widens_nullable_float32_without_rounding_or_losing_na():
    first = pd.DataFrame({'v': pd.Series([1.5, pd.NA], dtype='Float32')})
    precise = 1.234567890123
    result = df_combine(first, pd.DataFrame({'v': [precise]}), 0, 2)
    assert result['v'].dtype == 'Float64'
    assert result.at[0, 'v'] == 1.5
    assert result.at[1, 'v'] is pd.NA
    assert result.at[2, 'v'] == precise
