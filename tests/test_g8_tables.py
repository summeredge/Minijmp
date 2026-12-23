"""G8：公共接口、真实 Tk 布局和 G7 文本/导出契约。"""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from openpyxl import load_workbook
from PIL import Image
from prettytable import PrettyTable

import describe as description
import stat_table
from stat_table import StatTable, export_excel, export_png


CASES = ['function', 'multiple', 'supplemental', 'percentiles']


def test_public_interface_and_legacy_text(capsys):
    legacy = PrettyTable(['变量', '比例'])
    legacy.add_row(['温度', '12.3%'])
    table = StatTable(legacy, '中文标题', ['变量', '比例'], [['温度', .123]],
                      display=[['温度', '12.3%']], number_formats=['General', '0.0%'])
    assert isinstance(table, str)
    assert str(table) == str(legacy)
    assert table.values == [['温度', .123]]
    assert table.display == [['温度', '12.3%']]
    print(table)
    assert capsys.readouterr().out == str(legacy) + '\n'
    automatic = StatTable(title='自动表', headers=['变量', '均值'], values=[['压力', -1.23456]])
    assert '-1.235' in str(automatic) and '压力' in str(automatic)


@pytest.mark.parametrize('kwargs', [
    {'headers': []},
    {'headers': '甲乙'},
    {'title': None},
    {'values': [[1]]},
    {'values': [[1, 2, 3]]},
    {'values': ['ab']},
    {'display': []},
    {'display': [['缺一列']]},
    {'display': ['ab']},
    {'display': [[1, 2]]},
    {'display': [['a', 'b'], ['c', 'd']]},
    {'number_formats': ['0']},
    {'number_formats': '00'},
    {'number_formats': ['', '0']},
])
def test_public_interface_rejects_truncated_data(kwargs):
    arguments = dict(title='错误数据', headers=['甲', '乙'], values=[[1, 2]])
    arguments.update(kwargs)
    with pytest.raises((ValueError, TypeError)):
        StatTable(**arguments)


def test_custom_excel_format_and_complete_png(tmp_path):
    table = StatTable(title='完整导出', headers=['变量', '比例', 'N'],
        values=[['中文', .12345678, 12]], display=[['中文', '12.35%', '12']],
        number_formats=['General', '0.00%', '0'])
    export_excel(table, tmp_path / '格式.xlsx')
    book = load_workbook(tmp_path / '格式.xlsx')
    assert book.active['B3'].value == .12345678
    assert book.active['B3'].data_type == 'n'
    assert book.active['B3'].number_format == '0.00%'
    assert book.active['C3'].number_format == '0'
    book.close()
    # 最后一个单元格也必须参与绘制，不能受 GUI 视口裁切。
    table = StatTable(title='完整导出', headers=['变量', '末列'],
                      values=[['', ''] for _ in range(99)] + [['', '最后单元格']])
    export_png(table, tmp_path / '长表.png')
    with Image.open(tmp_path / '长表.png') as image:
        assert image.height == 3708
        assert image.crop((0, 60 + 36 * 100, image.width, 60 + 36 * 101)).getextrema() != ((255, 255),) * 3


def report(case):
    lines = []
    data = [-5, None, -2, 4, 7]
    result = description.describe(data)
    if case == 'function':
        description.describe(data, print_out=True, print_port=lines.append)
    elif case == 'multiple':
        description.print_descriptive({'温度': result, '压力': description.describe([1, 3, 8])},
                                      print_port=lines.append, missing={'温度': 1, '压力': 0})
    elif case == 'supplemental':
        description.print_descriptive({'温度': result}, print_port=lines.append,
                                      selected=['Variance', 'Sum', 'N of Mode'])
    elif case == 'percentiles':
        description.print_percentiles([100, 50, 0], [7, 1, -5], print_port=lines.append)
    else:
        raise KeyError(case)
    return lines


@pytest.mark.parametrize('case', CASES)
def test_native_descriptive_report_matches_reviewed_text(case):
    expected = json.loads((Path(__file__).parent / 'fixtures/g8_g7_text.json').read_text(encoding='utf-8'))
    lines = report(case)
    assert lines and any(isinstance(item, StatTable) for item in lines)
    assert '\n'.join(map(str, lines)) + '\n' == expected[case]
