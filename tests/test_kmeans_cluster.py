import itertools

import numpy as np
import pandas as pd
import pytest

from MiniJMP import Minijmp
from kmeans_dialog import KMeansDialog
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


def test_kmeans_dialog(tk_root, monkeypatch):
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    previous = set(tk_root.winfo_children())
    app = Minijmp(parent=tk_root)
    table = app.getCurrentTable()
    table.model.df = pd.DataFrame({'x': [1, 2, 10, 11, np.nan],
                                  'y': [3, 4, 10, 11, 1],
                                  'z': [7, 8, 12, 13, 2]}, index=[8, 8, 3, 6, 2])
    try:
        dialog = KMeansDialog(table, table.model.df, app)
        dialog.columns.selection_set(0, 'end')
        dialog.update_axes()
        dialog.axes[1].current(2)
        dialog.fields['elbow'].set('3')
        dialog.fields['seed'].set('42')
        dialog.silhouette.set(True)
        dialog.run_button.invoke()
        assert dialog.result is not None
        assert len(table.pf.fig.axes) == 4
        assert table.pf.fig.axes[0].get_ylabel() == 'z'
        record = app.project_results[-1]
        assert record['title'] == 'K-means 聚类'
        assert len(record['blocks']) == 5
        assert record['png'].startswith(b'\x89PNG')
        dialog.store_button.invoke()
        actual = table.model.df['K-means 聚类编号']
        assert actual.iloc[:4].tolist() == dialog.result.labels.tolist()
        assert actual.index.tolist() == [8, 8, 3, 6, 2]
        assert pd.isna(actual.iloc[4])
        distance = table.model.df['K-means 中心距离']
        np.testing.assert_allclose(distance.iloc[:4], dialog.result.distances)
        assert pd.isna(distance.iloc[4])
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()
