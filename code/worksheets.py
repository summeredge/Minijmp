"""MTable worksheets and transactional Minijmp project files."""
import os
import pickle
from copy import deepcopy
from pathlib import Path
from tkinter import Menu, TclError, ttk, filedialog, messagebox, simpledialog

import pandas as pd

from modified_table import MTable
from pandastable_local import config
from pandastable_local.dialogs import SplitWorksheetDialog, SubsetWorksheetDialog, run_import_task
from pandastable_local import import_limits
from doe_core import validate_worksheet_metadata
from worksheet_io import (
    _LEGACY_TABLE, _decode_json, _encode_json, _read_excel, _read_frame, _write_frame,
    read_project_file, unique_sheet_name, valid_sheet_name, write_project_file,
)


class Worksheets:
    @property
    def table(self):
        return self.getCurrentTable() if getattr(self, 'sheets', None) else self._table

    @table.setter
    def table(self, table):
        self._table = table

    def sheet_app(self, table):
        from sheet_context import SheetApp
        return SheetApp(self, table)

    def init_worksheets(self):
        self.nb = ttk.Notebook(self.main)
        self.nb.pack(fill='both', expand=True)
        self.nb.enable_traversal()
        self.sheets = {}
        self.sheetframes = {}
        self.project_results = []
        self.project_pca_model = None
        self.graph_layouts = []
        self._plot_records = {}
        self._result_scope = None
        self.filename = None
        self.addSheet('工作表1')
        self.nb.bind('<<NotebookTabChanged>>', self._sheet_changed)
        self._sheet_context_menu = Menu(self.nb, tearoff=0)
        self.nb.bind('<Button-3>', self._show_sheet_context_menu)
        self._saved_state = self._state()

    _valid_name = staticmethod(valid_sheet_name)

    def _unique_name(self, name, names=None):
        return unique_sheet_name(name, self.sheets if names is None else names)

    def _make_sheet(self, df=None, meta=None):
        frame = ttk.Frame(self.nb)
        try:
            table = MTable(frame, dataframe=df, showtoolbar=False,
                           showstatusbar=True, enable_menus=True)
            config.apply_options({'colheadercolor': 'green', 'floatprecision': 3,
                                  'rowheaderfgcolor': 'black', 'rowheaderbgcolor': 'gray'}, table)
            table.tOut = None
            table.show()
            table.load = self.load_file
            table.save = self.save_file
            table.importCSV = lambda filename=None, dialog=False, **kw: self.import_csv(
                advanced=dialog, filename=filename, **kw)
            table.loadExcel = self.load_excel
            self.loadMeta(table, meta)
        except Exception:
            frame.destroy()
            raise
        return frame, table

    def _sheet_changed(self, event=None):
        if self.sheets:
            previous = getattr(self, '_table', None)
            if previous is not None and previous.winfo_exists():
                self._finish_edit(previous)
            self.table = self.getCurrentTable()
            self.table.focus_set()
            self.update_title()
            self.refresh_result_navigation(focus_sheet=previous is not self.table)

    def _show_sheet_context_menu(self, event):
        try:
            index = self.nb.index(f'@{event.x},{event.y}')
        except TclError:
            return
        tabs = self.nb.tabs()
        if not 0 <= index < len(tabs):
            return
        frame = next((f for f in self.sheetframes.values() if str(f) == tabs[index]), None)
        if frame is None:
            return
        menu = self._sheet_context_menu
        menu.delete(0, 'end')
        for label, action in (('新增工作表', self.addSheet), ('复制工作表', self.copySheet),
                              ('重命名工作表', self.renameSheet), ('删除工作表', self.deleteSheet),
                              ('导出当前工作表', self.export_sheet)):
            menu.add_command(label=label, command=lambda action=action:
                             self._run_sheet_context_action(frame, action))
        menu.tk_popup(event.x_root, event.y_root)
        return 'break'

    def _run_sheet_context_action(self, frame, action):
        if frame not in self.sheetframes.values():
            return
        if self.nb.select() != str(frame):
            self.nb.select(frame)
            self._sheet_changed()
        action()

    def getCurrentSheet(self):
        selected = self.nb.select()
        return next((n for n, f in self.sheetframes.items() if str(f) == selected),
                    next(iter(self.sheets), None))

    def getCurrentTable(self):
        return self.sheets[self.getCurrentSheet()]

    def addSheet(self, name=None, dataframe=None, meta=None, *, finish_edits=True):
        if self.sheets and finish_edits:
            self._finish_edit()
        name = self._unique_name(name or '工作表')
        frame, table = self._make_sheet(dataframe, meta)
        self.sheets[name], self.sheetframes[name] = table, frame
        self.nb.add(frame, text=name)
        self.nb.select(frame)
        self.table = table
        self.refresh_result_navigation(focus_sheet=True)
        return table

    def merge_project_worksheets(self):
        from worksheet_merge_dialog import WorksheetMergeDialog

        if len(self.sheets) < 2:
            messagebox.showinfo('合并项目工作表', '项目中至少需要两张工作表。', parent=self.main)
            return
        return WorksheetMergeDialog(self)

    def worksheet_calculation(self, mode):
        from worksheet_calculations import WorksheetCalculationDialog
        WorksheetCalculationDialog(self, mode)

    def industrial_time(self, mode):
        from industrial_time_dialog import IndustrialTimeDialog

        table = self.getCurrentTable()
        if not table.model.df.columns.is_unique:
            messagebox.showerror(mode, '请先为重复列名重命名', parent=self.main)
            return
        return IndustrialTimeDialog(self, mode)

    def subset_sheet(self):
        dialog = SubsetWorksheetDialog(self.main, self.getCurrentTable().model.df,
                                       self.getCurrentSheet()[:67] + ' 子集', self._valid_name)
        if dialog.result is None:
            return
        name, frame = dialog.result
        # Creating a subset must not commit pending edits in any source sheet.
        self.addSheet(name, frame, finish_edits=False)
        if len(frame) == 0:
            messagebox.showinfo('子集化工作表', '已创建 0 行工作表，保留原有列结构。', parent=self.main)

    def split_worksheet(self):
        source = self.getCurrentSheet()
        frame = self.getCurrentTable().model.df
        dialog = SplitWorksheetDialog(self.main, frame, self.sheets, self._unique_name)
        if dialog.result is None:
            return

        created = []
        try:
            for raw_name, _, positions in dialog.result:
                self.addSheet(raw_name, frame.iloc[positions].copy(deep=True), finish_edits=False)
                created.append(self.getCurrentSheet())
        except Exception as error:
            for name in reversed(created):
                self._dispose_sheet(self.sheets.pop(name), self.sheetframes.pop(name))
            self.nb.select(self.sheetframes[source])
            self.table = self.sheets[source]
            messagebox.showerror('拆分工作表失败', f'无法创建拆分结果：{error}', parent=self.main)
            return

        self.nb.select(self.sheetframes[created[0]])
        self.table = self.sheets[created[0]]

    def copySheet(self):
        self._finish_edit()
        table = self.getCurrentTable()
        return self.addSheet(self.getCurrentSheet() + ' 副本',
                             self._full_frame(table).copy(deep=True), self.saveMeta(table))

    def renameSheet(self, name=None):
        old = self.getCurrentSheet()
        if name is None:
            name = simpledialog.askstring('重命名工作表', '工作表名称：',
                                          initialvalue=old, parent=self.main)
        if name is None or name == old:
            return False
        if not self._valid_name(name) or name in self.sheets:
            messagebox.showerror('名称无效', '名称须唯一，长度为 1–80，不能包含 []:*?/\\ 或首尾空格。', parent=self.main)
            return False
        self.sheets = {name if n == old else n: t for n, t in self.sheets.items()}
        for record in self.project_results:
            if record['source'] == old:
                record['source'] = record['source_label'] = name
        self.sheetframes = {name if n == old else n: f for n, f in self.sheetframes.items()}
        self.nb.tab(self.sheetframes[name], text=name)
        self.update_title()
        self.refresh_result_navigation()
        return True

    def deleteSheet(self):
        name = self.getCurrentSheet()
        if not messagebox.askyesno('删除工作表', f'删除“{name}”？此操作无法撤销。', parent=self.main):
            return False
        # Create the replacement before discarding the last sheet.
        if len(self.sheets) == 1:
            self.addSheet('工作表')
        table, frame = self.sheets.pop(name), self.sheetframes.pop(name)
        for record in self.project_results:
            if record['source'] == name:
                record['source'] = None
        self._dispose_sheet(table, frame)
        self._sheet_changed()
        return True

    def _dispose_sheet(self, table, frame):
        child_viewer = getattr(getattr(table, 'child', None), 'pf', None)
        if child_viewer is not None and child_viewer is not getattr(table, 'pf', None):
            child_viewer.close()
        for attr in ('tOut', '_plot_preview', 'pf'):
            viewer = getattr(table, attr, None)
            if viewer is not None:
                viewer.close()
        self.nb.forget(frame)
        frame.destroy()

    @staticmethod
    def _full_frame(table):
        return table.dataframe if table.filtered else table.model.df

    def saveMeta(self, table, *, validate_doe=True):
        meta = {'minijmp': 1, 'columnwidths': dict(table.columnwidths),
                'formulas': table.export_formulas(), 'formula_auto': table.formulas_auto,
                'options': {k: getattr(table, k) for k in
                            ('floatprecision', 'cellwidth', 'rowheight', 'showindex',
                             'cellbackgr', 'textcolor', 'grid_color', 'thefont')}}
        doe = getattr(table, 'doe_metadata', None)
        if doe is not None:
            # Dirty-state snapshots remain usable after DOE inputs change; saves still validate.
            meta['doe'] = (validate_worksheet_metadata(self._full_frame(table), doe)
                           if validate_doe else doe)
        mixture = getattr(table, 'mixture_metadata', None)
        if mixture is not None:
            model = getattr(table, 'mixture_model', None)
            if validate_doe and model is not None:
                from doe_mixture import restore_mixture_model
                restore_mixture_model(self._full_frame(table), mixture, model, doe)
                meta['mixture'] = deepcopy(mixture)
                meta['mixture_model'] = dict(model)
            elif validate_doe:
                from doe_mixture import validate_mixture_metadata
                meta['mixture'] = validate_mixture_metadata(
                    self._full_frame(table), mixture, doe)
            else:
                meta['mixture'] = mixture
                if model is not None:
                    meta['mixture_model'] = model
        return meta

    def loadMeta(self, table, meta):
        if not isinstance(meta, dict):
            return
        raw_doe = meta.get('doe')
        doe = (validate_worksheet_metadata(self._full_frame(table), raw_doe)
               if 'doe' in meta else None)
        mixture = None
        mixture_model = None
        if 'mixture' in meta:
            from doe_mixture import restore_mixture_model, validate_mixture_metadata
            if 'mixture_model' in meta:
                restore_mixture_model(self._full_frame(table), meta['mixture'],
                                      meta['mixture_model'], raw_doe)
                mixture = deepcopy(meta['mixture'])
                mixture_model = dict(meta['mixture_model'])
            else:
                mixture = validate_mixture_metadata(
                    self._full_frame(table), meta['mixture'], raw_doe)
        table.doe_metadata = doe
        table.mixture_metadata = mixture
        table.mixture_model = mixture_model
        if 'formulas' in meta and not isinstance(meta['formulas'], dict):
            raise ValueError('无效的列公式定义')
        if 'formula_auto' in meta and meta['formula_auto'] not in (True, False):
            raise ValueError('无效的列公式计算设置')
        if 'formulas' in meta or 'formula_auto' in meta:
            table.load_formulas(meta.get('formulas', {}), meta.get('formula_auto', True))
        if meta.get('minijmp') != 1:
            return
        widths = meta.get('columnwidths', {})
        if not isinstance(widths, dict) or not all(isinstance(v, (int, float)) and 1 <= v <= 10000 for v in widths.values()):
            raise ValueError('无效的列宽设置')
        options = meta.get('options', {})
        allowed = self.saveMeta(table, validate_doe=False)['options']
        if not isinstance(options, dict) or any(k not in allowed for k in options):
            raise ValueError('无效的显示设置')
        for key in ('floatprecision', 'cellwidth', 'rowheight'):
            if key in options and (not isinstance(options[key], int)
                                   or options[key] < (0 if key == 'floatprecision' else 1)):
                raise ValueError('无效的显示尺寸或精度')
        if 'showindex' in options and options['showindex'] not in (True, False):
            raise ValueError('无效的索引显示设置')
        for key in ('cellbackgr', 'textcolor', 'grid_color'):
            if key in options:
                self.main.winfo_rgb(options[key])
        config.apply_options(options, table)
        table.columnwidths = dict(widths)
        table.redraw()

    def _payload(self, *, validate_doe=True):
        data = {n: {'table': self._full_frame(t),
                    'meta': self.saveMeta(t, validate_doe=validate_doe)}
                for n, t in self.sheets.items()}
        data['meta'] = {'active': self.getCurrentSheet(), 'minijmp': 1,
                        'results': self.project_results,
                        'layouts': self.graph_layouts,
                        'navigation': self.result_navigation_state()}
        if self.project_pca_model is not None:
            data['meta']['pca_model'] = self.project_pca_model
        return data

    def _state(self):
        data = self._payload(validate_doe=False)
        # Selecting a tab alone is not a data change.
        meta = data.pop('meta')
        return pickle.dumps((data, meta['results'], meta['layouts']), protocol=pickle.HIGHEST_PROTOCOL)

    def _confirm_discard(self):
        editor = getattr(self, 'graph_layout_editor', None)
        if editor is not None and editor.winfo_exists() and not editor.close():
            return False
        self._finish_edit()
        if self._state() == self._saved_state:
            return True
        answer = messagebox.askyesnocancel('未保存的项目', '保存当前项目的更改？', parent=self.main)
        return self.save_file() if answer is True else answer is False

    def _finish_edit(self, table=None):
        if table is None:
            for item in self.sheets.values():
                self._finish_edit(item)
            return
        entry = getattr(table, 'cellentry', None)
        if entry is not None and entry.winfo_exists():
            table.handleCellEntry(table.currentrow, table.currentcol)
            entry = getattr(table, 'cellentry', None)
            if entry is not None and entry.winfo_exists():
                entry.destroy()

    def update_title(self):
        self.pickle_fname = None
        title = os.path.basename(self.filename) if self.filename else '未命名项目'
        self.main.title(f'{title} — {self.getCurrentSheet()} - Minijmp')

    def new_file(self):
        if self._confirm_discard():
            self._replace({'工作表1': {'table': None}}, None)
            return True
        return False

    def _replace(self, data, filename):
        active = data.get('meta', {}).get('active')
        if active is not None and (not isinstance(active, str) or active not in data or active == 'meta'):
            raise ValueError('无效的活动工作表')
        staged = {}
        try:
            for name, record in data.items():
                if name != 'meta':
                    staged[name] = self._make_sheet(record['table'], record.get('meta'))
            for name, (frame, _) in staged.items():
                self.nb.add(frame, text=name)
            selected = active if active is not None else next(iter(staged))
            self.nb.select(staged[selected][0])
        except Exception:
            for frame, table in staged.values():
                frame.destroy()
            raise
        old = [(self.sheets[n], self.sheetframes[n]) for n in self.sheets]
        self.sheets = {name: table for name, (_, table) in staged.items()}
        self.sheetframes = {name: frame for name, (frame, _) in staged.items()}
        # From this point onward Save must belong to the newly installed sheets.
        self.filename = filename
        self.table = self.sheets[selected]
        if filename:
            self.defaultsavedir = os.path.dirname(os.path.abspath(filename))
        for table, frame in old:
            self._dispose_sheet(table, frame)
        self.project_results = []
        self.graph_layouts = data.get('meta', {}).get('layouts', [])
        self.project_pca_model = data.get('meta', {}).get('pca_model')
        try:
            try:
                self.updatePlotsMenu()
            finally:
                self.project_results = data.get('meta', {}).get('results', [])
            self.restore_result_plots()
            self.restore_result_navigation(data.get('meta', {}).get('navigation', {}))
        except Exception as error:
            messagebox.showwarning('项目已打开', f'恢复图形菜单或分析导航时出错：{error}', parent=self.main)
        self._saved_state = self._state()
        self.update_title()

    def load_file(self, filename=None):
        filename = filename or filedialog.askopenfilename(parent=self.main,
                    initialdir=self.defaultsavedir,
                    filetypes=[('项目 / 单表', '*.dexpl *.pickle')])
        if not filename:
            return False
        try:
            suffix = Path(filename).suffix.lower()
            if suffix == '.dexpl':
                data = read_project_file(filename)
                if any('figures' in record for record in data.get('meta', {}).get('results', ())):
                    raise ValueError('此工程包含多图结果，请在 MiniJMP Web 工作区打开。')
                if any('result_id' in graph for layout in data.get('meta', {}).get('layouts', ())
                       for graph in layout['cells'].values()):
                    raise ValueError('此工程包含关联的布局图形，请在 MiniJMP Web 工作区打开。')
            elif suffix in ('.pickle', '.pkl'):
                raise ValueError(_LEGACY_TABLE)
            else:
                raise ValueError('请选择 .dexpl 工程文件')
            if not self._confirm_discard():
                return False
            self._replace(data, os.fspath(filename))
            return True
        except Exception as error:
            messagebox.showerror('打开失败', str(error), parent=self.main)
            return False

    def save_file(self):
        return self._save_project(self.filename) if self.filename else self.save_as_file()

    def save_as_file(self):
        filename = filedialog.asksaveasfilename(parent=self.main, defaultextension='.dexpl',
                                               initialdir=self.defaultsavedir,
                                               filetypes=[('Minijmp 项目', '*.dexpl')])
        return self._save_project(filename) if filename else False

    def _save_project(self, filename):
        try:
            if Path(filename).suffix.lower() != '.dexpl':
                raise ValueError('项目请保存为 .dexpl；单表请使用“导出当前表”。')
            self._finish_edit()
            self.capture_live_result_plots()
            data = self._payload(validate_doe=False)
            downgraded = {}
            for name, table in self.sheets.items():
                doe = getattr(table, 'doe_metadata', None)
                if doe is not None:
                    try:
                        validate_worksheet_metadata(self._full_frame(table), doe)
                    except ValueError as error:
                        downgraded[name] = str(error)
                        for key in ('doe', 'mixture', 'mixture_model'):
                            data[name]['meta'].pop(key, None)
                        continue
                data[name]['meta'] = self.saveMeta(table)
            write_project_file(filename, data)
            for name in downgraded:
                table = self.sheets[name]
                table.doe_metadata = None
                table.mixture_metadata = None
                table.mixture_model = None
            self.filename = os.fspath(filename)
            self.defaultsavedir = os.path.dirname(os.path.abspath(filename))
            self._saved_state = self._state()
            self.update_title()
            if downgraded:
                messagebox.showwarning(
                    'DOE 工作表已按普通工作表保存',
                    '以下工作表的设计定义已失效，已保留全部数据并按普通工作表保存：\n'
                    + '\n'.join(f'{name}：{reason}' for name, reason in downgraded.items()),
                    parent=self.main)
            return True
        except Exception as error:
            messagebox.showerror('保存失败', str(error), parent=self.main)
            return False

    def _import_frames(self, frames, directory=None):
        # Build every widget before touching the live notebook.
        staged = {}
        try:
            for name, df in frames.items():
                name = self._unique_name(name, dict(self.sheets, **staged))
                staged[name] = self._make_sheet(df)
                if directory is not None:
                    staged[name][1].currentdir = directory
                    staged[name][1].importpath = directory
            for name, (frame, table) in staged.items():
                self.nb.add(frame, text=name)
            self._finish_edit()
            if staged:
                self.nb.select(frame)
        except Exception:
            for frame, table in staged.values():
                frame.destroy()
            raise
        for name, (frame, table) in staged.items():
            self.sheets[name], self.sheetframes[name] = table, frame
        if staged:
            self._sheet_changed()

    def _import_file(self, filename, kind, load):
        self._file_import_active = True
        workbook = getattr(self, 'sheets', None)
        try:
            frames = load()
            if frames is None or getattr(self, 'sheets', None) is not workbook:
                return False
            self._import_frames(frames, os.path.dirname(os.path.abspath(filename)))
            return True
        except Exception as error:
            if self.main.winfo_exists():
                messagebox.showerror(f'{kind} 导入失败', str(error), parent=self.main)
            return False
        finally:
            self._file_import_active = False

    def import_csv(self, advanced=False, filename=None, **kwargs):
        from pandastable_local import core_orig
        from pandastable_local.csv_import import read_worksheet_csv
        if getattr(self, '_file_import_active', False):
            return False
        table = self.getCurrentTable()
        filename = filename or filedialog.askopenfilename(parent=self.main,
                    initialdir=table.importpath or table.currentdir,
                    filetypes=[('CSV / 文本', '*.csv *.tsv *.txt')])
        if not filename:
            return False

        def auto_read(phase):
            options = core_orig.detect_csv(filename)
            if options.pop('confirm'):
                return options, None
            phase('正在读取 CSV…')
            try:
                df = read_worksheet_csv(filename, options, phase, detected=True)
            except UnicodeDecodeError:
                phase('正在检测 CSV 编码…')
                return core_orig.detect_csv(filename, retry_encoding=True), None
            return options, df

        def load():
            if advanced:
                if run_import_task(self.main, '正在检查 CSV…',
                                   lambda phase: import_limits.check_file(filename) or True,
                                   title=Path(filename).name) is None:
                    return None
                df = core_orig.ImportDialog(self.main, filename=filename).df
            elif kwargs:
                df = run_import_task(self.main, '正在读取 CSV…',
                                     lambda phase: read_worksheet_csv(filename, kwargs, phase),
                                     title=Path(filename).name)
            else:
                result = run_import_task(self.main, '正在检测 CSV 格式…', auto_read,
                                         title=Path(filename).name)
                if result is None:
                    return None
                options, df = result
                if df is None:
                    df = core_orig.CSVPreviewDialog(self.main, filename, options).df
            return None if df is None else {Path(filename).stem: df}

        return self._import_file(filename, 'CSV', load)

    def load_excel(self, filename=None):
        if getattr(self, '_file_import_active', False):
            return False
        filename = filename or filedialog.askopenfilename(parent=self.main,
                    initialdir=self.getCurrentTable().currentdir,
                    filetypes=[('Excel', '*.xlsx *.xls')])
        if not filename:
            return False
        return self._import_file(filename, 'Excel', lambda: run_import_task(
            self.main, '正在检查 Excel 文件…', lambda phase: _read_excel(filename, phase),
            title=Path(filename).name))

    def import_pi_data(self):
        from pi_import import PIImportDialog
        dialog = PIImportDialog(self.main)
        self.main.wait_window(dialog)
        if dialog.df is not None:
            try:
                self._import_frames({'PI 数据': dialog.df})
                return True
            except Exception as error:
                messagebox.showerror('PI 导入失败', str(error), parent=self.main)
        return False

    def export_sheet(self):
        self._finish_edit()
        table = self.getCurrentTable()
        filename = filedialog.asksaveasfilename(parent=self.main, defaultextension='.xlsx',
                     initialdir=table.currentdir,
                     filetypes=[('Excel', '*.xlsx'), ('CSV', '*.csv')])
        if filename:
            try:
                # Preserve the CSV export of visible rows while the filter is active.
                if table.filtered and os.path.splitext(filename)[1].lower() == '.csv':
                    table.doExport(filename)
                else:
                    table.saveAs(filename)
            except Exception as error:
                messagebox.showerror('导出失败', str(error), parent=self.main)

    def quit(self):
        if self._confirm_discard():
            for name in list(self.sheets):
                self._dispose_sheet(self.sheets[name], self.sheetframes[name])
            self.main.destroy()
