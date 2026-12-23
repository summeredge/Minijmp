import itertools

import numpy as np
import pandas as pd
import pytest

from multivariate_cluster import kmeans_cluster


@pytest.mark.parametrize('scale', [False, True])
def test_objective_centroids_and_silhouette(scale):
    raw = np.array([[0, 1], [1, 2], [2, 1], [12, 10], [13, 9], [13, 9]])
    frame = pd.DataFrame(np.vstack([raw, [np.nan, 1]]))
    options = dict(scale=scale, starts=8, seed=27, silhouette=True)
    result = kmeans_cluster(frame, frame.columns, 2, **options)
    rerun = kmeans_cluster(frame, frame.columns, 2, **options)
    assert result.converged
    np.testing.assert_array_equal(result.labels, rerun.labels)
    np.testing.assert_array_equal(result.centers, rerun.centers)
    assert result.valid.tolist() == [True]*6 + [False]
    x = (raw - raw.mean(0)) / raw.std(0, ddof=1) if scale else raw

    def objective(mask):
        return sum(np.square(group - group.mean(axis=0)).sum() for group in (x[mask], x[~mask]))

    exhaustive = [objective(np.array(partition)) for partition in itertools.product([False, True], repeat=len(x))
                  if any(partition) and not all(partition)]
    np.testing.assert_allclose(result.total_sse, min(exhaustive))
    for i in (1, 2):
        own = result.labels == i
        np.testing.assert_allclose(result.raw_centers[i-1], raw[own].mean(0))
        np.testing.assert_allclose(result.centers[i-1], x[own].mean(0))
        for row in np.flatnonzero(own):
            others = own.copy()
            others[row] = False
            a = np.linalg.norm(x[row] - x[others], axis=1).mean()
            b = np.linalg.norm(x[row] - x[~own], axis=1).mean()
            np.testing.assert_allclose(result.silhouette[row], (b-a)/max(a,b))


def test_duplicates_constants_and_invalid_k():
    frame = pd.DataFrame({'x': [0, 0, 2, 2], 'y': [1]*4})
    result = kmeans_cluster(frame, frame.columns, 2, seed=12)
    assert result.total_sse == 0 and sorted(result.sizes) == [2, 2]
    for k in (0, 3, 1.5, True):
        with pytest.raises(ValueError):
            kmeans_cluster(frame, frame.columns, k)
    with pytest.raises(ValueError, match='常数'):
        kmeans_cluster(frame, frame.columns, 2, scale=True)


def test_empty_initialization_is_excluded(monkeypatch):
    from scipy.cluster import vq

    frame = pd.DataFrame({'x': [0, 1, 2, 3, 8, 9, 10], 'y': [1, 2, 2, 4, 8, 8, 10]})
    original = vq.kmeans2
    first = True

    def force_empty_once(data, k, **options):
        nonlocal first
        if first:
            first = False
            return original(data, np.repeat(data[:1], 2, axis=0), iter=1, missing='raise')
        return original(data, k, **options)

    monkeypatch.setattr(vq, 'kmeans2', force_empty_once)
    result = kmeans_cluster(frame, frame.columns, 2, seed=42, starts=4)
    assert result.rejected_starts == 1
    assert result.sizes.min() > 0


@pytest.mark.parametrize('size', [5000, 5001])
def test_kmeans_single_fit_preserves_silhouette_size_boundary(monkeypatch, size):
    from unittest.mock import Mock

    scorer = Mock(return_value=np.zeros(size))
    monkeypatch.setattr('multivariate_cluster._silhouette', scorer)
    rng = np.random.default_rng(17)
    frame = pd.DataFrame(rng.normal(size=(size, 2)))
    frame.iloc[size//2:, :] += 10
    result = kmeans_cluster(frame, frame.columns, 2, starts=1, seed=17, silhouette=True)
    assert scorer.call_count == int(size == 5000)
    assert (result.silhouette is not None) == (size == 5000)
