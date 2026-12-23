from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest


def test_cube_plot_three_factors_fixed_slice_and_unobserved_corner():
    from doe_analysis import analyze_factorial, cube_plot_points
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial

    factors = tuple(FactorSpec(name, name, -1, 1) for name in 'ABCD')
    frame, metadata = create_factorial(DesignSpec('cube', factors, ('Y',),
                                                 seed=7, design_type='two_level_full'), replicates=2)
    a, b, c, d = (frame[f'设定_{key}'] for key in 'ABCD')
    frame['响应_Y'] = 30 + 2*a - 4*b + 8*c + 16*d
    missing = (a == 1) & (b == 1) & (c == 1) & (d == 1)
    frame.loc[missing, '响应_Y'] = np.nan
    result = analyze_factorial(frame, metadata, 'Y', order=1, ss_type='III')
    expected = [40, 56, 32, 48, 44, 60, 36, None]
    for fitted in (False, True):
        rows = cube_plot_points(result, list('ABC'), {'D': 1}, fitted)
        assert rows[-1] == ((1, 1, 1), None)
        np.testing.assert_allclose([v for _, v in rows[:-1]], expected[:-1])
    with pytest.raises(ValueError, match='固定'):
        cube_plot_points(result, list('ABC'), {'D': 0})
