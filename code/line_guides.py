"""Process references and trailing point averages on frozen display curves only."""
from base64 import b64decode, b64encode
from copy import deepcopy
import math

import numpy as np
import pandas as pd


def _vector(text, count):
    values = np.frombuffer(b64decode(text, validate=True), dtype='<f8')
    if len(values) != count:
        raise ValueError('辅助线与原曲线的点数不一致。')
    return values


def _curves(data):
    """Order and identities match render_line or the frozen ECharts series."""
    if 'runs' in data:
        for i, run in enumerate(data['runs']):
            x = _vector(run['x'], run['count'])
            for key, text in run['values'].items():
                name = data['names'][key]
                if run['label']:
                    name = f"{run['label']} · {name}"
                yield f'{i}:{key}', name, data['settings']['assignments'][key], x, _vector(text, len(x))
    else:
        width = len(data['series']) + 1
        matrix = _vector(data['data'], data['count'] * width).reshape(-1, width)
        ids = data.get('axis_ids', range(1, len(data['axes']) + 1))
        for i, item in enumerate(data['series']):
            yield str(i), item['name'], ids[item['axis']], matrix[:, 0], matrix[:, i + 1]


def _reason(data, x):
    if data.get('labels') or data.get('categorical_x'):
        return '分类 X 或分组均值没有连续顺序。'
    if data.get('options', {}).get('logx') and (x <= 0).any():
        return '对数横轴的 X 点必须为正。'
    if not np.isfinite(x).all() or len(x) < 2 or (x[1:] <= x[:-1]).any():
        return '需要至少两个严格递增的 X 点，不能重复或倒序。'
    return ''


def guide_info(data):
    if 'runs' in data:
        settings = data['settings']
        axes = {str(i): settings['axes'][str(i)]['title'] or ', '.join(
            data['names'][k] for k, axis in settings['assignments'].items() if axis == i)
            for i in sorted(set(settings['assignments'].values()))}
    else:
        ids = data.get('axis_ids', range(1, len(data['axes']) + 1))
        axes = {str(i): name for i, name in zip(ids, data['axes'])}
    curves = [dict(key=key, name=name, axis=axis, reason=_reason(data, x))
              for key, name, axis, x, _ in _curves(data)]
    return dict(axes=axes, curves=curves, dated=data['dated'], order='trend' if 'series' in data else data.get('order', 'frozen'))


def _finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def _validate(data, specs):
    if not isinstance(specs, dict) or specs.keys() - {'axes', 'averages'}:
        raise ValueError('工艺线或移动平均设置无效。')
    axes, averages = specs.get('axes', {}), specs.get('averages', {})
    if not isinstance(axes, dict) or not isinstance(averages, dict):
        raise ValueError('工艺线或移动平均设置无效。')
    if not axes and not averages:
        return {}
    info = guide_info(data)
    if axes.keys() - info['axes'].keys():
        raise ValueError('纵轴分配已变化，请重新确认工艺线。')
    if averages.keys() - {curve['key'] for curve in info['curves']}:
        raise ValueError('所选曲线已变化，请重新确认移动平均。')
    for axis, item in axes.items():
        if (not isinstance(item, dict) or item.keys() - {'target', 'lower', 'upper', 'band'}
                or type(item.get('band', False)) is not bool):
            raise ValueError(f'Y{axis} 工艺线设置无效。')
        numbers = [v for k, v in item.items() if k != 'band']
        if not numbers or not all(map(_finite, numbers)):
            raise ValueError(f'Y{axis} 工艺线须为有限数值。')
        if data.get('options', {}).get('logy') and min(numbers) <= 0:
            raise ValueError(f'Y{axis} 对数轴的工艺线须为正数。')
        low, high = item.get('lower'), item.get('upper')
        if low is not None and high is not None:
            if low >= high:
                raise ValueError(f'Y{axis} 工艺下限须小于工艺上限。')
        elif item.get('band'):
            raise ValueError(f'Y{axis} 区间色带需要同时填写工艺上下限。')
    for curve in info['curves']:
        key, name = curve['key'], curve['name']
        if key not in averages:
            continue
        if curve['reason']:
            raise ValueError(f"{name}：{curve['reason']}")
        item = averages[key]
        if (not isinstance(item, dict) or item.keys() - {'window', 'gap'}
                or type(item.get('window')) is not int or item['window'] < 2):
            raise ValueError(f'{name}：移动平均窗口须为至少 2 点的整数。')
        if 'gap' in item and (not data['dated'] or not _finite(item['gap']) or item['gap'] <= 0):
            raise ValueError(f'{name}：最大间隔仅用于日期时间轴，须为正数（分钟）。')
    return deepcopy(dict(axes=axes, averages=averages))


def _mean(data, x, y, item, name):
    window = item['window']
    if window > len(y):
        raise ValueError(f'{name}：移动平均窗口超过曲线点数（{len(y)}）。')
    if data.get('options', {}).get('logy') and (y <= 0).any():
        raise ValueError(f'{name}：对数轴移动平均需要正数曲线。')
    # No imputation or centering. A missing Y invalidates all windows containing it.
    result = pd.Series(y).rolling(window, min_periods=window).mean().to_numpy(copy=True)
    if 'gap' in item:
        # Matplotlib date numbers are days; time_trend stores Unix milliseconds.
        limit = item['gap'] * (1 / 1440 if 'runs' in data else 60000)
        # Allow only the rounding error of the two stored time coordinates.
        jumps = np.diff(x) > limit + np.spacing(np.abs(x[:-1])) + np.spacing(np.abs(x[1:]))
        index = np.arange(len(x))
        starts = np.maximum.accumulate(np.where(np.r_[True, jumps], index, 0))
        result[index - starts < window - 1] = np.nan
    valid = result[np.isfinite(result)]
    if not len(valid):
        raise ValueError(f'{name}：没有完整的 {window} 点连续窗口，请检查缺失、点数或时间间隔。')
    if np.isinf(result).any() or (data.get('options', {}).get('logy') and min(valid) <= 0):
        raise ValueError(f'{name}：移动平均超出可显示的数值范围。')
    return b64encode(result.astype('<f8', copy=False).tobytes()).decode('ascii')


def trend_colors(count):
    from matplotlib import colormaps

    colors = colormaps['turbo'](np.linspace(.08, .92, max(2, count)))
    colors[:, :3] *= .7
    return colors[:count]


def reference_colors(axis):
    # Keep physical Y colors stable when some slots (e.g. Y2) are unused.
    pairs = (('#0e700e', '#a13800'), ('#006c74', '#78509e'),
             ('#175ba9', '#ad2864'), ('#665d00', '#754536'))
    return pairs[(int(axis) - 1) % len(pairs)]


def interactive_guides(data):
    """Send renderer colors with the view, not as another archive setting."""
    from matplotlib.colors import to_hex

    return dict(data, guide_colors=[to_hex(c) for c in trend_colors(len(data['series']))],
                reference_colors={k: reference_colors(k) for k in data['line_guides']['axes']})


def with_guides(data, specs):
    """Never modify a saved result while calculating a draft."""
    clean = _validate(data, specs)
    updated = dict(data)
    updated.pop('line_guides', None)
    updated.pop('guide_means', None)
    if clean:
        updated['line_guides'] = clean
        averages = clean['averages']
        if averages:
            updated['guide_means'] = {key: _mean(data, x, y, averages[key], name)
                                      for key, name, _, x, y in _curves(data) if key in averages}
    return updated


def read_guides(data):
    """Reopen stored arrays as-is, without a worksheet or new smoothing pass."""
    try:
        specs = _validate(data, data['line_guides'])
        means = data.get('guide_means', {})
        if not specs or not isinstance(means, dict) or means.keys() != specs['averages'].keys():
            raise ValueError
        for key, _, _, x, _ in _curves(data):
            if key in means:
                y = _vector(means[key], len(x))
                if np.isinf(y).any() or not np.isfinite(y).any() or specs['averages'][key]['window'] > len(x):
                    raise ValueError
    except (KeyError, TypeError, ValueError, IndexError, OverflowError) as error:
        raise ValueError('无效的工艺线或移动平均数据。') from error


def draw_guides(data, axes, lines):
    """Called after styling original curves, before final axis bounds and legend."""
    specs = data.get('line_guides')
    if not specs:
        return
    for line, (key, _, axis, x, _) in zip(list(lines), _curves(data)):
        if key not in specs['averages']:
            continue
        item = specs['averages'][key]
        y = _vector(data['guide_means'][key], len(x))
        label = f"{line.get_label()} · MA({item['window']})"
        coords = x if 'runs' in data else line.get_xdata()
        average, = axes[axis].plot(coords, y, color=line.get_color(),
                                  linestyle='--', marker='o', markerfacecolor='white',
                                  markersize=4, linewidth=2, label=label)
        lines.append(average)
    for key, item in specs['axes'].items():
        ax = axes[int(key)]
        target, limit = reference_colors(key)
        if item.get('band'):
            ax.axhspan(item['lower'], item['upper'], color=target, alpha=.09, zorder=0)
        for kind, title in (('target', '目标'), ('lower', '工艺下限'), ('upper', '工艺上限')):
            if kind in item:
                value = item[kind]
                lines.append(ax.axhline(value, color=target if kind == 'target' else limit,
                                       linestyle='--' if kind == 'target' else ':', linewidth=1.5,
                                       label=f'Y{key} {title} {value}'))
        ax.autoscale_view(scalex=False)
