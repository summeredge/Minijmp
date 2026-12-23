from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from doe_core import (
    DesignSpec,
    FactorSpec,
    _fingerprint,
    foldover_matrix_fingerprint,
    restore_design_result,
    validate_worksheet_metadata,
    worksheet_metadata,
)
from doe_splitplot import append_split_plot_blocks, create_split_plot, validate_split_plot_design
from doe_splitplot_analysis import analyze_split_plot
from doe_modify import reorder
from doe_pb import create_pb
from doe_pb_foldover import create_pb_foldover
from doe_screening_analysis import analyze_pb
from worksheet_io import write_project_file


def _source():
    frame = pd.DataFrame(
        {
            "运行ID": ["R-03", "R-01", "R-04", "R-02"],
            "标准序": [3, 1, 4, 2],
            "运行序": [3, 1, 4, 2],
            "点类型": ["factorial"] * 4,
            "重复": [1, 1, 2, 2],
            "批次ID": pd.array([2**60 + i for i in range(4)], dtype="Int64"),
            "1": [10, 10, 20, 20],
            1: [6, 2, 6, 2],
            "A实测": pd.array([10.0, pd.NA, 19.5, 20.0], dtype="Float64"),
            "收率列": pd.array([pd.NA] * 4, dtype="Float64"),
        },
        index=[50, 50, 8, 100],
    )
    spec = DesignSpec(
        design_id="doe-persistence",
        factors=(FactorSpec("A", "温度", 10, 20, "°C"),
                 FactorSpec("B", "压力", 2, 6, "kPa")),
        response_names=("收率",),
        seed=31,
    )
    columns = {
        "run_id": "运行ID",
        "standard_order": "标准序",
        "run_order": "运行序",
        "point_type": "点类型",
        "replicate": "重复",
        "block": "批次ID",
        "factors": {"A": "1", "B": 1},
        "measured_levels": {"A": "A实测"},
        "responses": {"收率": "收率列"},
    }
    return frame, spec, columns


def test_duplicate_doe_columns_are_rejected_before_project_serialization():
    frame, spec, columns = _source()
    metadata = worksheet_metadata(frame, spec, columns)
    duplicate_columns = frame.copy(deep=True)
    duplicate_columns.columns = [
        "运行ID", "标准序", "运行序", "点类型", "重复", "批次ID",
        "1", "1", "A实测", "收率列",
    ]
    with pytest.raises(ValueError, match="重复列名"):
        validate_worksheet_metadata(duplicate_columns, metadata)


def _pb_foldover_pair():
    """PB12 + 全因子折叠，用 11 因子以覆盖饱和主效应模型。"""
    spec = DesignSpec(
        "pb-foldover-load",
        tuple(FactorSpec(f"F{i}", f"F{i}", -1, 1) for i in range(1, 12)),
        ("Y",), seed=7, design_type="plackett_burman",
        screening_matrix={"construction_id": "pb12.v1", "source_kind": "publication",
                          "source_id": "nist.pb12", "matrix_sha256": "0" * 64})
    frame, metadata = create_pb(spec, 12)
    folded, folded_metadata, _ = create_pb_foldover(frame, metadata)
    return frame, folded, folded_metadata
