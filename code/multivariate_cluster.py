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

    if mode not in {"observations", "variables"}:
        raise ValueError("不支持的聚类对象。")
    observations = mode == "observations"
    rows, variables = values.shape
    count = rows if observations else variables
    if clusters is not None and (
        not isinstance(clusters, (int, np.integer)) or not 1 <= clusters <= count
    ):
        raise ValueError(f"聚类数必须是 1 至 {count} 之间的整数。")
    if height is not None and (not np.isfinite(height) or height < 0):
        raise ValueError("切割高度必须是有限的非负数。")

    pairs = count * (count - 1) // 2
    distance_bytes = 8 * pairs
    if distance_bytes > 128 * 1024**2:
        raise ValueError(f"{count:,} 个聚类对象的距离向量至少需要 "
                         f"{distance_bytes / 1024**2:,.1f} MiB，超过 128 MiB 上限，请减少观测或变量。")
    # Leave room for linkage scratch space and the persisted merge/correlation tables.
    report_groups = count if clusters is None else int(clusters)
    report_cells = (7 * rows + report_groups * (variables + 2) if observations
                    else variables * (variables + 8))
    work = pairs * variables if observations else rows * variables**2
    if work > 200_000_000 or report_cells > 100_000:
        raise ValueError("层次聚类的距离计算或完整报告超过工作量上限，请减少观测、变量或聚类数。")

    correlation = None
    if observations:
        if metric not in {"euclidean", "cityblock"} or (method == "ward" and metric != "euclidean"):
            raise ValueError("观测聚类支持欧氏距离和曼哈顿距离，Ward 法仅支持欧氏距离。")
        distances = pdist(standardize(values) if scale else values, metric)
    else:
        if metric not in {"pearson", "absolute_pearson"} or method == "ward":
            raise ValueError("变量聚类仅支持相关距离及单连接、完全连接和平均连接。")
        standardized = standardize(values)
        coefficients = np.clip(standardized.T @ standardized / (len(values) - 1), -1, 1)
        correlation = pd.DataFrame(coefficients, index=columns, columns=columns)
        differences = 1 - (np.abs(coefficients) if metric == "absolute_pearson" else coefficients)
        distances = squareform(differences, checks=False)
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


@dataclass
class KMeansResult:
    valid: np.ndarray
    labels: np.ndarray
    centers: np.ndarray
    raw_centers: np.ndarray
    sizes: np.ndarray
    distances: np.ndarray
    sums_of_squares: np.ndarray
    iterations: int
    converged: bool
    rejected_starts: int
    silhouette: np.ndarray | None

    @property
    def total_sse(self):
        return float(self.sums_of_squares.sum())


def _silhouette(values, labels, sizes):
    from scipy.spatial.distance import cdist

    result = np.empty(len(values))
    groups = [values[labels == cluster] for cluster in range(len(sizes))]
    for start in range(0, len(values), 256):
        block = values[start:start + 256]
        own = labels[start:start + len(block)]
        totals = np.column_stack([cdist(block, group).sum(axis=1) for group in groups])
        rows = np.arange(len(block))
        within = totals[rows, own] / np.maximum(sizes[own] - 1, 1)
        averages = totals / sizes
        averages[rows, own] = np.inf
        nearest = averages.min(axis=1)
        denominator = np.maximum(within, nearest)
        result[start:start + len(block)] = np.divide(
            nearest - within, denominator, out=np.zeros(len(block)),
            where=(denominator > 0) & (sizes[own] > 1))
    return result


def kmeans_cluster(frame, columns, clusters, *, scale=False, starts=10, max_iter=100,
                   tolerance=1e-6, seed=None, silhouette=False):
    """Minimize within-cluster squared Euclidean distance with multiple starts."""
    from scipy.cluster.vq import ClusterError, kmeans2, vq

    raw, valid = complete_numeric(frame, columns)
    for value, name in [(clusters, '聚类数'), (starts, '初始化次数'), (max_iter, '迭代上限')]:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < 1:
            raise ValueError(f'{name}必须是正整数。')
    if not np.isfinite(tolerance) or tolerance < 0:
        raise ValueError('收敛容差必须是有限的非负数。')
    if len(raw) < 2:
        raise ValueError('至少需要两行有效观测。')
    if clusters > len(np.unique(raw, axis=0)):
        raise ValueError('聚类数不能超过不同有效观测的数量。')
    values = standardize(raw) if scale else raw
    rng = np.random.default_rng(seed)
    best = None
    rejected = 0
    for _ in range(starts):
        try:
            centers, labels = kmeans2(values, clusters, iter=1, minit='++', missing='raise', seed=rng)
            for iteration in range(1, max_iter + 1):
                next_labels, _ = vq(values, centers)
                stable = np.array_equal(next_labels, labels)
                if stable:
                    converged = True
                    break
                if iteration == max_iter:
                    converged = False
                    break
                updated, membership = kmeans2(values, centers, iter=1, missing='raise')
                change = np.linalg.norm(updated - centers, axis=1).max()
                centers, labels = updated, membership
                if change <= tolerance:
                    converged = True
                    iteration += 1
                    break
        except ClusterError:
            rejected += 1
            continue
        distances = np.linalg.norm(values - centers[labels], axis=1)
        sse = np.bincount(labels, weights=distances**2, minlength=clusters)
        if not np.isfinite(sse.sum()):
            rejected += 1
            continue
        if best is None or sse.sum() < best.total_sse:
            sizes = np.bincount(labels, minlength=clusters)
            raw_centers = pd.DataFrame(raw).groupby(labels).mean().to_numpy()
            best = KMeansResult(valid, labels + 1, centers, raw_centers, sizes,
                                distances, sse, iteration, converged, 0, None)
    if best is None:
        raise ValueError('所有初始化均失败，可能存在空簇或距离超出计算范围。')
    best.rejected_starts = rejected
    if silhouette and 2 <= clusters < len(values) <= 5000:
        best.silhouette = _silhouette(values, best.labels - 1, best.sizes)
    return best
