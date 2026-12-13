"""Regression cases for live-state, persistence and failure boundaries ARCH-01–08."""
import gc
import json
import weakref

import numpy as np
import pandas as pd
import pytest

from start_web import Desktop
from workspace_api import Workspace


@pytest.mark.parametrize('method', ['scatter', 'time_trend'])
def test_point_source_uses_result_identity_across_sheet_rename(method, tmp_path):
    api = Desktop(None)
    ws = api._workspace
    ws._add({'A': pd.DataFrame(dict(X=[0, 1, 2, 3], Y=[1, 3, 2, 4], T=pd.date_range('2026-01-01', periods=4)))})

    def build(name):
        if method == 'scatter':
            return ws.create_scatter_result(name, 0, 1)
        return ws.create_time_trend_result(name, [1], {'time_column': 'T'})

    index = build('A')
    snapshot = api.result_snapshot(index)
    key = index, snapshot['result_id'], snapshot['chart']['data']['source_snapshot']
    api.rename_sheet('A', 'B')
    api.rename_sheet(ws.duplicate_dataset('B'), 'A')
    assert api.result_plot_source(*key, 2) == {'name': 'B', 'row': 2}
    assert api.result_snapshot(index)['chart']['data']['source'] == 'B'
    path = tmp_path / 'renamed.dexpl'
    ws.save_project(path)
    ws.open_project(path)
    snapshot = api.result_snapshot(index)
    key = index, snapshot['result_id'], snapshot['chart']['data']['source_snapshot']
    assert api.result_plot_source(*key, 2)['name'] == 'B'
    with pytest.raises(ValueError):
        api.result_plot_source(*key, 5)
    with pytest.raises(ValueError):
        api.result_plot_source(index, key[1], 'different', 2)
    ws.edit_cell('B', 1, 1, '13')
    with pytest.raises(ValueError):
        api.result_plot_source(*key, 2)
    ws.remove_dataset('B')
    with pytest.raises(ValueError):
        api.result_plot_source(*key, 2)
    ws.remove_result(index)
    assert build('A') == index
    with pytest.raises(ValueError):
        api.result_plot_source(*key, 2)


@pytest.mark.parametrize('weighted', [False, True])
def test_prediction_rebinds_live_target_not_report_text(weighted):
    api = Desktop(None)
    ws = api._workspace
    ws._add({'A': pd.DataFrame(dict(X=[1, 2, 3, 4, 5, 6], Y=[2, 5, 4, 9, 9, 14], W=[1, 2, 1, 3, 2, 1])),
             'B': pd.DataFrame(dict(X=[2, 4], V=[2, 3]))})
    parameters = dict(prediction_dataset='B', chart='prediction')
    if weighted:
        parameters.update(weight='W', prediction_weight='V')
    api.analyze('A', 'regression_wls' if weighted else 'regression_ols', [1, 0], parameters)
    api.rename_sheet('B', 'C')
    api.rename_sheet(ws.duplicate_dataset('C'), 'B')
    result = api.result_snapshot(0)
    assert result['prediction_sheet'] == 'C'
    assert result['prediction_weight'] == ('V' if weighted else None)
    old = next(block for block in result['report'] if block.get('title') == '新数据预测')
    source = old['headers'].index('预测工作表')
    assert [row[source] for row in old['rows']] == ['B', 'B']
    ws.remove_dataset('C')
    assert not api.result_snapshot(0).get('prediction_sheet')


def test_binary_order_follows_registered_result_only(tmp_path, monkeypatch):
    from doe_bbd import create_bbd
    from doe_core import DesignSpec, FactorSpec
    from worksheet_io import write_project_file

    spec = DesignSpec('binary', tuple(FactorSpec(factor_id=k, name=k, low=-1, high=1) for k in 'ABC'),
                      ('Events', 'Trials'), design_type='box_behnken', seed=37)
    frame, metadata = create_bbd(spec)
    path = tmp_path / 'source.dexpl'
    write_project_file(path, {'meta': {}, 'DOE': {'table': frame, 'meta': {'doe': metadata}}})
    api = Desktop(None)
    ws = api._workspace
    ws.open_project(path)
    names = [column['name'] for column in ws.schema('DOE')]
    columns = [names.index('响应_' + k) for k in ('Events', 'Trials')]
    for i, row in enumerate(ws.page('DOE')):
        ws.edit_cell('DOE', i, columns[0], str(8 + i % 3 + int(row[names.index('设定_A')] > 0)))
        ws.edit_cell('DOE', i, columns[1], '20')
    ws.save_project(path)
    ws.open_project(path)

    def predict(order):
        assert ws.design_analysis_options('DOE', 'binary_prediction')['model_order'] == order
        values = dict(order=order, settings=json.dumps(dict(A=.25, B=0, C=0)))
        result = ws.analyze('DOE', 'doe_binary_prediction', columns, parameters=values)['statistics']
        return result['p_hat'], result['ci_low'], result['ci_high']

    baseline = predict(2)
    assert baseline == pytest.approx((.4688893481, .3491886872, .5922803261), abs=1e-9)
    with monkeypatch.context() as m:
        m.setattr('web_doe.fit_binary', lambda *_: pytest.fail('cannot fit invalid plot axes'))
        with pytest.raises(ValueError, match='不同的连续因子'):
            api.analyze('DOE', 'doe_binary', columns, dict(order=1, main_factor='A', interaction_factor='A'))
    assert not api._dirty and not ws.result_history() and predict(2) == pytest.approx(baseline)

    def rejected(*_):
        raise ValueError('synthetic PNG failure')

    with monkeypatch.context() as m:
        m.setattr('project_results.figure_png', rejected)
        with pytest.raises(ValueError, match='synthetic PNG failure'):
            api.analyze('DOE', 'doe_binary', columns, dict(order=1, main_factor='A', interaction_factor='B'))
    assert not api._dirty and not ws.result_history()
    assert 'binary_analysis_order' not in ws._project['DOE']['meta']
    after = tmp_path / 'after.dexpl'
    ws.save_project(after)
    ws.open_project(after)
    assert predict(2) == pytest.approx(baseline)
    api.analyze('DOE', 'doe_binary', columns, dict(order=1, main_factor='A', interaction_factor='B'))
    assert api._dirty and len(ws.result_history()) == 1
    assert predict(1)[0] == pytest.approx(.4648784355, abs=1e-9)


def test_report_budget_applied_before_adding_history(tmp_path, monkeypatch):
    import project_results

    ws = Workspace()
    ws._add({'A': pd.DataFrame(np.random.default_rng(7732).normal(size=(50, 3)), columns=list('ABC'))})
    ws.analyze('A', 'describe', [0], remember=True)
    path = tmp_path / 'data.dexpl'
    ws.save_project(path)
    api = Desktop(None)
    ws = api._workspace
    ws.open_project(path)
    before = ws.result_history()
    size = len(project_results.report_bytes(ws._result(0)['blocks'], '描述'))
    monkeypatch.setattr(project_results, 'MAX_REPORT_BYTES', size)
    with pytest.raises(ValueError, match='主成分分析.*单报告容量限制'):
        api.analyze('A', 'pca', [0, 1, 2], dict(n_components=2))
    assert not api._dirty and ws.result_history() == before
    ws.save_project(path)
    ws.open_project(path)
    assert ws.result_history() == before and ws._frame('A').shape == (50, 3)


def test_rotatable_snapshot_depends_on_live_record(tmp_path):
    api = Desktop(None)
    ws = api._workspace
    ws._add({'A': pd.DataFrame(dict(X=[0, 1, 0, 1], Y=[0, 0, 1, 1], Z=[1, 2, 3, 4]))})
    api.analyze('A', 'describe', [0], {})
    first = api.analyze('A', 'scatter3d', [0, 1, 2], {})
    assert first['rotatable'] and not api.result_snapshot(0)['rotatable']
    assert api.result_snapshot(1)['rotatable']
    assert api.rotate_result(1, 15, 0) != first['png']
    ws.remove_result(0)
    assert api.result_snapshot(0)['rotatable']
    path = tmp_path / 'rotated.dexpl'
    ws.save_project(path)
    api.analyze('A', 'describe', [0], {})
    assert not api.result_snapshot(0)['rotatable']
    ws.open_project(path)
    assert not api.result_snapshot(0)['rotatable']


@pytest.mark.parametrize('has_layout', [False, True])
@pytest.mark.parametrize('keep_records', [False, True])
def test_clear_graphs_preserves_independent_layout(has_layout, keep_records):
    api = Desktop(None)
    ws = api._workspace
    ws._add({'A': pd.DataFrame(dict(X=range(1, 6), Y=[2, 5, 5, 9, 10]))})
    for _ in range(2):
        api.analyze('A', 'regression_ols', [1, 0], dict(chart='observed'))
    if has_layout:
        ws.configure_layout(None, {'name': 'View'})
        ws.edit_layout_cell('View', 'add', 0, 0)
        png = ws._layout('View')['cells'][0]['png']
    if not keep_records:
        ws.remove_result(1)
        ws.remove_result(0)
    for _ in range(2):
        assert len(api.clear_graphs()) == (2 if keep_records else 0)
        assert all(not record['has_graph'] for record in ws.result_history())
        if has_layout:
            cell = ws._layout('View')['cells'][0]
            assert cell['png'] == png and 'result_id' not in cell


@pytest.mark.parametrize('method, attr', [('scatter3d', '_rotatable_plot'), ('regression_ols', '_pickable_plot')])
@pytest.mark.parametrize('action', ['open', 'delete', 'clear'])
def test_figure_lifetime_follows_owning_record(method, attr, action, tmp_path):
    ws = Workspace()
    ws._add({'A': pd.DataFrame(dict(X=range(1, 6), Y=[2, 5, 5, 9, 10], Z=[1, 3, 2, 4, 7]))})
    path = tmp_path / 'no-plots.dexpl'
    ws.save_project(path)
    ws.analyze('A', 'describe', [0], remember=True)
    if method == 'scatter3d':
        ws.analyze('A', method, [0, 1, 2], remember=True)
    else:
        ws.analyze('A', method, [1, 0], parameters=dict(chart='observed'), remember=True)
    figure = weakref.ref(getattr(ws, attr)[1])
    ws.remove_result(0)
    gc.collect()
    assert figure() is not None
    if action == 'open':
        ws.open_project(path)
    elif action == 'delete':
        ws.remove_result(0)
    else:
        ws.clear_graphs()
    gc.collect()
    assert getattr(ws, attr) is None and figure() is None
