"""The Web project reader validates file shape and column metadata before opening a document."""
import json
import zipfile
import pandas as pd
import pytest
import worksheet_io

def test_untrusted_column_index_dtype_is_rejected(tmp_path):
    path = tmp_path / 'project.dexpl'
    worksheet_io.write_project_file(path, {'sheet': {'table': pd.DataFrame({'x': [1]})}})
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    manifest['sheets'][0]['pandas']['column_indexes'][0]['numpy_type'] = 'untrusted-extension'
    members['manifest.json'] = json.dumps(manifest).encode('utf-8')
    with zipfile.ZipFile(path, 'w') as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    with pytest.raises(ValueError, match='不支持'):
        worksheet_io.read_project_file(path)


def test_invalid_archive_never_replaces_active_workspace(tmp_path):
    from workspace_api import Workspace
    workspace = Workspace()
    path = tmp_path / 'legacy.dexpl'
    path.write_bytes(b'not a ZIP project')
    before = workspace.active_sheet()
    with pytest.raises((ValueError, zipfile.BadZipFile)):
        workspace.open_project(path)
    assert workspace.active_sheet() == before
