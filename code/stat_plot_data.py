"""统计图形的共享数据准备和茎叶表示。"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, localcontext
from textwrap import wrap

import numpy as np
import pandas as pd
from scipy import stats


def stem_leaf(values, exponent='自动'):
    """十进制叶单位；朝零截断，负零茎保留符号。"""
    numbers = sorted(Decimal(str(v)) for v in values)
    if not numbers:
        raise ValueError('没有可用的有限观测。')
    maximum = max(abs(v) for v in numbers)
    power = maximum.adjusted() - 1 if exponent == '自动' and maximum else 0
    if exponent != '自动':
        power = int(exponent)
    if not -308 <= power <= 308:
        raise ValueError('叶单位指数应在 -308 到 308 之间。')
    unit = Decimal(10) ** power
    rows = defaultdict(list)
    with localcontext() as context:
        context.prec = max(640, max(len(v.as_tuple().digits) for v in numbers) + 620)
        scaled = [int(v / unit) for v in numbers]
    if max(scaled) - min(scaled) > 1000:
        raise ValueError('数值范围过大，请增大叶单位指数。')
    for value, integer in zip(numbers, scaled):
        stem, leaf = divmod(abs(integer), 10)
        key = ('-' if value < 0 else '') + str(stem)
        rows[key].append(str(leaf))
    lines = [f'茎叶图；样本数 N = {len(numbers)}；叶单位 = {unit}',
             '叶单位 = 10^指数；朝零截断，未四舍五入；原值与显示值相差小于一个叶单位。',
             '读法：-1 | 2 表示 -12 × 叶单位；-0 | 2 表示 -2 × 叶单位。',
             '负茎整行均为负数；续行保留相同的茎。']
    for stem, leaves in rows.items():
        lines.extend(f'{stem:>5} | {part}' for part in wrap(' '.join(leaves), width=100))
    return '\n'.join(lines)


def prepare_stat_plot(df, cols, kind, group=None):
    if kind == 'stem':
        try:
            values = [Decimal(str(v)) for v in df[cols[0]] if not pd.isna(v)]
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError('所选列包含非数值数据，请先检查数据。') from None
        values = [v for v in values if v.is_finite()]
        if not values:
            raise ValueError('没有可用的有限观测。')
        return cols, [(str(cols[0]), values)], None
    try:
        data = df[cols].apply(pd.to_numeric, errors='raise').astype(float)
    except (ValueError, TypeError):
        raise ValueError('所选列包含非数值数据，请先检查数据。') from None
    data = data.replace([np.inf, -np.inf], np.nan).reset_index(drop=True)
    labels = df[group].reset_index(drop=True) if group else None
    groups = []
    if kind in ('bubble', 'marginal'):
        valid = data.notna().all(axis=1)
        if group:
            valid &= labels.notna()
        data = data.loc[valid]
        if data.empty:
            raise ValueError('没有完整配对的有限观测。')
        if kind == 'bubble' and (data.iloc[:, 2].lt(0).any() or not data.iloc[:, 2].gt(0).any()):
            raise ValueError('气泡面积必须非负，且至少有一个正值；零面积不显示。')
        if group:
            labels = labels.loc[valid]
        return cols, data, labels
    for col in cols:
        valid = data[col].notna()
        if group:
            valid &= labels.notna()
            if not valid.any():
                raise ValueError('每个数值列至少需要一个带分类的有限观测。')
            for key in pd.unique(labels[valid]):
                values = data.loc[valid & labels.eq(key), col].to_numpy()
                groups.append((f'{col} / {key}', values))
        else:
            groups.append((str(col), data.loc[valid, col].to_numpy()))
    if not groups or any(len(v) == 0 for _, v in groups):
        raise ValueError('每个数值列至少需要一个有限观测。')
    if len({label for label, _ in groups}) != len(groups):
        raise ValueError('分类组合的显示名称重复，请统一分类值类型或重命名数值列。')
    return cols, groups, None


def mean_interval(values, confidence):
    half = stats.t.ppf((1 + confidence) / 2, len(values) - 1) * stats.sem(values)
    mean = np.mean(values)
    return mean - half, mean + half
