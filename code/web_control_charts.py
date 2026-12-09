"""控制图的共享工作区入口，复用原控制限、报警和报告。"""
from functools import partial


def _run(series, parameters, emit, *, chart):
    from control_chart import cu_plot, p_np_plot
    from proportion_test import integer_count
    from matplotlib.figure import Figure
    from stat_table import StatTable
    from utilities import is_number, is_void

    import pandas as pd

    def missing_label(value):
        # NaT (and other NA scalars) are not detected by the shared is_void
        # helper; an optional label must still fall back to the observation
        # number without dropping the row.
        try:
            if bool(pd.isna(value)):
                return True
        except (TypeError, ValueError):
            pass
        return is_void(value)

    variable_size = chart in ('P', 'U')
    columns = [column.tolist() for column in series]
    labels_selected = len(columns) > (2 if variable_size else 1)
    # Only the columns required by the statistic decide whether an observation
    # is usable; an optional axis label must never drop a valid observation.
    required = columns[:2 if variable_size else 1]
    positions = [i for i, row in enumerate(zip(*required))
                 if not any(is_void(value) for value in row)
                 and all(is_number(value) for value in row)]
    records = [tuple(column[i] for column in required) for i in positions]
    if not records:
        raise ValueError('没有有效的子组。')
    counts = [integer_count(row[0]) for row in records]
    if any(value is None or value < 0 for value in counts):
        raise ValueError('计数须为非负整数。')
    binomial = chart in ('P', 'NP')
    if binomial:
        sizes = ([integer_count(row[1]) for row in records] if variable_size else
                 [integer_count(parameters['size'])] * len(records))
        if any(value is None or value <= 0 for value in sizes):
            raise ValueError('检验基数须为正整数。')
        if any(count > size for count, size in zip(counts, sizes)):
            raise ValueError('不合格品数不得超过检验基数。')
    else:
        sizes = [float(row[1]) for row in records] if variable_size else [1] * len(records)
        if any(value <= 0 for value in sizes):
            raise ValueError('检查单位数须为正数。')
    if labels_selected:
        custom = columns[-1]
        labels = [custom[i] if not missing_label(custom[i]) else n
                  for n, i in enumerate(positions, 1)]
    else:
        labels = list(range(1, len(records) + 1))
    max_labels = parameters['max_labels']
    if max_labels < 1:
        raise ValueError('最多显示标签数须至少为 1。')
    figure = Figure(figsize=(10, 5), layout='constrained')
    tables = []

    def report(block):
        if isinstance(block, StatTable):
            tables.append(dict(title=block.title, headers=block.headers, rows=block.values))
        emit(block)

    measurement = series[0].name
    default_y = {'P': f'Proportion ({measurement})', 'NP': f'Count ({measurement})',
                 'C': f'Count ({measurement})', 'U': f'Count per unit for {measurement}'}
    settings = dict(n=sizes, xLabels=labels, xlabel=parameters['xlabel'] or
                    (str(series[-1].name) if labels_selected else 'Subgroup'),
                    ylabel=parameters['ylabel'] or default_y[chart],
                    refY=parameters['references'], max_label_num=int(max_labels), ax=figure.add_subplot(),
                    print_out=True, print_port=report, detect_rules=True)
    if binomial:
        events = p_np_plot(p=[count / size for count, size in zip(counts, sizes)],
                          NP=chart == 'NP', **settings)
    else:
        events = cu_plot(c=counts, C=chart == 'C', **settings)
    return figure, dict(tables=tables, events=events)


ANALYSES = {}
for chart in ('P', 'NP', 'C', 'U'):
    roles = ['不合格品数列' if chart in ('P', 'NP') else '缺陷数列']
    if chart in ('P', 'U'):
        roles.append('检验总数列' if chart == 'P' else '检查单位数列')
    fields = [
        dict(id='xlabel', label='横轴名称', type='text', default=''),
        dict(id='ylabel', label='纵轴名称', type='text', default=''),
        dict(id='references', label='纵轴参考线', type='text', default=''),
        dict(id='max_labels', label='最多显示标签数', type='number', default=25),
    ]
    if chart == 'NP':
        fields.insert(0, dict(id='size', label='固定检验总数', type='number', default=200))
    ANALYSES[f'spc_{chart.lower()}'] = dict(
        label=f'{chart} 控制图', columns=[*roles, '子组标识列'], optional_columns=1,
        parameters=fields, run=partial(_run, chart=chart),
        plot=lambda result, _: result[0], statistics=lambda result: result[1])


def _variable(series, parameters, emit, *, chart, layout='group', label_series=None):
    import numpy as np
    import pandas as pd
    from control_chart import plot_median_chart, spc_subgroups, x_plot
    from matplotlib.figure import Figure
    from stat_table import StatTable
    from utilities import is_number, is_void

    p = parameters
    individual = chart in ('I', 'MR', 'I-MR')
    wide = layout == 'wide'
    is_range = chart in ('Xbar-R', 'R', '中位数') or (chart == 'Xbar' and p['estimate'] == 'R')
    max_labels = p['max_labels']
    if max_labels < 1:
        raise ValueError('最多显示标签数须至少为 1。')
    if individual:
        data, labels = [], []
        custom = series[1].tolist() if len(series) == 2 else None
        for i, value in enumerate(series[0]):
            if is_number(value):
                data.append(float(value))
                label = custom[i] if custom is not None else None
                labels.append(len(data) if pd.isna(label) or is_void(label) else label)
    else:
        if wide:
            if len(series) < 2:
                raise ValueError('每行子组至少需要两个测量列。')
            groups = pd.concat(series, axis=1).to_numpy(dtype=float, na_value=np.nan)
            keys = range(1, len(groups) + 1)
        elif layout == 'fixed':
            size = p['size']
            if size < 2 or int(size) != size:
                raise ValueError('固定子组大小须为至少 2 的整数。')
            size = int(size)
            values = series[0].tolist()
            starts = range(0, len(values), size)
            groups = [values[i:i + size] for i in starts]
            keys = list(range(1, len(groups) + 1))
            if len(series) == 2:
                custom = series[1].tolist()
                keys = [next((label for label in custom[i:i + size]
                              if not pd.isna(label) and not is_void(label)), key)
                        for i, key in zip(starts, keys)]
        elif len(series) >= 2:
            groups, keys = spc_subgroups(*series)
        else:
            raise ValueError('请选择子组标识列或输入固定子组大小。')
        if wide and label_series is not None:
            keys = label_series.tolist()
        data, labels = [], []
        for group, key in zip(groups, keys):
            values = pd.Series(group).to_numpy(dtype=float, na_value=np.nan)
            valid = np.isfinite(values)
            if chart == '中位数' and not valid.all():
                raise ValueError('中位数控制图要求完整、有限的子组观测。')
            if valid.any():
                data.append(values[valid].tolist())
                labels.append(key)
        if any(len(group) < 2 or (is_range and len(group) > 25) for group in data):
            raise ValueError('每个子组至少需要 2 个有效观测。极差法每组最多 25 个。')
    if len(data) < 2:
        raise ValueError('至少需要两个有效观测或子组。')

    blocks = []

    def report(block):
        if isinstance(block, StatTable):
            blocks.append(dict(title=block.title, headers=block.headers, rows=block.values))
        emit(block)

    figure = Figure(figsize=(10, 7), layout='constrained')
    xlabel = p['xlabel'] or ('子组' if wide else str(series[0].name))
    if chart == '中位数':
        limits = plot_median_chart(data, figure.add_subplot(), report, labels=labels,
                                  xlabel=xlabel, ylabel=p['ylabel'], max_labels=int(max_labels),
                                  references=p['references'])
    else:
        if p['k'] <= 0 or (p['sigma'] is not None and p['sigma'] <= 0):
            raise ValueError('控制限倍数及历史标准差须为正数。')
        span = p.get('span', 2)
        if span < 2 or int(span) != span:
            raise ValueError('移动极差跨度须为至少 2 的整数。')
        one = chart in ('I', 'Xbar')
        second = chart in ('MR', 'R', 'S')
        axis = figure.add_subplot() if one or second else None
        limits = x_plot(data, xLabels=labels, mean=p['mean'], sigma=p['sigma'], k=p['k'],
                        pooled=p.get('pooled', False), all_SD_lines=p['all_lines'],
                        xlabel=xlabel, ylabel1=p['ylabel'] or None, ylabel2=p['ylabel2'] or None,
                        max_label_num=int(max_labels), refY1=p['references'], refY2=p['references2'],
                        mr_range=int(span), one_chart=one, chart_two_only=second,
                        plot_type='x_mR' if individual else 'XBAR_R' if is_range else 'XBAR_S',
                        fig=figure, ax=axis, axs=None if axis else figure.subplots(2, 1),
                        print_out=True, print_port=report, detect_rules=True)
    return figure, dict(tables=blocks, limits=limits)


def _variable_wide(frame, columns, parameters, emit, *, chart):
    label = parameters['label_column']
    if label is not None and (int(label) != label or not 0 <= label < frame.shape[1]):
        raise ValueError('请选择有效的横轴标识列。')
    return _variable([frame[column] for column in columns], parameters, emit, chart=chart, layout='wide',
                     label_series=None if label is None else frame.iloc[:, int(label)])


for chart in ('I', 'MR', 'I-MR', 'Xbar', 'R', 'S', 'Xbar-R', 'Xbar-S', '中位数'):
    individual = chart in ('I', 'MR', 'I-MR')
    fields = [
        dict(id='xlabel', label='横轴名称', type='text', default=''),
        dict(id='ylabel', label='主图纵轴名称', type='text', default=''),
        dict(id='references', label='主图参考线', type='text', default=''),
        dict(id='max_labels', label='最多显示标签数', type='number', default=25),
    ]
    if chart != '中位数':
        fields.extend([
            dict(id='mean', label='历史均值', type='number', default=None),
            dict(id='sigma', label='历史标准差', type='number', default=None),
            dict(id='k', label='控制限倍数', type='number', default=3),
            dict(id='ylabel2', label='波动图纵轴名称', type='text', default=''),
            dict(id='references2', label='波动图参考线', type='text', default=''),
            dict(id='all_lines', label='显示标准差参考线', type='boolean', default=False),
        ])
    if individual:
        fields.append(dict(id='span', label='移动极差跨度', type='number', default=2))
    elif chart != '中位数':
        fields.append(dict(id='pooled', label='合并标准差估计', type='boolean', default=False))
    if chart == 'Xbar':
        fields.append(dict(id='estimate', label='组内标准差估计', type='select', default='R', choices=['R', 'S']))
    identifier = 'median' if chart == '中位数' else chart.lower().replace('-', '_')
    roles = ['测量列', '横轴标识列'] if individual else ['测量列', '子组标识列', '横轴标识列']
    size_field = dict(id='size', label='固定子组大小', type='number', default=None, required=True)
    ANALYSES[f'spc_{identifier}'] = dict(
        label=f'{chart} 控制图', columns=roles, optional_columns=1,
        parameters=fields, run=partial(_variable, chart=chart),
        plot=lambda result, _: result[0], statistics=lambda result: result[1])
    if not individual:
        ANALYSES[f'spc_{identifier}_fixed'] = dict(
            label=f'{chart} 控制图（固定子组）', columns=['测量列', '横轴标识列'], optional_columns=1,
            parameters=[size_field, *fields], run=partial(_variable, chart=chart, layout='fixed'),
            plot=lambda result, _: result[0], statistics=lambda result: result[1])
        ANALYSES[f'spc_{identifier}_wide'] = dict(
            label=f'{chart} 控制图（每行一组）', columns=['测量列'], multiple_columns=True,
            parameters=[dict(id='label_column', label='横轴标识列', type='number', default=None), *fields],
            run_frame=partial(_variable_wide, chart=chart),
            plot=lambda result, _: result[0], statistics=lambda result: result[1])


def _phase_comparison(series, parameters, emit, *, split):
    import pandas as pd
    from improvement_chart import analyze_improvement, print_report

    frame = pd.concat([item.rename(str(item.name)) for item in series], axis=1)
    options = {split: frame.columns[1], **parameters}
    if len(series) == 3:
        options['subgroup_id'] = frame.columns[2]
    result = analyze_improvement(frame, frame.columns[0], split=split, **options)
    print_report(result, emit)
    return result


def _phase_plot(result, _):
    from improvement_chart import phase_control_plot
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11, 7), layout='constrained')
    phase_control_plot(result, figure)
    return figure


for split, role in [('stage', '阶段标识列'), ('time', '时间列')]:
    fields = [
        dict(id='chart', label='控制图', type='select', default='I-MR', choices=['I-MR', 'Xbar-R', 'Xbar-S']),
        dict(id='limit_mode', label='控制限模式', type='select', default='independent',
             choices=['independent', 'baseline']),
        dict(id='alpha', label='显著性水平', type='number', default=.05),
        dict(id='subgroup_size', label='固定子组大小', type='number', default=None),
    ]
    if split == 'time':
        fields.insert(0, dict(id='cutoff', label='分界时间', type='text', default=None, required=True))
    ANALYSES[f'spc_compare_{split}'] = dict(
        label=f'改善前后控制图（{role}）', columns=['观测列', role, '子组标识列'], optional_columns=1,
        parameters=fields, run=partial(_phase_comparison, split=split), plot=_phase_plot,
        statistics=lambda result: dict(tables=result.tables, notes=result.notes, charts=result.plot))
