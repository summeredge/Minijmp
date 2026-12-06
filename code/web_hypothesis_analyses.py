"""Web adapters for the basic inference analyses exposed by the Tk dialogs."""
from collections.abc import Callable
from functools import partial

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from equivalence_report import EQUIVALENCE_TITLES

def _column_name(series: pd.Series, fallback: str) -> str:
    return fallback if series.name is None else str(series.name)


def _alpha(parameters: dict) -> float:
    alpha = parameters.get("alpha", 0.05)
    if alpha is None or not 0 < alpha < 1:
        raise ValueError("显著性水平须介于 0 和 1 之间。")
    return alpha


def _paired_t(
    series: list[pd.Series], parameters: dict, emit: Callable[[object], None]
) -> dict:
    from t_test import paired_t_test
    from utilities import number_2lists

    if len(series) != 2:
        raise ValueError("配对 t 检验需要两列样本数据。")
    alpha = _alpha(parameters)
    first, second = number_2lists(
        series[0],
        series[1],
        col_name1=_column_name(series[0], "样本 1"),
        col_name2=_column_name(series[1], "样本 2"),
        print_out=True,
        print_port=emit,
    )
    return paired_t_test(
        first,
        second,
        print_out=True,
        u0=parameters.get("u0", 0),
        alpha=alpha,
        print_port=emit,
    )


def _two_sample_t(
    series: list[pd.Series], parameters: dict, emit: Callable[[object], None]
) -> dict:
    from t_test import t_test_2samples
    from utilities import number_list

    if len(series) != 2:
        raise ValueError("双样本 t 检验需要两列样本数据。")
    alpha = _alpha(parameters)
    first, second = [
        number_list(
            column,
            col_name=_column_name(column, fallback),
            print_out=True,
            print_port=emit,
        )
        for column, fallback in zip(series, ("样本 1", "样本 2"))
    ]
    return t_test_2samples(
        l1=first,
        l2=second,
        d0=parameters.get("d0", 0),
        alpha=alpha,
        pooled=parameters.get("pooled", False),
        print_out=True,
        print_port=emit,
    )


def _normality(
    series: list[pd.Series], parameters: dict, emit: Callable[[object], None]
) -> dict:
    from utilities import hypothesis_conclusion, norm_test, number_list

    if len(series) != 1:
        raise ValueError("正态性检验需要一列数据。")
    alpha = _alpha(parameters)
    values = number_list(
        series[0],
        col_name=_column_name(series[0], "数据"),
        print_out=True,
        print_port=emit,
    )
    result = norm_test(values, print_out=True, print_port=emit)
    for name, pvalue in (
        ("Shapiro–Wilk", result["shapiro p"]),
        ("Anderson–Darling", result["AD p"]),
    ):
        emit(f"{name}（α={alpha:.6g}）：{hypothesis_conclusion(pvalue, alpha)}。")
    emit("未拒绝时，现有数据不足以判定偏离正态。可结合 QQ 图评估偏离程度。")
    return result


def _one_way_anova(
    series: list[pd.Series], parameters: dict, emit: Callable[[object], None]
) -> dict:
    from one_way_ANOVA import JMP_ANOVA_t_test, one_way_anova
    from utilities import group_df_to_list, number_list

    if len(series) != 2:
        raise ValueError("单因子方差分析需要一列响应值和一列分组数据。")
    if len(series[0]) != len(series[1]):
        raise ValueError("响应值列与分组列的行数必须相同。")

    frame = pd.concat([series[0].rename("响应值"), series[1].rename("分组")], axis=1)
    labels = frame["分组"].unique()
    data = [
        number_list(group)
        for group in group_df_to_list(frame, y_key="响应值", grp_key="分组")
    ]
    if (
        len(data) < 2
        or any(len(group) < 2 for group in data)
        or not any(len(set(group)) > 1 for group in data)
    ):
        raise ValueError("ANOVA 要求至少两组，每组至少两个观测值，且组内变异大于 0。")

    alpha = _alpha(parameters)
    result = one_way_anova(data, labels, print_out=True, print_port=emit, alpha=alpha)
    if parameters.get("comp_mean", False):
        JMP_ANOVA_t_test(data, labels, print_out=True, print_port=emit, alpha=alpha)
    return result


def _two_way_anova(series, parameters, emit):
    from two_way_anova import two_way_anova, two_way_observations

    factor_a, factor_b, responses = series
    first, second, values = two_way_observations(factor_a, factor_b, responses)
    if len(set(first)) < 2 or len(set(second)) < 2:
        raise ValueError("双因子方差分析要求每个因子至少有两个有效水平。")
    return two_way_anova(values, factor_listA=first, factor_listB=second,
                         name_a=_column_name(factor_a, "因子 A"), name_b=_column_name(factor_b, "因子 B"),
                         interaction=parameters["interaction"], print_out=True, print_port=emit)


def _confidence_intervals(series, parameters, emit):
    from utilities import mean_std_CIs, number_list

    column, = series
    values = number_list(column, col_name=_column_name(column, "数据"), print_out=True, print_port=emit)
    if len(values) < 2:
        raise ValueError("置信区间至少需要两个有效观测。")
    alpha = _alpha(parameters)
    return mean_std_CIs(values, alpha=alpha, print_out=True, print_port=emit)


def _run_equivalence(series, options, emit, *, kind):
    from equivalence_report import emit_equivalence
    from t_test import equivalence_tost

    if options.get("direction") == "第一列减第二列":
        series = series[::-1]
    names = [column.name for column in series]
    if len(set(names)) != len(names) or any(
            not is_numeric_dtype(column.dtype) or is_bool_dtype(column.dtype) for column in series):
        raise ValueError("请选择所需的不同数值列。")
    target = options.get("target", 0.)
    lower, upper, alpha = (options[key] for key in ("lower", "upper", "alpha"))
    method = options.get("method")
    result = equivalence_tost(*(column.to_numpy(dtype=float, na_value=float("nan")) for column in series),
                              lower=lower, upper=upper, alpha=alpha, target=target,
                              paired=kind == "paired", pooled=method == "等方差")
    emit_equivalence(result, names, kind, target, lower, upper, alpha, method, emit)
    return result


def _plot_equivalence(result, options, *, kind):
    from matplotlib.figure import Figure
    from equivalence_report import plot_equivalence

    figure = Figure(figsize=(8, 3), layout="constrained")
    plot_equivalence(figure, result, kind, options["lower"], options["upper"], options["alpha"])
    return figure


ANALYSES = {
    "confidence_intervals": {
        "label": "置信区间",
        "columns": ["数据列"],
        "parameters": [
            {"id": "alpha", "label": "显著性水平（α）", "type": "number", "default": 0.05},
        ],
        "run": _confidence_intervals,
    },
    "paired_t": {
        "label": "配对 t 检验",
        "columns": ["样本 1", "样本 2"],
        "parameters": [
            {"id": "u0", "label": "假设差值均值", "type": "number", "default": 0},
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
        ],
        "run": _paired_t,
    },
    "two_sample_t": {
        "label": "双样本 t 检验",
        "columns": ["样本 1", "样本 2"],
        "parameters": [
            {"id": "d0", "label": "假设均值差（样本 2 - 样本 1）", "type": "number", "default": 0},
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
            {"id": "pooled", "label": "假定方差相等", "type": "boolean", "default": False},
        ],
        "run": _two_sample_t,
    },
    "normality": {
        "label": "正态性检验",
        "columns": ["数据"],
        "parameters": [
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
        ],
        "run": _normality,
    },
    "two_way_anova": {
        "label": "双因子方差分析",
        "columns": ["因子 A", "因子 B", "响应变量"],
        "parameters": [
            {"id": "interaction", "label": "包含交互作用", "type": "boolean", "default": True},
        ],
        "run": _two_way_anova,
    },
    "one_way_anova": {
        "label": "单因子方差分析",
        "columns": ["响应值", "分组"],
        "parameters": [
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
            {"id": "comp_mean", "label": "逐对比较（t 检验）", "type": "boolean", "default": False},
        ],
        "run": _one_way_anova,
    },
}


for kind, label in EQUIVALENCE_TITLES.items():
    options = [
        dict(id="lower", label="等效下限", type="number", default=None, required=True),
        dict(id="upper", label="等效上限", type="number", default=None, required=True),
        dict(id="alpha", label="显著性水平（α）", type="number", default=.05),
    ]
    if kind == "one":
        options.insert(0, dict(id="target", label="目标值", type="number", default=0))
    else:
        options.insert(0, dict(id="direction", label="差值方向", type="select",
                              default="第二列减第一列", choices=["第二列减第一列", "第一列减第二列"]))
    if kind == "independent":
        options.insert(1, dict(id="method", label="方法", type="select", default="Welch", choices=["Welch", "等方差"]))
    ANALYSES[f"equivalence_{kind}"] = dict(
        label=label, columns=["样本列"] if kind == "one" else ["第一样本列", "第二样本列"],
        parameters=options, run=partial(_run_equivalence, kind=kind),
        plot=partial(_plot_equivalence, kind=kind))


__all__ = ["ANALYSES"]
