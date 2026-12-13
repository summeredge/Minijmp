"""与界面无关的工作表表头粘贴和删除上移操作。"""

import numpy as np
import pandas as pd

from df_combine import df_combine, _extend, _infer
from worksheet_core import csv_import
from worksheet_core.cell_updates import _commit_cell_updates, _prepare_cell_updates
from utilities import verifyNewColName


def clipboard_header_frame(rows):
    def parse_cell(value):
        if value == '':
            return np.nan
        if csv_import.NUMBER.fullmatch(value):
            if '.' not in value and 'e' not in value.lower():
                return int(value)
            if csv_import._safe_number(value):
                return float(value)
        return value
    # Build column by column; one row-wise constructor would float up large ints.
    df = pd.concat([_infer([parse_cell(value) for value in column])
                    for column in zip(*rows[1:])], axis=1)
    df.columns = rows[0]
    return df


def paste_header_frame(frame, df, ins_x):
    old_width = frame.shape[1]
    target_cols = range(ins_x, min(ins_x + df.shape[1], old_width))
    new_df = df_combine(
        frame, df,
        ins_y=0,
        ins_x=ins_x)
    # Rows below the pasted block must not keep values from the replaced columns.
    stale_rows = range(len(df), len(frame))
    if stale_rows and target_cols:
        new_df = new_df.copy()
        _commit_cell_updates(new_df, _prepare_cell_updates(new_df, {
            col: (stale_rows, [np.nan] * len(stale_rows)) for col in target_cols}))
    col_names = new_df.columns.tolist()
    df2_cols = df.columns.tolist()
    # Replaced columns release their names, so a pasted header can reuse one.
    released = set(range(ins_x, min(ins_x + len(df2_cols), old_width)))
    for x in range(len(df2_cols)):
        xx = ins_x + x
        # Whole-column paste into an untyped blank sheet must retain the
        # parsed numeric dtype, including nullable padding below the block.
        if new_df.dtypes.iloc[xx] == object and pd.api.types.is_numeric_dtype(df.dtypes.iloc[x]):
            new_df.isetitem(xx, _extend(df.iloc[:, x], len(new_df)))
        name = col_names[xx] if df2_cols[x] == '' else df2_cols[x]
        col_names[xx] = verifyNewColName(name, [
            other for i, other in enumerate(col_names) if i not in released])
        released.discard(xx)
    new_df.columns = col_names
    return new_df


def prepare_delete_up(df, rows, cols):
    deleted = set(rows)
    keep = [row for row in range(len(df)) if row not in deleted]
    updates = {}
    for col in cols:
        values = [df.iat[row, col] for row in keep]
        values.extend([pd.NA] * len(rows))
        updates[col] = (range(len(df)), values)
    return _prepare_cell_updates(df, updates)


def exact_cell_matches(frame, query, case_sensitive):
    """Match the full displayed value with the original worksheet search semantics."""
    if not query.replace(' ', ''):
        return pd.DataFrame(False, index=frame.index, columns=frame.columns)
    values = frame.astype(object).astype(str)
    if not case_sensitive:
        values = values.astype(object).apply(lambda column: column.str.upper())
        query = query.upper()
    return values.eq(query).fillna(False).astype(bool)
