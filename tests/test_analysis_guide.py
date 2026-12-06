from unittest.mock import Mock

import pandas as pd
import pytest

from analysis_guide import GUIDE
from one_way_ANOVA import one_way_anova
from t_test import t_test_1sample
from test_capability_dialog import dispose
from utilities import hypothesis_conclusion


def test_guide_opens_selected_tools(tk_root, monkeypatch):
    from MiniJMP import Minijmp
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    app = Minijmp(tk_root)
    dialog = app.analysis_guide()
    try:
        for methods_by_structure in GUIDE.values():
            for methods in methods_by_structure.values():
                for _, action, _ in methods:
                    name = action[0] if isinstance(action, tuple) else action
                    assert name in dialog.doe_actions or callable(getattr(app, name))
        for purpose, structure, method in [
            ('比较总体均值', '两个独立样本', 'mean_2samples'),
            ('比较总体均值', '两次配对测量', 'paired_t'),
            ('判断过程稳定性', '连续单值，常规监控', 'cChartIMR'),
            ('判断过程稳定性', '不合格品数，样本量变化', 'cChartP'),
            ('判断过程稳定性', '缺陷数，检验机会变化', 'cChartU'),
        ]:
            launched = Mock()
            monkeypatch.setattr(app, method, launched)
            dialog.purpose.set(purpose)
            dialog.select_purpose()
            dialog.structure.set(structure)
            dialog.show_methods()
            dialog.options.winfo_children()[0].invoke()
            launched.assert_called_once_with()
    finally:
        dialog.main.destroy()
        dispose(app)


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


def test_normality_dialog_reports_actual_alpha(tk_root, monkeypatch):
    from MiniJMP import Minijmp
    from basic_dialogs import NormTestDialog
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    monkeypatch.setattr('basic_dialogs.norm_test', lambda *args, **kwargs: {
        'shapiro p': .04, 'shapiro s': .8, 'AD p': .06, 'AD s': .4})
    app = Minijmp(tk_root)
    source = app.addSheet('正态性数据', pd.DataFrame({'x': [1, 2, 3, 4]}))
    dialog = NormTestDialog(source, source.model.df, title='正态性检验', app=app)
    try:
        dialog.xvar.set('x')
        dialog.alpha.set(.05)
        dialog.apply()
        report = source.tOut.T.get('1.0', 'end')
        assert 'Shapiro–Wilk（α=0.05）：拒绝原假设。' in report
        assert 'Anderson–Darling（α=0.05）：未拒绝原假设。' in report
    finally:
        dialog.main.destroy()
        dispose(app)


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
