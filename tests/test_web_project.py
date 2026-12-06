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


def test_web_pi_connection_masks_password_and_preserves_it_when_blank(tmp_path, monkeypatch):
    from pi_config import read_connection

    config = tmp_path / 'config.txt'
    config.write_text('Server=pi.example\nUser=operator\nPassword=secret\n', encoding='utf-8')
    monkeypatch.setattr('pi_settings.load_pi_paths', lambda: {'config_path': str(config)})
    monkeypatch.setattr('pi_settings.save_pi_paths', lambda values: None)
    desktop = Desktop(None)

    info = desktop.pi_config_info()
    assert info == {'config_path': str(config), 'exists': True, 'server': 'pi.example',
                    'user': 'operator', 'password_set': True}
    saved = desktop.save_pi_connection('new.example', 'next-user', '')
    assert saved['password_set'] is True
    assert read_connection(config) == {'server': 'new.example', 'user': 'next-user',
                                       'password': 'secret'}


def test_web_advanced_import_forces_options_for_unambiguous_csv(tmp_path):
    source = tmp_path / 'plain.csv'
    source.write_text('X,Y\n1,2\n3,4\n', encoding='utf-8')
    desktop = Desktop(None)
    desktop._file = lambda *_args, **_options: str(source)

    automatic = desktop.choose_import()
    assert automatic == {'csv': None}

    desktop._file = lambda *_args, **_options: str(source)
    advanced = desktop.choose_import(True)
    assert advanced['csv']['header'] is True
    assert advanced['csv']['delimiter'] == ','
    assert 'confirm' not in advanced['csv']
