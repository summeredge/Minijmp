"""安全的 MiniJMP 工程和 Excel 文件读写。"""
import io
import json
import math
import os
import posixpath
import re
import tempfile
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from numbers import Number
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import pandas as pd
import numpy as np

from worksheet_core import import_limits
from project_results import needs_v6_figures, read_results, write_results


def valid_sheet_name(name):
    return (isinstance(name, str) and bool(name.strip()) and len(name) <= 80
            and name == name.strip() and name != 'meta'
            and not any(ord(c) < 32 or c in '[]:*?/\\' for c in name))


def unique_sheet_name(name, names):
    base = ''.join(c for c in str(name) if ord(c) >= 32 and c not in '[]:*?/\\').strip()[:70]
    if not base or base == 'meta':
        base = '工作表'
    candidate, number = base, 2
    while candidate in names:
        candidate = f'{base} ({number})'
        number += 1
    return candidate


_LEGACY_PROJECT = '旧版工程使用不安全的 pickle 格式，当前版本禁止直接打开'
_LEGACY_TABLE = '旧版 pickle 单表格式不安全，当前版本禁止打开或保存'
_NUMPY_DTYPES = {f'{kind}{bits}' for kind in ('int', 'uint', 'float')
                 for bits in (8, 16, 32, 64)} | {'bool', 'object', 'str'}
_PANDAS_DTYPES = _NUMPY_DTYPES | {
    'Int8', 'Int16', 'Int32', 'Int64', 'UInt8', 'UInt16', 'UInt32', 'UInt64',
    'Float32', 'Float64', 'boolean', 'string', 'category'}
_NUMPY_SCALARS = {dtype.__name__: dtype for dtype in (
    np.bool_, np.int8, np.int16, np.int32, np.int64, np.uint8, np.uint16,
    np.uint32, np.uint64, np.float16, np.float32, np.float64, np.str_)}
MAX_INDEX_BYTES = 256 * 1024**2
# Small index copies stay in the manifest so ordinary MultiIndex projects keep
# their existing version and remain readable by older readers. The cumulative
# budget bounds the index portion before the complete manifest is measured.
INLINE_INDEX_BYTES = 1024**2
INLINE_INDEX_BUDGET = 8 * 1024**2


def _safe_dtype(dtype):
    return (isinstance(dtype, str) and (dtype in _PANDAS_DTYPES
            or re.fullmatch(r'(?:datetime64|timedelta64)\[(?:s|ms|us|ns)(?:, [A-Za-z0-9_./+:-]+)?\]', dtype)))


def _index_meta_required(index):
    """Whether older readers cannot rebuild this MultiIndex from Parquet alone.

    v1–v3 readers ignore the explicit level copy, so archives that depend on it
    (datetime levels, or integer levels with missing codes that Arrow stores as
    nullable columns and reads back as float) must be labelled v4.
    """
    for level, code in zip(index.levels, index.codes):
        if isinstance(level, pd.DatetimeIndex):
            return True
        if (pd.api.types.is_integer_dtype(level.dtype) or pd.api.types.is_bool_dtype(level.dtype)) \
                and (code < 0).any():
            return True
    return False


def _single_index_needs_v4(index):
    """A single nullable integer index also reads back as float in v1–v3."""
    return (pd.api.types.is_integer_dtype(index.dtype) and index.hasnans)


def _encode_json(value):
    """Encode only supported data, retaining tuple and mapping-key types."""
    if isinstance(value, np.generic):
        name = type(value).__name__
        if name not in _NUMPY_SCALARS:
            raise ValueError(f'工程包含无法安全保存的元数据类型：{name}')
        return {'$numpy': [name, _encode_json(value.item())]}
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        return [_encode_json(item) for item in value]
    if type(value) is tuple:
        return {'$tuple': [_encode_json(item) for item in value]}
    if isinstance(value, pd.Timestamp):
        # An ISO offset alone loses DST rules; an ISO fraction alone can also
        # hide the declared scalar unit (e.g. a whole second stored as ns).
        zone = getattr(value.tz, 'key', None) or getattr(value.tz, 'zone', None)
        if value.tz is not None and not zone and value.tz.utcoffset(None) is None:
            raise ValueError('无法无损保存未命名的动态时区')
        return {'$timestamp': [value.isoformat(), value.unit, zone]}
    if isinstance(value, pd.Timedelta):
        return {'$timedelta': [int(value.asm8.view('i8')), value.unit]}
    if type(value) is dict:
        return {'$map': [[_encode_json(key), _encode_json(item)]
                         for key, item in value.items()]}
    raise ValueError(f'工程包含无法安全保存的元数据类型：{type(value).__name__}')


def _decode_json(value):
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        return [_decode_json(item) for item in value]
    if type(value) is dict and set(value) == {'$numpy'}:
        parts = value['$numpy']
        if (type(parts) is not list or len(parts) != 2 or not isinstance(parts[0], str)
                or parts[0] not in _NUMPY_SCALARS):
            raise ValueError('无效的数值元数据')
        item = _decode_json(parts[1])
        if type(item) not in (bool, int, float, str):
            raise ValueError('无效的数值元数据')
        return _NUMPY_SCALARS[parts[0]](item)
    if type(value) is dict and set(value) == {'$tuple'} and type(value['$tuple']) is list:
        return tuple(_decode_json(item) for item in value['$tuple'])
    if type(value) is dict and set(value) == {'$timestamp'}:
        parts = value['$timestamp']
        try:
            if isinstance(parts, str):  # Earlier v4 archives used only ISO text.
                return pd.Timestamp(parts)
            if (type(parts) is not list or len(parts) != 3 or not isinstance(parts[0], str)
                    or parts[1] not in ('s', 'ms', 'us', 'ns')):
                raise ValueError
            stamp = pd.Timestamp(parts[0]).as_unit(parts[1], round_ok=False)
            return stamp if parts[2] is None else stamp.tz_convert(ZoneInfo(parts[2]))
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise ValueError('无效的时间戳元数据') from exc
    if type(value) is dict and set(value) == {'$timedelta'}:
        parts = value['$timedelta']
        try:
            if isinstance(parts, str):
                return pd.Timedelta(parts)
            if (type(parts) is not list or len(parts) != 2 or type(parts[0]) is not int
                    or parts[1] not in ('s', 'ms', 'us', 'ns')):
                raise ValueError
            return pd.Timedelta(parts[0], unit=parts[1]).as_unit(parts[1], round_ok=False)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError('无效的时间差元数据') from exc
    if type(value) is dict and set(value) == {'$map'} and type(value['$map']) is list:
        result = {}
        for pair in value['$map']:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError('无效的工程元数据')
            key, item = _decode_json(pair[0]), _decode_json(pair[1])
            try:
                if key in result:
                    raise ValueError('重复的工程元数据键')
                result[key] = item
            except TypeError as error:
                raise ValueError('无效的工程元数据键') from error
        return result
    raise ValueError('无效或不支持的工程元数据')


def _column_info(columns):
    if isinstance(columns, pd.MultiIndex):
        levels = [{'dtype': str(level.dtype),
                   'values': _encode_json([level[i] for i in range(len(level))])}
                  for level in columns.levels]
        if not all(_safe_dtype(item['dtype']) for item in levels):
            raise ValueError('不支持安全保存此列索引类型：MultiIndex')
        return {'kind': 'multi', 'levels': levels,
                'codes': [list(map(int, code)) for code in columns.codes],
                'names': _encode_json(list(columns.names))}
    if isinstance(columns, pd.RangeIndex):
        return {'kind': 'range', 'start': columns.start, 'stop': columns.stop,
                'step': columns.step, 'name': _encode_json(columns.name)}
    if type(columns) is pd.Index and _safe_dtype(str(columns.dtype)):
        return {'kind': 'index', 'values': _encode_json(columns.tolist()),
                'dtype': str(columns.dtype), 'name': _encode_json(columns.name)}
    raise ValueError(f'不支持安全保存此列索引类型：{type(columns).__name__}')


def _restore_columns(info):
    if not isinstance(info, dict):
        raise ValueError('无效的列索引')
    if info.get('kind') == 'range':
        if any(type(info.get(key)) is not int for key in ('start', 'stop', 'step')):
            raise ValueError('无效的列索引范围')
        return pd.RangeIndex(info['start'], info['stop'], info['step'],
                             name=_decode_json(info.get('name')))
    if info.get('kind') == 'multi':
        if set(info) == {'kind', 'levels', 'codes', 'names'}:
            levels = [pd.Index(_decode_json(item['values']), dtype=item['dtype'],
                               tupleize_cols=False) for item in info['levels']]
            return pd.MultiIndex(levels=levels, codes=info['codes'],
                                 names=_decode_json(info['names']), verify_integrity=True)
        return pd.MultiIndex.from_tuples(_decode_json(info['values']),
                                         names=_decode_json(info['names']))
    if info.get('kind') == 'index' and _safe_dtype(info.get('dtype')):
        return pd.Index(_decode_json(info['values']), dtype=info['dtype'],
                        name=_decode_json(info.get('name')), tupleize_cols=False)
    raise ValueError('无效或不支持的列索引')


_OBJECT_NULLS = {'none': None, 'nan': float('nan'), 'na': pd.NA, 'nat': pd.NaT,
                 'float16': np.float16('nan'), 'float32': np.float32('nan'),
                 'float64': np.float64('nan')}
_MIXED_SCALARS = {bool, int, float, str, tuple, pd.Timestamp, pd.Timedelta, *_NUMPY_SCALARS.values()}


def _encode_mixed_cell(value):
    # Keep JSON scalars as scalars. A float tag handles infinities, while
    # missing values remain Parquet nulls with their original type in object_nulls.
    native = value.item() if isinstance(value, np.generic) else value
    if type(native) is float and math.isinf(native):
        name = type(value).__name__
        payload = {'$inf': [name, 1 if native > 0 else -1]}
    else:
        payload = _encode_json(value)
    return json.dumps(payload, allow_nan=False, separators=(',', ':'))


def _decode_mixed_cell(value):
    if pd.isna(value):
        return None
    error = ValueError('无效的混合类型单元格')
    try:
        payload = json.loads(value)
    except (ValueError, TypeError) as exc:
        raise error from exc
    if type(payload) in (bool, int, str) or (type(payload) is float and math.isfinite(payload)):
        return payload
    if type(payload) is dict and set(payload) in ({'$numpy'}, {'$inf'}):
        tag, parts = next(iter(payload.items()))
        if not isinstance(parts, list) or len(parts) != 2 or not isinstance(parts[0], str):
            raise error
        name, item = parts
        scalar = _NUMPY_SCALARS.get(name)
        if tag == '$inf':
            if (name not in ('float', 'float16', 'float32', 'float64')
                    or type(item) is not int or item not in (-1, 1)):
                raise error
            number = math.copysign(math.inf, item)
            return number if name == 'float' else scalar(number)
        if scalar is not None and type(item) in (bool, int, float, str):
            try:
                decoded = scalar(item)
                if _encode_json(decoded) == payload and type(decoded.item()) is type(item):
                    return decoded
            except (ValueError, TypeError, OverflowError) as exc:
                raise error from exc
    if type(payload) is dict and set(payload) in ({'$tuple'}, {'$timestamp'}, {'$timedelta'}):
        # Reuse the same typed v4 encoding for copied indexes and mixed
        # date/text worksheet cells.
        try:
            return _decode_json(payload)
        except ValueError as exc:
            raise error from exc
    raise error


def _read_frame(content, columns, attrs, pandas_metadata, object_nulls, *, version=1, index_meta=None):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if len(content) < 12 or content[:4] != b'PAR1' or content[-4:] != b'PAR1':
        raise ValueError('工作表 Parquet 文件无效')
    footer_size = int.from_bytes(content[-8:-4], 'little')
    if footer_size > len(content) - 12:
        raise ValueError('工作表 Parquet 文件已损坏')
    # Even read_metadata can invoke an Arrow extension decoder; check the raw footer first.
    if b'ARROW:schema' in content[-8-footer_size:-8]:
        raise ValueError('不支持包含 Arrow 扩展类型的工作表')
    source = io.BytesIO(content)
    parquet_info = pq.read_metadata(source)
    # Physical Parquet columns include stored index levels. Count workbook
    # cells from the restored logical shape, below the serialization boundary.
    import_limits.check_shape(parquet_info.num_rows, parquet_info.num_columns, cells=0)
    if sum(parquet_info.row_group(i).total_byte_size for i in range(parquet_info.num_row_groups)) > import_limits.MAX_EXPANDED_BYTES:
        raise ValueError('工作表超过 512 MiB 解压上限，请拆分后重试。')
    metadata = parquet_info.metadata or {}
    # Arrow's serialized schema may invoke registered Python extension types.
    if metadata:
        raise ValueError('不支持包含 Arrow 扩展类型的工作表')
    if not isinstance(pandas_metadata, dict):
        raise ValueError('无效的工作表类型信息')
    categories = pandas_metadata.get('minijmp_categories', [])
    if not isinstance(categories, list):
        raise ValueError('无效的分类列信息')
    mixed_columns = pandas_metadata.get('minijmp_mixed_columns', [])
    if (not isinstance(mixed_columns, list)
            or any(type(position) is not int for position in mixed_columns)
            or len(set(mixed_columns)) != len(mixed_columns)
            or ('minijmp_mixed_columns' in pandas_metadata and (version < 2 or not mixed_columns))):
        raise ValueError('无效的混合类型列信息')
    column_metadata = pandas_metadata.get('columns')
    column_indexes = pandas_metadata.get('column_indexes')
    if (not isinstance(column_metadata, list) or not isinstance(column_indexes, list)
            or len(column_indexes) > 1
            or any(not isinstance(c, dict) or not _safe_dtype(c.get('numpy_type'))
                   for c in column_metadata)
            or any(not isinstance(c, dict) or c.get('pandas_type') not in ('unicode', 'string')
                   or c.get('numpy_type') not in ('str', 'object')
                   for c in column_indexes)):
        raise ValueError('工作表包含不支持的数据类型')
    index_frequency = pandas_metadata.get('minijmp_datetime_index_freq')
    if index_frequency is not None and (not isinstance(index_frequency, str)
                                        or not 1 <= len(index_frequency) <= 64):
        raise ValueError('无效的工作表日期索引频率')
    # Attributes are restored from our explicitly typed JSON, never Parquet metadata.
    multi_index = index_meta if index_meta is not None else pandas_metadata.get('minijmp_multi_index')
    pandas_metadata = {key: value for key, value in pandas_metadata.items()
                       if key not in ('minijmp_categories', 'minijmp_mixed_columns',
                                      'minijmp_datetime_index_freq', 'minijmp_multi_index')}
    pandas_metadata['attributes'] = {}
    source.seek(0)
    batches = []
    memory = 0
    start = import_limits.monotonic()
    for batch in pq.ParquetFile(source, arrow_extensions_enabled=False).iter_batches(batch_size=1024):
        import_limits.check_deadline(start)
        memory += batch.nbytes
        if memory > import_limits.MAX_MEMORY_BYTES:
            raise ValueError('工作表超过 1 GiB 解析内存上限，请拆分后重试。')
        batches.append(batch)
    table = pa.Table.from_batches(batches, schema=pq.read_schema(source))
    table = table.replace_schema_metadata({b'pandas': json.dumps(pandas_metadata).encode('utf-8')})
    frame = table.to_pandas()
    declarations = {column['field_name']: column for column in column_metadata
                    if isinstance(column.get('field_name'), str)}
    index_fields = pandas_metadata.get('index_columns', [])

    def restore_level(field):
        declaration = declarations.get(field, {})
        index_dtype = declaration.get('numpy_type', '')
        if re.fullmatch(r'U?Int(?:8|16|32|64)|boolean', index_dtype):
            # Arrow's default Pandas index conversion can round nullable integers through float.
            dtype = pd.api.types.pandas_dtype(index_dtype)
            values = table[field]
            if values.type != pa.from_numpy_dtype(dtype.numpy_dtype):
                raise ValueError('工作表索引的 Parquet 类型与声明不一致')
            extension = values.to_pandas(types_mapper=lambda _: dtype)
            level = pd.Index(extension)
        else:
            level = pd.Index(table[field].to_pandas())
            declared = re.fullmatch(r'datetime64\[(s|ms|us|ns)\](?:, .*)?', index_dtype)
            if declared and isinstance(level, pd.DatetimeIndex):
                if declaration.get('pandas_type') == 'datetimetz':
                    # Older archives had no explicit level copy. Parquet
                    # normalised the physical timestamps to UTC, while pandas
                    # kept the intended local zone in the field declaration.
                    meta = declaration.get('metadata')
                    zone = meta.get('timezone') if isinstance(meta, dict) else None
                    if not isinstance(zone, str) or level.tz is None:
                        raise ValueError('无效的工作表日期索引时区')
                    if not re.fullmatch(r'(?:UTC)?[+-]\d\d:\d\d', zone):
                        zone = ZoneInfo(zone)
                    level = level.tz_convert(zone)
                if declared[1] != level.unit:
                    level = level.as_unit(declared[1], round_ok=False)
        if 'name' in declaration:
            level = level.rename(declaration['name'])
        return level

    if len(index_fields) > 1 and all(isinstance(field, str) for field in index_fields):
        # MultiIndex levels with missing codes are written as nullable columns;
        # Arrow would convert an int level to float. New projects carry the
        # levels and codes explicitly so both survive the round trip.
        if multi_index is not None:
            if (not isinstance(multi_index, dict) or set(multi_index) != {'levels', 'codes', 'names'}
                    or not isinstance(multi_index['levels'], list)
                    or not isinstance(multi_index['codes'], list)
                    or not isinstance(multi_index['names'], list)
                    or len(multi_index['levels']) != len(index_fields)
                    or len(multi_index['codes']) != len(index_fields)
                    or len(multi_index['names']) != len(index_fields)):
                raise ValueError('无效的多层索引信息')
            levels = []
            for item in multi_index['levels']:
                if (not isinstance(item, dict) or set(item) != {'dtype', 'values'}
                        or not _safe_dtype(item.get('dtype')) or not isinstance(item.get('values'), list)):
                    raise ValueError('无效的多层索引层级')
                values = _decode_json(item['values'])
                if re.fullmatch(r'datetime64\[(?:s|ms|us|ns)(?:, .*)?\]', item['dtype']):
                    # Arrow writes a MultiIndex datetime level as a plain
                    # timestamp column; rebuild the declared unit explicitly.
                    # Values may mix whole and fractional seconds, so parse each
                    # ISO-8601 string instead of inferring one format.
                    zone = item['dtype'].split(', ', 1)[1].rstrip(']') if ', ' in item['dtype'] else None
                    parsed = pd.to_datetime(values, format='ISO8601', utc=zone is not None)
                    level = pd.DatetimeIndex(parsed).tz_convert(zone) if zone is not None \
                        else pd.DatetimeIndex(parsed)
                    level = level.as_unit(
                        re.fullmatch(r'datetime64\[(s|ms|us|ns)(?:, .*)?\]', item['dtype'])[1])
                else:
                    level = pd.Index(values, dtype=item['dtype'], tupleize_cols=False)
                levels.append(level)
            codes = multi_index['codes']
            if any(not isinstance(code, list) or any(type(value) is not int for value in code)
                   or len(code) != len(frame) for code in codes):
                raise ValueError('无效的多层索引编码')
            frame.index = pd.MultiIndex(levels=levels, codes=codes,
                                        names=_decode_json(multi_index['names']),
                                        verify_integrity=True)
        else:
            frame.index = pd.MultiIndex.from_arrays(
                [restore_level(field) for field in index_fields])
    elif len(index_fields) == 1 and isinstance(field := index_fields[0], str):
        declaration = declarations.get(field, {})
        index_dtype = declaration.get('numpy_type', '')
        if re.fullmatch(r'U?Int(?:8|16|32|64)|boolean', index_dtype):
            frame.index = restore_level(field)
        elif isinstance(frame.index, pd.DatetimeIndex):
            declared = re.fullmatch(r'datetime64\[(s|ms|us|ns)\]', index_dtype)
            if declared and declared[1] != frame.index.unit:
                frame.index = frame.index.as_unit(declared[1], round_ok=False)
        if 'name' in declaration:
            frame.index = frame.index.rename(declaration['name'])
    if index_frequency is not None:
        if not isinstance(frame.index, pd.DatetimeIndex):
            raise ValueError('频率仅适用于工作表的日期索引')
        frame.index = pd.DatetimeIndex(frame.index, freq=index_frequency)
    for position, (name, dtype) in enumerate(zip(frame.columns, frame.dtypes)):
        index_dtype = declarations.get(name, {}).get('numpy_type', '')
        duration = re.fullmatch(r'timedelta64\[(s|ms|us|ns)\]', index_dtype)
        if duration:
            # Parquet has no duration logical type. Restore from its exact
            # physical int64 ticks before pandas can round nullable ticks.
            ticks = table[name]
            if ticks.type != pa.int64():
                raise ValueError('工作表时间差的 Parquet 类型与声明不一致')
            frame.isetitem(position, ticks.cast(pa.duration(duration[1])).to_pandas().array)
        elif isinstance(dtype, pd.DatetimeTZDtype):
            declared = re.fullmatch(r'datetime64\[(s|ms|us|ns)\]',
                                    declarations.get(name, {}).get('numpy_type', ''))
            unit = declared[1] if declared else dtype.unit
            if unit != dtype.unit:
                frame.isetitem(position, frame.iloc[:, position].dt.as_unit(unit, round_ok=False))
    object_fields = {c.get('field_name') for c in column_metadata if c['numpy_type'] == 'object'}
    for position in mixed_columns:
        if not 0 <= position < frame.shape[1]:
            raise ValueError('无效的混合类型列位置')
        name = frame.columns[position]
        field = table.schema.field(name)
        if not (pa.types.is_string(field.type) or pa.types.is_large_string(field.type)):
            raise ValueError('混合类型列必须使用 Parquet 文本存储')
        values = np.fromiter((_decode_mixed_cell(value) for value in frame.iloc[:, position]),
                             dtype=object, count=len(frame))
        frame.isetitem(position, pd.Series(values, index=frame.index, dtype=object))
        object_fields.add(name)
    for index, name in enumerate(frame.columns):
        if name in object_fields:
            frame.isetitem(index, frame.iloc[:, index].astype(object))
    if not isinstance(object_nulls, list):
        raise ValueError('无效的缺失值信息')
    seen = set()
    for item in object_nulls:
        if (not isinstance(item, list) or len(item) != 3 or type(item[0]) is not int
                or type(item[1]) is not int or not isinstance(item[2], str)
                or not 0 <= item[0] < frame.shape[1] or not 0 <= item[1] < len(frame)
                or frame.columns[item[0]] not in object_fields or item[2] not in _OBJECT_NULLS
                or (item[0], item[1]) in seen):
            raise ValueError('无效的缺失值信息')
        seen.add((item[0], item[1]))
        frame.iat[item[1], item[0]] = _OBJECT_NULLS[item[2]]
    restored_categories = set()
    for item in categories:
        if (not isinstance(item, list) or len(item) != 4 or type(item[0]) is not int
                or not 0 <= item[0] < frame.shape[1] or item[0] in restored_categories
                or not _safe_dtype(item[1]) or item[1] == 'category'
                or not isinstance(item[2], list) or type(item[3]) is not bool
                or frame.iloc[:, item[0]].dtype.kind != 'i'):
            raise ValueError('无效的分类列信息')
        position, dtype, values, ordered = item
        labels = pd.Index(_decode_json(values), dtype=dtype, tupleize_cols=False)
        restored = pd.Categorical.from_codes(frame.iloc[:, position], labels, ordered=ordered)
        frame.isetitem(position, restored)
        restored_categories.add(position)
    frame.columns = _restore_columns(columns)
    frame.attrs = _decode_json(attrs)
    if not isinstance(frame.attrs, dict):
        raise ValueError('无效的工作表属性')
    return frame


def _write_frame(frame):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not isinstance(frame, pd.DataFrame):
        raise ValueError('无效的工作表数据')
    columns, attrs = _column_info(frame.columns), _encode_json(frame.attrs)
    object_nulls = []
    mixed = []
    for column, dtype in enumerate(frame.dtypes):
        if dtype != object:
            continue
        scalar_types = set()
        first_null = len(object_nulls)
        for row, value in enumerate(frame.iloc[:, column]):
            if value is None:
                kind = 'none'
            elif value is pd.NA:
                kind = 'na'
            elif value is pd.NaT:
                kind = 'nat'
            elif isinstance(value, (float, np.floating)) and math.isnan(value):
                kind = 'nan' if type(value) is float else type(value).__name__
                if kind not in _OBJECT_NULLS:
                    raise ValueError(f'不支持的缺失值类型：{kind}')
            else:
                scalar_types.add(type(value))
                continue
            object_nulls.append([column, row, kind])
        if scalar_types and scalar_types <= _MIXED_SCALARS and (
                len(scalar_types) > 1 or scalar_types & {tuple, pd.Timestamp, pd.Timedelta}):
            mixed.append((column, {row for _, row, _ in object_nulls[first_null:]}))
    normalized = frame.copy(deep=False)
    normalized.attrs = {}
    normalized.columns = [f'column_{index:06d}' for index in range(frame.shape[1])]
    if isinstance(normalized.index, pd.MultiIndex):
        # Arrow serializes an int64 MultiIndex level as float when another
        # level is datetime or contains missing codes; nullable integer levels
        # are written exactly in that case.
        levels = normalized.index.levels
        needs_nullable = any((code < 0).any() for code in normalized.index.codes)
        if needs_nullable:
            normalized.index = pd.MultiIndex(
                levels=[level.astype(('UInt' if level.dtype.kind == 'u' else 'Int')
                                     + str(level.dtype.itemsize * 8))
                        if pd.api.types.is_integer_dtype(level.dtype) else level
                        for level in levels],
                codes=normalized.index.codes, names=normalized.index.names)
    # The nullable-level copy above changes only the serialized physical
    # columns; the restored levels keep the declared original dtype.
    comparison = frame
    try:
        categories = []
        for position, null_rows in mixed:
            values = (None if row in null_rows else _encode_mixed_cell(value)
                      for row, value in enumerate(frame.iloc[:, position]))
            normalized.isetitem(position, pd.array(list(values), dtype='str'))
        for index, dtype in enumerate(frame.dtypes):
            if isinstance(dtype, pd.CategoricalDtype):
                labels = dtype.categories
                values = labels.asi8 if isinstance(labels, (pd.DatetimeIndex, pd.TimedeltaIndex)) else labels
                categories.append([index, str(labels.dtype), _encode_json(values.tolist()), dtype.ordered])
                # Parquet omits the Arrow schema in safe projects, so save codes and the full category index.
                normalized.isetitem(index, frame.iloc[:, index].cat.codes)
        table = pa.Table.from_pandas(normalized, preserve_index=None)
        pandas_metadata = json.loads(table.schema.metadata[b'pandas'])
        index_meta = None
        if isinstance(frame.index, pd.MultiIndex):
            # Parquet stores MultiIndex levels as physical columns and loses the
            # level dtype when codes contain -1. Keep levels/codes explicitly;
            # large copies go to their own member so they do not fill the
            # 16 MiB manifest.
            try:
                # Store the scalar values themselves; Index.tolist() would
                # convert large int64 levels through float.
                levels = [{'dtype': str(level.dtype),
                           'values': _encode_json([level[i] for i in range(len(level))]
                                                  if not isinstance(level, pd.DatetimeIndex)
                                                  else [item.isoformat() for item in level])}
                          for level in frame.index.levels]
            except (ValueError, TypeError, OverflowError):
                levels = None
            if levels is not None and all(_safe_dtype(item['dtype']) for item in levels):
                try:
                    index_meta = {
                        'levels': levels,
                        'codes': [list(map(int, code)) for code in frame.index.codes],
                        'names': _encode_json(list(frame.index.names))}
                except (ValueError, TypeError, OverflowError):
                    pass
        if isinstance(frame.index, pd.DatetimeIndex) and frame.index.freq is not None:
            frequency = frame.index.freqstr
            if pd.tseries.frequencies.to_offset(frequency) != frame.index.freq:
                raise ValueError('工作表日期索引频率不能无损保存')
            pandas_metadata['minijmp_datetime_index_freq'] = frequency
        if categories:
            pandas_metadata['minijmp_categories'] = categories
        if mixed:
            pandas_metadata['minijmp_mixed_columns'] = [position for position, _ in mixed]
        output = io.BytesIO()
        # Statistics can copy cell text into the footer checked for extension markers.
        pq.write_table(table, output, store_schema=False, write_statistics=False)
        content = output.getvalue()
        restored = _read_frame(content, columns, attrs, pandas_metadata, object_nulls,
                               version=2 if mixed else 1, index_meta=index_meta)
        pd.testing.assert_frame_equal(comparison, restored, check_exact=True,
                                      check_index_type=True, check_column_type=True)
        for index, dtype in enumerate(frame.dtypes):
            if dtype == object and any(type(a) is not type(b) for a, b in
                                       zip(frame.iloc[:, index], restored.iloc[:, index])):
                raise ValueError('对象列中的值或缺失值类型发生变化')
    except Exception as error:
        raise ValueError(f'工作表无法使用安全格式无损保存：{error}') from error
    # Copied MultiIndex cells use $tuple/$timestamp tags that older readers
    # cannot decode; such archives must be labelled v4 as well. The column may
    # be a plain object column, not only a mixed one.
    tagged_cells = any(any(isinstance(value, (tuple, pd.Timestamp, pd.Timedelta))
                           for value in frame.iloc[:, position])
                       for position, dtype in enumerate(frame.dtypes) if dtype == object)
    requires_v4 = (isinstance(frame.index, pd.MultiIndex) and _index_meta_required(frame.index)) \
        or (not isinstance(frame.index, pd.MultiIndex) and _single_index_needs_v4(frame.index)) \
        or any(pd.api.types.is_timedelta64_dtype(dtype) for dtype in frame.dtypes) \
        or tagged_cells
    return (content, columns, attrs, pandas_metadata, object_nulls, restored, index_meta,
            requires_v4)


def _reject_legacy_overwrite(filename):
    if os.path.isfile(filename):
        with open(filename, 'rb') as stream:
            if stream.read(2) == b'\x1f\x8b':
                raise ValueError(_LEGACY_PROJECT + '，请另存为新文件')


def write_project_file(filename, data):
    """Write a project atomically, leaving an old project untouched on failure."""
    if not isinstance(data, dict) or not any(name != 'meta' for name in data):
        raise ValueError('工程中没有工作表')
    sheets = {name: record for name, record in data.items() if name != 'meta'}
    for name, record in sheets.items():
        if (not valid_sheet_name(name) or not isinstance(record, dict)
                or not isinstance(record.get('table'), pd.DataFrame)
                or not isinstance(record.get('meta', {}), dict)):
            raise ValueError('无效的工作表信息')
    import_limits.check_sheet_count(len(sheets))
    _reject_legacy_overwrite(filename)
    metadata = dict(data.get('meta', {}))
    results = metadata.pop('results', [])
    layouts = metadata.pop('layouts', [])
    linked_result_ids = {graph['result_id'] for layout in layouts
                         for graph in layout['cells'].values() if 'result_id' in graph}
    if linked_result_ids - {result.get('result_id') for result in results}:
        raise ValueError('工程布局图形的来源无效。')
    pca_model = metadata.pop('pca_model', None)
    manifest = {'format': 'MiniJMP', 'version': 1,
                'metadata': _encode_json(metadata), 'sheets': []}
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(dir=Path(filename).resolve().parent, suffix='.tmp')
        with os.fdopen(fd, 'w+b') as raw:
            with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=1) as archive:
                cells = memory = 0
                index_members = False
                index_bytes = 0
                requires_v4 = False
                for index, (name, record) in enumerate(sheets.items(), 1):
                    content, columns, attrs, pandas_metadata, object_nulls, restored, index_meta, v4_index = \
                        _write_frame(record['table'])
                    requires_v4 = requires_v4 or v4_index
                    if 'minijmp_mixed_columns' in pandas_metadata:
                        manifest['version'] = 2
                    cells, memory = import_limits.check_frame_budget(restored, cells, memory)
                    del restored
                    path = f'worksheets/sheet_{index:03d}.parquet'
                    archive.writestr(path, content)
                    entry = {'name': name, 'file': path, 'columns': columns,
                             'attrs': attrs, 'pandas': pandas_metadata,
                             'object_nulls': object_nulls,
                             'metadata': _encode_json(record.get('meta', {}))}
                    if index_meta is not None:
                        payload = json.dumps(index_meta, ensure_ascii=False,
                                             allow_nan=False, separators=(',', ':')).encode('utf-8')
                        if (len(payload) <= INLINE_INDEX_BYTES
                                and index_bytes + len(payload) <= INLINE_INDEX_BUDGET):
                            entry['pandas']['minijmp_multi_index'] = index_meta
                            index_bytes += len(payload)
                        else:
                            member = f'worksheets/index_{index:03d}.json'
                            if len(payload) > MAX_INDEX_BYTES:
                                raise ValueError('工作表索引信息超过容量限制。')
                            archive.writestr(member, payload)
                            entry['index'] = member
                            index_members = True
                    manifest['sheets'].append(entry)
                if results:
                    manifest['results'] = write_results(archive, results, linked_result_ids=linked_result_ids)
                if layouts:
                    from graph_layout import write_layouts

                    manifest['layouts'] = write_layouts(archive, layouts)
                    manifest['version'] = 3
                if any(isinstance(entry.get(key), dict)
                       for entry in manifest.get('results', ()) for key in ('blocks', 'chart')):
                    manifest['version'] = 4
                if index_members:
                    # The index member is not understood by v1–v3 readers;
                    # label the archive so they report an unsupported version
                    # instead of a corrupt structure.
                    manifest['version'] = 4
                if requires_v4:
                    # The explicit level copy is required to restore datetime
                    # levels or integer levels with missing codes exactly.
                    manifest['version'] = 4
                if pca_model is not None:
                    archive.writestr('models/pca.json', pca_model)
                    manifest['pca_model'] = 'models/pca.json'
                    manifest['version'] = 4
                if any('figures' in entry for entry in manifest.get('results', ())):
                    manifest['version'] = 5
                if linked_result_ids or any(needs_v6_figures(entry['figures'])
                                            for entry in manifest.get('results', ()) if 'figures' in entry):
                    manifest['version'] = 6
                if any(record.get('chart', {}).get('kind') == 'line_axes' for record in results):
                    # The v6 reader explicitly rejects the new chart payload type.
                    manifest['version'] = 7
                if any(chart.get('kind') == 'builder_scatter' or
                       (chart.get('kind') == 'scatter' and 'trendlines' in chart.get('data', {}))
                       for chart in (record.get('chart', {}) for record in results)):
                    # 旧版不能重放通用散点图或显示已保存的拟合曲线，不应静默忽略。
                    manifest['version'] = 8
                if any('line_guides' in record.get('chart', {}).get('data', {}) for record in results):
                    # Older readers would silently hide process guides or discard them on edit.
                    manifest['version'] = 9
                if any(record.get('chart', {}).get('kind') == 'distribution' for record in results):
                    manifest['version'] = 10
                if any(record.get('chart', {}).get('kind') == 'comparison' for record in results):
                    manifest['version'] = 11
                content = json.dumps(manifest, ensure_ascii=False, allow_nan=False).encode('utf-8')
                if len(content) > import_limits.MAX_METADATA_BYTES:
                    # Other metadata shares the manifest with index copies.
                    # Spill the inline copies only when the complete file needs
                    # it; once any spills, an older reader cannot open it anyway.
                    for index, entry in enumerate(manifest['sheets'], 1):
                        inline = entry['pandas'].pop('minijmp_multi_index', None)
                        if inline is not None:
                            member = f'worksheets/index_{index:03d}.json'
                            payload = json.dumps(inline, ensure_ascii=False, allow_nan=False,
                                                 separators=(',', ':')).encode('utf-8')
                            archive.writestr(member, payload)
                            entry['index'] = member
                            manifest['version'] = max(manifest['version'], 4)
                    content = json.dumps(manifest, ensure_ascii=False, allow_nan=False).encode('utf-8')
                if len(content) > import_limits.MAX_METADATA_BYTES:
                    raise ValueError('工程元数据超过 16 MiB 上限。')
                archive.writestr('manifest.json', content)
                import_limits.check_archive(archive)
            raw.flush()
            os.fsync(raw.fileno())
        _reject_legacy_overwrite(filename)
        import_limits.check_file(temporary)
        os.replace(temporary, filename)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def read_project_file(filename):
    """Read only the versioned JSON/Parquet project format."""
    if Path(filename).suffix.lower() in ('.pickle', '.pkl'):
        raise ValueError(_LEGACY_TABLE)
    import_limits.check_file(filename)
    with open(filename, 'rb') as stream:
        if stream.read(2) == b'\x1f\x8b':
            raise ValueError(_LEGACY_PROJECT)
    try:
        with zipfile.ZipFile(filename) as archive:
            import_limits.check_archive(archive)
            names = archive.namelist()
            if len(names) != len(set(names)) or 'manifest.json' not in names:
                raise ValueError('工程文件结构无效')
            if archive.getinfo('manifest.json').file_size > import_limits.MAX_METADATA_BYTES:
                raise ValueError('工程元数据超过 16 MiB 上限。')
            manifest = json.loads(archive.read('manifest.json'))
            if (not isinstance(manifest, dict) or manifest.get('format') != 'MiniJMP'
                    or type(manifest.get('version')) is not int or manifest['version'] not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
                    or ('layouts' in manifest and manifest['version'] < 3)
                    # Older writers stored archived charts while keeping v1–v3;
                    # the member path and capacity checks below still apply.
                    or not isinstance(manifest.get('sheets'), list) or not manifest['sheets']):
                raise ValueError('不支持的工程格式或版本')
            import_limits.check_sheet_count(len(manifest['sheets']))
            data = {'meta': _decode_json(manifest.get('metadata'))}
            if not isinstance(data['meta'], dict):
                raise ValueError('无效的工程信息')
            paths = {'manifest.json'}
            cells = memory = 0
            for index, entry in enumerate(manifest['sheets'], 1):
                if not isinstance(entry, dict):
                    raise ValueError('无效的工作表信息')
                name, path = entry.get('name'), entry.get('file')
                if (not valid_sheet_name(name) or name in data
                        or path != f'worksheets/sheet_{index:03d}.parquet' or path in paths):
                    raise ValueError('无效的工作表名称或文件')
                paths.add(path)
                meta = _decode_json(entry.get('metadata'))
                if not isinstance(meta, dict):
                    raise ValueError('无效的工作表信息')
                index_meta = None
                index_path = entry.get('index')
                if index_path is not None:
                    if (manifest['version'] < 4
                            or index_path != f'worksheets/index_{index:03d}.json' or index_path in paths
                            or archive.getinfo(index_path).file_size > MAX_INDEX_BYTES):
                        raise ValueError('无效的工作表索引归档路径或容量。')
                    paths.add(index_path)
                    try:
                        index_meta = json.loads(archive.read(index_path))
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        raise ValueError('无效的工作表索引归档。') from error
                data[name] = {'table': _read_frame(archive.read(path), entry.get('columns'),
                                                    entry.get('attrs'), entry.get('pandas'),
                                                    entry.get('object_nulls'),
                                                    version=manifest['version'],
                                                    index_meta=index_meta), 'meta': meta}
                cells, memory = import_limits.check_frame_budget(data[name]['table'], cells, memory)
            if 'results' in manifest:
                data['meta']['results'] = read_results(archive, manifest['results'], paths,
                                                       set(data) - {'meta'}, version=manifest['version'])
            if 'layouts' in manifest:
                from graph_layout import read_layouts

                data['meta']['layouts'] = read_layouts(
                    archive, manifest['layouts'], paths,
                    result_ids={entry['result_id'] for entry in data['meta'].get('results', ())
                                if 'result_id' in entry})
            if 'pca_model' in manifest:
                path = manifest['pca_model']
                if path != 'models/pca.json' or path in paths:
                    raise ValueError('无效的 PCA 模型文件。')
                data['meta']['pca_model'] = archive.read(path).decode('utf-8')
                paths.add(path)
            if set(names) != paths:
                raise ValueError('工程文件结构无效')
            active = data['meta'].get('active')
            if active is not None and (not isinstance(active, str) or active not in data or active == 'meta'):
                raise ValueError('无效的活动工作表')
            return data
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError('工程文件无效或已损坏') from error


def _iter_excel_precision_values(workbook, path):
    main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    row_tag, cell_tag, value_tag = (main_ns + tag for tag in ("row", "c", "v"))
    with workbook.open(path) as stream:
        sheet_data = None
        for event, element in ET.iterparse(stream, events=("start", "end")):
            if event == "start":
                if element.tag == main_ns + "sheetData":
                    sheet_data = element
                continue
            if element.tag != row_tag or sheet_data is None:
                continue
            for cell in element.iter(cell_tag):
                kind = cell.get("t")
                if kind in (None, "n", "b"):
                    value = cell.findtext(value_tag)
                    if value:
                        yield cell.get("r", ""), (value != "0" if kind == "b" else value)
            sheet_data.remove(element)
            element.clear()


def _restore_excel_precision(filename, frames, precision_values, boolean_sheets):
    main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    relation_id = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(filename) as workbook:
        relationships = ET.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
        targets = {item.get("Id"): item.get("Target") for item in relationships}
        sheets = ET.fromstring(workbook.read("xl/workbook.xml"))
        for sheet in sheets.iter(main_ns + "sheet"):
            frame = frames.get(sheet.get("name"))
            if frame is None:
                continue
            target = targets[sheet.get(relation_id)]
            path = (target.lstrip("/") if target.startswith("/") else
                    posixpath.normpath(posixpath.join("xl", target)))
            column_numbers = {}
            replacements = {}
            columns = [frame.iloc[:, i].array for i in range(frame.shape[1])]
            # pandas object conversion may intern True and 1 (False and 0)
            # as the same value. Re-read typed cells only on affected sheets.
            source = (_iter_excel_precision_values(workbook, path)
                      if precision_values is None or path in boolean_sheets
                      else precision_values.get(path, {}).items())
            for reference, value in source:
                letters = reference.rstrip("0123456789")
                if not letters or letters == reference:
                    continue
                if letters not in column_numbers:
                    column = 0
                    for char in letters.upper():
                        column = column * 26 + ord(char) - ord("A") + 1
                    column_numbers[letters] = column - 1
                column = column_numbers[letters]
                row = int(reference[len(letters):]) - 2
                if not (0 <= row < len(frame) and 0 <= column < len(columns)):
                    continue
                current = columns[column][row]
                if isinstance(value, bool):
                    if not isinstance(current, bool):
                        replacements.setdefault(column, {})[row] = value
                    continue
                if isinstance(current, bool):
                    # Only the numeric 0/1 tokens can collide with a Boolean.
                    current = int(current)
                    replacements.setdefault(column, {})[row] = current
                if not isinstance(current, Number) or pd.isna(current):
                    continue
                parsed = str(current)
                try:
                    if value != parsed and Decimal(value) != Decimal(parsed):
                        replacements.setdefault(column, {})[row] = value
                except InvalidOperation:
                    continue
            for column, cells in replacements.items():
                values = frame.iloc[:, column].astype(object)
                for row, value in cells.items():
                    values.iloc[row] = value
                frame.isetitem(column, values)


def _read_excel(filename, phase):
    boolean_sheets = set()
    precision_values = import_limits.check_excel(filename, boolean_sheets=boolean_sheets)
    phase('正在读取 Excel 工作表…')
    frames = pd.read_excel(filename, sheet_name=None, dtype=object)
    import_limits.check_frames(frames)
    phase('正在校验 Excel 数值精度…')
    if (Path(filename).suffix.lower() == '.xlsx'
            and (boolean_sheets or precision_values is None or precision_values)):
        _restore_excel_precision(filename, frames, precision_values, boolean_sheets)
    for df in frames.values():
        for position in range(df.shape[1]):
            values = df.iloc[:, position]
            inferred = values.infer_objects()
            if inferred.dtype.kind in 'iuf' and any(
                    isinstance(value, int) and abs(value) > 2**53 for value in values):
                # Neither float promotion nor Arrow's object-with-nulls
                # inference is safe for integer identifiers with missing rows.
                from df_combine import _infer
                inferred = _infer([None if pd.isna(value) else value for value in values])
            elif inferred.dtype == object and any(isinstance(v, (datetime, timedelta)) for v in values):
                inferred = pd.Series([pd.Timestamp(v) if isinstance(v, datetime) else
                                      pd.Timedelta(v) if isinstance(v, timedelta) else v
                                      for v in values], dtype=object)
            df.isetitem(position, inferred)
    return frames
