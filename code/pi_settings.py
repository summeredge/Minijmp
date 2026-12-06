"""PI 文件路径的用户设置。"""
import json
import ntpath
import os
from pathlib import Path


# The current Windows user owns these preferences; no administrator access is needed.
# Registry values are unaffected by the transparent file-encryption client.
_PI_SETTINGS_KEY = r'Software\MiniJMP\PIImport'
_PI_SETTING_NAMES = ('config_path',)


def normalize_pi_path(value):
    """Accept either Windows slash style, and display native separators."""
    value = str(value or '').strip().strip('"')
    if not value:
        return ''
    return ntpath.normpath(value) if os.name == 'nt' else os.path.normpath(value)


def _pi_settings_file():
    return Path.home() / '.config' / 'MiniJMP' / 'pi_import_paths.json'


def load_pi_paths():
    """Read path-only preferences, without accessing PI credentials."""
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PI_SETTINGS_KEY) as key:
                values = {}
                for name in _PI_SETTING_NAMES:
                    try:
                        value, _ = winreg.QueryValueEx(key, name)
                        if isinstance(value, str) and value.strip():
                            values[name] = normalize_pi_path(value)
                    except FileNotFoundError:
                        pass
                return values
        except FileNotFoundError:
            return {}
    try:
        data = json.loads(_pi_settings_file().read_text(encoding='utf-8'))
        return {key: normalize_pi_path(data[key]) for key in _PI_SETTING_NAMES
                if isinstance(data, dict) and isinstance(data.get(key), str)
                and data[key].strip()}
    except (FileNotFoundError, ValueError):
        return {}


def save_pi_paths(values):
    """Persist path-only preferences for the current user."""
    values = {key: normalize_pi_path(values.get(key)) for key in _PI_SETTING_NAMES
              if values.get(key)}
    if os.name == 'nt':
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _PI_SETTINGS_KEY, 0,
                                winreg.KEY_SET_VALUE) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        return
    dest = _pi_settings_file()
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + '.tmp')
    try:
        temp.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)
