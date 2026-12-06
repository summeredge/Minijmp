"""等效性检验的通用报告和区间图。"""
from stat_table import StatTable


EQUIVALENCE_TITLES = {
    "one": "单样本等效性检验",
    "independent": "双独立样本等效性检验",
    "paired": "配对样本等效性检验",
}


def plot_equivalence(figure, res, kind, lower, upper, alpha):
    from chart_style import style_axes

    lo, hi = res["interval"]
    estimate = res["estimate"]
    title = EQUIVALENCE_TITLES[kind]
    ax = figure.add_subplot(111)
    ax.axvspan(lower, upper, alpha=.15, color="tab:green")
    ax.axvline(lower, color="tab:green", linestyle="--")
    ax.axvline(upper, color="tab:green", linestyle="--")
    ax.errorbar(estimate, 0, xerr=([estimate-lo], [hi-estimate]),
                fmt="o", capsize=6)
    ax.set(xlabel="均值偏差" if kind == "one" else "均值差",
           title=f"{title} · {1-2*alpha:.1%} 区间", yticks=[])
    style_axes(ax)


def emit_equivalence(res, names, kind, target, lower, upper, alpha, method, emit):
    lo, hi = res["interval"]
    estimate = res["estimate"]
    title = EQUIVALENCE_TITLES[kind]
    if kind != "independent":
        method = "单样本 t（配对差）" if kind == "paired" else "单样本 t"
    comparison = f"{names[0]} − {target:.8g}" if len(names) == 1 else f"{names[1]} − {names[0]}"
    emit(f"\n---- {title} ----\n{comparison} · {method} · α={alpha:.8g}")
    emit("等效界限须在分析前确定。差异检验不显著不能证明等效，两项单侧检验均须显著。")
    emit(StatTable(
        title="等效性单侧检验", headers=("备择", "界限", "t", "自由度", "p 值"),
        values=[("大于下限", lower, res["t_lower"], res["df"], res["p_lower"]),
                ("小于上限", upper, res["t_upper"], res["df"], res["p_upper"])],
    ))
    if res["equivalent"]:
        conclusion = "达到统计等效"
    elif hi < lower or lo > upper:
        conclusion = "区间完全位于等效界限之外"
    else:
        conclusion = "证据不足以判定等效"
    emit(StatTable(
        title="等效性区间及结论", headers=("估计值", "置信水平", "区间下限", "区间上限", "结论"),
        values=[(estimate, f"{1-2*alpha:.1%}", lo, hi, conclusion)],
    ))
