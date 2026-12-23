"""ANOVA 报告专项：固定数值、真实 apply 路由和报告格式；不依赖本机快照。"""
import ast
import inspect
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from scipy import stats
from wcwidth import wcswidth

import GRR
import one_way_ANOVA as one
import two_way_anova as two
from utilities import hash_combined


DATA = [[1., 2., 3.], [2., 4., 6.], [10., 11., 12., 13.]]
LABELS = ['工艺甲', 'B', '较长中文工艺组 C']
CROSSED = [[[1, 2], [3, 4]], [[2, 4], [5, 8]]]
NESTED = dict(y=[1, 3, 5, 7, 9, 11, 13, 15],
              op=['A'] * 4 + ['B'] * 4, part=[1, 1, 2, 2, 3, 3, 4, 4])


def capture_tables(monkeypatch, module):
    tables = []
    original = module.gen_table
    def capture(rows):
        table = original(rows)
        tables.append(table)
        return table
    monkeypatch.setattr(module, 'gen_table', capture)
    return tables


def variable(value):
    return SimpleNamespace(get=lambda: value)


@pytest.mark.parametrize('alpha', [.05, .1])
@pytest.mark.parametrize('print_out', [False, True])
def test_one_way_values_intervals_types_and_summary(monkeypatch, alpha, print_out, capsys):
    tables = capture_tables(monkeypatch, one)
    lines = []
    result = one.one_way_anova(DATA, LABELS, alpha=alpha,
                               print_out=print_out, print_port=lines.append)
    expected = {'F': 41.86, 'p': stats.f_oneway(*DATA).pvalue,
        'df B': 2, 'df W': 7, 'df TTL': 9, 'MSB': 89.7,
        'MSW': 15 / 7, 'MSE': 15 / 7, 'MSA': 89.7}
    assert list(result) == list(expected) + ['CI', 'press', 'pred_r_squared']
    for key, value in expected.items():
        assert result[key] == pytest.approx(value)
        expected_type = int if key.startswith('df ') else (
            float if key in ['MSW', 'MSE'] else np.float64)
        assert type(result[key]) is expected_type
    assert type(result['CI']) is list
    for i, (group, interval) in enumerate(zip(DATA, result['CI'])):
        assert type(interval) is tuple
        assert all(type(x) is np.float64 for x in interval)
        np.testing.assert_allclose(interval, stats.t.interval(
            1 - alpha, 7, loc=np.mean(group), scale=np.sqrt(15 / 7 / len(group))))
    assert capsys.readouterr().out == ''
    if not print_out:
        assert not tables and not lines
        return
    assert tables[0].field_names == ['组别', 'N', '均值', '均值标准误', '置信下限', '置信上限']
    assert [row[:4] for row in tables[0].rows] == [
        [LABELS[0], 3, '2.000', '0.845'], [LABELS[1], 3, '4.000', '0.845'],
        [LABELS[2], 4, '11.500', '0.732']]
    assert [row[4:] for row in tables[0].rows] == [
        ['%.3f' % lo, '%.3f' % hi] for lo, hi in result['CI']]
    assert tables[1].field_names == ['来源', '自由度', '平方和', '均方', 'F 值', 'p 值']
    assert tables[1].rows == [
        ['组间', 2, '179.400', '89.700', '41.860', '0.000'],
        ['组内（误差）', 7, '15.000', '2.143', '*', '*'],
        ['总计', 9, '194.400', '*', '*', '*']]
    text = '\n'.join(lines)
    assert '%.1f%% 总体均值双侧置信区间' % ((1 - alpha) * 100) in text
    assert 'alpha = %.3f' % alpha in text
    assert '非同时置信区间' in text and '未检验这些条件' in text
    assert '至少一组总体均值不同' in text
    assert '舍入结果，不代表概率严格为零' in text


@pytest.mark.parametrize('alpha,groups', [(.05, [[2], [1, 0]]), (.2, [[2], [1], [0]])])
@pytest.mark.parametrize('print_out', [False, True])
def test_pairwise_p_values_letter_order_and_contract(monkeypatch, alpha, groups, print_out, capsys):
    tables = capture_tables(monkeypatch, one)
    lines = []
    result = one.JMP_ANOVA_t_test(DATA, LABELS, alpha=alpha,
                                 print_out=print_out, print_port=lines.append)
    assert list(result) == ['p', 'keys', 'groups']
    assert type(result['p']) is np.ndarray and result['p'].dtype == np.dtype('float64')
    assert type(result['keys']) is list and result['keys'] == LABELS
    assert type(result['groups']) is list and result['groups'] == groups
    assert all(type(g) is list and all(type(i) is int for i in g) for g in result['groups'])
    # 合并方差和双侧 t 检验共用误差自由度 N-k=7。
    expected = np.ones((3, 3))
    for i in range(1, 3):
        for j in range(i):
            se = np.sqrt((15 / 7) * (1 / len(DATA[i]) + 1 / len(DATA[j])))
            expected[i, j] = expected[j, i] = 2 * stats.t.sf(
                abs(np.mean(DATA[i]) - np.mean(DATA[j])) / se, 7)
    np.testing.assert_allclose(result['p'], expected, rtol=1e-10)
    for i in range(3):
        for j in range(i + 1, 3):
            shares_letter = any(i in group and j in group for group in result['groups'])
            assert shares_letter == (expected[i, j] > alpha)
    assert capsys.readouterr().out == ''
    if not print_out:
        assert not lines and not tables
        return
    assert tables[0].field_names == ['组别 1', '组别 2', 'p 值']
    assert tables[0].rows == [[LABELS[1], LABELS[0], '0.138'],
        [LABELS[2], LABELS[0], '0.000'], [LABELS[2], LABELS[1], '0.000']]
    assert tables[1].field_names == ['字母分组', '组别', '均值']
    assert [row[1:] for row in tables[1].rows] == [
        [LABELS[2], '11.500'], [LABELS[1], '4.000'], [LABELS[0], '2.000']]
    assert [row[0].strip() for row in tables[1].rows] == (
        ['A', 'B', 'B'] if alpha == .05 else ['A', 'B', 'C'])
    text = '\n'.join(lines)
    assert '自由度 = 7' in text and '合并方差 = 2.143' in text
    assert '未作多重比较校正' in text and '不代表总体均值相等' in text
    assert 'H1：两组总体均值不同（双侧）' in text
    assert '舍入结果，不代表概率严格为零' in text


def test_unbalanced_letter_grouping_does_not_override_significant_pair(monkeypatch):
    tables = capture_tables(monkeypatch, one)
    lines = []
    data = [[-20., 42.], [10.] * 100, [9.] * 100]
    result = one.JMP_ANOVA_t_test(data,
        ['A', 'B', 'C'], print_out=True, print_port=lines.append)
    expected = np.ones((3, 3))
    for i in range(3):
        for j in range(i + 1, 3):
            se = np.sqrt((1922 / 199) * (1 / len(data[i]) + 1 / len(data[j])))
            expected[i, j] = expected[j, i] = 2 * stats.t.sf(
                abs(np.mean(data[i]) - np.mean(data[j])) / se, 199)
    np.testing.assert_allclose(result['p'], expected, rtol=1e-12)
    assert result['groups'] == [[0, 1], [0, 2]]
    assert result['p'][1, 2] < .05
    assert tables[0].rows[-1] == ['C', 'B', '0.024']
    assert [row[0].strip() for row in tables[1].rows] == ['A B', 'A', 'B']
    for i in range(3):
        for j in range(i + 1, 3):
            shares_letter = any(i in group and j in group for group in result['groups'])
            assert shares_letter == (expected[i, j] > .05)
    text = '\n'.join(lines)
    assert '共享字母表示当前未校正的逐对检验未达显著水平' in text


@pytest.mark.parametrize('interaction', [False, True])
@pytest.mark.parametrize('print_out', [False, True])
def test_two_way_models_exact_fields_values_and_absent_interaction(monkeypatch, interaction, print_out):
    tables = capture_tables(monkeypatch, two)
    lines = []
    result = two.two_way_anova(CROSSED, interaction=interaction, name_a='温度因子 A',
        name_b='较长批次因子 B', print_out=print_out, print_port=lines.append)
    expected = {'N': 8, 'SSE': 7.5 if interaction else 8.625,
        'MSE': 1.875 if interaction else 1.725, 'SSA': 10.125, 'MSA': 10.125,
        'SSB': 15.125, 'SSAB': 1.125 if interaction else 0, 'MSB': 15.125,
        'MSAB': 1.125 if interaction else -1, 'DF A': 1, 'DF B': 1,
        'DF AB': 1 if interaction else 0, 'F A': 5.4 if interaction else 135 / 23,
        'F B': 121 / 15 if interaction else 605 / 69,
        'F AB': .6 if interaction else -1,
        'p A': stats.f.sf(5.4, 1, 4) if interaction else stats.f.sf(135 / 23, 1, 5),
        'p B': stats.f.sf(121 / 15, 1, 4) if interaction else stats.f.sf(605 / 69, 1, 5),
        'p AB': stats.f.sf(.6, 1, 4) if interaction else -1}
    assert list(result) == list(expected) + ['press', 'pred_r_squared']
    assert {key: result[key] for key in expected} == pytest.approx(expected)
    for key in expected:
        integer = key == 'N' or key.startswith('DF ') or (
            not interaction and key in ['SSAB', 'MSAB', 'F AB', 'p AB'])
        typ = int if integer else float if interaction and key in ['SSE', 'MSE'] else np.float64
        assert type(result[key]) is typ
    if not print_out:
        assert not tables and not lines
        return
    assert tables[0].field_names == ['因子', '水平数']
    assert tables[0].rows == [['温度因子 A', 2], ['较长批次因子 B', 2]]
    assert tables[1].field_names == ['来源', '自由度', '调整平方和', '调整均方', 'F 值', 'p 值']
    assert tables[1].rows == ([
        ['温度因子 A', 1, '10.125', '10.125', '5.400', '0.081'],
        ['较长批次因子 B', 1, '15.125', '15.125', '8.067', '0.047'],
        ['温度因子 A*较长批次因子 B', 1, '1.125', '1.125', '0.600', '0.482'],
        ['误差', 4, '7.500', '1.875', '*', '*'], ['总计', 7, '33.875', '*', '*', '*']
    ] if interaction else [
        ['温度因子 A', 1, '10.125', '10.125', '5.870', '0.060'],
        ['较长批次因子 B', 1, '15.125', '15.125', '8.768', '0.031'],
        ['误差', 5, '8.625', '1.725', '*', '*'], ['总计', 7, '33.875', '*', '*', '*']])
    assert '调整平方和采用 III 型' in '\n'.join(lines)
    assert 'alpha' not in '\n'.join(lines)  # 此入口没有显著性参数。


@pytest.mark.parametrize('interaction,rows,values', [
    (True, [
        ['A', 1, '17.515', '17.515', '5.590', '0.064'],
        ['B', 1, '24.242', '24.242', '7.737', '0.039'],
        ['A*B', 1, '3.879', '3.879', '1.238', '0.316'],
        ['误差', 5, '15.667', '3.133', '*', '*'], ['总计', 8, '70.000', '*', '*', '*']],
        [17.515151515151523, 24.24242424242426, 3.878787878787878, 15.666666666666666]),
    (False, [
        ['A', 1, '19.205', '19.205', '5.895', '0.051'],
        ['B', 1, '26.255', '26.255', '8.060', '0.030'],
        ['误差', 6, '19.545', '3.258', '*', '*'], ['总计', 8, '70.000', '*', '*', '*']],
        [19.20454545454546, 26.254545454545465, 0, 215 / 11]),
])
def test_unbalanced_two_way_fixed_original_results(monkeypatch, interaction, rows, values):
    # 无交互 SSE=215/11 由 REVIEW-003 独立矩阵测试验证；其余冻结不变。
    tables = capture_tables(monkeypatch, two)
    result = two.two_way_anova([[[1, 2], [3, 4]], [[2, 4], [5, 8, 10]]],
        interaction=interaction, print_out=True, print_port=lambda line: None)
    assert result['N'] == 9
    assert [result[key] for key in ['SSA', 'SSB', 'SSAB', 'SSE']] == pytest.approx(values)
    assert tables[1].rows == rows


@pytest.mark.parametrize('print_out', [False, True])
def test_nested_main_table_keeps_distinct_model_and_evaluation(monkeypatch, print_out):
    tables = capture_tables(monkeypatch, GRR)
    lines = []
    result = GRR.grr_nested(**NESTED, print_out=print_out, print_port=lines.append)
    expected = {'Distinct Categories': 1, 'P value operator': stats.f.sf(8, 1, 2),
        'P value part': stats.f.sf(8, 2, 4), 'GRR%': 100 * np.sqrt(30 / 37),
        'GRR STD': np.sqrt(30), 'Repeatability STD': np.sqrt(2),
        'Reproducibility STD': np.sqrt(28)}
    assert list(result) == list(expected)
    assert result == pytest.approx(expected)
    assert [type(v) for v in result.values()] == [int, np.float64, np.float64, float, float, float, float]
    if not print_out:
        assert not lines and not tables
        return
    assert len(tables) == 3  # G4 同时规范方差分量和研究变异表。
    assert tables[0].field_names == ['来源', '自由度', '平方和 SS', '均方 MS', 'F 值', 'p 值']
    assert tables[0].rows == [
        ['操作者', 1, '128.000', '128.000', '8.000', '0.106'],
        ['零件（操作者内）', 2, '32.000', '16.000', '8.000', '0.040'],
        ['重复性', 4, '8.000', '2.000', '*', '*'],
        ['合计', 7, '168.000', '*', '*', '*']]
    text = '\n'.join(lines)
    assert '操作员均方 / 操作员内零件均方' in text
    assert '随机效应的方差分量为零' in text
    assert '方差分量' in text and '研究变异' in text


@pytest.mark.parametrize('hist', [None, 3])
def test_nested_not_estimable_marks_main_table_only(monkeypatch, hist):
    tables = capture_tables(monkeypatch, GRR)
    lines = []
    result = GRR.grr_nested(**{**NESTED, 'y': [1] * 8}, hist_std=hist,
                            print_out=True, print_port=lines.append)
    assert np.isnan(result['P value operator']) and np.isnan(result['P value part'])
    assert tables[0].rows[:2] == [
        ['操作者', 1, '0.000', '0.000', '*', '*'],
        ['零件（操作者内）', 2, '0.000', '0.000', '*', '*']]
    assert 'not estimable' in '\n'.join(lines)


@pytest.mark.parametrize('mode', ['AIAG', 'EMP'])
def test_grr_random_effect_denominators_and_pooled_table(mode):
    def tables(means, choice):
        lines = []
        GRR.grr_master(y=[mean + error for mean in means for error in (-.1, .1)],
                       part=['A'] * 4 + ['B'] * 4, op=['X', 'X', 'Y', 'Y'] * 2,
                       mode=mode, inter=choice, print_out=True, print_port=lines.append)
        return [line for line in lines if isinstance(line, GRR.StatTable) and line.title.endswith('模型 ANOVA')]

    full, = tables([0, 2, 4, 2], 'Auto')
    assert full.values[0][4:] == pytest.approx([1, .5])
    assert full.values[1][4:] == pytest.approx([0, 1])
    pooled, = tables([0, 2, 4, 2], 'Off')
    assert pooled.values[0][4] == pytest.approx(8 / ((8 + .08) / 5))

    zero, pooled = tables([0, 0, 4, 4], 'Auto')
    assert zero.values[0][4:] == [float('inf'), 0]
    assert all(np.isnan(value) for value in zero.values[1][4:])
    assert pooled.values[0][4] == pytest.approx(32 / (.08 / 5))


def test_two_way_degenerate_models_distinguish_df_zero_from_zero_error():
    with pytest.raises(ValueError, match='残差自由度'):
        two.two_way_anova([[[1], [1]], [[5], [5]]])
    with pytest.raises(ValueError, match='秩亏'):
        two.two_way_anova([[[1, 2], []], [[5, 6], [7, 8]]])
    for interaction in (False, True):
        data = [[[1., 1.], [1., 1.]], [[5., 5.], [5., 5.]]]
        result = two.two_way_anova(data, interaction=interaction)
        assert result['MSE'] == 0
        assert result['F A'] == float('inf') and result['p A'] == 0
        assert np.isnan(result['F B']) and np.isnan(result['p B'])


@pytest.mark.parametrize('mode', ['AIAG', 'EMP'])
def test_grr_auto_interaction_routes_report_without_changing_components(monkeypatch, mode):
    spy = Mock(wraps=two.two_way_anova)
    monkeypatch.setattr(GRR, 'two_way_anova', spy)
    inputs = dict(y=[1, 2, 3, 4, 2, 4, 5, 8], part=['P', 'P', 'Q', 'Q'] * 2,
                  op=['A'] * 4 + ['B'] * 4, mode=mode)
    silent = GRR.grr_master(**inputs)
    lines = []
    spy.reset_mock()
    printed = GRR.grr_master(**inputs, print_out=True, print_port=lines.append)
    assert type(printed) is dict and list(printed) == ['EV', 'AV', 'PV', 'RR', 'TV', 'INT']
    assert printed == silent
    assert [type(v) for v in printed.values()] == [type(v) for v in silent.values()]
    first = spy.call_args_list[0].kwargs
    assert first['interaction'] is True and first['print_out'] is False
    assert (first['name_a'], first['name_b']) == ('Part', 'Operator')
    assert all(call.kwargs['print_out'] is False for call in spy.call_args_list[1:])
    text = '\n'.join(lines)
    assert text.count('GRR 交互项筛选：完整模型 ANOVA') == 1
    assert '（%s ANOVA 法）' % mode in text


@pytest.mark.parametrize('module,name,old', [
    (one, 'one_way_anova', ['Oneway Anova', 'CI of Mean', 'PT()']),
    (one, 'JMP_ANOVA_t_test', ['Means Comparisons', 'Connecting Report', '%.2f', 'PT()']),
    (two, 'two_way_anova', ['Two Way ANOVA', 'F-value', 'PT()']),
    (GRR, 'grr_nested', ['Gage R&R Nested ANOVA', 'F Ratio', 'P Value']),
])
def test_old_report_patterns_are_gone_only_in_target_print_branch(module, name, old):
    tree = ast.parse(inspect.getsource(getattr(module, name)))
    report = next(node for node in tree.body[0].body if isinstance(node, ast.If)
                  and isinstance(node.test, ast.Name) and node.test.id == 'print_out')
    source = ast.unparse(report)
    for pattern in old:
        assert pattern not in source
    assert 'gen_table' in source and 'format_stat' in source


def test_signatures_and_defaults_remain_public_contract():
    assert str(inspect.signature(one.one_way_anova)) == '(data, labels, print_out=False, print_port=<built-in function print>, alpha=0.05)'
    assert inspect.signature(one.JMP_ANOVA_t_test) == inspect.signature(one.one_way_anova)
    assert str(inspect.signature(two.two_way_anova)) == "(data, factor_listA=None, print_port=<built-in function print>, interaction=True, factor_listB=None, print_out=False, name_a='A', name_b='B')"
    assert str(inspect.signature(GRR.grr_nested)) == '(y=None, op=None, part=None, print_out=False, print_port=<built-in function print>, hist_std=None)'


@pytest.mark.parametrize('function,args,kwargs', [
    (one.one_way_anova, [DATA, LABELS], {'alpha': .1}),
    (one.JMP_ANOVA_t_test, [DATA, LABELS], {'alpha': .2}),
    (two.two_way_anova, [CROSSED], {'interaction': True}),
    (two.two_way_anova, [CROSSED], {'interaction': False}),
    (GRR.grr_nested, [], NESTED),
])
def test_report_switch_preserves_exact_return_values(function, args, kwargs):
    silent = function(*args, **kwargs, print_out=False)
    printed = function(*args, **kwargs, print_out=True, print_port=lambda line: None)
    assert list(silent) == list(printed)
    for key in silent:
        assert type(silent[key]) is type(printed[key])
        if isinstance(silent[key], np.ndarray):
            np.testing.assert_array_equal(silent[key], printed[key])
        else:
            assert silent[key] == printed[key]
