"""TimePrep 组合基准、采样边界及 MiniJMP 真实菜单流程。"""
from test_menu_localization import pulldown
import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from describe import describe
from industrial_filter import EWM, FIRST_ORDER_LOWPASS, MOVING_AVERAGE, filter_column
from industrial_time import ProcessConfig, VariableConfig, inspect_time, process_data, timestamps, to_datetime
from industrial_time_dialog import CHECK, CLEAN, PREPROCESS, IndustrialTimeDialog
from test_csv_import import csv_app


def test_timeprep_combined_reference():
    # TimePrep tests/test_core.py 的组合用例，直接使用工作表。
    source = pd.DataFrame({
        'Time': ['2024-01-01 00:' + t for t in
                 ['03:10', '00:10', '05:10', '01:30', '04:10', '00:40', '02:10', '01:10']],
        'A': [7, 1, 11, 4, 9, 2, 5, 3],
        'B': [70, 10, 110, 40, 90, 20, 50, 30],
    })
    result = process_data(source, 'Time', ProcessConfig('1min', {
        'A': VariableConfig(True, MOVING_AVERAGE, {'window': 2}),
        'B': VariableConfig(True, EWM, {'alpha': 0.5}),
    })).frame
    assert list(result) == ['Time', 'A_raw', 'A_filtered', 'B_raw', 'B_filtered']
    np.testing.assert_allclose(result['A_raw'], [1.5, 3.5, 5, 7, 9, 11])
    np.testing.assert_allclose(result['B_raw'], [15, 35, 50, 70, 90, 110])
    np.testing.assert_allclose(result['A_filtered'], [1.5, 2.5, 4.25, 6, 8, 10])
    np.testing.assert_allclose(result['B_filtered'], [15, 25, 37.5, 53.75, 71.875, 90.9375])


@pytest.mark.parametrize('aggregation,expected', [
    ('mean', 2.5), ('sum', 5), ('count', 2), ('max', 4), ('min', 1),
    ('std', 3 / np.sqrt(2)), ('first', 1), ('last', 4),
])
def test_aggregation_leaves_gaps_missing(aggregation, expected):
    frame = pd.DataFrame({'A': [1, 4, 7], 'B': ['x', 'y', 'z']}, index=pd.to_datetime([
        '2026-11-29 00:00:10', '2026-11-29 00:00:20', '2026-11-29 00:02:00']))
    result = process_data(frame, None, ProcessConfig('1min', aggregation=aggregation))
    assert list(result.frame) == ['时间', 'A'] + (['B'] if aggregation in ('count', 'first', 'last') else [])
    assert result.frame['A'].iloc[0] == pytest.approx(expected)
    assert pd.isna(result.frame['A'].iloc[1])
    assert result.messages[0] == '行数：3 → 3'
    if 'B' in result.frame:
        assert pd.isna(result.frame['B'].iloc[1])
    else:
        assert any('忽略非数值列：B' in line for line in result.messages)


def industrial_frame():
    return pd.DataFrame({
        '采集时间': ['2026-11-29 10:04', '2026/11/29 10:00', '2026-11-29T10:01',
                 '无效', '2026-11-29 10:05', '2026-11-29 10:02', '2026-11-29 10:01'],
        'A': [5, 1, 'Bad', 100, 6, 3, ''],
        'A_raw': [10, 11, 12, 99, 14, 15, 16],
        '模式': ['开'] * 7,
    })


def test_mixed_time_quality_and_collision():
    frame = industrial_frame()
    index = timestamps(frame, '采集时间')
    summary = '\n'.join(inspect_time(index))
    for text in ('有效时间戳 6，无效 1，重复 1', '乱序：有', '0 days 00:01:00', '时间缺口：1'):
        assert text in summary
    configuration = {'A': VariableConfig(True, MOVING_AVERAGE)}
    result = process_data(frame, '采集时间', ProcessConfig(variables=configuration))
    assert result.pairs['A'] == ('A_raw_2', 'A_filtered')
    assert result.frame['A_raw'].tolist() == [11, 12, 16, 15, 10, 14]
    assert result.frame['模式'].tolist() == ['开'] * 6
    assert result.frame['A_filtered'].isna().tolist() == [False, True, True, False, False, False]
    configuration['A'].params = {'window': '1.5'}
    with pytest.raises(ValueError, match='A：移动平均窗口'):
        process_data(frame, '采集时间', ProcessConfig(variables=configuration))


def test_quality_string_and_oversized_grid():
    source = pd.DataFrame({'Time': ['2026-11-29', '2026-11-30'],
                           'A': ['Scan Off', 9], 'B': [1, 2]})
    result = process_data(source, 'Time', ProcessConfig())
    assert 'A：缺失或空白 0，Bad / Scan Off 1' in result.messages
    with pytest.raises(ValueError, match='时序处理结果过大'):
        process_data(source, 'Time', ProcessConfig('1ms'))


@pytest.mark.parametrize('aggregation, expected', [
    ('sum', [6, np.nan, np.nan]),
    ('count', [2, 0, np.nan]),
    ('first', [1, np.nan, np.nan]),
    ('last', [5, np.nan, np.nan]),
])
def test_resample_valid_values_and_status_nulls(aggregation, expected):
    source = pd.DataFrame({
        'Time': pd.to_datetime(['2026-11-29 00:00:10', '2026-11-29 00:00:20',
                                '2026-11-29 00:01:10', '2026-11-29 00:03:00',
                                '2026-11-29 00:03:10', '2026-11-29 00:03:20']),
        'A': [1, 5, np.inf, 2, 3, 4],
        '模式': pd.Categorical(['开', '关', None, '开', '停', '关']),
    })
    original = source.copy(deep=True)
    configs = {'模式': VariableConfig(True, EWM)}
    result = process_data(source, 'Time', ProcessConfig('1min', configs, aggregation))
    np.testing.assert_allclose(result.frame['A'].iloc[:3], expected, equal_nan=True)
    if aggregation != 'sum':
        assert not result.pairs
        first, second, gap = result.frame['模式'].iloc[:3]
        assert first == {'count': 2, 'first': '开', 'last': '关'}[aggregation]
        assert (second == 0 if aggregation == 'count' else pd.isna(second))
        assert pd.isna(gap)
    assert_frame_equal(source, original)


def test_timezone_conversion_and_mixed_time_rejection():
    local = '2026/11/29 10:00'
    aware = '2026-11-29T18:00:00+08:00'
    assert to_datetime(pd.Series([local])).iloc[0] == pd.Timestamp('2026-11-29 10:00')
    parsed = to_datetime(pd.Series([aware, '无效', '2026-11-29T11:00:00+01:00']))
    assert parsed.iloc[0] == parsed.iloc[2] == pd.Timestamp('2026-11-29 10:00')
    assert pd.isna(parsed.iloc[1])
    for values in ([local, aware], [aware, local]):
        with pytest.raises(ValueError, match='带时区和无时区.*统一时间口径'):
            to_datetime(pd.Series(values))


@pytest.mark.parametrize('method', [MOVING_AVERAGE, EWM, FIRST_ORDER_LOWPASS])
def test_infinities_are_interpolated_then_restored_to_missing(method):
    index = pd.date_range('2026-11-29', periods=8, freq='min')
    source = pd.DataFrame({'A': [0, np.inf, 2, '-inf', 4, 5, 6, 7]}, index=index)
    original = source.copy(deep=True)
    clean = pd.Series([0, np.nan, 2, np.nan, 4, 5, 6, 7], index=index, name='A')
    config = ProcessConfig(variables={'A': VariableConfig(True, method)})
    result = process_data(source, None, config).frame
    np.testing.assert_allclose(result['A_raw'], clean, equal_nan=True)
    np.testing.assert_allclose(result['A_filtered'], filter_column(clean, method), equal_nan=True)
    np.testing.assert_allclose(filter_column(source['A'], method), result['A_filtered'], equal_nan=True)
    short = filter_column(pd.Series([1, np.inf, 3, 4], index=index[:4]), method)
    np.testing.assert_allclose(short, [1, np.nan, 3, 4], equal_nan=True)
    assert_frame_equal(source, original)


@pytest.mark.parametrize('rule, limit, aggregation', [
    ('1min', 7, 'mean'), ('', 9, 'mean'), ('1min', 9, 'first'),
])
def test_capacity_includes_time_columns_states_and_filter_pairs(rule, limit, aggregation, monkeypatch):
    source = pd.DataFrame({'A': [1, 2], 'B': [3, 4], '模式': ['开', '关']},
                          index=pd.to_datetime(['2026-11-29 00:00:59', '2026-11-29 00:01:00']))
    monkeypatch.setattr('pandastable_local.import_limits.MAX_CELLS', limit)

    def must_not_allocate(*args, **kwargs):
        pytest.fail('超限检查应先于重采样和滤波')

    monkeypatch.setattr(pd.DataFrame, 'resample', must_not_allocate)
    monkeypatch.setattr('industrial_time.filter_column', must_not_allocate)
    config = ProcessConfig(rule, {'A': VariableConfig(True, EWM)}, aggregation)
    with pytest.raises(ValueError, match='时序处理结果过大'):
        process_data(source, None, config)


def test_calendar_grid_capacity_before_aggregation(monkeypatch):
    source = pd.DataFrame({'模式': ['开', '关']},
                          index=pd.to_datetime(['2026-01-22', '2026-02-01']))
    config = ProcessConfig('1ME', aggregation='last')
    result = process_data(source, None, config).frame
    assert result['模式'].tolist() == ['开', '关']
    assert result['时间'].dt.day.tolist() == [31, 28]
    monkeypatch.setattr('pandastable_local.import_limits.MAX_CELLS', 3)
    groups_type = type(source.resample('1ME'))

    def must_not_aggregate(*args, **kwargs):
        pytest.fail('日历网格超限时不应聚合')

    monkeypatch.setattr(groups_type, 'agg', must_not_aggregate)
    with pytest.raises(ValueError, match='时序处理结果过大'):
        process_data(source, None, config)


@pytest.mark.parametrize('aggregation', ['first', 'last', 'min', 'max', 'sum'])
def test_integer_resampling_preserves_precision_and_empty_bins(aggregation):
    large = 9007199254740993
    source = pd.DataFrame({'整数': [large, 'Bad', large + 2, large + 4]},
                          index=pd.to_datetime(['2026-11-29 00:00:01', '2026-11-29 00:00:02',
                                                '2026-11-29 00:02:01', '2026-11-29 00:02:02']))
    result = process_data(source, None, ProcessConfig('1min', aggregation=aggregation)).frame['整数']
    assert str(result.dtype) == 'Int64'
    assert result.iloc[0] == large and pd.isna(result.iloc[1])
    assert result.iloc[2] == {
        'first': large + 2, 'min': large + 2, 'last': large + 4, 'max': large + 4,
        'sum': 2 * large + 6,
    }[aggregation]


def test_integer_sum_checks_overflow_and_accepts_exact_cancellation():
    index = pd.date_range('2026-11-29', periods=3, freq='s')
    config = ProcessConfig('1min', aggregation='sum')
    values = pd.DataFrame({'整数': [2**62, 2**62, -(2**62)]}, index=index)
    with pytest.raises(ValueError, match='整数求和超出 Int64'):
        process_data(values.iloc[:2], None, config)
    assert process_data(values, None, config).frame['整数'].iloc[0] == 2**62
    unsigned = pd.DataFrame({'无符号': pd.array([2**63 + 1, 2**63], dtype='UInt64')}, index=index[:2])
    assert process_data(unsigned.iloc[:1], None, config).frame['无符号'].iloc[0] == 2**63 + 1
    with pytest.raises(ValueError, match='整数求和超出 UInt64'):
        process_data(unsigned, None, config)


@pytest.mark.parametrize('aggregation, expected', [('first', '01'), ('last', 'RUN'), ('count', 4)])
def test_status_categories_and_blank_values(aggregation, expected):
    index = pd.date_range('2026-11-29', periods=4, freq='s')
    source = pd.DataFrame({'模式': pd.Categorical(['01', '02', '03', 'RUN']),
                           '状态': pd.Series(['STOP', '', None, ' \t'], dtype=object, index=index)}, index=index)
    config = ProcessConfig('1min', {'模式': VariableConfig(True, EWM)}, aggregation)
    result = process_data(source, None, config)
    assert result.frame['模式'].iloc[0] == expected
    assert result.frame['状态'].iloc[0] == (1 if aggregation == 'count' else 'STOP')
    assert not result.pairs
    assert any('状态：缺失或空白 3' in line for line in result.messages)
    assert source['状态'].tolist() == ['STOP', '', None, ' \t']


def test_numeric_timestamp_and_incompatible_tick_are_rejected():
    with pytest.raises(ValueError, match='数值时间戳.*明确单位'):
        to_datetime(pd.Series([1704067200, '2024-01-01']))
    index = pd.date_range('2026-11-29', periods=2, freq='us', unit='us')
    source = pd.DataFrame({'A': [1, 2]}, index=index)
    with pytest.raises(ValueError, match='1ns.*精度 us 不兼容'):
        process_data(source, None, ProcessConfig('1ns'))
    assert process_data(source, None, ProcessConfig('1us')).frame['A'].tolist() == [1, 2]


def test_menu_preview_write_save_reopen_export(csv_app, monkeypatch, tmp_path):
    from stat_table import StatTable

    app, error = csv_app
    source = industrial_frame()
    monkeypatch.setattr('worksheets.messagebox.askyesnocancel', lambda *a, **k: False)
    table = app.addSheet('工业数据', source.copy(deep=True))
    menu = pulldown(app, '数据')
    entries = {menu.entrycget(i, 'label').strip(): i for i in range(menu.index('end') + 1)
               if menu.type(i) == 'command'}

    def open_dialog(label):
        if label == CLEAN:
            clean_menu = pulldown(app, '数据 → 数据清洗')
            clean_menu.invoke(0)
        else:
            menu.invoke(entries[label])
        return next(widget for widget in app.main.winfo_children()
                    if isinstance(widget, IndustrialTimeDialog))

    dialog = open_dialog(CHECK)
    assert dialog.time.current() == 0
    assert '乱序：有' in dialog.summary.get('1.0', 'end')
    dialog.destroy()
    dialog = open_dialog(CLEAN)
    assert '不可转数值或非有限 1' in dialog.summary.get('1.0', 'end')
    dialog.destroy()
    dialog = open_dialog(PREPROCESS)
    assert dialog.rule.get() == '不重采样'
    dialog.time.current(0)
    dialog._change_time()
    dialog.rule.set('1min')
    assert not dialog._process().pairs
    dialog.rule.set('不重采样')
    dialog.variables.selection_set('0', '1')
    dialog.method.current(1)
    dialog._default_parameter()
    dialog._apply()
    dialog.variables.selection_set('1')
    dialog.method.current(3)
    dialog._default_parameter()
    dialog._apply()
    assert set(dialog._process().pairs) == {'A', 'A_raw'}
    dialog.rule.set('1min')
    dialog.variables.selection_set('0')
    dialog.preview()
    assert len(dialog.figure.axes[0].lines) == 2
    assert '忽略非数值列：模式' in dialog.summary.get('1.0', 'end')
    monkeypatch.setattr('industrial_time_dialog.messagebox.askokcancel', lambda *a, **k: True)
    with monkeypatch.context() as patch:
        def must_not_recompute(*args, **kwargs):
            pytest.fail('来源与参数一致时写表应复用预览')

        patch.setattr('industrial_time_dialog.process_data', must_not_recompute)
        dialog.write()
    assert_frame_equal(table.model.df, source)
    result = app.table.model.df.copy()
    assert result.columns.tolist() == ['采集时间', 'A_raw_2', 'A_filtered', 'A_raw_raw', 'A_raw_filtered']
    assert result['A_filtered'].isna().tolist() == [False, True, False, True, False, False]
    stats = describe(result['A_filtered'])
    app.print('\n---- 滤波后描述性统计 ----')
    app.print(StatTable(title='统计表', headers=['N'], values=[(stats['N'],)]))
    project = tmp_path / '工业项目.dexpl'
    assert app._save_project(project), error.call_args
    assert app.new_file()
    assert app.load_file(project)
    assert_frame_equal(app.table.model.df, result)
    original = app.sheets['工业数据'].model.df
    assert_frame_equal(original, source)
    assert [type(value) for value in original['A']] == [type(value) for value in source['A']]
    assert app.project_results[-1]['title'] == '滤波后描述性统计'
    assert app.project_results[-1]['source'] == app.getCurrentSheet()
    assert describe(app.table.model.df['A_filtered'])['N'] == 4
    for extension, reader in [('csv', pd.read_csv), ('xlsx', pd.read_excel)]:
        target = tmp_path / f'趋势.{extension}'
        monkeypatch.setattr('worksheets.filedialog.asksaveasfilename', lambda **kw: str(target))
        app.export_sheet()
        exported = reader(target)
        np.testing.assert_allclose(exported['A_filtered'], result['A_filtered'], equal_nan=True)
    error.assert_not_called()


def test_write_checks_full_project_capacity_and_offers_export(csv_app, monkeypatch, tmp_path):
    app, error = csv_app
    monkeypatch.setattr('worksheets.messagebox.askyesnocancel', lambda *a, **kw: False)
    source = app.addSheet('输入', pd.DataFrame({'Time': pd.date_range('2026-11-29', periods=3, freq='min'),
                                             '结果': [9007199254740993, 2, 3]}))
    names = list(app.sheets)
    existing_sheet = app.sheets[names[0]]
    existing_sheet.dataframe = existing_sheet.model.df.copy()
    existing_sheet.model.df = existing_sheet.model.df.iloc[:0].copy()
    existing_sheet.filtered = True
    cap = existing_sheet.dataframe.size + source.model.df.size
    monkeypatch.setattr('pandastable_local.import_limits.MAX_CELLS', cap)
    path = tmp_path / '结果.csv'
    monkeypatch.setattr('industrial_time_dialog.filedialog.asksaveasfilename', lambda **kw: str(path))
    monkeypatch.setattr('industrial_time_dialog.messagebox.askyesno', lambda *a, **kw: True)
    dialog = IndustrialTimeDialog(app, PREPROCESS)
    try:
        dialog.rule.set('1min')
        dialog.aggregation.current(6)
        dialog.variables.selection_set('0')
        dialog.preview()
        assert not path.exists()
        source.model.df.loc[1, '结果'] = 7
        dialog.write()
        assert '工程将超出保存容量' in dialog.summary.get('1.0', 'end')
        assert list(app.sheets) == names
        assert pd.read_csv(path)['结果'].tolist() == [9007199254740993, 7, 3]
        assert app._save_project(tmp_path / '原工程.dexpl'), error.call_args
        monkeypatch.setattr('pandastable_local.import_limits.MAX_CELLS', cap + 6)
        monkeypatch.setattr('industrial_time_dialog.messagebox.askokcancel', lambda *a, **kw: True)
        dialog.write()
        result = app.table.model.df['结果']
        assert str(result.dtype) == 'Int64'
        project = tmp_path / '含结果.dexpl'
        assert app._save_project(project), error.call_args
        assert app.new_file() and app.load_file(project)
        pd.testing.assert_series_equal(app.table.model.df['结果'], result, check_exact=True)
    finally:
        if dialog.winfo_exists():
            dialog.destroy()
