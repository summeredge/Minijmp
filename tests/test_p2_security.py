from pathlib import Path


def test_web_entry_has_no_legacy_plugin_menu():
    root = Path(__file__).resolve().parents[1]
    menu = (root / 'web-ui/src/App.vue').read_text(encoding='utf-8')
    assert "label: 'Plugins'" not in menu
    assert "label: '插件'" not in menu
