"""Display-only process guides on the actual, frozen time and line curves."""
from base64 import b64decode
from copy import deepcopy
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from line_axes import prepare_curves, render_line
from line_guides import guide_info, with_guides
from project_results import read_chart
from start_web import Desktop
from workspace_api import Workspace


def fresh():
    api = Desktop(None)
    api._workspace._add({'A': pd.DataFrame({
        'X': range(1, 8), 'T': [1., 2., 3., None, 10., 20., 30.],
        'P': [980, 1000, 990, 1005, 990, 1010, 1020], 'Q': np.arange(7.) + 15,
        'Time': pd.Timestamp('2026-01-01') + pd.to_timedelta([0, 1, 2, 11, 12, 13, 14], unit='min'),
    })})
    return api


def values(text):
    return np.frombuffer(b64decode(text), dtype='<f8')


def specs(key):
    return {'axes': {'1': {'target': 0, 'lower': -2, 'upper': 32, 'band': True}},
            'averages': {key: {'window': 3}}}


@pytest.mark.parametrize('mode', ['trend', 'line', 'line_wide', 'builder'])
def test_preview_create_saved_edit_layout_and_archive(tmp_path, mode):
    api = fresh()
    ws = api._workspace
    original = ws._frame('A').copy()
    settings = {'mode': 'single'}
    request = dict(mode=mode, name='A', columns=[0, 1], settings=settings,
                   x=0, ys=[1], rows=None, group=None, options={})
    if mode == 'trend':
        request.update(columns=[1], options={'sample_order': True})
    if mode == 'builder':
        request['options']['line_axes'] = settings
    key = '0' if mode == 'trend' else '0:c1'
    config = specs(key)
    preview = api.preview_line_guides(request, config)
    assert not api._dirty and not ws.result_history()
    assert preview['curves'] == [dict(key=key, name='T', axis=1, reason='')]
    options = dict(request['options'], line_guides=config)
    if mode == 'trend':
        i = api.create_time_trend('A', [1], options)
    elif mode == 'line':
        i = api.create_line_plot('A', [0, 1], options, settings)
    elif mode == 'line_wide':
        i = api.analyze('A', mode, [0, 1], options)['result_index']
    else:
        assert api.preview_plot_builder('A', None, 'line', 0, [1], None, options) == preview['png']
        i = api.save_plot_builder('A', [0, 1], dict(kind='line', **options), preview['png'], request)
    pd.testing.assert_frame_equal(original, ws._frame('A'))
    old = ws.result_snapshot(i)
    assert old['png'] == preview['png']
    chart = ws._result(i)['chart']
    np.testing.assert_allclose(values(chart['data']['guide_means'][key]), [np.nan, np.nan, 2, np.nan, np.nan, np.nan, 20])
    with pytest.raises(ValueError, match='工程版本'):
        read_chart(deepcopy(chart), version=8)
    bad = deepcopy(chart)
    bad['data']['guide_means'][key] = 'AAAA'
    with pytest.raises(ValueError, match='无效'):
        read_chart(bad)
    info = ws.chart_style_controls(i)
    assert info['initial']['line_guides'] == config
    panel = ws.configure_layout(None, {'name': 'panel'})
    ws.edit_layout_cell(panel, 'add', 0, i)
    ws.edit_cell('A', 0, 1, '999')
    target = dict(mode='saved', index=i, result_id=old['result_id'], figure_token=info['figure_token'], style={})
    with pytest.raises(ValueError, match='已更改'):
        api.preview_line_guides(dict(target, figure_token='stale'), config)
    with pytest.raises(ValueError, match='已变化'):
        api.preview_line_guides(dict(target, result_id='stale'), config)
    config['averages'][key]['window'] = 2
    preview = api.preview_line_guides(target, config)
    assert old['png'] == ws.result_snapshot(i)['png']
    assert ws.chart_style_controls(i)['initial']['line_guides']['averages'][key]['window'] == 3
    update = ws.update_result_figure_style(i, '__main__', {'line_guides': config},
                                           old['result_id'], info['figure_token'])
    assert update['png'] == preview['png'] and update['png'] != old['png']
    assert ws._layout(panel)['cells'][0]['png'] == b64decode(update['png'])
    means = ws._result(i)['chart']['data']['guide_means']
    np.testing.assert_allclose(values(means[key]), [np.nan, 1.5, 2.5, np.nan, np.nan, 15, 25])
    file = tmp_path / 'guided.dexpl'
    ws.save_project(file)
    with ZipFile(file) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 9
    restored = Workspace()
    restored.open_project(file)
    assert restored.result_snapshot(i)['png'] == preview['png']
    assert restored.chart_style_controls(i)['initial']['line_guides'] == config
    assert restored._result(i)['chart']['data']['guide_means'] == means
    restored.update_chart_style(i, {'line_guides': {}})
    assert 'line_guides' not in restored.chart_style_controls(i)['initial']
    restored.save_project(file)
    with ZipFile(file) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] < 9


@pytest.mark.parametrize('mode', ['trend', 'line', 'line_wide', 'builder'])
def test_no_guides_preview_matches_ordinary_figure(mode):
    api = fresh()
    ws = api._workspace
    request = dict(mode=mode, name='A', columns=[0, 1], settings={'mode': 'single'},
                   x=0, ys=[1], rows=None, group=None, options={})
    if mode == 'trend':
        request.update(columns=[1], options={'sample_order': True})
        idx = api.create_time_trend('A', [1], request['options'])
    elif mode == 'line':
        idx = api.create_line_plot('A', [0, 1], {}, request['settings'])
    elif mode == 'line_wide':
        idx = api.analyze('A', mode, [0, 1], {})['result_index']
    else:
        request['options']['line_axes'] = request['settings']
        image = api.preview_plot_builder('A', None, 'line', 0, [1], None, request['options'])
        idx = api.save_plot_builder('A', [0, 1], dict(kind='line', **request['options']), image, request)
    preview = api.preview_line_guides(request, {})
    assert preview['png'] == ws.result_snapshot(idx)['png']
    assert 'line_guides' not in ws._result(idx)['chart']['data']


def test_sparse_time_axes_sorted_real_gaps_and_source_rows():
    ws = fresh()._workspace
    shuffled = ws._frame('A').iloc[[2, 1, 0, 3, 5, 4, 6]].reset_index(drop=True)
    ws._add({'B': shuffled})
    trend = ws.time_trend_data('B', [1, 2, 3], dict(time_column='Time', mode='多 Y 轴', assignments='{"P":3}'))
    assert trend['axis_ids'] == [1, 3] and [s['axis'] for s in trend['series']] == [0, 1, 0]
    assert np.frombuffer(b64decode(trend['source_rows']), dtype='<u4').tolist() == [3, 2, 1, 4, 6, 5, 7]
    assert guide_info(trend)['axes'] == {'1': 'T, Q', '3': 'P'}
    specs = dict(axes={'1': dict(lower=-50), '3': dict(upper=2000)}, averages={'2': dict(window=3, gap=1)})
    fig, data = ws._guided_figure(trend, specs, {'y_min': -5, 'legend': False})
    np.testing.assert_allclose(values(data['guide_means']['2']), [np.nan, np.nan, 16, np.nan, np.nan, 19, 20])
    assert fig.axes[0].get_ylim()[0] == -5 and fig.axes[1].get_ylim()[1] >= 2000
    assert not any(ax.get_legend() for ax in fig.axes)
    assert len(fig.axes[0].lines) == 4 and len(fig.axes[1].lines) == 2
    assert trend['data'] == data['data'] and 'guide_means' not in trend
    assert fig.axes[0].lines[-1].get_color() != fig.axes[1].lines[-1].get_color()
    assert fig.axes[0].get_ylabel().startswith('Y1 · ') and fig.axes[1].get_ylabel().startswith('Y3 · ')
    frame = ws._frame('A')
    line = prepare_curves(frame, 4, [3], {})
    check = with_guides(line, {'averages': {'0:c3': dict(window=3, gap=1)}})
    np.testing.assert_allclose(values(check['guide_means']['0:c3']), values(data['guide_means']['2']))
    unbounded = with_guides(line, {'averages': {'0:c3': dict(window=3)}})
    np.testing.assert_allclose(values(unbounded['guide_means']['0:c3']), [np.nan, np.nan, 16, 17, 18, 19, 20])


def test_repeated_x_menu_means_and_stable_bands_builder_order_and_group_identity():
    ws = Workspace()
    frame = pd.DataFrame({'X': np.repeat([3., 1., 2., np.nan], 12),
                          'Y': np.arange(48.), 'batch': ['a', 'b'] * 24})
    ws._add({'D': frame})
    request = dict(mode='line', name='D', columns=[0, 1], settings={'mode': 'single'}, options={})
    config = {'averages': {'0:c1': {'window': 2}}}
    preview = ws.preview_line_guides(request, config)
    idx = ws.create_line_result('D', [0, 1], {'line_guides': config}, request['settings'])
    data = ws._result(idx)['chart']['data']
    assert ws.result_snapshot(idx)['png'] == preview['png'] and data['bands']
    np.testing.assert_allclose(values(data['guide_means']['0:c1']), [np.nan, 23.5, 17.5])
    by_group = prepare_curves(frame, 0, [1], {}, group=2, menu=True)
    chosen = with_guides(by_group, {'averages': {'1:c1': {'window': 2}}})
    assert set(chosen['guide_means']) == {'1:c1'}
    assert render_line(chosen).axes[0].lines[-1].get_label().startswith('b · Y')
    for x in ([2, 1, 3], [1, 2, 2], ['a', 'b', 'c'], [False, True, False]):
        row_order = prepare_curves(pd.DataFrame(dict(X=x, Y=[2, 3, 4])), 0, [1], {})
        assert guide_info(row_order)['curves'][0]['reason']
        with pytest.raises(ValueError):
            with_guides(row_order, config)
        assert with_guides(row_order, {'axes': {'1': {'target': 0}}})['line_guides']


def test_physical_axes_allow_shared_series_and_honor_user_bounds_after_reassignment():
    frame = fresh()._workspace._frame('A')
    raw = prepare_curves(frame, 0, [1, 2, 3], {'mode': 'multiple', 'assignments': {'c1': 1, 'c2': 3, 'c3': 1}})
    config = specs('0:c1')
    config['axes']['3'] = dict(upper=3000)
    data = with_guides(raw, config)
    a, b = render_line(data).axes
    assert len(a.patches) == 1 and len(b.patches) == 0
    assert a.get_ylim()[0] < -2 and a.get_ylim()[1] > 32 and b.get_ylim()[1] > 3000
    settings = {'mode': 'multiple', 'assignments': {'c1': 3, 'c2': 1, 'c3': 3},
                'axes': {'1': {'max': 1100}, '3': {'min': 5, 'max': 35}}}
    moved = with_guides(prepare_curves(frame, 0, [1, 2, 3], settings), config)
    a, b = render_line(moved).axes
    assert a.get_ylim()[1] == 1100 and b.get_ylim() == (5, 35)
    assert any('T · Y3 · MA(3)' == line.get_label() for line in b.lines)
    assert any('Y1 目标 0' == line.get_label() for line in a.lines)
    assert len(a.patches) == 1 and len(b.patches) == 0


@pytest.mark.parametrize('axis,average,options,reason', [
    ({'lower': 1, 'upper': -1}, None, {}, '小于'),
    ({'lower': 0, 'band': True}, None, {}, '同时填写'),
    ({'target': 0}, None, {'logy': True}, '正数'),
    ({'upper': -1}, None, {'logy': True}, '正数'),
    ({'target': 400}, None, {'ystep': 1}, '刻度过密'),
    ({'target': 10}, None, {'xmin': 5, 'xmax': 3}, '小于'),
    (None, {'window': 1}, {}, '至少 2'),
    (None, {'window': 2.5}, {}, '整数'),
    (None, {'window': 4}, {}, '连续窗口'),
    (None, {'window': 9}, {}, '超过'),
    (None, {'window': 2, 'gap': 1}, {}, '日期时间'),
])
def test_invalid_settings_never_record_or_dirty_sheet(axis, average, options, reason):
    api = fresh()
    config = {'axes': {'1': axis}} if axis else {'averages': {'0:c1': average}}
    request = dict(mode='builder', name='A', x=0, ys=[1], options=dict(line_axes={'mode': 'single'}, **options))
    result = api.preview_line_guides(request, config)
    assert reason in result['error'] and 'png' not in result
    with pytest.raises(ValueError, match=reason):
        api.preview_plot_builder('A', None, 'line', 0, [1], None, dict(request['options'], line_guides=config))
    assert not api._dirty and not api._workspace.result_history()


@pytest.mark.parametrize('categorical', [False, True])
def test_menu_excludes_empty_keys_from_both_the_original_and_frozen_curves(categorical):
    ws = Workspace()
    invalid = [None, np.nan, pd.NA, '', '   ', '\t']
    x = ['a', 'b', 'c', *invalid] if categorical else [1, 2, 3] * 3
    frame = pd.DataFrame({'X': x, 'Y': [1, 2, 3] + [1000] * 6})
    if not categorical:
        frame['G'] = ['A'] * 3 + invalid
    ws._add({'D': frame})
    selected = list(range(len(frame.columns)))
    initial = ws.create_line_result('D', selected, {}, {'mode': 'single'})
    config = {'axes': {'1': {'target': 0}}}
    current = ws.create_line_result('D', selected, {'line_guides': config}, {'mode': 'single'})
    for idx in (initial, current):
        data = ws._result(idx)['chart']['data']
        assert data['count'] == 3 and len(data['runs']) == 1
        assert data['labels'] == (['a', 'b', 'c'] if categorical else [])
        assert ws.result_snapshot(idx)['report'][0]['text'].strip() == '有效观测数：3'
        line = render_line(data).axes[0].lines[0]
        np.testing.assert_array_equal(line.get_ydata(), [1, 2, 3])
    edited = ws.update_chart_style(initial, {'line_guides': config})
    assert edited['png'] == ws.result_snapshot(current)['png']


def test_menu_joins_visible_points_but_average_resets_at_missing_y():
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'X': [1, 2, 3, 4, 5], 'Y': [2, None, 4, None, 3]})})
    config = {'axes': {'1': {'target': 1}}}
    index = ws.create_line_result('D', [0, 1], {'line_guides': config}, {'mode': 'single'})
    data = ws._result(index)['chart']['data']
    line = render_line(data).axes[0].lines[0]
    assert list(line.get_xdata()) == [1, 3, 5] and list(line.get_ydata()) == [2, 4, 3]
    assert [code for _, code in line.get_path().iter_segments()] == [1, 2, 2]
    with pytest.raises(ValueError, match='没有完整'):
        with_guides(data, {'averages': {'0:c1': {'window': 2}}})
    data = fresh()._workspace
    idx = data.create_line_result('A', [0, 1], {'line_guides': specs('0:c1')}, {'mode': 'single'})
    original, average, *_ = render_line(data._result(idx)['chart']['data']).axes[0].lines
    assert list(original.get_xdata()) == [1, 2, 3, 5, 6, 7]
    assert list(average.get_xdata()) == list(range(1, 8))
    np.testing.assert_allclose(average.get_ydata(), [np.nan, np.nan, 2, np.nan, np.nan, np.nan, 20])


@pytest.mark.parametrize('first,second,legend', [(3, 2, True), ('3', '2', False),
                                                (True, False, False), (1, '1', True),
                                                (True, 1, True), ('False', False, False)])
def test_menu_keeps_real_hue_mapping_and_matching_confidence_bands(tmp_path, first, second, legend):
    from matplotlib.colors import to_hex

    ws = Workspace()
    ws._add({'D': pd.DataFrame({'X': np.tile(np.repeat([1, 2, 3], 4), 2),
                                'Y': [*range(100, 112), *range(12)], 'G': [first] * 12 + [second] * 12})})
    args = ('D', [0, 1, 2], {'legend': legend}, {'mode': 'single'})
    baseline, _ = ws._analyze(args[0], 'line', args[1], args[2])
    original = baseline[0].axes[0]

    def identities(ax):
        return {int(line.get_ydata()[0] > 50): to_hex(line.get_color()) for line in ax.lines
                if len(line.get_ydata()) == 3}

    def ribbons(ax):
        return {int(p.get_paths()[0].vertices[0, 1] > 50): to_hex(p.get_facecolor()[0]) for p in ax.collections
                if p.get_paths()}

    expected = identities(original)
    assert len(expected) == 2 and ribbons(original) == expected
    idx = ws.create_line_result(*args)
    ws.update_chart_style(idx, {'line_guides': {'axes': {'1': {'target': 0}}}})
    saved = tmp_path / 'grouped.dexpl'
    ws.save_project(saved)
    ws.open_project(saved)
    data = ws._result(idx)['chart']['data']
    assert len({run['label'] for run in data['runs']}) == 2
    chart = render_line(data).axes[0]
    assert identities(chart) == expected == ribbons(chart)
    assert (chart.get_legend() is not None) == legend


@pytest.mark.parametrize('flag,other,labels', [
    (True, 1, ['True', '1']), (False, 0, ['False', '0']),
    (True, 'True', ['True（布尔）', 'True（文本）']),
    (False, 'False', ['False（布尔）', 'False（文本）']),
])
def test_menu_and_builder_keep_boolean_groups_separate_in_averages(flag, other, labels):
    ws = Workspace()
    frame = pd.DataFrame({'X': [1, 2, 3] * 2, 'Y': [1, 2, 3, 10, 20, 30],
                          'G': pd.Series([flag] * 3 + [other] * 3, dtype=object),
                          'Z': [5, 6, 7] * 2, 'Batch': ['A'] * 6})
    ws._add({'D': frame})
    single = {'mode': 'single'}
    original, _ = ws._analyze('D', 'line', [0, 1, 2], {})
    assert [t.get_text() for t in original[0].axes[0].legend_.texts] == labels
    assert list(map(type, original[1]['groups'])) == [bool, type(other)]
    config = {'averages': {'0:c1': {'window': 2}, '1:c1': {'window': 2}}}
    idx = ws.create_line_result('D', [0, 1, 2], {'line_guides': config}, single)

    def builder(**options):
        axes = options.setdefault('line_axes', single)
        return ws._plot_builder_result('D', None, 'line', 0, [1] if axes == single else [1, 3], 2, options)

    plotted, plain = builder()
    assert [t.get_text() for t in plotted.axes[0].legend_.texts] == [f'{label} · Y' for label in labels]
    assert [run['label'] for run in plain['runs']] == labels
    for data in (ws._result(idx)['chart']['data'], builder(line_guides=config)[1],
                 builder(line_axes={'mode': 'dual', 'assignments': {'c1': 1, 'c3': 2}},
                         group2=4, line_guides=config)[1]):
        first, second = data['runs']
        assert first['label'] != second['label']
        np.testing.assert_array_equal(values(first['values']['c1']), [1, 2, 3])
        np.testing.assert_array_equal(values(second['values']['c1']), [10, 20, 30])
        np.testing.assert_allclose(values(data['guide_means']['0:c1']), [np.nan, 1.5, 2.5])
        np.testing.assert_allclose(values(data['guide_means']['1:c1']), [np.nan, 15, 25])
    grouped, means = builder(group_mean=True)
    assert means['labels'] == labels
    np.testing.assert_array_equal(grouped.axes[0].lines[0].get_ydata(), [2, 20])
    np.testing.assert_array_equal(values(means['runs'][0]['values']['c1']), [2, 20])


def test_v8_recovers_sparse_trend_ids_only_for_consistent_frozen_series(tmp_path):
    ws = fresh()._workspace
    mappings = ['{"T":1,"Q":1,"P":3}', '{"T":1,"Q":3,"P":3}', '{"P":3}', 'bad json',
                '{"T":true,"Q":1,"P":3}', '{"T":3,"Q":3,"P":1}']
    for mapping in mappings:
        idx = ws.create_time_trend_result('A', [1, 3, 2], dict(sample_order=True, mode='多 Y 轴', assignments=mappings[0]))
        record = ws._result(idx)
        assert record['chart']['data'].pop('axis_ids') == [1, 3]
        record['parameters']['assignments'] = mapping
    # An editable scatter makes the same archive use the previous v8 format.
    ws.create_scatter_result('A', 0, 3, None, {'trendlines': {'0': {'kind': 'linear', 'equation': True, 'rsquared': True}}})
    path = tmp_path / 'legacy.dexpl'
    ws.save_project(path)
    with ZipFile(path) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 8
    ws.open_project(path)
    for i in range(len(mappings)):
        data = ws._result(i)['chart']['data']
        if i:
            assert 'axis_ids' not in data and set(guide_info(data)['axes']) == {'1', '2'}
        else:
            assert data['axis_ids'] == [1, 3] and guide_info(data)['axes']['3'] == 'P'
    updated = ws.update_chart_style(0, {'line_guides': {'axes': {'3': {'target': 970}}}})
    assert updated['chart']['data']['axis_ids'] == [1, 3]
    ws.save_project(path)
    ws.open_project(path)
    assert ws.result_snapshot(0)['png'] == updated['png']
    assert ws.chart_style_controls(0)['initial']['line_guides']['axes'] == {'3': {'target': 970}}


def test_wide_line_freezes_original_order_means_gaps_and_confidence_bands(tmp_path):
    api = Desktop(None)
    ws = api._workspace
    original = pd.DataFrame({
        'T': [1, 2, 4, 6, None, 10, 20, 30, 999],
        'Values': ['1', '2', '2', '3', '4', '5', '6', '7', 'bad'],
        'P': [11, 12, 14, 16, 18, 20, 22, 24, 999],
        'unused': [None] * 9,
    })
    ws._add({'A': original.copy(), 'B': pd.DataFrame({'x': [1]})})
    cols = [1, 2, 3, 0]
    options = dict(palette='muted', ylabel='读数', y_min=-5, y_max=40)
    request = dict(mode='line_wide', name='A', columns=cols, options=options)
    config = specs('0:c0')
    config['averages']['0:c2'] = {'window': 2}
    baseline = ws.analyze('A', 'line_wide', cols, parameters=options, remember=True)
    assert baseline['statistics'] == dict(valid_count=15, groups=['P', 'T'])
    assert baseline['png'] == api.preview_line_guides(request, {})['png']
    with pytest.raises(ValueError, match='曲线已变化'):
        api.analyze('A', 'line_wide', cols, dict(options, line_guides=specs('0:c3')))
    assert len(ws.result_history()) == 1
    preview = api.preview_line_guides(request, config)
    assert [(c['key'], c['name']) for c in preview['curves']] == [('0:c2', 'P'), ('0:c0', 'T')]
    result = api.analyze('A', 'line_wide', cols, dict(options, line_guides=config))
    assert result['png'] == preview['png'] != baseline['png']
    assert result['figure_editable']
    pd.testing.assert_frame_equal(ws._frame('A'), original)
    i = result['result_index']
    frozen = ws._result(i)['chart']['data']
    assert frozen['xlabel'] == 'Values'
    assert frozen['settings']['axes']['1']['title'] == '读数'
    run, = frozen['runs']
    assert list(run['values']) == ['c2', 'c0']
    np.testing.assert_array_equal(values(run['x']), np.arange(1, 8))
    np.testing.assert_allclose(values(run['values']['c0']), [1, 3, 6, np.nan, 10, 20, 30])
    np.testing.assert_allclose(values(frozen['guide_means']['0:c0']),
                               [np.nan, np.nan, 10/3, np.nan, np.nan, np.nan, 20])
    np.testing.assert_allclose(values(frozen['guide_means']['0:c2']), [np.nan, 12, 14.5, 17, 19, 21, 23])
    assert [band['series'] for band in frozen['bands']] == ['c2', 'c0']
    ax, = render_line(frozen).axes
    assert ax.get_ylim() == (-5, 40)
    np.testing.assert_array_equal(ax.lines[1].get_xdata(), [1, 2, 3, 5, 6, 7])
    ws.remove_dataset('A')
    project = tmp_path / 'wide.dexpl'
    ws.save_project(project)
    restored = Workspace()
    restored.open_project(project)
    assert restored.result_snapshot(i)['png'] == result['png']
    assert restored._result(i)['chart']['data']['guide_means'] == frozen['guide_means']
    settings = dict(mode='dual', assignments={'c2': 2, 'c0': 1})
    restored.update_chart_style(i, {'line_axes': settings})
    left, right = render_line(restored._result(i)['chart']['data']).axes
    assert len(left.collections) == len(right.collections) == 1
    for axis in (left, right):
        np.testing.assert_allclose(axis.collections[0].get_facecolor()[0, :3], axis.lines[0].get_color())
    assert restored.result_snapshot(0)['png'] == baseline['png']
    restored.export_result(i, tmp_path / 'wide.png')
    assert (tmp_path / 'wide.png').read_bytes() == restored._result(i)['png']
    restored.export_project_graphs(tmp_path / 'wide.pdf')
    assert (tmp_path / 'wide.pdf').read_bytes().startswith(b'%PDF')
