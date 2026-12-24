"""The editable tree, build inputs and shipped workbench must stay independent of Tk."""
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {"tkinter", "_tkinter", "tkwry", "pandastable", "pandastable_local"}


def test_production_sources_do_not_import_a_retired_toolkit():
    sources = list((ROOT / 'code').rglob('*.py')) + [
        ROOT / name for name in ('start.py', 'start_web.py', 'start_mcp.py', 'packaging/windows_web_entrypoint.py')]
    assert all(source.is_file() for source in sources)
    for source in sources:
        for node in ast.walk(ast.parse(source.read_bytes(), filename=str(source))):
            if isinstance(node, ast.ImportFrom):
                names = (node.module or '',)
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            assert not any(name.split('.')[0] in FORBIDDEN or name in (
                'matplotlib.backends.backend_tkagg', 'matplotlib.backends._backend_tk') for name in names), (source, node.lineno)


def test_no_declared_toolkit_or_gui_entrypoint_returns():
    for source in [*ROOT.glob('requirements*.txt'), *(ROOT / 'packaging/windows').glob('requirements*.lock')]:
        for line in source.read_text(encoding='utf-8-sig').splitlines():
            project = re.match(r'\s*([\w._-]+)', line)
            assert not project or project[1].lower() not in FORBIDDEN, source
    for relative in ('code/MiniJMP.py', 'code/modified_app.py', 'code/modified_table.py',
                     'code/pi_import.py', 'packaging/windows_entrypoint.py'):
        assert not (ROOT / relative).exists(), relative
    assert not list((ROOT / 'code/pandastable_local').glob('*.py'))
    assert not list((ROOT / 'code').glob('*_dialog.py'))


def test_web_menu_routes_to_local_help_and_accessible_labels():
    app = (ROOT / 'web-ui/src/App.vue').read_text(encoding='utf-8')
    for label in ('文件', '工作表', '图形', '统计', '帮助'):
        assert f"label: '{label}'" in app
    assert (ROOT / 'help/index.html').is_file()
    assert (ROOT / 'help/help-map.json').is_file()
    assert 'open_help' in app or 'openHelp' in app


def test_retained_validation_tools_start_without_the_retired_desktop(monkeypatch):
    import os
    import subprocess
    import sys

    for script in ('smoke_web_ui.py', 'verify_ux_behavior.py'):
        for codec in ('cp1252', 'utf-8'):
            result = subprocess.run([sys.executable, str(ROOT / 'tools' / script), '--help'],
                                    env={**os.environ, 'PYTHONIOENCODING': codec}, capture_output=True)
            assert result.returncode == 0, result.stderr.decode('utf-8', errors='replace')
            assert '工作区' in result.stdout.decode('utf-8') and b'--large-trend' in result.stdout
    monkeypatch.syspath_prepend(str(ROOT / 'tools'))
    from benchmark_statistics import make_case
    # Exercise the benchmark branch that formerly depended on a UI-only module.
    make_case('matrix_hoeffding', 10, 2)()
