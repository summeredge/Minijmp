"""Regression checks for Web startup readiness and error cleanup."""
import ctypes
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import start_web


@pytest.mark.parametrize('fault', ['blocked_directory', 'access_denied'])
def test_web_main_warns_once_after_splash_if_log_unavailable(tmp_path, monkeypatch, fault):
    observed = []
    monkeypatch.setattr(start_web, 'sys', SimpleNamespace(platform='win32'))
    if fault == 'blocked_directory':
        monkeypatch.setattr(sys, 'frozen', True, raising=False)
        monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
        (tmp_path / 'MiniJMP').mkdir()
        (tmp_path / 'MiniJMP/log').write_text('not a directory', encoding='utf-8')
    else:
        monkeypatch.setattr(start_web, 'application_log_path', lambda: tmp_path / 'error.log')
        monkeypatch.setattr(RotatingFileHandler, '_open', Mock(side_effect=PermissionError('denied')))

    def warn(_parent, body, _title, _style):
        observed.append(body)
        return 1

    def run(*, startup_displayed):
        api = start_web.Desktop.__new__(start_web.Desktop)
        api._window = SimpleNamespace(set_title=Mock())
        api._startup_displayed = startup_displayed
        observed.append('started')
        api.workspace_displayed(True)
        api.workspace_displayed(True)

    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=SimpleNamespace(MessageBoxW=warn)), raising=False)
    monkeypatch.setattr(start_web, '_run_window', run)
    start_web.main(startup_displayed=lambda: observed.append('splash closed'))
    assert observed[:2] == ['started', 'splash closed']
    assert len(observed) == 3 and '无法写入诊断日志' in observed[2]


@pytest.mark.parametrize('writable', [False, True])
def test_web_main_propagates_startup_failure_and_releases_rotating_log(tmp_path, monkeypatch, writable):
    path = tmp_path / 'log' / 'error.log'
    if writable:
        path.parent.mkdir()
        path.write_bytes(b'x' * 1024**2)
    else:
        path.parent.touch()
    monkeypatch.setattr(start_web, 'application_log_path', lambda: path)
    before = list(logging.getLogger().handlers)
    launch = Mock(side_effect=RuntimeError('WebView startup failed'))
    monkeypatch.setattr(start_web, '_run_window', launch)
    with pytest.raises(RuntimeError, match='WebView startup failed'):
        start_web.main()
    launch.assert_called_once()
    assert logging.getLogger().handlers == before
    if writable:
        assert path.with_suffix('.log.1').stat().st_size == 1024**2
        assert 'WebView startup failed' in path.read_text(encoding='utf-8')


def test_catalog_does_not_report_that_workspace_was_painted():
    api = start_web.Desktop(None)
    observed = []
    api._window = SimpleNamespace(set_title=lambda title: observed.append(('title', title)))
    api._startup_displayed = lambda: observed.append(('close', None))

    assert api.analysis_options()
    assert observed == []
    api.workspace_displayed(True)
    assert observed == [('title', 'MiniJMP · 工作区'), ('close', None)]


def test_failed_frontend_can_discard_splash_and_keep_failure_title():
    api = start_web.Desktop(None)
    observed = []
    api._window = SimpleNamespace(set_title=observed.append)
    api._startup_displayed = lambda: observed.append('splash closed')

    api.workspace_displayed(False)

    assert observed == ['MiniJMP · 启动失败', 'splash closed']
    assert api._startup_displayed is None


def test_window_title_error_still_closes_startup_splash():
    api = start_web.Desktop(None)
    observed = []

    def fail(_title):
        raise RuntimeError('window not available')

    api._window = SimpleNamespace(set_title=fail)
    api._startup_displayed = lambda: observed.append('splash closed')

    with pytest.raises(RuntimeError, match='window not available'):
        api.workspace_displayed(True)
    assert observed == ['splash closed']


def test_frozen_bootstrap_closes_splash_before_showing_native_error(monkeypatch, tmp_path):
    observed = []

    class FakeSplash:
        def __init__(self, bitmap):
            assert bitmap == tmp_path / 'splash.bmp'
            self.open = True
            observed.append('splash shown')

        def close(self):
            if self.open:
                observed.append('splash closed')
                self.open = False

    def fail(**_kwargs):
        observed.append('workspace starting')
        raise RuntimeError('synthetic WebView startup error')

    def message(_parent, body, title, _style):
        observed.append((title, body))

    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path), raising=False)
    monkeypatch.setattr(sys, 'executable', 'C:/Fixture/MiniJMP.exe')
    monkeypatch.setitem(sys.modules, 'web_startup_splash', SimpleNamespace(StartupSplash=FakeSplash))
    monkeypatch.setitem(sys.modules, 'matplotlib', SimpleNamespace(use=lambda backend: None))
    monkeypatch.setitem(sys.modules, 'start_web', SimpleNamespace(main=fail))
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=SimpleNamespace(MessageBoxW=message)), raising=False)
    entry = Path(__file__).resolve().parents[1] / 'packaging' / 'windows_web_entrypoint.py'
    with pytest.raises(RuntimeError, match='synthetic WebView startup error'):
        runpy.run_path(str(entry))
    assert observed == ['splash shown', 'workspace starting', 'splash closed',
                        ('MiniJMP 启动失败', 'synthetic WebView startup error')]


@pytest.mark.parametrize('frozen', [False, True])
def test_web_window_uses_source_ico_or_embedded_executable_icon(tmp_path, monkeypatch, frozen):
    from unittest.mock import MagicMock

    view = MagicMock()
    shell = MagicMock()
    monkeypatch.setitem(sys.modules, 'webview', view)
    monkeypatch.setitem(sys.modules, 'webview.platforms',
                        SimpleNamespace(winforms=SimpleNamespace(renderer='edgechromium')))
    monkeypatch.setitem(sys.modules, 'minijmp_web_assets', SimpleNamespace(HTML='packaged'))
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(shell32=shell), raising=False)
    monkeypatch.setattr(sys, 'frozen', frozen, raising=False)
    monkeypatch.setattr(start_web, 'ROOT', tmp_path)
    if not frozen:
        frontend = tmp_path / 'web-ui' / 'dist'
        frontend.mkdir(parents=True)
        (frontend / 'index.html').write_text('source', encoding='utf-8')

    start_web._run_window()

    icon = None if frozen else str(tmp_path / 'icon' / 'icon_big.ico')
    view.start.assert_called_once_with(gui='edgechromium', http_server=False, icon=icon)
    if frozen:
        shell.SetCurrentProcessExplicitAppUserModelID.assert_not_called()
    else:
        shell.SetCurrentProcessExplicitAppUserModelID.assert_called_once_with('MiniJMP.Desktop')
