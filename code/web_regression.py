"""现有回归模型、诊断与预测的工作区入口。"""
from functools import partial
import json


def _run(frame, columns, parameters, emit, *, model, fixed_effects=False):
    from advanced_regression import fit_regression
    from regression_report import report_table

    options = dict(parameters)
    prediction_frame = options.pop('prediction_dataset')
    prediction_weight = options.pop('prediction_weight', None) or None
    chart = options.pop('chart')
    categorical = options.get('categorical')
    if categorical is not None:
        options['categorical'] = [name.strip() for name in categorical.split(',') if name.strip()]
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
    if fixed_effects:
        terms = options.pop('terms') or []
        if not isinstance(terms, list) or any(
                not isinstance(term, list) or len(term) < 2 or
                any(not isinstance(column, str) for column in term) for term in terms):
            raise ValueError('交互项须为 JSON 二维数组，每项包含至少两个列名。')
        options['terms'] = [(column,) for column in columns[1:]] + terms
    if model == 'PLS':
        other = options.pop('responses')
        response = list(dict.fromkeys([response, *(name.strip() for name in other.split(',') if name.strip())]))
    if model == 'WLS':
        options['weight'] = options['weight'].strip()
    result = fit_regression(frame, response, columns[1:], model=model, **options)
    prediction = None
    if prediction_frame is not None:
        prediction = result.predict(prediction_frame, alpha=options['alpha'], weight=prediction_weight)
    emit(result.equation)
    for note in result.notes:
        emit(note)
    for key, table in result.tables.items():
        if not table.empty:
            emit(report_table(key, table))
    if prediction is not None:
        emit(report_table('prediction', prediction))
    return result, prediction, chart


def _statistics(data):
    result, prediction, _ = data
    return dict(model=result.model, equation=result.equation, notes=result.notes,
                tables=result.tables if prediction is None else {**result.tables, 'prediction': prediction})


def _plot(data, _):
    from matplotlib.figure import Figure
    from regression_plots import regression_plot

    result, prediction, chart = data
    if chart == '无':
        return None
    figure = Figure(figsize=(10, 6), layout='constrained')
    regression_plot(result, chart, figure, prediction=prediction)
    return figure


def field(id, label, type, default, **extra):
    return dict(id=id, label=label, type=type, default=default, **extra)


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

ANALYSES = {}
for model, label in [('OLS', '普通最小二乘回归'), ('WLS', '加权最小二乘回归'),
                     ('Logistic', '二元 Logistic 回归'), ('Poisson', '泊松回归'),
                     ('Nominal', '名义 Logistic 回归'), ('Ordinal', '有序 Logistic 回归'),
                     ('PLS', '偏最小二乘回归'), ('nonlinear', '非线性回归')]:
    fields = [field('alpha', '显著性水平', 'number', .05),
              field('missing', '缺失值', 'select', 'error', choices=['error', 'drop']),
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
        fields += [field('formula', '模型公式', 'text', None, required=True),
                   field('initial', '参数初值（JSON 对象）', 'text', None, required=True)]
    fields.append(field('chart', '诊断图', 'select', charts[0], choices=[*charts, '无']))
    ANALYSES[f'regression_{model.lower()}'] = dict(
        label=label, columns=['响应 Y', '解释变量 X'], multiple_columns=True,
        parameters=fields, run_frame=partial(_run, model=model), statistics=_statistics, plot=_plot)


ANALYSES['regression_fixed_effects'] = dict(
    label='固定效应一般线性模型', columns=['响应 Y', '固定因子和协变量'],
    multiple_columns=True, statistics=_statistics, plot=_plot,
    run_frame=partial(_run, model='OLS', fixed_effects=True),
    parameters=[
        field('categorical', '固定因子列名（逗号分隔）', 'text', ''),
        field('terms', '交互项（JSON 二维数组）', 'text', None),
        field('alpha', '显著性水平', 'number', .05),
        field('missing', '缺失值', 'select', 'error', choices=['error', 'drop']),
        field('prediction_dataset', '预测数据工作表名称', 'text', None),
        field('chart', '诊断图', 'select', 'observed', choices=[*BASE_PLOTS, 'qq', 'influence', '无']),
    ])
