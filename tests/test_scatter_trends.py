"""Scatter trends: independent analytical examples and the actual Desktop bridge."""
from base64 import b64decode
from copy import deepcopy
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from project_results import read_chart
from scatter_trends import fit_trend
from start_web import Desktop
from workspace_api import Workspace


def spec(model='linear', **kw):
    return dict(kind=model, equation=True, rsquared=True, **kw)


@pytest.mark.parametrize('model,formula,extras', [
    ('linear', lambda x: 2*x - 4, {}),
    ('linear', lambda x: 2*x - 4, {'intercept': -4}),
    ('exp', lambda x: 3*np.exp(.5*x), {}),
    ('exp', lambda x: 3*np.exp(.5*x), {'intercept': 3}),
    ('log', lambda x: 7 - np.log(x), {}),
    ('power', lambda x: 2*x**-.7, {}),
    ('poly', lambda x: 4*x*x - 3*x + 1.25, {'degree': 2, 'intercept': 1.25}),
    ('poly', lambda x: 2*x**6 - 4*x**2 + 2, {'degree': 6}),
])
def test_curve_matches_exact_model(model, formula, extras):
    x = np.arange(1., 9.)
    fit = fit_trend(np.column_stack((x, formula(x))), spec(model, **extras))
    grid, curve = np.array(fit['curve']).T
    np.testing.assert_allclose(curve, formula(grid), atol=1e-8)
    assert [grid[0], grid[-1]] == [1, 8]
    assert fit['r2'] == pytest.approx(1)
    assert fit['count'] == 8 and 'y =' in fit['text'] and 'R² = 1' in fit['text']


def test_constrained_intercept_and_centered_r_squared():
    points = np.array([[1, 21], [2, 22], [3, 23]], dtype=float)
    fit = fit_trend(points, spec(intercept=0))
    slope = (21 + 44 + 69) / 14
    assert fit['curve'][0][1] == pytest.approx(slope)
    assert fit['r2'] == pytest.approx(1 - sum((y - x*slope)**2 for x, y in points) / 2)
    assert fit['r2'] < 0 and 'R² = -' in fit['text']
    points[:, 1] = 3
    fit = fit_trend(points, {'kind': 'linear', 'rsquared': True})
    assert fit['r2'] is None and fit['text'] == 'R² = 不适用'
    assert fit_trend(points, {'kind': 'linear', 'equation': True})['text'] == 'y = 3'
    assert not fit_trend(points, {'kind': 'linear'})['text']


@pytest.mark.parametrize('model', ['exp', 'power'])
def test_log_transform_uses_original_y_for_score(model):
    x, y = np.array([1., 2., 3., 5.]), np.array([2., 5., 4., 15.])
    xx, yy = np.log(x) if model == 'power' else x, np.log(y)
    slope = ((xx - xx.mean()) @ (yy - yy.mean())) / np.sum((xx - xx.mean())**2)
    prediction = np.exp(yy.mean() + slope*(xx - xx.mean()))
    fit = fit_trend(np.column_stack((x, y)), spec(model))
    assert fit['curve'][0][1] == pytest.approx(prediction[0])
    assert fit['r2'] == pytest.approx(1 - np.sum((prediction - y)**2) / np.sum((y - y.mean())**2))


@pytest.mark.parametrize('options,x,y,message', [
    (spec('power'), [0, 2], [2, 3], 'X > 0'),
    (spec('log'), [-1, 2], [2, 3], 'X > 0'),
    (spec('exp'), [1, 2], [0, 3], 'Y > 0'),
    (spec('power'), [1, 2], [2, -3], 'Y > 0'),
    (spec('exp', intercept=0), [1, 2], [2, 3], '必须为正'),
    (spec('log', intercept=1), [1, 2], [2, 3], '不能指定'),
    (spec('power', intercept=1), [1, 2], [2, 3], '不能指定'),
    (spec('poly', degree=7), [1, 2], [2, 3], '2–6'),
    (spec('poly', degree=2), [1, 2], [2, 3], '样本不足'),
    (spec('poly', degree=2), [1, 1, 2], [2, 2, 3], '秩不足'),
    (spec('poly', degree=2, intercept=0), [0, 1], [2, 3], '秩不足'),
    (spec(), [1, 1], [2, 3], '不同'),
    (spec(), [1, 2], [np.inf, 3], '有限'),
])
def test_invalid_series_rejected_without_subsampling(options, x, y, message):
    with pytest.raises(ValueError, match=message):
        fit_trend(np.column_stack((x, y)).astype(float), options)


def fresh():
    api = Desktop(None)
    api._workspace._add({'Sample': pd.DataFrame({
        'x': [1, 2, 3, 1, 2, 3, 4],
        'y': [2, 4, 6, 0, 2, 6, np.nan],
        'group': ['A']*3 + ['B']*4, 'z': [5, 10, 15, 10, 20, 30, np.nan],
        'second': ['a']*3 + ['b']*4,
    })})
    return api


FITS = {'0': spec(intercept=0), '1': spec('poly', degree=2)}


def test_group_preview_cancel_failed_edit_and_roundtrip(tmp_path):
    api = fresh()
    ws = api._workspace
    invalid = {'0': FITS['0'], '1': spec('exp')}
    request = dict(mode='scatter', name='Sample', x=0, y=1, group=2)
    preview = api.preview_scatter_trends(request, invalid)
    assert preview['names'] == ['A', 'B'] and preview['counts'] == [3, 3] and preview['excluded'] == 1
    assert len(preview['errors']) == 1 and 'B：' in preview['errors'][0]
    assert not ws.result_history() and not api._dirty
    preview = api.preview_scatter_trends(request, FITS)
    idx = api.create_scatter('Sample', 0, 1, 2, {'trendlines': FITS})
    snap = deepcopy(ws.result_snapshot(idx))
    assert preview['png'] == snap['png']
    chart = snap['chart']
    data = chart['data']
    assert data['trendlines']['1']['curve'][-1][1] == pytest.approx(6)
    assert data['trendlines']['0']['text'] == 'A：y = 2x    R² = 1'
    assert 'B：y = x² − x' in data['trendlines']['1']['text']
    token = ws.chart_style_controls(idx)['figure_token']
    saved = dict(mode='saved', index=idx, result_id=snap['result_id'], figure_token=token)
    assert api.preview_scatter_trends(saved, {})['png'] != snap['png']
    assert ws.result_snapshot(idx) == snap
    with pytest.raises(ValueError, match='已更改'):
        api.preview_scatter_trends(dict(saved, figure_token='stale'), FITS)
    with pytest.raises(ValueError, match='Y > 0'):
        api.update_result_figure_style(idx, '__main__', {'trendlines': invalid}, snap['result_id'], token)
    assert ws.result_snapshot(idx) == snap
    ws.edit_cell('Sample', 0, 1, '999')
    path = tmp_path / 'group.dexpl'
    ws.save_project(path)
    with ZipFile(path) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 8
    ws = Workspace()
    ws.open_project(path)
    assert ws.result_snapshot(idx)['chart'] == chart
    assert ws.chart_style_controls(idx)['initial']['trendlines'] == FITS
    result = ws.update_chart_style(idx, {'color': '#ff3300', 'trendlines': {'0': spec(intercept=0)}})
    assert result['chart']['data']['trendlines']['0'] == data['trendlines']['0']
    assert result['chart']['data']['groups'] == data['groups']
    result = ws.update_chart_style(idx, {'trendlines': {}})
    assert 'trendlines' not in result['chart']['data']
    ws.save_project(path)
    with ZipFile(path) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] < 8
    with pytest.raises(ValueError, match='版本'):
        read_chart(chart, version=7)
    chart['data']['trendlines']['0']['curve'][1][1] = np.inf
    with pytest.raises(ValueError, match='无效'):
        read_chart(chart)


@pytest.mark.parametrize('panels', ['none', 'series', 'group'])
def test_builder_editable_frozen_multi_y_panels_and_export(tmp_path, panels):
    api = fresh()
    ws = api._workspace
    request = dict(rows=[0, 6], x=0, ys=[1, 3], group=2)
    options = dict(group2=4, panels=panels, grid=True, title='Sample')
    preview = api.preview_scatter_trends(dict(mode='builder', name='Sample', options=options, **request),
                                         {'0': FITS['0'], '3': FITS['0']})
    assert preview['counts'] == [3]*4 and not preview['errors']
    assert 'A · a' in preview['names'][0] and 'B · b' in preview['names'][3]
    fits = {'0': FITS['0'], '3': FITS['0']}
    idx = api.save_plot_builder('Sample', [0, 1, 3, 2, 4], dict(options, kind='scatter', trendlines=fits),
                                preview['png'], request)
    assert ws.result_snapshot(idx)['png'] == preview['png']
    assert ws.result_snapshot(idx)['chart'] is None
    data = ws._result(idx)['chart']['data']
    assert data['trendlines']['3']['curve'][0][1] == pytest.approx(10)
    ws.edit_cell('Sample', 3, 3, '998')
    path = tmp_path / 'builder.dexpl'
    ws.save_project(path)
    new = Workspace()
    new.open_project(path)
    assert new.chart_style_controls(idx)['initial']['trendlines'] == fits
    new.update_result_figure_style(idx, '__main__', {'marker': 'rect', 'trendlines': fits})
    assert new._result(idx)['chart']['data']['trendlines'] == data['trendlines']
    dest = tmp_path / 'chart.png'
    new.export_result(idx, dest)
    assert dest.read_bytes() == b64decode(new.result_snapshot(idx)['png'])


def test_plain_and_fitted_scatter_use_installed_fonts_for_axes_and_legend(tmp_path):
    import warnings

    from matplotlib import rc_context, rcParams
    from chart_style import CJK_FONTS, font_families

    ws = Workspace()
    ws._add({'Sample': pd.DataFrame({'负荷 X': [1, 2, 3]*2, '读数 Y': [1, 2, 3, 2, 3, 4],
                                     '班次': ['白班']*3 + ['夜班']*3})})
    options = dict(show_legend=True)
    with rc_context({'font.family': ['sans-serif'], 'font.sans-serif': ['DejaVu Sans']}), \
            warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        first = ws.create_scatter_result('Sample', 0, 1, 2, options)
        assert 'trendlines' not in ws.result_snapshot(first)['chart']['data']
        data = ws.scatter_data('Sample', 0, 1, 2, options)
        for figure in (ws._scatter_figure(data, options),
                       ws._scatter_figure_from_encoded(ws._wire_scatter_chart(data), options)):
            ax = figure.axes[0]
            labels = [ax.xaxis.label, ax.yaxis.label, *ax.get_legend().texts]
            assert [label.get_text() for label in labels] == ['负荷 X', '读数 Y', '白班', '夜班']
            assert all(label.get_fontfamily() == font_families('sans-serif') for label in labels)
        ws.export_scatter('Sample', 0, 1, tmp_path / 'plain.png', 2, options)
        ws.update_chart_style(first, {'trendlines': {'0': spec()}})
        assert rcParams['font.family'] == ['sans-serif']
        if CJK_FONTS:
            assert not [w for w in caught if 'Glyph' in str(w.message)]


def test_single_series_from_disabled_and_both_static_formats(tmp_path):
    ws = fresh()._workspace
    idx = ws.create_scatter_result('Sample', 0, 1)
    snap = ws.result_snapshot(idx)
    assert 'trendlines' not in snap['chart']['data']
    opts = {'trendlines': {'0': spec(intercept=10)}}
    changed = ws.update_chart_style(idx, opts)
    assert changed['chart']['data']['points'] == snap['chart']['data']['points']
    assert changed['chart']['data']['trendlines']['0']['r2'] < 0
    for extension, signature in [('png', b'\x89PNG'), ('pdf', b'%PDF')]:
        dest = tmp_path / f'image.{extension}'
        ws.export_scatter('Sample', 0, 1, dest, options=opts)
        assert dest.read_bytes().startswith(signature)


@pytest.mark.parametrize('values,names', [
    ([1, '1', None, '<空>'], ['1（数值）', '1（文本）', '<空>（缺失）', '<空>（文本）']),
    ([1, True, 0, False], ['1', 'True', '0', 'False']),
    ([True, 'True', False, 'False'], ['True（布尔）', 'True（文本）', 'False（布尔）', 'False（文本）']),
])
def test_distinct_groups_stay_separate_across_both_entries_and_reopen(tmp_path, values, names):
    api = Desktop(None)
    ws = api._workspace
    frame = pd.DataFrame({'x': [1, 2, 3]*4, 'y': [1, 2, 3, 10, 20, 30]*2,
                          'g': pd.Series([v for v in values for _ in range(3)], dtype=object)})
    ws._add({'Sample': frame})
    fits = {str(i): spec() for i in range(4)}
    request = dict(rows=None, x=0, ys=[1], y=1, group=2)
    for mode in ('scatter', 'builder'):
        result = api.preview_scatter_trends(dict(mode=mode, name='Sample', options={}, **request), fits)
        assert result['names'] == names and result['counts'] == [3]*4
        assert not result['errors']
    idx = api.create_scatter('Sample', 0, 1, 2, dict(show_legend=True, trendlines=fits))
    other = api.save_plot_builder('Sample', [0, 1, 2], dict(kind='scatter', trendlines=fits), '', request)
    groups = ws.result_snapshot(idx)['chart']['data']['groups']
    assert [g['label'] for g in groups] == names
    assert np.frombuffer(b64decode(groups[1]['rows']), dtype='<u4').tolist() == [4, 5, 6]
    originals = [deepcopy(ws._result(i)['chart']) for i in (idx, other)]
    for chart in originals:
        trends = chart['data']['trendlines']
        for j, name in enumerate(names):
            term = '10x' if j % 2 else 'x'
            assert trends[str(j)]['text'] == f'{name}：y = {term}    R² = 1'
    path = tmp_path / 'mixed.dexpl'
    ws.save_project(path)
    new = Workspace()
    new.open_project(path)
    for i, original in enumerate(originals):
        assert new._result(i)['chart'] == original
        new.update_chart_style(i, {'trendlines': {'1': spec(intercept=0)}})
        assert new._result(i)['chart']['data']['trendlines']['1']['text'] == f'{names[1]}：y = 10x    R² = 1'


def test_two_group_keys_preserve_boolean_identity_and_numeric_equivalence():
    from scatter_trends import scatter_groups

    keys = [pd.Series([1, True, 1, True, 1., True, None, np.nan], dtype=object),
            pd.Series([0, 0, False, False, 0., np.bool_(False), 0, 0], dtype=object)]
    codes, names = scatter_groups(keys)
    assert codes.tolist() == [0, 1, 2, 3, 0, 3, 4, 4]
    assert names == ['1 · 0', 'True · 0', '1 · False', 'True · False', '<空> · 0']


def test_existing_frozen_groups_are_not_reconstructed_from_sheet(tmp_path):
    ws = Workspace()
    ws._add({'Sample': pd.DataFrame({'x': [1, 2, 3]*2, 'y': [1, 2, 3, 10, 20, 30],
                                     'g': pd.Series(['1']*6, dtype='object')})})
    index = ws.create_scatter_result('Sample', 0, 1, 2)
    # Old single-label chart stored all six rows; editing it must not split the frozen data.
    ws._frame('Sample').iloc[:3, 2] = 1
    path = tmp_path / 'legacy.dexpl'
    ws.save_project(path)
    with ZipFile(path) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] < 8
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened.chart_style_controls(index)['series_names'] == ['1']
    result = reopened.update_chart_style(index, {'trendlines': {'0': spec()}})
    fit = result['chart']['data']['trendlines']['0']
    assert fit['count'] == 6 and '5.5x' in fit['text']


@pytest.mark.parametrize('bounds', [
    {}, {'x_min': 0, 'y_min': 0}, {'x_max': 6, 'y_max': 7},
    {'x_min': 0, 'x_max': 5, 'y_min': -1, 'y_max': 10},
])
def test_reference_limits_match_for_preview_saved_and_plain_scatter(bounds):
    ws = Workspace()
    ws._add({'Sample': pd.DataFrame({'x': [1, 2, 3]*2, 'y': [1, 2, 3, 2, 3, 4],
                                     'g': ['A']*3 + ['B']*3})})
    options = dict(x_ref=8, y_ref=12, **bounds)
    data = ws.scatter_data('Sample', 0, 1, 2, options)
    chart = dict(kind='scatter', data=ws._wire_scatter_chart(data))
    figures = [ws._scatter_figure(data, options), ws._scatter_figure_from_encoded(chart['data'], {})]
    for fits in ({}, {'0': spec()}):
        figures.append(ws._scatter_preview_figure(chart, fits, preview=True)[0])
        figures.append(ws._scatter_preview_figure(chart, fits)[0])
    for figure in figures:
        ax = figure.axes[0]
        assert ax.get_xlim() == pytest.approx((bounds.get('x_min', .65), bounds.get('x_max', 8.35)))
        assert ax.get_ylim() == pytest.approx((bounds.get('y_min', .45), bounds.get('y_max', 12.55)))
        assert sum(line.get_linestyle() == '--' for line in ax.lines) == 2
    # A post-edit override must respect both the references and a larger fitted curve.
    fig, _, _ = ws._scatter_preview_figure(chart, {'0': spec(intercept=100)}, style={'y_min': 0, 'y_max': 80})
    assert fig.axes[0].get_ylim() == (0, 80)
    if not bounds:
        fig, _, _ = ws._scatter_preview_figure(chart, {'0': spec(intercept=100)}, style={'y_min': 0})
        assert fig.axes[0].get_ylim()[1] > 58


def builder_limits(**options):
    ws = Workspace()
    ws._add({'Sample': pd.DataFrame({'x': [1, 2, 3], 'y': [1, 2, 3], 'z': [4, 2, 1]})})
    ys = [1, 2] if 'panels' in options else [1]
    figure, _ = ws._plot_builder_result('Sample', None, 'scatter', 0, ys, None,
                                        dict(trendlines={'0': spec(intercept=100)}, **options))
    return [ax.get_ylim() for ax in figure.axes]


def test_limits_and_step_resolved_after_fit_and_shared_panels():
    # y = 100 + (14 - 600) / 14 * x
    lower, upper = builder_limits()[0]
    assert lower < 100 - 3 * 586/14 and upper > 100 - 586/14
    assert builder_limits(ymin=0)[0] == (0, upper)
    assert builder_limits(ymax=10)[0] == (lower, 10)
    assert builder_limits(ymin=0, ymax=10, ystep=.05)[0] == (0, 10)
    shared = builder_limits(ymin=0, panels='series', sharey=True)
    assert shared == [(0, upper), (0, upper)]
    separate = builder_limits(ymin=0, panels='series', sharey=False)
    assert separate[0] == (0, upper) and separate[1][1] < 5
    with pytest.raises(ValueError, match='刻度过密'):
        builder_limits(ystep=.1)
    with pytest.raises(ValueError, match='刻度过密'):
        builder_limits(panels='series', sharey=True, ymax=10, ystep=.1)


@pytest.mark.parametrize('intercept', [None, 100000003])
def test_formula_precision_respects_response_span(intercept):
    x = np.arange(1., 4.)
    y = 100000003 + x
    fit = fit_trend(np.column_stack((x, y)), spec(intercept=intercept))
    assert fit['text'] == 'y = x + 100000003    R² = 1'
    assert np.array(fit['curve'])[[0, 100, 200], 1].tolist() == y.tolist()


@pytest.mark.parametrize('fixed', [False, True])
def test_near_ulp_response_uses_centered_residuals(fixed):
    from fractions import Fraction

    level = 2**52
    x = [1, 2, 3]
    y = [level, level, level + 1]
    # Exact rational reference: ordinary least squares and constrained-through-level.
    mean = Fraction(sum(y), 3)
    slope = Fraction(3, 14) if fixed else Fraction(1, 2)
    intercept = level if fixed else mean - 2 * slope
    sse = sum((yi - (intercept + slope * xi))**2 for xi, yi in zip(x, y))
    sst = sum((yi - mean)**2 for yi in y)
    fit = fit_trend(np.column_stack((x, y)).astype(float), spec(intercept=level if fixed else None))
    assert fit['r2'] == pytest.approx(float(1 - sse/sst), abs=1e-14)
    assert str(level) in fit['text']
    if fixed:
        assert '0.214285714' in fit['text']
    else:
        assert '0.5x' in fit['text'] and '0.66666667' in fit['text'] and 'R² = 0.75' in fit['text']
