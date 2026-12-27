"""Result provenance is a UI hint, not part of the project format."""

from types import SimpleNamespace
from zipfile import ZipFile

import pandas as pd
import pytest

from start_web import Desktop
from workspace_api import Workspace


def _workspace():
    workspace = Workspace()
    workspace._add({'Source': pd.DataFrame({'x': [101, 102, 103, 104, 105, 106],
                                         'y': [4, 1, 7, 8, 6, 9]})})
    return workspace


@pytest.mark.parametrize('kind', ['scatter', 'trend'])
def test_plot_selection_preserves_source_and_checks_snapshot(kind):
    desktop = Desktop(None)
    desktop._workspace = ws = _workspace()
    if kind == 'scatter':
        ws.edit_cell('Source', 2, 1, '')
        index = ws.create_scatter_result('Source', 0, 1)
    else:
        index = ws.create_time_trend_result('Source', [1], {'sample_order': True})
    original = ws._frame('Source').copy()
    result = ws.result_snapshot(index)
    source = dict(kind='chart', id=result['result_id'], index=index,
                  snapshot=result['chart']['data']['source_snapshot'])
    target = desktop.plot_rows_to_sheet(source, [4, 2, 2], True)['name']
    selected = desktop.plot_rows_to_sheet(source, [4, 2, 2], False)['name']
    pd.testing.assert_frame_equal(ws._frame(selected).reset_index(drop=True),
                                  original.iloc[[1, 3]].reset_index(drop=True))
    all_rows = desktop.plot_rows_to_sheet(source, list(range(1, 7)), False)['name']
    pd.testing.assert_frame_equal(ws._frame(all_rows), original)
    pd.testing.assert_frame_equal(ws._frame('Source'), original)
    pd.testing.assert_frame_equal(ws._frame(target).reset_index(drop=True),
                                  original.iloc[[0, 2, 4, 5]].reset_index(drop=True))
    assert ws.result_snapshot(index) == result
    for rows in ([], [1, 7], list(range(1, 7))):
        with pytest.raises(ValueError):
            desktop.plot_rows_to_sheet(source, rows, True)
    ws.edit_cell('Source', 0, 0, '97')
    with pytest.raises(ValueError, match='来源工作表已更改'):
        desktop.plot_rows_to_sheet(source, [1], False)


def test_regression_region_uses_display_coordinates():
    ws = _workspace()
    result = ws.analyze('Source', 'regression_ols', [1, 0], parameters={'chart': 'observed'}, remember=True)
    _, figure, _, _ = ws._pickable_plot
    axis = figure.axes[0]
    x, y = axis.transData.transform(axis.collections[0].get_offsets()[1])
    width, height = figure.canvas.get_width_height()
    x, y = x / width, 1 - y / height
    source = dict(kind='image', index=result['result_index'], id=result['result_id'])
    region = ws.plot_region_rows(source['index'], source['id'], [x-.001, y-.001, x+.001, y+.001])
    assert region['rows'] == [2]
    target = ws.plot_rows_to_sheet(dict(source, snapshot=region['snapshot']), region['rows'], exclude=True)
    assert ws._frame(target).x.tolist() == [101, 103, 104, 105, 106]


def test_result_source_follows_real_worksheet_edits_and_rename(tmp_path):
    desktop = Desktop(None)
    desktop._workspace = workspace = _workspace()
    index = workspace.analyze('Source', 't_test', [0], remember=True)['result_index']

    assert desktop.result_source(index) == {'label': 'Source', 'status': 'current'}
    workspace.edit_cell('Source', 0, 0, '97')
    assert desktop.result_source(index)['status'] == 'historical'
    assert workspace.edit_history('Source')
    assert desktop.result_source(index)['status'] == 'current'
    workspace.rename_dataset('Source', 'Renamed')
    assert desktop.result_source(index) == {'label': 'Renamed', 'status': 'current'}

    path = tmp_path / 'unchanged-contract.dexpl'
    workspace.save_project(path)
    with ZipFile(path) as archive:
        assert b'_source_frame' not in archive.read('manifest.json')
    workspace.open_project(path)
    assert desktop.result_source(index) == {'label': 'Renamed', 'status': 'unknown'}
    workspace.remove_dataset('Renamed')
    workspace._add({'Renamed': pd.DataFrame({'x': [1]})})
    assert desktop.result_source(index) == {'label': 'Renamed', 'status': 'missing'}


def test_saved_chart_is_unknown_without_session_provenance(tmp_path, monkeypatch):
    import workspace_api

    workspace = _workspace()
    index = workspace.create_scatter_result('Source', 0, 1)
    assert workspace.result_source(index)['status'] == 'current'
    workspace.edit_cell('Source', 0, 0, '97')
    assert workspace.result_source(index)['status'] == 'historical'
    path = tmp_path / 'scatter.dexpl'
    workspace.save_project(path)
    workspace.open_project(path)

    def unexpected_hash(*args):
        pytest.fail('a provenance label must not hash the entire worksheet')

    monkeypatch.setattr(workspace_api, 'snapshot_id', unexpected_hash)
    assert workspace.result_source(index)['status'] == 'unknown'


@pytest.mark.parametrize('edit_source, expected', [(False, 'current'), (True, 'historical')])
def test_current_filter_does_not_mask_known_original_source(edit_source, expected):
    desktop = Desktop(None)
    desktop._workspace = _workspace()
    index = desktop.analyze('Source', 't_test', [0], {})['result_index']
    if edit_source:
        desktop.edit_cell('Source', 0, 0, '97')
    assert desktop.result_source(index)['status'] == expected
    datasets = desktop.filter_sheet('Source', 0, '104', '≥')
    assert datasets[0]['filtered'] and datasets[0]['rows'] == 3
    assert desktop.result_source(index)['status'] == expected


def test_filtered_analysis_does_not_claim_current_source():
    desktop = Desktop(None)
    desktop._workspace = _workspace()
    datasets = desktop.filter_sheet('Source', 0, '104', '≥')
    assert datasets[0]['filtered'] and datasets[0]['rows'] == 3
    index = desktop.analyze('Source', 't_test', [0], {})['result_index']
    assert desktop.result_source(index)['status'] == 'unknown'
    desktop.filter_sheet('Source', 0, '')
    assert desktop.result_source(index)['status'] == 'unknown'


def test_removed_prediction_target_cannot_restore_single_source_status():
    desktop = Desktop(None)
    desktop._workspace = workspace = _workspace()
    desktop._window = SimpleNamespace(create_confirmation_dialog=lambda *_: True)
    workspace._add({'Prediction': pd.DataFrame({'x': [102, 104, 105]})})
    independent = desktop.analyze('Source', 't_test', [0], {})['result_index']
    regression = desktop.analyze('Source', 'regression_ols', [1, 0], {'chart': 'observed'})['result_index']
    assert desktop.result_source(regression)['status'] == 'current'
    with pytest.raises(ValueError, match='找不到工作表'):
        desktop.update_regression_result(regression, 'prediction', 'NotFound')
    assert desktop.result_source(regression)['status'] == 'current'

    predicted = desktop.update_regression_result(regression, 'prediction', 'Prediction')
    assert predicted['prediction_sheet'] == 'Prediction'
    assert desktop.result_source(regression)['status'] == 'unknown'
    desktop.remove_sheet('Prediction')
    remaining = desktop.result_snapshot(regression)
    assert 'prediction_sheet' not in remaining and remaining['report'] == predicted['report']
    assert desktop.result_source(regression)['status'] == 'unknown'
    assert desktop.result_source(independent)['status'] == 'current'


def test_t_test_browser_payload_has_raw_probability_for_display_only(tmp_path):
    workspace = _workspace()
    result = workspace.analyze('Source', 't_test', [0], remember=True)
    tables = [(position, block) for position, block in enumerate(result['report'])
              if block.get('title') == '检验结果']
    (position, table), = tables
    column = table['headers'].index('p 值')
    observed = table['rows'][0][column]
    from scipy.stats import ttest_1samp

    expected = ttest_1samp([101, 102, 103, 104, 105, 106], popmean=0).pvalue
    assert 0 < observed < .0005 and observed == pytest.approx(expected, rel=1e-12, abs=0)
    assert table['display'][0][column] == '0.000'

    path = tmp_path / 'table.csv'
    workspace.export_result_table(result['result_index'], position, path)
    frame = pd.read_csv(path)
    assert frame.iloc[0, column] == pytest.approx(observed, rel=1e-12, abs=0)
