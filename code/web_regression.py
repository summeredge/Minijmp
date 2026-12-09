"""现有回归模型、诊断与预测的工作区入口。"""
from functools import partial
import csv
from io import StringIO
import json


def _column_names(value, columns):
    if not value:
        return []
    names = next(csv.reader(StringIO(value), skipinitialspace=True))
    return [name if name in columns else name.strip() for name in names if name.strip()]


def response_levels(series):
    return series.dropna().unique().tolist()


def _run(frame, columns, parameters, emit, *, model, fixed_effects=False):
    from advanced_regression import fit_regression
    from regression_report import report_table

    options = dict(parameters)
    prediction_frame = options.pop('prediction_dataset')
    prediction_sheet = options.pop('prediction_sheet', None)
    prediction_weight = options.pop('prediction_weight', None) or None
    chart = options.pop('chart')
    diagnostics = options.pop('diagnostics', True)
    categorical = options.get('categorical')
    if categorical is not None:
        options['categorical'] = _column_names(categorical, frame.columns)
    for key in ('initial', 'reference', 'order', 'terms'):
        if key in options:
            value = options[key]
            if not value:
                options[key] = None
                continue
            try:
                options[key] = json.loads(value)
            except ValueError as exc:
                raise ValueError(f'{key} 必须使用有效 JSON。') from exc
    for key in ('degree', 'n_components', 'max_components', 'cv'):
        value = options.get(key)
        if value is not None:
            if int(value) != value:
                raise ValueError(f'{key} 必须为整数。')
            options[key] = int(value)
    response = columns[0]
    if model in ('Nominal', 'Ordinal'):
        key = 'reference' if model == 'Nominal' else 'order'
        value = options[key]
        if isinstance(value, dict):
            levels = response_levels(frame[response])
            indices = value.get('indices')
            if (not isinstance(indices, list) or len(indices) != (1 if model == 'Nominal' else len(levels))
                    or any(type(index) is not int or not 0 <= index < len(levels) for index in indices)
                    or len(set(indices)) != len(indices)):
                raise ValueError('请选择有效的参考类别或按顺序指定全部类别。')
            options[key] = levels[indices[0]] if model == 'Nominal' else [levels[index] for index in indices]
    if fixed_effects:
        terms = options.pop('terms') or []
        if not isinstance(terms, list) or any(
                not isinstance(term, list) or len(term) < 2 or
                any(not isinstance(column, str) for column in term) for term in terms):
            raise ValueError('交互项须为 JSON 二维数组，每项包含至少两个列名。')
        roles = options.pop('fixed_roles')
        if roles:
            predictors = columns[1:]

            def expand(indices):
                if not isinstance(indices, list) or any(
                        type(index) is not int or not 0 <= index < len(predictors) for index in indices):
                    raise ValueError('固定效应列角色超出解释变量范围。')
                return [predictors[index] for index in indices]

            try:
                roles = json.loads(roles)
                factors = expand(roles['factors'])
                interactions = [expand(term) for term in roles['interactions']]
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError('固定效应列角色无效。') from error
            if any(len(set(term)) < 2 for term in interactions):
                raise ValueError('每个交互项至少需要两个不同的解释变量。')
            options['categorical'] = factors
            terms = interactions
        options['terms'] = [(column,) for column in columns[1:]] + terms
    if model == 'PLS':
        other = options.pop('responses')
        response = list(dict.fromkeys([response, *_column_names(other, frame.columns)]))
    if model == 'WLS' and options['weight'] not in frame.columns:
        options['weight'] = options['weight'].strip()
    result = fit_regression(frame, response, columns[1:], model=model, **options)
    prediction = None
    if prediction_frame is not None:
        prediction = result.predict(prediction_frame, alpha=options['alpha'], weight=prediction_weight)
    emit(result.equation)
    for note in result.notes:
        emit(note)
    for key, table in result.tables.items():
        if not table.empty and (diagnostics or key not in ('diagnostics', 'vif', 'observations', 'gof')):
            emit(report_table(key, table))
    if prediction is not None:
        emit(prediction_report(prediction, prediction_sheet, prediction_weight, model == 'WLS'))
    return result, prediction, chart


def prediction_report(prediction, sheet, weight, weighted):
    from regression_report import report_table

    # Every model that predicts onto another sheet must identify that sheet;
    # only WLS additionally uses a prediction weight column.
    if sheet is not None:
        prediction = prediction.assign(预测工作表=sheet)
        if weighted:
            prediction = prediction.assign(预测权重列=weight)
    return report_table('prediction', prediction)


def _statistics(data):
    result, prediction, _ = data
    return dict(model=result.model, equation=result.equation, notes=result.notes,
                tables=result.tables if prediction is None else {**result.tables, 'prediction': prediction})


def _plot(data, parameters, *, on_pick=None):
    from matplotlib.figure import Figure
    from regression_plots import regression_plot

    result, prediction, chart = data
    if chart == '无':
        return None
    figure = Figure(figsize=(10, 6), layout='constrained')
    regression_plot(result, chart, figure, prediction=prediction, on_pick=on_pick)
    if result.model == 'WLS' and chart == 'prediction' and prediction is not None:
        sheet = parameters.get('prediction_dataset')
        if sheet:
            axis = figure.axes[0]
            axis.set_title(f'{axis.get_title()} · {sheet}')
    return figure


def field(id, label, type, default, **extra):
    return dict(id=id, label=label, type=type, default=default, **extra)


def _run_pair(series, options, emit, *, residual=False):
    from matplotlib.figure import Figure
    from utilities import number_2lists

    predictor, response = series
    x, y = number_2lists(predictor, response, col_name1=predictor.name, col_name2=response.name,
                         print_out=True, print_port=emit)
    if not x:
        raise ValueError('没有可用的成对观测。')
    if (residual or options['linear'] or options['ortho']) and (
            len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2):
        raise ValueError('回归分析至少需要三对数据，且 X 和 Y 均不能为常量。')
    figure = Figure(figsize=(10, 6), layout='constrained')
    if residual:
        from Residual import linear_fit_resid_test

        result = linear_fit_resid_test(x, y, axs=figure.subplots(2, 2), print_out=True, print_port=emit)
    else:
        from linear_plot import fit_plot

        settings = dict(options)
        for axis, name in (('xlabel', predictor.name), ('ylabel', response.name)):
            settings[axis] = settings[axis] or name
        result = fit_plot(x, y, ax=figure.add_subplot(), print_out=True, print_port=emit, **settings)
    return result, figure


def _correlation(frame, columns, options, emit, *, matrix=False):
    from matplotlib.figure import Figure
    from linear_plot import fit_plot, multi_fit
    from nonpara_cor import check_hoeffding_matrix, hoeffding, kendall, rank_correlation_matrix, spearman
    from utilities import number_2Dlist, number_2lists

    if len(columns) < 2 or len(set(columns)) != len(columns):
        raise ValueError('请选择至少两列不同的数据。')
    if matrix:
        data = number_2Dlist(df=frame, cols=columns, print_out=True, print_port=emit)
    else:
        first, second = columns
        data = number_2lists(frame[first], frame[second], col_name1=first, col_name2=second,
                             print_out=True, print_port=emit)
    if not len(data) or len(data[0]) < 2:
        raise ValueError('相关分析至少需要两行完整数值。')
    settings = dict(options)
    cancel = settings.pop('cancel', None)
    pearson = settings.pop('pearson')
    ranks = [
        (settings.pop('spearman'), "Spearman's rho", spearman),
        (settings.pop('kendall'), "Kendall's tau", kendall),
        (settings.pop('hoeffding'), "Hoeffding's D", hoeffding),
    ]
    if ranks[-1][0]:
        if matrix:
            check_hoeffding_matrix(len(data[0]), len(columns))
        elif len(data[0]) < 5:
            raise ValueError('Hoeffding D 至少需要五对观测。')
    for key in ('ellipse', 'red_ellipse'):
        settings[key] = settings[key] and pearson
    result = {}
    for enabled, label, calculate in ranks:
        if enabled:
            result[label] = (rank_correlation_matrix(data, columns, calculate, print_port=emit, name=label, cancel=cancel)
                             if matrix else calculate(*data, print_out=True, print_port=emit))
    figure = Figure(figsize=(7, 7) if matrix else (9, 5), layout='constrained')
    axis = figure.add_subplot()
    if matrix:
        report = multi_fit(data, columns, fig=figure, ax=axis, print_out=pearson, print_port=emit, **settings)
        if pearson:
            result.update(report)
    else:
        settings['xlabel'] = settings['xlabel'] or columns[0]
        settings['ylabel'] = settings['ylabel'] or columns[1]
        result.update(fit_plot(*data, ax=axis, pearson=pearson, print_out=pearson, print_port=emit, **settings))
    return result, figure


def _pair_plot(result, _options):
    return result[1]


LINEAR = [
    field('categorical', '分类 X 列名（逗号分隔）', 'text', ''),
    field('degree', '多项式次数', 'number', 1),
    field('interactions', '包括两两交互', 'boolean', False),
]
SELECTION = [
    field('selection', '变量筛选', 'select', 'none', choices=['none', 'forward', 'backward', 'both', 'best']),
    field('criterion', '筛选准则', 'select', 'AIC', choices=['AIC', 'BIC', 'adjR2']),
]
BASE_PLOTS = ['observed', 'residual', 'sequence', 'coefficients', 'prediction']

PAIR_COLUMNS = ['预测变量（X）', '响应变量（Y）']
CORRELATION_FIELDS = [
    field('pearson', 'Pearson 相关', 'boolean', True),
    field('spearman', 'Spearman 等级相关', 'boolean', False),
    field('kendall', 'Kendall 等级相关', 'boolean', False),
    field('hoeffding', 'Hoeffding D', 'boolean', False),
    field('ellipse', '相关椭圆', 'boolean', True),
    field('red_ellipse', '椭圆轮廓', 'boolean', False),
    field('alpha', '显著性水平（α）', 'number', .05),
    field('ax_margin', '轴边距比例', 'number', .1),
]
XY_FIELDS = [
    field('xlabel', '横轴标签', 'text', ''),
    field('ylabel', '纵轴标签', 'text', ''),
    field('x_min', '横轴最小值', 'number', None),
    field('x_max', '横轴最大值', 'number', None),
    field('y_min', '纵轴最小值', 'number', None),
    field('y_max', '纵轴最大值', 'number', None),
    field('show_legend', '显示图例', 'boolean', False),
    field('grid', '显示网格线', 'boolean', False),
]
ANALYSES = {
    'correlation': dict(label='相关分析', columns=['变量 X', '变量 Y'], run_frame=_correlation,
                        plot=_pair_plot, statistics=lambda result: result[0],
                        parameters=[*CORRELATION_FIELDS, *XY_FIELDS,
                                    field('scatter', '显示散点', 'boolean', True)]),
    'correlation_matrix': dict(label='相关系数矩阵', columns=['第一列', '其他列'], multiple_columns=True,
                               run_frame=partial(_correlation, matrix=True), plot=_pair_plot,
                               statistics=lambda result: result[0], parameters=[
                                   *CORRELATION_FIELDS,
                                   field('ylabel_0deg', '水平显示纵轴标签', 'boolean', False),
                                   field('xlabel_45deg', '横轴标签旋转 45°', 'boolean', False),
                                   field('xtick_45deg', '横轴刻度标签旋转 45°', 'boolean', False),
                               ]),
    'orthogonal_fit': dict(label='正交回归', columns=PAIR_COLUMNS, run=_run_pair,
                           plot=_pair_plot, statistics=lambda result: result[0], parameters=[
                               field('ortho', '显示正交拟合曲线', 'boolean', True),
                               field('ortho_ratio', '测量误差方差比（Y/X）', 'number', 1),
                               field('ortho_resid', '逐观测残差表', 'boolean', False),
                               field('linear', '显示线性拟合曲线', 'boolean', False),
                               field('show_CI', '线性拟合置信区间', 'boolean', False),
                               field('show_PI', '线性拟合预测区间', 'boolean', False),
                               field('alpha', '显著性水平（α）', 'number', .05),
                               field('scatter', '显示散点', 'boolean', True),
                               field('ellipse', '相关椭圆', 'boolean', False),
                               field('red_ellipse', '椭圆轮廓', 'boolean', False),
                               *XY_FIELDS,
                               field('ax_margin', '轴边距比例', 'number', .1),
                           ]),
    'regression_residuals': dict(label='残差图', columns=PAIR_COLUMNS, parameters=[],
                                 run=partial(_run_pair, residual=True), plot=_pair_plot,
                                 statistics=lambda result: result[0]),
}
def _linear_statistics(data):
    results, _ = data
    return {**results.get('Linear Regression', {}),
            **{key: value for key, value in results.items() if key != 'Linear Regression'}}


ANALYSES['linear_fit'] = dict(
    ANALYSES['orthogonal_fit'], label='一元线性回归', statistics=_linear_statistics,
    parameters=[
        {**field, 'default': field['id'] == 'linear'} if field['id'] in ('linear', 'ortho') else field
        for field in ANALYSES['orthogonal_fit']['parameters']
    ],
)

for model, label in [('OLS', '普通最小二乘回归'), ('WLS', '加权最小二乘回归'),
                     ('Logistic', '二元 Logistic 回归'), ('Poisson', '泊松回归'),
                     ('Nominal', '名义 Logistic 回归'), ('Ordinal', '有序 Logistic 回归'),
                     ('PLS', '偏最小二乘回归'), ('nonlinear', '非线性回归')]:
    fields = [field('alpha', '显著性水平', 'number', .05),
              field('missing', '缺失值', 'select', 'error', choices=['error', 'drop']),
              field('diagnostics', '输出诊断页面', 'boolean', True),
              field('prediction_dataset', '预测数据工作表名称', 'text', None)]
    charts = BASE_PLOTS.copy()
    if model not in ('PLS', 'nonlinear'):
        fields += LINEAR
    if model in ('OLS', 'WLS', 'Logistic'):
        fields += SELECTION
        charts += ['comparison', 'influence']
    if model in ('OLS', 'WLS', 'nonlinear'):
        charts.append('qq')
    if model == 'OLS':
        fields.append(field('terms', '显式模型项（JSON）', 'text', None))
    elif model == 'WLS':
        fields += [field('weight', '逆方差权重列', 'text', None, required=True),
                   field('prediction_weight', '预测数据权重列', 'text', None)]
    elif model == 'Logistic':
        charts.append('roc')
    elif model == 'Poisson':
        fields.append(field('link', '链接函数', 'select', 'log', choices=['log', 'sqrt', 'identity']))
        charts.append('influence')
    elif model in ('Nominal', 'Ordinal'):
        charts = ['probabilities', 'confusion', 'coefficients']
        if model == 'Nominal':
            fields.append(field('reference', '参考类别（JSON）', 'text', None, required=True))
        else:
            fields += [field('order', '全部类别顺序（JSON 数组）', 'text', None, required=True),
                       field('link', '链接函数', 'select', 'logit', choices=['logit', 'probit'])]
    elif model == 'PLS':
        charts += ['cv', 'scores', 'loadings', 'vip']
        fields += [field('responses', '其他响应列名（逗号分隔）', 'text', ''),
                   field('n_components', '潜变量数（留空自动）', 'number', None),
                   field('max_components', '最大潜变量数', 'number', 5),
                   field('cv', '交叉验证折数', 'number', 5),
                   field('scale', '标准化变量', 'boolean', True)]
    elif model == 'nonlinear':
        charts += ['influence', 'comparison']
        fields += [field('criterion', '评价准则', 'select', 'AIC', choices=['AIC', 'BIC', 'adjR2']),
                   field('formula', '模型公式', 'text', 'a*exp(b*x)+c', required=True),
                   field('initial', '参数初值（JSON 对象）', 'text', '{"a":1,"b":0.1,"c":0}', required=True)]
    fields.append(field('chart', '诊断图', 'select', charts[0], choices=[*charts, '无']))
    ANALYSES[f'regression_{model.lower()}'] = dict(
        label=label, columns=['响应 Y', '解释变量 X'], multiple_columns=True,
        parameters=fields, run_frame=partial(_run, model=model), statistics=_statistics, plot=_plot, pickable=True)


ANALYSES['regression_fixed_effects'] = dict(
    label='固定效应一般线性模型', columns=['响应 Y', '固定因子和协变量'],
    multiple_columns=True, statistics=_statistics, plot=_plot, pickable=True,
    run_frame=partial(_run, model='OLS', fixed_effects=True),
    parameters=[
        field('categorical', '固定因子列名（逗号分隔）', 'text', ''),
        field('terms', '交互项（JSON 二维数组）', 'text', None),
        field('fixed_roles', '固定效应角色（JSON）', 'text', None),
        field('alpha', '显著性水平', 'number', .05),
        field('missing', '缺失值', 'select', 'error', choices=['error', 'drop']),
        field('diagnostics', '输出诊断页面', 'boolean', True),
        field('prediction_dataset', '预测数据工作表名称', 'text', None),
        field('chart', '诊断图', 'select', 'observed', choices=[*BASE_PLOTS, 'qq', 'influence', '无']),
    ])
