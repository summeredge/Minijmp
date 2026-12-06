from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

import worksheet_merge_dialog as worksheet_merge
from worksheet_merge import merge_worksheets


@pytest.mark.parametrize("how,counts", [
    ("inner", (4, 0, 0)), ("left", (4, 2, 0)),
    ("right", (4, 0, 2)), ("outer", (4, 2, 2)),
])
def test_composite_join_against_pandas(how, counts):
    left = pd.DataFrame({"key": pd.array([1, 1, 1, None], dtype="Int64"),
                         "date": pd.to_datetime(["2020-01-01"]*2 + ["2020-01-02"]*2),
                         "id": [2**54+1, 2**54+3, 7, 8]})
    right = pd.DataFrame({"batch": pd.array([1, 1, 1, None], dtype="Int64"),
                          "when": pd.to_datetime(["2020-01-01"]*2 + ["2020-01-03", "2020-01-02"]),
                          "id": ["a", "b", "c", None]})
    frame, actual = merge_worksheets(left, right, [0, 1, 2], [0, 1, 2],
                                     keys=([0, 1], [0, 1]), how=how)
    ref = pd.merge(left.astype({"id": "Int64"}), right, left_on=["key", "date"],
                   right_on=["batch", "when"], suffixes=("", "（右）"), how=how,
                   indicator=True)
    both = ref["_merge"].eq("both") & ref["key"].notna()
    pd.testing.assert_frame_equal(frame.loc[frame.key.notna() & frame.batch.notna()].reset_index(drop=True),
                                  ref.loc[both, frame.columns].reset_index(drop=True),
                                  check_dtype=False)
    assert frame.id.dropna().iloc[0] == 2**54+1
    assert actual == counts and len(frame) == sum(counts)
    assert list(frame.columns) == ["key", "date", "id", "batch", "when", "id（右）"]


def test_native_fixed_case_and_side_by_side_values():
    left = pd.DataFrame({"key": [1, 1, 2], "value": [10, 11, 12]})
    right = pd.DataFrame({"key": [1, 1, 3], "value": [21, 22, 23]})
    joined, counts = merge_worksheets(left, right, [0, 1], [0, 1], keys=([0], [0]))
    assert counts == (4, 1, 1) and joined.shape == (6, 4)
    assert list(zip(joined.value.iloc[:4], joined["value（右）"].iloc[:4])) == [
        (10, 21), (10, 22), (11, 21), (11, 22)]
    frame, counts = merge_worksheets(left, right, [0, 1], [0, 1])
    pd.testing.assert_frame_equal(frame, pd.concat([left, right.add_suffix("（右）")], axis=1))
    assert counts == (3, 0, 0)
    frame, counts = merge_worksheets(left, right.iloc[:1], [1], [1])
    assert counts == (1, 2, 0)
    assert frame["value（右）"].isna().tolist() == [False, True, True]


def test_side_by_side_merge_preserves_unsigned_integer_and_large_id():
    left = pd.DataFrame({"id": pd.Series([1, 2], dtype="uint64")})
    right = pd.DataFrame({"id": pd.Series([2**63 + 5], dtype="uint64")})

    frame, _ = merge_worksheets(left, right, [0], [0])

    assert str(frame["id（右）"].dtype) == "UInt64"
    assert frame["id（右）"].iloc[0] == 2**63 + 5
    assert pd.isna(frame["id（右）"].iloc[1])


def test_mixed_numeric_keys_do_not_match_rounded_identifiers():
    left = pd.DataFrame({"k": [2**54, 2**54 + 1]})
    right = pd.DataFrame({"k": [float(2**54)]})
    result, counts = merge_worksheets(left, right, [0], [0], keys=([0], [0]))
    assert counts == (1, 1, 0)
    assert result.loc[result["k（右）"].notna(), "k"].tolist() == [2**54]


def test_duplicate_key_expansion_is_rejected_before_row_map_merge(monkeypatch):
    left = pd.DataFrame({"key": [1] * 1500, "left": range(1500)})
    right = pd.DataFrame({"key": [1] * 1500, "right": range(1500)})

    def reject_expanded_merge(*args, **kwargs):
        pytest.fail("预检前不应生成多对多展开结果")

    monkeypatch.setattr(pd.DataFrame, "merge", reject_expanded_merge)
    with pytest.raises(ValueError, match="数据超过导入上限"):
        merge_worksheets(left, right, [1], [1], keys=([0], [0]))


def test_merge_preflight_includes_existing_project_cells():
    source = pd.DataFrame({"key": [1], "value": [2]})

    with pytest.raises(ValueError, match="数据超过导入上限"):
        merge_worksheets(source, source, [1], [], keys=([0], [0]),
                         existing_cells=10_000_000)


def test_merge_dialog_rejects_oversized_preview(tk_root, monkeypatch):
    left = pd.DataFrame({"key": [1] * 1500, "left": range(1500)})
    right = pd.DataFrame({"key": [1] * 1500, "right": range(1500)})
    app = SimpleNamespace(main=tk_root, sheets={"left": left, "right": right},
                          _full_frame=lambda table: table, addSheet=Mock())
    errors = Mock()
    monkeypatch.setattr(worksheet_merge.messagebox, "showerror", errors)
    dialog = worksheet_merge.WorksheetMergeDialog(app)
    try:
        dialog.key_boxes[0].selection_set(0)
        dialog.key_boxes[1].selection_set(0)
        dialog.preview()

        assert dialog.preview_frame is None
        assert str(dialog.confirm_button.cget("state")) == "disabled"
        errors.assert_called_once()
        app.addSheet.assert_not_called()
    finally:
        dialog.main.destroy()


def test_merge_dialog_rechecks_project_budget_before_confirm(tk_root, monkeypatch):
    left = pd.DataFrame({"key": [1], "left": [10]})
    right = pd.DataFrame({"key": [1], "right": [20]})
    app = SimpleNamespace(main=tk_root, sheets={"left": left, "right": right},
                          _full_frame=lambda table: table, addSheet=Mock())
    errors = Mock()
    monkeypatch.setattr(worksheet_merge.messagebox, "showerror", errors)
    dialog = worksheet_merge.WorksheetMergeDialog(app)
    try:
        dialog.key_boxes[0].selection_set(0)
        dialog.key_boxes[1].selection_set(0)
        dialog.preview()
        assert dialog.preview_frame is not None

        rows = np.zeros(2_000_000, dtype=np.int8)
        app.sheets["capacity"] = pd.DataFrame({
            index: pd.arrays.SparseArray(rows) for index in range(5)
        })
        dialog.confirm()

        assert dialog.main.winfo_exists()
        errors.assert_called_once()
        app.addSheet.assert_not_called()
    finally:
        dialog.main.destroy()


def test_legacy_combine_rejects_large_null_key_expansion(monkeypatch):
    from pandastable_local import import_limits
    from worksheet_merge import combine_tables

    left = pd.DataFrame({'key': [None] * 12, 'left': range(12)})
    right = pd.DataFrame({'key': [None] * 14, 'right': range(14)})
    monkeypatch.setattr(import_limits, 'MAX_CELLS', 500)
    with pytest.raises(ValueError, match='超过导入上限'):
        combine_tables(left, right)
    monkeypatch.setattr(import_limits, 'MAX_CELLS', 504)
    output = combine_tables(left, right)
    assert output.shape == (168, 3)
