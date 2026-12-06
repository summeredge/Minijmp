from pathlib import Path


def test_development_changelog_starts_with_one_unreleased_section():
    changelog = Path(__file__).resolve().parents[1] / 'docs' / 'CHANGELOG_DEV.md'
    sections = [line for line in changelog.read_text(encoding='utf-8-sig').splitlines()
                if line.startswith('## ')]
    assert sections[:1] == ['## 未发布']
    assert sections.count('## 未发布') == 1
