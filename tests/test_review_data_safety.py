from unittest.mock import Mock

import hashlib
import pandas as pd
from pandas.testing import assert_frame_equal
import pytest

from workspace_api import Workspace


def test_stat_table_excel_failure_preserves_destination(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from stat_table import StatTable, export_excel
    path = tmp_path / 'existing.xlsx'
    path.write_bytes(b'original')

    def fail(book, filename):
        from pathlib import Path
        Path(filename).write_bytes(b'partial')
        raise OSError('disk write failed')

    monkeypatch.setattr(Workbook, 'save', fail)
    with pytest.raises(OSError, match='disk write failed'):
        export_excel(StatTable(headers=['x'], values=[[1]]), path)
    assert path.read_bytes() == b'original'
    assert list(tmp_path.iterdir()) == [path]


def export_dataset(frame, path):
    ws = Workspace()
    name, = ws._add({'Sheet': frame})
    ws.export_dataset(name, path)


def test_timezone_export_failure_preserves_existing_sha256(tmp_path):
    path = tmp_path / 'existing.xlsx'
    pd.DataFrame({'valuable': ['original']}).to_excel(path, index=False)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    frame = pd.DataFrame({'t': pd.date_range('2026-01-01', periods=1, tz='UTC')})
    with pytest.raises(ValueError, match='timezone'):
        export_dataset(frame, path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert pd.read_excel(path).valuable.tolist() == ['original']
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize('extension,method', [('.csv', 'to_csv'), ('.xlsx', 'to_excel')])
def test_partial_serialization_failure_preserves_existing_file(tmp_path, monkeypatch, extension, method):
    path = tmp_path / ('existing' + extension)
    path.write_bytes(b'original bytes')

    def fail(frame, filename, **kwargs):
        from pathlib import Path
        Path(filename).write_bytes(b'partial output')
        raise ValueError('serialization failed')

    monkeypatch.setattr(pd.DataFrame, method, fail)
    with pytest.raises(ValueError, match='serialization failed'):
        export_dataset(pd.DataFrame({'x': [1]}), path)
    assert path.read_bytes() == b'original bytes'
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize('extension', ['.csv', '.xlsx'])
def test_successful_export_replaces_existing_and_is_readable(tmp_path, extension):
    path = tmp_path / ('existing' + extension)
    path.write_bytes(b'old bytes')
    expected = pd.DataFrame({'编号': ['001', '002'], '值': [1.5, 3.5]})
    export_dataset(expected, path)
    reader = pd.read_csv if extension == '.csv' else pd.read_excel
    assert_frame_equal(reader(path, dtype={'编号': str}), expected)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize('extension', ['.CSV', '.XLSX'])
def test_uppercase_export_extensions(tmp_path, extension):
    path = tmp_path / ('uppercase' + extension)
    export_dataset(pd.DataFrame({'x': [1]}), path)
    reader = pd.read_csv if extension == '.CSV' else pd.read_excel
    assert reader(path).x.tolist() == [1]


@pytest.mark.parametrize('existing', [False, True])
def test_replace_failure_preserves_destination_and_removes_temporary(tmp_path, monkeypatch, existing):
    path = tmp_path / 'target.csv'
    if existing:
        path.write_bytes(b'original')
    monkeypatch.setattr('worksheet_core.table_export.os.replace', Mock(side_effect=PermissionError('locked')))
    with pytest.raises(PermissionError, match='locked'):
        export_dataset(pd.DataFrame({'x': [1]}), path)
    assert path.read_bytes() == b'original' if existing else not path.exists()
    assert list(tmp_path.iterdir()) == ([path] if existing else [])
