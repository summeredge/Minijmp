#!/usr/bin/env python
"""
    Implements the utility methods for pandastable classes.
    Created August 2015
    Copyright (C) Damien Farrell

    This program is free software; you can redistribute it and/or
    modify it under the terms of the GNU General Public License
    as published by the Free Software Foundation; either version 3
    of the License, or (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program; if not, write to the Free Software
    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
"""

import os
import re
import tempfile
from contextlib import contextmanager

import numpy as np
import pandas as pd

FORMULA_TEXT = re.compile(r"[ \t\r\n]*[=+\-@]")


def _risky(value):
    return isinstance(value, str) and FORMULA_TEXT.match(value) is not None


def escape_text(value):
    """Mark text a spreadsheet could run as a formula with Excel's literal quote."""
    # "=1+1", "  =SUM(A1)", "+1+1", "@x" and "-2^2" run as formulas; "-12.5" stays text.
    if _risky(value):
        return "'" + value
    return value


def _textual(dtype):
    return dtype == object or isinstance(dtype, (pd.StringDtype, pd.CategoricalDtype))


def text_columns(frame):
    """Positions of text columns holding a grid formula trigger."""
    return [position for position, dtype in enumerate(frame.dtypes)
            if _textual(dtype) and any(map(_risky, frame.iloc[:, position]))]


def _written_as_formula(frame, index):
    """True when the frame holds text openpyxl would store as a formula cell."""
    labels = []
    for axis in ([frame.columns, frame.index] if index else [frame.columns]):
        labels.extend(axis.names)
        if isinstance(axis, pd.MultiIndex):
            labels.extend(value for label in axis for value in label)
        else:
            labels.extend(axis)
    if any(isinstance(value, str) and value.startswith("=") for value in labels):
        return True
    return any(isinstance(value, str) and value.startswith("=")
               for position, dtype in enumerate(frame.dtypes) if _textual(dtype)
               for value in frame.iloc[:, position])


def protected_frame(frame, index=False):
    """Copy for CSV/TSV output; only risky text is prefixed, numbers and NA stay as they are."""
    result = frame.copy()
    for position in text_columns(result):
        result.isetitem(position, result.iloc[:, position].map(escape_text))
    for attribute in (['columns', 'index'] if index else ['columns']):
        axis = getattr(result, attribute)
        if isinstance(axis, pd.MultiIndex):
            # Work on unique levels rather than expanding codes: expansion
            # with a missing code can cast exact integer labels to float.
            levels = [level.map(escape_text) if any(map(_risky, level)) else level
                      for level in axis.levels]
            axis = axis.set_levels(levels, verify_integrity=False).set_names(list(map(escape_text, axis.names)))
        else:
            if any(map(_risky, axis)):
                axis = axis.map(escape_text)
            axis = axis.rename(escape_text(axis.name))
        setattr(result, attribute, axis)
    return result


def _long_excel_int(value):
    # Excel guarantees 15 significant digits. Keep longer identifiers as text.
    return (isinstance(value, (int, np.integer)) and not isinstance(value, bool)
            and abs(int(value)) >= 10**15)


def _excel_int_cell(value):
    return str(value) if _long_excel_int(value) else value


def _excel_axis(axis):
    if isinstance(axis, pd.MultiIndex):
        levels = [_excel_axis(level) for level in axis.levels]
        if any(new is not old for new, old in zip(levels, axis.levels)):
            # Distinct source levels can intentionally match as Excel text.
            axis = axis.set_levels(levels, verify_integrity=False)
        if any(_long_excel_int(name) for name in axis.names):
            axis = axis.set_names(list(map(_excel_int_cell, axis.names)))
        return axis
    name = _excel_int_cell(axis.name)
    if any(_long_excel_int(value) for value in axis):
        return pd.Index(list(map(_excel_int_cell, axis)), dtype=object, name=name, tupleize_cols=False)
    return axis.rename(name) if name is not axis.name else axis


def _check_excel_text(frame, index):
    """Reject truncation before creating a workbook; CSV has no such limit."""
    def check(value, location):
        if isinstance(value, str) and len(value) > 32767:
            raise ValueError(f'{location}的文本超过 Excel 的 32767 字符限制，请缩短文本或导出 CSV。')

    for axis, label in ((frame.columns, '列标题'), (frame.index, '索引')) if index else ((frame.columns, '列标题'),):
        for name in axis.names:
            check(name, f'{label}名称')
        for position, value in enumerate(axis, 1):
            for part in value if isinstance(value, tuple) else (value,):
                check(part, f'第 {position} 个{label}')
    for col, dtype in enumerate(frame.dtypes, 1):
        if _textual(dtype):
            for row, value in enumerate(frame.iloc[:, col - 1], 1):
                if isinstance(value, str) and len(value) > 32767:
                    check(value, f'第 {row} 行第 {col} 列')


def save_frame(frame, filename, *, index=False, encoding="utf-8-sig"):
    """Write a user table to CSV or Excel without formula-injecting its text."""
    if os.path.splitext(filename)[1].lower() == ".csv":
        protected_frame(frame, index).to_csv(filename, index=index, encoding=encoding)
        return
    _check_excel_text(frame, index)
    frame = frame.copy(deep=False)
    for position, dtype in enumerate(frame.dtypes):
        if not (_textual(dtype) or pd.api.types.is_integer_dtype(dtype)):
            continue
        column = frame.iloc[:, position]
        if any(_long_excel_int(value) for value in column):
            frame.isetitem(position, list(map(_excel_int_cell, column)))
    frame.columns = _excel_axis(frame.columns)
    if index:
        frame.index = _excel_axis(frame.index)
    axes = (frame.columns, frame.index) if index else (frame.columns,)
    merge_cells = not any(not level.is_unique for axis in axes
                          if isinstance(axis, pd.MultiIndex) for level in axis.levels)
    frame.to_excel(filename, index=index, merge_cells=merge_cells)
    if not _written_as_formula(frame, index):
        return
    # Reopen and rewrite only the formula cells openpyxl produced; nothing else moves.
    from openpyxl import load_workbook
    book = load_workbook(filename)
    for row in book.active.iter_rows():
        for cell in row:
            if cell.data_type == 'f':
                cell.data_type = 's'
    book.save(filename)
    book.close()


@contextmanager
def atomic_output(filename):
    """Serialize beside the destination; publish only a complete file."""
    destination = os.path.abspath(os.fspath(filename))
    fd, temporary = tempfile.mkstemp(dir=os.path.dirname(destination),
                                     suffix=os.path.splitext(destination)[1].lower())
    os.close(fd)  # Windows writers must reopen a closed temporary file.
    try:
        yield temporary
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
