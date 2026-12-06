import json
import subprocess
import sys

from workspace_api import Workspace


def test_workspace_round_trip_and_analysis(tmp_path):
    source = tmp_path / 'measurements.csv'
    source.write_text('X,Y\n1,3\n2,5\n3,8\n4,9\n', encoding='utf-8')
    workspace = Workspace()
    name, = workspace.import_file(source, csv_options=dict(encoding='utf-8', delimiter=',', header=True))
    assert workspace.page(name, 1, 2, column_offset=1) == [[5], [8]]
    assert workspace.analyze(name, 'describe', [0])['statistics']['mean'] == 2.5
    result = workspace.analyze(name, 'linear_fit', [0, 1])
    assert result['statistics']['slope'] == 2.1
    assert any(block['kind'] == 'table' for block in result['report'])
    json.dumps(result, allow_nan=False)
    project = tmp_path / 'sample.dexpl'
    workspace.save_project(project)
    reopened = Workspace()
    assert reopened.open_project(project) == workspace.list_datasets()
    assert reopened.page(name) == workspace.page(name)


def test_analysis_and_project_import_without_tk():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, '-c', '''
import sys
from workspace_api import Workspace
from describe import describe
from linear_fit import linear_fit
from t_test import t_test_1sample
from graph_layout import read_layouts
assert 'tkinter' not in sys.modules
'''], cwd=root / 'code', check=True, capture_output=True)
