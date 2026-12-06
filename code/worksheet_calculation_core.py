"""Worksheet computations shared by Tk, Web and MCP."""
import numpy as np
import pandas as pd
from scipy import stats

from df_combine import _extend


DISTRIBUTIONS = {
    '正态': ('normal', stats.norm, ('均值', '标准差'), ('0', '1')),
    '均匀': ('uniform', None, ('下限', '上限'), ('0', '1')),
    '二项': ('binomial', stats.binom, ('试验次数', '成功概率'), ('10', '0.5')),
    '泊松': ('poisson', stats.poisson, ('平均发生次数',), ('1',)),
}
OPERATIONS = {
    '概率密度 / 质量（PDF / PMF）': 'density',
    '累积概率（CDF）': 'cdf',
    '逆累积概率（逆 CDF）': 'ppf',
}


def unstack_columns(values, groups):
    if len(values) != len(groups) or not len(values):
        raise ValueError('数据列和分组列必须具有相同的非零行数。')
    codes, labels = pd.factorize(groups, sort=False, use_na_sentinel=False)
    positions = pd.Series(codes).groupby(codes, sort=False).indices
    height = max(map(len, positions.values()))
    columns = {}
    for code, rows in positions.items():
        label = labels[code]
        base = '（缺失）' if pd.isna(label) else str(label) or '（空文本）'
        name = base
        suffix = 2
        while name in columns:
            name = f'{base} ({suffix})'
            suffix += 1
        columns[name] = _extend(values.iloc[rows], height)
    return pd.DataFrame(columns)


def sample_rows(data, count, seed=None, replace=False):
    if seed is not None and seed < 0:
        raise ValueError('随机种子须为非负整数。')
    if count < 1 or data.empty:
        raise ValueError('样本量必须为正整数，且源列须有数据行。')
    if not replace and count > len(data):
        raise ValueError('无放回抽样的样本量不能大于可用行数。')
    rows = np.random.default_rng(seed).choice(len(data), size=count, replace=replace)
    return data.iloc[rows].reset_index(drop=True)


def distribution_parameters(distribution, fields):
    spec = next((spec for spec in DISTRIBUTIONS.values() if spec[0] == distribution), None)
    if spec is None or len(fields) < len(spec[2]):
        raise ValueError('请选择分布并输入全部分布参数。')
    pars = tuple((int if distribution == 'binomial' and index == 0 else float)(value)
                 for index, value in enumerate(fields[:len(spec[2])]))
    if not all(np.isfinite(pars)):
        raise ValueError('分布参数必须为有限值。')
    if distribution == 'normal' and pars[1] <= 0:
        raise ValueError('标准差必须大于 0。')
    if distribution == 'uniform' and pars[1] <= pars[0]:
        raise ValueError('上限必须大于下限。')
    if distribution == 'binomial' and (pars[0] < 0 or not 0 <= pars[1] <= 1):
        raise ValueError('试验次数须为非负整数，成功概率须在 0 至 1 之间。')
    if distribution == 'poisson' and pars[0] < 0:
        raise ValueError('平均发生次数必须非负。')
    return pars


def random_values(distribution, parameters, count, seed=None):
    if seed is not None and seed < 0:
        raise ValueError('随机种子须为非负整数。')
    if count < 1:
        raise ValueError('样本量必须为正整数。')
    rng = np.random.default_rng(seed)
    return getattr(rng, distribution)(*parameters, size=count)


def distribution_values(distribution, parameters, operation, values):
    rv = next((spec[1] for spec in DISTRIBUTIONS.values() if spec[0] == distribution), None)
    if rv is None or operation not in OPERATIONS.values():
        raise ValueError('请选择支持的概率分布和计算方式。')
    values = np.asarray(values, dtype=float)
    if operation == 'ppf' and np.any((values < 0) | (values > 1)):
        raise ValueError('逆累积概率输入必须在 0 至 1 之间。')
    method = ('pdf' if distribution == 'normal' else 'pmf') if operation == 'density' else operation
    return getattr(rv, method)(values, *parameters)


def probability_input(value):
    if not isinstance(value, pd.Series):
        return [float(value)]
    if (pd.api.types.is_datetime64_any_dtype(value.dtype) or
            pd.api.types.is_timedelta64_dtype(value.dtype) or
            pd.api.types.is_complex_dtype(value.dtype)):
        raise ValueError('请输入实数列。')
    return pd.to_numeric(value, errors='raise').to_numpy(dtype=float, na_value=np.nan)


def append_probability_column(frame, name, values, *, broadcast):
    if name in frame.columns:
        raise ValueError(f'列“{name}”已存在，请输入新的列名。')
    updated = frame.copy(deep=False)
    if broadcast and not len(frame):
        updated = updated.reindex(range(1))
    updated.insert(len(updated.columns), name, values[0] if broadcast else values)
    return updated
