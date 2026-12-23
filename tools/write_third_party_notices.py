"""Copy installed runtime dependency license texts into a Windows package."""

from importlib import metadata
from pathlib import Path, PurePosixPath
import re
import shutil
import sys

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]
PROXY_TOOLS_LICENSE = 'proxy-tools-0.1.0-BSD.txt'
WEBVIEW2_SDK_VERSION = '1.0.3856.49'

ICON_LICENSES = (
    ('Carbon-Icons-Apache-2.0.txt', '@carbon/icons 11.91.0', 'Apache-2.0'),
    ('Tabler-Icons-MIT.txt', 'Tabler Icons', 'MIT'),
)
CARBON_ICON_FILES = (
    'chart--custom.svg', 'chart--histogram.svg', 'chart--cluster-bar.svg',
    'chart--treemap.svg', 'chart--candlestick.svg', 'chart--violin-plot.svg',
    'chart--bar.svg', 'chart--pie.svg', 'chart--line.svg', 'chart--line--data.svg',
    'chart--multi-line.svg', 'chart--scatter.svg', 'chart--area-smooth.svg',
    'chart--lollipop.svg', 'chart--3D.svg', 'chart--bubble.svg', 'chart--point.svg',
    'chart--error-bar.svg', 'chart--multitype.svg', 'chart--logistic-regression.svg',
)
TABLER_ICON_FILES = (
    'chart-area-line.svg', 'chart-arcs-3.svg', 'chart-dots-3.svg',
    'chart-scatter-3d.svg', 'grid-dots.svg',
)


def _license_files(distribution):
    files = []
    seen = set()
    installed = [PurePosixPath(str(item)) for item in distribution.files or ()]
    metadata_dirs = [item.parent for item in installed
                     if item.name in ('METADATA', 'PKG-INFO')]
    for declared in distribution.metadata.get_all('License-File', ()):
        relative = PurePosixPath(declared)
        candidates = [directory / prefix / relative
                      for directory in metadata_dirs for prefix in ('licenses', '')]
        for candidate in candidates:
            path = Path(distribution.locate_file(candidate))
            if path.is_file():
                if path.resolve() not in seen:
                    files.append((candidate, path))
                    seen.add(path.resolve())
                break
        else:
            raise FileNotFoundError(
                f"{distribution.metadata['Name']}: missing License-File {declared}")
    for item in distribution.files or ():
        relative = PurePosixPath(str(item))
        name = relative.name.lower()
        if name.startswith(('license', 'licence', 'copying', 'notice')):
            path = Path(distribution.locate_file(item))
            if path.is_file() and path.resolve() not in seen:
                files.append((relative, path))
                seen.add(path.resolve())
    if not files and (canonicalize_name(distribution.metadata['Name']), distribution.version) == ('proxy-tools', '0.1.0'):
        relative = PurePosixPath(PROXY_TOOLS_LICENSE)
        files.append((relative, ROOT / 'packaging' / 'windows' / 'licenses' / relative))
    if not files:
        raise FileNotFoundError(
            f"{distribution.metadata['Name']}: no upstream license file installed")
    return files


def _runtime_dependencies(plotly_pilot=False, web_preview=False):
    files = ['requirements.txt', 'requirements-web.txt'] if web_preview else ['requirements.txt']
    pending = [Requirement(line) for filename in files
               for line in (ROOT / filename).read_text(encoding='utf-8').splitlines()
               if line.strip() and not line.lstrip().startswith('#')]
    distributions = {}
    while pending:
        requirement = pending.pop()
        if requirement.marker and not requirement.marker.evaluate({'extra': ''}):
            continue
        name = canonicalize_name(requirement.name)
        if name in {'plotly', 'tkwry'} and not plotly_pilot:
            continue
        if name in distributions:
            continue
        distribution = metadata.distribution(name)
        distributions[name] = distribution
        pending.extend(Requirement(item) for item in distribution.requires or ())
    # Only the bootloader is distributed, not PyInstaller's build-time dependencies.
    distributions['pyinstaller'] = metadata.distribution('pyinstaller')
    return [distributions[name] for name in sorted(distributions)]


def _license_summary(distribution):
    metadata = distribution.metadata
    if (canonicalize_name(metadata['Name']), distribution.version) == ('proxy-tools', '0.1.0'):
        return 'BSD notice from upstream source; PyPI metadata declares MIT'
    expression = metadata.get('License-Expression')
    if expression:
        return expression
    classifiers = [item.split(' :: ')[-1] for item in metadata.get_all('Classifier', ())
                   if item.startswith('License ::')]
    if classifiers:
        return '; '.join(classifiers)
    license_text = (metadata.get('License') or '').strip()
    if license_text and len(license_text) < 100 and '\n' not in license_text:
        return license_text
    return 'See the included upstream license text.'


def generate(destination, public=False, plotly_pilot=False, web_preview=False):
    destination = Path(destination)
    license_dir = destination / 'THIRD-PARTY-LICENSES'
    license_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    distributions = (_runtime_dependencies(plotly_pilot, web_preview=True) if web_preview
                     else _runtime_dependencies(plotly_pilot))
    for distribution in distributions:
        package = distribution.metadata['Name']
        version = distribution.version
        copied = []
        for relative, source in _license_files(distribution):
            safe_name = re.sub(r'[^A-Za-z0-9._-]+', '_', package)
            license_name = re.sub(r'[^A-Za-z0-9._-]+', '_', str(relative))
            target = license_dir / f'{safe_name}-{version}-{license_name}'
            shutil.copyfile(source, target)
            copied.append(target.name)
        files = ', '.join(copied)
        rows.append(f'- {package} {version} — {_license_summary(distribution)}; {files}')

    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if python_license.is_file():
        shutil.copyfile(python_license, license_dir / 'Python-LICENSE.txt')
        rows.append(f'- Python {sys.version.split()[0]} — Python Software Foundation License; Python-LICENSE.txt')
    tk_license = Path(sys.base_prefix) / 'tcl' / 'tk8.6' / 'license.terms'
    if not web_preview and tk_license.is_file():
        shutil.copyfile(tk_license, license_dir / 'Tcl-Tk-license.terms')
        rows.append('- Tcl/Tk 8.6 — license terms shipped with the Python runtime; Tcl-Tk-license.terms')

    for filename, package, license_name in (() if web_preview else ICON_LICENSES):
        source = ROOT / 'packaging' / 'windows' / 'licenses' / filename
        shutil.copyfile(source, license_dir / filename)
        rows.append(f'- {package} — {license_name}; {filename}')
    if web_preview:
        for kind in ('LICENSE', 'NOTICE'):
            filename = f'WebView2-{WEBVIEW2_SDK_VERSION}-{kind}.txt'
            shutil.copyfile(ROOT / 'packaging' / 'windows' / 'licenses' / filename, license_dir / filename)
        rows.append(f'- Microsoft WebView2 SDK {WEBVIEW2_SDK_VERSION} — BSD-3-Clause; see bundled LICENSE and NOTICE')

    if public:
        pi_bundle = ('本公开候选包不包含 OSIsoft/AVEVA SDK 组件；'
                     '包含自研 PIReader.exe。PIReader 默认优先使用 PI AF SDK，失败自动回退 PI SDK；config.txt 设置 Sdk=PI 可强制 PI SDK；'
                     'PI 功能需要目标电脑合法安装兼容的 PI AF Client（AF SDK）或 PI SDK/PIPC，默认配置为 PIReader/config.txt。未实测企业 PI 连接。\n\n')
        pireader_line = ('PIReader C# source and binary: copyright MiniJMP project maintainers; in-house, GPL-3.0-only; see LICENSE. '
                         'The public runtime reuses PIReader/PIReader.exe; see BUILD-INFO.txt for its version, digest and any recorded provenance.\n')
        sdk_line = ('OSIsoft/AVEVA PI SDK DLLs remain proprietary third-party components and are not distributed '
                    'in this public candidate. OSIsoft.AFSDK.dll is also not distributed. '
                    'Excluding DLLs does not establish compliance with all license requirements.\n\n')
    else:
        pi_bundle = ('MiniJMP 内部 Windows 包随附三个 PI SDK 相关组件（OSIsoft.PISDK.dll、OSIsoft.PISDKCommon.dll、OSIsoft.PITimeServer.dll），用于支持 AF SDK 失败回退和强制 PI SDK 数据访问。'
                     'PIReader 默认优先使用 PI AF SDK，失败自动回退 PI SDK；config.txt 设置 Sdk=PI 可强制 PI SDK。AF SDK 由目标机安装的 PI AF Client 提供，不随包分发。'
                     'PI 数据导入功能须在已取得相应授权、安装并正确配置 PI AF Client（AF SDK）或 PI SDK/PIPC 运行环境，且具有 PI Server 访问权限的企业办公终端上使用。随包组件不构成完整的 PI System 运行环境，也不代表授予额外的软件使用或再分发许可。\n\n')
        pireader_line = ('PIReader C# source and binary: copyright MiniJMP project maintainers; in-house, GPL-3.0-only; see LICENSE. '
                         'The source-built runtime executable is PIReader/PIReader.exe.\n')
        sdk_line = ('OSIsoft/AVEVA PI SDK DLLs remain proprietary third-party components. Packaging does not verify '
                    'or grant redistribution permission; see PI-SDK-NOTICE.txt.\n\n')
    notice = (
        'THIRD-PARTY NOTICES\n\n' + pi_bundle
        + 'MiniJMP upstream: G.Du, Copyright (C) G.Du 2024-, https://github.com/garrydu/Minijmp .\n'
        + ('PandasTable-derived worksheet routines (code/worksheet_core/): ' if web_preview else 'Embedded PandasTable/DataExplore: ')
        + 'Copyright (C) Damien Farrell 2014-, GPL-3.0-or-later; https://github.com/dmnfarrell/pandastable .\n'
        + 'BlakerCI 1.0-6 translated code: Jan Klaschka, GPL-3.0-only; code/blakerCI.py.\n'
        + 'Hmisc hoeffd.s translation: Frank E Harrell Jr and contributors, GPL-2.0-or-later; matches Hmisc 5.1-3 (CRAN mirror 1dd1751850d080156ac8152ec6de54f049dff659); original revision unknown; code/nonpara_cor.py.\n'
        + pireader_line
        + 'PI adapter (code/pi_reader.py): copyright project maintainers; in-house code reused from PI-Data-Viewer/backend/pi_reader.py and included under MiniJMP GPL v3.\n'
        + sdk_line
        + 'MiniJMP is licensed under GNU GPL version 3 or later; see the adjacent LICENSE file.\n'
        'The following runtime dependencies and PyInstaller bootloader were used for this build.\n'
        'License metadata and upstream license files are copied from the locked build environment.\n\n'
        + '\n'.join(rows)
        + '\n\nGRAPH MENU ICON ATTRIBUTION\n'
        + 'Menu PNGs are 16x16 conversions of official upstream SVG assets embedded in code/icon_resource.py.\n'
        + 'Carbon: IBM Carbon Design System, @carbon/icons 11.91.0, Apache-2.0; source commit '
        + '45b0fc1b328ffdc4a784560f7983210b2e20596e; '
        + 'https://github.com/carbon-design-system/carbon/tree/45b0fc1b328ffdc4a784560f7983210b2e20596e/packages/icons/src/svg/32\n'
        + '  SVG files: ' + ', '.join(CARBON_ICON_FILES) + '\n'
        + 'Tabler: Tabler Icons, Copyright (c) 2020-2026 Paweł Kuna, MIT; source commit '
        + 'a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d; '
        + 'https://github.com/tabler/tabler-icons/tree/a4ce1404bc6d24d3c365afe7b258d6bf6f48d62d/icons/outline\n'
        + '  SVG files: ' + ', '.join(TABLER_ICON_FILES) + '\n'
        + 'Neither pinned revision has a repository-root NOTICE file; both complete license texts are included.\n'
    )
    if web_preview:
        notice = notice.split('\n\nGRAPH MENU ICON ATTRIBUTION\n', 1)[0] + '\n'
    (destination / 'THIRD-PARTY-NOTICES.txt').write_text(notice, encoding='utf-8')
    return notice


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('destination')
    parser.add_argument('--public', action='store_true')
    parser.add_argument('--plotly-pilot', action='store_true')
    parser.add_argument('--web-desktop', '--web-preview', dest='web_preview', action='store_true')
    generate(**vars(parser.parse_args()))
