"""G2 的报告入口、列对应、原始数值和文本窗口回归。"""
import ast
import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from scipy import stats
from statsmodels.stats.diagnostic import normal_ad
from wcwidth import wcswidth

import describe as description
import linear_plot
import nonpara_cor
import utilities


DATA = [1., 2., 4., 5., 7., 8.]
OTHER = [2., 4., 3., 8., 6., 10.]
ROOT = Path(__file__).resolve().parents[1]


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


def test_describe_core_supplement_and_custom_percentiles(monkeypatch):
    tables = capture_tables(monkeypatch, description)
    lines = []
    result = description.describe([1, 'bad', None, np.nan, 2, 4, 5],
        print_out=True, print_port=lines.append, percentiles=[90, 33, 0])
    assert tables[0].field_names == ['变量', 'N', 'N*', '均值', '均值标准误',
        '标准差', '最小值', 'Q1', '中位数', 'Q3', '最大值']
    assert tables[0].rows[0] == ['数据', '4', 3, '3.000',
        utilities.format_stat(result['SEM']), utilities.format_stat(result['stdev']),
        '1.000', utilities.format_stat(result['Q1']), '3.000',
        utilities.format_stat(result['Q3']), '5.000']
    assert tables[1].field_names == ['变量', '方差', '变异系数 (%)', '总和',
        '极差', '四分位距', '偏度', '峰度', '众数', '众数频数']
    assert tables[2].rows == [['90.00%', utilities.format_stat(result['quantiles'][0])],
        ['33.00%', utilities.format_stat(result['quantiles'][1])], ['0.00%', '1.000']]
    assert result['mean'] == np.mean([1, 2, 4, 5])
    assert result['stdev'] == np.std([1, 2, 4, 5], ddof=1)
    assert result['quantiles'] == utilities.quantiles([1, 2, 4, 5], percentiles=[90, 33, 0])
    for table in tables:
        assert all(table.align[name] == 'r' for name in table.field_names if name != '变量')
        assert len({wcswidth(line) for line in str(table).splitlines()}) == 1


def test_generator_has_no_invented_missing_count(monkeypatch):
    tables = capture_tables(monkeypatch, description)
    result = description.describe((x for x in [1, 'bad', 3, 4]), print_out=True,
                                  print_port=lambda line: None)
    assert result['N'] == 3
    assert 'N*' not in tables[0].field_names


def test_normality_keeps_small_sample_warning_and_missing_marker():
    lines = []
    # STA-07: any two distinct observations standardize to ±1/sqrt(2);
    # reject both calibrations explicitly instead of relying on a SciPy warning.
    result = utilities.norm_test([1., 2.], print_out=True, print_port=lines.append)
    assert all(np.isnan(value) for value in result.values())
    assert '正态性检验至少需要 3 个有效观测。' in lines
    assert '| Shapiro-Wilk' in '\n'.join(lines) and '*' in '\n'.join(lines)


def test_constant_sample_normality_tests_are_unavailable():
    lines = []
    result = utilities.norm_test([5.] * 6, print_out=True,
                                 print_port=lines.append)
    table = next(block for block in lines
                 if getattr(block, 'title', None) == '正态性检验')
    assert all(np.isnan(value) for value in result.values())
    assert all(np.isnan(value) for row in table.values for value in row[1:])
    assert table.display == [['Shapiro-Wilk', '*', '*'],
                             ['Anderson-Darling', '*', '*']]
    assert '样本无变异，正态性检验不可计算。' in lines


@pytest.mark.parametrize('method,reference', [(nonpara_cor.spearman, stats.spearmanr),
                                             (nonpara_cor.kendall, stats.kendalltau)])
def test_rank_single_reports_keep_raw_coefficients_and_p_values(monkeypatch, method, reference):
    tables = capture_tables(monkeypatch, nonpara_cor)
    lines = []
    result = method(DATA, OTHER, print_out=True, print_port=lines.append)
    assert result['cor'] == reference(DATA, OTHER).statistic
    assert result['p'] == reference(DATA, OTHER).pvalue
    assert tables[0].field_names == ['变量组合', '方法', 'N', '相关系数', 'p 值']
    assert tables[0].rows[0][2:] == [6, utilities.format_stat(result['cor']), utilities.format_stat(result['p'])]
    assert '不等同于变量独立' in '\n'.join(lines)


def test_pearson_and_hoeffding_single_reports_keep_additional_metrics(monkeypatch):
    tables = capture_tables(monkeypatch, utilities)
    lines = []
    result = utilities.pearson_correlation(DATA, OTHER, print_port=lines.append)
    assert result['r'] == pytest.approx(stats.pearsonr(DATA, OTHER).statistic)
    assert tables[0].rows[0][2:] == [6, utilities.format_stat(result['r']), utilities.format_stat(result['p'])]
    assert tables[1].rows == [[utilities.format_stat(result[key]) for key in ['cov', 'r_l', 'r_u']]]
    tables = capture_tables(monkeypatch, nonpara_cor)
    result = nonpara_cor.hoeffding(DATA, OTHER, print_out=True, print_port=lines.append)
    assert result['cor'] == nonpara_cor.hoeffd_example(DATA, OTHER)
    assert result['p'] == nonpara_cor.phoeffd(result['cor'], len(DATA))
    assert tables[0].rows[0][1] == "Hoeffding's D"
    assert 'H0：两变量独立' in '\n'.join(lines)


@pytest.mark.parametrize('function', [linear_plot.multi_fit, linear_plot.multi_fit_orig])
def test_both_pearson_matrix_implementations_preserve_cell_mapping(monkeypatch, function):
    tables = capture_tables(monkeypatch, linear_plot)
    data = [DATA, OTHER, [4., 5., 1., 8., 9., 7.]]
    labels = ['温度', '压力', '流量']
    figure = Figure()
    options = {'fig': figure, 'ellipse': False, 'print_out': True, 'print_port': lambda line: None}
    options.update({'ax': figure.subplots()} if function is linear_plot.multi_fit
                   else {'axs': figure.subplots(2, 2)})
    result = function(data, labels, **options)
    for row in range(3):
        assert tables[0].rows[row][0] == labels[row]
        for column in range(3):
            expected = utilities.pearson_correlation(data[column], data[row], print_out=False)
            assert result['pearson'][row][column] == expected
            assert tables[0].rows[row][column+1] == utilities.format_stat(expected['r'])
            assert tables[1].rows[row][column+1] == utilities.format_stat(expected['p'])
    assert tables[0].field_names == ['\\'] + labels
    assert all(tables[0].align[label] == 'r' for label in labels)


@pytest.mark.parametrize('filename,function,old', [
    ('describe.py', 'describe', 'Descriptive Statistics'),
    ('utilities.py', 'norm_test', 'Normality Test'),
    ('utilities.py', 'pearson_correlation', 'Correlation coefficient:'),
    ('linear_plot.py', 'multi_fit', 'Pearson correlation coefficient'),
    ('linear_plot.py', 'multi_fit_orig', 'Pearson correlation coefficient'),
])
def test_replaced_legacy_output_is_absent_in_each_function(filename, function, old):
    source = (ROOT / 'code' / filename).read_text(encoding='utf-8')
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == function)
    assert old not in ast.get_source_segment(source, node)


@pytest.mark.parametrize('value,expected', [(None, '*'), (np.nan, '*'), (-1.25, '-1.250'), (0, '0.000')])
def test_missing_statistic_format(value, expected):
    assert utilities.format_stat(value) == expected


@pytest.mark.parametrize('method', [nonpara_cor.spearman, nonpara_cor.kendall, nonpara_cor.hoeffding])
def test_rank_and_hoeffding_matrices_preserve_method_and_variable_mapping(monkeypatch, method):
    tables = capture_tables(monkeypatch, nonpara_cor)
    lines = []
    nonpara_cor.rank_correlation_matrix([DATA, OTHER], ['温度', '压力'], method,
        name=method.__name__, print_port=lines.append)
    for row, y in enumerate([DATA, OTHER]):
        for column, x in enumerate([DATA, OTHER]):
            expected = method(x, y)
            assert tables[0].rows[row][column+1] == utilities.format_stat(expected['cor'])
            assert tables[1].rows[row][column+1] == utilities.format_stat(expected['p'])
    assert method.__name__ in lines[0] and 'p 值矩阵' in lines[2]
