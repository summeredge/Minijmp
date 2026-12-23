import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2

from factor_analysis import fit_factors


def known_population():
    # Construct data whose sample covariance exactly equals an identified factor model.
    expected = np.array([[.80, 0], [.76, 0], [.68, 0], [0, .85], [0, .73], [0, .65]])
    communalities = (expected**2).sum(axis=1)
    cov = expected @ expected.T + np.diag(1 - communalities)
    data = np.random.default_rng(10).normal(size=(120, 6))
    q, _ = np.linalg.qr(data-data.mean(0))
    variables = list('abcdef')
    return pd.DataFrame(np.sqrt(len(q)-1) * q @ np.linalg.cholesky(cov).T, columns=variables), expected, cov


@pytest.mark.parametrize('method', ['pa', 'ml'])
def test_known_common_factor_population(method):
    frame, expected, cov = known_population()
    frame.loc[len(frame)] = np.nan
    fitted = fit_factors(frame, frame.columns, 2, method=method)
    assert fitted.valid.tolist() == [True] * 120 + [False]
    np.testing.assert_allclose(fitted.correlation, cov, atol=1e-12)
    np.testing.assert_allclose(fitted.loadings @ fitted.loadings.T, expected @ expected.T, atol=2e-5)
    np.testing.assert_allclose(fitted.communalities, (expected**2).sum(1), atol=2e-5)
    np.testing.assert_allclose(fitted.uniqueness, 1 - (expected**2).sum(1), atol=2e-5)
    np.testing.assert_allclose((fitted.rotated**2).sum(axis=1), fitted.communalities)
    np.testing.assert_allclose((fitted.rotated**2).sum(), (fitted.loadings**2).sum())
    np.testing.assert_allclose(fitted.scores, frame.iloc[:-1] @ np.linalg.solve(cov, fitted.rotated))
    assert fitted.bartlett_df == 15
    bartlett = -(119 - 17/6) * np.log(np.linalg.det(cov))
    np.testing.assert_allclose([fitted.bartlett_statistic, fitted.bartlett_p],
                               [bartlett, chi2.sf(bartlett, 15)], rtol=1e-10)
    r2, p2 = 0., 0.
    for i in range(6):
        for j in range(i):
            remaining = [k for k in range(6) if k not in (i,j)]
            x = frame.iloc[:-1, remaining].to_numpy()
            left, right = frame.iloc[:-1, [i,j]].to_numpy().T
            residual = np.column_stack([left,right]) - x @ np.linalg.lstsq(
                x, np.column_stack([left,right]), rcond=None)[0]
            r2 += cov[i,j]**2
            p2 += np.corrcoef(residual.T)[0,1]**2
    np.testing.assert_allclose(fitted.kmo, r2/(r2+p2))


def test_factor_input_and_unrotated():
    frame, _, _ = known_population()
    fitted = fit_factors(frame, frame.columns, 2, rotation='none')
    np.testing.assert_array_equal(fitted.rotated, fitted.loadings)
    with pytest.raises(ValueError, match='自由度'):
        fit_factors(frame, frame.columns, 5, method='ml')
    frame['d'] = frame['a']
    with pytest.raises(ValueError, match='奇异'):
        fit_factors(frame, frame.columns, 2)


def test_heywood_solution_is_rejected():
    correlation = [[1, .8, .8], [.8, 1, .4], [.8, .4, 1]]
    x = np.random.default_rng(8).normal(size=(100, 3))
    q, _ = np.linalg.qr(x - x.mean(0))
    frame = pd.DataFrame(np.sqrt(99) * q @ np.linalg.cholesky(correlation).T)
    with pytest.raises(ValueError, match='Heywood'):
        fit_factors(frame, frame.columns, 1)


def test_principal_axis_fixed_point_reports_nonconvergence(monkeypatch):
    from statsmodels.multivariate.factor import Factor

    original_fit = Factor.fit
    def one_iteration(self, **options):
        return original_fit(self, maxiter=1, tol=options['tol'])
    monkeypatch.setattr(Factor, 'fit', one_iteration)
    frame, _, _ = known_population()
    with pytest.raises(ValueError, match='未收敛'):
        fit_factors(frame, frame.columns, 2, method='pa')
