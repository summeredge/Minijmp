"""Worksheet formula evaluation, dependencies, editing rules and persistence."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from worksheet_formulas import FormulaError, cycle_message, evaluate, make_formula, signature


def assign(table, target='结果', expression='(C1-C2)/C2*100', link=True):
    table.define_formula(target, expression, link=link)


def test_percent_change_and_one_shot_values():
    df = pd.DataFrame({'C1': [100.], 'C2': [80.], 'C3': [0.]})
    formula = make_formula('C3', '(C1-C2)/C2*100', df)
    result = evaluate({'C3': formula}, df)
    assert result['C3'].tolist() == [25.0]
    assert formula['sources'] == {'C1': 'C1', 'C2': 'C2'}


@pytest.mark.parametrize('expression', [
    '__import__("os")', 'C1.real', 'C1 if C2 else 0', '[C1]', 'C1 **',
    'SUM(C1)', 'C9 + 1', 'C1 > 2',
])
def test_unsupported_syntax_is_rejected(expression):
    with pytest.raises(FormulaError):
        make_formula('结果', expression, pd.DataFrame({'C1': [1.], 'C2': [2.]}))


def test_non_numeric_source_and_division_use_clean_errors():
    df = pd.DataFrame({'C1': [1., 2.], 'C2': ['a', 'b']})
    with pytest.raises(FormulaError):
        make_formula('结果', 'C1 + C2', df)
    zeros = pd.DataFrame({'C1': [1., 2.], 'C2': [0., 2.]})
    formula = make_formula('结果', 'C1 / C2', zeros)
    result = evaluate({'结果': formula}, zeros.assign(结果=0.0))
    assert pd.isna(result['结果'].iloc[0])
    assert result['结果'].iloc[1] == 1.0
    assert '溢出' in formula['warning']


@pytest.mark.parametrize(('dtype', 'value'), [
    ('int64', 4_000_000_000), ('int32', 50_000), ('Int64', 4_000_000_000),
])
def test_integer_multiplication_does_not_wrap(dtype, value):
    df = pd.DataFrame({
        'left': pd.Series([value], dtype=dtype),
        'right': pd.Series([value], dtype=dtype),
        'result': [0.],
    })
    formula = make_formula('result', 'C1 * C2', df)

    result = evaluate({'result': formula}, df)

    expected = float(int(value) * int(value))
    assert result['result'].iloc[0] == pytest.approx(expected)
    assert result['result'].iloc[0] > 0
    assert not formula['warning']


def test_close_large_integer_operands_are_subtracted_before_float_conversion():
    df = pd.DataFrame({'left': [2**60 + 1], 'right': [2**60], 'result': [0.]})
    formula = make_formula('result', '-(C1 - C2) * (C1 - C2)', df)
    assert evaluate({'result': formula}, df)['result'].tolist() == [-1.]


def test_manual_signature_preserves_source_identity_and_only_hashes_each_source_once(monkeypatch):
    df = pd.DataFrame({'A': pd.array([2**60, None], dtype='Int64'), 'B': [2, 4], 'X': [1, 1]})
    formulas = {'X': {'sources': {'C1': 'A', 'C2': 'B'}},
                'Y': {'sources': {'C1': 'A', 'C3': 'X', 'C4': 'removed'}}}
    original = pd.util.hash_pandas_object
    seen = []

    def counting_hash(series, **kwargs):
        seen.append(series.name)
        return original(series, **kwargs)

    monkeypatch.setattr(pd.util, 'hash_pandas_object', counting_hash)
    before = signature(formulas, df)
    assert [(target, source) for target, source, _ in before] == [('X', 'A'), ('X', 'B'), ('Y', 'A')]
    assert seen == ['A', 'B']
    df['X'] = [9, 9]  # Derived columns are not input changes.
    assert signature(formulas, df) == before
    df.loc[0, 'A'] = 2**60 + 1
    after = signature(formulas, df)
    assert [a != b for a, b in zip(before, after)] == [True, False, True]


def test_chained_formulas_recalculate_in_dependency_order():
    df = pd.DataFrame({'C1': [10.], 'C2': [2.], 'C3': [0.], 'C4': [0.]})
    formulas = {'C4': make_formula('C4', 'C3 * 2', df),
                'C3': make_formula('C3', 'C1 / C2', df)}
    result = evaluate(formulas, df)
    assert result['C3'].tolist() == [5.0]
    assert result['C4'].tolist() == [10.0]


def test_failed_formula_marks_dependants_stale_and_recovers():
    df = pd.DataFrame({'x': [1.], 'y': [0.], 'z': [0.]})
    formulas = {
        'z': make_formula('z', 'C2 * 2', df),
        'y': make_formula('y', 'C1 + 1', df),
    }

    calculated = evaluate(formulas, df)
    assert calculated[['y', 'z']].iloc[0].tolist() == [2., 4.]

    broken = evaluate(formulas, calculated.drop(columns='x'))
    assert broken[['y', 'z']].iloc[0].tolist() == [2., 4.]
    assert formulas['y']['stale'] and formulas['y']['error']
    assert formulas['z']['stale'] and '依赖公式列' in formulas['z']['error']

    recovered = evaluate(formulas, broken.assign(x=[3.]))
    assert recovered[['y', 'z']].iloc[0].tolist() == [4., 8.]
    assert not formulas['y']['stale'] and not formulas['y']['error']
    assert not formulas['z']['stale'] and not formulas['z']['error']


def test_cycle_is_reported_and_still_blocked_for_three_columns():
    df = pd.DataFrame({'a': [1.], 'b': [2.], 'c': [3.]})
    formulas = {'a': make_formula('a', 'C2', df),
                'b': make_formula('b', 'C3', df),
                'c': make_formula('c', 'C1', df)}
    assert cycle_message(formulas)
    assert evaluate(formulas, df).equals(df)


def test_formula_symbols_and_functions():
    df = pd.DataFrame({'C1': [2.0, 3.0], 'C2': [3.0, 2.0], 'c': [1.0] * 2})
    expressions = {
        'c': 'ABS(C1) + SQRT(C1) + LOG(C1) + EXP(1) + ROUND(C2 / 2, 1) + C1 ** 2 - C1 % 2',
    }
    formula = make_formula('c', expressions['c'], df)
    result = evaluate({'c': formula}, df)
    expected = (np.abs(df.C1) + np.sqrt(df.C1) + np.log(df.C1) + np.exp(1)
                + np.round(df.C2 / 2, 1) + df.C1 ** 2 - df.C1 % 2)
    np.testing.assert_allclose(result['c'], expected)
