"""Keep a dialog's data and output attached to its source worksheet."""

def export_source_labels(frame):
    """来源索引是标识，不按 Excel 数值写入而丢失长整数或前导零。"""
    result = frame.copy()
    if 'source_index' in result:
        labels = result['source_index']
        result['source_index'] = labels.astype(str).where(labels.notna(), None)
    return result


class SheetApp:
    def __init__(self, app, table):
        self._app = app
        self.table = table

    def getCurrentTable(self):
        self._check_table()
        return self.table

    def _check_table(self):
        exists = getattr(self.table, 'winfo_exists', None)
        if exists is None:
            return
        from tkinter import TclError

        try:
            if exists():
                return
        except TclError:
            pass
        raise RuntimeError('来源工作表已关闭，无法继续分析或输出。')

    def print(self, txt, end="\n"):
        self._check_table()
        return self._app.print(txt, end=end, table=self.table)

    def require_current_data(self, snapshot):
        table = self.getCurrentTable()
        if not table.model.df.equals(snapshot):
            raise RuntimeError('来源工作表的数据或筛选视图已变化，请重新打开分析窗口。')

    def run_analysis(self, title, columns, parameters, action):
        self._check_table()
        return self._app.run_sheet_analysis(self.table, title, columns, parameters, action)

    def print_error(self, txt):
        self._check_table()
        return self._app.print(txt, table=self.table, record_result=False)

    def showPlotViewer(self, parent=None, figsize=(10, 7), save_last=True, deferred=False):
        self._check_table()
        return self._app.showPlotViewer(
            parent=parent, figsize=figsize, save_last=save_last,
            table=self.table, deferred=deferred)

    def __getattr__(self, name):
        return getattr(self._app, name)
