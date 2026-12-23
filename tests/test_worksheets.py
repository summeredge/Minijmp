"""Worksheet selection and lossless project-file regression checks."""
import json
import zipfile

import pandas as pd
import numpy as np
import pytest
from pandas.testing import assert_frame_equal

import worksheet_io


def test_subset_condition_masks():
    from worksheet_core.worksheet_selection import subset_row_mask

    frame = pd.DataFrame({
        '整数': pd.array([9007199254740993, 2, None, 3], dtype='Int64'),
        '文本': pd.Categorical(['甲', '乙', None, '甲']),
        '数值': [2.5, 10.0, float('nan'), 4.0],
    }, index=[42, 7, 42, 1])
    bounds = (2, '区间', '2.5', '4')
    text = (1, '=', '甲', '')
    missing = (0, '为空', '', '')
    assert subset_row_mask(frame, conditions=[bounds, text]).tolist() == [True, False, False, True]
    assert subset_row_mask(frame, conditions=[missing, text], match_all=False,
                           exclude=True).tolist() == [False, True, False, False]
    for symbol, expected in {
        '=': [False, False, False, False], '≠': [True, True, False, True],
        '>': [True, False, False, False], '≥': [True, False, False, False],
        '<': [False, True, False, True], '≤': [False, True, False, True],
    }.items():
        assert subset_row_mask(frame, conditions=[(0, symbol, '9007199254740992.9', '')]).tolist() == expected
    assert subset_row_mask(frame, conditions=[(1, '非空', '', '')]).tolist() == [True, True, False, True]
    with pytest.raises(ValueError, match='列类型'):
        subset_row_mask(frame, conditions=[(0, '=', '甲', '')])
    with pytest.raises(ValueError, match='下限不能大于上限'):
        subset_row_mask(frame, conditions=[(2, '区间', '4', '2')])


@pytest.mark.parametrize('exclude', [False, True])
def test_subset_row_positions(exclude):
    from worksheet_core.worksheet_selection import subset_row_mask

    frame = pd.DataFrame({'列': [1, 2, 3, 4, 5]}, index=[10, 8, 10, 1, 0])
    assert subset_row_mask(frame, rows=' 4-5，2, 4 ', exclude=exclude).tolist() == [
        value != exclude for value in (False, True, False, True, True)]
    for entry in ('', '0', '4-2', '6', '1,,3', '1.5'):
        with pytest.raises(ValueError, match='行号'):
            subset_row_mask(frame, rows=entry)


def test_split_worksheet_groups_by_position_and_first_appearance():
    from worksheet_core.worksheet_selection import split_worksheet_groups

    frame = pd.DataFrame({
        '装置': pd.Categorical(['B', None, 'A', 'B', 'B'], categories=['A', 'B', '未出现']),
        '日期': pd.to_datetime(['2026-11-19', '2026-11-19', None, None, '2026-11-19']),
    }, index=[4, 4, 0, 8, 2])
    frame.columns = ['分类', '分类']
    namer = worksheet_io.unique_sheet_name
    single = split_worksheet_groups(frame, [0], (), namer)
    assert [(name, positions.tolist()) for _, name, positions in single] == [
        ('B', [0, 3, 4]), ('缺失', [1]), ('A', [2])]
    multiple = split_worksheet_groups(frame, [0, 1], (), namer)
    assert [(name, positions.tolist()) for _, name, positions in multiple] == [
        ('B_2026-11-19 000000', [0, 4]), ('缺失_2026-11-19 000000', [1]),
        ('A_缺失', [2]), ('B_缺失', [3])]


def test_split_worksheet_names_use_existing_rules():
    from worksheet_core.worksheet_selection import split_worksheet_groups

    long = '类' * 70
    frame = pd.DataFrame({'类别': ['A/B', 'A:B', long + '甲', long + '乙', '缺失', None, '/']})
    groups = split_worksheet_groups(frame, [0], ['AB', '缺失'], worksheet_io.unique_sheet_name)
    assert [name for _, name, _ in groups] == [
        'AB (2)', 'AB (3)', long, f'{long} (2)', '缺失 (2)', '缺失 (3)', '工作表']


def test_project_category_codes_restore_ordered_labels_and_reject_invalid_position():
    labels = pd.date_range('2026-11-19', periods=3, tz='Asia/Shanghai')
    frame = pd.DataFrame({'日期类别': pd.Categorical.from_codes([1, -1], labels, ordered=True)})
    content, columns, attrs, metadata, nulls, _, index_meta, _ = worksheet_io._write_frame(frame)
    assert index_meta is None
    assert_frame_equal(worksheet_io._read_frame(content, columns, attrs, metadata, nulls), frame)
    metadata['minijmp_categories'][0][0] = 1
    with pytest.raises(ValueError, match='无效的分类列信息'):
        worksheet_io._read_frame(content, columns, attrs, metadata, nulls)


def test_mixed_project_cells_are_lossless_and_require_v2(tmp_path):
    values = [23.5, 100, '23.5', 'Bad', 'Scan Off', True, False, 2**80 + 3,
              None, float('nan'), pd.NA, pd.NaT, np.float32('nan'),
              np.uint64(2**64 - 1), np.str_('001'), np.float32(0.125),
              float('inf'), np.float64('-inf'), -0.0]
    frame = pd.DataFrame({'读数': pd.Series(values, dtype=object), '普通列': range(len(values))})
    path = tmp_path / 'mixed.dexpl'
    worksheet_io.write_project_file(path, {'原始': {'table': frame}})
    restored = worksheet_io.read_project_file(path)['原始']['table']
    assert_frame_equal(restored, frame, check_exact=True)
    assert [type(cell) for cell in restored['读数']] == [type(cell) for cell in values]
    assert np.signbit(restored['读数'].iloc[-1])
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    assert manifest['version'] == 2
    assert manifest['sheets'][0]['pandas']['minijmp_mixed_columns'] == [0]

    original = path.read_bytes()
    invalid = pd.DataFrame({'读数': pd.Series([23.5, 'Bad', object()], dtype=object)})
    with pytest.raises(ValueError, match='无法使用安全格式无损保存'):
        worksheet_io.write_project_file(path, {'原始': {'table': invalid}})
    assert path.read_bytes() == original

    manifest['version'] = 1
    entries['manifest.json'] = json.dumps(manifest).encode('utf-8')
    with zipfile.ZipFile(path, 'w') as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    with pytest.raises(ValueError, match='无效的混合类型列信息'):
        worksheet_io.read_project_file(path)


@pytest.mark.parametrize('limit, cap, message', [
    ('MAX_SHEETS', 256, '256 个工作表'),
    ('MAX_CELLS', 3, '总计'),
    ('MAX_MEMORY_BYTES', 64, '解析内存'),
])
def test_failed_project_save_preserves_existing_file(tmp_path, monkeypatch, limit, cap, message):
    import hashlib

    filename = tmp_path / '预算.dexpl'
    frame = pd.DataFrame({'值': [1, 2]}, index=pd.Index([20, 10], name='ID'))
    record = {'table': frame}
    worksheet_io.write_project_file(filename, {'原表': record})
    digest = hashlib.sha256(filename.read_bytes()).digest()
    count = 257 if limit == 'MAX_SHEETS' else 3
    monkeypatch.setattr(worksheet_io.import_limits, limit, cap)

    with pytest.raises(ValueError, match=message):
        worksheet_io.write_project_file(filename, {f'表{i}': record for i in range(count)})
    assert hashlib.sha256(filename.read_bytes()).digest() == digest
    assert_frame_equal(worksheet_io.read_project_file(filename)['原表']['table'], frame)
    small = tmp_path / '边界内.dexpl'
    worksheet_io.write_project_file(small, {'原表': record})
    assert_frame_equal(worksheet_io.read_project_file(small)['原表']['table'], frame)
