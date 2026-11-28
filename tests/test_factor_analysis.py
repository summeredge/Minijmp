import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2

from factor_analysis import fit_factors
from factor_dialog import FactorDialog
from MiniJMP import Minijmp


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


@pytest.mark.parametrize('method', ['主轴因子法', '最大似然因子法'])
def test_factor_dialog(tk_root, monkeypatch, method):
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    def fail_dialog(title, text, **kwargs):
        pytest.fail(text)

    monkeypatch.setattr('factor_dialog.messagebox.showerror', fail_dialog)
    previous = set(tk_root.winfo_children())
    app = Minijmp(parent=tk_root)
    table = app.getCurrentTable()
    frame, _, _ = known_population()
    frame.loc[120] = np.nan
    frame.index = [3] * len(frame)
    table.model.df = frame
    try:
        dialog = FactorDialog(table, frame, app)
        dialog.columns.selection_set(0, 'end')
        dialog.method.set(method)
        dialog.run_button.invoke()
        assert dialog.result is not None
        assert len(table.pf.fig.axes) == 5
        record = app.project_results[-1]
        assert record['title'] == '因子分析'
        assert len(record['blocks']) == 9
        assert record['png'].startswith(b'\x89PNG')
        dialog.store_button.invoke()
        actual = table.model.df[['因子1得分', '因子2得分']]
        np.testing.assert_allclose(actual.iloc[:-1], dialog.result.scores)
        assert actual.iloc[-1].isna().all()
        assert actual.index.tolist() == [3] * len(frame)
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()


def test_principal_axis_fixed_point_reports_nonconvergence(monkeypatch):
    from statsmodels.multivariate.factor import Factor

    original_fit = Factor.fit
    def one_iteration(self, **options):
        return original_fit(self, maxiter=1, tol=options['tol'])
    monkeypatch.setattr(Factor, 'fit', one_iteration)
    frame, _, _ = known_population()
    with pytest.raises(ValueError, match='未收敛'):
        fit_factors(frame, frame.columns, 2, method='pa')
