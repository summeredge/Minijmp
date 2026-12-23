
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from worksheet_calculation_core import distribution_parameters, distribution_values, random_values, sample_rows, unstack_columns
def test_unstack_keeps_group_order_missing_and_exact_identifiers():
    y = pd.Series([2**60+1, pd.NA, 5, 7, 11, 13, 17], dtype='Int64')
    g = pd.Series([1, None, 1, '1', None, 1, '（缺失）'])
    actual = unstack_columns(y, g)
    expected = pd.concat([y.iloc[rows].reset_index(drop=True) for rows in
                          [[0, 2, 5], [1, 4], [3], [6]]], axis=1)
    expected.columns = ['1', '（缺失）', '1 (2)', '（缺失） (2)']
    pd.testing.assert_frame_equal(actual, expected)


def test_sampling_is_repeatable_and_preserves_row_correspondence():
    data = pd.DataFrame({'a': range(10), 'b': [i*i for i in range(10)]})
    for replace, count in [(False, 10), (True, 20)]:
        result = sample_rows(data, count, seed=123, replace=replace)
        pd.testing.assert_frame_equal(result, sample_rows(data, count, seed=123, replace=replace))
        assert result.b.equals(result.a**2)
        assert result.a.is_unique is not replace
    with pytest.raises(ValueError, match='无放回'):
        sample_rows(data, 11, seed=123)


@pytest.mark.parametrize(('name', 'fields', 'scipy', 'pars'), [
    ('normal', ('3', '2'), stats.norm, (3, 2)),
    ('binomial', ('6', '.4'), stats.binom, (6, .4)),
    ('poisson', ('2.5',), stats.poisson, (2.5,)),
    ('poisson', ('0',), stats.poisson, (0,)),
])
def test_distribution_operations_match_scipy(name, fields, scipy, pars):
    parameters = distribution_parameters(name, fields)
    for op, values in [('density', [-1, 0, 2.3, 99, np.nan]),
                       ('cdf', [-1, 0, 2.3, np.inf, np.nan]),
                       ('ppf', [0, .001, .5, .99, 1, np.nan])]:
        function = (scipy.pdf if name == 'normal' else scipy.pmf) if op == 'density' else getattr(scipy, op)
        np.testing.assert_allclose(distribution_values(name, parameters, op, values),
                                   function(values, *pars))
    with pytest.raises(ValueError, match='0 至 1'):
        distribution_values(name, parameters, 'ppf', [-.01, 1.01])


@pytest.mark.parametrize(('name', 'fields', 'expected_bounds'), [
    ('normal', ('0', '1'), (-np.inf, np.inf)),
    ('uniform', ('4', '9'), (4, 9)),
    ('binomial', ('6', '1'), (6, 6)),
    ('poisson', ('0', ''), (0, 0)),
])
def test_seeded_generation(name, fields, expected_bounds):
    pars = distribution_parameters(name, fields)
    values = random_values(name, pars, 100, 451)
    np.testing.assert_array_equal(values, random_values(name, pars, 100, 451))
    assert (values >= expected_bounds[0]).all() and (values <= expected_bounds[1]).all()
    assert len(values) == 100
