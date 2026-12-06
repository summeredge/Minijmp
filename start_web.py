"""MiniJMP 离线 WebView2 桌面入口。"""
import ctypes
import sys
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'code'))


class Desktop:
    def __init__(self, webview):
        from workspace_api import Workspace

        self._workspace = Workspace()
        self._webview = webview
        self._window = None
        self._pending_import = None
        self._lock = Lock()
        self._dirty = False

    def _file(self, filters, *, save_as=None):
        kind = self._webview.FileDialog.SAVE if save_as else self._webview.FileDialog.OPEN
        result = self._window.create_file_dialog(kind, save_filename=save_as or '', file_types=(filters,))
        if isinstance(result, str):
            return result
        return result[0] if result else None

    def _can_discard(self):
        return not self._dirty or self._window.create_confirmation_dialog(
            'MiniJMP', '工作区有未保存的修改。放弃修改？')

    def datasets(self):
        with self._lock:
            return self._workspace.list_datasets()

    def open_project(self):
        with self._lock:
            path = self._file('MiniJMP 工程 (*.dexpl)')
            if path and self._can_discard():
                datasets = self._workspace.open_project(path)
                self._dirty = False
                return datasets

    def save_project(self):
        with self._lock:
            path = self._file('MiniJMP 工程 (*.dexpl)', save_as='MiniJMP.dexpl')
            if not path:
                return False
            self._workspace.save_project(path)
            self._dirty = False
            return True

    def choose_import(self):
        with self._lock:
            self._pending_import = self._file('数据文件 (*.csv;*.tsv;*.txt;*.xlsx;*.xls)')
            if self._pending_import:
                csv = Path(self._pending_import).suffix.lower() in {'.csv', '.tsv', '.txt'}
                options = self._workspace.csv_options(self._pending_import) if csv else None
                return {'csv': options if options and options.pop('confirm') else None}

    def import_file(self, options):
        with self._lock:
            if self._pending_import is None:
                raise ValueError('请先选择数据文件')
            self._workspace.import_file(self._pending_import, csv_options=options)
            self._pending_import = None
            self._dirty = True
            return self._workspace.list_datasets()

    def export_dataset(self, name, format):
        if format not in {'csv', 'xlsx'}:
            raise ValueError('无效的导出格式')
        with self._lock:
            path = self._file(f'{format.upper()} (*.{format})', save_as=f'工作表.{format}')
            if path:
                self._workspace.export_dataset(name, path)
            return bool(path)

    def schema(self, name):
        with self._lock:
            return self._workspace.schema(name)

    def page(self, name, row, rows, col, cols):
        with self._lock:
            return self._workspace.page(name, row, rows, col, cols)

    def analyze(self, name, method, columns, target, alpha):
        with self._lock:
            return self._workspace.analyze(name, method, columns, target=target, alpha=alpha)

    def scatter(self, name, x, y):
        with self._lock:
            return self._workspace.scatter_data(name, x, y)

    def export_report(self, name, method, columns, target, alpha):
        with self._lock:
            path = self._file('文本报告 (*.txt)', save_as='统计报告.txt')
            if path:
                self._workspace.export_report(name, method, columns, path, target=target, alpha=alpha)
            return bool(path)

    def pi_config(self):
        from pi_settings import load_pi_paths

        return load_pi_paths().get('config_path', '')

    def choose_pi_config(self):
        from pi_settings import save_pi_paths

        with self._lock:
            path = self._file('PIReader 配置 (*.txt)')
            if path:
                save_pi_paths({'config_path': path})
            return path

    def import_pi(self, tags, start, end, interval):
        with self._lock:
            self._workspace.import_pi(tags, start, end, interval)
            self._dirty = True
            return self._workspace.list_datasets()


def main():
    import webview
    from webview.platforms import winforms

    if winforms.renderer != 'edgechromium':
        raise RuntimeError('需要 Microsoft Edge WebView2 Runtime。')
    html = (ROOT / 'web-ui' / 'dist' / 'index.html').read_text(encoding='utf-8')
    api = Desktop(webview)
    api._window = webview.create_window('MiniJMP', html=html, js_api=api,
                                        width=1260, height=800, min_size=(760, 480), text_select=True)
    api._window.events.closing += api._can_discard
    webview.start(gui='edgechromium', http_server=False)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        if sys.platform == 'win32':
            ctypes.windll.user32.MessageBoxW(None, str(error), 'MiniJMP', 0x10)
        raise
