
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
import traceback
from threading import Event, get_ident

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from worksheet_core.csv_import import detect_csv, read_csv


def test_numeric_inference_preserves_validated_float_values():
    from worksheet_core.csv_import import infer_numeric_columns

    frame = pd.DataFrame({
        "small": ["0.00000000000000001", "1e-17", ""],
        "adjacent": ["0.3", "0.30000000000000004", ""],
        "long": ["9007199254740993", "9007199254740992", ""],
    })
    result = infer_numeric_columns(frame)
    assert result["small"].iloc[:2].tolist() == [1e-17, 1e-17]
    assert result["adjacent"].iloc[:2].tolist() == [0.3, 0.30000000000000004]
    assert result["long"].iloc[:2].tolist() == ["9007199254740993", "9007199254740992"]
    assert result.iloc[2].isna().all()


@pytest.mark.parametrize('delimiter', [',', '\t', ';', '|'])
@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig', 'utf-16'])
def test_detection_quotes_empty_chinese_and_no_dates(tmp_path, delimiter, encoding):
    import csv
    path = tmp_path / 'data.csv'
    with path.open('w', encoding=encoding, newline='') as stream:
        writer = csv.writer(stream, delimiter=delimiter)
        writer.writerows([['名称', '数值', '日期', '编号'],
                          ['中文,"引号"\n换行', '1.5', '2026-10-20', '001'],
                          ['NA', '', '2026-10-21', '002']])
    options = detect_csv(path)
    assert options.pop('confirm') is False
    assert options['header'] is True
    assert options['delimiter'] == delimiter
    frame = read_csv(path, **options)
    assert frame.shape == (2, 4)
    assert frame.iloc[0].tolist() == ['中文,"引号"\n换行', 1.5, '2026-10-20', '001']
    assert frame.iloc[1, 0] == 'NA'
    assert pd.isna(frame.iloc[1, 1])


@pytest.mark.parametrize('text', ['red,large\nblue,small\n', 'name\nAlice\nBob\n',
                                 'a,b;c\n1,2;3\n', 'name,value\n', 'x,x\n1,2\n'])
def test_ambiguity_requires_confirmation(tmp_path, text):
    path = tmp_path / 'uncertain.csv'
    path.write_text(text, encoding='utf-8')
    assert detect_csv(path)['confirm']


def test_legacy_encoding_requires_confirmation(tmp_path):
    path = tmp_path / 'legacy.csv'
    path.write_text('名称,数值\n中文,1\n', encoding='gb18030')
    options = detect_csv(path)
    assert options.pop('confirm')
    assert options['encoding'] == 'gb18030'
    assert read_csv(path, **options).iloc[0, 0] == '中文'


def test_numeric_identifiers_and_localized_numbers_preserved(tmp_path):
    path = tmp_path / 'numbers.csv'
    path.write_text('id,long,local,value\n001,1234567890123456789,"1,25",2.5\n'
                    '002,1234567890123456790,"2,25",3.5\n', encoding='utf-8')
    options = detect_csv(path)
    assert not options.pop('confirm')
    frame = read_csv(path, **options)
    assert frame.iloc[0].tolist() == ['001', '1234567890123456789', '1,25', 2.5]
