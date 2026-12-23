from test_menu_localization import pulldown

import json
import os
import subprocess
import threading
import time
from unittest.mock import Mock

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import pi_reader
import pi_import
from pi_import import PIImportDialog, query_size
from test_csv_import import csv_app
from utilities import number_list


@pytest.fixture(autouse=True)
def default_pi_config(monkeypatch, tmp_path):
    """Use a temporary default config for the dialog tests."""
    default = tmp_path / 'default-pi-config.txt'
    default.write_text('Server=pi.example\n', encoding='utf-8')
    monkeypatch.setenv('PI_CONFIG', str(default))
    monkeypatch.setattr(pi_reader, '_session_config_path', None)
    monkeypatch.setattr(pi_import.messagebox, 'askokcancel', lambda *args, **kwargs: True)
    return default


@pytest.mark.parametrize('action', ['search', 'query'])
def test_search_and_query_run_without_executable_confirmation(
        tk_root, monkeypatch, action):
    window = PIImportDialog(tk_root)
    try:
        window.tags.insert('1.0', 'example')
        run = Mock()
        confirm = Mock(return_value=True)
        monkeypatch.setattr(window, 'run', run)
        monkeypatch.setattr(pi_import.messagebox, 'askokcancel', confirm)
        getattr(window, action)()
        confirm.assert_not_called()
        run.assert_called_once()
    finally:
        window.cancel()


def test_browsed_path_is_reused_for_the_whole_session(
        tk_root, tmp_path, monkeypatch, default_pi_config):
    config = tmp_path / 'config.txt'
    config.write_text('Server=other.example\n', encoding='utf-8')
    monkeypatch.setattr(pi_import.filedialog, 'askopenfilename', lambda **kw: config.as_posix())
    window = PIImportDialog(tk_root)
    try:
        window.browse(window.config, '*.txt')
        assert window.config.get() == pi_import.normalize_pi_path(config.as_posix())
        assert window.connection_fields['server'].get() == 'other.example'
        # Search continues on the last readable file, never a missing path.
        assert pi_reader.resolve_config_path() == config.resolve()
    finally:
        window.cancel()

    reopened = PIImportDialog(tk_root)
    try:
        assert reopened.config.get() == pi_import.normalize_pi_path(config)
        assert reopened.connection_fields['server'].get() == 'other.example'
    finally:
        reopened.cancel()


def test_new_process_returns_to_default_config(
        tk_root, tmp_path, monkeypatch, default_pi_config):
    chosen = tmp_path / 'chosen.txt'
    chosen.write_text('Server=chosen.example\n', encoding='utf-8')
    pi_reader.select_config_path(chosen)
    window = PIImportDialog(tk_root)
    try:
        assert window.config.get() == pi_import.normalize_pi_path(chosen)
    finally:
        window.cancel()
    # A restart is a new process: nothing on disk brings the choice back.
    pi_reader.select_config_path(None)
    restarted = PIImportDialog(tk_root)
    try:
        assert restarted.config.get() == pi_import.normalize_pi_path(default_pi_config)
    finally:
        restarted.cancel()


def test_manual_paths_apply_to_session_and_missing_files_can_be_created(
        tk_root, tmp_path, monkeypatch, default_pi_config):
    config = tmp_path / 'config.txt'
    config.write_text('Server=manual.example\n', encoding='utf-8')
    window = PIImportDialog(tk_root)
    try:
        window.config.set(config.as_posix())
        assert window.query_paths() == {'config_path': pi_import.normalize_pi_path(config)}
        assert pi_import.normalize_pi_path(window.config.get()) == pi_import.normalize_pi_path(config)
        missing = tmp_path / 'missing.txt'
        window.config.set(str(missing))
        assert window.query_paths() is None
        assert 'PI 配置文件不存在' in window.status.get()
        assert window._connection_path == pi_import.normalize_pi_path(missing)
        assert pi_reader.resolve_config_path() == missing.resolve()
        assert window.paths()['config_path'] == pi_import.normalize_pi_path(missing)
        window.connection_fields['server'].set('new.example')
        window.write_config()
        assert missing.exists()
        assert pi_import.read_connection(missing)['server'] == 'new.example'
        assert window.query_paths() == {'config_path': pi_import.normalize_pi_path(missing)}
    finally:
        window.cancel()


@pytest.mark.skipif(os.name != 'nt', reason='Windows path normalization')
@pytest.mark.parametrize('path', ['D:/xx/PIReader.exe', 'D:/xx\\PIReader.exe'])
def test_windows_pi_paths_use_native_separators(path):
    assert pi_import.normalize_pi_path(path) == r'D:\xx\PIReader.exe'


def test_default_config_path_is_fixed_and_ignores_env_executables(
        tk_root, tmp_path, monkeypatch):
    project = tmp_path / 'project'
    code_dir = project / 'code'
    code_dir.mkdir(parents=True)
    config = project / 'PIReader' / 'config.txt'
    config.parent.mkdir()
    config.touch()
    (project / 'config.txt').write_text('legacy root config', encoding='utf-8')
    monkeypatch.setattr(pi_reader, 'application_root', lambda: project)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PI_READER_EXE', str(tmp_path / 'env-rogue.exe'))
    monkeypatch.delenv('PI_CONFIG', raising=False)
    window = PIImportDialog(tk_root)
    try:
        assert window.config.get() == pi_import.normalize_pi_path(config)
        assert set(window.paths()) == {'config_path'}
    finally:
        window.cancel()


def test_manual_entry_return_and_focus_out_switch_session_config(
        tk_root, tmp_path):
    config = tmp_path / 'config.txt'
    config.write_text('Server=typed.example\n', encoding='utf-8')
    root_was_withdrawn = tk_root.state() == 'withdrawn'
    if root_was_withdrawn:
        tk_root.deiconify()
        tk_root.update()
    window = PIImportDialog(tk_root)
    try:
        entries = [widget for widget in window.winfo_children()[0].winfo_children()
                   if isinstance(widget, pi_import.ttk.Entry)]
        config_entry = next(widget for widget in entries
                            if widget.cget('textvariable') == str(window.config))
        window.config.set(config.as_posix())
        config_entry.event_generate('<FocusOut>', when='now')
        tk_root.update()
        assert pi_reader.resolve_config_path() == config.resolve()
    finally:
        window.cancel()
        if root_was_withdrawn:
            tk_root.withdraw()


def test_query_uses_manual_path_without_any_settings_write(tk_root, tmp_path, monkeypatch):
    config = tmp_path / 'config.txt'
    config.write_text('Server=manual.example\n', encoding='utf-8')
    # Both the Windows registry key and the JSON fallback must stay untouched.
    json_settings = tmp_path / '.config' / 'MiniJMP' / 'pi_import_paths.json'
    read = Mock(return_value=pd.DataFrame(
        {'A': [1]}, index=pd.to_datetime(['2026-01-01'])))
    monkeypatch.setattr(pi_reader, 'read_pi_data', read)
    window = PIImportDialog(tk_root)
    try:
        window.config.set(config.as_posix())
        window.tags.insert('1.0', 'A')
        window.query()
        pump(tk_root, lambda: not window.winfo_exists())
        assert read.call_args.kwargs == {
            'config_path': pi_import.normalize_pi_path(config),
        }
        assert window.df is not None
        assert not json_settings.exists()
    finally:
        if window.winfo_exists():
            window.cancel()

    # Closing the dialog keeps the session choice but never persists it.
    reopened = PIImportDialog(tk_root)
    try:
        assert reopened.config.get() == pi_import.normalize_pi_path(config)
    finally:
        reopened.cancel()


def pump(root, condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    assert condition()


def open_menu(app, monkeypatch, action):
    def respond(window):
        assert isinstance(window, PIImportDialog)
        assert window.title() == '导入 PI 数据'
        assert window.grab_current() == window
        action(window)
    monkeypatch.setattr(app.main, 'wait_window', respond)
    menu = pulldown(app, '文件 → 导入')
    index = next(i for i in range(menu.index('end') + 1)
                 if menu.type(i) == 'command' and menu.entrycget(i, 'label').strip() == '导入 PI 数据')
    menu.invoke(index)


def frame():
    return pi_reader._read_reader_json({'columns': ['Timestamp', 'B', 'A'], 'data': [
        ['2026-10-20 01:00:00', 2, 'Bad Input'],
        ['2026-10-20 01:05:00', None, 4],
        ['2026-10-20 01:10:00', 6, 8]]})


def test_pi_negative_measurements_with_status_gap_are_selectable(csv_app, monkeypatch):
    import numpy as np
    from time_series_dialog import TimeSeriesDialog

    app, error = csv_app
    tag = 'LX_NJADS_DCS_FCS0101_FIC450002'
    payload = {'columns': ['Timestamp', tag], 'data': [
        ['2026-10-20 15:53:32', '-2.74876'],
        ['2026-10-20 15:54:32', '-2.78499627'],
        ['2026-10-20 15:55:32', 'Bad Input'],
        ['2026-10-20 15:56:32', '-2.63170552'],
        ['2026-10-20 15:57:32', '-2.63646555'],
        ['2026-10-20 15:58:32', 'Shutdown'],
    ]}
    monkeypatch.setattr(pi_reader, 'read_pi_data',
                        lambda *a, **kw: pi_reader._read_reader_json(payload))

    def action(window):
        window.tags.insert('1.0', tag)
        window.query()
        pump(app.main, lambda: not window.winfo_exists())

    open_menu(app, monkeypatch, action)
    data = app.table.model.df
    original = data.copy(deep=True)
    assert data[tag].dtype == object and data[tag].iloc[2] == 'Bad Input'
    dialog = TimeSeriesDialog(app.table, df=data, app=app, title='时间序列图')
    dialog.engine.set('Matplotlib')
    try:
        assert dialog.xvar.get() == 'Timestamp'
        assert dialog.ylist.get(0, 'end') == (tag,)
        dialog.ylist.selection_set(0)
        dialog.update_variables()
        dialog.apply()
        viewer = app.table.pf
        viewer.canvas.draw()
        line = viewer.fig.axes[0].lines[0]
        np.testing.assert_equal(line.get_ydata(),
                                [-2.74876, -2.78499627, np.nan,
                                 -2.63170552, -2.63646555, np.nan])
        assert len(line.get_xdata()) == len(data) == 6
        assert_frame_equal(data, original)
        error.assert_not_called()
    finally:
        if app.table.pf is not None:
            app.table.pf.close()
        dialog.main.destroy()


def test_pi_strings_reach_real_y_candidates_and_plot(csv_app, monkeypatch):
    import numpy as np
    from time_series_dialog import TimeSeriesDialog

    app, error = csv_app
    payload = {'columns': ['Timestamp', 'Tag', 'Mixed', 'Precise'], 'data': [
        ['2026-10-20 01:10:00', '6.5', 'Bad Input', '0.123456789012345678901'],
        ['2026-10-20 01:00:00', '2', '4', '1'],
        ['2026-10-20 01:00:00', None, None, None],
        ['2026-10-20 01:05:00', '4e0', 'Shutdown', '2']]}
    monkeypatch.setattr(pi_reader, 'read_pi_data', lambda *a, **kw: pi_reader._read_reader_json(payload))

    def action(window):
        window.tags.insert('1.0', 'Tag\nMixed\nPrecise')
        window.query()
        pump(app.main, lambda: not window.winfo_exists())

    open_menu(app, monkeypatch, action)
    data = app.table.model.df
    assert data['Mixed'].tolist() == ['Bad Input', '4', None, 'Shutdown']
    assert data['Precise'].iloc[0] == '0.123456789012345678901'
    dialog = TimeSeriesDialog(app.table, df=data, app=app, title='时间序列图')
    dialog.engine.set('Matplotlib')
    try:
        assert dialog.xvar.get() == 'Timestamp'
        assert dialog.ylist.get(0, 'end') == ('Tag',)
        dialog.ylist.selection_set(0)
        dialog.update_variables()
        dialog.apply()
        viewer = app.table.pf
        viewer.canvas.draw()
        line = viewer.fig.axes[0].lines[0]
        np.testing.assert_equal(line.get_ydata(), [2., np.nan, 4., 6.5])
        np.testing.assert_array_equal(line.get_xdata(), pd.to_datetime([
            '2026-10-20 01:00:00', '2026-10-20 01:00:00',
            '2026-10-20 01:05:00', '2026-10-20 01:10:00']).to_numpy())
        assert len(line.get_xdata()) == len(data) == 4
        error.assert_not_called()
    finally:
        if app.table.pf is not None:
            app.table.pf.close()
        dialog.main.destroy()


def test_menu_import_updates_real_table_and_statistics(csv_app, monkeypatch, tmp_path):
    app, error = csv_app
    expected = frame().reset_index()
    app.table.filename = 'old.csv'
    app.table.prevdf = app.table.model.df.copy()
    read = Mock(return_value=frame())
    monkeypatch.setattr(pi_reader, 'read_pi_data', read)

    def action(window):
        window.tags.insert('1.0', 'B\n b\nA\n')
        window.start.set('*-1h')
        window.interval.set('10m')
        window.import_button.invoke()
        pump(app.main, lambda: not window.winfo_exists())
    open_menu(app, monkeypatch, action)
    assert_frame_equal(app.table.model.df, expected)
    assert list(app.table.model.df.columns) == ['Timestamp', 'B', 'A']
    assert app.table.colheader.model is app.table.model
    assert app.table.filename is None and app.table.prevdf is None
    assert app.main.title() == f'未命名项目 — {app.getCurrentSheet()} - Minijmp'
    assert number_list(app.table.model.df['B']) == [2, 6]
    assert number_list(app.table.model.df['A']) == [4, 8]
    assert read.call_args.args == (['B', 'A'], '*-1h', '*', '10m')
    filename = tmp_path / 'import.csv'
    app.table.model.save(filename)
    csv_expected = expected.copy()
    csv_expected['A'] = csv_expected['A'].astype(str)
    assert_frame_equal(pd.read_csv(filename, index_col=0, parse_dates=['Timestamp']),
                       csv_expected, check_dtype=False)
    error.assert_not_called()


@pytest.mark.parametrize('failure', ['error', 'timeout', 'empty', 'cancel', 'missing'])
def test_failed_or_canceled_query_preserves_sheet(csv_app, monkeypatch, failure):
    app, error = csv_app
    old = pd.DataFrame({'original': [42]})
    from pandastable_local.data import TableModel
    app.table.updateModel(TableModel(old.copy()))
    app.table.filename = 'old.csv'
    app.table.prevdf = old.copy()
    app.update_title()
    started, finish = threading.Event(), threading.Event()

    def read(*args, **kwargs):
        started.set()
        if failure == 'cancel':
            assert finish.wait(5)
            return frame()
        if failure == 'empty':
            return frame().iloc[:0]
        if failure == 'timeout':
            raise RuntimeError('PIReader 查询超时')
        raise RuntimeError('PI SDK unavailable / server connection failed / invalid Tag')

    if failure != 'missing':
        monkeypatch.setattr(pi_reader, 'read_pi_data', read)

    def action(window):
        if failure == 'missing':
            window.config.set('missing-config.txt')
        window.tags.insert('1.0', 'A')
        window.query()
        if failure == 'cancel':
            pump(app.main, started.is_set)
            # The Tk thread remains responsive while a worker is blocked.
            window.cancel()
            finish.set()
        else:
            pump(app.main, lambda: not window.busy)
            assert window.df is None
            assert window.status_view.get()
            if failure == 'missing':
                assert str(pi_import.Path('missing-config.txt').resolve()) in window.status_view.get()
            window.cancel()
    open_menu(app, monkeypatch, action)
    app.main.update()
    assert_frame_equal(app.table.model.df, old)
    assert_frame_equal(app.table.prevdf, old)
    assert app.table.filename == 'old.csv'
    assert app.main.title() == f'未命名项目 — {app.getCurrentSheet()} - Minijmp'
    error.assert_not_called()


@pytest.mark.parametrize('newline', ['\r\n', '\n', '\r'])
def test_connection_fields_write_selected_config(tk_root, monkeypatch, tmp_path, newline):
    config = tmp_path / 'config.txt'
    staged = tmp_path / 'config.tmp'
    staged.write_bytes('# Server=ignored\nSERVER=pi.example\nUser=operator\nPassword=secret\nInterval=1m\nBlockDays=2\n'.replace('\n', newline).encode('utf-8-sig'))
    staged.replace(config)
    monkeypatch.delenv('PI_CONFIG', raising=False)
    pi_reader.select_config_path(config)
    window = PIImportDialog(tk_root)
    try:
        fields = window.connection_fields
        assert fields['server'].get() == 'pi.example'
        assert fields['user'].get() == 'operator'
        assert fields['password'].get() == 'secret'
        fields['server'].set('new.example')
        fields['user'].set('new-operator')
        fields['password'].set('new=secret')
        window.results.insert('', 'end', values=('☐', 'OLD'))
        window.tags.insert('1.0', 'KEEP')
        save = next(widget for widget in window.children['!frame'].winfo_children()
                    if widget.winfo_class() == 'TButton' and widget.cget('text') == '保存配置')
        save.invoke()
        assert config.read_bytes() == (
            '# Server=ignored\nSERVER=new.example\nUser=new-operator\nPassword=new=secret\n'
            'Interval=1m\nBlockDays=2\n').replace('\n', newline).encode('utf-8-sig')
        assert not window.results.get_children()
        assert window.tags.get('1.0', 'end-1c') == 'KEEP'
        assert window.query_paths() == {'config_path': pi_import.normalize_pi_path(config)}
        from pi_config import read_connection
        assert read_connection(pi_reader.resolve_config_path()) == {
            'server': 'new.example', 'user': 'new-operator', 'password': 'new=secret'}
    finally:
        window.destroy()


@pytest.mark.parametrize('field', ['server', 'user', 'password'])
def test_unsaved_connection_blocks_both_query_routes(tk_root, monkeypatch, field):
    window = PIImportDialog(tk_root)
    try:
        path = pi_import.Path(window.config.get())
        original = path.read_bytes()
        run = Mock()
        monkeypatch.setattr(window, 'run', run)
        window.tags.insert('1.0', 'A')
        window.connection_fields[field].set('edited')
        for action in (window.search, window.query):
            action()
            assert '请先点击「保存配置」' in window.status.get()
        run.assert_not_called()
        assert path.read_bytes() == original
    finally:
        window.destroy()


def test_sdk_switch_is_saved_and_unsaved_switch_blocks_query(tk_root, monkeypatch, tmp_path):
    config = tmp_path / 'config.txt'
    config.write_text('Server=pi.example\nUser=operator\nPassword=secret\n', encoding='utf-8')
    pi_reader.select_config_path(config)
    window = PIImportDialog(tk_root)
    try:
        assert window.sdk.get() == pi_import.SDK_LABELS['AF']
        window.sdk.set(pi_import.SDK_LABELS['PI'])
        run = Mock()
        monkeypatch.setattr(window, 'run', run)
        window.tags.insert('1.0', 'A')
        window.query()
        assert '取数引擎' in window.status.get()
        run.assert_not_called()
        window.write_config()
        from pi_config import read_sdk
        assert read_sdk(config) == 'PI'
        assert window.query_paths() == {'config_path': pi_import.normalize_pi_path(config)}
    finally:
        window.destroy()


def test_unreadable_config_can_be_retried_and_clears_only_search_results(
        tk_root, tmp_path, monkeypatch):
    window = PIImportDialog(tk_root)
    try:
        original = window.config.get()
        candidate = tmp_path / 'second.txt'
        candidate.write_bytes(b'\xff')
        window.results.insert('', 'end', values=('☑', 'OLD'))
        window.tags.insert('1.0', 'KEEP')
        run = Mock()
        monkeypatch.setattr(window, 'run', run)
        window.config.set(str(candidate))
        window.search()
        assert '无法读取 PI 配置文件' in window.status.get()
        assert str(candidate) in window.status.get()
        assert original in window.status.get() and '未切换' in window.status.get()
        assert all(not field.get() for field in window.connection_fields.values())
        assert window._connection_path == original
        assert pi_import.normalize_pi_path(window.config.get()) == pi_import.normalize_pi_path(candidate)
        assert window.results.get_children()
        run.assert_not_called()

        candidate.write_text('Server=pi.second\n', encoding='utf-8')
        window.search()
        run.assert_called_once()
        assert window.connection_fields['server'].get() == 'pi.second'
        assert window._connection_path == str(candidate)
        assert pi_reader.resolve_config_path() == candidate.resolve()
        assert not window.results.get_children()
        assert window.tags.get('1.0', 'end-1c') == 'KEEP'
    finally:
        window.destroy()


@pytest.mark.parametrize('kind', ['search', 'query'])
def test_config_controls_are_locked_until_worker_finishes(tk_root, monkeypatch, kind):
    window = PIImportDialog(tk_root)
    finish = threading.Event()
    try:
        def read(*args, **kwargs):
            assert finish.wait(5)
            return {'tags': [], 'count': 0, 'message': '', 'truncated': False} if kind == 'search' else pd.DataFrame()

        browse = Mock()
        monkeypatch.setattr(pi_import.filedialog, 'askopenfilename', browse)
        monkeypatch.setattr(pi_reader, 'search_pi_tags' if kind == 'search' else 'read_pi_data', read)
        window.tags.insert('1.0', 'A')
        getattr(window, kind)()
        assert window.busy and all(w.instate(['disabled']) for w in window._config_controls)
        original = pi_import.Path(window.config.get()).read_bytes()
        window.browse(window.config, '*.txt')
        window.write_config()
        browse.assert_not_called()
        assert pi_import.Path(window.config.get()).read_bytes() == original
        finish.set()
        pump(tk_root, lambda: not window.busy)
        assert all(w.instate(['!disabled']) for w in window._config_controls)
    finally:
        finish.set()
        window.destroy()


def test_rejected_path_focus_out_never_runs_following_action(tk_root, tmp_path, monkeypatch):
    window = PIImportDialog(tk_root)
    try:
        original = pi_import.Path(window.config.get())
        invalid = tmp_path / 'unreadable-config.txt'
        invalid.write_bytes(b'\xff')
        before = original.read_bytes()
        run = Mock()
        monkeypatch.setattr(window, 'run', run)
        window.config.set(str(invalid))
        assert not window.refresh_connection()  # The config entry's FocusOut.
        for operation in (window.search, window.query, window.write_config):
            operation()
        assert str(invalid) in window.status.get() and str(original) in window.status.get()
        assert window.config.get() == str(invalid)
        assert original.read_bytes() == before
        assert pi_reader.resolve_config_path() == original
        run.assert_not_called()
        window.config.set(str(original))
        assert window.refresh_connection()
        assert window.connection_fields['server'].get() == 'pi.example'
        window.search()
        run.assert_called_once()
    finally:
        window.destroy()


def test_search_selection_and_validation(tk_root, monkeypatch):
    window = PIImportDialog(tk_root)
    search = Mock(return_value={'tags': ['B', 'A'], 'count': 2, 'truncated': True, 'message': ''})
    monkeypatch.setattr(pi_reader, 'search_pi_tags', search)
    try:
        window.mask.set('FIC*')
        window.search_button.invoke()
        pump(tk_root, lambda: not window.busy)
        assert '截断' in window.status_view.get()
        for item in window.results.get_children():
            window.results.item(item, values=('☑', window.results.item(item, 'values')[1]))
        window.tags.insert('1.0', 'b\n')
        window.add_tags()
        assert window.tags.get('1.0', 'end').strip().splitlines() == ['b', 'A']
        window.tags.delete('1.0', 'end')
        window.tags.insert('1.0', '\n'.join(f'T{i}' for i in range(31)))
        window.query()
        assert '30' in window.status_view.get() and not window.busy
        assert search.call_args.args == ('FIC*',)
    finally:
        window.cancel()


def test_large_range_requires_confirmation(tk_root, monkeypatch):
    window = PIImportDialog(tk_root)
    ask = Mock(return_value=False)
    monkeypatch.setattr(pi_import.messagebox, 'askokcancel', ask)
    operation = Mock()
    monkeypatch.setattr(window, 'run', operation)
    try:
        window.tags.insert('1.0', 'A\nB')
        window.start.set('2020-01-01')
        window.end.set('2026-01-01')
        window.interval.set('1m')
        window.query()
        ask.assert_called_once()
        operation.assert_not_called()
        assert query_size(['A', 'B'], '*-1h', '*', '5m') == 26
        assert query_size(['A'], '*-1d', '*', '1h') == 25
        assert query_size(['A'], '*-1w', '*', '1h') is None
        with pytest.raises(ValueError):
            query_size(['A'], '*', '*-1h', '1m')
    finally:
        window.cancel()


def test_explicit_paths_and_values(monkeypatch, tmp_path):
    config = tmp_path / 'config.txt'
    config.touch()
    executable = tmp_path / 'PIReader' / 'PIReader.exe'
    executable.parent.mkdir()
    executable.touch()
    monkeypatch.setattr(pi_reader, 'application_root', lambda: tmp_path)
    monkeypatch.setenv('PI_CONFIG', 'wrong-config')
    monkeypatch.setenv('PI_READER_EXE', 'wrong-exe')
    response = {'columns': ['Timestamp', 'A'], 'data': [['2026-01-01', None]]}
    run = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps(response), ''))
    monkeypatch.setattr(pi_reader.subprocess, 'run', run)
    result = pi_reader.read_pi_data(['A'], '*-1d', '*', config_path=str(config))
    assert run.call_args.args[0][:3] == [
        str(executable.resolve()), '--config', str(config.resolve())]
    assert pd.isna(result.iloc[0, 0])


@pytest.mark.parametrize('payload', [None, {}, {'columns': ['A'], 'data': []},
    {'columns': ['Timestamp', 'A'], 'data': [[1]]},
    {'columns': ['Timestamp'], 'data': [['not a date']]}])
def test_invalid_protocol(payload):
    with pytest.raises((ValueError, TypeError)):
        pi_reader._read_reader_json(payload)


@pytest.mark.parametrize('tags,time_column', [
    (['Timestamp', 'A'], 'Timestamp (time 1)'),
    (['Timestamp', 'Timestamp (time 1)', 'A'], 'Timestamp (time 2)'),
])
def test_timestamp_tag_through_reader_and_real_menu(csv_app, monkeypatch, tmp_path,
                                                   tags, time_column):
    app, error = csv_app
    original_name = app.getCurrentSheet()
    original_frame = app.table.model.df.copy(deep=True)
    original_sheets = set(app.sheets)
    exe = tmp_path / 'PIReader' / 'PIReader.exe'
    exe.parent.mkdir()
    exe.touch()
    config = tmp_path / 'config.txt'
    config.touch()
    monkeypatch.setattr(pi_reader, 'application_root', lambda: tmp_path)
    rows = [[f'2026-10-20 01:0{i}:00', *([i + 1] * len(tags))] for i in range(2)]
    response = {'columns': ['Timestamp', *tags], 'data': rows}
    monkeypatch.setattr(pi_reader.subprocess, 'run', Mock(return_value=
        subprocess.CompletedProcess([], 0, json.dumps(response), '')))

    def action(window):
        window.config.set(str(config))
        window.tags.insert('1.0', '\n'.join(tags))
        window.import_button.invoke()
        pump(app.main, lambda: not window.winfo_exists())

    open_menu(app, monkeypatch, action)
    result = app.table.model.df
    assert len(app.sheets) == len(original_sheets) + 1
    assert original_name in app.sheets
    assert app.getCurrentSheet() != original_name
    assert_frame_equal(app.sheets[original_name].model.df, original_frame)
    assert result.columns.tolist() == [time_column, *tags]
    assert result.columns.is_unique
    assert result[time_column].tolist() == list(pd.to_datetime([row[0] for row in rows]))
    for tag in tags:
        assert number_list(result[tag]) == [1, 2]
    filename = tmp_path / 'timestamp-tag.csv'
    app.table.model.save(filename)
    assert_frame_equal(pd.read_csv(filename, index_col=0, parse_dates=[time_column]), result)
    error.assert_not_called()


def test_long_error_is_hidden_and_keeps_buttons_visible(csv_app, monkeypatch):
    app, error = csv_app
    details = ('PI SDK unavailable / PWD=Fake-Long-Error-Password\n' * 100) + 'END OF ERROR'
    monkeypatch.setattr(pi_reader, 'read_pi_data', Mock(side_effect=RuntimeError(details)))
    old = app.table.model.df.copy(deep=True)
    app.main.deiconify()
    app.main.update()

    def action(window):
        window.update()
        initial_height = window.winfo_height()
        window.tags.insert('1.0', 'A')
        window.import_button.invoke()
        pump(app.main, lambda: not window.busy)
        window.update()
        assert window.winfo_height() == initial_height
        assert window.winfo_reqheight() <= initial_height
        status = window.status_view.get()
        assert '检查配置和查询条件后重试' in status
        assert 'END OF ERROR' not in status
        assert 'Fake-Long-Error-Password' not in status
        assert str(window.status_view.cget('state')) == 'readonly'
        assert window.import_button.winfo_rooty() + window.import_button.winfo_height() <= (
            window.winfo_rooty() + window.winfo_height())
        assert window.winfo_rooty() + window.winfo_height() <= window.winfo_screenheight()
        cancel = next(widget for widget in window.import_button.master.winfo_children()
                      if widget.winfo_class() == 'TButton' and widget.cget('text') == '取消')
        cancel.invoke()
        assert not window.winfo_exists()

    try:
        open_menu(app, monkeypatch, action)
    finally:
        app.main.withdraw()
    assert_frame_equal(app.table.model.df, old)
    error.assert_not_called()


@pytest.mark.parametrize('operation', ['search', 'query'])
@pytest.mark.parametrize('failure', ['authentication', 'query', 'timeout', 'json', 'launch', 'connection', 'missing'])
def test_pi_failure_hides_password_and_allows_retry(
        tk_root, monkeypatch, tmp_path, caplog, capsys, operation, failure):
    secret = 'Fake-GUI-PI-Password-For-Tests!'
    connection = f'UID=test-user;PWD={secret}'
    config = tmp_path / 'config.txt'
    config.write_text('dummy config', encoding='utf-8')
    reader = tmp_path / 'PIReader' / 'PIReader.exe'
    reader.parent.mkdir()
    reader.touch()
    monkeypatch.setattr(pi_reader, 'application_root', lambda: tmp_path)
    payload = ({'tags': ['A']} if operation == 'search' else
               {'columns': ['Timestamp', 'A'], 'data': []})

    def fake_run(command, **kwargs):
        if failure == 'timeout':
            raise subprocess.TimeoutExpired([connection], 300, output=connection, stderr=secret)
        if failure == 'json':
            return subprocess.CompletedProcess(command, 0, connection, secret)
        if failure == 'launch':
            raise OSError(connection)
        if failure == 'connection':
            return subprocess.CompletedProcess(command, 1, connection,
                                               'PIReader: COMException (HRESULT 0x800706BA)')
        return subprocess.CompletedProcess(command, 1, connection, f'{failure}: {secret}')

    monkeypatch.setattr(pi_reader.subprocess, 'run', fake_run)
    if failure == 'missing':
        reader.unlink()
    window = PIImportDialog(tk_root)
    try:
        window.config.set(str(config))
        window.tags.insert('1.0', 'A')
        window.mask.set('A*')
        getattr(window, operation)()
        pump(tk_root, lambda: not window.busy)
        status = window.status_view.get()
        expected = {'authentication': '退出码 1', 'query': '退出码 1',
                    'timeout': '超时', 'json': 'JSON 无效', 'launch': '启动或通信失败',
                    'connection': 'PI 服务器连接失败', 'missing': '程序组件缺失'}
        assert expected[failure] in status
        assert secret not in status and connection not in status
        if failure == 'missing':
            reader.touch()
        assert window.df is None
        for button in (window.import_button, window.search_button):
            assert str(button.cget('state')) == 'normal'
        monkeypatch.setattr(pi_reader.subprocess, 'run', Mock(return_value=
            subprocess.CompletedProcess([], 0, json.dumps(payload), '')))
        getattr(window, operation)()
        pump(tk_root, lambda: not window.busy)
        assert '失败' not in window.status_view.get()
        if operation == 'search':
            assert len(window.results.get_children()) == 1
        output = capsys.readouterr()
        assert secret not in caplog.text + output.out + output.err
    finally:
        window.cancel()


@pytest.mark.parametrize('selected', [False, True])
def test_config_environment_and_session_path_precedence(
        tk_root, tmp_path, monkeypatch, selected):
    environment = tmp_path / 'environment.txt'
    environment.write_text('Server=environment\n', encoding='utf-8')
    chosen = tmp_path / 'chosen.txt'
    chosen.write_text('Server=chosen\n', encoding='utf-8')
    monkeypatch.setenv('PI_CONFIG', str(environment))
    if selected:
        pi_reader.select_config_path(chosen)
    window = PIImportDialog(tk_root)
    try:
        assert window.config.get() == pi_import.normalize_pi_path(
            chosen if selected else environment)
        if selected:
            # A save edits the selected file, leaving the environment file alone.
            window.connection_fields['user'].set('saved-user')
            window.write_config()
            from pi_config import read_connection
            assert read_connection(chosen) == {'server': 'chosen', 'user': 'saved-user',
                                               'password': ''}
            assert read_connection(environment) == {'server': 'environment', 'user': '',
                                                    'password': ''}
    finally:
        window.cancel()
