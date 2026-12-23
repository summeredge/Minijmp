"""G12：遗漏的区间报告及全部迁移模块在混合报告中的契约。"""
import ast
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook
from PIL import Image

import stat_table
import utilities
from stat_table import StatTable
from test_g3_computation_contracts import computation_dump
from source_baselines import (assert_remediated_statistics_source, read_source_baseline,
                              normalize_deferred_imports)

ROOT = Path(__file__).resolve().parents[1]
BASE = 'c0c2c2aa316e7e0f236e551bf4cd2f60f2e30df3'
DATA = [1.123456789, 2., 3., 5., 7., 9.]


@pytest.fixture(scope='module')
def before():
    source = read_source_baseline(BASE, 'code/utilities.py')
    module = ModuleType('g12_before_utilities')
    exec(compile(source, '<G12-before:utilities>', 'exec'), module.__dict__)
    return module


@pytest.mark.parametrize('alpha', [.05, .1])
@pytest.mark.parametrize('scale', [1., 1e-80, 1e80])
def test_interval_report_keeps_txt_computation_and_exports(before, alpha, scale, tmp_path):
    data = [value * scale for value in DATA]
    old, lines = [], []
    expected = before.mean_std_CIs(data, alpha=alpha, print_out=True, print_port=old.append)
    result = utilities.mean_std_CIs(data, alpha=alpha, print_out=True, print_port=lines.append)
    assert result == expected
    assert '\n'.join(lines) == '\n'.join(old)
    tables = [line for line in lines if isinstance(line, StatTable)]
    assert len(tables) == 1
    table = tables[0]
    assert table.title == '置信区间'
    for row, key, point in zip(table.values, ['mean', 'std'],
                               [np.mean(data), np.std(data, ddof=1)]):
        assert row[1] == pytest.approx(point, rel=1e-14, abs=0)
        assert row[2:] == [*result[key+' 2side'], *result[key+' 1side']]
    silent = []
    assert utilities.mean_std_CIs(data, alpha=alpha, print_port=silent.append) == expected
    assert silent == []
    excel, png = tmp_path/'区间.xlsx', tmp_path/'区间.png'
    stat_table.export_excel(table, excel)
    stat_table.export_png(table, png)
    book = load_workbook(excel)
    assert book.active['A1'].value == table.title
    assert [cell.value for cell in book.active[2]] == table.headers
    assert book.active.max_row == 4 and book.active.max_column == 6
    for r, row in enumerate(table.values, 3):
        for c, raw in enumerate(row[1:], 2):
            cell = book.active.cell(r, c)
            assert cell.data_type == 'n'
            assert cell.value == pytest.approx(raw, rel=1e-14, abs=0)
            assert cell.number_format == table.number_formats[c-1]
    book.close()
    with Image.open(png) as image:
        assert image.height == 180
        assert image.crop((0, 132, image.width, 162)).getextrema() != ((255, 255),)*3


def test_utilities_interval_computation_and_reviewed_source():
    from source_baselines import normalize_f2_f3_approved
    old = read_source_baseline(BASE, 'code/utilities.py')
    current = (ROOT/'code/utilities.py').read_text(encoding='utf-8')
    current_tree, old_tree = ast.parse(current), ast.parse(old)
    normalize_f2_f3_approved(current_tree, 'utilities.py', old_tree)
    deferred = ast.unparse(normalize_deferred_imports(current_tree, old_tree))
    assert computation_dump(deferred, 'mean_std_CIs') == computation_dump(old, 'mean_std_CIs')
    assert_remediated_statistics_source('utilities.py', current)


@pytest.mark.parametrize('before,after', [
    ('[1.231,', '[1.232,'),
    ('[1.414,', '[1.415,'),
    ('return data[k - 1][n - 2]', 'return data[k - 1][n - 1]'),
])
def test_utilities_freezes_reject_unapproved_d2_changes(monkeypatch, before, after):
    from test_g11_quality_tables import test_plot_dialog_and_statistical_dependencies_unchanged
    read = Path.read_text
    target = ROOT / 'code/utilities.py'
    source = read(target, encoding='utf-8')
    assert source.count(before) == 1
    monkeypatch.setattr(Path, 'read_text', lambda path, *args, **kwargs:
                        source.replace(before, after) if path == target else read(path, *args, **kwargs))
    for guard in (test_utilities_interval_computation_and_reviewed_source,
                  test_plot_dialog_and_statistical_dependencies_unchanged):
        with pytest.raises(AssertionError):
            guard()


def mixed_reports():
    from test_g7_tables import reports as describe_reports
    from test_g9_tables import report as hypothesis_report
    from test_g10_tables import reports as model_reports
    from test_g11_quality_tables import report as quality_report
    lines = ['混合统计报告：中文 μ、ρ、α 与 =标签'] + describe_reports()
    utilities.mean_std_CIs(DATA, print_out=True, print_port=lines.append)
    for case in ['t', 'prop1', 'sd', 'contingency', 'gof_summary', 'one', 'two_inter', 'ti']:
        lines.extend(hypothesis_report(case))
    models = model_reports()
    for case in ['ols', 'ortho', 'normality', 'pearson', 'resid', 'compare', 'spearman',
                 'kendall', 'hoeffding', 'spearman_matrix', 'multi_fit', 'multi_fit_orig']:
        models[case](lines.append)
    for case in [('direct', 'emp', True, True), ('nested', None),
                 ('cpk', True, 'unbalanced', True), ('spc', 'NP')]:
        lines.extend(quality_report(case)[1])
    # 保留有边框的普通字符串及错误消息，不推断为可导出统计表。
    lines.extend(['\n+---+\n| 纯文本 |\n+---+', 'ERROR：输入无效', '报告结束'])
    return lines


@pytest.mark.parametrize('failure', [None, 'write', 'replace'])
def test_export_png_is_atomic_and_closes_image(tmp_path, monkeypatch, failure):
    import worksheet_core.table_export as output_util

    target = tmp_path / '报告.png'
    if failure:
        target.write_bytes(b'ORIGINAL REPORT')
    original_new = Image.new
    images = []

    def track_new(*args, **kwargs):
        image = original_new(*args, **kwargs)
        images.append(image)
        return image

    monkeypatch.setattr(Image, 'new', track_new)
    if failure == 'write':
        def partial_save(image, filename, *args, **kwargs):
            Path(filename).write_bytes(b'NEW PARTIAL')
            raise OSError('disk write failed')
        monkeypatch.setattr(Image.Image, 'save', partial_save)
    elif failure == 'replace':
        def fail_replace(source, destination):
            raise OSError('replace failed')
        monkeypatch.setattr(output_util.os, 'replace', fail_replace)

    table = StatTable(headers=['指标'], values=[[1.25]])
    if failure:
        with pytest.raises(OSError):
            stat_table.export_png(table, target)
        assert target.read_bytes() == b'ORIGINAL REPORT'
    else:
        stat_table.export_png(table, target)
        with Image.open(target) as image:
            image.verify()
    assert len(images) == 1
    with pytest.raises(ValueError, match='closed image'):
        images[0].getpixel((0, 0))
    assert list(tmp_path.iterdir()) == [target]
