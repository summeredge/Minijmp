"""Simple and multiple correspondence analysis."""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class CorrespondenceResult:
    frequencies: pd.DataFrame
    eigenvalues: np.ndarray
    row_mass: np.ndarray
    column_mass: np.ndarray
    row_standard: np.ndarray
    column_standard: np.ndarray
    row_principal: np.ndarray
    column_principal: np.ndarray
    row_contribution: np.ndarray
    column_contribution: np.ndarray
    row_cos2: np.ndarray
    column_cos2: np.ndarray
    zero_rows: list
    zero_columns: list
    valid: np.ndarray | None = None

    @property
    def inertia(self):
        return float(self.eigenvalues.sum())

    @property
    def explained(self):
        return self.eigenvalues / self.inertia if self.inertia else self.eigenvalues.copy()


def _cos2(coordinates):
    squares = coordinates**2
    total = squares.sum(axis=1, keepdims=True)
    return np.divide(squares, total, out=np.zeros_like(squares), where=total > 0)


def correspondence_table(frequencies):
    """Apply SVD to the mass-standardized residuals of a nonnegative table."""
    if any(not pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_complex_dtype(dtype)
           for dtype in frequencies.dtypes):
        raise ValueError('频数列必须为实数。')
    values = frequencies.to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError('频数必须为有限的非负数，不能包含缺失值。')
    positive = values > 0
    rows = positive.any(axis=1)
    columns = positive.any(axis=0)
    if min(rows.sum(), columns.sum()) < 2:
        raise ValueError('去除零边际后至少需要两行和两列。')
    table = frequencies.iloc[rows, columns]
    values = values[np.ix_(rows, columns)]
    total = values.sum()
    if not np.isfinite(total) or total <= 0:
        raise ValueError('总频数超出计算范围。')
    p = values / total
    r, c = p.sum(axis=1), p.sum(axis=0)
    if min(r.min(), c.min()) <= 0:
        raise ValueError('边际频数比例超出计算精度。')
    r_sqrt, c_sqrt = np.sqrt(r), np.sqrt(c)
    standardized = p / r_sqrt[:, None] / c_sqrt - r_sqrt[:, None] * c_sqrt
    u, singular, vt = np.linalg.svd(standardized, full_matrices=False)
    keep = singular > np.finfo(float).eps * max(standardized.shape)
    singular = singular[keep]
    u, v = u[:, keep], vt[keep].T
    row_standard = u / r_sqrt[:, None]
    column_standard = v / c_sqrt[:, None]
    row_principal = row_standard * singular
    column_principal = column_standard * singular
    return CorrespondenceResult(table, singular**2, r, c, row_standard, column_standard,
                                row_principal, column_principal, u**2, v**2,
                                _cos2(row_principal), _cos2(column_principal),
                                frequencies.index[~rows].tolist(), frequencies.columns[~columns].tolist())


def _categories(frame, columns):
    columns = list(columns)
    if len(columns) < 2 or len(set(columns)) != len(columns):
        raise ValueError('请选择至少两个不同的分类变量。')
    data = frame.loc[:, columns]
    if not data.columns.is_unique:
        raise ValueError('分类变量的列名须唯一。')
    valid = data.notna().all(axis=1).to_numpy()
    for column in data.select_dtypes(include='number').columns:
        valid = valid & np.isfinite(data[column].to_numpy(dtype=complex, na_value=np.nan))
    if not valid.any():
        raise ValueError('所选分类变量没有完整观测。')
    # Factorize observed levels only, preserving the worksheet order.
    codes = [pd.factorize(data[column].iloc[np.flatnonzero(valid)], sort=False)
             for column in columns]
    if any(len(levels) < 2 for _, levels in codes):
        raise ValueError('各分类变量须至少有两个有效水平。')
    return columns, valid, codes


def correspondence_categories(frame, row, column):
    """Form the contingency table of two classification columns."""
    _, valid, pairs = _categories(frame, [row, column])
    (i, ri), (j, cj) = pairs
    counts = np.zeros((len(ri), len(cj)), dtype=np.int64)
    np.add.at(counts, (i, j), 1)
    result = correspondence_table(pd.DataFrame(counts, index=ri, columns=cj))
    result.valid = valid
    return result


def multiple_correspondence(frame, columns):
    """Apply CA to the complete indicator matrix with unadjusted inertias."""
    columns, valid, categories = _categories(frame, columns)
    levels = sum(len(labels) for _, labels in categories)
    n = int(valid.sum())
    if n * levels > 5_000_000:
        raise ValueError('完整指示矩阵超过 500 万个单元，请减少观测或分类水平。')
    indicator = np.zeros((n, levels), dtype=np.uint8)
    categories_index = []
    offsets = 0
    for name, (codes, labels) in zip(columns, categories):
        indicator[np.arange(n), codes + offsets] = 1
        categories_index.extend((name, label) for label in labels)
        offsets += len(labels)
    result = correspondence_table(pd.DataFrame(
        indicator, index=np.flatnonzero(valid) + 1,
        columns=pd.MultiIndex.from_tuples(categories_index, names=['变量', '水平'])))
    result.valid = valid
    return result
