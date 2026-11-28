import numpy as np
import pandas as pd
import pytest

from MiniJMP import Minijmp
from hierarchical_dialog import HierarchicalDialog
from multivariate_cluster import hierarchical_cluster


@pytest.mark.parametrize('method, metric, last', [
    ('single', 'euclidean', 9), ('complete', 'euclidean', 11),
    ('average', 'euclidean', 10), ('ward', 'euclidean', 10 * np.sqrt(2)),
    ('average', 'cityblock', 10),
])
def test_observation_linkage(method, metric, last):
    frame = pd.DataFrame({'x': [0, 1, 10, 11, np.nan], 'y': [0, 0, 0, 0, 1]})
    result = hierarchical_cluster(frame, frame.columns, method=method, metric=metric, clusters=2)
    np.testing.assert_allclose(result.tree[:, 2], [1, 1, last])
    assert result.labels[0] == result.labels[1] != result.labels[2] == result.labels[3]
    assert result.valid.tolist() == [True, True, True, True, False]
    assert sorted(result.means['x']) == [.5, 10.5]


@pytest.mark.parametrize('metric, method, expected', [
    ('pearson', 'single', [1, 1]), ('pearson', 'complete', [1, 2]),
    ('pearson', 'average', [1, 1.5]),
    ('absolute_pearson', 'average', [0, 1]),
])
def test_variable_linkage(metric, method, expected):
    frame = pd.DataFrame({'x': [1, 2, 3, 4], 'y': [4, 3, 2, 1], 'z': [1, 4, 4, 1]})
    result = hierarchical_cluster(frame, frame.columns, mode='variables',
                                  metric=metric, method=method, height=.5)
    np.testing.assert_allclose(result.tree[:, 2], expected, atol=1e-12)
    assert len(result.sizes) == (3 if metric == 'pearson' else 2)


def test_scaling_ties_and_restrictions():
    frame = pd.DataFrame({'x': [0, 0, 1, 1], 'y': [0, 100, 0, 100]})
    result = hierarchical_cluster(frame, frame.columns, method='single', scale=True, clusters=3)
    assert len(result.sizes) == 3
    np.testing.assert_allclose(result.tree[:, 2], np.sqrt(3))
    with pytest.raises(ValueError, match='Ward'):
        hierarchical_cluster(frame, frame.columns, metric='cityblock', clusters=2)
    frame['y'] = 1
    with pytest.raises(ValueError, match='常数'):
        hierarchical_cluster(frame, frame.columns, mode='variables',
                             metric='pearson', method='single', clusters=2)


@pytest.mark.parametrize('mode', ['observations', 'variables'])
def test_hierarchical_dialog(tk_root, monkeypatch, mode):
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    previous = set(tk_root.winfo_children())
    app = Minijmp(parent=tk_root)
    table = app.getCurrentTable()
    table.model.df = pd.DataFrame({'x': [1, 2, 10, 11, np.nan],
                                  'y': [3, 4, 10, 11, 1]}, index=[8, 8, 3, 6, 2])
    try:
        dialog = HierarchicalDialog(table, table.model.df, app, mode)
        dialog.columns.selection_set(0, 'end')
        dialog.run_button.invoke()
        assert dialog.result is not None
        record = app.project_results[-1]
        assert record['title'] == dialog.title
        assert len(record['blocks']) >= 5
        assert record['png'].startswith(b'\x89PNG')
        if mode == 'observations':
            dialog.store_button.invoke()
            actual = table.model.df['聚类编号']
            assert actual.iloc[:4].tolist() == dialog.result.labels.tolist()
            assert pd.isna(actual.iloc[4])
            assert actual.index.tolist() == [8, 8, 3, 6, 2]
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()


@pytest.mark.parametrize('method, metric', [
    ('single', 'cityblock'), ('complete', 'cityblock'), ('average', 'cityblock'),
    ('single', 'euclidean'), ('complete', 'euclidean'),
    ('average', 'euclidean'), ('ward', 'euclidean'),
])
def test_observation_linkage_against_scipy_direct_input(method, metric):
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import cdist
    from scipy.stats import zscore

    values = np.array([[0, 1], [1, 4], [5, 11], [10, 20], [14, 29]], dtype=float)
    frame = pd.DataFrame(values)
    standardized = zscore(values, ddof=1)
    distances = cdist(standardized, standardized, metric)
    direct = linkage(standardized, method=method, metric=metric)
    height = (direct[1, 2] + direct[2, 2]) / 2
    result = hierarchical_cluster(frame, frame.columns, method=method, metric=metric,
                                  scale=True, height=height)
    # Every pair of leaves starts at its point distance before either leaf is merged.
    for a, b, height_a, _ in result.tree:
        if max(a, b) < len(values):
            np.testing.assert_allclose(height_a, distances[int(a), int(b)])
    np.testing.assert_allclose(result.tree[:, 2], direct[:, 2])
    reference = fcluster(direct, height, criterion='distance')
    np.testing.assert_array_equal(result.labels[:, None] == result.labels,
                                  reference[:, None] == reference)


def test_observation_distance_budget_prevents_allocation(monkeypatch):
    from unittest.mock import Mock

    pdist = Mock(side_effect=AssertionError('distance allocation must be skipped'))
    monkeypatch.setattr('multivariate_cluster.pdist', pdist)
    frame = pd.DataFrame(np.zeros((50_000, 2)))
    with pytest.raises(ValueError, match='9,536.6 MiB.*128 MiB'):
        hierarchical_cluster(frame, frame.columns, clusters=2)
    pdist.assert_not_called()
    frame.iloc[10:, 0] = np.nan
    pdist.side_effect = None
    pdist.return_value = np.zeros(45)
    result = hierarchical_cluster(frame, frame.columns, clusters=2)
    assert result.valid.sum() == 10
    assert len(result.labels) == 10


def test_variable_report_budget_precedes_square_distance_allocation(monkeypatch):
    from unittest.mock import Mock

    squareform = Mock()
    monkeypatch.setattr('multivariate_cluster.squareform', squareform)
    frame = pd.DataFrame(np.zeros((3, 400)))
    with pytest.raises(ValueError, match='完整报告超过'):
        hierarchical_cluster(frame, frame.columns, mode='variables',
                             metric='pearson', method='complete', clusters=2)
    squareform.assert_not_called()
