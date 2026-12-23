"""卡方报告：固定改前代表值、SciPy 参考及真实 Dialog apply；不依赖本机快照。"""
import ast
import inspect
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy.special import gammaincc
from scipy.stats import chi2_contingency
from wcwidth import wcswidth

import chi_square_reports
import chi_sq
import proportion_test
import utilities


ROOT = Path(__file__).resolve().parents[1]
KEYS = ['p Pearson', 'chi sq Pearson', 'df', 'p LR', 'chi sq LR']
DATA = [[95, 43], [101, 64]]


def variable(value):
    return SimpleNamespace(get=lambda: value)


def test_chi_square_right_tail_probabilities_do_not_collapse_to_zero():
    observed = np.array([[99, 1], [1, 99]], dtype=float)
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / observed.sum()
    pearson = float(np.sum((observed - expected)**2 / expected))
    likelihood_ratio = float(2 * np.sum(observed * np.log(observed / expected)))
    result = chi_sq.chi_square(observed, print_out=False)
    assert result['chi sq Pearson'] == pytest.approx(pearson)
    assert result['chi sq LR'] == pytest.approx(likelihood_ratio)
    assert result['p Pearson'] == pytest.approx(gammaincc(.5, pearson / 2), rel=1e-12, abs=0)
    assert result['p LR'] == pytest.approx(gammaincc(.5, likelihood_ratio / 2), rel=1e-12, abs=0)
    assert result['p Pearson'] > 0 and result['p LR'] > 0


def assert_result(actual, expected):
    assert type(actual) is dict
    assert list(actual) == KEYS
    for key, value in zip(KEYS, expected):
        assert type(actual[key]) is (int if key == 'df' else np.float64)
        if np.isnan(value):
            assert np.isnan(actual[key])
        elif key in ('p Pearson', 'p LR') and value != 0:
            # Survival-function evaluation is equivalent but avoids CDF cancellation.
            assert actual[key] == pytest.approx(value, rel=1e-12, abs=1e-14)
        else:
            assert actual[key] == value


@pytest.fixture
def tables(monkeypatch):
    captured = []
    original = utilities.gen_table

    def capture(rows):
        table = original(rows)
        captured.append(table)
        return table

    monkeypatch.setattr(utilities, 'gen_table', capture)
    monkeypatch.setattr(chi_square_reports, 'gen_table', capture)
    return captured


def assert_table_layout(tables, text):
    for table in tables:
        assert str(table) in text
        assert table.align[table.field_names[0]] == 'l'
        assert all(table.align[name] == 'r' for name in table.field_names[1:])
        assert len({wcswidth(line) for line in str(table).splitlines()}) == 1
        assert not any(c in str(table) for c in 'χμσρ≠')


def assert_results_table(table, result):
    assert table.field_names == ['方法', '卡方统计量', '自由度', 'p 值']
    assert table.rows == [
        ['Pearson', f"{result['chi sq Pearson']:.3f}", result['df'], f"{result['p Pearson']:.3f}"],
        ['似然比', f"{result['chi sq LR']:.3f}", result['df'], f"{result['p LR']:.3f}"]]


# 代表值取自修改前实现；保留浮点原值而非三位小数报告值。
@pytest.mark.parametrize('data,expected', [
    (DATA, [0.16647204780896319, 1.9144295348814409, 1, 0.1655331296500937, 1.9229380806084624]),
    ([[0, 10], [5, 5]], [0.009823274507519186, 6.666666666666667, 1, 0.0033058769121899756, 8.630462173553425]),
    ([[30, 76, 49], [1, 37, 62], [11, 11, 26]], [9.990869065390484e-08, 38.24152269158459, 4, 1.8787608135895084e-09, 46.564810865779506]),
    ([[1.5, 2.5], [3.5, 4.5]], [0.8359944985248411, 0.04285714285714286, 1, 0.8355273836921946, 0.043105162109427664]),
    ([[0, 0], [5, 5]], [np.nan, np.nan, 1, np.nan, np.nan]),
    ([[1000, 1], [1, 1000]], [0., 1994.007992007992, 1, 0., 2743.728290512426])])
@pytest.mark.parametrize('print_out', [False, True])
def test_fixed_before_values_types_keys_and_print_switch(data, expected, print_out, capsys):
    lines = []
    with np.errstate(divide='ignore', invalid='ignore'):
        result = chi_sq.chi_square(data, print_out=print_out, print_port=lines.append)
    assert_result(result, expected)
    assert bool(lines) is print_out
    assert capsys.readouterr().out == ''


def test_contingency_cells_expected_totals_order_and_hypotheses(tables):
    lines = []
    result = chi_sq.chi_square(DATA, print_port=lines.append, print_table=True,
                               rKeys=['中文长行标签一', 'row B'], cKeys=['列甲', 'long column B'])
    text = '\n'.join(lines)
    assert '卡方独立性检验' in text and 'H0：行变量与列变量相互独立' in text
    assert 'H1：行变量与列变量不独立' in text and '未作连续性校正' in text
    assert '0.000 为舍入显示，不代表概率严格为零' in text
    assert '不是 H0 成立的概率' in text
    assert len(tables) == 2
    counts = tables[0]
    assert counts.field_names == ['行 / 列', '列甲', 'long column B', '合计']
    expected = chi2_contingency(DATA, correction=False).expected_freq
    assert [row[0] for row in counts.rows] == ['中文长行标签一', 'row B', '合计']
    for y, row in enumerate(counts.rows[:2]):
        assert row[1:-1] == [f'{DATA[y][x]:g} / {expected[y, x]:.3f}' for x in range(2)]
        assert float(row[-1]) == sum(DATA[y])
    assert list(map(float, counts.rows[-1][1:])) == [196., 107., 303.]
    assert_results_table(tables[1], result)
    assert_table_layout(tables, text)


def test_large_observed_counts_are_not_rounded_to_six_significant_digits(tables):
    data = [[12345678, 99999999], [9, 2]]
    chi_sq.chi_square(data, print_port=lambda text: None, print_table=True,
                      rKeys=['A', 'B'], cKeys=['C', 'D'])
    assert tables[0].rows[0][1].split(' / ')[0] == '12345678'
    assert tables[0].rows[0][2].split(' / ')[0] == '99999999'


@pytest.mark.parametrize('print_table,rkeys,ckeys,count', [
    (False, ['A', 'B'], ['C', 'D'], 1),
    (True, None, ['C', 'D'], 1),
    (True, ['A', 'B'], None, 1),
    (True, None, None, 1),
    (True, ['A', 'B'], ['C', 'D'], 2)])
def test_contingency_table_switch_and_missing_labels(tables, print_table, rkeys, ckeys, count):
    lines = []
    chi_sq.chi_square(DATA, print_port=lines.append, print_table=print_table, rKeys=rkeys, cKeys=ckeys)
    assert len(tables) == count
    assert ('列联表（观测频数' in '\n'.join(lines)) is (count == 2)


@pytest.mark.parametrize('data,warning', [(DATA, False), ([[0, 10], [5, 5]], True)])
def test_small_expected_warning_uses_existing_frequencies(tables, data, warning):
    lines = []
    chi_sq.chi_square(data, print_port=lines.append)
    text = '\n'.join(lines)
    assert ('期望频数小于 5' in text) is warning
    if warning:
        assert '2/4 个单元格' in text


def test_unavailable_results_and_rounded_zero_are_explicit(tables):
    lines = []
    with np.errstate(divide='ignore', invalid='ignore'):
        chi_sq.chi_square([[0, 0], [5, 5]], print_port=lines.append)
    assert tables[-1].rows == [['Pearson', '*', 1, '*'], ['似然比', '*', 1, '*']]
    assert '* 表示不可用' in '\n'.join(lines)
    lines.clear()
    chi_sq.chi_square([[1000, 1], [1, 1000]], print_port=lines.append)
    assert [row[-1] for row in tables[-1].rows] == ['0.000', '0.000']
    assert '不代表概率严格为零' in '\n'.join(lines)


def test_chi_square_rejects_negative_frequency_with_cell_location():
    with pytest.raises(ValueError, match='第2行“乙”、第1列“x”'):
        chi_sq.chi_square([[10, 1], [-1, 2]], print_out=False,
                          rKeys=['甲', '乙'], cKeys=['x', 'y'])


def test_mismatched_contingency_labels_are_rejected_before_report():
    lines = []
    with pytest.raises(ValueError, match='行标签数'):
        chi_sq.chi_square([[10, 1], [1, 12]], rKeys=['甲'], cKeys=['x', 'y'],
                          print_table=True, print_port=lines.append)
    assert not lines


def test_scoped_old_report_patterns_and_signature_contract():
    source = inspect.getsource(chi_sq.chi_square)
    for old in ['Contingency Table', 'Count/Expected', 'P > ChiSq', 'Likelihood Ratio', 'PT()']:
        assert old not in source
    signature = inspect.signature(chi_sq.chi_square)
    assert list(signature.parameters) == ['data', 'print_out', 'print_port', 'print_table', 'rKeys', 'cKeys']
    assert [p.default for p in list(signature.parameters.values())[1:]] == [True, print, False, None, None]
    assert 'ratio = sum(cnts) * 1e9' in inspect.getsource(chi_square_reports.chi_square_fit)
