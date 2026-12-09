from base64 import b64decode
from io import BytesIO
import json
from zipfile import ZipFile

import pandas as pd
import pytest
from PIL import Image

import advanced_regression
import pca_analysis
import project_results
from start_web import Desktop
from workspace_api import Workspace


@pytest.fixture
def gallery_workspace():
    workspace = Workspace()
    workspace._add({
        'Training': pd.DataFrame({
            'x': range(1, 11), 'z': [2, 1, 4, 5, 2, 3, 6, 2, 8, 2],
            'y': [4, 8, 7, 5, 14, 12, 13, 19, 14, 24],
            'w': [1, 2, 1, 2, 1, 2, 1, 1, 2, 1],
        }),
        'Prediction': pd.DataFrame({'x': [4, 6], 'z': [1, 2], 'weight': [2, 4]}),
    })
    return workspace


@pytest.mark.parametrize('method, columns, options, modes, module, fit_name, live', [
    ('pca', [0, 1, 2], {'n_components': 2}, ['scree', 'score', 'loading'], pca_analysis, 'fit_pca', 'cumulative'),
    ('regression_ols', [2, 0, 1], {}, ['observed', 'residual', 'qq'], advanced_regression, 'fit_regression', 'sequence'),
    ('regression_wls', [2, 0, 1], {'weight': 'w', 'prediction_dataset': 'Prediction',
                                    'prediction_weight': 'weight'}, ['prediction', 'qq'],
     advanced_regression, 'fit_regression', 'sequence'),
])
def test_gallery_fits_once_keeps_report_and_persists_original_figures(
        gallery_workspace, monkeypatch, tmp_path, method, columns, options, modes, module, fit_name, live):
    workspace = gallery_workspace
    baseline = workspace.analyze('Training', method, columns, parameters={**options, 'chart': modes[0]})
    real_fit = getattr(module, fit_name)
    calls = []
    predict_calls = []
    real_predict = advanced_regression.RegressionResult.predict

    def fit(*args, **kwargs):
        calls.append(None)
        return real_fit(*args, **kwargs)

    def predict(*args, **kwargs):
        predict_calls.append(kwargs.get('weight'))
        return real_predict(*args, **kwargs)

    monkeypatch.setattr(module, fit_name, fit)
    monkeypatch.setattr(advanced_regression.RegressionResult, 'predict', predict)
    result = workspace.analyze('Training', method, columns, parameters=options,
                               remember=True, chart_kinds=modes)
    assert calls == [None]
    assert predict_calls == (['weight'] if method == 'regression_wls' else [])
    assert result['result_index'] == 0 and len(workspace.result_history()) == 1
    assert result['report'] == baseline['report']
    metadata = [dict(id=kind, kind=kind) for kind in modes]
    assert result['figures'] == workspace.result_snapshot(0)['figures'] == metadata
    original = [workspace.result_figure(0, kind) for kind in modes]
    assert len(set(original)) == len(modes)
    assert b64decode(result['png']) == original[0]
    for png in original:
        with Image.open(BytesIO(png)) as image:
            image.verify()

    if method == 'pca':
        workspace.update_pca_chart(0, {**result['pca_chart']['options'], 'chart': live})
    else:
        workspace.update_regression_result(0, live)
    assert calls == [None]
    latest = workspace.result_snapshot(0)
    assert b64decode(latest['png']) != original[0]
    assert [workspace.result_figure(0, kind) for kind in modes] == original

    path = tmp_path / 'figures.dexpl'
    workspace.save_project(path)
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['version'] == 5
        assert manifest['results'][0]['image'] == 'results/figure_0001.png'
        assert [entry['image'] for entry in manifest['results'][0]['figures']] == [
            f'results/figure_0001_{slot:02d}.png' for slot in range(1, len(modes) + 1)]
    reloaded = Workspace()
    reloaded.open_project(path)
    snapshot = reloaded.result_snapshot(0)
    assert snapshot['figures'] == metadata
    assert snapshot['png'] == latest['png']
    assert snapshot['regression'] is None and snapshot['pca_chart'] is None
    assert [reloaded.result_figure(0, kind) for kind in modes] == original
    exported = tmp_path / 'selected.png'
    reloaded.export_result_figure(0, modes[1], exported)
    assert exported.read_bytes() == original[1]
    assert calls == [None]
    reloaded.clear_graphs()
    assert len(reloaded.result_history()) == 1
    assert not reloaded.result_history()[0]['has_graph'] and 'figures' not in reloaded.result_snapshot(0)
    reloaded.save_project(path)
    with ZipFile(path) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 4


@pytest.mark.parametrize('cancel', [False, True])
def test_desktop_gallery_second_image_failure_or_cancel_is_atomic(gallery_workspace, monkeypatch, cancel):
    desktop = Desktop(None)
    desktop._workspace = gallery_workspace
    first = desktop.analyze('Training', 'regression_ols', [2, 0, 1], {})
    record = gallery_workspace._regression_fit
    snapshot = desktop.result_snapshot(first['result_index'])
    desktop._dirty = False
    real = project_results.figure_png
    count = []

    def figure_png(figure, **kwargs):
        count.append(None)
        if len(count) == 2:
            if cancel:
                assert desktop.cancel_analysis()
            else:
                raise ValueError('second image failed')
        return real(figure, **kwargs)

    monkeypatch.setattr(project_results, 'figure_png', figure_png)
    if cancel:
        assert desktop.analyze_with_charts('Training', 'regression_ols', [2, 0, 1], {},
                                           ['observed', 'qq']) is None
    else:
        with pytest.raises(ValueError, match='second image failed'):
            desktop.analyze_with_charts('Training', 'regression_ols', [2, 0, 1], {}, ['observed', 'qq'])
    assert len(count) == 2
    assert len(gallery_workspace.result_history()) == 1
    assert desktop.result_snapshot(first['result_index']) == snapshot
    assert gallery_workspace._regression_fit is record
    assert not desktop._dirty and desktop._analysis_cancel is None


def test_pca_gallery_rejects_unavailable_or_unapproved_figures(gallery_workspace):
    with pytest.raises(ValueError):
        gallery_workspace.analyze('Training', 'pca', [0, 1, 2], remember=True,
                                  parameters={'n_components': 1}, chart_kinds=['scree', 'score'])
    for method, modes in [('one_way_anova', ['observed', 'qq']), ('pca', ['auto', 'score']),
                          ('regression_ols', ['qq', 'qq']), ('regression_wls', ['qq'])]:
        with pytest.raises(ValueError):
            gallery_workspace.analyze('Training', method, [0, 1], remember=True, chart_kinds=modes)
    assert not gallery_workspace.result_history() and not gallery_workspace.has_pca_model()


def test_desktop_gallery_lazy_fetch_and_selected_export(gallery_workspace, monkeypatch, tmp_path):
    desktop = Desktop(None)
    desktop._workspace = gallery_workspace
    result = desktop.analyze_with_charts('Training', 'regression_ols', [2, 0, 1], {}, ['observed', 'qq'])
    assert 'figures' in result and desktop._dirty
    idx = result['result_index']
    desktop._dirty = False
    first = desktop.result_snapshot(idx)
    assert b64decode(desktop.result_figure(idx, 'observed')) == b64decode(first['png'])
    assert b64decode(desktop.result_figure(idx, 'qq')) != b64decode(first['png'])
    filename = tmp_path / 'qq.png'
    monkeypatch.setattr(desktop, '_file', lambda *_a, **_k: filename)
    assert desktop.export_result_figure(idx, 'qq')
    assert filename.read_bytes() == b64decode(desktop.result_figure(idx, 'qq'))
    assert desktop.result_snapshot(idx) == first and not desktop._dirty
    # No live chart still leaves the original primary usable by legacy layout/PNG routes.
    gallery_workspace.update_regression_result(idx, '无')
    assert gallery_workspace.result_snapshot(idx)['png'] is None
    gallery_workspace.configure_layout(None, {'name': 'Layout'})
    gallery_workspace.edit_layout_cell('Layout', 'add', 0, idx)
    primary = gallery_workspace.result_figure(idx, 'observed')
    assert gallery_workspace._layout('Layout')['cells'][0]['png'] == primary
    gallery_workspace.export_result(idx, filename)
    assert filename.read_bytes() == primary


def test_tk_rejects_gallery_project_before_edit_or_replace(gallery_workspace, monkeypatch, tmp_path):
    from worksheets import Worksheets, messagebox

    gallery_workspace.analyze('Training', 'regression_ols', [2, 0, 1], remember=True,
                              chart_kinds=['observed', 'qq'])
    path = tmp_path / 'web-gallery.dexpl'
    gallery_workspace.save_project(path)
    prompts = []
    monkeypatch.setattr(messagebox, 'showerror', lambda *args, **_kwargs: prompts.append(args))

    class ExistingProject:
        main = None
        def _confirm_discard(self):
            pytest.fail('v5 is rejected before prompting or replacing the existing project')

    assert not Worksheets.load_file(ExistingProject(), path)
    assert len(prompts) == 1 and 'MiniJMP Web' in prompts[0][1]


def test_gallery_and_style_extensions(gallery_workspace, tmp_path):
    workspace = gallery_workspace
    workspace._add({'Binary': pd.DataFrame({'x': range(1, 11), 'z': [2, 1, 4, 5, 2, 3, 6, 2, 8, 2], 'b': [0, 1, 0, 1, 0, 1, 0, 1, 0, 1]})})
    result = workspace.analyze('Binary', 'regression_logistic', [2, 0, 1], parameters={},
                               remember=True, chart_kinds=['observed', 'roc'])
    assert [figure['kind'] for figure in result['figures']] == ['observed', 'roc']
    before = workspace.result_figure(0, 'roc')
    snapshot = workspace.update_result_figure_style(0, 'roc', {'line_width': 3, 'opacity': 0.5})
    assert workspace.result_figure(0, 'roc') != before
    assert snapshot['figures'][1]['style']['line_width'] == 3
    with pytest.raises(ValueError):
        workspace.update_result_figure_style(0, 'roc', {'unknown': 1})
    with pytest.raises(ValueError):
        workspace.update_result_figure_style(0, 'roc', {'line_width': 'wide'})
    path = tmp_path / 'styled.dexpl'
    workspace.save_project(path)
    reloaded = Workspace()
    reloaded.open_project(path)
    saved = reloaded.result_snapshot(0)
    assert saved['figures'][1]['style']['line_width'] == 3
    # Reopened Matplotlib galleries have no cached fit or saved plot data,
    # so they remain readable/exportable PNGs without a false edit entry.
    assert saved['figure_editable'] is False

    series = Workspace()
    series._add({'时序': pd.DataFrame({'y': [1, 5, 3, 9, 8, 10],
                                     'time': pd.date_range('2025-01-01', periods=6, freq='min', tz='Asia/Shanghai')})})
    timed = series.analyze('时序', 'dated_time_series', [0, 1],
                           parameters={'analysis': 'moving_average', 'window': 3, 'forecast_steps': 2, 'smoothing_interval': True},
                           remember=True, chart_kinds=['series', 'forecast'])
    assert [figure['kind'] for figure in timed['figures']] == ['series', 'forecast']
    with pytest.raises(ValueError, match='所选时间序列图形不可用'):
        series.analyze('时序', 'dated_time_series', [0, 1],
                       parameters={'analysis': 'moving_average', 'window': 3, 'forecast_steps': 2},
                       remember=True, chart_kinds=['series', 'acf'])
    assert len(series.result_history()) == 1


def test_main_figure_style_synced_with_first_gallery_figure(gallery_workspace, tmp_path):
    workspace = gallery_workspace
    result = workspace.analyze('Training', 'regression_ols', [2, 0, 1], parameters={},
                               remember=True, chart_kinds=['observed', 'qq'])
    main_before = b64decode(result['png'])
    snapshot = workspace.update_result_figure_style(0, '__main__', {'line_width': 2})
    assert b64decode(snapshot['png']) != main_before
    assert snapshot['chart_style']['line_width'] == 2
    assert snapshot['figures'][0]['style']['line_width'] == 2
    assert workspace.result_figure(0, 'observed') == b64decode(snapshot['png'])

    path = tmp_path / 'main-style.dexpl'
    workspace.save_project(path)
    reloaded = Workspace()
    reloaded.open_project(path)
    saved = reloaded.result_snapshot(0)
    assert saved['chart_style']['line_width'] == 2
    assert saved['figures'][0]['style']['line_width'] == 2
    assert saved['figure_editable'] is False


def test_time_trend_style_rebuilds_standard_png_without_reanalysis(tmp_path):
    workspace = Workspace()
    workspace._add({'Series': pd.DataFrame({
        'Time': pd.date_range('2026-01-01', periods=12, freq='h', tz='Asia/Shanghai'),
        'A': [1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12.],
        'B': [50., 60., 55., 70., 65., 80., 75., 90., 85., 100., 95., 110.],
    })})
    trend = workspace.create_time_trend_result(
        'Series', [1, 2], {'time_column': 'Time', 'mode': '双 Y 轴', 'assignments': '{"B": 2}'})
    before = workspace.result_snapshot(trend)
    assert before['figure_editable'] is True
    assert before['chart']['data']['series'] == [{'name': 'A', 'axis': 0}, {'name': 'B', 'axis': 1}]

    styled = workspace.update_chart_style(trend, {
        'title': '趋势样式', 'ylabel': '不应覆盖双轴', 'y_min': 0, 'y_max': 15,
        'series_styles': {'A': {'color': '#d32f2f', 'line_width': 2.5}},
    })
    assert styled['chart_style']['title'] == '趋势样式'
    assert styled['chart_style']['series_styles']['A']['color'] == '#d32f2f'
    assert styled['png'] != before['png']
    with Image.open(BytesIO(b64decode(styled['png']))) as image:
        image.verify()

    with pytest.raises(ValueError, match='无效的图形显示设置'):
        workspace.update_chart_style(trend, {'series_styles': {'A': {'y_min': 0}}})

    path = tmp_path / 'trend.dexpl'
    workspace.save_project(path)
    reloaded = Workspace()
    reloaded.open_project(path)
    saved = reloaded.result_snapshot(trend)
    assert saved['png'] == styled['png']
    assert saved['chart_style']['series_styles']['A']['line_width'] == 2.5
    assert saved['figure_editable'] is True

    restyled = reloaded.update_chart_style(trend, {'grid': False})
    assert restyled['png'] != saved['png']
    assert restyled['chart_style']['grid'] is False
    assert len(reloaded.result_history()) == 1


def test_matplotlib_style_rejects_series_axis_bounds():
    with pytest.raises(ValueError, match='无效的图形显示设置'):
        project_results.validate_chart_style({'series_styles': {'A': {'x_min': 0}}})
    cleaned = project_results.validate_chart_style({'y_min': 0, 'y_max': 10})
    assert cleaned == {'y_min': 0.0, 'y_max': 10.0}
