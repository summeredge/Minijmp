"""Merge two project worksheets without copying their analysis metadata."""

import numpy as np
import pandas as pd

from df_combine import _nullable_dtype, needs_exact_integers
from worksheet_core.import_limits import check_shape


JOIN_TYPES = {"全外连接": "outer", "内连接": "inner", "左连接": "left", "右连接": "right"}


def _take_rows(frame, positions, columns):
    data = frame.iloc[:, columns].reset_index(drop=True)
    if positions.hasnans:
        # Reindexing a NumPy integer column would otherwise cast IDs to float.
        for i, dtype in enumerate(data.dtypes):
            name = _nullable_dtype(dtype)
            if name is not None:
                data.isetitem(i, data.iloc[:, i].astype(name))
    data = data.reindex(positions).reset_index(drop=True)
    data.attrs.clear()
    return data


def _estimated_key_join_rows(left_keys, right_keys, key_names, how):
    left_missing = left_keys[key_names].isna().any(axis=1)
    right_missing = right_keys[key_names].isna().any(axis=1)
    left_counts = left_keys.loc[~left_missing, key_names].value_counts(sort=False)
    right_counts = right_keys.loc[~right_missing, key_names].value_counts(sort=False)
    right_for_left = right_counts.reindex(left_counts.index, fill_value=0)
    left_matched = right_for_left.gt(0)

    if how == "inner":
        rows = int((left_counts * right_for_left).sum())
    elif how in ("left", "outer"):
        rows = int((left_counts * right_for_left.where(left_matched, 1)).sum())
        if how == "outer":
            rows += int(right_counts.loc[~right_counts.index.isin(left_counts.index)].sum())
    elif how == "right":
        left_for_right = left_counts.reindex(right_counts.index, fill_value=0)
        rows = int((right_counts * left_for_right.where(left_for_right.gt(0), 1)).sum())
    else:
        raise ValueError(f"不支持的连接方式：{how}")

    if how in ("left", "outer"):
        rows += int(left_missing.sum())
    if how in ("right", "outer"):
        rows += int(right_missing.sum())
    return rows


def merge_worksheets(left, right, left_columns, right_columns, *, keys=None, how="outer",
                     existing_cells=0):
    if not left_columns and not right_columns:
        raise ValueError("请至少选择一个输出列。")
    output_columns = len(left_columns) + len(right_columns)
    if keys is None:
        size = max(len(left), len(right))
        check_shape(size, output_columns, cells=existing_cells + size * output_columns)
        row_map = pd.DataFrame({"L": pd.RangeIndex(size), "R": pd.RangeIndex(size)})
        row_map.loc[row_map.L >= len(left), "L"] = pd.NA
        row_map.loc[row_map.R >= len(right), "R"] = pd.NA
    else:
        left_keys, right_keys = keys
        if not left_keys or len(left_keys) != len(right_keys):
            raise ValueError("两侧必须选择相同数量的匹配键。")
        key_names = list(range(len(left_keys)))
        lkeys = left.iloc[:, left_keys].reset_index(drop=True)
        rkeys = right.iloc[:, right_keys].reset_index(drop=True)
        lkeys.columns = rkeys.columns = key_names
        for key in key_names:
            left_dtype, right_dtype = lkeys[key].dtype, rkeys[key].dtype
            if (left_dtype != right_dtype and pd.api.types.is_numeric_dtype(left_dtype)
                    and pd.api.types.is_numeric_dtype(right_dtype)):
                # Compare boxed numbers without rounding integer keys to a common float dtype.
                lkeys[key] = lkeys[key].astype(object)
                rkeys[key] = rkeys[key].astype(object)
        size = _estimated_key_join_rows(lkeys, rkeys, key_names, how)
        check_shape(size, output_columns, cells=existing_cells + size * output_columns)
        # A null in any component prevents the composite key from matching.
        lkeys["missing"] = lkeys.isna().any(axis=1).astype("int8")
        rkeys["missing"] = rkeys.isna().any(axis=1).astype("int8") * 2
        lkeys["L"] = pd.array(range(len(left)), dtype="Int64")
        rkeys["R"] = pd.array(range(len(right)), dtype="Int64")
        row_map = lkeys.merge(rkeys, on=[*key_names, "missing"], how=how, sort=False)

    output = [_take_rows(frame, row_map[side], columns)
              for frame, side, columns in [(left, "L", left_columns), (right, "R", right_columns)]]
    used = set()
    for frame, side in zip(output, ("左", "右")):
        names = []
        for column in frame.columns:
            name = column
            if name in used:
                base = f"{column}（{side}）"
                name = base
                suffix = 2
                while name in used:
                    name = f"{base}{suffix}"
                    suffix += 1
            names.append(name)
            used.add(name)
        frame.columns = names

    left_present, right_present = row_map.L.notna(), row_map.R.notna()
    counts = (int((left_present & right_present).sum()), int((left_present & ~right_present).sum()),
              int((~left_present & right_present).sum()))
    return pd.concat(output, axis=1), counts



def _preserve_nullable_columns(frame, labels):
    updated = frame.copy(deep=False)
    for position, (label, dtype) in enumerate(zip(frame.columns, frame.dtypes)):
        nullable = _nullable_dtype(dtype) if label in labels else None
        if nullable is not None:
            updated.isetitem(position, frame.iloc[:, position].astype(nullable))
    return updated


def _check_combine_size(left, right, left_keys, right_keys, how, shared_keys, boxed):
    key_positions = list(range(len(left_keys)))
    lvalues = left.loc[:, left_keys].set_axis(key_positions, axis=1)
    rvalues = right.loc[:, right_keys].set_axis(key_positions, axis=1)
    for position in boxed:
        # Group by shared exact codes: value_counts can otherwise infer a
        # float Index for a boxed integer column containing a missing key.
        values = np.concatenate([lvalues[position].to_numpy(dtype=object),
                                 rvalues[position].to_numpy(dtype=object)])
        codes, _ = pd.factorize(values)
        lvalues[position], rvalues[position] = codes[:len(left)], codes[len(left):]
    counts = []
    for values in (lvalues, rvalues):
        counts.append(values.value_counts(sort=False, dropna=False)
                      .reset_index(name=len(counts) + len(key_positions)))
    matches = counts[0].merge(counts[1], on=key_positions, how=how)
    rows = int(matches.iloc[:, -2:].fillna(1).prod(axis=1).sum())
    check_shape(rows, left.shape[1] + right.shape[1] - len(shared_keys))


def _concat_dtype(first, second):
    if first.dtype == second.dtype or not (needs_exact_integers(first) or needs_exact_integers(second)):
        return None
    # A blank column contributes missing rows, not a new value type.
    for empty, values in ((first, second), (second, first)):
        if pd.api.types.is_integer_dtype(values.dtype) and empty.isna().all():
            return _nullable_dtype(values.dtype) or values.dtype
    if not all(pd.api.types.is_integer_dtype(col.dtype) for col in (first, second)):
        return object
    # Native and nullable integers share an exact storage type. Never box
    # a homogeneous integer column with gaps: Arrow can read it back as float.
    if not any(col.gt(2**63 - 1).any() for col in (first, second)):
        return 'Int64'
    if not any(col.lt(0).any() for col in (first, second)):
        return 'UInt64'
    raise ValueError(f'列“{first.name}”含无法无损拼接的有符号和无符号大整数。')


def combine_tables(left, right, *, method='merge', left_on=None, right_on=None,
                   suffixes=('_1', '_2'), how='inner', ignore_index=False, verify_integrity=False):
    """Combine a worksheet and its result table using the legacy Pandas operations."""
    if method == 'concat':
        columns = left.columns.union(right.columns) if how == 'outer' else left.columns.intersection(right.columns)
        check_shape(len(left) + len(right), len(columns))
        if how == 'outer':
            left, right = (_preserve_nullable_columns(left, left.columns.difference(right.columns)),
                           _preserve_nullable_columns(right, right.columns.difference(left.columns)))
        # Shared columns with different numeric dtypes may otherwise be
        # promoted to float64, including the rows from the unmodified table.
        left, right = left.copy(deep=False), right.copy(deep=False)
        same_order = left.columns.equals(right.columns)
        for i, key in enumerate(left.columns):
            if key not in right:
                continue
            j = i if same_order else right.columns.get_loc(key)
            if not isinstance(j, (int, np.integer)):
                raise ValueError('拼接列名重复且顺序不一致，请先重命名。')
            dtype = _concat_dtype(left.iloc[:, i], right.iloc[:, j])
            if dtype is not None:
                left.isetitem(i, left.iloc[:, i].astype(dtype))
                right.isetitem(j, right.iloc[:, j].astype(dtype))
        return pd.concat([left, right], join=how, ignore_index=ignore_index,
                         verify_integrity=verify_integrity)
    if method != 'merge':
        raise ValueError('请选择按键合并或纵向拼接。')
    shared_keys = set(left.columns.intersection(right.columns)) if left_on is None else {
        lkey for lkey, rkey in zip(left_on, right_on) if lkey == rkey
    }
    left_keys = list(left_on) if left_on else list(left.columns.intersection(right.columns))
    right_keys = list(right_on) if right_on else left_keys
    boxed = []
    for position, (lkey, rkey) in enumerate(zip(left_keys, right_keys)):
        ltype, rtype = left[lkey].dtype, right[rkey].dtype
        if ltype != rtype and all(pd.api.types.is_numeric_dtype(dtype) for dtype in (ltype, rtype)):
            boxed.append(position)
    if left_keys and len(left_keys) == len(right_keys):
        _check_combine_size(left, right, left_keys, right_keys, how, shared_keys, boxed)
    if how in ('right', 'outer'):
        left = _preserve_nullable_columns(left, set(left.columns) - shared_keys)
    if how in ('left', 'outer'):
        right = _preserve_nullable_columns(right, set(right.columns) - shared_keys)
    if not boxed:
        return pd.merge(left, right, left_on=left_on, right_on=right_on, suffixes=suffixes, how=how)
    # Compare Python numbers without coercing a large integer to float. A
    # shared mixed key must stay boxed to hold either side without rounding.
    left, right = left.copy(deep=False), right.copy(deep=False)
    overlap = (set(left.columns) & set(right.columns)) - shared_keys
    restore = {}
    for position in boxed:
        for frame, key, suffix in ((left, left_keys[position], suffixes[0]),
                                   (right, right_keys[position], suffixes[1])):
            if key not in shared_keys:
                result_key = f'{key}{suffix}' if key in overlap and suffix is not None else key
                restore[result_key] = frame[key].dtype
            frame[key] = frame[key].astype(object)
    result = pd.merge(left, right, left_on=left_on, right_on=right_on, suffixes=suffixes, how=how)
    for key, dtype in restore.items():
        result[key] = result[key].astype(dtype)
    return result
