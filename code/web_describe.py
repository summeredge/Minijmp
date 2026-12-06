"""原描述统计与多列汇总的工作区入口。"""
from describe import (DEFAULT_PERCENTILES, STAT_LABELS, describe_column, parse_percentiles,
                      print_descriptive, print_percentiles)


def _single(series, parameters, emit):
    column, = series
    percentiles = parse_percentiles(parameters['percentiles'])
    result, missing = describe_column(column, percentiles=percentiles)
    print_descriptive({column.name: result}, print_port=emit, missing={column.name: missing})
    print_percentiles(percentiles, result['quantiles'], print_port=emit)
    return result


def _multiple(series, parameters, emit):
    results, missing = {}, {}
    for column in series:
        if column.name in results:
            raise ValueError('请选择名称不同的工作表列。')
        results[column.name], missing[column.name] = describe_column(column)
    selected = [name for name, enabled in parameters.items() if enabled]
    print_descriptive(results, print_port=emit, missing=missing, selected=selected)
    return {'columns': results, 'missing': missing}


ANALYSES = {
    'describe': dict(label='描述性统计', columns=['数据列'], run=_single, parameters=[
        dict(id='percentiles', label='百分位数（逗号分隔）', type='text',
             default=', '.join(map(str, DEFAULT_PERCENTILES))),
    ]),
    'describe_multiple': dict(label='多变量描述性统计', columns=['数据列'], multiple_columns=True,
                              run=_multiple, parameters=[
        dict(id=name, label=label, type='boolean', default=True) for name, label in STAT_LABELS.items()
    ]),
}
