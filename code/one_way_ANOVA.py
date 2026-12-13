from stat_table import StatTable
from pandas import isna
import statistics as stat
import numpy as np
from scipy.stats import t as t_test
########### Own Modules ############
from utilities import category_key, gen_table, format_stat, prediction_statistics, is_number, is_void
from two_way_anova import anova_f_test


def one_way_groups(values, labels, emit):
    groups = {}
    excluded = 0
    for value, label in zip(values, labels):
        if isna(label) or is_void(label) or not is_number(value):
            excluded += 1
        else:
            groups.setdefault(category_key(label), []).append(float(value))
    if excluded:
        emit(f"排除观测数：{excluded}（缺失分组标签或无效响应）。")
    return [key[1] for key in groups], list(groups.values())


def _group_coordinates(data):
    """各组以自身均值为原点，避免远离的组抹掉本组的微小变异。"""
    means, corrections, residuals = [], [], []
    for group in data:
        mean = stat.mean(float(v) for v in group)
        delta = np.asarray(group, dtype=float) - mean
        correction = float(delta.mean())
        means.append(mean)
        corrections.append(correction)
        residuals.append(delta - correction)
    return means, corrections, np.concatenate(residuals)


def one_way_anova(data, labels, print_out=False, print_port=print,
                  alpha=0.05):
    groups = list(labels)
    k = len(groups)
    ns = [len(group) for group in data]
    N = sum(ns)
    if k < 2 or any(n == 0 for n in ns):
        raise ValueError("单因素方差分析至少需要两个非空组。")
    if N <= k:
        raise ValueError("单因素方差分析需要正的残差自由度。")
    means, corrections, residuals = _group_coordinates(data)
    origin = stat.mean(means)
    offsets = (np.asarray(means) - origin) + corrections
    SSB = np.dot(ns, (offsets - np.average(offsets, weights=ns))**2)
    SSW = float(residuals @ residuals)
    SST = SSB + SSW
    # The projection onto group means has diagonal 1/n within each group.
    press, pred_r_squared = prediction_statistics(
        residuals, np.repeat(1 / np.asarray(ns), ns), SST)

    df_between = k - 1
    df_within = N - k
    df_total = N - 1

    MSB = SSB / df_between
    MSW = SSW / df_within
    pooled_variance = MSW
    stds = [(MSW / n)**.5 for n in ns]
    critical = t_test.ppf(1 - alpha / 2, df_within)
    CIs = [(mean + (low - critical * se), mean + (low + critical * se))
           for mean, low, se in zip(means, corrections, stds)]
    F, p = anova_f_test(MSB, MSW, df_between, df_within)

    if print_out:
        from utilities import hypothesis_conclusion

        print = print_port
        print("\n---- 单因素方差分析 ----")
        print("组数 = %d；总样本量 N = %d；显著性水平 alpha = %s" %
              (k, N, format_stat(alpha)))
        print("原假设 H0：各组总体均值相等；备择假设 H1：至少一组总体均值不同。")
        print("\n各组均值摘要（%.1f%% 总体均值双侧置信区间）" % ((1 - alpha) * 100))
        values = []
        t = gen_table([["组别", "N", "均值", "均值标准误", "置信下限", "置信上限"]])
        for i in range(k):
            values.append([groups[i], ns[i], means[i], stds[i], CIs[i][0], CIs[i][1]])
            t.add_row([groups[i], ns[i], format_stat(means[i]),
                       format_stat(stds[i]), format_stat(CIs[i][0]),
                       format_stat(CIs[i][1])])
        for column in t.field_names[1:]:
            t.align[column] = "r"
        print(StatTable(t, '各组均值摘要', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print("均值标准误及置信区间使用合并误差方差 = %s；区间为各组单独区间，非同时置信区间。" %
              format_stat(pooled_variance))
        print("\n方差分析表")
        values = [['组间', df_between, SSB, MSB, F, p],
                  ['组内（误差）', df_within, SSW, MSW, '*', '*'],
                  ['总计', df_total, SST, '*', '*', '*']]
        t = gen_table([
            ["来源", "自由度", "平方和", "均方", "F 值", "p 值"],
            ["组间", df_between, format_stat(SSB), format_stat(MSB),
             format_stat(F), format_stat(p)],
            ["组内（误差）", df_within, format_stat(SSW), format_stat(MSW), "*", "*"],
            ["总计", df_total, format_stat(SST), "*", "*", "*"]])
        for column in t.field_names[1:]:
            t.align[column] = "r"
        print(StatTable(t, '方差分析表', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print(f"模型摘要 · PRESS = {format_stat(press)}，预测 R² = {format_stat(pred_r_squared)}")
        print(f'整体 F 检验（α={alpha:.6g}）：{hypothesis_conclusion(p, alpha)}。')
        if np.isfinite(p) and p <= alpha:
            print('数据支持至少一组总体均值有差异。用多重比较确定具体组别，再结合差值与区间判断实际意义。')
        elif np.isfinite(p):
            print('当前数据不足以判定组间总体均值有差异。')
        print("模型假设：观测独立，组内误差近似正态且方差相等；本报告未检验这些条件。")
        print("* 表示不适用或不可用；p 值显示为 0.000 是舍入结果，不代表概率严格为零。")

    return {"F": F, "p": p,
            "df B": df_between, "df W": df_within, "df TTL": df_total,
            "MSB": MSB, "MSW": MSW, "MSE": MSW, "MSA": MSB, "CI": CIs,
            "press": press, "pred_r_squared": pred_r_squared
            }

# The means compare each pair in JMP uses pooled t-test
# while the pool includes all the keys, not only the two keys under testing
# If using unpooled t-test the p-value will be bigger than this "fully"
# pooled test

# The total pooled variance is (Sum of [(ni - 1) × si²]) / (N - k)
#     Where:
#     ni is the sample size of each group
#     si² is the variance of each group
#     N is the total sample size across all keys
#     k is the number of keys

# The standard error (SE) is calculated as:
# SE = sqrt(Sp_squared * (1/n1 + 1/n2))

# The t-statistic (t) is calculated as:
# t = (X1_bar - X2_bar) / SE

# in JMP, df is N-1 the total sample number not only the two keys


def JMP_ANOVA_t_test(data, labels, print_out=False, print_port=print,
                     alpha=0.05):
    # data come in as a dict
    # e.g. dict_data={"A":[2,1,3],"B":[3,4]}

    keys = list(labels)
    k = len(keys)
    ns = [len(group) for group in data]
    N = sum(ns)
    if k < 2 or any(n == 0 for n in ns):
        raise ValueError("逐对比较至少需要两个非空组。")
    df_error = N - k
    if df_error <= 0:
        raise ValueError("逐对比较需要正的残差自由度 N-k。")
    centers, corrections, residuals = _group_coordinates(data)
    means = [(center, i) for i, center in enumerate(centers)]
    pooled_variance = float(residuals @ residuals) / df_error
    if not np.isfinite(pooled_variance) or pooled_variance <= 0:
        raise ValueError("逐对比较无法计算有限且为正的标准误。")

    def t_test_anova(a, b, print_out=False):
        SE = (pooled_variance * (1 / ns[a] + 1 / ns[b]))**.5
        difference = (centers[a] - centers[b]) + (corrections[a] - corrections[b])
        t = difference / SE
        t = t if t > 0 else -t
        p = t_test.sf(t, df_error) * 2
        if print_out:
            print("SE=%.3f t=%.3f p=%.3f" % (SE, t, p))
        return {"t": t, "p": p, "SE": SE}

    ps = np.ones((k, k))
    for a in range(k):
        for b in range(a + 1, k):
            res = t_test_anova(a, b)
            ps[a][b] = ps[b][a] = res["p"]
            #  if print_out:
            #      print(
            #          "t-test means",
            #          keys[a],
            #          keys[b],
            #          "\tp = %.2f" %
            #          ps[a][b])

    means.sort(key=lambda x: (x[0], corrections[x[1]]))
    means = means[::-1]
    ordered = [index for _, index in means]
    rank = {index: position for position, index in enumerate(ordered)}
    groups = []
    for position, i in enumerate(ordered):
        for j in ordered[position + 1:]:
            if not ps[i][j] > alpha:
                continue
            if any(i in group and j in group for group in groups):
                continue
            for group in groups:
                if i in group and all(ps[j][member] > alpha for member in group):
                    group.append(j)
                    break
                if j in group and all(ps[i][member] > alpha for member in group):
                    group.append(i)
                    break
            else:
                groups.append([i, j])
    for index in ordered:
        if not any(index in group for group in groups):
            groups.append([index])
    groups.sort(key=lambda group: min(rank[index] for index in group))

    if print_out:
        print = print_port
        print("\n---- 均值逐对比较（合并方差 t 检验）----")
        print("显著性水平 alpha = %s；自由度 = %d；合并方差 = %s" %
              (format_stat(alpha), df_error, format_stat(pooled_variance)))
        print("各对比较 H0：两组总体均值相等；H1：两组总体均值不同（双侧）。")
        print("所有组共用合并方差；以下 p 值未作多重比较校正，不控制整组比较的错误率。")
        values = []
        t = gen_table([["组别 1", "组别 2", "p 值"]])
        for i in range(1, k):
            for j in range(i):
                values.append([keys[i], keys[j], ps[i][j]])
                t.add_row([keys[i], keys[j], format_stat(ps[i][j])])
        t.align["p 值"] = "r"
        print(StatTable(t, '均值逐对比较', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print("\n字母分组（按均值降序）")
        values = []
        t = gen_table([["字母分组", "组别", "均值"]])
        for i in range(k):
            key_i = means[i][1]
            gt = ""
            for j, grp in enumerate(groups):
                if key_i in grp:
                    letter = ''
                    value = j + 1
                    while value:
                        value, remainder = divmod(value - 1, 26)
                        letter = chr(65 + remainder) + letter
                    gt += letter + " "
                else:
                    gt += "  "
            values.append([gt, keys[key_i], means[i][0]])
            t.add_row([gt, keys[key_i], format_stat(means[i][0])])
        t.align["均值"] = "r"
        print(StatTable(t, '字母分组（按均值降序）', t.field_names, values,
            display=[[str(cell) for cell in row] for row in t.rows]))
        print("字母分组按全部逐对 p 值构建；共享字母表示当前未校正的逐对检验未达显著水平，不代表总体均值相等。")
        print("模型假设：观测独立，组内误差近似正态且方差相等；本报告未检验这些条件。")
        print("p 值显示为 0.000 是舍入结果，不代表概率严格为零。")

    return {"p": ps, "keys": keys, "groups": groups}


if __name__ == "__main__":
    labels = ['small', 'medium', 'big']
    data = [[31.0, 153.0, 454.0, 333.3, 41.4, -
             680.4, 89.0, -
             119.7, 79.5, 227.4, 86.5, 20.9, 0.3, 47.7, 60.8, 118.3], [939.5, 1495.4, 252.8, 471.3, 176.0, -
                                                                       424.3, 412.7], [859.8, 1102.2, 747.0, 829.0, 1082.0, 412.0, 681.1, -
                                                                                       639.3, 3758.0]]

    one_way_anova(data, labels, print_out=True)
    JMP_ANOVA_t_test(data, labels, print_out=True)
