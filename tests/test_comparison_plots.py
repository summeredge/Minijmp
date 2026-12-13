"""Comparison plots: stable categories, chart heights and exact plotted pairs."""
from base64 import b64decode
from copy import deepcopy
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from comparison_plots import matrix_scatter
from project_results import read_chart
from start_web import Desktop


def desktop(**columns):
    api = Desktop(None)
    api._workspace._add({'D': pd.DataFrame(columns)})
    return api


@pytest.mark.parametrize('horizontal', [False, True])
def test_bar_order_labels_and_split_stacks(horizontal):
    ws = desktop(A=[5, -4, 3, 1, 0], B=[-2, -1, 0, 2, None], C=[11, 4, 2, 5, 8])._workspace
    options = dict(labels='C', horizontal=horizontal, stacked=True, show_value=True, order='value_desc')
    fig, stats, _ = ws._analyze('D', 'bar', [0, 1], options)[0]
    ax = fig.axes[0]
    assert stats['labels'] == ['11', '2', '5', '4']  # first three all sum to three
    assert [t.get_text() for t in ax.texts] == ['5', '3', '1', '-4', '-2', '', '2', '-1']
    second = ax.containers[1]
    assert [p.get_x() if horizontal else p.get_y() for p in second] == [0, 3, 1, -4]
    options.update(order='category_asc', stacked=False)
    assert ws._analyze('D', 'bar', [0, 1], options)[0][1]['labels'] == ['2', '4', '5', '11']


@pytest.mark.parametrize('values', [[0, 0], [-1, 10]])
def test_bad_percentage_does_not_replace_saved_figure(values):
    ws = desktop(A=values)._workspace
    i = ws.analyze('D', 'bar', [0], remember=True)['result_index']
    original = ws.result_snapshot(i)
    with pytest.raises(ValueError, match='百分比'):
        ws.update_chart_style(i, {'distribution_options': {'show_percent': True}})
    assert ws.result_snapshot(i) == original


def test_builder_uses_actual_typed_means_not_counts():
    groups = pd.Series([1, True, '1', 'True', None, '<空>', 1, None], dtype=object)
    ws = desktop(A=[1, 2, 3, 4, None, 6, 7, 20], G=groups)._workspace
    options = dict(group_mean=True, distribution_options=dict(show_percent=True, show_value=True))
    fig, data = ws._plot_builder_result('D', None, 'barh', None, [0], 1, options)
    ax = fig.axes[0]
    assert data['categories'] == ['1（数值）', 'True（布尔）', '1（文本）', 'True（文本）', '<空>（缺失）', '<空>（文本）']
    assert [p.get_width() for p in ax.patches] == [4, 2, 3, 4, 20, 6]
    assert ax.texts[0].get_text() == '4 · 10.26%'  # 4 / (4+2+3+4+20+6)
    assert ax.get_ylabel() == 'G'


@pytest.mark.parametrize('stat,total', [('count', 5), ('probability', 1), ('proportion', 1), ('percent', 100)])
def test_count_group_and_scale_use_all_valid_samples(stat, total):
    ws = desktop(G=[True, 1, '1', 'True', 1, ' ', None, 1], H=['a'] * 4 + ['b', 'b', 'a', None])._workspace
    options = dict(stat=stat, order='value_desc', show_percent=True, show_value=True, stacked=True, legend=True)
    fig, stats, _ = ws._analyze('D', 'count_grouped', [0, 1], options)[0]
    ax = fig.axes[0]
    assert ax.get_xlabel() == 'G' and stats['valid_count'] == 5
    assert [v.get_text() for v in ax.get_xticklabels()] == ['1（数值）', 'True（布尔）', '1（文本）', 'True（文本）']
    assert [v.get_text() for v in ax.get_legend().texts] == ['a', 'b']
    assert [p.get_height() for p in ax.patches] == pytest.approx([total / 5] * 5 + [0] * 3)
    assert ax.containers[1][0].get_y() == pytest.approx(total / 5)
    assert sum(t.get_text().count('%') for t in ax.texts) == 5
    assert stats['frequency']['频数'].sum() == 5


def test_matrix_constant_or_insufficient_points_and_slice_source_rows():
    ws = desktop(X=[0, 1, 2, None, None], Y=[0, None, None, 3, None], Z=[0, 7, 7, 7, 7])._workspace
    fig, data = ws._plot_builder_result('D', [1, 4], 'scatter_matrix', None, [0, 1, 2], None,
                                         dict(distribution_options=dict(show_r=True, show_n=True)))
    for i, n in [(3, 0), (6, 2), (7, 1)]:
        assert fig.axes[i].texts[0].get_text() == f'r=不适用\nn={n}'
    with pytest.raises(ValueError, match='成对有效'):
        matrix_scatter(data, 1, 0)
    points = matrix_scatter(data, 2, 1)
    assert np.frombuffer(b64decode(points['source_rows']), '<u4').tolist() == [4]


@pytest.mark.parametrize('builder', [False, True])
def test_matrix_to_frozen_scatter_and_project_roundtrip(tmp_path, builder):
    api = desktop(X=[1, 2, 3], Y=[1, 2, -3], Z=[7, 8, None])
    ws = api._workspace
    ys = [0, 1, 2]
    options = dict(show_r=True, show_n=True)
    if builder:
        settings = dict(distribution_options=options)
        fig = ws._plot_builder_result('D', None, 'scatter_matrix', None, ys, None, settings)[0]
        png = api.preview_plot_builder('D', None, 'scatter_matrix', None, ys, None, settings)
        i = api.save_plot_builder('D', ys, dict(settings, kind='scatter_matrix'), png,
                                  dict(x=None, ys=ys, group=None, rows=None))
    else:
        fig = ws._analyze('D', 'scatter_matrix', ys, options)[0][0]
        i = ws.analyze('D', 'scatter_matrix', ys, parameters=options, remember=True)['result_index']
    snap = ws.result_snapshot(i)
    matrix = snap['matrix']
    token = matrix['figure_token']
    rid = snap['result_id']
    target = dict(mode='saved', index=i, result_id=rid, figure_token=token)
    assert api.preview_distribution(target, {}) == snap['png']
    ax = fig.axes[3]
    points = [[1, 1], [2, 2]] + ([[3, -3]] if builder else [])
    assert ax.texts[0].get_text() == ('r=-0.75593\nn=3' if builder else 'r=1\nn=2')
    np.testing.assert_array_equal(ax.collections[0].get_offsets(), points)
    assert not fig.axes[4].texts
    with pytest.raises(ValueError, match='非对角'):
        api.matrix_scatter(i, rid, token, 0, 0)
    j = api.matrix_scatter(i, rid, token, 1, 0)
    data = ws.result_snapshot(j)['chart']['data']
    np.testing.assert_array_equal(np.frombuffer(b64decode(data['points']), '<f8').reshape(-1, 2), points)
    assert ws.plot_source_row('D', data['source_snapshot'], 1) == 1
    ws.edit_cell('D', 0, 0, '777')
    with pytest.raises(ValueError, match='已更改'):
        ws.plot_source_row('D', data['source_snapshot'], 1)
    ws._add({'Retained': pd.DataFrame({'x': [0]})})
    ws.remove_dataset('D')
    k = api.matrix_scatter(i, rid, token, 0, 1)
    reverse = ws.result_snapshot(k)['chart']['data']
    assert not reverse.get('source') and (reverse['x_label'], reverse['y_label']) == ('Y', 'X')
    np.testing.assert_array_equal(np.frombuffer(b64decode(reverse['points']), '<f8').reshape(-1, 2),
                                  np.array(points)[:, ::-1])
    style = dict(trendlines={'0': dict(kind='linear', equation=True, rsquared=True)})
    fit = ws.update_chart_style(k, style)['chart']['data']['trendlines']['0']
    assert fit['count'] == len(points) and fit['r2'] == pytest.approx(4 / 7 if builder else 1)
    layout = ws.configure_layout(None, {'name': 'L'})
    ws.edit_layout_cell(layout, 'add', 0, i)
    draft = dict(show_n=False)
    preview = api.preview_distribution(target, draft)
    assert preview != snap['png'] and ws.result_snapshot(i)['png'] == snap['png']
    edited = api.update_result_figure_style(i, '__main__', dict(distribution_options=draft), rid, token)
    assert edited['png'] == preview and ws._layout(layout)['cells'][0]['png'] == b64decode(preview)
    with pytest.raises(ValueError, match='已更改'):
        api.matrix_scatter(i, rid, token, 1, 0)
    with pytest.raises(ValueError, match='工程版本'):
        read_chart(deepcopy(ws._result(i)['chart']), version=10)
    file = tmp_path / 'matrix.dexpl'
    ws.save_project(file)
    with ZipFile(file) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 11
    ws.open_project(file)
    snap = ws.result_snapshot(i)
    assert snap['png'] == preview and ws.result_snapshot(k)['chart']['data']['trendlines']['0'] == fit
    again = api.matrix_scatter(i, snap['result_id'], snap['matrix']['figure_token'], 1, 0)
    assert ws.result_snapshot(again)['chart']['data']['points'] == data['points']
    ws.export_result(i, tmp_path / 'matrix.png')
    assert (tmp_path / 'matrix.png').read_bytes() == b64decode(preview)
    ws.export_project_graphs(tmp_path / 'graphs.pdf')
    assert (tmp_path / 'graphs.pdf').read_bytes().startswith(b'%PDF')


def test_complete_rows_keep_original_index_and_positions():
    ws = desktop(X=pd.Series([0, None, 8], index=[41, 52, 16]), Y=[6, 2, 3])._workspace
    fig, stats, data = ws._analyze('D', 'scatter_matrix', [0, 1], {})[0]
    assert stats['labels'] == [41, 16]
    assert not fig.axes[2].texts
    assert np.frombuffer(b64decode(matrix_scatter(data, 1, 0)['source_rows']), '<u4').tolist() == [1, 3]


def test_count_wide_freezes_each_numeric_observation(tmp_path):
    ws = desktop(A=[2, 3, 2, None], B=[2, None, 'not numeric', 4])._workspace
    fig, stats, _ = ws._analyze('D', 'count_wide', [0, 1], dict(stat='percent', stacked=True))[0]
    assert stats['valid_count'] == 5
    assert [p.get_height() for p in fig.axes[0].patches] == pytest.approx([40, 20, 0, 20, 0, 20])
    i = ws.analyze('D', 'count_wide', [0, 1], remember=True)['result_index']
    ws.edit_cell('D', 0, 0, '111')
    result = ws.update_chart_style(i, {'distribution_options': dict(stat='percent', show_value=True)})
    assert '百分比' in str(result['report']) and 'n=5' in str(result['report'])
    file = tmp_path / 'count.dexpl'
    ws.save_project(file)
    ws.open_project(file)
    assert ws.result_snapshot(i)['png'] == result['png']
    assert ws._result(i)['chart']['data']['categories'] == ['2.0', '3.0', '4.0']


@pytest.mark.parametrize('dates', [
    pd.to_datetime(['2026-01-01', None, '2026-01-03', '2026-01-04']),
    pd.to_timedelta([1, None, 3, 4], unit='D'),
    pd.Series([1, pd.Timestamp('2026-01-01'), 3, 4], dtype=object),
    pd.Series([1, np.timedelta64(2, 'h'), 3, 4], dtype=object),
])
def test_temporal_roles_are_categories_not_sentinel_measurements(dates):
    api = desktop(X=[1, 2, 3, 4], Y=dates, G=['a', 'b', 'b', 'a'])
    ws = api._workspace
    assert api.comparison_time_columns('D') == [1]
    for method in ('scatter_matrix', 'bar', 'count_wide'):
        with pytest.raises(ValueError, match='经过时间'):
            ws.analyze('D', method, [0, 1], remember=True)
    for kind in ('scatter_matrix', 'bar', 'barh'):
        with pytest.raises(ValueError, match='经过时间'):
            api.preview_plot_builder('D', None, kind, None, [0, 1], None, {})
    with pytest.raises(ValueError, match='经过时间'):
        api.preview_plot_builder('D', None, 'bar', None, [1], 2, dict(panels='group'))
    assert not ws.result_history()
    assert ws._analyze('D', 'bar', [0], dict(labels='Y'))[0][1]['valid_count'] == 4
    assert ws._plot_builder_result('D', None, 'barh', None, [0], 1, dict(group_mean=True))[1]['mean']


@pytest.mark.parametrize('missing', [pd.NaT, np.datetime64('NaT'), np.timedelta64('NaT')])
def test_numeric_object_column_with_missing_temporal_scalar(missing):
    api = desktop(X=[1, 2, 3, 4], Y=pd.Series([1, missing, '3', 4], dtype=object))
    ws = api._workspace
    assert not api.comparison_time_columns('D')
    opts = dict(show_r=True, show_n=True)
    menu = ws._analyze('D', 'scatter_matrix', [0, 1], opts)[0][::2]
    builder = ws._plot_builder_result('D', None, 'scatter_matrix', None, [0, 1], None,
                                      dict(distribution_options=opts))
    for fig, data in (menu, builder):
        assert fig.axes[2].texts[0].get_text() == 'r=1\nn=3'
        pair = matrix_scatter(data, 1, 0)
        assert np.frombuffer(b64decode(pair['points']), '<f8').tolist() == [1, 1, 3, 3, 4, 4]
        assert np.frombuffer(b64decode(pair['source_rows']), '<u4').tolist() == [1, 3, 4]


@pytest.mark.parametrize('values,labels', [
    ([10.00001, 10.00002, 10.00003], ['10.00001', '10.00002', '10.00003']),
    ([10000001, 10000002, 10000003], ['10000001', '10000002', '10000003']),
    ([1, 1, 999998], ['1 · <0.01%', '1 · <0.01%', '999998 · >99.99%']),
    ([0, 0, 1], ['0 · 0.00%', '0 · 0.00%', '1 · 100.00%']),
])
def test_bar_label_precision_and_extreme_shares(values, labels):
    ws = desktop(X=values)._workspace
    options = dict(show_value=True, show_percent='%' in labels[0])
    menu = ws._analyze('D', 'bar', [0], options)[0][0]
    builder = ws._plot_builder_result('D', None, 'barh', None, [0], None, dict(distribution_options=options))[0]
    for fig in (menu, builder):
        assert [t.get_text() for t in fig.axes[0].texts] == labels


def test_count_scale_and_percentage_labels_use_identical_limits():
    ws = desktop(G=['a'] * 10000 + ['b'])._workspace
    for value, share in [(True, False), (False, True), (True, True)]:
        options = dict(stat='percent', show_value=value, show_percent=share)
        fig = ws._analyze('D', 'count_grouped', [0], options)[0][0]
        assert [t.get_text() for t in fig.axes[0].texts] == ['>99.99%', '<0.01%']


@pytest.mark.parametrize('kind', ['bar', 'barh'])
def test_stacked_tiny_labels_do_not_overlap_the_baseline_or_each_other(kind):
    ws = desktop(X=[1, 2, 3], Y=[1, 1, 999998])._workspace
    opts = dict(distribution_options=dict(stacked=True, show_value=True, show_percent=True))
    fig, _ = ws._plot_builder_result('D', None, kind, None, [0, 1], None, opts)
    fig.draw_without_rendering()
    ax = fig.axes[0]
    labels = [t for t in ax.texts if t.get_visible()]
    assert any('X: 1 · <0.01%\nY: 1 · <0.01%' in t.get_text() for t in labels)
    for i, label in enumerate(labels):
        bounds = label.get_window_extent()
        assert ax.bbox.contains(*bounds.min) and ax.bbox.contains(*bounds.max)
        assert not any(bounds.overlaps(other.get_window_extent()) for other in labels[i + 1:])
