"""Taguchi 工程持久化、原始观测保存与无效设计拒绝。"""
from copy import deepcopy

import pytest

from doe_core import (DesignSpec, FactorSpec, _fingerprint, restore_design_result,
                      validate_worksheet_metadata)
from doe_taguchi import create_taguchi
from doe_taguchi_arrays import ARRAYS


def factor(factor_id, levels):
    return FactorSpec(factor_id, factor_id, None, None, factor_type="categorical",
                      levels=tuple(levels), level_type="text")


def spec_for(array_id, count):
    array = ARRAYS[array_id]
    positions = ((1, 2, 12, 18) if array_id == "L36(2^11 3^12)"
                 else tuple(range(1, count + 1)))
    factors = [factor(chr(65 + index),
                      tuple(f"l{index + 1}" for index in range(array.levels[column - 1])))
               for index, column in enumerate(positions[:count])]
    return DesignSpec("TG", tuple(factors), ("Y",), seed=13, design_type="taguchi",
                      taguchi={"kind": "static", "array_id": array_id,
                               "matrix_sha256": array.sha256,
                               "columns": {item.factor_id: column
                                           for item, column in zip(factors, positions)},
                               "noise_array_id": None, "noise_matrix_sha256": None,
                               "noise_columns": {}, "signal_factor": None})


@pytest.mark.parametrize("array_id,count,expected", [
    ("L8(2^7)", 4, 8), ("L9(3^4)", 4, 9), ("L18(2^1 3^7)", 7, 18),
    ("L16(4^5)", 5, 16), ("L25(5^6)", 6, 25),
    ("L36(2^11 3^12)", 4, 36),
    ("L8(4^1 2^4)", 5, 8), ("L16(4^1 2^12)", 13, 16),
])
def test_project_roundtrip_keeps_original_observations(array_id, count, expected):
    spec = spec_for(array_id, count)
    frame, metadata = create_taguchi(spec)
    assert len(frame) == expected
    frame["响应_Y"] = [float(index) for index in range(len(frame))]
    restored = restore_design_result(frame, metadata)
    assert [run.responses["Y"] for run in restored.runs] == [
        float(index) for index in range(expected)]
    assert restored.spec.taguchi["array_id"] == array_id


def test_worksheet_copy_keeps_taguchi_metadata_identity():
    spec = spec_for("L9(3^4)", 4)
    frame, metadata = create_taguchi(spec, replicates=2)
    copy = frame.copy(deep=True)
    assert validate_worksheet_metadata(copy, metadata)["design"]["taguchi"][
        "array_id"] == "L9(3^4)"
    copy.loc[0, "设定_A"] = "l3" if copy.loc[0, "设定_A"] != "l3" else "l1"
    with pytest.raises(ValueError):
        restore_design_result(copy, metadata)


def test_missing_or_corrupt_taguchi_identity_is_rejected():
    spec = spec_for("L8(2^7)", 4)
    frame, metadata = create_taguchi(spec)
    broken = deepcopy(metadata)
    broken["design"]["taguchi"]["matrix_sha256"] = "f" * 64
    with pytest.raises(ValueError):
        restore_design_result(frame, broken)
    broken = deepcopy(metadata)
    broken["design"]["taguchi"]["array_id"] = "L12(2^11)"
    with pytest.raises(ValueError):
        restore_design_result(frame, broken)
    broken = deepcopy(metadata)
    broken["design"]["taguchi"]["columns"] = {"A": 1}
    with pytest.raises(ValueError):
        restore_design_result(frame, broken)


def test_legacy_v5_shapes_migrate_and_taguchi_ids_are_fingerprinted():
    spec = spec_for("L4(2^3)", 3)
    frame, metadata = create_taguchi(spec)
    result = restore_design_result(frame, metadata)
    legacy = deepcopy(metadata)
    for key in ("model_terms", "optimal_lineage", "augmentation_lineage"):
        legacy["design"].pop(key)
    legacy["worksheet"]["input_fingerprint"] = _fingerprint(
        legacy["design"], legacy["column_map"], result,
        include_taguchi_ids=False)
    migrated = validate_worksheet_metadata(frame, legacy)
    assert migrated["design"]["taguchi"]["array_id"] == "L4(2^3)"
    assert "model_terms" in migrated["design"]

    corrupted = frame.copy(deep=True)
    corrupted.loc[0, "控制运行"] = "C99999"
    with pytest.raises(ValueError, match="ID 与标准序不一致"):
        restore_design_result(corrupted, migrated)


def test_e_only_schema_v5_shape_remains_readable():
    spec = DesignSpec("legacy-e", (factor("A", ("低", "高")),), ("Y",),
                      design_type="general_full_factorial")
    payload = spec.to_dict()
    payload.pop("taguchi")
    restored = DesignSpec.from_dict(payload)
    assert restored.design_type == "general_full_factorial"
    assert restored.taguchi is None


def dynamic_spec(replicates=1):
    factors = (factor("A", ("低", "高")), factor("B", ("低", "高")),
               FactorSpec("S", "S", None, None, factor_type="categorical",
                          levels=(1.0, 2.0, 3.0), level_type="numeric"))
    return DesignSpec("TG", factors, ("Y",), seed=3, design_type="taguchi",
                      taguchi={"kind": "dynamic", "array_id": "L4(2^3)",
                               "matrix_sha256": ARRAYS["L4(2^3)"].sha256,
                               "columns": {"A": 1, "B": 2},
                               "noise_array_id": None, "noise_matrix_sha256": None,
                               "noise_columns": {}, "signal_factor": "S"})


def noise_spec():
    return DesignSpec("TG", (factor("A", ("低", "高")), factor("B", ("低", "高")),
                             factor("N", ("n1", "n2"))), ("Y",), seed=9,
                      design_type="taguchi",
                      taguchi={"kind": "static", "array_id": "L4(2^3)",
                               "matrix_sha256": ARRAYS["L4(2^3)"].sha256,
                               "columns": {"A": 1, "B": 3},
                               "noise_array_id": "L4(2^3)",
                               "noise_matrix_sha256": ARRAYS["L4(2^3)"].sha256,
                               "noise_columns": {"N": 2}, "signal_factor": None})


def test_response_change_invalidates_cached_sn_but_keeps_original_runs():
    from doe_taguchi_sn import analyze_static
    spec = spec_for("L9(3^4)", 3)
    spec = DesignSpec(spec.design_id, spec.factors, spec.response_names,
                      seed=spec.seed, design_type="taguchi",
                      taguchi={**spec.taguchi, "columns": {"A": 1, "B": 2, "C": 3}})
    frame, metadata = create_taguchi(spec, replicates=2)
    design = restore_design_result(frame, metadata)
    frame["响应_Y"] = [(run.replicate * 10.0) for run in design.runs]
    first = analyze_static(frame, metadata, "Y", "smaller")
    before = [row["sn"] for row in first["combinations"]]
    frame["响应_Y"] = [(run.replicate * 20.0) for run in design.runs]
    second = analyze_static(frame, metadata, "Y", "smaller")
    assert [row["sn"] for row in second["combinations"]] != before
    assert len(restore_design_result(frame, metadata).runs) ==         len(design.runs)


def test_saved_analysis_options_survive_validation_and_copy():
    spec = spec_for("L9(3^4)", 3)
    frame, metadata = create_taguchi(spec, replicates=2)
    frame["响应_Y"] = [float(index % 3 + 1) for index in range(len(frame))]
    options = {"kind": "static", "sn_kind": "nominal", "adjusted": True,
               "ln_sd": True}
    saved = validate_worksheet_metadata(frame, {**metadata, "analysis": options})
    assert saved["analysis"] == options
    assert validate_worksheet_metadata(frame, saved)["analysis"] == options
    with pytest.raises(ValueError, match="nominal-is-best"):
        validate_worksheet_metadata(frame, {**metadata, "analysis": {
            **options, "sn_kind": "smaller"}})
    with pytest.raises(ValueError, match="分析选项"):
        validate_worksheet_metadata(frame, {**metadata, "analysis": {
            **options, "kind": "dynamic"}})
