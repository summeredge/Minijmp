from matplotlib.figure import Figure
import pytest

from control_chart import x_plot


def test_median_chart_limits_and_flags_match_iso_manual_reference():
    groups = [[8, 9, 10], [9, 10, 11], [10, 11, 12], [27, 28, 29]]
    report = []
    axis = Figure().add_subplot()
    result = x_plot(groups, plot_type='MEDIAN', ax=axis, print_out=True,
                    detect_rules=True, print_port=report.append)
    # ISO 7870-2:2013 Table 4, n=3: 1.187 × 2; mean of medians = 14.5.
    assert [result['lcl1'], result['bar1'], result['ucl1']] == pytest.approx([12.126, 14.5, 16.874])
    assert list(axis.lines[0].get_ydata()) == [9, 10, 11, 28]
    assert list(axis.collections[0].get_offsets()[:, 0]) == [0, 1, 2, 3]


def test_median_chart_rejects_unequal_groups_and_supports_even_groups():
    with pytest.raises(ValueError, match='等大小'):
        x_plot([[1, 2], [1, 2, 3]], plot_type='MEDIAN')
    result = x_plot([[1, 3], [3, 5]], plot_type='MEDIAN', ax=Figure().add_subplot())
    assert [result['lcl1'], result['bar1'], result['ucl1']] == pytest.approx([-.76, 3, 6.76])
