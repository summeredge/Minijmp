"""单变量时序异常标记。只按相邻观测推断，原始缺失断开所有区间。"""

from collections import deque
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import math
from numbers import Integral

import numpy as np
import pandas as pd

from industrial_time import numeric_like_frame, timestamps


@dataclass
class AnomalyResult:
    time: pd.DatetimeIndex
    raw: np.ndarray
    flags: np.ndarray
    markers: np.ndarray
    cleaned: np.ndarray | None
    filled: int
    rules: list[str]


def _number(value, label, *, minimum=None):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f'请填写有效的{label}。')
    if minimum is not None and value < minimum:
        raise ValueError(f'{label}不能小于 {minimum}。')
    return value


def _duration(value, label, *, positive=False):
    # 与时间差都使用纳秒整数，避免恰好等于阈值时受浮点舍入影响。
    minutes = _number(value, label, minimum=0)
    if minutes > np.iinfo(np.int64).max / 60e9:
        raise ValueError(f'{label}过长。')
    ticks = round(minutes * 60e9)
    if (positive or minutes) and ticks == 0:
        raise ValueError(f'{label}须大于零且不少于 1 纳秒。')
    return ticks


def _runs(mask):
    """返回连续 True 区间，含起点、不含终点。"""
    edges = np.flatnonzero(np.diff(mask, prepend=False, append=False))
    return edges[::2], edges[1::2]


def _compare_gap(a, b, limit):
    """将绝对差与阈值比较。仅在输入和减法的舍入误差内核对十进制边界。"""
    a, b = float(a), float(b)
    gap = abs(a - b)
    if limit and abs(gap - limit) <= math.ulp(a) + math.ulp(b) + math.ulp(limit):
        gap = abs(Decimal(str(a)) - Decimal(str(b)))
        limit = Decimal(str(limit))
    return (gap > limit) - (gap < limit)


def _spikes(t, y, amplitude, longest, tolerance):
    # 候选由一次跳变启动。未恢复时若又向同侧跳变，按反序逐一检查；
    # 穿过基线且超出容差不视为恢复。一次恢复不再次作为反向尖峰的起点。
    pending = {1: [], -1: []}
    ends = np.zeros(len(y), dtype=np.intp)
    for i, value in enumerate(y):
        if not np.isfinite(value) or (i and t[i] - t[i - 1] > longest):
            pending[1].clear()
            pending[-1].clear()
            continue
        if i == 0 or not np.isfinite(y[i - 1]):
            continue
        recovered = False
        for side, starts in pending.items():
            while starts:
                baseline = y[starts[-1] - 1]
                inside = _compare_gap(value, baseline, tolerance) <= 0
                if not inside and (value > baseline) == (side > 0):
                    break
                start = starts.pop()
                if inside and t[i] - t[start] <= longest:
                    ends[start] = i
                    recovered = True
        if not recovered and _compare_gap(value, y[i - 1], amplitude) >= 0:
            pending[1 if value > y[i - 1] else -1].append(i)
    return np.maximum.accumulate(ends) > np.arange(len(y))


def _segments(t, y, options, rules):
    lower, upper, zero = (options.get(key) for key in ('lower', 'upper', 'zero'))
    hits = np.zeros(len(y), dtype=bool)
    conditions = []
    if zero is not None:
        hits |= np.abs(y) <= _number(zero, '归零容差', minimum=0)
        conditions.append(f'绝对值 ≤ {zero}')
    if lower is not None:
        hits |= y < _number(lower, '下限')
        conditions.append(f'低于 {lower}')
    if upper is not None:
        hits |= y > _number(upper, '上限')
        conditions.append(f'高于 {upper}')
    if not conditions:
        raise ValueError('连续异常段至少填写归零容差、下限或上限中的一项。')
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('下限必须小于上限。')
    minimum = _duration(options.get('minutes'), '连续异常最短时长')
    before = _duration(options.get('before', 0), '向前扩展')
    after = _duration(options.get('after', 0), '向后扩展')
    gap = _duration(options.get('merge', 0), '合并间隔')
    detail = f'连续异常段：{" 或 ".join(conditions)}，至少 {options["minutes"]} 分钟'
    if before or after:
        detail += f'，向前扩展 {options.get("before", 0)} 分钟、向后扩展 {options.get("after", 0)} 分钟'
    if gap:
        detail += f'，原段间隔 ≤ {options["merge"]} 分钟时合并'
    rules.append(detail + '。')
    starts, stops = _runs(hits)
    keep = t[stops - 1] - t[starts] >= minimum
    core = np.zeros(len(y), dtype=bool)
    for start, stop in zip(starts[keep], stops[keep]):
        core[start:stop] = True
    if not (before or after or gap):
        return core, np.zeros_like(core)

    # 仅从达标的原段向两侧扩展/合并；不跨过缺失，也不连锁放大合并距离。
    rows = np.arange(len(y))
    prev = np.maximum.accumulate(np.where(core, rows, 0))
    nxt = np.minimum.accumulate(np.where(core, rows, len(y) - 1)[::-1])[::-1]
    missing = ~np.isfinite(y)
    block = missing.cumsum()
    left = core[prev] & (block[prev] == block)
    right = core[nxt] & (block[nxt] == block)
    extra = (left & (t - t[prev] <= after)) | (right & (t[nxt] - t <= before))
    extra |= left & right & (t[nxt] - t[prev] <= gap)
    return core, extra & ~core & ~missing


def _frozen(t, y, tolerance, minimum):
    # 检查整个区间的极差，而不是相邻差；单调队列避免长冻结段上重复扫描。
    lows, highs = deque(), deque()
    frozen = np.zeros(len(y), dtype=bool)
    start = written = 0
    for i, value in enumerate(y):
        if not np.isfinite(value):
            lows.clear()
            highs.clear()
            start = i + 1
            continue
        while lows and y[lows[-1]] >= value:
            lows.pop()
        while highs and y[highs[-1]] <= value:
            highs.pop()
        lows.append(i)
        highs.append(i)
        while _compare_gap(y[highs[0]], y[lows[0]], tolerance) > 0:
            start = min(lows[0], highs[0]) + 1
            if lows[0] < start:
                lows.popleft()
            if highs[0] < start:
                highs.popleft()
        if t[i] - t[start] >= minimum:
            frozen[max(written, start):i + 1] = True
            written = i + 1
    return frozen


def _interpolate(t, raw, flags, cleaned, limit):
    filled = 0
    starts, stops = _runs(flags)
    for start, right in zip(starts, stops):
        left = start - 1
        if left < 0 or right == len(raw) or not (np.isfinite(raw[left]) and np.isfinite(raw[right])):
            continue
        span = t[right] - t[left]
        if span <= limit:
            weight = (t[start:right] - t[left]) / span
            cleaned[start:right] = raw[left] * (1 - weight) + raw[right] * weight
            filled += right - start
    return int(filled)


def anomaly_measurements(frame):
    """候选列表和执行共用同一口径，避免将状态开关当作 0/1 测量值。"""
    def eligible(series):
        if pd.api.types.is_bool_dtype(series) or pd.api.types.is_complex_dtype(series):
            return False
        if pd.api.types.is_object_dtype(series):
            return not any(isinstance(x, (bool, np.bool_, complex, np.complexfloating)) for x in series)
        return True

    columns = [col for col in frame if eligible(frame[col])]
    numeric = numeric_like_frame(frame[columns])
    return numeric.select_dtypes(exclude=['bool', 'complex'])


def _check_integer_precision(source):
    """混合列一旦被转为浮点数，就无法再区分 2**53 和 2**53+1。"""
    message = '测量值超出可精确处理的整数范围。'
    if pd.api.types.is_integer_dtype(source):
        if ((source > 2**53) | (source < -(2**53))).any():
            raise ValueError(message)
    elif pd.api.types.is_object_dtype(source) or pd.api.types.is_string_dtype(source.dtype):
        for value in source:
            if isinstance(value, str):
                if len(value) < 16 and 'e' not in value.lower():
                    continue
                try:
                    value = Decimal(value)
                except InvalidOperation:
                    continue
            if isinstance(value, Integral) and abs(int(value)) > 2**53:
                raise ValueError(message)
            if isinstance(value, Decimal) and value.is_finite() and value.copy_abs() > 2**53:
                raise ValueError(message)


def detect_anomalies(frame, time_column, variable, options):
    """在原行序上计算。时间使用工作表既有解析约定；所有时长参数单位为分钟。"""
    time = timestamps(frame, time_column, keep_utc=True)
    if len(time) < 2 or time.hasnans or not time.is_monotonic_increasing or not time.is_unique:
        raise ValueError('需至少两个严格递增的有效时间戳，请先处理缺失、重复或乱序。')
    ticks = time.asi8
    unit = pd.Timedelta(1, unit=time.unit).value
    if (int(ticks[-1]) - int(ticks[0])) * unit > np.iinfo(np.int64).max:
        raise ValueError('时间跨度过长。')
    t = (ticks - ticks[0]) * unit
    if variable == time_column:
        raise ValueError('请选择独立的实数测量列。')
    _check_integer_precision(frame[variable])
    numeric = anomaly_measurements(frame[[variable]])
    if variable not in numeric:
        raise ValueError('请选择含有效数值的实数测量列。')
    y = numeric[variable].to_numpy(dtype=float, na_value=np.nan)
    reasons = {}
    rules = []
    if 'spike' in options:
        spike = options['spike']
        amp = _number(spike.get('amplitude'), '尖峰幅度', minimum=0)
        tolerance = _number(spike.get('tolerance'), '恢复容差', minimum=0)
        longest = _duration(spike.get('minutes'), '尖峰最长时长', positive=True)
        if amp <= tolerance:
            raise ValueError('尖峰幅度必须大于恢复容差。')
        reasons['尖峰'] = _spikes(t, y, amp, longest, tolerance)
        rules.append(f'尖峰：跳变 ≥ {amp}，{spike["minutes"]} 分钟内恢复，容差 ±{tolerance}。')
    if 'segment' in options:
        reasons['连续异常段'], reasons['扩展或合并'] = _segments(t, y, options['segment'], rules)
    if 'freeze' in options:
        freeze = options['freeze']
        tolerance = _number(freeze.get('tolerance'), '冻结容差', minimum=0)
        minimum = _duration(freeze.get('minutes'), '冻结最短时长', positive=True)
        reasons['疑似冻结'] = _frozen(t, y, tolerance, minimum)
        rules.append(f'疑似冻结：极差 ≤ {tolerance}，至少 {freeze["minutes"]} 分钟。')
    if not reasons:
        raise ValueError('请至少启用一条规则。')

    # 一行可同时触发多条规则；合并后一次性处理，不在其他规则的插值上继续判定。
    choices = ['']
    bits = np.zeros(len(y), dtype=np.uint8)
    for reason, mask in reasons.items():
        bits[mask] |= len(choices)
        choices += [f'{old}、{reason}' if old else reason for old in choices]
    flags = bits != 0
    markers = np.asarray(choices, dtype=object)[bits]
    markers[~np.isfinite(y)] = None
    mode = options.get('mode', 'mark')
    if mode not in ('mark', 'blank', 'interpolate'):
        raise ValueError('未知的异常处理方式。')
    cleaned, filled = None, 0
    if mode != 'mark':
        cleaned = y.copy()
        cleaned[flags] = np.nan
        if mode == 'interpolate':
            limit = _duration(options.get('limit'), '两端最大间隔', positive=True)
            filled = _interpolate(t, y, flags, cleaned, limit)
            rules.append(f'按时间线性插值：两侧有效点相距不超过 {options["limit"]} 分钟，'
                         f'已插值 {filled} 行，其余可疑点置空。')
        else:
            rules.append('可疑点置空。')
    else:
        rules.append('仅标记，不改动测量值。')
    return AnomalyResult(time, y, flags, markers, cleaned, filled, rules)
