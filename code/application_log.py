"""MiniJMP 的本地轮转诊断日志。"""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys


def application_log_path():
    if getattr(sys, "frozen", False):
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "MiniJMP"
    else:
        root = Path(__file__).resolve().parents[1]
    return root / "log" / "error.log"


class _SafeLogFormatter(logging.Formatter):
    _quoted_path = re.compile(r'''(?i)(?P<quote>["'])(?:[A-Z]:[\\/]|/|\\\\).*?(?P=quote)''')
    _unquoted_path = re.compile(r'''(?i)(?<![\w"'])(?:[A-Z]:[\\/]|\\\\)[^\s,;"']+''')
    _credentials = re.compile(
        r'(?i)(\b(?:password|passwd|pwd|token|api[_-]?key|secret|'
        r'username|user(?:\s*id)?|uid|server|host|database)\b\s*[:=]\s*)[^\s,;]+'
    )
    _url_credentials = re.compile(r'(?i)(\b[a-z][a-z0-9+.-]*://)[^/\s@]+@')

    def format(self, record):
        message = super().format(record)
        message = self._quoted_path.sub('[path]', message)
        message = self._unquoted_path.sub('[path]', message)
        message = self._credentials.sub(r'\1[redacted]', message)
        return self._url_credentials.sub(r'\1[redacted]@', message)


def configure_error_log(logfile):
    root_logger = logging.getLogger()
    log_path = Path(logfile).resolve()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = None
    if not any(isinstance(handler, RotatingFileHandler)
               and os.path.normcase(handler.baseFilename) == os.path.normcase(str(log_path))
               for handler in root_logger.handlers):
        handler = RotatingFileHandler(
            log_path, maxBytes=1024 * 1024, backupCount=3, encoding='utf-8')
        handler.setLevel(logging.WARNING)
        handler.setFormatter(_SafeLogFormatter('%(asctime)s %(message)s'))
        root_logger.addHandler(handler)
    if root_logger.level == logging.NOTSET:
        root_logger.setLevel(logging.WARNING)
    return handler
