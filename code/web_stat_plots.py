"""工作区统计图与茎叶报告。"""
from functools import partial


def _run(frame, columns, options, emit, *, kind):
    import numpy as np
    import pandas as pd
    import seaborn as sns
    from scipy import stats
    from chart_style import style_axes
    from matplotlib.figure import Figure
    from stat_plot_data import mean_interval, prepare_stat_plot, stem_leaf
    from sb_misc import interval_plot

    group = options.get('group')
    if group and (group not in frame.columns or group in columns):
        raise ValueError('分类列必须是数值列之外的有效列。')
    cols, data, labels = prepare_stat_plot(frame, columns, kind, group)
    if kind == 'stem':
        report = stem_leaf(data[0][1], options['exponent'].strip())
        emit(report)
        return None, {'report': report}

    paired = kind in ('bubble', 'marginal')
    arrays = [data[col].to_numpy() for col in cols] if paired else [values for _, values in data]
    with np.errstate(over='ignore', invalid='ignore'):
        for values in arrays:
            low, high = np.min(values), np.max(values)
            span = high - low
            pad = span * .05 if span else abs(high) * .05 + .05
            if not np.isfinite([span, low - pad, high + pad]).all():
                raise ValueError('数据范围过大，无法生成有限坐标。')
    figure = Figure(figsize=(10, 6), layout='constrained')
    summary = {'valid_count': len(data) if paired else sum(len(values) for values in arrays)}
    if not paired:
        summary['groups'] = {label: len(values) for label, values in data}
    if kind == 'marginal':
        bins = options['bins']
        if not 1 <= bins <= 200 or int(bins) != bins:
            raise ValueError('分箱数必须是 1 至 200 的整数。')
        edges = [np.histogram_bin_edges(values, bins=int(bins)) for values in arrays]
        if not all(np.isfinite(edge).all() and np.all(np.diff(edge) > 0) for edge in edges):
            raise ValueError('数据范围无法分箱，请调整数据尺度或分箱数。')
        layout = figure.add_gridspec(2, 2, width_ratios=(4, 1), height_ratios=(1, 4))
        ax = figure.add_subplot(layout[1, 0])
        top = figure.add_subplot(layout[0, 0], sharex=ax)
        right = figure.add_subplot(layout[1, 1], sharey=ax)
        ax.scatter(*arrays)
        top.hist(arrays[0], bins=edges[0])
        right.hist(arrays[1], bins=edges[1], orientation='horizontal')
        top.tick_params(labelbottom=False)
        right.tick_params(labelleft=False)
        top.set_ylabel('频数')
        right.set_xlabel('频数')
        ax.set(xlabel=str(cols[0]), ylabel=str(cols[1]))
    else:
        ax = figure.add_subplot()
    if kind == 'bubble':
        maximum = data.iloc[:, 2].max()
        masks = [(str(key), labels.eq(key).to_numpy()) for key in pd.unique(labels)] if labels is not None else [
            ('', np.ones(len(data), dtype=bool))]
        for label, mask in masks:
            subset = data.iloc[mask]
            ax.scatter(subset.iloc[:, 0], subset.iloc[:, 1], s=subset.iloc[:, 2] / maximum * 500,
                       alpha=.6, label=label or str(cols[2]))
        ax.text(.01, .99, f'面积 ∝ {cols[2]}；最大值 {maximum:g} = 500 pt²；零值不可见',
                transform=ax.transAxes, va='top', fontsize=9)
        ax.set(xlabel=str(cols[0]), ylabel=str(cols[1]))
    elif kind == 'ecdf':
        for label, values in data:
            sns.ecdfplot(x=values, ax=ax, label=label)
        ax.set(xlabel='观测值', ylabel='累计概率', ylim=(0, 1))
    elif kind == 'individual':
        for i, (label, values) in enumerate(data):
            sns.stripplot(x=[label] * len(values), y=values, order=[key for key, _ in data],
                          jitter=.15, ax=ax, color=f'C{i % 10}')
        ax.set(xlabel='数值列 / 分类', ylabel='观测值')
    elif kind == 'interval':
        confidence = options['confidence']
        if not 0 < confidence < 1:
            raise ValueError('置信水平须严格介于 0 与 1。')
        if any(len(values) < 2 for values in arrays):
            raise ValueError('均值置信区间要求每组至少两个有效观测。')
        intervals = {label: mean_interval(values, confidence) for label, values in data}
        if not all(np.isfinite(bounds).all() for bounds in intervals.values()):
            raise ValueError('数据范围过大，无法计算有限的均值置信区间。')
        long = pd.concat([pd.DataFrame({'组': label, '值': values}) for label, values in data], ignore_index=True)
        interval_plot(data=long, x='组', y='值', ax=ax,
                      errorbar=partial(mean_interval, confidence=confidence), linestyle='none')
        ax.set(xlabel='数值列 / 分类', ylabel=f'均值及 {confidence:.1%} t 置信区间')
        summary['intervals'] = intervals
    elif kind == 'probability':
        if len(arrays[0]) < 2:
            raise ValueError('样本概率图至少需要两个有效观测。')
        (quantiles, ordered), (slope, intercept, _) = stats.probplot(arrays[0], dist='norm')
        fitted = slope * quantiles + intercept
        if not np.isfinite(fitted).all():
            raise ValueError('数据范围过大，无法计算有限的概率图参考线。')
        ax.plot(quantiles, ordered, 'o')
        ax.plot(quantiles, fitted, '-')
        ax.set(xlabel='标准正态理论分位数', ylabel=str(cols[0]))
        summary.update(theoretical=quantiles, ordered=ordered)
    ax.set_title(options['title'])
    if options['xlabel']:
        ax.set_xlabel(options['xlabel'])
    if options['ylabel']:
        ax.set_ylabel(options['ylabel'])
    if options['reference'] is not None:
        ax.axhline(options['reference'], color='gray', linestyle='--')
    if options.get('legend'):
        ax.legend()
    for axis in figure.axes:
        style_axes(axis)
    ax.grid(options['grid'])
    emit(f'有效观测数：{summary["valid_count"]}')
    return figure, summary


ANALYSES = {}
for kind, title, columns in [
    ('ecdf', '经验累积分布函数图', ['数值列']),
    ('individual', '单值图', ['数值列']),
    ('interval', '区间图', ['数值列']),
    ('bubble', '气泡图', ['X 数据列', 'Y 数据列', '面积数据列']),
    ('marginal', '边际图', ['X 数据列', 'Y 数据列']),
    ('probability', '样本概率图', ['数值列']),
    ('stem', '茎叶图', ['数值列']),
]:
    fields = [
        dict(id='title', label='标题', type='text', default=title, required=False),
        dict(id='xlabel', label='横轴名称', type='text', default=''),
        dict(id='ylabel', label='纵轴名称', type='text', default=''),
        dict(id='reference', label='水平参考值', type='number', default=None),
        dict(id='grid', label='网格线', type='boolean', default=True),
    ]
    if kind in ('bubble', 'ecdf', 'individual', 'interval'):
        fields.append(dict(id='group', label='分类列名称', type='text', default=None))
    if kind in ('bubble', 'ecdf'):
        fields.append(dict(id='legend', label='图例', type='boolean', default=True))
    if kind == 'interval':
        fields.append(dict(id='confidence', label='置信水平', type='number', default=.95))
    elif kind == 'marginal':
        fields.append(dict(id='bins', label='分箱数', type='number', default=10))
    elif kind == 'stem':
        fields = [dict(id='exponent', label='叶单位指数', type='text', default='自动')]
    ANALYSES[f'plot_{kind}'] = dict(
        label=title, columns=columns, multiple_columns=kind in ('ecdf', 'individual', 'interval'),
        parameters=fields, run_frame=partial(_run, kind=kind),
        statistics=lambda result: result[1], plot=lambda result, _: result[0])
