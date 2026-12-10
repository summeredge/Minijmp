"""Read and atomically update PIReader connection fields without Tk."""
import ntpath
import os
import re
import subprocess
import tempfile
from pathlib import Path


def normalize_pi_path(value):
    """Normalize a manually selected PI config path for the current session."""
    value = str(value or '').strip().strip('"')
    if not value:
        return ''
    return ntpath.normpath(value) if os.name == 'nt' else os.path.normpath(value)


CONNECTION_FIELDS = ('server', 'user', 'password')


def read_connection(filename):
    path = Path(normalize_pi_path(filename))
    fields = dict.fromkeys(CONNECTION_FIELDS, '')
    with path.open(encoding='utf-8-sig') as config:
        for line in config:
            key, separator, value = line.partition('=')
            key = key.strip().lower()
            if separator and key in fields:
                fields[key] = value.strip()
    return fields


def write_connection(filename, fields):
    path = Path(normalize_pi_path(filename))
    values = {key: str(fields.get(key, '')).strip() for key in CONNECTION_FIELDS}
    if not values['server'] or any('\r' in value or '\n' in value for value in values.values()):
        raise ValueError('PI Server 不能为空，配置值须为单行。')
    if path.exists():
        original = path.read_bytes().decode('utf-8')
    else:
        original = 'Server=\nUser=\nPassword=\nInterval=5m\nBlockDays=7\n'
    line_break = re.search(r'\r\n|\n|\r', original)
    newline = line_break.group() if line_break else '\n'
    updated_keys = set()

    def replace(match):
        key = match[2].lower()
        updated_keys.add(key)
        return match[1] + values[key]

    updated = re.sub(
        r'(?im)(?:^|(?<=\r))(\ufeff?[ \t]*(Server|User|Password)[ \t]*=[ \t]*)[^\r\n]*',
        replace, original)
    missing = [f'{key.title()}={value}{newline}' for key, value in values.items()
               if key not in updated_keys]
    if missing and updated and not updated.endswith(('\r', '\n')):
        updated += newline
    updated += ''.join(missing)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as config:
            temporary = Path(config.name)
            config.write(updated.encode('utf-8'))
        if path.exists():
            os.chmod(temporary, path.stat().st_mode)
        if os.name == 'nt' and path.exists():
            # Text files are replaced through Windows to cooperate with DLP drivers.
            subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                 "$ErrorActionPreference = 'Stop'; "
                 "[IO.File]::Replace($env:MINIJMP_PI_STAGE, $env:MINIJMP_PI_DEST, [NullString]::Value)"],
                env={**os.environ, 'MINIJMP_PI_STAGE': str(temporary),
                     'MINIJMP_PI_DEST': str(path)},
                capture_output=True, check=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return values
