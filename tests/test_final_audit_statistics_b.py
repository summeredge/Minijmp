"""Final audit B: exercise the production workspace against independent references."""
import json
import math
from itertools import product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import special, stats

from workspace_api import Workspace


def _check(method, *columns, **parameters):
    workspace = Workspace()
    frame = pd.DataFrame({f'x{i}': column for i, column in enumerate(columns)})
    name, = workspace._add({'T': frame})
    return workspace.analyze(name, method, list(range(len(columns))), parameters=parameters)


def _rows(result, title):
    return next(block['rows'] for block in result['report'] if block.get('title') == title)


@pytest.mark.parametrize('offset', [0, 2**52])
def test_b01_capability_and_tails_retain_fractional_mean(offset):
    z = [5, 3, 3, -2, -1, -1, -4, -1, 3, 1, 0, -3, 5, -3, 3,
         -2, 1, 1, -2, -1, -3, -2, 0, 1, 2, 4, -5, 0, 0, 6]
    result = _check('process_capability', [v + offset for v in z], lsl=offset-8,
                    usl=offset+8, target=offset, sixpack=True)
    values = result['statistics']
    # Exact integer sums: sum(z) = 8, sum(z²) = 234, sum(|diff(z)|) = 87.
    within = 87/29 * math.sqrt(math.pi)/2
    overall = math.sqrt((234-64/30)/29)
    assert values['overall_sigma'] == pytest.approx(overall, abs=1e-12)
    indices = {row[0]: row[1] for row in _rows(result, '能力指数')}
    for key, label, sigma in [('Cpk', 'within', within), ('Ppk', 'overall', overall)]:
        assert indices[key] == pytest.approx((8-8/30)/(3*sigma), abs=1e-12)
        assert values['ppm'][label]['upper'] == pytest.approx(
            5e5*math.erfc((8-8/30)/(sigma*math.sqrt(2))), rel=1e-11)
    assert indices['Cpm'] == pytest.approx(16/(6*math.hypot(overall, 8/30)), abs=1e-12)
    assert values['z']['Z_lower'] == pytest.approx((8+8/30)/overall, abs=1e-12)


@pytest.mark.parametrize('offset', [0, 2**52])
def test_b01_sixpack_local_limits_reach_recorded_report_and_png(monkeypatch, offset):
    import base64
    import capability_plots

    z = [-1, 0, -4, -3, -1, 0, 2, 0, -1, 0, 0, 0, -1, -1, 0,
         0, -2, 1, 1, -1, -1, 0, 3, -3, 0, 5, -1, -3, 1, 0]
    # Sum=-10; sum of adjacent ranges=55; d2(2)=2/sqrt(pi).
    upper = -1/3 + 3 * 55/29 * math.sqrt(math.pi)/2
    figures = []
    plot = capability_plots.plot_capability

    def capture(*args, **kwargs):
        figure = plot(*args, **kwargs)
        figures.append(figure)
        return figure

    monkeypatch.setattr(capability_plots, 'plot_capability', capture)
    workspace = Workspace()
    name, = workspace._add({'T': pd.DataFrame({'x': [offset+v for v in z]})})
    result = workspace.analyze(name, 'process_capability', [0], remember=True,
                               parameters=dict(lsl=offset-10, usl=offset+10, sixpack=True))
    rows = _rows(result, '控制图诊断')[:len(z)]
    assert [r[1] for r in rows if r[7]] == [26]
    assert rows[25][3] == offset + 5
    assert rows[25][6] == pytest.approx(offset + upper, abs=1e-12)
    assert '存在超控制限点' in str(result['report'])
    assert base64.b64decode(result['png'].split(',')[-1]).startswith(b'\x89PNG')
    axis = figures[0].axes[0]
    lines = {line.get_label(): line for line in axis.lines}
    marker = lines['超控制限']
    assert list(marker.get_xdata()) == [26]
    y = marker.get_ydata()[0]
    assert y - lines['UCL'].get_ydata()[25] == pytest.approx(5-upper, abs=1e-12)
    if offset:
        assert float(axis.yaxis.get_major_formatter()(y)) == offset+5
        default = workspace.analyze(name, 'process_capability', [0], remember=True,
                                    parameters=dict(lsl=offset-10, usl=offset+10))
        assert base64.b64decode(default['png'].split(',')[-1]).startswith(b'\x89PNG')
        hist, qq = figures[-1].axes
        assert sum(rect.get_width()*rect.get_height() for rect in hist.patches) == pytest.approx(1.)
        assert float(qq.yaxis.get_major_formatter()(max(qq.lines[0].get_ydata()))) == offset+5


@pytest.mark.parametrize('size,step', [(2, 2), (9, 1)])
def test_b01_subgroup_means_and_limits_do_not_round_before_test(size, step):
    base = [0]*(size-size//2) + [1]*(size//2)
    z = base*9 + [step+v for v in base]
    # Ten equal within-cell sums of squares, one subgroup shifted by step.
    df = 10*(size-1)
    c4 = math.sqrt(2/df)*math.gamma((df+1)/2)/math.gamma(df/2)
    within = math.sqrt(10*sum((v-sum(base)/size)**2 for v in base)/df)/c4
    upper = sum(z)/len(z) + 3*within/math.sqrt(size)
    assert sum(base)/size < upper < sum(base)/size + step
    for offset in (0, 2**52):
        result = _check('process_capability', [offset+v for v in z], subgroup_size=size,
                        lsl=offset-10, usl=offset+10, sixpack=True)
        rows = _rows(result, '控制图诊断')[:10]
        assert [r[1] for r in rows if r[7]] == [10]
        assert rows[-1][6] == pytest.approx(offset + upper, abs=1e-12)


def _design(family, offset, scale):
    from doe_bbd import create_bbd
    from doe_core import DesignSpec, FactorSpec
    from doe_factorial import create_factorial
    from doe_fractional import create_fractional

    names = {'two_level_full': 'AB', 'two_level_fractional': 'ABCD', 'box_behnken': 'ABC'}[family]
    generators = ('D=ABC',) if family == 'two_level_fractional' else ()
    spec = DesignSpec('abc', tuple(FactorSpec(key, key, -1, 1) for key in names),
                      ('Y',), seed=11, design_type=family, generators=generators)
    if family == 'box_behnken':
        frame, metadata = create_bbd(spec)
        a, b, c = [frame['设定_'+key].to_numpy(dtype=float) for key in names]
        y = 4*a-2*b+c-2*a*a-3*b*b-4*c*c+a*b
        y[(a == 0) & (b == 0) & (c == 0)] = [-1, 0, 1]
    else:
        create = create_fractional if generators else create_factorial
        frame, metadata = create(spec, replicates=2)
        a, b = [frame['设定_'+key] for key in 'AB']
        repeats = frame.groupby(['设定_'+key for key in names]).cumcount()
        y = 10 + 2*a - 3*b + a*b + 2*repeats - 1
    frame['响应_Y'] = offset + scale*y
    workspace = Workspace()
    name = workspace._add_design(frame, metadata)
    return workspace, name, [int(frame.columns.get_loc('响应_Y'))]


@pytest.mark.parametrize('family,ss_type,n', [
    ('two_level_full', 'I', 8), ('two_level_full', 'III', 8), ('two_level_fractional', 'I', 16),
])
@pytest.mark.parametrize('offset,scale', [(0, 1), (10**8, 1), (10**15, 1), (0, 1e-9)])
def test_b02_orthogonal_factorial_effect_and_pure_error(family, ss_type, n, offset, scale):
    workspace, name, columns = _design(family, offset, scale)
    result = workspace.analyze(name, 'doe_two_level', columns, parameters={'ss_type': ss_type})['statistics']
    # Each ±1 error pair is orthogonal to all columns: pure SSE=n, df=n/2.
    assert result['df'] == result['pure_error_df'] == n // 2
    assert result['pure_error_sse']/scale**2 == pytest.approx(n, abs=1e-10)
    assert result['sse']/scale**2 == pytest.approx(n, abs=1e-10)
    assert result['coefficients'][1]/scale == pytest.approx(2, abs=1e-11)
    assert result['effects'][1]/scale == pytest.approx(4, abs=1e-11)
    row = next(row for row in result['anova'] if row['term'] == 'A')
    assert row['f'] == pytest.approx(4*n/2, abs=1e-10)
    assert row['p'] == pytest.approx(stats.f.sf(2*n, 1, n//2), abs=1e-11)


@pytest.mark.parametrize('offset,scale', [(0, 1), (10**14, 1), (10**15, 1), (0, 1e-9)])
def test_b02_bbd_nested_anova_prediction_and_maximum(offset, scale):
    workspace, name, columns = _design('box_behnken', offset, scale)
    fit = workspace.analyze(name, 'doe_continuous_rsm', columns)['statistics']
    # Center repeats alone contribute 1²+0²+1². A is orthogonal with norm²=8.
    assert fit['sse']/scale**2 == pytest.approx(2, abs=1e-10)
    assert fit['df'] == 5
    terms = {item['source']: item for item in fit['anova']}
    assert terms['A']['f'] == pytest.approx(8*4**2/(2/5), abs=1e-9)
    for term in ('A*C', 'B*C'):
        assert 0 <= terms[term]['ss']/scale**2 < 1e-10
        assert 0 <= terms[term]['f'] < 1e-10
    predicted = workspace.analyze(name, 'doe_continuous_rsm_prediction', columns,
                                  parameters={'settings': '{"A":0.5,"B":-0.5,"C":0}'})['statistics']
    assert (predicted['prediction']-offset)/scale == pytest.approx(1.5, abs=1e-10)
    assert predicted['intervals']['se_fit']/scale == pytest.approx(math.sqrt(.4*.28125), abs=1e-10)
    objective = dict(mode='maximize', low=offset-10*scale, high=offset+10*scale,
                     target=None, power_low=1, power_high=1, weight=1)
    result = workspace.analyze(name, 'doe_continuous_rsm_optimization', [], parameters={
        'objectives': json.dumps({'响应_Y': objective})})['statistics']
    # Solve 4-4A+B = -2-6B+A = 1-8C = 0; Hessian is negative definite.
    assert result['status'] == 'success'
    best = result['best']
    assert best['coded'] == pytest.approx({'A': 22/23, 'B': -4/23, 'C': 1/8}, abs=1e-6)
    maximum = (4*22/23 + 2*4/23 + 1/8)/2
    assert best['predictions']['Y'] == pytest.approx(offset+scale*maximum, abs=scale*1e-10)
    assert best['desirabilities']['Y'] == pytest.approx((maximum+10)/20, abs=1e-10)


@pytest.mark.parametrize('method, count, units, expected', [
    ('spc_p', 15, 22, 15/22), ('spc_np', 15, 22, 15.), ('spc_u', 1, .1, 10.),
])
def test_b03_identical_proportions_not_a_run(method, count, units, expected):
    cols, options = ([], {'size': units}) if method == 'spc_np' else ([[units]*9], {})
    result = _check(method, [count]*9, *cols, **options)['statistics']
    assert result['events'] == []
    for row in result['tables'][1]['rows']:
        assert row[3] == row[5] == expected


def test_b03_real_slight_excess_still_signals():
    counts = [1]*10
    # Pooled rate is just below 10: the nine leading rates are genuinely higher.
    events = _check('spc_u', counts, [.1]*9 + [.100000000001])['statistics']['events']
    assert [(r['point'], r['rule']) for r in events] == [(9, 'Test 2')]


@pytest.mark.parametrize('method,data,options,points', [
    ('spc_xbar_r_fixed', [1, 1, 3, 3], {'size': 2}, [1, 2]),
    ('spc_xbar_s_fixed', [1, 1, 3, 3], {'size': 2}, [1, 2]),
    ('spc_i', [10, 10, 10], {'mean': 0}, [1, 2, 3]),
    ('spc_i', [10, 10, 10], {}, []),
])
def test_b04_collapsed_limits_do_not_claim_nelson_assessment(method, data, options, points):
    result = _check(method, data, **options)
    text = '\n'.join(block.get('text', '') for block in result['report'])
    assert '不可评估' in text and '未发现异常点' not in text
    if points:
        assert [(r[1], r[7]) for r in _rows(result, '异常点记录')] == [(p, '越限') for p in points]
    historical = _check(method, data, sigma=5, **options)
    assert '已检查特殊原因规则' in str(historical['report'])
    assert '不可评估' not in str(historical['report'])


def test_b05_normal_range_constants_against_order_statistics():
    from ctrl_chart_const import df

    # Joint min/max density n(n-1)φ(a)φ(b)[Φ(b)-Φ(a)]^(n-2), b>a.
    # Integrate a in [-10,10] and b in [a,10]; endpoints beyond 10 negligible.
    nodes, weights = special.roots_legendre(192)
    a = 10*nodes[:, None]
    b = a + (nodes[None, :] + 1)*(10-a)/2
    joint = (10*weights[:, None] * weights[None, :] * (10-a)/2
             * np.exp(-(a*a+b*b)/2)/(2*math.pi))
    area = special.ndtr(b)-special.ndtr(a)
    for n in range(2, 26):
        measure = n*(n-1)*joint*area**(n-2)
        expected = np.sum((b-a)*measure)
        deviation = math.sqrt(np.sum((b-a)**2*measure)-expected**2)
        # Half a printed unit of the three-/four-decimal coefficient tables.
        assert df['d2'][n] == pytest.approx(expected, abs=.0005)
        assert df['d3'][n] == pytest.approx(deviation, abs=.00005)


@pytest.mark.parametrize('value', [5.955, 1.60])
def test_b05_range_upper_and_lower_alarms(value):
    for chart, data, opts, panel, point in [
        ('spc_xbar_r_fixed', [value]+[0]*20+[3.5]+[0]*20, {'size': 21}, 'R', 1),
        ('spc_mr', [value]+[0]*20, {'span': 21}, 'MR', 21),
    ]:
        result = _check(chart, data, mean=0, sigma=1, **opts)
        row, = _rows(result, '异常点记录')
        assert row[:2] == [panel, point]
        assert row[4:7] == pytest.approx([1.6054, 3.778, 5.9506], abs=1e-12)


@pytest.mark.parametrize('offset', [0, 2**52])
def test_b06_taguchi_nominal_ii_uses_unrounded_variance(offset):
    workspace = Workspace()
    factors = [dict(factor_id=key, name=key, levels=['low', 'high'], level_type='text',
                    role='control', column=i) for i, key in enumerate('AB', 1)]
    name = workspace.create_taguchi_design(factors, ['Y'], kind='static', array_id='L4(2^3)',
                                           seed=3, replicates=3)
    frame = workspace._project[name]['table']
    frame['响应_Y'] = offset + (frame.groupby(['设定_A', '设定_B']).cumcount() == 2).astype(int)
    result = workspace.analyze(name, 'doe_taguchi_static', [int(frame.columns.get_loc('响应_Y'))],
                               parameters={'sn_kind': 'nominal_ii'})['statistics']
    assert len(result['combinations']) == 4
    for row in result['combinations']:
        assert row['sd'] == pytest.approx(math.sqrt(1/3), abs=1e-12)
        assert row['sn'] == pytest.approx(10*math.log10(3), abs=1e-12)


def test_b07_three_observations_cannot_reject_by_negative_critical_value():
    result = _check('process_capability', [1, 2, 3], usl=7, sixpack=True)['statistics']
    fit = result['fit']
    z = np.array([-1, 0, 1])
    expected = -3 - 2*np.dot([1, 3, 5], special.log_ndtr(z))/3
    assert fit['AD'] == pytest.approx(expected, abs=1e-12)
    assert fit['critical_5pct'] is fit['critical_10pct'] is fit['mismatch'] is None
    assert '推断不可用' in str(result['warnings']) and '拒绝指定分布' not in str(result['warnings'])
    assert _check('process_capability', list(range(20)), usl=21)['statistics']['fit']['critical_5pct'] > 0


@pytest.mark.parametrize('number,flag', [(1, True), (0, False)])
def test_b08_boolean_and_numeric_ids_are_distinct(number, flag):
    labels = pd.Series([number, float(number), flag, np.bool_(flag), 2, 2], dtype=object)
    y = [1, 3, 11, 13, 21, 23]
    options = dict(lsl=0, target=12, usl=24)
    grouped = _check('spc_xbar_r', y, labels)
    assert grouped['statistics']['limits']['n'] == [2, 2, 2]
    assert [r[3] for r in _rows(grouped, 'Xbar 图（子组均值）')] == [2, 12, 22]
    assert _check('cpk_subgroup', y, labels, **options)['statistics']['N Subgroups'] == 3
    capability = _check('process_capability', y, labels, **options)['statistics']
    c4 = math.sqrt(2/3)*math.gamma(2)/math.gamma(1.5)
    assert capability['indices']['Cpk'] == pytest.approx(12/(3*math.sqrt(6/3)/c4), abs=1e-12)
    labels.iloc[-2:] = [number, number]
    with pytest.raises(ValueError, match='不连续'):
        _check('process_capability', y, labels, **options)


@pytest.mark.parametrize('interaction,df,ev', [(0, 5, 8/5), (2, 4, 8/4)])
def test_b09_emp_uses_final_model_for_df_and_components(interaction, df, ev):
    rows = [(10+2*a+b+interaction*a*b+e, str(a), str(b)) for a, b, e in product((-1, 1), repeat=3)]
    result = _check('gage_rr_crossed', *map(list, zip(*rows)), mode='EMP (ANOVA)', inter='On')
    assert result['statistics']['EV'] == pytest.approx(ev, abs=1e-12)
    assert _rows(result, 'EMP 补充统计')[0] == ['自由度', df, '*']
    components = [r[0] for r in _rows(result, '方差分量')]
    assert ('零件 x 操作者' in components) is bool(interaction)


@pytest.mark.parametrize('method', ['spc_i', 'spc_mr', 'spc_i_mr'])
def test_b10_span_validated_after_filtering(method):
    for data, span, maximum in [([10, 12, 9, 13], 8, 4), ([1, np.nan, 3, 4], 4, 3), (range(27), 26, 25)]:
        with pytest.raises(ValueError, match=f'跨度.*{maximum}'):
            _check(method, data, span=span)
    for span in [2, 25]:
        result = _check(method, list(range(25)), span=span)['statistics']['limits']
        assert result['bar2'] == pytest.approx(span-1)  # every span-m window has range m-1


@pytest.mark.parametrize('missing', [np.nan, pd.NaT, pd.NA])
def test_b11_grr_drops_incomplete_pairs_consistently(missing):
    result = _check('gage_rr_crossed', [1, 2, 3, 4, 10, 11], [1, 1, 2, 2, missing, missing])
    assert result['statistics']['EV'] == pytest.approx(.5, abs=1e-12)
    assert result['statistics']['PV'] == pytest.approx((4-.5)/2, abs=1e-12)
    rows = [(10+2*a+b+e, str(a), str(b)) for a, b, e in product((-1, 1), repeat=3)]
    rows.append((1e6, 'P', missing))
    crossed = _check('gage_rr_crossed', *map(list, zip(*rows)), inter='Off')
    assert crossed['statistics']['EV'] == pytest.approx(8/5, abs=1e-12)


def test_b12_median_chart_cannot_silently_shrink_groups():
    y = [1, np.nan, 3, 4, 5, np.nan]
    labels = list('AAABBB')
    with pytest.raises(ValueError, match='完整、有限'):
        _check('spc_median', y, labels)
    with pytest.raises(ValueError, match='完整、有限'):
        _check('spc_median_fixed', y, size=3)
    assert _check('spc_xbar_r', y, labels)['statistics']['limits']['n'] == [2, 2]
    complete = _check('spc_median', [1, 2, 3, 4, 5, 6], labels)
    assert complete['statistics']['limits']['bar1'] == 3.5


def _var(value):
    return SimpleNamespace(get=lambda: value)


@pytest.mark.parametrize('kind,expected', [('NP', 15.), ('P', 15/22)])
def test_b03_legacy_dialog_submits_counts_without_roundtrip(kind, expected):
    import ctrlchart_dialog
    from matplotlib.figure import Figure

    dialog = getattr(ctrlchart_dialog, kind + 'Dialog')
    fig = Figure()
    ax = fig.add_subplot()
    lines = []
    ui = SimpleNamespace(
        df=pd.DataFrame({'count': [15]*9, 'size': [22]*9}),
        xvar=_var('count'), N=_var(22 if kind == 'NP' else 'size'),
        plot_type=kind, xlabelID=_var(''), y1label=_var(''), xlabel=_var(''),
        max_x_labels=_var(25), y1ref=_var(''), remember_columns=lambda: None,
        get_axs=lambda: (fig, ax, None), app=SimpleNamespace(print=lines.append))
    ui.get_data = lambda: dialog.get_data(ui)
    dialog.apply(ui)
    assert '未发现异常点' in str(lines)
    np.testing.assert_array_equal(ax.lines[0].get_ydata(), [expected]*9)
    np.testing.assert_array_equal(ax.lines[1].get_ydata(), [expected]*2)


def test_b10_invalid_range_does_not_plot_with_default_span():
    from control_chart import x_plot
    from ctrlchart_dialog import IMRDialog

    data = [1., 3., 2., 5.]
    with pytest.raises(ValueError, match='跨度.*2 至 4'):
        x_plot(data, mr_range=99)
    for bad in ['invalid', '2.5', '8']:
        errors = []
        ui = SimpleNamespace(plot_type='x_mR', mr_range=_var(bad), error=errors.append,
                             get_data=lambda: (data, None, None, None, None))
        IMRDialog.apply(ui)
        assert len(errors) == 1 and '2 至 4' in errors[0]


def test_b12_legacy_median_dialog_rejects_incomplete_groups():
    from ctrlchart_dialog import XBRDialog

    ui = SimpleNamespace(gsize=_var(''), xvar=_var('x'), gid=_var('g'), kind='中位数',
                         df=pd.DataFrame({'x': [1, np.nan, 3, 4, 5, np.nan], 'g': list('AAABBB')}))
    with pytest.raises(ValueError, match='完整、有限'):
        XBRDialog.subgroup_data(ui)
