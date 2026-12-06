"""双样本离散度报告与标准差多重比较图。"""
from stat_table import StatTable


def emit_variance_ratio(res, names, method, scale, direction, target, alpha, emit):
    emit("\n---- 双样本离散度检验 ----")
    notes = {
        "F": "经典 F 检验假设两总体正态且样本独立。",
        "Bonett": "Bonett 使用假设比值下的合并峰度，适用于等样本量、分布形状相近的独立样本。",
        "Levene": "Levene 使用组中位数绝对偏差并按假设比调整；比值推断要求组分布形状相近。",
    }
    emit(notes[method])
    emit(StatTable(title="样本离散度", headers=("样本", "N", "方差", "标准差"),
                             values=[(name, n, v, v**.5)
                                     for name, n, v in zip(names, res["n"], res["variances"])]))
    low, high = res["interval"]
    emit(StatTable(
        title="双样本离散度检验",
        headers=("方法", "尺度", "备择", "估计比值", "假设比值", "统计量", "p 值", "置信区间"),
        values=[(method, scale, direction, res["estimate"], target,
                 res["statistic"], res["pvalue"], f"{1-alpha:.1%} [{low:.6g}, {high:.6g}]")],
    ))


def plot_variance_intervals(figure, labels, intervals):
    from chart_style import style_axes

    ax = figure.add_subplot(111)
    positions = range(len(labels))
    ax.hlines(positions, intervals[:, 0], intervals[:, 1])
    ax.plot(intervals.ravel(), [i for i in positions for _ in range(2)], '|')
    ax.set(yticks=list(positions), yticklabels=labels,
           xlabel='标准差', title='标准差多重比较区间')
    ax.invert_yaxis()
    style_axes(ax)


def emit_variance_comparisons(data, labels, alpha, emit, *, include_bartlett, include_mc):
    from statistics import variance

    from chi_sq import equal_variances_mc

    extra = {}
    if include_bartlett:
        from scipy.stats import bartlett

        if any(variance(group) <= 0 for group in data):
            raise ValueError("Bartlett 检验需要所有组的样本方差均为正。")
        result = bartlett(*data)
        df = len(data) - 1
        extra["Bartlett"] = dict(statistic=result.statistic, df=df, p=result.pvalue)
        emit(f"Bartlett 全局方差检验（假设独立正态总体）\n"
             f"χ² = {result.statistic:.6g}，df = {df}，p = {result.pvalue:.6g}")
    if include_mc:
        pvalue, intervals = equal_variances_mc(data, alpha)
        extra["Banga–Fox"] = dict(p=pvalue, labels=labels, intervals=intervals)
        emit(f"Banga–Fox 图形多重比较的全局 p = {pvalue:.6g}。区间用于组间比较。")
        emit(StatTable(title="标准差多重比较区间", headers=["组别", "下界", "上界"],
                       values=[(label, *bounds) for label, bounds in zip(labels, intervals)]))
    return extra
