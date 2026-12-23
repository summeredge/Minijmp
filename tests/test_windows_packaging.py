import base64
from importlib import metadata
from io import BytesIO
import runpy
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

from PIL import Image
import pytest
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]


def test_release_build_keeps_ico_but_does_not_stage_icon_png():
    script = (ROOT / 'tools' / 'build_windows_release.ps1').read_text(encoding='utf-8')
    assert "'--onedir', '--windowed', '--noupx'" in script
    assert "'icon\\icon_big.ico'" in script
    assert "'code\\icon.png'" not in script


def test_release_excludes_optional_python_com():
    script = (ROOT / 'tools/build_windows_release.ps1').read_text(encoding='utf-8')
    assert "'--exclude-module', 'win32com', '--exclude-module', 'pythoncom'" in script


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows directory lookup')
@pytest.mark.parametrize('relative', [
    'seaborn/external/appdirs.py', 'pkg_resources/_vendor/appdirs.py',
])
def test_appdirs_uses_ctypes_without_python_com(monkeypatch, relative):
    monkeypatch.setitem(sys.modules, 'win32com', None)
    monkeypatch.setitem(sys.modules, 'win32com.shell', None)
    source = Path(sys.executable).parent.parent / 'Lib/site-packages' / relative
    if not source.is_file():
        pytest.skip(f'{relative} is not shipped with the locked dependencies')
    namespace = runpy.run_path(str(source))
    assert namespace['_get_win_folder'] is namespace['_get_win_folder_with_ctypes']
    for name in ('CSIDL_APPDATA', 'CSIDL_LOCAL_APPDATA', 'CSIDL_COMMON_APPDATA'):
        assert Path(namespace['_get_win_folder'](name)).is_absolute()


def test_frozen_entrypoint_calls_gui_main_without_startup_subprocess(monkeypatch):
    gui = ModuleType('start_web')
    gui.main = Mock()
    monkeypatch.setitem(sys.modules, 'start_web', gui)
    monkeypatch.setattr(sys, 'executable', str(ROOT / 'MiniJMP.exe'))
    runpy.run_path(str(ROOT / 'packaging/windows_web_entrypoint.py'))
    gui.main.assert_called_once_with(startup_displayed=None)


def test_release_archives_identify_commit_and_preserve_existing_artifacts():
    script = (ROOT / 'tools' / 'build_windows_release.ps1').read_text(encoding='utf-8')
    assert "MiniJMP-$artifactVersion" in script
    assert "MiniJMP-$artifactVersion-source" in script
    assert 'Existing release output is preserved' in script
    assert 'windows-pkg-$artifactVersion' in script
    assert "-Filter 'MiniJMP-V*'" not in script
    assert 'merge-base --is-ancestor origin/main HEAD' in script
    assert '$python $makeZip ' in script
    assert 'Compress-Archive' not in script
    assert "Base Git HEAD: $head" in script
    assert 'Working tree: $treeState' in script


def test_release_script_requires_a_clean_frozen_commit():
    script = (ROOT / 'tools' / 'build_windows_release.ps1').read_text(encoding='utf-8')

    assert 'git -C $root status --porcelain --untracked-files=normal' in script
    assert 'Refusing to build from a dirty working tree' in script
    assert 'build inputs matched Git HEAD' in script
    assert 'origin/main is not an ancestor of HEAD' in script
    dirty_check = script.index('git -C $root status --porcelain --untracked-files=normal')
    assert dirty_check < script.index('New-Item -ItemType Directory -Path $distRoot')


def test_release_builds_pireader_and_excludes_sdk_binaries():
    script = (ROOT / 'tools/build_windows_release.ps1').read_text(encoding='utf-8')
    assert "Copy-Item -LiteralPath (Join-Path $piSource 'PIReader.exe')" not in script
    assert "Copy-Item -LiteralPath $compiledReader -Destination (Join-Path $piTarget 'PIReader.exe')" in script
    assert '$piDllNames' not in script
    assert 'three proprietary OSIsoft PI SDK DLLs are distributed in PIReader/' in script
    assert 'Copy-Item -LiteralPath $sdkInput -Destination $sdkOutput' in script
    assert 'SDK-COMPONENTS.json' in script
    assert 'no OSIsoft/AVEVA SDK DLLs bundled' in script
    import runpy
    SOURCE_SKIP_PATHS = runpy.run_path(str(ROOT / 'tools/make_zip.py'))['SOURCE_SKIP_PATHS']
    assert {'PIReader/PIReader.exe', 'PIReader/OSIsoft.PISDK.dll',
            'PIReader/OSIsoft.PISDKCommon.dll', 'PIReader/OSIsoft.PITimeServer.dll'} <= SOURCE_SKIP_PATHS


def test_release_precheck_reports_clean_and_dirty_worktrees(tmp_path):
    repo = tmp_path / 'repo'
    remote = tmp_path / 'origin.git'
    subprocess.run(['git', 'init', '-b', 'main', str(repo)], check=True, capture_output=True)
    for key, value in (('user.name', 'Precheck'), ('user.email', 'precheck@example.com')):
        subprocess.run(['git', '-C', str(repo), 'config', key, value], check=True, capture_output=True)
    readme = repo / 'README.md'
    readme.write_text('release precheck\n', encoding='utf-8')
    subprocess.run(['git', '-C', str(repo), 'add', '-A'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-m', 'initial'], check=True, capture_output=True)
    subprocess.run(['git', 'init', '--bare', str(remote)], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'remote', 'add', 'origin', str(remote)], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'push', '-u', 'origin', 'main'], check=True, capture_output=True)

    def precheck():
        return subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
             str(ROOT / 'tools' / 'check_windows_release_ready.ps1'),
             '-RepoRoot', str(repo), '-GitOnly'],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)

    clean = precheck()
    assert clean.returncode == 0, clean.stdout
    assert 'RESULT: PASS' in clean.stdout
    assert 'BLOCKED' not in clean.stdout

    (repo / 'untracked.txt').write_text('draft\n', encoding='utf-8')
    untracked = precheck()
    assert untracked.returncode == 1
    assert 'BLOCKED: Git 工作区有' in untracked.stdout
    assert '冻结 Commit' in untracked.stdout

    (repo / 'untracked.txt').unlink()
    readme.write_text('release precheck\nedited\n', encoding='utf-8')
    modified = precheck()
    assert modified.returncode == 1
    assert 'RESULT: BLOCKED' in modified.stdout

    subprocess.run(['git', '-C', str(repo), 'restore', 'README.md'], check=True)
    (repo / 'ahead.txt').write_text('local frozen commit\n', encoding='utf-8')
    subprocess.run(['git', '-C', str(repo), 'add', '-A'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-m', 'local freeze'], check=True,
                   capture_output=True)
    ahead = precheck()
    assert ahead.returncode == 0, ahead.stdout
    assert '允许从本地冻结 Commit 构建' in ahead.stdout

    client = tmp_path / 'remote-client'
    subprocess.run(['git', 'clone', '--branch', 'main', str(remote), str(client)],
                   check=True, capture_output=True)
    for key, value in (('user.name', 'Remote'), ('user.email', 'remote@example.com')):
        subprocess.run(['git', '-C', str(client), 'config', key, value], check=True,
                       capture_output=True)
    (client / 'remote.txt').write_text('remote-only commit\n', encoding='utf-8')
    subprocess.run(['git', '-C', str(client), 'add', '-A'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(client), 'commit', '-m', 'remote advance'], check=True,
                   capture_output=True)
    subprocess.run(['git', '-C', str(client), 'push', 'origin', 'main'], check=True,
                   capture_output=True)
    subprocess.run(['git', '-C', str(repo), 'fetch', 'origin'], check=True, capture_output=True)
    diverged = precheck()
    assert diverged.returncode == 1
    assert '不是 origin/main' in diverged.stdout


def test_frozen_resources_and_user_writable_paths(tmp_path):
    bundle = tmp_path / '_internal'
    (bundle / 'help').mkdir(parents=True)
    (bundle / 'help/index.html').touch()
    source = """
import sys, webbrowser
from pathlib import Path
root, bundle = map(Path, sys.argv[1:])
sys.frozen = True
sys._MEIPASS = str(bundle)
sys.path.insert(0, str(root / 'code'))
from help_link import HELP_DIR, launch_help
opened = []
webbrowser.open = lambda url, **kwargs: opened.append(url) or True
launch_help()
assert HELP_DIR == bundle / 'help'
assert opened == [(bundle / 'help/index.html').as_uri()]
"""
    subprocess.run([sys.executable, '-c', source, str(ROOT), str(bundle)],
                   cwd=tmp_path, check=True, timeout=30)


def test_third_party_notice_generator_copies_dependency_licenses(tmp_path):
    destination = tmp_path / 'notices'
    result = subprocess.run(
        [sys.executable, str(ROOT / 'tools/write_third_party_notices.py'), str(destination)],
        cwd=ROOT, capture_output=True, text=True, timeout=30)

    assert result.returncode == 0, result.stderr
    notice = (destination / 'THIRD-PARTY-NOTICES.txt').read_text(encoding='utf-8')
    assert 'numpy ' in notice.lower()
    assert 'pandas ' in notice.lower()
    assert 'pyinstaller ' in notice.lower()
    assert any((destination / 'THIRD-PARTY-LICENSES').iterdir())
    assert 'PandasTable-derived worksheet routines (code/worksheet_core/)' in notice
    assert 'Microsoft WebView2 SDK' in notice
    assert 'code/icon_resource.py' not in notice
    assert 'PIReader C# source and binary: copyright MiniJMP project maintainers; in-house, GPL-3.0-only' in notice
    assert 'PI adapter (code/pi_reader.py)' in notice
    assert 'OSIsoft/AVEVA PI SDK DLLs remain proprietary third-party components' in notice
    assert '默认优先使用 PI AF SDK' in notice
    assert 'Sdk=PI' in notice
    assert '随附三个 PI SDK 相关组件' in notice
    assert '不随包分发' in notice
    assert 'excluded from both release archives' not in notice
    licenses = destination / 'THIRD-PARTY-LICENSES'
    for name in ('LICENSE', 'NOTICE'):
        copy, = licenses.glob(f'WebView2-*-{name}.txt')
        assert copy.read_bytes() == (ROOT / 'packaging/windows/licenses' / copy.name).read_bytes()
    for name in ('formulaic', 'interface-meta', 'narwhals', 'wrapt', 'et_xmlfile'):
        distribution = metadata.distribution(name)
        package = distribution.metadata['Name']
        assert f'{package} {distribution.version}' in notice
        declared = distribution.metadata.get_all('License-File', ())
        assert declared
        for filename in declared:
            sources = [Path(distribution.locate_file(item)) for item in distribution.files
                       if str(item).endswith('/' + filename)]
            assert sources
            copies = list(licenses.glob(f'{package}-{distribution.version}-*'))
            assert any(copy.read_bytes() == sources[0].read_bytes() for copy in copies)
    listed = {canonicalize_name(line.split()[1]) for line in notice.splitlines()
              if line.startswith('- ')}
    assert not listed.intersection({'pytest', 'pip', 'setuptools', 'altgraph', 'pefile',
                                    'pyinstaller-hooks-contrib', 'pywin32-ctypes'})


def test_notice_runtime_closure_respects_markers_and_excludes_build_tools(tmp_path, monkeypatch):
    namespace = runpy.run_path(str(ROOT / 'tools/write_third_party_notices.py'))
    function = namespace['_runtime_dependencies']
    monkeypatch.setitem(function.__globals__, 'ROOT', tmp_path)
    (tmp_path / 'requirements.txt').write_text('app\n', encoding='utf-8')
    (tmp_path / 'requirements-web.txt').write_text('dependency\n', encoding='utf-8')
    distributions = {
        'app': Mock(requires=['dependency', 'optional; extra == "test"',
                              'other-platform; python_version < "2"']),
        'dependency': Mock(requires=['app']),
        'pyinstaller': Mock(requires=['build-only']),
    }
    lookup = Mock(side_effect=distributions.__getitem__)
    monkeypatch.setattr(namespace['metadata'], 'distribution', lookup)

    assert function() == [distributions[name] for name in ('app', 'dependency', 'pyinstaller')]
    assert lookup.call_count == 3


@pytest.mark.parametrize('missing', [None, 'declared', 'all'])
def test_notice_license_metadata_priority_dedup_and_missing_original(tmp_path, missing):
    namespace = runpy.run_path(str(ROOT / 'tools/write_third_party_notices.py'))
    info = tmp_path / 'sample-1.dist-info'
    info.mkdir()
    headers = 'Name: sample\nVersion: 1\n'
    if missing != 'all':
        headers += 'License-File: AUTHORS.txt\nLicense-File: LICENCE.rst\n'
    (info / 'METADATA').write_text(headers, encoding='utf-8')
    paths = ['sample-1.dist-info/METADATA']
    if missing != 'all':
        for filename in ('AUTHORS.txt', 'LICENCE.rst', 'NOTICE'):
            paths.append('sample-1.dist-info/licenses/' + filename)
            source = info / 'licenses' / filename
            source.parent.mkdir(exist_ok=True)
            if missing != 'declared' or filename != 'AUTHORS.txt':
                source.write_bytes(b'upstream original\r\n\xff')
    (info / 'RECORD').write_text(''.join(f'{path},,\n' for path in paths), encoding='utf-8')
    distribution = metadata.PathDistribution(info)
    if missing:
        with pytest.raises(FileNotFoundError, match='sample:'):
            namespace['_license_files'](distribution)
    else:
        files = namespace['_license_files'](distribution)
        assert [path.name for _, path in files] == ['AUTHORS.txt', 'LICENCE.rst', 'NOTICE']
        assert all(path.read_bytes() == b'upstream original\r\n\xff' for _, path in files)


def test_source_bundle_includes_icon_licenses_and_third_party_notices():
    script = (ROOT / 'tools' / 'build_windows_release.ps1').read_text(encoding='utf-8')

    # Licensing texts ship inside the staged source tree (packaging/ and tools/).
    assert "SOURCE_DIRS = ('code', 'help', 'icon', 'sample_data', 'web-ui', 'packaging'," in (
        ROOT / 'tools' / 'make_zip.py').read_text(encoding='utf-8')
    assert "'tools\\write_third_party_notices.py') $sourceStage" in script
