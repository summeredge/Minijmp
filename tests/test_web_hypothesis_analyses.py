import numpy as np
import pandas as pd
import pytest

from one_way_ANOVA import one_way_anova
from stat_table import StatTable
from t_test import paired_t_test, t_test_2samples
from utilities import norm_test, number_2lists, number_list
from web_hypothesis_analyses import ANALYSES


def _run(method, series, parameters=None):
    emitted = []
    result = ANALYSES[method]["run"](series, parameters or {}, emitted.append)
    if serialize := ANALYSES[method].get("statistics"):
        result = serialize(result)
    return result, emitted


def test_analysis_metadata_exposes_expected_columns_and_defaults():
    assert {"paired_t", "two_sample_t", "normality", "one_way_anova"} <= ANALYSES.keys()
    assert all(callable(analysis.get("run") or analysis.get("run_frame")) for analysis in ANALYSES.values())
    assert ANALYSES["paired_t"]["columns"] == ["样本 1", "样本 2"]
    assert ANALYSES["normality"]["columns"] == ["数据"]
    assert {item["id"]: item["default"] for item in ANALYSES["two_sample_t"]["parameters"]} == {
        "d0": 0,
        "alpha": 0.05,
        "pooled": False,
        **{f"{key}{group}": None for group in (1, 2) for key in ("n", "u", "s")},
    }
    anova = {item["id"]: item["default"] for item in ANALYSES["one_way_anova"]["parameters"]}
    assert (anova["alpha"], anova["comp_mean"], anova["show_plot"]) == (.05, False, True)


def test_paired_t_uses_pairwise_finite_observations_and_existing_report():
    first = pd.Series([1, "bad", 4, np.inf, 8], name="前测")
    second = pd.Series([0, 2, 2, 3, np.nan], name="后测")
    x, y = number_2lists(first, second)
    expected = paired_t_test(x, y, u0=1, alpha=0.1)

    result, emitted = _run("paired_t", [first, second], {"u0": 1, "alpha": 0.1})

    assert result == pytest.approx(expected)
    assert any(isinstance(item, StatTable) and item.title == "样本统计" for item in emitted)
    assert any("Valid number pairs: 2." in item for item in emitted if isinstance(item, str))
    assert any("配对差值总体均值的置信区间" in item for item in emitted if isinstance(item, str))


@pytest.mark.parametrize("pooled", [False, True])
def test_two_sample_t_filters_each_sample_independently(pooled):
    first = pd.Series([1, 2, np.inf, 4, "bad"], name="A")
    second = pd.Series([5, np.nan, 6, 7, 8, 9], name="B")
    x, y = number_list(first), number_list(second)
    expected = t_test_2samples(x, y, d0=1, alpha=0.1, pooled=pooled)

    result, emitted = _run(
        "two_sample_t", [first, second], {"d0": 1, "alpha": 0.1, "pooled": pooled}
    )

    assert result == pytest.approx(expected)
    assert any(isinstance(item, StatTable) and item.title == "样本统计" for item in emitted)
    assert sum("valid numbers:" in item for item in emitted if isinstance(item, str)) == 2


def test_two_sample_t_rejects_alpha_outside_open_unit_interval():
    with pytest.raises(ValueError, match="显著性水平须介于 0 和 1 之间"):
        _run(
            "two_sample_t",
            [pd.Series([1, 2, 3]), pd.Series([4, 5, 6])],
            {"alpha": 1},
        )


def test_normality_emits_default_shapiro_and_anderson_darling_report():
    values = pd.Series([1, 2, np.nan, 3, 4, np.inf, 5, 8, 9], name="测量")
    expected = norm_test(number_list(values))

    result, emitted = _run("normality", [values], {"alpha": 0.1})

    assert result == pytest.approx(expected)
    assert any(isinstance(item, StatTable) and item.title == "正态性检验" for item in emitted)
    assert any("Shapiro–Wilk（α=0.1）" in item for item in emitted if isinstance(item, str))
    assert any("Anderson–Darling（α=0.1）" in item for item in emitted if isinstance(item, str))
    assert any("可结合 QQ 图评估偏离程度" in item for item in emitted if isinstance(item, str))


def test_normality_rejects_invalid_alpha():
    with pytest.raises(ValueError, match="显著性水平须介于 0 和 1 之间"):
        _run("normality", [pd.Series([1, 2, 3, 4])], {"alpha": 1})


@pytest.mark.parametrize("method", ["Ryan–Joiner", "KS"])
def test_normality_can_use_each_legacy_method_and_plot_qq(method):
    from utilities import normality_option

    values = pd.Series([1, 1.5, 2, 3, 4, 5, 7], name="测量")
    statistic, pvalue, _ = normality_option(number_list(values), method)
    emitted = []
    output = ANALYSES["normality"]["run"](
        [values], {"method": method, "alpha": .1, "qq": True}, emitted.append)

    assert output["result"] == pytest.approx({"statistic": statistic, "p": pvalue})
    assert any(method in item for item in emitted if isinstance(item, str))
    figure = ANALYSES["normality"]["plot"](output, {"qq": True})
    assert figure is not None and figure.axes
    assert ANALYSES["normality"]["plot"](output, {"qq": False}) is None


def test_one_way_anova_uses_grouped_valid_values_and_optional_pair_report():
    response = pd.Series([1, 2, "bad", 3, 4, 5, 9, 10, 11], name="响应")
    group = pd.Series(["A", "A", "A", "A", "B", "B", "C", "C", "C"], name="组")
    frame = pd.DataFrame({"响应值": response.tolist(), "分组": group.tolist()})
    labels = frame["分组"].unique()
    data = [number_list(frame.loc[frame["分组"] == label, "响应值"]) for label in labels]
    expected = one_way_anova(data, labels, alpha=0.1)

    result, emitted = _run(
        "one_way_anova", [response, group], {"alpha": 0.1, "comp_mean": True}
    )

    assert result == pytest.approx(expected)
    assert any(isinstance(item, StatTable) and item.title == "方差分析表" for item in emitted)
    assert any(isinstance(item, StatTable) and item.title == "均值逐对比较" for item in emitted)


def test_one_way_anova_excludes_missing_group_before_fitting():
    response = pd.Series([1, 2, 3, 4])
    group = pd.Series(["A", "A", "B", np.nan])

    result, emitted = _run("one_way_anova", [response, group])
    assert result["F"] == pytest.approx(3)
    assert any("排除观测数：1" in item for item in emitted if type(item) is str)


def test_one_way_anova_default_does_not_emit_optional_pairwise_tables(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("默认不应调用逐对比较")

    monkeypatch.setattr("one_way_ANOVA.JMP_ANOVA_t_test", unexpected)
    result, emitted = _run(
        "one_way_anova",
        [pd.Series([1, 2, 3, 4, 5, 6]), pd.Series(["A", "A", "B", "B", "C", "C"])],
    )

    assert "F" in result
    assert not any(isinstance(item, StatTable) and item.title == "均值逐对比较" for item in emitted)
