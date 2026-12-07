"""高级及稀有事件 SPC 的工作区入口。"""
from functools import partial


def _report(result, emit):
    from advanced_spc_report import report_table

    for note in result.notes:
        emit(note)
    for key, frame in result.tables.items():
        emit(report_table(key, frame))
    return result


def _advanced(series, options, emit, *, kind):
    import pandas as pd
    from advanced_spc import analyze_spc

    options = dict(options)
    rule_text = options.pop('rules', '')
    if kind == 'Nelson':
        try:
            options['rules'] = tuple(int(number) for number in rule_text.split(',') if number.strip())
        except ValueError as exc:
            raise ValueError('Nelson 规则编号使用英文逗号分隔。') from exc
    columns = [item.name for item in series]
    frame = pd.concat(series, axis=1)
    if len(columns) == 2 and kind in ('EWMA', 'CUSUM'):
        options['subgroup_size'] = columns.pop()
    return _report(analyze_spc(frame, columns, kind=kind, **options), emit)


def _rare(series, options, emit, *, kind):
    from advanced_spc import rare_event_chart

    values = series[0]
    return _report(rare_event_chart(values.to_frame(), values.name, kind=kind, **options), emit)


def _statistics(result):
    return dict(kind=result.kind, notes=result.notes, tables=result.tables)


def _plot(result, _, *, on_pick=None):
    from advanced_spc_plots import spc_plot
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10, 6), layout='constrained')
    spc_plot(result, figure, on_pick=on_pick)
    return figure


def field(id, label, type, default, **extra):
    return dict(id=id, label=label, type=type, default=default, **extra)


def _spec(label, columns, run, fields, **extra):
    return dict(label=label, columns=columns, run=run, parameters=fields,
                statistics=_statistics, plot=_plot, pickable=True, **extra)


ANALYSES = {}
for kind in ('EWMA', 'CUSUM', 'Nelson', 'T2'):
    fields = [field('baseline', '历史基线工作表名称', 'text', None),
              field('missing', '缺失值', 'select', 'error', choices=['error', 'drop'])]
    if kind == 'T2':
        fields.append(field('confidence', '控制限置信度', 'number', .95))
    else:
        fields.extend([field('mean', '历史均值', 'number', None),
                       field('sigma', '历史标准差', 'number', None)])
    if kind == 'EWMA':
        fields.extend([field('ewma_lambda', 'EWMA λ', 'number', .2),
                       field('ewma_width', 'EWMA 限宽 L', 'number', 3.)])
    elif kind == 'CUSUM':
        fields.extend([field('cusum_k', 'CUSUM 参考值 k', 'number', .5),
                       field('cusum_h', 'CUSUM 阈值 h', 'number', 5.)])
    elif kind == 'Nelson':
        fields.append(field('rules', 'Nelson 规则编号', 'text', '1,2,3,4,5,6,7,8'))
    variable_size = kind in ('EWMA', 'CUSUM')
    ANALYSES[f'spc_{kind.lower()}'] = _spec(
        ('Hotelling T²' if kind == 'T2' else kind) + ' 控制图',
        ['测量列', '子组大小列'] if variable_size else ['测量列'],
        partial(_advanced, kind=kind), fields, optional_columns=int(variable_size), multiple_columns=kind == 'T2')

for kind in ('G', 'T'):
    choices = ['between', 'dates']
    fields = [field('width', '控制限宽度', 'number', 3.)]
    if kind == 'G':
        choices.insert(1, 'until')
        fields.append(field('probability', '历史事件概率', 'number', None))
    else:
        fields.extend([field('distribution', '持续时间分布', 'select', 'exponential',
                             choices=['exponential', 'weibull']),
                       field('scale', '历史尺度', 'number', None),
                       field('shape', '历史形状', 'number', None)])
    fields.insert(0, field('input_kind', '输入口径', 'select', 'between', choices=choices))
    ANALYSES[f'spc_rare_{kind.lower()}'] = _spec(
        f'{kind} 控制图（稀有事件）', ['事件间隔或日期列'], partial(_rare, kind=kind), fields)
