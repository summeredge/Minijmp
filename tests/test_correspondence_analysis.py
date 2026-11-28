import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2_contingency

from correspondence_analysis import correspondence_categories, correspondence_table, multiple_correspondence
from correspondence_dialog import CorrespondenceDialog
from MiniJMP import Minijmp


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


@pytest.mark.parametrize('mode', ['ca-categories','ca-table','mca'])
def test_correspondence_dialog(tk_root, monkeypatch, mode):
    monkeypatch.setattr(Minijmp,'start_logging',lambda self: None)
    def unexpected_error(title, text, **kwargs):
        pytest.fail(text)
    monkeypatch.setattr('correspondence_dialog.messagebox.showerror', unexpected_error)
    previous = set(tk_root.winfo_children())
    app = Minijmp(parent=tk_root)
    table = app.getCurrentTable()
    frame = (pd.DataFrame({'行名':['A','B','C'], '甲':[10,4,3], '乙':[2,9,4], '丙':[3,7,10]})
             if mode == 'ca-table' else classification_frame())
    table.model.df = frame
    try:
        dialog = CorrespondenceDialog(table, frame, app, mode.split('-')[0])
        if mode == 'ca-table':
            dialog.input.current(1)
            dialog.update_columns()
            dialog.labels.current(1)
        dialog.columns.selection_set(0,1 if mode == 'ca-categories' else 'end')
        dialog.run_button.invoke()
        assert dialog.result is not None
        assert len(table.pf.fig.axes) == (2 if mode == 'mca' else 4)
        if mode == 'ca-table':
            assert dialog.result.frequencies.index.tolist() == ['A','B','C']
        result = app.project_results[-1]
        assert result['title'] == dialog.title
        assert len(result['blocks']) == (4 if mode == 'mca' else 5)
        assert result['png'].startswith(b'\x89PNG')
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()
