"""Independent tail references for the V1.4-H probability corrections."""
from math import erfc, exp, factorial, sqrt

import numpy as np
import pytest
from scipy.special import betainc
from scipy.stats import linregress


def f_tail(statistic, numerator, denominator):
    # Transform the F variate to the beta law at the small end of its support.
    return betainc(denominator / 2, numerator / 2,
                    denominator / (denominator + numerator * statistic))


def test_linear_fit_extreme_regression_and_coefficient_tails():
    from linear_fit import linear_fit

    x = np.arange(20)
    y = 10 + 2 * x + (-1.)**x * .05
    fit = linear_fit(x.tolist(), y.tolist(), print_out=False)
    ref = linregress(x, y)
    # Correlation-based linregress loses about 1e-10 relative precision here.
    assert fit['p slope'] == pytest.approx(ref.pvalue, rel=1e-8, abs=0)
    assert fit['p reg'] == pytest.approx(ref.pvalue, rel=1e-8, abs=0)
    intercept_t2 = (ref.intercept / ref.intercept_stderr)**2
    assert fit['p int.'] == pytest.approx(betainc(9, .5, 18/(18+intercept_t2)), rel=1e-8, abs=0)


def test_linear_fit_lack_of_fit_tail():
    from linear_fit import linear_fit

    x = np.repeat(np.arange(10), 3)
    y = x**2 + np.tile([-.01, 0, .01], 10)
    fit = linear_fit(x.tolist(), y.tolist(), print_out=False)
    ref = linregress(x, x**2)
    pure_error = 20 * .01**2
    lack = np.sum((x**2 - ref.slope*x - ref.intercept)**2)
    assert fit['p lack'] == pytest.approx(f_tail((lack/8)/(pure_error/20), 8, 20), rel=1e-9, abs=0)


def test_cpk_normal_upper_tail_nine_sigma():
    from cpk import nonconformance

    result = nonconformance([0], None, -9, 9, 0, 1, 1, print_out=False)
    expected = erfc(9/sqrt(2)) / 2
    for key in ['above_w', 'above_o', 'below_w', 'below_o']:
        assert result[key] == pytest.approx(expected, rel=1e-13, abs=0)


def test_one_way_anova_extreme_between_group_tail():
    from one_way_ANOVA import one_way_anova

    groups = [[shift-1, shift, shift+1] for shift in [-1e5, 0, 1e5]]
    result = one_way_anova(groups, ['A', 'B', 'C'])
    assert result['p'] == pytest.approx(f_tail(3e10, 2, 6), rel=1e-12, abs=0)


def test_crossed_anova_extreme_factor_and_interaction_tails():
    from two_way_anova import two_way_anova

    cells = [[[1e4*a+2e4*b+3e4*a*b+e for e in [-1, 0, 1]]
              for b in [-1, 1]] for a in [-1, 1]]
    result = two_way_anova(cells)
    for term, amplitude in [('A', 1e4), ('B', 2e4), ('AB', 3e4)]:
        assert result[f'p {term}'] == pytest.approx(f_tail(12*amplitude**2, 1, 8), rel=1e-10, abs=0)


def test_nested_grr_extreme_operator_and_part_tails():
    from GRR import grr_nested

    groups = [(1e9*operator + 1e4*part + error, operator, (operator, part))
              for operator in [-1, 0, 1] for part in [-1, 0, 1] for error in [-1, 0, 1]]
    y, operators, parts = map(list, zip(*groups))
    result = grr_nested(y, operators, parts)
    assert result['P value operator'] == pytest.approx(f_tail(9e18/3e8, 2, 6), rel=1e-12, abs=0)
    assert result['P value part'] == pytest.approx(f_tail(3e8, 6, 18), rel=1e-12, abs=0)


def test_continuous_normal_extreme_upper_and_equal_tails():
    from cont_plot import cont_dist

    expected = erfc(9/sqrt(2))/2
    for x in [-9, 9]:
        result = cont_dist(dist='norm', x=x, print_out=False,
                           **{'Mean': 0., 'Standard deviation': 1.})
        assert result['equal_tail']['x_left'] == pytest.approx(-9)
        assert result['equal_tail']['x_right'] == pytest.approx(9)
    assert result['right_acc_p'] == pytest.approx(expected, rel=1e-13, abs=0)


def test_poisson_inclusive_right_tail_and_cutoff():
    from poisson import poisson

    def tail(x):
        return exp(-1) * sum(1/factorial(k) for k in range(x, 100))

    assert poisson(1, x=30)['right_acc_p'] == pytest.approx(tail(30), rel=1e-12, abs=0)
    p = 1e-30
    result = poisson(1, pvalue=p)
    for x, actual, target in [(result['x_right'], result['right_acc_p'], p),
                              (result['equal_tail']['x_right'], result['equal_tail']['acc_p_right'], p/2)]:
        assert tail(x) <= target < tail(x-1)
        assert actual == pytest.approx(tail(x), rel=1e-12, abs=0)
