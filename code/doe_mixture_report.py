"""混料分析及预测的共用报告。"""

import numpy as np


def show_mixture_fit(result, show_table):
    inf = result['inference']
    rows = []
    for index, name in enumerate(result['names']):
        p_value = (None if inf is None or inf['p'][index] is None
                   or not np.isfinite(inf['p'][index]) else float(inf['p'][index]))
        rows.append([name, result['coefficients'][index],
                     inf['se'][index] if inf else None,
                     inf['t'][index] if inf else None, p_value,
                     inf['ci_low'][index] if inf else None,
                     inf['ci_high'][index] if inf else None])
    show_table('系数（组分主项 p 不报告）',
                    ['项', '系数', 'SE', 't', 'p', 'CI低', 'CI高'], rows)
    show_table('模型', ['n', '项数', '秩', '条件数', '模型自由度', '残差自由度', 'SSE', 'SST', 'SSR',
                            '纯误差自由度', '纯误差平方和', '失拟自由度',
                            '失拟平方和', 'R²', '调整R²', 'F', '模型p'], [[
        result['n'], result['p'], result['rank'], result['condition_number'],
        result['model_df'], result['df'],
        result['sse'],
        result['sst'], result['ssr'], result['pure_error_df'],
        result['pure_error_sse'], result['lack_of_fit_df'],
        result['lack_of_fit_sse'], result['r2'], result['adjusted_r2'],
        inf['f'] if inf else None, inf['model_p'] if inf else None]])
    show_table('删除项条件平方和', ['来源', '平方和', '自由度', '均方', 'F', 'p'], [
        [row['source'], row['ss'], row['df'], row['ms'], row['f'], row['p']]
        for row in result['anova']])
    lof = result['lack_of_fit']
    show_table('纯误差与失拟', ['来源', '平方和', '自由度', 'F', 'p'], [
        ['纯误差', result['pure_error_sse'], result['pure_error_df'], None, None],
        ['失拟', result['lack_of_fit_sse'], result['lack_of_fit_df'],
         lof['f'] if lof else None, lof['p'] if lof else None]])
    show_table('拟合与残差', ['运行ID', '响应', '拟合值', '残差'], [
        [item['run_id'], item['row'][f'响应_{result["response"]}'],
         result['fitted'][index], result['residuals'][index]]
        for index, item in enumerate(result['rows'])])
    if result['rank'] < result['p']:
        show_table('可估计性', ['项', '状态'], [
            [name, '可估计' if result['estimable'][index] else '不可单独估计']
            for index, name in enumerate(result['names'])])


def show_mixture_prediction(result, show_table):
    show_table('预测', ['响应', '预测值', '模型快照', '状态'], [[
        result['response'], result['prediction'], result['snapshot_id'],
        result['status']]])
    interval = result['intervals']
    fmt = lambda value: '—' if value is None else f'{value:.10g}'
    bounds = lambda low, high: (f'[{fmt(low)}, {fmt(high)}]'
                                if interval['status'] == '可用' else '—')
    show_table('预测区间', ['区间', '结果'], [
        [f"{interval['confidence']:.0%} 均值 CI",
         bounds(interval['ci_low'], interval['ci_high'])],
        [f"{interval['confidence']:.0%} 单次观测 PI",
         bounds(interval['pi_low'], interval['pi_high'])],
        ['状态', interval['reason'] or
         f"可用；df={interval['df']}；置信度={interval['confidence']:.0%}；"
         + interval['assumption']],
    ])
    show_table('实际条件', ['项', '值'], [
        [key, value] for key, value in result['settings'].items()])
    if result['actual_amounts'] is not None:
        show_table('实际组分用量', ['组分', '用量'], [
            [key, value] for key, value in result['actual_amounts'].items()])
    show_table('模型范围', ['组分', '下界', '上界'], [
        [key, bounds[0], bounds[1]] for key, bounds in result['model_range'].items()])


def show_mixture_optimization(result, show_table):
    show_table('优化结果', ['状态', '可行', '目标函数', '约束残差', '起点数',
                                 '综合期望', '停止原因'], [[
        result['status'], result['feasible'], result['objective'],
        result['constraint_residual'],
        result['starts'], result['aggregate_desirability'], result['message']]])
    show_table('最优组分', ['组分', '比例'], [
        [key, value] for key, value in result['components'].items()])
    if result['actual_amounts'] is not None:
        show_table('实际组分用量', ['组分', '用量'], [
            [key, value] for key, value in result['actual_amounts'].items()])
    if result['settings'] is not None:
        show_table('固定条件', ['变量', '设定'], [
            [key, value] for key, value in result['settings'].items()
            if key not in result['components']])
    def format_interval(interval, low, high):
        if interval['status'] != '可用':
            return '—'
        return f'[{interval[low]:.10g}, {interval[high]:.10g}]'
    show_table('响应预测', [
        '响应', '目标', '目标值', '预测值', '期望值', '均值 CI', '单次观测 PI',
        '残差 df', '置信度', '区间状态'], [
        [item['response'], item['goal'], item.get('target'), item.get('prediction'),
         item.get('desirability'),
         format_interval(item['intervals'], 'ci_low', 'ci_high'),
         format_interval(item['intervals'], 'pi_low', 'pi_high'),
         item['intervals']['df'], f"{item['intervals']['confidence']:.0%}",
         item['intervals']['reason'] or '可用']
        for item in result['objectives']])
