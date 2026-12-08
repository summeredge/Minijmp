"""按工作表列选择调用共享秩检验和报告。"""


def _runner(kind, grouped=False):
    def run(series, parameters, emit):
        import pandas as pd
        from pandas.api.types import is_bool_dtype, is_numeric_dtype
        from nonparametric_tests import analyze_ranks

        if len({column.name for column in series}) != len(series):
            raise ValueError('请选择不同的工作表列。')
        samples = series[:1] if grouped else series
        if any(not is_numeric_dtype(column.dtype) or is_bool_dtype(column.dtype) for column in samples):
            raise ValueError('请选择数值样本列。')
        labels = [str(i) for i in range(len(series))]
        frame = pd.concat([column.rename(label) for column, label in zip(series, labels)], axis=1)
        column_labels = {label: str(column.name) for label, column in zip(labels, series)}
        options = dict(parameters)
        if grouped:
            options['group'] = labels[1]
            if kind == 'friedman':
                options['block'] = labels[2]
            labels = labels[:1]
        return analyze_ranks(frame, kind, labels, emit=emit, column_labels=column_labels, **options)
    return run


_ALPHA = {'id': 'alpha', 'label': '显著性水平', 'type': 'number', 'default': .05}
_DIRECTION = {'id': 'direction', 'label': '备择方向', 'type': 'select',
              'choices': ['双侧', '左侧', '右侧'], 'default': '双侧'}
_POSITION = {'id': 'target', 'label': '假设位置', 'type': 'number', 'default': 0, 'required': True}
_THRESHOLD = {'id': 'target', 'label': '阈值（空白使用中位数）', 'type': 'number', 'default': None}


ANALYSES = {
    'sign': dict(label='单样本符号检验', columns=['数据列'],
                 parameters=[_POSITION, _DIRECTION, _ALPHA], run=_runner('sign')),
    'wilcoxon': dict(label='单样本 Wilcoxon 符号秩检验', columns=['数据列'],
                     parameters=[_POSITION, _DIRECTION, _ALPHA], run=_runner('wilcoxon')),
    'runs': dict(label='游程检验', columns=['数据列'],
                 parameters=[_THRESHOLD, _ALPHA], run=_runner('runs')),
    'mann_whitney': dict(label='Mann–Whitney 检验', columns=['第一样本', '第二样本'],
                         parameters=[_DIRECTION, _ALPHA], run=_runner('mann')),
    'mann_whitney_grouped': dict(label='Mann–Whitney 检验（分组列）', columns=['数据列', '分组列'],
                                 parameters=[_DIRECTION, _ALPHA], run=_runner('mann', grouped=True)),
    'kruskal_wallis': dict(label='Kruskal–Wallis 检验', columns=['数据列', '分组列'],
                          parameters=[_ALPHA], run=_runner('kruskal', grouped=True)),
    'kruskal_wallis_columns': dict(label='Kruskal–Wallis 检验（多列）', columns=['第一样本', '其他样本'],
                                  multiple_columns=True, parameters=[_ALPHA], run=_runner('kruskal')),
    'mood_median': dict(label='Mood 中位数检验', columns=['数据列', '分组列'],
                        parameters=[_ALPHA], run=_runner('mood', grouped=True)),
    'mood_median_columns': dict(label='Mood 中位数检验（多列）', columns=['第一样本', '其他样本'],
                                multiple_columns=True, parameters=[_ALPHA], run=_runner('mood')),
    'friedman': dict(label='Friedman 检验', columns=['响应列', '处理列', '区组列'],
                     parameters=[_ALPHA], run=_runner('friedman', grouped=True)),
}
