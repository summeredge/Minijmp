"""STA-01～10: independent local-coordinate, analytic and exact-enumeration oracles."""
import json
from fractions import Fraction
from math import comb, erfc, exp, log, pi, sqrt

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from describe import describe
from pca_analysis import fit_pca, load_pca
from proportion_test import p_blaker
from workspace_api import Workspace


def workspace(**frames):
    api = Workspace()
    api._add(frames)
    return api


Y = np.array([3., 4., 6., 7., 11., 10., 15., 18.])


@pytest.mark.parametrize("base", [0., 1e12])
def test_sta01_statistics_do_not_depend_on_a_large_origin(base, tmp_path):
    # d is one ULP at 1e12: both inputs are representable, but their midpoint is not.
    d = 2.**-13
    x = [base]*4 + [base+d]*4
    z = base + d*np.array([0, 0, 0, 1, 0, 1, 1, 1])
    frame = pd.DataFrame(dict(x=x, y=range(1, 9), z=z, group=['A']*4+['C']*4, response=Y))
    api = workspace(S=frame)

    def run(method, columns, **params):
        return api.analyze('S', method, columns, parameters=params)['statistics']

    t = run('t_test', [0], target=base)
    assert t['t'] == pytest.approx(sqrt(7))
    assert t['p'] == pytest.approx(2*stats.t.sf(sqrt(7), 7), rel=1e-12)
    ztest = run('z_test', [0], target=base, s0=d/2)
    assert ztest['z'] == pytest.approx(sqrt(8))
    assert ztest['p'] == pytest.approx(erfc(2), rel=1e-12)
    anova = run('one_way_anova', [2, 3], comp_mean=True)
    # Between SS = d²/2, within SS = 3d²/2, df = 1 and 6.
    assert anova['F'] == pytest.approx(2.)
    assert anova['p'] == pytest.approx(.20703125)
    r = 8/sqrt(84)
    pearson = run('correlation', [0, 1])['Pearson']
    assert pearson['r'] == pytest.approx(r, rel=1e-12)
    assert pearson['p'] == pytest.approx(2*stats.t.sf(r*sqrt(6/(1-r*r)), 6), rel=1e-12)
    desc = describe(x)
    assert desc['skew'] == pytest.approx(0, abs=1e-14)
    assert desc['kurt'] == pytest.approx(-2.8)
    line = run('linear_fit', [0, 4])
    assert line['slope'] == pytest.approx(8.5/d)
    assert line['SSE'] == pytest.approx(51.)
    assert line['Residual'] == pytest.approx(Y - np.repeat([5., 13.5], 4))
    pca = run('pca', [0, 1], variance=.9, chart='无')
    assert pca['n_components'] == 1
    assert pca['tables']['variance']['explained_variance_ratio']['0'] == pytest.approx((1+r)/2)
    path = tmp_path/'model.json'
    model = fit_pca(frame, ['x', 'y'], variance=.9)
    model.save(path)
    backed = load_pca(path)
    expected = np.repeat([-sqrt(7/8), sqrt(7/8)], 4)
    np.testing.assert_allclose(backed.project(frame).scaled[:, 0], expected)
    np.testing.assert_allclose(backed.training.scores, model.scores, atol=1e-13)
    if not base:
        legacy = json.loads(path.read_text(encoding='utf8'))
        legacy.pop('compensated_center')
        path.write_text(json.dumps(legacy), encoding='utf8')
        np.testing.assert_allclose(load_pca(path).project(frame).scaled[:, 0], expected)


def test_sta01_unequal_group_scales_keep_their_own_variance():
    # Groups far apart must not erase 1 vs 2 in the first group.
    frame = pd.DataFrame(dict(y=[1., 2., 1e18, 1e18], g=['A', 'A', 'B', 'B']))
    result = workspace(S=frame).analyze('S', 'one_way_anova', [0, 1], parameters=dict(comp_mean=True))
    assert result['statistics']['MSW'] == pytest.approx(.5 / 2)
    assert result['statistics']['F'] == pytest.approx(4e36)


def test_sta01_pca_projection_after_memory_layout_change(tmp_path):
    # C-ordered JSON and the DataFrame may sum absolute values differently.
    i = np.arange(800)
    frame = pd.DataFrame(dict(a=1e12 + 2.**-13*(i % 9), b=i))
    model = fit_pca(frame, ['a', 'b'], 1)
    path = tmp_path/'layout.json'
    model.save(path)
    restored = load_pca(path)
    expected = ((i % 9) - np.mean(i % 9)) / np.std(i % 9, ddof=1)
    np.testing.assert_allclose(restored.training.scaled[:, 0], expected, atol=1e-13)
    np.testing.assert_allclose(restored.project(frame).scores, model.scores, atol=1e-13)


@pytest.mark.parametrize('missing', ['error', 'drop'])
@pytest.mark.parametrize('kind', ['date', 'duration'])
def test_sta02_time_is_not_a_measurement_in_fit_or_prediction(kind, missing):
    training = pd.DataFrame(dict(g=[1., 2., 3., 4., 5.], x=[1, 2, 5, 4, 3]))
    bad = training.copy()
    bad['g'] = (pd.to_datetime(['2025-01-01', None, '2025-01-03', '2025-01-04', '2025-01-05'])
                if kind == 'date' else pd.to_timedelta([1, None, 3, 4, 5], unit='D'))
    numeric = training.copy()
    numeric.loc[1, 'g'] = np.nan
    api = workspace(train=training, bad=bad, numeric=numeric)
    params = dict(missing=missing, chart='无')
    with pytest.raises(ValueError, match='日期|时间间隔'):
        api.analyze('bad', 'pca', [0, 1], parameters=params, remember=True)
    api.analyze('train', 'pca', [0, 1], parameters=dict(n_components=1, chart='无'), remember=True)
    with pytest.raises(ValueError, match='日期|时间间隔'):
        api.analyze('bad', 'pca_projection', [], parameters=params, remember=True)
    assert len(api.result_history()) == 1
    if missing == 'error':
        with pytest.raises(ValueError, match='缺失'):
            api.analyze('numeric', 'pca_projection', [], parameters=params)
    else:
        stats_ = api.analyze('numeric', 'pca_projection', [], parameters=params)['statistics']
        assert list(stats_['tables']['monitoring']['source_row'].values()) == [1, 3, 4, 5]


@pytest.mark.parametrize('weighted', [False, True])
@pytest.mark.parametrize('origin,step', [(0., 1.), (1., 2.**-30)])
def test_sta03_leverage_press_and_prediction_intervals(weighted, origin, step):
    i = np.arange(1., 9.)
    w = np.array([1., 2., 1., 2., 3., 4., 1., 2.]) if weighted else np.ones(8)
    w0 = 2. if weighted else 1.
    api = workspace(S=pd.DataFrame(dict(y=Y, x=origin+step*i, w=w)),
                    new=pd.DataFrame(dict(x=[origin+step*4.5], w=[w0])))
    params = dict(prediction_dataset='new', chart='无')
    if weighted:
        params.update(weight='w', prediction_weight='w')
    method = 'regression_wls' if weighted else 'regression_ols'
    tables = api.analyze('S', method, [0, 1], parameters=params)['statistics']['tables']
    # Weighted straight line in unshifted coordinates; no covariance matrix or QR.
    total = sum(w)
    center, mu = sum(w*i)/total, sum(w*Y)/total
    ssx = sum(w*(i-center)**2)
    b = sum(w*(i-center)*(Y-mu))/ssx
    residual = Y - (mu + b*(i-center))
    mse = sum(w*residual**2)/6
    h = w*(1/total + (i-center)**2/ssx)
    observed = list(tables['observations']['leverage'].values())
    np.testing.assert_allclose(observed, h, rtol=1e-11)
    assert sum(observed) == pytest.approx(2.)
    if not weighted:
        assert tables['summary']['press']['0'] == pytest.approx(sum((residual/(1-h))**2), rel=1e-11)
    pred = tables['prediction']
    y0 = mu + b*(4.5-center)
    assert pred['predicted']['0'] == pytest.approx(y0, rel=1e-11)
    for name, extra in [('mean_ci', 0.), ('pi', 1/w0)]:
        margin = stats.t.ppf(.975, 6)*sqrt(mse*(1/total + (4.5-center)**2/ssx + extra))
        assert pred[name+'_lower']['0'] == pytest.approx(y0-margin, rel=1e-11)
        assert pred[name+'_upper']['0'] == pytest.approx(y0+margin, rel=1e-11)


@pytest.mark.parametrize('weighted', [False, True])
@pytest.mark.parametrize('x0,dx,y0,dy,selection', [
    (0., 1., 0., 1., 'none'),
    (0., 1., 1e12, 2.**-13, 'none'),
    (0., 1., 1e12, 2.**-11, 'best'),
    (1., 2.**-30, 1e12, 2.**-13, 'none'),
    (1., 2.**-30, -1e12, 2.**-11, 'best'),
])
def test_sta01_sta03_response_offset_and_candidate_comparison(weighted, x0, dx, y0, dy, selection):
    i = np.arange(1., 9.)
    z = (i > 4).astype(float)
    w = np.array([1., 2., 1., 2., 3., 4., 1., 2.]) if weighted else np.ones(8)
    w0 = 2. if weighted else 1.
    api = workspace(S=pd.DataFrame(dict(x=x0+dx*i, y=y0+dy*z, w=w)),
                    new=pd.DataFrame(dict(x=[x0+dx*4.5], w=[w0])))
    params = dict(prediction_dataset='new', chart='无', selection=selection)
    if weighted:
        params.update(weight='w', prediction_weight='w')
    method = 'regression_wls' if weighted else 'regression_ols'
    tables = api.analyze('S', method, [1, 0], parameters=params)['statistics']['tables']

    # Closed-form weighted fit in i,z units. OLS has b=4/21 and SSE=10/21.
    n = sum(w)
    center, mu = sum(w*i)/n, sum(w*z)/n
    ssx = sum(w*(i-center)**2)
    b = sum(w*(i-center)*(z-mu))/ssx
    errors = z - (mu+b*(i-center))
    sse, total = sum(w*errors**2), sum(w*(z-mu)**2)
    mse = sse/6
    p = 2*stats.t.sf(abs(b)*sqrt(ssx/mse), 6)
    summary, coef = tables['summary'], tables['coefficients']
    assert coef['estimate']['1']*dx/dy == pytest.approx(b, rel=1e-11)
    assert coef['p_value']['1'] == pytest.approx(p, rel=1e-11)
    assert tables['anova']['p_value']['0'] == pytest.approx(p, rel=1e-11)
    assert tables['anova']['sum_sq']['2']/dy**2 == pytest.approx(total, rel=1e-11)
    assert summary['sse']['0']/dy**2 == pytest.approx(sse, rel=1e-11)
    assert summary['r_squared']['0'] == pytest.approx(1-sse/total, rel=1e-11)
    rows = tables['observations']
    np.testing.assert_array_equal(list(rows['actual'].values()), y0+dy*z)
    np.testing.assert_allclose(np.array(list(rows['residual'].values()))/dy, errors, atol=1e-12)
    if not weighted:
        h = 1/n + (i-center)**2/ssx
        assert summary['press']['0']/dy**2 == pytest.approx(sum((errors/(1-h))**2), rel=1e-11)
    if selection == 'best':
        compared = tables['comparison']
        # The omitted constant from WLS likelihood cancels in the AIC difference.
        aic = {p: compared['aic'][key] for key, p in compared['n_parameters'].items()}
        assert aic[2]-aic[1] == pytest.approx(8*log(sse/total)+2, rel=1e-11)

    # Compare original-unit outputs in local units. An exact half-ULP midpoint
    # need not round to a particular side; no tolerance is based on |y0| itself.
    bound = abs(np.spacing(y0))/(2*dy) + 1e-12
    np.testing.assert_allclose((np.array(list(rows['fitted'].values()))-y0)/dy,
                               z-errors, rtol=0, atol=bound)
    pred, expected = tables['prediction'], mu+b*(4.5-center)
    assert abs((pred['predicted']['0']-y0)/dy - expected) <= bound
    for name, extra in [('mean_ci', 0.), ('pi', 1/w0)]:
        margin = stats.t.ppf(.975, 6)*sqrt(mse*(1/n + (4.5-center)**2/ssx + extra))
        assert abs((pred[name+'_lower']['0']-y0)/dy - (expected-margin)) <= bound
        assert abs((pred[name+'_upper']['0']-y0)/dy - (expected+margin)) <= bound


@pytest.mark.parametrize('number,flag', [(1, True), (0, False)])
def test_sta04_group_identity_is_shared_by_anova_fit_and_prediction(number, flag):
    group = pd.Series([number, float(number), flag, np.bool_(flag), 'Z', 'Z'], dtype=object)
    train = pd.DataFrame(dict(y=[1., 2., 11., 12., 5., 6.], g=group))
    predict = pd.DataFrame(dict(g=pd.Series([flag, number, 'Z'], dtype=object)))
    api = workspace(S=train, new=predict)
    expected = stats.f_oneway([1, 2], [11, 12], [5, 6])
    result = api.analyze('S', 'one_way_anova', [0, 1], parameters=dict(comp_mean=True))
    assert result['statistics']['df B'] == 2
    assert result['statistics']['F'] == pytest.approx(expected.statistic)
    assert result['statistics']['p'] == pytest.approx(expected.pvalue)
    fit = api.analyze('S', 'regression_ols', [0, 1],
                      parameters=dict(categorical='g', prediction_dataset='new', chart='无'))
    tables = fit['statistics']['tables']
    assert tables['summary']['sse']['0'] == pytest.approx(1.5)
    assert list(tables['prediction']['predicted'].values()) == pytest.approx([11.5, 1.5, 5.5])


def test_sta05_degenerate_fit_has_no_weight_and_no_false_ad():
    api = workspace(S=pd.DataFrame(dict(x=[2.]*6, zero=[0.]*6)))
    result = api.analyze('S', 'fit_distributions', [0], parameters=dict(
        normal=True, student_t=True, gamma=True, weibull=True, lognormal=True, exponential=True))
    fits = result['statistics']
    assert set(fits['failed']) == {'Normal', "Student's t", 'Gamma', 'Lognormal', 'Weibull'}
    # Fixed-location exponential alone still has positive MLE scale = mean.
    only, = fits['fits']
    assert only['distribution'] == 'Exponential'
    assert only['parameters'] == [2.]
    assert only['minus_twice_log_likelihood'] == pytest.approx(12*(1+log(2)))
    assert only['aicc_weight'] == 1.
    zero = api.analyze('S', 'fit_distributions', [1], parameters=dict(exponential=True))
    assert zero['statistics']['fits'] == []
    assert zero['statistics']['failed'] == ['Exponential']
    assert not any(row.get('title', '').endswith('拟合优度') for row in zero['report'])


def test_sta06_normal_extreme_finite_density_and_ad_statistic():
    n = 1600
    api = workspace(S=pd.DataFrame({'x': [1.]*(n-1)+[1000.]}),
                    tail=pd.DataFrame({'x': [1.]*99+[1000.]}))
    fits = api.analyze('S', 'fit_distributions', [0],
                       parameters=dict(normal=True, exponential=True))['statistics']
    assert not fits['failed']
    normal = next(row for row in fits['fits'] if row['distribution'] == 'Normal')
    variance = 999.**2*(n-1)/n**2
    expected = n*(1+log(2*pi*variance))
    assert normal['minus_twice_log_likelihood'] == pytest.approx(expected, rel=1e-12)
    # With ddof=1 the ordered standardized observations are 99 x -0.1 and 9.9.
    # Direct erfc avoids cancellation of 1-Phi(9.9).
    z = [-.1]*99 + [9.9]
    ad = -100 - sum((2*j+1)*(log(erfc(-lo/sqrt(2))/2) + log(erfc(hi/sqrt(2))/2))
                    for j, (lo, hi) in enumerate(zip(z, reversed(z))))/100
    result = api.analyze('tail', 'normality', [0])['statistics']
    assert result['AD s'] == pytest.approx(ad, rel=1e-12)
    assert result['AD p'] is None


@pytest.mark.parametrize('values', [[], [np.nan]*3, [1.], [1., 2.], [-10., 3214.]])
def test_sta07_default_normality_rejects_degenerate_size(values):
    api = workspace(S=pd.DataFrame({'x': values}))
    with pytest.raises(ValueError, match='至少需要 3'):
        api.analyze('S', 'normality', [0], remember=True)
    assert not api.result_history()


def test_sta07_constant_and_valid_samples():
    api = workspace(S=pd.DataFrame(dict(constant=[4.]*6, sample=[1., 2., 3., 4., 5., 8.])))
    result = api.analyze('S', 'normality', [0])['statistics']
    assert result['AD p'] is result['shapiro p'] is None
    valid = api.analyze('S', 'normality', [1])['statistics']
    assert 0 < valid['AD p'] < 1 and 0 < valid['shapiro p'] < 1


def probability(api, dist, x, **params):
    return api.analyze('S', 'distribution_probability_chart', [], parameters=dict(
        distribution_1=dist, x=x, show_plot=False, **params)
    )['statistics']['distributions'][0]['statistics']


@pytest.mark.parametrize('dist,params', [
    ('Binomial', dict(trials_1=4, event_probability_1=.5)), ('Poisson', dict(mean_1=2))])
def test_sta08_discrete_inputs_are_not_truncated(dist, params):
    api = workspace(S=pd.DataFrame({'x': [1.]}))
    for x in [2.5, -.5]:
        with pytest.raises(ValueError, match='整数'):
            probability(api, dist, x, **params)
    result = probability(api, dist, 2., **params)
    pmf, right = ((6/16, 11/16) if dist == 'Binomial' else (2*exp(-2), 1-3*exp(-2)))
    assert result['px'] == pytest.approx(pmf)
    assert result['right_acc_p'] == pytest.approx(right)


@pytest.mark.parametrize('n,p,x', [(4, .5, 2), (5, .5, 2), (4, .3, 3), (3, 0., 0), (6, 1., 6)])
def test_sta09_mirror_tail_union(n, p, x):
    api = workspace(S=pd.DataFrame({'x': [1.]}))
    observed = probability(api, 'Binomial', x, trials_1=n, event_probability_1=p)
    # Support mirror union, not a probability-ordering binomial test.
    expected = sum(comb(n, i)*p**i*(1-p)**(n-i)
                   for i in range(n+1) if abs(2*i-n) >= abs(2*x-n))
    assert 0 <= observed['not equal p'] <= 1
    assert observed['not equal p'] == pytest.approx(expected)


@pytest.mark.parametrize('n,p', [
    (8, .5), (16, .5), (8, .5+1e-10), (8, .5-1e-10), (80, .125),
    (17, float(np.nextafter(.5, 0.))), (17, float(np.nextafter(.5, 1.)))])
def test_sta10_blaker_exact_including_ties_boundaries_and_small_tails(n, p):
    q = Fraction(p)
    weights = [comb(n, i) * q**i * (1-q)**(n-i) for i in range(n+1)]
    gamma = [min(sum(weights[:i+1]), sum(weights[i:])) for i in range(n+1)]
    for k in range(n+1):
        truth = sum(m for m, g in zip(weights, gamma) if g <= gamma[k])
        assert p_blaker(n, p, k) == pytest.approx(float(truth), rel=1e-12, abs=0.)


def test_sta10_blaker_both_directions_and_reopened_report(tmp_path):
    api = workspace(S=pd.DataFrame({'x': [1.]}))
    for k in [1, 7]:
        item = api.analyze('S', 'proportion_1', [], remember=True,
                           parameters=dict(events_1=k, trials_1=8, p0=.5, alpha=.05))
        assert item['statistics']['p Blaker'] == 18/256
    path = tmp_path/'blaker.dexpl'
    api.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    for index in (0, 1):
        report = reopened.result_snapshot(index)['report']
        table = next(row for row in report if row.get('title') == '检验结果')
        assert table['rows'][2][:2] == ['Blaker 精确', 18/256]
        assert table['display'][2][1] == '0.070'
