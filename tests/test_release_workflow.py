"""执行 Workflow 的实际 Tag/Commit 检查块；不构建、不联网。"""
import ast
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/release.yml'
V2_WORKFLOW = ROOT / '.github/workflows/build-v2-release-candidate.yml'


def step(name):
    text = WORKFLOW.read_text(encoding='utf-8')
    block = text.split('      - name: ' + name + '\n', 1)[1].split('\n      - name:', 1)[0]
    return '\n'.join(line[10:] for line in block.split('        run: |\n', 1)[1].splitlines())


@pytest.mark.parametrize('scenario', [
    'tag_push', 'manual_same', 'manual_main_ahead', 'invalid_tag',
    'version_mismatch', 'identifier_mismatch', 'tag_head_mismatch', 'unmerged_tag',
])
def test_checkout_commit_validation(tmp_path, scenario):
    repo = tmp_path / 'repo'
    repo.mkdir()
    for name in ('tools/release_metadata.py', 'tools/build_windows_release.ps1',
                 'packaging/windows/version_info.txt', 'README.md',
                 'PIReader/Properties/AssemblyInfo.cs', 'packaging/windows/USAGE.txt', 'CHANGES'):
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)

    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True,
                                       stderr=subprocess.PIPE).strip()

    git('init', '--initial-branch=main')
    git('config', 'user.name', 'Workflow test')
    git('config', 'user.email', 'workflow@example.invalid')
    git('commit', '--allow-empty', '-m', 'initial main')
    base = git('rev-parse', 'HEAD')
    if scenario == 'identifier_mismatch':
        about = repo / 'README.md'
        source = about.read_text(encoding='utf-8')
        source, count = re.subn(r'当前版本：V[0-9.]+', '当前版本：V999.0', source)
        assert count == 1
        about.write_text(source, encoding='utf-8')
    git('add', '.')
    git('commit', '-m', 'version under test')
    target_commit = git('rev-parse', 'HEAD')
    git('update-ref', 'refs/remotes/origin/main', base if scenario == 'unmerged_tag' else target_commit)
    tag = subprocess.check_output([sys.executable, str(repo / 'tools/release_metadata.py'),
                                   '--print-product'], text=True).strip()
    git('tag', '-a', tag, '-m', 'release tag')
    event_commit = target_commit
    if scenario in ('manual_main_ahead', 'tag_head_mismatch'):
        (repo / 'later.txt').write_text('main advanced', encoding='utf-8')
        git('add', '.')
        git('commit', '-m', 'main advances')
        event_commit = git('rev-parse', 'HEAD')
    if scenario != 'tag_head_mismatch':
        git('checkout', '--detach', tag)
    if scenario == 'invalid_tag':
        tag = 'main'
    elif scenario == 'version_mismatch':
        tag = 'v999.0.0'
        git('tag', tag)
    output = tmp_path / 'outputs.txt'
    script = tmp_path / 'validate.ps1'
    script.write_text(step('Check the tag, the version identifiers and the build commit'),
                      encoding='utf-8-sig')
    env = dict(os.environ, TAG=tag, GITHUB_SHA=event_commit, GITHUB_OUTPUT=str(output))
    env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env['PATH']
    result = subprocess.run(['powershell', '-NoProfile', '-File', str(script)], cwd=repo,
                            env=env, capture_output=True, text=True, timeout=30)
    if scenario in ('invalid_tag', 'version_mismatch', 'identifier_mismatch', 'tag_head_mismatch', 'unmerged_tag'):
        assert result.returncode != 0, result.stdout
        assert not output.exists()
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert output.read_text(encoding='utf-8-sig').strip() == 'commit=' + target_commit
        if scenario == 'manual_main_ahead':
            assert event_commit != target_commit


def test_commit_wiring_and_publish_permissions_stay_restricted():
    text = WORKFLOW.read_text(encoding='utf-8')
    assert 'ref: ${{ github.event_name == \'workflow_dispatch\' && inputs.tag || github.ref }}' in text
    assert re.search(r'id: checkout\s', text)
    assert 'BUILD_COMMIT: ${{ steps.checkout.outputs.commit }}' in text
    verify = step('Verify the candidate and write the job summary')
    assert '--commit $env:BUILD_COMMIT' in verify and 'GITHUB_SHA' not in verify
    assert 'permissions:\n  contents: read' in text
    publish = text.split('\n  publish:', 1)[1]
    assert "github.event_name == 'push' && !github.event.deleted &&" in publish
    assert 'inputs.publish' not in text
    assert "vars.MINIJMP_ENABLE_PUBLISH == 'true'" in publish
    assert 'environment: release' in publish
    assert 'permissions:\n      contents: write' in publish
    assert 'gh release create $env:TAG --verify-tag' in publish
    checks = step('Run packaging, data and targeted statistical tests')
    for regression in ('tests/test_mj_a01_a06_numerics.py',
                       'tests/test_g11_quality_tables.py::test_plot_dialog_and_statistical_dependencies_unchanged',
                       'tests/test_g12_tables.py::test_utilities_interval_computation_and_reviewed_source'):
        assert regression in checks
    for path, node in re.findall(r'(tests/[^\s:]+\.py)::([A-Za-z0-9_]+)', checks):
        syntax = ast.parse((ROOT / path).read_bytes())
        assert any(isinstance(item, ast.FunctionDef) and item.name == node for item in syntax.body), path + '::' + node


def test_public_build_requires_fixed_reader_and_no_sdk_settings():
    script = (ROOT / 'tools/build_windows_release.ps1').read_text(encoding='utf-8-sig')
    assert '--check-reader-input' in script
    build = step('Build the public candidate')
    assert '-PiSdkDirectory' not in build and '-AfSdkDirectory' not in build
    assert '-FrameworkReferenceDirectory' not in build
    text = WORKFLOW.read_text(encoding='utf-8')
    assert 'runs-on: windows-2022' in text
    assert not any(name in text for name in ('MINIJMP_BUILD_RUNNER', 'MINIJMP_PI_SDK_DIRECTORY',
                                             'MINIJMP_FRAMEWORK_REFERENCE_DIRECTORY'))


def test_public_staging_keeps_reader_and_clean_templates_without_sdk(tmp_path):
    source = (ROOT / 'tools/build_windows_release.ps1').read_text(encoding='utf-8-sig')
    block = source.split("Copy-Item -LiteralPath (Join-Path $root 'packaging\\windows\\PI-SDK-NOTICE.txt')", 1)
    assert len(block) == 2
    block = "Copy-Item -LiteralPath (Join-Path $root 'packaging\\windows\\PI-SDK-NOTICE.txt')" + block[1].split('$buildMode =', 1)[0]
    target = tmp_path / 'runtime'
    target.mkdir()
    compiled = tmp_path / 'fixed.exe'
    compiled.write_bytes(b'verified reader fixture')
    script = tmp_path / 'stage.ps1'
    script.write_text("$ErrorActionPreference = 'Stop'\n$isPublicPackage = $true\n" +
                      "$root = $env:TEST_ROOT\n$releaseDir = $env:TEST_TARGET\n" +
                      "$compiledReader = $env:TEST_COMPILED\n" + block, encoding='utf-8-sig')
    result = subprocess.run(['powershell', '-NoProfile', '-File', str(script)],
                            env=dict(os.environ, TEST_ROOT=str(ROOT), TEST_TARGET=str(target),
                                     TEST_COMPILED=str(compiled)), capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert sorted(p.name for p in (target / 'PIReader').iterdir()) == ['PIReader.exe', 'config.txt', 'tags.txt']
    assert (target / 'PIReader/PIReader.exe').read_bytes() == compiled.read_bytes()
    assert (target / 'PIReader/config.txt').read_bytes() == (ROOT / 'PIReader/config.example.txt').read_bytes()
    assert not (target / 'PIReader/tags.txt').read_text(encoding='utf-8').strip()


def test_v2_candidate_reuses_the_release_script_and_upload_paths():
    text = V2_WORKFLOW.read_text(encoding='utf-8')
    triggers = text.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
    assert triggers.strip() == 'workflow_dispatch:'
    assert "if: github.ref == 'refs/heads/main'" in text and 'next/web-ui' not in text
    assert 'runs-on: windows-2022' in text
    assert "node-version: '24'" in text
    assert "python-version: '3.11'" in text
    assert 'actions/upload-artifact@v4' in text
    assert './tools/build_windows_release.ps1 -UnreleasedCandidate' in text
    assert 'tools/release_env.py --install-locked' in text
    assert '-BranchCandidate' not in text and 'release create' not in text
    assert 'dist/MiniJMP-${{ steps.checkout.outputs.candidate }}-Release/' in text
    assert 'candidate=$release-$($head.Substring(0, 7))' in text
    assert '$name = $env:CANDIDATE' in text
    assert "--unreleased-candidate" in text
    assert "ref: ${{ github.sha }}" in text
    assert "EVENT_SHA: ${{ github.sha }}" in text and '$head -ne $env:EVENT_SHA' in text


def test_v2_public_release_is_not_a_legacy_or_preview_build():
    text = WORKFLOW.read_text(encoding='utf-8')
    assert "on:\n  push:\n    tags:\n      - 'v*'\n  workflow_dispatch:" in text
    build = step('Build the public candidate')
    script = (ROOT / 'tools/build_windows_release.ps1').read_text(encoding='utf-8-sig')
    assert "node-version: '24'" in text and 'tools/release_env.py --install-locked' in text
    assert '-Public -PythonPath' in build and '-UnreleasedCandidate' not in build
    assert 'origin/main' in step('Check the tag, the version identifiers and the build commit')
    assert 'packaging\\windows_web_entrypoint.py' in script
    assert 'packaging\\windows_entrypoint.py' not in script
    assert '$WebPreview' not in script and "'--splash'" not in script
    assert "'MiniJMP · 工作区'" in script and "'--web-desktop'" in script
    assert 'tests/test_web_startup_splash.py' in text and 'node --test ' in text


def test_public_upload_keeps_digest_checked_release_records_beside_sums():
    text = WORKFLOW.read_text(encoding='utf-8')
    upload = text.split('      - name: Upload the candidate artifacts\n', 1)[1].split('\n  publish:', 1)[0]
    for name in ('BUILD-INFO.txt', 'SOURCE-CODE.txt'):
        assert f'dist/MiniJMP-${{{{ steps.meta.outputs.release }}}}-Release/{name}' in upload
        assert f'dist/MiniJMP-${{{{ steps.meta.outputs.release }}}}/{name}' not in upload
