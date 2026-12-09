from stat_table import StatTable
from scipy.stats import norm, binom, hypergeom, fisher_exact, binomtest
from scipy.stats import f as f_dist
from scipy.special import rel_entr
#  from functools import lru_cache
import numpy as np
####### Own Modules ########
from binomial import binomial
from chi_sq import chi_square
from blakerCI import binom_blaker_p, binom_blaker_limits


def integer_count(value):
    """返回整数计数；10 与 10.0 可用，10.5 或非数值返回 None。"""
    try:
        if isinstance(value, str):
            from decimal import Decimal

            value = Decimal(value)
        number = int(value)
        if number == value:
            return number
    except (ArithmeticError, TypeError, ValueError):
        pass
    return None


def prop_2sample(n1=None, n2=None, e1=None,
                 e2=None, alpha=0.05, print_out=False,
                 print_port=print):

    if None in [n1, n2, e1, e2]:
        return
    n1, n2, e1, e2 = (integer_count(v) for v in (n1, n2, e1, e2))
    if None in (n1, n2, e1, e2) or n1 <= 0 or n2 <= 0 or \
            not 0 <= e1 <= n1 or not 0 <= e2 <= n2:
        raise ValueError('样本量必须为正整数，事件数必须为不超过样本量的非负整数。')
    p1, p2 = e1 / n1, e2 / n2
    p0 = (e1 + e2) / (n1 + n2)
    SE_pooled = (p0 * (1 - p0) * (1 / n1 + 1 / n2))**.5
    SE_sep = (p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)**.5
    pd = p1 - p2
    CI = (pd + norm.ppf(alpha / 2) * SE_sep,
          pd + norm.ppf(1 - alpha / 2) * SE_sep)
    CI2 = (pd + norm.ppf(alpha) * SE_sep,
           pd + norm.ppf(1 - alpha) * SE_sep)
    pct = "%.2f%%" % (100 - 100 * alpha)
    if SE_sep == 0:
        CI = CI2 = (np.nan, np.nan)
    Zp = pd / SE_pooled if SE_pooled > 0 else np.nan
    Zs = pd / SE_sep if SE_sep > 0 else np.nan
    pl = norm.cdf(Zs)
    pu = norm.sf(Zs)
    p = 2 * min(pl, pu)

    pl_p = norm.cdf(Zp)
    pu_p = norm.sf(Zp)
    p_p = 2 * min(pl_p, pu_p)

    rv = hypergeom(n1 + n2, e1 + e2, n1)
    pl_f = rv.cdf(e1)
    pu_f = rv.sf(e1 - 1)

    # 固定边际下按概率排序，包含与观测表等概率的支持点。
    p_f = fisher_exact([[e1, n1 - e1], [e2, n2 - e2]]).pvalue

    if print_out:
        from utilities import gen_table, format_stat as _format_stat

        def format_stat(value):
            return 'NA' if np.isnan(value) else _format_stat(value)

        print = print_port
        print("\n---- 两比例检验 ----")
        print(f'显著性水平 α = {alpha:.3f}；置信水平 = {1-alpha:.1%}')
        print(f'原假设 H0: p1 - p2 = 0；样本比例差 p1 - p2 = {format_stat(pd)}')
        print('备择假设 H1：双侧 p1 - p2 ≠ 0；左尾 p1 - p2 < 0；右尾 p1 - p2 > 0。')
        for title, rows, values in [
            ('样本统计', [['样本', 'N', '事件数', '比例'],
                          ['样本 1', n1, e1, format_stat(p1)],
                          ['样本 2', n2, e2, format_stat(p2)]], [
                ['样本 1', n1, e1, p1],
                ['样本 2', n2, e2, p2]]),
            ('检验结果', [['方法', 'Z', '双侧 p 值', '左尾 p 值', '右尾 p 值'],
                          ['Fisher 精确', '*', format_stat(p_f), format_stat(pl_f), format_stat(pu_f)],
                          ['正态近似（非合并）', format_stat(Zs), format_stat(p), format_stat(pl), format_stat(pu)],
                          ['正态近似（合并）', format_stat(Zp), format_stat(p_p), format_stat(pl_p), format_stat(pu_p)]], [
                ['Fisher 精确', '*', p_f, pl_f, pu_f],
                ['正态近似（非合并）', Zs, p, pl, pu],
                ['正态近似（合并）', Zp, p_p, pl_p, pu_p]]),
            ('总体比例差 p1 - p2 的置信区间（非合并正态近似）', [['区间', '下限', '上限'],
                          ['双侧置信区间', format_stat(CI[0]), format_stat(CI[1])],
                          ['单侧置信下限', format_stat(CI2[0]), '*'],
                          ['单侧置信上限', '*', format_stat(CI2[1])]], [
                ['双侧置信区间', CI[0], CI[1]],
                ['单侧置信下限', CI2[0], '*'],
                ['单侧置信上限', '*', CI2[1]]])]:
            print(title)
            table = gen_table(rows)
            table.align = 'r'
            table.align[table.field_names[0]] = 'l'
            print(StatTable(table, title, table.field_names, values,
                display=[[str(cell) for cell in row] for row in table.rows],
                number_formats=['0' if h in ('N', '事件数') else '0.000' for h in table.field_names]))
        if SE_sep == 0:
            print('非合并正态近似及其置信区间为 NA：标准误为 0，无法定义正态近似。')
        if SE_pooled == 0:
            print('合并正态近似为 NA：标准误为 0，无法定义正态近似。')
        print('p 值保留三位小数，0.000 为舍入显示。')

    return {"p sep": p, "p p1<p2": pl, "p p1>p2": pu,
            "p Fisher": p_f, "p p1<p2 Fisher": pl_f, "p p1>p2 Fisher": pu_f,
            "p Pooled": p_p, "p p1<p2 Pooled": pl_p, "p p1>p2 Pooled": pu_p}


def p_blaker(n, p, k):
    rv = binom(n, p)
    return _p_blaker(n, p, k, rv, rv.pmf(np.arange(n + 1)))


def _p_blaker(n, p, k, rv, probabilities):
    # 全事件边界用稳定尾概率；内部点保留原累计算法。
    psl = rv.cdf(np.arange(n + 1)) if k in (0, n) else np.cumsum(probabilities)
    psr = rv.sf(np.arange(n + 1) - 1) if k in (0, n) else None

    def pt_le_k(n, p, k):
        return psl[k] if k >= 0 else 0

    def pt_ge_k(n, p, i):
        if k in (0, n):
            return psr[i] if i <= n else 0
        return 0 if i > n else 1 - pt_le_k(n, p, i - 1)

    if pt_ge_k(n, p, k) < pt_le_k(n, p, k):
        # 无匹配左尾时取空事件 X <= -1，其概率为 0。
        k_modified = max((i for i in range(n + 1)
                          if pt_le_k(n, p, i) <= pt_ge_k(n, p, k)), default=-1)
        if k_modified == -1:
            return rv.sf(k - 1)
        return pt_ge_k(n, p, k) + pt_le_k(n, p, k_modified)
    elif pt_ge_k(n, p, k) == pt_le_k(n, p, k):
        return 1
    else:
        # 无匹配右尾时取空事件 X >= n+1，其概率为 0。
        k_modified = min((i for i in range(n + 1)
                          if pt_ge_k(n, p, i) <= pt_le_k(n, p, k)), default=n + 1)
        return pt_le_k(n, p, k) + pt_ge_k(n, p, k_modified)


def p_sterne(n, p, k):
    """Exact probability-ordered two-sided binomial test."""
    if not 0 <= k <= n:
        return 0.0
    if n == 0 and 0 <= p <= 1:
        return 1.0
    return binomtest(k, n, p, alternative='two-sided').pvalue


def p_likelihood_ratio(n, p0, x):
    """Exact two-sided binomial test ordered by L(p0) / L(y/n)."""
    if n < 0 or int(n) != n or not 0 <= x <= n or int(x) != x or not 0 <= p0 <= 1:
        raise ValueError('Require integer n >= 0, integer 0 <= x <= n, and 0 <= p0 <= 1')
    if n == 0:
        return 1.0
    if p0 in (0, 1):
        return float(x == n * p0)
    support = np.arange(n + 1)
    fitted = support / n
    # n*KL is log L(y/n)-log L(p0); rel_entr handles zero counts.
    log_lr = n * (rel_entr(fitted, p0) + rel_entr(1 - fitted, 1 - p0))
    threshold = log_lr[int(x)]
    # Include mathematical ties despite roundoff, without a broad relative tolerance.
    tolerance = 32 * np.finfo(float).eps * max(1.0, abs(threshold))
    probabilities = binom(n, p0).pmf(support)
    return float(min(1.0, np.sum(probabilities[log_lr >= threshold - tolerance])))


def prop_test_1sample(events=1, N=1, p0=.5, print_port=print,
                      print_out=False, alpha=.05):
    if not 0 < p0 < 1:
        raise ValueError('参考比例 p0 必须大于 0 且小于 1，正态近似与二项检验在该边界无定义。')
    N, events = integer_count(N), integer_count(events)
    if N is None or events is None or N <= 0 or not 0 <= events <= N:
        raise ValueError('样本量必须为正整数，事件数必须为不超过样本量的非负整数。')
    p = events / N
    Z = (p - p0) / (p0 * (1 - p0) / N)**.5
    p_norm = 2 * norm.sf(abs(Z))
    p_norm_less = norm.cdf(Z)
    p_norm_greater = norm.sf(Z)
    b_res = binomial(N, p0, x=events, print_out=False)
    #  print(b_res)
    p_bi = b_res["left_acc_p"]
    p_bi_r = b_res["right_acc_p"]
    #  p_bi_uneq = b_res['not equal p']
    #  rv = binom(N, p0)
    #  x = events
    #  p_bi_uneq = 1 - min(rv.sf(x - 1), rv.cdf(x)) - min(rv.cdf(x - 1), rv.sf(x))
    p_bi_uneq = binom_blaker_p(events, N, p0)

    std = (p * (1 - p) / N)**.5
    CI_l, CI_u = (max(0, p + norm.ppf(alpha / 2) * std),
                  min(1, p + norm.ppf(1 - alpha / 2) * std))
    CI_high = min(1, p + norm.ppf(1 - alpha) * std)
    CI_low = max(0, p + norm.ppf(alpha) * std)

# https://support.minitab.com/en-us/minitab/help-and-how-to/statistics/basic-statistics/how-to/1-proportion/methods-and-formulas/methods-and-formulas/
# Clopper-Pearson exact confidence interval method
    dfn = 2 * events
    dfd = 2 * (N - events + 1)
    F = f_dist.ppf(alpha / 2, dfn, dfd)
    p_exct_l = 0.0 if events == 0 else dfn * F / (dfd + dfn * F)
    F = f_dist.ppf(alpha, dfn, dfd)
    p_exct_low = 0.0 if events == 0 else dfn * F / (dfd + dfn * F)

    b_CI = binom_blaker_limits(events, N, level=1 - alpha, tol=1e-6)

    dfn = 2 * (events + 1)
    dfd = 2 * (N - events)
    F = f_dist.ppf(1 - alpha / 2, dfn, dfd)
    p_exct_u = 1.0 if events == N else dfn * F / (dfd + dfn * F)
    F = f_dist.ppf(1 - alpha, dfn, dfd)
    p_exct_high = 1.0 if events == N else dfn * F / (dfd + dfn * F)

    p_s = p_sterne(N, p0, events)
    p_b = _p_blaker(N, p0, events, binom(N, p0), b_res['pmf'])

    if print_out:
        from utilities import gen_table, format_stat
        print = print_port
        print("\n---- 单比例检验 ----")
        print(f'显著性水平 α = {alpha:.3f}；置信水平 = {1-alpha:.1%}')
        print(f'原假设 H0: p = p0；p0 = {format_stat(p0)}')
        print('备择假设 H1：双侧 p ≠ p0；左尾 p < p0；右尾 p > p0。')
        for title, rows, values in [
            ('样本统计', [['样本', 'N', '事件数', '比例'],
                          ['样本', N, events, format_stat(p)]], [
                ['样本', N, events, p]]),
            ('检验结果', [['方法', '双侧 p 值', '左尾 p 值', '右尾 p 值'],
                          ['正态近似', format_stat(p_norm), format_stat(p_norm_less), format_stat(p_norm_greater)],
                          ['Sterne 精确', format_stat(p_s), '*', '*'],
                          ['Blaker 精确', format_stat(p_b), '*', '*'],
                          ['调整 Blaker 精确', format_stat(p_bi_uneq), '*', '*'],
                          ['二项精确', '*', format_stat(p_bi), format_stat(p_bi_r)]], [
                ['正态近似', p_norm, p_norm_less, p_norm_greater],
                ['Sterne 精确', p_s, '*', '*'],
                ['Blaker 精确', p_b, '*', '*'],
                ['调整 Blaker 精确', p_bi_uneq, '*', '*'],
                ['二项精确', '*', p_bi, p_bi_r]]),
            ('总体比例的置信区间', [['方法', '双侧下限', '双侧上限', '单侧置信下限', '单侧置信上限'],
                          ['正态近似', format_stat(CI_l), format_stat(CI_u), format_stat(CI_low), format_stat(CI_high)],
                          ['Clopper-Pearson', format_stat(p_exct_l), format_stat(p_exct_u), format_stat(p_exct_low), format_stat(p_exct_high)],
                          ['调整 Blaker', format_stat(b_CI[0]), format_stat(b_CI[1]), '*', '*']], [
                ['正态近似', CI_l, CI_u, CI_low, CI_high],
                ['Clopper-Pearson', p_exct_l, p_exct_u, p_exct_low, p_exct_high],
                ['调整 Blaker', b_CI[0], b_CI[1], '*', '*']])]:
            print(title)
            table = gen_table(rows)
            table.align = 'r'
            table.align[table.field_names[0]] = 'l'
            print(StatTable(table, title, table.field_names, values,
                display=[[str(cell) for cell in row] for row in table.rows],
                number_formats=['0' if h in ('N', '事件数') else '0.000' for h in table.field_names]))
        print("调整 Blaker 行报告双侧精确 p 值；单侧精确检验采用二项分布尾概率，单侧精确置信限采用 Clopper-Pearson 方法。")
        print('p 值保留三位小数，0.000 为舍入显示。')
        #  print("\nJMP Test Probabilities in Distributions")

    chi_res = chi_square([[events, N - events],
                          [10000 * N * p0, 10000 * N * (1 - p0)]],
                         print_out=False, print_port=print_port)
    if print_out:
        print('检验结果（JMP 列联表；备择假设 H1: p ≠ p0）')
        values = [['Pearson', chi_res['chi sq Pearson'], chi_res['df'], chi_res['p Pearson']],
                  ['似然比', chi_res['chi sq LR'], chi_res['df'], chi_res['p LR']]]
        table = gen_table([['方法', '卡方统计量', '自由度', 'p 值'],
                           ['Pearson', format_stat(chi_res['chi sq Pearson']), chi_res['df'], format_stat(chi_res['p Pearson'])],
                           ['似然比', format_stat(chi_res['chi sq LR']), chi_res['df'], format_stat(chi_res['p LR'])]])
        table.align = 'r'
        table.align[table.field_names[0]] = 'l'
        print(StatTable(table, '检验结果（JMP 列联表；备择假设 H1: p ≠ p0）', table.field_names, values,
            display=[[str(cell) for cell in row] for row in table.rows]))

    return {"p norm": p_norm, "p Binomial": p_bi,
            "Z p less": p_norm_less,
            "CI norm": {"CI l": CI_l, "CI u": CI_u,
                        "CI high": CI_high, "CI low": CI_low},
            "p Sterne": p_s, "p Blaker": p_b,
            "CI exact": {"CI l": p_exct_l, "CI u": p_exct_u,
                         "CI high": p_exct_high, "CI low": p_exct_low},
            "JMP chi sq": chi_res, 'Blaker p': p_bi_uneq, 'Blaker CI': b_CI
            }


if __name__ == "__main__":
    print(prop_test_1sample(9, 250, .073, print_out=True))
    #  prop_2sample(n1=250, e1=9, e2=9, n2=350, print_out=True)
    #  prop_2sample(n2=250, e1=9, e2=9, n1=350, print_out=True)
    #  print(p_blaker(250, .073, 9), p_sterne(250, .073, 9))
    #  print(p_likelihood_ratio(250, .073, 9))
    #  print(p_likelihood_ratio(50, .35, 10))
    #  print(p_sterne(50, .35, 10))

def poisson_rate(counts, exposures, null=1, alpha=0.05,
                 alternative='two-sided', method='exact'):
    """Poisson rate or rate ratio. The exact tests and intervals use equal tails."""
    from scipy.stats import beta, chi2, poisson

    counts = tuple(integer_count(n) for n in counts)
    exposures = tuple(float(t) for t in exposures)
    if (len(counts) not in (1, 2) or len(counts) != len(exposures)
            or any(n is None or n < 0 for n in counts)
            or any(not np.isfinite(t) or t <= 0 for t in exposures)):
        raise ValueError('请输入非负整数事件数和有限的正暴露量。')
    if not 0 < alpha < 1 or not np.isfinite(null) or null <= 0:
        raise ValueError('显著性水平必须介于 0 和 1 之间，假设率或率比必须为有限正数。')
    if alternative not in ('less', 'greater', 'two-sided') or method not in ('exact', 'normal'):
        raise ValueError('无效的检验方向或方法。')

    tail = alpha / 2 if alternative == 'two-sided' else alpha
    zcrit = norm.isf(tail)
    rates = tuple(n / t for n, t in zip(counts, exposures))
    rate_intervals = [
        (0 if n == 0 or alternative == 'less' else chi2.ppf(tail, 2*n) / (2*t),
         np.inf if alternative == 'greater' else chi2.isf(tail, 2*n+2) / (2*t))
        for n, t in zip(counts, exposures)
    ]
    x, t1 = counts[0], exposures[0]
    result = {'rates': rates, 'rate_intervals': rate_intervals}
    if len(counts) == 1:
        expected = null*t1
        low, high = poisson.cdf(x, expected), poisson.sf(x-1, expected)
        statistic = x
        interval = rate_intervals[0]
        if method == 'normal':
            if min(x, expected) <= 10:
                raise ValueError('正态近似要求观测计数和零假设期望计数均大于 10。')
            statistic = (x-expected) / np.sqrt(expected)
            margin = zcrit*np.sqrt(x)/t1
            interval = (0 if alternative == 'less' else max(0, rates[0]-margin),
                        np.inf if alternative == 'greater' else rates[0]+margin)
    else:
        y, t2 = counts[1], exposures[1]
        total = x+y
        p0 = null*t1/(null*t1+t2)
        low, high = binom.cdf(x, total, p0), binom.sf(x-1, total, p0)
        statistic = x
        lower_p = 0 if x == 0 or alternative == 'less' else beta.ppf(tail, x, y+1)
        upper_p = 1 if y == 0 or alternative == 'greater' else beta.isf(tail, x+1, y)
        interval = (lower_p/(1-lower_p)*t2/t1,
                    np.inf if upper_p == 1 else upper_p/(1-upper_p)*t2/t1)
        ratio = rates[0]/rates[1] if y else (np.inf if x else None)
        difference = rates[0]-rates[1]
        difference_ci = None
        if min(counts) > 10:
            margin = zcrit*np.hypot(np.sqrt(x)/t1, np.sqrt(y)/t2)
            difference_ci = (float('-inf') if alternative == 'less' else difference-margin,
                             np.inf if alternative == 'greater' else difference+margin)
        result.update(ratio=ratio, difference=difference, difference_ci=difference_ci)
        if method == 'normal':
            if min(x, y, total*p0, total*(1-p0)) <= 10:
                raise ValueError('正态近似要求两组观测计数和条件期望计数均大于 10。')
            log_ratio = np.log(ratio)
            se = np.sqrt(1/x+1/y)
            statistic = (log_ratio-np.log(null))/se
            interval = (0 if alternative == 'less' else np.exp(log_ratio-zcrit*se),
                        np.inf if alternative == 'greater' else np.exp(log_ratio+zcrit*se))
    if method == 'normal':
        low, high = norm.cdf(statistic), norm.sf(statistic)
    pvalue = {'less': low, 'greater': high, 'two-sided': min(1, 2*min(low, high))}
    return dict(result, interval=interval, statistic=statistic, pvalue=pvalue[alternative])


def emit_poisson_rate(result, unit, method, direction, alpha, null, emit):
    def interval_text(interval):
        return '不可估计' if interval is None else f'[{interval[0]:.6g}, {interval[1]:.6g}]'

    unit = unit.strip() or '暴露单位'
    lines = [f'泊松率检验（{method}，{direction}）']
    for i, rate in enumerate(result['rates'], 1):
        lines.append(f'样本 {i} 率：{rate:.6g} 事件/{unit}')
        if len(result['rates']) == 2:
            lines.append(f'精确率区间：{interval_text(result["rate_intervals"][i-1])}')
    if len(result['rates']) == 2:
        ratio = result['ratio']
        lines.append('率比：不可估计（两组均无事件）' if ratio is None else f'率比：{ratio:.6g}')
        lines.append(f'率差：{result["difference"]:.6g} 事件/{unit}')
        lines.append(f'率差正态近似区间：{interval_text(result["difference_ci"])}')
    label = '率' if len(result['rates']) == 1 else '率比'
    lines.append(f'{1-alpha:.1%} {label}区间：{interval_text(result["interval"])}')
    statistic = '事件数' if method == '精确' else 'Z'
    lines.append(f'假设{label} = {null:.6g}，{statistic} = {result["statistic"]:.6g}，p = {result["pvalue"]:.6g}')
    emit('\n'.join(lines))
