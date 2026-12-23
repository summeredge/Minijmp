from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from base64 import b64encode
import json
import zipfile

import pandas as pd
import pytest

from start_web import Desktop

from PIL import Image

import io


def _rewrite_manifest_version(path, version):
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    manifest['version'] = version
    members['manifest.json'] = json.dumps(manifest, ensure_ascii=False).encode('utf-8')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)


def test_old_multiindex_without_level_copy_preserves_named_timezone(tmp_path):
    from worksheet_io import read_project_file, write_project_file

    dates = pd.DatetimeIndex(['2026-01-17 09:20:00', '2026-07-17 09:20:00.000000123'],
                             tz='America/New_York')
    index = pd.MultiIndex.from_arrays([dates, [1, 2]], names=['time', 'batch'])
    frame = pd.DataFrame({'x': [1, 2]}, index=index)
    path = tmp_path / 'legacy-zone.dexpl'
    write_project_file(path, {'Data': {'table': frame}})
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    # v1 stored the named zone in Arrow's pandas field declaration, without
    # the later duplicate of the MultiIndex levels in the project manifest.
    manifest = json.loads(members['manifest.json'])
    manifest['version'] = 1
    pandas_metadata = manifest['sheets'][0]['pandas']
    del pandas_metadata['minijmp_multi_index']
    assert any((field.get('metadata') or {}).get('timezone') == 'America/New_York'
               for field in pandas_metadata['columns'])
    members['manifest.json'] = json.dumps(manifest).encode()
    with zipfile.ZipFile(path, 'w') as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    project = read_project_file(path)
    pd.testing.assert_frame_equal(project['Data']['table'], frame, check_exact=True)
    write_project_file(path, project)
    pd.testing.assert_frame_equal(read_project_file(path)['Data']['table'], frame, check_exact=True)


def test_temporal_scalar_tags_read_older_iso_and_preserve_duration_units():
    from worksheet_io import _decode_json, _encode_json

    assert _decode_json({'$timestamp': '2026-01-17T09:20:00-05:00'}) == pd.Timestamp('2026-01-17T14:20:00Z')
    assert _decode_json({'$timedelta': 'P2DT0H0M0S'}) == pd.Timedelta(days=2)
    for unit in ('s', 'ms', 'us', 'ns'):
        before = pd.Timedelta(-2, unit=unit).as_unit(unit)
        after = _decode_json(_encode_json(before))
        assert after == before and after.unit == before.unit


@pytest.mark.parametrize('version', [1, 2, 3])
def test_legacy_archived_charts_still_open_and_resave_as_v4(tmp_path, version):
    from worksheet_io import read_project_file, write_project_file

    chart = chart_payload()
    record = dict(title='c', source='Sheet', source_label='Sheet', time='', blocks=[], chart=chart)
    project = {'Sheet': {'table': pd.DataFrame({'x': [1]})}, 'meta': {'results': [record]}}
    legacy = tmp_path / 'legacy.dexpl'
    write_project_file(legacy, project)
    # Writers before v4 archived the chart payload but kept the manifest at v1
    # or v2; with layouts the same archive was labelled v3.
    _rewrite_manifest_version(legacy, version)
    assert read_project_file(legacy)['meta']['results'][0]['chart'] == chart

    resaved = tmp_path / 'resaved.dexpl'
    write_project_file(resaved, read_project_file(legacy))
    with zipfile.ZipFile(resaved) as archive:
        assert json.loads(archive.read('manifest.json'))['version'] == 4
    assert read_project_file(resaved)['meta']['results'][0]['chart'] == chart


def test_legacy_v1_inline_chart_still_opens(tmp_path):
    from worksheet_io import read_project_file, write_project_file

    chart = chart_payload()
    record = dict(title='c', source='Sheet', source_label='Sheet', time='', blocks=[], chart=chart)
    project = {'Sheet': {'table': pd.DataFrame({'x': [1]})}, 'meta': {'results': [record]}}
    path = tmp_path / 'inline.dexpl'
    write_project_file(path, project)
    # A genuine v1 writer kept the chart inline in the manifest; make the
    # fixture match that shape instead of only relabelling an external archive.
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    manifest['version'] = 1
    manifest['results'][0]['chart'] = chart
    members['manifest.json'] = json.dumps(manifest, ensure_ascii=False).encode('utf-8')
    members.pop('results/chart_0001.json')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    assert read_project_file(path)['meta']['results'][0]['chart'] == chart


def test_indexed_projects_are_labelled_by_content_requirement(tmp_path):
    from worksheet_io import read_project_file, write_project_file

    values = [9007199254740993, 9007199254740995]
    index = pd.MultiIndex.from_arrays([values, ['A', 'B']], names=['id', 'tag'])
    plain = tmp_path / 'plain-index.dexpl'
    write_project_file(plain, {'Sheet': {'table': pd.DataFrame({'x': [1, 2]}, index=index)}})
    with zipfile.ZipFile(plain) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    # Without missing codes the Parquet columns already carry these values.
    assert manifest['version'] == 1

    gap = pd.MultiIndex(levels=[pd.Index(values), pd.Index(['A', 'B'])],
                        codes=[[0, -1, 1], [0, -1, 1]], names=['id', 'tag'])
    inserted = tmp_path / 'inserted-index.dexpl'
    write_project_file(inserted, {'Sheet': {'table': pd.DataFrame({'x': [1, 2, 3]}, index=gap)}})
    with zipfile.ZipFile(inserted) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    # A v1–v3 reader would read the integer level back through float.
    assert manifest['version'] == 4
    restored = read_project_file(inserted)['Sheet']['table'].index
    assert restored.levels[0].tolist() == values
    assert restored.codes[0].tolist() == [0, -1, 1]

    single = tmp_path / 'single-index.dexpl'
    nullable = pd.Index(pd.array([values[0], None, values[1]], dtype='Int64'), name='id')
    write_project_file(single, {'Sheet': {'table': pd.DataFrame({'x': [1, 2, 3]}, index=nullable)}})
    with zipfile.ZipFile(single) as archive:
        manifest = json.loads(archive.read('manifest.json'))
    assert manifest['version'] == 4
    reopened = read_project_file(single)['Sheet']['table'].index
    assert [str(value) for value in reopened] == [str(values[0]), '<NA>', str(values[1])]


def _png():
    buffer = io.BytesIO()
    Image.new('RGB', (2, 2)).save(buffer, format='PNG')
    return buffer.getvalue()


PNG = _png()


def test_project_external_reports_round_trip_and_reject_oversize(tmp_path, monkeypatch):
    import project_results
    from worksheet_io import read_project_file, write_project_file

    path = tmp_path / 'reports.dexpl'
    blocks = [{'text': '统计' * 3_000_000}]
    record = dict(title='统计', source='Sheet', source_label='Sheet', time='', blocks=blocks)
    data = {'Sheet': {'table': pd.DataFrame({'x': [1]})},
            'meta': {'results': [record, dict(record, title='另一份报告')]}}
    write_project_file(path, data)
    before = path.read_bytes()
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['version'] == 4
        assert archive.getinfo('manifest.json').file_size < 4096
        assert archive.getinfo('results/report_0001.json').file_size > 16 * 1024**2
    assert read_project_file(path)['meta']['results'] == data['meta']['results']

    monkeypatch.setattr(project_results, 'MAX_REPORT_BYTES', 1024)
    with pytest.raises(ValueError, match='单报告容量'):
        write_project_file(path, data)
    assert path.read_bytes() == before


def chart_payload(source='Sheet'):
    return {'kind': 'scatter', 'data': {
        'count': 1, 'source': source, 'x_label': 'X', 'y_label': 'Y', 'points': '[[1,2]]',
        'grid': False, 'show_legend': False}}


@pytest.mark.parametrize('results, version, members', [
    ([dict(title='t', source='Sheet', source_label='Sheet', time='', blocks=[], png=PNG)], 1, ()),
    ([dict(title='t', source='Sheet', source_label='Sheet', time='', blocks=[],
           chart=chart_payload())], 4, ('results/chart_0001.json',)),
    ([dict(title='t', source='Sheet', source_label='Sheet', time='',
           blocks=[{'text': '报告'}])], 4, ('results/report_0001.json',)),
    ([dict(title='t', source='Sheet', source_label='Sheet', time='', blocks=[], png=PNG),
      dict(title='c', source='Sheet', source_label='Sheet', time='', blocks=[], chart=chart_payload()),
      dict(title='r', source='Sheet', source_label='Sheet', time='', blocks=[{'text': '报告'}])],
     4, ('results/chart_0002.json', 'results/report_0003.json')),
])
def test_project_version_follows_external_members(tmp_path, results, version, members):
    from worksheet_io import read_project_file, write_project_file

    path = tmp_path / 'version.dexpl'
    data = {'Sheet': {'table': pd.DataFrame({'x': [1]})}, 'meta': {'results': results}}
    write_project_file(path, data)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['version'] == version
        for member in members:
            assert archive.getinfo(member).file_size > 0
    restored = read_project_file(path)
    assert restored['meta']['results'][0]['blocks'] == results[0]['blocks']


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
    assert desktop.datasets() == [dict(name='工作表1', rows=20, columns=5, filtered=False)]
    assert [item['name'] for item in desktop.schema('工作表1')] == list('abcde')
    assert desktop.active_sheet() == '工作表1'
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


def test_web_project_persists_selected_worksheet(tmp_path):
    path = tmp_path / 'active.dexpl'
    source = Desktop(None)
    source._workspace._add({'First': pd.DataFrame({'x': [1]}), 'Second': pd.DataFrame({'x': [2]})})
    source._file = lambda *args, **kwargs: str(path)
    assert source.save_project(active_sheet='Second')
    target = Desktop(None)
    target._file = lambda *args, **kwargs: str(path)
    assert [item['name'] for item in target.open_project()] == ['First', 'Second']
    assert target.active_sheet() == 'Second'


@pytest.mark.parametrize('choice', ['save', 'discard', 'cancel'])
def test_new_project_respects_unsaved_choice(tmp_path, choice):
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1]}), 'B': pd.DataFrame({'x': [2]})})
    desktop.display_settings('B', activate=True)
    desktop._dirty = True
    path = tmp_path / 'saved.dexpl'
    desktop._file = lambda *args, **kwargs: str(path)
    desktop._unsaved_choice = lambda: choice
    assert desktop.new_project() is (choice != 'cancel')
    assert desktop._dirty is (choice == 'cancel')
    assert [item['name'] for item in desktop.datasets()] == (['A', 'B'] if choice == 'cancel' else ['工作表1'])
    assert path.exists() is (choice == 'save')
    if path.exists():
        from worksheet_io import read_project_file

        assert read_project_file(path)['meta']['active'] == 'B'


def test_cancelled_save_before_open_keeps_current_project(tmp_path):
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1]})})
    desktop._dirty = True
    desktop._unsaved_choice = lambda: 'save'
    desktop._file = lambda *_args, save_as=None: None if save_as else str(tmp_path / 'other.dexpl')
    assert desktop.open_project() is None
    assert desktop._dirty
    assert [item['name'] for item in desktop.datasets()] == ['A']


def test_result_navigation_reads_legacy_state_and_resaves_selection(tmp_path):
    from worksheet_io import write_project_file

    legacy = tmp_path / 'legacy.dexpl'
    desktop = Desktop(None)
    workspace = desktop._workspace
    workspace._add({'A': pd.DataFrame({'x': [1, 2, 3]})})
    workspace.analyze('A', 'describe', [0], remember=True)
    workspace.analyze('A', 'describe', [0], remember=True)
    project = {**workspace._project, 'meta': {**workspace._project['meta'],
                                             'navigation': {'visible': False, 'selected': 1}}}
    write_project_file(legacy, project)
    desktop._file = lambda *args, **kwargs: str(legacy)
    assert desktop.open_project()
    assert desktop.project_navigation() == {'visible': False, 'selected': 1}
    assert desktop.result_snapshot(1)['report']
    assert desktop.save_project(navigation={'visible': True, 'selected': 0})
    assert desktop.open_project()
    assert desktop.project_navigation() == {'visible': True, 'selected': 0}


def test_desktop_save_downgrades_invalid_design_only_after_success(tmp_path, monkeypatch):
    import workspace_api
    from doe_bbd import create_bbd
    from doe_core import DesignSpec, FactorSpec
    from worksheet_io import read_project_file

    desktop = Desktop(None)
    desktop._window = object()
    factors = tuple(FactorSpec(key, key, -1, 1) for key in 'ABC')
    frame, metadata = create_bbd(DesignSpec('bbd', factors, ('Y',), seed=2, design_type='box_behnken'))
    valid_name = desktop._workspace._add_design(frame, metadata, '有效设计')
    invalid = frame.drop(columns=[metadata['column_map']['responses']['Y']])
    invalid_name = desktop._workspace._add_design(invalid, metadata, '失效设计')
    desktop._dirty = True
    path = tmp_path / 'designs.dexpl'
    desktop._file = lambda *args, **kwargs: str(path)
    warnings = []
    desktop._warn_downgraded_designs = warnings.append

    def fail_write(*args):
        raise OSError('测试保存失败')

    with monkeypatch.context() as patch:
        patch.setattr(workspace_api, 'write_project_file', fail_write)
        with pytest.raises(OSError, match='测试保存失败'):
            desktop.save_project()
    assert desktop._dirty and not warnings
    assert 'doe' in desktop._workspace._project[invalid_name]['meta']

    assert desktop.save_project()
    assert list(warnings[0]) == [invalid_name]
    assert 'doe' not in desktop._workspace._project[invalid_name]['meta']
    saved = read_project_file(path)
    assert 'doe' in saved[valid_name]['meta']
    assert 'doe' not in saved[invalid_name]['meta']
    pd.testing.assert_frame_equal(saved[invalid_name]['table'], invalid)


def test_native_close_refuses_while_a_worker_holds_workspace_lock():
    desktop = Desktop(None)
    with desktop._lock:
        assert desktop._closing() is False


def _pi_default_root(tmp_path, monkeypatch):
    import pi_reader

    root = tmp_path / 'app'
    config = root / 'PIReader' / 'config.txt'
    config.parent.mkdir(parents=True)
    monkeypatch.setattr(pi_reader, 'application_root', lambda: root)
    monkeypatch.delenv('PI_CONFIG', raising=False)
    monkeypatch.setattr(pi_reader, '_session_config_path', None)
    return config


def test_web_pi_default_config_saves_connection_and_preserves_blank_password(
        tmp_path, monkeypatch):
    from pi_config import read_connection

    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=pi.example\nUser=operator\nPassword=secret\n', encoding='utf-8')
    desktop = Desktop(None)

    info = desktop.pi_config_info()
    assert info.pop('loaded') is True
    original_revision = info.pop('connection_revision')
    assert info == {'config_path': str(config), 'exists': True, 'server': 'pi.example',
                    'user': 'operator', 'password_set': True, 'sdk': 'AF', 'missing': False}
    saved = desktop.save_pi_connection('new.example', 'next-user', '')
    assert saved.pop('loaded') is True
    assert saved.pop('connection_revision') != original_revision
    assert saved == {'config_path': str(config), 'exists': True, 'server': 'new.example',
                     'user': 'next-user', 'password_set': True, 'sdk': 'AF', 'missing': False}
    assert read_connection(config) == {'server': 'new.example', 'user': 'next-user',
                                       'password': 'secret'}

    desktop.save_pi_connection('final.example', 'final-user', 'new-password')
    assert read_connection(config) == {'server': 'final.example', 'user': 'final-user',
                                       'password': 'new-password'}


def test_web_pi_sdk_switch_persists_and_is_reported(tmp_path, monkeypatch):
    from pi_config import read_sdk

    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=pi.example\nUser=operator\nPassword=secret\n', encoding='utf-8')
    desktop = Desktop(None)

    saved = desktop.save_pi_connection('pi.example', 'operator', '', str(config), 'PI')
    assert saved['sdk'] == 'PI'
    assert read_sdk(config) == 'PI'
    saved = desktop.save_pi_connection('pi.example', 'operator', '', str(config), 'AF')
    assert saved['sdk'] == 'AF'
    assert read_sdk(config) == 'AF'


def test_web_pi_selected_config_is_used_for_info_save_search_read_and_import(
        tmp_path, monkeypatch):
    from pi_config import read_connection
    import pi_reader

    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=default.example\n', encoding='utf-8')
    chosen = tmp_path / 'other.txt'
    chosen.write_text('Server=chosen.example\nUser=operator\nPassword=secret\n',
                      encoding='utf-8')
    desktop = Desktop(None)
    desktop._file = lambda *_args, **_options: str(chosen)
    assert Path(desktop.choose_pi_config()) == chosen
    assert desktop.set_pi_config(str(chosen))['config_path'] == str(chosen)
    assert desktop.pi_config_info()['config_path'] == str(chosen)

    seen = []

    def search_pi_tags(mask, *, config_path=None):
        seen.append(('search', mask, config_path))
        return {'tags': ['TAG.A'], 'count': 1, 'truncated': False, 'message': ''}

    def read_pi_data(tags, start, end, interval, *, config_path=None):
        seen.append(('read', tuple(tags), config_path))
        return pd.DataFrame({'TAG.A': [1.0]})

    monkeypatch.setattr('pi_reader.search_pi_tags', search_pi_tags)
    monkeypatch.setattr('pi_reader.read_pi_data', read_pi_data)
    desktop.search_pi('TAG*')
    assert desktop.read_pi('session-1', ['TAG.A'], '*-1h', '*', '5m')
    desktop.commit_pi('session-1')
    assert seen == [('search', 'TAG*', str(chosen)),
                    ('read', ('TAG.A',), str(chosen))]

    saved = desktop.save_pi_connection('saved.example', 'next-user', '')
    assert saved['config_path'] == str(chosen)
    assert read_connection(chosen) == {'server': 'saved.example', 'user': 'next-user',
                                       'password': 'secret'}
    assert read_connection(config) == {'server': 'default.example', 'user': '',
                                       'password': ''}

    # A different file is selected explicitly before it is saved.
    third = tmp_path / 'third.txt'
    third.write_text('Server=third.example\nPassword=old\n', encoding='utf-8')
    assert desktop.set_pi_config(str(third))['exists'] is True
    saved = desktop.save_pi_connection('third.example', 'operator', '')
    assert saved.pop('loaded') is True
    assert saved.pop('connection_revision')
    assert saved == {'config_path': str(third), 'exists': True, 'server': 'third.example',
                     'user': 'operator', 'password_set': True, 'sdk': 'AF', 'missing': False}
    assert read_connection(third)['password'] == 'old'
    desktop.read_pi('session-2', ['TAG.A'], '*-1h', '*', '5m')
    assert seen[-1] == ('read', ('TAG.A',), str(third))

    # Saving always edits the active file, not one remembered elsewhere.
    saved = desktop.save_pi_connection('again.example', 'operator', 'pw')
    assert saved['config_path'] == str(third)
    assert pi_reader.resolve_config_path() == third.resolve()

    first = tmp_path / 'first.txt'
    first.write_text('Server=first.example\n', encoding='utf-8')
    desktop.set_pi_config(str(first))
    desktop.save_pi_connection('final.example', 'final-user', '')
    assert read_connection(first)['server'] == 'final.example'
    assert read_connection(third)['server'] == 'again.example'


def test_web_pi_restart_returns_to_default_config(tmp_path, monkeypatch):
    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=default.example\n', encoding='utf-8')
    chosen = tmp_path / 'other.txt'
    chosen.write_text('Server=chosen.example\n', encoding='utf-8')
    desktop = Desktop(None)
    assert desktop.set_pi_config(str(chosen))['config_path'] == str(chosen)

    import pi_reader
    pi_reader.select_config_path(None)
    restarted = Desktop(None)
    assert restarted.pi_config_info()['config_path'] == str(config)


def test_web_pi_actions_reject_unconfirmed_expected_path(tmp_path, monkeypatch):
    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=old.example\n', encoding='utf-8')
    alternate = tmp_path / 'alternate-config.txt'
    alternate.write_text('Server=other.example\nPassword=synthetic\n', encoding='utf-8')
    before = (config.read_bytes(), alternate.read_bytes())
    desktop = Desktop(None)

    def no_native(*args, **kwargs):
        pytest.fail('No PI call is allowed for a mismatched config path')

    monkeypatch.setattr(desktop._workspace, 'search_pi', no_native)
    monkeypatch.setattr(desktop._workspace, 'read_pi', no_native)
    for wrong in ('', str(alternate)):
        with pytest.raises(ValueError, match='PI 配置已切换'):
            desktop.save_pi_connection('old.example', 'old-user', '', wrong)
        with pytest.raises(ValueError, match='PI 配置已切换'):
            desktop.search_pi('TAG*', wrong)
        with pytest.raises(ValueError, match='PI 配置已切换'):
            desktop.read_pi('session', ['TAG.A'], '*-1h', '*', '5m', wrong)
    assert (config.read_bytes(), alternate.read_bytes()) == before

    missing = tmp_path / 'missing-config.txt'
    info = desktop.set_pi_config(str(missing))
    assert info['loaded'] is False and info['missing'] is True
    saved = desktop.save_pi_connection('old.example', 'old-user', '', str(missing))
    assert saved['loaded'] is True and saved['exists'] is True and saved['missing'] is False
    assert missing.exists()
    from pi_config import read_connection
    assert read_connection(missing) == {'server': 'old.example', 'user': 'old-user', 'password': ''}


def test_web_pi_connection_revision_compares_effective_fields_only(tmp_path, monkeypatch):
    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=pi.example\nPassword=synthetic-old\nInterval=5m\n', encoding='utf-8')
    desktop = Desktop(None)
    info = desktop.pi_config_info()
    assert info['loaded'] and info == desktop.set_pi_config(str(config))
    assert info['password_set'] and len(info['connection_revision']) == 64
    assert 'synthetic-old' not in str(info)
    config.write_text('Server=pi.example\nPassword=synthetic-old\nInterval=1m\n', encoding='utf-8')
    assert info == desktop.set_pi_config(str(config))
    config.write_text('Server=pi.example\nPassword=synthetic-new\nInterval=1m\n', encoding='utf-8')
    assert desktop.set_pi_config(str(config))['connection_revision'] != info['connection_revision']


def test_pi_path_choice_is_not_persisted_anywhere():
    root = Path(__file__).resolve().parents[1]
    for path in [root / 'code' / name for name in (
            'pi_config.py', 'pi_reader.py')] + [root / 'start_web.py']:
        source = path.read_text(encoding='utf-8')
        for banned in ('winreg', 'HKCU', 'Software\\MiniJMP', 'pi_import_paths'):
            assert banned not in source, f'{path.name} still mentions {banned}'


def test_pi_config_writes_only_the_active_file_and_preserves_unedited_password(tmp_path):
    from pi_config import read_connection, write_connection

    config = tmp_path / 'config.txt'
    config.write_text('Server=old\nUser=old-user\nPassword=old-secret\nInterval=1m\n',
                      encoding='utf-8')
    current = read_connection(config)
    write_connection(config, dict(server='new', user='new-user',
                                  password=current['password']))
    assert read_connection(config) == {'server': 'new', 'user': 'new-user',
                                       'password': 'old-secret'}
    assert config.read_text(encoding='utf-8').endswith('Interval=1m\n')


def test_web_pi_import_commits_only_after_confirmation(monkeypatch):
    expected = pd.DataFrame({'TAG.A': [1.0, 2.0]})
    calls = []

    def read_pi_data(tags, start, end, interval, *, config_path=None):
        calls.append((tags, start, end, interval, config_path))
        return expected.copy()

    monkeypatch.setattr('pi_reader.read_pi_data', read_pi_data)
    desktop = Desktop(None)

    assert desktop.read_pi('session-1', ['TAG.A'], '*-1h', '*', '5m')
    assert desktop.datasets() == []
    assert desktop._dirty is False

    datasets = desktop.commit_pi('session-1')
    assert datasets == [dict(name='PI 数据', rows=2, columns=1, filtered=False)]
    assert desktop._workspace.page('PI 数据', 0, 2) == [[1.0], [2.0]]
    assert desktop._dirty is True
    from pi_reader import resolve_config_path
    assert calls == [(['TAG.A'], '*-1h', '*', '5m', str(resolve_config_path()))]
    assert desktop.import_pi(['TAG.A'], '*-1h', '*', '5m')
    assert calls[-1] == (['TAG.A'], '*-1h', '*', '5m', str(resolve_config_path()))


def test_empty_pi_commit_leaves_workspace_clean_and_consumes_pending_request(monkeypatch):
    from pi_reader import _read_reader_json

    empty = _read_reader_json({'columns': ['Timestamp', 'F'], 'data': []})
    monkeypatch.setattr('pi_reader.read_pi_data', lambda *args, **kwargs: empty)
    desktop = Desktop(None)
    assert desktop.read_pi('empty', ['F'], '*-1h', '*', '1m')
    with pytest.raises(ValueError, match='查询结果为空'):
        desktop.commit_pi('empty')
    assert desktop.datasets() == []
    assert not desktop._dirty
    assert desktop.commit_pi('empty') is None


def test_web_pi_import_cancel_discards_late_workspace_result(monkeypatch):
    expected = pd.DataFrame({'TAG.A': [1.0, 2.0]})
    started = Event()
    release = Event()

    def read_pi_data(*_args, **_kwargs):
        started.set()
        assert release.wait(timeout=5)
        return expected.copy()

    monkeypatch.setattr('pi_reader.read_pi_data', read_pi_data)
    desktop = Desktop(None)

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(desktop.read_pi, 'session-2', ['TAG.A'], '*-1h', '*', '5m')
            assert started.wait(timeout=5)
            assert desktop.cancel_pi('session-2')
            assert desktop.datasets() == []
            assert desktop._dirty is False
            release.set()
            assert future.result(timeout=5) is False

        assert desktop.commit_pi('session-2') is None
        assert desktop.datasets() == []
        assert desktop._dirty is False
    finally:
        release.set()


def test_web_pi_import_cancel_discards_staged_frame(monkeypatch):
    monkeypatch.setattr('pi_reader.read_pi_data', lambda *_args, **_kwargs: pd.DataFrame({'TAG.A': [1.0]}))
    desktop = Desktop(None)

    assert desktop.read_pi('session-3', ['TAG.A'], '*-1h', '*', '5m')
    assert desktop.cancel_pi('session-3')
    assert desktop.commit_pi('session-3') is None
    assert desktop.datasets() == []
    assert desktop._dirty is False


def test_workspace_pi_import_keeps_sync_commit_semantics(monkeypatch):
    from workspace_api import Workspace

    expected = pd.DataFrame({'TAG.A': [1.0, 2.0]})

    def read_pi_data(tags, start, end, interval, *, config_path=None):
        assert (tags, start, end, interval) == (['TAG.A'], '*-1h', '*', '5m')
        return expected.copy()

    monkeypatch.setattr('pi_reader.read_pi_data', read_pi_data)
    workspace = Workspace()

    assert workspace.import_pi(['TAG.A'], '*-1h', '*', '5m') == ['PI 数据']
    assert workspace.list_datasets() == [dict(name='PI 数据', rows=2, columns=1, filtered=False)]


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


def test_web_csv_reopens_confirmation_when_encoding_fails_after_sample(tmp_path):
    from worksheet_core.csv_import import SAMPLE_BYTES

    source = tmp_path / 'late-encoding.csv'
    source.write_bytes(b'X,Y\n' + b'1,2\n' * (SAMPLE_BYTES // 4 + 1) + '3,中文\n'.encode('gb18030'))
    desktop = Desktop(None)
    desktop._file = lambda *args, **kwargs: str(source)
    assert desktop.choose_import() == {'csv': None}
    result = desktop.import_file(None)
    assert result['csv']['encoding'] == 'gb18030'
    assert desktop.datasets() == []
    assert not desktop._dirty
    assert desktop.import_file(result['csv'])[0]['name'] == 'late-encoding'
    assert desktop._workspace._frame('late-encoding').iloc[-1, 1] == '中文'


def test_web_export_defaults_to_excel_and_accepts_csv(tmp_path):
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1, 2]})})
    seen = []
    targets = iter((tmp_path / 'output', tmp_path / 'visible.csv'))

    def choose(filters, *, save_as=None):
        seen.append((filters, save_as))
        return str(next(targets))

    desktop._file = choose
    assert desktop.export_dataset_dialog('A')
    assert seen[0] == (('Excel (*.xlsx)', 'CSV (*.csv)'), '工作表.xlsx')
    assert (tmp_path / 'output.xlsx').exists()
    desktop._workspace.filter_dataset('A', 0, '2')
    assert desktop.export_dataset_dialog('A')
    assert pd.read_csv(tmp_path / 'visible.csv')['x'].tolist() == [2]


def test_project_archives_seven_large_interactive_charts_without_manifest_bloat(tmp_path):
    from worksheet_io import read_project_file, write_project_file

    path = tmp_path / 'charts.dexpl'
    points = b64encode(bytes(range(256)) * 6250).decode('ascii')       # 100,000 XY pairs
    rows = b64encode(b'\x01\x00\x00\x00' * 100_000).decode('ascii')   # 100,000 source rows
    charts = [
        {'kind': 'scatter', 'data': {
            'x_label': 'X', 'y_label': 'Y', 'count': 100_000, 'points': points,
            'source_rows': rows, 'source': 'Sheet', 'source_snapshot': 'snapshot',
        }} for _ in range(7)
    ]
    results = [
        {'title': f'图 {index}', 'time': '2026-12-09 10:00', 'source': 'Sheet',
         'source_label': 'Sheet', 'blocks': [], 'chart': chart}
        for index, chart in enumerate(charts, 1)
    ]
    project = {'Sheet': {'table': pd.DataFrame({'x': [1, 2]}), 'meta': {}},
               'meta': {'results': results}}
    write_project_file(path, project)

    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert archive.getinfo('manifest.json').file_size < 16 * 1024**2
        assert manifest['results'][0]['chart'] == {'file': 'results/chart_0001.json'}
        assert all(f'results/chart_{index:04d}.json' in archive.namelist() for index in range(1, 8))
        assert all(archive.getinfo(f'results/chart_{index:04d}.json').file_size > 1_000_000
                   for index in range(1, 8))

    reopened = read_project_file(path)
    assert [record['chart'] for record in reopened['meta']['results']] == charts

    before = path.read_bytes()
    broken = {'Sheet': {'table': pd.DataFrame({'x': [1, 2]}), 'meta': {}},
              'meta': {'results': [{'title': 'bad', 'time': '', 'source': 'Sheet',
                                    'source_label': 'Sheet', 'blocks': [],
                                    'chart': {'kind': 'scatter', 'data': {'count': float('nan')}}}]}}
    with pytest.raises(ValueError):
        write_project_file(path, broken)
    assert path.read_bytes() == before


def test_project_chart_member_capacity_boundary(tmp_path, monkeypatch):
    import project_results
    from worksheet_io import read_project_file, write_project_file

    chart = {'kind': 'scatter', 'data': dict(count=0, x_label='横轴', y_label='纵轴', points='')}
    record = dict(title='图', time='', source='Sheet', source_label='Sheet', blocks=[], chart=chart)
    project = {'Sheet': {'table': pd.DataFrame({'x': [1]})}, 'meta': {'results': [record]}}
    size = len(json.dumps(chart, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    path = tmp_path / 'boundary.dexpl'
    monkeypatch.setattr(project_results, 'MAX_CHART_BYTES', size)
    write_project_file(path, project)
    assert read_project_file(path)['meta']['results'][0]['chart'] == chart
    before = path.read_bytes()
    chart['data']['x_label'] += 'a'
    with pytest.raises(ValueError, match='单图容量'):
        write_project_file(path, project)
    assert path.read_bytes() == before


def test_project_rejects_400k_row_16_series_trend_without_replacing_file(tmp_path):
    import numpy as np
    from workspace_api import Workspace
    from worksheet_io import read_project_file, write_project_file

    path = tmp_path / 'trend.dexpl'
    initial = {'Sheet': {'table': pd.DataFrame({'x': [123]})}}
    write_project_file(path, initial)
    before = path.read_bytes()
    workspace = Workspace()
    values = np.arange(400_000, dtype=float)
    frame = pd.DataFrame({f'X{i}': values + i for i in range(16)})
    name, = workspace._add({'Sheet': frame})
    chart = workspace.time_trend_data(name, list(range(16)), {'sample_order': True})
    assert chart['count'] == 400_000 and len(chart['series']) == 16
    record = dict(title='趋势图', time='', source=name, source_label=name, blocks=[],
                  chart=dict(kind='time_trend', data=chart))
    with pytest.raises(ValueError, match='单图容量'):
        write_project_file(path, {name: {'table': frame}, 'meta': {'results': [record]}})
    assert path.read_bytes() == before
    assert read_project_file(path)['Sheet']['table']['x'].tolist() == [123]


def test_pi_config_choice_keeps_display_and_actions_on_one_path(tmp_path, monkeypatch):
    import pi_reader

    config = _pi_default_root(tmp_path, monkeypatch)
    config.write_text('Server=default.example\n', encoding='utf-8')
    invalid = tmp_path / 'invalid.txt'
    invalid.write_text('not a PI connection file\n', encoding='utf-8')
    # An unreadable path may still be chosen; saving then creates its config.
    desktop = Desktop(None)
    desktop._file = lambda *_args, **_options: str(invalid)
    assert Path(desktop.choose_pi_config()) == invalid
    info = desktop.set_pi_config(str(invalid))
    assert info['exists'] is False
    assert info['config_path'] == str(invalid)
    # The dialog shows what it chose, and that is what saving/retrying uses.
    assert pi_reader.resolve_config_path() == invalid.resolve()
    saved = desktop.save_pi_connection('recovered.example', 'operator', '')
    assert saved.pop('loaded') is True
    assert saved.pop('connection_revision')
    assert saved == {'config_path': str(invalid), 'exists': True,
                     'server': 'recovered.example', 'user': 'operator',
                     'password_set': False, 'sdk': 'AF', 'missing': False}
    assert desktop.pi_config_info()['config_path'] == str(invalid)

    valid = tmp_path / 'valid.txt'
    valid.write_text('Server=pi.example\nUser=operator\nPassword=\n', encoding='utf-8')
    desktop._file = lambda *_args, **_options: str(valid)
    assert Path(desktop.choose_pi_config()) == valid
    assert desktop.set_pi_config(str(valid))['exists'] is True
    assert pi_reader.resolve_config_path() == valid.resolve()
    assert desktop.pi_config_info()['config_path'] == str(valid)


def test_cancelled_capability_analysis_before_commit_publishes_nothing():
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1, 2, 3]})})

    def interrupted(*_args, **kwargs):
        kwargs['cancel'].set()
        raise InterruptedError('分析已取消。')

    desktop._workspace.analyze = interrupted
    assert desktop.analyze('A', 'process_capability', [0], {}) is None
    assert desktop._dirty is False


def test_cancel_after_workspace_commit_returns_success():
    desktop = Desktop(None)
    desktop._workspace._add({'A': pd.DataFrame({'x': [1, 2, 3]})})

    def committed(*_args, **kwargs):
        kwargs['cancel'].set()
        return {'result_index': 0}

    desktop._workspace.analyze = committed
    assert desktop.analyze('A', 'process_capability', [0], {}) == {'result_index': 0}
    assert desktop._dirty is True


def test_workspace_cancel_boundary_keeps_history_and_flags_commit():
    from workspace_api import Workspace

    workspace = Workspace()
    name, = workspace._add({'A': pd.DataFrame({'x': [1, 2, 3, 4, 5]})})
    cancel = Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        workspace.analyze(name, 'describe', [0], remember=True, cancel=cancel)
    assert workspace.result_history() == []
    result = workspace.analyze(name, 'describe', [0], remember=True)
    assert result['result_index'] == 0


def test_real_capability_cancel_before_commit_registers_nothing(tmp_path):
    from workspace_api import Workspace

    workspace = Workspace()
    name, = workspace._add({'A': pd.DataFrame({'x': [1, 2, 3, 4, 5, 6, 7, 8]})})
    cancel = Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        workspace.analyze(name, 'process_capability', [0], remember=True, cancel=cancel,
                          parameters={'lsl': 0, 'usl': 10})
    assert workspace.result_history() == []
    result = workspace.analyze(name, 'process_capability', [0], remember=True,
                               parameters={'lsl': 0, 'usl': 10})
    assert result['result_index'] == 0 and workspace.result_history()
    path = tmp_path / 'capability.dexpl'
    workspace.save_project(path)
    assert path.exists()


def test_cancel_during_result_rendering_keeps_committed_result(tmp_path, monkeypatch):
    import project_results
    from workspace_api import Workspace

    workspace = Workspace()
    name, = workspace._add({'A': pd.DataFrame({'x': [1, 2, 3, 4, 5, 6, 7, 8]})})
    cancel = Event()
    rendered = []
    real_figure_png = project_results.figure_png

    def render(figure, **kwargs):
        rendered.append(figure)
        cancel.set()
        return real_figure_png(figure, **kwargs)

    monkeypatch.setattr(project_results, 'figure_png', render)
    result = workspace.analyze(name, 'process_capability', [0], remember=True, cancel=cancel,
                               parameters={'lsl': 0, 'usl': 10})
    assert rendered
    assert result['result_index'] == 0
    assert len(workspace.result_history()) == 1


def test_pls_cv_rejection_keeps_previous_prediction_target(tmp_path):
    from workspace_api import Workspace

    workspace = Workspace()
    workspace._add({'A': pd.DataFrame({'x1': [1, 2, 3, 4, 5, 6, 7, 8],
                                       'x2': [2, 1, 4, 3, 6, 5, 8, 7],
                                       'Y': [2, 4, 6, 8, 10, 12, 14, 16]}),
                    'B': pd.DataFrame({'x1': [1, 3], 'x2': [2, 4]}),
                    'C': pd.DataFrame({'x1': [2, 5], 'x2': [3, 6]})})
    result = workspace.analyze('A', 'regression_pls', [2, 0, 1], remember=True,
                               parameters={'cv': 0, 'n_components': 1,
                                           'prediction_dataset': 'B', 'chart': 'prediction'})
    index = result['result_index']
    assert result['prediction_sheet'] == 'B'
    before = workspace.result_snapshot(index)
    history = workspace.result_history()[index]
    with pytest.raises(ValueError, match='交叉验证'):
        workspace.update_regression_result(index, 'cv', 'C')
    assert workspace.result_snapshot(index) == before
    assert workspace.result_history()[index] == history
    updated = workspace.update_regression_result(index, 'prediction', 'C')
    assert updated['prediction_sheet'] == 'C'
    path = tmp_path / 'pls.dexpl'
    workspace.save_project(path)
    reopened = Workspace()
    reopened.open_project(path)
    assert reopened.result_snapshot(index)['prediction_sheet'] == 'C'


def test_stale_legacy_prediction_target_does_not_rebind_to_new_sheet(tmp_path):
    from workspace_api import Workspace

    workspace = Workspace()
    workspace._add({'A': pd.DataFrame({'X': [1, 2, 3, 4, 5, 6],
                                       'Y': [2, 5, 4, 9, 9, 14]}),
                    'B': pd.DataFrame({'X': [2, 4]})})
    index = workspace.analyze('A', 'regression_ols', [1, 0], remember=True,
                              parameters={'prediction_dataset': 'B',
                                          'chart': 'prediction'})['result_index']
    record = workspace._project['meta']['results'][index]
    record.pop('prediction_sheet', None)  # project written by an older version
    workspace.remove_dataset('B')          # only the stale parameter survives
    assert 'prediction_dataset' not in record['parameters']
    path = tmp_path / 'stale.dexpl'
    workspace.save_project(path)

    reopened = Workspace()
    reopened.open_project(path)
    assert 'prediction_sheet' not in reopened.result_snapshot(index)
    reopened._add({'B': pd.DataFrame({'X': [3, 7]})})  # unrelated same-named sheet
    assert 'prediction_sheet' not in reopened.result_snapshot(index)
    reopened.rename_dataset('B', 'Unrelated')
    assert 'prediction_sheet' not in reopened.result_snapshot(index)
    second = tmp_path / 'stale-2.dexpl'
    reopened.save_project(second)
    again = Workspace()
    again.open_project(second)
    assert 'prediction_sheet' not in again.result_snapshot(index)
    # The stored report text keeps the statistics produced at prediction time.
    block = next(item for item in again.result_snapshot(index)['report']
                 if item.get('title') == '新数据预测')
    assert [row[-1] for row in block['rows']] == ['B', 'B']


def test_legacy_wls_parameter_target_follows_rename_and_removal():
    from workspace_api import Workspace

    workspace = Workspace()
    workspace._add({'A': pd.DataFrame({'X': [1, 2, 3, 4, 5, 6],
                                       'Y': [2, 5, 4, 9, 9, 14]}),
                    'B': pd.DataFrame({'X': [2, 4]})})
    result = workspace.analyze('A', 'regression_ols', [1, 0], remember=True,
                               parameters={'prediction_dataset': 'B', 'chart': 'prediction'})
    index = result['result_index']
    record = workspace._project['meta']['results'][index]
    record.pop('prediction_sheet', None)  # project written by an older version
    assert workspace.result_snapshot(index)['prediction_sheet'] == 'B'
    workspace.rename_dataset('B', 'B2')
    assert workspace.result_snapshot(index)['prediction_sheet'] == 'B2'
    assert record['parameters']['prediction_dataset'] == 'B2'
    workspace.remove_dataset('B2')
    assert 'prediction_sheet' not in workspace.result_snapshot(index)
    assert 'prediction_dataset' not in record['parameters']
