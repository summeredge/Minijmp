from stat_table import StatTable
from scipy.stats import f as f_stat
import statistics as stat
import math
from itertools import accumulate
import numpy as np
from statsmodels.formula.api import ols
from pandas import DataFrame as DF, isna
######## Own Modules ##########
from utilities import group_by2factors, gen_table, format_stat, prediction_statistics, is_number, is_void


def anova_f_test(numerator, denominator, df_num, df_den):
    if df_num <= 0 or df_den <= 0 or not math.isfinite(numerator) or not math.isfinite(denominator):
        return math.nan, math.nan
    if denominator == 0:
        return (math.inf, 0.0) if numerator > 0 else (math.nan, math.nan)
    statistic = numerator / denominator
    return statistic, f_stat.sf(statistic, df_num, df_den)


def _type3_sums(model, sizes):
    if model.df_resid <= 0:
        raise ValueError("双因素方差分析需要正的残差自由度。")
    # Scale the coefficient covariance by a unit error variance so the
    # numerator sums of squares remain defined even when MSE is zero.
    contrasts = np.eye(model.model.exog.shape[1])
    starts = accumulate((1, *sizes))
    return tuple(np.float64(model.f_test(contrasts[start:start + size],
                                        cov_p=model.normalized_cov_params).fvalue * size)
                 for start, size in zip(starts, sizes))


def SSA_SSB(data, *, return_model=False):
    # Source: https://www.pythonfordatascience.org/factorial-anova-python/
    # The direct output of the stats model python is different from Minitab
    # and JMP.
    # However, at least the sums of square are correct.
    l = []
    for i, ith_A in enumerate(data):
        for j, ith_A_jth_B in enumerate(ith_A):
            for k in ith_A_jth_B:
                l.append([i, j, k])
    df = DF(l, columns=["A", "B", "Y"])
    # Step 1: Fit the full model
    full_model = ols("Y ~ C(A, Sum) + C(B, Sum) + C(A, Sum):C(B, Sum)",
                     data=df).fit()
    if full_model.model.rank < full_model.model.exog.shape[1]:
        raise ValueError("双因素方差分析模型秩亏，无法独立估计所选效应。")

    # sample output, the Intercept is the [0] element
    #  Intercept              1812.640170
    #  C(A, Sum)                73.870879
    #  C(B, Sum)                51.032793
    #  C(A, Sum):C(B, Sum)      30.603340
    #  Residual                157.680773
    #  Name: sum_sq, dtype: float64
    a, b = len(data) - 1, len(data[0]) - 1
    sums = _type3_sums(full_model, (a, b, a * b))
    return (*sums, full_model) if return_model else sums
    # Both type III


def SSA_SSB_simple(data, *, return_model=False):
    l = []
    for i, ith_A in enumerate(data):
        for j, ith_A_jth_B in enumerate(ith_A):
            for k in ith_A_jth_B:
                l.append([i, j, k])
    df = DF(l, columns=["A", "B", "Y"])
    full_model = ols("Y ~ C(A, Sum) + C(B, Sum)",  # + C(A, Sum):C(B, Sum)",
                     data=df).fit()
    if full_model.model.rank < full_model.model.exog.shape[1]:
        raise ValueError("双因素方差分析模型秩亏，无法独立估计所选效应。")

    # To get the complete ANOVA table with Type 3 SS
    sums = (*_type3_sums(full_model, (len(data) - 1, len(data[0]) - 1)), full_model.ssr)
    return (*sums, full_model) if return_model else sums


def two_way_observations(factor_a, factor_b, response):
    """保留因子齐全且响应可转为有限数值的观测行。"""
    a, b, values = [], [], []
    for first, second, value in zip(factor_a, factor_b, response):
        if isna(first) or isna(second) or is_void(first) or is_void(second) or not is_number(value):
            continue
        a.append(first)
        b.append(second)
        values.append(float(value))
    return a, b, values


def two_way_anova(data, factor_listA=None, print_port=print, interaction=True,
                  factor_listB=None, print_out=False, name_a="A", name_b="B"):
    """
    The data input should be a 3D list, the first two dims are the
    two factors. If the factor_listA and B are inputted, the data should be a
    1D list.
    """
    if factor_listA is not None and factor_listB is not None:
        d = group_by2factors(factor_listA, factor_listB, data)
    else:
        d = data
    flat_list = [k for i in d for j in i for k in j]
    n = len(flat_list)
    a = len(d)
    b = len(d[0])
    y_bar = stat.mean(flat_list)
    SST = sum((x - y_bar)**2 for j in d for k in j for x in k)

#######
# The calculation below is more "traditional"
    #  y_bar_a = [stat.mean([k for j in i for k in j]) for i in d]
    #  y_bar_b = [stat.mean([k for j in range(a) for k in d[j][i]])
    #             for i in range(b)]
    #  n_a = [len([k for j in i for k in j]) for i in d]
    #  n_b = [len([k for j in range(a) for k in d[j][i]])
    #         for i in range(b)]
#     SSA=n*b*sum((i-y_bar)**2 for i in y_bar_a)
# The n here is the replicates in each condition not total N
# So it's only good for balanced data, i.e. identical observation
# numbers in each condition
# The method will give same result with TYPE 3 in the balanced situation

#   SSA=sum(j*(i-y_bar)**2 for i,j in zip(y_bar_a,n_a))
# This formula is good for unbalanced situation, but not same to the
# Minitab / JMP TYPE 3 approach

#     SSB=n*a*sum((i-y_bar)**2 for i in y_bar_b)
#    SSB=sum(j*(i-y_bar)**2 for i,j in zip(y_bar_b,n_b))
#    Re_SS_B=sum([(k-y_bar_b[bi])**2 for ai in range(a)
#                for bi in range(b) for k in d[ai][bi]])
#    print(SST-Re_SS_B)
    centered = [[[x - y_bar for x in cell] for cell in row] for row in d]
    if interaction:
        SSA, SSB, SSAB, fit = SSA_SSB(centered, return_model=True)
        SSE = 0
        for row in d:
            for cell in row:
                if len(cell) > 0:
                    mean = stat.mean(cell)
                    SSE += sum((x - mean)**2 for x in cell)
    else:
        SSA, SSB, SSE, fit = SSA_SSB_simple(centered, return_model=True)
        SSAB = 0
    press, pred_r_squared = prediction_statistics(fit.resid, fit.get_influence().hat_matrix_diag, SST)

    DFA = a - 1
    DFB = b - 1
    DFAB = DFA * DFB if interaction else 0
    DFT = n - 1
    DFE = DFT - DFA - DFB - DFAB

    tolerance = SST * (32 * np.finfo(float).eps)**2
    SSA, SSB = (np.float64(0) if value <= tolerance else value for value in (SSA, SSB))
    if interaction and SSAB <= tolerance:
        SSAB = np.float64(0)
    if not interaction and SSE <= tolerance:
        SSE = 0.0
    MSA = SSA / DFA
    MSB = SSB / DFB
    MSE = SSE / DFE
    FA, PA = anova_f_test(MSA, MSE, DFA, DFE)
    FB, PB = anova_f_test(MSB, MSE, DFB, DFE)
    if interaction:
        MSAB = SSAB / DFAB
        FAB, PAB = anova_f_test(MSAB, MSE, DFAB, DFE)
    else:
        FAB = MSAB = PAB = -1
    #  print(y_bar, y_bar_a, y_bar_b, n_b, n_a)

    if print_out:
        print = print_port
        print("\n---- 双因素方差分析（%s交互作用）----" % ("含" if interaction else "不含"))
        print("总样本量 N = %d；调整平方和采用 III 型。" % n)
        values = [[name_a, a],
                  [name_b, b]]
        t = gen_table([["因子", "水平数"], [name_a, a], [name_b, b]])
        t.align["水平数"] = "r"
        print(StatTable(t, '因子水平', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print("\n方差分析表")
        values = [[name_a, DFA, SSA, MSA, FA, PA],
                  [name_b, DFB, SSB, MSB, FB, PB]]
        t = gen_table([
            ["来源", "自由度", "调整平方和", "调整均方", "F 值", "p 值"],
            [name_a, DFA, format_stat(SSA), format_stat(MSA), format_stat(FA), format_stat(PA)],
            [name_b, DFB, format_stat(SSB), format_stat(MSB), format_stat(FB), format_stat(PB)]])
        if interaction:
            values.append([name_a + '*' + name_b, DFAB, SSAB, MSAB, FAB, PAB])
            t.add_row([name_a + "*" + name_b, DFAB, format_stat(SSAB),
                       format_stat(MSAB), format_stat(FAB), format_stat(PAB)])
        values.append(['误差', DFE, SSE, MSE, '*', '*'])
        t.add_row(["误差", DFE, format_stat(SSE), format_stat(MSE), "*", "*"])
        values.append(['总计', DFT, SST, '*', '*', '*'])
        t.add_row(["总计", DFT, format_stat(SST), "*", "*", "*"])
        for column in t.field_names[1:]:
            t.align[column] = "r"
        print(StatTable(t, '方差分析表', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print(f"模型摘要 · PRESS = {format_stat(press)}，预测 R² = {format_stat(pred_r_squared)}")
        print("各项 F 检验的 H0 为对应模型项效应为零；主效应应结合所选模型解释。")
        if interaction:
            print("交互作用检验因子效应是否随另一因子的水平改变。")
        print("模型假设：观测独立，误差近似正态且方差相等；本报告未检验这些条件。")
        print("* 表示不适用或不可用；p 值显示为 0.000 是舍入结果，不代表概率严格为零。")

    return {"N": n, "SSE": SSE, "MSE": MSE, "SSA": SSA, "MSA": MSA,
            "SSB": SSB, "SSAB": SSAB, "MSB": MSB, "MSAB": MSAB, "DF A": DFA,
            "DF B": DFB, "DF AB": DFAB, "F A": FA, "F B": FB, "F AB": FAB,
            "p A": PA, "p B": PB, "p AB": PAB,
            "press": press, "pred_r_squared": pred_r_squared}

# The results were tested with Minitab express and JMP 17
# for both balanced and unbalanced data sets


if __name__ == "__main__":
    data = [
        ['male', 'C', 12.40],
        ['female', 'A', 7.69],
        ['male', 'C', 14.01],
        ['female', 'A', 9.69],
        ['male', 'C', 11.65],
        ['female', 'A', 8.89],
        ['female', 'A', 6.94],
        ['female', 'A', 2.13],
        ['female', 'A', 7.26],
        ['female', 'A', 5.87],
        ['male', 'B', 12.93],
        ['female', 'C', 12.19],
        ['female', 'A', 7.20],
        ['male', 'C', 13.88],
        ['male', 'A', 8.18],
        ['male', 'B', 16.64],
        ['female', 'C', 9.41],
        ['male', 'C', 11.21],
        ['female', 'B', 8.35],
        ['male', 'A', 7.24],
        ['female', 'A', 6.81],
        ['male', 'B', 9.81],
        ['female', 'A', 6.67],
        ['female', 'A', 6.98],
        ['female', 'A', 7.07],
        ['female', 'C', 2.40],
        ['male', 'B', 7.84],
        ['female', 'B', 3.84],
        ['male', 'B', 9.42],
        ['male', 'A', 7.00],
        ['male', 'A', 7.00],
        ['female', 'A', 5.00],
        ['male', 'A', 8.00]
    ]
    df = DF(data, columns=['Gender', 'Group', 'Value'])
    d = group_by2factors(df["Gender"], df["Group"], df["Value"])
    two_way_anova(d, print_out=True)
    c1 = ['A', 'A', 'A', 'A', 'A', 'A', 'A', 'A', 'A', 'A',
          'B', 'B', 'B', 'B', 'B', 'B', 'B', 'B', 'B', 'B',
          'C', 'C', 'C', 'C', 'C', 'C', 'C', 'C', 'C', 'C']

    c2 = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5,
          1, 1, 2, 2, 3, 3, 4, 4, 5, 5,
          1, 1, 2, 2, 3, 3, 4, 4, 5, 5]

    c3 = [167, 162, 210, 213, 187, 183, 189, 196, 156, 147,
          155, 157, 206, 199, 182, 179, 184, 178, 143, 142,
          152, 155, 206, 203, 180, 181, 180, 182, 146, 154]
    d = group_by2factors(c2, c1, c3)
    #  print(SSA_SSB_simple(d))
    #  two_way_anova_simple(d, print_out=True)
    two_way_anova(d, print_out=True)
    two_way_anova(d, print_out=True, interaction=False)
