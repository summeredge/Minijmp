from unittest.mock import Mock
import tkinter as tk

import numpy as np
import pandas as pd
import pytest

from doe_dialog import AnalyzeDOE, CreateDOE
from test_csv_import import csv_app


def test_cube_plot_three_factors_fixed_slice_and_unobserved_corner():
    from doe_analysis import analyze_factorial, cube_plot_points
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial

    factors = tuple(FactorSpec(name, name, -1, 1) for name in 'ABCD')
    frame, metadata = create_factorial(DesignSpec('cube', factors, ('Y',),
                                                 seed=7, design_type='two_level_full'), replicates=2)
    a, b, c, d = (frame[f'设定_{key}'] for key in 'ABCD')
    frame['响应_Y'] = 30 + 2*a - 4*b + 8*c + 16*d
    missing = (a == 1) & (b == 1) & (c == 1) & (d == 1)
    frame.loc[missing, '响应_Y'] = np.nan
    result = analyze_factorial(frame, metadata, 'Y', order=1, ss_type='III')
    expected = [40, 56, 32, 48, 44, 60, 36, None]
    for fitted in (False, True):
        rows = cube_plot_points(result, list('ABC'), {'D': 1}, fitted)
        assert rows[-1] == ((1, 1, 1), None)
        np.testing.assert_allclose([v for _, v in rows[:-1]], expected[:-1])
    with pytest.raises(ValueError, match='固定'):
        cube_plot_points(result, list('ABC'), {'D': 0})


@pytest.mark.parametrize('missing', [None, np.nan])
def test_missing_response_plot_and_filtered_full_design(csv_app, monkeypatch, missing):
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from statsmodels.formula.api import ols

    app, error = csv_app
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    spec = DesignSpec('missing-filter',
                      (FactorSpec('A', 'A', -1, 1), FactorSpec('B', 'B', -1, 1)),
                      ('Y',), seed=7, design_type='two_level_full')
    frame, metadata = create_factorial(spec, replicates=2)
    frame['响应_Y'] = np.array([10., 14., 9., 18., 13., 20., 11., 15.])
    frame.loc[0, '响应_Y'] = missing
    table = app.addSheet('缺失响应', frame, {'doe': metadata})
    table.dataframe = table.model.df
    table.model.df = frame.iloc[:3].copy()
    displayed = table.model.df.copy(deep=True)
    table.filtered = True
    dialog = AnalyzeDOE(app)
    dialog.ss_type.set('Type III')
    dialog.analyze()
    result = dialog.result
    assert result is not None and result['n'] == 7
    assert len(result['design'].runs) == 8
    observed = result['observed_runs']
    assert len(observed) == len(result['fitted']) == len(result['residuals']) == 7
    fit_tab = next(tab for tab in dialog.tabs.tabs()
                   if dialog.tabs.tab(tab, 'text') == '拟合与残差')
    fit_table = dialog.tabs.nametowidget(fit_tab).winfo_children()[0].table
    assert [row[0] for row in fit_table.values] == list(range(2, 9))
    reference_frame = frame.rename(columns={'响应_Y': 'Y', '设定_A': 'A', '设定_B': 'B'})
    reference = ols('Y ~ A * B', data=reference_frame).fit()
    np.testing.assert_allclose(result['fitted'], reference.fittedvalues, atol=1e-12)
    np.testing.assert_allclose(result['residuals'], reference.resid, atol=1e-12)
    dialog.plot()
    error.assert_not_called()
    axis = next(ax for ax in table.pf.fig.axes if ax.get_title() == '残差与实际运行顺序')
    points = np.asarray(axis.collections[0].get_offsets(), dtype=float)
    ordered = np.argsort([run.run_order for run in observed], kind='stable')
    np.testing.assert_array_equal(points[:, 0], [observed[i].run_order for i in ordered])
    np.testing.assert_allclose(points[:, 1], result['residuals'][ordered])
    assert table.filtered is True
    pd.testing.assert_frame_equal(table.model.df, displayed)
    # 快照仍须检查完整数据，不能因变更发生在隐藏行而漏检。
    table.dataframe.loc[7, '响应_Y'] += 1
    dialog.plot()
    assert '工作表已更改' in error.call_args.args[1]
    error.reset_mock()
    table.dataframe['响应_Y'] = np.nan
    dialog.analyze()
    assert dialog.result is None
    assert '至少需要一个非缺失响应' in error.call_args.args[1]
    assert table.filtered is True
    dialog.main.destroy()


def test_doe_create_analyze_save_load_and_source_binding(csv_app, tmp_path, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    monkeypatch.setattr('worksheets.messagebox.askyesnocancel', lambda *a, **k: False)
    monkeypatch.setattr('worksheets.messagebox.askyesno', lambda *a, **k: True)
    names = list(app.sheets)
    cancelled = CreateDOE(app)
    cancelled.main.destroy()
    assert list(app.sheets) == names
    create = CreateDOE(app)
    create.preview()
    assert '4 次运行' in create.preview_text.get()
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    a, b = frame['设定_A'], frame['设定_B']
    values = 50 + 3*(2*a-1) - 2*(2*b-1) + 4*(2*a-1)*(2*b-1)
    for row, value in enumerate(values):
        table.model.setValueAt(str(value), row, frame.columns.get_loc('响应_Y'))
    dialog = AnalyzeDOE(app)
    dialog.analyze()
    assert dialog.result is not None and dialog.result['df'] == 0
    dialog.plot()
    assert table.pf is not None and table.pf.table is table
    from doe_analysis import cube_plot_points
    # Independent cell means from 50 + 3A − 2B + 4AB for coded ±1 corners.
    expected = [53, 41, 51, 55]
    for fitted in (False, True):
        points = cube_plot_points(dialog.result, ['A', 'B'], {}, fitted)
        np.testing.assert_allclose([value for _, value in points], expected)
    dialog.cube_options()
    options = next(child for child in dialog.main.winfo_children()
                   if isinstance(child, tk.Toplevel))
    next(child for child in options.winfo_children()[0].winfo_children()
         if child.winfo_class() == 'TButton' and child.cget('text') == '绘制').invoke()
    assert app.project_results[-1]['title'] == '因子立方体图'
    assert [label.get_text() for label in table.pf.fig.axes[0].texts] == ['53', '41', '51', '55']
    table.pf.savePlot(tmp_path / 'cube.png')
    assert (tmp_path / 'cube.png').stat().st_size > 0
    target = tmp_path / 'doe.dexpl'
    assert app._save_project(target)
    assert app.load_file(target)
    dialog.plot()
    assert '来源工作表已关闭' in error.call_args.args[1]
    error.reset_mock()
    dialog.main.destroy()
    app.getCurrentTable().model.df.loc[0, '响应_Y'] += 1
    restored = AnalyzeDOE(app)
    restored.analyze()
    assert restored.result is not None
    app.nb.select(app.sheetframes[names[0]])
    restored.analyze()
    error.assert_called_once()
    restored.main.destroy()


def test_replicates_show_anova(csv_app, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    create = CreateDOE(app)
    create.options['重复数'].delete(0, 'end')
    create.options['重复数'].insert(0, '2')
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    for i in range(len(frame)):
        row = frame.iloc[i]
        a, b = 2*row['设定_A']-1, 2*row['设定_B']-1
        y = 50+3*a-2*b+4*a*b+(-1 if row['重复'] == 1 else 1)
        table.model.setValueAt(str(y), i, frame.columns.get_loc('响应_Y'))
    dialog = AnalyzeDOE(app)
    dialog.analyze()
    assert dialog.result['inference'] is not None
    dialog.plot()
    titles = [axis.get_title() for axis in table.pf.fig.axes]
    assert '残差正态概率图' in titles
    assert '残差与实际运行顺序' in titles
    assert [dialog.tabs.tab(tab, 'text') for tab in dialog.tabs.tabs()] == [
        '诊断合同', '系数与效应', '模型', '项方差分析', '方差分析', '失拟与曲率',
        '拟合与残差']
    error.assert_not_called()
    dialog.main.destroy()


def test_replicate_blocks_preview_creation_and_adjusted_analysis(csv_app, monkeypatch):
    app, error = csv_app
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    create = CreateDOE(app)
    create.options['重复数'].delete(0, 'end')
    create.options['重复数'].insert(0, '3')
    create.block_replicates.set(True)
    create.preview()
    assert '3 个区组，每个完整重复为一区组' in create.preview_text.get()
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    assert table.doe_metadata['design']['block_count'] == 3
    assert set(frame.groupby('区组').size()) == {4}
    for index, row in frame.iterrows():
        a, b = 2 * row['设定_A'] - 1, 2 * row['设定_B'] - 1
        block = int(row['区组'][1:]) - 2
        value = 50 + 3*a - 2*b + 4*a*b + block
        table.model.setValueAt(str(value), index, frame.columns.get_loc('响应_Y'))
    analysis = AnalyzeDOE(app)
    analysis.analyze()
    assert analysis.result is not None
    assert analysis.result['block_df'] == 2
    assert analysis.result['block_ss'] == 8
    assert error.call_count == 0
    analysis.main.destroy()


def test_three_factor_pairs_multiple_responses_and_deleted_source(csv_app, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    monkeypatch.setattr('worksheets.messagebox.askyesno', lambda *a, **k: True)
    create = CreateDOE(app)
    for widget, value in zip(create.fields[2], ('C', '0', '1', '')):
        widget.insert(0, value)
    create.options['响应名称'].delete(0, 'end')
    create.options['响应名称'].insert(0, 'Y,Z')
    create.options['中心点数'].delete(0, 'end')
    create.options['中心点数'].insert(0, '2')
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    for i in range(len(frame)):
        row = frame.iloc[i]
        a, b, c = (2*row[f'设定_{factor}']-1 for factor in 'ABC')
        y = 1000 if row['点类型'] == 'center' else 10+2*a-3*b+4*c+5*a*c
        for response, value in (('Y', y), ('Z', 2*y)):
            table.model.setValueAt(str(value), i, frame.columns.get_loc(f'响应_{response}'))
    dialog = AnalyzeDOE(app)
    dialog.analyze()
    for first, second, expected in [
        ('A', 'B', [[11, 15], [5, 9]]),
        ('A', 'C', [[9, 3], [7, 21]]),
        ('B', 'C', [[9, 3], [17, 11]]),
    ]:
        dialog.factor_x.set(first)
        dialog.factor_y.set(second)
        dialog.plot()
        axes = table.pf.fig.axes[1]
        assert axes.get_title() == f'{first} × {second} 交互图'
        np.testing.assert_allclose([line.get_ydata() for line in axes.lines], expected)
    dialog.response.set('Z')
    dialog.analyze()
    assert dialog.result['response'] == 'Z'
    np.testing.assert_allclose(dialog.result['coefficients'][:4], [20, 4, -6, 8], atol=1e-12)
    dialog.factor_y.set('B')
    dialog.factor_x.set('B')
    dialog.plot()
    assert '两个不同' in error.call_args.args[1]
    assert app.deleteSheet()
    dialog.analyze()
    assert '来源工作表已关闭' in error.call_args.args[1]
    dialog.plot()
    assert '来源工作表已关闭' in error.call_args.args[1]
    dialog.main.destroy()


def test_invalid_create_preserves_sheet_and_two_designs_are_independent(csv_app, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    before = list(app.sheets)
    bad = CreateDOE(app)
    bad.options['重复数'].delete(0, 'end')
    bad.options['重复数'].insert(0, '0')
    bad.create()
    assert list(app.sheets) == before
    assert error.call_count == 1
    bad.main.destroy()
    CreateDOE(app).create()
    first = app.getCurrentTable()
    CreateDOE(app).create()
    second = app.getCurrentTable()
    assert first is not second and first.doe_metadata is not second.doe_metadata
    first.model.setValueAt('7', 0, first.model.df.columns.get_loc('响应_Y'))
    assert second.model.df['响应_Y'].isna().all()


def test_confounded_block_preview_type_iii_and_reanalysis(csv_app, tmp_path, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    monkeypatch.setattr('worksheets.messagebox.askyesno', lambda *a, **k: True)
    create = CreateDOE(app)
    third = create.fields[2]
    third[0].insert(0, 'C')
    third[1].insert(0, '0')
    third[2].insert(0, '1')
    create.confounded_block_generators.insert(0, 'ABC')
    create.preview()
    assert '2 个混杂区组' in create.preview_text.get()
    assert 'ABC' in create.preview_text.get()
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    a, b, c = (2 * frame[f'设定_{name}'].to_numpy(dtype=float) - 1
               for name in 'ABC')
    frame['响应_Y'] = 10 + 2*a - 3*b + c + 4*a*b - 2*a*c + 3*b*c + 5*a*b*c

    dialog = AnalyzeDOE(app)
    assert dialog.ss_type.get() == 'Type III'
    assert tuple(dialog.ss_type['values']) == ('Type III',)
    dialog.order.set('3')
    dialog.analyze()
    rows = {row['term']: row for row in dialog.result['anova']}
    assert rows['A*B*C']['estimable'] is False
    assert rows['区组']['estimable'] is False
    titles = [dialog.tabs.tab(tab, 'text') for tab in dialog.tabs.tabs()]
    assert {'区组混杂效应', '项方差分析（Type III）'} <= set(titles)

    path = tmp_path / 'confounded-block.dexpl'
    assert app._save_project(path) and app.load_file(path)
    again = AnalyzeDOE(app)
    again.order.set('3')
    again.analyze()
    assert again.result is not None
    assert again.result['design'].spec.confounded_block_generators == (('A', 'B', 'C'),)
    assert next(row for row in again.result['anova'] if row['term'] == 'A*B*C')[
        'estimable'] is False
    again.main.destroy()
    dialog.main.destroy()
    error.assert_not_called()


def test_type_iii_gui_accepts_missing_response_and_reanalyzes(csv_app, tmp_path, monkeypatch):
    app, _ = csv_app
    error = Mock()
    monkeypatch.setattr('doe_dialog.messagebox.showerror', error)
    monkeypatch.setattr('worksheets.messagebox.askyesno', lambda *a, **k: True)
    create = CreateDOE(app)
    create.options['重复数'].delete(0, 'end')
    create.options['重复数'].insert(0, '2')
    create.create()
    table = app.getCurrentTable()
    frame = table.model.df
    a, b = (2 * frame[f'设定_{name}'].to_numpy(dtype=float) - 1 for name in 'AB')
    frame['响应_Y'] = 20 + 2*a - 3*b + 4*a*b
    frame.loc[0, '响应_Y'] = None

    dialog = AnalyzeDOE(app)
    dialog.analyze()
    assert dialog.result is None and error.call_count == 1
    dialog.ss_type.set('Type III')
    dialog.analyze()
    assert dialog.result['ss_type'] == 'III'
    assert len(dialog.result['observed_runs']) == len(frame) - 1
    titles = [dialog.tabs.tab(tab, 'text') for tab in dialog.tabs.tabs()]
    assert '项方差分析（Type III）' in titles
    fit_tab = next(tab for tab in dialog.tabs.tabs()
                   if dialog.tabs.tab(tab, 'text') == '拟合与残差')
    fit_block = dialog.tabs.nametowidget(fit_tab).winfo_children()[0]
    assert len(fit_block.table.display) == len(frame) - 1

    path = tmp_path / 'type-iii-missing-response.dexpl'
    assert app._save_project(path) and app.load_file(path)
    again = AnalyzeDOE(app)
    again.ss_type.set('Type III')
    again.analyze()
    assert again.result is not None and len(again.result['observed_runs']) == len(frame) - 1
    again.main.destroy()
    dialog.main.destroy()
    assert error.call_count == 1
