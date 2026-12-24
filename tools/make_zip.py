"""Create and verify release archives with the Windows-friendly standard library."""

import argparse
from fnmatch import fnmatchcase
import hashlib
import os
import re
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath


# Build caches never belong in a release archive, including PIReader obj/bin output.
SKIP_DIRS = {'__pycache__', '.pytest_cache', '.mypy_cache', '.git', '.venv', 'obj', 'bin', 'node_modules',
             '.agent-memory', '.stage'}
SKIP_SUFFIXES = {'.pyc', '.pyo'}
DLP_HEADER = b'%TSD-Header-'

# Corresponding-source inputs; the release ships the whole tree of these paths.
SOURCE_DIRS = ('code', 'help', 'icon', 'sample_data', 'web-ui', 'packaging',
               'PIReader', 'tests', 'tools', 'docs', '.github')
SOURCE_FILES = ('.gitignore', 'LICENSE', 'README.md', 'CHANGES', 'AGENTS.md', 'CODING_STANDARDS.md',
                'CONTRIBUTING.md', 'README_EN.md', '.gitattributes', '.readthedocs.yaml',
                'requirements.txt', 'start.py', 'setup_env.bat',
                'win_start.bat', 'win_start_no_cmd_win.vbs', 'PACKAGING.md')
WEB_SOURCE_FILES = ('start_web.py', 'start_mcp.py', 'requirements-web.txt', 'requirements-mcp.txt')
SOURCE_FILES += WEB_SOURCE_FILES
SOURCE_SKIP_SUFFIXES = {'.log', '.tmp', '.bak', '.orig', '.swp'}
SOURCE_SKIP_NAMES = {'.DS_Store', 'Thumbs.db', 'local_settings.py'}
# These tracked vendor manuals have not been cleared for public redistribution.
REFERENCE_ONLY_PDFS = {'docs/ext/GageRRWhitePaper.pdf', 'docs/minitab19_session_commands.pdf'}
SOURCE_SKIP_PATHS = REFERENCE_ONLY_PDFS | {
    'packaging/windows/pireader/PIReader.exe',
    'PIReader/PIReader.exe',
    'PIReader/config.txt',
    'PIReader/tags.txt',
    'PIReader/OSIsoft.PISDK.dll',
    'PIReader/OSIsoft.PISDKCommon.dll',
    'PIReader/OSIsoft.PITimeServer.dll',
}
SOURCE_SKIP_PATTERNS = (
    '*.draft.*', '*_draft.*',
    'docs/release/pyinstaller-build-V*.txt',
    'docs/release/build-inputs-V*.txt',
    'docs/_build/*',
    'PIReader/.vs/*',
    'web-ui/dist/*',
)


def _linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0)
                                              & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def package_files(source):
    source = Path(source)
    files = []
    for base, dirs, names in os.walk(source):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        for name in dirs + names:
            path = Path(base) / name
            if _linked(path):
                raise ValueError(f'Linked package input: {path}')
        files.extend(Path(base) / name for name in names
                     if Path(name).suffix.lower() not in SKIP_SUFFIXES)
    return sorted(files)


def zip_directory(source, destination, root_name=None):
    source, destination = Path(source), Path(destination)
    if not source.is_dir():
        raise NotADirectoryError(f'Not a directory: {source}')
    if destination.exists():
        raise FileExistsError(f'Refusing to overwrite existing archive: {destination}')
    files = package_files(source)
    if not files:
        raise ValueError(f'No files to archive in {source}')
    root_name = root_name or source.name
    # zipfile writes UTF-8 names for non-ASCII entries; keep forward slashes.
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, f'{root_name}/{path.relative_to(source).as_posix()}')
    with zipfile.ZipFile(destination) as archive:
        broken = archive.testzip()
    if broken:
        raise RuntimeError(f'Corrupt archive entry: {broken}')
    return len(files)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest().upper()


def stable_sha256(path, settle=0.0, interval=15.0, attempts=3, sleep=time.sleep,
                  digest=sha256_file):
    """Return the digest once full content reads stop changing.

    shortcut: a DLP rewrite landing between two equal reads still slips through,
    so re-verify after writing SHA256SUMS (PACKAGING.md section A).
    """
    if settle:
        sleep(settle)
    digest_value = digest(path)
    for _ in range(attempts - 1):
        sleep(interval)
        current = digest(path)
        if current != digest_value:
            raise RuntimeError(
                f'{Path(path).name} changed after it was written: '
                f'{digest_value} -> {current}')
        digest_value = current
    return digest_value


def archive_entry_sha256(archive_path, entry):
    with zipfile.ZipFile(archive_path) as archive:
        if entry not in archive.namelist():
            raise KeyError(f'Archive has no entry {entry}')
        return hashlib.sha256(archive.read(entry)).hexdigest().upper()


def find_encrypted_containers(root):
    """Return files DLP replaced with a TsdEncrypt container."""
    root = Path(root)
    candidates = [root] if root.is_file() else root.rglob('*')
    hits = []
    for path in candidates:
        if path.is_file():
            with open(path, 'rb') as handle:
                if handle.read(len(DLP_HEADER)) == DLP_HEADER:
                    hits.append(path)
    return hits


def write_manifest(root, destination):
    """Record the exact build inputs with content digests."""
    root = Path(root)
    destination = Path(destination)
    manifest_path = destination.resolve()
    lines = ['SHA256  RELATIVE-PATH']
    files = [path for path in package_files(root) if path.resolve() != manifest_path]
    for path in files:
        lines.append(f'{sha256_file(path)}  {path.relative_to(root).as_posix()}')
    destination.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return len(files)


def _relative_name(name):
    # Only portable, relative file names. Do not normalize aliases into valid entries.
    parts = name.split('/')
    if (PureWindowsPath(name).drive or ':' in name or '\\' in name or
            any(not part or part in ('.', '..') or part[-1] in ' .' or
                PureWindowsPath(part).is_reserved() for part in parts) or
            any(ord(c) < 32 for c in name)):
        raise ValueError(f'Invalid source entry: {name!r}')
    return PurePosixPath(name)


def _controlled_names(root):
    if (root / '.git').exists():
        args = ['git', '-C', str(root)]
        data = subprocess.check_output([*args, 'ls-files', '--stage', '-z']).decode('utf-8')
        for item in data.split('\0'):
            if item:
                fields, name = item.split('\t', 1)
                mode, _object, stage = fields.split()
                if stage != '0' or mode not in ('100644', '100755'):
                    raise ValueError(f'Non-regular or unmerged Git entry: {name}')
                yield _relative_name(name), None
        return
    manifest = root / 'SOURCE-MANIFEST.txt'
    if not manifest.is_file() or _linked(manifest):
        raise ValueError('Source needs a Git checkout or its original SOURCE-MANIFEST.txt.')
    lines = manifest.read_text(encoding='utf-8-sig').splitlines()
    if not lines or lines[0] != 'SHA256  RELATIVE-PATH':
        raise ValueError('Invalid SOURCE-MANIFEST.txt header')
    for line in lines[1:]:
        match = re.fullmatch(r'([0-9a-fA-F]{64})  (.+)', line)
        if not match:
            raise ValueError('Invalid source manifest record')
        yield _relative_name(match[2]), match[1].upper()


def stage_source(root, destination, dirs=SOURCE_DIRS, files=SOURCE_FILES):
    """Use only tracked checkout paths or hash-verified paths from an extracted bundle."""
    root, destination = Path(root).resolve(), Path(destination)
    if destination.is_symlink() or (destination.exists() and _linked(destination)):
        raise ValueError('The source staging directory may not be a link.')
    destination = destination.resolve()
    if root == destination or root in destination.parents or destination in root.parents:
        raise ValueError('Source and staging directories must be separate.')
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError('Source staging directory must be empty.')
    missing_dirs = [name for name in dirs if not (root / name).is_dir()]
    if missing_dirs:
        raise FileNotFoundError('Missing build directories: ' + ', '.join(missing_dirs))
    seen, staged = set(), []
    for relative, digest in _controlled_names(root):
        name = relative.as_posix()
        key = name.casefold()
        if key in seen:
            raise ValueError(f'Duplicate source path: {name}')
        seen.add(key)
        if relative.parts[0] not in dirs and name not in files:
            continue
        if (SKIP_DIRS.intersection(relative.parts) or
                relative.suffix.lower() in SKIP_SUFFIXES | SOURCE_SKIP_SUFFIXES or
                relative.name in SOURCE_SKIP_NAMES or relative.name == '.env' or
                relative.name.startswith(('.env.', '~$', 'draft-')) or
                relative.name.lower().startswith('osisoft.') or
                name in SOURCE_SKIP_PATHS or any(fnmatchcase(name, pattern) for pattern in SOURCE_SKIP_PATTERNS)):
            continue
        path = root
        for part in relative.parts:
            path /= part
            if path.is_symlink() or (path.exists() and _linked(path)):
                raise ValueError(f'Linked source entry: {name}')
        if digest is None and not path.exists():
            continue  # A tracked working-tree deletion is not a build input.
        if not path.is_file():
            raise FileNotFoundError(f'Missing source input: {name}')
        data = path.read_bytes()
        if digest and hashlib.sha256(data).hexdigest().upper() != digest:
            raise ValueError(f'Source manifest digest mismatch: {name}')
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        staged.append(target)
    missing = [name for name in files if not (destination / name).is_file()]
    if missing:
        raise FileNotFoundError('Missing controlled build input: ' + ', '.join(missing))
    return staged


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)

    make = commands.add_parser('make', help='zip a directory tree')
    make.add_argument('source')
    make.add_argument('destination')
    make.add_argument('--root-name', help='top-level folder inside the archive')

    rehash = commands.add_parser('rehash', help='print a digest that survives rewriting')
    rehash.add_argument('path')
    rehash.add_argument('--settle', type=float, default=0)
    rehash.add_argument('--interval', type=float, default=15)
    rehash.add_argument('--attempts', type=int, default=3)

    inspect = commands.add_parser('inspect', help='report archive CRC and entry digest')
    inspect.add_argument('path')
    inspect.add_argument('--entry', help='entry whose SHA256 is printed')

    scan = commands.add_parser('scan', help='report DLP-encrypted files under a tree')
    scan.add_argument('path')

    manifest = commands.add_parser('manifest', help='write path and SHA256 for a tree')
    manifest.add_argument('path')
    manifest.add_argument('destination')

    stage = commands.add_parser('stage-source', help='stage corresponding sources')
    stage.add_argument('root')
    stage.add_argument('destination')
    stage.add_argument('--web-desktop', '--web-preview', dest='web_preview', action='store_true')

    args = parser.parse_args(argv)
    try:
        if args.command == 'make':
            count = zip_directory(args.source, args.destination, args.root_name)
            print(f'WROTE {args.destination} files={count}')
        elif args.command == 'rehash':
            print('SHA256=' + stable_sha256(args.path, args.settle, args.interval,
                                            args.attempts))
        elif args.command == 'inspect':
            with zipfile.ZipFile(args.path) as archive:
                entries = archive.namelist()
                print(f'ENTRIES={len(entries)}')
                print('CRC=' + (archive.testzip() or 'ok'))
            if args.entry:
                print('ENTRY-SHA256=' + archive_entry_sha256(args.path, args.entry))
        elif args.command == 'scan':
            hits = find_encrypted_containers(args.path)
            for path in hits:
                print(f'ENCRYPTED {path}')
            print(f'ENCRYPTED-FILES={len(hits)}')
            return 1 if hits else 0
        elif args.command == 'manifest':
            print(f'MANIFESTED={write_manifest(args.path, args.destination)}')
        else:
            staged = stage_source(args.root, args.destination)
            print(f'STAGED={len(staged)}')
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
