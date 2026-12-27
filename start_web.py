"""MiniJMP 离线 WebView2 桌面入口。"""
import ctypes
import logging
import os
from hmac import digest
from secrets import token_bytes
import sys
from pathlib import Path
from threading import Event, Lock

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'code'))


from application_log import application_log_path, configure_error_log


def _navigator_width_path():
    local = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    return local / 'MiniJMP' / 'navigator-width.txt'


class Desktop:
    def __init__(self, webview):
        from workspace_api import Workspace

        self._workspace = Workspace()
        self._webview = webview
        self._window = None
        self._startup_displayed = None
        self._pending_import = None
        self._pi_import_id = None
        self._pi_connection_token_key = token_bytes(32)
        self._pending_pi_frame = None
        self._lock = Lock()
        self._analysis_cancel = None
        self._dirty = False
        self._project_path = None

    def navigator_width(self):
        try:
            with _navigator_width_path().open('r', encoding='ascii') as preference:
                raw = preference.read(4)
            if len(raw) == 3 and raw.isdigit() and 124 <= int(raw) <= 480:
                return int(raw)
        except (OSError, UnicodeError):
            pass  # Preferences are optional; never block startup.
        return None

    def set_navigator_width(self, width):
        from worksheet_core.table_export import atomic_output

        if type(width) is not int or not 124 <= width <= 480:
            return False
        try:
            path = _navigator_width_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with atomic_output(path) as temporary:
                Path(temporary).write_text(str(width), encoding='ascii')
            return True
        except OSError:
            return False

    def _file(self, filters, *, save_as=None):
        kind = self._webview.FileDialog.SAVE if save_as else self._webview.FileDialog.OPEN
        file_types = (filters,) if isinstance(filters, str) else filters
        result = self._window.create_file_dialog(kind, save_filename=save_as or '', file_types=file_types)
        if isinstance(result, str):
            return result
        return result[0] if result else None

    def _can_discard(self):
        if not self._dirty:
            return True
        choice = self._unsaved_choice()
        if choice == 'save':
            return self._save_project()
        return choice == 'discard'

    def _unsaved_choice(self):
        from System import Func
        from System.Windows.Forms import DialogResult, MessageBox, MessageBoxButtons, MessageBoxIcon

        native = self._window.native

        def show():
            return MessageBox.Show(native, '保存当前项目的更改？', '未保存的项目',
                                   MessageBoxButtons.YesNoCancel, MessageBoxIcon.Question)

        result = native.Invoke(Func[DialogResult](show)) if native.InvokeRequired else show()
        return {DialogResult.Yes: 'save', DialogResult.No: 'discard'}.get(result, 'cancel')

    def _closing(self):
        # Native FormClosing runs on the UI thread. A worker holding the lock
        # may be waiting for that thread to open or close a dialog.
        if not self._lock.acquire(blocking=False):
            return False
        try:
            return self._can_discard()
        except Exception as error:
            from System.Windows.Forms import MessageBox

            logging.getLogger(__name__).exception('退出前保存工程失败。')
            MessageBox.Show(self._window.native, str(error), '保存工程失败')
            return False
        finally:
            self._lock.release()

    def datasets(self):
        with self._lock:
            return self._workspace.list_datasets()

    def exit_app(self):
        with self._lock:
            if not self._can_discard():
                return False
            self._dirty = False
        self._window.destroy()
        return True

    def open_project(self):
        with self._lock:
            path = self._file('MiniJMP 工程 (*.dexpl)')
            if path and self._can_discard():
                datasets = self._workspace.open_project(path)
                self._dirty = False
                self._project_path = path
                return datasets

    def new_project(self):
        with self._lock:
            if not self._can_discard():
                return False
            workspace = type(self._workspace)()
            workspace.activate_sheet(workspace.new_dataset('工作表1'))
            self._workspace = workspace
            self._dirty = False
            self._project_path = None
            return True

    def active_sheet(self):
        with self._lock:
            return self._workspace.active_sheet()

    def proportion_fit_levels(self, name, columns, summarized=False):
        with self._lock:
            return self._workspace.proportion_fit_levels(name, columns, summarized)

    def regression_response_levels(self, name, column):
        with self._lock:
            return self._workspace.regression_response_levels(name, column)

    def project_navigation(self):
        with self._lock:
            return self._workspace.project_navigation()

    def save_project(self, save_as=False, active_sheet=None, navigation=None):
        with self._lock:
            return self._save_project(save_as, active_sheet, navigation)

    def _save_project(self, save_as=False, active_sheet=None, navigation=None):
        path = None if save_as or not self._project_path else self._project_path
        if path is None:
            path = self._file('MiniJMP 工程 (*.dexpl)', save_as='MiniJMP.dexpl')
        if not path:
            return False
        downgraded = self._workspace.save_project(
            path, active_sheet=active_sheet, navigation=navigation, validate_designs=True)
        self._dirty = False
        self._project_path = path
        if downgraded and self._window is not None:
            self._warn_downgraded_designs(downgraded)
        return True

    def _warn_downgraded_designs(self, downgraded):
        from System import Action
        from System.Windows.Forms import MessageBox

        native = self._window.native
        reasons = '\n'.join(f'{name}：{reason}' for name, reason in downgraded.items())

        def show():
            MessageBox.Show(native, f'以下工作表的设计定义已失效，已保留全部数据并按普通工作表保存：\n{reasons}',
                            'DOE 工作表已按普通工作表保存')

        if native.InvokeRequired:
            native.Invoke(Action(show))
        else:
            show()

    def discriminant_model_info(self):
        with self._lock:
            return self._workspace.discriminant_model_options()

    def pca_model_info(self):
        with self._lock:
            return self._workspace.pca_model_options()

    def pca_model_available(self):
        with self._lock:
            return self._workspace.has_pca_model()

    def pca_score_chart(self, name, training, components, missing):
        with self._lock:
            return self._workspace.pca_score_chart(name, training, components, missing)

    def pca_source_row(self, name, snapshot, row):
        with self._lock:
            return self._workspace.pca_source_row(name, snapshot, row)

    def load_pca_model(self):
        with self._lock:
            path = self._file('PCA 模型 (*.json)')
            if path:
                model = self._workspace.load_pca_model(path)
                self._dirty = True
                return model

    def save_pca_model(self):
        with self._lock:
            self._workspace.pca_model_options()
            path = self._file('PCA 模型 (*.json)', save_as='PCA.json')
            if path:
                self._workspace.save_pca_model(path)
                return True
            return False

    def choose_import(self, advanced=False, kind=None):
        with self._lock:
            filters = {'csv': 'CSV 或文本 (*.csv;*.tsv;*.txt)',
                       'excel': 'Excel 工作簿 (*.xlsx;*.xls)'}.get(
                           kind, '数据文件 (*.csv;*.tsv;*.txt;*.xlsx;*.xls)')
            self._pending_import = self._file(filters)
            if self._pending_import:
                csv = Path(self._pending_import).suffix.lower() in {'.csv', '.tsv', '.txt'}
                options = self._workspace.csv_options(self._pending_import) if csv else None
                if options is not None:
                    confirm = options.pop('confirm', False)
                    return {'csv': options if advanced or confirm else None}
                return {'csv': None}

    def import_file(self, options):
        from workspace_api import CsvEncodingError

        with self._lock:
            if self._pending_import is None:
                raise ValueError('请先选择数据文件')
            try:
                self._workspace.import_file(self._pending_import, csv_options=options)
            except CsvEncodingError:
                retry = self._workspace.csv_options(self._pending_import, retry_encoding=True)
                retry.pop('confirm', None)
                return {'csv': retry}
            self._pending_import = None
            self._dirty = True
            return self._workspace.list_datasets()

    def csv_preview(self, options):
        with self._lock:
            if self._pending_import is None:
                raise ValueError('请先选择数据文件')
            return self._workspace.preview_csv(self._pending_import, options)

    def worksheet_info(self, name):
        with self._lock:
            return self._workspace.worksheet_info(name)

    def worksheet_text(self, name, options):
        with self._lock:
            return self._workspace.worksheet_text(name, **options)

    def export_worksheet_text(self, name, options):
        path = self._file('文本文件 (*.txt)', save_as='工作表.txt')
        if not path:
            return None
        with self._lock:
            return self._workspace.export_worksheet_text(name, path, **options)

    def export_dataset(self, name, format):
        if format not in {'csv', 'xlsx'}:
            raise ValueError('无效的导出格式')
        with self._lock:
            path = self._file(f'{format.upper()} (*.{format})', save_as=f'工作表.{format}')
            if path:
                self._workspace.export_dataset(name, path)
            return bool(path)

    def export_dataset_dialog(self, name):
        path = self._file(('Excel (*.xlsx)', 'CSV (*.csv)'), save_as='工作表.xlsx')
        if not path:
            return False
        if not Path(path).suffix:
            path += '.xlsx'
        with self._lock:
            self._workspace.export_dataset(name, path)
        return True

    def schema(self, name):
        with self._lock:
            return self._workspace.schema(name)

    def display_settings(self, name, activate=False):
        with self._lock:
            settings = self._workspace.display_settings(name)
            if activate:
                self._workspace.activate_sheet(name)
            return settings

    def set_column_widths(self, name, widths):
        with self._lock:
            result = self._workspace.set_column_widths(name, widths)
            self._dirty = True
            return result

    def query_sheet(self, name, expression, conditions, show_only):
        with self._lock:
            result = self._workspace.query_dataset(name, expression, conditions, show_only=show_only)
            result['datasets'] = self._workspace.list_datasets()
            return result

    def filter_sheet(self, name, column, text, operator='包含文本', upper=''):
        with self._lock:
            self._workspace.filter_dataset(name, column, text, operator, upper)
            return self._workspace.list_datasets()

    def _clipboard(self, text=None):
        from System import Action
        from System.Runtime.InteropServices import ExternalException
        from System.Windows.Forms import Clipboard, DataFormats

        result = []

        def access():
            if text is None:
                data = Clipboard.GetDataObject()
                value = data.GetData(DataFormats.UnicodeText) if data is not None else None
                result.append(value if isinstance(value, str) else None)
            else:
                Clipboard.SetText(text)

        # Windows clipboard access runs on the WebView2 window's STA thread.
        try:
            self._window.native.Invoke(Action(access))
        except ExternalException as exc:
            if exc.ErrorCode & 0xffffffff not in (0x800401D0, 0x80070005):
                raise
            raise ValueError('Windows 剪贴板暂时无法访问。请检查当前会话的剪贴板权限，或稍后重试。') from exc
        return result[0] if result else None

    def find_cells(self, name, query, case_sensitive, offset, limit):
        with self._lock:
            return self._workspace.find_cells(name, query, case_sensitive=case_sensitive, offset=offset, limit=limit)

    def replace_cells(self, name, query, replacement, case_sensitive):
        with self._lock:
            count = self._workspace.replace_cells(name, query, replacement, case_sensitive=case_sensitive)
            if count:
                self._dirty = True
            return count

    def copy_cells(self, name, row, column, height, width):
        with self._lock:
            text = self._workspace.copy_cells(name, row, column, height, width)
        self._clipboard(text)

    def copy_table(self, name):
        with self._lock:
            text = self._workspace.copy_table(name)
        self._clipboard(text)

    def paste_cells(self, name, row, column, height, width, exact=False):
        text = self._clipboard()
        if text is None:
            raise ValueError('剪贴板不含文本数据。')
        with self._lock:
            self._workspace.paste_cells(name, row, column, height, width, text, exact=exact)
            self._dirty = True
            return self._workspace.schema(name)

    def paste_with_header(self, name, column):
        text = self._clipboard()
        if text is None:
            raise ValueError('剪贴板不含文本数据。')
        with self._lock:
            self._workspace.paste_with_header(name, column, text)
            self._dirty = True
            return self._workspace.list_datasets()

    def delete_cells_up(self, name, row, column, height, width, whole_columns=False):
        message = '删除所选列？' if whole_columns else '删除选区并将下方单元格上移？'
        if not self._window.create_confirmation_dialog('删除所选', message):
            return None
        with self._lock:
            self._workspace.delete_cells_up(name, row, column, height, width, whole_columns=whole_columns)
            self._dirty = True
            return self._workspace.list_datasets()

    def clear_cells(self, name, row, column, height, width):
        with self._lock:
            self._workspace.clear_cells(name, row, column, height, width)
            self._dirty = True
            return self._workspace.schema(name)

    def fill_down(self, name, row, column, height, width):
        with self._lock:
            self._workspace.fill_down(name, row, column, height, width)
            self._dirty = True
            return self._workspace.schema(name)

    def design_analysis_method(self, name, entry):
        with self._lock:
            return self._workspace.design_analysis_method(name, entry)

    def preview_plot_builder(self, name, rows, kind, x, ys, group, options):
        with self._lock:
            return self._workspace.preview_plot_builder(name, rows, kind, x, ys, group, options)

    def save_plot_builder(self, name, columns, options, encoded, request=None):
        with self._lock:
            index = self._workspace.save_plot_builder_result(name, columns, options, encoded, request)
            self._dirty = True
            return index

    def create_line_plot(self, name, columns, options, settings):
        with self._lock:
            index = self._workspace.create_line_result(name, columns, options, settings)
            self._dirty = True
            return index

    def edit_cell(self, name, row, column, value):
        with self._lock:
            self._workspace.edit_cell(name, row, column, value)
            self._dirty = True
            return self._workspace.schema(name)

    def insert_rows(self, name, row, count, duplicate):
        with self._lock:
            self._workspace.insert_rows(name, row, count, duplicate=duplicate)
            self._dirty = True
            return self._workspace.list_datasets()

    def delete_rows(self, name, row, count):
        with self._lock:
            self._workspace.delete_rows(name, row, count)
            self._dirty = True
            return self._workspace.list_datasets()

    def duplicate_selected_rows(self, name, row, count):
        with self._lock:
            self._workspace.duplicate_selected_rows(name, row, count)
            self._dirty = True
            return self._workspace.list_datasets()

    def append_column(self, name, new_name):
        with self._lock:
            self._workspace.append_column(name, new_name)
            self._dirty = True
            return {'datasets': self._workspace.list_datasets(),
                    'columns': self._workspace.schema(name)}

    def sort_sheet(self, name, column, ascending):
        with self._lock:
            keys = column if isinstance(column, list) else [column]
            self._workspace.sort_dataset_by(name, keys, [ascending] * len(keys), context=isinstance(column, list))
            self._dirty = True

    def rename_column(self, name, column, new_name):
        with self._lock:
            if self._workspace.rename_column(name, column, new_name):
                self._dirty = True
            return self._workspace.schema(name)

    def edit_history(self, name, redo):
        with self._lock:
            changed = self._workspace.edit_history(name, redo=redo)
            self._dirty |= changed
            return changed

    def define_formula(self, name, column, new_column, expression, link):
        with self._lock:
            self._workspace.define_formula(name, column, new_column, expression, link)
            self._dirty = True
            return self._workspace.list_datasets()

    def formula_info(self, name):
        with self._lock:
            return self._workspace.formula_info(name)

    def delete_formula(self, name, target):
        with self._lock:
            result = self._workspace.delete_formula(name, target)
            self._dirty = True
            return result

    def set_formula_auto(self, name, auto):
        with self._lock:
            result = self._workspace.set_formula_auto(name, auto)
            self._dirty = True
            return result

    def recalculate_formulas(self, name):
        with self._lock:
            result = self._workspace.recalculate_formulas(name)
            self._dirty = True
            return result

    def rename_sheet(self, name, new_name):
        with self._lock:
            self._workspace.rename_dataset(name, new_name)
            self._dirty = self._dirty or name != new_name
            return self._workspace.list_datasets()

    def remove_sheet(self, name):
        with self._lock:
            if not self._window.create_confirmation_dialog('删除工作表', f'删除“{name}”？'):
                return None
            self._workspace.remove_dataset(name)
            if not self._workspace.list_datasets():
                self._workspace.new_dataset()
            self._dirty = True
            return self._workspace.list_datasets()

    def new_sheet(self, copy_from=None):
        with self._lock:
            name = self._workspace.duplicate_dataset(copy_from) if copy_from else self._workspace.new_dataset()
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def create_two_level_design(self, factors, responses, seed, replicates, center_points, generators,
                                block_replicates=False, confounded=''):
        with self._lock:
            name = self._workspace.create_two_level_design(
                factors, responses, seed, replicates, center_points, generators, block_replicates, confounded)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def preview_two_level_design(self, factors, responses, seed, replicates, center_points, generators,
                                 block_replicates, confounded):
        with self._lock:
            return self._workspace.create_two_level_design(factors, responses, seed, replicates, center_points,
                                                           generators, block_replicates, confounded, preview=True)

    def create_general_factorial_design(self, factors, responses, seed, replicates, block_replicates):
        with self._lock:
            name = self._workspace.create_general_factorial_design(
                factors, responses, seed, replicates, block_replicates)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def create_plackett_burman_design(self, factors, responses, run_count, seed, replicates, center_points,
                                     block_replicates):
        with self._lock:
            name = self._workspace.create_plackett_burman_design(
                factors, responses, run_count, seed, replicates, center_points, block_replicates)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def create_definitive_screening_design(self, factors, responses, seed, replicates, blocks, center_points):
        with self._lock:
            name = self._workspace.create_definitive_screening_design(
                factors, responses, seed, replicates, blocks, center_points)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def preview_general_factorial_design(self, factors, responses, seed, replicates, block_replicates):
        with self._lock:
            return self._workspace.create_general_factorial_design(
                factors, responses, seed, replicates, block_replicates, preview=True)

    def preview_plackett_burman_design(self, factors, responses, run_count, seed, replicates, center_points,
                                      block_replicates):
        with self._lock:
            return self._workspace.create_plackett_burman_design(
                factors, responses, run_count, seed, replicates, center_points, block_replicates, preview=True)

    def preview_definitive_screening_design(self, factors, responses, seed, replicates, blocks, center_points):
        with self._lock:
            return self._workspace.create_definitive_screening_design(
                factors, responses, seed, replicates, blocks, center_points, preview=True)

    def create_rsm_design(self, family, factors, responses, options):
        with self._lock:
            if family == 'central_composite' and options['ccd_type'] == 'CCC':
                preview = self._workspace.create_rsm_design(family, factors, responses, **options, preview=True)
                if preview['axial']:
                    levels = '\n'.join(f"{item['factor']}：{item['levels'][0]} / {item['levels'][1]} {item['unit'] or ''}"
                                       for item in preview['axial'])
                    if not self._window.create_confirmation_dialog(
                            '轴点超出低高水平', f'外接设计的轴点超出低高水平，请确认工艺安全。\n\n{levels}'):
                        return None
            name = self._workspace.create_rsm_design(family, factors, responses, **options)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def preview_rsm_design(self, family, factors, responses, options):
        with self._lock:
            return self._workspace.create_rsm_design(family, factors, responses, **options, preview=True)

    def create_split_plot_design(self, factors, responses, seed, blocks):
        with self._lock:
            name = self._workspace.create_split_plot_design(factors, responses, seed, blocks)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def preview_split_plot_design(self, factors, responses, seed, blocks):
        with self._lock:
            return self._workspace.create_split_plot_design(factors, responses, seed, blocks, preview=True)

    def design_analysis_options(self, name, family):
        with self._lock:
            return self._workspace.design_analysis_options(name, family)

    def taguchi_arrays(self):
        return self._workspace.taguchi_arrays()

    def preview_taguchi_design(self, factors, responses, options):
        with self._lock:
            return self._workspace.create_taguchi_design(factors, responses, **options, preview=True)

    def create_taguchi_design(self, factors, responses, options):
        with self._lock:
            name = self._workspace.create_taguchi_design(factors, responses, **options)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def preview_mixture_design(self, components, responses, options):
        with self._lock:
            return self._workspace.create_mixture_design(components, responses, **options, preview=True)

    def create_mixture_design(self, components, responses, options):
        with self._lock:
            name = self._workspace.create_mixture_design(components, responses, **options)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def mixture_design_sources(self):
        with self._lock:
            return self._workspace.mixture_design_sources()

    def mixture_design_inputs(self, name):
        with self._lock:
            return self._workspace.mixture_design_inputs(name)

    def modify_mixture_design(self, candidate, operation, options, snapshot=None):
        with self._lock:
            result = self._workspace.modify_mixture_design(candidate, operation, options, snapshot=snapshot)
            if 'name' in result:
                self._dirty = True
                result['datasets'] = self._workspace.list_datasets()
            return result

    def create_taguchi_confirmation(self, name, column, parameters, snapshot):
        with self._lock:
            created = self._workspace.create_taguchi_confirmation(name, column, parameters, snapshot)
            self._dirty = True
            return {'name': created, 'datasets': self._workspace.list_datasets()}

    def define_custom_design(self, name, settings, preview=False):
        with self._lock:
            result = self._workspace.define_custom_design(name, **settings, preview=preview)
            if preview:
                return result
            self._dirty = True
            return {'name': result, 'datasets': self._workspace.list_datasets()}

    def design_improvement_options(self):
        with self._lock:
            return self._workspace.design_improvement_options()

    def design_improvement_inputs(self, name):
        with self._lock:
            return self._workspace.design_improvement_inputs(name)

    def improve_design(self, parent, candidate, locked, replaceable, candidates, seed, budget, preview=False):
        with self._lock:
            result = self._workspace.improve_design(parent, candidate, locked, replaceable, candidates,
                                                    seed=seed, evaluation_budget=budget, preview=preview)
            if preview:
                return result
            self._dirty = True
            return {'name': result, 'datasets': self._workspace.list_datasets()}

    def select_optimal_design(self, name, count, criterion, seed, terms, preview=False):
        with self._lock:
            result = self._workspace.select_optimal_design(name, count, criterion, seed, terms,
                                                           preview=preview)
            if preview:
                return result
            self._dirty = True
            return {'name': result, 'datasets': self._workspace.list_datasets()}

    def design_augmentation_options(self, name):
        with self._lock:
            return self._workspace.design_augmentation_options(name)

    def augment_design(self, name, candidates, count, batch_id, criterion, point_types):
        with self._lock:
            target = self._workspace.augment_design(name, candidates, count, batch_id=batch_id,
                                                    criterion=criterion, point_types=point_types)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def foldover_options(self, name):
        with self._lock:
            return self._workspace.foldover_options(name)

    def foldover_preview(self, name, factors):
        with self._lock:
            return self._workspace.foldover_design(name, factors, preview=True)

    def foldover_design(self, name, factors):
        with self._lock:
            target = self._workspace.foldover_design(name, factors)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def design_modification_options(self, name):
        with self._lock:
            return self._workspace.design_modification_options(name)

    def preview_design_modification(self, name, operation, options):
        with self._lock:
            return self._workspace.modify_design(name, operation, **options, preview=True)

    def modify_design(self, name, operation, options):
        with self._lock:
            target = self._workspace.modify_design(name, operation, **options)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def time_processing_options(self, name):
        with self._lock:
            return self._workspace.time_processing_options(name)

    def inspect_time_column(self, name, column, anomalies=False):
        with self._lock:
            return self._workspace.inspect_time_column(name, column, anomalies)

    def time_anomalies(self, name, column, variable, options, preview_token=None):
        with self._lock:
            output = self._workspace.time_anomalies(name, column, variable, options, preview_token)
            if preview_token is None:
                return output
            self._dirty = True
            return {**output, 'datasets': self._workspace.list_datasets()}

    def preview_time_processing(self, name, column, rule, aggregation, filters, variable=None):
        with self._lock:
            return self._workspace.preview_time_processing(name, column, rule, aggregation, filters, variable)

    def process_time_dataset(self, name, column, rule, aggregation, filters):
        with self._lock:
            output = self._workspace.process_time_dataset(name, column, rule, aggregation, filters)
            self._dirty = True
            return {**output, 'datasets': self._workspace.list_datasets()}

    def export_time_processing(self, name, column, rule, aggregation, filters, format):
        if format not in ('csv', 'xlsx'):
            raise ValueError('请选择 CSV 或 XLSX 文件。')
        filename = self._file(f'{format.upper()} (*.{format})', save_as=f'时序处理.{format}')
        if filename:
            with self._lock:
                return self._workspace.export_time_processing(name, column, filename, rule, aggregation, filters)

    def preview_promoted_headers(self, name):
        with self._lock:
            return self._workspace.preview_promoted_headers(name)

    def calculate_worksheet(self, name, action, options):
        with self._lock:
            target = self._workspace.calculate_worksheet(name, action, **options)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def worksheet_quality(self, name):
        with self._lock:
            return self._workspace.worksheet_quality(name)

    def clean_dataset(self, name, options, preview):
        with self._lock:
            result = self._workspace.clean_dataset(name, preview=preview, **options)
            if not preview:
                self._dirty = True
            return {**result, 'name': name, 'datasets': self._workspace.list_datasets()}

    def convert_worksheet_columns(self, name, action, columns, options):
        with self._lock:
            target = self._workspace.convert_worksheet_columns(name, action, columns, **options)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def transform_worksheet(self, name, action, function, options):
        with self._lock:
            target = self._workspace.transform_worksheet(name, action, function, **options)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def reshape_dataset(self, name, action, options):
        with self._lock:
            target = self._workspace.reshape_dataset(name, action, **options)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def subset_sheet(self, name, columns, rows, conditions, match_all, exclude):
        with self._lock:
            target = self._workspace.subset_dataset(name, columns, rows=rows, conditions=conditions,
                                                    match_all=match_all, exclude=exclude)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def find_duplicate_rows(self, name, columns, keep, remove):
        with self._lock:
            result = self._workspace.find_duplicate_rows(name, columns, keep=keep, remove=remove)
            if result['count']:
                self._dirty = True
            return {**result, 'datasets': self._workspace.list_datasets()}

    def split_sheet(self, name, columns):
        with self._lock:
            names = self._workspace.split_dataset(name, columns)
            self._dirty = True
            return {'name': names[0], 'datasets': self._workspace.list_datasets()}

    def merge_sheets(self, left, right, left_columns, right_columns, keys, how):
        with self._lock:
            name, counts = self._workspace.merge_datasets(left, right, left_columns, right_columns, keys=keys, how=how)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets(), 'counts': counts}

    def combine_datasets(self, left, right, options):
        with self._lock:
            name = self._workspace.combine_datasets(left, right, **options)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def page(self, name, row, rows, col, cols):
        with self._lock:
            return self._workspace.page(name, row, rows, col, cols)

    def cause_columns_csv(self, name, columns):
        with self._lock:
            return self._workspace.cause_columns_csv(name, columns)

    def grid_page(self, name, row, rows, col, cols, search=None):
        with self._lock:
            return self._workspace.grid_page(name, row, rows, col, cols, search)

    def worksheet_index(self, name, operation, value=None):
        with self._lock:
            self._workspace.worksheet_index(name, operation, value)
            self._dirty = True
            return self._workspace.list_datasets()

    def format_cells(self, name, row, col, rows, cols, mode, color=None):
        with self._lock:
            if self._workspace.format_cells(name, row, col, rows, cols, mode, color):
                self._dirty = True
            return self._workspace.display_settings(name)

    def open_help(self):
        from help_link import launch_help

        launch_help()

    def error_log(self):
        try:
            return application_log_path().read_text(encoding='utf-8', errors='replace')
        except FileNotFoundError:
            return ''

    def license_text(self):
        folder = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ROOT
        return (folder / 'LICENSE').read_text(encoding='utf-8')

    def analysis_guide(self):
        from analysis_guide_catalog import web_analysis_guide

        return web_analysis_guide()

    def analysis_options(self):
        from workspace_api import analysis_options

        return analysis_options()

    def workspace_displayed(self, ready):
        # Vue reports after its first settled ready/error frame, not when the
        # much earlier catalog request returns.
        if type(ready) is not bool:
            raise ValueError('启动状态无效。')
        close = self._startup_displayed
        self._startup_displayed = None
        try:
            self._window.set_title('MiniJMP · 工作区' if ready else 'MiniJMP · 启动失败')
        finally:
            if close is not None:
                close()

    def analyze(self, name, method, columns, parameters, fit_index=None):
        return self._run_analysis(name, method, columns, parameters, fit_index=fit_index)

    def analyze_with_charts(self, name, method, columns, parameters, chart_kinds):
        if not isinstance(chart_kinds, list):
            raise ValueError('请选择多种图形。')
        return self._run_analysis(name, method, columns, parameters, chart_kinds=chart_kinds)

    def _run_analysis(self, name, method, columns, parameters, *, fit_index=None, chart_kinds=None):
        from web_advanced_spc import ANALYSES as advanced_spc_methods

        with self._lock:
            cancelable = method in ('doe_binary_optimization', 'attribute_agreement', 'pca',
                                    'time_series', 'dated_time_series', 'process_capability',
                                    'capability_compare_stage', 'capability_compare_time') \
                or method in advanced_spc_methods or (
                method.startswith('regression_') and method != 'regression_residuals') or (
                method == 'correlation_matrix' and (parameters or {}).get('hoeffding') is True)
            cancel = Event() if cancelable else None
            self._analysis_cancel = cancel
            try:
                gallery = {} if chart_kinds is None else {'chart_kinds': chart_kinds}
                result = self._workspace.analyze(name, method, columns, parameters=parameters, cancel=cancel,
                                                 remember=True, include_statistics=False, report_limit=100,
                                                 fit_index=fit_index, **gallery)
                # Workspace raises InterruptedError only before it commits the
                # result. Once it returns, the result is registered and a later
                # cancellation click must not turn success into cancellation.
                self._dirty = True
                return result
            except InterruptedError:
                if cancel is None or not cancel.is_set():
                    raise
                return None
            finally:
                self._analysis_cancel = None

    def cancel_analysis(self):
        cancel = self._analysis_cancel
        if cancel is not None:
            cancel.set()
        return cancel is not None

    def rotate_result(self, index, azimuth_delta, elevation_delta):
        with self._lock:
            png = self._workspace.rotate_result(index, azimuth_delta, elevation_delta)
            self._dirty = True
            return png

    def pick_result(self, index, x, y):
        with self._lock:
            return self._workspace.pick_result(index, x, y)

    def write_factor_scores(self, index):
        with self._lock:
            name = self._workspace.write_factor_scores(index)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def export_mca_result(self, index):
        with self._lock:
            path = self._file('CSV (*.csv)', save_as='MCA.csv')
            if path:
                self._workspace.export_mca_result(index, path)
                return True
            return False

    def write_cluster_assignments(self, index):
        with self._lock:
            name = self._workspace.write_cluster_assignments(index)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def layout_options(self):
        from graph_layout import GRID_SIZES, PAGE_SIZES, new_layout

        defaults = new_layout()
        del defaults['cells']
        with self._lock:
            return dict(names=self._workspace.layout_list(), graphs=self._workspace.layout_graphs(),
                        defaults=defaults, page_sizes=PAGE_SIZES, grid_sizes=GRID_SIZES)

    def layout_state(self, name):
        with self._lock:
            return self._workspace.layout_state(name)

    def configure_layout(self, name, settings):
        with self._lock:
            target = self._workspace.configure_layout(name, settings)
            self._dirty = True
            return target

    def edit_layout_cell(self, name, action, target, source=None):
        with self._lock:
            self._workspace.edit_layout_cell(name, action, target, source)
            self._dirty = True

    def remove_layout(self, name):
        with self._lock:
            self._workspace.remove_layout(name)
            self._dirty = True

    def copy_layout(self, name, dpi):
        from System import Action
        from graph_layout import copy_dib

        with self._lock:
            dib = self._workspace.layout_dib(name, dpi)
        native = self._window.native
        errors = []

        def copy():
            try:
                copy_dib(dib, native.Handle.ToInt64())
            except OSError as error:
                errors.append(error)

        native.Invoke(Action(copy))
        if errors:
            if getattr(errors[0], 'winerror', None) in (5, 1418):
                raise ValueError('Windows 剪贴板暂时无法访问。请检查当前会话权限，或稍后重试。') from errors[0]
            raise errors[0]

    def export_layout(self, name, dpi, format):
        suffix = 'pdf' if format == 'pdf' else 'png'
        path = self._file(f'页面 (*.{suffix})', save_as=f'{name}.{suffix}')
        if not path:
            return None
        with self._lock:
            return self._workspace.export_layout(name, dpi, path)

    def result_history(self):
        with self._lock:
            return self._workspace.result_history()

    def clear_graphs(self):
        with self._lock:
            results = self._workspace.clear_graphs()
            self._dirty = True
            return results

    def result_snapshot(self, index):
        with self._lock:
            return self._workspace.result_snapshot(index, report_limit=100)

    def result_source(self, index):
        with self._lock:
            return self._workspace.result_source(index)

    def result_figure(self, index, figure_id):
        from base64 import b64encode

        with self._lock:
            return b64encode(self._workspace.result_figure(index, figure_id)).decode('ascii')

    def export_result_figure(self, index, figure_id):
        with self._lock:
            self._workspace.result_figure(index, figure_id)
            path = self._file('PNG 图形 (*.png)', save_as=f'{figure_id}.png')
            if not path:
                return False
            self._workspace.export_result_figure(index, figure_id, path)
            return True

    def update_regression_result(self, index, chart, prediction_sheet=None, prediction_weight=None):
        with self._lock:
            snapshot = self._workspace.update_regression_result(index, chart, prediction_sheet, prediction_weight)
            self._dirty = True
            return snapshot

    def update_optimization_chart(self, index, options):
        with self._lock:
            snapshot = self._workspace.update_optimization_chart(index, options)
            self._dirty = True
            return snapshot

    def update_pca_chart(self, index, options):
        with self._lock:
            snapshot = self._workspace.update_pca_chart(index, options)
            self._dirty = True
            return snapshot

    def update_time_series_chart(self, index, chart):
        with self._lock:
            snapshot = self._workspace.update_time_series_chart(index, chart)
            self._dirty = True
            return snapshot

    def chart_style_controls(self, index, figure_id, result_id):
        with self._lock:
            return self._workspace.chart_style_controls(index, figure_id, result_id)

    def update_result_figure_style(self, index, figure_id, style, result_id=None, figure_token=None):
        with self._lock:
            snapshot = self._workspace.update_result_figure_style(index, figure_id, style, result_id, figure_token)
            self._dirty = True
            return snapshot

    def update_chart_style(self, index, style, result_id=None, figure_token=None):
        with self._lock:
            snapshot = self._workspace.update_chart_style(index, style, result_id, figure_token)
            self._dirty = True
            return snapshot

    def cluster_plot_data(self, index):
        with self._lock:
            return self._workspace.cluster_plot_data(index)

    def cluster_plot_locate(self, index, row):
        with self._lock:
            return self._workspace.cluster_plot_locate(index, row, visible=True)

    def result_table_page(self, index, block, offset, limit):
        with self._lock:
            return self._workspace.result_table_page(index, block, offset, limit)

    def result_table_to_dataset(self, index, block):
        with self._lock:
            name = self._workspace.result_table_to_dataset(index, block)
            self._dirty = True
            return {'name': name, 'datasets': self._workspace.list_datasets()}

    def export_result_table(self, index, block, format):
        if format not in ('csv', 'xlsx', 'png'):
            raise ValueError('请选择 CSV、XLSX 或 PNG 文件。')
        filename = self._file(f'{format.upper()} (*.{format})', save_as=f'统计结果.{format}')
        if filename:
            with self._lock:
                return self._workspace.export_result_table(index, block, filename)

    def copy_result_table(self, index, block):
        with self._lock:
            payload = self._workspace.result_table_clipboard(index, block)
        self._clipboard(payload)

    def scatter(self, name, x, y, group=None, options=None):
        with self._lock:
            return self._workspace.scatter_chart_data(name, x, y, group, options)

    def preview_distribution(self, request, options):
        with self._lock:
            return self._workspace.preview_distribution(request, options)

    def preview_line_guides(self, request, specs):
        with self._lock:
            return self._workspace.preview_line_guides(request, specs)

    def preview_scatter_trends(self, request, specs):
        with self._lock:
            return self._workspace.preview_scatter_trends(request, specs)

    def matrix_scatter(self, index, result_id, figure_token, row, column):
        with self._lock:
            target = self._workspace.create_matrix_scatter(index, result_id, figure_token, row, column)
            self._dirty = True
            return target

    def create_scatter(self, name, x, y, group=None, options=None):
        with self._lock:
            index = self._workspace.create_scatter_result(name, x, y, group, options)
            self._dirty = True
            return index

    def result_plot_source(self, index, result_id, snapshot, row):
        with self._lock:
            return self._workspace.result_plot_source(index, result_id, snapshot, row)

    def plot_region_rows(self, index, result_id, bounds):
        with self._lock:
            return self._workspace.plot_region_rows(index, result_id, bounds)

    def plot_rows_to_sheet(self, source, rows, exclude):
        with self._lock:
            target = self._workspace.plot_rows_to_sheet(source, rows, exclude=exclude)
            self._dirty = True
            return {'name': target, 'datasets': self._workspace.list_datasets()}

    def plot_source_row(self, name, snapshot, row):
        with self._lock:
            return self._workspace.plot_source_row(name, snapshot, row)

    def save_scatter(self, name, x, y, png, group=None, parameters=None):
        with self._lock:
            index = self._workspace.save_scatter_snapshot(name, x, y, png, group, parameters)
            self._dirty = True
            return index

    def time_trend(self, name, columns, parameters):
        with self._lock:
            return self._workspace.time_trend_data(name, columns, parameters)

    def create_time_trend(self, name, columns, parameters):
        with self._lock:
            index = self._workspace.create_time_trend_result(name, columns, parameters)
            self._dirty = True
            return index

    def comparison_time_columns(self, name):
        with self._lock:
            return self._workspace.comparison_time_columns(name)

    def time_trend_options(self, name):
        with self._lock:
            return self._workspace.time_trend_options(name)

    def save_time_trend(self, name, columns, parameters, png):
        with self._lock:
            index = self._workspace.save_plot_snapshot(name, 'time_trend', columns, parameters, png)
            self._dirty = True
            return index

    def export_result(self, index, image):
        with self._lock:
            path = (self._file('PNG 图形 (*.png)', save_as='图形.png') if image
                    else self._file('文本报告 (*.txt)', save_as='统计报告.txt'))
            if path:
                self._workspace.export_result(index, path)
            return bool(path)

    def export_chart_image(self, encoded):
        from base64 import b64decode
        from project_results import png_image
        from worksheet_core.table_export import atomic_output

        if len(encoded) > 16 * 1024**2:
            raise ValueError('图形快照超过大小限制。')
        data = b64decode(encoded, validate=True)
        png_image(data, verify=True)
        path = self._file('PNG 图形 (*.png)', save_as='图形.png')
        if not path:
            return False
        with atomic_output(path) as temporary:
            Path(temporary).write_bytes(data)
        return True

    def remove_result(self, index):
        with self._lock:
            self._workspace.remove_result(index)
            self._dirty = True
            return self._workspace.result_history()

    def export_sheet_reports(self, name):
        path = self._file('文本报告 (*.txt)', save_as='工作表报告.txt')
        if not path:
            return None
        with self._lock:
            return self._workspace.export_sheet_reports(name, path)

    def export_project_graphs(self):
        path = self._file('PDF 报告 (*.pdf)', save_as='工程图形.pdf')
        if not path:
            return None
        with self._lock:
            return self._workspace.export_project_graphs(path)

    def pi_config(self):
        from pi_config import normalize_pi_path
        from pi_reader import resolve_config_path

        return normalize_pi_path(resolve_config_path())

    def _pi_connection_info(self, path, fields, sdk=None, missing=False):
        from pi_config import normalize_pi_path, read_sdk

        revision = None
        loaded = fields is not None
        fields = fields or dict.fromkeys(('server', 'user', 'password'), '')
        if loaded:
            # Compare effective connections without sending the password, or a
            # reusable password digest, to the frontend.
            payload = repr((str(path), fields['server'], fields['user'], fields['password'])).encode('utf-8')
            revision = digest(self._pi_connection_token_key, payload, 'sha256').hex()
        if sdk is None:
            try:
                sdk = read_sdk(path) if loaded else 'AF'
            except (OSError, UnicodeError, ValueError):
                sdk = 'AF'
        return dict(config_path=normalize_pi_path(path), loaded=loaded, exists=bool(fields['server']),
                    server=fields['server'], user=fields['user'], password_set=bool(fields['password']),
                    sdk=sdk, missing=missing, connection_revision=revision)

    @staticmethod
    def _expected_pi_config(configured):
        from pi_config import normalize_pi_path
        from pi_reader import resolve_config_path

        current = resolve_config_path()
        if configured is not None:
            value = normalize_pi_path(configured)
            if not value or resolve_config_path(value) != current:
                raise ValueError('PI 配置已切换，请重新加载并确认当前配置。')
        return current

    def pi_config_info(self):
        from pi_config import read_connection, read_sdk

        with self._lock:
            path = self._expected_pi_config(None)
            missing = False
            try:
                fields = read_connection(path)
                sdk = read_sdk(path)
            except FileNotFoundError:
                fields = None
                sdk = 'AF'
                missing = True
            except (OSError, UnicodeError, ValueError):
                fields = None
                sdk = 'AF'
            return self._pi_connection_info(path, fields, sdk, missing)

    def save_pi_connection(self, server, user, password=None, config_path=None, sdk=None):
        from pi_config import read_connection, write_connection

        with self._lock:
            path = self._expected_pi_config(config_path)
            try:
                previous = read_connection(path)
            except FileNotFoundError:
                previous = dict.fromkeys(('server', 'user', 'password'), '')
            except (OSError, UnicodeError, ValueError):
                if config_path is not None:
                    raise ValueError('无法读取当前 PI 配置文件，请重新加载后再保存。') from None
                previous = dict.fromkeys(('server', 'user', 'password'), '')
            fields = dict(server=server, user=user,
                          password=previous['password'] if not password else password)
            written = write_connection(path, fields, sdk=sdk)
            return self._pi_connection_info(path, written)

    def set_pi_config(self, config_path):
        from pi_config import normalize_pi_path, read_connection, read_sdk
        from pi_reader import resolve_config_path, select_config_path

        with self._lock:
            value = normalize_pi_path(config_path)
            if not value:
                raise ValueError('请选择 PI 配置文件。')
            path = resolve_config_path(value)
            # A failed selection is not permitted to run on the previous file.
            select_config_path(path)
            missing = False
            try:
                fields = read_connection(path)
                sdk = read_sdk(path)
            except FileNotFoundError:
                fields = None
                sdk = 'AF'
                missing = True
            except (OSError, UnicodeError, ValueError):
                fields = None
                sdk = 'AF'
            return self._pi_connection_info(path, fields, sdk, missing)

    def choose_pi_config(self):
        with self._lock:
            return self._file('PIReader 配置 (*.txt)')

    def import_pi(self, tags, start, end, interval):
        from pi_reader import resolve_config_path

        with self._lock:
            self._workspace.import_pi(tags, start, end, interval,
                                      config_path=str(resolve_config_path()))
            self._dirty = True
            return self._workspace.list_datasets()

    def read_pi(self, request_id, tags, start, end, interval, config_path=None):
        with self._lock:
            path = self._expected_pi_config(config_path)
            self._pi_import_id = request_id
            self._pending_pi_frame = None
        try:
            frame = self._workspace.read_pi(tags, start, end, interval, config_path=str(path))
        except Exception:
            with self._lock:
                if self._pi_import_id == request_id:
                    self._pi_import_id = None
            raise
        with self._lock:
            if self._pi_import_id != request_id:
                return False
            self._pending_pi_frame = frame
            return True

    def commit_pi(self, request_id):
        with self._lock:
            if self._pi_import_id != request_id or self._pending_pi_frame is None:
                return None
            frame = self._pending_pi_frame
            self._pi_import_id = None
            self._pending_pi_frame = None
            self._workspace.commit_pi(frame)
            self._dirty = True
            return self._workspace.list_datasets()

    def cancel_pi(self, request_id):
        with self._lock:
            if self._pi_import_id != request_id:
                return False
            self._pi_import_id = None
            self._pending_pi_frame = None
            return True

    def search_pi(self, mask, config_path=None):
        with self._lock:
            path = self._expected_pi_config(config_path)
            return self._workspace.search_pi(mask, config_path=str(path))


def main(*, startup_displayed=None):
    try:
        handler = configure_error_log(application_log_path())
    except OSError:
        handler = None
        close_splash = startup_displayed

        # Warn once after the first frame, not behind the startup splash.
        def warn_log_unavailable():
            if close_splash is not None:
                close_splash()
            warning = '本次运行的错误信息无法写入诊断日志。请检查日志目录及写入权限。'
            if sys.platform == 'win32':
                try:
                    if ctypes.windll.user32.MessageBoxW(None, warning, 'MiniJMP', 0x30):
                        return
                except OSError:
                    pass
            logging.getLogger(__name__).warning(warning)

        startup_displayed = warn_log_unavailable
    try:
        import matplotlib

        matplotlib.use('Agg')  # Charts are rendered for WebView2, not a native plot window.
        _run_window(startup_displayed=startup_displayed)
    except Exception:
        logging.getLogger(__name__).exception('MiniJMP Web 启动或运行失败。')
        raise
    finally:
        if handler is not None:
            logging.getLogger().removeHandler(handler)
            handler.close()


def _run_window(*, startup_displayed=None):
    import webview
    from webview.platforms import winforms

    if winforms.renderer != 'edgechromium':
        raise RuntimeError('需要 Microsoft Edge WebView2 Runtime。')
    if getattr(sys, 'frozen', False):
        from minijmp_web_assets import HTML as html

        icon = None  # WinForms reads the same ICO embedded in MiniJMP.exe.
    else:
        html = (ROOT / 'web-ui' / 'dist' / 'index.html').read_text(encoding='utf-8')
        # A source launch would otherwise use python.exe's icon and taskbar group.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('MiniJMP.Desktop')
        icon = str(ROOT / 'icon' / 'icon_big.ico')
    api = Desktop(webview)
    api._startup_displayed = startup_displayed
    # Let WinForms own the caption, resize frame and native window actions.
    api._window = webview.create_window('MiniJMP · 正在启动', html=html, js_api=api,
                                        width=1260, height=800, min_size=(760, 480), text_select=True,
                                        frameless=False, shadow=False)
    api._window.events.closing += api._closing
    webview.start(gui='edgechromium', http_server=False, icon=icon)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        if sys.platform == 'win32':
            ctypes.windll.user32.MessageBoxW(None, str(error), 'MiniJMP', 0x10)
        raise
