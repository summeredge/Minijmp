"""Web adapters for the basic inference analyses exposed by the Tk dialogs."""
from collections.abc import Callable

import pandas as pd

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


ANALYSES = {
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


__all__ = ["ANALYSES"]
