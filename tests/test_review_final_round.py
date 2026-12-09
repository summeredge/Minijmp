"""Regression checks for the final source review, through workspace/Tk entry points."""
import csv
import io
import json
import zipfile
from fractions import Fraction
from math import comb, pi, sqrt
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from matplotlib.figure import Figure

from stat_table import StatTable
from workspace_api import Workspace


@pytest.mark.parametrize('n,k,prob', [
    (5, 0, '0.5'), (5, 5, '0.5'), (16, 4, '0.5'), (16, 12, '0.5'),
    (100, 0, '0.5'), (100, 100, '0.5'), (300, 118, '0.5'), (300, 182, '0.5'),
    (5, 0, '0.500001'), (5, 5, '0.500001'),
    (30, 10, '0.000001'), (30, 20, '0.999999'),
])
def test_review_sterne_matches_exact_probability_ordering(n, k, prob):
    from proportion_test import p_sterne

    p = Fraction(prob)
    masses = [comb(n, j) * p**j * (1-p)**(n-j) for j in range(n+1)]
    expected = float(sum(value for value in masses if value <= masses[k]))
    api = Workspace()
    name, = api._add({'test': pd.DataFrame({'x': [0]})})
    observed = api.analyze(name, 'proportion_1', [], parameters={
        'events_1': k, 'trials_1': n, 'p0': float(p)})['statistics']['p Sterne']
    assert observed == pytest.approx(expected, rel=4e-9, abs=0)
    assert p_sterne(n, float(p), k) == pytest.approx(expected, rel=4e-9, abs=0)


def test_review_event_counts_at_web_and_legacy_tk_boundaries():
    from sample_test_dialog import Prop1SDialog, Prop2SDialog
    from utilities import event_count

    large = 2**53 + 1
    labels = ['OK', 'ok'] * 3 + [None, pd.NA, pd.NaT, float('nan'), '', '  ']
    values = [large, large-1, large, large-1] + [None] * 8
    frame = pd.DataFrame({'label': labels, 'id': values}, dtype=object)
    api = Workspace()
    name, = api._add({'data': frame})
    first = api.analyze(name, 'proportion_1', [], parameters={
        'proportion_1_column': 0, 'event_1': 'Ok'})['statistics']
    assert first['p Sterne'] == pytest.approx(1 / 32)  # six successes, both endpoints
    second = api.analyze(name, 'proportion_2', [], parameters={
        'proportion_1_column': 0, 'event_1': 'ok',
        'proportion_2_column': 1, 'event_2': str(large)})['statistics']
    # At x=6, all six in group 1 are selected from the eight successes.
    assert second['p p1>p2 Fisher'] == pytest.approx(comb(8, 6) / comb(10, 6))
    assert event_count([1, 1.0, '1.00', True, 0], '1.0') == (5, 4)
    var = lambda value: SimpleNamespace(get=lambda: value)
    fields = dict(xvar='label', yvar='id', event_name='OK', event_name2=str(large),
                  p0='.5', event_cnt='', ttl_cnt='', event_cnt2='', ttl_cnt2='', alpha='.05')
    for entry, expected in ((Prop1SDialog, [(6, 6)]), (Prop2SDialog, [(6, 6), (4, 2)])):
        reports = []
        dialog = SimpleNamespace(**{name: var(value) for name, value in fields.items()},
                                 app=SimpleNamespace(print=reports.append), error=Mock(), df=frame)
        entry.apply(dialog)
        dialog.error.assert_not_called()
        table = next(report for report in reports if isinstance(report, StatTable) and report.title == '样本统计')
        if entry is Prop2SDialog:
            assert [tuple(row[1:3]) for row in table.values] == expected
        else:
            assert expected[0] == tuple(table.values[0][1:3])


def test_review_cpk_fixed_groups_follow_input_positions_in_web_and_tk(monkeypatch):
    from qc_dialog import CpkSubDialog
    import qc_dialog

    frame = pd.DataFrame({'v': [0, 2, None, 10, 11, 13, 20, 21, 23],
                          'batch': [1] * 3 + [2] * 3 + [3] * 3})
    api = Workspace()
    name, = api._add({'data': frame})
    params = {'lsl': -5, 'usl': 25, 'target': 10, 'subgroup_size': 3, 'use_range': True}
    fixed = api.analyze(name, 'cpk_subgroup', [0], parameters=params)['statistics']
    labeled = api.analyze(name, 'cpk_subgroup', [0, 1], parameters=params)['statistics']
    # E(R)/sigma for n=2 and n=3 iid normal values is 2/sqrt(pi)
    # and 3/sqrt(pi) respectively. Observed ranges here are 2,3,3.
    sigma = sqrt(pi)
    assert fixed['Within Sigma'] == pytest.approx(sigma)
    assert fixed['Within']['cpk'] == pytest.approx((25-12.5)/(3*sigma))
    assert labeled['Within'] == fixed['Within']
    for options in ({'subgroup_size': 2}, {'subgroup_size': 2.5}, {'subgroup_size': 1}):
        with pytest.raises(ValueError, match='子组'):
            api.analyze(name, 'cpk_subgroup', [0], parameters=params | options)
    plot = Mock(wraps=qc_dialog.cpk_plot)
    monkeypatch.setattr(qc_dialog, 'cpk_plot', plot)
    var = lambda value: SimpleNamespace(get=lambda: value)
    fields = dict(mvar='Size', xvar='v', subsize=3.0, subm='Range', alpha=.05,
                  lsl=-5, target=10, usl=25, xlabel='', show_legend=False, show_spec=False, show_within=True)
    app = SimpleNamespace(print=Mock(), showPlotViewer=lambda: SimpleNamespace(fig=Figure()))
    dialog = SimpleNamespace(**{name: var(value) for name, value in fields.items()},
                             app=app, error=Mock(), df=frame, remember_columns=Mock())
    CpkSubDialog.apply(dialog)
    dialog.error.assert_not_called()
    assert plot.call_args.args[0] == [[0, 2], [10, 11, 13], [20, 21, 23]]


@pytest.mark.parametrize('shared', [True, False])
@pytest.mark.parametrize('how', ['inner', 'outer'])
def test_review_combine_keeps_large_keys_and_preflight_exact(tmp_path, monkeypatch, shared, how):
    import worksheet_merge

    upper, lower = 2**53+1, 2**53
    key = 'id' if shared else 'other_key'
    left = pd.DataFrame({'id': pd.array([upper, lower, pd.NA], dtype='Int64'), 'tag': ['a', 'b', 'c']})
    right = pd.DataFrame({key: [float(lower), float(lower-1), float('nan')], 'name': ['B', 'D', 'C']})
    api = Workspace()
    l, r = api._add({'left': left.copy(), 'right': right.copy()})
    limit = Mock(wraps=worksheet_merge.check_shape)
    monkeypatch.setattr(worksheet_merge, 'check_shape', limit)
    result_name = api.combine_datasets(l, r, left_keys=[0], right_keys=[0], how=how)
    result = api._frame(result_name)
    assert limit.call_args.args == (len(result), result.shape[1])
    assert set(zip(result['tag'].dropna(), result.loc[result['tag'].notna(), 'name'].fillna('-'))) == (
        {('b', 'B'), ('c', 'C')} if how == 'inner' else {('a', '-'), ('b', 'B'), ('c', 'C')})
    assert len(result) == (2 if how == 'inner' else 4)
    if how == 'outer':
        assert result.loc[result['tag'] == 'a', 'id'].item() == upper
        assert result.loc[result['name'] == 'D', key].item() == lower-1
        path = tmp_path / 'exact.dexpl'
        api.save_project(path)
        reopened = Workspace()
        reopened.open_project(path)
        pd.testing.assert_frame_equal(reopened._frame(result_name), result, check_exact=True)
    pd.testing.assert_frame_equal(api._frame(l), left)
    pd.testing.assert_frame_equal(api._frame(r), right)


@pytest.mark.parametrize('method,columns', [('spc_p', [0, 1]), ('spc_np', [0]),
                                            ('spc_c', [0]), ('spc_u', [0, 1])])
def test_review_attribute_control_charts_reject_fractional_event_counts(method, columns):
    api = Workspace()
    name, = api._add({'data': pd.DataFrame({'counts': [1, 2.5, 3], 'sizes': [10, 10, 10]})})
    with pytest.raises(ValueError, match='非负整数'):
        api.analyze(name, method, columns)


def test_review_attribute_control_charts_validate_binomial_trials_not_u_exposure():
    api = Workspace()
    name, = api._add({'data': pd.DataFrame({'counts': ['1.0', '2', '3'], 'sizes': [4.5, 5, 5.5],
                                          'label': ['one', None, 'three']})})
    with pytest.raises(ValueError, match='正整数'):
        api.analyze(name, 'spc_p', [0, 1])
    with pytest.raises(ValueError, match='正整数'):
        api.analyze(name, 'spc_np', [0], parameters={'size': 12.5})
    details = api.analyze(name, 'spc_u', [0, 1, 2])['statistics']['tables'][1]['rows']
    assert [row[1] for row in details] == ['one', 2, 'three']
    assert [row[3] for row in details] == pytest.approx([1/4.5, 2/5, 3/5.5])


def test_review_pca_only_new_version_and_old_archives_read(tmp_path):
    api = Workspace()
    name, = api._add({'data': pd.DataFrame({'A': [1, 2, 3, 5], 'B': [2, 4, 1, 3]})})
    api.analyze(name, 'pca', [0, 1], parameters={'n_components': 2})
    path = tmp_path / 'pca.dexpl'
    api.save_project(path)
    with zipfile.ZipFile(path) as archive:
        members = {key: archive.read(key) for key in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    assert manifest['version'] == 4 and manifest['pca_model'] == 'models/pca.json'
    assert 'layouts' not in manifest and 'results' not in manifest
    for version in (1, 2, 3, 4):
        manifest['version'] = version
        members['manifest.json'] = json.dumps(manifest).encode()
        with zipfile.ZipFile(path, 'w') as archive:
            for key, value in members.items():
                archive.writestr(key, value)
        reopened = Workspace()
        reopened.open_project(path)
        assert reopened.pca_model_options() == {'columns': ['A', 'B'], 'n_components': 2}


def test_review_copy_table_protects_both_index_forms_without_rounding_or_mutation():
    api = Workspace()
    numbers = 2**53+1
    single = pd.Index(['-shipment', 'normal'], name='-label')
    multi = pd.MultiIndex(levels=[[numbers], ['-shipment', "'-shipment"]],
                          codes=[[0, -1, 0], [0, 1, -1]], names=['-id', '-label'])
    for axis, expected in [
        (single, [["'-label", 'x'], ["'-shipment", '0'], ['normal', '1']]),
        (multi, [["'-id", "'-label", 'x'], [str(numbers), "'-shipment", '0'],
                 ['', "'-shipment", '1'], [str(numbers), '', '2']]),
    ]:
        frame = pd.DataFrame({'x': range(len(axis))}, index=axis)
        name, = api._add({'rows': frame.copy()})
        assert list(csv.reader(io.StringIO(api.copy_table(name)), delimiter='\t')) == expected
        pd.testing.assert_frame_equal(api._frame(name), frame, check_exact=True)
