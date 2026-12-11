"""Editable line axes through both real Web Desktop routes."""
from base64 import b64decode
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from line_axes import prepare_curves, render_line
from start_web import Desktop
from worksheet_io import read_project_file
from workspace_api import Workspace


def fresh():
    api = Desktop(None)
    api._workspace._add({'Process': pd.DataFrame({
        'elapsed': [12, 3, 37, 21],
        'Temperature': [71.5, 69, 73, 72],
        'Pressure': [1001, 950, 1052, 1010],
        'Rate': [.14, .18, .13, .11],
        'Batch': ['new', 'old', 'new', 'old'],
    }), 'Other': pd.DataFrame({'Z': [1, 2]})})
    return api


def axes(mode='multiple'):
    return {'mode': mode, 'assignments': {'c1': 1, 'c2': 2, 'c3': 3 if mode == 'multiple' else 2}, 'axes': {
        '1': {'title': 'Temperature', 'unit': '°C', 'min': 60, 'max': 80, 'step': 5},
        '2': {'title': 'Pressure', 'unit': 'kPa', 'min': 900, 'max': 1100, 'step': 50},
        '3': {'title': 'Rate', 'unit': 'm³/s', 'min': .1, 'max': .2, 'step': .025},
    }}


def version(path):
    with zipfile.ZipFile(path) as file:
        return json.loads(file.read('manifest.json'))['version']


def test_numeric_x_for_both_entries_and_exact_rendered_axis_assignments():
    frame = fresh()._workspace._frame('Process')
    settings = axes()
    menu = prepare_curves(frame, 0, [1, 2, 3], settings, menu=True)
    builder = prepare_curves(frame, 0, [1, 2, 3], settings)
    for data, ordered in [(menu, [3, 12, 21, 37]), (builder, [12, 3, 37, 21])]:
        figure = render_line(data)
        assert len(figure.axes) == 3
        assert [axis.get_ylabel() for axis in figure.axes] == [
            'Y1 · Temperature (°C)', 'Y2 · Pressure (kPa)', 'Y3 · Rate (m³/s)']
        assert figure.axes[1].get_ylim() == (900, 1100)
        assert figure.axes[2].get_ylim() == pytest.approx((.1, .2))
        assert np.diff(figure.axes[1].get_yticks()).tolist() == [50] * (len(figure.axes[1].get_yticks()) - 1)
        assert len({axis.spines['right'].get_position() for axis in figure.axes[1:]}) == 2
        for axis in figure.axes:
            np.testing.assert_array_equal(axis.lines[0].get_xdata(), ordered)
        assert figure.axes[0].get_legend() is not None


def test_menu_dual_axes_edits_source_freeze_and_persists(tmp_path):
    api = fresh()
    index = api.create_line_plot('Process', [0, 1, 2, 3], {'legend': True}, axes('dual'))
    workspace = api._workspace
    before = workspace.result_snapshot(index)
    assert before['chart'] is None and before['figure_editable']
    controls = workspace.chart_style_controls(index)
    assert controls['line_series'] == {'c1': 'Temperature', 'c2': 'Pressure', 'c3': 'Rate'}
    assert controls['initial']['line_axes']['assignments'] == {'c1': 1, 'c2': 2, 'c3': 2}
    frozen = workspace._result(index)['chart']['data']['runs']
    workspace.edit_cell('Process', 0, 0, '999')
    options = axes()
    options['assignments'] = {'c1': 3, 'c2': 2, 'c3': 1}
    result = workspace.update_result_figure_style(
        index, '__main__', {'line_axes': options, 'grid': True}, before['result_id'], controls['figure_token'])
    assert result['png'] != before['png']
    assert workspace.result_source(index)['status'] == 'historical'
    assert workspace._result(index)['chart']['data']['runs'] == frozen
    path = tmp_path / 'multi-axis.dexpl'
    workspace.save_project(path)
    assert version(path) == 7
    restored = Workspace()
    restored.open_project(path)
    assert restored.result_snapshot(index)['png'] == result['png']
    assert restored.chart_style_controls(index)['initial']['line_axes'] == options
    controls = restored.chart_style_controls(index)
    options['axes']['2']['unit'] = 'mbar'
    assert restored.update_result_figure_style(
        index, '__main__', {'line_axes': options}, restored.result_snapshot(index)['result_id'],
        controls['figure_token'])['png'] != result['png']


def test_builder_preview_save_equal_and_single_can_add_second_axis(tmp_path):
    api = fresh()
    for mode in ('single', 'dual', 'multiple'):
        selected = [1, 2, 3]
        options = {'line_axes': axes(mode), 'legend': True}
        preview = api.preview_plot_builder('Process', [1, 3], 'line', 0, selected, None, options)
        index = api.save_plot_builder('Process', [0, *selected], {'kind': 'line', **options}, preview,
                                      {'rows': [1, 3], 'x': 0, 'ys': selected, 'group': None})
        snap = api._workspace.result_snapshot(index)
        assert snap['png'] == preview
        current = api._workspace.chart_style_controls(index)
        assert current['initial']['line_axes']['mode'] == mode
        if mode == 'single':
            legacy = api.preview_plot_builder('Process', [1, 3], 'line', 0, selected, None, {'legend': True})
            assert preview == legacy
            updated = api._workspace.update_result_figure_style(index, '__main__', {'line_axes': axes('dual')},
                                                                snap['result_id'], current['figure_token'])
            assert updated['png'] != preview
        assert snap['figure_editable']
    data = api._workspace._result(index)['chart']['data']
    run, = data['runs']
    assert np.frombuffer(b64decode(run['x']), dtype='<f8').tolist() == [3, 37, 21]
    path = tmp_path / 'builder.dexpl'
    api._workspace.save_project(path)
    reopen = Workspace()
    reopen.open_project(path)
    assert reopen.chart_style_controls(index)['initial']['line_axes']['mode'] == 'multiple'


def test_legacy_pngs_and_plain_archives_stay_unchanged(tmp_path):
    api = fresh()
    # Old single-axis path keeps identical PNG; unlike a newly generated Web
    # line, it has no record of the original vectors and is not editable.
    preview = api.preview_plot_builder('Process', None, 'line', 0, [1, 2], None, {})
    old_builder = api.save_plot_builder('Process', [0, 1, 2], {'kind': 'line'}, preview)
    assert not api._workspace.result_snapshot(old_builder)['figure_editable']
    legacy_menu = api._workspace.analyze('Process', 'line', [0, 1], remember=True)['png']
    index = api.create_line_plot('Process', [0, 1], {}, {'mode': 'single'})
    assert api._workspace.result_snapshot(index)['png'] == legacy_menu

    legacy = fresh()
    legacy.save_plot_builder('Process', [0, 1, 2], {'kind': 'line'}, preview)
    path = tmp_path / 'legacy.dexpl'
    legacy._workspace.save_project(path)
    assert version(path) == 1
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened.result_snapshot(0)['png'] == preview
    assert not reopened.result_snapshot(0)['figure_editable']


def test_reject_invalid_axes_atomically_and_preserve_layout_target():
    api = fresh()
    ws = api._workspace
    index = api.create_line_plot('Process', [0, 1, 2, 3], {}, axes())
    before = ws.result_snapshot(index)
    info = ws.chart_style_controls(index)
    layout = ws.configure_layout(None, {'name': 'Line pane'})
    ws.edit_layout_cell(layout, 'add', 0, index)
    frozen_copy = ws._layout(layout)['cells'][0].copy()
    bad = axes()
    bad['axes']['2']['step'] = .00001
    with pytest.raises(ValueError, match='刻度过密'):
        ws.update_result_figure_style(index, '__main__', {'line_axes': bad},
                                      before['result_id'], info['figure_token'])
    with pytest.raises(ValueError, match='当前图形已更改'):
        ws.update_result_figure_style(index, '__main__', {'line_axes': axes('dual')},
                                      before['result_id'], 'wrong-figure')
    assert ws.result_snapshot(index)['png'] == before['png']
    assert ws.chart_style_controls(index)['initial']['line_axes'] == info['initial']['line_axes']
    assert ws._layout(layout)['cells'][0] == frozen_copy
    updated = ws.update_result_figure_style(index, '__main__', {'line_axes': axes('dual')},
                                           before['result_id'], info['figure_token'])
    assert ws._layout(layout)['cells'][0]['png'] == b64decode(updated['png'])
    assert ws._layout(layout)['cells'][0]['png'] != frozen_copy['png']


def test_new_editable_line_cannot_be_mislabeled_as_legacy_archive(tmp_path):
    api = fresh()
    api.create_line_plot('Process', [0, 1, 2, 3], {}, axes())
    complete = tmp_path / 'line.dexpl'
    downgraded = tmp_path / 'mislabeled.dexpl'
    api._workspace.save_project(complete)
    with zipfile.ZipFile(complete) as source, zipfile.ZipFile(downgraded, 'w') as target:
        for name in source.namelist():
            content = source.read(name)
            if name == 'manifest.json':
                manifest = json.loads(content)
                manifest['version'] = 6
                content = json.dumps(manifest).encode()
            target.writestr(name, content)
    with pytest.raises(ValueError, match='不支持可编辑折线图'):
        read_project_file(downgraded)


def test_irregular_and_grouped_data_uses_real_x_and_same_variable_axis():
    api = fresh()
    frame = api._workspace._frame('Process')
    date_frame = frame.assign(elapsed=pd.to_datetime(['2026-01-02', '2026-03-17', '2026-01-19', '2026-02-05']))
    chart = prepare_curves(date_frame, 0, [1, 2, 3], axes(), group=4)
    assert chart['dated'] and len(chart['runs']) == 2
    rendered = render_line(chart)
    assert [len(a.lines) for a in rendered.axes] == [2, 2, 2]
    assert 'new · Temperature · Y1' in [line.get_label() for line in rendered.axes[0].lines]


def test_changing_old_style_single_menu_axes_preserves_drawn_confidence_band():
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'x': [1, 1, 1, 2, 2, 2], 'Y': [1, 3, 5, 4, 6, 11]})})
    index = ws.create_line_result('D', [0, 1], {}, {'mode': 'single'})
    data = ws._result(index)['chart']['data']
    assert data['bands']
    figure = render_line(data, display={'xlabel': 'renamed'})
    retained, = figure.axes[0].collections
    assert len(retained.get_paths()[0].vertices) == len(
        np.frombuffer(b64decode(data['bands'][0]['vertices']), dtype='<f8').reshape(-1, 2)) + 1
