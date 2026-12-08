"""工作区聚类方法及图形。"""


def _integer(value, label):
    if value is not None and int(value) != value:
        raise ValueError(f'{label}必须是整数。')
    return None if value is None else int(value)


def hierarchical(frame, columns, options, emit, mode):
    from cluster_report import report_hierarchical
    from multivariate_cluster import hierarchical_cluster

    observations = mode == 'observations'
    title = '观测聚类' if observations else '变量聚类'
    value = options['threshold']
    cut = (dict(clusters=_integer(value, '聚类数')) if options['cut'] == 'clusters'
           else dict(height=value))
    result = hierarchical_cluster(frame, columns, mode=mode, metric=options['metric'],
                                  method=options['method'], scale=options.get('scale', False), **cut)
    summary = {'连接方法': options['method'], '距离': options['metric'],
               '聚类数' if 'clusters' in cut else '切割高度': value}
    if observations:
        summary['标准化'] = 'Z-score' if options['scale'] else '原始量纲'
    positions = options.get('row_positions')
    rows = positions[result.valid] + 1 if observations and positions is not None else None
    report_hierarchical(result, columns, summary, mode, title, emit, rows=rows)
    return dict(result=result, columns=columns, cut=cut, mode=mode, title=title, rows=rows)


def observations(frame, columns, options, emit):
    return hierarchical(frame, columns, options, emit, 'observations')


def variables(frame, columns, options, emit):
    return hierarchical(frame, columns, options, emit, 'variables')


def kmeans(frame, columns, options, emit):
    from cluster_report import fit_kmeans, report_kmeans

    k = _integer(options['clusters'], '聚类数')
    x, y = (_integer(options[key], '散点图坐标') - 1 for key in ('x', 'y'))
    if min(x, y) < 0 or max(x, y) >= len(columns) or x == y:
        raise ValueError('请选择两个不同的散点图坐标变量。')
    args = {key: _integer(options[key], key) for key in ('starts', 'max_iter', 'seed')}
    args.update(scale=options['scale'], tolerance=options['tolerance'])
    result, raw, elbow = fit_kmeans(frame, columns, k, args,
                                   _integer(options['elbow'], 'K 评价上限'), options['silhouette'])
    summary = {'聚类数': k, '初始化次数': args['starts'], '迭代上限': args['max_iter'],
               '容差': args['tolerance'], '随机种子': args['seed'],
               '计算空间': 'Z-score' if args['scale'] else '原始量纲'}
    positions = options.get('row_positions')
    rows = positions[result.valid] + 1 if positions is not None else None
    report_kmeans(result, columns, summary, options['silhouette'], emit, rows=rows)
    return dict(result=result, raw=raw, cols=columns, x=x, y=y, elbow=elbow, parameters=summary)


def hierarchical_plot(result, _):
    from cluster_report import render_hierarchical
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 5))
    render_hierarchical(figure, **result)
    return figure


def kmeans_plot(result, _):
    from cluster_report import render_kmeans
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10, 7))
    render_kmeans(figure, **result)
    return figure


def statistics(result):
    return {**vars(result['result']), **({'elbow': result['elbow']} if 'elbow' in result else {})}


def number(id, label, default):
    return dict(id=id, label=label, type='number', default=default)


def select(id, label, choices):
    return dict(id=id, label=label, type='select', default=choices[0], choices=choices)


SCALE = dict(id='scale', label='Z-score 标准化', type='boolean', default=True)
CUT = [select('cut', '切割方式', ['clusters', 'height']), number('threshold', '切割值', 2)]
OBSERVATIONS = dict(label='观测聚类', columns=['变量'], multiple_columns=True,
                    run_frame=observations, statistics=statistics, plot=hierarchical_plot, parameters=[
                        select('metric', '距离', ['euclidean', 'cityblock']),
                        select('method', '连接方法', ['ward', 'single', 'complete', 'average']), *CUT, SCALE,
                    ])
VARIABLES = dict(label='变量聚类', columns=['变量'], multiple_columns=True,
                 run_frame=variables, statistics=statistics, plot=hierarchical_plot, parameters=[
                     select('metric', '距离', ['pearson', 'absolute_pearson']),
                     select('method', '连接方法', ['single', 'complete', 'average']), *CUT,
                 ])
KMEANS = dict(label='K-means 聚类', columns=['变量'], multiple_columns=True,
              run_frame=kmeans, statistics=statistics, plot=kmeans_plot, parameters=[
                  number('clusters', '聚类数 K', 2), number('starts', '初始化次数', 10),
                  number('max_iter', '迭代上限', 100), number('tolerance', '收敛容差', .000001),
                  number('seed', '随机种子', None), number('elbow', 'K 评价上限', None),
                  SCALE, dict(id='silhouette', label='计算轮廓系数', type='boolean', default=False),
                  number('x', '散点图 X', 1), number('y', '散点图 Y', 2),
              ])
