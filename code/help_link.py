import json
from pathlib import Path
import sys
import webbrowser

HELP_DIR = (Path(sys._MEIPASS) / 'help' if getattr(sys, 'frozen', False)
            else Path(__file__).resolve().parent.parent / 'help')


def launch_help(topic_id=None):
    """Open bundled documentation without importing a GUI toolkit."""
    index_path = HELP_DIR / 'index.html'
    target_id = None
    if topic_id is not None:
        topics = json.loads((HELP_DIR / 'help-map.json').read_text(encoding='utf-8'))['topics']
        topic = next((item for item in topics if item['id'] == topic_id), None)
        if topic is None:
            raise KeyError(topic_id)
        target_id = topic['id']
        page = (HELP_DIR / topic['page'].split('#', 1)[0]).resolve()
        try:
            page.relative_to(HELP_DIR.resolve())
        except ValueError as error:
            raise ValueError('帮助目标路径无效。') from error
        if not page.is_file():
            raise FileNotFoundError(page)
    if not index_path.is_file():
        raise FileNotFoundError(index_path)
    url = index_path.resolve().as_uri()
    if target_id:
        url += '#' + target_id
    if not webbrowser.open(url, new=2, autoraise=True):
        raise OSError('默认浏览器未能打开帮助页面。')
