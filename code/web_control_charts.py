"""属性控制图的共享工作区入口，复用原控制限、报警和报告。"""
from functools import partial


def _run(series, parameters, emit, *, chart):
    from control_chart import cu_plot, p_np_plot
    from matplotlib.figure import Figure
    from stat_table import StatTable
    from utilities import filter_voids, is_number

    variable_size = chart in ('P', 'U')
    columns = [column.tolist() for column in series]
    labels_selected = len(columns) > (2 if variable_size else 1)
    records = [row for row in zip(*filter_voids(columns))
               if all(is_number(value) for value in row[:2 if variable_size else 1])]
    if not records:
        raise ValueError('没有有效的子组。')
    counts = [float(row[0]) for row in records]
    sizes = ([float(row[1]) for row in records] if variable_size else
             [parameters.get('size', 1)] * len(records))
    if any(value <= 0 for value in sizes) or any(value < 0 for value in counts):
        raise ValueError('检验基数须为正数，计数须为非负数。')
    binomial = chart in ('P', 'NP')
    if binomial and any(count > size for count, size in zip(counts, sizes)):
        raise ValueError('不合格品数不得超过检验基数。')
    labels = [row[-1] for row in records] if labels_selected else list(range(1, len(records) + 1))
    max_labels = parameters['max_labels']
    if max_labels < 1 or int(max_labels) != max_labels:
        raise ValueError('最多显示标签数须为正整数。')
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
