"""REVIEW-008/013：以原始标量及真实 XLSX 单元格为来源参考。"""
from datetime import datetime
from hashlib import sha256

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from pca_analysis import fit_pca, load_pca


@pytest.mark.parametrize('labels', [
    [9007199254740993, None, 9007199254740995, 9007199254740997],
    ['001', '002', '001', None],
])
def test_pca_source_labels_fit_project_tables_and_json(labels, tmp_path):
    df = pd.DataFrame({'x': [1., 3., 2., 8.], 'y': [5., 2., 9., 4.]},
                      index=pd.Index(labels, dtype=object))
    model = fit_pca(df, ['x', 'y'], 1)
    path = tmp_path / 'model.json'
    model.save(path)
    restored = load_pca(path)
    projected_df = df.copy()
    projected_df.iloc[1, 0] = np.nan
    expected_projected = [labels[i] for i in (0, 2, 3)]
    for candidate in (model, restored):
        for result, expected, rows in (
            (candidate.training, labels, [1, 2, 3, 4]),
            (candidate.project(projected_df, missing='drop'), expected_projected, [1, 3, 4]),
        ):
            for table in [result.source, *result.tables.values()]:
                actual = table['source_index'].tolist()
                assert actual == expected
                assert [type(v) for v in actual] == [type(v) for v in expected]
                assert table.source_row.tolist() == rows
                assert table.source_index.dtype == object
