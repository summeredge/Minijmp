import pandas as pd
import pytest

from start_web import Desktop


def test_confounded_factorial_defaults_to_type_iii():
    from doe_analysis import analyze_factorial
    from workspace_api import wire_result

    desktop = Desktop(None)
    workspace = desktop._workspace
    factors = [dict(factor_id=key, name=key, low=-1, high=1) for key in 'ABC']
    name = desktop.create_two_level_design(factors, ['Y'], 17, 1, 0, [], False, 'AB')['name']
    assert desktop.design_analysis_options(name, 'two_level')['ss_types'] == ['III']
    record = workspace._project[name]
    frame = record['table']
    a, b, c = (frame[f'设定_{key}'] for key in 'ABC')
    frame['响应_Y'] = 20 + 2*a - 3*b + .5*c + 4*a*b - 2*a*c + 3*b*c + 5*a*b*c
    result = workspace.analyze(name, 'doe_two_level', [frame.columns.get_loc('响应_Y')])
    expected = analyze_factorial(frame, record['meta']['doe'], 'Y', 2, ss_type='III')
    assert result['statistics']['anova'] == wire_result(expected['anova'])
    block = next(item for item in result['report'] if item.get('title') == '方差分析（Type III）')
    assert block['headers'][-1] == '可估计性'


@pytest.mark.parametrize('family', ['general_factorial', 'plackett_burman', 'definitive_screening'])
def test_factorial_previews_match_created_runs(family):
    desktop = Desktop(None)
    categorical = dict(factor_id='F3', name='工艺', level_type='text', levels=['甲', '乙'])
    continuous = [dict(factor_id=f'F{i}', name=f'因子{i}', low=-1, high=1) for i in (1, 2)]
    if family == 'general_factorial':
        factors = [dict(categorical, factor_id='F1', name='班组'), categorical]
        options = [1, 2, True]
    elif family == 'plackett_burman':
        factors = [*continuous, categorical]
        options = [12, 1, 2, 1, True]
    else:
        factors = [*continuous, categorical]
        options = [1, 2, 2, 2]
    preview = getattr(desktop, f'preview_{family}_design')(factors, ['Y'], *options)
    assert desktop.datasets() == []
    name = getattr(desktop, f'create_{family}_design')(factors, ['Y'], *options)['name']
    assert preview['rows'] == len(desktop._workspace._frame(name))
    assert preview['sample'] == desktop.page(name, 0, 100, 0, len(preview['columns']))
    if family != 'general_factorial':
        assert sum(preview['points'].values()) == preview['rows']


@pytest.mark.parametrize('generators, blocked, confounded, repeats, expected', [
    ([], True, '', 2, 'block'),
    (['D=ABC'], True, '', 2, 'block'),
    ([], False, 'CBA', 1, 'confounded_block'),
])
def test_two_level_creation_preserves_legacy_blocks(generators, blocked, confounded, repeats, expected):
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from doe_fractional import create_fractional

    desktop = Desktop(None)
    factors = [dict(factor_id=key, name=key, low=-1, high=1) for key in ('ABCD' if generators else 'ABC')]
    preview = desktop.preview_two_level_design(factors, ['Y'], 1, repeats, 0, generators, blocked, confounded)
    assert desktop.datasets() == []
    result = desktop.create_two_level_design(factors, ['Y'], 1, repeats, 0, generators, blocked, confounded)
    design_type = 'two_level_fractional' if generators else 'two_level_full'
    spec = DesignSpec('DOE', tuple(FactorSpec(**factor) for factor in factors), ('Y',), seed=1,
                      design_type=design_type, generators=tuple(generators),
                      block_count=2, randomization_unit=expected,
                      construction_version='v2' if confounded else 'v1',
                      confounded_block_generators=(tuple('ABC'),) if confounded else ())
    create = create_fractional if generators else create_factorial
    frame, metadata = create(spec, repeats, 0)
    pd.testing.assert_frame_equal(desktop._workspace._frame(result['name']), frame)
    assert desktop._workspace._project[result['name']]['meta']['doe'] == metadata
    assert preview['rows'] == len(frame) and preview['blocks'] == 2
    assert preview['columns'] == list(frame.columns)
    assert preview['sample'] == desktop.page(result['name'], 0, 12, 0, len(frame.columns))
    if generators:
        assert preview['resolution'] == 4 and preview['relations'] == ['I=ABCD']
    if confounded:
        assert preview['confounded_effects'] == ['ABC']


def test_cause_import_can_be_edited_before_analysis():
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({
        'category': ['设备', '删除', '设备'],
        'cause': ['轴承, 型号 A', '无关', '轴承, 型号 A'],
        'detail': ['磨损', None, '磨损'],
    })})
    imported = desktop.cause_columns_csv('A', [0, 1, 2])
    assert imported.count('轴承') == 1
    edited = imported.splitlines()[0].replace('磨损', '安装偏差')
    result = workspace.analyze('A', 'cause_effect', [], parameters={
        'problem': '振动', 'causes': '设备\n设备,"轴承, 型号 A"\n' + edited + '\n人员,操作,交接',
    }, remember=True)
    table = next(block for block in result['report'] if block.get('title') == '原因结构')
    assert table['rows'] == [['设备', '轴承, 型号 A', '安装偏差'], ['人员', '操作', '交接']]
    assert result['png'].startswith('iVBORw0KGgo')


def test_proportion_fit_levels_match_report_with_duplicate_and_quoted_levels():
    import csv
    from io import StringIO

    desktop = Desktop(None)
    workspace = desktop._workspace
    label = '甲, "一"'
    workspace._add({'A': pd.DataFrame({'level': [label, label, '乙', '丢弃'],
                                      'count': [7, 2, 5, None]})})
    levels = desktop.proportion_fit_levels('A', [0, 1], True)
    assert [(item['label'], item['count']) for item in levels] == [(label, 7), (label, 2), ('乙', 5)]
    text = StringIO()
    csv.writer(text).writerows((item['label'], probability)
                              for item, probability in zip(levels, [.5, .15, .35]))
    result = workspace.analyze('A', 'chi_square_proportions_summary', [0, 1],
                               parameters={'probabilities': text.getvalue()})
    report = next(block for block in result['report'] if block.get('title') == '各水平概率')
    assert [(row[0], row[1], row[3]) for row in report['rows']] == [
        (label, 7, .5), (label, 2, .15), ('乙', 5, .35)]


def test_fixed_effects_resolves_positional_roles_for_literal_column_labels():
    from advanced_regression import fit_regression
    from workspace_api import wire_result

    factor = '因子, "一"'
    frame = pd.DataFrame({'Y': [2, 4, 6, 9, 5, 9, 13, 18], factor: ['甲'] * 4 + ['乙'] * 4,
                          'X': [1, 2, 3, 4, 1, 2, 3, 4]})
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': frame})
    actual = workspace.analyze('A', 'regression_fixed_effects', [0, 1, 2], parameters={
        'fixed_roles': '{"factors":[0],"interactions":[[0,1]]}', 'chart': '无',
    })
    expected = fit_regression(frame, 'Y', [factor, 'X'], categorical=[factor],
                              terms=[(factor,), ('X',), (factor, 'X')])
    assert actual['statistics']['tables'] == wire_result(expected.tables)


def test_legacy_cpk_menu_methods_use_legacy_estimators():
    from cpk import cpk

    desktop = Desktop(None)
    values = [1, 2, 4, 6, 7, 8]
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({'x': values})})
    for method, data, within in [
        ('cpk', values, False),
        ('cpk_subgroup', [[1, 2], [4, 6], [7, 8]], True),
    ]:
        result = workspace.analyze('A', method, [0], parameters={'usl': 12}, remember=True)
        expected = cpk(data, target=6, usl=12, lsl=0, within=within)
        assert result['statistics']['Overall Sigma'] == pytest.approx(expected['Overall Sigma'])
        if within:
            assert result['statistics']['Within Sigma'] == pytest.approx(expected['Within Sigma'])
        assert result['png']


def test_web_fill_down_uses_leftmost_value_and_one_undo():
    desktop = Desktop(None)
    frame = pd.DataFrame({'x': [1, 2, 3], 'y': ['a', 'b', 'c']})
    desktop._workspace._add({'A': frame})
    desktop.fill_down('A', 0, 0, 3, 2)
    assert desktop._workspace._frame('A').values.tolist() == [[1, 'a'], [1, '1'], [1, '1']]
    assert desktop._workspace.edit_history('A')
    pd.testing.assert_frame_equal(desktop._workspace._frame('A'), frame)


def test_doe_menu_uses_design_family():
    from doe_bbd import create_bbd
    from doe_core import DesignSpec, FactorSpec

    desktop = Desktop(None)
    factors = tuple(FactorSpec(key, key, -1, 1) for key in 'ABC')
    frame, metadata = create_bbd(DesignSpec('rsm', factors, ('Y',), seed=1, design_type='box_behnken'))
    name = desktop._workspace._add_design(frame, metadata)
    assert desktop.design_analysis_method(name, 'continuous') == 'doe_continuous_rsm'
    assert desktop.design_analysis_method(name, 'rsm') == 'doe_binary'
    with pytest.raises(ValueError, match='对应'):
        desktop.design_analysis_method(name, 'factorial')


def test_plot_builder_preview_is_transient_until_confirmed():
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1, 2, 3], 'y': [2, 4, 6]})})
    png = desktop.preview_plot_builder('A', [1, 2], 'scatter', 0, [1], None, {})
    assert not desktop._dirty
    assert desktop._workspace.result_history() == []
    assert desktop.save_plot_builder('A', [0, 1], {'kind': 'scatter'}, png) == 0
    assert desktop._dirty
    assert desktop._workspace.result_history()[0]['has_graph']
    # A previously rendered PNG with no original scope must not be labelled as all rows.
    assert not desktop._workspace.result_snapshot(0)['report']


def test_builder_input_scope_survives_filter_changes_redraw_and_reopen(tmp_path):
    desktop = Desktop(None)
    ws = desktop._workspace
    ws._add({'A': pd.DataFrame({'x': [0, 1, 2, 3, 4], 'y': [9., 2., None, 6., 7.]})})
    whole = desktop.preview_plot_builder('A', None, 'area', 0, [1], None, {})
    index = desktop.save_plot_builder('A', [0, 1], {'kind': 'area', 'rows': ''}, whole)
    assert '工作表全部可见行（可见第 1–5 行，输入 5 行）' in ws.result_snapshot(index)['report'][0]['text']

    ws.filter_dataset('A', 0, '0', operator='>')
    selected = [1, 3]  # DataFrame indices 2,3,4; three rows, two usable Y values.
    preview = desktop.preview_plot_builder('A', selected, 'hist', None, [1], None, {})
    result = desktop.save_plot_builder('A', [1], {'kind': 'hist', 'rows': '1,3'}, preview,
                                       dict(x=None, ys=[1], group=None, rows=selected))
    saved = ws.result_snapshot(result)
    scope = saved['report'][0]
    assert '筛选视图选区（可见第 2–4 行，输入 3 行）' in scope['text']
    assert '有效 n=2' in str(saved['report'])

    static = desktop.preview_plot_builder('A', selected, 'area', 0, [1], None, {})
    snapshot = desktop.save_plot_builder('A', [0, 1], {'kind': 'area', 'rows': '1,3'}, static)
    assert ws.result_snapshot(snapshot)['report'][0] == scope
    ws.filter_dataset('A', 0, '')
    edited = ws.update_chart_style(result, {'distribution_options': {'bins': 3}})
    assert edited['report'][0] == scope
    path = tmp_path / 'range.dexpl'
    ws.save_project(path)
    ws.open_project(path)
    assert ws.result_snapshot(result)['report'][0] == ws.result_snapshot(snapshot)['report'][0] == scope


@pytest.mark.parametrize(('kind', 'x', 'ys', 'group'), [
    ('line', None, [2], None), ('bar', None, [2], None), ('barh', None, [2], None),
    ('pie', None, [2], None), ('hist', None, [2], None), ('box', None, [2], None),
    ('violin', None, [2], None), ('dot', None, [2], None), ('heatmap', None, [2], None),
    ('area', None, [2], None), ('kde', None, [2], None),
    ('scatter_matrix', None, [2, 3], None), ('radviz', None, [2, 3], 4),
    ('scatter', 0, [2], None), ('hexbin', 0, [2], None),
    ('contour', 0, [1, 2], None), ('imshow', 0, [1, 2], None),
    ('surface', 0, [1, 2], None), ('wireframe', 0, [1, 2], None),
    ('3d_scatter', 0, [1, 2], None), ('3d_bar', 0, [1, 2], None),
])
def test_plot_builder_renders_supported_kind(kind, x, ys, group):
    desktop = Desktop(None)
    frame = pd.DataFrame({
        'x': [0, 1, 0, 1, 2, 0], 'y': [0, 0, 1, 1, 1, 2], 'z': [1, 2, 3, 4, 8, 6],
        'q': [3, 1, 4, 1, 5, 9], 'group': ['a', 'b', 'a', 'b', 'a', 'b'],
    })
    desktop._workspace._add({'A': frame})
    assert desktop.preview_plot_builder('A', None, kind, x, ys, group, {}).startswith('iVBORw0KGgo')


def test_plot_builder_applies_axis_and_style_options():
    from web_plot_builder import plot_builder

    frame = pd.DataFrame({'x': [1, 2, 3], 'y': [2, 4, 8]})
    figure = plot_builder(frame, 'line', 0, [1], None, xmin=0, xmax=6, xstep=2,
                          ymin=1, ymax=10, logy=True, linewidth=3, marker='s')
    ax = figure.axes[0]
    assert ax.get_xlim() == (0, 6)
    assert ax.get_ylim() == (1, 10)
    assert ax.get_xticks()[1:5].tolist() == [0, 2, 4, 6]
    assert ax.get_yscale() == 'log'
    assert ax.lines[0].get_linewidth() == 3
    assert ax.lines[0].get_marker() == 's'


def test_plot_builder_applies_extended_legacy_style_options():
    from web_plot_builder import plot_builder

    frame = pd.DataFrame({'x': [1, 2, 3], 'y': [2, 4, 8]})
    figure = plot_builder(frame, 'line', 0, [1], None, linestyle='--', colormap='plasma',
                          fontsize=14, rotate=30, showxlabels=False, showylabels=False)
    ax = figure.axes[0]
    assert ax.lines[0].get_linestyle() == '--'
    tick = ax.xaxis.get_major_ticks()[0].label1
    assert tick.get_fontsize() == 14
    assert tick.get_rotation() == 30
    assert not tick.get_visible()
    assert not ax.yaxis.get_major_ticks()[0].label1.get_visible()

    points = plot_builder(frame, 'scatter', 0, [1], None, markersize=8).axes[0].collections[0]
    assert points.get_sizes().tolist() == [64]


def test_plot_builder_groups_panels_and_means():
    from web_plot_builder import plot_builder

    frame = pd.DataFrame({'g': ['a', 'a', 'a', 'b'], 'h': ['u', 'u', 'v', 'u'],
                          'x': [1, 2, 3, 4], 'y': [2, 4, 8, 16]})
    figure = plot_builder(frame, 'line', 2, [3], 0, group2=1, panels='group',
                          panel_columns=2, sharex=True, sharey=True, ymax=20)
    assert [axis.get_title() for axis in figure.axes] == ['a · u', 'a · v', 'b · u']
    assert figure.axes[2].get_subplotspec().rowspan.start == 1
    assert figure.axes[0].get_shared_x_axes().joined(*figure.axes[:2])
    assert figure.axes[0].get_shared_y_axes().joined(*figure.axes[:2])
    assert all(axis.get_ylim()[1] == 20 for axis in figure.axes)
    assert figure.axes[0].lines[0].get_ydata().tolist() == [2, 4]
    means = plot_builder(frame, 'bar', None, [3], 0, group_mean=True)
    assert [bar.get_height() for bar in means.axes[0].patches] == [14 / 3, 16]

    separate = plot_builder(frame, 'hist', None, [2, 3], 0, panels='series')
    assert [axis.get_title() for axis in separate.axes] == ['x', 'y']


@pytest.mark.parametrize('ys', [[0, 1], [0, 1, 2]])
def test_plot_builder_venn_preserves_categorical_memberships(ys):
    from web_plot_builder import plot_builder

    frame = pd.DataFrame({'A': ['same', 'left', 'same'], 'B': ['same', 'right', None],
                          'C': ['same', 'third', None]})
    ax = plot_builder(frame, 'venn', None, ys, None).axes[0]
    labels = [text.get_text() for text in ax.texts]
    assert labels.count('1') == len(ys) + 1
    assert all(frame.columns[index] in labels for index in ys)


def test_worksheet_formats_follow_data_and_round_trip(tmp_path):
    desktop = Desktop(None)
    workspace = desktop._workspace
    frame = pd.DataFrame({'x': [3, 1, 2], 'y': ['a', 'b', 'c']}, index=[8, 8, 9])
    workspace._add({'A': frame})
    desktop.format_cells('A', 0, 0, 1, 2, 'color', '#dcf1fc')
    desktop.format_cells('A', 1, 1, 2, 1, 'values', 'jet')
    original = desktop.grid_page('A', 0, 3, 0, 2)['colors']
    assert original[0] == ['#dcf1fc', '#dcf1fc']
    assert original[1][1] != original[2][1]

    workspace.sort_dataset('A', 0)
    assert desktop.grid_page('A', 0, 3, 0, 2)['colors'] == [original[i] for i in (1, 2, 0)]
    workspace.filter_dataset('A', 0, '3')
    assert desktop.grid_page('A', 0, 3, 0, 2)['colors'] == [original[0]]
    workspace.filter_dataset('A', 0, '')
    workspace.insert_rows('A', 2, duplicate=True)
    assert desktop.grid_page('A', 2, 2, 0, 2)['colors'] == [original[0], original[0]]
    workspace.delete_rows('A', 3)
    workspace.delete_cells_up('A', 0, 0, 3, 1, whole_columns=True)
    expected = [[original[i][1]] for i in (1, 2, 0)]
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'] == expected

    path = tmp_path / 'colors.dexpl'
    workspace.save_project(path)
    reopened = type(workspace)()
    reopened.open_project(path)
    assert reopened.grid_page('A', 0, 3, 0, 1)['colors'] == expected
    assert workspace.format_cells('A', 0, 0, 3, 1, 'clear')
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'] == []
    assert workspace.edit_history('A')
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'] == expected
    assert workspace.edit_history('A', redo=True)
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'] == []


def test_selected_sort_and_delete_up_move_only_selected_cell_colors():
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({'x': [3, 2, 1], 'y': [6, 4, 5]})})
    desktop.format_cells('A', 0, 0, 1, 2, 'color', '#123456')
    workspace.sort_dataset_by('A', [0], [True], selected=[0])
    assert desktop.grid_page('A', 0, 3, 0, 2)['colors'] == [['', '#123456'], ['', ''], ['#123456', '']]
    workspace.delete_cells_up('A', 1, 0, 1, 1)
    assert desktop.grid_page('A', 0, 3, 0, 2)['colors'] == [['', '#123456'], ['#123456', ''], ['', '']]


def test_column_alignment_and_rename_survive_project_round_trip(tmp_path):
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({'x': [3, 1], 'y': [2, 4]})})
    desktop.format_cells('A', 0, 0, 2, 1, 'align', 'center')
    workspace.set_column_widths('A', {'x': 200})
    desktop.rename_column('A', 0, '新列名')
    assert desktop.grid_page('A', 0, 2, 0, 2)['alignments'] == ['center', '']
    path = tmp_path / 'alignment.dexpl'
    workspace.save_project(path)
    reopened = type(workspace)()
    reopened.open_project(path)
    assert reopened.grid_page('A', 0, 2, 0, 2)['alignments'] == ['center', '']
    assert reopened.display_settings('A')['column_widths'] == {'新列名': 200}
    workspace.worksheet_index('A', 'toggle')
    assert desktop.grid_page('A', 0, 2, 0, 2)['index_labels'] == ['0', '1']
    assert desktop.format_cells('A', 0, 0, 1, 1, 'clear')['column_widths'] == {}
    assert desktop.grid_page('A', 0, 2, 0, 2)['index_labels'] is None
    assert desktop.grid_page('A', 0, 2, 0, 2)['alignments'] == []
    assert workspace.edit_history('A')
    assert workspace.display_settings('A')['column_widths'] == {'新列名': 200}
    assert desktop.grid_page('A', 0, 2, 0, 2)['index_labels'] == ['0', '1']
    assert workspace.edit_history('A', redo=True)
    workspace.save_project(path)
    reopened.open_project(path)
    assert reopened.display_settings('A')['column_widths'] == {}
    assert reopened.grid_page('A', 0, 2, 0, 2)['index_labels'] is None
    workspace.delete_cells_up('A', 0, 0, 2, 1, whole_columns=True)
    assert desktop.grid_page('A', 0, 2, 0, 1)['alignments'] == []


def test_context_row_duplication_and_exact_single_cell_paste(monkeypatch):
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({'x': [3, 1, 2]})})
    desktop.format_cells('A', 0, 0, 1, 1, 'color', '#123456')
    desktop.duplicate_selected_rows('A', 0, 2)
    assert workspace._frame('A')['x'].tolist() == [3, 1, 2, 3, 1]
    assert desktop.grid_page('A', 3, 2, 0, 1)['colors'] == [['#123456'], ['']]
    monkeypatch.setattr(desktop, '_clipboard', lambda: '8\n9')
    with pytest.raises(ValueError):
        desktop.paste_cells('A', 0, 0, 1, 1, exact=True)
    assert workspace._frame('A')['x'].tolist() == [3, 1, 2, 3, 1]
    desktop.paste_cells('A', 0, 0, 1, 1)
    assert workspace._frame('A')['x'].tolist() == [8, 9, 2, 3, 1]


def test_context_sort_uses_all_selected_keys_and_resets_index():
    desktop = Desktop(None)
    workspace = desktop._workspace
    frame = pd.DataFrame({'A': [1, 1], 'B': [2, 2], 'C': [3, 3], 'D': [8, 4]}, index=[11, 22])
    workspace._add({'A': frame})
    desktop.format_cells('A', 0, 3, 1, 1, 'color', '#123456')
    desktop.sort_sheet('A', [0, 1, 2, 3], True)
    assert workspace._frame('A')['D'].tolist() == [4, 8]
    assert workspace._frame('A').index.tolist() == [0, 1]
    assert desktop.grid_page('A', 0, 2, 3, 1)['colors'] == [[''], ['#123456']]


def test_worksheet_index_menu_round_trip_and_preserves_format(tmp_path):
    desktop = Desktop(None)
    workspace = desktop._workspace
    frame = pd.DataFrame({'x': [10, 20, 30]}, index=pd.Index([3, 1, 2], name='样本'))
    workspace._add({'A': frame})
    desktop.format_cells('A', 0, 0, 1, 1, 'color', '#123456')
    desktop.worksheet_index('A', 'toggle')
    workspace.filter_dataset('A', 0, '20')
    assert desktop.grid_page('A', 0, 3, 0, 1)['index_labels'] == ['1']
    with pytest.raises(ValueError, match='筛选'):
        desktop.worksheet_index('A', 'reset', True)
    workspace.filter_dataset('A', 0, '')
    desktop.worksheet_index('A', 'rename', '试验号')
    desktop.worksheet_index('A', 'copy')
    assert workspace._frame('A')['试验号'].tolist() == [3, 1, 2]
    assert workspace.edit_history('A')
    desktop.worksheet_index('A', 'reset', False)
    assert workspace._frame('A')['试验号'].tolist() == [3, 1, 2]
    assert desktop.grid_page('A', 0, 3, 0, 2)['colors'][0] == ['', '#123456']
    assert workspace.edit_history('A')
    desktop.worksheet_index('A', 'sort')
    assert workspace._frame('A')['x'].tolist() == [20, 30, 10]
    assert desktop.grid_page('A', 0, 3, 0, 1)['index_labels'] == ['0', '1', '2']
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'] == [[''], [''], ['#123456']]
    assert workspace.edit_history('A')
    desktop.worksheet_index('A', 'reset', True)
    assert workspace._frame('A').columns.tolist() == ['x']
    assert desktop.grid_page('A', 0, 3, 0, 1)['colors'][0] == ['#123456']
    assert workspace.edit_history('A')
    path = tmp_path / 'indexes.dexpl'
    workspace.save_project(path)
    reopened = type(workspace)()
    reopened.open_project(path)
    page = reopened.grid_page('A', 0, 3, 0, 1)
    assert page['index_name'] == '试验号'
    assert page['index_labels'] == ['3', '1', '2']
