import pandas as pd
import pytest

from start_web import Desktop
from workspace_api import Workspace


def test_guard_rejects_whole_batch_and_keeps_undo_empty():
    api = Workspace()
    name, = api._add({'原表': pd.DataFrame({'甲': ['$1', '2'], '乙': ['7', '损坏']})})
    before = api.page(name)
    with pytest.raises(ValueError, match='乙：1 个（首个在第 2 行）'):
        api.convert_worksheet_columns(name, 'numeric', [0, 1], mode='float', reject_invalid_numeric=True)
    assert api.page(name) == before
    assert not api.edit_history(name)
    with pytest.raises(ValueError, match='请选择'):
        api.convert_worksheet_columns(name, 'numeric', [], mode='float', reject_invalid_numeric=True)
    assert api.page(name) == before


def test_guarded_selected_columns_restore_together():
    api = Workspace()
    name, = api._add({'原表': pd.DataFrame({'甲': ['$1', None], '乙': ['1.75', ' '], '不转换': ['bad', 'bad']})})
    before = api.page(name)
    api.convert_worksheet_columns(name, 'numeric', [0, 1], mode='float', reject_invalid_numeric=True)
    assert api.page(name) == [[1, 1.75, 'bad'], [None, None, 'bad']]
    assert api.edit_history(name) and api.page(name) == before
    assert not api.edit_history(name)


def test_navigator_width_persists_per_user_without_project_changes(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    desktop = Desktop(None)
    assert desktop.navigator_width() is None
    assert desktop.set_navigator_width(286)
    assert not desktop._dirty and desktop._project_path is None
    assert Desktop(None).navigator_width() == 286
    assert not desktop.set_navigator_width(481)
    assert not desktop.set_navigator_width(286.2)
    preference = tmp_path / 'MiniJMP' / 'navigator-width.txt'
    assert preference.read_bytes() == b'286'
    assert list(preference.parent.iterdir()) == [preference]
    preference.write_bytes(b'286 and tampered')
    assert desktop.navigator_width() is None
    preference.unlink()
    preference.mkdir()
    assert desktop.navigator_width() is None
    assert not desktop.set_navigator_width(200)
