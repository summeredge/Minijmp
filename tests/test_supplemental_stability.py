import math
import string
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from scipy.stats import f
from GRR import grr_nested

OP = ['A'] * 4 + ['B'] * 4
PART = [1, 1, 2, 2, 3, 3, 4, 4]


def test_nested_reference():
    result = grr_nested(y=[1,3,5,7,9,11,13,15], op=OP, part=PART)
    assert result == pytest.approx({'Distinct Categories': 1, 'P value operator': 1-f.cdf(8,1,2),
        'P value part': 1-f.cdf(8,2,4), 'GRR%': 100*math.sqrt(30/37),
        'GRR STD': math.sqrt(30), 'Repeatability STD': math.sqrt(2), 'Reproducibility STD': math.sqrt(28)})

@pytest.mark.parametrize('y', [[1]*8, [1,1,2,2,1,1,2,2], [1,1,1,1,2,2,2,2], [0,2]*4])
@pytest.mark.parametrize('hist', [None, 3])
def test_nested_zero_components(y, hist):
    output = []
    result = grr_nested(y=y, op=OP, part=PART, hist_std=hist, print_out=True, print_port=output.append)
    assert all(isinstance(v, (int, float)) and (math.isnan(v) or math.isfinite(v)) for v in result.values())
    assert all(result[k] >= 0 for k in ['GRR STD', 'Repeatability STD', 'Reproducibility STD'])
    if len(set(y)) == 1:
        assert math.isnan(result['P value operator'])
        assert math.isnan(result['P value part'])
        assert math.isnan(result['Distinct Categories'])
        assert result['GRR%'] == 0 if hist else math.isnan(result['GRR%'])
    assert 'not estimable' in '\n'.join(output)

@pytest.mark.parametrize('y,op,part', [([],[],[]), ([1]*8,OP,PART[:-1]),
    ([1]*4,['A']*4,[1,1,2,2]), ([1]*4,['A','A','B','B'],[1,2,3,4]),
    ([1]*4,['A','A','B','B'],[1,1,2,2]), ([1]*8,OP,[1,1,2,2]*2),
    ([1]*8,OP,[1,1,1,2,3,3,4,4]), ([float('inf')]*8,OP,PART)])
def test_nested_degenerate_design(y,op,part):
    with pytest.raises(ValueError):
        grr_nested(y=y,op=op,part=part)

@pytest.mark.parametrize('hist', [0,-1,float('nan'),float('inf')])
def test_nested_invalid_history(hist):
    with pytest.raises(ValueError, match='Historical'):
        grr_nested(y=[1]*8,op=OP,part=PART,hist_std=hist)
