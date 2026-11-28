"""Hierarchical clustering for complete numeric observations."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, fcluster, linkage
from scipy.spatial.distance import pdist, squareform


def complete_numeric(frame, columns):
    """Return finite complete cases and their positional mask."""
    columns = list(columns)
    if len(columns) < 2 or len(set(columns)) != len(columns):
        raise ValueError("请选择至少两个不同的数值变量。")
    data = frame.loc[:, columns]
    if not data.columns.is_unique or any(
        not pd.api.types.is_numeric_dtype(dtype)
        or pd.api.types.is_complex_dtype(dtype)
        or pd.api.types.is_bool_dtype(dtype)
        for dtype in data.dtypes
    ):
        raise ValueError("请选择列名唯一的实数变量。")
    values = data.to_numpy(dtype=float, na_value=np.nan)
    valid = np.isfinite(values).all(axis=1)
    return values[valid], valid


def standardize(values):
    scale = values.std(axis=0, ddof=1)
    if np.any(scale == 0) or not np.isfinite(scale).all():
        raise ValueError("无法标准化常数变量或尺度超出计算范围的变量。")
    return (values - values.mean(axis=0)) / scale


@dataclass
class HierarchicalResult:
    valid: np.ndarray
    labels: np.ndarray
    tree: np.ndarray
    sizes: pd.Series
    means: pd.DataFrame | None
    correlation: pd.DataFrame | None


def hierarchical_cluster(frame, columns, *, mode="observations", metric="euclidean",
                         method="ward", scale=False, clusters=None, height=None):
    """Cut the agglomeration tree at an exact count or an inclusive height."""
    columns = list(columns)
    values, valid = complete_numeric(frame, columns)
    if len(values) < 2:
        raise ValueError("至少需要两行有效观测。")
    if (clusters is None) == (height is None):
        raise ValueError("请指定聚类数或切割高度。")
    if method not in {"single", "complete", "average", "ward"}:
        raise ValueError("不支持的连接方法。")

    correlation = None
    if mode == "observations":
        if metric not in {"euclidean", "cityblock"} or (method == "ward" and metric != "euclidean"):
            raise ValueError("观测聚类支持欧氏距离和曼哈顿距离，Ward 法仅支持欧氏距离。")
        distances = pdist(standardize(values) if scale else values, metric)
        count = len(values)
    elif mode == "variables":
        if metric not in {"pearson", "absolute_pearson"} or method == "ward":
            raise ValueError("变量聚类仅支持相关距离及单连接、完全连接和平均连接。")
        standardized = standardize(values)
        coefficients = np.clip(standardized.T @ standardized / (len(values) - 1), -1, 1)
        correlation = pd.DataFrame(coefficients, index=columns, columns=columns)
        differences = 1 - (np.abs(coefficients) if metric == "absolute_pearson" else coefficients)
        distances = squareform(differences, checks=False)
        count = len(columns)
    else:
        raise ValueError("不支持的聚类对象。")

    if clusters is not None and (
        not isinstance(clusters, (int, np.integer)) or not 1 <= clusters <= count
    ):
        raise ValueError(f"聚类数必须是 1 至 {count} 之间的整数。")
    if height is not None and (not np.isfinite(height) or height < 0):
        raise ValueError("切割高度必须是有限的非负数。")
    tree = linkage(distances, method=method)
    if height is None:
        labels = (np.arange(count) if clusters == count
                  else cut_tree(tree, n_clusters=[clusters]).ravel()) + 1
    else:
        labels = fcluster(tree, t=height, criterion="distance")
    sizes = pd.Series(labels).value_counts().sort_index()
    means = None
    if mode == "observations":
        means = pd.DataFrame(values, columns=columns).groupby(labels).mean()
    return HierarchicalResult(valid, labels, tree, sizes, means, correlation)
