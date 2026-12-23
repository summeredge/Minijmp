"""G10 的固定迁移前文本、原值及真实导出契约。"""
import json
import math
import ast
from pathlib import Path

import numpy as np
import pytest
from matplotlib.figure import Figure
from openpyxl import load_workbook
from PIL import Image

import dist_fit
import linear_fit
import linear_plot
import nonpara_cor
import ortho_fit
import Residual
import utilities

X = [1., 2., 4., 5., 7., 8.]
Y = [2., 4., 3., 8., 6., 10.]
DATA = [1., 2., 3., 4., 2., 12., 3., 12., 3., 2., 40., 3., 2.]
FIXTURE = Path(__file__).parent / 'fixtures' / 'g10_before.json'


def reports():
    cases = {
        'ols': lambda p: linear_fit.linear_fit(X, Y, print_port=p),
        'lack': lambda p: linear_fit.linear_fit([1, 1, 2, 2, 3, 3], Y, print_port=p),
        'perfect': lambda p: linear_fit.linear_fit(X, [2*x+1 for x in X], print_port=p),
        'ortho': lambda p: ortho_fit.orthogonal_fit(X, Y, print_residual=True, print_port=p),
        'residual_only': lambda p: ortho_fit.orthogonal_fit(X, Y, print_out=False, print_residual=True, print_port=p),
        'pearson': lambda p: utilities.pearson_correlation(X, Y, print_port=p),
        'normality': lambda p: utilities.norm_test(Y, print_out=True, print_port=p),
        'resid': lambda p: Residual.resid_test(Y, X, axs=Figure().subplots(2, 2), print_out=True, print_port=p),
        'fitted_resid': lambda p: Residual.linear_fit_resid_test(X, Y, axs=Figure().subplots(2, 2), print_out=True, print_port=p),
        'compare': lambda p: dist_fit.compare_dist(DATA, print_port=p),
        'nonfinite': lambda p: dist_fit.print_table('特殊', ['小值', '大值', '缺失', '无穷'],
            [1e-80, 1e80, np.nan, np.inf], [np.nan, np.inf, -np.inf], .3, 1e-100, print_port=p),
    }
    for name in ('fit_norm', 'fit_t', 'fit_gamma', 'fit_lognorm', 'fit_expon', 'fit_weibull'):
        cases[name] = lambda p, name=name: getattr(dist_fit, name)(DATA, print_port=p)
    for name in ('spearman', 'kendall', 'hoeffding'):
        func = getattr(nonpara_cor, name)
        cases[name] = lambda p, func=func: func(X, Y, print_out=True, print_port=p)
        cases[name+'_matrix'] = lambda p, func=func, name=name: nonpara_cor.rank_correlation_matrix(
            [X, Y], ['温度', '压力'], func, name=name, print_port=p)
    for name in ('multi_fit', 'multi_fit_orig'):
        cases[name] = lambda p, name=name: getattr(linear_plot, name)(
            [X, Y], ['温度', '压力'], print_out=True, print_port=p,
            **({'ax': Figure().subplots(), 'fig': Figure()} if name == 'multi_fit' else
               {'axs': Figure().subplots(1, 1, squeeze=False), 'fig': Figure()}))
    return cases


@pytest.mark.parametrize('name', list(reports()))
def test_text_values_and_real_exports(name, tmp_path):
    from stat_table import StatTable, export_excel, export_png
    outputs = []
    result = reports()[name](outputs.append)
    if name == 'perfect':
        expected = np.array([2*x+1 for x in X], dtype=float)
        fitted = result['intercept'] + result['slope']*np.asarray(X)
        np.testing.assert_allclose(fitted, expected, rtol=0, atol=1e-14)
        np.testing.assert_allclose(result['Residual'], expected-fitted, rtol=0, atol=1e-12)
        np.testing.assert_allclose(result['Residual'], 0, rtol=0, atol=1e-12)
        normality = next(o for o in outputs if isinstance(o, StatTable)
                         and '检验方法' in o.headers)
        assert all(value == '*' for row in normality.display for value in row[1:])
    assert '\n'.join(outputs) == json.loads(FIXTURE.read_text(encoding='utf-8'))[name]
    tables = [o for o in outputs if isinstance(o, StatTable)]
    assert tables, name
    if name == 'ols':
        assert tables[0].values[0] == [result[k] for k in
            ['N', 'R Square', 'R Square Adj', 'Root MSE', 'Mean of Response']]
        for row, keys in zip(tables[1].values, [
                ['intercept', 'Std Error Int.', 't int.', 'p int.'],
                ['slope', 'Std Error Slope', 't slope', 'p slope']]):
            assert row[1:] == [result[k] for k in keys]
    elif name in ('ortho', 'residual_only'):
        for i, row in enumerate(tables[-1].values):
            assert row == [i+1, X[i], result['Fitted X'][i], Y[i], result['Fitted Y'][i],
                           result['Residuals'][i], result['St Resid'][i]]
    elif name.startswith('fit_'):
        parameters = list(result['fits'])
        if name == 'fit_lognorm':
            parameters[0] = math.log(parameters[0])
        assert [row[1] for row in tables[0].values] == parameters
        offset = 2 if name in ('fit_norm', 'fit_lognorm') else 0
        if offset:
            assert [row[0] for row in tables[1].values] == ['mu', 'sigma']
            assert [row[0] for row in tables[2].values] == [5, 50, 95]
        assert tables[1 + offset].values == [list(result['ABL'])]
    elif name == 'compare':
        assert tables[-1].values == [[r[0], r[1][1], r[-1], r[1][2], r[1][0]] for r in result]
    for index, table in enumerate(tables):
        assert len(table.values) == len(table.display)
        xlsx = tmp_path / f'{index}.xlsx'
        png = tmp_path / f'{index}.png'
        export_excel(table, xlsx)
        export_png(table, png)
        book = load_workbook(xlsx)
        sheet = book.active
        assert sheet.max_row == len(table.values)+2
        assert sheet.max_column == len(table.headers)
        if name == 'perfect' and '检验方法' in table.headers:
            exported = [[sheet.cell(r, c).value for c in range(1, len(table.headers)+1)]
                        for r in range(3, 3+len(table.values))]
            assert exported == table.display
        for r, row in enumerate(table.values, 3):
            for c, raw in enumerate(row, 1):
                cell = sheet.cell(r, c)
                if isinstance(raw, (int, float, np.number)) and math.isfinite(raw):
                    assert cell.data_type == 'n'
                    assert cell.value == pytest.approx(raw, rel=1e-14, abs=0)
                    assert cell.number_format == table.number_formats[c-1]
                else:
                    assert cell.value == table.display[r-3][c-1]
        book.close()
        with Image.open(png) as image:
            assert image.height == 72+36*(len(table.values)+1)
            assert image.crop((0, image.height-45, image.width, image.height)).getextrema() != ((255, 255),)*3
            image.load()


def test_g8_scientific_format_and_special_text_are_preserved(tmp_path):
    from stat_table import StatTable, export_excel
    table = StatTable(title='精度', headers=['变量', '极小 p 值'],
        values=[['=温度', 1.234567890123456e-100], ['缺失', None], ['标记', '< 1e-100']],
        display=[['=温度', '1.235e-100'], ['缺失', '*'], ['标记', '< 1e-100']],
        number_formats=['General', '0.000E+00'])
    export_excel(table, tmp_path / 'science.xlsx')
    book = load_workbook(tmp_path / 'science.xlsx')
    sheet = book.active
    assert sheet['A3'].data_type == 's' and sheet['A3'].value == '=温度'
    assert sheet['B3'].value == pytest.approx(1.234567890123456e-100, rel=1e-14, abs=0)
    assert sheet['B3'].number_format == '0.000E+00'
    assert sheet['B4'].value == '*' and sheet['B5'].value == '< 1e-100'
    book.close()


def test_long_residual_export_contains_last_observation(tmp_path):
    from stat_table import StatTable, export_excel, export_png
    x = np.arange(1., 101.)
    y = 2*x+np.sin(x)
    outputs = []
    result = ortho_fit.orthogonal_fit(x, y, print_residual=True, print_port=outputs.append)
    table = [o for o in outputs if isinstance(o, StatTable)][-1]
    export_excel(table, tmp_path / 'residuals.xlsx')
    book = load_workbook(tmp_path / 'residuals.xlsx')
    assert book.active.max_row == 102 and book.active.max_column == 7
    assert book.active['A102'].value == 100
    assert book.active['G102'].value == pytest.approx(result['St Resid'][-1], rel=1e-14)
    book.close()
    export_png(table, tmp_path / 'residuals.png')
    with Image.open(tmp_path / 'residuals.png') as image:
        assert image.height == 3708
        assert image.crop((0, 3660, image.width, 3708)).getextrema() != ((255, 255),)*3
        image.load()


@pytest.mark.parametrize('filename,names', [
    ('linear_fit.py', ['linear_fit']), ('ortho_fit.py', ['orthogonal_fit']),
    ('nonpara_cor.py', ['print_correlation']), ('dist_fit.py', ['print_table', 'compare_dist']),
    ('nonpara_cor.py', ['rank_correlation_matrix']),
    ('linear_plot.py', ['multi_fit', 'multi_fit_orig']),
    ('utilities.py', ['pearson_correlation', 'norm_test']),
])
def test_scoped_report_ports_do_not_stringify_tables(filename, names):
    source = (Path(__file__).parents[1] / 'code' / filename).read_text(encoding='utf-8')
    for function in ast.parse(source).body:
        if not isinstance(function, ast.FunctionDef) or function.name not in names:
            continue
        ports = [call for call in ast.walk(function) if isinstance(call, ast.Call)
                 and isinstance(call.func, ast.Name) and call.func.id in ('print', 'print_port')]
        assert any(isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                   and arg.func.id == 'StatTable' for call in ports for arg in call.args)
        assert not any(isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                       and arg.func.id == 'str' for call in ports for arg in call.args)
