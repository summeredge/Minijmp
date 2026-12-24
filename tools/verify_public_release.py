"""Verify a public Windows candidate against its version, sources and contents.

The checks here are the ones a reviewer or CI can run without a desktop:
version provenance, archive contents, digests, SBOM and the built executable.
Splash, window focus and keyboard behaviour stay a manual acceptance step.
"""

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

from make_zip import REFERENCE_ONLY_PDFS, sha256_file
import release_metadata

PI_SDK_DLLS = frozenset({'OSIsoft.PISDK.dll', 'OSIsoft.PISDKCommon.dll', 'OSIsoft.PITimeServer.dll'})
SKIP_PARTS = frozenset({'__pycache__', '.git', '.pytest_cache', '.mypy_cache', '.venv', '.vs', 'node_modules'})
SKIP_SUFFIXES = ('.pyc', '.pyo', '.log', '.tmp', '.spec', '.pfx', '.p12', '.key', '.pem')
RUNTIME_FILES = ('MiniJMP.exe', 'LICENSE', 'README.txt', 'THIRD-PARTY-NOTICES.txt',
                 'PI-SDK-NOTICE.txt', 'PIReader/PIReader.exe', 'PIReader/config.txt', 'PIReader/tags.txt')
PI_SOURCES = ('PIReader.csproj', 'Program.cs', 'TimeExpressionParser.cs', 'Properties/AssemblyInfo.cs')
PI_RECORD = 'packaging/windows/pireader/manifest.json'
PI_INPUT = 'packaging/windows/pireader/PIReader.exe'
CLEAN_CONFIG = 'Server=\nUser=\nPassword=\nInterval=5m\nBlockDays=7'
SOURCE_FILES = (PI_RECORD, 'start.py', 'LICENSE', 'PACKAGING.md', 'SOURCE-MANIFEST.txt',
                'help/index.html', 'help/help-map.json', 'tools/build_windows_release.ps1', 'tools/make_zip.py',
                'packaging/windows/version_info.txt', 'packaging/windows/requirements-py311.lock',
                '.github/workflows/release.yml', 'PIReader/config.example.txt',
                'PIReader/tags.example.txt', *(f'PIReader/{name}' for name in PI_SOURCES))


WEB_RUNTIME_FILES = (
    'BUILD-INFO.txt', 'SOURCE-CODE.txt', 'WEB-THIRD-PARTY-LICENSES.md', 'ECHARTS-NOTICE.txt', '_internal/splash.bmp',
    '_internal/pythonnet/runtime/Python.Runtime.dll',
    '_internal/webview/lib/Microsoft.Web.WebView2.Core.dll',
    '_internal/webview/lib/Microsoft.Web.WebView2.WinForms.dll',
    '_internal/webview/lib/runtimes/win-x64/native/WebView2Loader.dll',
)
WEB_SOURCE_FILES_EXTRA = (
    'SOURCE-BUNDLE-INFO.txt', 'packaging/windows/requirements-py311-hashed.lock',
    'packaging/windows_web_entrypoint.py', 'web-ui/package.json', 'web-ui/package-lock.json',
    'web-ui/index.html', 'web-ui/src/App.vue', 'code/web_startup_splash.py',
)
WEB_RUNTIME_MARKER = 'Desktop runtime: WebView2 (offline embedded frontend; Microsoft Edge WebView2 Runtime required)'


def archive_problems(names, root, kind, *, web_preview=False):
    """Return what disqualifies an archive listing; names use forward slashes."""
    problems = []
    tops = {name.split('/', 1)[0] for name in names}
    if tops != {root}:
        problems.append(f'archive must contain only the folder {root}; found {sorted(tops)}')
    entries = {name.split('/', 1)[1] for name in names if name.startswith(root + '/')}
    required = RUNTIME_FILES if kind == 'runtime' else SOURCE_FILES
    if web_preview:
        from make_zip import WEB_SOURCE_FILES

        required += WEB_RUNTIME_FILES if kind == 'runtime' else (*WEB_SOURCE_FILES, *WEB_SOURCE_FILES_EXTRA)
    for name in required:
        if name not in entries:
            problems.append(f'{root}/{name} is missing from the {kind} archive')
    if kind == 'runtime' and not any(name.startswith('_internal/') for name in entries):
        problems.append(f'{root}/_internal is missing from the runtime archive')
    for name in sorted(names):
        parts = name.split('/')
        relative = '/'.join(parts[1:])
        base = parts[-1]
        suffix = Path(base).suffix.lower()
        if SKIP_PARTS.intersection(parts):
            problems.append(f'build cache or repository data in the archive: {name}')
        elif suffix in SKIP_SUFFIXES:
            problems.append(f'temporary or signing file in the archive: {name}')
        elif base.lower().startswith('osisoft.'):
            problems.append(f'proprietary PI SDK component in the archive: {name}')
        elif base == 'SDK-COMPONENTS.json':
            problems.append(f'proprietary SDK inventory in the archive: {name}')
        elif kind == 'source' and relative in REFERENCE_ONLY_PDFS:
            problems.append(f'reference PDF not cleared for redistribution: {name}')
        elif kind == 'source' and (relative.startswith('code/pandastable_local/') or
                relative in ('code/MiniJMP.py', 'code/modified_app.py', 'code/modified_table.py',
                             'packaging/windows_entrypoint.py', 'code/help.json', 'code/freeze.py') or
                relative.startswith('code/') and base.endswith('_dialog.py')):
            problems.append(f'retired GUI source in the Web archive: {name}')
        elif kind == 'runtime' and (
            {'_tcl_data', '_tk_data', 'pandastable_local', 'pandastable'}.intersection(parts)
            or base.lower().startswith(('_tkinter.', 'tcl86', 'tk86'))
        ):
            problems.append(f'legacy GUI runtime component in the Web archive: {name}')
        elif kind == 'source' and relative in ('PIReader/PIReader.exe', 'PIReader/config.txt', 'PIReader/tags.txt', PI_INPUT):
            problems.append(f'PIReader runtime or local PI settings in the archive: {name}')
        elif kind == 'runtime' and relative.startswith('PIReader/') and relative not in RUNTIME_FILES:
            problems.append(f'unexpected PIReader file in a public runtime archive: {name}')
        elif base.lower() in ('config.txt', 'tags.txt') and relative not in ('PIReader/config.txt', 'PIReader/tags.txt'):
            problems.append(f'local PI settings in the archive: {name}')
        elif base == '.env' or base.startswith('.env.'):
            problems.append(f'local environment settings in the archive: {name}')
    return problems



def template_problems(handle, root, kind):
    """Only the known blank templates may accompany the PI component."""
    problems = []
    config = 'config.txt' if kind == 'runtime' else 'config.example.txt'
    tags = 'tags.txt' if kind == 'runtime' else 'tags.example.txt'
    for name, expected in ((config, CLEAN_CONFIG), (tags, '')):
        entry = f'{root}/PIReader/{name}'
        if entry in handle.namelist():
            text = handle.read(entry).decode('utf-8-sig', 'replace').replace('\r\n', '\n').strip()
            if text != expected:
                problems.append(f'PI template is not clean: {entry}')
    return problems


def sums_problems(text, base):
    """Return digest mismatches for a SHA256SUMS file inside base."""
    problems = []
    entries = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        digest, separator, relative = line.partition('  ')
        if not separator or not re.fullmatch('[0-9A-F]{64}', digest):
            problems.append(f'SHA256SUMS line is not DIGEST  PATH: {line}')
            continue
        entries += 1
        target = base / relative
        if not target.is_file():
            target = base.parent / relative
        if not target.is_file():
            problems.append(f'SHA256SUMS names a missing file: {relative}')
        elif sha256_file(target) != digest:
            problems.append(f'SHA256SUMS digest does not match {relative}')
    if not entries:
        problems.append('SHA256SUMS lists no files')
    return problems


def build_info_problems(text, release, commit, *, product=None, unreleased_candidate=False, web_desktop=False):
    """Return what a BUILD-INFO.txt states wrongly for this candidate."""
    problems = []
    expected_tag = 'none (unreleased candidate)' if unreleased_candidate else product
    lines = text.splitlines()
    for prefix, expected in (('Release name: ', release), ('Git Tag: ', expected_tag),
                             ('Base Git HEAD: ', commit)):
        line = next((item for item in lines if item.startswith(prefix)), None)
        if line is None:
            problems.append(f'BUILD-INFO.txt has no {prefix.strip()} line')
        elif expected and line[len(prefix):] != expected:
            problems.append(f'BUILD-INFO.txt {prefix.strip()} is {line[len(prefix):]!r}, not {expected!r}')
    mode = next((item for item in lines if item.startswith('Build mode: ')), '')
    expected_mode = 'Unreleased Public candidate' if unreleased_candidate else 'Public '
    if not mode.startswith('Build mode: ' + expected_mode):
        problems.append(f'BUILD-INFO.txt Build mode does not match {expected_mode.strip()!r}')
    if web_desktop:
        if WEB_RUNTIME_MARKER not in lines:
            problems.append('BUILD-INFO.txt does not identify the V2 WebView2 runtime')
        if not any(re.fullmatch(r'Frontend SHA256: [0-9A-F]{64}', line) for line in lines):
            problems.append('BUILD-INFO.txt has no valid embedded frontend SHA-256')
    return problems


def sbom_problems(document, product, expected_tag=None, *, commit=None, web_desktop=False):
    """Return version or distribution problems in a CycloneDX document."""
    problems = []
    metadata = document.get('metadata', {})
    component = metadata.get('component', {})
    if component.get('version') != product.lstrip('v'):
        problems.append(f"SBOM version {component.get('version')!r} is not {product.lstrip('v')!r}")
    properties = {item['name']: item['value'] for item in metadata.get('properties', [])
                  if isinstance(item, dict) and 'name' in item}
    expected_tag = expected_tag or product
    if properties.get('minijmp:tag') != expected_tag:
        problems.append(f"SBOM tag {properties.get('minijmp:tag')!r} is not {expected_tag!r}")
    if commit and properties.get('minijmp:commit') != commit:
        problems.append('SBOM build commit does not match the candidate commit')
    webview = False
    for component in document.get('components', []):
        name = str(component.get('name', ''))
        if name == 'Microsoft WebView2 SDK':
            webview = any(item.get('name') == 'minijmp:distributed' and item.get('value') == 'true'
                          for item in component.get('properties', []))
        if web_desktop and name == 'Tcl/Tk':
            problems.append('Tcl/Tk is not a V2 WebView2 component')
        if name in PI_SDK_DLLS or name.lower().startswith('osisoft.'):
            shipped = {item['name']: item['value'] for item in component.get('properties', [])
                       if isinstance(item, dict) and 'name' in item}
            if shipped.get('minijmp:distributed') != 'false':
                problems.append(f'SBOM still reports the PI SDK component {name}')
    if web_desktop and not webview:
        problems.append('SBOM is missing the distributed Microsoft WebView2 SDK')
    return problems


def reader_record(root=release_metadata.ROOT):
    record = json.loads((root / PI_RECORD).read_text(encoding='utf-8'))
    for key, pattern in (('version', r'[0-9]+(?:[.][0-9]+){3}'),
                         ('sha256', r'[0-9A-F]{64}')):
        value = record.get(key)
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ValueError(f'Invalid {key} in {PI_RECORD}')
    return record


def check_reader_input(root=release_metadata.ROOT):
    executable = root / PI_INPUT
    if not executable.is_file():
        return [f'Fixed PIReader input missing: {executable}']
    record = reader_record(root)
    if sha256_file(executable) != record['sha256']:
        return ['Fixed PIReader SHA256 does not match the approved input record']
    return executable_problems(executable, record['version'], reader=True)


def executable_problems(executable, expected_file_version, *, reader=False, web_preview=False):
    """Return problems with the file version, icon and splash payload of an EXE."""
    import pefile

    problems = []
    pe = pefile.PE(str(executable), fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        resources = {entry.id for entry in getattr(pe, 'DIRECTORY_ENTRY_RESOURCE', []).entries}
        strings = {}
        for group in getattr(pe, 'FileInfo', []):
            for entry in group:
                for table in getattr(entry, 'StringTable', []):
                    strings.update({key.decode('utf-8', 'replace'): value.decode('utf-8', 'replace')
                                    for key, value in table.entries.items()})
        file_version = strings.get('FileVersion', '')
        if reader:
            clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
            flags = pe.get_dword_at_rva(clr.VirtualAddress + 16) if clr.VirtualAddress else None
            if pe.FILE_HEADER.Machine != 0x14c or flags is None or flags & 0x20002 != 2:
                problems.append('PIReader must be I386 / Required32Bit')
    finally:
        pe.close()
    if file_version != expected_file_version:
        problems.append(f'EXE file version {file_version!r} is not {expected_file_version!r}')
    if reader:
        if strings.get("ProductName") not in ("MiniJMP PI Reader", "PIReader"):
            problems.append("PIReader product name does not match")
        return problems
    if 14 not in resources:  # RT_GROUP_ICON
        problems.append('EXE has no application icon resource')
    from PyInstaller.archive.readers import CArchiveReader, PKG_ITEM_SPLASH
    archive = CArchiveReader(str(executable))
    toc = archive.toc
    has_splash = any(entry[-1] == PKG_ITEM_SPLASH for entry in toc.values())
    if not web_preview and not has_splash:
        problems.append('EXE embeds no startup splash payload')
    if web_preview:
        if has_splash:
            problems.append('EXE embeds the Tcl/Tk startup splash payload')
        if 'windows_web_entrypoint' not in toc:
            problems.append('EXE has no V2 WebView2 entry point')
        modules = archive.open_embedded_archive('PYZ.pyz').toc
        if 'minijmp_web_assets' not in modules:
            problems.append('EXE does not embed the offline Web frontend')
        if 'web_startup_splash' not in modules:
            problems.append('EXE does not embed the native Web startup window')
        for module in modules:
            if (module.split('.')[0] in {'tkinter', '_tkinter', 'pandastable', 'pandastable_local', 'MiniJMP', 'stat_table_view'}
                or module.startswith(('matplotlib.backends.backend_tk', 'matplotlib.backends._backend_tk'))):
                problems.append(f'EXE embeds legacy GUI module {module}')
    return problems


def verify(audit, release=None, commit=None, *, unreleased_candidate=False, web_preview=None):
    """Return (problems, product) for the candidate in the audit directory."""
    audit = Path(audit)
    product, display = release_metadata.release_titles()
    # V2 release metadata requires WebView2. The old opt-in verifier is kept
    # only for historical library/tests, never as a V2 CLI bypass.
    web_preview = (int(product.lstrip('v').split('.')[0]) >= 2) or bool(web_preview)
    release = release or display
    commit = commit or None
    problems = []
    try:
        record = reader_record()
    except (OSError, ValueError) as error:
        return [str(error)], product
    archive = audit / f'MiniJMP-{release}-Windows-x64-portable.zip'
    source = audit / f'MiniJMP-{release}-Source.zip'
    sums = audit / f'SHA256SUMS-{release}.txt'
    sbom = audit / 'SBOM.cdx.json'
    runtime = audit.parent / f'MiniJMP-{release}'
    for path in (archive, source, sums, sbom):
        if not path.is_file():
            problems.append(f'missing candidate file: {path}')
    if problems:
        return problems, product

    archived_records = {}
    with zipfile.ZipFile(archive) as handle:
        for name in ('BUILD-INFO.txt', 'SOURCE-CODE.txt'):
            entry = f'MiniJMP-{release}/{name}'
            if entry in handle.namelist():
                archived_records[name] = handle.read(entry)
        broken = handle.testzip()
        if broken:
            problems.append(f'corrupt runtime archive entry: {broken}')
        problems.extend(archive_problems(handle.namelist(), f'MiniJMP-{release}', 'runtime', web_preview=web_preview))
        if web_preview:
            # testzip checks CRC, but an already empty DLL has a valid CRC too.
            required_dlls = {f'MiniJMP-{release}/{name}' for name in WEB_RUNTIME_FILES
                             if name.lower().endswith('.dll')}
            for entry in handle.infolist():
                if entry.filename in required_dlls and not entry.file_size:
                    problems.append(f'{entry.filename} is empty in the runtime archive')
        problems.extend(template_problems(handle, f'MiniJMP-{release}', 'runtime'))
        reader_entry = f'MiniJMP-{release}/PIReader/PIReader.exe'
        reader_hash = (hashlib.sha256(handle.read(reader_entry)).hexdigest().upper()
                       if reader_entry in handle.namelist() else None)
        executable_hash = None
        entry = f'MiniJMP-{release}/MiniJMP.exe'
        if entry in handle.namelist():
            executable_hash = hashlib.sha256(handle.read(entry)).hexdigest().upper()
    with zipfile.ZipFile(source) as handle:
        broken = handle.testzip()
        if broken:
            problems.append(f'corrupt source archive entry: {broken}')
        problems.extend(archive_problems(handle.namelist(), f'MiniJMP-{release}-source', 'source', web_preview=web_preview))
        problems.extend(template_problems(handle, f'MiniJMP-{release}-source', 'source'))
        source_record = f'MiniJMP-{release}-source/{PI_RECORD}'
        if source_record in handle.namelist():
            try:
                if json.loads(handle.read(source_record)) != record:
                    problems.append('PIReader source archive input record mismatch')
            except ValueError:
                problems.append('PIReader source archive input record is invalid JSON')
        source_info = f'MiniJMP-{release}-source/SOURCE-BUNDLE-INFO.txt'
        if web_preview and commit and source_info in handle.namelist():
            lines = handle.read(source_info).decode('utf-8-sig', 'replace').splitlines()
            if f'Base Git HEAD: {commit}' not in lines:
                problems.append('Source bundle build commit does not match the candidate commit')
        version_info = f'MiniJMP-{release}-source/packaging/windows/version_info.txt'
        if version_info in handle.namelist():
            declared = re.search(r"'ProductVersion', '([^']+)'",
                                 handle.read(version_info).decode('utf-8', 'replace'))
            if not declared or declared.group(1) != product:
                problems.append(f'source archive declares version '
                                f'{declared.group(1) if declared else "nothing"}, not {product}')

    executable = runtime / 'MiniJMP.exe'
    if not executable.is_file():
        problems.append(f'missing built executable: {executable}')
    else:
        if executable_hash and sha256_file(executable) != executable_hash:
            problems.append('the EXE inside the runtime archive differs from the built EXE')
        expected_file_version = release_metadata.identifiers()['product:fileversion']
        try:
            if web_preview:
                problems.extend(executable_problems(executable, expected_file_version, web_preview=True))
            else:
                problems.extend(executable_problems(executable, expected_file_version))
        except Exception as error:  # pefile/PyInstaller refusals are findings, not crashes
            problems.append(f'cannot inspect {executable.name}: {error}')
        build_info = runtime / 'BUILD-INFO.txt'
        if not build_info.is_file():
            problems.append('missing BUILD-INFO.txt beside the built executable')
        else:
            problems.extend(build_info_problems(
                build_info.read_text(encoding='utf-8-sig'), release, commit,
                product=product, unreleased_candidate=unreleased_candidate, web_desktop=web_preview))

    reader = runtime / 'PIReader/PIReader.exe'
    if not reader.is_file():
        problems.append(f'missing built executable: {reader}')
    else:
        digest = sha256_file(reader)
        if reader_hash != record['sha256']:
            problems.append('Archive PIReader SHA256 differs from the approved fixed input')
        if digest != reader_hash:
            problems.append('PIReader inside the archive differs from the built EXE')
        info = runtime / 'BUILD-INFO.txt'
        text = info.read_text(encoding='utf-8-sig') if info.is_file() else ''
        for line in ('PIReader: reused verified binary',
                     f"PIReader version: {record['version']}",
                     f'PIReader SHA256: {digest}'):
            if line not in text.splitlines():
                problems.append('PIReader BUILD-INFO mismatch: ' + line.split(':', 1)[0])
        try:
            problems.extend(executable_problems(reader, record['version'], reader=True))
        except Exception as error:
            problems.append(f'cannot inspect PIReader.exe: {error}')

    problems.extend(sums_problems(sums.read_text(encoding='utf-8-sig', errors='replace'), audit))
    sums_text = sums.read_text(encoding='utf-8-sig', errors='replace')
    listed = {line.partition('  ')[2].strip() for line in sums_text.splitlines() if line.strip()}
    records = ('BUILD-INFO.txt', 'SOURCE-CODE.txt') if web_preview else ()
    for name in records:
        copies = (runtime / name, audit / name)
        if any(not path.is_file() or path.read_bytes() != archived_records.get(name) for path in copies):
            problems.append(f'{name} differs across runtime, ZIP and release audit assets')
    expected_files = (archive.name, source.name) + (('SBOM.cdx.json',) + records if web_preview else ())
    for name in expected_files:
        if name not in listed:
            problems.append(f'SHA256SUMS does not list {name}')
    try:
        document = json.loads(sbom.read_text(encoding='utf-8'))
        problems.extend(sbom_problems(
            document, product, 'unreleased' if unreleased_candidate else product,
            commit=commit, web_desktop=web_preview))
        components = [item for item in document.get('components', []) if item.get('name') == 'PIReader.exe']
        if len(components) != 1:
            problems.append('SBOM must contain exactly one PIReader.exe component')
        else:
            item = components[0]
            props = {p['name']: p['value'] for p in item.get('properties', [])}
            if (item.get('version') != record['version']
                    or props.get('minijmp:distributed') != 'true'
                    or {'alg': 'SHA-256', 'content': reader_hash} not in item.get('hashes', [])):
                problems.append('SBOM PIReader version, distribution or hash mismatch')
    except ValueError as error:
        problems.append(f'SBOM.cdx.json is not valid JSON: {error}')
    return problems, product


def summary_markdown(audit, release, product, commit, artifact):
    """Return the job summary for a candidate that just passed verification."""
    import os
    import platform

    audit = Path(audit)
    runner = ' '.join(item for item in (os.environ.get('RUNNER_OS', ''), os.environ.get('ImageOS', ''))
                      if item) or 'unknown runner'
    lines = [
        '## Windows 公开候选包',
        '',
        f'- 版本：{release}（{product}）',
        f'- Commit：{commit}',
        f'- Runner：{runner}；Python {platform.python_version()}',
        '- 构建：成功（公开 Windows 包，未签名，不含 PI SDK）',
        '- 测试：packaging / worksheet / file / clipboard 通过（见本作业上方步骤）',
        '- 校验：ZIP CRC、SHA256、包内容、SBOM 与 EXE 版本一致',
        '',
        '| 资产 | 大小 | SHA256 |',
        '| --- | --- | --- |',
    ]
    for name in (f'MiniJMP-{release}-Windows-x64-portable.zip',
                 f'MiniJMP-{release}-Source.zip'):
        path = audit / name
        lines.append(f'| {name} | {path.stat().st_size / 2**20:.1f} MiB | {sha256_file(path)} |')
    lines += [
        '',
        f'- 其余资产：SHA256SUMS-{release}.txt、SBOM.cdx.json、SBOM.csv、'
        'RUNTIME-CONTENTS.csv、BUILD-INFO.txt',
        f'- 下载：本次运行页面的 Artifacts 区域，名称 `{artifact}`。',
        '- 构建作业不会创建 Release；仅受发布开关约束的 Tag 推送会进入独立发布作业。',
        '',
    ]
    return '\n'.join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ['--check-reader-input']:
        try:
            problems = check_reader_input()
        except Exception as error:
            problems = [str(error)]
        for problem in problems:
            print(f'BLOCKED: {problem}')
        return int(bool(problems))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audit', type=Path, help='directory holding the candidate archives')
    parser.add_argument('--release', help='release name, such as V1.2.1; derived from the metadata')
    parser.add_argument('--commit', help='expected Git commit of the build')
    parser.add_argument('--unreleased-candidate', action='store_true',
                        help='require the untagged candidate marker in BUILD-INFO and SBOM')
    parser.add_argument('--web-desktop', '--web-preview', dest='web_preview', action='store_true',
                        help='require WebView2 (default for V2 and later)')
    parser.add_argument('--artifact', default='', help='Actions artifact name for the summary')
    parser.add_argument('--summary', type=Path, help='append a Markdown summary to this file')
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    problems, product = verify(args.audit, args.release, args.commit,
                               unreleased_candidate=args.unreleased_candidate, web_preview=args.web_preview)
    for problem in problems:
        print(f'BLOCKED: {problem}')
    if problems:
        return 1
    print(f'PASS: public candidate {product} is consistent, complete and free of PI SDK components.')
    if args.summary:
        _, release = release_metadata.release_titles()
        text = summary_markdown(args.audit, args.release or release, product,
                                args.commit or '', args.artifact)
        with args.summary.open('a', encoding='utf-8') as handle:
            handle.write(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
