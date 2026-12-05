"""Replay P-B with the repository Python; writes per-field evidence next to this file."""
import csv
import json
import math
import statistics
import sys
from itertools import combinations, product
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from scipy.stats import t

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'code'))
from analysis_guide import GUIDE
from control_chart import median_chart_limits, plot_median_chart, x_plot
from doe_analysis import analyze_factorial, cube_plot_points
from doe_core import DesignSpec, FactorSpec
from doe_factorial import create_factorial
from one_way_ANOVA import JMP_ANOVA_t_test, one_way_anova
from quality_tools import six_sigma_metrics, six_sigma_yields
from t_test import t_test_1sample

inputs = {}
rows = []


def case(name, path, reference, **data):
    inputs[name] = dict(native_path=path, native_version='22.3 (attempted)',
                        native_status='N/A' if path == 'N/A' else 'NOT_RUN',
                        independent_reference=reference, inputs=data)


def compare(name, field, local, reference, atol=1e-12, rtol=1e-10):
    if isinstance(reference, (float, int)) and not isinstance(reference, bool):
        passed = math.isclose(local, reference, abs_tol=atol, rel_tol=rtol)
    else:
        passed = local == reference
        atol = rtol = 0
    rows.append((name, field, local, reference, atol, rtol,
                 'PASS' if passed else 'FAIL', inputs[name]['native_status']))


def reject(name, fn, *args):
    try:
        fn(*args)
    except ValueError:
        compare(name, '拒绝输入', True, True)
    else:
        compare(name, '拒绝输入', False, True)


for name, counts, shift, z in [
    ('sigma_typical', (100, 50, 1000, 20), False, 1.6448536269514722),
    ('sigma_shift', (100, 50, 1000, 20), True, 3.1448536269514722),
    ('sigma_zero', (100, 0, 100, 0), True, math.inf),
    ('sigma_all', (100, 100, 100, 100), False, -math.inf),
    ('sigma_tiny_complement', (100, 10**17-1, 10**17, 100), False, -8.493793224109599),
    ('sigma_zero_denominator', (0, 0, 0, 0), False, None),
]:
    case(name, 'Six Sigma > Product Report; PPM: binary units',
         '计数比、标准正态分位数、边界极限', counts=counts, shift=shift)
    units, defects, opportunities, rejected = counts
    product_rate = rejected / units if units else None
    opportunity_rate = defects / opportunities if opportunities else None
    expected = (defects / units if units else None, opportunity_rate,
                defects * 10**6 / opportunities if opportunities else None,
                product_rate, rejected * 10**6 / units if units else None,
                (units-rejected) / units if units else None,
                (opportunities-defects) / opportunities if opportunities else None, z)
    for (field, actual, _), value in zip(six_sigma_metrics(*counts, shift=shift), expected):
        compare(name, field, actual, value, atol=1e-20 if field == '机会合格率' else 1e-12)

for name, stages, rates, cumulative in [
    ('rty_typical', [('A', 100, 90, None), ('B', None, None, .8), ('C', 20, 15, None)],
     [.9, .8, .75], [.9, .72, .54]),
    ('rty_zero', [('A', None, None, 1), ('B', 50, 0, None), ('C', 4, 3, None)],
     [1, 0, .75], [1, 0, 0]),
]:
    case(name, 'Six Sigma > Process Report; 按相同 FPY 定义选取流程输入',
         '计数比与逐段条件通过率乘积', stages=stages)
    result = six_sigma_yields(stages)
    for i, row in enumerate(result):
        compare(name, f'{row[0]}.FPY', row[3], rates[i])
        compare(name, f'{row[0]}.累计', row[4], cumulative[i])
    compare(name, 'RTY', result[-1][4], cumulative[-1])

for name, groups, medians, limits, flags in [
    ('median_n3', [[8,9,10], [9,10,11], [10,11,12], [27,28,29]],
     [9,10,11,28], [12.126,14.5,16.874], [0,1,2,3]),
    ('median_n2', [[1,3], [3,5]], [2,4], [-.76,3,6.76], []),
]:
    case(name, '核查版本是否提供 ISO 中位数图', 'ISO 7870-2:2013 A4；严格越限',
         groups=groups)
    axis = Figure().add_subplot()
    result = plot_median_chart(groups, axis, lambda _: None)
    for i, value in enumerate(axis.lines[0].get_ydata()):
        compare(name, f'中位数[{i}]', value, medians[i])
    for key, value in zip(('lcl1','bar1','ucl1'), limits):
        compare(name, key, result[key], value)
    plotted_flags = [int(i) for i in axis.collections[0].get_offsets()[:,0]] if axis.collections else []
    compare(name, '异常点（从零计）', plotted_flags, flags)

groups = [[1,2], [1,2,3]]
case('median_unequal', 'N/A', 'ISO A4 固定子组容量适用条件', groups=groups)
reject('median_unequal', median_chart_limits, groups)

for name, groups in [
    ('s_fixed', [[-4.8,0,4.8], [-1,0,1]]),
    ('s_variable', [[2,4], [5,6,7], [4,7,10,13]]),
]:
    case(name, 'Stat > Control Charts > Variables Charts for Subgroups > S; Historical sigma=2, Test 1',
         '卡方矩：E(S)=c4σ, Var(S)=σ²(1−c4²)', groups=groups, sigma=2, k=3)
    out = []
    result = x_plot(groups, ax=Figure().subplots(), chart_two_only=True, plot_type='XBAR_S',
                    mean=0, sigma=2, print_out=True, print_port=out.append, detect_rules=True)
    flags = []
    for i, group in enumerate(groups):
        n = len(group)
        c4 = math.sqrt(2/(n-1))*math.gamma(n/2)/math.gamma((n-1)/2)
        center = 2*c4
        width = 6*math.sqrt(1-c4*c4)
        lower, upper = max(0, center-width), center+width
        value = statistics.stdev(group)
        if value < lower or value > upper:
            flags.append(i+1)
        for field, actual, ref in [
            ('S', (next(table for table in out if getattr(table, 'title', '') == 'S 图（子组标准差）').values[i][3]), value), ('LCL', result['lcl2'][i], lower),
            ('CL', result['bar2'][i], center), ('UCL', result['ucl2'][i], upper)]:
            compare(name, f'{field}[{i+1}]', actual, ref)
    compare(name, 'S 越限报告子组', [row[1] for table in out
            if getattr(table, 'title', '') == '异常点记录'
            for row in table.values if row[0] == 'S' and row[7] == '越限'], flags)

for name, groups, alpha in [
    ('anova_typical', [[1,2,3], [3,4,6], [10,11,12,13]], .05),
    ('anova_unbalanced', [[-20,42], [10]*100, [9]*100], .05),
]:
    labels = list('ABC')
    case(name, 'Stat > ANOVA > One-Way > Comparisons；Tukey 为不同口径',
         '残差平方和及误差自由度、双尾合并 t 与组均值 t 区间', groups=groups, alpha=alpha)
    result = JMP_ANOVA_t_test(groups, labels, alpha=alpha)
    omnibus = one_way_anova(groups, labels, alpha=alpha)
    means = [statistics.mean(group) for group in groups]
    df = sum(map(len, groups))-len(groups)
    mse = sum((x-center)**2 for group, center in zip(groups, means) for x in group)/df
    compare(name, 'MSE', omnibus['MSE'], mse)
    for i, group in enumerate(groups):
        half = t.ppf(1-alpha/2, df)*math.sqrt(mse/len(group))
        for j, bound in enumerate((means[i]-half, means[i]+half)):
            compare(name, f'{labels[i]}.均值区间[{j}]', omnibus['CI'][i][j], bound)
    for i, j in combinations(range(len(groups)), 2):
        se = math.sqrt(mse*(1/len(groups[i])+1/len(groups[j])))
        p = 2*t.sf(abs(means[i]-means[j])/se, df)
        compare(name, f'{labels[i]}{labels[j]}.双侧未校正p', result['p'][i,j], p)
        compare(name, f'{labels[i]}{labels[j]}.共享字母',
                any(i in block and j in block for block in result['groups']), bool(p>alpha))

for axes, fixed, name in [('AB', {}, 'cube_2'), ('ABC', {'D': 1}, 'cube_3_fixed')]:
    factors = axes + ''.join(fixed)
    coefficients = dict(zip(factors, (2,-4,8,16)))
    spec = DesignSpec(name, tuple(FactorSpec(f, f, -1, 1) for f in factors), ('Y',),
                      seed=7, design_type='two_level_full')
    frame, metadata = create_factorial(spec, replicates=2)
    settings = frame[[f'设定_{f}' for f in factors]].to_numpy()
    y = [int(30 + sum(c*v for c,v in zip(coefficients.values(), run))) for run in settings]
    if fixed:
        y = [None if all(v==1 for v in run) else value for run,value in zip(settings,y)]
    else:
        # Balanced omitted AB interaction separates the raw and fitted means.
        y = [value + 5*run[0]*run[1] for run,value in zip(settings,y)]
    frame['响应_Y'] = y
    case(name, 'Stat > DOE > Factorial > Cube Plot (data and fitted); align stored model',
         '平衡正交主效应或无误差加法模型；按编码角点连接', axes=axes,
         fixed=fixed, factors=factors, settings=settings.tolist(), response=y, order=1, ss_type='III')
    result = analyze_factorial(frame, metadata, 'Y', order=1, ss_type='III')
    for fitted in (False, True):
        for expected_corner, (corner, value) in zip(product((-1,1), repeat=len(axes)),
                                              cube_plot_points(result, list(axes), fixed, fitted), strict=True):
            mode = 'fitted' if fitted else 'observed'
            compare(name, f'{mode}.{expected_corner}.编码顺序', corner, expected_corner)
            level = dict(zip(axes, expected_corner)) | fixed
            expected = 30 + sum(coefficients[f]*level[f] for f in factors)
            if fixed and all(v==1 for v in level.values()):
                expected = None
            elif not fixed and not fitted:
                expected += 5*expected_corner[0]*expected_corner[1]
            compare(name, f'{mode}.{expected_corner}.均值', value, expected)

for purpose, structure, action in [
    ('比较总体均值','两个独立样本','mean_2samples'),
    ('比较总体均值','两次配对测量','paired_t'),
    ('判断过程稳定性','不合格品数，样本量变化','cChartP'),
    ('判断过程稳定性','缺陷数，检验机会变化','cChartU'),
]:
    if 'guide_route' not in inputs:
        case('guide_route', 'N/A', '独立/配对设计及二项/计数暴露量条件', scenarios=[])
    inputs['guide_route']['inputs']['scenarios'].append([purpose, structure])
    compare('guide_route', structure, GUIDE[purpose][structure][0][1], action)

case('guide_direction', 'N/A', 't=3, df=8；右尾约 .00854、双尾约 .01707',
     mean=1, sd=1, n=9, null=0, alphas=[.01,.005])
for alpha in (.01,.005):
    lines = []
    out = t_test_1sample([],0,sample_mean=1,sample_std=1,sample_n=9,
                         alpha=alpha,print_out=True,print_port=lines.append)
    for direction, key, reference in [
        ('左尾','p lt',t.cdf(3,8)), ('右尾','p gt',t.sf(3,8)), ('双侧','p',2*t.sf(3,8)),
    ]:
        compare('guide_direction', f'{alpha}.{direction}.p', out[key], reference)
        expected = '拒绝原假设' if reference <= alpha else '未拒绝原假设'
        line = next((line for line in lines if isinstance(line, str)
                     and line.startswith(f'{direction}（α=')), '')
        compare('guide_direction', f'{alpha}.{direction}.文案', line, f'{direction}（α={alpha:g}）：{expected}。')

(HERE/'pb_inputs.json').write_text(json.dumps(inputs, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
with (HERE/'pb_comparison.csv').open('w', encoding='utf-8', newline='') as fh:
    writer = csv.writer(fh)
    writer.writerow(['case','field','minijmp','reference','atol','rtol','independent_status','native_status'])
    writer.writerows(rows)
fails = [row for row in rows if row[-2]=='FAIL']
print(f'{len(inputs)} cases, {len(rows)} comparisons, {len(fails)} FAIL')
assert not fails, fails
