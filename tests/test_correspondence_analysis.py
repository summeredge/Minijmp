import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2_contingency

from correspondence_analysis import correspondence_categories, correspondence_table, multiple_correspondence


def reference_ca(counts):
    p = counts / counts.sum()
    r, c = p.sum(1), p.sum(0)
    rt = p / r[:, None]
    ct = p.T / c[:, None]
    eig, vectors = np.linalg.eig(rt @ ct)
    order = np.argsort(eig)[::-1][1:]
    eig, vectors = eig[order], vectors[:, order]
    row_std = vectors / np.sqrt((r[:, None] * vectors**2).sum(0))
    return eig, row_std * np.sqrt(eig), ct @ row_std


def test_ca_fixed_table_against_profile_transition_eigenproblem():
    values = np.array([[10,2,3],[4,9,7],[3,4,10]])
    frame = pd.DataFrame(np.pad(values, ((0,1),(0,1))), index=list('ABCD'), columns=list('WXYZ'))
    r = correspondence_table(frame)
    assert r.zero_rows == ['D'] and r.zero_columns == ['Z']
    eig, row, col = reference_ca(values)
    sign = np.sign((row * r.row_principal).sum(0))
    np.testing.assert_allclose(r.eigenvalues, eig)
    np.testing.assert_allclose(r.row_principal, row * sign)
    np.testing.assert_allclose(r.column_principal, col * sign)
    np.testing.assert_allclose(r.inertia, chi2_contingency(values, correction=False).statistic/values.sum())
    np.testing.assert_allclose(r.row_mass, values.sum(1)/values.sum())
    np.testing.assert_allclose(r.column_mass, values.sum(0)/values.sum())
    for coordinates, mass, contribution, cos2 in [
        (r.row_principal, r.row_mass, r.row_contribution, r.row_cos2),
        (r.column_principal, r.column_mass, r.column_contribution, r.column_cos2),
    ]:
        np.testing.assert_allclose(contribution, coordinates**2 * mass[:, None] / eig)
        np.testing.assert_allclose(cos2, coordinates**2 / (coordinates**2).sum(1,keepdims=True))


def test_ca_categories_missing_empty_levels_and_zero_inertia():
    frame = pd.DataFrame({'a':pd.Categorical(list('AABB')+[None],categories=list('ABC')),
                          'b':list('XYXYX')})
    r = correspondence_categories(frame,'a','b')
    assert r.valid.tolist() == [True]*4+[False]
    assert r.frequencies.index.tolist() == ['A','B']
    np.testing.assert_array_equal(r.frequencies, np.ones((2,2)))
    assert r.inertia == 0 and r.row_principal.shape == (2,0)
    for bad in [-1, np.nan, np.inf]:
        with pytest.raises(ValueError,match='频数'):
            correspondence_table(pd.DataFrame([[1,2],[3,bad]]))


def classification_frame():
    return pd.DataFrame({'工况':list('AABBAB')+[None],
                         '班次':list('XYYYXX')+['X'],
                         '状态':list('112233')+['2']})


def test_mca_indicator_and_burt_eigenvalues():
    frame = classification_frame()
    r = multiple_correspondence(frame, frame.columns)
    observed = frame.dropna()
    indicator = np.column_stack([(observed[name] == level).to_numpy(dtype=float)
                                for name, level in r.frequencies.columns])
    np.testing.assert_array_equal(indicator, r.frequencies)
    np.testing.assert_array_equal(r.valid, [True]*6+[False])
    burt = indicator.T @ indicator
    marginal = burt.sum(0)
    transition = burt / marginal[:,None]
    eig = np.linalg.eigvals(transition).real
    np.testing.assert_allclose(r.eigenvalues, np.sort(eig)[::-1][1:1+len(r.eigenvalues)])
    np.testing.assert_allclose(r.inertia, (indicator.shape[1]-3)/3)
    np.testing.assert_allclose(r.row_principal, indicator @ r.column_standard/3, atol=1e-14)


def test_numeric_categories_and_display_collisions():
    frame = pd.DataFrame({'a': pd.array([0, 0, 1, 1, None, 1], dtype='Int64'),
                          'b': [2., 2., 2., 3., 3., np.inf]})
    ca = correspondence_categories(frame, 'a', 'b')
    mca = multiple_correspondence(frame, ['a', 'b'])
    for result in [ca, mca]:
        assert result.valid.tolist() == [True] * 4 + [False, False]
    np.testing.assert_array_equal(ca.frequencies, [[2, 0], [1, 1]])
    np.testing.assert_array_equal(mca.frequencies, [[1, 0, 1, 0], [1, 0, 1, 0],
                                                   [0, 1, 1, 0], [0, 1, 0, 1]])
    from correspondence_report import _frequency_headers
    headers = _frequency_headers(['行标签 (2)', '行标签', 1, '1', '1 (2)'])
    assert headers == ['行标签', '行标签 (2)', '行标签 (3)', '1', '1 (2)', '1 (2) (2)']
