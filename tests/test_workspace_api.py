import json
import subprocess
import sys

import pytest

from workspace_api import Workspace


def test_workspace_raw_time_trend_preserves_order_gaps_and_axes(tmp_path):
    from base64 import b64decode
    import numpy as np
    import pandas as pd

    source = tmp_path / 'raw.csv'
    source.write_text('时间,A,B\n2026-03-01 00:02:00,1,8\n2026-03-01 00:01:00,故障,2\n'
                      '2026-03-01 00:01:00,3,5\n2026-03-01 00:03:00,4,7\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    assert workspace.time_trend_options(name) == {'time_column': '时间', 'numeric_columns': [1, 2]}
    result = workspace.analyze(name, 'time_trend', [1, 2], remember=True,
                               parameters={'time_column': '时间', 'mode': '双 Y 轴', 'assignments': '{"B":2}'})
    assert result['statistics']['readings'] == {'A': [None, 3., 1., 4.], 'B': [2, 5, 8, 7]}
    assert result['statistics']['gaps'] == {'A': 1, 'B': 0}
    assert result['statistics']['axes'] == {'A': 1, 'B': 2}
    assert result['png'].startswith('iVBORw0KGgo')
    sample = workspace.analyze(name, 'time_trend', [2], parameters={'sample_order': True})
    assert sample['statistics']['x'] == [1, 2, 3, 4]
    assert sample['statistics']['readings']['B'] == [8, 2, 5, 7]
    live = workspace.time_trend_data(name, [1, 2],
                                     {'time_column': '时间', 'mode': '双 Y 轴', 'assignments': '{"B":2}'})
    points = np.frombuffer(b64decode(live['data']), dtype='<f8').reshape(4, 3)
    assert live['axes'] == ['A', 'B']
    assert live['series'] == [{'name': 'A', 'axis': 0}, {'name': 'B', 'axis': 1}]
    assert points[0, 0] == points[1, 0] == pd.Timestamp('2026-03-01 00:01').value / 1e6
    assert np.isnan(points[0, 1]) and points[1:, 1].tolist() == [3, 1, 4]
    assert points[:, 2].tolist() == [2, 5, 8, 7]
    import struct
    assert struct.unpack('<4I', b64decode(live['source_rows'])) == (2, 3, 1, 4)
    automatic = workspace.time_trend_data(name, [1, 2], {})
    assert (automatic['data'], automatic['source_rows']) == (live['data'], live['source_rows'])
    sequential = workspace.time_trend_data(name, [1], {'sample_order': True})
    assert struct.unpack('<4I', b64decode(sequential['source_rows'])) == (1, 2, 3, 4)
    assert live['source'] == name
    workspace.filter_dataset(name, 1, '故障')
    assert workspace.time_trend_options(name)['numeric_columns'] == [2]
    with pytest.raises(ValueError, match='筛选视图'):
        workspace.plot_source_row(name, live['source_snapshot'], 3)
    workspace.filter_dataset(name, 1, '')
    assert workspace.plot_source_row(name, live['source_snapshot'], 3) == 3
    workspace.edit_cell(name, 0, 1, 9)
    with pytest.raises(ValueError, match='已更改'):
        workspace.plot_source_row(name, live['source_snapshot'], 3)


def test_advanced_csv_text_import_does_not_pass_nrows_to_header_probe(tmp_path):
    source = tmp_path / 'text.csv'
    source.write_text('code,serial\n001234567890123456,00042\n007,00099\n008,00100\n',
                      encoding='utf-8')
    workspace = Workspace()
    options = dict(advanced=True, encoding='utf-8', delimiter=',', header=0, decimal='.',
                   comment='', skiprows=0, rowsperfile=2, numbers_as_string=True,
                   skipinitialspace=False, skip_blank_lines=True, parse_dates=False)
    preview = workspace.preview_csv(source, options)
    assert preview['headers'] == ['code', 'serial']
    limited = workspace._advanced_csv_frame(source, options)
    assert list(limited.columns) == ['code', 'serial']
    assert len(limited) == 2
    assert limited.iloc[0].tolist() == ['001234567890123456', '00042']
    assert all(str(dtype) in ('object', 'string', 'str') for dtype in limited.dtypes)
    full = workspace._advanced_csv_frame(source, {**options, 'rowsperfile': None})
    assert len(full) == 3
    assert full.iloc[-1].tolist() == ['008', '00100']


def test_capability_analysis_stops_at_cancel_checkpoint():
    from threading import Event
    from web_capability_analyses import _continuous

    cancel = Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        _continuous([], {'cancel': cancel}, lambda _message: None)


def test_workspace_plot_source_rows_and_whole_table_copy(tmp_path):
    import struct
    from base64 import b64decode

    source = tmp_path / 'plot.csv'
    source.write_text('X,Y\n1,4\n,5\n3,bad\n7,10\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    chart = workspace.scatter_data(name, 0, 1)
    assert chart['x'] == [1., 7.] and chart['y'] == [4., 10.]
    assert struct.unpack('<2I', b64decode(chart['source_rows'])) == (1, 4)
    assert workspace.plot_source_row(name, chart['source_snapshot'], 4) == 4
    copied = workspace.copy_table(name)
    assert copied.startswith('\tX\tY\n0\t1.0\t4\n')
    assert copied.endswith('\n2\t3.0\tbad\n3\t7.0\t10\n')


def test_workspace_grouped_scatter_preserves_labels_limits_and_source_rows(tmp_path):
    import struct
    from base64 import b64decode

    source = tmp_path / 'grouped.csv'
    source.write_text('X,Y,Group\n1,4,A\n2,5,B\n,6,A\n3,bad,B\n7,10,\n8,12,A\n',
                      encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    chart = workspace.scatter_data(
        name, 0, 1, 2,
        {'xlabel': '输入', 'ylabel': '输出', 'x_min': 0, 'x_max': 10, 'y_min': 2,
         'y_max': 14, 'x_ref': 5, 'y_ref': 8, 'grid': True, 'show_legend': True})

    assert (chart['x_label'], chart['y_label']) == ('输入', '输出')
    assert (chart['x_min'], chart['x_max'], chart['y_min'], chart['y_max']) == (0, 10, 2, 14)
    assert (chart['x_ref'], chart['y_ref'], chart['grid'], chart['show_legend']) == (5, 8, True, True)
    assert [group['label'] for group in chart['groups']] == ['A', 'B', '<空>']
    assert [chart['count'], len(b64decode(chart['groups'][0]['points']))] == [4, 32]
    assert struct.unpack('<2I', b64decode(chart['groups'][0]['rows'])) == (1, 6)
    assert workspace.plot_source_row(name, chart['source_snapshot'], 6) == 6


def test_scatter_and_time_trend_results_keep_interactive_payload(tmp_path):
    source = tmp_path / 'plots.csv'
    source.write_text('Time,A,B,Group\n2026-01-01,1,4,A\n2026-01-02,2,5,B\n'
                      '2026-01-03,3,6,A\n2026-01-04,4,7,B\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))

    scatter = workspace.create_scatter_result(name, 1, 2, 3, {'grid': True})
    trend = workspace.create_time_trend_result(name, [1, 2], {'time_column': 'Time'})
    assert [item['title'] for item in workspace.result_history()] == ['散点图', '时间序列图']
    assert workspace.result_history()[scatter]['has_graph']
    assert workspace.result_history()[trend]['has_graph']

    scatter_snapshot = workspace.result_snapshot(scatter)
    trend_snapshot = workspace.result_snapshot(trend)
    assert scatter_snapshot['png'].startswith('iVBORw0KGgo')
    assert scatter_snapshot['chart']['kind'] == 'scatter'
    assert scatter_snapshot['chart']['data']['count'] == 4
    assert all(group['rows'] for group in scatter_snapshot['chart']['data']['groups'])
    assert trend_snapshot['chart']['kind'] == 'time_trend'
    assert trend_snapshot['chart']['data']['series'] == [
        {'name': 'A', 'axis': 0}, {'name': 'B', 'axis': 0}]

    project = tmp_path / 'plots.dexpl'
    workspace.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.result_snapshot(scatter)['chart'] == scatter_snapshot['chart']
    assert reopened.result_snapshot(trend)['chart'] == trend_snapshot['chart']

    reopened.edit_cell(name, 0, 1, 99)
    assert reopened.result_snapshot(scatter)['chart'] == scatter_snapshot['chart']
    reopened.remove_result(scatter)
    history = reopened.result_history()
    assert len(history) == 1 and history[0]['title'] == '时间序列图'
    assert reopened.result_snapshot(0)['chart'] == trend_snapshot['chart']


def test_interactive_results_follow_sheet_rename_and_keep_viewing_after_delete(tmp_path):
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Source': pd.DataFrame({
        'Time': pd.to_datetime(['2026-01-01 00:00', '2026-01-01 01:00', '2026-01-01 02:00']),
        'A': [1., 2., 3.], 'B': [4., 5., 6.], 'Group': ['x', 'y', 'x']})})
    scatter = workspace.create_scatter_result(name, 1, 2, 3, {'grid': True})
    trend = workspace.create_time_trend_result(name, [1, 2], {'time_column': 'Time'})
    before_scatter = workspace.result_snapshot(scatter)
    before_trend = workspace.result_snapshot(trend)

    workspace.rename_dataset(name, 'Renamed')
    renamed_scatter = workspace.result_snapshot(scatter)
    renamed_trend = workspace.result_snapshot(trend)
    assert renamed_scatter['chart']['data']['source'] == 'Renamed'
    assert renamed_trend['chart']['data']['source'] == 'Renamed'
    assert workspace.result_history()[scatter]['sheet'] == 'Renamed'
    assert workspace.result_history()[trend]['sheet'] == 'Renamed'
    assert workspace.plot_source_row(
        'Renamed', renamed_scatter['chart']['data']['source_snapshot'], 1) == 1
    assert renamed_scatter['chart']['data']['groups'] == before_scatter['chart']['data']['groups']
    assert renamed_trend['chart']['data']['data'] == before_trend['chart']['data']['data']
    assert renamed_scatter['report'] == before_scatter['report']
    assert renamed_trend['report'] == before_trend['report']

    workspace.remove_dataset('Renamed')
    after_scatter = workspace.result_snapshot(scatter)
    after_trend = workspace.result_snapshot(trend)
    assert after_scatter['source'] == after_trend['source'] == 'Renamed'
    assert workspace.result_history()[scatter]['sheet'] is None
    assert workspace.result_history()[trend]['sheet'] is None
    assert 'source' not in after_scatter['chart']['data']
    assert 'source' not in after_trend['chart']['data']
    assert after_scatter['chart']['data']['groups'] == before_scatter['chart']['data']['groups']
    assert after_trend['chart']['data']['data'] == before_trend['chart']['data']['data']


def test_workspace_column_widths_persist_in_project(tmp_path):
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Display': pd.DataFrame({'A': [1], 'B': [2]})})
    assert workspace.display_settings(name) == {'column_widths': {}}
    assert workspace.set_column_widths(name, {'A': 210}) == {'column_widths': {'A': 210}}
    with pytest.raises(ValueError, match='不存在'):
        workspace.set_column_widths(name, {'Missing': 100})
    with pytest.raises(ValueError, match='列宽'):
        workspace.set_column_widths(name, {'B': 0})
    project = tmp_path / 'display.dexpl'
    workspace.save_project(project)
    assert Workspace().open_project(project) == [{'name': name, 'rows': 1, 'columns': 2, 'filtered': False}]
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.display_settings(name) == {'column_widths': {'A': 210}}


def test_workspace_clear_graphs_keeps_text_reports():
    import pandas as pd

    api = Workspace()
    name, = api._add({'Sheet': pd.DataFrame({'A': [1]})})
    common = dict(source=name, source_label=name, columns=[], parameters={},
                  time='2026-12-06 22:00:00')
    api._project['meta']['results'] = [
        {**common, 'title': '仅图形', 'blocks': [], 'png': b'graph'},
        {**common, 'title': '文本报告', 'blocks': [{'text': '保留'}], 'png': b'graph',
         'saved_name': '已保存图'},
    ]

    remaining = api.clear_graphs()

    assert [item['title'] for item in remaining] == ['文本报告']
    assert remaining[0]['has_report'] is True
    assert remaining[0]['has_graph'] is False


def test_workspace_time_processing_inspection_preview_and_write(tmp_path, monkeypatch):
    import pandas as pd
    from industrial_time import ProcessConfig, VariableConfig, process_data
    from workspace_api import wire_cell
    from worksheet_core import import_limits

    source = tmp_path / 'process.csv'
    frame = pd.DataFrame({'时间': [f'2026-03-01 00:0{i}:00' for i in range(8)],
                          'X': [1, 4, 2, 5, 6, 3, 7, 8],
                          '状态': ['运行'] * 6 + ['停机'] * 2})
    frame.to_csv(source, index=False)
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    assert workspace.time_processing_options(name)['time_column'] == 0
    inspection = workspace.inspect_time_column(name, 0)
    assert inspection['numeric_columns'] == [1]
    assert any('典型采样周期' in message for message in inspection['messages'])
    filters = [{'column': 1, 'method': 'moving_average', 'parameters': {'window': 2}}]
    preview = workspace.preview_time_processing(name, 0, '2min', 'last', filters, variable=1)
    assert preview['png'].startswith('iVBORw0KGgo')
    assert len(workspace.list_datasets()) == 1
    expected = process_data(frame, '时间', ProcessConfig('2min',
                            {'X': VariableConfig(True, 'moving_average', {'window': 2})}, 'last'))
    with monkeypatch.context() as limits:
        limits.setattr(import_limits, 'MAX_SHEETS', 1)
        with pytest.raises(ValueError, match='工作表导入上限'):
            workspace.process_time_dataset(name, 0, '2min', 'last', filters)
        for suffix, read in [('csv', pd.read_csv), ('xlsx', pd.read_excel)]:
            path = tmp_path / f'processed.{suffix}'
            assert workspace.export_time_processing(name, 0, path, '2min', 'last', filters) == preview['messages']
            exported = read(path)
            assert list(exported.columns) == list(expected.frame.columns)
            assert exported['X_raw'].tolist() == expected.frame['X_raw'].tolist()
            assert exported['X_filtered'].tolist() == pytest.approx(expected.frame['X_filtered'].tolist())
        assert len(workspace.list_datasets()) == 1
    output = workspace.process_time_dataset(name, 0, '2min', 'last', filters)
    assert preview['messages'] == output['messages'] == expected.messages
    assert workspace.page(output['name']) == [[wire_cell(cell) for cell in row]
                                               for row in expected.frame.itertuples(index=False, name=None)]
    assert workspace.page(name)[-1][1:] == [8, '停机']


@pytest.mark.parametrize('kind', ['ecdf', 'individual', 'interval', 'marginal', 'bubble', 'probability', 'stem'])
def test_workspace_stat_plot_menu(tmp_path, kind):
    from stat_plot_data import mean_interval

    source = tmp_path / 'observations.csv'
    source.write_text('X,Y,A,G\n1,2,1,A\n2,4,2,A\n3,1,0,A\n4,3,1,B\n5,2,3,B\n6,9,2,B\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    columns = [0, 1, 2] if kind == 'bubble' else [0, 1] if kind == 'marginal' else [0]
    options = {'group': 'G'} if kind in ('ecdf', 'individual', 'interval', 'bubble') else {}
    result = workspace.analyze(name, 'plot_' + kind, columns, parameters=options, remember=True)
    if kind == 'stem':
        assert '样本数 N = 6' in result['statistics']['report']
        assert result['png'] is None
    else:
        assert result['statistics']['valid_count'] == 6
        assert result['png'].startswith('iVBORw0KGgo')
    if kind == 'interval':
        assert result['statistics']['intervals']['X / A'] == list(mean_interval([1, 2, 3], .95))


@pytest.mark.parametrize(('method', 'columns', 'count'), [
    ('box_grouped', [0, 2, 3], 5), ('box_wide', [0, 1], 11),
    ('box_hue', [0, 3], 5),
    ('count_grouped', [2, 3], 6), ('count_wide', [0, 1], 11),
])
def test_workspace_box_and_count_plots(tmp_path, method, columns, count):
    source = tmp_path / 'groups.csv'
    source.write_text('X,Y,G,H\n1,2,A,L\n2,4,A,H\n,2,A,L\n4,1,B,H\n6,7,B,L\n6,2,B,H\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(name, method, columns, remember=True)
    assert result['statistics']['valid_count'] == count
    if method.startswith('count'):
        assert sum(result['statistics']['frequency']['频数'].values()) == count
    assert result['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize(('method', 'columns', 'count'), [
    ('dotplot', [0, 1, 2], 5), ('scatter_matrix', [0, 1, 2], 4),
    ('contour', [0, 1, 2], 4), ('scatter3d', [0, 1, 2], 4), ('surface', [0, 1, 2], 4),
])
def test_workspace_matrix_and_spatial_plots(tmp_path, method, columns, count):
    source = tmp_path / 'spatial.csv'
    source.write_text('X,Y,Z\n0,0,1\n0,1,2\n1,0,3\n1,1,4\n,2,5\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    if method in {'scatter3d', 'surface'}:
        other = workspace.analyze(name, method, columns, remember=True)
    result = workspace.analyze(name, method, columns, remember=True)
    assert result['statistics']['valid_count'] == count
    assert result['png'].startswith('iVBORw0KGgo')
    assert bool(result.get('rotatable')) == (method in {'scatter3d', 'surface'})
    if result.get('rotatable'):
        from base64 import b64decode

        index = result['result_index']
        layout = workspace.configure_layout(None, {'name': '旋转布局'})
        for position, source_index in enumerate((index, other['result_index'], index)):
            workspace.edit_layout_cell(layout, 'add', position, source_index)
        cells = workspace._layout(layout)['cells']
        before = cells[0]['png']
        assert before == cells[1]['png']
        cells[3] = {key: value for key, value in cells[0].items()
                    if key not in ('result_id', 'figure_id')}
        rotated = workspace.rotate_result(index, 35, -15)
        assert rotated.startswith('iVBORw0KGgo')
        assert rotated != result['png']
        assert workspace.result_snapshot(index)['png'] == rotated
        assert [cells[position]['png'] for position in range(4)] == [
            b64decode(rotated), before, b64decode(rotated), before]
        output = tmp_path / 'rotation.dexpl'
        workspace.save_project(output)
        reopened = Workspace()
        reopened.open_project(output)
        assert reopened.result_snapshot(index)['png'] == rotated
        assert reopened._layout(layout)['cells'] == cells


@pytest.mark.parametrize(('method', 'columns', 'parameters', 'count'), [
    ('bar', [0, 1], {'labels': 'label', 'horizontal': True}, 3),
    ('area', [0, 1], {}, 3),
    ('pie', [0], {'labels': 'label'}, 4),
    ('line', [0, 1, 2], {}, 3),
    ('line_wide', [0, 1, 3], {}, 7),
])
def test_workspace_legacy_basic_and_line_plots(tmp_path, method, columns, parameters, count):
    source = tmp_path / 'plot.csv'
    source.write_text('Values,Y,label,Z\n1,1,甲,2\n2,,乙,3\n3,4,甲,5\n4,5,丙,7\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(name, method, columns, parameters=parameters, remember=True)
    assert result['statistics']['valid_count'] == count
    if method == 'bar':
        assert result['statistics']['labels'] == ['甲', '甲', '丙']
    if method == 'line_wide':
        assert result['statistics']['groups'] == ['Y', 'Z']
    assert result['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize(('layout', 'columns', 'expected_count', 'groups'), [
    ('grouped', [0, 2], 4, ['A', 'B']), ('wide', [0, 1], 9, ['X', 'Y']),
    ('xy', [0, 1, 2], 4, ['A', 'B']),
])
def test_grouped_histogram_layouts(tmp_path, layout, columns, expected_count, groups):
    source = tmp_path / 'hist.csv'
    source.write_text('X,Y,G\n1,2,A\n2,4,A\n,2,A\n4,1,B\n6,7,B\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(name, f'histogram_{layout}', columns, parameters={'bins': 4}, remember=True)
    assert result['statistics'] == {'valid_count': expected_count, 'groups': groups}
    assert result['png'].startswith('iVBORw0KGgo')


def test_distribution_comparison_and_histogram_use_existing_fits(tmp_path):
    from dist_fit import compare_dist
    from scipy.stats import probplot
    from workspace_api import wire_result

    source = tmp_path / 'distribution.csv'
    source.write_text('x\n1\n2\n4\n3\n6\n1\n8\n4\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    values = [1, 2, 4, 3, 6, 1, 8, 4]
    selected = ['Normal', 'Gamma']
    actual = workspace.analyze(name, 'fit_distributions', [0], parameters={'normal': True, 'gamma': True})
    expected = compare_dist(values, selected=selected, print_out=False)
    assert [item['distribution'] for item in actual['statistics']['fits']] == [row[0] for row in expected]
    assert [item['parameters'] for item in actual['statistics']['fits']] == [wire_result(row[2]['fits']) for row in expected]
    assert any(block.get('title') == '分布比较' for block in actual['report'])
    histogram = workspace.analyze(name, 'histogram', [0], parameters={'distribution': 'Gamma'}, remember=True)
    assert histogram['statistics']['fitted_parameters'] == wire_result(
        next(row[2]['fits'] for row in expected if row[0] == 'Gamma'))
    assert histogram['png'].startswith('iVBORw0KGgo')
    qq = workspace.analyze(name, 'normal_probability_plot', [0], remember=True)
    (theoretical, ordered), _ = probplot(values, dist='norm')
    assert qq['statistics']['theoretical'] == wire_result(theoretical)
    assert qq['statistics']['ordered'] == wire_result(ordered)
    assert qq['png'].startswith('iVBORw0KGgo')


def test_descriptive_workspace_custom_percentiles_and_column_selection(tmp_path):
    from describe import describe
    from workspace_api import wire_result

    source = tmp_path / 'summary.csv'
    source.write_text('X,Y\n1,4\n2,8\n,6\n5,3\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    single = workspace.analyze(name, 'describe', [0], parameters={'percentiles': '91, 17, 111'})
    assert single['statistics'] == wire_result(describe([1., 2., 5.], percentiles=[91., 17.]))
    quantiles = next(block for block in single['report'] if block.get('title') == '百分位数')
    assert [row[0] for row in quantiles['rows']] == ['91.00%', '17.00%']
    multiple = workspace.analyze(name, 'describe_multiple', [0, 1], parameters={'Mean': False})
    report = next(block for block in multiple['report'] if block.get('title') == '描述性统计')
    assert report['headers'][:3] == ['变量', 'N', 'N*']
    assert '均值' not in report['headers']
    assert multiple['statistics']['missing'] == {'X': 1, 'Y': 0}


def test_fixed_effects_workspace_preserves_main_effects_interactions_and_type_iii(tmp_path):
    import pandas as pd
    from advanced_regression import fit_regression
    from workspace_api import wire_result

    frame = pd.DataFrame({'y': [4, 6, 7, 11, 6, 7, 12, 15], 'group': ['A'] * 4 + ['B'] * 4,
                          'x': [1, 2, 3, 4] * 2})
    source = tmp_path / 'glm.csv'
    frame.to_csv(source, index=False)
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    actual = workspace.analyze(name, 'regression_fixed_effects', [0, 1, 2], remember=True,
                               parameters={'categorical': 'group', 'terms': '[["group", "x"]]'})
    expected = fit_regression(frame, 'y', ['group', 'x'], categorical=['group'],
                              terms=[('group',), ('x',), ('group', 'x')])
    assert actual['statistics']['tables'] == wire_result(expected.tables)
    assert actual['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize(('model', 'options', 'core_options'), [
    ('Logistic', {}, {}),
    ('Nominal', {'reference': '"A"'}, {'reference': 'A'}),
    ('Ordinal', {'order': '["A","B","C"]'}, {'order': ['A', 'B', 'C']}),
])
def test_workspace_classification_regressions(tmp_path, model, options, core_options):
    import pandas as pd
    from advanced_regression import fit_regression
    from workspace_api import wire_result

    labels = 'ABACBBCCABAACABCCBACABBC'
    values = [int(value == 'A') for value in labels] if model == 'Logistic' else list(labels)
    frame = pd.DataFrame({'x': range(len(labels)), 'y': values})
    path = tmp_path / 'classification.csv'
    frame.to_csv(path, index=False)
    workspace = Workspace()
    name, = workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(name, f'regression_{model.lower()}', [1, 0], parameters=options, remember=True)
    expected = fit_regression(frame, 'y', ['x'], model=model, **core_options)
    assert result['statistics']['tables']['coefficients'] == wire_result(expected.tables['coefficients'])
    assert result['png'].startswith('iVBORw0KGgo')
    if model in ('Nominal', 'Ordinal'):
        assert workspace.regression_response_levels(name, 1) == ["'A'", "'B'", "'C'"]
        field = 'reference' if model == 'Nominal' else 'order'
        indices = [0] if model == 'Nominal' else [0, 1, 2]
        selected = workspace.analyze(name, f'regression_{model.lower()}', [1, 0],
                                     parameters={field: json.dumps({'indices': indices})})
        assert selected['statistics'] == result['statistics']


@pytest.mark.parametrize('model', ['OLS', 'WLS', 'Poisson', 'PLS', 'nonlinear'])
def test_regression_workspace_fits_and_predicts_existing_models(tmp_path, model):
    import pandas as pd
    from advanced_regression import fit_regression
    from workspace_api import wire_result

    frame = pd.DataFrame(dict(z=[1, 2, 4, 2, 1, 4, 8, 2, 0, 3, 1, 2], x=list(range(1, 13)),
                              y=[2, 5, 5, 6, 8, 9, 9, 11, 11, 13, 12, 14], weights=range(2, 14)))
    prediction = frame.iloc[:3]
    workspace = Workspace()
    for name, data in [('fit', frame), ('prediction', prediction)]:
        path = tmp_path / (name + '.csv')
        data.to_csv(path, index=False)
        workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    core_options = {
        'WLS': dict(weight='weights'), 'PLS': dict(n_components=1),
        'nonlinear': dict(formula='a + b*x', initial={'a': 1, 'b': 1}),
    }.get(model, {})
    options = {**core_options, 'prediction_dataset': 'prediction', 'chart': 'prediction'}
    if model == 'nonlinear':
        options['initial'] = json.dumps(options['initial'])
    if model == 'WLS':
        options['prediction_weight'] = 'weights'
    predictors = ['x'] if model == 'nonlinear' else ['z', 'x']
    result = workspace.analyze('fit', f'regression_{model.lower()}', [2, *[frame.columns.get_loc(c) for c in predictors]],
                               parameters=options, remember=True)
    expected = fit_regression(frame, 'y', predictors, model=model, **core_options)
    predicted = expected.predict(prediction, weight='weights' if model == 'WLS' else None)
    assert result['statistics']['tables']['coefficients'] == wire_result(expected.tables['coefficients'])
    assert result['statistics']['tables']['prediction'] == wire_result(predicted)
    assert result['png'].startswith('iVBORw0KGgo')
    if model == 'nonlinear':
        for chart in ('influence', 'comparison'):
            switched = workspace.update_regression_result(result['result_index'], chart)
            assert switched['png'].startswith('iVBORw0KGgo')
            assert switched['regression']['chart'] == chart


@pytest.mark.parametrize('model', ['ols', 'pls'])
def test_regression_workspace_accepts_selected_column_names_with_csv_punctuation(model):
    import pandas as pd
    from advanced_regression import fit_regression
    from workspace_api import wire_result

    special = '额外, "列"'
    frame = pd.DataFrame({'y': [3, 6, 7, 12, 12, 17], 'x': [1, 2, 3, 4, 5, 6],
                          special: ['a', 'b'] * 3 if model == 'ols' else [2, 6, 7, 4, 10, 8]})
    workspace = Workspace()
    name, = workspace._add({'回归': frame})
    encoded = '"额外, ""列"""'
    if model == 'ols':
        expected = fit_regression(frame, 'y', ['x', special], categorical=[special])
        result = workspace.analyze(name, 'regression_ols', [0, 1, 2], parameters={'categorical': encoded})
    else:
        expected = fit_regression(frame, ['y', special], ['x'], model='PLS', n_components=1)
        result = workspace.analyze(name, 'regression_pls', [0, 1], parameters={'responses': encoded, 'n_components': 1})
    assert result['statistics']['tables']['coefficients'] == wire_result(expected.tables['coefficients'])


def test_web_pair_correlation_reports_two_valid_pairs_and_constant_column():
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Pearson': pd.DataFrame({
        'X': [1, 2, None], 'Y': [9, 12, 99], 'Constant': [1, 1, 1],
    })})
    result = workspace.analyze(name, 'correlation', [0, 1])['statistics']['Pearson']
    assert (result['N'], result['r'], result['p']) == (2, 1, 1)
    assert result['r_l'] is None and result['r_u'] is None
    constant = workspace.analyze(name, 'correlation', [0, 2])['statistics']['Pearson']
    assert constant['r'] is None and constant['p'] is None


def test_workspace_plot_picks_training_row_and_rejects_changed_source(tmp_path):
    source = tmp_path / 'regression.csv'
    source.write_text('X,Y\n1,2\n2,5\n3,5\n4,9\n5,10\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source)
    result = workspace.analyze(name, 'regression_ols', [1, 0], parameters={'chart': 'observed'}, remember=True)
    assert result['pickable']
    _, figure, _, _ = workspace._pickable_plot
    axis = figure.axes[0]
    x, y = axis.transData.transform(axis.collections[0].get_offsets()[1])
    width, height = figure.canvas.get_width_height()
    index = result['result_index']
    assert workspace.pick_result(index, x / width, 1 - y / height) == {'name': name, 'rows': [2]}
    assert workspace.pick_result(index, 0, 0) is None
    workspace.edit_cell(name, 1, 1, '22')
    with pytest.raises(ValueError, match='来源工作表已更改'):
        workspace.pick_result(index, x / width, 1 - y / height)


def test_fitted_regression_can_change_chart_and_predict_after_source_edit(tmp_path):
    from threading import Event
    import pandas as pd
    from advanced_regression import fit_regression
    from regression_report import report_table

    fit = pd.DataFrame({'x': [1, 2, 3, 4, 5], 'y': [2, 5, 3, 8, 10]})
    validation = pd.DataFrame({'x': [2, 4]})
    workspace = Workspace()
    source, target = workspace._add({'拟合': fit.copy(), '验证': validation})
    result = workspace.analyze(source, 'regression_ols', [1, 0], remember=True,
                               parameters={'alpha': .1, 'diagnostics': False})
    index = result['result_index']
    canceled = Event()
    canceled.set()
    with pytest.raises(InterruptedError, match='回归分析已取消'):
        workspace.analyze(source, 'regression_ols', [1, 0], remember=True, cancel=canceled)
    assert not any(block.get('title') == '观测诊断' for block in result['report'])
    assert 'qq' in result['regression']['charts']
    workspace.edit_cell(source, 0, 1, '200')
    switched = workspace.update_regression_result(index, 'qq')
    assert switched['png'] != result['png']
    predicted = workspace.update_regression_result(index, 'prediction', target)
    expected = fit_regression(fit, 'y', ['x'], alpha=.1).predict(validation, alpha=.1)
    prediction_blocks = [block for block in predicted['report'] if block.get('title') == '新数据预测']
    assert len(prediction_blocks) == 1
    expected_table = report_table('prediction', expected.assign(预测工作表=target))
    assert prediction_blocks[0]['display'] == expected_table.display
    assert workspace.update_regression_result(index, 'prediction', target)['report'] == predicted['report']
    assert len(workspace.result_history()) == 1
    block_index = next(i for i, block in enumerate(predicted['report']) if block.get('title') == '新数据预测')
    exported = tmp_path / 'prediction.csv'
    workspace.export_result_table(index, block_index, exported)
    assert len(pd.read_csv(exported)) == len(validation)
    project = tmp_path / 'regression.dexpl'
    workspace.save_project(project)
    workspace.open_project(project)
    reopened = workspace.result_snapshot(index)
    assert reopened['report'] == predicted['report']
    assert reopened['png'] == predicted['png']
    assert reopened['regression'] is None


def test_ols_reprediction_keeps_prediction_source_across_results(tmp_path):
    import pandas as pd

    workspace = Workspace()
    workspace._add({'A': pd.DataFrame({'X': [1, 2, 3, 4, 5, 6], 'Y': [2, 5, 4, 9, 9, 14]}),
                    'B': pd.DataFrame({'X': [2, 4]}), 'C': pd.DataFrame({'X': [3, 7]})})
    result = workspace.analyze('A', 'regression_ols', [1, 0], remember=True,
                               parameters={'prediction_dataset': 'B', 'chart': 'prediction'})
    index = result['result_index']
    assert result['prediction_sheet'] == 'B'
    assert result['prediction_weight'] is None
    updated = workspace.update_regression_result(index, 'prediction', 'C')
    assert (updated['prediction_sheet'], updated['prediction_weight']) == ('C', None)
    assert workspace.result_history()[index]['prediction_sheet'] == 'C'
    block = next(block for block in updated['report'] if block.get('title') == '新数据预测')
    assert block['headers'][-1] == '预测工作表'
    assert [row[-1] for row in block['rows']] == ['C', 'C']
    path = tmp_path / 'ols.dexpl'
    workspace.save_project(path)
    workspace.open_project(path)
    reopened = workspace.result_snapshot(index)
    assert (reopened['source'], reopened['prediction_sheet']) == ('A', 'C')
    exported = tmp_path / 'ols.csv'
    block_index = next(i for i, item in enumerate(reopened['report']) if item.get('title') == '新数据预测')
    workspace.export_result_table(index, block_index, exported)
    assert pd.read_csv(exported)['预测工作表'].tolist() == ['C', 'C']


def test_prediction_source_follows_target_sheet_rename_and_removal(tmp_path):
    import pandas as pd

    workspace = Workspace()
    workspace._add({'A': pd.DataFrame({'X': [1, 2, 3, 4, 5, 6], 'Y': [2, 5, 4, 9, 9, 14]}),
                    'B': pd.DataFrame({'X': [2, 4]}), 'C': pd.DataFrame({'X': [3, 7]})})
    index = workspace.analyze('A', 'regression_ols', [1, 0], remember=True,
                              parameters={'prediction_dataset': 'C', 'chart': 'prediction'})['result_index']
    workspace.rename_dataset('C', 'Target')
    snapshot = workspace.result_snapshot(index)
    assert snapshot['prediction_sheet'] == 'Target'
    # The stored report keeps the text produced at prediction time; the result
    # metadata, history and re-prediction follow the renamed sheet.
    block = next(block for block in snapshot['report'] if block.get('title') == '新数据预测')
    assert [row[-1] for row in block['rows']] == ['C', 'C']
    updated = workspace.update_regression_result(index, 'prediction', 'Target')
    block = next(block for block in updated['report'] if block.get('title') == '新数据预测')
    assert [row[-1] for row in block['rows']] == ['Target', 'Target']
    path = tmp_path / 'renamed.dexpl'
    workspace.save_project(path)
    workspace.remove_dataset('Target')
    assert 'prediction_sheet' not in workspace.result_snapshot(index)
    assert workspace.result_snapshot(index)['source'] == 'A'
    workspace.save_project(tmp_path / 'removed.dexpl')


def test_wls_reprediction_uses_current_target_weights_and_persists_context(tmp_path, monkeypatch):
    import pandas as pd
    import project_results
    from advanced_regression import fit_regression

    train = pd.DataFrame({'X': [1, 2, 3, 4, 5, 6], 'Y': [2, 5, 4, 9, 9, 14], 'train_w': [1, 2, 1, 3, 2, 1]})
    b = pd.DataFrame({'X': [2, 4], 'b_w': [2, 3]})
    c = pd.DataFrame({'X': [3, 7], 'c_w': [4, 8]})
    workspace = Workspace()
    workspace._add({'A': train, 'B': b, 'C': c})
    rendered = []
    figure_png = project_results.figure_png

    def capture(figure, **options):
        rendered.append(figure.axes[0].get_title())
        return figure_png(figure, **options)

    monkeypatch.setattr(project_results, 'figure_png', capture)
    result = workspace.analyze('A', 'regression_wls', [1, 0], remember=True,
                               parameters={'weight': 'train_w', 'prediction_dataset': 'B',
                                           'prediction_weight': 'b_w', 'chart': 'prediction'})
    index = result['result_index']
    assert (result['prediction_sheet'], result['prediction_weight']) == ('B', 'b_w')
    assert rendered[-1].endswith(' · B')
    before = workspace.result_snapshot(index)
    with pytest.raises(ValueError):
        workspace.update_regression_result(index, 'prediction', 'C', 'b_w')
    assert workspace.result_snapshot(index) == before
    assert workspace.result_history()[index]['prediction_sheet'] == 'B'

    model = fit_regression(train, 'Y', ['X'], model='WLS', weight='train_w')
    for weight in (None, 'c_w'):
        result = workspace.update_regression_result(index, 'prediction', 'C', weight)
        assert (result['prediction_sheet'], result['prediction_weight']) == ('C', weight)
        assert workspace.result_history()[index]['sheet'] == 'A'
        assert workspace.result_history()[index]['prediction_sheet'] == 'C'
        block_index = next(i for i, block in enumerate(result['report']) if block.get('title') == '新数据预测')
        block = result['report'][block_index]
        expected = model.predict(c, weight=weight)
        for row, (_, reference) in zip(block['rows'], expected.iterrows()):
            actual = dict(zip(block['headers'], row))
            assert actual['预测工作表'] == 'C' and actual['预测权重列'] == weight
            assert actual['预测值'] == pytest.approx(reference['predicted'])
            assert actual['均值置信下限'] == pytest.approx(reference['mean_ci_lower'])
            assert actual['观测预测下限'] == (None if weight is None else pytest.approx(reference['pi_lower']))
        assert rendered[-1].endswith(' · C')

    path = tmp_path / 'wls.dexpl'
    workspace.save_project(path)
    workspace.open_project(path)
    reopened = workspace.result_snapshot(index)
    assert (reopened['source'], reopened['prediction_sheet'], reopened['prediction_weight']) == ('A', 'C', 'c_w')
    assert reopened['png'] == result['png'] and reopened['report'] == result['report']
    exported = tmp_path / 'wls.csv'
    workspace.export_result_table(index, block_index, exported)
    exported = pd.read_csv(exported)
    assert exported['预测工作表'].tolist() == ['C', 'C']
    assert exported['预测权重列'].tolist() == ['c_w', 'c_w']


@pytest.mark.parametrize(('split', 'chart'), [('stage', 'I-MR'), ('time', 'Xbar-R'), ('stage', 'Xbar-S')])
def test_phase_control_chart_workspace_reuses_analysis(tmp_path, split, chart):
    import pandas as pd
    from improvement_chart import analyze_improvement
    from workspace_api import wire_result

    frame = pd.DataFrame({'X': [1, 3, 2, 5, 4, 3, 4, 5, 2, 4, 3, 5],
                          'stage': ['前'] * 6 + ['后'] * 6, 'time': range(12)})
    path = tmp_path / 'comparison.csv'
    frame.to_csv(path, index=False)
    workspace = Workspace()
    name, = workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    options = dict(chart=chart, limit_mode='baseline')
    if chart != 'I-MR':
        options['subgroup_size'] = 2
    if split == 'time':
        options['cutoff'] = '6'
    actual = workspace.analyze(name, f'spc_compare_{split}', [0, frame.columns.get_loc(split)],
                               parameters=options, remember=True)
    expected = analyze_improvement(frame, 'X', split=split, **{split: split}, **options)
    assert actual['statistics']['tables'] == wire_result(expected.tables)
    assert actual['statistics']['charts'] == wire_result(expected.plot)
    assert actual['png'].startswith('iVBORw0KGgo')


def test_crossed_and_nested_grr_workspace_reuse_core(tmp_path):
    import pandas as pd
    from GRR import grr_master, grr_nested
    from workspace_api import wire_result

    workspace = Workspace()
    crossed = [(i * 1.9 + j * .2 + k * .12 + i * j * .04, f'P{i}', f'O{j}')
               for j in range(2) for i in range(3) for k in range(3)]
    nested = [(i * 1.9 + j * .2 + k * .12 + i * j * .04, f'P{j}{i}', f'O{j}')
              for j in range(2) for i in range(3) for k in range(3)]
    for method, rows, core in [('crossed', crossed, grr_master), ('nested', nested, grr_nested)]:
        path = tmp_path / (method + '.csv')
        pd.DataFrame(rows, columns=['Y', 'part', 'op']).to_csv(path, index=False)
        name, = workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
        y, part, op = zip(*workspace.page(name))
        expected = core(y=list(y), part=list(part), op=list(op))
        result = workspace.analyze(name, f'gage_rr_{method}', [0, 1, 2], remember=True)
        assert result['statistics'] == wire_result(expected)
        assert any(block['kind'] == 'table' for block in result['report'])
        if method == 'crossed':
            assert result['png'].startswith('iVBORw0KGgo')
            for mode in ('AIAG (ANOVA)', 'EMP (ANOVA)', 'XBAR/R'):
                options = {'mode': mode, 'alpha': -1}
                modeled = workspace.analyze(name, 'gage_rr_crossed', [0, 1, 2], parameters=options)
                assert modeled['statistics'] == wire_result(grr_master(
                    y=list(y), part=list(part), op=list(op), mode=mode, alpha=.05))
            one_operator = workspace.analyze(name, 'gage_rr_crossed', [0, 1])
            assert one_operator['statistics'] == wire_result(grr_master(y=list(y), part=list(part), op=None))


@pytest.mark.parametrize('means, expected', [
    ((0, 2, 4, 2), (1, .5)), ((0, 0, 4, 4), ('inf', 0)),
])
def test_grr_random_effect_report_survives_reopen_and_numeric_export(tmp_path, means, expected):
    import csv
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'GRR': pd.DataFrame({
        'Y': [mean + error for mean in means for error in (-.1, .1)],
        'Part': ['A'] * 4 + ['B'] * 4,
        'Operator': ['X', 'X', 'Y', 'Y'] * 2,
    })})
    result = workspace.analyze(name, 'gage_rr_crossed', [0, 1, 2], remember=True)
    index = result['result_index']
    block = next(i for i, item in enumerate(result['report'])
                 if item.get('title') == 'GRR 交互项筛选：完整模型 ANOVA')
    path = tmp_path / 'grr.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    f, p = reopened.result_snapshot(index)['report'][block]['rows'][0][4:]
    assert f == (expected[0] if isinstance(expected[0], str) else pytest.approx(expected[0]))
    assert p == pytest.approx(expected[1])
    output = tmp_path / 'grr.csv'
    reopened.export_result_table(index, block, output)
    with output.open(encoding='utf-8-sig', newline='') as stream:
        exported = list(csv.reader(stream))[1]
    assert float(exported[4]) == pytest.approx(float(expected[0]))
    assert float(exported[5]) == pytest.approx(expected[1])


def test_advanced_and_rare_spc_match_existing_core(tmp_path):
    from threading import Event
    import pandas as pd

    from advanced_spc import analyze_spc, rare_event_chart
    from workspace_api import wire_result

    frame = pd.DataFrame({'X': [1, 3, 4, 5, 2, 3, 8, 2], 'Y': [2, 4, 5, 2, 7, 8, 3, 5]})
    baseline = frame.iloc[::-1].reset_index(drop=True)
    workspace = Workspace()
    for name, data in [('spc', frame), ('baseline', baseline)]:
        path = tmp_path / (name + '.csv')
        data.to_csv(path, index=False)
        workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    cases = [
        ('spc_ewma', [0, 1], {'baseline': 'baseline'},
         analyze_spc(frame, ['X'], subgroup_size='Y', baseline=baseline)),
        ('spc_t2', [0, 1], {}, analyze_spc(frame, ['X', 'Y'], kind='T2')),
        ('spc_nelson', [0], {'rules': '1,3'}, analyze_spc(frame, ['X'], kind='Nelson', rules=(1, 3))),
        ('spc_cusum', [0], {'mean': 3, 'sigma': 2}, analyze_spc(frame, ['X'], kind='CUSUM', mean=3, sigma=2)),
        ('spc_rare_g', [0], {}, rare_event_chart(frame, 'X')),
        ('spc_rare_g', [0], {'input_kind': 'until'}, rare_event_chart(frame, 'X', input_kind='until')),
        ('spc_rare_t', [0], {'distribution': 'weibull'}, rare_event_chart(frame, 'X', kind='T', distribution='weibull')),
    ]
    for method, columns, options, expected in cases:
        result = workspace.analyze('spc', method, columns, parameters=options, remember=True)
        assert result['statistics']['tables'] == wire_result(expected.tables)
        assert result['statistics']['notes'] == expected.notes
        assert result['png'].startswith('iVBORw0KGgo')
    workspace.filter_dataset('baseline', 0, '2', '>')
    filtered = workspace.analyze('spc', 'spc_ewma', [0, 1], parameters={'baseline': 'baseline'})
    expected_filtered = analyze_spc(frame, ['X'], subgroup_size='Y', baseline=baseline.loc[baseline.X > 2])
    assert filtered['statistics']['tables'] == wire_result(expected_filtered.tables)
    canceled = Event()
    canceled.set()
    for method in ('spc_ewma', 'spc_rare_t'):
        with pytest.raises(InterruptedError, match='分析已取消'):
            workspace.analyze('spc', method, [0], remember=True, cancel=canceled)
    assert len(workspace.result_history()) == len(cases)


def test_variable_spc_workspaces_match_shared_limits(tmp_path):
    from control_chart import median_chart_limits, xBar_R, xBar_S, x_mR
    from workspace_api import wire_result

    source = tmp_path / 'variable.csv'
    source.write_text('X,batch,Y,label\n1,10,2,A\n2,10,4,B\n3,20,1,\n5,20,6,\n2,30,4,\n4,30,7,\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    individual = [1., 2., 3., 5., 2., 4.]
    groups = [[1., 2.], [3., 5.], [2., 4.]]
    wide = [[1., 2.], [2., 4.], [3., 1.], [5., 6.], [2., 4.], [4., 7.]]
    cases = [
        ('spc_i_mr', [0], {'span': 3}, x_mR(individual, 3)),
        ('spc_i', [0], {}, x_mR(individual, 2)),
        ('spc_mr', [0], {}, x_mR(individual, 2)),
        ('spc_xbar_r', [0, 1], {}, xBar_R(groups)),
        ('spc_xbar_s', [0, 1], {}, xBar_S(groups)),
        ('spc_xbar_r_fixed', [0], {'size': 2}, xBar_R(groups)),
        ('spc_xbar', [0, 1], {'estimate': 'S'}, xBar_S(groups)),
        ('spc_r', [0, 1], {}, xBar_R(groups)),
        ('spc_s', [0, 1], {}, xBar_S(groups)),
        ('spc_median_wide', [0, 2], {}, median_chart_limits(wide)),
    ]
    for method, columns, options, expected in cases:
        result = workspace.analyze(name, method, columns, parameters=options, remember=True)
        for limit in ('lcl1', 'bar1', 'ucl1', 'n'):
            assert result['statistics']['limits'][limit] == wire_result(expected[limit])
        assert result['png'].startswith('iVBORw0KGgo')
    grouped = workspace.analyze(name, 'spc_xbar_r', [0, 1, 3], remember=True)
    group_table = next(block for block in grouped['report'] if len(block.get('rows', [])) == 3
                       and block.get('headers', [])[:2] == ['点号', '子组/时间标识'])
    assert [row[1] for row in group_table['rows']] == ['A', 20, 30]
    wide_result = workspace.analyze(name, 'spc_median_wide', [0, 2], parameters={'label_column': 3})
    wide_table = next(block for block in wide_result['report'] if len(block.get('rows', [])) == 6
                      and block.get('headers', [])[:2] == ['点号', '子组/时间标识'])
    assert [row[1] for row in wide_table['rows'][:2]] == ['A', 'B']


@pytest.mark.parametrize('chart', ['p', 'np', 'c', 'u'])
def test_attribute_spc_workspace_matches_legacy_reports(tmp_path, chart):
    from control_chart import cu_plot, p_np_plot
    from matplotlib.figure import Figure
    from stat_table import StatTable
    from workspace_api import wire_result

    source = tmp_path / 'control.csv'
    source.write_text('count,size,label\n0,10,甲\n1,11,乙\n2,12,丙\n8,13,丁\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    variable_size = chart in ('p', 'u')
    options = {'size': 10} if chart == 'np' else {}
    result = workspace.analyze(name, f'spc_{chart}', [0, 1, 2] if variable_size else [0, 2],
                               parameters=options, remember=True)
    blocks = []
    counts = [0, 1, 2, 8]
    sizes = [10, 11, 12, 13] if variable_size else [options.get('size', 1)] * 4
    common = dict(n=sizes, ax=Figure().add_subplot(), xLabels=['甲', '乙', '丙', '丁'],
                  detect_rules=True, print_out=True, print_port=blocks.append)
    events = (p_np_plot(p=[x / n for x, n in zip(counts, sizes)], NP=chart == 'np', **common)
              if chart in ('p', 'np') else cu_plot(c=counts, C=chart == 'c', **common))
    expected = [dict(title=block.title, headers=block.headers, rows=block.values)
                for block in blocks if isinstance(block, StatTable)]
    assert result['statistics'] == wire_result(dict(tables=expected, events=events))
    assert result['png'].startswith('iVBORw0KGgo')


def test_attribute_agreement_explicit_and_inferred_trials(tmp_path):
    source = tmp_path / 'agreement.csv'
    rows = ['sample,rater,rating,trial,standard']
    for sample, rating in enumerate(['低', '中', '高', '中'], start=1):
        for rater in ('A', 'B'):
            for trial in (1, 2):
                response = '低' if (sample, rater, trial) == (2, 'B', 2) else rating
                rows.append(f'{sample},{rater},{response},{trial},{rating}')
    source.write_text('\n'.join(rows), encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    options = dict(standard_column=4, scale='有序', order='低，中，高')
    explicit = workspace.analyze(name, 'attribute_agreement', [0, 1, 2],
                                 parameters=dict(options, trial_column=3), remember=True)
    inferred = workspace.analyze(name, 'attribute_agreement', [0, 1, 2],
                                 parameters=options, remember=True)
    assert explicit['statistics']['tables'] == inferred['statistics']['tables']
    assert inferred['statistics']['warnings'][1:] == explicit['statistics']['warnings']
    assert explicit['png'].startswith('iVBORw0KGgo')


def test_gage_reports_and_charts_share_core(tmp_path):
    from GRR import gage_linearity, type1_gage
    from workspace_api import wire_result

    source = tmp_path / 'gage.csv'
    source.write_text('X,ref,part\n1.1,1,A\n0.9,1,A\n2.3,2,B\n2.1,2,B\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    measurements = [1.1, .9, 2.3, 2.1]
    options = dict(reference=1.5, tolerance=3, percent=20, multiplier=6)
    study = workspace.analyze(name, 'type1_gage', [0], parameters=options, remember=True)
    assert study['statistics'] == wire_result(type1_gage(measurements, **options))
    linearity = workspace.analyze(name, 'gage_linearity', [0, 1, 2], remember=True)
    _, coefficients, parts, _ = gage_linearity(measurements, [1, 1, 2, 2], ['A', 'A', 'B', 'B'])
    assert linearity['statistics']['coefficients'] == wire_result(coefficients)
    assert linearity['statistics']['parts'] == wire_result(parts)
    assert study['png'].startswith('iVBORw0KGgo')
    assert linearity['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize('split', ['stage', 'time'])
def test_capability_comparison_workspace_matches_core(tmp_path, split):
    import pandas as pd

    from capability_compare import analyze_capability_comparison
    from workspace_api import wire_result

    frame = pd.DataFrame({'X': [1, 3, 2, 5, 4, 3, 4, 5, 2, 4, 3, 5],
                          'stage': ['前'] * 6 + ['后'] * 6, 'time': range(12),
                          'batch': [i // 2 for i in range(12)]})
    path = tmp_path / 'comparison.csv'
    frame.to_csv(path, index=False)
    workspace = Workspace()
    name, = workspace.import_file(path, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    options = dict(lsl=0, usl=6, **({'cutoff': '6'} if split == 'time' else {}))
    result = workspace.analyze(name, f'capability_compare_{split}',
                               [0, frame.columns.get_loc(split), 3],
                               parameters=options, remember=True)
    expected = analyze_capability_comparison(frame, 'X', split=split, subgroup_ids=frame['batch'],
                                             **{split: split}, **options)
    assert result['statistics']['tables'] == wire_result(expected.tables)
    assert result['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize('poisson', [False, True])
def test_discrete_capability_workspace_matches_core(tmp_path, poisson):
    from capability import analyze_binomial_capability, analyze_poisson_capability
    from workspace_api import wire_result

    source = tmp_path / 'counts.csv'
    source.write_text('count,size\n2,15\n4,20\n1,10\n3,17\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    method = 'poisson_capability' if poisson else 'binomial_capability'
    core = analyze_poisson_capability if poisson else analyze_binomial_capability
    parameters = {'confidence': .90, **({'target': .1} if poisson else {})}
    for columns, sizes in [([0, 1], [15, 20, 10, 17]), ([0], 16)]:
        options = {**parameters, **({'fixed': sizes} if isinstance(sizes, int) else {})}
        actual = workspace.analyze(name, method, columns, parameters=options, remember=True)
        summary, groups = core([2, 4, 1, 3], sizes, **parameters)
        assert actual['statistics'] == wire_result({'summary': summary, 'groups': groups})
        assert actual['png'].startswith('iVBORw0KGgo')


def test_report_pages_preserve_saved_rows_and_full_export(tmp_path):
    import pandas as pd

    source = tmp_path / 'series.csv'
    source.write_text('X\n' + '\n'.join(str((i * 7) % 13) for i in range(205)), encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    options = dict(analysis='correlation', lags=2, chart='无')
    result = workspace.analyze(name, 'time_series', [0], parameters=options, remember=True,
                               include_statistics=False, report_limit=100)
    index = result['result_index']
    block = next(i for i, item in enumerate(result['report']) if item.get('title') == '分析数据')
    assert result['report'][block]['total_rows'] == 205
    assert len(result['report'][block]['display']) == 100
    path = tmp_path / 'saved.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    full = reopened.result_snapshot(index)['report'][block]['display']
    assert reopened.result_table_page(index, block, 100, 100) == full[100:200]
    assert reopened.result_table_page(index, block, 200, 100) == full[200:]
    dataset = reopened.result_table_to_dataset(index, block)
    raw = reopened.result_snapshot(index)['report'][block]['rows']
    assert reopened.page(dataset, 0, 205) == raw
    for suffix, read in [('csv', pd.read_csv), ('xlsx', pd.read_excel)]:
        table_path = tmp_path / f'table.{suffix}'
        reopened.export_result_table(index, block, table_path)
        actual_table = read(table_path, dtype=object, keep_default_na=False)
        assert actual_table.shape[0] == 205
        assert int(actual_table.iloc[-1, 0]) == raw[-1][0]
        assert actual_table.iloc[-1, 1] == raw[-1][1]
    image = tmp_path / 'table.png'
    reopened.export_result_table(index, block, image)
    assert image.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert len(reopened.result_table_clipboard(index, block).splitlines()) == 206
    assert reopened.result_table_to_dataset(index, block) != dataset
    actual, expected = tmp_path / 'actual.txt', tmp_path / 'expected.txt'
    reopened.export_result(index, actual)
    workspace.export_report(name, 'time_series', [0], expected, parameters=options)
    assert actual.read_text(encoding='utf-8').rstrip() == expected.read_text(encoding='utf-8').rstrip()


@pytest.mark.parametrize('generators', [[], ['D=ABC']])
def test_workspace_two_level_design_keeps_lineage_and_matches_core(tmp_path, generators):
    from doe_analysis import analyze_factorial
    from doe_fractional_analysis import analyze_fractional
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    factors = [dict(factor_id=label, name=label, low=-1, high=1) for label in 'ABCD']
    name = workspace.create_two_level_design(factors, ['Y'], seed=31, replicates=2, generators=generators)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    with pytest.raises(ValueError, match='只允许修改响应列'):
        workspace.edit_cell(name, 0, labels.index('设定_A'), '2')
    measurements = workspace.page(name)
    for i, row in enumerate(measurements):
        workspace.edit_cell(name, i, response, str(2 + .5 * i + 3 * row[labels.index('设定_A')]))
    assert workspace.edit_history(name)
    assert workspace.edit_history(name, redo=True)
    path = tmp_path / 'design.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    core = analyze_fractional if generators else analyze_factorial
    expected = core(record['table'], record['meta']['doe'], 'Y')
    reopened = Workspace()
    reopened.open_project(path)
    actual = reopened.analyze(name, 'doe_two_level', [response], remember=True)
    assert actual['statistics']['anova'] == wire_result(expected['anova'])
    assert actual['statistics']['coefficients'] == wire_result(expected['coefficients'])
    assert actual['png'].startswith('iVBORw0KGgo')
    assert actual['statistics']['plot_factors'] == ['A', 'B']
    figure = Workspace._analysis_figure('doe_two_level', dict(expected, plot_factors=['A', 'B']), {})
    titles = [axis.get_title() for axis in figure.axes]
    assert any('主效应' in title for title in titles)
    assert any('A × B 交互图' in title for title in titles)
    assert any('Pareto' in title for title in titles)
    from doe_analysis import cube_plot_points

    cube = reopened.analyze(name, 'doe_two_level', [response], remember=True, parameters={
        'plot_kind': '因子立方体图', 'cube_axes': 'A; B; C', 'cube_high': 'D', 'cube_fitted': True,
    })
    assert cube['statistics']['cube']['points'] == wire_result(cube_plot_points(expected, list('ABC'), {'D': 1}, True))
    assert cube['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize('generator, response_term, noisy', [
    ('C=AB', 'A', False), ('C=AB', 'BC', False), ('C=-AB', 'BC', True),
])
def test_fractional_doe_web_report_preserves_signed_alias_and_intervals(tmp_path, generator, response_term, noisy):
    from itertools import product
    import pandas as pd

    workspace = Workspace()
    factors = [dict(factor_id=label, name=label, low=-1, high=1) for label in 'ABC']
    name = workspace.create_two_level_design(factors, ['Y'], seed=31, replicates=2, generators=[generator])
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    counts = {}
    for i, row in enumerate(workspace.page(name)):
        a, b, c = [row[labels.index('设定_' + factor)] for factor in 'ABC']
        counts[a, b] = counts.get((a, b), 0) + 1
        noise = (-.2 if counts[a, b] == 1 else .2) if noisy else 0
        workspace.edit_cell(name, i, response, str(8 * (a if response_term == 'A' else b * c) + noise))
    assert set(counts) == set(product([-1, 1], repeat=2))
    result = workspace.analyze(name, 'doe_two_level', [response], remember=True)
    index = result['result_index']
    block = next(i for i, item in enumerate(result['report']) if item.get('title') == '系数与别名组效应')
    table = result['report'][block]
    row = next(item for item in table['rows'] if item[0] == 'A')
    signed = row[1].split(' = ')
    assert [term.lstrip('-') for term in signed] == ['A', 'B*C']
    negative = '-' in generator
    assert (signed[0].startswith('-') != signed[1].startswith('-')) is negative
    assert row[2] == pytest.approx(-8 if negative else 8)
    aliases = next(item for item in result['report'] if item.get('title') == '别名与代表项')
    assert len(aliases['rows']) == 4
    assert ['A', row[1], '已纳入当前模型'] in aliases['rows']
    if noisy:
        assert row[-2] < row[2] < row[-1]
        from scipy.stats import t
        margin = t.ppf(.975, 4) * .2 / 2
        assert row[-2:] == pytest.approx([row[2] - margin, row[2] + margin])
    path = tmp_path / 'fraction.dexpl'
    workspace.save_project(path)
    workspace.open_project(path)
    assert workspace.result_snapshot(index)['report'][block] == table
    output = tmp_path / 'aliases.csv'
    workspace.export_result_table(index, block, output)
    assert pd.read_csv(output).set_index('代表项').loc['A', '完整别名组'] == row[1]


@pytest.mark.parametrize('ss_type', ['I', 'III'])
def test_workspace_general_factorial_matches_core_after_project_reopen(tmp_path, ss_type):
    from doe_general_factorial_analysis import analyze_general_factorial
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    name = workspace.create_general_factorial_design([
        dict(factor_id='A', name='温度', level_type='numeric', levels=[100, 150, 200]),
        dict(factor_id='B', name='工艺', level_type='text', levels=['甲', '乙']),
    ], ['Y'], seed=31, replicates=4, block_replicates=True)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for i, row in enumerate(workspace.page(name)):
        workspace.edit_cell(name, i, response, str(i % 7 + row[labels.index('设定_A')] / 10))
    path = tmp_path / 'general.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    expected = analyze_general_factorial(record['table'], record['meta']['doe'], 'Y', ss_type=ss_type)
    reopened = Workspace()
    reopened.open_project(path)
    options = reopened.design_analysis_options(name, 'general_full_factorial')
    assert options['factors'] == [{'id': 'A', 'name': '温度'}, {'id': 'B', 'name': '工艺'}]
    assert options['responses'] == ['响应_Y']
    assert options['ss_types'] == ['I', 'III'] and options['model_order'] == 2
    actual = reopened.analyze(name, 'doe_general_factorial', [response],
                              parameters={'ss_type': ss_type, 'main_factor': 'B'}, remember=True)
    for key in ('anova', 'marginal_means', 'cell_means', 'residuals'):
        assert actual['statistics'][key] == wire_result(expected[key])
    assert actual['png'].startswith('iVBORw0KGgo')
    assert actual['statistics']['plot_factors'] == ['B', 'A']
    anova = next(block for block in actual['report'] if block.get('title', '').startswith('分类因子 ANOVA'))
    assert ('可估计性' in anova['headers']) == (ss_type == 'III')
    with pytest.raises(ValueError, match='两个不同的因子'):
        reopened.analyze(name, 'doe_general_factorial', [response],
                         parameters={'main_factor': 'B', 'interaction_factor': 'B'})


def test_workspace_plackett_burman_matches_core_after_project_reopen(tmp_path):
    from doe_screening_analysis import analyze_pb
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    name = workspace.create_plackett_burman_design([
        dict(factor_id='F1', name='温度', low=100, high=200),
        dict(factor_id='F2', name='工艺', level_type='text', levels=['甲', '乙']),
        dict(factor_id='F3', name='速度', low=1, high=2),
    ], ['Y'], seed=9, replicates=2, center_points=1, block_replicates=True)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for i, row in enumerate(workspace.page(name)):
        workspace.edit_cell(name, i, response, str(i % 7 + row[labels.index('设定_F1')] / 10))
    assert sum(row[labels.index('点类型')] == 'pseudo_center' for row in workspace.page(name)) == 4
    path = tmp_path / 'pb.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    expected = analyze_pb(record['table'], record['meta']['doe'], 'Y')
    reopened = Workspace()
    reopened.open_project(path)
    actual = reopened.analyze(name, 'doe_plackett_burman', [response], remember=True,
                              parameters={'effect_plot': '半正态', 'main_factor': 'F2', 'interaction_factor': 'F3'})
    for key in ('coefficients', 'residuals', 'alias_matrix', 'curvature'):
        assert actual['statistics'][key] == wire_result(expected[key])
    assert actual['statistics']['plot_factors'] == ['F2', 'F3']
    assert actual['png'].startswith('iVBORw0KGgo')
    heatmap = tmp_path / 'alias.png'
    reopened.export_analysis_chart(name, 'doe_plackett_burman', [response], heatmap,
                                   parameters={'effect_plot': '别名热图'})
    assert heatmap.read_bytes().startswith(b'\x89PNG')


def test_workspace_definitive_screening_terms_match_original_core(tmp_path):
    from doe_screening_analysis import analyze_dsd, screening_contrast
    from doe_stepwise import select_dsd_stepwise
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    name = workspace.create_definitive_screening_design([
        dict(factor_id='F1', name='温度', low=100, high=200),
        dict(factor_id='F2', name='速度', low=1, high=2),
        dict(factor_id='F3', name='工艺', level_type='text', levels=['甲', '乙']),
    ], ['Y'], seed=42, replicates=2, blocks=2, center_points=2)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for index, row in enumerate(workspace.page(name)):
        workspace.edit_cell(name, index, response, str(30 + index % 7 + row[labels.index('设定_F1')] / 10))
    path = tmp_path / 'screening.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    expected = analyze_dsd(record['table'], record['meta']['doe'], 'Y',
                           terms=[('F1',), ('F2',), ('F3',), ('F1', 'F1'), ('F1', 'F2')])
    actual = workspace.analyze(name, 'doe_definitive_screening', [response], remember=True,
                               parameters={'terms': 'F1;F2;F3;F1^2;F1*F2', 'contrast': 'F1=1;F2=-1'})
    for key in ('coefficients', 'residuals', 'estimable', 'alias_matrix'):
        assert actual['statistics'][key] == wire_result(expected[key])
    weights = [1 if term == 'F1' else -1 if term == 'F2' else 0 for term in expected['names']]
    assert actual['statistics']['contrast'] == wire_result(screening_contrast(expected, weights))
    assert actual['png'].startswith('iVBORw0KGgo')
    quadratic = workspace.analyze(name, 'doe_definitive_screening', [response],
                                  parameters={'screening_model': '主效应与平方'})
    expected_quadratic = analyze_dsd(record['table'], record['meta']['doe'], 'Y',
                                     terms=[('F1',), ('F2',), ('F3',), ('F1', 'F1'), ('F2', 'F2')])
    assert quadratic['statistics']['names'] == wire_result(expected_quadratic['names'])
    assert quadratic['statistics']['coefficients'] == wire_result(expected_quadratic['coefficients'])
    for method, criterion in [('stepwise', None), ('forward', None), ('backward', None),
                              ('information_criteria', 'aicc'), ('information_criteria', 'bic')]:
        candidates = [('F1',), ('F2',), ('F3',), ('F1', 'F1'), ('F1', 'F2')]
        options = {'selection_method': method, 'candidates': 'F1;F2;F3;F1^2;F1*F2', 'forced': 'F1'}
        if criterion:
            options['criterion'] = 'AICc' if criterion == 'aicc' else 'BIC'
        expected = select_dsd_stepwise(record['table'], record['meta']['doe'], 'Y', method=method,
                                       criterion=criterion, forced=[('F1',)], candidates=candidates)
        selected = workspace.analyze(name, 'doe_dsd_selection', [response], parameters=options)
        assert selected['statistics']['coefficients'] == wire_result(expected.pop('analysis')['coefficients'])
        assert selected['statistics']['selection'] == wire_result(expected)
        assert any(block.get('title') == '选模汇总' for block in selected['report'])


@pytest.mark.parametrize('family', ['screening', 'factorial', 'rsm'])
def test_workspace_binary_doe_matches_original_grouped_fit(tmp_path, family, monkeypatch):
    from doe_bbd import create_bbd
    from doe_binary_analysis import analyze_binary_doe, predict_binary_probability
    from doe_core import DesignSpec, FactorSpec
    from worksheet_io import read_project_file, write_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    factors = [dict(factor_id=key, name=key, low=-1, high=1) for key in 'ABC']
    responses = ['Events', 'Trials']
    if family == 'screening':
        name = workspace.create_definitive_screening_design(factors, responses, replicates=2)
    elif family == 'factorial':
        name = workspace.create_two_level_design(factors, responses, replicates=2)
    else:
        spec = DesignSpec('binary', tuple(FactorSpec(**factor) for factor in factors), tuple(responses),
                          design_type='box_behnken', seed=37)
        frame, metadata = create_bbd(spec)
        name = '响应面'
        path = tmp_path / 'source.dexpl'
        write_project_file(path, {'meta': {}, name: {'table': frame, 'meta': {'doe': metadata}}})
        workspace.open_project(path)
    schema = [column['name'] for column in workspace.schema(name)]
    events, trials = [schema.index(f'响应_{response}') for response in responses]
    for i, values in enumerate(workspace.page(name)):
        workspace.edit_cell(name, i, events, str(8 + i % 3 + int(values[schema.index('设定_A')] > 0)))
        workspace.edit_cell(name, i, trials, '20')
    path = tmp_path / 'binary.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    expected = analyze_binary_doe(record['table'], record['meta']['doe'], '响应_Events', '响应_Trials',
                                  family, model_order=2 if family in ('factorial', 'rsm') else 1)
    options = workspace.design_analysis_options(name, 'binary')
    assert options['model_order'] == (1 if family == 'screening' else 2)
    actual = workspace.analyze(name, 'doe_binary', [events, trials], remember=True,
                               parameters={'order': options['model_order']})
    for key in ('coefficients', 'terms', 'rows', 'model_lr'):
        assert actual['statistics'][key] == wire_result(expected[key])
    if family == 'rsm':
        assert actual['png'].startswith('iVBORw0KGgo')
        fit_index = actual['result_index']
        assert actual['binary_followup'] == dict(source=name, columns=['响应_Events', '响应_Trials'], order=2)
        options = workspace.design_analysis_options(name, 'binary_prediction')
        assert options['model_order'] == 2
        assert options['responses'] == ['响应_Events', '响应_Trials']
        settings = {factor['id']: factor['default'] for factor in options['prediction_factors']}
        settings['A'] = .25
        def unexpected_refit(*args, **kwargs):
            pytest.fail('后续操作不得重新拟合')

        with monkeypatch.context() as patch:
            patch.setattr('web_doe.fit_binary', unexpected_refit)
            predicted = workspace.analyze(name, 'doe_binary_prediction', [events, trials], remember=True,
                                          fit_index=fit_index,
                                          parameters={'settings': json.dumps(settings), 'confidence': .9, 'side': 'lower'})
        assert predicted['statistics'] == wire_result(predict_binary_probability(expected, settings, .9, 'lower'))
        expected_order_one = analyze_binary_doe(
            record['table'], record['meta']['doe'], '响应_Events', '响应_Trials', family, model_order=1)
        predicted_order_one = workspace.analyze(
            name, 'doe_binary_prediction', [events, trials], remember=True,
            parameters={'order': 1, 'settings': json.dumps(settings), 'confidence': .9, 'side': 'lower'})
        assert predicted_order_one['statistics'] == wire_result(
            predict_binary_probability(expected_order_one, settings, .9, 'lower'))
        assert predicted['report'][0]['title'] == '事件概率估计'
        from threading import Event
        from doe_optimize import optimize_binary_rsm

        constraints = {'bounds': {'A': [-.5, .5]}, 'start': {'A': .25}}
        for goal, criterion, lower, target, upper in [
            ('maximize', 'probability', 0., .6, None),
            ('minimize', 'desirability', None, .3, .8),
            ('target', 'desirability', .2, .5, .8),
        ]:
            parameters = dict(goal=goal, criterion=criterion, lower=lower, target=target, upper=upper)
            original = optimize_binary_rsm(expected, **parameters, **constraints)
            with monkeypatch.context() as patch:
                patch.setattr('web_doe.fit_binary', unexpected_refit)
                result = workspace.analyze(name, 'doe_binary_optimization', [events, trials], remember=True,
                                           fit_index=fit_index,
                                           parameters={**parameters, 'constraints': json.dumps(constraints)})
            assert result['statistics'] == wire_result(original)
            assert result['report'][0]['title'] == '二元响应优化结果'
        original_order_one = optimize_binary_rsm(
            expected_order_one, goal='maximize', criterion='probability', lower=0., target=.6,
            upper=None, weight=1.0, **constraints)
        result_order_one = workspace.analyze(
            name, 'doe_binary_optimization', [events, trials], remember=True,
            parameters={'order': 1, 'goal': 'maximize', 'criterion': 'probability', 'lower': 0.,
                        'target': .6, 'upper': None, 'weight': 1.0,
                        'constraints': json.dumps(constraints)})
        assert result_order_one['statistics'] == wire_result(original_order_one)
        previous = workspace.result_history()
        cancel = Event()
        cancel.set()
        with pytest.raises(InterruptedError):
            workspace.analyze(name, 'doe_binary_optimization', [events, trials], remember=True,
                              parameters={'lower': 0., 'target': .6}, cancel=cancel)
        assert workspace.result_history() == previous
        workspace.edit_cell(name, 0, events, '2')
        with pytest.raises(ValueError, match='来源数据或设计已变化'):
            workspace.analyze(name, 'doe_binary_prediction', [events, trials], fit_index=fit_index,
                              parameters={'settings': json.dumps(settings)})
    else:
        assert actual['png'] is None


@pytest.mark.parametrize('family', ['central_composite', 'box_behnken'])
def test_workspace_creates_rsm_design_with_editable_measurements(tmp_path, family):
    from doe_bbd import create_bbd
    from doe_ccd import create_ccd
    from doe_core import DesignSpec, FactorSpec, restore_design_result
    from doe_predict import predict_point
    from doe_rsm import analyze_rsm
    from doe_rsm_model import TermModel
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    factors = [dict(factor_id=key, name=key, low=0, high=2, unit='mm') for key in 'ABC']
    options = dict(seed=13, measured=True, ccd_type='CCC' if family == 'central_composite' else 'CCF')
    preview = workspace.create_rsm_design(family, factors, ['Y'], **options, preview=True)
    assert not workspace.list_datasets()
    if family == 'central_composite':
        assert preview['alpha'] == pytest.approx(8 ** .25)
        assert preview['axial'][0]['levels'] == pytest.approx([1 - 8 ** .25, 1 + 8 ** .25])
        face_centered = workspace.create_rsm_design(family, factors, ['Y'], preview=True)
        assert face_centered['alpha'] == 1
        assert face_centered['axial'][0]['levels'] == [0, 2]
        assert face_centered['points'] == {'factorial': 8, 'axial': 6, 'center': 5}
        details = dict(ccd_alpha=8 ** .25, ccd_center_points=5, ccd_axial_points=6)
        create = create_ccd
    else:
        assert preview['axial'] == []
        details = {}
        create = create_bbd
    spec = DesignSpec('DOE', tuple(FactorSpec(**factor) for factor in factors), ('Y',), seed=13,
                      design_type=family, **details)
    expected, _ = create(spec, measured=True)
    name = workspace.create_rsm_design(family, factors, ['Y'], **options)
    schema = [column['name'] for column in workspace.schema(name)]
    measured = schema.index('实测_A')
    workspace.edit_cell(name, 0, measured, '0.25')
    expected.iloc[0, measured] = .25
    path = tmp_path / 'rsm.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    assert record['table'].equals(expected)
    design = restore_design_result(record['table'], record['meta']['doe'])
    assert design.runs[0].measured_levels['A'] == .25
    assert preview['rows'] == len(expected)
    response = schema.index('响应_Y')
    for i, row in enumerate(workspace.page(name)):
        workspace.edit_cell(name, i, response, str(3 + row[schema.index('设定_A')] * .2 + i % 4))
    workspace.save_project(path)
    record = read_project_file(path)[name]
    full = TermModel(spec.factors).terms
    excluded = full[-1]
    expected_fit = analyze_rsm(record['table'], record['meta']['doe'], 'Y', terms=full[:-1])
    actual = workspace.analyze(name, 'doe_continuous_rsm', [response], remember=True,
                               parameters={'omit_terms': excluded, 'fixed': '{"C":0.25}'})
    for key in ('coefficients', 'anova', 'diagnostics', 'residuals'):
        assert actual['statistics'][key] == wire_result(expected_fit[key])
    assert actual['png'].startswith('iVBORw0KGgo')
    with pytest.raises(ValueError, match='两个不同的连续因子'):
        Workspace._analysis_figure('doe_continuous_rsm', expected_fit, dict(main_factor='A', interaction_factor='A'))
    settings = {'A': .75, 'B': 1., 'C': 1.25}
    parameters = dict(settings=json.dumps(settings), omit_terms=excluded, confidence=.9, side='upper')
    result = workspace.analyze(name, 'doe_continuous_rsm_prediction', [response], parameters=parameters, remember=True)
    expected_point = predict_point(record['table'], record['meta']['doe'], 'Y', settings, terms=full[:-1],
                                   confidence=.9, side='upper')
    for key in ('prediction', 'intervals', 'block', 'snapshot_id', 'extrapolation'):
        assert result['statistics'][key] == wire_result(expected_point[key])
    assert result['report'][0]['title'] == '点预测'
    no_interval = workspace.analyze(name, 'doe_continuous_rsm_prediction', [response],
                                    parameters={**parameters, 'show_intervals': False})
    assert 'intervals' not in no_interval['statistics']
    with pytest.raises(ValueError, match='超出 low/high 范围'):
        workspace.analyze(name, 'doe_continuous_rsm_prediction', [response],
                          parameters={**parameters, 'settings': json.dumps({**settings, 'A': 2.01})})
    from doe_optimize import actual_rsm_bounds, optimize_rsm

    objective = dict(mode='maximize', low=0, high=20, target=None, power_low=1, power_high=1, weight=1)
    bounds = {'A': [.25, 1.75]}
    coded, _ = actual_rsm_bounds(spec.factors, bounds)
    optimized = workspace.analyze(
        name, 'doe_continuous_rsm_optimization', [], remember=True,
        parameters=dict(objectives=json.dumps({'响应_Y': objective}), constraints=json.dumps({'bounds': bounds}),
                        plot_response='响应_Y', main_factor='B', interaction_factor='A'))
    original = optimize_rsm(record['table'], record['meta']['doe'], {'Y': objective}, coded)
    assert optimized['statistics'] == wire_result(original)
    assert any(block.get('title') == '优化建议' for block in optimized['report'])
    assert optimized['png'].startswith('iVBORw0KGgo')
    index = optimized['result_index']
    before = workspace.result_snapshot(index, report_limit=100)
    with pytest.MonkeyPatch.context() as patch:
        def unexpected_solve(*args, **kwargs):
            pytest.fail('重绘不得重新求解')

        patch.setattr('doe_optimize.optimize_rsm', unexpected_solve)
        updated = workspace.update_optimization_chart(index, dict(
            plot_response='响应_Y', main_factor='C', interaction_factor='A'))
    assert updated['png'] != before['png']
    assert updated['report'] == before['report']
    assert updated['optimization_chart']['options']['main_factor'] == 'C'
    chart = tmp_path / f'{family}-optimization.pdf'
    workspace.export_analysis_chart(
        name, 'doe_continuous_rsm_optimization', [], chart,
        parameters=dict(objectives=json.dumps({'响应_Y': objective}), constraints=json.dumps({'bounds': bounds})))
    assert chart.read_bytes().startswith(b'%PDF')


def test_workspace_continuous_rsm_accepts_custom_design(tmp_path):
    from doe_custom import define_custom
    from doe_custom_analysis import analyze_custom_rsm
    from test_doe_custom_rsm import TERMS, columns, factors, reference_frame
    from worksheet_io import write_project_file
    from workspace_api import wire_result

    frame, metadata, _ = define_custom(reference_frame(), design_type='custom_rsm', factors=factors(),
                                       responses=('Y',), column_map=columns(), model_terms=TERMS)
    path = tmp_path / 'custom.dexpl'
    write_project_file(path, {'meta': {}, 'Custom': {'table': frame, 'meta': {'doe': metadata}}})
    workspace = Workspace()
    workspace.open_project(path)
    source, = workspace._add({'Source': reference_frame()})
    definitions = [dict(factor_id=key, name=key, column=key, low=-1, high=1) for key in ('X1', 'X2', 'X3')]
    preview = workspace.define_custom_design(source, 'custom_rsm', definitions, 'Y', columns(),
                                             model_terms=TERMS, preview=True)
    assert preview['terms'] == TERMS and preview['rank'] == preview['p']
    assert len(workspace.list_datasets()) == 2
    defined = workspace.define_custom_design(source, 'custom_rsm', definitions, 'Y', columns(), model_terms=TERMS)
    assert workspace._frame(defined).equals(frame)
    actual = workspace.analyze('Custom', 'doe_continuous_rsm', [frame.columns.get_loc('Y')], remember=True)
    expected = analyze_custom_rsm(frame, metadata, 'Y')
    assert actual['statistics']['coefficients'] == wire_result(expected['coefficients'])
    assert actual['statistics']['terms'] == TERMS
    assert actual['png'].startswith('iVBORw0KGgo')


def test_workspace_overlay_contours_matches_core_and_plots():
    from doe_ccd import create_ccd
    from doe_core import DesignSpec, FactorSpec
    from doe_overlay import overlay_contours
    from workspace_api import wire_result

    workspace = Workspace()
    spec = DesignSpec(
        'ccd', tuple(FactorSpec(key, key, -1, 1) for key in 'AB'), ('Y', 'Z', 'W'),
        seed=3, design_type='central_composite', ccd_alpha=1,
        ccd_center_points=5, ccd_axial_points=4)
    frame, metadata = create_ccd(spec)
    frame['响应_Y'] = 10 + 2 * frame['编码_A'] - frame['编码_B']
    frame['响应_Z'] = 20 - frame['编码_A'] + 3 * frame['编码_B']
    frame['响应_W'] = 30 + frame['编码_B']
    name, = workspace._add({'叠加': frame})
    workspace._project[name]['meta']['doe'] = metadata

    options = workspace.design_analysis_options(name, 'overlay_contours')
    assert [factor['id'] for factor in options['factors']] == ['A', 'B']
    assert options['overlay_responses'] == ['Y', 'Z', 'W']
    assert options['overlay_ranges'] == {'Y': [7.0, 13.0], 'Z': [16.0, 24.0], 'W': [29.0, 31.0]}
    assert options['overlay_fixed'] == {'A': 0, 'B': 0}

    parameters = dict(
        main_factor='A', interaction_factor='B',
        ranges=json.dumps({'Y': [8, 12], 'W': [29, 30]}),
        fixed='{}', categories='{}', grid=11)
    actual = workspace.analyze(
        name, 'doe_overlay_contours', [], parameters=parameters, remember=True)
    expected = overlay_contours(
        frame, metadata, {'Y': (8, 12), 'W': (29, 30)}, 'A', 'B', grid=11)
    expected_statistics = {key: value for key, value in expected.items()
                           if key not in {'xx', 'yy', 'z', 'feasible'}}
    assert actual['statistics'] == wire_result(expected_statistics)
    assert actual['png'].startswith('iVBORw0KGgo')
    assert {block.get('title') for block in actual['report']} >= {'叠加等高线摘要', '响应可行范围'}


def test_workspace_creates_mixed_split_plot_and_matches_core(tmp_path):
    from doe_splitplot_analysis import analyze_split_plot
    from worksheet_io import read_project_file
    from workspace_api import wire_result

    workspace = Workspace()
    factors = [
        dict(factor_id='A', name='温度', low=0, high=1, randomization_role='hard_to_change'),
        dict(factor_id='B', name='工艺', levels=['甲', '乙'], level_type='text', randomization_role='easy_to_change'),
    ]
    preview = workspace.create_split_plot_design(factors, ['Y'], blocks=3, preview=True)
    assert (preview['rows'], preview['whole_plots'], preview['whole_df'], preview['subplot_df']) == (12, 6, 2, 4)
    assert not workspace.list_datasets()
    name = workspace.create_split_plot_design(factors, ['Y'], blocks=3)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for i, row in enumerate(workspace.page(name)):
        workspace.edit_cell(name, i, response, str(5 + row[labels.index('设定_A')] + i % 5))
    project = tmp_path / 'split.dexpl'
    workspace.save_project(project)
    record = read_project_file(project)[name]
    expected = analyze_split_plot(record['table'], record['meta']['doe'], 'Y')
    result = workspace.analyze(name, 'doe_split_plot', [response], remember=True,
                               parameters={'main_factor': 'B', 'interaction_factor': 'A'})
    for key in ('anova', 'error_strata', 'fitted', 'residuals'):
        assert result['statistics'][key] == wire_result(expected[key])
    from doe_diagnostics import contract

    diagnostic = next(block for block in result['report'] if block.get('title') == '诊断')
    assert diagnostic['rows'] == wire_result([[row['item'], row['value'], row['note']]
                                             for row in contract(expected, 'split_plot')['rows']])
    assert result['png'].startswith('iVBORw0KGgo')
    original = workspace.page(name)
    summary = workspace.design_modification_options(name)
    assert summary['can_replicate'] and not summary['can_renumber']
    preview = workspace.modify_design(name, 'replicate', count=2, preview=True)
    assert preview['rows'] == [12, 20] and preview['blocks'] == [3, 5] and preview['changed'] == 0
    assert len(workspace.list_datasets()) == 1
    added = workspace.modify_design(name, 'replicate', count=2)
    assert workspace.page(name) == original
    assert not workspace.design_modification_options(added)['can_replicate']
    workspace.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.page(added)[-1][response] is None
    from doe_splitplot import validate_split_plot_design

    expanded = read_project_file(project)[added]
    design = validate_split_plot_design(expanded['table'], expanded['meta']['doe'])
    assert len(design.spec.augmentation_lineage['run_map']) == 8


@pytest.mark.parametrize('design_type', ['simplex_lattice', 'simplex_centroid', 'extreme_vertices'])
def test_workspace_mixture_design_roundtrip(tmp_path, design_type):
    from worksheet_io import read_project_file

    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    options = dict(design_type=design_type,
                   process=[dict(variable_id='P1', name='温度', low=10, high=20)],
                   amount=dict(variable_id='T', name='质量', low=1, high=3, fixed=1, levels=[1, 3]))
    if design_type == 'extreme_vertices':
        options['constraints'] = 'A<=0.8'
    preview = workspace.create_mixture_design(components, ['Y'], **options, preview=True)
    assert preview['rows'] == sum(preview['counts'].values())
    assert not workspace.list_datasets()
    name = workspace.create_mixture_design(components, ['Y'], **options)
    assert preview['sample'] == workspace.page(name, 0, 100, 0, len(preview['columns']))
    path = tmp_path / 'mixture.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    assert len(record['table']) == preview['rows']
    assert record['meta']['doe']['design']['design_type'] == 'mixture'
    assert record['meta']['mixture']['spec']['design_type'] == design_type
    assert record['meta']['mixture']['spec']['construction_version'] == 'v2'


def test_workspace_mixture_fit_and_saved_model_prediction(tmp_path):
    from doe_mixture_predict import predict_mixture

    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    name = workspace.create_mixture_design(components, ['Y'], replicates=2)
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for row in range(12):
        workspace.edit_cell(name, row, response, 20 + row % 7)
    fit = workspace.analyze(name, 'doe_mixture_fit', [response], remember=True,
                            parameters={'degree': 1, 'terms': 'A;B;C'})
    assert fit['statistics']['rank'] == 3
    path = tmp_path / 'mixture-fit.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    options = reopened.design_analysis_options(name, 'mixture')
    assert options['mixture_model'] == dict(response='响应_Y', degree=1, terms='A;B;C')
    record = reopened._project[name]
    target = dict(A=.5, B=.25, C=.25)
    expected = predict_mixture(record['table'], record['meta']['mixture'], 'Y', target,
                               terms=('A', 'B', 'C'), degree=1, doe_metadata=record['meta']['doe'], confidence=.99)
    actual = reopened.analyze(name, 'doe_mixture_prediction', [response],
                              parameters={'settings': '{"A": 0.5, "B": 0.25, "C": 0.25}', 'confidence': .99})
    assert actual['statistics']['prediction'] == expected['prediction']
    assert actual['statistics']['intervals']['confidence'] == .99
    assert actual['statistics']['intervals']['pi_high'] == expected['intervals']['pi_high']


@pytest.mark.parametrize('method', ['doe_mixture_fit', 'doe_taguchi_static', 'doe_taguchi_dynamic'])
def test_workspace_doe_analysis_configuration_commits_with_result(monkeypatch, method):
    from copy import deepcopy
    from threading import Event
    import project_results

    workspace = Workspace()
    if method == 'doe_mixture_fit':
        components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
        name = workspace.create_mixture_design(components, ['Y'], replicates=2)
        initial, changed = {'degree': 1}, {'degree': 2}
    else:
        factors = [dict(factor_id=key, name=key, levels=[1, 2], level_type='numeric',
                        role='control', column=i) for i, key in enumerate('AB', 1)]
        dynamic = method == 'doe_taguchi_dynamic'
        if dynamic:
            factors.append(dict(factor_id='S', name='S', levels=[1, 2], level_type='numeric', role='signal'))
        name = workspace.create_taguchi_design(factors, ['Y'], kind='dynamic' if dynamic else 'static',
                                               array_id='L4(2^3)', replicates=2)
        initial = {}
        changed = ({'reference_mode': '固定参考点', 'signal_reference': 0, 'response_reference': 0}
                   if dynamic else {'sn_kind': 'larger'})
    sheet = workspace._project[name]
    response = sheet['table'].columns.get_loc('响应_Y')
    for row in range(len(sheet['table'])):
        workspace.edit_cell(name, row, response, 20 + row % 7)
    workspace.analyze(name, method, [response], parameters=initial, remember=True)
    previous_meta = deepcopy(sheet['meta'])
    previous_history = workspace.result_history()

    def fail(*args, **kwargs):
        raise RuntimeError('injected failure')

    for target, attribute in [(Workspace, '_analysis_figure'), (project_results, 'report_bytes')]:
        with monkeypatch.context() as patch:
            patch.setattr(target, attribute, fail)
            with pytest.raises(RuntimeError, match='injected failure'):
                workspace.analyze(name, method, [response], parameters=changed, remember=True)
        assert sheet['meta'] == previous_meta
        assert workspace.result_history() == previous_history

    cancel = Event()
    report_bytes = project_results.report_bytes

    def cancel_after_report(*args):
        payload = report_bytes(*args)
        cancel.set()
        return payload

    with monkeypatch.context() as patch:
        patch.setattr(project_results, 'report_bytes', cancel_after_report)
        with pytest.raises(InterruptedError, match='已取消'):
            workspace.analyze(name, method, [response], parameters=changed, remember=True, cancel=cancel)
    assert sheet['meta'] == previous_meta
    assert workspace.result_history() == previous_history

    updated = workspace.analyze(name, method, [response], parameters=changed, remember=True)
    assert updated['result_index'] == len(previous_history)
    assert sheet['meta'] != previous_meta


def test_workspace_mixture_multiresponse_optimization():
    from doe_mixture_optimize import optimize_mixture

    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    name = workspace.create_mixture_design(components, ['Y', 'Z'], replicates=2)
    labels = [column['name'] for column in workspace.schema(name)]
    for row in range(12):
        workspace.edit_cell(name, row, labels.index('响应_Y'), row % 7 + 20)
        workspace.edit_cell(name, row, labels.index('响应_Z'), row % 5 + 10)
    options = workspace.design_analysis_options(name, 'mixture_optimization')
    assert options['mixture_objectives'] == {'Y': [20, 26], 'Z': [10, 14]}
    objectives = [dict(response='Y', goal='maximize', lower=18, upper=32),
                  dict(response='Z', goal='minimize', lower=8, upper=18)]
    record = workspace._project[name]
    expected = optimize_mixture(record['table'], record['meta']['mixture'], objectives, {}, degree=1,
                                doe_metadata=record['meta']['doe'])
    from json import dumps

    result = workspace.analyze(name, 'doe_mixture_optimization', [], remember=True,
                               parameters={'objectives': dumps(objectives), 'degree': 1})
    assert result['statistics']['feasible']
    assert result['statistics']['components'] == pytest.approx(expected['components'])
    assert result['statistics']['aggregate_desirability'] == pytest.approx(expected['aggregate_desirability'])


@pytest.mark.parametrize('kind', ['Trace', '等高线', '曲面', '叠加等高线'])
def test_workspace_mixture_chart_export(tmp_path, kind):
    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    name = workspace.create_mixture_design(components, ['Y'])
    response = [column['name'] for column in workspace.schema(name)].index('响应_Y')
    for row in range(6):
        workspace.edit_cell(name, row, response, row + 10)
    path = tmp_path / 'mixture.png'
    workspace.export_analysis_chart(name, 'doe_mixture_plot', [response], path,
                                    parameters={'kind': kind, 'degree': 1, 'limits': '{"Y": [0, 30]}',
                                                'settings': '{"A": 0.5, "B": 0.25, "C": 0.25}'})
    assert path.read_bytes().startswith(bytes.fromhex('89504e470d0a1a0a'))


def test_mixture_overlay_draws_an_isolated_feasible_point():
    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    name = workspace.create_mixture_design(components, ['Y'])
    frame = workspace._frame(name)
    response = frame.columns.get_loc('响应_Y')
    for index, value in enumerate(frame['设定_A'] + frame['设定_B'] + 10):
        workspace.edit_cell(name, index, response, value)
    report = workspace.analyze(name, 'doe_mixture_plot', [response], remember=True,
                               parameters={'kind': '叠加等高线', 'degree': 1, 'limits': '{"Y": [9.99, 10.01]}',
                                           'settings': '{"A": 0.5, "B": 0.25, "C": 0.25}'})
    assert '1 个网格点' in report['statistics']['status']
    assert report['png'].startswith('iVBORw0KGgo')


def test_workspace_mixture_select_evaluate_and_augment():
    workspace = Workspace()
    components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
    candidate = workspace.create_mixture_design(components, ['Y'], design_type='simplex_centroid')
    options = dict(count=3, degree=1)
    preview = workspace.modify_mixture_design(candidate, 'select', options)
    assert preview['rows'] == 3
    assert workspace.mixture_design_sources() == [candidate]
    with pytest.raises(ValueError, match='重新预览'):
        workspace.modify_mixture_design(candidate, 'select', {**options, 'count': 4}, snapshot=preview['snapshot'])
    selected = workspace.modify_mixture_design(candidate, 'select', options, snapshot=preview['snapshot'])['name']
    evaluated = workspace.modify_mixture_design(selected, 'evaluate', {'degree': 1})
    assert evaluated['summary']['rank'] == 3
    options = dict(parent=selected, count=1, degree=1, batch_id='AUG2')
    preview = workspace.modify_mixture_design(candidate, 'augment', options)
    assert preview['summary']['added_n'] == 1
    created = workspace.modify_mixture_design(candidate, 'augment', options, snapshot=preview['snapshot'])['name']
    assert len(workspace._project[created]['table']) == 4
    assert len(workspace._project[selected]['table']) == 3


def test_workspace_mixture_improvement_keeps_protected_runs(tmp_path):
    from test_doe_mixture_improve import _oracle_sources

    case, parent, parent_meta, parent_doe, candidate, candidate_meta, candidate_doe = _oracle_sources()
    workspace = Workspace()
    workspace._project.update({
        'Parent': {'table': parent, 'meta': {'mixture': parent_meta, 'doe': parent_doe}},
        'Candidate': {'table': candidate, 'meta': {'mixture': candidate_meta, 'doe': candidate_doe}},
    })
    runs = workspace.mixture_design_inputs('Parent')['runs']
    assert [run['protected'] for run in runs] == [True, True, False]
    assert [run['responses'] for run in runs] == [{'Y': 11.0}, {'Y': 22.0}, {}]
    options = dict(parent='Parent', degree=1, locked_run_ids=[run['id'] for run in runs[:2]],
                   replaceable_run_ids=[runs[2]['id']],
                   candidate_run_ids=[run['id'] for run in workspace.mixture_design_inputs('Candidate')['runs']
                                      if not run['protected']])
    preview = workspace.modify_mixture_design('Candidate', 'improve', options)
    assert preview['summary']['replaced_n'] == 1
    result = workspace.modify_mixture_design('Candidate', 'improve', options, snapshot=preview['snapshot'])
    record = workspace._project[result['name']]
    assert record['table']['运行ID'].tolist() == case['after']['run_ids']
    assert record['meta']['mixture']['schema_version'] == 2
    path = tmp_path / 'improved.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened._project[result['name']]['meta']['mixture']['schema_version'] == 2


def test_workspace_taguchi_dynamic_noise_design_roundtrips(tmp_path):
    from doe_core import restore_design_result
    from worksheet_io import read_project_file

    workspace = Workspace()
    factors = [
        dict(factor_id='A', name='温度', levels=[1, 2, 3], level_type='numeric', role='control', column=1),
        dict(factor_id='B', name='介质', levels=['甲', '乙', '丙'], level_type='text', role='control', column=2),
        dict(factor_id='C', name='噪声', levels=['低', '高'], level_type='text', role='noise', column=1),
        dict(factor_id='D', name='信号', levels=[1, 2], level_type='numeric', role='signal'),
    ]
    options = dict(kind='dynamic', array_id='L9(3^4)', noise_array_id='L4(2^3)', seed=7, replicates=2)
    preview = workspace.create_taguchi_design(factors, ['Y'], **options, preview=True)
    assert preview['rows'] == 72 and preview['control_runs'] == 9
    assert not workspace.list_datasets()
    name = workspace.create_taguchi_design(factors, ['Y'], **options)
    assert preview['sample'] == workspace.page(name, 0, 100, 0, len(preview['columns']))
    labels = [column['name'] for column in workspace.schema(name)]
    workspace.edit_cell(name, 0, labels.index('响应_Y'), '3')
    path = tmp_path / 'taguchi.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[name]
    result = restore_design_result(record['table'], record['meta']['doe'])
    assert result.spec.taguchi['noise_columns'] == {'C': 1}
    assert result.spec.taguchi['signal_factor'] == 'D'
    assert result.runs[0].responses['Y'] == 3

    from doe_taguchi_analysis import analyze_dynamic

    column = labels.index('响应_Y')
    signal = record['meta']['doe']['column_map']['factors']['D']
    for index, value in enumerate(record['table'][signal]):
        workspace.edit_cell(name, index, column, 2 * float(value) + (index % 7) / 10)
    updated = tmp_path / 'analyzed.dexpl'
    workspace.save_project(updated)
    record = read_project_file(updated)[name]
    expected = analyze_dynamic(record['table'], record['meta']['doe'], 'Y', (0, 0))
    actual = workspace.analyze(name, 'doe_taguchi_dynamic', [column], remember=True,
                               parameters={'reference_mode': '固定参考点',
                                           'signal_reference': 0, 'response_reference': 0})
    assert actual['png']
    assert actual['statistics']['combinations'][0]['sn'] == expected['combinations'][0]['sn']
    assert workspace.design_analysis_method(name, 'taguchi') == 'doe_taguchi_dynamic'
    workspace.save_project(updated)
    reopened = Workspace()
    reopened.open_project(updated)
    assert reopened.design_analysis_options(name, 'taguchi')['taguchi_analysis'] == {
        'adjusted': False, 'reference_mode': '固定参考点', 'signal_reference': 0, 'response_reference': 0,
    }
    noise = workspace.analyze(name, 'doe_taguchi_noise', [column], parameters={'sn_kind': 'larger'})
    assert noise['statistics']['kind'] == 'smaller'
    assert noise['statistics']['rows'][0]['condition_count'] == 2
    assert noise['statistics']['rows'][0]['observation_count'] == 4



def test_workspace_taguchi_noise_model():
    workspace = Workspace()
    factors = [dict(factor_id=key, name=key, levels=[-1, 1], level_type='numeric',
                    role=role, column=column)
               for key, role, column in [('A', 'control', 1), ('B', 'control', 2), ('N', 'noise', 1)]]
    name = workspace.create_taguchi_design(factors, ['Y'], kind='static', array_id='L4(2^3)',
                                           noise_array_id='L4(2^3)', seed=3)
    assert workspace.design_analysis_options(name, 'taguchi')['taguchi_interactions'] == [['A', 'N'], ['B', 'N']]
    assert workspace.design_analysis_method(name, 'taguchi') == 'doe_taguchi_static'
    labels = [column['name'] for column in workspace.schema(name)]
    response = labels.index('响应_Y')
    for index, value in enumerate([10, 16, 12, 19, 13, 18, 11, 15]):
        workspace.edit_cell(name, index, response, value)
    result = workspace.analyze(name, 'doe_taguchi_noise_model', [response],
                               parameters={'interactions': 'A:N', 'constraint_mode': '均值范围',
                                           'lower': 0, 'upper': 30})
    assert result['statistics']['interactions'] == [['A', 'N']]
    assert result['statistics']['residual_df'] == 3
    assert result['statistics']['best'] in [row['settings'] for row in result['statistics']['candidates']]

    from doe_taguchi_analysis import best_settings, predict_taguchi_model
    record = workspace._project[name]
    frame = record['table']
    metadata = record['meta']['doe']
    settings = {'A': -1, 'B': 1}
    expected = predict_taguchi_model(frame, metadata, 'Y', settings, confidence=.9)
    prediction = workspace.analyze(name, 'doe_taguchi_prediction', [response],
                                   parameters={'settings': '{"A": -1, "B": 1}', 'confidence': .9})
    assert prediction['statistics']['prediction'] == expected['prediction']
    assert prediction['statistics']['intervals']['ci_low'] == expected['intervals']['ci_low']
    static = workspace.analyze(name, 'doe_taguchi_static', [response], remember=True,
                               parameters={'sn_kind': 'larger'})
    assert static['taguchi_followup']['column'] == '响应_Y'
    assert static['taguchi_followup']['actions']['doe_taguchi_noise'] == {'sn_kind': 'larger'}
    assert workspace.result_snapshot(static['result_index'])['taguchi_followup'] == static['taguchi_followup']
    metadata = record['meta']['doe']
    assert metadata['analysis']['sn_kind'] == 'larger'
    expected_best = best_settings(frame, metadata, 'Y', selection_mode='sn_maximum')
    best = workspace.analyze(name, 'doe_taguchi_best', [response], remember=True)
    assert best['taguchi_followup']['actions']['doe_taguchi_prediction'] == {'terms': '', 'confidence': .95}
    assert best['statistics']['best'] == expected_best['best']
    assert best['statistics']['predicted_sn'] == expected_best['predicted_sn']
    snapshot = best['confirmation_snapshot']
    confirmation = workspace.create_taguchi_confirmation(name, response, {}, snapshot)
    assert workspace._project[confirmation]['table'].shape[0] == len(frame) + 2
    assert not workspace._project[confirmation]['meta']
    workspace.edit_cell(name, 0, response, 10.5)
    with pytest.raises(ValueError, match='来源试验数据已更改'):
        workspace.create_taguchi_confirmation(name, response, {}, snapshot)



def test_workspace_modifies_order_without_mutating_source():
    workspace = Workspace()
    name = workspace.create_two_level_design(
        [dict(factor_id=key, name=key, low=0, high=1) for key in 'ABC'], ['Y'], seed=9)
    original = workspace.page(name)
    preview = workspace.modify_design(name, 'reorder', order='standard', preview=True)
    assert preview['changed'] == 0
    random = workspace.modify_design(name, 'rerandomize', seed=7)
    assert workspace.design_modification_options(random)['seed'] == 7
    renumbered = workspace.modify_design(name, 'renumber')
    labels = [column['name'] for column in workspace.schema(renumbered)]
    assert all(row[labels.index('运行序')] == row[labels.index('标准序')] for row in workspace.page(renumbered))
    assert workspace.page(name) == original


@pytest.mark.parametrize('family', ['fractional', 'pb', 'split'])
def test_workspace_foldover_preserves_source_responses_and_lineage(tmp_path, family):
    from doe_core import DesignSpec, FactorSpec, restore_design_result
    from doe_splitplot import create_split_plot
    from worksheet_io import read_project_file, write_project_file

    workspace = Workspace()
    factors = [dict(factor_id=key, name=key, low=-1, high=1) for key in 'ABCD']
    if family == 'pb':
        name = workspace.create_plackett_burman_design(factors, ['Y'])
    elif family == 'fractional':
        name = workspace.create_two_level_design(factors, ['Y'], generators=['D=ABC'])
    else:
        spec = DesignSpec('split', (
            FactorSpec('A', 'A', -1, 1, randomization_role='hard_to_change'),
            FactorSpec('B', 'B', -1, 1, randomization_role='easy_to_change'),
        ), ('Y',), seed=42, design_type='split_plot', block_count=3, construction_version='v2',
            randomization_unit='whole_plot', error_structure='split_plot')
        frame, metadata = create_split_plot(spec)
        name = '裂区'
        path = tmp_path / 'source.dexpl'
        write_project_file(path, {'meta': {}, name: {'table': frame, 'meta': {'doe': metadata}}})
        workspace.open_project(path)
    response = next(i for i, column in enumerate(workspace.schema(name)) if column['name'] == '响应_Y')
    workspace.edit_cell(name, 0, response, '42')
    before = workspace.page(name)
    factors = ['A']
    preview = workspace.foldover_design(name, factors, preview=True)
    assert preview['rows'] == [len(before), len(before) * 2]
    assert preview['settings'][0]['factor'] == 'A'
    assert preview['settings'][0]['before'] == -preview['settings'][0]['after']
    assert len(workspace.list_datasets()) == 1
    folded = workspace.foldover_design(name, factors)
    assert workspace.page(name) == before
    path = tmp_path / 'folded.dexpl'
    workspace.save_project(path)
    record = read_project_file(path)[folded]
    result = restore_design_result(record['table'], record['meta']['doe'])
    lineage = result.spec.foldover_lineage
    assert lineage['folded_factors'] == ('A',)
    runs = {run.run_id: run for run in result.runs}
    assert runs[before[0][0]].responses['Y'] == 42
    assert all(runs[added].responses['Y'] is None for _, added in lineage['run_map'])


def test_workspace_pca_uses_original_model_and_report(tmp_path):
    from threading import Event
    import pandas as pd

    from pca_analysis import fit_pca
    from workspace_api import analysis_options, wire_result

    frame = pd.DataFrame({'A': [1, 4, 2, 6, 7, 3], 'B': [5, 4, 7, 1, 2, 8], 'C': [6, 2, 4, 9, 1, 4]})
    source = tmp_path / 'pca.csv'
    frame.to_csv(source, index=False)
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    selected = ['C', 'A', 'B']
    options = dict(n_components=2, chart='score', pc_x=2, pc_y=1, confidence='0.99')
    result = workspace.analyze(name, 'pca', [2, 0, 1], parameters=options, remember=True)
    expected = fit_pca(frame, selected, n_components=2)
    assert result['statistics']['tables'] == wire_result(expected.tables | expected.training.tables)
    assert any(block.get('title') == '特征值与贡献率' for block in result['report'])
    assert result['png'].startswith('iVBORw0KGgo')
    default = workspace.analyze(name, 'pca', [2, 0, 1], parameters={'n_components': 2}, remember=True)
    assert default['png'] != result['png']
    canceled = Event()
    canceled.set()
    with pytest.raises(InterruptedError, match='PCA 分析已取消'):
        workspace.analyze(name, 'pca', [2, 0, 1], parameters=options, remember=True, cancel=canceled)
    assert len(workspace.result_history()) == 2
    json.dumps(analysis_options())


def test_workspace_pca_model_json_and_project_projection(tmp_path):
    import pandas as pd

    from pca_analysis import fit_pca, load_pca
    from workspace_api import wire_result

    train = pd.DataFrame({'A': [1, 4, 2, 6, 7, 3], 'B': [5, 4, 7, 1, 2, 8]})
    samples = pd.DataFrame({'B': [4, 6, 9], 'A': [2, 3, 8]})
    workspace = Workspace()
    train_name, samples_name = workspace._add({'Training': train, 'Samples': samples})
    workspace.analyze(train_name, 'pca', [0, 1], parameters={'n_components': 2})
    model_file = tmp_path / 'pca.json'
    workspace.save_pca_model(model_file)
    assert load_pca(model_file).columns == ['A', 'B']
    filename = tmp_path / 'pca.dexpl'
    workspace.save_project(filename)
    reopened = Workspace()
    reopened.open_project(filename)
    assert reopened.pca_model_options() == dict(columns=['A', 'B'], n_components=2)
    expected = fit_pca(train, ['A', 'B'], n_components=2).project(samples)
    projected = reopened.analyze(samples_name, 'pca_projection', [], remember=True,
                                 parameters={'chart': 'biplot', 'pc_x': 2, 'pc_y': 1, 'confidence': '0.99'})
    assert projected['statistics']['tables']['scores'] == wire_result(expected.tables['scores'])
    assert projected['png'].startswith('iVBORw0KGgo')
    assert reopened.result_history()[-1]['sheet'] == samples_name
    separate = Workspace()
    assert separate.load_pca_model(model_file)['n_components'] == 2


def test_workspace_pca_redraw_keeps_fitted_rows_and_category_snapshot(tmp_path, monkeypatch):
    import pandas as pd
    import pca_plots

    workspace = Workspace()
    training = pd.DataFrame({'A': [1, 4, 2, 6, 7, 3], 'B': [5, 4, 7, 1, 2, 8]})
    target = pd.DataFrame({'A': [2, None, 8], 'B': [4, 6, 9], 'group': ['first', 'skip', 'last']})
    source, destination = workspace._add({'Training': training, 'Target': target})
    fit = workspace.analyze(source, 'pca', [0, 1], parameters={'n_components': 2}, remember=True)
    projected = workspace.analyze(destination, 'pca_projection', [], parameters={'missing': 'drop'}, remember=True)
    index = projected['result_index']
    initial_report = workspace.result_snapshot(index)['report']
    assert workspace.result_snapshot(fit['result_index'])['pca_chart']['components'] == 2
    assert projected['pca_chart']['columns'] == ['A', 'B', 'group']
    workspace.edit_cell(destination, 0, 2, 'revised')
    original = pca_plots.pca_plot
    calls = []

    def plot(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(pca_plots, 'pca_plot', plot)
    options = dict(chart='biplot', pc_x=2, pc_y=1, confidence='0.99', color=2)
    rendered = workspace.update_pca_chart(index, options)
    assert calls[-1]['labels'].tolist() == ['first', 'last']
    assert calls[-1]['components'] == (2, 1)
    assert calls[-1]['confidence'] == .99
    assert rendered['report'] == initial_report
    assert rendered['png'] != projected['png']
    assert workspace.result_snapshot(index)['pca_chart']['options'] == options
    with pytest.raises(ValueError, match='轮廓覆盖率'):
        workspace.update_pca_chart(index, {**options, 'confidence': '0.90'})
    assert workspace.result_snapshot(index)['png'] == rendered['png']
    assert len(workspace.result_history()) == 2
    output = tmp_path / 'pca-plot.dexpl'
    workspace.save_project(output)
    workspace.open_project(output)
    assert workspace.result_snapshot(index)['pca_chart'] is None
    assert workspace.result_snapshot(index)['png'] == rendered['png']


def test_workspace_advanced_query_preserves_order_and_export_contract(tmp_path):
    import base64

    import pandas as pd

    frame = pd.DataFrame({'x value': [1, 2, 3, 4], 'Class': ['AA', 'ab', 'BC', None]})
    workspace = Workspace()
    name, = workspace._add({'Query': frame})
    conditions = [(1, '开头是', 'a', '', 'OR'), (0, '=', '4', '', 'NOT')]
    result = workspace.query_dataset(name, '`x value` >= 3', conditions)
    assert result['count'] == 2
    assert workspace._frame(name)['x value'].tolist() == [2, 3]
    with pytest.raises(ValueError, match='布尔'):
        workspace.query_dataset(name, '`x value` + 1')
    assert workspace._frame(name)['x value'].tolist() == [2, 3]
    file = tmp_path / 'filtered.csv'
    workspace.export_dataset(name, file)
    assert pd.read_csv(file)['x value'].tolist() == [2, 3]
    with pytest.raises(ValueError, match='关闭筛选'):
        workspace.export_dataset(name, tmp_path / 'filtered.xlsx')
    marked = workspace.query_dataset(name, '`x value` >= 3', conditions, show_only=False)
    assert marked['first'] == 1
    assert base64.b64decode(marked['row_mask']) == bytes([0b0110])
    assert workspace._frame(name).equals(frame)


def test_find_cells_reuses_large_search_positions_and_invalidates_after_changes(monkeypatch):
    from time import perf_counter
    import numpy as np
    import pandas as pd
    import worksheet_editing

    values = np.tile([['MATCH', 'match', 'other', 'other'], ['MATCH', 'other', 'other', 'other']], (50_000, 1))
    workspace = Workspace()
    name, = workspace._add({'Search': pd.DataFrame(values, columns=list('ABCD'))})
    calls = 0
    exact = worksheet_editing.exact_cell_matches

    def counted(*args):
        nonlocal calls
        calls += 1
        return exact(*args)

    monkeypatch.setattr(worksheet_editing, 'exact_cell_matches', counted)
    start = perf_counter()
    first = workspace.find_cells(name, 'match', limit=1000)
    first_seconds = perf_counter() - start
    assert first['total'] == 150_000 and calls == 7
    actual = [(cell['row'], cell['column']) for cell in first['matches']]
    start = perf_counter()
    for offset in range(1000, 150_000, 1000):
        page = workspace.find_cells(name, 'match', offset=offset, limit=1000)
        assert page['total'] == 150_000
        actual.extend((cell['row'], cell['column']) for cell in page['matches'])
    print(f'find first={first_seconds:.3f}s, next 149 pages={perf_counter()-start:.3f}s, scans={calls}')
    assert calls == 7
    assert actual == [(row, col) for row in range(100_000) for col in range(2 if row % 2 == 0 else 1)]
    assert workspace.find_cells(name, 'match', case_sensitive=True)['total'] == 50_000
    assert workspace.find_cells(name, 'other')['total'] == 250_000
    workspace.edit_cell(name, 0, 0, 'other')
    assert workspace.find_cells(name, 'other')['total'] == 250_001
    workspace.filter_dataset(name, 1, 'match')
    assert workspace.find_cells(name, 'other')['total'] == 100_001
    workspace.filter_dataset(name, 1, '')
    assert workspace.find_cells(name, 'other')['total'] == 250_001
    workspace.edit_history(name)
    assert workspace.find_cells(name, 'other')['total'] == 250_000


def test_workspace_find_replace_exact_page_order_and_atomic_types():
    import pandas as pd

    workspace = Workspace()
    frame = pd.DataFrame({'A': ['foo', 'FOO', 'foobar', ' FOO'], 'B': ['FOO', 'foo', 'bar', 'foo'],
                          'N': [5, 6, 7, 8], 'Text': ['5', '6', 'x', 'y']})
    name, = workspace._add({'Search': frame})
    first = workspace.find_cells(name, 'foo', limit=2)
    second = workspace.find_cells(name, 'foo', offset=2, limit=2)
    assert first['total'] == second['total'] == 5
    assert [(cell['row'], cell['column']) for cell in first['matches']] == [(0, 0), (0, 1)]
    assert [(cell['row'], cell['column']) for cell in second['matches']] == [(1, 0), (1, 1)]
    assert workspace.find_cells(name, 'foo', offset=6)['matches'] == []
    assert workspace.find_cells(name, 'foo', case_sensitive=True)['total'] == 3
    assert workspace.grid_page(name, 1, 2, 0, 2, {'query': 'foo', 'caseSensitive': False})['matches'] == [
        [True, True], [False, False],
    ]
    assert workspace.find_cells(name, ' ')['total'] == 0
    with pytest.raises(ValueError, match='整数'):
        workspace.replace_cells(name, '5', 'text')
    assert workspace._frame(name).equals(frame)
    assert workspace.replace_cells(name, 'foo', 'new') == 5
    assert workspace._frame(name)['A'].tolist() == ['new', 'new', 'foobar', ' FOO']
    assert workspace.edit_history(name)
    assert workspace._frame(name).equals(frame)
    workspace.filter_dataset(name, 0, 'FOO', '=')
    assert workspace.find_cells(name, 'FOO')['total'] == 2
    assert workspace.grid_page(name, 0, 1, 0, 2, {'query': 'FOO', 'caseSensitive': True})['matches'] == [[True, False]]
    with pytest.raises(ValueError, match='筛选'):
        workspace.replace_cells(name, 'FOO', 'new')


def test_workspace_header_paste_and_delete_up_follow_formula_sources():
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Grid': pd.DataFrame({'A': [1, 2, 3, 4], 'B': [10, 20, 30, 40]})})
    workspace.define_formula(name, 0, 'Double', 'C1 * 2', True)
    workspace.paste_with_header(name, 0, 'X\tB\n100\t1\n200\t2')
    data = workspace._frame(name)
    assert data.columns.tolist() == ['X', 'B', 'Double']
    assert data['Double'].dropna().tolist() == [200, 400]
    assert data[['X', 'B']].iloc[2:].isna().all().all()
    with pytest.raises(ValueError, match='公式列'):
        workspace.paste_with_header(name, 2, 'Y\n9')
    workspace.delete_cells_up(name, 0, 0, 1, 1)
    assert workspace._frame(name)['Double'].dropna().tolist() == [400]
    assert workspace.edit_history(name)
    assert workspace._frame(name)['Double'].dropna().tolist() == [200, 400]
    workspace.delete_cells_up(name, 0, 1, 4, 1, whole_columns=True)
    assert workspace._frame(name).columns.tolist() == ['X', 'Double']
    assert workspace.edit_history(name)
    assert workspace._frame(name).columns.tolist() == ['X', 'B', 'Double']


def test_one_shot_formula_keeps_unrelated_links_and_rejects_cycles():
    import pandas as pd
    from worksheet_formulas import FormulaError

    workspace = Workspace()
    name, = workspace._add({'Grid': pd.DataFrame({'A': [1, 2], 'B': [10, 20]})})
    workspace.define_formula(name, 0, 'Double', 'C1 * 2', True)
    workspace.define_formula(name, 1, 'Sum', 'C1 + C2', False)

    assert workspace._frame(name)['Sum'].tolist() == [11, 22]
    assert list(workspace._project[name]['meta']['formulas']) == ['Double']
    workspace.edit_cell(name, 0, 0, '4')
    assert workspace._frame(name)['Double'].tolist() == [8, 4]

    info = workspace.formula_info(name)
    assert info['auto'] is True
    assert [(item['column'], item['expression']) for item in info['items']] == [('Double', 'C1 * 2')]
    info = workspace.set_formula_auto(name, False)
    assert info['auto'] is False
    workspace.edit_cell(name, 0, 0, '5')
    assert workspace.formula_info(name)['items'][0]['stale'] is True
    info = workspace.recalculate_formulas(name)
    assert info['items'][0]['stale'] is False
    assert workspace._frame(name)['Double'].tolist() == [10, 4]
    workspace.delete_cells_up(name, 0, 0, len(workspace._frame(name)), 1, whole_columns=True)
    broken = workspace.formula_info(name)['items'][0]
    assert broken['stale'] is True
    assert '已不存在' in broken['error']
    assert workspace.edit_history(name)
    assert workspace.delete_formula(name, 'Double')['items'] == []
    assert workspace._frame(name)['Double'].tolist() == [10, 4]

    cycle = Workspace()
    cycle_name, = cycle._add({'Grid': pd.DataFrame({'A': [1, 2], 'B': [10, 20]})})
    cycle.define_formula(cycle_name, 0, '', 'C2 * 2', True)
    with pytest.raises(FormulaError, match='循环引用'):
        cycle.define_formula(cycle_name, 1, '', 'C1 * 2', True)


def test_workspace_row_and_empty_column_operations_are_atomic_and_undoable():
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Grid': pd.DataFrame({
        'A': pd.Series([1, 2, 3], dtype='Int64'), 'B': ['x', 'y', 'z'],
    })})
    workspace.insert_rows(name, 1, 2)
    assert workspace._frame(name)['A'].iloc[[0, 3, 4]].tolist() == [1, 2, 3]
    assert workspace._frame(name)['A'].iloc[1:3].isna().all()
    assert str(workspace._frame(name)['A'].dtype) == 'Int64'

    workspace.insert_rows(name, 0, 1, duplicate=True)
    assert workspace._frame(name)['B'].dropna().tolist() == ['x', 'x', 'y', 'z']
    workspace.delete_rows(name, 2, 2)
    assert workspace._frame(name)['A'].tolist() == [1, 1, 2, 3]
    workspace.append_column(name)
    assert workspace._frame(name).columns.tolist() == ['A', 'B', '新列1']
    assert workspace._frame(name)['新列1'].isna().all()

    assert workspace.edit_history(name)
    assert workspace._frame(name).columns.tolist() == ['A', 'B']

    typed = Workspace()
    typed_name, = typed._add({'Typed': pd.DataFrame({
        'Integer': pd.Series([1, 2], dtype='int64'),
        'Decimal': pd.Series([1.5, 2.5], dtype='float64'),
        'Flag': pd.Series([True, False], dtype='bool'),
        'When': pd.to_datetime(['2026-01-01', '2026-01-02']),
    })})
    typed.insert_rows(typed_name, 1, 1)
    frame = typed._frame(typed_name)
    assert frame.iloc[1][['Integer', 'Decimal', 'Flag']].isna().all()
    assert str(frame['When'].dtype).startswith('datetime64')
    assert pd.isna(frame['When'].iloc[1])


@pytest.mark.parametrize('index_type', ['text', 'date', 'timezone_date', 'int64', 'uint64'])
def test_insert_rows_preserves_large_integers_and_business_index(tmp_path, index_type):
    import pandas as pd

    index = {
        'text': pd.Index(['abc', 'def'], name='ID'),
        'date': pd.date_range('2026-01-01', periods=2, name='ID').as_unit('s'),
        'timezone_date': pd.date_range('2026-01-01', periods=2, tz='Asia/Shanghai', name='ID'),
        'int64': pd.Index([2**53 + 1, -2**63], dtype='int64', name='ID'),
        'uint64': pd.Index([2**64 - 1, 2**63], dtype='uint64', name='ID'),
    }[index_type]
    original = pd.DataFrame({'signed': pd.array([2**53 + 1, -2**63], dtype='int64'),
                             'unsigned': pd.array([2**64 - 1, 2**63], dtype='uint64')},
                            index=index)
    workspace = Workspace()
    name, = workspace._add({'Data': original})
    path = tmp_path / 'rows.dexpl'
    workspace.save_project(path)
    baseline = Workspace()
    baseline.open_project(path)
    pd.testing.assert_frame_equal(baseline._frame(name), original)
    workspace.insert_rows(name, 1)
    result = workspace._frame(name).copy()
    assert result.index.name == 'ID'
    assert list(result.index[[0, 2]]) == list(index)
    assert pd.isna(result.index[1])
    assert result.dtypes.astype(str).tolist() == ['Int64', 'UInt64']
    for column in original:
        assert result[column].dropna().tolist() == original[column].tolist()
    workspace.delete_rows(name, 0)
    assert workspace._frame(name).index[-1] == index[-1]
    deleted = workspace._frame(name).copy()
    assert workspace.edit_history(name)
    pd.testing.assert_frame_equal(workspace._frame(name), result)
    assert workspace.edit_history(name, redo=True)
    pd.testing.assert_frame_equal(workspace._frame(name), deleted)
    assert workspace.edit_history(name)
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    pd.testing.assert_frame_equal(reopened._frame(name), result)


@pytest.mark.parametrize('values', [
    (10, 20),
    (2**53, 2**53 + 1),
    (2**63 - 2, 2**63 - 1),
    (-2**63, -2**63 + 1),
])
def test_multiindex_insert_save_reopen_and_undo_keeps_integer_levels(tmp_path, values):
    import pandas as pd

    index = pd.MultiIndex.from_tuples([(values[0], 'A'), (values[1], 'B')],
                                      names=['batch', 'tag'])
    original = pd.DataFrame({'x': [1.0, 2.0]}, index=index)
    workspace = Workspace()
    name, = workspace._add({'Data': original})
    path = tmp_path / 'multi.dexpl'
    workspace.save_project(path)
    workspace.insert_rows(name, 1)
    inserted = workspace._frame(name).copy()
    assert str(inserted.index.levels[0].dtype) == 'int64'
    assert inserted.index.codes[0].tolist() == [0, -1, 1]
    assert inserted.index.levels[0].tolist() == list(values)
    assert list(inserted.index.names) == ['batch', 'tag']
    assert workspace.edit_history(name)
    pd.testing.assert_frame_equal(workspace._frame(name), original)
    assert workspace.edit_history(name, redo=True)
    pd.testing.assert_frame_equal(workspace._frame(name), inserted)
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    pd.testing.assert_frame_equal(reopened._frame(name), inserted)
    # The index copy stays inline, but missing codes make the level depend on
    # it: a v1–v3 reader would read the integer level back through float.
    import json
    import zipfile
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['version'] == 4
        assert 'index' not in manifest['sheets'][0]
        assert 'minijmp_multi_index' in manifest['sheets'][0]['pandas']
    workspace.worksheet_index(name, 'toggle')
    labels = workspace.grid_page(name, 0, 3, 0, 1)['index_labels']
    assert labels == [f'{values[0]}, A', 'NaN, NaN', f'{values[1]}, B']


def test_plain_multiindex_project_keeps_v1_for_older_readers(tmp_path):
    import json
    import zipfile
    import pandas as pd

    index = pd.MultiIndex.from_tuples([(10, 'A'), (20, 'B')], names=['batch', 'tag'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]}, index=index)})
    path = tmp_path / 'plain.dexpl'
    workspace.save_project(path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    assert manifest['version'] == 1
    assert 'index' not in manifest['sheets'][0]
    assert 'minijmp_multi_index' in manifest['sheets'][0]['pandas']


def test_many_sheets_keep_index_copies_out_of_the_manifest(tmp_path):
    import json
    import zipfile
    import numpy as np
    import pandas as pd

    rows = 175_000
    index = pd.MultiIndex.from_arrays([np.arange(rows) % 2, np.arange(rows) % 3])
    frame = pd.DataFrame({'v': np.zeros(rows, dtype=np.uint8)}, index=index)
    project = {f'S{number}': {'table': frame} for number in range(18)}
    path = tmp_path / 'many.dexpl'
    workspace = Workspace()
    workspace._project = {**project, 'meta': {}}
    workspace.save_project(path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert archive.getinfo('manifest.json').file_size <= 16 * 1024**2
        # The cumulative budget spills the later index copies to members.
        assert any('index' in entry for entry in manifest['sheets'])
    reopened = Workspace()
    reopened.open_project(path)
    restored = reopened._frame('S0').index
    assert [str(level.dtype) for level in restored.levels] == ['int64', 'int64']
    assert restored.levels[0].tolist() == [0, 1]


def test_reset_keeps_float_index_level_numeric(tmp_path):
    import pandas as pd

    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]},
                                                 index=pd.Index([10.5, 2.5], name='f'))})
    workspace.worksheet_index(name, 'reset', False)
    assert str(workspace._frame(name)['f'].dtype) == 'float64'
    path = tmp_path / 'float.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    values = reopened._frame(name).sort_values('f')['f'].tolist()
    assert values == [2.5, 10.5]


def test_multiindex_manifest_accounts_for_other_metadata(tmp_path, monkeypatch):
    import zipfile
    import pandas as pd
    from worksheet_core import import_limits

    # Measure the real serialized file, then make the remaining capacity one
    # byte smaller than its inline form. Non-index metadata alone still fits.
    workspace = Workspace()
    index = pd.MultiIndex.from_arrays([[1, 2] * 500, ['x', 'y'] * 500])
    frame = pd.DataFrame({'v': range(1000)}, index=index)
    workspace._project = {'Data': {'table': frame}, 'meta': {'notes': '文' * 2000}}
    path = tmp_path / 'budget.dexpl'
    workspace.save_project(path)
    with zipfile.ZipFile(path) as archive:
        size = archive.getinfo('manifest.json').file_size
        assert 'index' not in json.loads(archive.read('manifest.json'))['sheets'][0]
    monkeypatch.setattr(import_limits, 'MAX_METADATA_BYTES', size - 1)
    workspace.save_project(path)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['version'] == 4 and manifest['sheets'][0]['index'] in archive.namelist()
        assert archive.getinfo('manifest.json').file_size < size
    restored = Workspace()
    restored.open_project(path)
    pd.testing.assert_frame_equal(restored._frame('Data'), frame)
    assert restored._project['meta']['notes'] == '文' * 2000
    before = path.read_bytes()
    monkeypatch.setattr(import_limits, 'MAX_METADATA_BYTES', 5000)
    with pytest.raises(ValueError, match='元数据'):
        workspace.save_project(path)
    assert path.read_bytes() == before


def test_multiindex_reset_preserves_category_and_duration_semantics(tmp_path):
    import pandas as pd

    levels = [pd.CategoricalIndex(['a', 'z'], categories=['z', 'a', 'unused'], ordered=True),
              pd.to_timedelta([10, 2], unit='D').as_unit('ms')]
    index = pd.MultiIndex(levels=levels, codes=[[0, -1, 1], [0, -1, 1]], names=['grade', 'delta'])
    frame = pd.DataFrame({'v': [10, 20, 30]}, index=index)
    workspace = Workspace()
    name, = workspace._add({'Data': frame})
    workspace.worksheet_index(name, 'reset', False)
    path = tmp_path / 'typed-reset.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    result = reopened._frame(name)
    pd.testing.assert_frame_equal(result, frame.reset_index(), check_categorical=True)
    reopened.sort_dataset(name, 0)
    assert reopened._frame(name)['v'].tolist() == [30, 10, 20]


def test_multiindex_copy_keeps_named_timezone_dst_and_scalar_unit(tmp_path):
    import pandas as pd

    stamps = pd.DatetimeIndex(['2026-01-17 09:20', '2026-07-17 09:20'],
                              tz='America/New_York').as_unit('ns')
    index = pd.MultiIndex.from_arrays([stamps, [1, 2]], names=['stamp', 'id'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'v': [1, 2]}, index=index)})
    workspace.insert_rows(name, 1)
    workspace.worksheet_index(name, 'copy')
    path = tmp_path / 'named-zone.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    rows = reopened._frame(name)['index'].tolist()
    assert rows[1] == (None, None)
    for (restored, _), source in zip([rows[0], rows[2]], stamps):
        assert restored == source and restored.unit == source.unit
        assert str(restored.tz) == str(source.tz)
        assert restored + pd.DateOffset(months=6) == source + pd.DateOffset(months=6)


def test_workspace_wire_precision_survives_page_copy_and_project_round_trip(tmp_path):
    import pandas as pd

    values = [-2**63, -2**63 + 1, 2**63 - 1, 2**53, -2**53, 2**53 - 1, 1 - 2**53]
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'id': pd.Series(values, dtype='int64')})})
    expected = [[str(value)] if not -2**53 < value < 2**53 else [value] for value in values]
    assert workspace.page(name) == expected
    assert workspace.grid_page(name, 0, len(values), 0, 1)['cells'] == expected
    assert workspace.copy_cells(name, 0, 0, len(values), 1) == ''.join(
        f'{row[0]}\n' for row in expected)
    path = tmp_path / 'precision.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened._frame(name)['id'].tolist() == values
    assert reopened.page(name) == expected


def test_multiindex_copy_reset_and_reopen_keep_large_integer_values(tmp_path):
    import pandas as pd

    index = pd.MultiIndex.from_tuples([(9007199254740993, 'A'),
                                       (9007199254740995, 'B')], names=['id', 'tag'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]}, index=index)})
    workspace.worksheet_index(name, 'copy')
    copied = workspace._frame(name)['index'].tolist()
    assert [(str(a), b) for a, b in copied] == [('9007199254740993', 'A'),
                                                ('9007199254740995', 'B')]
    path = tmp_path / 'copy.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert [(str(a), b) for a, b in reopened._frame(name)['index'].tolist()] == [
        ('9007199254740993', 'A'), ('9007199254740995', 'B')]
    assert [str(value) for value in reopened._frame(name).index.levels[0]] == [
        '9007199254740993', '9007199254740995']

    reopened.insert_rows(name, 1)
    reopened.worksheet_index(name, 'reset', False)
    frame = reopened._frame(name)
    assert [str(value) for value in frame['id'].tolist()] == [
        '9007199254740993', '<NA>', '9007199254740995']
    assert frame['tag'].tolist()[:1] == ['A'] and frame['tag'].isna().tolist() == [False, True, False]
    assert str(frame['id'].dtype) == 'Int64'


def test_multiindex_copy_datetime_level_round_trips_exactly(tmp_path):
    import pandas as pd

    stamps = pd.to_datetime(['2026-01-02 00:00:00', '2026-01-03 00:00:00.123'], format='ISO8601')
    index = pd.MultiIndex.from_arrays([stamps, [1001, 1002]], names=['time', 'id'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]}, index=index)})
    workspace.worksheet_index(name, 'copy')
    path = tmp_path / 'dated-copy.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    frame = reopened._frame(name)
    assert [str(value) for value in frame.index.levels[0]] == [
        '2026-01-02 00:00:00', '2026-01-03 00:00:00.123000']
    assert str(frame.index.levels[0].dtype) == 'datetime64[us]'
    copied = frame['index'].tolist()
    assert [(str(item[0]), item[1]) for item in copied] == [
        ('2026-01-02 00:00:00', 1001), ('2026-01-03 00:00:00.123000', 1002)]
    assert all(isinstance(item[0], pd.Timestamp) for item in copied)


@pytest.mark.parametrize('order', ['ascending', 'descending'])
def test_multiindex_mixed_precision_datetime_saves_and_reopens(tmp_path, order):
    import pandas as pd

    stamps = pd.to_datetime(['2026-01-02 00:00:00', '2026-01-03 00:00:00.123'], format='ISO8601')
    ids = [1001, 1002]
    if order == 'descending':
        stamps, ids = stamps[::-1], ids[::-1]
    index = pd.MultiIndex.from_arrays([stamps, ids], names=['time', 'id'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]}, index=index)})
    path = tmp_path / f'{order}.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    restored = reopened._frame(name).index
    assert [str(value) for value in restored] == [str(value) for value in index]
    assert str(restored.levels[0].dtype) == 'datetime64[us]'
    reopened.save_project(tmp_path / f'{order}-resaved.dexpl')


def test_multiindex_datetime_and_integer_insert_round_trip(tmp_path):
    import pandas as pd

    index = pd.MultiIndex.from_arrays(
        [pd.to_datetime(['2026-01-02', '2026-01-03']), [10, 20]], names=['date', 'batch'])
    workspace = Workspace()
    name, = workspace._add({'Data': pd.DataFrame({'x': [1.0, 2.0]}, index=index)})
    workspace.insert_rows(name, 1)
    path = tmp_path / 'dated.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    restored = reopened._frame(name)
    assert [str(level.dtype) for level in restored.index.levels] == ['datetime64[us]', 'int64']
    assert [str(value) for value in restored.index.levels[1]] == ['10', '20']
    assert [code.tolist() for code in restored.index.codes] == [[0, -1, 1], [0, -1, 1]]
    reopened.worksheet_index(name, 'toggle')
    assert reopened.grid_page(name, 0, 3, 0, 1)['index_labels'] == [
        '2026-01-02 00:00:00, 10', 'NaN, NaN', '2026-01-03 00:00:00, 20']


def test_large_multiindex_uses_separate_member_and_keeps_original_on_limit(tmp_path, monkeypatch):
    import json
    import zipfile
    import worksheet_io
    import numpy as np
    import pandas as pd

    rows = 60_000
    index = pd.MultiIndex.from_arrays([np.arange(10**18, 10**18 + rows), np.arange(rows) % 50],
                                      names=['serial', 'phase'])
    project = {'Data': {'table': pd.DataFrame({'x': np.arange(rows, dtype=float)}, index=index)}}
    path = tmp_path / 'large.dexpl'
    worksheet_io.write_project_file(path, project)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        # The separate index member is not a v1 structure; old readers must
        # report an unsupported version rather than a corrupt archive.
        assert manifest['version'] == 4
        assert archive.getinfo('manifest.json').file_size < 16 * 1024**2
        assert manifest['sheets'][0]['index'] == 'worksheets/index_001.json'
        assert archive.getinfo('worksheets/index_001.json').file_size > 0
    restored = worksheet_io.read_project_file(path)['Data']['table']
    assert restored.index.levels[0].tolist() == list(range(10**18, 10**18 + rows))

    before = path.read_bytes()
    monkeypatch.setattr(worksheet_io, 'MAX_INDEX_BYTES', 1024)
    with pytest.raises(ValueError, match='索引信息超过容量限制'):
        worksheet_io.write_project_file(path, project)
    assert path.read_bytes() == before
    with pytest.raises(ValueError, match='索引归档路径或容量'):
        worksheet_io.read_project_file(path)


def test_multiindex_column_headers_keep_integer_levels(tmp_path):
    import pandas as pd

    columns = pd.MultiIndex.from_arrays(
        [pd.array([10, None, 20], dtype='Int64'), pd.array(['A', None, 'B'], dtype='string')],
        names=['batch', 'tag'])
    original = pd.DataFrame([[1.0, 2.0, 3.0]], columns=columns)
    workspace = Workspace()
    name, = workspace._add({'Data': original})
    path = tmp_path / 'columns.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    restored = reopened._frame(name).columns
    assert [str(level.dtype) for level in restored.levels] == ['Int64', 'string']
    assert restored.levels[0].tolist() == [10, 20]
    assert restored.codes[0].tolist() == [0, -1, 1]
    pd.testing.assert_frame_equal(reopened._frame(name), original)


def test_workspace_advanced_text_import_preserves_legacy_controls(tmp_path):
    source = tmp_path / 'advanced.csv'
    source.write_text('# exported\nID;Value;When\n001;1,5;2026-01-02\n002;2,5;2026-01-03\n', encoding='utf-8')
    options = {
        'advanced': True, 'encoding': 'utf-8', 'delimiter': ';', 'header': 0,
        'decimal': ',', 'skiprows': 1, 'skip_blank_lines': True,
        'parse_dates': True, 'numbers_as_string': True,
    }
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=options)
    frame = workspace._frame(name)
    assert frame['ID'].tolist() == ['001', '002']
    assert frame['Value'].tolist() == ['1,5', '2,5']

    options['numbers_as_string'] = False
    options['date_format'] = ''
    name, = workspace.import_file(source, csv_options=options)
    frame = workspace._frame(name)
    assert frame['Value'].tolist() == [1.5, 2.5]
    assert str(frame['When'].dtype).startswith('datetime64')
    preview = workspace.preview_csv(source, options)
    assert preview['headers'] == ['ID', 'Value', 'When']
    assert preview['rows'][0][1] == 1.5


def test_workspace_rectangular_clipboard_is_typed_and_atomic():
    import pandas as pd

    frame = pd.DataFrame({'A': [1, 2, 3], 'B': [True, False, True],
                          'C': ['=1+1', 'comma, text', 'multi\nline']})
    workspace = Workspace()
    name, = workspace._add({'Grid': frame})
    copied = workspace.copy_cells(name, 0, 2, 3, 1)
    assert copied == "'=1+1\ncomma, text\n\"multi\nline\"\n"
    with pytest.raises(ValueError, match='布尔'):
        workspace.paste_cells(name, 0, 0, 2, 2, '8\ttrue\n9\tbad')
    assert workspace._frame(name).equals(frame)
    assert not workspace.edit_history(name)
    workspace.paste_cells(name, 0, 0, 2, 2, '8,true\n9,false')
    assert workspace._frame(name)['A'].tolist() == [8, 9, 3]
    assert workspace.edit_history(name)
    assert workspace._frame(name).equals(frame)
    workspace.paste_cells(name, 1, 1, 1, 1, 'true\t"hello\nworld"\nfalse\tgoodbye')
    assert workspace._frame(name)['C'].tolist()[1:] == ['hello\nworld', 'goodbye']
    workspace.clear_cells(name, 1, 0, 2, 2)
    edited = workspace._frame(name)
    assert str(edited['A'].dtype) == 'Int64'
    assert edited.iloc[1:, :2].isna().all().all()
    assert workspace.edit_history(name)
    assert workspace._frame(name)['A'].tolist() == [1, 2, 3]


def test_workspace_pca_locator_uses_complete_case_source_rows():
    import base64
    import struct

    import pandas as pd

    frame = pd.DataFrame({'X': [1, None, 3, 4, 6], 'Y': [3, 4, 8, 2, 7]})
    workspace = Workspace()
    name, = workspace._add({'PCA source': frame})
    workspace.analyze(name, 'pca', [0, 1], parameters={'n_components': 2, 'missing': 'drop'})
    chart = workspace.pca_score_chart(name, True, [1, 2], 'drop')
    assert chart['source'] == name
    rows = struct.unpack('<4I', base64.b64decode(chart['source_rows']))
    assert rows == (1, 3, 4, 5)
    assert workspace.pca_source_row(name, chart['source_snapshot'], rows[1]) == 3
    workspace.edit_cell(name, 0, 0, 2)
    with pytest.raises(ValueError, match='已更改'):
        workspace.pca_source_row(name, chart['source_snapshot'], rows[1])
    projection = workspace.pca_score_chart(name, False, [1, 2], 'drop')
    assert projection['source_snapshot'] != chart['source_snapshot']
    assert workspace.pca_source_row(name, projection['source_snapshot'], rows[1]) == 3


def test_workspace_pca_exploration_matches_contributions_and_group_statistics():
    import pandas as pd

    from pca_analysis import fit_pca
    from workspace_api import wire_result

    frame = pd.DataFrame({'A': [1, 4, 2, 6, 7, 3], 'B': [5, 4, 7, 1, 2, 8],
                          'C': [6, 2, 4, 9, 1, 4]})
    workspace = Workspace()
    name, = workspace._add({'Training': frame})
    workspace.analyze(name, 'pca', [0, 1, 2], parameters={'n_components': 2})
    model = fit_pca(frame, list(frame.columns), n_components=2)
    chart = workspace.pca_score_chart(name, True, [1, 2], 'error')
    assert chart['count'] == len(frame)
    report = workspace.analyze(name, 'pca_explore', [], remember=True,
                               parameters={'selection': '{"row": 3}', 'statistic': 't2'})
    assert report['statistics']['tables']['contribution'] == wire_result(model.contributions(2, 't2'))
    assert report['png']
    report = workspace.analyze(name, 'pca_explore', [], remember=True,
                               parameters={'kind': 'compare', 'selection': '{"A":[0,1],"B":[2,3]}'})
    assert report['statistics']['tables']['groups'] == wire_result(model.compare_groups([0, 1], [2, 3]))
    assert report['png']
    scores = model.scores
    xmin, ymin = scores.min(axis=0) - .1
    xmax, ymax = scores.max(axis=0) + .1
    selection = json.dumps({'A': {'bounds': [xmin, xmax, ymin, ymax], 'geometry': 'rectangle'}, 'B': [0, 1]})
    report = workspace.analyze(name, 'pca_explore', [],
                               parameters={'kind': 'compare', 'selection': selection})
    assert report['statistics']['tables']['groups'] == wire_result(model.compare_groups(range(6), [0, 1]))


@pytest.mark.parametrize('method', ['lda', 'qda'])
def test_workspace_discriminant_fit_and_mapping(method, tmp_path):
    from discriminant_analysis import fit_discriminant
    from test_discriminant_analysis import training_frame

    frame = training_frame()
    sample = frame[['y', 'x']].iloc[:4].rename(columns={'x': 'new X', 'y': 'new Y'}).copy()
    sample.iloc[1, 0] = float('nan')
    workspace = Workspace()
    train, test = workspace._add({'Train': frame, 'Predict': sample})
    options = dict(method=method, prior='empirical', loo=True)
    fit = workspace.analyze(train, 'discriminant_analysis', [2, 0, 1], parameters=options, remember=True)
    assert fit['png']
    assert fit['discriminant_prediction']
    assert workspace.result_snapshot(fit['result_index'])['discriminant_prediction']
    model_info = workspace.discriminant_model_options()
    assert model_info == dict(method=method, columns=['x', 'y'])
    expected = fit_discriminant(frame, '状态', ['x', 'y'], **options)
    assert fit['statistics']['cross_validation']['predicted'] == expected.cross_validation.predicted.tolist()
    result = workspace.analyze(test, 'discriminant_prediction', [1, 0], remember=True)
    prediction = expected.model.predict(sample, ['new X', 'new Y'])
    assert result['statistics']['predicted'] == prediction.predicted.tolist()
    assert result['statistics']['valid'] == [True, False, True, True]
    assert result['report'][0]['rows'][1] == [2, None, None, None, None]
    assert workspace.result_history()[-1]['sheet'] == test
    exported = tmp_path / 'prediction.csv'
    workspace.export_result_table(result['result_index'], 0, exported)
    assert exported.read_text(encoding='utf-8-sig').splitlines()[2].startswith('2,')
    project = tmp_path / 'discriminant.dexpl'
    workspace.save_project(project)
    workspace.open_project(project)
    assert not workspace.result_snapshot(fit['result_index'])['discriminant_prediction']
    assert workspace.result_snapshot(result['result_index'])['report'][0]['rows'][1] == [2, None, None, None, None]


def test_workspace_factor_scores_and_correspondence_details(tmp_path):
    import pandas as pd

    from correspondence_analysis import correspondence_categories, multiple_correspondence
    from factor_analysis import fit_factors
    from test_factor_analysis import known_population

    workspace = Workspace()
    data, _, _ = known_population()
    data.loc[len(data)] = float('nan')
    table = pd.DataFrame({'A': ['x', 'x', 'y', 'y', 'x', 'y'],
                          'B': ['p', 'q', 'p', 'q', 'p', 'q']})
    names = workspace._add({'Factor': data, 'Categories': table})
    factor = workspace.analyze(names[0], 'factor_analysis', list(range(6)), remember=True)
    expected = fit_factors(data, data.columns, 2)
    assert workspace.write_factor_scores(factor['result_index']) == names[0]
    assert workspace._frame(names[0])['因子1得分'].dropna().tolist() == pytest.approx(expected.scores[:, 0])
    assert pd.isna(workspace._frame(names[0])['因子1得分'].iloc[-1])
    ca = workspace.analyze(names[1], 'correspondence', [0, 1], remember=True)
    expected_ca = correspondence_categories(table, 'A', 'B')
    assert ca['statistics']['eigenvalues'] == pytest.approx(expected_ca.eigenvalues)
    mca = workspace.analyze(names[1], 'multiple_correspondence', [0, 1], remember=True)
    expected_mca = multiple_correspondence(table, ['A', 'B'])
    assert mca['statistics']['eigenvalues'] == pytest.approx(expected_mca.eigenvalues)
    details = tmp_path / 'MCA.csv'
    workspace.export_mca_result(mca['result_index'], details)
    detail_rows = pd.read_csv(details)
    assert len(detail_rows) == sum(expected_mca.frequencies.shape) * len(expected_mca.eigenvalues)
    workspace.edit_cell(names[1], 0, 0, 'y')
    original = details.read_bytes()
    workspace.export_mca_result(mca['result_index'], details)
    assert details.read_bytes() == original
    project = tmp_path / 'changed-source.dexpl'
    workspace.save_project(project)
    workspace.open_project(project)
    with pytest.raises(ValueError, match='已更改'):
        workspace.export_mca_result(mca['result_index'], details)


def test_correspondence_frequency_labels_and_filtered_mca_export(tmp_path):
    import pandas as pd
    from correspondence_analysis import correspondence_table

    frequency = pd.DataFrame({'region': ['North', 'South', 'West'], 'A': [10, 2, 8],
                              'B': [3, 9, 5], 'C': [4, 7, 1]})
    categories = pd.DataFrame({'A': ['x', 'x', 'y', 'y', 'x', 'y'],
                               'B': ['p', 'q', 'p', 'q', 'p', 'q'],
                               'group': ['keep', 'keep', 'keep', 'keep', 'skip', 'skip']})
    workspace = Workspace()
    frequency_name, category_name = workspace._add({'Frequency': frequency, 'Categories': categories})
    ca = workspace.analyze(frequency_name, 'correspondence', [1, 2, 3], remember=True,
                           parameters={'input': 'frequencies', 'row_label': 0})
    assert ca['statistics']['eigenvalues'] == pytest.approx(
        correspondence_table(frequency.set_index('region')).eigenvalues)
    block = next(block for block in ca['report'] if block.get('title') == '有效频数列联表')
    assert [row[0] for row in block['rows']] == frequency['region'].tolist()

    workspace.filter_dataset(category_name, 2, 'keep')
    mca = workspace.analyze(category_name, 'multiple_correspondence', [0, 1], remember=True)
    assert mca['mca_export']
    assert workspace.result_snapshot(mca['result_index'])['mca_export']
    workspace.filter_dataset(category_name, 2, '')
    detail = tmp_path / 'filtered-mca.csv'
    workspace.export_mca_result(mca['result_index'], detail)
    individual_rows = pd.read_csv(detail).query("类型 == '个体'")
    assert set(individual_rows['来源行号']) == {1, 2, 3, 4}
    assert individual_rows['维度'].max() == len(mca['statistics']['eigenvalues'])


@pytest.mark.parametrize('legacy', [False, True])
def test_filtered_factor_scores_keep_source_positions(tmp_path, legacy):
    import pandas as pd
    from factor_analysis import fit_factors
    from test_factor_analysis import known_population

    frame, _, _ = known_population()
    keep = list(range(0, len(frame), 2))
    frame['group'] = ['keep' if i in keep else 'skip' for i in range(len(frame))]
    frame.index = frame.index // 2
    expected = fit_factors(frame.iloc[keep], list('abcdef'), 2)
    workspace = Workspace()
    name, = workspace._add({'因子': frame})
    workspace.filter_dataset(name, 6, 'keep')
    result = workspace.analyze(name, 'factor_analysis', list(range(6)), remember=True)
    assert result['factor_writeback']
    scores = next(block for block in result['report'] if block.get('title') == '因子得分')
    assert [row[0] for row in scores['rows']] == [index + 1 for index in keep]
    index = result['result_index']
    record = workspace._result(index)
    if legacy:
        record['parameters'].pop('factor_scores_block')
    else:
        position = int(record['parameters']['factor_scores_block'])
        assert record['blocks'][position]['title'] == '因子得分'
        record['blocks'][position]['title'] = '因子得分明细'
        headers = record['blocks'][position]['headers']
        headers[:] = [f'重命名列 {i + 1}' for i in range(len(headers))]
    workspace.rename_dataset(name, '因子重命名')
    name = '因子重命名'
    output = tmp_path / 'factor.dexpl'
    workspace.save_project(output)
    reopened = Workspace()
    reopened.open_project(output)
    assert reopened.write_factor_scores(index) == name
    workspace.write_factor_scores(index)
    assert workspace._frame(name)['因子1得分'].tolist() == pytest.approx(expected.scores[:, 0])
    workspace.filter_dataset(name, 6, '')
    assert workspace._frame(name)['因子1得分'].iloc[1::2].isna().all()
    pd.testing.assert_frame_equal(reopened._frame(name), workspace._frame(name))
    assert workspace.edit_history(name)
    pd.testing.assert_frame_equal(workspace._frame(name), frame)


def test_workspace_clustering_and_writeback(tmp_path):
    import pandas as pd
    from multivariate_cluster import hierarchical_cluster, kmeans_cluster

    frame = pd.DataFrame({'A': [0, 1, 3, 10, 11, 13, None],
                          'B': [1, 3, 2, 11, 13, 12, 3]})
    workspace = Workspace()
    name, = workspace._add({'Cluster': frame})
    expected = hierarchical_cluster(frame, ['A', 'B'], clusters=2, scale=True)
    result = workspace.analyze(name, 'cluster_observations', [0, 1], remember=True)
    assert result['statistics']['labels'] == expected.labels.tolist()
    assert result['cluster_writeback'] and result['png']
    variables = workspace.analyze(name, 'cluster_variables', [0, 1], parameters={'threshold': 1})
    assert variables['statistics']['labels'] == [1, 1]
    options = dict(seed=18, silhouette=True, elbow=3)
    kmeans = workspace.analyze(name, 'kmeans', [0, 1], parameters=options, remember=True)
    expected_kmeans = kmeans_cluster(frame, ['A', 'B'], 2, seed=18, scale=True, silhouette=True)
    assert kmeans['statistics']['labels'] == expected_kmeans.labels.tolist()
    assert len(kmeans['statistics']['elbow']) == 3
    filename = tmp_path / 'cluster.dexpl'
    workspace.save_project(filename)
    reopened = Workspace()
    reopened.open_project(filename)
    assert reopened.result_snapshot(kmeans['result_index'])['cluster_writeback']
    from base64 import b64decode

    chart = reopened.cluster_plot_data(kmeans['result_index'])
    assert reopened.result_snapshot(kmeans['result_index'])['cluster_plot']
    import numpy as np

    points = {}
    for group in chart['groups']:
        rows = np.frombuffer(b64decode(group['rows']), dtype='<u4')
        coordinates = np.frombuffer(b64decode(group['points']), dtype='<f8').reshape(-1, 2)
        points.update(zip(rows.tolist(), coordinates.tolist()))
    assert points == {i + 1: row for i, row in enumerate(frame.iloc[:6].values.tolist())}
    assert reopened.cluster_plot_locate(kmeans['result_index'], 3) == name
    reopened.write_cluster_assignments(kmeans['result_index'])
    output = reopened._frame(name)
    assert output['K-means 聚类编号'].dropna().tolist() == expected_kmeans.labels.tolist()
    assert output['K-means 中心距离'].dropna().tolist() == pytest.approx(expected_kmeans.distances)
    assert pd.isna(output['K-means 聚类编号'].iloc[-1])
    with pytest.raises(ValueError, match='已更改'):
        reopened.cluster_plot_locate(kmeans['result_index'], 3)
    with pytest.raises(ValueError, match='已更改'):
        reopened.write_cluster_assignments(kmeans['result_index'])


@pytest.mark.parametrize('method', ['cluster_observations', 'kmeans'])
@pytest.mark.parametrize('legacy', [False, True])
def test_filtered_clustering_writes_source_positions_and_survives_reopening(tmp_path, method, legacy):
    import pandas as pd

    frame = pd.DataFrame({'group': ['keep', 'skip', 'keep', 'skip', 'keep', 'keep'],
                          'x': [1, 100, 3, 200, 10, None], 'y': [2, 300, 5, 400, 12, 14]},
                         index=[0, 1, 1, 0, 2, 2])
    workspace = Workspace()
    name, = workspace._add({'聚类': frame})
    workspace.filter_dataset(name, 0, 'keep')
    options = {'seed': 7} if method == 'kmeans' else {}
    result = workspace.analyze(name, method, [1, 2], parameters=options, remember=True)
    index = result['result_index']
    assert result['cluster_writeback']
    block = next(block for block in result['report'] if block.get('title') == '聚类归属')
    assert [row[0] for row in block['rows']] == [1, 3, 5]
    record = workspace._result(index)
    if legacy:
        record['parameters'].pop('cluster_assignments_block')
    else:
        position = int(record['parameters']['cluster_assignments_block'])
        assert record['blocks'][position]['title'] == '聚类归属'
        record['blocks'][position]['title'] = '聚类归属明细'
        headers = record['blocks'][position]['headers']
        headers[:] = [f'重命名列 {i + 1}' for i in range(len(headers))]
    workspace.rename_dataset(name, '聚类重命名')
    name = '聚类重命名'
    if method == 'kmeans':
        assert workspace.cluster_plot_data(index)['count'] == 3
        assert workspace.cluster_plot_locate(index, 5, visible=True) == {'name': name, 'row': 3}
    before = tmp_path / 'before.dexpl'
    workspace.save_project(before)
    reopened = Workspace()
    reopened.open_project(before)
    if method == 'kmeans':
        assert reopened.cluster_plot_data(index) == workspace.cluster_plot_data(index)
        assert reopened.cluster_plot_locate(index, 5, visible=True) == {'name': name, 'row': 5}
    assert reopened.write_cluster_assignments(index) == name
    assert reopened._frame(name).iloc[[0, 2, 4], 3].tolist() == result['statistics']['labels']
    workspace.write_cluster_assignments(index)
    assert workspace._frame(name).shape[0] == 4
    assert workspace._frame(name).iloc[:3, 3].tolist() == result['statistics']['labels']
    workspace.filter_dataset(name, 0, '')
    assert workspace._frame(name).iloc[[1, 3, 5], 3].isna().all()
    assert workspace.edit_history(name)
    pd.testing.assert_frame_equal(workspace._frame(name), frame)
    assert workspace.edit_history(name, redo=True)
    after = tmp_path / 'after.dexpl'
    workspace.save_project(after)
    reopened.open_project(after)
    pd.testing.assert_frame_equal(reopened._frame(name), workspace._frame(name))
    with pytest.raises(ValueError, match='已更改'):
        reopened.write_cluster_assignments(index)


def test_workspace_time_series_matches_headless_calculation(tmp_path):
    from threading import Event
    import pandas as pd

    from time_series_analysis import analyze_time_series
    from workspace_api import wire_result

    frame = pd.DataFrame({'X': [1, 4, 2, 6, 7, 3, 4, 5], 'Y': [5, 4, 7, 1, 2, 8, 4, 3]})
    source = tmp_path / 'series.csv'
    frame.to_csv(source, index=False)
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    parameters = {'analysis': 'correlation', 'lags': 2, 'chart': 'acf', 'order': 'unused', 'seasonal_order': 'unused'}
    result = workspace.analyze(name, 'time_series', [0, 1], parameters=parameters)
    expected = analyze_time_series(frame, 'X', other='Y', analysis='correlation', lags=2)
    assert result['statistics']['tables'] == wire_result(expected.tables)
    assert any(block.get('title') == '自相关' for block in result['report'])
    chart = tmp_path / 'acf.png'
    workspace.export_analysis_chart(name, 'time_series', [0, 1], chart, parameters=parameters)
    assert chart.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    canceled = Event()
    canceled.set()
    with pytest.raises(InterruptedError, match='时间序列分析已取消'):
        workspace.analyze(name, 'time_series', [0, 1], parameters=parameters, remember=True, cancel=canceled)
    assert workspace.result_history() == []


def test_time_series_switches_chart_and_exports_fitted_forecast(tmp_path):
    import pandas as pd
    from time_series_analysis import analyze_time_series
    from time_series_report import export_frame

    frame = pd.DataFrame({'y': [1, 5, 3, 9, 8, 10],
                          'time': pd.date_range('2025-01-01', periods=6, freq='min', tz='Asia/Shanghai')})
    workspace = Workspace()
    name, = workspace._add({'时序': frame.copy()})
    options = dict(analysis='moving_average', window=3, forecast_steps=2, smoothing_interval=True)
    result = workspace.analyze(name, 'dated_time_series', [0, 1], parameters=options, remember=True)
    index = result['result_index']
    before = workspace.result_snapshot(index)
    assert before['time_series_chart']['charts'] == ['series', 'forecast', 'smoothing', '无']
    workspace.edit_cell(name, 0, 0, '500')
    switched = workspace.update_time_series_chart(index, 'forecast')
    assert switched['png'] != before['png']
    assert switched['report'] == before['report']
    assert len(workspace.result_history()) == 1
    forecast = next(i for i, block in enumerate(switched['report']) if block.get('title') == '预测')
    expected = export_frame(analyze_time_series(frame, 'y', time='time', **options).tables['forecast'])
    output = tmp_path / 'forecast.xlsx'
    workspace.export_result_table(index, forecast, output)
    exported = pd.read_excel(output)
    assert exported['实际时间'].tolist() == expected['实际时间'].tolist()
    assert exported['预测值'].tolist() == pytest.approx(expected['预测值'].tolist())
    output_sheet = workspace.result_table_to_dataset(index, forecast)
    assert workspace._frame(output_sheet)['预测值'].tolist() == pytest.approx(expected['预测值'].tolist())
    project = tmp_path / 'forecast.dexpl'
    workspace.save_project(project)
    workspace.open_project(project)
    assert workspace.result_snapshot(index)['png'] == switched['png']
    assert workspace.result_snapshot(index)['time_series_chart'] is None


def test_workspace_round_trip_and_analysis(tmp_path):
    source = tmp_path / 'measurements.csv'
    source.write_text('X,Y\n1,3\n2,5\n3,8\n4,9\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    assert workspace.page(name, 1, 2, column_offset=1) == [[5], [8]]
    assert workspace.analyze(name, 'describe', [0])['statistics']['mean'] == 2.5
    result = workspace.analyze(name, 'linear_fit', [0, 1])
    assert result['statistics']['slope'] == 2.1
    assert any(block['kind'] == 'table' for block in result['report'])
    json.dumps(result, allow_nan=False)
    project = tmp_path / 'sample.dexpl'
    workspace.save_project(project)
    reopened = Workspace()
    assert reopened.open_project(project) == workspace.list_datasets()
    assert reopened.page(name) == workspace.page(name)


def test_workspace_linear_fit_intervals_and_constant_response_validation(tmp_path):
    import pandas as pd

    source = tmp_path / 'linear.csv'
    source.write_text('X,Y\n1,2\n2,3\n3,5\n4,8\n5,9\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(
        name, 'linear_fit', [0, 1], remember=True,
        parameters={'alpha': .1, 'show_CI': True, 'show_PI': True, 'xlabel': '预测', 'ylabel': '响应',
                    'ortho': True, 'ortho_ratio': 2, 'ortho_resid': True})
    from ortho_fit import orthogonal_fit
    from workspace_api import wire_result

    expected = orthogonal_fit([1, 2, 3, 4, 5], [2, 3, 5, 8, 9], error_ratio=2, alpha=.1, print_out=False)
    assert result['statistics']['slope'] == pytest.approx(1.9)
    assert result['statistics']['Orthogonal Regression'] == wire_result(expected)
    assert any(block.get('title') == '逐观测诊断' for block in result['report'])
    assert any('90.0%' in block.get('text', '') for block in result['report'])
    assert result['png'].startswith('iVBORw0KGgo')

    constant, = workspace._add({'常数响应': pd.DataFrame({'X': [1, 2, 3, 4], 'Y': [5, 5, 5, 5]})})
    with pytest.raises(ValueError, match='均不能为常量'):
        workspace.analyze(constant, 'linear_fit', [0, 1])
    for method, options in [('linear_fit', {'linear': False}), ('orthogonal_fit', {'ortho': False})]:
        scatter = workspace.analyze(constant, method, [0, 1], parameters=options, remember=True)
        assert scatter['statistics'] == {}
        assert scatter['png'].startswith('iVBORw0KGgo')


@pytest.mark.parametrize('method', ['pareto', 'pareto_grouped'])
def test_workspace_pareto_plot_options_reach_plot(monkeypatch, method):
    calls = []

    def plot_quality(result, **options):
        calls.append((result, options))

    monkeypatch.setattr('quality_tools_plots.plot_quality', plot_quality)
    result = {'kind': 'pareto'}
    options = dict(reference=False, title='缺陷分析', xlabel='缺陷', ylabel='频数')
    assert Workspace._analysis_figure(method, result, options) is None
    assert calls == [(result, options)]


def test_analysis_and_project_import_without_legacy_gui():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, '-c', '''
import sys
for module in ('tkinter', '_tkinter', 'pandastable', 'pandastable_local'):
    sys.modules[module] = None
from workspace_api import Workspace
from describe import describe
from linear_fit import linear_fit
from t_test import t_test_1sample
from graph_layout import read_layouts
from worksheet_formulas import evaluate
from worksheet_merge import merge_worksheets
from worksheet_core.worksheet_selection import subset_row_mask
from workspace_api import analysis_options
assert analysis_options()
workspace = Workspace()
name = workspace.new_dataset()
assert workspace.list_datasets() == [dict(name=name, rows=20, columns=5, filtered=False)]
assert 'factor_analysis' not in sys.modules
assert 'cluster_report' not in sys.modules
assert 'correspondence_report' not in sys.modules
'''], cwd=root / 'code', check=True, capture_output=True)


def test_edit_filter_formula_history_and_result_persistence(tmp_path):
    source = tmp_path / 'demo.csv'
    source.write_text('X,Y\n3,9\n1,3\n2,5\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    workspace.define_formula(name, 0, 'Double', 'C1 * 2', True)
    workspace.edit_cell(name, 0, 0, '4')
    assert workspace.page(name)[0] == [4, 9, 8.0]
    assert workspace.edit_history(name)
    assert workspace.page(name)[0] == [3, 9, 6.0]
    assert workspace.edit_history(name, redo=True)
    workspace.sort_dataset(name, 0)
    assert workspace.page(name)[0] == [1, 3, 2.0]
    workspace.filter_dataset(name, 1, '5')
    assert workspace.list_datasets()[0]['filtered']
    assert workspace.page(name) == [[2, 5, 4.0]]
    workspace.filter_dataset(name, 1, '')
    analysis = workspace.analyze(name, 'describe', [0], remember=True)
    workspace.rename_dataset(name, 'Saved')
    project = tmp_path / 'sample.dexpl'
    workspace.save_project(project)
    reopened = Workspace()
    assert reopened.open_project(project)[0]['name'] == 'Saved'
    assert reopened.result_snapshot(analysis['result_index'])['source'] == 'Saved'
    assert len(reopened.page('Saved')) == 3
    reopened.edit_cell('Saved', 0, 0, '8')
    assert reopened.page('Saved')[0][2] == 16.0


def test_workspace_transforms_and_shared_quality_outputs(tmp_path):
    source = tmp_path / 'defects.csv'
    source.write_text('Class,Group,Count\nA,One,2\nA,Two,3\nB,One,4\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    subset = workspace.subset_dataset(name, [0, 2], conditions=[(2, '>', '2', '')])
    assert workspace.page(subset) == [['A', 3], ['B', 4]]
    one, two = workspace.split_dataset(name, [1])
    merged, counts = workspace.merge_datasets(one, two, [0, 2], [2], keys=([0], [0]))
    assert counts == (1, 1, 0)
    assert workspace.list_datasets()[-1]['name'] == merged
    result = workspace.analyze(name, 'pareto_grouped', [0, 1, 2], remember=True)
    assert result['png']
    assert len([block for block in result['report'] if block['kind'] == 'table']) == 2
    ranks = workspace.analyze(name, 'sign', [2], parameters={'direction': '右侧'})
    assert ranks['statistics']['n'] == 3


def test_open_legacy_stable_engineering_examples(tmp_path):
    from pathlib import Path

    samples = Path(__file__).resolve().parents[1] / 'sample_data'
    workspace = Workspace()
    for source in sorted(samples.glob('*.dexpl')):
        datasets = workspace.open_project(source)
        assert datasets and datasets[0]['rows']
        destination = tmp_path / source.name
        workspace.save_project(destination)
        assert Workspace().open_project(destination) == datasets


def test_capability_result_and_plot_share_core(tmp_path):
    source = tmp_path / 'measurements.csv'
    source.write_text('X\n9.8\n10.2\n9.9\n10.1\n9.85\n10.15\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    result = workspace.analyze(name, 'process_capability', [0], parameters={'lsl': 9, 'usl': 11}, remember=True)
    assert result['statistics']['indices']['Ppk'] > 1
    assert result['png']
    assert any(block.get('title') == '控制图诊断' for block in result['report'])



def test_worksheet_calculations_preserve_values_and_undo(tmp_path):
    from scipy.stats import norm
    from worksheet_calculation_core import random_values

    source = tmp_path / 'source.csv'
    source.write_text('X,G\n0,a\n1,b\n2,a\n,a\n', encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    result = api.calculate_worksheet(name, 'unstack', columns=[0, 1])
    assert api.page(result) == [[0, 1], [2, None], [None, None]]
    result = api.calculate_worksheet(name, 'sample', columns=[0, 1], count=4, seed=11)
    assert any(row == [None, 'a'] for row in api.page(result))
    assert sorted(row[0] for row in api.page(result) if row[0] is not None) == [0, 1, 2]
    seed = 2**60 + 1
    result = api.calculate_worksheet(name, 'random', seed=str(seed), count=3)
    assert [row[0] for row in api.page(result)] == list(random_values('normal', (0, 1), 3, seed))
    result = api.calculate_worksheet(name, 'probability', constant=0, operation='cdf')
    assert api.page(result) == [[0.5]]
    assert api.calculate_worksheet(name, 'probability', columns=[0], operation='cdf', current_sheet=True) == name
    cells = api.page(name)
    assert [row[-1] for row in cells[:3]] == pytest.approx(norm.cdf([0, 1, 2]))
    assert cells[-1][-1] is None
    with pytest.raises(ValueError, match='已存在'):
        api.calculate_worksheet(name, 'probability', current_sheet=True)
    assert api.page(name) == cells
    api.edit_history(name)
    assert [column['name'] for column in api.schema(name)] == ['X', 'G']


def test_worksheet_column_operations_keep_original_data_and_formula_links(tmp_path):
    source = tmp_path / 'source.csv'
    source.write_text('X,G\n1152921504606846977,a\n3,b\n4,a\n5,\n', encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    original = api.page(name)
    assert api.calculate_worksheet(name, 'split_column', columns=[0, 1]) == name
    assert [c['name'] for c in api.schema(name)] == ['X', 'G', 'a', 'b']
    assert api.page(name)[0][-2:] == [original[0][0], original[1][0]]
    assert api.page(name)[1][-2:] == [original[2][0], None]
    api.edit_history(name)
    assert api.page(name) == original
    assert api.calculate_worksheet(name, 'stack_columns', columns=[0, 1]) == name
    assert api.page(name, offset=4)[0][-2:] == ['G', 'a']
    assert api.page(name)[0][-2:] == ['X', original[0][0]]

    source = tmp_path / 'header.csv'
    source.write_text('X,G\n4,Group\n2,a\n3,b\n', encoding='utf-8')
    name, = api.import_file(source)
    api.define_formula(name, 0, 'Formula', 'C1 * 2', True)
    assert api.calculate_worksheet(name, 'promote_headers') == name
    assert [c['name'] for c in api.schema(name)][:2] == ['4', 'Group']
    assert api.page(name)[0] == [4, 'Group', 8]
    path = tmp_path / 'promoted.dexpl'
    api.save_project(path)
    restored = Workspace()
    restored.open_project(path)
    restored.edit_cell(name, 0, 0, '5')
    assert restored.page(name)[0] == [5, 'Group', 10]
    api.edit_history(name)
    assert [c['name'] for c in api.schema(name)] == ['X', 'G', 'Formula']


def test_multikey_sort_and_convert_headers_preserve_worksheet_relationships(tmp_path):
    source = tmp_path / 'sort.csv'
    source.write_text('Group,Value,Marker\n2,9,a\n1,8,b\n1,6,c\n1,8,d\n2,7,e\n', encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    original = api.page(name)
    keys, ascending = [0, 1], [True, False]
    api.calculate_worksheet(name, 'sort_all', keys=keys, ascending=ascending)
    assert [row[2] for row in api.page(name)] == ['b', 'd', 'c', 'a', 'e']
    api.edit_history(name)
    api.define_formula(name, 1, 'Twice', 'C2 * 2', True)
    api.calculate_worksheet(name, 'sort_selected', columns=[0, 1], keys=keys, ascending=ascending)
    assert [row[2] for row in api.page(name)] == ['a', 'b', 'c', 'd', 'e']
    assert [row[3] for row in api.page(name)] == [16, 16, 12, 18, 14]
    with pytest.raises(ValueError, match='公式列'):
        api.calculate_worksheet(name, 'sort_selected', columns=[0, 3], keys=[0], ascending=[True])
    api.edit_history(name)
    assert [row[:3] for row in api.page(name)] == original

    api.calculate_worksheet(name, 'convert_headers', pattern='Value', replacement='Group', prefix='X ', case='lower')
    assert [field['name'] for field in api.schema(name)] == ['x group', 'x group_1', 'x marker', 'x twice']
    api.edit_cell(name, 0, 1, '3')
    assert api.page(name)[0] == [2, 3, 'a', 6]


def test_worksheet_reshape_persists_group_labels_and_results(tmp_path):
    source = tmp_path / 'grouped.csv'
    source.write_text('Team,Shift,X,Y\na,day,2,3\na,day,4,5\na,night,8,7\nb,night,6,9\n',
                      encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    counts = api.reshape_dataset(name, 'counts', columns=[0])
    assert api.page(counts) == [['a', 3], ['b', 1]]
    paired = api.reshape_dataset(name, 'counts', columns=[0, 1])
    assert api.page(paired) == [['day', 2, 0], ['night', 1, 1]]
    aggregate = api.reshape_dataset(name, 'aggregate', rows=[0], values=[2, 3],
                                    functions=['sum', 'max'], mapped=True, group_index=True)
    assert api.page(aggregate) == [['a', 14, 7], ['b', 6, 9]]
    multiple = api.reshape_dataset(name, 'aggregate', rows=[0], values=[2], functions=['sum', 'max'])
    assert [item['name'] for item in api.schema(multiple)] == ['Team', 'X / sum', 'X / max']
    counts = api.reshape_dataset(name, 'crosstab', rows=[0], columns=[1], margins=True)
    assert api.page(counts) == [['a', 2, 1, 3], ['b', 0, 1, 1], ['All', 2, 2, 4]]
    tab = api.reshape_dataset(name, 'crosstab', rows=[0], columns=[1], values=[2],
                              functions=['mean', 'sum'], margins=True)
    assert api.page(tab)[0] == ['a', 3, 8, pytest.approx(14 / 3), 6, 8, 14]
    pivot = api.reshape_dataset(name, 'pivot', rows=[0], columns=[1], values=[2], functions=['sum'])
    assert api.page(pivot) == [['a', 6, 8], ['b', None, 6]]
    long = api.reshape_dataset(name, 'melt', rows=[0], values=[2, 3], variable='measurement')
    assert api.page(long)[:2] == [['a', 'X', 2], ['a', 'X', 4]]
    assert api.page(long)[-1] == ['b', 'Y', 9]

    path = tmp_path / 'reshape.dexpl'
    api.save_project(path)
    restored = Workspace()
    restored.open_project(path)
    assert restored.page(pivot) == api.page(pivot)


def test_combine_datasets_supports_legacy_merge_concat_and_undo(tmp_path):
    left_path = tmp_path / 'left.csv'
    right_path = tmp_path / 'right.csv'
    left_path.write_text('ID,Value,L\n1,1152921504606846977,a\n2,5,b\n', encoding='utf-8')
    right_path.write_text('Key,Value,R\n1,7,c\n3,9,d\n', encoding='utf-8')
    api = Workspace()
    left, = api.import_file(left_path)
    right, = api.import_file(right_path)
    original = api.page(left)
    exact = '1152921504606846977'

    merged = api.combine_datasets(left, right, left_keys=[0], right_keys=[0],
                                  suffixes=('_left', '_right'), how='outer')
    assert [item['name'] for item in api.schema(merged)] == ['ID', 'Value_left', 'L', 'Key', 'Value_right', 'R']
    assert api.page(merged) == [[1, exact, 'a', 1, 7, 'c'], [2, '5', 'b', None, None, None],
                                [None, None, None, 3, 9, 'd']]

    with pytest.raises(ValueError, match='overlapping'):
        api.combine_datasets(left, right, method='concat', verify_integrity=True, replace_left=True)
    assert api.page(left) == original
    assert api.combine_datasets(left, right, method='concat', how='outer', ignore_index=True,
                                verify_integrity=True, replace_left=True) == left
    assert api.page(left)[0] == [1, exact, 'a', None, None]
    assert api.page(left)[-1] == [None, 9, None, 3, 'd']
    api.edit_history(left)
    assert api.page(left) == original


def test_worksheet_transforms_use_ranges_and_legacy_window_defaults(tmp_path):
    source = tmp_path / 'numeric.csv'
    source.write_text('A,B\n1,2\n2,3\n3,4\n4,5\n', encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    original = api.page(name)
    api.transform_worksheet(name, 'cells', 'power', cells=(1, 0, 2, 1), constant=2)
    assert api.page(name) == [[1, 2], [4, 3], [9, 4], [4, 5]]
    api.edit_history(name)
    assert api.page(name) == original
    api.transform_worksheet(name, 'row', 'sum', columns=[0, 1], output_name='Total')
    assert [row[2] for row in api.page(name)] == [3, 5, 7, 9]
    api.transform_worksheet(name, 'window', 'mean', columns=[0])
    assert [row[1] for row in api.page(name)] == [None, 1.5, 2.5, 3.5]
    api.transform_worksheet(name, 'window', 'std', columns=[0], operation='expanding', suffix='_exp')
    assert [row[1] for row in api.page(name)] == [None, 0.5, pytest.approx((2 / 3)**0.5), pytest.approx(1.25**0.5)]
    api.transform_worksheet(name, 'window', 'mean', columns=[0], operation='shift', suffix='_previous')
    assert [row[1] for row in api.page(name)] == [None, 1, 2, 3]
    api.define_formula(name, 0, 'Linked', 'C1 * 2', True)
    with pytest.raises(ValueError, match='公式列'):
        api.transform_worksheet(name, 'cells', 'log')


def test_worksheet_text_preview_and_full_export(tmp_path):
    source = tmp_path / 'text.csv'
    source.write_text('Code,Amount\n' + '\n'.join(f'测试{i},{i}' for i in range(205)), encoding='utf-8')
    api = Workspace()
    name, = api.import_file(source)
    assert 'memory usage:' in api.worksheet_info(name)
    result = api.worksheet_text(name, header=False, index=False)
    assert (result['rows'], result['preview_rows']) == (205, 200)
    assert '测试199' in result['text'] and '测试204' not in result['text']
    output = tmp_path / 'text.txt'
    api.export_worksheet_text(name, output, header=False, index=False)
    assert '测试204' in output.read_text(encoding='utf-8')
    selection = api.worksheet_text(name, cells=(204, 1, 1, 1), header=False, index=False)
    assert selection['text'].strip() == '204'


def test_web_layout_edits_preserve_legacy_project_layouts(tmp_path):
    from base64 import b64decode
    from io import BytesIO

    import pandas as pd
    from PIL import Image

    api = Workspace()
    name, = api._add({'来源': pd.DataFrame({'X': [1, 2, 3, 4], 'Y': [3, 5, 7, 9]})})
    result = api.analyze(name, 'histogram', [0], remember=True)['result_index']
    assert api.layout_graphs()[0]['index'] == result
    layout = api.configure_layout(None, dict(name='报表', title='趋势与分布', numbered=True))
    api.edit_layout_cell(layout, 'add', 3, result)
    with pytest.raises(ValueError, match='无法保留'):
        api.configure_layout(layout, dict(columns=1))
    with pytest.raises(ValueError, match='已有图形'):
        api.edit_layout_cell(layout, 'add', 3, result)
    api.edit_layout_cell(layout, 'move', 0, 3)
    layout = api.configure_layout(layout, dict(name='对照页', columns=1, width=210, height=297))
    state = api.layout_state(layout)
    with Image.open(BytesIO(b64decode(state['preview']))) as image:
        assert image.height > image.width
        assert image.height <= 1000
    assert state['cells'] == {'0': '单列直方图'}
    assert len(state['bounds']) == 2
    assert all(0 <= fraction <= 1 for box in state['bounds'] for fraction in box)
    from struct import unpack_from

    dib = api.layout_dib(layout, 120)
    assert unpack_from('<ii', dib, 4) == (round(210 * 120 / 25.4), round(297 * 120 / 25.4))
    project = tmp_path / 'layout.dexpl'
    api.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.layout_list() == ['对照页']
    assert reopened.layout_state(layout) == state
    for suffix, signature in [('png', b'\x89PNG'), ('pdf', b'%PDF')]:
        destination = tmp_path / f'layout.{suffix}'
        reopened.export_layout(layout, 120, destination)
        assert destination.read_bytes().startswith(signature)
    reopened.edit_layout_cell(layout, 'remove', 0)
    assert reopened.layout_state(layout)['cells'] == {}
    reopened.remove_layout(layout)
    assert reopened.layout_list() == []


def test_export_project_graphs_and_sheet_reports_preserve_result_scope(tmp_path):
    import re
    import pandas as pd

    api = Workspace()
    left, right = api._add({'源数据': pd.DataFrame({'X': [1, 2, 3, 4]}),
                            '对照数据': pd.DataFrame({'对照': [5, 6, 7, 8]})})
    api.analyze(left, 'describe', [0], remember=True)
    api.analyze(left, 'histogram', [0], remember=True)
    api.analyze(right, 'histogram', [0], remember=True)
    pdf = tmp_path / '工程图形.pdf'
    api.export_project_graphs(pdf)
    assert len(re.findall(rb'/Type\s*/Page\b', pdf.read_bytes())) == 2
    text = tmp_path / '报告.txt'
    api.export_sheet_reports(left, text)
    report = text.read_text(encoding='utf-8')
    assert '描述性统计' in report and '单列直方图' in report
    assert '对照' not in report
    api.remove_result(1)
    assert [(item['sheet'], item['has_graph']) for item in api.result_history()] == [(left, False), (right, True)]
    api.export_project_graphs(pdf)
    assert len(re.findall(rb'/Type\s*/Page\b', pdf.read_bytes())) == 1
    project = tmp_path / '报告.dexpl'
    api.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.result_history() == api.result_history()


def test_quality_tool_adapters_match_original_results():
    import pandas as pd
    from quality_tools import multi_vari, run_chart
    from workspace_api import wire_result

    source = pd.DataFrame({'测量': [1, 2, 4, 5, 3, 4, 7, 9],
                           '批': ['A', 'A', 'B', 'B', 'C', 'C', 'D', 'D'],
                           '设备': ['甲', '乙', '甲', '乙', '甲', '乙', '甲', '乙']})
    api = Workspace()
    name, = api._add({'质量': source})
    options = dict(statistic='median', alpha=.025)
    expected = run_chart(source, '测量', subgroup='批', **options)
    actual = api.analyze(name, 'run_chart', [0, 1], parameters=options, remember=True)
    assert actual['statistics'] == wire_result(expected)
    assert actual['png'].startswith('iVBOR')

    expected = multi_vari(source, '测量', ['批', '设备'])
    actual = api.analyze(name, 'multi_vari', [0, 1, 2], parameters={'raw': False}, remember=True)
    assert actual['statistics']['tables'] == wire_result(expected['tables'])
    assert actual['png'].startswith('iVBOR')

    causes = api.analyze(name, 'cause_effect', [1, 2], parameters={
        'problem': '变差偏大', 'causes': '设备,磨损,轴承\n方法,操作差异'}, remember=True)
    assert causes['statistics']['problem'] == '变差偏大'
    table = next(block for block in causes['report'] if block.get('title') == '原因结构')
    assert table['rows'][:2] == [['设备', '磨损', '轴承'], ['方法', '操作差异', '']]
    assert ['A', '甲', ''] in table['rows']
    assert causes['png'].startswith('iVBOR')


def test_six_sigma_and_tolerance_adapters():
    import pandas as pd
    from quality_tools import six_sigma_metrics
    from ti import ti_nonparametric, ti_norm
    from workspace_api import wire_result

    api = Workspace()
    name, = api._add({'质量': pd.DataFrame({'计数': [45, 55], '样本': [1, 2]})})
    result = api.analyze(name, 'six_sigma_metrics', [], parameters={
        'count_0_column': 0, 'total_1': '8', 'total_2': '9007199254740993', 'total_3': '4', 'shift': True})
    assert result['statistics']['metrics'] == wire_result(six_sigma_metrics(100, 8, 9007199254740993, 4, shift=True))
    result = api.analyze(name, 'six_sigma_yields', [], parameters={'stages': 'A,20,19\nB,0.8'}, remember=True)
    assert result['statistics']['rty'] == 0.76
    assert result['png'].startswith('iVBOR')
    result = api.analyze(name, 'tolerance_interval', [], parameters={
        'sample_n': 50, 'sample_mean': 12, 'sample_std': 2})
    assert result['statistics'] == wire_result(ti_norm(sample_n=50, sample_mean=12, sample_std=2))
    result = api.analyze(name, 'tolerance_interval', [1], parameters={'method': '非参数', 'coverage': .5})
    assert result['statistics'] == wire_result(ti_nonparametric([1, 2], P=.5))


def test_pair_regression_adapters_preserve_legacy_coefficients_and_diagnostics():
    import pandas as pd
    from linear_fit import linear_fit
    from ortho_fit import orthogonal_fit
    from utilities import norm_test
    from workspace_api import wire_result

    x = [1, 2, 3, 4, 5, 6]
    y = [2, 4, 7, 7, 11, 13]
    api = Workspace()
    name, = api._add({'回归': pd.DataFrame({'X': [1, 2, 99, 3, 4, 5, 6],
                                          'Y': [2, 4, None, 7, 7, 11, 13]})})
    result = api.analyze(name, 'orthogonal_fit', [0, 1], remember=True,
                         parameters={'ortho_ratio': 2, 'alpha': .1, 'ortho_resid': True})
    expected = orthogonal_fit(x, y, error_ratio=2, alpha=.1, print_out=False)
    assert result['statistics']['Orthogonal Regression'] == wire_result(expected)
    assert result['png'].startswith('iVBOR')
    assert any(block.get('title') == '逐观测诊断' for block in result['report'])
    result = api.analyze(name, 'regression_residuals', [0, 1], remember=True)
    assert result['statistics'] == wire_result(norm_test(linear_fit(x, y, print_out=False)['Residual']))
    assert result['png'].startswith('iVBOR')


@pytest.mark.parametrize(('method', 'grouped', 'kind', 'count'), [
    ('mann_whitney', 'mann_whitney_grouped', 'mann', 2),
    ('kruskal_wallis_columns', 'kruskal_wallis', 'kruskal', 3),
    ('mood_median_columns', 'mood_median', 'mood', 3),
])
def test_web_rank_input_modes_preserve_results_and_sample_names(method, grouped, kind, count):
    import pandas as pd
    from nonparametric_tests import analyze_ranks
    from workspace_api import wire_result

    raw = pd.DataFrame({'甲': [1, 2, 5, None], '乙': [4, 7, 8, 9], '丙': [12, 13, 16, None]})
    raw = raw.iloc[:, :count]
    stacked = raw.melt(var_name='组别', value_name='读数')
    api = Workspace()
    raw_name, grouped_name = api._add({'分列': raw, '分组': stacked})
    expected = wire_result(analyze_ranks(raw, kind, raw.columns.tolist(), emit=lambda _: None))
    reports = [
        api.analyze(raw_name, method, list(range(count)), remember=True),
        api.analyze(grouped_name, grouped, [1, 0], remember=True),
    ]
    for result in reports:
        assert result['statistics'] == expected
        assert any('、'.join(raw.columns) in block.get('text', '') for block in result['report'])
    with pytest.raises(ValueError, match='不同'):
        api.analyze(raw_name, method, [0, 0], remember=True)
    with pytest.raises(ValueError, match='数值样本'):
        api.analyze(grouped_name, grouped, [0, 1], remember=True)


@pytest.mark.parametrize('kind', ['one', 'independent', 'paired'])
def test_equivalence_workspace_preserves_direction_and_row_pairing(kind):
    import numpy as np
    import pandas as pd
    from t_test import equivalence_tost
    from workspace_api import wire_result

    first = np.array([10, 9, 12, np.nan, 15, 13])
    second = np.array([9, 9, np.nan, 2, 13, 14])
    api = Workspace()
    name, = api._add({'等效性': pd.DataFrame({'第一列': first, '第二列': second})})
    options = dict(lower=-3, upper=7, alpha=.1)
    if kind == 'one':
        columns = [0]
        expected = equivalence_tost(first, target=11, **options)
        with pytest.raises(ValueError, match='目标值'):
            api.analyze(name, 'equivalence_one', columns, parameters={**options, 'target': ''})
        options['target'] = 11
    else:
        columns = [0, 1]
        expected = equivalence_tost(second, first, paired=kind == 'paired',
                                    pooled=kind == 'independent', **options)
        options['direction'] = '第一列减第二列'
        if kind == 'independent':
            options['method'] = '等方差'
    result = api.analyze(name, f'equivalence_{kind}', columns, parameters=options, remember=True)
    assert result['statistics'] == wire_result(expected)
    assert result['png'].startswith('iVBOR')
    assert [block['title'] for block in result['report'] if block['kind'] == 'table'] == [
        '等效性单侧检验', '等效性区间及结论']


def test_confidence_intervals_keep_legacy_one_and_two_sided_bounds():
    import pandas as pd
    from utilities import mean_std_CIs
    from workspace_api import wire_result

    workspace = Workspace()
    name, = workspace._add({'测量': pd.DataFrame({'响应': [1., 2., None, 5., 9.]})})
    result = workspace.analyze(name, 'confidence_intervals', [0], parameters={'alpha': .1})
    assert result['statistics'] == wire_result(mean_std_CIs([1., 2., 5., 9.], alpha=.1))
    table, = [block for block in result['report'] if block['kind'] == 'table']
    assert table['title'] == '置信区间'
    assert table['headers'][-2:] == ['单侧置信下限', '单侧置信上限']


@pytest.mark.parametrize('interaction', [True, False])
def test_two_way_anova_keeps_type_three_model_and_matching_rows(interaction):
    import pandas as pd
    from two_way_anova import two_way_anova
    from workspace_api import wire_result

    a = ['低'] * 4 + ['高'] * 4
    b = ['甲', '甲', '乙', '乙'] * 2
    y = [1., 2., 3., 4., 2., 4., 5., 8.]
    frame = pd.DataFrame({'温度': a + ['低', None], '批次': b + ['甲', '甲'],
                          '响应': [*map(str, y), 'bad', '9']})
    workspace = Workspace()
    name, = workspace._add({'试验': frame})
    result = workspace.analyze(name, 'two_way_anova', [0, 1, 2],
                               parameters={'interaction': interaction})
    assert result['statistics'] == wire_result(
        two_way_anova(y, factor_listA=a, factor_listB=b, interaction=interaction))
    table = next(block for block in result['report'] if block.get('title') == '方差分析表')
    assert table['rows'][0][0] == '温度'
    assert any(row[0] == '温度*批次' for row in table['rows']) == interaction


@pytest.mark.parametrize('kind', ['t_test', 'z_test', 'single_std_test'])
@pytest.mark.parametrize('summarized', [False, True])
def test_single_sample_adapters_match_old_calculations(kind, summarized):
    import pandas as pd
    from chi_sq import var_1sample
    from t_test import t_test_1sample, z_test_1sample
    from workspace_api import wire_result

    x = [1., 4., 7., 8., 11.]
    workspace = Workspace()
    name, = workspace._add({'样本': pd.DataFrame({'值': [*x, None]})})
    summary = {'sample_n': 20}
    if kind != 'single_std_test':
        summary['sample_mean'] = 8.
    if kind != 'z_test':
        summary['sample_std'] = 2.
    if not summarized:
        summary = {}
    parameters = dict(alpha=.1, **summary)
    if kind == 't_test':
        expected = t_test_1sample(x, 3, **parameters)
        parameters['target'] = 3
    elif kind == 'z_test':
        expected = z_test_1sample(x, 3, 4, print_out=False, **parameters)
        parameters.update(target=3, s0=4)
    else:
        expected = var_1sample(None if summarized else x, s0=4, **parameters)
        parameters['s0'] = 4
    result = workspace.analyze(name, kind, [] if summarized else [0], parameters=parameters)
    assert result['statistics'] == wire_result(expected)
    assert any(block.get('title') == '检验结果' for block in result['report'])


def test_proportions_support_mixed_summary_and_event_columns():
    import pandas as pd
    from proportion_test import prop_2sample, prop_test_1sample
    from workspace_api import wire_result

    api = Workspace()
    name, = api._add({'样本': pd.DataFrame({'状态': ['OK', 'ok', '坏', '坏', '']})})
    first = api.analyze(name, 'proportion_1', [], parameters={
        'proportion_1_column': 0, 'event_1': 'OK', 'p0': .4})
    assert first['statistics'] == wire_result(prop_test_1sample(events=2, N=4, p0=.4))
    second = api.analyze(name, 'proportion_2', [], parameters={
        'events_1': 3, 'trials_1': 11, 'proportion_2_column': 0, 'event_2': 'ok'})
    assert second['statistics'] == wire_result(prop_2sample(n1=11, e1=3, n2=4, e2=2))


@pytest.mark.parametrize('groups, method, direction', [(1, '精确', '小于'), (2, '正态近似', '大于')])
def test_poisson_rate_adapters_preserve_direction_method_and_units(groups, method, direction):
    import pandas as pd
    from proportion_test import poisson_rate
    from workspace_api import wire_result

    api = Workspace()
    name, = api._add({'样本': pd.DataFrame({'值': []})})
    parameters = {'events_1': 30, 'exposure_1': 12, 'null': 2, 'method': method,
                  'direction': direction, 'unit': '小时'}
    if groups == 2:
        parameters.update(events_2=24, exposure_2=20)
    result = api.analyze(name, f'poisson_rates_{groups}', [], parameters=parameters)
    expected = poisson_rate([30, 24][:groups], [12, 20][:groups], null=2,
                            alternative='less' if groups == 1 else 'greater',
                            method='exact' if groups == 1 else 'normal')
    assert result['statistics'] == wire_result(expected)
    assert '事件/小时' in str(result['report'])


def test_variance_ratio_keeps_group_order_and_summary_scale():
    import pandas as pd
    from chi_sq import variance_ratio_test
    from workspace_api import wire_result

    first, second = [3, 5, 9, 12, 13, 15], [10, 11, 13, 14, 15, 16]
    source = pd.DataFrame({'响应': first + second, '组': ['Z'] * 6 + ['A'] * 6})
    workspace = Workspace()
    name, = workspace._add({'质量': source})
    grouped = workspace.analyze(name, 'variance_ratio', [0, 1], parameters={
        'input_mode': '数值列和分组列', 'method': 'Bonett', 'scale': '标准差比', 'direction': '右侧'})
    assert grouped['statistics'] == wire_result(
        variance_ratio_test([first, second], method='Bonett', scale='std', alternative='greater'))
    table = next(block for block in grouped['report'] if block.get('title') == '样本离散度')
    assert [row[0] for row in table['rows']] == ['Z', 'A']
    summary = workspace.analyze(name, 'variance_ratio', [], parameters={
        'input_mode': '汇总', 'n_1': 7, 'n_2': 10, 'value_1': 3, 'value_2': 2})
    assert summary['statistics'] == wire_result(variance_ratio_test(summary=[(7, 9), (10, 4)]))


def test_multiple_variance_adapters_return_legacy_comparisons_and_render_intervals():
    import pandas as pd
    from chi_sq import equal_variances_mc, multi_pop_var_test
    from workspace_api import wire_result

    groups = [[1, 2, 3, 7, 8], [1, 2, 3, 4, 6], [2, 6, 8, 10, 12]]
    names = ['A', 'B', 'C']
    api = Workspace()
    name, = api._add({'质量': pd.DataFrame(dict(zip(names, groups)))})
    result = api.analyze(name, 'multi_variance', [0, 1, 2], parameters={'mc': True, 'bartlett': True},
                         remember=True)
    stats = result['statistics']
    expected = wire_result(multi_pop_var_test(groups, names))
    assert {key: stats[key] for key in expected} == expected
    pvalue, intervals = equal_variances_mc(groups, .05)
    assert stats['Banga–Fox'] == wire_result(dict(p=pvalue, labels=names, intervals=intervals))
    assert stats['Bartlett']['df'] == 2
    assert result['png'].startswith('iVBOR')


def test_chi_square_adapters_keep_raw_and_summarized_results():
    import pandas as pd
    from chi_sq import chi_square
    from utilities import count_2factors
    from workspace_api import wire_result

    api = Workspace()
    raw = pd.DataFrame({'行': ['A', 'A', 'A', 'B', 'B', 'B', 'B'], '列': ['X', 'X', 'Y', 'X', 'Y', 'Y', 'Y']})
    summary = pd.DataFrame({'行标签': ['A', 'B', '缺失'], 'X': [2, 1, None], 'Y': [1, 3, 10]})
    fit = pd.DataFrame({'水平': ['B', 'A'], '频数': [4, 3]})
    api._add({'原始': raw, '汇总': summary, '比例': fit})
    counts, _, _ = count_2factors(raw['行'], raw['列'])
    expected = wire_result(chi_square(counts, print_out=False))
    assert api.analyze('原始', 'chi_square_contingency', [0, 1])['statistics'] == expected
    assert api.analyze('汇总', 'chi_square_contingency_summary', [1, 2],
                       parameters={'row_label_column': 0})['statistics'] == expected
    options = {'probabilities': 'A,2\nB,3'}
    expected = wire_result(chi_square([[3, 4], [2.8e9, 4.2e9]], print_out=False))
    raw_fit = api.analyze('原始', 'chi_square_proportions', [0], parameters=options)
    assert raw_fit['statistics'] == expected
    grouped_fit = api.analyze('比例', 'chi_square_proportions_summary', [0, 1], parameters=options)
    table = next(block for block in grouped_fit['report'] if block.get('title') == '各水平概率')
    assert [row[0] for row in table['rows']] == ['B', 'A']
    assert [row[3] for row in table['rows']] == [.6, .4]
    assert '已按比例重新调整' in str(raw_fit['report'])


@pytest.mark.parametrize('label, method, options', [
    ('单样本 t', 't1', dict(n=16, effect=.5, alternative='less')),
    ('双样本 t', 't2', dict(n=20, target=.8, sigma=2)),
    ('单样本 Z', 'z1', dict(target=.85, effect=.35)),
    ('双样本 Z', 'z2', dict(n=24, effect=.6)),
    ('单样本比例', 'p1', dict(p0=.3, p1=.45, target=.85)),
    ('双样本比例', 'p2', dict(p0=.25, p1=.4, n=60)),
    ('单因子方差分析', 'anova', dict(n=12, effect=.7, groups=3)),
])
def test_basic_power_workspace_preserves_results_and_curve(label, method, options):
    import pandas as pd
    from basic_power import basic_power
    from workspace_api import wire_result

    api = Workspace()
    name, = api._add({'设计': pd.DataFrame()})
    parameters = {key: value for key, value in options.items() if key != 'alternative'}
    if options.get('alternative') == 'less':
        parameters['direction'] = '小于'
    result = api.analyze(name, 'basic_power', [], parameters={'method': label, **parameters}, remember=True)
    assert result['statistics'] == wire_result(basic_power(method, **options))
    assert result['png'].startswith('iVBOR')
    assert any(block.get('title') == '基础功效与样本量' for block in result['report'])


@pytest.mark.parametrize('solve', [{'fixed_replicates': 3}, {'target_power': .8}])
def test_doe_power_uses_the_base_design_without_response_data(solve):
    from itertools import product
    from doe_power import calculate_power
    from workspace_api import wire_result

    api = Workspace()
    factors = [dict(factor_id=key, name=key, low=-1, high=1) for key in 'ABC']
    name = api.create_two_level_design(factors, ['Y'], seed=9, replicates=2)
    assert [factor['id'] for factor in api.design_analysis_options(name, 'power')['factors']] == list('ABC')
    options = dict(main_factor='B', delta=1.4, sigma=1.2)
    if 'fixed_replicates' in solve:
        options['repeats'] = solve['fixed_replicates']
    else:
        options.update(mode='目标功效', target_power=solve['target_power'])
    result = api.analyze(name, 'doe_power', [], parameters=options, remember=True)
    expected = calculate_power(list(product([-1., 1.], repeat=3)), list('ABC'), 'B', 1.4, 1.2, .05, **solve)
    assert result['statistics']['power'] == pytest.approx(expected['power'])
    assert result['statistics']['df'] == wire_result(expected['df'])
    assert result['statistics']['total_runs'] == expected['total_runs']
    assert any(block.get('title') == '试验设计功效与样本量' for block in result['report'])
    unsupported = api.create_two_level_design(factors, ['Y'], seed=9, center_points=1)
    with pytest.raises(ValueError, match='中心点'):
        api.analyze(unsupported, 'doe_power', [])


def test_hoeffding_matrix_limits_effective_work_and_can_cancel(monkeypatch):
    from threading import Event
    import numpy as np
    import pandas as pd
    import nonpara_cor

    workspace = Workspace()
    x = np.arange(5000, dtype=float)
    workspace._add({'Small': pd.DataFrame({'X': x, 'Y': [*x[:10][::-1], *([np.nan] * 4990)]}),
                    'Large': pd.DataFrame({'X': x, 'Y': x[::-1]}),
                    'Wide': pd.DataFrame({f'X{i}': x[:5] for i in range(33)})})
    options = {'hoeffding': True, 'pearson': False}
    actual = workspace.analyze('Small', 'correlation_matrix', [0, 1], parameters=options)
    assert actual['statistics']["Hoeffding's D"]['correlation'][0][1] == pytest.approx(1)

    event = Event()
    original = nonpara_cor.hoeffding
    calls = []

    def stop_after_first(x_values, y_values, **kwargs):
        calls.append(len(x_values))
        event.set()
        return original(x_values, y_values, **kwargs)

    monkeypatch.setattr(nonpara_cor, 'hoeffding', stop_after_first)
    for sheet, columns in [('Large', [0, 1]), ('Wide', list(range(33)))]:
        with pytest.raises(ValueError, match='矩阵工作量过大'):
            workspace.analyze(sheet, 'correlation_matrix', columns, parameters=options, remember=True)
    assert calls == [] and workspace.result_history() == []
    with pytest.raises(InterruptedError, match='相关矩阵分析已取消'):
        workspace.analyze('Small', 'correlation_matrix', [0, 1], parameters=options, remember=True, cancel=event)
    assert calls == [10] and workspace.result_history() == []
    assert workspace.page('Small', 0, 1) == [[0, 9]]


def test_correlation_workflows_use_complete_observations_and_legacy_methods():
    import pandas as pd
    from nonpara_cor import hoeffding, kendall, spearman
    from utilities import pearson_correlation
    from workspace_api import wire_result

    x = [1., 2., 3., 4., 5., 6.]
    y = [3., 7., 4., 1., 5., 2.]
    workspace = Workspace()
    name, = workspace._add({'数据': pd.DataFrame({'X': [*x, 99],
                                                 'Y': [*y, 88],
                                                 'Z': [*reversed(x), None]})})
    settings = dict(spearman=True, kendall=True, hoeffding=True)
    matrix = workspace.analyze(name, 'correlation_matrix', [0, 1, 2], parameters=settings, remember=True)
    assert matrix['png'].startswith('iVBOR')
    assert matrix['statistics']['pearson'][1][0] == wire_result(pearson_correlation(x, y, print_out=False))
    for label, compute in [("Spearman's rho", spearman), ("Kendall's tau", kendall), ("Hoeffding's D", hoeffding)]:
        expected = compute(x, y)
        assert matrix['statistics'][label]['correlation'][1][0] == pytest.approx(expected['cor'])
        assert any(block.get('title') == f'{label} p 值矩阵' for block in matrix['report'])
    pair = workspace.analyze(name, 'correlation', [0, 1], parameters=settings, remember=True)
    assert pair['png'].startswith('iVBOR')
    assert pair['statistics']['Pearson'] == wire_result(pearson_correlation([*x, 99], [*y, 88], print_out=False))


@pytest.mark.parametrize('summarized', [(1,), (2,), (1, 2)])
def test_two_sample_t_can_mix_summary_and_raw_groups(summarized):
    import pandas as pd
    from t_test import t_test_2samples
    from workspace_api import wire_result

    samples = [[1, 2, 5, 6], [8, 9, 10, 12]]
    api = Workspace()
    name, = api._add({'数据': pd.DataFrame({'甲': samples[0], '乙': samples[1]})})
    summary = {group: {f'n{group}': 9 + group, f'u{group}': 5 + group, f's{group}': 2}
               for group in summarized}
    parameters = {'d0': 2, 'pooled': True, **{key: value for info in summary.values() for key, value in info.items()}}
    indices = [group - 1 for group in (1, 2) if group not in summarized]
    expected = t_test_2samples(**parameters, **{f'l{index + 1}': samples[index] for index in indices})
    result = api.analyze(name, 'two_sample_t', indices, parameters=parameters, remember=True)
    assert result['statistics'] == wire_result(expected)
    assert any(block.get('title') == '样本统计' for block in result['report'])


def test_anova_wide_and_stacked_share_estimates_and_interval_charts():
    import pandas as pd
    from one_way_ANOVA import JMP_ANOVA_t_test, one_way_anova
    from workspace_api import wire_result

    labels = ['B', 'A', 'C']
    groups = [[1., 2., 3.], [4., 5., 8., 9.], [7., 10., 11.]]
    api = Workspace()
    wide = pd.DataFrame({label: pd.Series(group) for label, group in zip(labels, groups)})
    stacked = pd.DataFrame([(label, value) for label, group in zip(labels, groups) for value in group],
                           columns=['组别', '测量值'])
    api._add({'分列': wide, '堆叠': stacked})
    expected = wire_result(one_way_anova(groups, labels, alpha=.1))
    options = dict(alpha=.1, comp_mean=True, y_ref='4,6', y_ref_label=True)
    for name, method, columns in [('分列', 'one_way_anova_columns', [0, 1, 2]),
                                  ('堆叠', 'one_way_anova', [1, 0])]:
        result = api.analyze(name, method, columns, parameters=options, remember=True)
        assert result['statistics'] == expected
        assert result['png'].startswith('iVBOR')
        assert any(block.get('title') == '均值逐对比较' for block in result['report'])
    comparison = api.analyze('分列', 'anova_mean_comparison', [0, 1, 2], parameters={'alpha': .1})
    assert comparison['statistics'] == wire_result(JMP_ANOVA_t_test(groups, labels, alpha=.1))


def test_theoretical_probability_charts_keep_original_calculation_and_overlay():
    import pandas as pd
    from cont_plot import cont_dist
    from workspace_api import wire_result

    api = Workspace()
    name, = api._add({'空表': pd.DataFrame()})
    single = api.analyze(name, 'distribution_probability_chart', [], remember=True, parameters={
        'distribution_1': 'Normal', 'mean_1': 2, 'std_1': 3, 'x': 5, 'probability': .4})
    assert single['statistics']['distributions'][0]['statistics'] == wire_result(
        cont_dist(dist='Normal', x=5, print_out=False, **{'Mean': 2, 'Standard deviation': 3}))
    assert single['png'].startswith('iVBOR')
    comparison = api.analyze(name, 'distribution_probability_comparison', [], remember=True, parameters={
        'distribution_1': 'Binomial', 'trials_1': 5, 'event_probability_1': .5,
        'distribution_2': 'Poisson', 'mean_2': 3})
    assert [entry['distribution'] for entry in comparison['statistics']['distributions']] == ['Binomial', 'Poisson']
    assert [entry['statistics']['mean'] for entry in comparison['statistics']['distributions']] == [2.5, 3.]
    assert comparison['png'].startswith('iVBOR')


def test_find_duplicate_rows_keeps_selected_occurrence_and_persists(tmp_path):
    import pandas as pd

    api = Workspace()
    name, = api._add({'原表': pd.DataFrame({'类别': ['甲', '乙', '甲', '乙', '丙'],
                                         '测量': [1, 2, 3, 4, 5]})})
    result = api.find_duplicate_rows(name, [0], keep='last', remove=True)
    assert result == {'name': '原表 重复项', 'count': 2, 'removed': True}
    assert api.page(name) == [['甲', 3], ['乙', 4], ['丙', 5]]
    assert api.page(result['name']) == [['甲', 1], ['乙', 2]]
    assert api.find_duplicate_rows(name) == {'name': None, 'count': 0, 'removed': False}
    assert api.edit_history(name)
    assert api.page(name) == [['甲', 1], ['乙', 2], ['甲', 3], ['乙', 4], ['丙', 5]]
    assert api.edit_history(name, redo=True)
    path = tmp_path / 'duplicates.dexpl'
    api.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened.page(name) == api.page(name)
    assert reopened.page(result['name']) == api.page(result['name'])
    reopened.filter_dataset(name, 0, '甲')
    with pytest.raises(ValueError, match='清除筛选'):
        reopened.find_duplicate_rows(name, [0], remove=True)


def test_numeric_and_category_conversions_undo_and_save(tmp_path):
    import pandas as pd

    api = Workspace()
    name, = api._add({'转换': pd.DataFrame({
        '金额': ['$1,234.5', '(£2.9)', None, '约€8.9'],
        '类别': ['乙', '甲', '乙', None],
        '分数': [1, 5, 8, 9],
    })})
    api.convert_worksheet_columns(name, 'numeric', [0], mode='int')
    assert [row[0] for row in api.page(name)] == [1234, -2, None, 8]
    assert api.edit_history(name)
    assert api.page(name)[0][0] == '$1,234.5'
    assert api.edit_history(name, redo=True)
    api.convert_worksheet_columns(name, 'categorical', [1], mode='codes', output_name='编码')
    assert [row[2] for row in api.page(name)] == [0, 1, 0, -1]
    api.convert_worksheet_columns(name, 'categorical', [1], mode='dummies', prefix='类别')
    api.convert_worksheet_columns(name, 'categorical', [3], mode='bins', bins='0,5,10', labels='低,高')
    api.convert_worksheet_columns(name, 'categorical', [1], mode='category')
    schema = api.schema(name)
    assert [column['name'] for column in schema] == ['金额', '类别', '编码', '分数', '分数_binned', '类别_乙', '类别_甲']
    assert [row[4] for row in api.page(name)] == ['低', '低', '高', '高']
    assert schema[1]['dtype'] == 'category'
    output = tmp_path / 'converted.dexpl'
    api.save_project(output)
    reopened = Workspace()
    reopened.open_project(output)
    assert reopened.page(name) == api.page(name)
    assert reopened.schema(name) == schema


def test_string_and_datetime_conversions_preserve_rows_and_round_trip(tmp_path):
    import pandas as pd

    api = Workspace()
    name, = api._add({'转换': pd.DataFrame({
        '文本': ['A|X', 'B|Y', None], '后缀': ['甲', '乙', '丙'],
        '日期文本': ['31/12/2025', '02/01/2026', 'bad'],
        'year': [2025, 2026, 2026], 'month': [12, 1, 5], 'day': [31, 2, 4],
    })})
    api.convert_worksheet_columns(name, 'string', [0], mode='split', separator='|')
    assert [row[-2:] for row in api.page(name)] == [['A', 'X'], ['B', 'Y'], [None, None]]
    api.convert_worksheet_columns(name, 'string', [0, 1], mode='concat', separator='：', inplace=False)
    assert [row[1] for row in api.page(name)] == ['A|X：甲', 'B|Y：乙', None]
    with pytest.raises(ValueError):
        api.convert_worksheet_columns(name, 'datetime', [3], mode='parse', date_format='%d/%m/%Y')
    api.convert_worksheet_columns(name, 'datetime', [3], mode='parse',
                                  date_format='%d/%m/%Y', force=True, output_name='日期')
    api.convert_worksheet_columns(name, 'datetime', [4], mode='extract', component='weekofyear')
    assert [row[4:6] for row in api.page(name)] == [
        ['2025-12-31 00:00:00', 1], ['2026-01-02 00:00:00', 1], [None, None]]
    api.convert_worksheet_columns(name, 'datetime', [6, 7, 8], mode='parts', output_name='组装日期')
    assert api.page(name)[2][9] == '2026-05-04 00:00:00'
    assert api.edit_history(name) and api.edit_history(name, redo=True)
    path = tmp_path / 'date.dexpl'
    api.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened.page(name) == api.page(name)


def test_clean_dataset_preview_apply_and_undo_keep_text_and_missing_values(tmp_path):
    import pandas as pd

    api = Workspace()
    name, = api._add({'原表': pd.DataFrame({
        '测量': [1.25, None, 3.75, 3.75],
        '状态': ['ok', 'bad', 'ok', 'ok'],
        '空列': [None] * 4,
    })})
    original = api.page(name)
    assert any('空列' in message and '4' in message for message in api.worksheet_quality(name))
    parameters = dict(method='interpolate', drop_columns=True, drop_duplicate_rows=True, decimals=1)
    assert api.clean_dataset(name, preview=True, **parameters) == {'rows': 3, 'columns': 2}
    assert api.page(name) == original
    assert api.edit_history(name) is False
    assert api.clean_dataset(name, **parameters) == {'rows': 3, 'columns': 2}
    assert api.page(name) == [[1.2, 'ok'], [2.5, 'bad'], [3.8, 'ok']]
    assert api.edit_history(name) and api.page(name) == original
    assert api.edit_history(name, redo=True)
    project = tmp_path / 'cleaned.dexpl'
    api.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    assert reopened.page(name) == api.page(name)


@pytest.mark.parametrize("kind", ["custom_factorial", "custom_screening"])
def test_define_custom_design_preview_and_project_round_trip(tmp_path, kind):
    source = tmp_path / "source.csv"
    source.write_text(
        "ID,Standard,Order,Point,Repeat,A,B,Y\n"
        "R1,1,1,factorial,1,low,low,10\n"
        "R2,2,2,factorial,1,high,low,14\n"
        "R3,3,3,factorial,1,low,high,12\n"
        "R4,4,4,factorial,1,high,high,20\n",
        encoding="utf-8",
    )
    expected = [10, 14, 12, 20]
    if kind == "custom_screening":
        content = source.read_text(encoding="utf-8").replace("low", "-1").replace("high", "1")
        source.write_text(content + "R5,5,5,center,1,0,0,14\n", encoding="utf-8")
        expected.append(14)
    workspace = Workspace()
    name, = workspace.import_file(source)
    factors = [
        dict(factor_id=key, name=key, column=key, low=None, high=None,
             factor_type="categorical", levels=["low", "high"], level_type="text")
        for key in ("A", "B")
    ]
    if kind == "custom_screening":
        factors = [dict(factor_id=key, name=key, column=key, low=-1, high=1) for key in ("A", "B")]
    columns = dict(run_id="ID", standard_order="Standard", run_order="Order",
                   point_type="Point", replicate="Repeat")
    preview = workspace.define_custom_design(name, kind, factors, "Y", columns, preview=True)
    assert preview["n"] == len(expected)
    if kind == "custom_factorial":
        assert (preview["rank"], preview["p"]) == (3, 3)
    else:
        assert preview["has_zeros"] is True
    assert len(workspace.list_datasets()) == 1
    target = workspace.define_custom_design(name, kind, factors, "Y", columns)
    project = tmp_path / "custom.dexpl"
    workspace.save_project(project)
    reopened = Workspace()
    reopened.open_project(project)
    record = reopened._unfiltered_record(target)
    assert record["meta"]["doe"]["design"]["design_type"] == kind
    assert record["table"]["Y"].tolist() == expected
    response = next(i for i, column in enumerate(reopened.schema(target)) if column["name"] == "Y")
    method = f"doe_{kind}"
    parameters = {"order": 1} if kind == "custom_factorial" else {}
    report = reopened.analyze(target, method, [response], parameters=parameters)
    assert report["statistics"]["coefficients"] == pytest.approx([14, 3, 2])
    assert any(block.get("title") == "拟合与残差" for block in report["report"])

    chart = tmp_path / "custom.png"
    reopened.export_analysis_chart(target, method, [response], chart, parameters=parameters)
    assert chart.read_bytes().startswith(b"\x89PNG")
    evaluation = reopened.analyze(target, "doe_evaluate_design", [])
    assert evaluation["statistics"]["runs"] == len(expected)
    if kind == "custom_factorial":
        assert evaluation["statistics"]["metrics"]["rank"] == 3
        assert evaluation["statistics"]["metrics"]["det_xtx"] == pytest.approx(4)
        planned = reopened.select_optimal_design(target, 4, preview=True)
        assert planned["summary"]["estimable"]
        assert len(planned["sample"]) == 4
        assert len(reopened.list_datasets()) == 2
        optimal = reopened.select_optimal_design(target, 4)
        assert optimal == f"{target} 最优"
        assert reopened.analyze(optimal, "doe_evaluate_design", [])["statistics"]["metrics"]["rank"] == 3
    else:
        assert evaluation["statistics"]["metrics"] is None


def _variability_project(tmp_path, mode):
    import numpy as np
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from worksheet_io import write_project_file

    factors = tuple(FactorSpec(key, key, -1, 1) for key in 'AB')
    response_names = ('Y1', 'Y2', 'Y3') if mode == '同次运行多响应' else ('Y',)
    spec = DesignSpec('variability', factors, response_names, seed=17,
                      design_type='two_level_full')
    frame, metadata = create_factorial(
        spec, replicates=1 if mode == '同次运行多响应' else 3)
    grouped = {}
    for index, row in frame.iterrows():
        coded = (int(row['设定_A']), int(row['设定_B']))
        offset = grouped.setdefault(coded, 0)
        grouped[coded] += 1
        standard_deviation = float(np.exp(
            .4 + .2 * coded[0] + .3 * coded[1] + .25 * coded[0] * coded[1]))
        values = [0., -standard_deviation, standard_deviation]
        if mode == '同次运行多响应':
            for column, value in zip(('响应_Y1', '响应_Y2', '响应_Y3'), values):
                frame.loc[index, column] = value
        else:
            frame.loc[index, '响应_Y'] = values[offset]
    project = tmp_path / 'variability.dexpl'
    write_project_file(project, {'meta': {}, 'Design': {'table': frame, 'meta': {'doe': metadata}}})
    workspace = Workspace()
    workspace.open_project(project)
    response_columns = [frame.columns.get_loc(column)
                        for column in metadata['column_map']['responses'].values()]
    return workspace, frame, metadata, response_columns


@pytest.mark.parametrize('mode', ['同次运行多响应', '独立运行单响应'])
def test_workspace_doe_variability_reuses_core_fit_and_plot(tmp_path, mode):
    from doe_variability import analyze_variability

    workspace, frame, metadata, columns = _variability_project(tmp_path, mode)
    assert workspace.design_analysis_options('Design', 'variability')['responses'] == list(
        metadata['column_map']['responses'].values())
    expected = analyze_variability(
        frame, metadata, tuple(metadata['column_map']['responses']),
        mode='within_run' if mode == '同次运行多响应' else 'independent_runs')
    report = workspace.analyze('Design', 'doe_variability', columns, remember=True,
                               parameters={'mode': mode})
    assert report['statistics']['inference_status'] == 'available'
    assert report['statistics']['fit']['coefficients'] == pytest.approx(
        expected['fit']['coefficients'])
    assert report['statistics']['main_effects']
    assert [block['title'] for block in report['report'] if block['kind'] == 'table'] == [
        '摘要', '拟合', '主效应检验']
    assert report['png'].startswith('iVBORw0KGgo')


def test_stem_signed_decimal_duplicates_and_range():
    from stat_plot_data import stem_leaf
    text = stem_leaf([-12.3, -1.2, -.2, 0., .2, 1.2, 1.2, 12.3], '-1')
    assert 'N = 8' in text and '叶单位 = 0.1' in text
    for row in ['-12 | 3', '-1 | 2', '-0 | 2', '0 | 0 2', '1 | 2 2', '12 | 3']:
        assert row in text
    assert '0 | 9' in stem_leaf([.999], '-1')
    with pytest.raises(ValueError, match='范围过大'):
        stem_leaf([0., 1e20], '0')
    with pytest.raises(ValueError):
        stem_leaf([1.], '1.5')


@pytest.mark.parametrize('value,exponent,expected', [
    (9007199254740993, '0', '900719925474099 | 3'),
    ('0.99999999999999999', '-2', '9 | 9'),
])
def test_web_stem_preserves_decimal_leaf(value, exponent, expected):
    import pandas as pd
    api = Workspace()
    name, = api._add({'Stem': pd.DataFrame({'x': [value]})})
    result = api.analyze(name, 'plot_stem', [0], parameters={'exponent': exponent})
    assert expected in result['statistics']['report']
