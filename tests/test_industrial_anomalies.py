"""合成时序：真实时间、只在原始数据上判断、预览与写入一致性。"""
import json

import numpy as np
import pandas as pd
import pytest

from industrial_anomalies import detect_anomalies
from worksheet_core import import_limits
from workspace_api import Workspace


def frame(values, minutes=None):
    times = range(len(values)) if minutes is None else minutes
    return pd.DataFrame({'时间': pd.Timestamp('2026-01-01') + pd.to_timedelta(times, unit='min'),
                         '测量': values})


def detect(values, minutes=None, **options):
    return detect_anomalies(frame(values, minutes), '时间', '测量', options)


SPIKE = dict(amplitude=8, minutes=2, tolerance=1)
SEGMENT = dict(upper=90, minutes=0)
FREEZE = dict(tolerance=0, minutes=3)


@pytest.mark.parametrize('values, expected', [
    ([10, 25, 26, 11, 24, 11], [1, 2, 4]),
    ([10, -10, 10], [1]),
    ([10, 25, 25, 25, 25], []),  # 正常阶跃
    ([10, 25, 25, 25, 10], []),  # 超时恢复
    ([10, 25, 12], []),
    ([10, 25, None, 10], []),
    ([0, 1, 2, 3], []),
])
def test_only_short_spikes_with_observed_recovery(values, expected):
    assert np.flatnonzero(detect(values, spike=SPIKE).flags).tolist() == expected


def test_real_elapsed_time_and_optional_segment_rules():
    assert not detect([1, 20, 1], [0, 1, 8], spike=SPIKE).flags.any()
    assert not detect([1, 20, 1], [0, 8, 9], spike=SPIKE).flags.any()
    values = [7, 0, 0.1, 7, 91, 91, 7, -4, -4, 7, 90]
    minutes = [0, 1, 3, 4, 6, 7, 8, 9, 13, 14, 20]
    segment = dict(minutes=2, lower=-2, upper=90, zero=0.1)
    result = detect(values, minutes, segment=segment)
    assert np.flatnonzero(result.flags).tolist() == [1, 2, 7, 8]
    assert result.cleaned is None
    assert np.flatnonzero(detect(values, minutes, segment=SEGMENT).flags).tolist() == [4, 5]


def test_segment_padding_and_join_use_original_bounds_and_stop_at_gaps():
    values = [7, 7, 0, 0, 7, 7, 0, 0, None, 7, 0, 0, 7, 7]
    segment = dict(minutes=1, zero=0, before=1, after=1, merge=4)
    result = detect(values, [0, 3, 4, 5, 7, 8, 9, 10, 11, 12, 14, 15, 16, 18], segment=segment)
    assert np.flatnonzero(result.flags).tolist() == [1, 2, 3, 4, 5, 6, 7, 10, 11, 12]
    assert result.markers[4] == '扩展或合并'
    assert result.markers[8] is None
    result = detect([1, None, 2, 0, None, 3], segment=dict(zero=0, minutes=0, before=9, after=8))
    assert np.flatnonzero(result.flags).tolist() == [2, 3]


def test_freeze_uses_window_range_not_accumulated_drift_or_row_count():
    assert not detect([0, 1, 2, 3, 4], freeze=dict(tolerance=1, minutes=2)).flags.any()
    assert not detect([9] * 5, [0, .1, .2, .3, .4], freeze=FREEZE).flags.any()
    result = detect([7, 8, 9, 9, 9, None, 9, 9], freeze=dict(tolerance=1, minutes=3))
    assert np.flatnonzero(result.flags).tolist() == [1, 2, 3, 4]


def test_shared_mask_does_not_modify_inputs_and_overlaps_are_explained():
    result = detect([10, 99, 10, 0, 0, 0, 0, 10], spike=SPIKE, segment=dict(zero=0, minutes=2),
                    freeze=FREEZE, mode='blank')
    assert np.flatnonzero(result.flags).tolist() == [1, 3, 4, 5, 6]
    assert result.markers[1] == '尖峰'
    assert result.markers[3] == '连续异常段、疑似冻结'
    assert result.raw.tolist() == [10, 99, 10, 0, 0, 0, 0, 10]
    assert np.isnan(result.cleaned).tolist() == result.flags.tolist()


def test_interpolation_leaves_edges_existing_gaps_and_overlong_spans_empty():
    result = detect([99, 10, 99, None, 99, 30, 99, 99, 40, 99, 44, 99],
                    [0, 1, 2, 3, 4, 5, 6, 7, 12, 13, 16, 17], segment=SEGMENT,
                    mode='interpolate', limit=4)
    np.testing.assert_allclose(result.cleaned, [np.nan, 10, np.nan, np.nan, np.nan, 30, np.nan,
                                               np.nan, 40, 41, 44, np.nan], equal_nan=True)
    assert result.filled == 1
    assert not result.flags[3]
    text = detect(['1', '99', 'Bad', '2'], segment=SEGMENT, mode='interpolate', limit=10)
    assert text.filled == 0 and np.isnan(text.cleaned[1:3]).all()


@pytest.mark.parametrize('times', [[1, 1, 3], [2, 1, 3], [0, None, 1]])
def test_reject_bad_time_instead_of_sorting_or_dropping_rows(times):
    with pytest.raises(ValueError, match='严格递增'):
        detect([10, 99, 30], times, segment=SEGMENT)


@pytest.mark.parametrize('options', [
    {}, dict(spike={**SPIKE, 'tolerance': 9}), dict(spike={**SPIKE, 'minutes': 0}),
    dict(segment={'minutes': 1}), dict(segment={**SEGMENT, 'lower': 90}),
    dict(segment={**SEGMENT, 'merge': -1}), dict(segment={**SEGMENT, 'upper': float('nan')}),
    dict(freeze={**FREEZE, 'minutes': 0}), dict(freeze={**FREEZE, 'tolerance': -1}),
    dict(segment=SEGMENT, mode='interpolate', limit=0), dict(segment=SEGMENT, mode='delete'),
])
def test_invalid_options_are_rejected(options):
    with pytest.raises(ValueError):
        detect([10, 99, 30], **options)


def test_datetime_index_and_uneven_minutes():
    source = frame([10, 99, 30], [0, 1, 10]).set_index('时间')
    options = dict(segment=SEGMENT, mode='interpolate', limit=10)
    output = detect_anomalies(source, None, '测量', options)
    assert output.cleaned.tolist() == [10, 12, 30]
    assert output.time.equals(source.index)
    assert np.isnan(detect_anomalies(source, None, '测量', {**options, 'limit': 9}).cleaned[1])


def test_web_preview_and_commit_preserve_row_identity_and_report(tmp_path):
    from start_web import Desktop

    app = Desktop(None)
    ws = app._workspace
    source = frame([10, 99, 30], [0, 1, 10])
    source.index = [5, 2, 2]
    source['测量_异常标记'] = '保留'
    source['测量_处理后'] = 55
    original = source.copy()
    name, = ws._add({'合成': source})
    options = dict(segment=SEGMENT, mode='interpolate', limit=10)
    preview = app.time_anomalies(name, 0, 1, options)
    json.dumps(preview, allow_nan=False)
    assert preview['flagged'] == preview['filled'] == 1
    assert preview['sample'] == [dict(row=2, time='2026-01-01 00:01:00', raw=99,
                                      marker='连续异常段', value=12)]
    assert preview['png'].startswith('iVBORw0KGgo')
    assert not app._dirty and not ws.result_history()
    pd.testing.assert_frame_equal(ws._frame(name), original)
    saved = app.time_anomalies(name, 0, 1, options, preview['token'])
    assert app._dirty and saved['outputs'] == ['测量_异常标记_1', '测量_处理后_1']
    assert ws._frame(name).iloc[:, -1].tolist() == [10, 12, 30]
    pd.testing.assert_frame_equal(ws._frame(name).iloc[:, :4], original)
    assert ws.result_source(0)['status'] == 'current'
    assert ws.edit_history(name)
    pd.testing.assert_frame_equal(ws._frame(name), original)
    assert ws.result_source(0)['status'] == 'historical'
    assert ws.edit_history(name, redo=True)
    path = tmp_path / 'synthetic.dexpl'
    ws.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened._frame(name).iloc[:, -1].tolist() == [10, 12, 30]
    report = ''.join(block['text'] for block in reopened.result_snapshot(0)['report'])
    assert '高于 90' in report and '10 分钟' in report and '测量_异常标记_1' in report


def test_reject_stale_preview_and_failed_writes_are_atomic(monkeypatch):
    ws = Workspace()
    name, = ws._add({'合成': frame([10, 99, 30])})
    options = dict(segment=SEGMENT)
    preview = ws.time_anomalies(name, 0, 1, options)
    with pytest.raises(ValueError, match='重新预览'):
        ws.time_anomalies(name, 0, 1, dict(segment=SEGMENT, mode='blank'), preview['token'])
    with monkeypatch.context() as limit:
        limit.setattr(import_limits, 'MAX_COLUMNS', 2)
        with pytest.raises(ValueError, match='导入上限'):
            ws.time_anomalies(name, 0, 1, options, preview['token'])
    assert not ws.result_history() and not ws.edit_history(name)
    ws._frame(name).iloc[1, 1] = 11
    with pytest.raises(ValueError, match='重新预览'):
        ws.time_anomalies(name, 0, 1, options, preview['token'])
    assert not ws.result_history()
    token = ws.time_anomalies(name, 0, 1, options)['token']
    ws.time_anomalies(name, 0, 1, options, token)
    assert ws._frame(name).shape == (3, 3)
    ws.filter_dataset(name, 1, '1')
    with pytest.raises(ValueError, match='筛选'):
        ws.time_anomalies(name, 0, 1, options)


@pytest.mark.parametrize('offset, expect_amp, expect_tol', [
    (-1, False, True), (0, True, True), (1, True, False),
])
def test_decimal_thresholds_and_adjacent_floats(offset, expect_amp, expect_tol):
    # 临界值两侧各一个可表示浮点数，避免把放宽阈值当作修复。
    def near(x):
        return np.nextafter(x, np.inf if offset > 0 else -np.inf) if offset else x

    spike = dict(amplitude=0.1, minutes=1, tolerance=0)
    amp = detect([10.1, near(10.2), 10.1], spike=spike)
    assert amp.flags.tolist() == [False, expect_amp, False]
    recovery = dict(amplitude=1, minutes=1, tolerance=0.1)
    for peak in [11.6, 8.6]:
        result = detect([10.2, peak, near(10.3)], spike=recovery)
        assert result.flags.tolist() == [False, expect_tol, False]
    frozen = detect([10.2, near(10.3), 10.2], freeze=dict(tolerance=0.1, minutes=2))
    assert frozen.flags.tolist() == [expect_tol] * 3


def test_zero_tolerance_stays_exact():
    neighbor = np.nextafter(10.2, np.inf)
    assert not detect([10.2, neighbor, 10.2], freeze=dict(tolerance=0, minutes=2)).flags.any()
    assert not detect([10.2, 12, neighbor], spike=dict(amplitude=1, tolerance=0, minutes=1)).flags.any()


@pytest.mark.parametrize('clock', ['naive', 'offset', 'zoned_index'])
def test_timezone_in_preview_axis_sample_and_saved_report_only_if_aware(clock):
    from industrial_time import timestamps
    from industrial_time_plot import preview_time_anomalies
    from matplotlib.figure import Figure

    source = frame([10, 99, 30], [0, 1, 10])
    aware = clock != 'naive'
    if clock == 'offset':
        source['时间'] = [f'2026-01-01 08:{minute}:00+08:00' for minute in ('00', '01', '10')]
    elif clock == 'zoned_index':
        source = source.set_index('时间')
        source.index = source.index.tz_localize('UTC').tz_convert('Asia/Shanghai')
    label = None if clock == 'zoned_index' else '时间'
    column, variable = (None, 0) if label is None else (0, 1)
    old = source.copy()
    assert timestamps(source, label).tz is None  # 原时序入口仍返回无时区的统一时间。
    options = dict(segment=SEGMENT, mode='interpolate', limit=10)
    result = detect_anomalies(source, label, '测量', options)
    chart = Figure()
    preview_time_anomalies(chart, result)
    assert ('UTC' in chart.axes[0].get_xlabel()) == aware
    ws = Workspace()
    name, = ws._add({'合成': source})
    preview = ws.time_anomalies(name, column, variable, options)
    assert preview['utc'] == aware
    assert preview['sample'][0]['time'] == '2026-01-01 00:01:00' + (' UTC' if aware else '')
    ws.time_anomalies(name, column, variable, options, preview['token'])
    assert ws._frame(name).iloc[:, -1].tolist() == [10, 12, 30]
    pd.testing.assert_frame_equal(ws._frame(name).iloc[:, :old.shape[1]], old)
    assert ('UTC' in str(ws.result_snapshot(0)['report'])) == aware


def test_boolean_status_is_not_a_numeric_anomaly_variable():
    source = frame([1, 0, 1, 1, 0])
    source['开关'] = [True, False, False, False, True]
    source['状态'] = pd.Series([True, False, None, False, False], dtype='object')
    source['可空布尔'] = source['状态'].astype('boolean')
    source['混合状态'] = pd.Series([np.bool_(True), 1, 0, 0, None], dtype='object')
    source['文本数值'] = ['1', '0', '1', '2', '3']
    ws = Workspace()
    name, = ws._add({'合成': source})
    assert 2 in ws.inspect_time_column(name, 0)['numeric_columns']  # 原有预处理不变
    assert ws.inspect_time_column(name, 0, anomalies=True)['numeric_columns'] == [1, 6]
    for column in range(2, 6):
        with pytest.raises(ValueError, match='实数测量列'):
            ws.time_anomalies(name, 0, column, dict(segment={'zero': 0, 'minutes': 0}))


@pytest.mark.parametrize('value', ['9007199254740993', '-9007199254740993',
                                  '9.007199254740993e15', 9007199254740993])
def test_precision_guard_runs_before_mixed_column_float_conversion(value):
    series = pd.Series([value, '1.5', '2', '3', '4'], dtype='object')
    with pytest.raises(ValueError, match='整数范围'):
        detect(series, segment=dict(upper=2**53, minutes=0), mode='blank')
    series.iloc[0] = str(2**53)
    assert detect(series, segment=SEGMENT, mode='blank').flags.tolist() == [True, False, False, False, False]


def test_datetime_index_unit_change_invalidates_preview():
    ws = Workspace()
    ticks = [1704067200, 1704067260, 1704067800]
    source = pd.DataFrame({'值': [10, 99, 30]}, index=pd.to_datetime(ticks, unit='s').as_unit('s'))
    name, = ws._add({'合成': source})
    options = dict(segment=SEGMENT, mode='interpolate', limit=9)
    preview = ws.time_anomalies(name, None, 0, options)
    assert preview['sample'][0]['value'] is None
    ws._frame(name).index = pd.to_datetime(ticks, unit='ms').as_unit('ms')
    revised = ws.time_anomalies(name, None, 0, options)
    assert revised['sample'][0]['value'] == 12
    assert revised['token'] != preview['token']
    with pytest.raises(ValueError, match='重新预览'):
        ws.time_anomalies(name, None, 0, options, preview['token'])
    assert ws._frame(name).shape == (3, 1) and not ws.result_history()
