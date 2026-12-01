from math import gamma, pi, sqrt

from matplotlib.figure import Figure
import numpy as np
import pytest

from control_chart import x_plot
from stat_table import StatTable


def output(data, kind, *, historical=False):
    fig = Figure()
    independent = kind in ("Xbar", "R", "S")
    axes = fig.subplots(1 if independent else 2)
    entries = []
    plot_type = "XBAR_S" if kind in ("S", "Xbar-S") else "XBAR_R"
    x_plot(data, fig=fig, ax=axes if independent else None, axs=None if independent else axes,
           print_out=True, print_port=entries.append, detect_rules=True,
           one_chart=kind == "Xbar", chart_two_only=kind in ("R", "S"), plot_type=plot_type,
           mean=10 if historical else None, sigma=2 if historical else None)
    return fig, [value for value in entries if isinstance(value, StatTable)]


@pytest.mark.parametrize("kind,combined,panel", [
    ("Xbar", "Xbar-R", 0), ("R", "Xbar-R", 1), ("S", "Xbar-S", 1),
])
@pytest.mark.parametrize("historical", [True, False])
def test_independent_panel_equals_combination(kind, combined, panel, historical):
    data = [[2,3,4], [3,6], [30,42,86], [2,4]]
    figure, one = output(data, kind, historical=historical)
    _, two = output(data, combined, historical=historical)
    assert len(figure.axes) == 1
    assert one[0].values == [two[0].values[panel]]
    assert one[1].values == two[1+panel].values
    expected = [row for table in two[3:] for row in table.values if row[0] == kind]
    actual = [row for table in one[2:] for row in table.values]
    assert actual == expected


def test_f3_1_native_inputs_against_fixed_n_formulas():
    groups = [[1,2,3], [4,5,6], [7,8,9], [10,11,12]]
    mean_range = 2
    c4 = sqrt(2 / (3-1))*gamma(3/2)/gamma(1)
    for kind in ("Xbar", "R", "S"):
        _, tables = output(groups, kind)
        actual = np.array([row[2:] for row in tables[1].values])
        if kind == "Xbar":
            sigma = mean_range / (3/sqrt(pi))
            width = 3*sigma/sqrt(3)
            expected = [[3, mean, 6.5-width, 6.5, 6.5+width] for mean in (2,5,8,11)]
        elif kind == "R":
            # Published n=3 range constant D4 is rounded to 2.574.
            expected = [[3, 2, 0, 2, 2.574*mean_range]]*4
        else:
            expected = [[3, 1, 0, 1, 1+3*sqrt(1-c4*c4)/c4]]*4
        np.testing.assert_allclose(actual, expected, atol=.002)


@pytest.mark.parametrize("kind,panel", [("Xbar-S", 2), ("S", 1)])
def test_unequal_s_chart_with_historical_sigma_against_gamma_formula(kind, panel):
    groups = [[2, 4], [5, 6, 7], [4, 7, 10, 13]]
    _, tables = output(groups, kind, historical=True)
    for row, group in zip(tables[panel].values, groups):
        n = len(group)
        c4 = sqrt(2/(n-1))*gamma(n/2)/gamma((n-1)/2)
        center = 2*c4
        width = 6*sqrt(1-c4*c4)
        assert row[2:] == pytest.approx(
            [n, np.std(group, ddof=1), max(0, center-width), center, center+width])


def test_historical_s_chart_uses_independent_limits_and_reports_exceedance():
    groups = [[-4.8, 0., 4.8], [-1., 0., 1.]]
    entries = []
    fig = Figure()
    result = x_plot(groups, ax=fig.subplots(), chart_two_only=True,
                    plot_type="XBAR_S", mean=0, sigma=2,
                    xLabels=['高变异', '稳定'], print_out=True,
                    print_port=entries.append, detect_rules=True)

    c4 = sqrt(pi) / 2
    center = c4 * 2
    upper = center + 3 * 2 * sqrt(1 - c4*c4)
    assert center == pytest.approx(1.7724538509)
    assert upper == pytest.approx(4.551963, abs=1e-6)
    assert result['bar2'] == pytest.approx([center, center])
    assert result['ucl2'] == pytest.approx([upper, upper])

    chart = next(line for line in entries
                 if isinstance(line, StatTable) and line.title == 'S 图（子组标准差）')
    assert chart.values[0][3:] == pytest.approx([4.8, 0., center, upper])
    alarm = next(line for line in entries
                 if isinstance(line, StatTable) and line.title == '异常点记录')
    assert len(alarm.values) == 1
    assert alarm.values[0][:3] == ['S', 1, '高变异']
    assert alarm.values[0][3:7] == pytest.approx([4.8, 0., center, upper])
    assert alarm.values[0][7:] == ['越限', '超出控制限', '1-1']
