"""File/model regressions using the real pandas readers and model methods."""
import csv
import io
import warnings
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal


SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"


@pytest.fixture
def mixed_frame():
    return pd.DataFrame({
        "数值": [1.25, float("nan"), -3.0],
        "文本": ['中文,带逗号', '制表\t和"引号"', '多行\n文本'],
        "日期": pd.to_datetime(["2024-01-01", None, "2024-02-29"]),
    }).rename_axis("行号")


def test_official_excel_read():
    with pd.ExcelFile(SAMPLES / "Gasket.xlsx") as workbook:
        assert workbook.sheet_names == ["Gasket"]
        frame = workbook.parse("Gasket")
    assert frame.shape == (30, 3)
    assert frame.dtypes.astype(str).replace('str', 'object').to_dict() == {"Operator": "object", "Part": "int64", "Y": "int64"}


def test_excel_export_mixed_long_multiindex_levels(tmp_path):
    from openpyxl import load_workbook
    from worksheet_core.table_export import save_frame

    identifier = 1234567890123456
    index = pd.MultiIndex.from_tuples([(identifier, 1), (str(identifier), 2)],
                                      names=[identifier, '位置'])
    frame = pd.DataFrame({'数值': [1, 2]}, index=index)
    path = tmp_path / 'labels.xlsx'
    save_frame(frame, path, index=True)
    book = load_workbook(path)
    try:
        assert list(book.active.values) == [
            (str(identifier), '位置', '数值'),
            (str(identifier), 1, 1),
            (str(identifier), 2, 2),
        ]
    finally:
        book.close()
    assert frame.index[0][0] == identifier
