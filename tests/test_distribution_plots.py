"""Distribution plots: independent bin/scale checks and the real workspace edit path."""
from base64 import b64decode
from copy import deepcopy
import json
import math
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from project_results import read_chart
from start_web import Desktop
from workspace_api import Workspace


def desktop():
    api = Desktop(None)
    api._workspace._add({'D': pd.DataFrame({
        'X': [1, 2, 4, 5, 6, 10, 11, 13, 19, 21, np.nan, np.inf],
        'Y': [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
        'Batch': ['a'] * 3 + ['b'] * 9,
        'Group': pd.Series([True, 1, 'True', '1'] * 3, dtype=object),
    })})
    return api


def heights(ax):
    return np.array([patch.get_height() for patch in ax.patches])


@pytest.mark.parametrize('scale,weights', [('count', 1), ('frequency', .1), ('percent', 10),
                                           ('proportion', .1), ('density', .01)])
def test_single_fit_matches_sample_normal_density_rescaled_to_bar_units(scale, weights):
    ws = desktop()._workspace
    result, report = ws._analyze('D', 'histogram', [0], dict(
        stat=scale, distribution='Normal', bins=5, binwidth=10))
    figure, stats, _ = result
    assert stats['valid_count'] == 10 and stats['excluded_count'] == 2
    ax, = figure.axes
    np.testing.assert_allclose(heights(ax), np.array([6, 4]) * weights)
    x, y = ax.lines[0].get_data()
    # Hand-specified counts and density formula. X=11 enters bin 2; X=21 stays in it.
    samples = [1, 2, 4, 5, 6, 10, 11, 13, 19, 21]
    mu = sum(samples) / 10
    sd = math.sqrt(sum((t - mu) ** 2 for t in samples) / 9)
    ref = np.exp(-.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2 * math.pi))
    np.testing.assert_allclose(y, ref * 100 * weights, rtol=1e-11)
    assert '组距 10' in str(report) and 'Normal' in str(report)


def test_grouped_edges_normalization_and_existing_frequency_weight():
    ws = desktop()._workspace
    for stat, expected in [('count', [3, 4, 3, 0]), ('frequency', [.21, .28, .09, 0]),
                           ('percent', [30, 40, 30, 0]), ('density', [.03, .04, .03, 0])]:
        result, report = ws._analyze('D', 'histogram_grouped', [0, 2], dict(stat=stat, bins=2))
        ax = result[0].axes[0]
        np.testing.assert_allclose(heights(ax), expected)
        np.testing.assert_allclose([b.get_x() for b in ax.patches], [1, 11] * 2)
        if stat == 'frequency':
            assert '组样本数 / 总样本数' in str(report)
    for stat, target in [('percent', 100), ('density', 1), ('frequency', 10)]:
        fig, _ = ws._plot_builder_result('D', None, 'hist', None, [0], 2,
                                         {'distribution_options': dict(stat=stat, bins=2)})
        bars = fig.axes[0].patches
        assert sum(b.get_height() * (1 if stat == 'percent' else b.get_width())
                   for b in bars) == pytest.approx(target)


def test_decimal_boundaries_constant_insufficient_and_unrepresentable_bins():
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'x': [.1, .2, .3, .4], 'C': [8.] * 4, 'all': [None] * 4,
                                'one': [1, None, np.inf, None]})})
    figure = ws._analyze('D', 'histogram', [0], dict(binwidth=.1))[0][0]
    np.testing.assert_allclose(heights(figure.axes[0]), [1, 1, 2])
    for col in [1, 3]:
        figure = ws._analyze('D', 'histogram', [col], dict(binwidth=2))[0][0]
        assert sum(heights(figure.axes[0])) == (4 if col == 1 else 1)
        with pytest.raises(ValueError, match='不同'):
            ws._analyze('D', 'histogram', [col], dict(distribution='Normal'))
    for opts in [dict(binwidth=1e-20), dict(bins=1.4, binwidth=.1), dict(bins=0), dict(binwidth=-1),
                 dict(spec_lower=2, spec_upper=1), dict(goal=math.nan)]:
        with pytest.raises(ValueError):
            ws.analyze('D', 'histogram', [0], parameters=opts, remember=True)
    with pytest.raises(ValueError):
        ws._analyze('D', 'histogram', [2], {})
    assert not ws.result_history()


@pytest.mark.parametrize('method', ['histogram_grouped', 'box_grouped', 'box_hue'])
def test_type_distinct_groups_are_frozen_before_plotting(method):
    ws = desktop()._workspace
    result, _ = ws._analyze('D', method, [0, 3], dict(show_n=True) if method.startswith('box') else {})
    assert result[1]['valid_count'] == 10
    assert result[2]['groups'][0]['labels'] == ['True（布尔）', '1（数值）', 'True（文本）', '1（文本）']
    if method.startswith('box'):
        assert sorted(t.get_text() for t in result[0].axes[0].texts if t.get_text().startswith('n=')) == [
            'n=2', 'n=2', 'n=3', 'n=3']


@pytest.mark.parametrize('only', [False, True])
def test_box_swarm_filter_only_changes_visible_points_not_mean_or_n(only):
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'x': [1, 2, 3, 4, 100, None, -np.inf]})})
    for hide in (False, True):
        options = dict(show_n=True, show_mean=True, swarm=True, swarm_only=only,
                       hide_outliers=hide, whiskers='1.5', spec_lower=0, spec_upper=150)
        result, report = ws._analyze('D', 'box_grouped', [0], options)
        ax = result[0].axes[0]
        assert result[1]['valid_count'] == 5 and 'n=5' in str(report) and '均值=22' in str(report)
        assert ax.get_ylim()[0] <= 0 and ax.get_ylim()[1] >= 150
        dots = [float(v) for col in ax.collections for _, v in col.get_offsets()]
        assert sorted(dots) == ([1., 2., 3., 4.] if hide else [1., 2., 3., 4., 100.])
        assert [float(l.get_ydata()[0]) for l in ax.lines if l.get_marker() == 'D'] == [22.]


def test_swarm_only_cannot_publish_an_empty_chart_after_hiding_all_points():
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'x': [1., 9.]})})
    settings = dict(swarm_only=True, hide_outliers=True, whiskers='5,95')
    with pytest.raises(ValueError, match='蜂群点'):
        ws.analyze('D', 'box_grouped', [0], parameters=settings, remember=True)
    with pytest.raises(ValueError, match='蜂群点'):
        ws._plot_builder_result('D', None, 'box', None, [0], None, dict(distribution_options=settings))
    assert not ws.result_history()


def test_box_whiskers_explicit_axis_and_invalid_settings():
    ws = Workspace()
    ws._add({'D': pd.DataFrame({'x': [1, 2, 3, 4, 100]})})
    for whis, top in [('1.5', 4), ('0,100', 100), ('(5,95)', 4)]:
        result, _ = ws._analyze('D', 'box_grouped', [0], dict(whiskers=whis, y_max=20, spec_upper=120))
        ax = result[0].axes[0]
        assert ax.get_ylim()[1] == 20
        assert ax.containers[0].whiskers[1].get_ydata()[-1] == top
    for options in [dict(whiskers='bad'), dict(whiskers='95,5'), dict(whiskers='-1'),
                    dict(whiskers='1e400'), dict(spec_lower=0, log_y=True)]:
        with pytest.raises(ValueError):
            ws._analyze('D', 'box_grouped', [0], options)


@pytest.mark.parametrize('method', ['histogram', 'box_wide', 'builder_hist', 'builder_box'])
def test_replay_edit_frozen_samples_report_layout_and_saved_png(tmp_path, method):
    api = desktop()
    ws = api._workspace
    hist = 'hist' in method
    builder = method.startswith('builder')
    options = dict(distribution='Normal', bins=4) if hist else dict(show_n=True, show_mean=True)
    selected = [0] if hist else [0, 1]
    if builder:
        request = dict(mode='builder', name='D', method=method, rows=None, x=None, ys=selected,
                       group=None, options={})
        preview = api.preview_distribution(request, options)
        i = api.save_plot_builder('D', selected, dict(kind=method[8:], distribution_options=options),
                                  preview, request)
    else:
        request = dict(mode='menu', name='D', method=method, columns=selected)
        preview = api.preview_distribution(request, options)
        i = ws.analyze('D', method, selected, parameters=options, remember=True)['result_index']
    original = ws.result_snapshot(i)
    assert original['figure_editable'] and original['chart'] is None and original['png'] == preview
    layout = ws.configure_layout(None, {'name': 'L'})
    ws.edit_layout_cell(layout, 'add', 0, i)
    ctl = ws.chart_style_controls(i)
    target = dict(mode='saved', index=i, result_id=original['result_id'], figure_token=ctl['figure_token'])
    assert api.preview_distribution(target, {}) == preview
    ws.edit_cell('D', 0, 0, '777')
    ws._add({'Retained': pd.DataFrame({'x': [0]})})
    ws.remove_dataset('D')
    assert ws.result_source(i)['status'] == 'missing' and api.preview_distribution(target, {}) == preview
    options = dict(spec_lower=0, spec_upper=24)
    options.update(dict(distribution='Gamma', stat='percent', binwidth=5) if hist
                   else dict(whiskers='5,95', swarm=True, hide_outliers=True))
    rendered = api.preview_distribution(target, options)
    assert rendered != preview and ws.result_snapshot(i)['png'] == preview
    with pytest.raises(ValueError):
        ws.update_chart_style(i, {'distribution_options': dict(spec_lower=3, spec_upper=-3)})
    assert ws.result_snapshot(i)['png'] == preview
    edited = api.update_result_figure_style(i, '__main__', {'distribution_options': options},
                                            target['result_id'], target['figure_token'])
    assert edited['png'] == rendered and ws._layout(layout)['cells'][0]['png'] == b64decode(rendered)
    if hist:
        assert 'Gamma' in str(edited['report']) and 'Normal' not in str(edited['report'])
        assert '百分比' in str(edited['report']) and '组距 5' in str(edited['report'])
    with pytest.raises(ValueError, match='已更改'):
        api.preview_distribution(target, {})
    with pytest.raises(ValueError, match='已更改'):
        api.update_result_figure_style(i, '__main__', ctl['initial'], target['result_id'], target['figure_token'])
    with pytest.raises(ValueError, match='工程版本'):
        read_chart(deepcopy(ws._result(i)['chart']), version=9)
    bad = deepcopy(ws._result(i)['chart'])
    bad['data']['values'][0] = 'AAAA'
    with pytest.raises(ValueError, match='冻结'):
        read_chart(bad)
    file = tmp_path / 'sample.dexpl'
    ws.save_project(file)
    with ZipFile(file) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 10
    ws.open_project(file)
    assert ws.result_snapshot(0)['png'] == rendered and ws.result_snapshot(0)['report'] == edited['report']
    assert ws._layout(layout)['cells'][0]['png'] == b64decode(rendered)
    controls = ws.chart_style_controls(0)
    target.update(result_id=ws.result_snapshot(0)['result_id'], figure_token=controls['figure_token'])
    assert api.preview_distribution(target, {}) == rendered
    ws.export_result(0, tmp_path / 'chart.png')
    assert (tmp_path / 'chart.png').read_bytes() == b64decode(rendered)
    ws.export_project_graphs(tmp_path / 'graphs.pdf')
    assert (tmp_path / 'graphs.pdf').read_bytes().startswith(b'%PDF')


@pytest.mark.parametrize('method,native', [('box_grouped', False), ('box_grouped', True), ('box_hue', False)])
def test_date_groups_align_boxes_swarm_and_notes(method, native):
    from matplotlib.dates import date2num

    ws = Workspace()
    dates = pd.to_datetime(['2026-03-03'] * 4 + ['2026-01-03'] * 3)
    ws._add({'D': pd.DataFrame({'y': [100, 110, 120, 130, 10, 20, 30], 'g': dates})})
    opts = dict(show_mean=True, show_n=True, swarm=True, native_scale=native)
    ax = ws._analyze('D', method, [0, 1], opts)[0][0].axes[0]
    centers = date2num(dates[[0, -1]]) if native else ([0, 1] if method == 'box_grouped' else [-.2, .2])
    expected = sorted(zip(centers, [115, 20]))
    means = sorted((l.get_xdata()[0], l.get_ydata()[0]) for l in ax.lines if l.get_marker() == 'D')
    medians = sorted((l.get_xdata().mean(), l.get_ydata()[0]) for l in ax.containers[0].medians)
    if method == 'box_hue':
        medians += [(l.get_xdata().mean(), l.get_ydata()[0]) for l in ax.containers[1].medians]
    points = sorted(tuple(np.mean(c.get_offsets(), axis=0)) for c in ax.collections if len(c.get_offsets()))
    for actual in (means, sorted(medians), points):
        np.testing.assert_allclose(actual, expected, atol=1e-9)
    assert sorted((t.get_position()[0], t.get_text()) for t in ax.texts) == sorted(zip(centers, ['n=4', 'n=3']))


@pytest.mark.parametrize('reverse', [False, True])
def test_mixed_precision_date_groups_roundtrip(tmp_path, reverse):
    ws = Workspace()
    times = pd.to_datetime(['2026-03-03 10:00:00', '2026-01-03 00:00:00.100'], format='ISO8601')
    if reverse:
        times = times[::-1]
    ws._add({'D': pd.DataFrame({'y': [1, 2, 3, 4], 'g': times.repeat(2)})})
    ws.analyze('D', 'box_grouped', [0, 1], parameters={'show_n': True}, remember=True)
    png = ws.result_snapshot(0)['png']
    ws.save_project(tmp_path / 'dates.dexpl')
    ws.open_project(tmp_path / 'dates.dexpl')
    assert ws._result(0)['chart']['data']['groups'][0]['labels'] == [t.isoformat() for t in times]
    target = dict(mode='saved', index=0, result_id=ws.result_snapshot(0)['result_id'],
                  figure_token=ws.chart_style_controls(0)['figure_token'])
    assert ws.preview_distribution(target, {}) == png


def test_reference_text_preserves_close_limits_and_goal():
    result, report = desktop()._workspace._analyze('D', 'histogram', [0], dict(
        spec_lower=10.00001, spec_upper=10.00003, goal=10.00002))
    for value in ('LSL=10.00001', 'USL=10.00003', '目标=10.00002'):
        assert value in result[0].axes[0].texts[0].get_text() and value in str(report)


def test_builder_preserves_blank_and_missing_categories_without_changing_menu():
    from distribution_plots import render

    ws = Workspace()
    groups = ['A', 'A', '', '', None, None, '  ', '  ', '<空>', '<空>']
    ws._add({'D': pd.DataFrame({'y': range(10), 'group': groups})})
    fig, data = ws._plot_builder_result('D', None, 'hist', None, [0], 1, dict(bins=3))
    assert data['groups'][0]['labels'] == ['A', '', '<空>（缺失）', '  ', '<空>（文本）']
    for chart in (fig, render(data, lambda _: None)[0]):
        np.testing.assert_allclose(heights(chart.axes[0]).reshape(5, 3).sum(axis=1), [2] * 5)
    assert ws._analyze('D', 'histogram_grouped', [0, 1], {})[0][1]['valid_count'] == 4


@pytest.mark.parametrize('builder', [False, True])
@pytest.mark.parametrize('bounds,limits', [({}, True), ({'xmin': -4, 'xmax': 7}, False), ({'xmax': 12}, True)])
def test_fit_uses_final_range_without_refitting(monkeypatch, builder, bounds, limits):
    from unittest.mock import Mock
    import dist_fit

    ws = Workspace()
    ws._add({'D': pd.DataFrame({'y': range(5)})})
    fit = Mock(wraps=dist_fit.compare_dist)
    monkeypatch.setattr(dist_fit, 'compare_dist', fit)
    options = dict(distribution='Normal', stat='density')
    if limits:
        options.update(spec_lower=-2, spec_upper=6)
    if builder:
        figure, _ = ws._plot_builder_result('D', None, 'hist', None, [0], None,
                                             dict(distribution_options=options, **bounds))
    else:
        options.update(x_min=bounds.get('xmin'), x_max=bounds.get('xmax'))
        figure = ws._analyze('D', 'histogram', [0], options)[0][0]
    fit.assert_called_once()
    ax = figure.axes[0]
    x, y = next(l.get_data() for l in ax.lines if l.get_label().startswith('拟合分布'))
    np.testing.assert_allclose(x[[0, -1]], ax.get_xlim())
    assert x[0] <= -2 and x[-1] >= 6
    np.testing.assert_allclose(y, np.exp(-(x - 2) ** 2 / 5) / math.sqrt(5 * math.pi), rtol=1e-11)


def test_old_png_and_static_facets_stay_static(tmp_path):
    api = desktop()
    ws = api._workspace
    encoded = api.preview_plot_builder('D', None, 'hist', None, [0], None, dict(panels='series'))
    i = api.save_plot_builder('D', [0], {'kind': 'hist'}, encoded)
    xy = ws.analyze('D', 'histogram_xy', [0, 1], parameters={'bins': 3}, remember=True)['result_index']
    with pytest.raises(ValueError):
        api.preview_plot_builder('D', None, 'box', None, [1], 2, dict(panels='group', distribution_options={}))
    project = tmp_path / 'static.dexpl'
    ws.save_project(project)
    with ZipFile(project) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] < 10
    ws.open_project(project)
    assert ws.result_snapshot(i)['png'] == encoded
    for index in [i, xy]:
        assert not ws.result_snapshot(index)['figure_editable']


@pytest.mark.parametrize('kind', ['hist', 'box'])
def test_builder_rejects_temporal_measures_but_keeps_missing_instants_and_date_groups(tmp_path, kind):
    api = Desktop(None)
    ws = api._workspace
    frame = pd.DataFrame({
        'missing': pd.Series([1, pd.NaT, 3], dtype=object),
        'date': pd.to_datetime(['2026-01-01', None, '2026-01-02']),
        'elapsed': pd.to_timedelta([1, None, 3], unit='s'),
        'mixed': pd.Series([1, pd.Timestamp('2026-01-01'), 3], dtype=object),
        'mixed_delta': pd.Series([1, pd.Timedelta('1s'), 3], dtype=object),
        'number': [4., 5., 6.],
    })
    ws._add({'D': frame})
    assert api.comparison_time_columns('D') == [1, 2, 3, 4]
    request = dict(mode='builder', name='D', method='builder_' + kind, rows=None, x=None, ys=[0],
                   group=None, options={})
    settings = dict(bins=2) if kind == 'hist' else dict(show_mean=True, show_n=True)
    for column in (1, 2, 3, 4):
        with pytest.raises(ValueError, match='经过时间'):
            api.preview_distribution(dict(request, ys=[5, column]), settings)
        with pytest.raises(ValueError, match='经过时间'):
            api.preview_plot_builder('D', None, kind, None, [column], None, {})
    assert not ws.result_history() and not api._dirty
    if kind == 'hist':
        for group in (1, 2):
            grouped = dict(request, group=group, ys=[5])
            assert api.preview_distribution(grouped, settings)
            fig, data = ws._plot_builder_result('D', None, kind, None, [5], group, dict(bins=2))
            assert len(data['groups'][0]['labels']) == 3 and heights(fig.axes[0]).sum() == 3
    png = api.preview_distribution(request, settings)
    i = api.save_plot_builder('D', [0], dict(kind=kind, distribution_options=settings), png, request)
    record = ws._result(i)
    np.testing.assert_allclose(np.frombuffer(b64decode(record['chart']['data']['values'][0]), dtype='<f8'),
                               [1., np.nan, 3.])
    report = str(ws.result_snapshot(i)['report'])
    assert ('有效 n=2' in report if kind == 'hist' else 'n=2' in report and '均值=2' in report)
    ws._add({'B': pd.DataFrame({'x': [1]})})
    ws.remove_dataset('D')
    file = tmp_path / 'builder.dexpl'
    ws.save_project(file)
    ws.open_project(file)
    target = dict(mode='saved', index=i, result_id=ws.result_snapshot(i)['result_id'],
                  figure_token=ws.chart_style_controls(i)['figure_token'])
    assert api.preview_distribution(target, {}) == png


@pytest.mark.parametrize('method', ['histogram_grouped', 'box_grouped', 'box_hue'])
@pytest.mark.parametrize('dst', [False, True])
def test_menu_date_groups_exclude_nat_and_preserve_both_dst_instants(tmp_path, method, dst):
    from distribution_plots import _samples

    api = Desktop(None)
    ws = api._workspace
    dates = (pd.date_range('2025-11-02', periods=5, freq='h', tz='America/New_York') if dst
             else pd.to_datetime(['2026-01-01'] * 2 + [None] + ['2026-01-03'] * 2))
    ws._add({'D': pd.DataFrame({'Y': [1, 2, 100, 3, 4], 'G': dates})})
    options = dict(bins=2) if method == 'histogram_grouped' else dict(show_n=True, show_mean=True)
    png = api.preview_distribution(dict(mode='menu', name='D', method=method, columns=[0, 1]), options)
    result = ws.analyze('D', method, [0, 1], parameters=options, remember=True)
    assert result['png'] == png
    assert result['statistics']['valid_count'] == (5 if dst else 4)
    report = str(result['report'])
    if not dst:
        assert '有效观测数：4' in report
        if method == 'histogram_grouped':
            assert '组距 1.5' in report and '有效 n=4' in report
        else:
            assert report.count('n=2') == 2 and '均值=1.5' in report and '均值=3.5' in report
    elif method != 'histogram_grouped':
        assert '01:00:00-04:00' in report and '01:00:00-05:00' in report
    file = tmp_path / 'dates.dexpl'
    ws.save_project(file)
    with ZipFile(file) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 10
    ws.open_project(file)
    payload = ws._result(0)['chart']['data']
    y, groups = _samples(payload)
    assert groups.tolist() == dates.dropna().tolist()
    if dst:
        assert payload['groups'][0]['timezone'] == 'America/New_York'
        legacy = deepcopy(payload)
        legacy['groups'][0].pop('timezone')
        assert _samples(legacy)[1].tolist() == dates.tolist()
    else:
        assert y.tolist() == [1, 2, 3, 4]
    target = dict(mode='saved', index=0, result_id=ws.result_snapshot(0)['result_id'],
                  figure_token=ws.chart_style_controls(0)['figure_token'])
    assert api.preview_distribution(target, {}) == png
