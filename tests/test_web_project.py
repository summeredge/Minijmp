from pathlib import Path

import pandas as pd

from start_web import Desktop


def test_web_project_new_save_and_save_as_keep_current_path(tmp_path):
    desktop = Desktop(None)
    first = tmp_path / 'first.dexpl'
    second = tmp_path / 'second.dexpl'
    choices = iter((first, second))
    desktop._file = lambda *_args, **_options: str(next(choices))
    desktop._workspace._add({'Sheet': pd.DataFrame({'A': [1, 2]})})
    desktop._dirty = True

    assert desktop.save_project()
    assert Path(desktop._project_path) == first
    assert first.exists()

    desktop._workspace._add({'Other': pd.DataFrame({'B': [3]})})
    desktop._dirty = True

    def unexpected_dialog(*_args, **_options):
        raise AssertionError('普通保存不应再次询问路径')

    desktop._file = unexpected_dialog
    assert desktop.save_project()
    assert len(desktop.datasets()) == 2

    desktop._file = lambda *_args, **_options: str(second)
    assert desktop.save_project(save_as=True)
    assert Path(desktop._project_path) == second
    assert second.exists()

    desktop._dirty = True
    desktop._can_discard = lambda: True
    assert desktop.new_project()
    assert desktop.datasets() == []
    assert desktop._project_path is None


def test_web_project_opens_and_keeps_path_for_save(tmp_path):
    source = tmp_path / 'source.dexpl'
    desktop = Desktop(None)
    desktop._workspace._add({'Sheet': pd.DataFrame({'A': [1, 2]})})
    desktop._file = lambda *_args, **_options: str(source)
    assert desktop.save_project()

    reopened = Desktop(None)
    reopened._file = lambda *_args, **_options: str(source)
    assert reopened.open_project()

    def unexpected_dialog(*_args, **_options):
        raise AssertionError('打开工程后的保存不应再次询问路径')

    reopened._file = unexpected_dialog
    assert reopened.save_project()
    assert Path(reopened._project_path) == source
