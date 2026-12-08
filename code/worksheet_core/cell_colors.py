"""工作表按值配色，沿用 V1.5.0 的归一化规则。"""
from collections import defaultdict, deque

import numpy as np
import pandas as pd
from matplotlib import colormaps
from matplotlib.colors import to_hex


def colors_by_value(values, palette='jet'):
    if palette not in colormaps:
        raise ValueError('请选择有效的色图。')
    if (pd.api.types.is_object_dtype(values.dtype)
            or pd.api.types.is_string_dtype(values.dtype)
            or pd.api.types.is_bool_dtype(values.dtype)
            or isinstance(values.dtype, pd.CategoricalDtype)):
        values = pd.Series(pd.Categorical(values).codes, index=values.index)
    low, high = values.min(), values.max()
    if pd.isna(low) or pd.isna(high) or low == high:
        scaled = np.where(values.isna(), np.nan, .5)
    else:
        scaled = ((values - low) / (high - low)).to_numpy(dtype=float, na_value=np.nan)
    return [to_hex(rgba) for rgba in colormaps[palette](scaled)]


def remap_colors(colors, original, updated, renames=None, rows=None, columns=None, moving_columns=None):
    if rows is None and not original.index.equals(updated.index):
        # Index-preserving filters retain source labels. Explicit positional
        # mappings handle insertions, deletions and sorts with duplicate labels.
        rows = original.index.get_indexer(updated.index) if original.index.is_unique else ()
    if columns is None and (renames or not original.columns.equals(updated.columns)):
        occurrences = defaultdict(deque)
        renames = renames or {}
        for old, label in enumerate(original.columns):
            occurrences[renames.get(label, label)].append(old)
        columns = [occurrences[label].popleft() if occurrences[label] else -1 for label in updated.columns]
    destinations = {old: new for new, old in enumerate(columns)} if columns is not None else None
    mapped_rows = None
    if rows is not None:
        mapped_rows = defaultdict(list, {row: [] for row, _ in colors})
        for new, old in enumerate(rows):
            if old in mapped_rows:
                mapped_rows[old].append(new)
    moved = None if moving_columns is None else set(moving_columns)
    result = {}
    for (row, column), color in colors.items():
        target = column if destinations is None else destinations.get(column)
        if target is None:
            continue
        positions = mapped_rows[row] if mapped_rows is not None and (moved is None or column in moved) else (row,)
        for position in positions:
            result[position, target] = color
    return result
