from math import sqrt

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from GRR import type1_gage, gage_linearity


def test_type1_gage_definitions():
    result = type1_gage([9,10,11],10,12,50,6)
    assert result['sd'] == 1
    assert result['study_variation'] == 6
    assert result['cg'] == result['cgk'] == 1
    assert result['bias_p'] == 1
    result = type1_gage([9,10,11],7,12,50,6)
    assert result['cgk'] == 0
    assert result['bias_t'] == pytest.approx(3*sqrt(3))
    assert result['bias_p'] == pytest.approx(1-3*sqrt(3)/sqrt(29))
    assert type1_gage([10,10],10,12,50,6)['cg'] is None
    for readings in ([10], [10,np.nan]):
        with pytest.raises(ValueError):
            type1_gage(readings,10,12,50,6)


def test_gage_linearity_reference_and_invalid_pairs():
    import statsmodels.api as sm
    x = np.repeat([1.,3.,6.],3)
    y = x + .25*x + np.tile([-.1,.2,.1],3)
    parts = np.repeat(['a','b','c'],3)
    _, coef, grouped, (grid,_,lower,upper) = gage_linearity(y,x,parts)
    ref = sm.OLS(y-x, sm.add_constant(x)).fit()
    np.testing.assert_allclose([row[1] for row in coef], ref.params)
    np.testing.assert_allclose([row[-1] for row in coef], ref.pvalues)
    np.testing.assert_allclose(np.array([lower,upper]).T,ref.get_prediction(sm.add_constant(grid)).conf_int())
    for i, row in enumerate(grouped):
        assert row[-1] == pytest.approx(stats.ttest_1samp((y-x)[i*3:i*3+3],0).pvalue)
    with pytest.raises(ValueError,match='仅允许一个参考值'):
        gage_linearity(y,x,np.roll(parts,1))
