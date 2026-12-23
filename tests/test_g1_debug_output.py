"""G1 收尾：具体统计执行路径的调试输出和原有报告契约。"""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from scipy import stats

import control_chart
from control_chart import x_mR
from describe import describe


ROOT = Path(__file__).resolve().parents[1]


def variable(value):
    return SimpleNamespace(get=lambda: value)


@pytest.mark.parametrize('mr,ranges,d2,d3', [
    (2, [np.nan, 2, 1, 3], 1.128, .8525),
    (3, [np.nan, np.nan, 2, 3], 1.693, .8884),
])
@pytest.mark.parametrize('sigma', [None, 1])
def test_x_mr_keeps_complete_data_structure_without_debug_parameters(mr, ranges, d2, d3, sigma, capsys):
    data = [1, 3, 2, 5]
    result = x_mR(data, mr, sigma=sigma)
    rbar = np.nanmean(ranges)
    deviation = rbar/d2 if sigma is None else sigma
    expected = {'Y1': data, 'Y2': ranges, 'bar1': 2.75,
        'ucl1': 2.75+3*deviation, 'lcl1': 2.75-3*deviation,
        'bar2': rbar if sigma is None else d2*sigma, 'ucl2': d2*deviation+3*deviation*d3,
        'lcl2': max(0, d2*deviation-3*deviation*d3), 'n': 2,
        'X': [0, 1, 2, 3], 'ylabel1': 'Individual Values',
        'ylabel2': f'Moving Range (n={mr})'}
    assert result.keys() == expected.keys()
    for key, value in expected.items():
        if isinstance(value, str):
            assert result[key] == value
        else:
            np.testing.assert_allclose(result[key], value, equal_nan=True)
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('filename,owner,function,old_pattern', [
    ('control_chart.py', None, 'x_mR', 'print("mr", mr)'),
])
def test_each_named_function_and_each_duplicate_has_no_direct_debug_print(filename, owner, function, old_pattern):
    source = (ROOT/'code'/filename).read_text(encoding='utf-8')
    assert old_pattern not in source
    scope = ast.parse(source)
    if owner is not None:
        scope = next(node for node in scope.body if isinstance(node, ast.ClassDef) and node.name == owner)
    method = next(node for node in scope.body if isinstance(node, ast.FunctionDef) and node.name == function)
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and node.func.id == 'print' for node in ast.walk(method))


@pytest.mark.parametrize('filename', ['chi_sq.py', 'linear_fit.py', 'nonpara_cor.py',
    'proportion_test.py', 't_test.py', 'utilities.py'])
def test_g1_files_keep_consistent_line_endings(filename):
    # Windows Git 的 core.autocrlf 会把仓库 LF 检出为 CRLF；禁止混合换行。
    raw = (ROOT/'code'/filename).read_bytes()
    assert b'\r' not in raw.replace(b'\r\n', b'')
    assert b'\r\n' not in raw or raw.count(b'\r\n') == raw.count(b'\n')
