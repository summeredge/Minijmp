"""Web adapters for the basic inference analyses exposed by the Tk dialogs."""
from collections.abc import Callable
from functools import partial

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from equivalence_report import EQUIVALENCE_TITLES
from power_report import BASIC_POWER_METHODS, POWER_DIRECTIONS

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

    alpha = _alpha(parameters)
    summaries = [{f"{key}{group}": parameters.get(f"{key}{group}") for key in ("n", "u", "s")}
                 for group in (1, 2)]
    uses_summary = [None not in summary.values() for summary in summaries]
    needed = uses_summary.count(False)
    if len(series) not in (needed, 2):
        raise ValueError("请为两组分别选择样本列或填写完整的汇总数据。")
    remaining = iter(series)
    inputs = {}
    zero_spread = []
    for index, (summary, use_summary) in enumerate(zip(summaries, uses_summary)):
        group = index + 1
        if use_summary:
            n, std = summary[f"n{group}"], summary[f"s{group}"]
            if int(n) != n or n < 2 or std < 0:
                raise ValueError(f"样本 {group} 的数量须为至少 2 的整数，标准差须为非负数。")
            summary[f"n{group}"] = int(n)
            inputs.update(summary)
            zero_spread.append(std == 0)
        else:
            column = series[index] if len(series) == 2 else next(remaining)
            sample = number_list(column, col_name=_column_name(column, f"样本 {group}"),
                                 print_out=True, print_port=emit)
            if len(sample) < 2:
                raise ValueError(f"样本 {group} 至少需要两个有效观测。")
            inputs[f"l{group}"] = sample
            zero_spread.append(min(sample) == max(sample))
    if all(zero_spread):
        raise ValueError("两组标准差不能同时为零。")
    return t_test_2samples(
        **inputs, d0=parameters.get("d0", 0), alpha=alpha,
        pooled=parameters.get("pooled", False), print_out=True, print_port=emit,
    )


def _normality(
    series: list[pd.Series], parameters: dict, emit: Callable[[object], None]
) -> dict:
    from utilities import hypothesis_conclusion, norm_test, normality_option, number_list

    if len(series) != 1:
        raise ValueError("正态性检验需要一列数据。")
    alpha = _alpha(parameters)
    values = number_list(
        series[0],
        col_name=_column_name(series[0], "数据"),
        print_out=True,
        print_port=emit,
    )
    method = parameters.get('method', 'Shapiro–Wilk / Anderson–Darling')
    if method == 'Shapiro–Wilk / Anderson–Darling':
        if len(values) < 3:
            raise ValueError("正态性检验至少需要 3 个有效观测。")
        result = norm_test(values, print_out=True, print_port=emit)
        statements = [("Shapiro–Wilk", result["shapiro p"]),
                      ("Anderson–Darling", result["AD p"])]
    else:
        statistic, pvalue, note = normality_option(values, method)
        result = {'statistic': statistic, 'p': pvalue}
        emit(f'{method} 正态性检验，统计量 = {statistic:.6g}，p = {pvalue:.6g}。\n'
             f'原假设为独立同分布的正态总体。{note}')
        statements = [(method, pvalue)]
    for name, pvalue in statements:
        emit(f"{name}（α={alpha:.6g}）：{hypothesis_conclusion(pvalue, alpha)}。")
    emit("未拒绝时，现有数据不足以判定偏离正态。可结合 QQ 图评估偏离程度。")
    return {'result': result, 'values': values, 'label': str(series[0].name), 'method': method}


def _plot_normality(output, parameters):
    if not parameters.get('qq'):
        return None
    from matplotlib.figure import Figure
    from scipy.stats import probplot
    from chart_style import style_axes

    figure = Figure(layout='constrained')
    axis = figure.subplots()
    probplot(output['values'], dist='norm', plot=axis)
    axis.set_xlabel('Theoretical quantiles')
    axis.set_ylabel(output['label'])
    style_axes(axis)
    return figure


def _anova_columns(series, emit):
    from utilities import number_list

    labels = [_column_name(column, str(i + 1)) for i, column in enumerate(series)]
    if len(set(labels)) != len(labels):
        raise ValueError("请为各组选择不同的数据列。")
    data = [number_list(column, col_name=label, print_out=True, print_port=emit)
            for column, label in zip(series, labels)]
    return labels, data


def _anova_validate(data):
    if (len(data) < 2 or any(len(group) < 2 for group in data)
            or not any(len(set(group)) > 1 for group in data)):
        raise ValueError("ANOVA 要求至少两组，每组至少两个观测值，且组内变异大于 0。")


def _one_way_anova(series, parameters, emit, *, wide=False):
    from one_way_ANOVA import JMP_ANOVA_t_test, one_way_anova, one_way_groups

    if wide:
        labels, data = _anova_columns(series, emit)
        xlabel, ylabel = "Labels", "Values"
    else:
        if len(series) != 2 or len(series[0]) != len(series[1]):
            raise ValueError("单因子方差分析需要行数相同的响应值列和分组列。")
        labels, data = one_way_groups(*series, emit)
        xlabel, ylabel = _column_name(series[1], "分组"), _column_name(series[0], "响应值")
    alpha = _alpha(parameters)
    result = one_way_anova(data, labels, print_out=True, print_port=emit, alpha=alpha)
    if parameters.get("comp_mean", False):
        if result["MSE"] > 0:
            JMP_ANOVA_t_test(data, labels, print_out=True, print_port=emit, alpha=alpha)
        else:
            emit("组内误差均方为零，逐对比较不可用。")
    return result, labels, data, xlabel, ylabel


def _plot_anova(output, options):
    from matplotlib.figure import Figure
    from sb_misc import interval_plot
    from utilities import hash_combined

    if not options["show_plot"]:
        return None
    result, labels, data, xlabel, ylabel = output
    if len(set(labels)) != len(labels):
        # Python / pandas 把 True 和 1 视为同一类别；绘图必须与分析同组。
        labels = [repr(label) for label in labels]
    frame = pd.DataFrame([(label, value) for label, values in zip(labels, data) for value in values],
                         columns=["分组", "响应"])
    intervals = {hash_combined(values): ci for values, ci in zip(data, result["CI"])}
    figure = Figure(figsize=(8, 5), layout="constrained")
    interval_plot(data=frame, x="分组", y="响应", ax=figure.add_subplot(), CIs=intervals,
                  xlabel=options["xlabel"] or xlabel, ylabel=options["ylabel"] or ylabel,
                  y_min=options["y_min"], y_max=options["y_max"], grid=options["show_grid"],
                  y_ref=options["y_ref"], show_y_ref_label=options["y_ref_label"],
                  title=f"Interval plot of {1 - options['alpha']:.1%} CI of mean")
    return figure


def _anova_compare(series, parameters, emit):
    from one_way_ANOVA import JMP_ANOVA_t_test

    labels, data = _anova_columns(series, emit)
    _anova_validate(data)
    return JMP_ANOVA_t_test(data, labels, print_out=True, print_port=emit, alpha=_alpha(parameters))


def _basic_power(_series, options, emit):
    from basic_power import basic_power
    from power_report import emit_basic_power

    label = options["method"]
    method = BASIC_POWER_METHODS[label]
    settings = dict(alpha=options["alpha"], alternative=POWER_DIRECTIONS[options["direction"]])
    n = options["n"]
    if n is not None:
        if int(n) != n:
            raise ValueError("每组样本量须为整数。")
        n = int(n)
    if method.startswith("p"):
        settings.update(p0=options["p0"], p1=options["p1"])
    else:
        settings["sigma"] = options["sigma"]
        if method == "anova":
            groups = options["groups"]
            if int(groups) != groups:
                raise ValueError("方差分析组数须为整数。")
            settings["groups"] = int(groups)
    result = basic_power(method, n=n, target=options["target"], effect=options["effect"], **settings)
    emit_basic_power(result, label, options["direction"], settings, emit)
    return result, settings


def _plot_basic_power(output, options):
    from matplotlib.figure import Figure
    from power_report import plot_basic_power

    result, settings = output
    figure = Figure(figsize=(8, 5), layout="constrained")
    plot_basic_power(figure, result, options["method"], settings)
    return figure


def _contingency(frame, columns, options, emit, *, summarized=False):
    from chi_sq import chi_square
    from chi_square_reports import contingency_counts
    from utilities import count_2factors

    if len(columns) != len(set(columns)):
        raise ValueError("请选择不同的数据列。")
    if summarized:
        index = options["row_label_column"]
        labels = None
        if index is not None:
            if index != int(index) or not 0 <= index < frame.shape[1]:
                raise ValueError("请选择有效的行标签列。")
            labels = frame.iloc[:, int(index)]
        data, row_labels, col_labels = contingency_counts(frame[columns], labels, emit)
    else:
        data, row_labels, col_labels = count_2factors(frame[columns[0]], frame[columns[1]])
    if not data:
        raise ValueError("没有可用于分析的有效频数行。")
    return chi_square(data, print_out=True, print_port=emit, print_table=True,
                      rKeys=row_labels, cKeys=col_labels)


def fit_proportion_counts(series, emit, *, summarized=False):
    from chi_square_reports import contingency_counts
    from utilities import count_1factor

    if summarized:
        labels, frequency = series
        data, levels, _ = contingency_counts(frequency.to_frame(), labels, emit)
        counts = [row[0] for row in data]
    else:
        counts, levels = count_1factor(series[0])
    if len(levels) < 2 or sum(counts) <= 0:
        raise ValueError("至少需要两个水平和正的总频数。")
    return counts, levels


def _fit_proportions(series, options, emit, *, summarized=False):
    import csv
    from io import StringIO
    from math import isfinite

    from chi_square_reports import chi_square_fit

    counts, levels = fit_proportion_counts(series, emit, summarized=summarized)
    try:
        rows = [row for row in csv.reader(StringIO(options["probabilities"]), strict=True) if row]
        pairs = [(level.strip(), float(value)) for level, value in rows]
    except (ValueError, csv.Error) as error:
        raise ValueError("每行须填写水平及其假设概率，使用逗号分隔。") from error
    keys = [str(level).strip() for level in levels]
    if [level for level, _ in pairs] == keys:
        values = [value for _, value in pairs]
    else:
        probabilities = dict(pairs)
        if len(pairs) != len(keys) or len(probabilities) != len(keys) or set(keys) != probabilities.keys():
            raise ValueError("请为每个观测水平填写一项对应的假设概率。")
        values = [probabilities[key] for key in keys]
    if any(not isfinite(value) or value <= 0 for value in values):
        raise ValueError("假设概率必须为有限正数。")
    total = sum(values)
    if not isfinite(total):
        raise ValueError("假设概率的总和必须有限。")
    if total != 1:
        emit("假设概率总和不为 1，已按比例重新调整。")
        values = [value / total for value in values]
    return chi_square_fit(counts, levels, values, emit)


def _variance_ratio(series, options, emit):
    from chi_sq import variance_ratio_test
    from variance_report import emit_variance_ratio

    mode = options["input_mode"]
    samples = summary = None
    names = ["样本 1", "样本 2"]
    if mode == "汇总":
        values = [options[key] for key in ("value_1", "value_2")]
        sizes = [options[key] for key in ("n_1", "n_2")]
        if None in (*values, *sizes) or min(values) <= 0:
            raise ValueError("请输入两组样本量和正的汇总离散度。")
        if options["summary_scale"] == "标准差":
            values = [value**2 for value in values]
        summary = list(zip(sizes, values))
    else:
        if len(series) != 2 or series[0].name == series[1].name:
            raise ValueError("请选择所需的两列不同数据。")
        numeric = series[:1] if mode == "数值列和分组列" else series
        if any(not is_numeric_dtype(column.dtype) or is_bool_dtype(column.dtype) for column in numeric):
            raise ValueError("样本列必须为数值列。")
        if mode == "数值列和分组列":
            rows = list(series[0].groupby(series[1], sort=False, observed=True))
            if len(rows) != 2:
                raise ValueError("分组列必须恰有两个组。")
            names = [str(label) for label, _ in rows]
            samples = [values.to_numpy(dtype=float, na_value=float("nan")) for _, values in rows]
        else:
            names = [_column_name(column, fallback) for column, fallback in zip(series, names)]
            samples = [column.to_numpy(dtype=float, na_value=float("nan")) for column in series]
    method = options["method"].replace("经典 ", "")
    direction = options["direction"]
    scale_label = options["scale"]
    target, alpha = options["target"], _alpha(options)
    result = variance_ratio_test(samples, summary=summary, method=method, target=target, alpha=alpha,
                                 scale="std" if scale_label == "标准差比" else "variance",
                                 alternative={"双侧": "two-sided", "左侧": "less", "右侧": "greater"}[direction])
    emit_variance_ratio(result, names, method, scale_label, direction, target, alpha, emit)
    return result


def _multi_variance(series, options, emit):
    from chi_sq import multi_pop_var_test
    from utilities import number_list
    from variance_report import emit_variance_comparisons

    labels = [_column_name(column, str(index + 1)) for index, column in enumerate(series)]
    data = [number_list(column, col_name=label, print_out=True, print_port=emit)
            for column, label in zip(series, labels)]
    if len(data) < 2 or any(len(group) < 3 for group in data):
        raise ValueError("请选择至少两组，每组至少三个有效观测。")
    alpha = _alpha(options)
    extra = emit_variance_comparisons(data, labels, alpha, emit,
                                      include_bartlett=options["bartlett"], include_mc=options["mc"])
    return multi_pop_var_test(data, labels, print_out=True, print_port=emit, alpha=alpha) | extra


def _plot_multi_variance(result, _options):
    from matplotlib.figure import Figure
    from variance_report import plot_variance_intervals

    if "Banga–Fox" not in result:
        return None
    comparison = result["Banga–Fox"]
    figure = Figure(figsize=(8, 4), layout="constrained")
    plot_variance_intervals(figure, comparison["labels"], comparison["intervals"])
    return figure


def _run_proportion(frame, _columns, options, emit, *, groups):
    from proportion_test import integer_count, prop_2sample, prop_test_1sample
    from utilities import event_count

    counts = []
    for group in range(1, groups + 1):
        n, e = (options[f"{key}_{group}"] for key in ("trials", "events"))
        if n is None or e is None:
            column = options[f"proportion_{group}_column"]
            if column is None or column != int(column) or not 0 <= column < frame.shape[1]:
                raise ValueError(f"请选择样本 {group} 的数据列或填写完整计数。")
            n, e = event_count(frame.iloc[:, int(column)], options[f"event_{group}"])
        n, e = integer_count(n), integer_count(e)
        if n is None or e is None or n < 1 or not 0 <= e <= n:
            raise ValueError("试验次数必须为正整数，事件数必须是不超过试验次数的非负整数。")
        counts.append((n, e))
    alpha = _alpha(options)
    if groups == 1:
        n, e = counts[0]
        return prop_test_1sample(N=n, events=e, p0=options["p0"], alpha=alpha, print_out=True, print_port=emit)
    (n1, e1), (n2, e2) = counts
    return prop_2sample(n1=n1, n2=n2, e1=e1, e2=e2, alpha=alpha, print_out=True, print_port=emit)


def _run_poisson_rate(_series, options, emit, *, groups):
    from proportion_test import emit_poisson_rate, poisson_rate

    counts = [options[f"events_{group}"] for group in range(1, groups + 1)]
    exposures = [options[f"exposure_{group}"] for group in range(1, groups + 1)]
    null, alpha = options["null"], _alpha(options)
    direction, method = options["direction"], options["method"]
    result = poisson_rate(counts, exposures, null=null, alpha=alpha,
                          alternative={"双侧": "two-sided", "小于": "less", "大于": "greater"}[direction],
                          method="exact" if method == "精确" else "normal")
    emit_poisson_rate(result, options["unit"], method, direction, alpha, null, emit)
    return result


def _single_sample(series, options, emit, *, kind):
    from chi_sq import var_1sample
    from t_test import t_test_1sample, z_test_1sample
    from utilities import number_list

    alpha = _alpha(options)
    summary_keys = {
        "t": ("sample_n", "sample_mean", "sample_std"),
        "z": ("sample_n", "sample_mean"),
        "std": ("sample_n", "sample_std"),
    }[kind]
    summary = {key: options[key] for key in summary_keys}
    minimum = 1 if kind == "z" else 2
    data = None
    if None not in summary.values():
        n = summary["sample_n"]
        if n < minimum or n != int(n):
            raise ValueError(f"样本量必须是大于或等于 {minimum} 的整数。")
        summary["sample_n"] = int(n)
        std = summary.get("sample_std")
        if std is not None and (std < 0 or (kind == "t" and std == 0)):
            raise ValueError("样本标准差无效。")
    else:
        summary = {}
        if not series:
            raise ValueError("请选择样本列或填写完整的汇总数据。")
        column, = series
        data = number_list(column, col_name=_column_name(column, "数据"), print_out=True, print_port=emit)
        if len(data) < minimum or (kind == "t" and min(data) == max(data)):
            raise ValueError("有效样本量不足，或样本标准差为零。")
    kwargs = dict(alpha=alpha, print_out=True, print_port=emit, **summary)
    s0 = options.get("s0")
    if s0 is not None and s0 <= 0:
        raise ValueError("总体标准差必须大于零。")
    if kind == "z":
        return z_test_1sample(data, options["target"], s0, **kwargs)
    if kind == "std":
        return var_1sample(data, s0=s0, **kwargs)
    return t_test_1sample(data, options["target"], **kwargs)


def _two_way_anova(series, parameters, emit):
    from two_way_anova import two_way_anova, two_way_observations

    factor_a, factor_b, responses = series
    first, second, values = two_way_observations(factor_a, factor_b, responses)
    if len(values) < len(responses):
        emit(f"排除观测数：{len(responses) - len(values)}（缺失因子标签或无效响应）。")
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


ANOVA_PARAMETERS = [
    dict(id="alpha", label="显著性水平", type="number", default=.05),
    dict(id="comp_mean", label="逐对比较（t 检验）", type="boolean", default=False),
    dict(id="show_plot", label="显示区间图", type="boolean", default=True),
    dict(id="show_grid", label="显示网格线", type="boolean", default=False),
    dict(id="xlabel", label="横轴标签", type="text", default=""),
    dict(id="ylabel", label="纵轴标签", type="text", default=""),
    dict(id="y_min", label="纵轴最小值", type="number", default=None),
    dict(id="y_max", label="纵轴最大值", type="number", default=None),
    dict(id="y_ref", label="水平参考线（逗号分隔）", type="text", default=""),
    dict(id="y_ref_label", label="显示参考线标签", type="boolean", default=False),
]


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
            {"id": "u0", "label": "假设差值均值（样本 1 - 样本 2）", "type": "number", "default": 0},
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
        ],
        "run": _paired_t,
    },
    "two_sample_t": {
        "label": "双样本 t 检验",
        "columns": ["样本 1", "样本 2"],
        "optional_columns": 2,
        "parameters": [
            {"id": "d0", "label": "假设均值差（样本 2 - 样本 1）", "type": "number", "default": 0},
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
            {"id": "pooled", "label": "假定方差相等", "type": "boolean", "default": False},
            *(dict(id=f"{key}{group}", label=f"样本 {group} 汇总{label}", type="number", default=None)
              for group in (1, 2) for key, label in (("n", "样本量"), ("u", "均值"), ("s", "标准差"))),
        ],
        "run": _two_sample_t,
    },
    "normality": {
        "label": "正态性检验",
        "columns": ["数据"],
        "parameters": [
            {"id": "method", "label": "检验方法", "type": "select",
             "default": "Shapiro–Wilk / Anderson–Darling",
             "choices": ["Shapiro–Wilk / Anderson–Darling", "Ryan–Joiner", "KS"]},
            {"id": "qq", "label": "显示 QQ 图", "type": "boolean", "default": False},
            {"id": "alpha", "label": "显著性水平", "type": "number", "default": 0.05},
        ],
        "statistics": lambda output: output["result"],
        "plot": _plot_normality,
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
    "one_way_anova": dict(label="单因子方差分析", columns=["响应值", "分组"],
                          parameters=ANOVA_PARAMETERS, run=_one_way_anova,
                          plot=_plot_anova, statistics=lambda output: output[0]),
    "one_way_anova_columns": dict(label="单因子方差分析（多列）", columns=["第一组", "其他组"],
                                  multiple_columns=True, parameters=ANOVA_PARAMETERS,
                                  run=partial(_one_way_anova, wide=True), plot=_plot_anova,
                                  statistics=lambda output: output[0]),
    "anova_mean_comparison": dict(label="均值比较（t 检验）", columns=["第一组", "其他组"],
                                  multiple_columns=True, parameters=ANOVA_PARAMETERS[:1], run=_anova_compare),

}


_SAMPLE_N = dict(id="sample_n", label="汇总样本量", type="number", default=None)
_SAMPLE_MEAN = dict(id="sample_mean", label="汇总样本均值", type="number", default=None)
_SAMPLE_STD = dict(id="sample_std", label="汇总样本标准差", type="number", default=None)
_TARGET = dict(id="target", label="假设均值", type="number", default=0)
_ALPHA = dict(id="alpha", label="显著性水平（α）", type="number", default=.05)
for method, kind, label, fields in (
    ("t_test", "t", "单样本 t 检验", [_TARGET, _SAMPLE_MEAN, _SAMPLE_STD]),
    ("z_test", "z", "单样本 Z 检验", [
        _TARGET, dict(id="s0", label="已知总体标准差", type="number", default=None, required=True), _SAMPLE_MEAN]),
    ("single_std_test", "std", "单样本标准差检验", [
        dict(id="s0", label="假设总体标准差", type="number", default=None, required=True), _SAMPLE_STD]),
):
    ANALYSES[method] = dict(label=label, columns=["数据列"], optional_columns=1,
                            parameters=[*fields, _SAMPLE_N, _ALPHA], run=partial(_single_sample, kind=kind))


ANALYSES["basic_power"] = dict(
    label="基础功效与样本量", columns=[], run=_basic_power, plot=_plot_basic_power,
    statistics=lambda output: output[0], parameters=[
        dict(id="method", label="检验", type="select", default="单样本 t", choices=list(BASIC_POWER_METHODS)),
        dict(id="direction", label="备择方向", type="select", default="双侧", choices=list(POWER_DIRECTIONS)),
        dict(id="n", label="每组样本量", type="number", default=None),
        dict(id="target", label="目标功效", type="number", default=None),
        dict(id="effect", label="效应（均值差或组均值偏差 RMS）", type="number", default=None),
        dict(id="sigma", label="总体标准差", type="number", default=1),
        dict(id="p0", label="假设比例／组 2 比例", type="number", default=None),
        dict(id="p1", label="备择比例／组 1 比例", type="number", default=None),
        dict(id="groups", label="方差分析组数", type="number", default=2),
        _ALPHA,
    ])


_PROBABILITIES = dict(id="probabilities", label="假设概率（每行：水平,概率）",
                      type="text", default=None, required=True)
ANALYSES.update(
    chi_square_contingency=dict(label="列联表与卡方检验", columns=["行变量", "列变量"],
                                parameters=[], run_frame=_contingency),
    chi_square_contingency_summary=dict(
        label="列联表与卡方检验（汇总频数）", columns=["第一频数列", "其他频数列"], multiple_columns=True,
        parameters=[dict(id="row_label_column", label="行标签列（可选）", type="number", default=None)],
        run_frame=partial(_contingency, summarized=True)),
    chi_square_proportions=dict(label="比率卡方检验", columns=["样本列"], parameters=[_PROBABILITIES],
                                run=_fit_proportions),
    chi_square_proportions_summary=dict(label="比率卡方检验（汇总计数）", columns=["水平列", "计数列"],
                                        parameters=[_PROBABILITIES], run=partial(_fit_proportions, summarized=True)),
)


ANALYSES["variance_ratio"] = dict(
    label="双样本离散度检验", columns=["第一样本／数值列", "第二样本／分组列"],
    optional_columns=2, run=_variance_ratio, parameters=[
        dict(id="input_mode", label="输入方式", type="select", default="两个样本列",
             choices=["两个样本列", "数值列和分组列", "汇总"]),
        dict(id="summary_scale", label="汇总离散度", type="select", default="标准差", choices=["标准差", "方差"],
             visible_when=dict(parameter="input_mode", values=["汇总"])),
        *(dict(id=key, label=label, type="number", default=None,
               visible_when=dict(parameter="input_mode", values=["汇总"]))
          for key, label in [("n_1", "样本 1 数量"), ("value_1", "样本 1 离散度"),
                             ("n_2", "样本 2 数量"), ("value_2", "样本 2 离散度")]),
        dict(id="method", label="方法", type="select", default="经典 F", choices=["经典 F", "Bonett", "Levene"]),
        dict(id="scale", label="比较尺度", type="select", default="方差比", choices=["方差比", "标准差比"]),
        dict(id="target", label="假设比值", type="number", default=1),
        dict(id="direction", label="备择方向", type="select", default="双侧", choices=["双侧", "左侧", "右侧"]),
        _ALPHA,
    ])
ANALYSES["multi_variance"] = dict(
    label="多样本标准差检验", columns=["第一组", "其他组"], multiple_columns=True,
    run=_multi_variance, plot=_plot_multi_variance, parameters=[
        dict(id="bartlett", label="附加 Bartlett 全局检验", type="boolean", default=False),
        dict(id="mc", label="附加图形多重比较（至少三组）", type="boolean", default=False),
        _ALPHA,
    ])


for groups, prefix in ((1, "单样本"), (2, "双样本")):
    proportion = []
    poisson = []
    for group in range(1, groups + 1):
        proportion.extend([
            dict(id=f"proportion_{group}_column", label=f"样本 {group} 数据列", type="number", default=None),
            dict(id=f"event_{group}", label=f"样本 {group} 事件名称", type="text", default=""),
            dict(id=f"events_{group}", label=f"样本 {group} 汇总事件数", type="number", default=None),
            dict(id=f"trials_{group}", label=f"样本 {group} 汇总试验次数", type="number", default=None),
        ])
        poisson.extend([
            dict(id=f"events_{group}", label=f"样本 {group} 事件数", type="number", default=None, required=True),
            dict(id=f"exposure_{group}", label=f"样本 {group} 暴露量", type="number", default=None, required=True),
        ])
    if groups == 1:
        proportion.append(dict(id="p0", label="假设比例", type="number", default=.5))
    ANALYSES[f"proportion_{groups}"] = dict(
        label="单比率检验" if groups == 1 else "双比率检验", columns=[],
        parameters=[*proportion, _ALPHA], run_frame=partial(_run_proportion, groups=groups))
    ANALYSES[f"poisson_rates_{groups}"] = dict(
        label=f"{prefix}泊松率检验", columns=[], run=partial(_run_poisson_rate, groups=groups), parameters=[
            *poisson,
            dict(id="unit", label="暴露量单位", type="text", default=""),
            dict(id="null", label="假设率" if groups == 1 else "假设率比（样本 1 / 样本 2）", type="number", default=1),
            dict(id="direction", label="备择方向", type="select", default="双侧", choices=["双侧", "小于", "大于"]),
            dict(id="method", label="检验方法", type="select", default="精确", choices=["精确", "正态近似"]),
            _ALPHA,
        ])


for kind, label in EQUIVALENCE_TITLES.items():
    options = [
        dict(id="lower", label="等效下限", type="number", default=None, required=True),
        dict(id="upper", label="等效上限", type="number", default=None, required=True),
        dict(id="alpha", label="显著性水平（α）", type="number", default=.05),
    ]
    if kind == "one":
        options.insert(0, dict(id="target", label="目标值", type="number", default=0, required=True))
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
