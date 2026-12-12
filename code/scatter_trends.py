"""散点图的显示用拟合。静态图和交互图共用曲线、公式与原尺度 R²。"""
from base64 import b64decode, b64encode
import math
from textwrap import wrap

import numpy as np
from numpy.polynomial import Polynomial
import pandas as pd

from chart_style import apply_text_fonts


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def settings(spec):
    if not isinstance(spec, dict) or spec.get('kind') not in ('linear', 'exp', 'log', 'poly', 'power'):
        raise ValueError('请选择有效的趋势线类型。')
    kind = spec['kind']
    result = {'kind': kind}
    if kind == 'poly':
        order = spec.get('degree')
        if type(order) is not int or not 2 <= order <= 6:
            raise ValueError('多项式阶数须为 2–6 的整数。')
        result['degree'] = order
    fixed = spec.get('intercept')
    if fixed is not None:
        if kind in ('log', 'power'):
            raise ValueError('对数和幂函数不能指定 Y 轴截距。')
        if not _finite(fixed) or (kind == 'exp' and fixed <= 0):
            raise ValueError('指数截距必须为正。' if kind == 'exp' else '请填写有效的固定截距。')
        result['intercept'] = fixed
    for key in ('equation', 'rsquared'):
        value = spec.get(key, False)
        if type(value) is not bool:
            raise ValueError('请选择有效的趋势线显示选项。')
        result[key] = value
    return result


def _formula(coef, kind, precision, lhs):
    def fmt(x):
        return format(x, f'.{precision}g')

    if kind == 'exp':
        return f'y = {fmt(coef[0])} exp({fmt(coef[1])}x)'
    if kind == 'power':
        return f'y = {fmt(coef[0])} x^({fmt(coef[1])})'
    terms = []
    for power in reversed(range(len(coef))):
        value = coef[power]
        if not value:
            continue
        sign = (' − ' if value < 0 else ' + ') if terms else ('−' if value < 0 else '')
        variable = '' if not power else (' ln(x)' if kind == 'log' else ('', 'x', 'x²', 'x³', 'x⁴', 'x⁵', 'x⁶')[power])
        coefficient = fmt(abs(value))
        if variable and coefficient == '1':
            coefficient, variable = '', variable.lstrip()
        terms.append(sign + coefficient + variable)
    return lhs + ' = ' + (''.join(terms) or '0')


def fit_trend(points, spec):
    """拟合现有的有限散点对，不因定义域不足再挑选子样本。"""
    spec = settings(spec)
    kind, order = spec['kind'], spec.get('degree', 1)
    fixed = spec.get('intercept')
    x, y = points.T
    if len(x) < 2 or not np.isfinite(points).all() or x.max() == x.min():
        raise ValueError('需要至少两个不同的有限 X 值及对应的有效 Y 值。')
    log_x, log_y = kind in ('log', 'power'), kind in ('exp', 'power')
    if log_x and (x <= 0).any():
        raise ValueError('对数和幂函数要求该系列全部 X > 0。')
    if log_y and (y <= 0).any():
        raise ValueError('指数和幂函数要求该系列全部 Y > 0。')
    needed = order + (fixed is None)
    if len(x) < needed:
        raise ValueError(f'样本不足，至少需要 {needed} 个有效散点。')

    try:
        with np.errstate(over='raise', invalid='raise', divide='raise'):
            xx = np.log(x) if log_x else x
            yy = np.log(y) if log_y else y
            # 在归一化横轴上解最小二乘；固定截距时精确约束 y = c + x p(x)。
            center = xx.min() / 2 + xx.max() / 2
            scale = np.max(np.abs(xx - center))
            if not scale:
                raise ValueError('X 值不足以区分，无法拟合。')
            z = (xx - center) / scale
            if fixed is None:
                basis = np.polynomial.polynomial.polyvander(z, order)
                origin = yy[0]
            else:
                magnitude = np.max(np.abs(xx))
                basis = np.polynomial.polynomial.polyvander(z, order - 1) * (xx / magnitude)[:, None]
                origin = math.log(fixed) if log_y else fixed
            beta, _, rank, _ = np.linalg.lstsq(basis, yy - origin, rcond=None)
            if rank < needed:
                raise ValueError('拟合矩阵秩不足，请增加不同 X 值或降低阶数。')
            normalized = Polynomial(beta)
            poly = normalized(Polynomial([-center / scale, 1 / scale]))
            if fixed is not None:
                poly = poly * Polynomial([0, 1 / magnitude])
            # Work in y−origin until after residuals and the formula are checked.
            # Adding a large offset first can round fractional fitted values to the observations.
            coef = np.zeros(order + 1)
            coef[:len(poly.coef)] = poly.coef
            offset = coef[0]
            coef[0] += origin
            if log_y:
                coef[0] = fixed if fixed is not None else math.exp(coef[0])
                if coef[0] <= 0:
                    raise ValueError('拟合系数超出可表示范围，请调整变量单位。')

            grid = (np.geomspace if log_x else np.linspace)(x.min(), x.max(), 201)
            fitted = basis @ beta
            u = np.log(grid) if log_x else grid
            trace = normalized((u - center) / scale)
            if fixed is not None:
                trace *= u / magnitude
            if log_y:
                fitted = np.exp(fitted + origin)
                trace = np.exp(trace + origin)
            shift = 0. if log_y else origin
            curve = trace + shift
            if not np.isfinite(curve).all() or not np.isfinite(fitted).all():
                raise FloatingPointError

            # Compare at the scale of the variation, not the absolute level of Y.
            spread = max(np.ptp(y), np.ptp(trace), np.finfo(float).tiny)
            if log_y:
                spread = max(spread, trace.max())

            def matches(arg, coefficients, expected, tolerance):
                if log_y:
                    values = np.exp(math.log(coefficients[0]) + coefficients[1] * arg)
                else:
                    terms = coefficients.copy()
                    terms[0] -= shift
                    values = np.polynomial.polynomial.polyval(arg, terms)
                return np.allclose(values, expected, rtol=0, atol=tolerance * spread)

            def accurate():
                return matches(xx, coef, fitted, 1e-8) and matches(u, coef, trace, 1e-8)

            lhs = 'y'
            if not accurate():
                if not log_y and fixed is None:
                    # Some true intercepts lie between representable floats near a large Y.
                    # Show the small offset explicitly instead of rounding it into the origin.
                    lhs = f'y − ({origin:.17g})'
                    shift, coef[0] = 0., offset
                if not accurate():
                    raise ValueError('展开公式精度不足，请先平移 X 或降低阶数。')
            if not log_y:
                for i, c in enumerate(coef):
                    if (not i and fixed is not None) or not c:
                        continue
                    coef[i] = 0.
                    if not matches(u, coef, trace, 32 * np.finfo(float).eps):
                        coef[i] = c
            for precision in (8, 12, 17):
                display = [float(format(c, f'.{precision}g')) for c in coef]
                if ((fixed is None or display[0] == fixed)
                        and matches(u, display, trace, 1e-7) and matches(xx, display, fitted, 1e-7)):
                    break
            else:
                raise ValueError('无法可靠显示拟合公式，请调整单位或降低阶数。')

            r2 = None
            if y.min() != y.max():
                delta = y - y[0]
                scale_y = np.abs(delta).max()
                centered = (delta - delta.mean()) / scale_y
                residual = ((y if log_y else y - origin) - fitted) / scale_y
                r2 = float(1 - (residual @ residual) / (centered @ centered))
                if not math.isfinite(r2):
                    raise FloatingPointError
    except (np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as error:
        raise ValueError('拟合超出数值范围，请调整单位或降低阶数。') from error
    labels = []
    if spec['equation']:
        labels.append(_formula(coef, kind, precision, lhs))
    if spec['rsquared']:
        labels.append('R² = ' + ('不适用' if r2 is None else f'{r2:.7g}'))
    return dict(settings=spec, curve=np.column_stack((grid, curve)).tolist(),
                text='    '.join(labels), r2=r2, count=len(y))


def scatter_groups(keys):
    """两个入口共用实际分类键和按首次出现分配的组号；仅在最后生成显示名。"""
    from collections import Counter

    # object 列中 True == 1、False == 0；额外的类型键只区分布尔量，不拆分 1 和 1.0。
    bool_keys = [key.map(pd.api.types.is_bool) for key in keys if pd.api.types.is_object_dtype(key)]
    groups = keys[0].groupby([*keys, *bool_keys], sort=False, dropna=False, observed=True)
    codes = groups.ngroup()
    # pandas 的分组索引可能把 True 显示成 1，按首次出现的位置取回原值。
    first = np.flatnonzero(~codes.duplicated())
    categories = list(zip(*(key.iloc[first] for key in keys)))
    names = [' · '.join('<空>' if pd.isna(v) else str(v) for v in key) for key in categories]
    frequencies = Counter(names)
    used = set(names)
    for i, name in enumerate(names):
        if frequencies[name] == 1:
            continue
        kinds = ['缺失' if pd.isna(v) else '文本' if isinstance(v, str)
                 else '布尔' if pd.api.types.is_bool(v) else '数值' if pd.api.types.is_number(v)
                 else type(v).__name__ for v in categories[i]]
        suffix = ' / '.join(kinds)
        candidate = f'{name}（{suffix}）'
        while candidate in used:
            candidate += f' #{i + 1}'
        used.add(candidate)
        names[i] = candidate
    return codes.to_numpy(), names


def freeze_builder(frame, x, ys, group, options):
    """只保存实际选择的数值列与分组编号，保留分面、行切片和组内顺序。"""
    group2 = options.get('group2')
    indices = [x, *ys, *[i for i in (group, group2) if i is not None]]
    if x is None or not ys or len(set(indices)) != len(indices) or (group2 is not None and group is None):
        raise ValueError('请指定独立的 X、Y 列及可选分组。')
    names = [str(col) for col in frame]
    if len(set(names)) < len(names):
        names = [f'C{i + 1} · {label}' for i, label in enumerate(names)]
    raw = [pd.to_numeric(frame.iloc[:, i], errors='coerce').to_numpy(dtype=float, na_value=np.nan)
           for i in [x, *ys]]
    labels = []
    if group is not None:
        keys = [frame.iloc[:, i] for i in (group, group2) if i is not None]
        codes, labels = scatter_groups(keys)
        raw.append(codes)
    matrix = np.column_stack(raw).astype('<f8', copy=False)
    return dict(count=len(frame), names=[names[i] for i in [x, *ys]], labels=labels,
                values=b64encode(matrix.tobytes()).decode('ascii'),
                options={k: v for k, v in options.items() if k != 'group2'})


def builder_figure(data, style):
    """从冻结列调用原通用绘图器，保留双分组、分面、对数轴和刻度。"""
    from project_results import apply_chart_style
    from web_plot_builder import plot_builder

    columns, labels = list(data['names']), data['labels']
    n = len(columns)
    if labels:
        key = '_group'
        while key in columns:
            key += '_'
        columns.append(key)
    frame = pd.DataFrame(np.frombuffer(b64decode(data['values']), dtype='<f8').reshape(-1, len(columns)),
                         columns=columns)
    opts = dict(data['options'])
    for source, target in (('title', 'title'), ('xlabel', 'xlabel'), ('ylabel', 'ylabel'),
                           ('grid', 'grid'), ('legend', 'legend'), ('x_min', 'xmin'),
                           ('x_max', 'xmax'), ('y_min', 'ymin'), ('y_max', 'ymax')):
        if source in style:
            opts[target] = style[source]
    figure = plot_builder(frame, 'scatter', 0, list(range(1, n)), n if labels else None,
                          scatter_labels=labels, defer_limits=True, **opts)
    marker_style = {k: style[k] for k in ('color', 'marker', 'marker_size', 'opacity', 'series_styles')
                    if k in style}
    if marker_style:
        apply_chart_style(figure, marker_style)
        for ax in figure.axes:
            if ax.get_legend():
                apply_text_fonts(ax.legend())
    return figure, {key: opts.get(key) for key in ('xmin', 'xmax', 'xstep', 'ymin', 'ymax', 'ystep')}


def trend_settings(data):
    return {key: item['settings'] for key, item in data.get('trendlines', {}).items()}


def add_trends(figure, data, specs, *, preview=False):
    """只操作全新图件。预览中某系列无效时，其它系列仍可调整。"""
    if not isinstance(specs, dict):
        raise ValueError('趋势线设置无效。')
    names, trends, errors, counts = [], {}, [], []
    rows = 0
    for ax in figure.axes:
        captions = []
        for item in ax.collections:
            key = str(len(names))
            name = item.get_label()
            if data.get('groups') is None and 'values' not in data:
                name = data['y_label']
            if len(figure.axes) > 1 and ax.get_title() != name:
                name = ax.get_title() + ' · ' + name
            names.append(name)
            points = np.ma.filled(item.get_offsets(), np.nan)
            points = points[np.isfinite(points).all(axis=1)]
            counts.append(len(points))
            if key not in specs:
                continue
            try:
                fit = fit_trend(points, specs[key])
                curve = np.asarray(fit['curve'])
                if ((ax.get_xscale() == 'log' and (points[:, 0] <= 0).any())
                        or (ax.get_yscale() == 'log' and
                            ((points[:, 1] <= 0).any() or (curve[:, 1] <= 0).any()))):
                    raise ValueError('该系列或趋势线含非正值，不能完整显示在对数轴上。')
            except ValueError as error:
                errors.append(f'{name}：{error}')
                continue
            colors = item.get_facecolors()
            if not len(colors):
                colors = item.get_edgecolors()
            color = colors[0, :3] if len(colors) else '#087f74'
            ax.plot(*curve.T, color=color, linewidth=1.8, label='_nolegend_')
            if fit['text']:
                if len(ax.collections) > 1:
                    fit['text'] = f'{name}：' + fit['text']
                captions.extend(wrap(fit['text'], width=max(32, int(figure.get_figwidth() * ax.get_position().width * 14))))
            trends[key] = fit
        if captions:
            title = '\n'.join(filter(None, [ax.get_title(), *captions]))
            ax.set_title(title, fontsize=9, parse_math=False)
            rows = max(rows, len(captions))
    if specs.keys() - {str(i) for i in range(len(names))}:
        errors.append('系列已变化，请重新设置趋势线。')
    if errors and not preview:
        raise ValueError('\n'.join(errors))
    if rows:
        w, h = figure.get_size_inches()
        figure.set_size_inches(w, h + .19 * rows * figure.axes[0].get_subplotspec().get_gridspec().nrows)
        figure.set_layout_engine('constrained')
        apply_text_fonts(figure)
    return trends, dict(names=names, counts=counts, errors=errors)


def check_size(chart):
    import json
    from project_results import MAX_CHART_BYTES

    if len(json.dumps(chart, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()) > MAX_CHART_BYTES:
        raise ValueError('可编辑散点图超过工程容量限制，请减少绘图数据。')


def read_scatter(chart):
    """校验 v8 的冻结数据。打开工程只复用已存曲线及图注，不重新拟合。"""
    data = chart['data']
    try:
        if chart['kind'] == 'builder_scatter':
            names, labels, count = data['names'], data['labels'], data['count']
            columns = len(names) + bool(labels)
            if (not isinstance(names, list) or len(names) < 2 or len(set(names)) != len(names)
                    or not isinstance(labels, list) or not all(isinstance(s, str) for s in names + labels)
                    or not isinstance(data['options'], dict) or not count
                    or len(b64decode(data['values'], validate=True)) != 8 * count * columns
                    or not isinstance(data['series_names'], list)
                    or not all(isinstance(s, str) for s in data['series_names'])):
                raise ValueError
            n = len(data['series_names'])
        else:
            n = len(data['groups']) if data.get('groups') is not None else 1
        trends = data.get('trendlines', {})
        if not isinstance(trends, dict) or trends.keys() - {str(i) for i in range(n)}:
            raise ValueError
        for fit in trends.values():
            settings(fit['settings'])
            if (type(fit['text']) is not str or type(fit['count']) is not int or fit['count'] < 2
                    or not isinstance(fit['curve'], list) or len(fit['curve']) != 201
                    or not all(isinstance(pair, list) and len(pair) == 2 and all(map(_finite, pair))
                               for pair in fit['curve'])
                    or (fit['r2'] is not None and not _finite(fit['r2']))):
                raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise ValueError('无效的散点图趋势线或绘图器数据。') from error
