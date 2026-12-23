"""PIReader protocol adapter reused from PI-Data-Viewer/backend/pi_reader.py."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd


_CONFIG_ENV = "PI_CONFIG"
_PI_READER_EXE = "PIReader.exe"
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_TAGS = 30
INTERVAL_OPTIONS = ("30s", "1m", "5m", "10m", "30m", "1h")
PI_READER_TIMEOUT_SECONDS = 300

# A config picked in either UI lives only in this process. Nothing about the
# choice is written to the registry or to a settings file.
_session_config_path = None


class PIReaderError(RuntimeError):
    """A sanitized adapter error that can be shown directly to the user."""


class PIReaderProtocolError(ValueError, PIReaderError):
    pass


class PIReaderFileError(FileNotFoundError, PIReaderError):
    pass


def _process_failure(result, operation):
    # The fixed reader emits an exception type and HRESULT without a message.
    details = re.fullmatch(r"PIReader: (\w+) \(HRESULT (0x[0-9A-F]{8})\)",
                           result.stderr.strip())
    if details and (details[1] == "SocketException" or details[2] == "0x800706BA"):
        return PIReaderError(f"PI 服务器连接失败（退出码 {result.returncode}），请检查服务器和网络")
    return PIReaderError(
        f"PIReader {operation}失败（退出码 {result.returncode}），请检查 PI 连接、认证配置及{operation}条件")


def application_root():
    """Return the folder that holds PIReader/ beside the packaged EXE.

    Frozen onedir modules live in _internal, so __file__ must not be used there.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def interval_seconds(interval):
    match = re.fullmatch(r"([0-9]{1,12})([smhdw])", interval.strip().lower())
    if match:
        seconds = int(match[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[match[2]]
        if 0 < seconds <= 922337203685:  # TimeSpan.MaxValue in whole seconds
            return seconds
    raise ValueError("采样间隔请输入正整数和单位 s、m、h、d 或 w，例如 45s")


def read_pi_data(tags, start_time, end_time, interval="1m", *, config_path=None) -> pd.DataFrame:
    """Return PI historical data as a pandas DataFrame."""

    normalized_tags = normalize_tags(tags)
    interval = interval.strip().lower()
    interval_seconds(interval)
    start = _format_time(start_time, "开始时间")
    end = _format_time(end_time, "结束时间")
    if not start.startswith("*") and not end.startswith("*") and end <= start:
        raise ValueError("结束时间必须晚于开始时间")

    config_path = _config_path(config_path)
    executable = _executable_path()

    tag_input = "\n".join(normalized_tags) + "\n"
    command = [
        str(executable),
        "--config",
        str(config_path),
        "--tags",
        "-",
        "--start",
        start,
        "--end",
        end,
        "--interval",
        interval,
    ]
    try:
        result = subprocess.run(
            command,
            input=tag_input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            check=False,
            timeout=PI_READER_TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        raise PIReaderError(
            "PIReader 查询超时，请缩短时间范围或检查 PI 服务器连接"
        ) from None
    except OSError:
        raise PIReaderError("PIReader 启动或通信失败，请检查程序组件和运行环境") from None
    except UnicodeError:
        raise PIReaderProtocolError("PIReader 返回的协议编码无效") from None

    if result.returncode != 0:
        raise _process_failure(result, "查询")

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise PIReaderProtocolError("PIReader 返回的 JSON 无效") from None
    try:
        return _read_reader_json(payload)
    except (ValueError, TypeError, OverflowError):
        raise PIReaderProtocolError("PIReader 返回的数据格式无效") from None


def search_pi_tags(mask, *, config_path=None) -> dict[str, object]:
    """Return PI tag names and truncation metadata for a server-side search."""

    if not isinstance(mask, str) or not mask.strip():
        raise ValueError("请输入 Tag Mask")
    mask = mask.strip()
    if mask == "*":
        raise ValueError("搜索条件不能为 *，请缩小条件")

    config_path = _config_path(config_path)
    executable = _executable_path()
    command = [
        str(executable),
        "--config",
        str(config_path),
        "--search",
        "--mask",
        mask,
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            check=False,
            timeout=PI_READER_TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        raise PIReaderError("PIReader 搜索超时，请检查 PI 服务器连接") from None
    except OSError:
        raise PIReaderError("PIReader 启动或通信失败，请检查程序组件和运行环境") from None
    except UnicodeError:
        raise PIReaderProtocolError("PIReader 返回的协议编码无效") from None

    if result.returncode != 0:
        raise _process_failure(result, "搜索")

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise PIReaderProtocolError("PIReader 搜索返回的 JSON 无效") from None
    if not isinstance(payload, dict):
        raise PIReaderProtocolError("PIReader 搜索 JSON 必须是对象")

    tags = payload.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise PIReaderProtocolError("PIReader 搜索 JSON 缺少有效的 tags 数组")
    return {
        "tags": tags,
        "count": len(tags),
        "truncated": bool(payload.get("truncated")),
        "message": payload.get("message") or "",
    }


def _normalize_tags(tags) -> list[str]:
    if isinstance(tags, (str, bytes)):
        raise TypeError("位号必须是可迭代集合")

    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        if not isinstance(tag, str):
            raise TypeError("每个位号必须是字符串")
        tag = tag.strip()
        key = tag.casefold()
        if tag and not tag.startswith("#") and key not in seen:
            normalized.append(tag)
            seen.add(key)
    if not normalized:
        raise ValueError("请至少提供一个位号")
    return normalized


def normalize_tags(tags) -> list[str]:
    normalized = _normalize_tags(tags)
    if len(normalized) > MAX_TAGS:
        raise ValueError(f"位号数量不能超过{MAX_TAGS}个")
    return normalized


def _format_time(value, name: str) -> str:
    if isinstance(value, str):
        value = value.strip()
        if value:
            if value.startswith("*"):
                return value
        else:
            raise ValueError(f"{name}无效")

    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name}无效") from exc
    if pd.isna(timestamp) or timestamp.tzinfo is not None:
        raise ValueError(f"{name}不能包含时区")
    return timestamp.to_pydatetime().strftime(_TIME_FORMAT)


def _config_path(configured=None) -> Path:
    path = resolve_config_path(configured)
    if not path.is_file():
        raise PIReaderFileError(
            f"找不到 PI 配置文件：{path}。请恢复默认 PIReader/config.txt，"
            f"或用 {_CONFIG_ENV} 指向现有的 config.txt。"
        )
    return path


def resolve_config_path(configured=None) -> Path:
    """Resolve the PI config path for this process.

    An explicit argument wins, then the file picked in this process, then
    PI_CONFIG. Without any of these the fixed default is PIReader/config.txt
    beside the application.
    """
    if configured:
        return Path(configured).expanduser().resolve()
    if _session_config_path:
        return Path(_session_config_path).expanduser().resolve()
    environment = os.environ.get(_CONFIG_ENV)
    if environment:
        return Path(environment).expanduser().resolve()
    return (application_root() / "PIReader" / "config.txt").resolve()


def select_config_path(configured) -> None:
    """Use a config file for the rest of this process, or reset with None.

    The path lives in memory only; no registry or user settings file is written.
    """
    global _session_config_path
    value = str(configured or "").strip().strip('"')
    _session_config_path = value or None


def _executable_path() -> Path:
    # Security review P1 5.4: user input must never select the executable.
    path = application_root() / "PIReader" / _PI_READER_EXE
    if not path.is_file():
        raise PIReaderFileError(
            f"PIReader 程序组件缺失：{path}。请重新安装 MiniJMP 或恢复该文件。"
        )
    return path.resolve()


def _read_reader_json(payload) -> pd.DataFrame:
    if not isinstance(payload, dict):
        raise ValueError("PIReader JSON 必须是对象")

    columns = payload.get("columns")
    data = payload.get("data")
    if not isinstance(columns, list) or not columns or columns[0] != "Timestamp":
        raise ValueError("PIReader JSON 缺少 Timestamp 列")
    if not all(isinstance(column, str) for column in columns):
        raise ValueError("PIReader JSON 列名必须是字符串")
    if not isinstance(data, list):
        raise ValueError("PIReader JSON 数据必须是数组")
    if any(not isinstance(row, list) or len(row) != len(columns) for row in data):
        raise ValueError("PIReader JSON 行宽与列数不一致")

    # Avoid rounding native large integers with nulls before checking conversion.
    frame = pd.DataFrame(data, columns=columns, dtype=object)
    # The protocol's first column is time; a tag may also be named Timestamp.
    timestamps = pd.to_datetime(frame.iloc[:, 0], errors="raise")
    frame = frame.iloc[:, 1:]
    for position in range(frame.shape[1]):
        values = frame.iloc[:, position]
        # Avoid pandas 2.x replace() downcasting large integers before the precision check.
        cleaned = pd.Series(
            [None if isinstance(value, str) and not value.strip() else value
             for value in values],
            index=values.index, name=values.name, dtype=object)
        present = cleaned.dropna()
        if present.empty or any(isinstance(value, bool) for value in present):
            continue
        try:
            converted = pd.to_numeric(cleaned, errors="raise")
        except (ValueError, TypeError, OverflowError):
            continue
        # Keep the whole original column if conversion loses precision or status text.
        if (converted.isin([float("inf"), -float("inf")]).any()
                or not all(Decimal(str(original)) == Decimal(str(number))
                           for original, number in zip(present, converted.loc[present.index]))):
            continue
        frame.isetitem(position, converted)
    frame.index = pd.DatetimeIndex(timestamps)
    frame.index.name = "Timestamp"
    return frame
