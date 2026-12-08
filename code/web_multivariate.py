"""工作区因子分析及对应分析。"""

def factor(frame, columns, options, emit):
    from factor_analysis import fit_factors
    from factor_report import report_factor

    factors = options['factors']
    if factors != int(factors):
        raise ValueError('因子数必须是整数。')
    result = fit_factors(frame, columns, int(factors), method=options['method'], rotation=options['rotation'])
    names = [f'因子{i + 1}' for i in range(result.loadings.shape[1])]
    columns = list(map(str, columns))
    parameters = {'提取方法': options['method'], '因子数': int(factors), '旋转': options['rotation']}
    positions = options.get('row_positions')
    rows = positions[result.valid] + 1 if positions is not None else None
    report_factor(result, columns, names, parameters, emit, rows=rows)
    return dict(result=result, columns=columns, names=names)


def factor_plot(result, _):
    from factor_report import render_factor
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10, 7), layout='constrained')
    render_factor(figure, **result)
    return figure


def correspondence(frame, columns, options, emit):
    from correspondence_analysis import correspondence_categories, correspondence_table
    from correspondence_report import report_correspondence

    if options['input'] == 'categories':
        if len(columns) != 2:
            raise ValueError('简单对应分析请选择两列分类变量。')
        result = correspondence_categories(frame, *columns)
        parameters = {'输入': '分类变量', '行变量': str(columns[0]), '列变量': str(columns[1])}
    else:
        if len(set(columns)) != len(columns):
            raise ValueError('请选择至少两个不同的频数列。')
        table = frame.loc[:, columns].copy()
        if not table.columns.is_unique:
            raise ValueError('频数列名须唯一。')
        label = options['row_label']
        if label is not None:
            if label != int(label) or not 0 <= label < frame.shape[1]:
                raise ValueError('请选择有效的行标签列。')
            source = frame.columns[int(label)]
            values = frame.iloc[:, int(label)]
            if source in columns or values.isna().any() or not values.is_unique:
                raise ValueError('行标签须唯一且完整，并与频数列分开。')
            table.index = values
        result = correspondence_table(table)
        parameters = {'输入': '频数列联表', '行标签': str(frame.columns[int(label)]) if label is not None else '行索引'}
    for block in report_correspondence(result, parameters, 'ca', '简单对应分析'):
        emit(block)
    return dict(result=result, mode='ca')


def mca(frame, columns, options, emit):
    import json

    from correspondence_analysis import multiple_correspondence
    from correspondence_report import report_correspondence
    from worksheet_core.import_limits import MAX_METADATA_BYTES
    from project_results import report_block

    result = multiple_correspondence(frame, columns)
    parameters = {'输入': '分类变量', '惯量口径': '完整指示矩阵原始惯量'}
    blocks = report_correspondence(result, parameters, 'mca', '多重对应分析')
    encoded = json.dumps([report_block(block, '\n') for block in blocks], ensure_ascii=False)
    if len(encoded.encode('utf-8')) > MAX_METADATA_BYTES // 2:
        raise ValueError('多重对应分析报告超过单次输出上限，请减少分类水平或标签长度。')
    for block in blocks:
        emit(block)
    return dict(result=result, mode='mca')


def correspondence_plot(result, _):
    from correspondence_report import render_correspondence
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10, 7), layout='constrained')
    render_correspondence(figure, **result)
    return figure


def statistics(result):
    return vars(result['result'])


FACTOR = dict(label='因子分析', columns=['变量'], multiple_columns=True, run_frame=factor,
              statistics=statistics, plot=factor_plot, parameters=[
                  dict(id='factors', label='因子数', type='number', default=2),
                  dict(id='method', label='提取方法', type='select', default='pa', choices=['pa', 'ml']),
                  dict(id='rotation', label='旋转', type='select', default='varimax', choices=['varimax', 'none']),
              ])
CA = dict(label='简单对应分析', columns=['第一列', '第二列及其他频数列'], multiple_columns=True,
          run_frame=correspondence, statistics=statistics, plot=correspondence_plot, parameters=[
              dict(id='input', label='输入方式', type='select', default='categories', choices=['categories', 'frequencies']),
              dict(id='row_label', label='行标签列', type='number', default=None),
          ])
MCA = dict(label='多重对应分析', columns=['分类变量'], multiple_columns=True, run_frame=mca,
           statistics=statistics, plot=correspondence_plot, parameters=[])


def discriminant(frame, columns, options, emit):
    from discriminant_analysis import fit_discriminant
    from discriminant_report import confusion_matrices, report_discriminant

    response, *predictors = columns
    result = fit_discriminant(frame, response, predictors, method=options['method'],
                              prior=options['prior'], loo=options['loo'])
    matrices = confusion_matrices(result)
    names = list(map(str, predictors))
    parameters = {'模型': options['method'].upper(), '先验': options['prior'],
                  '验证': '留一' if options['loo'] else '回代'}
    report_discriminant(result, names, parameters, matrices, emit)
    return dict(result=result, columns=names, matrices=matrices)


def discriminant_plot(result, _):
    from matplotlib.figure import Figure
    from discriminant_report import render_discriminant

    figure = Figure(figsize=(10, 7), layout='constrained')
    render_discriminant(figure, **result)
    return figure


def discriminant_statistics(result):
    fit = result['result']
    return dict(classes=fit.model.classes, counts=fit.model.counts, priors=fit.model.priors,
                coefficients=fit.model.coefficients(), training=vars(fit.training),
                cross_validation=None if fit.cross_validation is None else vars(fit.cross_validation),
                confusion={label: matrix for label, _, matrix in result['matrices']})


def discriminant_prediction(model, frame, columns, emit):
    from discriminant_report import report_prediction

    prediction = model.predict(frame, columns)
    report_prediction(prediction, model.classes, emit)
    return dict(classes=model.classes, **vars(prediction))


DISCRIMINANT = dict(label='判别分析', columns=['分类响应', '预测变量'], multiple_columns=True,
                    run_frame=discriminant, statistics=discriminant_statistics, plot=discriminant_plot,
                    parameters=[
                        dict(id='method', label='模型', type='select', default='lda', choices=['lda', 'qda']),
                        dict(id='prior', label='类别先验', type='select', default='equal', choices=['equal', 'empirical']),
                        dict(id='loo', label='留一交叉验证', type='boolean', default=False),
                    ])
DISCRIMINANT_PREDICTION = dict(label='判别分析新观测预测', columns=['预测变量'], multiple_columns=True, parameters=[])
