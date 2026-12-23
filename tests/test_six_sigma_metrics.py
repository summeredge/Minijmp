"""Hand-calculated quality metrics and production Tk entry."""
from math import inf

import pandas as pd
import pytest

from quality_tools import six_sigma_metrics, six_sigma_yields
def test_independent_metrics():
    result = {name: value for name, value, _ in six_sigma_metrics(100, 50, 1000, 20)}
    assert result == pytest.approx({
        'DPU': .5, 'DPO': .05, 'DPMO': 50_000, '不合格率': .2,
        'PPM': 200_000, '产品合格率': .8, '机会合格率': .95,
        'Sigma Level': 1.6448536269514722,
    })
    assert six_sigma_metrics(100, 50, 1000, 20, shift=True)[-1][1] == pytest.approx(3.1448536269514722)
    assert six_sigma_metrics(defects=0, opportunities=100)[-1][1] == inf
    assert six_sigma_metrics(defects=100, opportunities=100)[-1][1] == -inf
    assert six_sigma_metrics(defects=99_999_999_999_999_999, opportunities=10**17)[-1][1] == pytest.approx(-8.493793224109599)
    assert six_sigma_metrics(units=10, rejected=2)[4][1] == 200_000
    assert six_sigma_metrics(defects=0, opportunities=0)[1][1:] == (None, '缺陷机会数为零')
    with pytest.raises(ValueError, match='超过'):
        six_sigma_metrics(defects=100, opportunities=99)
    with pytest.raises(ValueError, match='非负整数'):
        six_sigma_metrics(defects=1.25)


def test_independent_yields():
    rows = six_sigma_yields([('一', 100, 90, None), ('二', None, None, .8), ('三', 20, 15, None)])
    assert [row[3] for row in rows] == pytest.approx([.9, .8, .75])
    assert [row[4] for row in rows] == pytest.approx([.9, .72, .54])
    with pytest.raises(ValueError, match='大于零'):
        six_sigma_yields([('一', 0, 0, None)])
