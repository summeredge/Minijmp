from unittest.mock import Mock

import pandas as pd
import pytest

from analysis_guide_catalog import GUIDE
from one_way_ANOVA import one_way_anova
from t_test import t_test_1sample
from utilities import hypothesis_conclusion


def test_hypothesis_text_uses_full_precision_and_the_selected_alpha():
    assert hypothesis_conclusion(.04999, .05) == '拒绝原假设'
    assert hypothesis_conclusion(.05001, .05) == '未拒绝原假设'
    assert hypothesis_conclusion(float('nan'), .05) == '检验结论不可用'
    for alpha, expected in [(.05, '拒绝原假设'), (.001, '未拒绝原假设')]:
        lines = []
        result = t_test_1sample([], 0, sample_mean=1, sample_std=1, sample_n=9,
                                alpha=alpha, print_out=True, print_port=lines.append)
        assert result['p'] == pytest.approx(.01707168123)
        assert f'双侧（α={alpha:g}）：{expected}。' in lines


def test_anova_report_explains_omnibus_result():
    lines = []
    one_way_anova([[1, 2, 3], [10, 11, 12]], ['a', 'b'], print_out=True,
                  print_port=lines.append, alpha=.01)
    assert '整体 F 检验（α=0.01）：拒绝原假设。' in lines
    assert any('多重比较' in line for line in lines)


def test_web_guide_preserves_purposes_and_routes_to_live_analyses():
    from analysis_guide_catalog import web_analysis_guide
    from workspace_api import analysis_catalog

    guide = web_analysis_guide()
    assert list(guide) == list(GUIDE)
    destinations = set(analysis_catalog()) | {'create_fractional', 'create_ccd'}
    for purpose, structures in GUIDE.items():
        assert list(guide[purpose]) == list(structures)
        for structure, methods in structures.items():
            options = guide[purpose][structure]
            assert [option['label'] for option in options] == [label for label, _, _ in methods]
            for option in options:
                assert option['reason']
                assert option['destinations']
                assert set(option['destinations']) <= destinations
    assert guide['比较总体均值']['两个独立样本'][0]['destinations'] == ('two_sample_t',)
