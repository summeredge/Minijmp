"""分布拟合呈现契约；代表值在 G3 修改前以 SciPy 1.15.3 实际计算。"""
import ast
import inspect
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from scipy import stats
from scipy.special import gammaln

import basic_dialogs
import dist_fit
import sb_hist_dialog
from test_g1_text_output import viewer


DATA = [1., 2., 3., 4., 2., 12., 3., 12., 3., 2., 40., 3., 2.]
# 名称、函数、表内参数顺序、原始 fits、ABL、AD 统计量及 p 值。
CASES = [
    ('Normal', 'fit_norm', ['总体均值 mu', '总体标准差 sigma'],
     (6.846153846153846, 10.59753236879663),
     (97.22799730769651, 102.42799730769651, 102.35789602261958),
     (2.4640161940626157, 1.188665222608914e-6)),
    ("Student's t", 'fit_t', ['位置 loc', '尺度 scale', '自由度 df'],
     (2.5817802627945747, .7843199376161987, .7427137276103728),
     (69.78246880323393, 78.4491354699006, 77.47731687561854),
     (1.246668065280291, None)),
    ('Gamma', 'fit_gamma', ['形状 shape', '尺度 scale'],
     (.9664322484856769, 7.08394598470946),
     (76.00593557093752, 81.20593557093753, 81.1358342858606),
     (1.4892588133109435, .005)),
    ('Lognormal', 'fit_lognorm', ['对数均值 mu', '对数标准差 sigma'],
     (3.7584322754649038, .9933117805172876),
     (70.10141881485742, 75.30141881485743, 75.2313175297805),
     (.9599936250108758, .010499825582920466)),
    ('Exponential', 'fit_expon', ['尺度 scale (均值)'],
     (6.846153846153846,),
     (76.01586231903566, 78.37949868267202, 78.5808116764972),
     (1.5326237776493201, .02452906831054283)),
    ('Weibull', 'fit_weibull', ['尺度 scale', '形状 shape'],
     (6.346110156213206, .8881557995025409),
     (75.6042544843507, 80.80425448435071, 80.73415319927378),
     (1.2945953007205286, None)),
]
ORDER = ['Lognormal', 'Exponential', "Student's t", 'Weibull', 'Gamma', 'Normal']
WEIGHTS = [.6502410352089961, .13953328621279976, .1347585677096287,
           .0415096231215674, .03395665096429965, 8.367827083628719e-7]


@pytest.fixture
def tables(monkeypatch):
    captured = []
    original = dist_fit.gen_table
    def capture(rows):
        table = original(rows)
        captured.append(table)
        return table
    monkeypatch.setattr(dist_fit, 'gen_table', capture)
    return captured


def formatted(values):
    return ['*' if value is None else '%.3f' % value for value in values]


def reference_rv(name, fits):
    if name == 'Normal':
        return stats.norm(*fits)
    if name == "Student's t":
        return stats.t(fits[2], loc=fits[0], scale=fits[1])
    if name == 'Gamma':
        return stats.gamma(fits[0], loc=0, scale=fits[1])
    if name == 'Lognormal':
        return stats.lognorm(fits[1], loc=0, scale=fits[0])
    if name == 'Exponential':
        return stats.expon(loc=0, scale=fits[0])
    return stats.weibull_min(fits[1], loc=0, scale=fits[0])


@pytest.mark.parametrize('fit', [dist_fit.fit_t, dist_fit.fit_weibull])
def test_bimodal_fit_retains_ad_without_uncalibrated_p(fit):
    sample = np.r_[np.linspace(1, 1.05, 1600), np.linspace(8, 8.05, 1600)]
    lines = []
    rv = fit(sample.tolist(), print_port=lines.append)['rv']
    probability = rv.cdf(np.sort(sample))
    reference = -len(sample) - sum(
        (2 * i + 1) * np.log(probability[i] * (1 - probability[-1 - i]))
        for i in range(len(sample))
    ) / len(sample)
    report = next(item for item in lines if isinstance(item, dist_fit.StatTable) and item.title.endswith('拟合优度'))
    assert report.values[0][1] == pytest.approx(reference)
    assert report.values[0][2] is None
    assert report.display[0][2] == '*'


@pytest.mark.parametrize('case', CASES, ids=[case[0] for case in CASES])
@pytest.mark.parametrize('print_out', [False, True])
def test_all_fits_values_fields_parameter_order_and_output_switch(case, print_out, tables, capsys):
    name, function, labels, fits, abl, gof = case
    lines = []
    result = getattr(dist_fit, function)(DATA, print_out=print_out, print_port=lines.append)
    assert type(result) is dict and list(result) == ['fits', 'ABL', 'rv']
    assert type(result['fits']) is tuple and type(result['ABL']) is tuple
    expected_types = {
        'fit_norm': [float, float],
        'fit_t': [np.float64, np.float64, np.float64],
        'fit_gamma': [float, np.float64],
        'fit_lognorm': [np.float64, np.float64],
        'fit_expon': [float],
        'fit_weibull': [np.float64, np.float64],
    }
    assert [type(x) for x in result['fits']] == expected_types[function]
    assert all(type(x) is float for x in result['ABL'])
    assert result['fits'] == pytest.approx(fits, rel=2e-6)
    assert result['ABL'] == pytest.approx(abl, rel=2e-6)
    reference = reference_rv(name, fits)
    assert type(result['rv']) is type(reference)
    assert result['rv'].dist.name == reference.dist.name
    assert result['rv'].args == pytest.approx(reference.args, rel=2e-6)
    assert result['rv'].kwds == pytest.approx(reference.kwds, rel=2e-6)
    np.testing.assert_allclose(result['rv'].pdf(DATA), reference.pdf(DATA), rtol=2e-6)
    fitted_distribution = name if name in ['Lognormal', 'Gamma', 'Exponential'] else None
    statistic, p = dist_fit.goodness_of_fit(result['rv'], DATA, normal=name == 'Normal',
                                           fitted_distribution=fitted_distribution)
    assert statistic == pytest.approx(gof[0], rel=2e-6)
    assert p is None if gof[1] is None else p == pytest.approx(gof[1], rel=2e-6)
    silent = getattr(dist_fit, function)(DATA, print_out=False, print_port=lines.append)
    for key in ['fits', 'ABL']:
        assert result[key] == silent[key]
        assert [type(x) for x in result[key]] == [type(x) for x in silent[key]]
    if not print_out:
        assert tables == [] and lines == []
    else:
        with_intervals = name in ('Normal', 'Lognormal')
        assert len(tables) == (5 if with_intervals else 3)
        assert tables[0].field_names == ['参数', '估计值']
        displayed = (np.log(fits[0]), fits[1]) if name == 'Lognormal' else fits
        assert tables[0].rows == [list(row) for row in zip(labels, formatted(displayed))]
        offset = 2 if with_intervals else 0
        if with_intervals:
            assert tables[1].field_names == ['参数', '估计值', '标准误', '置信下限', '置信上限']
            assert [row[0] for row in tables[1].rows] == ['mu', 'sigma']
            assert tables[2].field_names == ['百分比', '百分位数', '标准误', '置信下限', '置信上限']
            assert [row[0] for row in tables[2].rows] == ['5', '50', '95']
        assert tables[1 + offset].field_names == ['-2*LogLikelihood', 'AICc', 'BIC']
        assert tables[1 + offset].rows == [formatted(abl)]
        assert tables[2 + offset].field_names == ['拟合优度方法', 'AD 统计量', '近似 p 值']
        assert tables[2 + offset].rows == [['Anderson-Darling', *formatted(gof)]]
        text = '\n'.join(lines)
        assert '样本量 N = 13' in text
        assert name in text
        assert text.index('---- 分布拟合 ----') < text.index('样本量 N') < text.index('候选分布')
        assert ('参数置信区间：现有方法未计算' in text) is (name not in ('Normal', 'Lognormal'))
        assert ('渐近近似' in text) is (name in ('Normal', 'Lognormal'))
        assert 'p = 0.000' in text and '不代表概率严格为零' in text
        assert '未拒绝 H0 不等于证明' in text
        assert '未进行分布专用校准' not in text
        for table in tables:
            for column in table.field_names:
                assert table.align[column] == (
                    'l' if column in ['参数', '拟合优度方法', '百分比'] else 'r')
        if name == "Student's t":
            assert '并非标准差' in text
        if name == 'Lognormal':
            assert 'ln(X)' in text and '无偏样本标准差' in text
            assert 'AICc/BIC 按最大似然估计计算' in text and 'SciPy scale = exp(mu)' in text
        if name in ['Gamma', 'Lognormal', 'Exponential', 'Weibull']:
            assert '位置固定为 0' in text
    assert capsys.readouterr().out == ''


def test_parameter_and_percentile_intervals_match_phase6_native_percentiles():
    """Phase 6 normal_ties：原生百分位数 55.5720/62.55/69.5280，SE 1.03448/0.670773。"""
    values = [59, 61, 55, 66, 52, 60, 61, 51, 60, 61, 56, 65, 63, 58, 59, 61,
              62, 65, 63, 62, 63, 64, 65, 64, 68, 64, 69, 62, 64, 67, 65,
              66, 62, 66, 65, 60, 68, 62, 68, 70]
    lines, tables = [], []
    original = dist_fit.gen_table
    dist_fit.gen_table = lambda rows: tables.append(original(rows)) or tables[-1]
    try:
        dist_fit.fit_norm(values, print_port=lines.append)
    finally:
        dist_fit.gen_table = original
    percentiles = tables[2]
    assert [row[1] for row in percentiles.rows] == ['55.572', '62.550', '69.528']
    assert [row[2] for row in percentiles.rows] == ['1.034', '0.671', '1.034']
    # 参数表：mu 的 SE = s/sqrt(n)，sigma 的 SE = s*sqrt(1-c4^2)。
    params = tables[1]
    assert [row[0] for row in params.rows] == ['mu', 'sigma']
    se = np.std(values, ddof=1)
    c4_check = np.sqrt(2 / (len(values) - 1)) * np.exp(
        gammaln(len(values) / 2) - gammaln((len(values) - 1) / 2))
    assert float(params.rows[0][2]) == pytest.approx(se / len(values)**.5, abs=.0006)
    assert float(params.rows[1][2]) == pytest.approx(se * np.sqrt(1 - c4_check**2), abs=.0006)

    # 独立参考：方差 sigma^2/n + z^2 sigma^2 (1-c4^2)，正态分位数展开。
    n = len(values)
    s = np.std(values, ddof=1)
    c4 = np.sqrt(2 / (n - 1)) * np.exp(
        gammaln(n / 2) - gammaln((n - 1) / 2))
    for pct, row in zip((5, 50, 95), percentiles.rows):
        z = stats.norm.ppf(pct / 100)
        expected_se = np.sqrt(s**2 / n + z**2 * s**2 * (1 - c4**2))
        assert float(row[2]) == pytest.approx(expected_se, abs=.0006)
    log_tables, log_lines = [], []
    dist_fit.gen_table = lambda rows: log_tables.append(original(rows)) or log_tables[-1]
    try:
        dist_fit.fit_lognorm(values, print_port=log_lines.append)
    finally:
        dist_fit.gen_table = original
    log_percentiles = log_tables[2]
    assert [row[1] for row in log_percentiles.rows] == ['55.615', '62.404', '70.022']
    assert [row[2] for row in log_percentiles.rows] == ['0.950', '0.691', '1.196']


def test_normal_information_criteria_use_mle_without_changing_sample_fit():
    # 独立闭式参考：sigma_MLE² = SSE/N，-2LL = N[log(2*pi*sigma_MLE²)+1]。
    n = len(DATA)
    mean = sum(DATA) / n
    variance = sum((x - mean) ** 2 for x in DATA) / n
    minus_2ll = n * (np.log(2 * np.pi * variance) + 1)
    expected = (minus_2ll, minus_2ll + 4 * n / (n - 3),
                minus_2ll + 2 * np.log(n))
    result = dist_fit.fit_norm(DATA, print_out=False)
    assert result['ABL'] == pytest.approx(expected, rel=1e-12)
    assert result['fits'] == CASES[0][3]
    assert result['fits'] == pytest.approx((mean, np.sqrt(variance * n / (n - 1))), rel=1e-14)
    assert result['rv'].args == result['fits']
    old_minus_2ll = -2 * sum(stats.norm.logpdf(DATA, *result['fits']))
    assert old_minus_2ll - minus_2ll == pytest.approx(.0405551997559, abs=1e-12)

    comparison = dist_fit.compare_dist(DATA, print_out=False)
    aiccs = dict((case[0], case[4][1]) for case in CASES)
    aiccs['Normal'] = expected[1]
    relative = {name: np.exp(-.5 * (aicc - min(aiccs.values())))
                for name, aicc in aiccs.items()}
    for name, _, _, weight in comparison:
        assert weight == pytest.approx(relative[name] / sum(relative.values()), rel=1e-12)


def test_fitted_distribution_calibrations_match_phase6_native_values():
    normal_ties = [59, 61, 55, 66, 52, 60, 61, 51, 60, 61, 56, 65, 63, 58, 59, 61,
                   62, 65, 63, 62, 63, 64, 65, 64, 68, 64, 69, 62, 64, 67, 65,
                   66, 62, 66, 65, 60, 68, 62, 68, 70]

    log_fit = dist_fit.fit_lognorm(DATA, print_out=False)
    log_values = np.log(DATA)
    assert log_fit['fits'][1] == pytest.approx(np.std(log_values, ddof=1))
    assert log_fit['fits'][1] / np.std(log_values, ddof=0) == pytest.approx(np.sqrt(len(DATA) / (len(DATA) - 1)))
    log_mean = np.mean(log_values)
    mle_sigma = np.std(log_values, ddof=0)
    log_likelihood = np.sum(stats.norm.logpdf(log_values, log_mean, mle_sigma) - log_values)
    n = len(DATA)
    minus_2_log_likelihood = -2 * log_likelihood
    assert log_fit['ABL'] == pytest.approx((
        minus_2_log_likelihood,
        minus_2_log_likelihood + 2 * 2 * n / (n - 2 - 1),
        minus_2_log_likelihood + np.log(n) * 2,
    ))
    log_ad, log_p = dist_fit.goodness_of_fit(
        log_fit['rv'], DATA, fitted_distribution='Lognormal')
    assert log_ad == pytest.approx(stats.anderson(log_values, dist='norm').statistic)
    assert log_ad == pytest.approx(.960, abs=.0005)
    assert log_p == pytest.approx(.010, abs=.0005)
    assert log_p > .01

    exponential_fit = dist_fit.fit_expon(DATA, print_out=False)
    _, exponential_p = dist_fit.goodness_of_fit(
        exponential_fit['rv'], DATA, fitted_distribution='Exponential')
    _, generic_p = dist_fit.goodness_of_fit(exponential_fit['rv'], DATA)
    assert exponential_p == pytest.approx(.025, abs=.0005)
    assert exponential_p > .01
    assert generic_p is None

    extreme_exponential_fit = dist_fit.fit_expon(normal_ties, print_out=False)
    _, extreme_exponential_p = dist_fit.goodness_of_fit(
        extreme_exponential_fit['rv'], normal_ties, fitted_distribution='Exponential')
    assert extreme_exponential_p < .003

    gamma_fit = dist_fit.fit_gamma(normal_ties, print_out=False)
    _, gamma_p = dist_fit.goodness_of_fit(
        gamma_fit['rv'], normal_ties, fitted_distribution='Gamma')
    assert gamma_p == pytest.approx(.091, abs=.0005)
    boundary_gamma_fit = dist_fit.fit_gamma(DATA, print_out=False)
    _, boundary_gamma_p = dist_fit.goodness_of_fit(
        boundary_gamma_fit['rv'], DATA, fitted_distribution='Gamma')
    assert boundary_gamma_p <= .005


@pytest.mark.parametrize('print_out', [False, True])
def test_comparison_actual_order_weights_fields_and_selection(print_out, tables):
    lines = []
    result = dist_fit.compare_dist(DATA, print_out=print_out, print_port=lines.append)
    assert type(result) is list
    assert [row[0] for row in result] == ORDER
    assert [row[-1] for row in result] == pytest.approx(WEIGHTS, rel=2e-6)
    for row in result:
        assert type(row) is list and len(row) == 4
        assert row[1] is row[2]['ABL']
        assert type(row[-1]) is float
    if print_out:
        comparison = tables[-1]
        assert comparison.field_names == ['分布', 'AICc', 'AICc 权重', 'BIC', '-2*LogLikelihood']
        expected = {case[0]: case[4] for case in CASES}
        assert comparison.rows == [[name, *formatted([expected[name][1], weight, expected[name][2], expected[name][0]])]
                                   for name, weight in zip(ORDER, WEIGHTS)]
        assert comparison.align['分布'] == 'l'
        assert all(comparison.align[column] == 'r' for column in comparison.field_names[1:])
        assert '不是模型为真或必为最佳模型的概率' in '\n'.join(lines)
        assert 'AD 用于检验分布相容性，不参与此处排序' in '\n'.join(lines)
    else:
        assert lines == [] and tables == []


@pytest.mark.parametrize('selected', [['Gamma'], ['Weibull', 'Normal'], [], ['Unknown']])
def test_selected_models_and_single_model_comparison_gate(selected, tables):
    lines = []
    result = dist_fit.compare_dist(DATA, selected=selected, print_port=lines.append)
    assert {row[0] for row in result} == set(selected) - {'Unknown'}
    assert ('---- 分布比较 ----' in '\n'.join(lines)) == (len(selected) > 1)
    if len(selected) == 1 and selected != ['Unknown']:
        assert result[0][-1] == 1.
        assert len(tables) == 3


def test_small_sample_missing_aicc_and_weights_preserve_nan_order(tables):
    result = dist_fit.compare_dist([1., 2., 3.], print_port=lambda line: None)
    assert [row[0] for row in result] == [case[0] for case in CASES]
    assert all(np.isnan(row[-1]) for row in result)
    comparison = tables[-1]
    assert [row[2] for row in comparison.rows] == ['*'] * 6
    assert [row[1] for row in comparison.rows] == ['*', '*', '*', '*', '16.159', '*']
    assert tables[3].rows == [['7.297', '*', '9.494']]
    lines = []
    dist_fit.compare_dist([1., 2., 3.], print_port=lines.append, selected=['Normal', 'Exponential'])
    assert 'AICc 或权重为 * 时，现有排序不提供有效的优劣结论。' in lines


@pytest.mark.parametrize('print_out', [False, True])
def test_failed_candidates_are_reported_and_excluded_without_altering_valid_fits(print_out, tables):
    lines = []
    result = dist_fit.compare_dist([-2., -1., 0., 1., 2.], print_out=print_out, print_port=lines.append)
    assert [row[0] for row in result] == ['Normal', "Student's t"]
    # N=5、均值0、MLE方差2 的独立正态似然参考。
    minus_2ll = 5 * (np.log(2 * np.pi * 2) + 1)
    assert result[0][1] == pytest.approx((minus_2ll, minus_2ll + 10, minus_2ll + 2 * np.log(5)))
    old_weight = .999951898116555
    expected_weight = 1 / (1 + (1 / old_weight - 1) * np.exp((minus_2ll - 17.770838991417502) / 2))
    assert result[0][-1] == pytest.approx(expected_weight, rel=1e-12)
    if print_out:
        assert sum('拟合失败' in line for line in lines) == 4
        assert [row[0] for row in tables[-1].rows] == ['Normal', "Student's t"]
    else:
        assert lines == [] and tables == []


def test_all_failed_candidates_explain_no_comparison_without_building_empty_table(tables):
    for print_out in [True, False]:
        lines = []
        result = dist_fit.compare_dist([-2., -1., 0.], selected=['Gamma', 'Lognormal'],
            print_out=print_out, print_port=lines.append)
        assert type(result) is list and result == []
        assert tables == []
        if print_out:
            assert sum('拟合失败' in line for line in lines) == 2
            assert '无法比较：没有成功拟合的候选分布。' in lines
            assert not any('排序沿用' in line for line in lines)
        else:
            assert lines == []


def test_shared_table_missing_cells_are_not_invented(tables):
    lines = []
    assert dist_fit.print_table('测试 Distribution', ['参数 shape'], [None],
        (np.nan, None, 1.23456), np.nan, None, print_port=lines.append) is None
    assert tables[0].rows == [['参数 shape', '*']]
    assert tables[1].rows == [['*', '*', '1.235']]
    assert tables[2].rows == [['Anderson-Darling', '*', '*']]
    assert '* 表示不可用或未计算' in '\n'.join(lines)


def variable(value):
    return SimpleNamespace(get=lambda: value)


def test_fit_dialog_apply_cleans_selected_data_and_routes_actual_reports(monkeypatch, tables):
    lines = []
    calls = Mock(wraps=dist_fit.compare_dist)
    monkeypatch.setattr(basic_dialogs, 'compare_dist', calls)
    column = '很长的中文测量变量名称 Mixed ASCII'
    frame = pd.DataFrame({column: [*DATA, 'bad', None, np.nan, '5']})
    original = frame.copy(deep=True)
    selected = ['Gamma', 'Lognormal', 'Weibull']
    dialog = SimpleNamespace(remember_columns=Mock(), df=frame, xvar=variable(column), dists=[case[0] for case in CASES],
        picks={case[0]: variable(case[0] in selected) for case in CASES},
        app=SimpleNamespace(print=lines.append))
    assert basic_dialogs.FitDistDialog.apply(dialog) is None
    from stat_table import StatTable
    assert sum(isinstance(line, StatTable) for line in lines) == 12
    assert calls.call_args.args == ([*DATA, 5.],)
    assert calls.call_args.kwargs == dict(print_out=True, print_port=lines.append, selected=selected)
    pd.testing.assert_frame_equal(frame, original)
    expected = dist_fit.compare_dist([*DATA, 5.], selected=selected, print_out=False)
    assert tables[-1].rows == [[r[0], *formatted([r[1][1], r[-1], r[1][2], r[1][0]])] for r in expected]
    assert '样本量 N = 14' in lines
    assert column in '\n'.join(lines)


@pytest.mark.parametrize('fit_enabled, distribution, failed', [
    (False, 'Lognormal', False), (True, 'Lognormal', False), (True, 'Gamma', True)])
def test_histogram_apply_uses_same_frozen_rv_and_curve_without_changing_source(monkeypatch, fit_enabled, distribution, failed):
    comparison = Mock(wraps=dist_fit.compare_dist)
    plotting = Mock(wraps=sb_hist_dialog.histo_n_fit)
    monkeypatch.setattr(sb_hist_dialog, 'compare_dist', comparison)
    monkeypatch.setattr(sb_hist_dialog, 'histo_n_fit', plotting)
    dialog = object.__new__(sb_hist_dialog.singleHistoDialog)
    values = [-x for x in DATA] if failed else DATA
    dialog.df = pd.DataFrame({'测量 Column': [*values, 'bad', None, '5']})
    original = dialog.df.copy(deep=True)
    dialog.xvar, dialog.dist = variable('测量 Column'), variable(distribution)
    dialog.stat, dialog.fit_dist = variable('density'), variable(fit_enabled)
    dialog.get_x_plot_settings, dialog.get_misc_plot_settings, dialog.get_histo_setting = Mock(), Mock(), Mock()
    lines = []
    dialog.app = SimpleNamespace(print=lines.append)
    dialog.error = Mock()
    figure = Figure()
    dialog.showPlotViewer = Mock(return_value=SimpleNamespace(fig=figure))
    dialog.xlabel_v, dialog.x_min_v, dialog.x_max_v = '', None, None
    dialog.bins_v, dialog.binwidth_v = 'auto', None
    dialog.ax_margin_v, dialog.show_legend_v, dialog.grid_v = .1, False, False
    assert dialog.apply() is None
    pd.testing.assert_frame_equal(dialog.df, original)
    assert dialog.working_df['测量 Column'].dropna().tolist() == [*values, 5.]
    if failed:
        dialog.error.assert_called_once_with(
            '无法使用所选分布进行拟合。', preview_failed=False)
    else:
        dialog.error.assert_not_called()
    assert plotting.call_args.kwargs['fig'] is figure
    rv = plotting.call_args.kwargs['rv']
    if fit_enabled:
        assert comparison.call_args.args == ([*values, 5.],)
        assert comparison.call_args.kwargs == dict(print_out=True, print_port=lines.append, selected=[distribution])
        if failed:
            assert rv is None and len(figure.axes) == 1
            assert any('拟合失败' in line for line in lines)
            return
        from stat_table import StatTable
        assert sum(isinstance(line, StatTable) for line in lines) == (
            5 if distribution == 'Lognormal' else 3)
        expected = dist_fit.fit_lognorm([*DATA, 5.], print_out=False)['rv']
        np.testing.assert_array_equal(rv.pdf(DATA), expected.pdf(DATA))
        assert len(figure.axes) == 2
        curve = figure.axes[1].lines[0]
        assert len(curve.get_xdata()) == 100
        np.testing.assert_array_equal(curve.get_ydata(), rv.pdf(curve.get_xdata()))
        assert '样本量 N = 14' in lines
        assert '---- 分布比较 ----' not in '\n'.join(lines)
    else:
        comparison.assert_not_called()
        assert rv is None and len(figure.axes) == 1
        assert not any('分布拟合' in line for line in lines)


def test_histogram_empty_input_protection_prevents_fit_and_plot(monkeypatch):
    comparison = Mock()
    monkeypatch.setattr(sb_hist_dialog, 'compare_dist', comparison)
    dialog = SimpleNamespace(df=pd.DataFrame({'X': ['bad', None, np.nan]}),
        xvar=variable('X'), get_x_plot_settings=Mock(), get_misc_plot_settings=Mock(),
        get_histo_setting=Mock(), error=Mock(), app=SimpleNamespace(print=Mock()),
        showPlotViewer=Mock())
    assert sb_hist_dialog.singleHistoDialog.apply(dialog) is None
    dialog.error.assert_called_once_with('没有可供绘图的数值观测值。')
    comparison.assert_not_called()
    dialog.showPlotViewer.assert_not_called()


def test_actual_report_tables_align_in_text_viewer_font(viewer, tables):
    dist_fit.compare_dist(DATA, print_port=lambda line: None)
    for table in tables:
        positions = []
        for line in str(table).splitlines():
            if '|' in line:
                positions.append([viewer.output_font.measure(line[:i])
                                  for i, char in enumerate(line) if char == '|'])
                assert not any(char in line for char in 'μσχαβΔ')
        assert positions and all(row == positions[0] for row in positions)


def test_scoped_source_legacy_report_patterns_and_public_contracts():
    for _, function, *_ in CASES:
        signature = inspect.signature(getattr(dist_fit, function))
        assert list(signature.parameters) == ['data', 'print_out', 'print_port']
        assert signature.parameters['print_out'].default is True
        assert signature.parameters['print_port'].default is print
    signature = inspect.signature(dist_fit.compare_dist)
    assert list(signature.parameters) == ['data', 'print_out', 'print_port', 'selected']
    assert signature.parameters['print_out'].default is True
    assert signature.parameters['print_port'].default is print
    assert signature.parameters['selected'].default == [case[0] for case in CASES]
    assert list(inspect.signature(dist_fit.print_table).parameters) == [
        'fit_name', 'para_names', 'paras', 'abl', 'a2', 'p', 'print_port', 'intervals']
    source = Path(dist_fit.__file__).read_bytes().decode('utf-8')
    tree = ast.parse(source)
    functions = {node.name: ast.get_source_segment(source, node) for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name in ['print_table', 'compare_dist']:
        for legacy in ['PT()', '%.2f', 'probability that a given model is the best', 'A-sq', 'Approx. p-value']:
            assert legacy not in functions[name]
        assert 'gen_table(' in functions[name] and 'format_stat(' in functions[name]
    assert 'Stundent' not in functions['fit_t']
    assert 'Scale mu' not in functions['fit_lognorm']
    assert 'except BaseException:' in functions['compare_dist']
    assert 'if print_out and len(selected) > 1:' in functions['compare_dist']
    assert 'res.sort(key=lambda x: -x[-1])' in functions['compare_dist']
    for name in ['fit_gamma', 'fit_weibull', 'fit_lognorm', 'fit_expon']:
        assert ('loc=0' if name == 'fit_lognorm' else 'floc=0') in functions[name]
    assert 'print(johnsonsu.fit(data))' in functions['fit_jsu']
