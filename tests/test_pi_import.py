
import json
import os
import subprocess
from unittest.mock import Mock

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import pi_reader
from workspace_api import Workspace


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


@pytest.mark.skipif(os.name != 'nt', reason='Windows path normalization')
@pytest.mark.parametrize('path', ['D:/xx/PIReader.exe', 'D:/xx\\PIReader.exe'])
def test_windows_pi_paths_use_native_separators(path):
    from pi_config import normalize_pi_path
    assert normalize_pi_path(path) == r'D:\xx\PIReader.exe'


@pytest.mark.parametrize('tags,time_column', [
    (['Flow'], 'Timestamp'),
    (['Timestamp'], 'Timestamp (time 1)'),
    (['Timestamp', 'Timestamp (time 1)'], 'Timestamp (time 2)'),
])
def test_pi_worksheet_exposes_reader_time_without_overwriting_tags(monkeypatch, tags, time_column):
    times = [f'2026-12-23 00:0{n}:00' for n in range(6)]
    values = [1.25, 'Bad Input', None, 'Shutdown', 4.75, 5.25]
    frame = pi_reader._read_reader_json({
        'columns': ['Timestamp', *tags],
        'data': [[t, value, *([i] * (len(tags) - 1))] for i, (t, value) in enumerate(zip(times, values))],
    })
    snapshot = frame.copy(deep=True)
    monkeypatch.setattr(pi_reader, 'read_pi_data', lambda *args, **kwargs: frame)
    workspace = Workspace()
    name, = workspace.import_pi(tags, '*-5m', '*')
    table = workspace._frame(name)
    assert table.columns.tolist() == [time_column, *tags]
    assert table.iloc[:, 0].tolist() == pd.to_datetime(times).tolist()
    assert table[tags[0]].tolist() == values
    assert workspace.time_trend_options(name)['time_column'] == time_column
    result = workspace.analyze(name, 'time_trend', [1], parameters={'time_column': time_column})
    assert len(result['statistics']['x']) == len(times)
    assert_frame_equal(frame, snapshot)


def test_empty_pi_query_keeps_workspace_and_non_reader_index_is_not_reset():
    workspace = Workspace()
    existing = workspace.new_dataset('原表')
    empty = pi_reader._read_reader_json({'columns': ['Timestamp', 'F'], 'data': []})
    with pytest.raises(ValueError, match='查询结果为空'):
        workspace.commit_pi(empty)
    assert list(workspace._frames()) == [existing]
    for index in [pd.RangeIndex(2), pd.date_range('2026-12-23', periods=2, name='Other')]:
        raw = pd.DataFrame({'F': [1, 2]}, index=index)
        name, = workspace.commit_pi(raw)
        assert_frame_equal(workspace._frame(name), raw)
