import ast
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name != 'nt', reason='Windows setup')
@pytest.mark.parametrize('fail_ci', [False, True])
def test_source_setup_uses_locked_install_and_stops_on_failed_ci(tmp_path, request, fail_ci):
    project = tmp_path / '中文 project'
    (project / 'tools').mkdir(parents=True)
    shutil.copyfile(ROOT / 'setup_env.bat', project / 'setup_env.bat')
    # Stub only the installers: exercise CMD's actual call/return behavior without downloads.
    environment = project / '.venv'
    subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(environment), sys.prefix],
                   capture_output=True, check=True, timeout=20)
    request.addfinalizer(environment.rmdir)
    (project / 'tools' / 'release_env.py').write_text(
        'import sys\nfrom pathlib import Path\n'
        'assert sys.argv[1:] == ["--install-locked"]\n'
        'Path("steps").write_text("locked\\n", encoding="ascii")\n', encoding='ascii')
    (project / 'npm.cmd').write_text(
        '@echo off\nif "%1"=="--version" exit /b 0\n'
        'echo %*>>steps\nif "%3"=="ci" exit /b ' + ('1' if fail_ci else '0') + '\n'
        'exit /b 0\n', encoding='ascii')
    result = subprocess.run(['cmd.exe', '/d', '/c', str(project / 'setup_env.bat')],
                            cwd=tmp_path, input=b'\n', capture_output=True, timeout=20)
    assert result.returncode == int(fail_ci), result.stdout
    expected = ['locked', '--prefix web-ui ci']
    if not fail_ci:
        expected.append('--prefix web-ui run build')
    assert (project / 'steps').read_text(encoding='ascii').splitlines() == expected


def test_windows_launchers_do_not_update_code_or_request_elevation():
    text = '\n'.join((ROOT / name).read_text().lower() for name in [
        'start.py', 'win_start.bat', 'win_start_no_cmd_win.vbs'])
    assert 'git pull' not in text
    assert 'runas' not in text


@pytest.mark.skipif(os.name != 'nt', reason='Windows launcher')
def test_missing_environment_batch_exits_without_waiting(tmp_path):
    launcher = tmp_path / 'win_start.bat'
    shutil.copyfile(ROOT / launcher.name, launcher)
    result = subprocess.run(['cmd.exe', '/d', '/c', str(launcher)],
                            capture_output=True, timeout=10)
    assert result.returncode != 0
    assert b'virtual environment not found' in result.stdout


@pytest.mark.skipif(os.name != 'nt', reason='Windows launchers')
@pytest.mark.parametrize('launcher', ['win_start.bat', 'win_start_no_cmd_win.vbs'])
@pytest.mark.parametrize('returncode', [0, 1, 7, 9009])
def test_windows_launchers_resolve_their_directory_and_propagate_exit_code(tmp_path, launcher, returncode, request):
    project = tmp_path / '中文 project'
    project.mkdir()
    for name in ['win_start.bat', 'win_start_no_cmd_win.vbs']:
        shutil.copyfile(ROOT / name, project / name)
    frontend = project / 'web-ui' / 'dist'
    frontend.mkdir(parents=True)
    (frontend / 'index.html').write_text('<html></html>', encoding='utf-8')
    (project / 'start.py').write_text('raise SystemExit(42)', encoding='utf-8')
    (project / 'start_web.py').write_text(f'import sys\nsys.exit({returncode})\n', encoding='utf-8')
    # The BAT resolves .venv beside itself, independently of PATH.
    environment = project / '.venv'
    subprocess.run(
        ['cmd.exe', '/d', '/c', 'mklink', '/J', str(environment), sys.prefix],
        capture_output=True, check=True, timeout=20)
    request.addfinalizer(environment.rmdir)
    if launcher.endswith('.vbs'):
        command = ['cscript.exe', '//nologo', str(project / launcher)]
    else:
        command = ['cmd.exe', '/d', '/c', str(project / launcher)]
    process = subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        if launcher.endswith('.vbs') and returncode:
            message = dismiss_startup_message(process)
            assert str(returncode) in message and 'win_start.bat' in message
        _stdout, stderr = process.communicate(timeout=20)
        assert process.returncode == returncode, stderr
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


@pytest.mark.skipif(os.name != 'nt', reason='Windows launchers')
@pytest.mark.parametrize('launcher', ['win_start.bat', 'win_start_no_cmd_win.vbs'])
def test_source_launcher_explains_missing_frontend(tmp_path, launcher):
    project = tmp_path / '中文 project'
    scripts = project / '.venv' / 'Scripts'
    scripts.mkdir(parents=True)
    (scripts / 'python.exe').touch()
    shutil.copyfile(ROOT / launcher, project / launcher)
    if launcher.endswith('.vbs'):
        with subprocess.Popen(['cscript.exe', '//nologo', str(project / launcher)]) as process:
            try:
                message = dismiss_startup_message(process)
                assert process.wait(timeout=5) == 1
            finally:
                if process.poll() is None:
                    process.kill()
    else:
        result = subprocess.run(['cmd.exe', '/d', '/c', str(project / launcher)],
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        message = result.stdout.decode('ascii')
    assert 'setup_env.bat' in message and 'npm --prefix web-ui run build' in message


@pytest.mark.skipif(os.name != 'nt', reason='Windows launcher')
def test_hidden_launcher_reports_missing_environment(tmp_path):
    launcher = tmp_path / 'win_start_no_cmd_win.vbs'
    shutil.copyfile(ROOT / launcher.name, launcher)
    process = subprocess.Popen(['cscript.exe', '//nologo', str(launcher)])
    try:
        assert 'setup_env.bat' in dismiss_startup_message(process)
        assert process.wait(timeout=5) == 1
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def dismiss_startup_message(process):
    import ctypes
    import time
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumChildWindows.argtypes = (wintypes.HWND, callback_type, wintypes.LPARAM)
    user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and process.poll() is None:
        handle = user32.FindWindowW(None, 'MiniJMP startup error')
        if handle:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if pid.value == process.pid:
                texts = []
                def collect(child, _):
                    buffer = ctypes.create_unicode_buffer(2048)
                    user32.GetClassNameW(child, buffer, len(buffer))
                    if buffer.value == 'Static' and user32.GetWindowTextW(child, buffer, len(buffer)):
                        if buffer.value.strip():
                            texts.append(buffer.value)
                    return True
                callback = callback_type(collect)
                user32.EnumChildWindows(handle, callback, 0)
                # The dialog and OK button can appear before the message body.
                if texts:
                    user32.PostMessageW(handle, 0x0010, 0, 0)
                    return ' '.join(texts)
        time.sleep(0.05)
    pytest.fail('启动错误提示未出现')



def test_start_alias_enters_web_main(monkeypatch):
    import runpy
    entered = Mock(side_effect=SystemExit(17))
    monkeypatch.setattr(runpy, "run_module", entered)
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(ROOT / "start.py"), run_name="__main__")
    assert error.value.code == 17
    entered.assert_called_once_with("start_web", run_name="__main__")
