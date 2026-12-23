from describe import describe
from stat_table import StatTable

def test_structured_fallback():
    lines = []
    describe([-2, 1, None, 4], print_out=True, print_port=lines.append)
    tables = [line for line in lines if isinstance(line, StatTable)]
    assert len(tables) == 3
    assert tables[0].values[0][1:3] == [3, 1]
    assert tables[0].display[0][3] == '1.000'
    assert '|' in str(tables[0])
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from openpyxl import load_workbook
from PIL import Image
import stat_table
import describe as description


def reports():
    lines = []
    description.describe([-5, None, -2, 4, 7], print_out=True, print_port=lines.append)
    return lines


def test_real_exports(tmp_path):
    for i, table in enumerate(x for x in reports() if isinstance(x, StatTable)):
        excel = tmp_path / f'中文{i}.xlsx'
        png = tmp_path / f'中文{i}.png'
        stat_table.export_excel(table, excel)
        stat_table.export_png(table, png)
        book = load_workbook(excel)
        sheet = book.active
        assert sheet.cell(1,1).value == table.title
        assert [c.value for c in sheet[2]] == table.headers
        for r, row in enumerate(table.values, 3):
            for c, value in enumerate(row, 1):
                actual = sheet.cell(r,c)
                if isinstance(value, (int,float)) and value == value:
                    assert actual.value == pytest.approx(value)
                    assert actual.data_type == 'n'
                else:
                    assert actual.value == table.display[r-3][c-1]
        book.close()
        with Image.open(png) as image:
            assert image.format == 'PNG'
            assert image.height == 72+36*(len(table.values)+1)
            assert image.getbbox()


def test_source_scope_and_no_ascii_parser():
    root=Path(__file__).resolve().parents[1]
    tree=ast.parse((root/'code/describe.py').read_text(encoding='utf-8'))
    assert sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='StatTable'
               for n in ast.walk(tree)) == 2
    for filename in ('describe.py',):
        source=(root/'code'/filename).read_text(encoding='utf-8')
        assert 're.findall' not in source
    assert 'Text.get' not in (root/'code/stat_table.py').read_text(encoding='utf-8')


def test_display_missing_precision():
    assert stat_table.display_value(None,'均值') == '*'
    assert stat_table.display_value(float('inf'),'均值') == '*'
    assert stat_table.display_value(-1.23456,'均值') == '-1.235'
    assert stat_table.display_value(2,'N*') == '2'
