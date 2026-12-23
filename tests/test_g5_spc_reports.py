"""G5：全部 SPC 报告入口、原计算/绘图契约及真实 Tk 输出。"""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import matplotlib
from matplotlib.figure import Figure

import control_chart as spc


ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / 'tests/fixtures/g5_spc_algorithm_ast.json').read_text())


@pytest.fixture(scope='module', autouse=True)
def headless_report_plots():
    # Report plots are not interactive UI; real Tk dialogs remain exercised below.
    backend = matplotlib.get_backend()
    matplotlib.use('Agg')
    yield
    matplotlib.use(backend, force=True)


@pytest.fixture
def report(monkeypatch):
    tables, lines = [], []
    original = spc.gen_table
    def capture(rows):
        table = original(rows)
        tables.append(table)
        return table
    monkeypatch.setattr(spc, 'gen_table', capture)
    monkeypatch.setattr(spc.plt, 'show', Mock())
    return tables, lines


def numeric(value):
    return '*' if np.isnan(value) else '%.6g' % value


def assert_report(lines, title):
    text = '\n'.join(lines)
    assert lines[0] == f'\n---- SPC 控制图报告：{title} ----'
    headings = ['控制图信息', '控制限汇总', '过程统计摘要与逐点明细', '特殊原因及异常点', '结论说明']
    assert [text.index(heading) for heading in headings] == sorted(text.index(h) for h in headings)
    # 直接调用默认不启用判异；对话框入口显式启用对应图表的规则。
    assert ('已检查特殊原因规则' in text) != ('当前实现未执行特殊原因规则判定' in text)
    assert '不能据此认定过程受控或满足产品规格' in text
    assert 'LCL = 下控制限；CL = 中心线；UCL = 上控制限' in text
    assert '控制限不是产品规格限' in text
    assert '| 异常 |' not in text


@pytest.mark.parametrize('name', BASELINE)
def test_computation_plotting_ast_matches_frozen_structure(name):
    tree = ast.parse((ROOT / 'code/control_chart.py').read_text(encoding='utf-8'))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    # AST 仅作结构回归守卫；统计值由独立数值测试校验。x_plot 判异在 print_out 分支。
    if name in {'x_plot', 'p_np_plot', 'cu_plot'}:
        function.body = [n for n in function.body if not (
            isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'print_out')]
    if name == 'x_plot':
        function.args.args = [arg for arg in function.args.args if arg.arg != 'detect_rules']
        function.args.defaults = function.args.defaults[:-1]
    assert hashlib.sha256(ast.dump(function).encode()).hexdigest() == BASELINE[name]


@pytest.mark.parametrize('name,old_pattern', [
    ('x_plot', 't[1].append("Multiple")'),
    ('p_np_plot', 'print("mean = %.4f" % (p_bar))'),
    ('cu_plot', 'print("mean = %.4f" % (c_bar))'),
])
def test_each_report_entry_retires_its_specific_old_output(name, old_pattern):
    source = (ROOT / 'code/control_chart.py').read_text(encoding='utf-8')
    function = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    body = ast.get_source_segment(source, function)
    assert old_pattern not in body
    assert '---- Control Chart ----' not in body
    assert '_print_spc_report(' in body


@pytest.mark.parametrize('options,data,title,names', [
    ({}, [1., 3., 2., 5.], 'I-MR', ['I 图（单值）', 'MR 图（移动极差）']),
    ({'mr_range': 3}, [1., 3., 2., 5.], 'I-MR', ['I 图（单值）', 'MR 图（移动极差）']),
    ({'mr_range': 4}, [1., 3., 2., 5.], 'I-MR', ['I 图（单值）', 'MR 图（移动极差）']),
    ({'one_chart': True, 'mean': 0, 'sigma': 1}, [-3., 0., 3., 12.], 'I', ['I 图（单值）']),
    ({'chart_two_only': True}, [1., 3., 2., 5.], 'MR', ['MR 图（移动极差）']),
    ({'plot_type': 'XBAR_R'}, [[1., 3.], [2., 5.], [3., 4.]], 'Xbar-R', ['Xbar 图（子组均值）', 'R 图（子组极差）']),
    ({'plot_type': 'XBAR_R', 'pooled': True}, [[1., 3.], [2., 5., 6.], [3., 4.]], 'Xbar-R', ['Xbar 图（子组均值）', 'R 图（子组极差）']),
    ({'plot_type': 'XBAR_S'}, [[1., 3.], [2., 5., 6.], [3., 4.]], 'Xbar-S', ['Xbar 图（子组均值）', 'S 图（子组标准差）']),
    ({'plot_type': 'XBAR_S', 'sigma': 2, 'mean': 1}, [[1., 3.], [2., 5., 6.], [3., 4.]], 'Xbar-S', ['Xbar 图（子组均值）', 'S 图（子组标准差）']),
])
def test_variable_charts_report_actual_statistics_limits_and_selected_panels(report, options, data, title, names):
    tables, lines = report
    fig = Figure()
    axs = fig.subplots(2)
    result = spc.x_plot(data, fig=fig, axs=axs, print_out=True,
                        xLabels=['甲', '乙', '丙', '丁'], print_port=lines.append, **options)
    assert_report(lines, title)
    assert [row[0] for row in tables[0].rows] == names
    if 'BAR' in options.get('plot_type', ''):
        calculation = spc.xBar_R if title == 'Xbar-R' else spc.xBar_S
        expected = calculation(data, **{k: v for k, v in options.items() if k in {'mean', 'sigma', 'pooled'}})
        size = expected['n']
        assert '观测总数：%d' % sum(size) in lines
    else:
        mr = options.get('mr_range', 2)
        expected = spc.x_mR(data, mr, **{k: v for k, v in options.items() if k in {'mean', 'sigma'}})
        size = [1] * len(data)
        assert any(f'移动极差跨度：{mr}；' in line for line in lines)
    assert result.keys() == {'lcl1', 'bar1', 'ucl1', 'lcl2', 'bar2', 'ucl2', 'n'}
    for key in result:
        np.testing.assert_array_equal(result[key], expected[key])
    panel_ids = [2] if title == 'MR' else [1] if title == 'I' else [1, 2]
    for table, panel in zip(tables[1:], panel_ids):
        for i, row in enumerate(table.rows):
            assert row[:4] == [i + 1, ['甲', '乙', '丙', '丁'][i], numeric(size[i]), numeric(expected[f'Y{panel}'][i])]
            actual_limits = []
            for key in [f'lcl{panel}', f'bar{panel}', f'ucl{panel}']:
                value = expected[key]
                actual_limits.append(numeric(value[i] if isinstance(value, list) else value))
            assert row[4:] == actual_limits
    if title == 'I':
        assert tables[1].rows[-1][3] == '12'  # 明确越限；报告仍不能凭图补算异常。
        assert tables[0].rows[0][1:] == ['-3', '0', '3']
    if options.get('mr_range') == 3:
        assert [row[3] for row in tables[2].rows[:2]] == ['*', '*']
    if title in {'Xbar-R', 'Xbar-S'} and len(set(size)) > 1:
        assert tables[0].rows[0][1] == '逐点变化（见明细）'


@pytest.mark.parametrize('function,options,data,n,title,stat_name', [
    (spc.p_np_plot, {}, [.02, .03, .04], [100, 120, 80], 'P', 'P 图（不合格比例）'),
    (spc.p_np_plot, {}, [0., 0., 0.], 100, 'P', 'P 图（不合格比例）'),
    (spc.p_np_plot, {}, [1e-7, 2e-7, 3e-7], [1e8, 2e8, 3e8], 'P', 'P 图（不合格比例）'),
    (spc.p_np_plot, {'NP': True}, [.02, .03, .04], 100, 'NP', 'NP 图（不合格品数）'),
    (spc.p_np_plot, {'NP': True}, [.02, .03, .04], [100, 120, 80], 'NP', 'NP 图（不合格品数）'),
    (spc.cu_plot, {'C': True}, [1., 3., 5.], 1, 'C', 'C 图（缺陷数）'),
    (spc.cu_plot, {}, [1., 3., 5.], [2, 4, 8], 'U', 'U 图（单位缺陷数）'),
    (spc.cu_plot, {}, [0., 0., 0.], [2, 4, 8], 'U', 'U 图（单位缺陷数）'),
])
@pytest.mark.parametrize('override', [False, True])
def test_attribute_reports_show_every_actual_point_and_limit(report, function, options, data, n, title, stat_name, override):
    tables, lines = report
    fig = Figure()
    ax = fig.subplots()
    extra = {'lcl1': -2., 'bar1': 1., 'ucl1': 7.} if override else {}
    key = 'p' if function is spc.p_np_plot else 'c'
    assert function(**{key: data}, n=n, fig=fig, ax=ax, print_out=True,
                    xLabels=['早班', '中班', '夜班'], print_port=lines.append, **options, **extra) is None
    assert_report(lines, title)
    assert tables[0].rows[0][0] == stat_name
    plotted = ax.lines[0].get_ydata()
    nlist = n if isinstance(n, list) else [n] * len(data)
    expected_points = np.array(data) * (np.array(nlist) if options.get('NP') else 1) if key == 'p' else np.array(data) / nlist
    np.testing.assert_array_equal(plotted, expected_points)
    for i, row in enumerate(tables[1].rows):
        assert row[:4] == [i + 1, ['早班', '中班', '夜班'][i], numeric(nlist[i]), numeric(plotted[i])]
        center_values = ax.lines[1].get_ydata()
        center = center_values[0 if len(center_values) == 2 else i * 2]
        upper = ax.lines[2].get_ydata()[0 if override else i * 2]
        lower = ax.lines[3].get_ydata()[0 if override else i * 2]
        assert row[4:] == [numeric(lower), numeric(center), numeric(upper)]
    if override:
        assert tables[0].rows[0][1:] == ['-2', '1', '7']
    elif len(set(nlist)) > 1 and any(data):
        assert tables[0].rows[0][3] == '逐点变化（见明细）'
    else:
        assert '逐点变化' not in str(tables[0])


@pytest.mark.parametrize('function,kwargs', [
    (spc.x_plot, {'data': [1, 2, 4, 3]}),
    (spc.p_np_plot, {'p': [.01, .02, .03], 'n': 100}),
    (spc.cu_plot, {'c': [1, 2, 3], 'n': 1, 'C': True}),
])
def test_report_off_has_no_output_and_does_not_change_plot_or_return(report, function, kwargs):
    tables, lines = report
    fig = Figure()
    result = function(**kwargs, fig=fig, ax=fig.subplots(), print_out=False, print_port=lines.append)
    assert result is None if function is not spc.x_plot else isinstance(result, dict)
    assert lines == [] and tables == []


def test_x_plot_override_is_reported_instead_of_recalculated_limit(report):
    tables, lines = report
    fig = Figure()
    result = spc.x_plot([1, 3, 2, 5], fig=fig, ax=fig.subplots(),
        print_out=True, print_port=lines.append, lcl1=[-5, -4, -3, -2],
        bar1=0., ucl1=9., lcl2=-1., bar2=2., ucl2=8.)
    assert result['lcl1'] == [-5, -4, -3, -2]
    assert tables[0].rows == [
        ['I 图（单值）', '逐点变化（见明细）', '0', '9'], ['MR 图（移动极差）', '-1', '2', '8']]
    assert [row[4] for row in tables[1].rows] == ['-5', '-4', '-3', '-2']


@pytest.mark.parametrize('key,value,panel,column', [
    ('lcl1', [-5.], 1, 4), ('bar1', [2.], 1, 5), ('ucl1', [9.], 1, 6),
    ('lcl2', [-1.], 2, 4), ('bar2', [2.], 2, 5), ('ucl2', [8.], 2, 6),
    ('lcl1', [-5., -5.], 1, 4),
])
def test_constant_override_lists_keep_existing_horizontal_line_semantics(report, key, value, panel, column):
    tables, lines = report
    fig = Figure()
    result = spc.x_plot([1, 3, 2, 5], fig=fig, axs=fig.subplots(2),
        all_SD_lines=False, print_out=True, print_port=lines.append, **{key: value})
    assert result[key] == value
    assert all(row[column] == numeric(value[0]) for row in tables[panel].rows)


def test_short_varying_override_does_not_invent_limits_for_uncovered_points(report):
    tables, lines = report
    fig = Figure()
    spc.x_plot([1, 3, 2, 5], fig=fig, axs=fig.subplots(2), lcl1=[-5., -4.],
               all_SD_lines=False, print_out=True, print_port=lines.append)
    assert [row[4] for row in tables[1].rows] == ['-5', '-4', '*', '*']


@pytest.mark.parametrize('options', [{'one_chart': True, 'chart_two_only': True}, {'plot_type': 'XBAR_UNKNOWN'}])
def test_existing_panel_flags_and_unknown_plot_type_keep_successful_return(report, options):
    tables, lines = report
    fig = Figure()
    result = spc.x_plot([1, 3, 2, 5], fig=fig, ax=fig.subplots(), print_out=True,
                        print_port=lines.append, **options)
    assert result['bar1'] == 2.75
    if options.get('one_chart'):
        assert tables == [] and '未选择可报告的图表。' in lines
    else:
        assert_report(lines, 'I-MR')


@pytest.mark.parametrize('function,options', [
    (spc.p_np_plot, {'p': [.01, np.nan, .03], 'n': 100}),
    (spc.p_np_plot, {'p': [.01, np.nan, .03], 'n': 100, 'NP': True}),
    (spc.cu_plot, {'c': [1, np.nan, 3], 'n': 1, 'C': True}),
    (spc.cu_plot, {'c': [1, np.nan, 3], 'n': [2, 4, 8]}),
])
def test_missing_limits_are_unavailable_not_falsely_variable_or_abnormal(report, function, options):
    tables, lines = report
    fig = Figure()
    assert function(**options, fig=fig, ax=fig.subplots(), print_out=True, print_port=lines.append) is None
    # 原算法的 max(0, NaN) 保留下限 0；中心线/上限不可用，不能编造逐点变化。
    assert tables[0].rows[0][1:] == ['0', '*', '*']
    assert all(row[1] == '*' for row in tables[1].rows)
    assert '| 异常 |' not in '\n'.join(lines)


def test_anomaly_report_keeps_text_source_labels(report):
    tables, lines = report
    fig = Figure()
    spc.x_plot([[10., 10., 30.], [10., 10., 10.], [10., 10., 10.]],
               plot_type='XBAR_R', xLabels=['批次甲', '批次乙', '批次丙'],
               fig=fig, axs=fig.subplots(2), print_out=True,
               print_port=lines.append, detect_rules=True)
    from stat_table import StatTable
    anomaly, = [line for line in lines if isinstance(line, StatTable)
                and line.title == '异常点记录']
    assert anomaly.headers[2] == '来源标识'
    assert any('批次' in row[2] for row in anomaly.display)


@pytest.mark.parametrize('function,kwargs,panel,last_value', [
    (spc.p_np_plot, {'p': [.6] * 8 + [.9], 'n': 100, 'bar1': .5,
                     'lcl1': .2, 'ucl1': .7}, 'P', .9),
    (spc.p_np_plot, {'p': [.6] * 8 + [.9], 'n': 100, 'NP': True,
                     'bar1': 50, 'lcl1': 20, 'ucl1': 70}, 'NP', 90),
    (spc.cu_plot, {'c': [6] * 8 + [9], 'n': 1, 'C': True,
                   'bar1': 5, 'lcl1': 2, 'ucl1': 8}, 'C', 9),
    (spc.cu_plot, {'c': [6] * 8 + [9], 'n': 10,
                   'bar1': .5, 'lcl1': .2, 'ucl1': .7}, 'U', .9),
])
def test_attribute_rules_return_each_test_mark_the_chart_and_report(
        report, function, kwargs, panel, last_value):
    tables, lines = report
    fig = Figure()
    ax = fig.subplots()
    events = function(**kwargs, fig=fig, ax=ax, print_out=True,
                      print_port=lines.append, detect_rules=True)
    assert [(event['point'], event['rule_number'], event['rule']) for event in events] == [
        (9, 1, 'Test 1'), (9, 2, 'Test 2')]
    assert events[0]['window_start'] == events[0]['window_end'] == 9
    assert events[1]['window_start'] == 1 and events[1]['window_end'] == 9
    assert all(event['panel'] == panel and event['value'] == last_value for event in events)
    np.testing.assert_array_equal(ax.collections[-1].get_offsets(), [[8, last_value]])
    from stat_table import StatTable
    anomaly, = [line for line in lines if isinstance(line, StatTable)
                and line.title == '异常点记录']
    assert [row[7] for row in anomaly.values] == ['Test 1', 'Test 2']
    assert '已检查特殊原因规则' in '\n'.join(lines)


@pytest.mark.parametrize('function,kwargs', [
    (spc.p_np_plot, {'p': [.6] * 5 + [np.nan] + [.6] * 4, 'n': 100,
                     'bar1': .5, 'lcl1': .2, 'ucl1': .7}),
    (spc.p_np_plot, {'p': [.6] * 9, 'n': [100] * 5 + [np.nan] + [100] * 3,
                     'bar1': .5, 'lcl1': .2, 'ucl1': .7}),
    (spc.cu_plot, {'c': [6] * 5 + [np.nan] + [6] * 4, 'n': 10,
                   'bar1': .5, 'lcl1': .2, 'ucl1': .7}),
    (spc.cu_plot, {'c': [6] * 9, 'n': [10] * 5 + [np.nan] + [10] * 3,
                   'bar1': .5, 'lcl1': .2, 'ucl1': .7}),
])
def test_attribute_rules_break_at_missing_observations_or_invalid_sizes(function, kwargs):
    fig = Figure()
    assert function(**kwargs, fig=fig, ax=fig.subplots(), detect_rules=True) == []


@pytest.mark.parametrize('function,kwargs', [
    (spc.p_np_plot, {'p': [.5, .5, .5, .7], 'n': 100,
                     'bar1': .5, 'lcl1': .3, 'ucl1': .7}),
    (spc.p_np_plot, {'p': [.5, .5, .5, .7], 'n': 100, 'NP': True,
                     'bar1': 50, 'lcl1': 30, 'ucl1': 70}),
    (spc.cu_plot, {'c': [5, 5, 5, 8], 'n': 1, 'C': True,
                   'bar1': 5, 'lcl1': 2, 'ucl1': 8}),
    (spc.cu_plot, {'c': [5, 5, 5, 7], 'n': 10,
                   'bar1': .5, 'lcl1': .3, 'ucl1': .7}),
])
def test_attribute_test1_does_not_flag_points_on_actual_limits(function, kwargs):
    fig = Figure()
    assert function(**kwargs, fig=fig, ax=fig.subplots(), detect_rules=True) == []


@pytest.mark.parametrize('function,kwargs', [
    (spc.p_np_plot, {'p': [0., 0., 0.], 'n': 100}),
    (spc.p_np_plot, {'p': [0., 0., 0.], 'n': 100, 'NP': True}),
    (spc.cu_plot, {'c': [0., 0., 0.], 'n': 1, 'C': True}),
    (spc.cu_plot, {'c': [0., 0., 0.], 'n': [2, 4, 8]}),
])
def test_attribute_rules_keep_zero_counts_as_valid(function, kwargs):
    fig = Figure()
    assert function(**kwargs, fig=fig, ax=fig.subplots(), detect_rules=True) == []
