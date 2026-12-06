"""DOE 二元响应报告和概率图。"""


def show_binary_tables(result, show_table):
    show_table("模型", ["统计量", "值"], [
        ["方法", "二项 Logistic（logit）"],
        ["设计行数", result["n_runs"]], ["总试验数", result["n_trials"]],
        ["模型自由度", result["model_df"]], ["残差自由度", result["residual_df"]],
        ["模型 LR χ²", result["model_lr"]], ["模型 p", result["model_p"]],
        ["Deviance", result["deviance"]], ["Deviance p", result["deviance_p"]],
        ["Pearson χ²", result["pearson_chi_square"]],
        ["Pearson p", result["pearson_p"]],
    ])
    show_table("系数", ["项", "估计", "标准误", "Wald z", "p"], [
        [row["term"], row["coefficient"], row["se"], row["z"], row["p"]]
        for row in result["coefficients"]
    ])
    show_table("项检验", ["项", "df", "LR χ²", "p", "状态"], [
        [row["term"], row["df"], row["lr"], row["p"], row["status"]]
        for row in result["terms"]
    ])
    show_table("运行概率", ["运行ID", "事件数", "试验数", "观测概率",
                                 "拟合概率", "Pearson 残差"], [
        [row["run_id"], row["events"], row["trials"],
         row["observed_probability"], row["predicted_probability"],
         row["pearson_residual"]]
        for row in result["rows"]
    ])


def plot_binary_probability(result, factor_x, factor_y):
    import numpy as np
    from matplotlib.figure import Figure

    from chart_style import style_axes
    from doe_binary_analysis import response_surface_probability_grid

    x_values, y_values, probability = response_surface_probability_grid(result, factor_x, factor_y)
    figure = Figure(figsize=(6, 4), dpi=100)
    axis = figure.add_subplot(111)
    filled = axis.contourf(x_values, y_values, probability,
                           levels=np.linspace(0, 1, 11), cmap="cividis",
                           vmin=0, vmax=1)
    colorbar = figure.colorbar(filled, ax=axis, label="事件概率")
    axis.set_xlabel(f"{factor_x} 编码值")
    axis.set_ylabel(f"{factor_y} 编码值")
    axis.set_title("二元响应概率")
    style_axes(axis)
    style_axes(colorbar.ax)
    figure.tight_layout()
    return figure


def probability_table(result, factors):
    from stat_table import StatTable

    direction = {'two_sided': '双侧', 'lower': '单侧下限', 'upper': '单侧上限'}[result['side']]
    values = [[f'{factor.factor_id} {factor.name}', result['settings'][factor.factor_id]] for factor in factors]
    measurements = [
        ['Logit 预测值 η̂', result['eta_hat']], ['SE on Logit scale', result['se_eta']],
        ['预测事件概率', result['p_hat']], ['概率标准误', result['se_p']],
        ['置信度 / 方向', f"{result['confidence']:.0%} / {direction}"],
        ['Wald 概率下限', result['ci_low']], ['Wald 概率上限', result['ci_high']],
        ['区间状态', result['interval_status']], ['方法', result['method']],
        ['模型快照', result['model_snapshot']], ['说明', result['assumption']],
    ]
    display = [[name, str(value)] for name, value in values]
    display += [[name, '—' if value is None else f'{value:.10g}' if isinstance(value, float) else str(value)]
                for name, value in measurements]
    return StatTable(title='事件概率估计', headers=['项目', '值'], values=[*values, *measurements], display=display)


def binary_optimization_rows(result, factors):
    fmt = lambda value: "—" if value is None else f"{value:.10g}"
    rows = [[f"{factor.factor_id} {factor.name}", result["settings"][factor.factor_id]]
            for factor in factors]
    rows.extend([
        ["预测事件概率", fmt(result["probability"])],
        ["Desirability", fmt(result["desirability"])],
        ["目标状态", result["target_status"]],
        ["目标差值（概率 − T）", fmt(result["target_difference"])],
        ["搜索状态", result["status"]],
        ["所有连续起点收敛", "是" if result["solver_converged"] else "否"],
        ["候选可用", "是" if result["candidate_found"] else "否"],
        ["函数评价 / 迭代", f"{result['evaluations']} / {result['solver_iterations']}"],
        ["类别组合数", result["category_combinations_evaluated"]],
        ["全局最优证明", "是" if result["global_optimum_proven"] else "否"],
        ["方法", result["method"]],
        ["终止原因", result["termination_reason"]],
        ["模型快照", result["model_snapshot"]],
        ["说明", result["note"]],
    ])
    return rows
