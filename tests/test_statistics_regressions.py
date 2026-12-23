"""Regression checks for the existing statistics and plotting call paths."""
from types import SimpleNamespace
from unittest.mock import Mock

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from describe import describe
from linear_fit import linear_fit
from linear_plot import fit_plot, multi_fit, multi_fit_orig
from Residual import linear_fit_resid_test
from cpk_plot import cpk_plot, hist_norm
from control_chart import x_plot
from sb_histo import histo_n_fit
from grr_plot import grr_plot


@pytest.fixture(autouse=True)
def noninteractive_pyplot():
    backend = plt.get_backend()
    plt.switch_backend("Agg")
    try:
        yield
    finally:
        plt.close("all")
        plt.switch_backend(backend)


def test_describe_zero_mean_preserves_other_statistics():
    result = describe([-1, 0, 1], print_out=True, print_port=lambda *a: None)
    assert result["mean"] == 0
    assert result["stdev"] == 1
    assert np.isnan(result["coefvar"])


def test_nonfinite_numeric_values_are_not_observations():
    from utilities import is_number, number_2lists, number_list

    values = [1, np.inf, -np.inf, np.nan, 2]
    assert [is_number(value) for value in values] == [True, False, False, False, True]
    assert number_list(values) == [1.0, 2.0]
    assert number_2lists([1, np.inf, 3], [4, 5, -np.inf]) == ([1.0], [4.0])
    result = describe([1, 2, np.inf])
    assert result["N"] == 2
    assert result["mean"] == pytest.approx(1.5)


@pytest.mark.parametrize('series', [
    pd.Series([1., float('inf'), 2., float('-inf'), float('nan')]),
    pd.Series([1., pd.NA, 2.], dtype='Float32'),
    pd.Series([2**53 + 1, pd.NA, -3], dtype='Int64'),
    pd.Series([True, pd.NA, False], dtype='boolean'),
    pd.Series(['1_000', 'bad', None, '-2.']),
])
def test_numeric_series_cleaning_matches_scalar_rules(series):
    from utilities import number_list

    expected = number_list(series.tolist())
    observed = []
    assert number_list(series, print_out=True, print_port=observed.append) == expected
    assert observed == [f'Col: unknown, inputs: {len(series)}, valid numbers: {len(expected)}']


@pytest.mark.parametrize("data", [[], [1], [np.nan, "bad"]])
def test_describe_insufficient_data_retains_no_result_contract(data):
    assert describe(data) is None


def test_linear_regression_two_x_levels_skips_unavailable_lack_of_fit():
    x, y = [0, 0, 1, 1], [1, 2, 3, 5]
    result = linear_fit(x, y, print_out=True, print_port=lambda *a: None)
    expected = stats.linregress(x, y)
    assert result["slope"] == pytest.approx(expected.slope)
    assert result["intercept"] == pytest.approx(expected.intercept)
    assert result["p slope"] == pytest.approx(expected.pvalue)
    assert result["DFLF"] == 0
    assert result["p lack"] == -1


@pytest.mark.parametrize("y", [[1, 3, 2, 3, 1], [2, 4, 6, 8, 10]])
def test_residual_plot_handles_constant_fitted_values_or_residuals(y):
    fig, axs = plt.subplots(2, 2)
    linear_fit_resid_test([1, 2, 3, 4, 5], y, axs=axs)
    assert len(axs[0, 1].collections) == 1
    assert len(axs[0, 1].lines) == 0
    fig.canvas.draw()


def test_histogram_uses_axes_figure_for_legend_and_ignores_missing_values():
    fig, ax = plt.subplots()
    histo_n_fit(df=pd.DataFrame({"X": [1, np.nan, 2, 3]}), xkey="X", ax=ax, legend=True)
    assert len(fig.legends) == 1
    assert np.isfinite(ax.get_xlim()).all()


@pytest.mark.parametrize('bins', ['auto', 1, 4, 50])
@pytest.mark.parametrize('values', [[0., .25, .5, .75, 1., np.nan], [-4.3, -4.3, -4.3],
                                    [1e15, 1e15 + 5., 1e15 + 10., 1e15 + 25.]])
def test_count_histogram_matches_seaborn_bin_edges_and_frequencies(bins, values):
    import seaborn as sns

    frame = pd.DataFrame({'X': values})
    fig, (expected, actual) = plt.subplots(1, 2)
    sns.histplot(data=frame, x='X', ax=expected, bins=bins, stat='count')
    histo_n_fit(df=frame, xkey='X', ax=actual, bins=bins)

    def bars(axes):
        return [(patch.get_x(), patch.get_width(), patch.get_height()) for patch in axes.patches]
    np.testing.assert_allclose(bars(actual), bars(expected), rtol=0, atol=1e-12)
    assert actual.get_ylabel() == expected.get_ylabel()
    assert sum(patch.get_height() for patch in actual.patches) == frame['X'].notna().sum()


def test_count_histogram_preserves_unrepresentable_bin_error():
    frame = pd.DataFrame({'X': [1e15, 1e15 + 1.]})
    _, ax = plt.subplots()
    with pytest.raises(ValueError, match='Too many bins for data range'):
        histo_n_fit(df=frame, xkey='X', ax=ax, bins=50)


@pytest.mark.parametrize("draw", [
    lambda ax, name: fit_plot([1, 2, 3, 4], [1, 3, 2, 5], ax=ax, filename=name),
    lambda ax, name: multi_fit([[1, 2, 3, 4], [1, 3, 2, 5]], ["X", "Y"], ax=ax, fig=ax.figure, filename=name),
    lambda ax, name: multi_fit_orig([[1, 2, 3, 4], [1, 3, 2, 5]], ["X", "Y"], axs=[[ax]], fig=ax.figure, filename=name),
    lambda ax, name: hist_norm([1, 3, 2, 5], ax=ax, filename=name),
    lambda ax, name: cpk_plot([1, 3, 2, 5], usl=8, target=4, lsl=0, ax=ax, filename=name),
    lambda ax, name: x_plot([1, 3, 2, 5], ax=ax, one_chart=True, filename=name),
    lambda ax, name: linear_fit_resid_test([1, 2, 3, 4], [1, 3, 2, 5], axs=ax.figure.subplots(2, 2), filename=name),
])
def test_export_saves_target_axes_figure_not_current_pyplot_figure(draw, tmp_path, monkeypatch):
    target, ax = plt.subplots()
    unrelated = plt.figure()
    target_save = Mock()
    unrelated_save = Mock()
    monkeypatch.setattr(target, "savefig", target_save)
    monkeypatch.setattr(unrelated, "savefig", unrelated_save)
    draw(ax, str(tmp_path / "图表"))
    target_save.assert_called_once()
    unrelated_save.assert_not_called()


def test_grr_part_positions_are_consistent_across_operators():
    fig, ax = plt.subplots()
    grr_plot(y=[10, 20, 21, 11], part=["A", "B", "B", "A"],
             op=["one", "one", "two", "two"], ax=ax)
    assert [[tick.get_text() for tick in child.get_xticklabels()]
            for child in ax.child_axes] == [["A", "B"], ["A", "B"]]


def test_representative_statistics_match_existing_reference_algorithms():
    from t_test import t_test_1sample, t_test_2samples
    from one_way_ANOVA import one_way_anova
    from cpk import cpk
    a, b = [1, 2, 4, 5, 7], [2, 3, 5, 8, 9]
    assert t_test_1sample(a, 3)["p"] == pytest.approx(stats.ttest_1samp(a, 3).pvalue)
    assert t_test_2samples(a, b)["p"] == pytest.approx(stats.ttest_ind(a, b, equal_var=False).pvalue)
    assert one_way_anova([a, b], ["A", "B"])["F"] == pytest.approx(stats.f_oneway(a, b).statistic)
    result = cpk(a, target=4, usl=10, lsl=0, print_out=False)
    assert result["Overall"]["cp"] == pytest.approx(10 / (6 * np.std(a, ddof=1)))


def test_describe_correlation_regression_known_results_smoke():
    from utilities import pearson_correlation
    result = describe([1, 2, 3, 4, 5])
    assert result["mean"] == 3
    assert result["var"] == 2.5
    assert result["Q1"] == 1.5
    assert result["Q3"] == 4.5
    x, y = [1, 2, 3, 4, 5], [1, 3, 2, 5, 4]
    corr = pearson_correlation(x, y, print_out=False)
    assert corr["r"] == pytest.approx(0.8)
    assert corr["p"] == pytest.approx(stats.pearsonr(x, y).pvalue)
    fit = linear_fit(x, y, print_out=False)
    assert fit["slope"] == pytest.approx(0.8)
    assert fit["intercept"] == pytest.approx(0.6)
    assert fit["R Square"] == pytest.approx(0.64)
    assert fit["SSE"] == pytest.approx(3.6)


def test_two_way_anova_grr_and_spc_known_results_smoke():
    from two_way_anova import two_way_anova
    from GRR import grr_master
    from control_chart import x_mR, xBar_R, xBar_S
    anova = two_way_anova([[[1, 2], [3, 4]], [[2, 4], [5, 8]]])
    assert anova["SSA"] == pytest.approx(10.125)
    assert anova["SSB"] == pytest.approx(15.125)
    assert anova["SSAB"] == pytest.approx(1.125)
    assert anova["MSE"] == pytest.approx(1.875)
    grr = grr_master(y=[1, 2, 3, 4, 1, 2, 3, 4],
        part=["A", "A", "B", "B"] * 2, op=["one"] * 4 + ["two"] * 4,
        mode="AIAG", inter="Off")
    assert grr == pytest.approx({"EV": 0.4, "AV": 0, "PV": 1.9,
                                "RR": 0.4, "TV": 2.3, "INT": 0})
    individuals = x_mR([1, 3, 2, 5], 2, sigma=1)
    assert individuals["bar1"] == 2.75
    assert individuals["ucl1"] == 5.75
    assert individuals["lcl1"] == -0.25
    for draw in (xBar_R, xBar_S):
        result = draw([[1, 2, 3], [2, 3, 5], [4, 5, 6]], mean=3, sigma=1)
        np.testing.assert_allclose(result["Y1"], [2, 10 / 3, 5])
        np.testing.assert_allclose(result["ucl1"], 4.732050807568877)
        np.testing.assert_allclose(result["lcl1"], 1.267949192431123)


def variable(value):
    return SimpleNamespace(get=lambda: value)
