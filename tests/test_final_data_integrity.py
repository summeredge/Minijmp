"""Reproducible DATA-01–12 cases from the V2 final audit, through the desktop workspace."""
from datetime import datetime

import numpy as np
import openpyxl
import pandas as pd
import pytest

from workspace_api import Workspace


A, B = 2**53 + 1, 2**53 + 3


def sheet(**columns):
    ws = Workspace()
    ws._add({'A': pd.DataFrame(columns)})
    return ws


def reopen(ws, tmp_path, name='A'):
    path = tmp_path / 'output.dexpl'
    ws.save_project(path, active_sheet=name, validate_designs=True)
    restored = Workspace()
    restored.open_project(path)
    pd.testing.assert_frame_equal(restored._frame(name), ws._frame(name), check_exact=True)
    return restored


def report_mean(ws, column):
    report = ws.analyze('A', 'describe', [column], remember=True)['report']
    table = next(b for b in report if b['kind'] == 'table')
    return table['rows'][0][table['headers'].index('均值')]


def test_one_shot_propagates_to_linked_formula_and_report(tmp_path):
    ws = sheet(X=[1, 2], Y=[10, 20])
    ws.define_formula('A', 0, 'Double', 'C1*2', True)
    ws.define_formula('A', 0, '', 'C2+1', False)
    assert ws.page('A') == [[11, 10, 22], [21, 20, 42]]
    assert not ws.formula_info('A')['items'][0]['stale']
    assert ws.edit_history('A') and ws.page('A')[0] == [1, 10, 2]
    assert ws.edit_history('A', redo=True)
    assert report_mean(ws, 2) == 32
    assert report_mean(reopen(ws, tmp_path), 2) == 32


@pytest.mark.parametrize('one_shot', [False, True])
def test_recalculation_undo_restores_manual_staleness(tmp_path, one_shot):
    ws = sheet(X=[1, 2], Y=[10, 20])
    ws.define_formula('A', 0, 'Double', 'C1*2', True)
    ws.set_formula_auto('A', False)
    if one_shot:
        ws.define_formula('A', 0, '', 'C2+1', False)
    else:
        ws.edit_cell('A', 0, 0, '4')
    assert ws.formula_info('A')['items'][0]['stale']
    ws.recalculate_formulas('A')
    assert not ws.formula_info('A')['items'][0]['stale']
    assert ws.edit_history('A')
    assert ws._frame('A')['Double'].tolist() == [2, 4]
    assert ws.formula_info('A')['items'][0]['stale']
    restored = reopen(ws, tmp_path)
    assert restored.formula_info('A')['items'][0]['stale']
    restored.recalculate_formulas('A')
    assert ws.edit_history('A', redo=True)
    assert not ws.formula_info('A')['items'][0]['stale']
    assert report_mean(restored, 2) == report_mean(ws, 2) == (32 if one_shot else 6)


def test_exact_text_to_integer_with_gaps_and_decimals(tmp_path):
    values = [str(A), None, str(B), '1.0', '-4.97', '3e2', str(-(2**63)), str(2**63 - 1)]
    ws = sheet(ID=values)
    ws.convert_worksheet_columns('A', 'numeric', [0], mode='int', reject_invalid_numeric=True)
    for target in (ws, reopen(ws, tmp_path)):
        column = target._frame('A')['ID']
        assert str(column.dtype) == 'Int64' and pd.isna(column.iloc[1])
        assert list(map(int, column.dropna())) == [A, B, 1, -4, 300, -(2**63), 2**63 - 1]


@pytest.mark.parametrize('bad', ['-9223372036854775809', '9223372036854775808', '1e500', '错误'])
def test_integer_failure_rolls_back_whole_batch(bad):
    ws = sheet(ok=['2'], ID=[bad])
    with pytest.raises(ValueError, match='未修改任何列'):
        ws.convert_worksheet_columns('A', 'numeric', [0, 1], mode='int', reject_invalid_numeric=True)
    assert ws.page('A') == [['2', bad]] and not ws.edit_history('A')


def test_default_numeric_cleanup_preserves_exponents_and_units(tmp_path):
    ws = sheet(X=['1e3', '2.5E2', '5e+4'], Y=['-1.5e-2', '+1.2E-4 kg/h', '(£2.9)'])
    ws.convert_worksheet_columns('A', 'numeric', [0, 1], mode='float', reject_invalid_numeric=True)
    assert ws._frame('A').X.tolist() == [1000, 250, 50000]
    assert ws._frame('A').Y.tolist() == pytest.approx([-.015, .00012, -2.9])
    assert report_mean(reopen(ws, tmp_path), 0) == pytest.approx(51250 / 3)


def test_new_columns_never_overwrite_without_inplace(tmp_path):
    ws = sheet(index=[9011, 9012, 9013], X=[2, 4, 8], X_1=[998, 997, 996], Y=[7, 8, 9])
    before = ws._frame('A').copy()
    ws.worksheet_index('A', 'copy')
    ws.worksheet_index('A', 'copy')
    ws.worksheet_index('A', 'rename', 'Y')
    ws.worksheet_index('A', 'copy')
    for label in ('index_1', 'index_2', 'Y_1'):
        assert ws._frame('A')[label].tolist() == [0, 1, 2]
    for suffix in ('', '_1'):
        with pytest.raises(ValueError, match='已存在'):
            ws.transform_worksheet('A', 'window', 'mean', columns=[1], operation='shift', suffix=suffix)
    with pytest.raises(ValueError, match='已存在'):
        ws.transform_worksheet('A', 'row', 'mean', columns=[1, 2], output_name='Y')
    restored = reopen(ws, tmp_path)
    pd.testing.assert_frame_equal(restored._frame('A')[before.columns], before.rename_axis('Y'))
    ws.transform_worksheet('A', 'window', 'mean', columns=[1], operation='shift', inplace=True)
    assert [row[1] for row in ws.page('A')] == [None, 2, 4]


def write_book(path, sheets):
    book = openpyxl.Workbook()
    for i, (label, values) in enumerate(sheets.items()):
        page = book.create_sheet() if i else book.active
        page.title = label
        page.append(['Value', 'Seq'])
        for seq, value in enumerate(values):
            page.append([value, seq])
    book.save(path)


def test_excel_keeps_boolean_numeric_identity_in_both_orders(tmp_path):
    path = tmp_path / 'typed.xlsx'
    data = {'A': [1, 1, True, True, 'Z', 'Z', 0, False, None, '1'],
            'B': [True, True, 1, 1, 'Z', 'Z', False, 0, None, '1']}
    write_book(path, data)
    ws = Workspace()
    ws.import_file(path)
    for target in (ws, reopen(ws, tmp_path)):
        for name, items in data.items():
            for actual, expected in zip(target._frame(name).Value, items, strict=True):
                if expected is None:
                    assert pd.isna(actual)
                else:
                    assert type(actual) is type(expected) and actual == expected


def test_partial_transform_shift_and_fill_do_not_float_up_ids(tmp_path):
    ws = sheet(ID=[A, B, 10])
    ws.transform_worksheet('A', 'cells', 'divide', cells=(2, 0, 1, 1), constant=4)
    assert reopen(ws, tmp_path)._frame('A').ID.tolist() == [A, B, 2.5]
    assert ws.edit_history('A')
    ws.transform_worksheet('A', 'window', 'mean', columns=[0], operation='shift')
    moved = reopen(ws, tmp_path)._frame('A').ID_1
    assert pd.isna(moved.iloc[0]) and list(map(int, moved.iloc[1:])) == [A, B]
    ws = sheet(ID=pd.array([A, None, B], dtype='Int64'))
    ws.clean_dataset('A', method='interpolate')
    assert list(map(int, reopen(ws, tmp_path)._frame('A').ID)) == [A, A + 1, B]
    ws = sheet(ID=pd.array([A, None, B + 1], dtype='Int64'))
    with pytest.raises(ValueError, match='无损'):
        ws.clean_dataset('A', method='interpolate')
    assert not ws.edit_history('A')


@pytest.mark.parametrize('how, replace', [('inner', True), ('outer', False)])
def test_concat_integer_decimal_retains_each_type(tmp_path, how, replace):
    ws = sheet(ID=[A, B])
    ws._add({'B': pd.DataFrame({'ID': [.5, 1.5]})})
    n = ws.combine_datasets('A', 'B', method='concat', how=how, ignore_index=True, replace_left=replace)
    values = reopen(ws, tmp_path, n)._frame(n).ID.tolist()
    assert values == [A, B, .5, 1.5] and [type(v) for v in values] == [int, int, float, float]
    if replace:
        assert ws.edit_history('A') and ws._frame('A').ID.tolist() == [A, B]


@pytest.mark.parametrize('other_dtype, result_dtype', [
    ('int64', 'Int64'), ('UInt32', 'Int64'), ('UInt64', 'UInt64'),
])
def test_concat_nullable_and_native_ids_keep_integer_dtype(tmp_path, other_dtype, result_dtype):
    ws = sheet(ID=[A, 5, B])
    ws.clear_cells('A', 1, 0, 1, 1)
    other = [2, 2**63 + 1 if other_dtype == 'UInt64' else 4]
    ws._add({'B': pd.DataFrame({'ID': pd.array(other, dtype=other_dtype)})})
    name = ws.combine_datasets('A', 'B', method='concat', how='outer', ignore_index=True)
    ids = reopen(ws, tmp_path, name)._frame(name).ID
    assert str(ids.dtype) == result_dtype and pd.isna(ids.iloc[1])
    assert list(map(int, ids.dropna())) == [A, B, *other]


@pytest.mark.parametrize('integers, blanks', [('int64', 'float64'), ('Int64', 'Float64'), ('int64', object)])
@pytest.mark.parametrize('reverse', [False, True])
def test_concat_blank_column_is_not_a_float_measurement(tmp_path, integers, blanks, reverse):
    ids = pd.Series([A, B], dtype=integers)
    missing = pd.Series([None, None], dtype=blanks)
    ws = sheet(ID=missing if reverse else ids)
    ws._add({'B': pd.DataFrame({'ID': ids if reverse else missing})})
    name = ws.combine_datasets('A', 'B', method='concat', how='outer', ignore_index=True)
    combined = reopen(ws, tmp_path, name)._frame(name).ID
    assert str(combined.dtype) == 'Int64'
    assert list(map(int, combined.dropna())) == [A, B]
    assert combined.isna().tolist() == ([True, True, False, False] if reverse else [False, False, True, True])


def test_header_paste_on_new_sheet_direct_save_and_save_as(tmp_path):
    ws = Workspace()
    n = ws.new_dataset('测试')
    ws.paste_with_header(n, 0, 'ID\tQ\n1\t11\n2\t22\n3\t33\n')
    saved = reopen(ws, tmp_path, n)
    assert saved._frame(n).shape == (20, 5)
    assert saved._frame(n).iloc[:3, :2].values.tolist() == [[1, 11], [2, 22], [3, 33]]
    assert saved._frame(n).iloc[3:].isna().all().all()
    saved.paste_with_header(n, 2, 'T\n3.1\n5.2\n')
    saved.save_project(tmp_path / 'another.dexpl', active_sheet=n, validate_designs=True)
    restored = Workspace()
    restored.open_project(tmp_path / 'another.dexpl')
    assert restored._frame(n).T.shape == (5, 20)
    assert restored._frame(n)['T'].dropna().tolist() == [3.1, 5.2]


def test_excel_nullable_ids_and_date_text_save_as(tmp_path):
    ids = [2**53 + 2, None, 2**53 + 4]
    dates = [datetime(2026, 12, 12, 12), 'Bad', datetime(2026, 12, 12, 12, 1)]
    data = {'A': ids, 'B': dates}
    path = tmp_path / 'mixed.xlsx'
    write_book(path, data)
    ws = Workspace()
    ws.import_file(path)
    for target in (ws, reopen(ws, tmp_path)):
        col = target._frame('A').Value
        assert str(col.dtype) == 'Int64' and list(map(int, col.dropna())) == [ids[0], ids[2]]
        result = target._frame('B').Value
        assert result.tolist() == dates and isinstance(result[0], pd.Timestamp)


@pytest.mark.parametrize('index', [
    pd.Index(['T01', 'T02', 'T03'], name='Tag'),
    pd.Index(['A', 'A', 'B'], name='Tag'),
    pd.date_range('2026-01-01', periods=3, name='Sample'),
    pd.MultiIndex.from_tuples([(A, 'x'), (B, 'x'), (B, 'y')], names=['ID', 'Sample']),
    pd.Index([A, B, 10], name='ID'),
])
def test_header_paste_retains_index_and_appends_only_missing_keys(tmp_path, index):
    ws = Workspace()
    ws._add({'A': pd.DataFrame({'ID': [1, 2, 3], 'P': [7, 8, 9]}, index=index)})
    ws.paste_with_header('A', 1, 'Temp\n101\n102\n103\n')
    pd.testing.assert_index_equal(ws._frame('A').index, index, exact=True)
    assert ws._frame('A').Temp.tolist() == [101, 102, 103]
    ws.paste_with_header('A', 1, 'Temp\n101\n102\n103\n104\n')
    bigger = reopen(ws, tmp_path)._frame('A')
    assert bigger.index.names == index.names
    assert bigger.index[:3].tolist() == index.tolist()
    assert np.all(pd.isna(bigger.index[-1])) if index.nlevels == 1 else all(pd.isna(v) for v in bigger.index[-1])
    assert bigger.Temp.tolist() == [101, 102, 103, 104]
    assert ws.edit_history('A')
    pd.testing.assert_index_equal(ws._frame('A').index, index, exact=True)


@pytest.mark.parametrize('filtered, selected', [('A', 1), ('B', 2)])
def test_merge_uses_visible_rows_on_either_side(tmp_path, filtered, selected):
    ws = sheet(ID=[1, 2, 3], Reading=[10, 20, 30])
    ws._add({'B': pd.DataFrame({'ID': [1, 2, 3], 'R': [111, 222, 333]})})
    ws.filter_dataset(filtered, 0, str(selected))
    result, counts = ws.merge_datasets('A', 'B', [0, 1], [1], keys=([0], [0]), how='inner')
    other = ws.combine_datasets('A', 'B', left_keys=[0], right_keys=[0], how='inner')
    assert counts == (1, 0, 0)
    assert ws.page(result) == ws.page(other) == [[selected, 10 * selected, 111 * selected]]
    reopened = reopen(ws, tmp_path, result)
    assert reopened.page(result) == ws.page(result)
    assert len(reopened._frame(filtered)) == 3


def test_insert_blank_into_excel_boolean_then_edit_undo_filter(tmp_path):
    ws = Workspace()
    path = tmp_path / 'bool.xlsx'
    write_book(path, {'A': [True, False, True]})
    ws.import_file(path)
    ws.insert_rows('A', 1)
    assert str(ws._frame('A').Value.dtype) == 'boolean'
    with pytest.raises(ValueError):
        ws.edit_cell('A', 1, 0, 'bad')
    ws.edit_cell('A', 1, 0, 'False')
    assert ws.edit_history('A') and pd.isna(ws._frame('A').Value.iloc[1])
    assert ws.edit_history('A', redo=True)
    restored = reopen(ws, tmp_path)
    restored.filter_dataset('A', 0, 'False', operator='=')
    assert restored._frame('A').Value.tolist() == [False, False]


@pytest.mark.parametrize('options', [None, {'advanced': True}, {'advanced': True, 'numbers_as_string': True}])
@pytest.mark.parametrize('count', [1, 6200, 12000])
def test_nul_anywhere_in_csv_does_not_add_sheet(tmp_path, options, count):
    path = tmp_path / 'input.csv'
    path.write_bytes(b'Tag,V\n' + b'PT_100_ok,3\n' * count + b'AH_001\x00END,4\n')
    ws = sheet(X=[1])
    with pytest.raises(ValueError, match='NUL|编码'):
        ws.import_file(path, csv_options=options)
    assert list(ws._frames()) == ['A'] and ws.page('A') == [[1]]


def test_decoded_utf16_csv_keeps_legal_zero_bytes(tmp_path):
    path = tmp_path / 'input.csv'
    path.write_text('Tag,V\n样品,3\nAH_001END,4\n', encoding='utf-16')
    ws = Workspace()
    n, = ws.import_file(path, csv_options={'advanced': True, 'encoding': 'utf-16'})
    assert ws.page(n) == [['样品', 3], ['AH_001END', 4]]


def test_xlsx_text_boundary_and_protected_destination(tmp_path):
    path = tmp_path / 'table.xlsx'
    text = '=' + 'T' * 32766
    ws = sheet(X=[text])
    ws.export_dataset('A', path)
    original = path.read_bytes()
    with open(path, 'rb') as stream:
        cell = openpyxl.load_workbook(stream).active['A2']
        assert cell.value == text and cell.data_type == 's'
    for frame, location in (({'X': ['ok', text + 'X']}, '第 2 行第 1 列'), ({text + 'X': ['ok']}, '列标题')):
        ws = sheet(**frame)
        with pytest.raises(ValueError, match=location+'.*32767.*CSV'):
            ws.export_dataset('A', path)
        assert path.read_bytes() == original
