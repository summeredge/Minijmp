"""基础功效计算的通用报告和功效曲线。"""
from stat_table import StatTable


BASIC_POWER_METHODS = {
    '单样本 t': 't1', '双样本 t': 't2', '单样本 Z': 'z1', '双样本 Z': 'z2',
    '单样本比例': 'p1', '双样本比例': 'p2', '单因子方差分析': 'anova',
}
POWER_DIRECTIONS = {'双侧': 'two-sided', '大于': 'greater', '小于': 'less'}


def emit_basic_power(result, label, direction, options, emit):
    method = BASIC_POWER_METHODS[label]
    n, effect, power = (result[key] for key in ('n', 'effect', 'power'))
    rows = [[label, direction, options['alpha'], n, effect, power]]
    emit(StatTable(title='基础功效与样本量',
                   headers=['检验', '方向', 'α', '每组样本量', '效应', '功效'], values=rows))
    emit(f'在指定效应和模型假设下，每组 {n} 个观测的检验功效为 {power:.2%}，'
         f'第二类错误概率 β 为 {1-power:.2%}。')
    if method.startswith('p'):
        emit(f'比例正态近似，比例为 {options["p1"]:.6g} 和 {options["p0"]:.6g}。')
    else:
        emit(f'采用共同标准差 {options["sigma"]:.6g}；方差分析为等组样本量。'
                       if method == 'anova' else f'标准差为 {options["sigma"]:.6g}。')


def plot_basic_power(figure, result, label, options):
    from basic_power import basic_power
    from chart_style import style_axes

    method = BASIC_POWER_METHODS[label]
    n, effect, power = (result[key] for key in ('n', 'effect', 'power'))
    minimum = 2 if method in ('t1', 't2', 'anova') else 1
    sizes = sorted({minimum, n, *(max(minimum, round(n * step / 20)) for step in range(1, 31))})
    if not method.startswith('p'):
        options = {**options, 'effect': effect}
    powers = [basic_power(method, n=size, **options)['power'] for size in sizes]
    ax = figure.add_subplot(111)
    ax.plot(sizes, powers)
    ax.plot(n, power, 'o')
    ax.set(xlabel='每组样本量', ylabel='功效', ylim=(0, 1), title=label + ' 功效曲线')
    style_axes(ax)
