"""Statistical table serialization, limits and bounded bitmap export."""
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock
import weakref

import pytest
from openpyxl import load_workbook
from PIL import Image
from prettytable import PrettyTable

import stat_table
from stat_table import StatTable


def report(rows=100, columns=7, **kwargs):
    return StatTable(title='公共渲染 μ', headers=['变量'] + [f'列{c}' for c in range(1, columns)],
                     values=[[f'样本{r+1}'] + [r+c/7 for c in range(1, columns)]
                             for r in range(rows)], **kwargs)


def test_wide_png_guard_before_allocation(tmp_path, monkeypatch):
    table = StatTable('兼容文本', '宽表', ['变量', '宽列'], [['行', 'W'*10000]])
    allocate = Mock(side_effect=AssertionError('不得分配超大位图'))
    monkeypatch.setattr(Image, 'new', allocate)
    with pytest.raises(ValueError, match='Excel'):
        stat_table.export_png(table, tmp_path / '宽.png')
    allocate.assert_not_called()


def test_png_pixel_budget_before_allocation(tmp_path, monkeypatch):
    table = report(100, 100)
    allocate = Mock(side_effect=AssertionError('不得分配超大位图'))
    monkeypatch.setattr(Image, 'new', allocate)
    with pytest.raises(ValueError, match='MiB.*Excel'):
        stat_table.export_png(table, tmp_path / '面积.png')
    allocate.assert_not_called()


def test_stat_table_string_legacy_generators_and_snapshot():
    original = [['中文', .123456789012345]]
    legacy = PrettyTable(['变量', '比例'])
    legacy.add_row(['中文', '12.35%'])
    table = StatTable(legacy, '旧调用', iter(['变量', '比例']), (r for r in original),
                      display=(r for r in [['中文', '12.35%']]),
                      number_formats=['General', '0.00%'])
    assert isinstance(table, str) and str(table) == str(legacy)
    original[0][1] = 0
    assert table.values == [['中文', .123456789012345]]
    assert table.display == [['中文', '12.35%']]
    baseline = Path(__file__).resolve().parent / 'fixtures/g14_before/stat_table.py'
    namespace = {'__name__': 'g14_baseline'}
    exec(compile(baseline.read_bytes(), str(baseline), 'exec'), namespace)
    before = namespace['StatTable'](title='公共渲染 μ', headers=['变量', '列1'],
                                    values=[['样本1', 1/7]])
    assert report(1, 2) == before
