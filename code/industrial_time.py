"""由 TimePrep core/loader.py、resample.py、processor.py 适配的工作表时序处理。"""

from __future__ import annotations

from dataclasses import dataclass, field
from numbers import Number

import numpy as np
import pandas as pd
from pandas.tseries.frequencies import to_offset
from pandas.tseries.offsets import Tick
from industrial_filter import NONE, filter_column, finite_numeric
from worksheet_core import import_limits

PRESET_RULES = ("30s", "1min", "5min", "15min", "1h", "1D", "1W", "1ME")
AGGREGATIONS = ("mean", "sum", "count", "max", "min", "std", "first", "last")
STATUS_AGGREGATIONS = ("first", "last", "count")
INTEGER_AGGREGATIONS = ("first", "last", "min", "max", "sum")
TIME_COLUMN_CANDIDATES = (
    "time", "timestamp", "date", "datetime", "时间", "时间戳", "日期", "日期时间", "采集时间",
)

# 至少四分之三的非空值可转为数字，允许少量 PI/DCS 质量字符串。
NUMERIC_LIKE_MIN_RATIO = 0.75


def _blank_values(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return series.isna()
    return series.isna() | series.astype("string").str.strip().eq("").fillna(False)


def numeric_like_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """返回可处理的 numeric-like 列，并将不可转换值变为 NaN。"""
    converted = {}
    for column in frame.columns:
        series = frame[column]
        if (isinstance(series.dtype, pd.CategoricalDtype)
                or pd.api.types.is_datetime64_any_dtype(series)
                or pd.api.types.is_timedelta64_dtype(series)):
            continue
        try:
            numeric = finite_numeric(series)
        except (TypeError, ValueError):
            continue
        non_empty = ~_blank_values(series)
        if non_empty.any() and numeric[non_empty].notna().mean() >= NUMERIC_LIKE_MIN_RATIO:
            converted[column] = numeric
    return pd.DataFrame(converted, index=frame.index)


def normalize_rule(rule: str | None) -> str | None:
    """校验并规范化周期字符串；空字符串/None 表示不重采样。"""
    if rule is None:
        return None
    text = str(rule).strip()
    if not text or text.lower() in ("none", "不重采样", "原始"):
        return None
    try:
        if to_offset(text).n <= 0:
            raise ValueError(text)
    except ValueError as exc:
        raise ValueError(f"重采样周期必须为有效的正周期：{text}（示例：30s、5min、1h）") from exc
    return text


def _check_output_shape(rows, columns):
    try:
        import_limits.check_shape(rows, columns)
    except ValueError as exc:
        raise ValueError(
            "时序处理结果过大：请增大采样周期、缩短时间范围或减少输出列。"
            f"{exc}"
        ) from exc


def _sum_without_integer_overflow(groups, frame, integers):
    exact = {}
    max_group_size = int(groups.size().max()) if integers else 0
    for column, dtype in integers.items():
        values = frame[column]
        present = values.dropna()
        if present.empty:
            continue
        limits = np.iinfo(dtype.numpy_dtype)
        if (int(present.min()) * max_group_size >= limits.min
                and int(present.max()) * max_group_size <= limits.max):
            continue
        totals = {}
        for label, positions in groups.indices.items():
            valid = values.iloc[positions].dropna()
            if not valid.empty:
                total = sum(map(int, valid))
                if not limits.min <= total <= limits.max:
                    raise ValueError(f"列 {column} 在区间 {label} 的整数求和超出 {dtype} 范围")
                totals[label] = total
        exact[column] = totals
    regular = [column for column in frame if column not in exact]
    result = groups[regular].sum(min_count=1)
    for column, totals in exact.items():
        result[column] = pd.array([totals.get(label, pd.NA) for label in result.index],
                                  dtype=integers[column])
    return result.reindex(columns=frame.columns) if exact else result


def resample(frame: pd.DataFrame, rule: str, aggregation: str = "mean",
             *, output_columns: int) -> pd.DataFrame:
    if frame.empty:
        raise ValueError("没有可用于重采样的列")
    if aggregation not in AGGREGATIONS:
        raise ValueError("请选择有效的聚合方式")
    offset = to_offset(rule)
    if isinstance(offset, Tick):
        first, last = frame.index[0], frame.index[-1]
        # pandas 的定长网格以首日午夜为原点。用 Python 整数计算，避免长跨度溢出。
        unit_ns = pd.Timedelta(1, unit=frame.index.unit).value
        if offset.nanos % unit_ns:
            raise ValueError(f"采样周期 {rule} 与时间索引精度 {frame.index.unit} 不兼容，请选择该精度的整数倍")
        origin = int(first.normalize().asm8.view("i8"))
        first_bin, last_bin = (
            (int(ts.asm8.view("i8")) - origin) * unit_ns // offset.nanos
            for ts in (first, last)
        )
        _check_output_shape(last_bin - first_bin + 1, output_columns)
    integers = {}
    if aggregation in INTEGER_AGGREGATIONS:
        for column, dtype in frame.dtypes.items():
            if pd.api.types.is_integer_dtype(dtype):
                integers[column] = pd.UInt64Dtype() if dtype.kind == "u" else pd.Int64Dtype()
    if integers:
        frame = frame.astype(integers)
    groups = frame.resample(rule)
    # 日历周期由 pandas 确定网格，聚合前使用实际分组数量。
    _check_output_shape(groups.ngroups, output_columns)
    if aggregation == "sum":
        return _sum_without_integer_overflow(groups, frame, integers)
    if aggregation == "count":
        return groups.count().where(groups.size().ne(0), axis=0)
    return groups.agg(aggregation)


def to_datetime(values: pd.Series, *, keep_utc=False) -> pd.Series:
    """按 TimePrep 的混合格式解析。带时区的时间统一为 UTC。"""
    numeric = pd.api.types.is_numeric_dtype(values) and values.notna().any()
    if pd.api.types.is_object_dtype(values) or isinstance(values.dtype, pd.CategoricalDtype):
        numeric = any(isinstance(value, (Number, np.bool_)) for value in values.dropna())
    if numeric:
        raise ValueError("时间列含数值时间戳，请先明确单位并转换为日期时间")
    try:
        parsed = pd.to_datetime(values, errors="coerce", format="mixed")
    except ValueError:
        parsed = None
    if parsed is None or parsed.dtype == object:
        valid = values.map(lambda value: pd.to_datetime(value, errors="coerce", format="mixed")).dropna()
        aware = {value.tzinfo is not None for value in valid}
        if len(aware) > 1:
            raise ValueError("时间列混用了带时区和无时区的时间，请先统一时间口径")
        parsed = pd.to_datetime(values, errors="coerce", format="mixed", utc=True in aware)
    if isinstance(parsed.dtype, pd.DatetimeTZDtype):
        parsed = parsed.dt.tz_convert("UTC")
        if not keep_utc:
            parsed = parsed.dt.tz_localize(None)
    return parsed


def detect_time_column(frame: pd.DataFrame):
    for column in frame.columns:
        if str(column).strip().lower() in TIME_COLUMN_CANDIDATES:
            return column
    for column in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[column]):
            return column
    if len(frame.columns):
        first = frame.columns[0]
        if not pd.api.types.is_numeric_dtype(frame[first]) and len(frame):
            try:
                if to_datetime(frame[first]).notna().mean() >= 0.8:
                    return first
            except ValueError:
                # 让检查对话框显示解析错误，仍可手动切换时间列。
                return first
    return None


def timestamps(frame: pd.DataFrame, column, *, keep_utc=False) -> pd.DatetimeIndex:
    if not frame.columns.is_unique:
        raise ValueError("请先为重复列名重命名")
    values = pd.Series(frame.index) if column is None else frame[column]
    return pd.DatetimeIndex(to_datetime(values, keep_utc=keep_utc))


def inspect_time(index: pd.DatetimeIndex) -> list[str]:
    valid = index.dropna()
    unique = valid.unique().sort_values()
    intervals = unique[1:] - unique[:-1]
    counts = pd.Series(intervals).value_counts()
    summary = [
        f"有效时间戳 {len(valid)}，无效 {len(index) - len(valid)}，重复 {len(valid) - len(unique)}（不含首次出现）",
        f"乱序：{'有' if not valid.is_monotonic_increasing else '无'}",
    ]
    if len(unique):
        summary.append(f"起止时间：{unique[0]} ～ {unique[-1]}")
    if counts.empty:
        return summary + ["至少需要两个不同的时间戳才能计算采样间隔"]
    typical = counts[counts == counts.max()].index.min()
    summary.append(f"典型采样周期：{typical}（最常见的正间隔，并列取较短者）")
    summary.append(f"间隔分布（共 {len(counts)} 种，最多列出 10 种）：")
    summary.extend(f"  {delta} × {count}" for delta, count in counts.head(10).items())
    gaps = (intervals > typical).nonzero()[0]
    summary.append(f"时间缺口：{len(gaps)} 处超过典型周期（最多列出 10 处）")
    summary.extend(f"  {unique[i]} ～ {unique[i + 1]}，间隔 {intervals[i]}" for i in gaps[:10])
    return summary


def inspect_quality(frame: pd.DataFrame, numeric: pd.DataFrame) -> list[str]:
    summary = []
    for column in frame:
        values = frame[column]
        blank = _blank_values(values)
        if column in numeric:
            bad = int((~blank & numeric[column].isna()).sum())
            if blank.any() or bad:
                summary.append(f"{column}：缺失或空白 {blank.sum()}，不可转数值或非有限 {bad}")
        else:
            quality = values.astype("string").str.strip().str.lower().isin(("bad", "scan off")).sum()
            if blank.any() or quality:
                summary.append(f"{column}：缺失或空白 {blank.sum()}，Bad / Scan Off {quality}")
    return summary


@dataclass
class VariableConfig:
    enabled: bool = False
    method: str = NONE
    params: dict = field(default_factory=dict)


@dataclass
class ProcessConfig:
    resample_rule: str = ""
    variables: dict = field(default_factory=dict)
    aggregation: str = "mean"


@dataclass
class ProcessResult:
    frame: pd.DataFrame
    messages: list[str]
    pairs: dict


def process_data(source: pd.DataFrame, time_column, config: ProcessConfig) -> ProcessResult:
    index = timestamps(source, time_column)
    valid = index.notna()
    if not valid.any():
        raise ValueError("所选时间列没有有效时间戳")
    frame = source.loc[valid].drop(columns=[] if time_column is None else [time_column])
    frame.index = index[valid]
    frame = frame.sort_index(kind="stable")
    numeric = numeric_like_frame(frame)
    messages = [f"无效时间戳：{(~valid).sum()} 行，未写入结果"]
    messages.extend(inspect_quality(frame, numeric))
    rule = normalize_rule(config.resample_rule)
    columns = numeric.columns if rule and config.aggregation not in STATUS_AGGREGATIONS else frame.columns
    filtering = {
        column: cfg for column, cfg in config.variables.items()
        if column in numeric and cfg.enabled and cfg.method != NONE
    }
    output_columns = 1 + len(columns) + len(filtering)
    if rule:
        ignored = [str(column) for column in frame if column not in columns]
        if ignored:
            messages.append("重采样忽略非数值列：" + "、".join(ignored))
        data = numeric
        if config.aggregation in STATUS_AGGREGATIONS:
            data = frame.copy(deep=False)
            for column in data:
                if column in numeric:
                    data[column] = numeric[column]
                else:
                    # 状态文本保留，数值无穷仍按缺失处理。
                    values = data[column]
                    invalid = _blank_values(values)
                    if not isinstance(values.dtype, pd.CategoricalDtype):
                        invalid |= np.isinf(pd.to_numeric(values, errors="coerce"))
                    data[column] = values.mask(invalid)
        frame = resample(data, rule, config.aggregation, output_columns=output_columns)
    else:
        _check_output_shape(len(frame), output_columns)
    messages.insert(0, f"行数：{len(source)} → {len(frame)}")
    used = set(source.columns)

    def unique_name(base):
        name = base
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        used.add(name)
        return name

    name = time_column if time_column is not None else unique_name(source.index.name or "时间")
    output = {name: frame.index}
    pairs = {}
    for column in frame:
        cfg = filtering.get(column)
        if cfg is None:
            output[column] = frame[column].array
            continue
        raw = finite_numeric(frame[column]) if rule else numeric[column]
        try:
            filtered = filter_column(raw, cfg.method, cfg.params)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{column}：{exc}") from exc
        if raw.notna().sum() < 4:
            messages.append(f"{column}：有效数据少于 4 个，保留滤波前数值")
        raw_name, filtered_name = unique_name(f"{column}_raw"), unique_name(f"{column}_filtered")
        output[raw_name], output[filtered_name] = raw.array, filtered.array
        pairs[column] = (raw_name, filtered_name)
    return ProcessResult(pd.DataFrame(output), messages, pairs)
