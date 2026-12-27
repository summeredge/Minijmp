"""供桌面界面、MCP 和脚本使用的本地工作区。"""
from pathlib import Path
from numbers import Integral, Real
from datetime import datetime
from base64 import b64decode, b64encode
from copy import deepcopy
from weakref import ref
import math

import pandas as pd
import numpy as np

from distribution_plots import MENU as DISTRIBUTION_PLOTS
from comparison_plots import MENU as COMPARISON_PLOTS, BUILDERS as COMPARISON_BUILDERS
from worksheet_core import import_limits
from worksheet_core.csv_import import csv_sample, detect_csv, preview_csv, read_csv, read_worksheet_csv
from worksheet_core.snapshot import snapshot_id
from worksheet_core.table_export import atomic_output, save_frame
from worksheet_io import _read_excel, read_project_file, unique_sheet_name, valid_sheet_name, write_project_file


class CsvEncodingError(ValueError):
    """完整读取失败，界面可重新检测编码并要求用户确认。"""


def wire_cell(value):
    """保留浏览器无法精确表示的整数；其余非 JSON 单元格使用文本。"""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, Integral):
        # Convert before abs(): abs(np.int64(-2**63)) overflows and stays
        # negative, which would leak an unsafe integer into JavaScript.
        number = int(value)
        return number if -2**53 < number < 2**53 else str(number)
    if isinstance(value, Real):
        return float(value) if math.isfinite(value) else None
    return str(value)


def _index_label(label):
    """Text for a row label without float conversion of integer levels."""
    if isinstance(label, tuple):
        return ', '.join(_index_label(item) for item in label)
    if label is None or label is pd.NA or label is pd.NaT:
        return 'NaN'
    if isinstance(label, Integral):
        return str(int(label))
    return str(label)


def _index_labels(index, start, stop):
    """Labels for a row window, reading MultiIndex levels by code.

    Slicing a MultiIndex can upcast an int64 level containing missing codes to
    float; reading the declared levels keeps large identifiers exact.
    """
    if not isinstance(index, pd.MultiIndex):
        return [_index_label(label) for label in index[start:stop]]
    codes = [code[start:stop] for code in index.codes]
    return [', '.join(_index_label(index.levels[level][code])
                      if code >= 0 else 'NaN'
                      for level, code in enumerate(row))
            for row in zip(*codes)]


def wire_result(value):
    if isinstance(value, dict):
        return {str(key): wire_result(item) for key, item in value.items()}
    if isinstance(value, (pd.DataFrame, pd.Series)):
        return wire_result(value.to_dict())
    if isinstance(value, np.ndarray):
        return wire_result(value.tolist())
    if isinstance(value, (list, tuple)):
        return [wire_result(item) for item in value]
    return wire_cell(value)


def multi_chart_kinds(method):
    spec = analysis_catalog().get(method)
    if spec is None:
        return ()
    from project_results import MULTI_CHART_METHODS
    if method not in MULTI_CHART_METHODS:
        return ()
    field = next((item for item in spec.get('parameters', []) if item.get('id') == 'chart'), None)
    if field is None:
        return ()
    return tuple(kind for kind in field.get('choices', []) if kind not in ('无', 'auto'))


def analysis_catalog():
    from web_advanced_spc import ANALYSES as advanced_spc
    from web_basic_plots import ANALYSES as plots
    from web_capability_analyses import ANALYSES as capability
    from web_control_charts import ANALYSES as control_charts
    from web_mixture import MIXTURE_FIT, MIXTURE_OPTIMIZATION, MIXTURE_PLOT, MIXTURE_PREDICTION
    from web_taguchi import (TAGUCHI_BEST, TAGUCHI_DYNAMIC, TAGUCHI_NOISE,
                             TAGUCHI_NOISE_MODEL, TAGUCHI_PREDICTION, TAGUCHI_STATIC)
    from web_doe import (BINARY, BINARY_OPTIMIZATION, BINARY_PREDICTION, CONTINUOUS_RSM,
                         CONTINUOUS_RSM_OPTIMIZATION, CONTINUOUS_RSM_PREDICTION, DEFINITIVE_SCREENING,
                         CUSTOM_FACTORIAL, CUSTOM_SCREENING, DESIGN_EVALUATION, DSD_SELECTION, GENERAL,
                         OVERLAY, PLACKETT_BURMAN, SPLIT_PLOT, TWO_LEVEL)
    from web_doe import POWER
    from web_doe_variability import VARIABILITY
    from web_describe import ANALYSES as descriptive
    from web_distributions import ANALYSES as distributions
    from web_hypothesis_analyses import ANALYSES as inference
    from web_cluster import KMEANS, OBSERVATIONS, VARIABLES
    from web_multivariate import CA, DISCRIMINANT, DISCRIMINANT_PREDICTION, FACTOR, MCA
    from web_pca import PCA, PCA_EXPLORATION, PCA_PROJECTION
    from web_quality_analyses import ANALYSES as quality
    from web_regression import ANALYSES as regression
    from web_stat_plots import ANALYSES as stat_plots
    from web_rank_analyses import ANALYSES as ranks
    from web_time_series import ANALYSES as time_series

    charts = {method: dict(spec, menu='plot') for method, spec in {**distributions, **plots, **stat_plots}.items()
              if method != 'fit_distributions'}
    return {**descriptive, 'fit_distributions': distributions['fit_distributions'],
             **inference, **ranks, **quality, **capability, **time_series,
             **control_charts, **advanced_spc, **regression, **charts, 'pca': PCA, 'pca_projection': PCA_PROJECTION,
            'pca_explore': PCA_EXPLORATION, 'cluster_observations': OBSERVATIONS,
            'cluster_variables': VARIABLES, 'kmeans': KMEANS,
            'factor_analysis': FACTOR, 'correspondence': CA, 'multiple_correspondence': MCA,
            'discriminant_analysis': DISCRIMINANT, 'discriminant_prediction': DISCRIMINANT_PREDICTION,
            'doe_two_level': TWO_LEVEL, 'doe_general_factorial': GENERAL, 'doe_plackett_burman': PLACKETT_BURMAN,
            'doe_custom_factorial': CUSTOM_FACTORIAL, 'doe_custom_screening': CUSTOM_SCREENING,
            'doe_definitive_screening': DEFINITIVE_SCREENING, 'doe_dsd_selection': DSD_SELECTION,
            'doe_binary': BINARY, 'doe_binary_prediction': BINARY_PREDICTION,
            'doe_binary_optimization': BINARY_OPTIMIZATION, 'doe_continuous_rsm': CONTINUOUS_RSM,
            'doe_continuous_rsm_prediction': CONTINUOUS_RSM_PREDICTION,
            'doe_continuous_rsm_optimization': CONTINUOUS_RSM_OPTIMIZATION, 'doe_split_plot': SPLIT_PLOT,
            'doe_overlay_contours': OVERLAY,
            'doe_variability': VARIABILITY,
            'doe_power': POWER, 'doe_evaluate_design': DESIGN_EVALUATION,
            'doe_taguchi_static': TAGUCHI_STATIC, 'doe_taguchi_dynamic': TAGUCHI_DYNAMIC,
            'doe_taguchi_noise': TAGUCHI_NOISE, 'doe_taguchi_noise_model': TAGUCHI_NOISE_MODEL,
            'doe_taguchi_best': TAGUCHI_BEST, 'doe_taguchi_prediction': TAGUCHI_PREDICTION,
            'doe_mixture_fit': MIXTURE_FIT, 'doe_mixture_prediction': MIXTURE_PREDICTION,
            'doe_mixture_optimization': MIXTURE_OPTIMIZATION, 'doe_mixture_plot': MIXTURE_PLOT}


def analysis_options():
    return [dict(id=method, **{key: value for key, value in options.items() if not callable(value)})
            for method, options in analysis_catalog().items()]


def report_data(block, limit=None):
    from stat_table import StatTable

    if isinstance(block, StatTable):
        return dict(kind='table', title=block.title, headers=block.headers,
                    rows=[[wire_cell(cell) for cell in row] for row in block.values[:limit]],
                    display=block.display[:limit], total_rows=len(block.display))
    return dict(kind='text', text=str(block))


class Workspace:
    """每个实例持有独立数据集。调用方按顺序提交工作区操作。"""

    def __init__(self):
        self._project = {'meta': {}}
        self._pca_model = None
        self._pca_source = None
        self._pca_views = {}
        self._gallery_context = {}
        self._rsm_optimization_view = None
        self._binary_rsm_fit = None
        self._discriminant = None
        self._views = {}
        self._find_cache = None
        self._undo = {}
        self._redo = {}
        self._rotatable_plot = None
        self._pickable_plot = None
        self._regression_fit = None
        self._mca_details = None
        self._time_series_result = None

    def _frames(self):
        return {name: record['table'] for name, record in self._project.items() if name != 'meta'}

    def _frame(self, name):
        if name == 'meta' or name not in self._project:
            raise ValueError(f'找不到工作表：{name}')
        return self._views[name][0] if name in self._views else self._project[name]['table']

    def list_datasets(self):
        return [dict(name=name, rows=len(self._frame(name)), columns=len(frame.columns), filtered=name in self._views)
                for name, frame in self._frames().items()]

    def design_analysis_method(self, name, entry):
        from doe_binary_analysis import BINARY_FAMILIES

        self._frame(name)
        metadata = self._project[name]['meta'].get('doe') or {}
        kind = metadata.get('design', {}).get('design_type')
        if entry == 'taguchi' and kind == 'taguchi':
            return 'doe_taguchi_dynamic' if metadata['design']['taguchi']['kind'] == 'dynamic' else 'doe_taguchi_static'
        if entry in BINARY_FAMILIES and kind in BINARY_FAMILIES[entry]:
            return 'doe_binary'
        if entry == 'continuous_screening' and kind == 'definitive_screening':
            return 'doe_definitive_screening'
        if entry == 'continuous':
            method = {
                'two_level_full': 'doe_two_level', 'two_level_fractional': 'doe_two_level',
                'general_full_factorial': 'doe_general_factorial', 'plackett_burman': 'doe_plackett_burman',
                'central_composite': 'doe_continuous_rsm', 'box_behnken': 'doe_continuous_rsm',
                'split_plot': 'doe_split_plot', 'custom_factorial': 'doe_custom_factorial',
                'custom_screening': 'doe_custom_screening', 'custom_rsm': 'doe_continuous_rsm',
            }.get(kind)
            if method is not None:
                return method
        raise ValueError('请从当前工作表设计类型对应的分析入口打开。')

    def schema(self, name):
        frame = self._frame(name)
        return [dict(name=str(label), dtype=str(dtype))
                for label, dtype in zip(frame.columns, frame.dtypes)]

    def display_settings(self, name):
        frame = self._frame(name)
        widths = self._project[name]['meta'].get('columnwidths', {})
        return dict(column_widths={str(label): widths[str(label)] for label in frame.columns
                                   if str(label) in widths})

    def set_column_widths(self, name, widths):
        frame = self._frame(name)
        if not isinstance(widths, dict):
            raise ValueError('列宽设置必须为列名与宽度的映射。')
        labels = {str(label) for label in frame.columns}
        if set(widths) - labels:
            raise ValueError('列宽设置包含当前工作表不存在的列。')
        for width in widths.values():
            if (isinstance(width, bool) or not isinstance(width, Real)
                    or not math.isfinite(width) or not 1 <= width <= 10000):
                raise ValueError('列宽必须介于 1 和 10000 之间。')
        meta = self._project[name]['meta']
        meta['minijmp'] = 1
        stored = meta.setdefault('columnwidths', {})
        stored.update({column: int(width) for column, width in widths.items()})
        return self.display_settings(name)

    def page(self, name, offset=0, limit=100, column_offset=0, column_limit=40):
        if min(offset, column_offset) < 0 or not (1 <= limit <= 500 and 1 <= column_limit <= 100):
            raise ValueError('分页参数超出范围')
        frame = self._frame(name).iloc[offset:offset + limit, column_offset:column_offset + column_limit]
        return [[wire_cell(cell) for cell in row]
                for row in frame.itertuples(index=False, name=None)]

    def cause_columns_csv(self, name, columns):
        from web_quality_analyses import cause_columns_csv

        return cause_columns_csv(self._frame(name), columns)

    def grid_page(self, name, row, rows, column, columns, search=None):
        cells = self.page(name, row, rows, column, columns)
        frame = self._frame(name)
        meta = self._project[name]['meta']
        alignments = meta.get('column_alignment', {})
        result = {'cells': cells, 'colors': [], 'alignments': [
            alignments.get(label, '') for label in frame.columns[column:column + columns]
        ] if alignments else [],
            'index_name': ' / '.join(str(label) for label in frame.index.names if label is not None),
            'index_labels': _index_labels(frame.index, row, row + len(cells))
            if self._show_index(meta) else None}
        if search and search['query'].replace(' ', ''):
            from worksheet_editing import exact_cell_matches

            block = frame.iloc[row:row + rows, column:column + columns]
            result['matches'] = exact_cell_matches(block, search['query'], search['caseSensitive']).to_numpy().tolist()
        colors = meta.get('cell_colors', {})
        if not colors:
            return result
        positions = (self._views[name][1][row:row + len(cells)] if name in self._views
                     else range(row, row + len(cells)))
        result['colors'] = [
            [colors.get((int(position), column + offset), '') for offset in range(len(line))]
            for position, line in zip(positions, cells)
        ]
        return result

    def worksheet_index(self, name, operation, value=None):
        self._frame(name)
        if operation == 'toggle':
            record = self._project[name]
            meta = record['meta']
            self._project[name] = {**record, 'meta': {**meta, 'show_index': not self._show_index(meta)}}
            return
        record = self._editable_record(name)
        frame = record['table']
        rows = columns = None
        if operation == 'sort':
            order = pd.Series(np.arange(len(frame)), index=frame.index).sort_index(kind='stable')
            rows = order.to_numpy()
            updated = frame.iloc[rows].reset_index(drop=True)
        elif operation == 'reset':
            if not isinstance(value, bool):
                raise ValueError('请选择是否保留原索引列。')
            updated = frame.reset_index(drop=value) if value else self._index_as_columns(frame)
            rows = range(len(frame))
            if not value:
                columns = (*([-1] * frame.index.nlevels), *range(frame.shape[1]))
        elif operation == 'copy':
            from worksheet_columns import verifyNewColName

            label = verifyNewColName(frame.index.name if frame.index.name is not None else 'index',
                                     frame.columns)
            updated = frame.copy(deep=False)
            updated[label] = self._index_values(frame.index)
        elif operation == 'rename':
            if not isinstance(value, str) or not value.strip():
                raise ValueError('索引名称不能为空。')
            if frame.index.nlevels != 1:
                raise ValueError('多层索引不能作为单一索引重命名。')
            updated = frame.rename_axis(value.strip())
        else:
            raise ValueError('请选择有效的索引操作。')
        self._save_cell_edit(name, record, updated, color_rows=rows, color_columns=columns)

    @staticmethod
    def _index_values(index):
        """Index scalars read by level code, avoiding float conversion."""
        if not isinstance(index, pd.MultiIndex):
            return index
        codes = list(zip(*index.codes))

        def scalar(value):
            # numpy scalars stringify as "np.int64(...)" in tuple columns.
            return value.item() if isinstance(value, np.generic) else value

        values = [tuple(scalar(index.levels[level][code]) if code >= 0 else None
                        for level, code in enumerate(row)) for row in codes]
        # Build an object Index directly: pandas otherwise turns a tuple list
        # into a MultiIndex (or fills missing tuples with NaN and upcasts ints).
        result = np.empty(len(values), dtype=object)
        result[:] = values
        return pd.Index(result)

    @classmethod
    def _index_as_columns(cls, frame):
        """reset_index that keeps large integer index levels exact."""
        index = frame.index
        if not isinstance(index, pd.MultiIndex):
            return frame.reset_index()
        updated = frame.reset_index(drop=True)
        names = [name if name is not None else f'level_{position}'
                 for position, name in enumerate(index.names)]
        for position, (name, level, code) in enumerate(zip(names, index.levels, index.codes)):
            dtype = level.dtype
            if isinstance(level, pd.DatetimeIndex):
                column = pd.Series(level.take(code, allow_fill=True, fill_value=pd.NaT),
                                   index=updated.index)
            elif pd.api.types.is_integer_dtype(dtype):
                values = [level[item] if item >= 0 else None for item in code]
                nullable = ('UInt' if dtype.kind == 'u' else 'Int') + str(dtype.itemsize * 8)
                column = pd.Series(pd.array(values, dtype=nullable), index=updated.index)
            elif pd.api.types.is_float_dtype(dtype):
                # Keep a numeric float level numeric: stringifying it would make
                # a later sort lexicographic (10.5 before 2.5).
                nullable = 'Float' + str(dtype.itemsize * 8)
                column = pd.Series(pd.array([level[item] if item >= 0 else None for item in code],
                                            dtype=nullable), index=updated.index)
            elif pd.api.types.is_bool_dtype(dtype):
                column = pd.Series(pd.array([level[item] if item >= 0 else None for item in code],
                                            dtype='boolean'), index=updated.index)
            else:
                # Native expansion keeps category order, durations and their
                # missing markers; string conversion changes downstream sorts.
                column = pd.Series(index.get_level_values(position).array, index=updated.index)
            updated.insert(position, name, column)
        return updated

    @staticmethod
    def _show_index(meta):
        return meta.get('show_index', meta.get('options', {}).get('showindex', False))

    def format_cells(self, name, row, column, height, width, mode, color=None):
        import re

        record = self._unfiltered_record(name)
        frame = record['table']
        previous = record['meta']
        meta = dict(previous)
        colors = dict(previous.get('cell_colors', {}))
        alignments = dict(previous.get('column_alignment', {}))
        if mode == 'clear':
            if previous.get('columnwidths'):
                meta['columnwidths'] = {}
            if self._show_index(previous):
                meta['show_index'] = False
            colors.clear()
            alignments.clear()
        else:
            self._check_cell_range(frame, row, column, height, width)
            if mode == 'color':
                if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                    raise ValueError('请选择有效的单元格颜色。')
                colors.update({(r, c): color for r in range(row, row + height)
                               for c in range(column, column + width)})
            elif mode == 'values':
                from worksheet_core.cell_colors import colors_by_value

                for c in range(column, column + width):
                    values = colors_by_value(frame.iloc[row:row + height, c], color)
                    colors.update({(r, c): value for r, value in enumerate(values, row)})
            elif mode == 'align':
                if color not in ('left', 'center', 'right'):
                    raise ValueError('请选择有效的列对齐方式。')
                alignments.update(dict.fromkeys(frame.columns[column:column + width], color))
            else:
                raise ValueError('请选择有效的格式操作。')
        if (colors == previous.get('cell_colors', {}) and alignments == previous.get('column_alignment', {})
                and meta == previous):
            return False
        meta.update(cell_colors=colors, column_alignment=alignments)
        self._replace_frame(name, record, frame, meta)
        return True

    def _add(self, frames):
        combined = self._frames()
        added = []
        for name, frame in frames.items():
            name = unique_sheet_name(name, combined)
            combined[name] = frame
            added.append(name)
        import_limits.check_frames(combined)
        self._project.update({name: {'table': combined[name], 'meta': {}} for name in added})
        return added

    def new_dataset(self, name='工作表'):
        frame = pd.DataFrame(index=range(20), columns=list('abcde'))
        return self._add({name: frame})[0]

    def create_two_level_design(self, factors, responses, seed=0, replicates=1, center_points=0, generators=(),
                                block_replicates=False, confounded='', *, preview=False):
        from web_doe import create_two_level

        frame, metadata = create_two_level(factors, responses, seed, replicates, center_points, generators,
                                           block_replicates, confounded)
        if preview:
            from doe_core import DesignSpec
            from doe_factorial import confounded_block_effects

            design = metadata['design']
            relations = design.get('defining_relations', [])
            effects = confounded_block_effects(DesignSpec.from_dict(design)) if confounded.strip() else ()
            return wire_result(dict(rows=len(frame), alpha=None, axial=[], blocks=design.get('block_count'),
                                    points={}, columns=list(frame.columns), sample=frame.head(12).to_numpy().tolist(),
                                    resolution=min((len(item.split('=', 1)[1].lstrip('-')) for item in relations),
                                                   default=None),
                                    relations=relations[:6], aliases=design.get('aliases', [])[:6],
                                    confounded_effects=[''.join(term) for term in effects]))
        return self._add_design(frame, metadata)

    def create_general_factorial_design(self, factors, responses, seed=0, replicates=1, block_replicates=False,
                                        *, preview=False):
        from web_doe import create_general

        design = create_general(factors, responses, seed, replicates, block_replicates)
        return self._factorial_preview(*design) if preview else self._add_design(*design)

    @staticmethod
    def _factorial_preview(frame, metadata):
        design = metadata['design']
        point_column = metadata['column_map'].get('point_type')
        points = frame[point_column].value_counts().to_dict() if point_column in frame else {}
        return wire_result(dict(rows=len(frame), alpha=None, axial=[], blocks=design.get('block_count'),
                                points=points, columns=list(frame.columns), sample=frame.head(100).to_numpy().tolist()))

    def _add_design(self, frame, metadata, name='DOE'):
        name, = self._add({name: frame})
        self._project[name]['meta']['doe'] = metadata
        return name

    def define_custom_design(self, name, design_type, factors, response, columns,
                             design_id=None, model_terms=(), *, preview=False):
        from doe_core import FactorSpec
        from doe_custom import define_custom

        frame = self._unfiltered_record(name)['table']

        def label(value):
            matches = [column for column in frame.columns if str(column) == value]
            if len(matches) != 1:
                raise ValueError(f'找不到唯一的列：{value}')
            return matches[0]

        required = ('run_id', 'standard_order', 'run_order', 'point_type', 'replicate')
        mapping = {key: label(columns.get(key)) for key in required}
        mapping['block'] = label(columns['block']) if columns.get('block') else None
        mapping['responses'] = {response: label(response)}
        mapping['factors'] = {
            factor['factor_id']: label(factor['column']) for factor in factors
        }
        if len(mapping['factors']) != len(factors):
            raise ValueError('因子 ID 必须唯一')
        specs = [FactorSpec(**{key: value for key, value in factor.items() if key != 'column'})
                 for factor in factors]
        if design_type == 'custom_rsm' and not model_terms:
            raise ValueError('自定义响应面设计必须声明模型项')
        result, metadata, summary = define_custom(
            frame, design_type=design_type, factors=specs, responses=(response,),
            column_map=mapping, design_id=design_id, model_terms=model_terms)
        if preview:
            return wire_result(summary)
        return self._add_design(result, metadata, f'{name} 自定义')

    def design_improvement_options(self):
        names = [name for name, record in self._project.items()
                 if name != 'meta' and record['meta'].get('doe', {}).get('design', {}).get('design_type')
                 in ('custom_factorial', 'custom_rsm')]
        return names

    def design_improvement_inputs(self, name):
        from doe_core import restore_design_result

        record = self._unfiltered_record(name)
        metadata = deepcopy(record['meta'].get('doe'))
        if not metadata:
            raise ValueError('请选择自定义因子或响应面设计。')
        design = restore_design_result(record['table'], metadata)
        if design.spec.design_type not in ('custom_factorial', 'custom_rsm'):
            raise ValueError('Improve 只支持自定义因子或响应面设计。')
        protected = lambda run: any(value is not None for values in (run.responses, run.measured_levels) for value in values.values())
        return wire_result(dict(
            parent_design_id=design.spec.design_id,
            runs=[dict(id=run.run_id, protected=protected(run)) for run in design.runs],
            candidates=[dict(id=run.run_id, protected=protected(run)) for run in design.runs],
        ))

    def improve_design(self, parent, candidate, locked_run_ids, replaceable_run_ids,
                       candidate_run_ids, *, seed=0, evaluation_budget=200_000, preview=False):
        from doe_augment import improve_fixed_size

        parent_record, candidate_record = self._unfiltered_record(parent), self._unfiltered_record(candidate)
        parent_meta, candidate_meta = parent_record['meta'].get('doe'), candidate_record['meta'].get('doe')
        if not parent_meta or not candidate_meta:
            raise ValueError('父设计和候选设计都必须具有 DOE 元数据。')
        frame, metadata, summary = improve_fixed_size(
            parent_record['table'], parent_meta, candidate_record['table'], candidate_meta,
            locked_run_ids, replaceable_run_ids, candidate_run_ids,
            seed=seed, evaluation_budget=evaluation_budget)
        if preview:
            return wire_result(summary)
        return self._add_design(frame, metadata, f'{parent} Improve')

    def select_optimal_design(self, name, count, criterion='d_optimal', seed=1,
                              model_terms=(), *, preview=False):
        from doe_core import restore_design_result
        from doe_optimal_design import optimal_from_candidates

        record = self._unfiltered_record(name)
        frame, metadata = record['table'], record['meta'].get('doe')
        if not metadata:
            raise ValueError('候选工作表必须先定义为自定义设计。')
        spec = restore_design_result(frame, metadata).spec
        selected, updated, summary = optimal_from_candidates(
            frame, design_type=spec.design_type, factors=spec.factors, responses=spec.response_names,
            column_map=metadata['column_map'], count=count, model_terms=model_terms or spec.model_terms,
            criterion=criterion, seed=seed, block_count=spec.block_count)
        if preview:
            return wire_result(dict(summary=summary, columns=list(selected.columns),
                                    sample=selected.head(12).to_numpy().tolist()))
        return self._add_design(selected, updated, f'{name} 最优')

    def design_augmentation_options(self, name):
        from doe_core import restore_design_result

        record = self._unfiltered_record(name)
        metadata = record['meta'].get('doe')
        if not metadata:
            raise ValueError('请选择具有设计元数据的 DOE 工作表。')
        spec = restore_design_result(record['table'], metadata).spec
        if spec.design_type in ('mixture', 'split_plot') or spec.foldover_lineage is not None:
            raise ValueError('当前设计不支持通过候选设置增补运行。')
        return wire_result(dict(
            design_type=spec.design_type,
            factors=[dict(id=f.factor_id, name=f.name, low=f.low, levels=list(f.levels)) for f in spec.factors],
        ))

    def augment_design(self, name, candidates, count=1, *, batch_id='AUG1',
                       criterion='d_optimal', point_types=None):
        from doe_augment import augment

        record = self._unfiltered_record(name)
        metadata = record['meta'].get('doe')
        if not metadata:
            raise ValueError('请选择具有设计元数据的 DOE 工作表。')
        frame, updated, _ = augment(record['table'], metadata, candidates, count, batch_id=batch_id,
                                   criterion=criterion, point_types=point_types)
        return self._add_design(frame, updated, f'{name} 增补')

    def foldover_design(self, name, factors=None, *, preview=False):
        from web_doe import fold_design

        record = self._unfiltered_record(name)
        metadata = record['meta'].get('doe')
        if not metadata:
            raise ValueError('请选择试验设计工作表。')
        result = fold_design(record['table'], metadata, factors, preview)
        return wire_result(result) if preview else self._add_design(*result, name=f'{name} Foldover')

    def design_modification_options(self, name):
        from doe_modify import modify_summary

        record = self._unfiltered_record(name)
        metadata = record['meta'].get('doe')
        if metadata is None:
            raise ValueError('请选择试验设计工作表。')
        return wire_result(modify_summary(record['table'], metadata))

    def modify_design(self, name, operation, *, order='standard', seed=None, count=1, preview=False):
        from doe_modify import renumber, reorder, replicate, rerandomize

        record = self._unfiltered_record(name)
        frame = record['table']
        metadata = record['meta'].get('doe')
        if metadata is None:
            raise ValueError('请选择试验设计工作表。')
        if operation == 'reorder':
            updated, design = reorder(frame, metadata, by=order)
            suffix = '重排'
        elif operation == 'rerandomize':
            updated, design = rerandomize(frame, metadata, seed)
            suffix = '重新随机化'
        elif operation == 'renumber':
            updated, design = renumber(frame, metadata)
            suffix = '重编号'
        elif operation == 'replicate':
            updated, design = replicate(frame, metadata, count=count)
            suffix = '增加完整区组' if metadata['design']['design_type'] == 'split_plot' else '完整重复'
        else:
            raise ValueError('无效的设计修改操作。')
        if preview:
            run_id, run_order = (metadata['column_map'][key] for key in ('run_id', 'run_order'))
            source = dict(zip(frame[run_id], frame[run_order]))
            old_runs = updated[run_id].isin(source)
            changed = (updated.loc[old_runs, run_id].map(source) != updated.loc[old_runs, run_order]).sum()
            return wire_result(dict(
                rows=[len(frame), len(updated)], blocks=[metadata['design'].get('block_count'), design['design'].get('block_count')],
                changed=changed, before=frame[[run_id, run_order]].head(6).to_numpy().tolist(),
                after=updated[[run_id, run_order]].head(6).to_numpy().tolist()))
        return self._add_design(updated, design, name=f'{name} {suffix}')

    def create_plackett_burman_design(self, factors, responses, run_count=12, seed=0, replicates=1,
                                     center_points=0, block_replicates=False, *, preview=False):
        from web_doe import create_plackett_burman

        design = create_plackett_burman(factors, responses, run_count, seed, replicates, center_points, block_replicates)
        return self._factorial_preview(*design) if preview else self._add_design(*design)

    def create_definitive_screening_design(self, factors, responses, seed=0, replicates=1, blocks=1,
                                            center_points=0, *, preview=False):
        from web_doe import create_definitive_screening

        design = create_definitive_screening(factors, responses, seed, replicates, blocks, center_points)
        return self._factorial_preview(*design) if preview else self._add_design(*design)

    def create_rsm_design(self, family, factors, responses, *, seed=1, replicates=1, center_points=None,
                          blocks=None, ccd_type='CCF', fraction='full', measured=False, preview=False):
        from doe_rsm_creation import create_rsm_design
        from web_doe import screening_factors

        frame, metadata = create_rsm_design(
            family, screening_factors(factors), responses, seed=seed, replicates=replicates,
            center_points=center_points, blocks=blocks, ccd_type=ccd_type, fraction=fraction, measured=measured)
        if preview:
            from doe_ccd import axial_levels
            from doe_core import DesignSpec

            spec = DesignSpec.from_dict(metadata['design'])
            axial = []
            if spec.ccd_alpha:
                axial = [dict(factor=factor.name, unit=factor.unit, levels=list(axial_levels(factor, spec.ccd_alpha)))
                         for factor in spec.factors if factor.factor_type == 'continuous']
            labels = metadata['column_map']
            return wire_result(dict(rows=len(frame), alpha=spec.ccd_alpha, axial=axial, blocks=spec.block_count,
                                    points=frame[labels['point_type']].value_counts().to_dict(),
                                    columns=list(frame.columns), sample=frame.head(12).to_numpy().tolist()))
        return self._add_design(frame, metadata)

    def create_split_plot_design(self, factors, responses, seed=1, blocks=3, *, preview=False):
        from doe_splitplot import build_split_plot
        from web_doe import screening_factors

        specs = screening_factors(factors)
        frame, metadata = build_split_plot(specs, responses, seed, blocks)
        if preview:
            hard = sum(factor.randomization_role == 'hard_to_change' for factor in specs)
            whole = 1 << hard
            subplots = 1 << (len(specs) - hard)
            return wire_result(dict(rows=len(frame), alpha=None, axial=[], blocks=blocks, points={},
                                    whole_plots=blocks * whole, subplots=subplots,
                                    whole_df=(blocks - 1) * (whole - 1),
                                    subplot_df=whole * (blocks - 1) * (subplots - 1),
                                    columns=list(frame.columns), sample=frame.head(12).to_numpy().tolist()))
        return self._add_design(frame, metadata)

    @staticmethod
    def taguchi_arrays():
        from doe_taguchi_arrays import ARRAYS

        return [dict(id=array.array_id, runs=array.run_count,
                     columns=[dict(number=number, levels=levels)
                              for number, levels in zip(array.column_numbers, array.levels)])
                for array in ARRAYS.values()]

    def create_taguchi_design(self, factors, responses, *, array_id, kind='static', noise_array_id=None,
                              seed=1, replicates=1, preview=False):
        from doe_core import FactorSpec
        from doe_taguchi import build_taguchi
        from doe_taguchi_arrays import ARRAYS

        array = ARRAYS.get(array_id)
        noise = ARRAYS.get(noise_array_id)
        if array is None or (noise_array_id is not None and noise is None):
            raise ValueError('请选择目录中的田口正交表。')
        specs, columns, noise_columns, signal = [], {}, {}, None
        for definition in factors:
            fields = dict(definition)
            role = fields.pop('role')
            number = fields.pop('column', None)
            spec = FactorSpec(low=None, high=None, factor_type='categorical', **fields)
            specs.append(spec)
            if role == 'control':
                columns[spec.factor_id] = array.column_position(number)
            elif role == 'noise' and noise is not None:
                noise_columns[spec.factor_id] = noise.column_position(number)
            elif role == 'signal' and signal is None:
                signal = spec.factor_id
            else:
                raise ValueError('请检查因子角色、噪声表及唯一信号因子。')
        frame, metadata = build_taguchi(specs, responses, array_id=array_id, columns=columns, kind=kind,
                                       noise_array_id=noise_array_id, noise_columns=noise_columns,
                                       signal_factor=signal, seed=seed, replicates=replicates)
        if preview:
            mapping = metadata['column_map']
            return wire_result(dict(rows=len(frame), control_runs=frame[mapping['control_run_id']].nunique(),
                                    columns=list(frame.columns), sample=frame.head(100).to_numpy().tolist()))
        return self._add_design(frame, metadata, name='Taguchi')

    def create_mixture_design(self, components, responses, *, design_type='simplex_lattice', degree=2,
                              process=(), amount=None, constraints='', seed=1, replicates=1, preview=False):
        from doe_mixture import MixtureSpec
        from doe_mixture_constraints import ComponentSpec, VariableSpec, parse_linear_constraints
        from doe_mixture_designs import create_mixture_design

        components = tuple(ComponentSpec(**item) for item in components)
        variables = tuple(VariableSpec(**item) for item in process)
        amounts, settings, levels = (), (), None
        if amount is not None:
            fields = dict(amount)
            fixed = fields.pop('fixed')
            levels = fields.pop('levels', None)
            amounts = (VariableSpec(**fields, role='amount'),)
            amounts[0].to_coded(fixed)
            settings = ((amounts[0].variable_id, fixed),)
        spec = MixtureSpec(
            'MIX', components, tuple(responses), design_type,
            degree if design_type == 'simplex_lattice' else None,
            variables, amounts, settings,
            parse_linear_constraints(constraints, tuple(item.component_id for item in components)),
            seed, construction_version='v2' if levels is not None else 'v1')
        frame, metadata = create_mixture_design(spec, replicates, amount_levels=levels)
        if preview:
            return wire_result(dict(rows=len(frame), counts=frame['点类型'].value_counts().to_dict(),
                                    columns=list(frame.columns), sample=frame.head(100).to_numpy().tolist()))
        name, = self._add({'混料设计': frame})
        self._project[name]['meta'].update(metadata)
        return name

    def _mixture_source(self, name):
        record = self._unfiltered_record(name)
        meta = record['meta']
        if 'mixture' not in meta or 'doe' not in meta:
            raise ValueError('请选择混料设计工作表。')
        return record['table'], meta['mixture'], meta['doe']

    def mixture_design_sources(self):
        return [name for name, record in self._project.items()
                if name != 'meta' and 'mixture' in record['meta']]

    def mixture_design_inputs(self, name):
        from doe_core import restore_design_result
        from doe_mixture import MixtureSpec

        frame, mixture, doe = self._mixture_source(name)
        spec = MixtureSpec.from_dict(mixture['spec'])
        design = restore_design_result(frame, doe)
        return wire_result(dict(
            variables=spec.variable_ids,
            runs=[dict(id=run.run_id, responses={key: value for key, value in run.responses.items() if value is not None},
                       protected=any(value is not None for values in
                                                   (run.responses, run.measured_levels) for value in values.values()))
                  for run in design.runs]))

    def modify_mixture_design(self, candidate, operation, options, *, snapshot=None):
        from doe_augment import augment_mixture
        from doe_mixture_improvement import improve_mixture_design
        from doe_optimal_design import evaluate_mixture_design, select_mixture_optimal

        source = self._mixture_source(candidate)
        parent_name = options.get('parent')
        parent = None
        if operation in ('augment', 'improve'):
            if not parent_name:
                raise ValueError('请选择父设计工作表。')
            if operation == 'improve' and candidate == parent_name:
                raise ValueError('父设计与候选设计必须是不同工作表。')
            parent = self._mixture_source(parent_name)
        expected = snapshot_id(source[0], dict(
            candidate=candidate, mixture=source[1], doe=source[2], operation=operation, options=options,
            parent=snapshot_id(parent[0], list(parent[1:])) if parent else None))
        if snapshot is not None and snapshot != expected:
            raise ValueError('预览参数或来源数据已变化，请重新预览。')
        degree = options.get('degree', 2)
        terms = options.get('terms') or None
        criterion = options.get('criterion', 'd_optimal')
        distance_variables = options.get('distance_variables', [])
        if operation == 'evaluate':
            return wire_result(dict(summary=evaluate_mixture_design(
                *source, criterion=criterion, degree=degree, terms=terms, distance_variables=distance_variables)))
        if operation == 'improve':
            result = improve_mixture_design(
                *parent, *source, options.get('locked_run_ids', []), options.get('replaceable_run_ids', []),
                options.get('candidate_run_ids', []), degree=degree, terms=terms,
                seed=options.get('seed', 0), evaluation_budget=options.get('evaluation_budget', 200000))
            name = '混料改善设计'
        elif operation in ('select', 'augment'):
            args = dict(criterion=criterion, degree=degree, terms=terms, distance_variables=distance_variables,
                        allow_repeats=options.get('allow_repeats', False))
            count = options.get('count', 6)
            if operation == 'select':
                result = select_mixture_optimal(*source, count, **args)
                name = '混料最优设计'
            else:
                result = augment_mixture(*parent, *source, count, **args, batch_id=options.get('batch_id', 'AUG1'))
                name = '混料增补设计'
        else:
            raise ValueError('未知混料设计操作。')
        frame, doe, mixture, model, summary = result
        if snapshot is None:
            sample = frame.tail(summary['added_n']) if operation == 'augment' else frame
            return wire_result(dict(snapshot=expected, summary=summary, rows=len(sample),
                                    columns=list(sample.columns), sample=sample.head(12).to_numpy().tolist()))
        name, = self._add({name: frame})
        self._project[name]['meta'].update(doe=doe, mixture=mixture, mixture_model=model)
        return dict(name=name)

    def design_analysis_options(self, name, family):
        if family == 'variability':
            return self._design_options(name, ('two_level_full', 'two_level_fractional', 'general_full_factorial'))
        if family in ('two_level', 'general_full_factorial'):
            families = ('two_level_full', 'two_level_fractional') if family == 'two_level' else (family,)
            result = self._design_options(name, families)
            design = self._project[name]['meta']['doe']['design']
            result['ss_types'] = (['III'] if design.get('confounded_block_generators')
                                  else ['I'] if design['design_type'] == 'two_level_fractional' else ['I', 'III'])
            result['model_order'] = min(2, len(result['factors']))
            return result
        if family == 'power':
            from doe_core import restore_design_result
            from doe_power import POWER_DESIGNS, power_design_matrix

            result = self._design_options(name, POWER_DESIGNS)
            record = self._unfiltered_record(name)
            frame, metadata = record['table'], record['meta']['doe']
            power_design_matrix(frame, metadata, restore_design_result(frame, metadata))
            return result
        if family in ('mixture', 'mixture_optimization', 'mixture_plot'):
            from doe_mixture import restore_mixture_model

            result = self._design_options(name, ('mixture',))
            record = self._project[name]
            metadata = record['meta']
            spec = metadata['mixture']['spec']
            saved = metadata.get('mixture_model')
            if saved:
                try:
                    response, degree, terms = restore_mixture_model(
                        record['table'], metadata['mixture'], saved, metadata['doe'])
                except ValueError:
                    pass
                else:
                    result['mixture_model'] = dict(response=metadata['doe']['column_map']['responses'][response],
                                                   degree=degree, terms=';'.join(terms))
            if family in ('mixture_optimization', 'mixture_plot'):
                result['mixture_objectives'] = {}
                for response, label in metadata['doe']['column_map']['responses'].items():
                    values = pd.to_numeric(record['table'][label], errors='coerce').dropna()
                    low, high = (float(values.min()), float(values.max())) if len(values) else (0., 1.)
                    if low == high and family == 'mixture_optimization':
                        low, high = low - 1, high + 1
                    result['mixture_objectives'][response] = [low, high]
            components = spec['components']
            if family == 'mixture_plot':
                result['mixture_components'] = [item['component_id'] for item in components]
            defaults = [1 / len(components)] * (len(components) - 1)
            defaults.append(1 - sum(defaults))
            result['prediction_factors'] = [
                dict(id=item['component_id'], name=item['name'], unit=item['unit'], levels=[],
                     low=item['lower'], high=item['upper'], default=value)
                for item, value in zip(components, defaults) if family != 'mixture_optimization'
            ] + [
                dict(id=item['variable_id'], name=item['name'], unit=item['unit'], levels=[],
                     low=item['low'], high=item['high'],
                     default=spec['amount_settings'].get(item['variable_id'], (item['low'] + item['high']) / 2))
                for key in ('process_variables', 'amount_variables') for item in spec[key]
            ]
            return result
        if family in ('binary', 'binary_prediction', 'continuous_rsm', 'continuous_rsm_prediction',
                      'continuous_rsm_optimization', 'overlay_contours'):
            from doe_binary_analysis import BINARY_FAMILIES

            allowed = (BINARY_FAMILIES['rsm'] if family != 'binary'
                       else tuple(kind for kinds in BINARY_FAMILIES.values() for kind in kinds))
            if family == 'continuous_rsm_optimization':
                allowed = allowed - {'custom_rsm'}
            elif family == 'overlay_contours':
                allowed = {'central_composite', 'box_behnken'}
            result = self._design_options(name, allowed)
            if family in ('binary', 'binary_prediction') and len(result['responses']) < 2:
                raise ValueError('请在创建设计时声明事件数和试验数两个响应列。')
            design = self._project[name]['meta']['doe']['design']
            if family != 'binary':
                from doe_core import DesignSpec

                spec = DesignSpec.from_dict(design)
                result['prediction_factors'] = [
                    dict(id=factor.factor_id, name=factor.name, unit=factor.unit,
                         low=wire_cell(factor.low), high=wire_cell(factor.high), levels=[wire_cell(v) for v in factor.levels],
                         default=wire_cell(factor.levels[0] if factor.levels else
                                           0 if family == 'continuous_rsm' else factor.from_coded(0)))
                    for factor in spec.factors]
            if family != 'binary_prediction' and design['design_type'] in BINARY_FAMILIES['rsm']:
                continuous = {factor['factor_id'] for factor in design['factors'] if factor['factor_type'] == 'continuous'}
                result['factors'] = [factor for factor in result['factors'] if factor['id'] in continuous]
            if family == 'overlay_contours':
                record = self._unfiltered_record(name)
                metadata = record['meta']['doe']
                ranges = {}
                for response in design['response_names']:
                    label = metadata['column_map']['responses'][response]
                    values = pd.to_numeric(record['table'][label], errors='coerce').dropna()
                    values = values[np.isfinite(values)]
                    if len(values) and float(values.min()) < float(values.max()):
                        ranges[response] = [float(values.min()), float(values.max())]
                result['overlay_ranges'] = ranges
                result['overlay_responses'] = design['response_names']
                result['overlay_fixed'] = {
                    factor['factor_id']: 0 for factor in design['factors']
                    if factor['factor_type'] == 'continuous'
                }
                result['overlay_categories'] = {
                    factor['factor_id']: factor['levels'][0] for factor in design['factors']
                    if factor['factor_type'] == 'categorical'
                }
            result['design_type'] = design['design_type']
            if family in ('binary', 'binary_prediction'):
                from web_doe import binary_default_order

                default_order = binary_default_order(design['design_type'])
                result['model_order'] = (self._project[name]['meta'].get('binary_analysis_order', default_order)
                                         if family == 'binary_prediction' else default_order)
            return result
        result = self._design_options(name, (family,))
        if family == 'taguchi':
            metadata = self._project[name]['meta']['doe']
            taguchi = metadata['design']['taguchi']
            result['taguchi_kind'] = taguchi['kind']
            saved = metadata.get('analysis')
            if saved and saved['kind'] == taguchi['kind']:
                result['taguchi_analysis'] = {'adjusted': saved['adjusted']}
                if taguchi['kind'] == 'static':
                    result['taguchi_analysis'].update(sn_kind=saved['sn_kind'], ln_sd=saved['ln_sd'])
                else:
                    reference = saved['reference']
                    result['taguchi_analysis']['reference_mode'] = '固定参考点' if reference is not None else '自由截距'
                    if reference is not None:
                        result['taguchi_analysis'].update(signal_reference=reference[0], response_reference=reference[1])
            result['prediction_factors'] = [
                dict(id=factor['factor_id'], name=factor['name'], unit=factor['unit'],
                     levels=factor['levels'], default=factor['levels'][0], low=None, high=None)
                for factor in self._project[name]['meta']['doe']['design']['factors']
                if factor['factor_id'] in taguchi['columns']
            ]
            result['taguchi_interactions'] = [
                [control, noise] for control in taguchi['columns'] for noise in taguchi['noise_columns']
            ]
        return result

    def foldover_options(self, name):
        return self._design_options(name, ('two_level_fractional', 'plackett_burman', 'split_plot'))['factors']

    def _design_options(self, name, families):
        record = self._unfiltered_record(name)
        metadata = record['meta'].get('doe')
        if metadata is None or metadata['design']['design_type'] not in families:
            raise ValueError('请选择与分析类型匹配的试验工作表。')
        return {
            'factors': [{'id': factor['factor_id'], 'name': factor['name']}
                        for factor in metadata['design']['factors']],
            'responses': [metadata['column_map']['responses'][response]
                          for response in metadata['design']['response_names']],
        }

    def time_processing_options(self, name):
        from industrial_filter import DEFAULT_PARAMS, METHOD_LABELS, METHODS
        from industrial_time import AGGREGATIONS, PRESET_RULES, detect_time_column

        frame = self._frame(name)
        candidate = detect_time_column(frame)
        return dict(time_column=None if candidate is None or not frame.columns.is_unique
                    else int(frame.columns.get_loc(candidate)),
                    rules=list(PRESET_RULES), aggregations=list(AGGREGATIONS),
                    methods=[dict(id=method, label=METHOD_LABELS[method], defaults=DEFAULT_PARAMS[method])
                             for method in METHODS])

    def inspect_time_column(self, name, column, anomalies=False):
        from industrial_time import inspect_time, numeric_like_frame, timestamps

        frame = self._frame(name)
        label = self._series(name, column).name if column is not None else None
        index = timestamps(frame, label, keep_utc=anomalies)
        candidates = frame.loc[index.notna()].drop(columns=[] if label is None else [label])
        if anomalies:
            from industrial_anomalies import anomaly_measurements

            numeric = anomaly_measurements(candidates)
        else:
            numeric = numeric_like_frame(candidates)
        return dict(messages=inspect_time(index),
                    numeric_columns=[int(frame.columns.get_loc(item)) for item in numeric.columns])

    def time_anomalies(self, name, column, variable, options, preview_token=None):
        """预览不写入。提交时重新核对输入快照、规则及输出列名。"""
        from industrial_anomalies import detect_anomalies
        from worksheet_columns import verifyNewColName

        record = self._editable_record(name)
        frame = record['table']
        columns = [variable] if column is None else [column, variable]
        if any(type(i) is not int for i in columns):
            raise ValueError('请选择时间和测量列。')
        label = self._series(name, variable).name
        clock = self._series(name, column).name if column is not None else None
        result = detect_anomalies(frame, clock, label, options)
        names = [verifyNewColName(f'{label}_异常标记', frame.columns)]
        if result.cleaned is not None:
            names.append(verifyNewColName(f'{label}_处理后', frame.columns))
        # 日期索引的原始刻度可完全相同，单位变化却会改变持续时长和插值资格。
        token = snapshot_id(frame.iloc[:, columns], dict(sheet=name, columns=columns,
                                                         time_dtype=str(result.time.dtype),
                                                         options=options, outputs=names))
        utc = result.time.tz is not None
        flagged = int(result.flags.sum())
        missing = int(np.isnan(result.raw).sum())
        summary = f'共 {len(frame)} 行，可疑 {flagged} 行，缺失或无效 {missing} 行。'
        if preview_token is None:
            from industrial_time_plot import preview_time_anomalies
            from matplotlib.figure import Figure
            from project_results import figure_png

            figure = Figure(figsize=(8, 4.5), layout='constrained')
            preview_time_anomalies(figure, result)
            sample = [dict(row=int(i + 1), time=str(result.time[i].tz_localize(None)) + (' UTC' if utc else ''),
                           raw=wire_cell(result.raw[i]),
                           marker=result.markers[i],
                           value=wire_cell(result.cleaned[i]) if result.cleaned is not None else None)
                      for i in np.flatnonzero(result.flags)[:8]]
            return dict(token=token, summary=summary, outputs=names, sample=sample, utc=utc,
                        flagged=flagged, filled=result.filled, png=b64encode(figure_png(figure)).decode('ascii'))
        if preview_token != token:
            raise ValueError('工作表或参数已更改，请重新预览。')

        updated = frame.copy(deep=False)
        updated[names[0]] = result.markers
        if result.cleaned is not None:
            updated[names[1]] = result.cleaned
        basis = '时间（已转 UTC）' if utc else '时间'
        blocks = [f'{basis}：{clock if column is not None else "工作表索引"}；测量列：{label}。',
                  summary, *result.rules, f'写入新列：{"、".join(names)}。',
                  '基于相邻观测推断，缺失断开。稀疏采样或真实工况变化也可能触发标记，请核实。']
        self._replace_frame(name, record, updated)
        self._record_result(name, 'time_anomalies', columns, blocks, parameters=options)
        return dict(name=name, outputs=names, summary=summary)

    def _process_time(self, name, column, rule, aggregation, filters):
        from industrial_filter import DEFAULT_PARAMS
        from industrial_time import AGGREGATIONS, ProcessConfig, VariableConfig, process_data

        if aggregation not in AGGREGATIONS:
            raise ValueError('未知重采样聚合方式。')
        time_column = self._series(name, column).name if column is not None else None
        variables = {}
        for item in filters:
            method = item['method']
            label = self._series(name, item['column']).name
            params = item.get('parameters', {})
            if method not in DEFAULT_PARAMS or params.keys() - DEFAULT_PARAMS[method].keys():
                raise ValueError('未知的滤波方法或参数。')
            if label == time_column or label in variables:
                raise ValueError('请为各测量列分别指定一个滤波方法。')
            variables[label] = VariableConfig(True, method, params)
        return process_data(self._frame(name), time_column, ProcessConfig(rule, variables, aggregation))

    def preview_time_processing(self, name, column, rule, aggregation, filters, variable=None):
        result = self._process_time(name, column, rule, aggregation, filters)
        image = None
        if variable is not None:
            from industrial_time_plot import preview_processed_time
            from matplotlib.figure import Figure
            from project_results import figure_png

            label = self._series(name, variable).name
            if label not in result.frame and label not in result.pairs:
                raise ValueError('所选变量未进入处理结果。')
            figure = Figure(figsize=(10, 5), layout='constrained')
            preview_processed_time(figure, result, label)
            image = b64encode(figure_png(figure)).decode('ascii')
        return dict(messages=result.messages, png=image)

    def process_time_dataset(self, name, column, rule='', aggregation='mean', filters=()):
        result = self._process_time(name, column, rule, aggregation, filters)
        output, = self._add({name[:67] + ' 时序': result.frame})
        return dict(name=output, messages=result.messages)

    def export_time_processing(self, name, column, filename, rule='', aggregation='mean', filters=()):
        if Path(filename).suffix.lower() not in {'.csv', '.xlsx'}:
            raise ValueError('请选择 CSV 或 XLSX 文件。')
        result = self._process_time(name, column, rule, aggregation, filters)
        with atomic_output(filename) as temporary:
            save_frame(result.frame, temporary, index=False)
        return result.messages

    def duplicate_dataset(self, name):
        self._frame(name)
        record = self._project[name]
        target, = self._add({f'{name} 副本': record['table'].copy(deep=False)})
        self._project[target]['meta'] = deepcopy(record['meta'])
        return target

    def preview_promoted_headers(self, name):
        """Preview the same typed labels as promotion, without writing to the sheet."""
        from worksheet_columns import promote_first_row

        frame = self._editable_record(name)['table'].iloc[:1]
        proposed = promote_first_row(frame).columns
        return {'total': len(proposed), 'columns': [
            {'current': str(frame.columns[i]),
             'value': None if pd.isna(frame.iat[0, i]) else str(frame.iat[0, i]),
             'proposed': str(label)}
            for i, label in enumerate(proposed[:12])
        ]}

    def calculate_worksheet(self, name, action, *, columns=(), distribution='normal',
                            parameters=('0', '1'), count=10, seed=None, replace=False,
                            operation='density', constant=0.0, output_column='概率分布结果',
                            current_sheet=False, keys=(), ascending=(),
                            pattern='', replacement='', prefix='', case='keep'):
        from worksheet_calculation_core import (
            DISTRIBUTIONS, append_probability_column, distribution_parameters, distribution_values,
            probability_input, random_values, sample_rows, unstack_columns,
        )

        if isinstance(seed, str):
            seed = int(seed)
        frame = self._frame(name)
        for column in columns:
            self._series(name, column)
        if action in ('sort_all', 'sort_selected'):
            if action == 'sort_selected' and not columns:
                raise ValueError('请至少选择一列。')
            self.sort_dataset_by(name, keys, ascending, selected=columns if action == 'sort_selected' else ())
            return name
        if action == 'convert_headers':
            from worksheet_columns import convert_column_names

            record = self._editable_record(name)
            updated = convert_column_names(frame, pattern, replacement, prefix, case)
            self._save_cell_edit(name, record, updated, dict(zip(frame.columns, updated.columns)))
            return name
        if action in ('split_column', 'stack_columns', 'promote_headers'):
            from worksheet_columns import promote_first_row, split_data_column, stack_data_columns

            record = self._editable_record(name)
            mapping = None
            if action == 'split_column':
                if len(columns) != 2:
                    raise ValueError('请选择数据列和分组列。')
                updated = split_data_column(frame, *columns)
            elif action == 'stack_columns':
                updated = stack_data_columns(frame, columns)
            else:
                updated = promote_first_row(frame)
                mapping = dict(zip(frame.columns, updated.columns))
            self._save_cell_edit(name, record, updated, mapping)
            return name
        if action == 'unstack':
            if len(columns) != 2 or columns[0] == columns[1]:
                raise ValueError('请选择不同的数据列和分组列。')
            result = unstack_columns(*(frame.iloc[:, column] for column in columns))
            title = '逆堆叠列'
        elif action == 'sample':
            if not columns:
                raise ValueError('请至少选择一列。')
            result = sample_rows(frame.iloc[:, list(columns)], count, seed, replace)
            title = '从列随机抽样'
        elif action == 'random':
            params = distribution_parameters(distribution, parameters)
            label = next(label for label, spec in DISTRIBUTIONS.items() if spec[0] == distribution)
            result = pd.DataFrame({label: random_values(distribution, params, count, seed)})
            title = '生成随机数据'
        elif action == 'probability':
            output_column = output_column.strip()
            if not output_column or len(columns) > 1:
                raise ValueError('请输入结果列名，并选择常数或单个输入列。')
            params = distribution_parameters(distribution, parameters)
            source = frame.iloc[:, columns[0]] if columns else constant
            values = distribution_values(distribution, params, operation, probability_input(source))
            if current_sheet:
                record = self._editable_record(name)
                updated = append_probability_column(record['table'], output_column, values, broadcast=not columns)
                self._save_cell_edit(name, record, updated)
                return name
            result = pd.DataFrame({output_column: values})
            title = '概率分布'
        else:
            raise ValueError('请选择工作表计算方式。')
        result.attrs.clear()
        return self._add({title: result})[0]

    def worksheet_quality(self, name):
        from industrial_time import inspect_quality, numeric_like_frame

        frame = self._frame(name)
        return inspect_quality(frame, numeric_like_frame(frame))

    def clean_dataset(self, name, *, subset=(), preview=False, **options):
        from worksheet_columns import clean_worksheet

        record = self._editable_record(name)
        frame, meta = record['table'], record['meta']
        labels = [self._series(name, column).name for column in subset]
        formulas = meta.get('formulas', {})
        updated = clean_worksheet(frame, subset=labels or None, formula_targets=formulas.keys(), **options)
        required = set(formulas) | {source for formula in formulas.values() for source in formula['sources'].values()}
        if required.difference(updated.columns):
            raise ValueError('清洗会删除公式列或公式引用的列，请调整删除条件。')
        if not preview:
            self._save_cell_edit(name, record, updated)
        return dict(rows=len(updated), columns=updated.shape[1])

    def convert_worksheet_columns(self, name, action, columns, *, mode, currency=True,
                                  remove_text=True, fill_empty=False, output_name='', prefix='', bins='', labels='',
                                  separator=',', start=0, end=1, pattern='', replacement='', inplace=None,
                                  date_format='infer', component='day', force=False, reject_invalid_numeric=False):
        from worksheet_columns import categorical_columns, datetime_columns, numeric_column, text_columns

        record = self._editable_record(name)
        frame = record['table']
        for column in columns:
            self._series(name, column)
        if not frame.columns.is_unique or len(set(columns)) != len(columns):
            raise ValueError('列名须唯一，请选择不同的列。')
        if action == 'numeric':
            if reject_invalid_numeric and not columns:
                raise ValueError('请选择要转换的列。')
            updated = frame.copy(deep=False)
            failures = []
            for column in columns or range(frame.shape[1]):
                source = frame.iloc[:, column]
                values = numeric_column(source, mode, currency=currency,
                                        remove_text=remove_text, fill_empty=fill_empty)
                if reject_invalid_numeric:
                    # Compare before/after using the converter's actual parsing rules.
                    lost = source.notna() & values.isna()
                    if lost.any():
                        lost &= source.astype('string').str.strip().ne('').fillna(False)
                        if lost.any():
                            first = int(lost.to_numpy(dtype=bool).argmax())
                            failures.append(f'{source.name}：{int(lost.sum())} 个（首个在第 {first + 1} 行）')
                updated.isetitem(column, values)
            if failures:
                raise ValueError('未修改任何列。以下非空值无法转换为数值：' + '；'.join(failures) + '。请检查原数据或调整选项。')
        elif action == 'categorical' and len(columns) == 1:
            updated = categorical_columns(frame, columns[0], mode, name=output_name,
                                          prefix=prefix, bins=bins, labels=labels)
        elif action == 'string':
            updated = text_columns(frame, columns, mode, separator=separator, start=start, end=end,
                                   pattern=pattern, replacement=replacement, inplace=inplace is not False)
        elif action == 'datetime':
            updated = datetime_columns(frame, columns, mode, date_format=date_format, component=component,
                                       force=force, output_name=output_name, inplace=bool(inplace))
        else:
            raise ValueError('请选择转换方式及所需的列。')
        if any(not frame[label].equals(updated[label]) for label in record['meta'].get('formulas', {})):
            raise ValueError('请通过编辑列公式修改公式列。')
        self._save_cell_edit(name, record, updated)
        return name

    def transform_worksheet(self, name, action, function, *, columns=(), cells=None,
                            constant=1, output_name='', suffix=None, inplace=False,
                            window=2, window_type='', operation='rolling window'):
        from worksheet_transforms import apply_row_function, apply_window, transform_cells

        record = self._editable_record(name)
        frame = record['table']
        for column in columns:
            self._series(name, column)
        if action == 'cells':
            if cells is None:
                updated = transform_cells(frame, function, constant)
            else:
                row, column, height, width = cells
                self._check_cell_range(frame, row, column, height, width)
                updated = transform_cells(frame, function, constant, rows=list(range(row, row + height)),
                                          columns=range(column, column + width))
        elif action == 'row':
            updated = apply_row_function(frame, columns, function, name=output_name,
                                         suffix='_x' if suffix is None else suffix, inplace=inplace)
        elif action == 'window':
            if len(columns) != 1:
                raise ValueError('请选择一列进行窗口计算。')
            updated = apply_window(frame, columns[0], operation, function=function, window=window,
                                   window_type=window_type, suffix='_1' if suffix is None else suffix, inplace=inplace)
        else:
            raise ValueError('请选择计算方式。')
        if any(label in frame and not frame[label].equals(updated[label])
               for label in record['meta'].get('formulas', {})):
            raise ValueError('请通过编辑列公式修改公式列。')
        self._save_cell_edit(name, record, updated)
        return name

    def reshape_dataset(self, name, action, *, rows=(), columns=(), values=(), functions=(),
                        mapped=False, group_index=False, margins=False, variable='var'):
        from worksheet_reshape import aggregate, cross_tab, flatten_result, pivot_table, unpivot, value_counts

        frame = self._frame(name)
        row_labels, column_labels, value_labels = [
            [self._series(name, index).name for index in indices] for indices in (rows, columns, values)
        ]
        if action == 'counts':
            title = '取值计数'
            result = value_counts(frame, column_labels)
            index = True
        elif action == 'aggregate':
            title = '分组聚合'
            result = aggregate(frame, row_labels, value_labels, list(functions),
                               mapped=mapped, group_index=group_index)
            index = group_index
        elif action == 'crosstab':
            title = '交叉表'
            if len(value_labels) > 1:
                raise ValueError('交叉表请选择一个数值列。')
            result = cross_tab(frame, row_labels, column_labels, next(iter(value_labels), None),
                               functions, margins)
            index = True
        elif action == 'pivot':
            title = '透视表'
            if len(row_labels) != 1 or not column_labels:
                raise ValueError('请选择一个索引列及至少一个透视列。')
            pivot_values = value_labels[0] if len(value_labels) == 1 else value_labels or None
            result = pivot_table(frame, row_labels[0], column_labels, pivot_values,
                                 functions[0] if functions else 'mean')
            index = True
        elif action == 'melt':
            title = '逆透视表'
            if len(row_labels) != 1:
                raise ValueError('请选择一个标识列。')
            result = unpivot(frame, row_labels[0], value_labels or None, variable)
            index = False
        else:
            raise ValueError('请选择工作表重整方式。')
        updated = flatten_result(result, show_index=index)
        updated.attrs.clear()
        return self._add({title: updated})[0]

    def subset_dataset(self, name, columns, *, rows=None, conditions=(), match_all=True, exclude=False):
        from worksheet_core.worksheet_selection import subset_row_mask

        frame = self._frame(name)
        for column in columns:
            self._series(name, column)
        if not columns:
            raise ValueError('请至少选择一列。')
        mask = subset_row_mask(frame, rows=rows, conditions=conditions, match_all=match_all, exclude=exclude)
        subset = frame.iloc[mask, columns].copy()
        subset.attrs.clear()
        return self._add({f'{name[:67]} 子集': subset})[0]

    def find_duplicate_rows(self, name, columns=(), *, keep='first', remove=False):
        if keep not in ('first', 'last'):
            raise ValueError('请选择保留首次或末次出现的行。')
        if len(set(columns)) != len(columns):
            raise ValueError('请为查找重复项选择不同的列。')
        record = self._editable_record(name) if remove else None
        frame = self._frame(name)
        if not frame.shape[1]:
            raise ValueError('工作表没有可用于比较的列。')
        labels = [self._series(name, column).name for column in columns]
        repeated = frame.duplicated(subset=labels or None, keep=keep)
        count = int(repeated.sum())
        if not count:
            return dict(name=None, count=0, removed=False)
        duplicates = frame.loc[repeated]
        output, = self._add({name[:67] + ' 重复项': duplicates})
        if remove:
            try:
                self._save_cell_edit(name, record, frame.loc[~repeated], color_rows=np.flatnonzero(~repeated))
            except Exception:
                del self._project[output]
                raise
        return dict(name=output, count=count, removed=remove)

    def split_dataset(self, name, columns):
        from worksheet_core.worksheet_selection import split_worksheet_groups

        frame = self._frame(name)
        for column in columns:
            self._series(name, column)
        groups = split_worksheet_groups(frame, columns, self._project, unique_sheet_name)
        frames = {}
        for _, name, positions in groups:
            subset = frame.iloc[positions].copy()
            subset.attrs.clear()
            frames[name] = subset
        return self._add(frames)

    def merge_datasets(self, left, right, left_columns, right_columns, *, keys=None, how='outer'):
        from worksheet_merge import merge_worksheets

        if left == right:
            raise ValueError('请选择两张不同的工作表。')
        left_frame, right_frame = self._frame(left), self._frame(right)
        cells = sum(frame.size for frame in self._frames().values())
        result, counts = merge_worksheets(left_frame, right_frame, left_columns, right_columns,
                                          keys=keys, how=how, existing_cells=cells)
        return self._add({'合并结果': result})[0], counts

    def combine_datasets(self, left, right, *, method='merge', left_keys=(), right_keys=(),
                         suffixes=('_1', '_2'), how='inner', ignore_index=False,
                         verify_integrity=False, replace_left=False):
        from worksheet_merge import combine_tables

        if left == right:
            raise ValueError('请选择两张不同的工作表。')
        left_frame, right_frame = self._frame(left), self._frame(right)
        record = self._editable_record(left) if replace_left else None
        if method == 'merge' and len(left_keys) != len(right_keys):
            raise ValueError('两侧必须选择相同数量的匹配键。')
        result = combine_tables(
            left_frame, right_frame, method=method, suffixes=tuple(suffixes), how=how,
            left_on=[self._series(left, key).name for key in left_keys] or None,
            right_on=[self._series(right, key).name for key in right_keys] or None,
            ignore_index=ignore_index, verify_integrity=verify_integrity)
        result.attrs.clear()
        if record is not None:
            self._replace_frame(left, record, result, {})
            return left
        return self._add({'合并结果' if method == 'merge' else '拼接结果': result})[0]

    def import_file(self, filename, *, csv_options=None):
        path = Path(filename)
        suffix = path.suffix.lower()
        if suffix in {'.xlsx', '.xls'}:
            return self._add(_read_excel(path, lambda message: None))
        if suffix not in {'.csv', '.tsv', '.txt'}:
            raise ValueError('请选择 CSV、TSV、TXT 或 Excel 文件')
        if csv_options is None:
            options = detect_csv(path)
            if options.pop('confirm'):
                raise ValueError('请明确指定 CSV 的编码、分隔符和表头')
            try:
                frame = read_worksheet_csv(path, options, lambda message: None, detected=True)
            except UnicodeDecodeError as error:
                raise CsvEncodingError('请明确指定 CSV 的编码、分隔符和表头') from error
        elif csv_options.get('advanced'):
            frame = self._advanced_csv_frame(path, csv_options)
        else:
            frame = read_csv(path, **csv_options)
        return self._add({path.stem: frame})

    def csv_options(self, filename, *, retry_encoding=False):
        return detect_csv(filename, retry_encoding=retry_encoding)

    def preview_csv(self, filename, options):
        frame = (self._advanced_csv_frame(filename, options, preview=True)
                 if options.get('advanced') else
                 preview_csv(*csv_sample(filename), **options)).iloc[:8, :12]
        return dict(headers=[str(label) for label in frame.columns],
                    rows=[[wire_cell(value) for value in row] for row in frame.itertuples(index=False, name=None)])

    @staticmethod
    def _advanced_csv_frame(filename, options, *, preview=False):
        from worksheet_core.csv_import import infer_numeric_columns
        from worksheet_core.import_limits import read_csv_bounded

        encoding = options.get('encoding', 'utf-8-sig')
        delimiter = options.get('delimiter', ',')
        header = options.get('header', 0)
        if isinstance(header, bool):
            header = 0 if header else None
        decimal = options.get('decimal', '.')
        comment = str(options.get('comment') or '')
        names = options.get('names') or None
        skiprows = options.get('skiprows', 0)
        rows = options.get('rowsperfile')
        date_format = str(options.get('date_format') or '')
        if rows == '':
            rows = None
        if date_format.lower() == 'infer':
            date_format = ''
        if not isinstance(encoding, str) or not encoding:
            raise ValueError('请选择有效的文本编码。')
        if not isinstance(delimiter, str) or not delimiter:
            raise ValueError('分隔符不能为空。')
        if header is not None and (isinstance(header, bool) or not isinstance(header, Integral) or header < 0):
            raise ValueError('表头行必须是非负整数或留空。')
        if decimal not in ('.', ','):
            raise ValueError('小数符号只能是句点或逗号。')
        if comment and len(comment) != 1:
            raise ValueError('注释符必须是单个字符。')
        if isinstance(skiprows, bool) or not isinstance(skiprows, Integral) or skiprows < 0:
            raise ValueError('跳过行数必须是非负整数。')
        if rows is not None and (isinstance(rows, bool) or not isinstance(rows, Integral) or rows < 1):
            raise ValueError('读取行数必须是正整数或留空。')
        if names is not None and (not isinstance(names, list) or not names
                                  or any(not isinstance(name, str) or not name.strip() for name in names)
                                  or len(set(names)) != len(names)):
            raise ValueError('自定义列名不能为空、重复或包含空名称。')
        kwargs = dict(encoding=encoding, delimiter=delimiter, header=header,
                      decimal=decimal, skiprows=int(skiprows),
                      skipinitialspace=bool(options.get('skipinitialspace', False)),
                      skip_blank_lines=bool(options.get('skip_blank_lines', True)),
                      parse_dates=bool(options.get('parse_dates', True)))
        if comment:
            kwargs['comment'] = comment
        if names:
            kwargs['names'] = names
        if date_format:
            kwargs['date_format'] = date_format
        limit = min(int(rows), 200) if preview and rows else (200 if preview else rows)
        if limit:
            kwargs['nrows'] = int(limit)
        if options.get('numbers_as_string'):
            # Probe only the header. Passing the read limit again here made
            # pandas reject the duplicate nrows keyword before any import.
            header_kwargs = {key: value for key, value in kwargs.items() if key != 'nrows'}
            columns = pd.read_csv(filename, nrows=0, **header_kwargs).columns
            kwargs['converters'] = {column: str for column in columns}
        else:
            kwargs['dtype'] = object
        frame = read_csv_bounded(filename, **kwargs)
        if not options.get('numbers_as_string'):
            infer_numeric_columns(frame, decimal=decimal)
            if options.get('parse_dates', True):
                from pandas.api.types import is_string_dtype

                for column in frame.columns:
                    values = frame[column]
                    if not is_string_dtype(values.dtype):
                        continue
                    present = values.notna() & values.astype('string').ne('')
                    if not present.any():
                        continue
                    parsed = pd.to_datetime(values, errors='coerce', format=date_format or 'mixed')
                    if parsed[present].notna().all():
                        frame[column] = parsed
        return frame

    def open_project(self, filename):
        project = read_project_file(filename)
        # Older projects recorded the prediction target only in the analysis
        # parameters. Resolve that link once at load: keep a live target as a
        # stable reference so rename/removal follow it, and drop a target whose
        # sheet no longer exists so a later same-named sheet cannot revive it.
        sheets = set(project) - {'meta'}
        for record in project.get('meta', {}).get('results', ()):
            if not isinstance(record, dict) or 'prediction_sheet' in record:
                continue
            parameters = record.get('parameters')
            if not isinstance(parameters, dict):
                continue
            sheet = parameters.get('prediction_dataset')
            if not sheet:
                continue
            if sheet in sheets:
                record['prediction_sheet'] = sheet
            else:
                parameters.pop('prediction_dataset', None)
                parameters.pop('prediction_weight', None)
        encoded = project['meta'].pop('pca_model', None)
        model = None
        if encoded is not None:
            from pca_analysis import decode_pca

            model = decode_pca(encoded)
        self._project = project
        self._find_cache = None
        self._regression_fit = None
        self._rotatable_plot = self._pickable_plot = None
        self._mca_details = None
        self._time_series_result = None
        self._pca_model = model
        self._pca_source = None
        self._pca_views.clear()
        self._gallery_context.clear()
        self._rsm_optimization_view = None
        self._binary_rsm_fit = None
        self._discriminant = None
        self._views.clear()
        self._undo.clear()
        self._redo.clear()
        return self.list_datasets()

    def remove_dataset(self, name):
        self._frame(name)
        metadata = self._project['meta']
        if metadata.get('active') == name:
            metadata.pop('active')
        for record in metadata.get('results', []):
            if record.get('source') == name:
                record['source'] = None
                chart = record.get('chart')
                if isinstance(chart, dict) and isinstance(chart.get('data'), dict):
                    chart['data'].pop('source', None)
            if self._prediction_link(record) == name:
                record.pop('prediction_sheet', None)
                record.get('parameters', {}).pop('prediction_dataset', None)
        del self._project[name]
        self._find_cache = None
        if self._pca_source and self._pca_source[0] == name:
            self._pca_source = None
        for state in (self._views, self._undo, self._redo):
            state.pop(name, None)

    def rename_dataset(self, name, new_name):
        self._frame(name)
        if name == new_name:
            return
        if not valid_sheet_name(new_name) or new_name in self._project:
            raise ValueError('请输入唯一且有效的工作表名称。')
        self._project = {new_name if key == name else key: value for key, value in self._project.items()}
        if self._pca_source and self._pca_source[0] == name:
            self._pca_source = (new_name, self._pca_source[1])
        metadata = self._project['meta']
        if metadata.get('active') == name:
            metadata['active'] = new_name
        for record in metadata.get('results', []):
            if record.get('source') == name:
                record['source'] = record['source_label'] = new_name
                chart = record.get('chart')
                if isinstance(chart, dict) and isinstance(chart.get('data'), dict):
                    chart['data']['source'] = new_name
            if self._prediction_link(record) == name:
                # The stored report text keeps the name produced at prediction
                # time; the live target link follows the renamed worksheet.
                record['prediction_sheet'] = new_name
                record.get('parameters', {})['prediction_dataset'] = new_name
        for state in (self._views, self._undo, self._redo):
            if name in state:
                state[new_name] = state.pop(name)

    def filter_dataset(self, name, column, text, operator='包含文本', upper=''):
        self._frame(name)
        if not text and operator == '包含文本':
            self._views.pop(name, None)
            self._find_cache = None
            return
        original = self._project[name]['table']
        if not 0 <= column < original.shape[1]:
            raise ValueError('无效的筛选列。')
        if operator == '包含文本':
            mask = original.iloc[:, column].astype('string').str.contains(text, regex=False, na=False)
        else:
            from worksheet_core.worksheet_selection import subset_row_mask

            mask = subset_row_mask(original, conditions=[(column, operator, text, upper)])
        self._views[name] = original.loc[mask], np.flatnonzero(mask)
        self._find_cache = None

    def query_dataset(self, name, expression='', conditions=(), *, show_only=True):
        from worksheet_core.worksheet_selection import worksheet_query_mask

        self._frame(name)
        frame = self._project[name]['table']
        mask = worksheet_query_mask(frame, expression, conditions)
        if mask is None:
            self._views.pop(name, None)
            self._find_cache = None
            return dict(count=len(frame))
        matches = mask.to_numpy(dtype=bool)
        count = int(matches.sum())
        if show_only:
            self._views[name] = frame.loc[matches], np.flatnonzero(matches)
            self._find_cache = None
            return dict(count=count)
        self._views.pop(name, None)
        self._find_cache = None
        first = int(matches.argmax()) if count else None
        packed = np.packbits(matches, bitorder='little')
        return dict(count=count, first=first, row_mask=b64encode(packed.tobytes()).decode('ascii'))

    def _unfiltered_record(self, name):
        self._frame(name)
        if name in self._views:
            raise ValueError('清除筛选后可修改工作表。')
        return self._project[name]

    def _editable_record(self, name, *, allow_filtered=False):
        if allow_filtered:
            self._frame(name)
            record = self._project[name]
        else:
            record = self._unfiltered_record(name)
        meta = record.get('meta', {})
        if meta.get('doe') or meta.get('mixture'):
            raise ValueError('此表含 DOE 设计，不支持此编辑操作。')
        return record

    def _replace_frame(self, name, record, updated, meta=None, *, preserve_filter=False):
        frames = self._frames()
        frames[name] = updated
        import_limits.check_frames(frames)
        self._find_cache = None
        if preserve_filter and name in self._views:
            positions = self._views[name][1]
            self._views[name] = updated.iloc[positions], positions
        history = self._undo.setdefault(name, [])
        history.append(record)
        del history[:-5]
        self._redo.pop(name, None)
        self._project[name] = {'table': updated, 'meta': record['meta'] if meta is None else meta}

    def copy_cells(self, name, row, column, height, width):
        from worksheet_core.table_export import protected_frame

        frame = self._frame(name)
        self._check_cell_range(frame, row, column, height, width)
        return protected_frame(frame.iloc[row:row + height, column:column + width]).to_csv(
            index=False, header=False, sep='\t', na_rep='', lineterminator='\n')

    def copy_table(self, name):
        from worksheet_core.table_export import protected_frame

        return protected_frame(self._frame(name), index=True).to_csv(
            index=True, header=True, sep='\t', na_rep='', lineterminator='\n')

    @staticmethod
    def _check_cell_range(frame, row, column, height, width):
        if (not all(isinstance(value, Integral) and not isinstance(value, bool)
                    for value in (row, column, height, width))
                or row < 0 or column < 0 or height < 1 or width < 1
                or row + height > len(frame) or column + width > frame.shape[1]):
            raise ValueError('选区超出工作表范围。')

    def paste_cells(self, name, row, column, height, width, text, *, exact=False):
        from worksheet_core.worksheet_selection import parse_clipboard

        expected = None if not exact and (height, width) == (1, 1) else (height, width)
        values = parse_clipboard(text.lstrip('\ufeff'), expected)
        if expected is not None and (len(values), len(values[0])) != expected:
            raise ValueError('剪贴板尺寸与所选单元格范围不一致。')
        self.edit_cells(name, row, column, values)

    def clear_cells(self, name, row, column, height, width):
        frame = self._frame(name)
        self._check_cell_range(frame, row, column, height, width)
        self._apply_cell_updates(name, row, column, height, width, None)

    def fill_down(self, name, row, column, height, width):
        record = self._unfiltered_record(name)
        frame = record['table']
        self._check_cell_range(frame, row, column, height, width)
        if height < 2:
            raise ValueError('请选择至少两行单元格。')
        rows = range(row + 1, row + height)
        source = frame.iat[row, column]
        self._apply_column_updates(name, record, {
            col: (rows, [source] * len(rows)) for col in range(column, column + width)
        })

    def edit_cell(self, name, row, column, value):
        self.edit_cells(name, row, column, [[value]])

    def edit_cells(self, name, row, column, values):
        if not values or not values[0] or any(len(line) != len(values[0]) for line in values):
            raise ValueError('请提供规则的二维单元格数据。')
        self._apply_cell_updates(name, row, column, len(values), len(values[0]), values)

    @staticmethod
    def _default_row_index(index):
        return (isinstance(index, pd.RangeIndex) and index.name is None
                and index.start == 0 and index.step == 1)

    @staticmethod
    def _index_for_insertion(index, count):
        """New rows have no assigned business identifier, including pasted rows."""
        from df_combine import _nullable_dtype

        nullable = _nullable_dtype(index.dtype)
        if nullable:
            index = index.astype(nullable)
        return index, index.take([-1] * count, allow_fill=True, fill_value=True)

    def insert_rows(self, name, row, count=1, *, duplicate=False):
        from df_combine import _nullable_dtype

        record = self._editable_record(name)
        frame = record['table']
        if (isinstance(row, bool) or not isinstance(row, Integral)
                or isinstance(count, bool) or not isinstance(count, Integral)
                or not 0 <= row <= len(frame) or not 1 <= count <= 1000):
            raise ValueError('插入位置或行数超出范围。')
        row, count = int(row), int(count)
        default_index = self._default_row_index(frame.index)
        if duplicate:
            if row >= len(frame):
                raise ValueError('请选择要复制的数据行。')
            inserted = pd.concat([frame.iloc[[row]]] * count, ignore_index=True)
        else:
            frame = frame.copy(deep=False)
            for position, dtype in enumerate(frame.dtypes):
                nullable = _nullable_dtype(dtype)
                if nullable:
                    frame.isetitem(position, frame.iloc[:, position].astype(nullable))
            inserted = frame.head(0).reset_index(drop=True).reindex(range(count))
        if not default_index:
            index, inserted.index = self._index_for_insertion(frame.index, count)
            if frame.index is not index:
                frame = frame.set_axis(index)
        updated = pd.concat((frame.iloc[:row], inserted, frame.iloc[row:]), ignore_index=default_index)
        if record['meta'].get('cell_colors'):
            sources = [*range(row), *([row if duplicate else -1] * count), *range(row, len(frame))]
            self._save_cell_edit(name, record, updated, color_rows=sources)
        else:
            self._save_cell_edit(name, record, updated)
        return self._frame(name)

    def delete_rows(self, name, row, count=1):
        record = self._editable_record(name)
        frame = record['table']
        if (isinstance(row, bool) or not isinstance(row, Integral)
                or isinstance(count, bool) or not isinstance(count, Integral)
                or row < 0 or count < 1 or row + count > len(frame)):
            raise ValueError('删除行范围超出工作表。')
        updated = pd.concat((frame.iloc[:row], frame.iloc[row + count:]),
                            ignore_index=self._default_row_index(frame.index))
        sources = (*range(row), *range(row + count, len(frame))) if record['meta'].get('cell_colors') else None
        self._save_cell_edit(name, record, updated, color_rows=sources)
        return self._frame(name)

    def duplicate_selected_rows(self, name, row, count):
        record = self._editable_record(name)
        frame = record['table']
        self._check_cell_range(frame, row, 0, count, 1)
        updated = pd.concat((frame, frame.iloc[row:row + count]))
        sources = (*range(len(frame)), *range(row, row + count)) if record['meta'].get('cell_colors') else None
        self._save_cell_edit(name, record, updated, color_rows=sources)

    def append_column(self, name, new_name=None):
        record = self._editable_record(name)
        frame = record['table']
        new_name = str(new_name or '').strip()
        if not new_name:
            index = 1
            while f'新列{index}' in frame.columns:
                index += 1
            new_name = f'新列{index}'
        if new_name in frame.columns:
            raise ValueError(f'列名已存在：{new_name}')
        updated = frame.copy(deep=False)
        updated[new_name] = pd.Series([pd.NA] * len(frame), dtype=object)
        self._save_cell_edit(name, record, updated)
        return self._frame(name)

    def rename_column(self, name, column, new_name):
        record = self._editable_record(name)
        frame = record['table']
        old = self._series(name, column).name
        new = new_name.strip()
        if not new:
            raise ValueError('列名不能为空。')
        if new == old:
            return False
        if new in frame.columns:
            raise ValueError(f'列名已存在：{new}')
        labels = list(frame.columns)
        labels[column] = new
        updated = frame.set_axis(labels, axis=1)
        self._save_cell_edit(name, record, updated, {old: new})
        return True

    def find_cells(self, name, query, *, case_sensitive=False, offset=0, limit=100):
        from worksheet_editing import exact_cell_matches

        if (not all(isinstance(value, Integral) and not isinstance(value, bool) for value in (offset, limit))
                or offset < 0 or not 1 <= limit <= 1000):
            raise ValueError('查找结果的起点或页大小无效。')
        frame = self._frame(name)
        if not query.replace(' ', ''):
            self._find_cache = None
            return dict(total=0, matches=[])
        key = name, query, case_sensitive
        cached = self._find_cache
        width = frame.shape[1]
        if cached is None or cached[0] != key or cached[1]() is not frame:
            # One row-major position per hit. The worksheet cell limit fits uint32.
            parts = []
            block_rows = max(1, 65_536 // max(1, width))
            for start in range(0, len(frame), block_rows):
                block = frame.iloc[start:start + block_rows]
                mask = exact_cell_matches(block, query, case_sensitive).to_numpy()
                parts.append((np.flatnonzero(mask) + start * width).astype(np.uint32))
            hits = np.concatenate(parts) if parts else np.empty(0, dtype=np.uint32)
            self._find_cache = key, ref(frame), hits
        else:
            hits = cached[2]
        matches = []
        for position in hits[offset:offset + limit]:
            row, column = divmod(int(position), width)
            matches.append(dict(row=row, column=column, value=wire_cell(frame.iat[row, column])))
        return dict(total=len(hits), matches=matches)

    def replace_cells(self, name, query, replacement, *, case_sensitive=False):
        from worksheet_editing import exact_cell_matches

        record = self._unfiltered_record(name)
        frame = record['table']
        if not query.replace(' ', ''):
            return 0
        updates = {}
        for column in range(frame.shape[1]):
            mask = exact_cell_matches(frame.iloc[:, column:column + 1], query, case_sensitive)
            positions = np.flatnonzero(mask.iloc[:, 0].to_numpy())
            if len(positions):
                updates[column] = (positions, replacement)
        if updates:
            self._apply_column_updates(name, record, updates)
        return sum(len(rows) for rows, _ in updates.values())

    def _apply_cell_updates(self, name, row, column, height, width, values):
        record = self._unfiltered_record(name)
        self._check_cell_range(record['table'], row, column, height, width)
        rows = range(row, row + height)
        self._apply_column_updates(name, record, {
            column + offset: (rows, [line[offset] for line in values] if values is not None else None)
            for offset in range(width)
        })

    def _apply_column_updates(self, name, record, updates):
        from worksheet_core.cell_updates import _commit_cell_updates, _prepare_cell_updates

        frame = record['table']
        meta = record['meta']
        formulas = meta.get('formulas', {})
        labels = frame.columns[list(updates)]
        design = meta.get('doe')
        if design:
            mapping = design['column_map']
            allowed = set(mapping['responses'].values())
            if not meta.get('mixture'):
                allowed.update(mapping['measured_levels'].values())
            if any(label not in allowed for label in labels):
                raise ValueError('试验设计工作表只允许修改响应列和允许编辑的实测水平列。')
        if any(label in formulas for label in labels):
            raise ValueError('请通过编辑列公式修改公式列。')
        prepared = _prepare_cell_updates(frame, updates)
        updated = frame.copy(deep=False)
        _commit_cell_updates(updated, prepared)
        if design:
            from doe_core import restore_design_result

            restore_design_result(updated, design)
        self._save_cell_edit(name, record, updated)

    def _save_cell_edit(self, name, record, updated, mapping=None, *,
                        color_rows=None, color_columns=None, moving_columns=None, meta=None):
        from worksheet_formulas import evaluate, signature

        meta = record['meta'] if meta is None else meta
        if meta.get('formulas'):
            original = meta['formulas']
            meta = deepcopy(meta)
            formulas = meta['formulas']
            if mapping:
                formulas = {mapping.get(target, target): item for target, item in formulas.items()}
                for item in formulas.values():
                    item['sources'] = {token: mapping.get(source, source) for token, source in item['sources'].items()}
            if meta.get('formula_auto', True):
                updated = evaluate(formulas, updated)
            else:
                changed = signature(original, record['table']) != signature(formulas, updated)
                for item in formulas.values():
                    missing = next((name for name in item['sources'].values()
                                    if name not in updated.columns), None)
                    if missing is not None:
                        item['error'] = f'公式引用的列“{missing}”已不存在。'
                        item['stale'] = True
                    elif changed:
                        item['stale'] = True
            self._store_formulas(meta, formulas)
        if meta.get('cell_colors'):
            from worksheet_core.cell_colors import remap_colors

            meta = {**meta, 'cell_colors': remap_colors(
                meta['cell_colors'], record['table'], updated, mapping,
                color_rows, color_columns, moving_columns)}
        if meta.get('column_alignment'):
            renames = mapping or {}
            alignments = {renames.get(key, key): value for key, value in meta['column_alignment'].items()
                          if renames.get(key, key) in updated.columns}
            meta = {**meta, 'column_alignment': alignments}
        if mapping and meta.get('columnwidths'):
            display_names = {str(old): str(new) for old, new in mapping.items()}
            widths = {display_names.get(label, label): width for label, width in meta['columnwidths'].items()}
            meta = {**meta, 'columnwidths': widths}
        self._replace_frame(name, record, updated, meta)

    def paste_with_header(self, name, column, text):
        from worksheet_core.csv_import import read_records
        from worksheet_editing import clipboard_header_frame, paste_header_frame

        record = self._editable_record(name)
        frame = record['table']
        if isinstance(column, bool) or not isinstance(column, Integral) or not 0 <= column <= frame.shape[1]:
            raise ValueError('粘贴目标列超出工作表范围。')
        text = text.lstrip('\ufeff')
        rows = read_records(text, '\t' if '\t' in text else ',')
        if len(rows) < 2:
            raise ValueError('剪贴板内容没有数据行。')
        data = clipboard_header_frame(rows)
        formulas = record['meta'].get('formulas', {})
        if any(label in formulas for label in frame.columns[column:column + data.shape[1]]):
            raise ValueError('请通过编辑列公式修改公式列。')
        updated = paste_header_frame(frame, data, column)
        if not self._default_row_index(frame.index):
            extra = len(updated) - len(frame)
            if extra:
                index, added = self._index_for_insertion(frame.index, extra)
                updated.index = index.append(added)
            else:
                updated.index = frame.index
        import_limits.check_frames({**self._frames(), name: updated})
        self._save_cell_edit(name, record, updated, dict(zip(frame.columns, updated.columns)))

    def delete_cells_up(self, name, row, column, height, width, *, whole_columns=False):
        from worksheet_core.cell_updates import _commit_cell_updates
        from worksheet_editing import prepare_delete_up

        record = self._editable_record(name)
        frame = record['table']
        self._check_cell_range(frame, row, column, height, width)
        labels = frame.columns[column:column + width]
        if any(label in record['meta'].get('formulas', {}) for label in labels):
            raise ValueError('请通过编辑列公式修改公式列。')
        if whole_columns:
            if row != 0 or height != len(frame):
                raise ValueError('请从列标题选择整列。')
            columns = [i for i in range(frame.shape[1]) if not column <= i < column + width]
            updated = frame.iloc[:, columns]
            self._save_cell_edit(name, record, updated, color_columns=columns)
        else:
            updated = frame.copy(deep=False)
            prepared = prepare_delete_up(frame, range(row, row + height), range(column, column + width))
            _commit_cell_updates(updated, prepared)
            if record['meta'].get('cell_colors'):
                sources = (*range(row), *range(row + height, len(frame)), *([-1] * height))
                self._save_cell_edit(name, record, updated, color_rows=sources,
                                     moving_columns=range(column, column + width))
            else:
                self._save_cell_edit(name, record, updated)

    @staticmethod
    def _store_formulas(meta, formulas):
        meta['formulas'] = {column: {key: value for key, value in item.items()
                                    if key in {'expression', 'sources', 'stale', 'error', 'warning'}}
                            for column, item in formulas.items()}

    def define_formula(self, name, column, new_column, expression, link):
        import numpy as np
        from worksheet_formulas import FormulaError, cycle_message, evaluate, make_formula, new_column_name

        record = self._editable_record(name)
        frame = record['table']
        target = (new_column_name(frame.columns, new_column) if new_column
                  else self._series(name, column).name)
        formula = make_formula(target, expression, frame)
        if target in formula['sources'].values():
            raise FormulaError(f'公式不能引用目标列“{target}”。')
        meta = deepcopy(record['meta'])
        formulas = meta.get('formulas', {})
        staged = frame if target in frame.columns else frame.assign(**{target: np.nan})
        if link:
            candidate = dict(formulas)
            candidate[target] = formula
            cyclic = cycle_message(candidate)
            if cyclic:
                raise FormulaError(f'存在循环引用：{cyclic}')
            updated = evaluate(candidate, staged)
        else:
            updated = evaluate({target: formula}, staged)
        if formula.get('error'):
            raise FormulaError(formula['error'])
        if link:
            self._store_formulas(meta, candidate)
            self._replace_frame(name, record, updated, meta)
        else:
            # A one-shot calculation is an edit to a possible input of other formulas.
            formulas.pop(target, None)
            self._save_cell_edit(name, record, updated, meta=meta)

    def formula_info(self, name):
        from worksheet_formulas import display_expression

        record = self._unfiltered_record(name)
        frame = record['table']
        formulas = record['meta'].get('formulas', {})
        return dict(
            auto=bool(record['meta'].get('formula_auto', True)),
            items=[
                dict(column=str(target), expression=display_expression(formula, frame),
                     stale=bool(formula.get('stale')), error=formula.get('error', ''),
                     warning=formula.get('warning', ''), sources=list(formula.get('sources', {}).values()))
                for target, formula in formulas.items()
            ],
        )

    def delete_formula(self, name, target):
        record = self._unfiltered_record(name)
        formulas = record['meta'].get('formulas', {})
        if target not in formulas:
            raise ValueError(f'列“{target}”没有关联公式。')
        meta = deepcopy(record['meta'])
        meta['formulas'].pop(target, None)
        self._store_formulas(meta, meta['formulas'])
        self._replace_frame(name, record, record['table'], meta)
        return self.formula_info(name)

    def set_formula_auto(self, name, auto):
        from worksheet_formulas import evaluate

        record = self._unfiltered_record(name)
        meta = deepcopy(record['meta'])
        meta['formula_auto'] = bool(auto)
        updated = record['table']
        if auto and meta.get('formulas'):
            updated = evaluate(meta['formulas'], updated)
            self._store_formulas(meta, meta['formulas'])
        self._replace_frame(name, record, updated, meta)
        return self.formula_info(name)

    def recalculate_formulas(self, name):
        from worksheet_formulas import evaluate

        record = self._unfiltered_record(name)
        formulas = record['meta'].get('formulas', {})
        if not formulas:
            return self.formula_info(name)
        meta = deepcopy(record['meta'])
        updated = evaluate(meta['formulas'], record['table'])
        self._store_formulas(meta, meta['formulas'])
        self._replace_frame(name, record, updated, meta)
        return self.formula_info(name)

    def sort_dataset(self, name, column, ascending=True):
        self.sort_dataset_by(name, [column], [ascending])

    def sort_dataset_by(self, name, keys, ascending, *, selected=(), context=False):
        from worksheet_columns import sort_columns

        record = self._editable_record(name)
        frame = record['table']
        if not context and len(keys) > 3:
            raise ValueError('请选择一至三个不同的排序键，并分别指定顺序。')
        for column in (*keys, *selected):
            self._series(name, column)
        if any(frame.columns[column] in record['meta'].get('formulas', {}) for column in selected):
            raise ValueError('所选列含公式列，请通过列公式修改其值。')
        updated, order = sort_columns(frame, keys, ascending, selected, return_order=True)
        if context:
            updated = updated.reset_index(drop=True)
        if selected:
            self._save_cell_edit(name, record, updated, color_rows=order, moving_columns=selected)
        else:
            meta = record['meta']
            if meta.get('cell_colors'):
                from worksheet_core.cell_colors import remap_colors

                meta = {**meta, 'cell_colors': remap_colors(meta['cell_colors'], frame, updated, rows=order)}
            self._replace_frame(name, record, updated, meta)

    def edit_history(self, name, *, redo=False):
        record = self._unfiltered_record(name)
        source = self._redo if redo else self._undo
        target = self._undo if redo else self._redo
        if not source.get(name):
            return False
        target.setdefault(name, []).append(record)
        self._project[name] = source[name].pop()
        self._find_cache = None
        return True

    def active_sheet(self):
        return self._project['meta'].get('active')

    def proportion_fit_levels(self, name, columns, summarized=False):
        from web_hypothesis_analyses import fit_proportion_counts

        if len(columns) != (2 if summarized else 1) or len(set(columns)) != len(columns):
            raise ValueError('请选择所需的不同数据列。')
        series = [self._series(name, column) for column in columns]
        counts, labels = fit_proportion_counts(series, lambda _: None, summarized=summarized)
        return [{'label': str(label), 'count': wire_cell(count)} for label, count in zip(labels, counts)]

    def activate_sheet(self, name):
        self._frame(name)
        self._project['meta']['active'] = name

    def project_navigation(self, state=None):
        meta = self._project['meta']
        state = meta.get('navigation', {}) if state is None else state
        state = state if isinstance(state, dict) else {}
        visible = state.get('visible')
        index = state.get('selected')
        return {'visible': visible if isinstance(visible, bool) else True,
                'selected': index if type(index) is int and 0 <= index < len(meta.get('results', [])) else None}

    def save_project(self, filename, *, active_sheet=None, navigation=None, validate_designs=False):
        if Path(filename).suffix.lower() != '.dexpl':
            raise ValueError('请使用 .dexpl 扩展名保存工程。')
        project = self._project
        if active_sheet is not None:
            self._frame(active_sheet)
            project = {**project, 'meta': {**project['meta'], 'active': active_sheet}}
        if navigation is not None or 'navigation' in project['meta']:
            project = {**project, 'meta': {**project['meta'], 'navigation': self.project_navigation(navigation)}}
        if self._pca_model is not None:
            project = {**project, 'meta': {**project['meta'], 'pca_model': self._pca_model.encode()}}
        downgraded = {}
        if validate_designs:
            from doe_core import validate_worksheet_metadata

            project = dict(project)
            for name in self._frames():
                record = project[name]
                meta = record['meta']
                if 'doe' not in meta:
                    continue
                frame = record['table']
                try:
                    doe = validate_worksheet_metadata(frame, meta['doe'])
                except ValueError as error:
                    downgraded[name] = str(error)
                    meta = {key: value for key, value in meta.items()
                            if key not in ('doe', 'mixture', 'mixture_model')}
                else:
                    meta = {**meta, 'doe': doe}
                    if 'mixture' in meta:
                        from doe_mixture import restore_mixture_model, validate_mixture_metadata

                        if 'mixture_model' in meta:
                            restore_mixture_model(frame, meta['mixture'], meta['mixture_model'], doe)
                        else:
                            meta['mixture'] = validate_mixture_metadata(frame, meta['mixture'], doe)
                project[name] = {**record, 'meta': meta}
        write_project_file(filename, project)
        for name in downgraded:
            self._project[name] = project[name]
        if active_sheet is not None:
            self._project['meta']['active'] = active_sheet
        if 'navigation' in project['meta']:
            self._project['meta']['navigation'] = project['meta']['navigation']
        return downgraded

    def pca_model_options(self):
        model = self._pca_model
        if model is None:
            raise ValueError('请先建立或加载 PCA 模型。')
        return dict(columns=model.columns, n_components=model.n_components)

    def has_pca_model(self):
        return self._pca_model is not None

    def pca_score_chart(self, name, training, components, missing):
        from web_pca import exploration_chart

        self.pca_model_options()
        frame = None if training else self._frame(name)
        result = exploration_chart(self._pca_model, frame, dict(components=components, missing=missing))
        if training:
            source = self._pca_source
        else:
            source = (name, snapshot_id(frame, {}))
        if source is not None:
            result.update(source=source[0], source_snapshot=source[1])
        return result

    def pca_source_row(self, name, snapshot, row):
        frame = self._frame(name)
        if snapshot_id(frame, {}) != snapshot:
            raise ValueError('对应工作表已更改，请重新建模或投影后定位。')
        if isinstance(row, bool) or not isinstance(row, Integral) or not 1 <= row <= len(frame):
            raise ValueError('来源行号无效。')
        return int(row)

    def discriminant_model_options(self):
        if self._discriminant is None:
            raise ValueError('请先运行判别分析。')
        model, columns, _ = self._discriminant
        return dict(columns=columns, method=model.method)

    def load_pca_model(self, filename):
        from pca_analysis import load_pca

        import_limits.check_file(filename)
        self._pca_model = load_pca(filename)
        self._pca_source = None
        return self.pca_model_options()

    def save_pca_model(self, filename):
        self.pca_model_options()
        self._pca_model.save(filename)

    def worksheet_info(self, name):
        from worksheet_text import table_info

        return table_info(self._frame(name))

    def _text_frame(self, name, cells):
        frame = self._frame(name)
        if cells is None:
            return frame
        row, column, height, width = cells
        self._check_cell_range(frame, row, column, height, width)
        return frame.iloc[row:row + height, column:column + width]

    def worksheet_text(self, name, *, cells=None, **options):
        from worksheet_text import format_table_text

        frame = self._text_frame(name, cells)
        preview = frame.iloc[:200, :40]
        return dict(text=format_table_text(preview, **options), rows=len(frame), columns=frame.shape[1],
                    preview_rows=len(preview), preview_columns=preview.shape[1])

    def export_worksheet_text(self, name, filename, *, cells=None, **options):
        from worksheet_text import format_table_text

        frame = self._text_frame(name, cells)
        path = Path(filename)
        if path.suffix.lower() != '.txt':
            raise ValueError('请选择 TXT 输出文件。')
        path.write_text(format_table_text(frame, **options), encoding='utf-8')
        return str(path)

    def export_dataset(self, name, filename):
        suffix = Path(filename).suffix.lower()
        if suffix not in {'.csv', '.xlsx'}:
            raise ValueError('请指定 .csv 或 .xlsx 文件')
        if suffix == '.xlsx' and name in self._views:
            raise ValueError('请先关闭筛选，再导出 Excel。')
        with atomic_output(filename) as temporary:
            save_frame(self._frame(name), temporary)

    def search_pi(self, mask, config_path=None):
        from pi_reader import search_pi_tags
        return search_pi_tags(mask, config_path=config_path)

    def read_pi(self, tags, start, end, interval='1m', config_path=None):
        from pi_reader import read_pi_data
        return read_pi_data(tags, start, end, interval, config_path=config_path)

    def commit_pi(self, frame):
        if frame.empty:
            raise ValueError('查询结果为空，请检查 Tag 和时间范围。')
        if isinstance(frame.index, pd.DatetimeIndex) and frame.index.name == 'Timestamp':
            # PIReader returns timestamps as an index; worksheets expose columns only.
            column = 'Timestamp'
            suffix = 1
            while column in frame.columns:
                column = f'Timestamp (time {suffix})'
                suffix += 1
            frame = frame.reset_index(names=column)
        return self._add({'PI 数据': frame})

    def import_pi(self, tags, start, end, interval='1m', config_path=None):
        return self.commit_pi(self.read_pi(tags, start, end, interval, config_path))

    def _series(self, name, column):
        frame = self._frame(name)
        if not 0 <= column < frame.shape[1]:
            raise ValueError(f'列位置超出范围：{column}')
        return frame.iloc[:, column]

    def regression_response_levels(self, name, column):
        from web_regression import response_levels

        return [repr(value) for value in response_levels(self._series(name, column))]

    def analyze(self, name, method, columns, *, target=0.0, alpha=0.05, parameters=None,
                remember=False, include_statistics=True, report_limit=None, cancel=None, fit_index=None,
                chart_kinds=None):
        options = dict(parameters or {})
        if chart_kinds is not None:
            allowed = multi_chart_kinds(method)
            if (not remember or not isinstance(chart_kinds, list)
                    or not 2 <= len(chart_kinds) <= len(allowed)
                    or any(type(kind) is not str or kind not in allowed for kind in chart_kinds)
                    or len(set(chart_kinds)) != len(chart_kinds)):
                raise ValueError('请选择此分析可用的至少两种不同图形。')
            options['chart'] = chart_kinds[0]
        if method == 't_test':
            options = {'target': target, 'alpha': alpha, **options}
        guides = options.pop('line_guides', {}) if method == 'line_wide' else {}
        result, blocks = self._analyze(name, method, columns, options, cancel=cancel, fit_index=fit_index)
        if guides:
            figure, data = self._guided_figure(result[2], guides)
            result = figure, result[1], data
        # Legacy analyses commit after computation. The gallery keeps checking
        # cancellation until every image and the result record have been staged.
        if cancel is not None and cancel.is_set():
            raise InterruptedError('分析已取消。')
        response = dict(report=[report_data(block, report_limit) for block in blocks])
        if include_statistics:
            serialize = analysis_catalog()[method].get('statistics')
            response['statistics'] = wire_result(serialize(result) if serialize else result)
        if method == 'doe_taguchi_best' and result['best'] is not None:
            response['confirmation_snapshot'] = result['source_snapshot_id']
        if remember:
            if method == 'discriminant_prediction':
                model, predictors, _ = self._discriminant
                options = {**options, '模型': model.method.upper(), '变量映射': [
                    f'{predictor} → {self._series(name, column).name}'
                    for predictor, column in zip(predictors, columns)
                ]}
            writeback = (method in ('cluster_observations', 'kmeans')
                         and not any(self._project[name]['meta'].get(key) for key in ('doe', 'mixture')))
            if writeback:
                options = {**options, 'cluster_source_snapshot': snapshot_id(self._project[name]['table'], {})}
                response['cluster_writeback'] = True
                if method == 'kmeans':
                    options['cluster_plot_columns'] = f"{columns[result['x']]},{columns[result['y']]}"
                    response['cluster_plot'] = True
            if method == 'multiple_correspondence' and name not in self._views:
                options = {**options, 'mca_source_snapshot': snapshot_id(self._frame(name), {}),
                           'mca_columns': ','.join(map(str, columns))}
                response['mca_export'] = True
            if method == 'factor_analysis' and not any(
                    self._project[name]['meta'].get(key) for key in ('doe', 'mixture')):
                options = {**options, 'factor_source_snapshot': snapshot_id(self._project[name]['table'], {})}
                response['factor_writeback'] = True
            design_update = {}
            if method == 'doe_mixture_fit':
                from doe_mixture import mixture_model_config

                record = self._project[name]
                metadata = record['meta']
                design_update['mixture_model'] = mixture_model_config(
                    record['table'], metadata['mixture'], result['response'],
                    result['model'].degree, result['terms'], metadata['doe'])
            if method in ('doe_taguchi_static', 'doe_taguchi_dynamic'):
                from doe_core import validate_worksheet_metadata

                record = self._project[name]
                if method == 'doe_taguchi_static':
                    design_options = dict(kind='static', sn_kind=result['kind'],
                                          adjusted=result['adjusted'], ln_sd=result['ln_sd'])
                else:
                    reference = result['reference']
                    design_options = dict(kind='dynamic', reference_mode='fixed' if reference else 'free',
                                          reference=reference, adjusted=result['adjusted'])
                design_update['doe'] = validate_worksheet_metadata(
                    record['table'], {**record['meta']['doe'], 'analysis': design_options})
            from project_results import figure_png

            picked = []
            spec = analysis_catalog()[method]
            pickable = spec.get('pickable', False)
            regression = any(field['id'] == 'prediction_dataset' for field in spec['parameters'])
            if method == 'regression_wls' and options.get('prediction_dataset'):
                options = {**options, 'prediction_weight': options.get('prediction_weight') or ''}
            figure = self._analysis_figure(method, result, options, on_pick=picked.append if pickable else None)
            plot = figure_png(figure) if figure is not None else None
            figures = None
            if chart_kinds is not None:
                figures = self._render_result_figures(method, result, options, chart_kinds, plot, cancel)
                source_snapshot = snapshot_id(self._frame(name), {})
                if cancel is not None and cancel.is_set():
                    raise InterruptedError('分析已取消。')
                response['figures'] = self._figure_choices(figures)
            chart = None
            if method in DISTRIBUTION_PLOTS or method in COMPARISON_PLOTS:
                from distribution_plots import chart_payload

                chart = chart_payload(result[2], 'comparison' if method in COMPARISON_PLOTS else 'distribution')
            elif method == 'line_wide':
                chart = self._editable_line_chart(result[2])
            response['result_index'] = self._record_result(
                name, method, columns, blocks, parameters=options, png=plot, figures=figures, chart=chart,
                cancel=cancel if figures is not None or chart is not None or design_update else None)
            if design_update:
                self._project[name]['meta'].update(design_update)
            response['png'] = b64encode(plot).decode('ascii') if plot else None
            axes = [axis for axis in figure.axes if axis.name == '3d'] if figure is not None else []
            self._rotatable_plot = None
            self._pickable_plot = None
            record = self._project['meta']['results'][response['result_index']]
            if regression and options.get('prediction_dataset'):
                record['prediction_sheet'] = options['prediction_dataset']
            if method in ('doe_taguchi_static', 'doe_taguchi_dynamic', 'doe_taguchi_noise', 'doe_taguchi_best'):
                if method == 'doe_taguchi_best' and result.get('model'):
                    record['parameters']['prediction_terms'] = ';'.join('*'.join(term) for term in (result['model_terms'] or ()))
                response['taguchi_followup'] = self._taguchi_followup(record)
            if method == 'doe_binary':
                # Publish the model order only after the complete result is registered.
                self._project[name]['meta']['binary_analysis_order'] = result['model_order']
            if method == 'doe_binary' and result['family'] == 'rsm':
                self._binary_rsm_fit = record, result
                response['binary_followup'] = self._binary_followup(record)
            if method == 'doe_continuous_rsm_optimization':
                self._rsm_optimization_view = record, result
                response['optimization_chart'] = self._optimization_chart_controls(record)
            if method in ('pca', 'pca_projection'):
                fields = ('chart', 'pc_x', 'pc_y', 'confidence')
                chart_options = {field['id']: options.get(field['id'], field['default'])
                                 for field in spec['parameters'] if field['id'] in fields}
                chart_options['color'] = None
                self._pca_views[method] = record, result, self._frame(name).copy(deep=False), chart_options
                self._remember_gallery(method, record, result, chart_options)
                response['pca_chart'] = self._pca_chart_controls(record)
            if method == 'multiple_correspondence':
                self._mca_details = record, result['result']
                response['mca_export'] = True
            if axes:
                self._rotatable_plot = record, figure, axes
                response['rotatable'] = True
            time_series = method in ('time_series', 'dated_time_series')
            if chart_kinds is None and (regression or time_series or (plot and pickable)):
                source_snapshot = snapshot_id(self._frame(name), {})
            if plot and pickable:
                self._pickable_plot = record, figure, picked, source_snapshot
                response['pickable'] = bool(getattr(figure, '_source_points', None))
            if regression:
                self._regression_fit = record, method, result, source_snapshot
                self._remember_gallery('regression', record, result, options)
                response['regression'] = self._regression_controls(record)
                response.update(self._prediction_context(record))
            if time_series:
                self._time_series_result = record, method, result, source_snapshot
                response['time_series_chart'] = self._time_series_controls(record)
            response['result_id'] = self._result_uid(record)
            response['figure_editable'] = self._figure_editable(record)
            response['chart_style'] = record.get('chart_style')
            response.update(self._matrix_controls(record))
        if method == 'pca':
            self._pca_source = (name, snapshot_id(self._frame(name), {}) if chart_kinds is None else source_snapshot)
            self._pca_model = result
        if method == 'discriminant_analysis':
            record = self._result(response['result_index']) if remember else None
            self._discriminant = result['result'].model, result['columns'], record
            if remember:
                response['discriminant_prediction'] = True
        return response

    def create_taguchi_confirmation(self, name, column, parameters, snapshot):
        from doe_taguchi_analysis import create_confirmation_frame

        record = self._unfiltered_record(name)
        frame, metadata = record['table'], record['meta'].get('doe')
        if metadata is None or snapshot_id(frame, metadata) != snapshot:
            raise ValueError('来源试验数据已更改；请重新分析并生成最佳设置。')
        result, _ = self._analyze(name, 'doe_taguchi_best', [column], parameters)
        plan = create_confirmation_frame(frame, metadata, result, name)
        return self._add({f'{name} 确认实验': plan})[0]

    @staticmethod
    def _analysis_figure(method, result, parameters, *, on_pick=None):
        spec = analysis_catalog()[method]
        defaults = {field['id']: field['default'] for field in spec['parameters']}
        options = defaults | parameters
        plot = spec.get('plot')
        if plot:
            figure = plot(result, options, on_pick=on_pick) if on_pick is not None else plot(result, options)
        else:
            return None
        if figure is not None:
            from matplotlib.text import Text
            from chart_style import font_families

            for text in figure.findobj(match=Text):
                text.set_fontfamily(font_families(text.get_fontfamily()))
            if on_pick is not None:
                from matplotlib.backends.backend_agg import FigureCanvasAgg

                figure.set_dpi(min(110., 2300. / max(figure.get_size_inches())))
                FigureCanvasAgg(figure)
        return figure

    def rotate_result(self, index, azimuth_delta, elevation_delta):
        from project_results import figure_png

        history = self._project['meta'].get('results', [])
        if self._rotatable_plot is None or not 0 <= index < len(history):
            raise ValueError('当前没有可旋转的三维图。')
        record, figure, axes = self._rotatable_plot
        if history[index] is not record or 'png' not in record:
            raise ValueError('当前没有可旋转的三维图。')
        if not all(np.isfinite(value) and abs(value) <= 360 for value in (azimuth_delta, elevation_delta)):
            raise ValueError('旋转角度须在 ±360° 范围内。')
        for axis in axes:
            axis.view_init(elev=axis.elev + elevation_delta, azim=axis.azim + azimuth_delta, roll=axis.roll)
        png = figure_png(figure)
        figure_id = self._layout_figure_uid(record)
        record['png'] = png
        if '_live_figure_id' in record:
            self._archived_figure(record, figure_id)['png'] = png
        self._refresh_layout_png(record, figure_id, png)
        return b64encode(png).decode('ascii')

    def plot_region_rows(self, index, result_id, bounds):
        record = self._result(index)
        if (not self._pickable_plot or self._pickable_plot[0] is not record
                or not result_id or record.get('result_id') != result_id):
            raise ValueError('图形已变化，请重新绘图。')
        _, figure, _, snapshot = self._pickable_plot
        left, top, right, bottom = bounds
        width, height = figure.canvas.get_width_height()
        selected = set()
        for axis, points, rows in getattr(figure, '_source_points', []):
            x, y = axis.transData.transform(points).T
            box = axis.bbox
            hit = ((x >= max(box.x0, left * width)) & (x <= min(box.x1, right * width))
                   & (y >= max(box.y0, (1 - bottom) * height)) & (y <= min(box.y1, (1 - top) * height)))
            for i in np.flatnonzero(hit):
                row = rows[i]
                if row is not None:
                    selected.update(map(int, row if isinstance(row, (tuple, list)) else [row]))
        return dict(rows=sorted(selected), snapshot=snapshot)

    def pick_result(self, index, x, y):
        from matplotlib.backend_bases import MouseEvent

        history = self._project['meta'].get('results', [])
        if self._pickable_plot is None or not 0 <= index < len(history):
            raise ValueError('当前图形没有可定位的来源观测。')
        record, figure, picked, snapshot = self._pickable_plot
        if history[index] is not record or 'png' not in record or record['source'] is None:
            raise ValueError('当前图形没有可定位的来源观测。')
        name = record['source']
        if snapshot_id(self._frame(name), {}) != snapshot:
            raise ValueError('来源工作表已更改或筛选视图已变化，请重新绘图。')
        if not all(0 <= value <= 1 for value in (x, y)):
            raise ValueError('选点位置超出图形范围。')
        picked.clear()
        width, height = figure.canvas.get_width_height()
        event = MouseEvent('button_press_event', figure.canvas, x * width, (1 - y) * height, button=1)
        figure.canvas.callbacks.process(event.name, event)
        if not picked:
            return None
        rows = picked[0]
        return dict(name=name, rows=[int(row) for row in rows] if isinstance(rows, (tuple, list)) else [int(rows)])

    def export_analysis_chart(self, name, method, columns, filename, *, parameters=None):
        suffix = Path(filename).suffix.lower()
        if suffix not in {'.png', '.pdf'}:
            raise ValueError('请指定 .png 或 .pdf 文件。')
        result, _ = self._analyze(name, method, columns, parameters or {})
        figure = self._analysis_figure(method, result, parameters or {})
        if figure is None:
            raise ValueError('此分析没有可导出的图形。')
        with atomic_output(filename) as temporary:
            figure.savefig(temporary, bbox_inches='tight')

    def _render_result_figures(self, method, result, options, kinds, primary_png, cancel):
        from project_results import MAX_RESULT_FIGURE_BYTES, figure_png

        if method in ('time_series', 'dated_time_series'):
            from time_series_analysis_plots import available_charts
            available = set(available_charts(result['tables']))
            missing = [kind for kind in kinds if kind not in available]
            if missing:
                raise ValueError('所选时间序列图形不可用：' + '、'.join(missing) + '。')
        figures = []
        for i, kind in enumerate(kinds):
            if cancel is not None and cancel.is_set():
                raise InterruptedError('分析已取消。')
            if i == 0:
                png = primary_png
            else:
                # Regression's adapter reads the requested kind from its model/prediction tuple.
                fitted = (*result[:2], kind) if method.startswith('regression_') else result
                figure = self._analysis_figure(method, fitted, {**options, 'chart': kind})
                png = figure_png(figure) if figure is not None else None
            if png is None:
                raise ValueError(f'无法生成选中的图形：{kind}。')
            if len(png) > MAX_RESULT_FIGURE_BYTES:
                raise ValueError('工程附图超过单图容量限制。')
            figures.append(dict(id=kind, kind=kind, png=png))
        return figures

    @staticmethod
    def _figure_choices(figures):
        choices = []
        for figure in figures:
            choice = dict(id=figure['id'], kind=figure['kind'])
            if isinstance(figure.get('style'), dict):
                choice['style'] = figure['style']
            choices.append(choice)
        return choices

    def _record_result(self, name, method, columns, blocks, *,
                       parameters, png=None, chart=None, figures=None, cancel=None):
        from project_results import report_block, report_bytes
        from stat_table import StatTable

        if method in ('scatter', 'plot_builder', 'time_anomalies'):
            title = {'scatter': '散点图', 'plot_builder': '通用绘图器',
                     'time_anomalies': '时序数据异常值处理'}[method]
        else:
            title = analysis_catalog()[method]['label']
        record = dict(source=name, source_label=name, title=title,
                      columns=[str(self._series(name, col).name) for col in columns],
                      parameters={key: str(value) for key, value in parameters.items()},
                      time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                      blocks=[report_block(block, '\n') for block in blocks])
        for index, block in enumerate(blocks):
            if isinstance(block, StatTable) and block.result_role is not None:
                record['parameters'][f'{block.result_role}_block'] = str(index)
        if record['blocks']:
            report_bytes(record['blocks'], title)
        # Track the exact working frame without retaining a full old worksheet
        # or adding a field to the archive. Multi-source/model/DOE contexts
        # cannot be established by the identity of this sheet alone.
        if (columns and name not in self._views and not method.startswith('doe_')
                and method != 'discriminant_prediction'
                and not any(parameters.get(key) for key in ('baseline', 'prediction_dataset'))):
            record['_source_frame'] = ref(self._frame(name))
        if png is not None:
            record['png'] = png
        if chart is not None:
            record['chart'] = chart
        if figures is not None:
            record['figures'] = figures
            record['_live_figure_id'] = figures[0]['id']
        # No project state has changed while creating the galleries or report.
        if cancel is not None and cancel.is_set():
            raise InterruptedError('分析已取消。')
        history = self._project['meta'].setdefault('results', [])
        history.append(record)
        return len(history) - 1

    def _remember_gallery(self, key, record, result, options):
        # The archive is rendered with its original options and prediction,
        # never from the mutable current view. Keep at most the existing
        # fit-cache scope and never serialize model objects.
        self._gallery_context.pop(key, None)
        if record.get('figures'):
            self._gallery_context[key] = record, result, options.copy()

    @staticmethod
    def _result_uid(record):
        from uuid import uuid4

        if 'result_id' not in record:
            record['result_id'] = uuid4().hex
        return record['result_id']

    @staticmethod
    def _layout_figure_uid(record):
        from uuid import uuid4

        if 'png' not in record and record.get('figures'):
            return record['figures'][0]['id']
        if '_live_figure_id' in record:
            return record['_live_figure_id']
        if 'live_snapshot_id' not in record:
            record['live_snapshot_id'] = uuid4().hex
        return record['live_snapshot_id']

    @staticmethod
    def _detach_live_figure(record):
        record.pop('_live_figure_id', None)
        record.pop('live_snapshot_id', None)
        record.pop('chart_style', None)

    def _layout_copies(self):
        for layout in self._project['meta'].get('layouts', ()):
            yield from layout.get('cells', {}).values()

    def layout_list(self):
        return [item['name'] for item in self._project['meta'].get('layouts', [])]

    def _layout(self, name):
        for item in self._project['meta'].get('layouts', []):
            if item['name'] == name:
                return item
        raise ValueError('找不到多图布局。')

    def layout_graphs(self):
        return [item for item in self.result_history() if item['has_graph']]

    def layout_state(self, name):
        from io import BytesIO
        from graph_layout import render_page

        layout = self._layout(name)
        dpi = min(96, 25.4 * 1000 / max(layout['width'], layout['height']))
        page, boxes = render_page(layout, dpi)
        bounds = [[x / page.width, y / page.height, (right - x) / page.width, (bottom - y) / page.height]
                  for x, y, right, bottom in boxes]
        with BytesIO() as stream:
            page.save(stream, 'PNG')
            preview = b64encode(stream.getvalue()).decode('ascii')
        return {**layout, 'cells': {str(index): graph['name'] for index, graph in layout['cells'].items()},
                'preview': preview, 'bounds': bounds}

    def configure_layout(self, name, settings):
        from graph_layout import geometry, new_layout, resize_grid

        original = new_layout() if name is None else self._layout(name)
        editable = set(original) - {'cells'}
        if not set(settings).issubset(editable):
            raise ValueError('多图布局设置无效。')
        updated = {**original, **settings}
        geometry(updated)
        updated['name'] = updated['name'].strip()
        if not updated['name'] or (updated['name'] != name and updated['name'] in self.layout_list()):
            raise ValueError('请输入唯一的布局名称。')
        if (original['rows'], original['columns']) != (updated['rows'], updated['columns']):
            position_source = dict(updated, columns=original['columns'], rows=original['rows'])
            updated = resize_grid(position_source, updated['rows'], updated['columns'])
        layouts = self._project['meta'].setdefault('layouts', [])
        if name is None:
            layouts.append(updated)
        else:
            layouts[layouts.index(original)] = updated
        return updated['name']

    def edit_layout_cell(self, name, action, target, source=None):
        from graph_layout import move_graph

        layout = self._layout(name)
        cells = layout['cells']
        if type(target) is not int or not 0 <= target < layout['rows'] * layout['columns']:
            raise ValueError('无效的布局位置。')
        if action == 'add':
            if target in cells:
                raise ValueError('该位置已有图形，请先移除或移动。')
            if type(source) is not int:
                raise ValueError('请选择工程图形。')
            record = self._result(source)
            png = self._primary_result_png(record)
            if png is None:
                raise ValueError('该结果没有图形快照。')
            cells[target] = dict(name=record.get('saved_name') or record['title'],
                                 source=record['source_label'], analysis=record['title'], png=png,
                                 result_id=self._result_uid(record), figure_id=self._layout_figure_uid(record))
        elif action == 'move':
            if source not in cells:
                raise ValueError('请选择有图形的来源位置。')
            move_graph(cells, source, target)
        elif action == 'remove':
            cells.pop(target, None)
        else:
            raise ValueError('请选择布局编辑操作。')

    def remove_layout(self, name):
        self._project['meta']['layouts'].remove(self._layout(name))

    def layout_dib(self, name, dpi):
        from graph_layout import page_dib

        return page_dib(self._layout(name), dpi)

    def export_layout(self, name, dpi, filename):
        from graph_layout import export_page

        export_page(self._layout(name), dpi, filename)
        return str(filename)

    def result_history(self):
        return [dict(index=index, title=record['title'], source=record['source_label'], sheet=record['source'],
                     time=record['time'], has_report=bool(record['blocks']),
                     has_graph=any(key in record for key in ('png', 'chart', 'figures')),
                     **self._prediction_context(record))
                for index, record in enumerate(self._project['meta'].get('results', []))]

    def clear_graphs(self):
        records = self._project['meta'].get('results', [])
        for record in records:
            self._detach_live_figure(record)
            record.pop('png', None)
            record.pop('chart', None)
            record.pop('figures', None)
            record.pop('saved_name', None)
        self._rotatable_plot = self._pickable_plot = None
        for graph in self._layout_copies():
            graph.pop('result_id', None)
            graph.pop('figure_id', None)
        self._project['meta']['results'] = [record for record in records if record['blocks']]
        return self.result_history()

    def _result(self, index):
        records = self._project['meta'].get('results', [])
        if not 0 <= index < len(records):
            raise ValueError('无效的工程结果。')
        return records[index]

    def _figure_editable(self, record):
        chart = record.get('chart')
        if isinstance(chart, dict) and chart.get('kind') in ('scatter', 'time_trend', 'line_axes', 'builder_scatter', 'distribution', 'comparison'):
            return True
        if self._regression_fit is not None and self._regression_fit[0] is record:
            return True
        if self._pca_chart_controls(record) is not None:
            return True
        if self._time_series_result is not None and self._time_series_result[0] is record:
            return True
        return False

    def result_source(self, index):
        record = self._result(index)
        name, label = record['source'], record['source_label']
        if name is None or name not in self._project:
            return dict(label=label, status='missing' if label else 'unknown')
        if record.get('prediction_sheet'):
            return dict(label=label, status='unknown')
        known = record.get('_source_frame')
        if isinstance(known, ref):
            # Provenance was recorded only for unfiltered calculations. The
            # user's current filter changes the view, not the original data.
            frame = self._project[name]['table']
            return dict(label=label, status='current' if known() is frame else 'historical')
        # Do not eagerly hash entire sheets or infer provenance from a
        # matching name when a result was loaded from a saved project.
        return dict(label=label, status='unknown')

    def result_snapshot(self, index, report_limit=None):
        record = self._result(index)
        image = b64encode(record['png']).decode('ascii') if 'png' in record else None
        figures = {'figures': self._figure_choices(record['figures'])} if 'figures' in record else {}
        chart = record.get('chart')
        # Editable line graphs display the standard PNG; the frozen vector
        # data is private to the renderer and never sent across the bridge.
        interactive = chart if chart and chart.get('kind') not in ('line_axes', 'builder_scatter', 'distribution', 'comparison') else None
        if interactive and interactive['kind'] == 'time_trend' and interactive['data'].get('line_guides'):
            from line_guides import interactive_guides

            interactive = dict(interactive, data=interactive_guides(interactive['data']))
        return dict(title=record['title'], source=record['source_label'], png=image, chart=interactive,
                    result_id=self._result_uid(record),
                    **figures, **self._matrix_controls(record), **self._prediction_context(record),
                    discriminant_prediction=self._discriminant is not None and self._discriminant[2] is record,
                    regression=self._regression_controls(record),
                    pca_chart=self._pca_chart_controls(record),
                    optimization_chart=self._optimization_chart_controls(record),
                    binary_followup=self._binary_followup(record),
                    taguchi_followup=self._taguchi_followup(record),
                    time_series_chart=self._time_series_controls(record),
                    rotatable=self._rotatable_plot is not None and self._rotatable_plot[0] is record and bool(image),
                    pickable=self._pickable_plot is not None and self._pickable_plot[0] is record and bool(image)
                    and bool(getattr(self._pickable_plot[1], '_source_points', None)),
                    chart_style=((record.get('chart') or {}).get('data', {}).get('style') if isinstance(record.get('chart'), dict) else None) or record.get('chart_style'),
                    figure_editable=self._figure_editable(record),
                    factor_writeback='factor_source_snapshot' in record['parameters'] and record['source'] is not None,
                    mca_export=(self._mca_details is not None and self._mca_details[0] is record
                                or 'mca_source_snapshot' in record['parameters'] and record['source'] is not None),
                    cluster_writeback='cluster_source_snapshot' in record['parameters'] and record['source'] is not None,
                    cluster_plot='cluster_plot_columns' in record['parameters'] and record['source'] is not None,
                    report=[
                        dict(kind='table', title=block['title'], headers=block['headers'],
                             rows=[[wire_cell(cell) for cell in row] for row in block['values'][:report_limit]],
                             display=block['display'][:report_limit], total_rows=len(block['display']))
                        if 'headers' in block else dict(kind='text', text=block['text'])
                        for block in record['blocks']])

    def _taguchi_followup(self, record):
        from web_taguchi import TAGUCHI_BEST, TAGUCHI_DYNAMIC, TAGUCHI_NOISE, TAGUCHI_STATIC

        source = record['source']
        if source is None or len(record['columns']) != 1:
            return None
        metadata = self._project.get(source, {}).get('meta', {}).get('doe', {})
        taguchi = metadata.get('design', {}).get('taguchi')
        if not taguchi:
            return None
        title = record['title']
        actions = {}
        if title in (TAGUCHI_STATIC['label'], TAGUCHI_DYNAMIC['label']):
            actions['doe_taguchi_best'] = {}
            if taguchi['noise_columns']:
                actions['doe_taguchi_noise'] = {'sn_kind': record['parameters'].get('sn_kind', 'smaller')}
        elif title == TAGUCHI_NOISE['label'] and taguchi['noise_columns']:
            if taguchi['kind'] == 'static':
                actions['doe_taguchi_noise_model'] = {}
        elif title == TAGUCHI_BEST['label'] and 'prediction_terms' in record['parameters']:
            actions['doe_taguchi_prediction'] = {
                'terms': record['parameters']['prediction_terms'],
                'confidence': float(record['parameters'].get('confidence', .95)),
            }
        return dict(source=source, column=record['columns'][0], actions=actions) if actions else None

    def _binary_followup(self, record):
        if self._binary_rsm_fit is None or self._binary_rsm_fit[0] is not record or record['source'] is None:
            return None
        return dict(source=record['source'], columns=record['columns'], order=self._binary_rsm_fit[1]['model_order'])

    def _optimization_chart_controls(self, record):
        if self._rsm_optimization_view is None or self._rsm_optimization_view[0] is not record:
            return None
        result = self._rsm_optimization_view[1]
        if result['status'] not in ('success', 'infeasible'):
            return None
        factors, bounds, _, responses = result['_contour']
        axes = [dict(id=factor.factor_id, name=factor.name) for factor in factors
                if factor.factor_id in bounds and bounds[factor.factor_id][0] < bounds[factor.factor_id][1]]
        if len(axes) < 2:
            return None
        saved = record['parameters']
        first = saved.get('main_factor') or axes[0]['id']
        second = saved.get('interaction_factor') or next(axis['id'] for axis in axes if axis['id'] != first)
        return dict(factors=axes, responses=list(responses), options=dict(
            plot_response=saved.get('plot_response') or next(iter(responses)), main_factor=first, interaction_factor=second))

    def update_optimization_chart(self, index, options):
        from project_results import figure_png

        record = self._result(index)
        controls = self._optimization_chart_controls(record)
        if controls is None:
            raise ValueError('请先运行可绘制等高线的响应面优化。')
        if set(options) != set(controls['options']):
            raise ValueError('请选择响应和两个等高线轴。')
        axes = {factor['id'] for factor in controls['factors']}
        first, second = options['main_factor'], options['interaction_factor']
        if options['plot_response'] not in controls['responses'] or first not in axes or second not in axes or first == second:
            raise ValueError('请选择参与优化的响应和两个不同的未固定因子。')
        figure = self._analysis_figure('doe_continuous_rsm_optimization', self._rsm_optimization_view[1], options)
        record['png'] = figure_png(figure)
        record['parameters'].update(options)
        return self.result_snapshot(index, report_limit=100)

    def _pca_chart_controls(self, record):
        from web_pca import PCA

        for method, (entry, result, frame, options) in self._pca_views.items():
            if entry is record:
                model = result if method == 'pca' else result[0]
                charts = next(field['choices'] for field in PCA['parameters'] if field['id'] == 'chart')
                if model.n_components < 2:
                    charts = [chart for chart in charts if chart not in ('score', 'loading', 'biplot')]
                return dict(options=options, charts=charts, components=model.n_components,
                            columns=list(map(str, frame.columns)))
        return None

    def _time_series_controls(self, record):
        from time_series_analysis_plots import available_charts

        if self._time_series_result is None or self._time_series_result[0] is not record:
            return None
        _, _, result, _ = self._time_series_result
        return dict(chart=record['parameters'].get('chart', 'series'),
                    charts=[*available_charts(result['tables']), '无'])

    def update_time_series_chart(self, index, chart):
        from project_results import figure_png

        record = self._result(index)
        controls = self._time_series_controls(record)
        if controls is None or chart not in controls['charts']:
            raise ValueError('请选择当前时间序列结果可用的图形。')
        _, method, result, source_snapshot = self._time_series_result
        picked = []
        figure = self._analysis_figure(method, result, {'chart': chart}, on_pick=picked.append)
        png = figure_png(figure) if figure is not None else None
        self._detach_live_figure(record)
        if png is None:
            record.pop('png', None)
        else:
            record['png'] = png
        record['parameters']['chart'] = chart
        self._pickable_plot = (record, figure, picked, source_snapshot) if figure is not None else None
        return self.result_snapshot(index, report_limit=100)

    def update_pca_chart(self, index, options):
        from project_results import figure_png

        record = self._result(index)
        controls = self._pca_chart_controls(record)
        if controls is None:
            raise ValueError('请先重新运行 PCA 拟合或投影。')
        if set(options) != set(controls['options']) or options['chart'] not in controls['charts']:
            raise ValueError('请选择有效的 PCA 图形。')
        if any(type(options[axis]) is not int for axis in ('pc_x', 'pc_y')):
            raise ValueError('主成分编号必须为整数。')
        if options['confidence'] not in ('0.95', '0.99'):
            raise ValueError('轮廓覆盖率请选择 95% 或 99%。')
        method, (_, result, frame, _) = next(
            (method, view) for method, view in self._pca_views.items() if view[0] is record)
        figure = self._analysis_figure(method, result, self._pca_render_options(method, result, frame, options))
        png = figure_png(figure) if figure is not None else None
        self._detach_live_figure(record)
        if png is None:
            record.pop('png', None)
        else:
            record['png'] = png
        record['parameters'].update({key: str(value) for key, value in options.items() if key != 'color'})
        self._pca_views[method] = record, result, frame, options.copy()
        return self.result_snapshot(index, report_limit=100)

    @staticmethod
    def _pca_render_options(method, result, frame, options):
        figure_options = options.copy()
        color = options.get('color')
        if color is not None:
            if type(color) is not int or not 0 <= color < frame.shape[1]:
                raise ValueError('请选择有效的分类列。')
            data = result.training if method == 'pca' else result[1]
            positions = data.source['source_row'].to_numpy(dtype=int) - 1
            figure_options['labels'] = frame.iloc[positions, color].to_numpy(dtype=object)
        return figure_options

    @staticmethod
    def _prediction_link(record):
        """Current prediction target for a regression result, old or new."""
        sheet = record.get('prediction_sheet')
        if sheet is None:
            # Records saved before the metadata field kept the target only in
            # the parameters; it is a live link only when the stored report
            # actually carries the prediction table.
            sheet = record.get('parameters', {}).get('prediction_dataset')
            if sheet and not any('预测工作表' in block.get('headers', ())
                                 for block in record.get('blocks', ())):
                sheet = None
        return sheet or None

    def _prediction_context(self, record):
        parameters = record.get('parameters', {})
        sheet = self._prediction_link(record)
        if sheet and sheet in self._project:
            return dict(prediction_sheet=sheet,
                        prediction_weight=parameters.get('prediction_weight') or None)
        return {}

    def _regression_controls(self, record):
        if self._regression_fit is None or self._regression_fit[0] is not record:
            return None
        _, method, (model, _, chart), _ = self._regression_fit
        field = next(field for field in analysis_catalog()[method]['parameters'] if field['id'] == 'chart')
        return dict(chart=chart, charts=field['choices'], weighted=model.model == 'WLS',
                    **self._prediction_context(record))

    def update_regression_result(self, index, chart, prediction_sheet=None, prediction_weight=None):
        from project_results import figure_png, report_block, report_bytes
        from regression_report import TABLE_TITLES
        from web_regression import prediction_report

        record = self._result(index)
        controls = self._regression_controls(record)
        if controls is None:
            raise ValueError('请先拟合回归模型。')
        if chart not in controls['charts']:
            raise ValueError('请选择此模型可用的诊断图。')
        _, method, (model, prediction, _), source_snapshot = self._regression_fit
        blocks = record['blocks']
        parameters = {**record['parameters'], 'chart': chart}
        source = record.get('prediction_sheet')
        if prediction_sheet is not None:
            alpha = float(parameters.get('alpha', '.05'))
            frame = self._frame(prediction_sheet)
            weight = prediction_weight or None
            # Compute everything first; a rejected chart must leave the stored
            # prediction target, report and parameters untouched.
            prediction = model.predict(frame, alpha=alpha, weight=weight)
            blocks = [block for block in blocks if block.get('title') != TABLE_TITLES['prediction']]
            blocks.append(report_block(prediction_report(prediction, prediction_sheet, weight,
                                                         controls['weighted']), '\n'))
            report_bytes(blocks, record['title'])
            parameters.update(prediction_dataset=prediction_sheet, prediction_weight=weight or '')
            source = prediction_sheet
        data = model, prediction, chart
        picked = []
        figure = self._analysis_figure(method, data, parameters, on_pick=picked.append)
        png = figure_png(figure) if figure is not None else None
        self._detach_live_figure(record)
        record['blocks'] = blocks
        record['parameters'] = parameters
        if prediction_sheet is not None:
            # The report now also contains an external prediction snapshot.
            # Deleting its live sheet link cannot make this a single-source result.
            record.pop('_source_frame', None)
        if source is not None:
            record['prediction_sheet'] = source
        else:
            record.pop('prediction_sheet', None)
        if png is None:
            record.pop('png', None)
        else:
            record['png'] = png
        self._pickable_plot = (record, figure, picked, source_snapshot) if png else None
        self._regression_fit = record, method, data, source_snapshot
        return self.result_snapshot(index, report_limit=100)

    def _result_table(self, index, block_index):
        blocks = self._result(index)['blocks']
        if not 0 <= block_index < len(blocks):
            raise ValueError('无效的结果表格位置。')
        block = blocks[block_index]
        if 'display' not in block:
            raise ValueError('该结果不是表格。')
        return block

    def result_table_page(self, index, block_index, offset, limit):
        if offset < 0 or not 1 <= limit <= 500:
            raise ValueError('无效的结果分页参数。')
        return self._result_table(index, block_index)['display'][offset:offset + limit]

    def export_correspondence_details(self, name, columns, filename):
        from correspondence_analysis import multiple_correspondence

        labels = [self._series(name, column).name for column in columns]
        result = multiple_correspondence(self._frame(name), labels)
        self._write_mca_details(result, filename)

    @staticmethod
    def _write_mca_details(result, filename):
        import csv
        from correspondence_report import write_details

        if Path(filename).suffix.lower() != '.csv':
            raise ValueError('请指定 .csv 文件。')
        with atomic_output(filename) as temporary, open(temporary, 'w', newline='', encoding='utf-8-sig') as stream:
            write_details(csv.writer(stream), result)

    def export_mca_result(self, index, filename):
        record = self._result(index)
        if self._mca_details is not None and self._mca_details[0] is record:
            self._write_mca_details(self._mca_details[1], filename)
            return
        name = record['source']
        expected = record['parameters'].get('mca_source_snapshot')
        if not name or not expected or snapshot_id(self._frame(name), {}) != expected:
            raise ValueError('来源工作表已更改，请重新运行多重对应分析。')
        columns = [int(value) for value in record['parameters']['mca_columns'].split(',')]
        self.export_correspondence_details(name, columns, filename)

    def _cluster_plot_source(self, index):
        record = self._result(index)
        name = record['source']
        parameters = record['parameters']
        if not name or not parameters.get('cluster_plot_columns'):
            raise ValueError('此结果没有可定位的聚类散点。')
        self._frame(name)
        frame = self._project[name]['table']
        if snapshot_id(frame, {}) != parameters.get('cluster_source_snapshot'):
            raise ValueError('来源工作表已更改，请恢复原数据或重新运行聚类。')
        return name, frame, record

    @staticmethod
    def _result_role_table(result, role, legacy_title):
        blocks = result['blocks']
        position = result['parameters'].get(f'{role}_block')
        if position is None:
            return next((block for block in blocks if block.get('title') == legacy_title), None)
        try:
            index = int(position)
        except ValueError:
            return None
        if 0 <= index < len(blocks) and 'headers' in blocks[index]:
            return blocks[index]
        return None

    @staticmethod
    def _cluster_assignment_table(result):
        role = 'cluster_assignments'
        block = Workspace._result_role_table(result, role, '聚类归属')
        if block is None or len(block['headers']) not in (2, 3):
            raise ValueError('聚类归属结果无效。')
        legacy_headers = ['来源行号', '聚类编号', '中心距离'][:len(block['headers'])]
        if f'{role}_block' not in result['parameters'] and block['headers'] != legacy_headers:
            raise ValueError('聚类归属结果无效。')
        return block

    def cluster_plot_data(self, index):
        _, frame, record = self._cluster_plot_source(index)
        x, y = map(int, record['parameters']['cluster_plot_columns'].split(','))
        block = self._cluster_assignment_table(record)
        if len(block['headers']) != 3:
            raise ValueError('聚类归属结果无效。')
        grouped = {}
        for row, cluster, _ in block['values']:
            if not isinstance(row, Integral) or not 1 <= row <= len(frame) or not isinstance(cluster, Integral):
                raise ValueError('聚类归属结果包含无效行号或编号。')
            grouped.setdefault(cluster, []).append(row)
        groups = []
        for cluster, rows in sorted(grouped.items()):
            indices = np.asarray(rows, dtype='<u4')
            coordinates = frame.iloc[indices.astype(np.intp) - 1, [x, y]].to_numpy(dtype='<f8')
            groups.append(dict(label=f'簇 {cluster}', rows=b64encode(indices.tobytes()).decode('ascii'),
                               points=b64encode(coordinates.tobytes(order='C')).decode('ascii')))
        return dict(x_label=str(frame.columns[x]), y_label=str(frame.columns[y]),
                    count=sum(map(len, grouped.values())), groups=groups)

    def cluster_plot_locate(self, index, row, *, visible=False):
        name, frame, _ = self._cluster_plot_source(index)
        if not isinstance(row, Integral) or not 1 <= row <= len(frame):
            raise ValueError('无效的来源行号。')
        if visible:
            if name in self._views:
                positions = self._views[name][1]
                location = int(np.searchsorted(positions, row - 1))
                if location >= len(positions) or positions[location] != row - 1:
                    raise ValueError('来源行被当前筛选隐藏，请先清除筛选。')
                row = location + 1
            return dict(name=name, row=row)
        return name

    def write_factor_scores(self, index):
        result = self._result(index)
        name = result['source']
        expected = result['parameters'].get('factor_source_snapshot')
        if not name or not expected:
            raise ValueError('此结果没有可写回的来源工作表。')
        record = self._editable_record(name, allow_filtered=True)
        frame = record['table']
        if snapshot_id(frame, {}) != expected:
            raise ValueError('来源工作表已更改，请重新运行因子分析。')
        role = 'factor_scores'
        block = self._result_role_table(result, role, '因子得分')
        if block is None or len(block['headers']) < 2:
            raise ValueError('因子得分结果无效。')
        if f'{role}_block' not in result['parameters'] and block['headers'][0] != '来源行号':
            raise ValueError('因子得分结果无效。')
        scores = np.full((len(frame), len(block['headers']) - 1), np.nan)
        for row, *values in block['values']:
            if not isinstance(row, Integral) or not 1 <= row <= len(frame):
                raise ValueError('因子得分结果包含无效行号。')
            scores[row - 1] = values
        updated = frame.copy(deep=False)
        for i, values in enumerate(scores.T, start=1):
            base, suffix = f'因子{i}得分', 2
            column = base
            while column in updated.columns:
                column = f'{base}_{suffix}'
                suffix += 1
            updated[column] = values
        self._replace_frame(name, record, updated, preserve_filter=True)
        return name

    def write_cluster_assignments(self, index):
        result = self._result(index)
        name = result['source']
        snapshot = result['parameters'].get('cluster_source_snapshot')
        if not name or not snapshot:
            raise ValueError('此结果没有可写回的来源工作表。')
        record = self._editable_record(name, allow_filtered=True)
        frame = record['table']
        if snapshot_id(frame, {}) != snapshot:
            raise ValueError('来源工作表已更改，请重新聚类。')
        block = self._cluster_assignment_table(result)
        updated = frame.copy(deep=False)
        has_distance = len(block['headers']) == 3
        labels = pd.array([pd.NA] * len(frame), dtype='Int64')
        distances = np.full(len(frame), np.nan) if has_distance else None
        for row, label, *distance in block['values']:
            if not isinstance(row, Integral) or not 1 <= row <= len(frame) or not isinstance(label, Integral):
                raise ValueError('聚类归属结果包含无效行号或编号。')
            labels[row - 1] = label
            if has_distance:
                distances[row - 1] = distance[0]
        columns = [('K-means 聚类编号', labels), ('K-means 中心距离', distances)] if has_distance else [('聚类编号', labels)]
        for base, values in columns:
            column, suffix = base, 2
            while column in updated.columns:
                column = f'{base}_{suffix}'
                suffix += 1
            updated[column] = values
        self._replace_frame(name, record, updated, preserve_filter=True)
        return name

    def result_table_to_dataset(self, index, block_index):
        block = self._result_table(index, block_index)
        values = pd.DataFrame(block['values'], columns=block['headers'], dtype=object)
        # 混有缺失值的整数列可能被推断成浮点列，保留大整数的原始精度。
        for column in range(values.shape[1]):
            data = values.iloc[:, column]
            if not any(isinstance(cell, Integral) and abs(cell) >= 2**53 for cell in data):
                values.isetitem(column, data.infer_objects())
        return self._add({block['title'] or '分析结果': values})[0]

    def export_result_table(self, index, block_index, filename):
        suffix = Path(filename).suffix.lower()
        if suffix not in {'.csv', '.xlsx', '.png'}:
            raise ValueError('请选择 CSV、XLSX 或 PNG 文件。')
        block = self._result_table(index, block_index)
        if suffix == '.png':
            from project_results import restore_block
            from stat_table import export_png

            table, _ = restore_block(block)
            export_png(table, filename)
        else:
            frame = pd.DataFrame(block['values'], columns=block['headers'], dtype=object)
            with atomic_output(filename) as temporary:
                save_frame(frame, temporary, index=False)
        return str(filename)

    def result_table_clipboard(self, index, block_index):
        from project_results import restore_block
        from stat_table import clipboard_tsv

        table, _ = restore_block(self._result_table(index, block_index))
        return clipboard_tsv(table)

    @staticmethod
    def _primary_result_png(record):
        if 'png' in record:
            return record['png']
        if 'figures' in record:
            return record['figures'][0]['png']
        return None

    def result_figure(self, index, figure_id):
        figure = next((item for item in self._result(index).get('figures', ()) if item['id'] == figure_id), None)
        if figure is None:
            raise ValueError('无效的工程附图。')
        return figure['png']

    def _style_result(self, index, result_id):
        record = self._result(index)
        if result_id is not None and self._result_uid(record) != result_id:
            raise ValueError('图形所属结果已变化，请重新打开图形选项。')
        return record

    @staticmethod
    def _archived_figure(record, figure_id):
        if figure_id == '__main__':
            return None
        figure = next((item for item in record.get('figures', ()) if item['id'] == figure_id), None)
        if figure is None:
            raise ValueError('无效的工程附图。')
        return figure

    def _style_target_uid(self, record, archived, expected=None):
        token = archived['id'] if archived is not None else self._layout_figure_uid(record)
        if archived is None and record.get('chart', {}).get('kind') in ('distribution', 'comparison'):
            token += ':' + str(record.get('_plot_revision', 0))
        if expected is not None and expected != token:
            raise ValueError('当前图形已更改，请重新打开图形选项。')
        return token

    def chart_style_controls(self, index, figure_id='__main__', result_id=None):
        record = self._style_result(index, result_id)
        archived = self._archived_figure(record, figure_id)
        token = self._style_target_uid(record, archived)
        chart = record.get('chart') if archived is None else None
        if isinstance(chart, dict):
            data = chart['data']
            style = dict(data.get('style') or {})
            if chart['kind'] in ('distribution', 'comparison'):
                return dict(mode='distribution', method=data['method'], figure_token=token,
                            initial=dict(distribution_options=dict(data['options'])),
                            can_fit=chart['kind'] == 'distribution' and len(data['values']) == 1 and not data['groups'],
                            dated=False, series_names=[])
            if 'line_guides' in data:
                style['line_guides'] = data['line_guides']
            if chart['kind'] == 'line_axes':
                style.setdefault('legend', data['options'].get('legend', True))
                style.setdefault('grid', data['options'].get('grid', False))
                style.setdefault('title', data['options'].get('title', ''))
                style.setdefault('xlabel', data['xlabel'])
                style.setdefault('x_min', data['options'].get('xmin'))
                style.setdefault('x_max', data['options'].get('xmax'))
                style['line_axes'] = data['settings']
                return dict(mode='line', initial=style, series_names=list(dict.fromkeys(data['names'].values())),
                            dated=data['dated'], figure_token=token, line_series=data['names'],
                            line_logy=data['options'].get('logy', False))
            if chart['kind'] in ('scatter', 'builder_scatter'):
                from scatter_trends import trend_settings

                if data.get('trendlines'):
                    style['trendlines'] = trend_settings(data)
                if chart['kind'] == 'builder_scatter':
                    for key, default in (('grid', False), ('legend', True)):
                        style.setdefault(key, data['options'].get(key, default))
                    return dict(mode='scatter', initial=style, series_names=[], dated=False, figure_token=token)
                names = [group['label'] for group in (data.get('groups') or [])]
                style['legend'] = bool(names and style.get('legend', data.get('show_legend', False)))
                style.setdefault('grid', data.get('grid', False))
                return dict(mode='scatter', initial=style, series_names=names, dated=False, figure_token=token)
            names = [series['name'] for series in data['series']]
            style.setdefault('legend', data['legend'])
            style.setdefault('grid', data['grid'])
            return dict(mode='trend', initial=style, series_names=names, dated=data['dated'], figure_token=token)
        style = dict((archived if archived is not None else record).get(
            'style' if archived is not None else 'chart_style') or {})
        figure = self._styled_matplotlib_figure(record, archived, style)
        style['legend'] = any(axis.get_legend() is not None and axis.get_legend().get_visible()
                              for axis in figure.axes)
        style['grid'] = any(line.get_visible() for axis in figure.axes
                            for line in (*axis.get_xgridlines(), *axis.get_ygridlines()))
        return dict(mode='matplotlib', initial=style, series_names=[], dated=False, figure_token=token)

    def update_result_figure_style(self, index, figure_id, style, result_id=None, figure_token=None):
        from project_results import MAX_RESULT_FIGURE_BYTES, figure_png, validate_chart_style

        record = self._style_result(index, result_id)
        archived = self._archived_figure(record, figure_id)
        self._style_target_uid(record, archived, figure_token)
        if archived is None and 'chart' in record:
            return self.update_chart_style(index, style, result_id, figure_token)
        clean = validate_chart_style(style)
        png = figure_png(self._styled_matplotlib_figure(record, archived, clean))
        if len(png) > MAX_RESULT_FIGURE_BYTES:
            raise ValueError('工程附图超过单图容量限制。')
        live_id = record.get('_live_figure_id')
        if archived is None:
            linked_id = self._layout_figure_uid(record)
            record['png'] = png
            record['chart_style'] = clean
            if live_id is not None:
                same = self._archived_figure(record, live_id)
                same['png'], same['style'] = png, clean
        else:
            linked_id = archived['id']
            archived['png'], archived['style'] = png, clean
            if live_id == linked_id:
                record['png'] = png
                record['chart_style'] = clean
        # Regenerating the raster invalidates the old figure's mouse geometry.
        # An unrelated archived image does not disable the current live plot.
        if (archived is None or live_id == linked_id) and self._pickable_plot is not None \
                and self._pickable_plot[0] is record:
            self._pickable_plot = None
        self._refresh_layout_png(record, linked_id, png)
        return self.result_snapshot(index, report_limit=100)

    def _refresh_layout_png(self, record, figure_id, png):
        key = self._result_uid(record)
        for graph in self._layout_copies():
            if graph.get('result_id') == key and graph.get('figure_id') == figure_id:
                graph['png'] = png

    def _gallery_options(self, key, record):
        context = self._gallery_context.get(key)
        if context is None or context[0] is not record:
            raise ValueError('此存档图只有快照，原始绘图上下文已不可用。')
        return context[1:]

    def _styled_matplotlib_figure(self, record, archived, style):
        from project_results import apply_chart_style

        if archived is None and 'png' not in record:
            raise ValueError('当前结果没有可编辑的当前图形。')
        if self._regression_fit is not None and self._regression_fit[0] is record:
            _, method, result, _ = self._regression_fit
            options = record['parameters']
            if archived is not None:
                result, options = self._gallery_options('regression', record)
                result = (*result[:2], archived['kind'])
            figure = self._analysis_figure(method, result, {**options, 'chart': result[2]})
        elif any(view[0] is record for view in self._pca_views.values()):
            method, view = next((name, item) for name, item in self._pca_views.items() if item[0] is record)
            _entry, result, frame, options = view
            if archived is not None:
                result, options = self._gallery_options(method, record)
                options = {**options, 'chart': archived['kind']}
            figure = self._analysis_figure(method, result, self._pca_render_options(method, result, frame, options))
        elif self._time_series_result is not None and self._time_series_result[0] is record:
            _, method, result, _ = self._time_series_result
            kind = archived['kind'] if archived is not None else self._time_series_controls(record)['chart']
            figure = self._analysis_figure(method, result, {'chart': kind})
        else:
            raise ValueError('此图只有保存的快照，原始绘图上下文已不可用。')
        if figure is None:
            raise ValueError('无法生成选中的图形。')
        return apply_chart_style(figure, style)

    def _trend_figure_from_encoded(self, data, style):
        from base64 import b64decode

        import numpy as np
        import pandas as pd
        from line_guides import trend_colors
        from matplotlib.dates import AutoDateLocator, ConciseDateFormatter, date2num
        from matplotlib.figure import Figure

        from project_results import apply_chart_style

        try:
            matrix = np.frombuffer(b64decode(data.get('data', ''), validate=True), dtype='<f8')
            series = data.get('series') or []
            axes_labels = data.get('axes') or []
            count = data.get('count')
            if type(count) is not int or count < 0 or len(series) == 0 or len(axes_labels) == 0:
                raise ValueError('无效的时间序列图结果。')
            width = len(series) + 1
            if matrix.size != count * width:
                raise ValueError('无效的时间序列图结果。')
            points = matrix.reshape(count, width)
            axis_indexes = []
            for item in series:
                axis = item.get('axis') if isinstance(item, dict) else None
                if not isinstance(item, dict) or not isinstance(item.get('name'), str) or type(axis) is not int or not 0 <= axis < len(axes_labels):
                    raise ValueError('无效的时间序列图结果。')
                axis_indexes.append(axis)
            if sorted(set(axis_indexes)) != list(range(len(axes_labels))):
                raise ValueError('无效的时间序列图结果。')
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('无效的时间序列图结果。') from exc

        figure = Figure(figsize=(10, 6), layout='constrained')
        figure.set_layout_engine('constrained')
        main = figure.add_subplot(111)
        axes = [main]
        for position in range(1, len(axes_labels)):
            ax = main.twinx()
            ax.spines['right'].set_position(('outward', (position - 1) * 70))
            axes.append(ax)
        if len(axes_labels) > 1:
            figure.set_size_inches(max(10, 10 + 1.15 * (len(axes_labels) - 1)), 6)

        dated = bool(data.get('dated'))
        raw_x = points[:, 0]
        if dated:
            if not np.isfinite(raw_x).all():
                raise ValueError('无效的时间序列图结果。')
            x = pd.to_datetime(raw_x, unit='ms', utc=True).tz_convert(None)
        else:
            x = raw_x
        colors = trend_colors(len(series))
        lines = []
        for index, (item, color) in enumerate(zip(series, colors)):
            line, = axes[item['axis']].plot(x, points[:, index + 1], label=item['name'], color=color)
            lines.append(line)
        main.set_title(str(data.get('title') or ''))
        main.set_xlabel(str(data.get('xlabel') or '样本序号'))
        main.grid(bool(data.get('grid', True)))
        if dated:
            locator = AutoDateLocator()
            main.xaxis.set_major_locator(locator)
            main.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        for i, (label, ax) in enumerate(zip(axes_labels, axes)):
            if data.get('line_guides') and len(axes) > 1:
                label = f"Y{data.get('axis_ids', range(1, len(axes) + 1))[i]} · {label}"
            ax.set_ylabel(str(label))
            from chart_style import style_axes
            style_axes(ax)
        style = style or {}
        # The shared style applies Figure-level bounds and top-level series
        # properties. Twin axes must keep their automatic ranges, so only
        # per-series entries are applied to the axes after the first one.
        # Axis titles belong to the encoded multi-axis contract (each axis keeps
        # its original label); x/y labels and grid apply to the primary axes so
        # twin axes neither duplicate them nor draw a second grid. The legend
        # is built after styling so its symbols reflect the visible series.
        shared = {key: value for key, value in style.items()
                  if key not in ('series_styles', 'ylabel', 'xlabel', 'legend', 'grid')}
        if dated:
            try:
                for bound in ('x_min', 'x_max'):
                    if shared.get(bound) is not None:
                        # The stored/ECharts time axis is Unix milliseconds.
                        date = pd.Timestamp(shared[bound], unit='ms', tz='UTC')
                        shared[bound] = date2num(date.to_datetime64())
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError('时间横轴范围须为有效的 Unix 毫秒。') from error
        if 'xlabel' in style:
            main.set_xlabel(str(style['xlabel']))
        if 'grid' in style:
            main.grid(bool(style['grid']))
        if data.get('line_guides'):
            shared.pop('y_min', None)
            shared.pop('y_max', None)
        apply_chart_style(figure, shared)
        series_styles = style.get('series_styles') or {}
        from project_results import matplotlib_line_style, matplotlib_marker

        for ax in axes:
            for line in ax.get_lines():
                merged = series_styles.get(line.get_label(), {})
                if 'color' in merged: line.set_color(merged['color'])
                if 'line_width' in merged: line.set_linewidth(merged['line_width'])
                if 'line_style' in merged: line.set_linestyle(matplotlib_line_style(merged['line_style']))
                if 'marker' in merged: line.set_marker(matplotlib_marker(merged['marker']))
                if 'marker_size' in merged: line.set_markersize(merged['marker_size'])
                if 'opacity' in merged: line.set_alpha(merged['opacity'])
        if data.get('line_guides'):
            from line_guides import draw_guides

            ids = data.get('axis_ids', range(1, len(axes) + 1))
            draw_guides(data, dict(zip(ids, axes)), lines)
            main.set_ylim(style.get('y_min'), style.get('y_max'))
        if style.get('legend', data.get('legend', True)):
            main.legend(handles=lines)
        from chart_style import apply_text_fonts

        apply_text_fonts(figure)
        return figure

    @staticmethod
    def _finish_scatter_axes(axes, options):
        from chart_style import apply_text_fonts

        axes.grid(bool(options.get('grid', False)))
        for orientation in ('x', 'y'):
            value = options.get(f'{orientation}_ref')
            if value is not None:
                (axes.axvline if orientation == 'x' else axes.axhline)(value, color='#7a8f8b', linestyle='--')
        # 参考线和拟合曲线均参与自动范围，最后仅覆盖用户指定的端点。
        axes.autoscale_view()
        axes.set(xlim=(options.get('x_min'), options.get('x_max')),
                 ylim=(options.get('y_min'), options.get('y_max')))
        apply_text_fonts(axes)

    def _scatter_figure_from_encoded(self, data, options, *, defer_axes=False):
        from matplotlib import colormaps
        from matplotlib.figure import Figure
        from project_results import apply_collection_marker, matplotlib_marker

        figure = Figure()
        axes = figure.subplots()
        size = float(options.get('marker_size', 8)) ** 2
        alpha = float(options.get('opacity', 0.72))
        marker = matplotlib_marker(options.get('marker'), collection=True) if 'marker' in options else 'o'
        if data.get('groups') is None:
            points = np.frombuffer(b64decode(data.get('points', '')), dtype='<f8').reshape(-1, 2) if data.get('points') else np.empty((0, 2))
            collection = axes.scatter(points[:, 0], points[:, 1], s=size, alpha=alpha,
                                      color=str(options.get('color', '#087f74')), label=None)
            apply_collection_marker(collection, marker)
        else:
            colors = colormaps['tab10']
            for group_index, group in enumerate(data['groups']):
                points = np.frombuffer(b64decode(group['points']), dtype='<f8').reshape(-1, 2)
                per = (options.get('series_styles') or {}).get(group['label'], {})
                group_marker = (matplotlib_marker(per['marker'], collection=True) if 'marker' in per else marker)
                group_color = per.get('color') or options.get('color') or colors(group_index % 10)
                collection = axes.scatter(
                    points[:, 0], points[:, 1], s=float(per.get('marker_size', options.get('marker_size', 8))) ** 2,
                    alpha=float(per.get('opacity', alpha)), color=group_color, label=group['label'])
                apply_collection_marker(collection, group_marker)
            # An explicit dialog choice must win over the payload's original
            # show_legend, otherwise turning the legend off has no effect.
            if (options.get('legend', options.get('show_legend', data.get('show_legend', False)))
                    and axes.get_legend_handles_labels()[0]):
                axes.legend()
        if options.get('title'):
            axes.set_title(str(options['title']))
        axes.set(xlabel=str(options.get('xlabel', data.get('x_label', ''))), ylabel=str(options.get('ylabel', data.get('y_label', ''))))
        if not defer_axes:
            self._finish_scatter_axes(axes, {**data, **options})
        return figure

    def export_result_figure(self, index, figure_id, filename):
        if Path(filename).suffix.lower() != '.png':
            raise ValueError('请选择 PNG 输出文件。')
        png = self.result_figure(index, figure_id)
        with atomic_output(filename) as temporary:
            Path(temporary).write_bytes(png)

    def export_result(self, index, filename):
        from project_results import restore_block

        record = self._result(index)
        png = self._primary_result_png(record)
        with atomic_output(filename) as temporary:
            if Path(filename).suffix.lower() == '.png' and png is not None:
                Path(temporary).write_bytes(png)
            elif Path(filename).suffix.lower() == '.txt' and record['blocks']:
                blocks = (restore_block(block) for block in record['blocks'])
                Path(temporary).write_text(''.join(str(block) + end for block, end in blocks), encoding='utf-8')
            else:
                raise ValueError('所选结果不支持该文件格式。')

    def remove_result(self, index):
        record = self._result(index)
        key = self._result_uid(record)
        for graph in self._layout_copies():
            if graph.get('result_id') == key:
                graph.pop('result_id', None)
                graph.pop('figure_id', None)
        self._gallery_context = {k: v for k, v in self._gallery_context.items() if v[0] is not record}
        if self._rotatable_plot is not None and self._rotatable_plot[0] is record:
            self._rotatable_plot = None
        if self._pickable_plot is not None and self._pickable_plot[0] is record:
            self._pickable_plot = None
        if self._time_series_result is not None and self._time_series_result[0] is record:
            self._time_series_result = None
        self._pca_views = {method: view for method, view in self._pca_views.items() if view[0] is not record}
        if self._rsm_optimization_view is not None and self._rsm_optimization_view[0] is record:
            self._rsm_optimization_view = None
        if self._binary_rsm_fit is not None and self._binary_rsm_fit[0] is record:
            self._binary_rsm_fit = None
        if self._mca_details is not None and self._mca_details[0] is record:
            self._mca_details = None
        if self._regression_fit is not None and self._regression_fit[0] is record:
            self._regression_fit = None
        meta = self._project['meta']
        navigation = self.project_navigation()
        selected = navigation['selected']
        if selected is not None and selected >= index:
            meta['navigation'] = {**navigation, 'selected': None if selected == index else selected - 1}
        del meta['results'][index]

    def export_sheet_reports(self, name, filename):
        from project_results import restore_block

        self._frame(name)
        reports = [record for record in self._project['meta'].get('results', [])
                   if record['source'] == name and record['blocks']]
        if not reports:
            raise ValueError('当前工作表没有统计报告。')
        if Path(filename).suffix.lower() != '.txt':
            raise ValueError('请选择 TXT 输出文件。')
        with atomic_output(filename) as temporary, open(temporary, 'w', encoding='utf-8') as stream:
            for record in reports:
                stream.write(f"{record['title']} · {record['time']}\n")
                for block in record['blocks']:
                    content, end = restore_block(block)
                    stream.write(str(content) + end)
                stream.write('\n')
        return str(filename)

    def export_project_graphs(self, filename):
        from matplotlib.backends.backend_pdf import PdfPages
        from project_results import snapshot_figure

        graphs = [png for record in self._project['meta'].get('results', [])
                  if (png := self._primary_result_png(record)) is not None]
        if not graphs:
            raise ValueError('工程没有可导出的图形快照。')
        if Path(filename).suffix.lower() != '.pdf':
            raise ValueError('请选择 PDF 输出文件。')
        with atomic_output(filename) as temporary, PdfPages(temporary) as pages:
            for png in graphs:
                pages.savefig(snapshot_figure(png))
        return str(filename)

    def _analyze(self, name, method, columns, options, *, cancel=None, fit_index=None, line_seed=None):
        blocks = []
        spec = analysis_catalog().get(method)
        if spec is None:
            raise ValueError(f'未知分析方法：{method}')
        fields = {field['id']: field for field in spec['parameters']}
        if options.keys() - fields.keys():
            raise ValueError('存在未识别的分析参数。')
        parameters = {key: field['default'] for key, field in fields.items()} | options
        for key, value in parameters.items():
            field = fields[key]
            if value is None:
                if field.get('required', field['default'] is not None):
                    raise ValueError(f'请输入{field["label"]}。')
            elif field['type'] == 'number':
                if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
                    raise ValueError(f'{field["label"]}必须为有限数字。')
                if key == 'alpha' and method != 'gage_rr_crossed' and not 0 < value < 1:
                    raise ValueError('显著性水平必须介于 0 和 1 之间。')
            elif field['type'] == 'boolean' and not isinstance(value, bool):
                raise ValueError(f'{field["label"]}必须为布尔值。')
            elif field['type'] == 'text' and not isinstance(value, str):
                raise ValueError(f'{field["label"]}必须为文本。')
            elif field['type'] == 'select' and value not in field['choices']:
                raise ValueError(f'{field["label"]}不在可选范围内。')
        if method == 'doe_continuous_rsm_optimization':
            from web_doe import optimize_continuous_rsm

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None:
                raise ValueError('请选择响应面设计工作表。')
            return optimize_continuous_rsm(record['table'], metadata, parameters, blocks.append), blocks
        if method in ('doe_binary', 'doe_binary_prediction', 'doe_binary_optimization'):
            from web_doe import analyze_binary, optimize_binary, predict_binary

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None or len(columns) != 2:
                raise ValueError('请选择 DOE 工作表及事件数和试验数列。')
            names = [self._series(name, column).name for column in columns]
            model = None
            if fit_index is not None:
                fit = self._result(fit_index)
                controls = self._binary_followup(fit)
                if (method == 'doe_binary' or controls is None or controls['source'] != name
                        or controls['columns'] != names or controls['order'] != parameters['order']):
                    raise ValueError('请选择当前二元响应面拟合对应的响应列及模型。')
                model = self._binary_rsm_fit[1]
                if snapshot_id(record['table'], metadata) != model['model_snapshot']:
                    raise ValueError('来源数据或设计已变化，请重新拟合二元响应面。')
            if method == 'doe_binary_optimization':
                return optimize_binary(record['table'], metadata, names, parameters, blocks.append, cancel,
                                       model=model), blocks
            if method == 'doe_binary_prediction':
                return predict_binary(record['table'], metadata, names, parameters, blocks.append, model=model), blocks
            return analyze_binary(record['table'], metadata, names, parameters, blocks.append), blocks
        if method == 'discriminant_prediction':
            from web_multivariate import discriminant_prediction

            self.discriminant_model_options()
            model, predictors, _ = self._discriminant
            if len(columns) != len(predictors):
                raise ValueError('请选择各训练变量的对应列。')
            labels = [self._series(name, index).name for index in columns]
            return discriminant_prediction(model, self._frame(name), labels, blocks.append), blocks
        if method == 'pca_explore':
            from web_pca import explore

            self.pca_model_options()
            if columns:
                raise ValueError('PCA 样本探索使用活动模型，请传入空列列表。')
            return explore(self._pca_model, self._frame(name), parameters, blocks.append), blocks
        if method == 'pca_projection':
            from web_pca import project

            self.pca_model_options()
            if columns:
                raise ValueError('投影按模型变量名称匹配，请传入空列列表。')
            return project(self._pca_model, self._frame(name), parameters, blocks.append), blocks
        if method in ('doe_mixture_fit', 'doe_mixture_prediction', 'doe_mixture_optimization', 'doe_mixture_plot'):
            from web_mixture import mixture_analysis

            record = self._unfiltered_record(name)
            metadata = record['meta']
            if 'mixture' not in metadata or len(columns) != len(spec['columns']):
                raise ValueError('请选择混料工作表及所需响应列。')
            column = self._series(name, columns[0]).name if columns else None
            return mixture_analysis(record['table'], metadata, column, parameters, blocks.append, method), blocks
        if method in ('doe_taguchi_static', 'doe_taguchi_dynamic',
                      'doe_taguchi_noise', 'doe_taguchi_noise_model',
                      'doe_taguchi_best', 'doe_taguchi_prediction'):
            from web_taguchi import analyze_taguchi

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None or len(columns) != 1:
                raise ValueError('请选择田口设计工作表和一个响应列。')
            return analyze_taguchi(record['table'], metadata, self._series(name, columns[0]).name,
                                   parameters, blocks.append, method), blocks
        if method == 'doe_variability':
            from web_doe_variability import analyze_variability

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None or not columns:
                raise ValueError('请选择设计工作表和一个或多个已声明的响应列。')
            names = [self._series(name, column).name for column in columns]
            return analyze_variability(record['table'], metadata, names,
                                       parameters, blocks.append), blocks
        if method in ('doe_power', 'doe_evaluate_design'):
            from web_doe import analyze_power, evaluate_design

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None or columns:
                raise ValueError('请选择具有设计元数据的 DOE 工作表。')
            if method == 'doe_evaluate_design':
                return evaluate_design(record['table'], metadata, blocks.append), blocks
            return analyze_power(record['table'], metadata, parameters, blocks.append), blocks
        if method == 'doe_overlay_contours':
            from web_doe import overlay_report

            record = self._unfiltered_record(name)
            metadata = record['meta'].get('doe')
            if metadata is None or columns:
                raise ValueError('请选择中心复合或 Box–Behnken 设计工作表。')
            return overlay_report(record['table'], metadata, parameters, blocks.append), blocks
        if method in ('doe_two_level', 'doe_general_factorial', 'doe_plackett_burman',
                      'doe_definitive_screening', 'doe_dsd_selection', 'doe_continuous_rsm',
                      'doe_continuous_rsm_prediction', 'doe_split_plot',
                      'doe_custom_factorial', 'doe_custom_screening'):
            from web_doe import (analyze, analyze_continuous_rsm, analyze_custom,
                                 analyze_definitive_screening, analyze_general,
                                 analyze_plackett_burman, analyze_split_plot, predict_continuous_rsm)

            self._unfiltered_record(name)
            metadata = self._project[name]['meta'].get('doe')
            if metadata is None or len(columns) != 1:
                raise ValueError('请选择设计工作表和一个响应列。')
            calculation = {'doe_two_level': analyze, 'doe_general_factorial': analyze_general,
                           'doe_plackett_burman': analyze_plackett_burman,
                           'doe_custom_factorial': analyze_custom, 'doe_custom_screening': analyze_custom,
                           'doe_definitive_screening': analyze_definitive_screening,
                           'doe_dsd_selection': analyze_definitive_screening,
                           'doe_continuous_rsm': analyze_continuous_rsm,
                           'doe_continuous_rsm_prediction': predict_continuous_rsm,
                           'doe_split_plot': analyze_split_plot}[method]
            if method in ('doe_custom_factorial', 'doe_custom_screening') and metadata['design']['design_type'] != method[4:]:
                raise ValueError('请选择与分析方法匹配的自定义设计工作表。')
            return calculation(self._frame(name), metadata, self._series(name, columns[0]).name,
                               parameters, blocks.append), blocks
        if 'run' in spec or 'run_frame' in spec:
            maximum = len(spec['columns'])
            minimum = maximum - spec.get('optional_columns', 0)
            if len(columns) < minimum or (len(columns) > maximum and not spec.get('multiple_columns')):
                raise ValueError('请选择所需的工作表列。')
            if 'baseline' in fields:
                baseline = parameters['baseline']
                if baseline and baseline == name:
                    raise ValueError('请选择其他工作表作为独立历史基线。')
                parameters['baseline'] = self._frame(baseline) if baseline else None
            selected = [self._series(name, column) for column in columns]
            if method in COMPARISON_PLOTS:
                from comparison_plots import render_menu

                return render_menu(self._frame(name), method, columns, parameters, blocks.append), blocks
            if 'run_frame' in spec:
                if method == 'attribute_agreement' and cancel is not None:
                    parameters['cancel_event'] = cancel
                if method == 'correlation_matrix' and cancel is not None:
                    parameters['cancel'] = cancel
                if 'prediction_dataset' in parameters:
                    destination = parameters['prediction_dataset']
                    parameters['prediction_sheet'] = destination
                    parameters['prediction_dataset'] = self._frame(destination) if destination else None
                    parameters['cancel'] = cancel
                if method in ('cluster_observations', 'kmeans', 'factor_analysis') and name in self._views:
                    parameters['row_positions'] = self._views[name][1]
                return spec['run_frame'](self._frame(name), [column.name for column in selected],
                                         parameters, blocks.append), blocks
            if method in ('pca', 'time_series', 'dated_time_series',
                          'process_capability', 'capability_compare_stage', 'capability_compare_time'):
                parameters['cancel'] = cancel
            elif cancel is not None:
                from web_advanced_spc import ANALYSES as advanced_spc_methods

                if method in advanced_spc_methods:
                    parameters['cancel'] = cancel
            if method == 'line_wide':
                from line_axes import freeze_line_bands, prepare_curves

                figure, stats = spec['run'](selected, dict(parameters, seed=0), blocks.append)
                ax = figure.axes[0]
                # Only columns actually plotted are editable; a wholly empty
                # column must not shift the original worksheet keys.
                ys = [i for i, s in zip(columns[1:], selected[1:]) if str(s.name) in stats['groups']]
                axis = dict(title=ax.get_ylabel(), min=parameters['y_min'], max=parameters['y_max'])
                data = prepare_curves(self._frame(name), columns[0], ys, {'axes': {'1': axis}},
                                      menu=True, options=parameters, wide_axes=ax)
                bands = freeze_line_bands(ax, list(data['names']))
                if bands:
                    data['bands'] = bands
                return (figure, stats, data), blocks
            if method == 'line' and line_seed is not None:
                # Seaborn bootstraps repeated X. The same draft must keep its
                # confidence band on each redraw and on final acceptance.
                parameters['seed'] = line_seed
            if method in DISTRIBUTION_PLOTS:
                from distribution_plots import freeze, render

                return render(freeze(method, selected, parameters), blocks.append), blocks
            return spec['run'](selected, parameters, blocks.append), blocks
        raise ValueError(f'分析方法缺少执行入口：{method}')

    def export_report(self, name, method, columns, filename, *, target=0.0, alpha=0.05, parameters=None):
        options = dict(parameters or {})
        if method == 't_test':
            options = {'target': target, 'alpha': alpha, **options}
        _, blocks = self._analyze(name, method, columns, options)
        suffix = Path(filename).suffix.lower()
        if suffix == '.txt':
            with atomic_output(filename) as temporary:
                Path(temporary).write_text('\n'.join(map(str, blocks)), encoding='utf-8')
        elif suffix == '.xlsx':
            from stat_table import StatTable, export_excel

            tables = [block for block in blocks if isinstance(block, StatTable)]
            if len(tables) != 1:
                raise ValueError('此报告含多个表格，请使用 TXT 导出完整报告')
            export_excel(tables[0], filename)
        else:
            raise ValueError('请指定 .txt 或 .xlsx 文件')

    def scatter_data(self, name, x_column, y_column, group_column=None, options=None):
        options = dict(options or {})
        frame = self._frame(name)
        x_series = self._series(name, x_column)
        y_series = self._series(name, y_column)
        group_series = (None if group_column is None
                        else self._series(name, group_column))
        grouped = {}
        x, y, rows = [], [], []
        if group_series is None:
            values = zip(x_series, y_series)
        else:
            from scatter_trends import scatter_groups

            codes, labels = scatter_groups([group_series])
            values = zip(x_series, y_series, codes)
        for row, pair in enumerate(values, start=1):
            x_value, y_value = pair[:2]
            try:
                x_number, y_number = float(x_value), float(y_value)
            except (TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(x_number) and math.isfinite(y_number):
                if group_series is None:
                    x.append(x_number)
                    y.append(y_number)
                    rows.append(row)
                else:
                    points, source_rows = grouped.setdefault(pair[2], ([], []))
                    points.extend((x_number, y_number))
                    source_rows.append(row)
        chart = dict(x_label=str(options.get('xlabel') or x_series.name),
                     y_label=str(options.get('ylabel') or y_series.name),
                     x_min=options.get('x_min'), x_max=options.get('x_max'),
                     y_min=options.get('y_min'), y_max=options.get('y_max'),
                     x_ref=options.get('x_ref'), y_ref=options.get('y_ref'),
                     grid=bool(options.get('grid', False)),
                     show_legend=bool(options.get('show_legend', False)),
                     source=name, source_snapshot=snapshot_id(frame, {}), source_count=len(frame))
        if group_series is None:
            chart.update(x=x, y=y, count=len(rows),
                         source_rows=b64encode(np.asarray(rows, dtype='<u4').tobytes()).decode('ascii'))
        else:
            chart.update(groups=[dict(label=labels[code],
                                      points=b64encode(np.asarray(points, dtype='<f8').tobytes()).decode('ascii'),
                                      rows=b64encode(np.asarray(source_rows, dtype='<u4').tobytes()).decode('ascii'))
                                 for code, (points, source_rows) in grouped.items()],
                         count=sum(len(item[1]) for item in grouped.values()))
        return chart

    @staticmethod
    def _wire_scatter_chart(data):
        chart = dict(data)
        if chart.get('groups') is not None:
            return chart
        points = np.column_stack((chart.pop('x'), chart.pop('y'))).astype('<f8', copy=False)
        return {**chart, 'points': b64encode(points.tobytes()).decode('ascii'), 'count': len(points)}

    def scatter_chart_data(self, name, x, y, group=None, options=None):
        return self._wire_scatter_chart(self.scatter_data(name, x, y, group, options))

    def _scatter_preview_figure(self, chart, specs, *, style=None, preview=False):
        """只在新图和浅拷贝中预览；最终写回在完整验证和 PNG 生成成功之后。"""
        from scatter_trends import add_trends, builder_figure, check_size

        data = dict(chart['data'])
        if style is not None:
            data['style'] = style
        display = data.get('style') or {}
        builder = chart['kind'] == 'builder_scatter'
        if builder:
            figure, limits = builder_figure(data, display)
        else:
            display = {**data, **display}
            figure = self._scatter_figure_from_encoded(data, display, defer_axes=True)
        fitted, info = add_trends(figure, data, specs, preview=preview)
        if builder:
            from web_plot_builder import apply_plot_limits

            # 先画完所有分面与趋势，再确定共享轴的自动端点和最终刻度数。
            for ax in figure.axes:
                apply_plot_limits(ax, **limits)
            data['series_names'] = info['names']
        else:
            self._finish_scatter_axes(figure.axes[0], display)
        if fitted:
            data['trendlines'] = fitted
        else:
            data.pop('trendlines', None)
        if not preview and (builder or fitted):
            check_size(dict(kind=chart['kind'], data=data))
        total = (data['count'] * (len(data['names']) - 1) if builder
                 else data.get('source_count', data['count']))
        info['excluded'] = total - sum(info['counts'])
        return figure, data, info

    def _freeze_builder_scatter(self, name, rows, x, ys, group, options):
        from scatter_trends import freeze_builder

        frame = self._frame(name)
        if rows is not None:
            row, height = rows
            self._check_cell_range(frame, row, 0, height, 1)
            frame = frame.iloc[row:row + height]
        for i in (x, *ys, group, options.get('group2')):
            if i is not None:
                self._series(name, i)
        return dict(kind='builder_scatter', data=freeze_builder(frame, x, ys, group, options))

    @staticmethod
    def _guide_style(chart, style):
        from line_axes import axis_settings
        from project_results import validate_chart_style

        data = dict(chart['data'])
        if chart['kind'] == 'line_axes':
            data['settings'] = axis_settings(style.pop('line_axes', data['settings']), data['names'],
                                             logy=data['options'].get('logy', False))
        return data, validate_chart_style(style)

    def _guided_figure(self, data, specs, style=None):
        import json

        from line_axes import render_line
        from line_guides import with_guides

        data = with_guides(data, specs)
        if data.get('line_guides'):
            from project_results import MAX_CHART_BYTES

            payload = dict(kind='line_axes' if 'runs' in data else 'time_trend',
                           data={**data, 'style': style or {}})
            if len(json.dumps(payload, ensure_ascii=False, allow_nan=False,
                              separators=(',', ':')).encode('utf-8')) > MAX_CHART_BYTES:
                raise ValueError('叠加辅助线后超过工程图形容量限制，请减少曲线或绘图点数。')
        figure = (render_line(data, display=style) if 'runs' in data
                  else self._trend_figure_from_encoded(data, style))
        return figure, data

    def preview_distribution(self, request, options):
        """Render an isolated menu, builder or saved draft; never publish it."""
        from distribution_plots import MENU, BUILDERS, render
        from project_results import figure_png

        mode = request.get('mode')
        if mode == 'saved':
            record = self._style_result(request['index'], request['result_id'])
            self._style_target_uid(record, None, request['figure_token'])
            if record.get('chart', {}).get('kind') == 'comparison':
                from comparison_plots import render
            elif record.get('chart', {}).get('kind') != 'distribution':
                raise ValueError('当前图形不支持该选项。')
            data = record['chart']['data']
            figure = render(dict(data, options=data['options'] | options), lambda _: None)[0]
        elif mode == 'builder' and request['method'] in (*BUILDERS, *COMPARISON_BUILDERS):
            settings = dict(request['options'], distribution_options=options)
            figure, _ = self._plot_builder_result(request['name'], request['rows'], request['method'][8:],
                                                  request.get('x'), request['ys'], request['group'], settings)
        elif mode == 'menu' and request['method'] in (*MENU, *COMPARISON_PLOTS):
            result, _ = self._analyze(request['name'], request['method'], request['columns'], options)
            figure = result[0]
        else:
            raise ValueError('无效的图形参数预览。')
        return b64encode(figure_png(figure)).decode('ascii')

    def _update_frozen_plot(self, index, record, style):
        from distribution_plots import chart_payload, render
        from project_results import MAX_RESULT_FIGURE_BYTES, figure_png, report_block

        if set(style) != {'distribution_options'} or not isinstance(style['distribution_options'], dict):
            raise ValueError('请检查图形参数。')
        if record['chart']['kind'] == 'comparison':
            from comparison_plots import render
        data = record['chart']['data']
        options = data['options'] | style['distribution_options']
        updated = dict(data, options=options)
        scope = record['parameters'].get('plot_input_scope')
        report = [scope] if scope else []
        figure, _, _ = render(updated, report.append)
        png = figure_png(figure)
        if len(png) > MAX_RESULT_FIGURE_BYTES:
            raise ValueError('工程附图超过单图容量限制。')
        # Stage fitted tables, text, PNG and chart together. Nothing above mutates
        # a live result, its original source identity or its linked layout.
        parameters = record['parameters'] | {k: str(v) for k, v in options.items()}
        blocks = [report_block(block, '\n') for block in report]
        chart = chart_payload(updated, record['chart']['kind'])
        record.update(chart=chart, png=png, blocks=blocks, parameters=parameters,
                      _plot_revision=record.get('_plot_revision', 0) + 1)
        self._refresh_layout_png(record, self._layout_figure_uid(record), png)
        return self.result_snapshot(index, report_limit=100)

    def preview_line_guides(self, request, specs):
        from line_guides import guide_info
        from project_results import figure_png

        mode = request['mode']
        style = figure = None
        if mode == 'saved':
            record = self._style_result(request['index'], request['result_id'])
            self._style_target_uid(record, None, request['figure_token'])
            chart = record.get('chart', {})
            if chart.get('kind') not in ('time_trend', 'line_axes'):
                raise ValueError('此结果没有可编辑的曲线数据。')
            data, style = self._guide_style(chart, dict(request.get('style') or {}))
        elif mode == 'trend':
            from web_basic_plots import trend_chart_data

            trend, _ = self._analyze(request['name'], 'time_trend', request['columns'], request['options'])
            data = trend_chart_data(trend)
            if not specs:
                figure = self._analysis_figure('time_trend', trend, request['options'])
        elif mode == 'builder':
            figure, data = self._plot_builder_result(
                request['name'], request.get('rows'), 'line', request['x'], request['ys'], request.get('group'),
                dict(request['options'], line_guides=specs), guide_preview=True)
        elif mode == 'line_wide':
            (figure, _, data), _ = self._analyze(request['name'], mode, request['columns'], request['options'])
        elif mode == 'line':
            figure, data, _ = self._menu_line(request['name'], request['columns'], request['options'],
                                              request['settings'], require_curves=True)
        else:
            raise ValueError('请选择时间序列图或折线图。')
        if not data:
            raise ValueError('当前图形没有可用的单图曲线。')
        result = guide_info(data)
        try:
            if figure is None or specs:
                figure, _ = self._guided_figure(data, specs, style)
            result['png'] = b64encode(figure_png(figure)).decode('ascii')
        except ValueError as error:
            result['error'] = str(error)
        return result

    def preview_scatter_trends(self, request, specs):
        from project_results import figure_png, validate_chart_style

        mode = request['mode']
        style = None
        if mode == 'saved':
            record = self._style_result(request['index'], request['result_id'])
            self._style_target_uid(record, None, request['figure_token'])
            chart = record.get('chart', {})
            if chart.get('kind') not in ('scatter', 'builder_scatter'):
                raise ValueError('此结果没有可编辑的散点数据。')
            style = validate_chart_style(request.get('style', {}))
        elif mode == 'builder':
            chart = self._freeze_builder_scatter(request['name'], request.get('rows'), request['x'],
                                                 request['ys'], request.get('group'), request['options'])
        elif mode == 'scatter':
            data = self.scatter_chart_data(request['name'], request['x'], request['y'],
                                           request.get('group'), request.get('options'))
            chart = dict(kind='scatter', data=data)
        else:
            raise ValueError('请选择散点图。')
        figure, _, info = self._scatter_preview_figure(chart, specs, style=style, preview=True)
        return dict(**info, png=b64encode(figure_png(figure)).decode('ascii'))

    def _matrix_controls(self, record):
        chart = record.get('chart', {})
        if chart.get('kind') != 'comparison' or 'cells' not in chart['data']:
            return {}
        data = chart['data']
        return dict(matrix=dict(names=data['names'], cells=data['cells'],
                                figure_token=self._style_target_uid(record, None)))

    def create_matrix_scatter(self, index, result_id, figure_token, row, column):
        from comparison_plots import matrix_scatter
        from project_results import figure_png, MAX_RESULT_FIGURE_BYTES
        from scatter_trends import check_size

        record = self._style_result(index, result_id)
        if not result_id or not figure_token or record.get('chart', {}).get('kind') != 'comparison':
            raise ValueError('散点矩阵已更改，请重新选择。')
        self._style_target_uid(record, None, figure_token)
        parent = record['chart']['data']
        data = matrix_scatter(parent, row, column)
        if record['source'] is not None:
            data['source'] = record['source']
        chart = dict(kind='scatter', data=data)
        check_size(chart)
        png = figure_png(self._scatter_figure_from_encoded(data, {}))
        if len(png) > MAX_RESULT_FIGURE_BYTES:
            raise ValueError('工程附图超过单图容量限制。')
        # The selected worksheet can be edited or gone. Inherit the original
        # provenance, never use today's column labels or DataFrame identity.
        x, y = data['x_label'], data['y_label']
        mode = '完整行' if parent['method'] == 'scatter_matrix' else '逐对有效'
        note = f"来自散点矩阵，X={x}，Y={y}；{mode} n={data['count']}。"
        target = self._record_result(record['source'], 'scatter', [], [note], parameters={}, png=png, chart=chart)
        child = self._result(target)
        child.update(title=f'散点图 · {y} 对 {x}', source_label=record['source_label'], columns=[x, y])
        if '_source_frame' in record:
            child['_source_frame'] = record['_source_frame']
        return target

    def create_scatter_result(self, name, x, y, group=None, options=None):
        from project_results import figure_png

        options = dict(options or {})
        specs = options.pop('trendlines', {})
        data = self.scatter_data(name, x, y, group, options)
        chart = self._wire_scatter_chart(data)
        if specs:
            figure, chart, _ = self._scatter_preview_figure(dict(kind='scatter', data=chart), specs)
        else:
            figure = self._scatter_figure(data, options)
        png = figure_png(figure)
        return self._record_result(name, 'scatter', [x, y] + ([] if group is None else [group]), [],
                                   parameters=options, png=png,
                                   chart=dict(kind='scatter', data=chart))

    def comparison_time_columns(self, name):
        from comparison_plots import temporal_role

        return [index for index, (_, column) in enumerate(self._frame(name).items()) if temporal_role(column)]

    def time_trend_options(self, name):
        from time_series import default_time_column, is_numeric_y_candidate

        frame = self._frame(name)
        if not frame.columns.is_unique:
            raise ValueError('列名重复，请先使用唯一列名。')
        time_column = default_time_column(frame)
        return dict(time_column=None if time_column is None else str(time_column),
                    numeric_columns=[index for index, (_, series) in enumerate(frame.items())
                                     if is_numeric_y_candidate(series)])

    def time_trend_data(self, name, columns, options):
        from web_basic_plots import trend_chart_data

        frame = self._frame(name)
        result, _ = self._analyze(name, 'time_trend', columns, options)
        chart = trend_chart_data(result)
        chart.update(source=name, source_snapshot=snapshot_id(frame, {}))
        return chart

    def create_time_trend_result(self, name, columns, options):
        from project_results import figure_png
        from web_basic_plots import trend_chart_data

        frame = self._frame(name)
        options = dict(options)
        specs = options.pop('line_guides', {})
        result, blocks = self._analyze(name, 'time_trend', columns, options)
        chart = trend_chart_data(result)
        chart.update(source=name, source_snapshot=snapshot_id(frame, {}))
        if specs:
            figure, chart = self._guided_figure(chart, specs)
        else:
            figure = self._analysis_figure('time_trend', result, options)
        png = figure_png(figure) if figure is not None else None
        return self._record_result(name, 'time_trend', columns, blocks, parameters=options, png=png,
                                   chart=dict(kind='time_trend', data=chart))

    def update_chart_style(self, index, style, result_id=None, figure_token=None):
        from project_results import MAX_RESULT_FIGURE_BYTES, figure_png, validate_chart_style

        record = self._style_result(index, result_id)
        chart = record.get('chart')
        if isinstance(chart, dict) and chart.get('kind') in ('distribution', 'comparison'):
            self._style_target_uid(record, None, figure_token)
            return self._update_frozen_plot(index, record, style)
        if not isinstance(chart, dict) or chart.get('kind') not in ('scatter', 'time_trend', 'line_axes', 'builder_scatter'):
            raise ValueError('此结果不是可编辑的交互图形。')
        self._style_target_uid(record, None, figure_token)
        data = chart['data']
        style = dict(style or {})
        if chart['kind'] in ('scatter', 'builder_scatter'):
            from scatter_trends import trend_settings

            specs = style.pop('trendlines', trend_settings(data))
            clean = validate_chart_style(style)
            figure, updated, _ = self._scatter_preview_figure(chart, specs, style=clean)
        else:
            specs = style.pop('line_guides', data.get('line_guides', {}))
            data, clean = self._guide_style(chart, style)
            figure, updated = self._guided_figure(data, specs, clean)
        rendered = figure_png(figure)
        if rendered is not None and len(rendered) > MAX_RESULT_FIGURE_BYTES:
            raise ValueError('工程附图超过单图容量限制。')
        chart['data'] = updated
        chart['data']['style'] = clean
        record['chart_style'] = clean
        if rendered is not None:
            record['png'] = rendered
            self._refresh_layout_png(record, self._layout_figure_uid(record), rendered)
        return self.result_snapshot(index, report_limit=100)


    def result_plot_source(self, index, result_id, snapshot, row):
        """Resolve an interactive point by record identity, never by a stale sheet label."""
        record = self._result(index)
        chart = record.get('chart') or {}
        name = record.get('source')
        if (not result_id or record.get('result_id') != result_id or not name
                or chart.get('kind') not in ('scatter', 'time_trend')
                or not snapshot or chart['data'].get('source_snapshot') != snapshot):
            raise ValueError('图形或来源工作表已变化，请重新选择结果。')
        return dict(name=name, row=self.plot_source_row(name, snapshot, row))

    def plot_rows_to_sheet(self, source, rows, *, exclude):
        if not rows:
            raise ValueError('请先在图中框选数据。')
        snapshot = source.get('snapshot')
        if source['kind'] == 'pca':
            name = source['name']
            self.pca_source_row(name, snapshot, rows[0])
            frame = self._frame(name)
        else:
            index, uid = source['index'], source['id']
            record = self._result(index)
            if not uid or record.get('result_id') != uid:
                raise ValueError('图形已变化，请重新选择结果。')
            if source['kind'] == 'cluster':
                name, frame, _ = self._cluster_plot_source(index)
            else:
                if source['kind'] == 'image':
                    if not self._pickable_plot or self._pickable_plot[0] is not record or self._pickable_plot[3] != snapshot:
                        raise ValueError('图形已变化，请重新绘图。')
                    name = record['source']
                    self.plot_source_row(name, snapshot, rows[0])
                else:
                    name = self.result_plot_source(index, uid, snapshot, rows[0])['name']
                frame = self._frame(name)
        keep = np.full(len(frame), exclude, dtype=bool)
        for row in rows:
            if type(row) is not int or not 1 <= row <= len(frame):
                raise ValueError('来源行号无效。')
            keep[row - 1] = not exclude
        if not keep.any():
            raise ValueError('已选中全部来源行，请缩小框选范围。')
        subset = frame.iloc[keep].copy()
        subset.attrs.clear()
        suffix = '剔除框选行' if exclude else '框选行'
        return self._add({f'{name[:67]} {suffix}': subset})[0]

    def plot_source_row(self, name, snapshot, row):
        frame = self._frame(name)
        if snapshot_id(frame, {}) != snapshot:
            raise ValueError('来源工作表已更改或筛选视图已变化，请重新绘图。')
        if isinstance(row, bool) or not isinstance(row, Integral) or not 1 <= row <= len(frame):
            raise ValueError('来源行号无效。')
        return int(row)

    def save_plot_snapshot(self, name, method, columns, options, encoded):
        from project_results import png_image

        if len(encoded) > 16 * 1024**2:
            raise ValueError('图形快照超过大小限制。')
        data = b64decode(encoded, validate=True)
        png_image(data, verify=True)
        blocks = []
        if method == 'plot_builder' and 'rows' in options:  # Legacy PNGs may carry no range.
            bounds = options['rows']
            if isinstance(bounds, str):
                bounds = tuple(map(int, bounds.split(','))) if bounds else None
            blocks.append(self._builder_scope_text(name, bounds))
        return self._record_result(name, method, columns, blocks, parameters=options, png=data)

    @staticmethod
    def _editable_line_chart(data):
        import json
        from project_results import MAX_CHART_BYTES

        chart = dict(kind='line_axes', data=data)
        if len(json.dumps(chart, ensure_ascii=False, allow_nan=False,
                          separators=(',', ':')).encode('utf-8')) > MAX_CHART_BYTES:
            if data['settings']['mode'] == 'single' and not data.get('line_guides'):
                return None  # Preserve the existing plain PNG path at unusual sizes.
            raise ValueError('可编辑折线图超过工程容量限制。')
        return chart

    def _menu_line(self, name, columns, options, settings, *, require_curves):
        from line_axes import freeze_line_bands, prepare_curves

        frame = self._frame(name)
        if not isinstance(settings, dict) or not isinstance(columns, list) or len(columns) < 2:
            raise ValueError('请指定折线图的 X 列和 Y 列。')
        for column in columns:
            self._series(name, column)
        if len(set(columns)) != len(columns):
            raise ValueError('X 列和 Y 列须使用不同的变量。')
        single = settings.get('mode') == 'single'
        x, *ys = columns
        group = ys.pop() if single and len(ys) == 2 else None
        figure = None
        if single:
            result, blocks = self._analyze(name, 'line', columns, options,
                                           line_seed=0 if require_curves else None)
            figure = result[0]
            settings = {**settings, 'axes': {'1': dict(title=figure.axes[0].get_ylabel(),
                                                       min=options.get('y_min'), max=options.get('y_max'))}}
        try:
            data = prepare_curves(frame, x, ys, settings, menu=True, group=group, options=options,
                                  menu_plot=result[2] if single else None)
        except (ValueError, TypeError, OverflowError, NotImplementedError):
            if not single or require_curves:
                raise
            return figure, None, blocks
        if single:
            bands = freeze_line_bands(figure.axes[0])
            if bands:
                data['bands'] = bands
        else:
            blocks = [f"有效绘图点：{data['count']}"]
        return figure, data, blocks

    def create_line_result(self, name, columns, options, settings):
        from project_results import figure_png

        options = dict(options)
        specs = options.pop('line_guides', {})
        figure, data, blocks = self._menu_line(name, columns, options, settings, require_curves=bool(specs))
        if figure is None or specs:
            figure, data = self._guided_figure(data, specs)
        chart = self._editable_line_chart(data) if data else None
        return self._record_result(name, 'line', columns, blocks, parameters=options,
                                   png=figure_png(figure), chart=chart)

    def _plot_builder_result(self, name, rows, kind, x, ys, group, options, *, freeze_single=True,
                             guide_preview=False, distribution_blocks=None):
        from line_axes import prepare_curves
        from web_plot_builder import plot_builder

        if kind == 'scatter' and 'trendlines' in options:
            opts = dict(options)
            specs = opts.pop('trendlines')
            chart = self._freeze_builder_scatter(name, rows, x, ys, group, opts)
            figure, data, _ = self._scatter_preview_figure(chart, specs)
            return figure, data
        frame = self._frame(name)
        if rows is not None:
            row, height = rows
            self._check_cell_range(frame, row, 0, height, 1)
            frame = frame.iloc[row:row + height]
        indices = [*ys, *[index for index in (x, group, options.get('group2')) if index is not None]]
        for index in indices:
            self._series(name, index)
        opts = dict(options)
        settings = opts.pop('line_axes', None)
        specs = opts.pop('line_guides', {})
        if (specs or guide_preview) and settings is None:
            raise ValueError('工艺线与移动平均仅适用于可编辑的单图折线。')
        if ('builder_' + kind in COMPARISON_BUILDERS and opts.get('panels', 'none') == 'none'
                and (group is None or opts.get('group_mean'))):
            from comparison_plots import builder_data, render

            data = builder_data(frame, kind, x, ys, group, opts, self._frame(name), rows[0] if rows else 0)
            blocks = [] if distribution_blocks is None else distribution_blocks
            return render(data, blocks.append)[0], data
        if kind in ('hist', 'box') and opts.get('panels', 'none') == 'none':
            from distribution_plots import freeze_builder, render

            if x is not None or settings is not None:
                raise ValueError('直方图和箱线图只接受数值列及适用分组。')
            data = freeze_builder(frame, kind, ys, group, opts)
            blocks = [] if distribution_blocks is None else distribution_blocks
            return render(data, blocks.append)[0], data
        if 'distribution_options' in opts:
            raise ValueError('此图形模式不支持单图参数编辑。')
        if settings is None:
            return plot_builder(frame, kind, x, ys, group, **opts), None
        if (kind != 'line' or opts.get('panels', 'none') != 'none' or not isinstance(settings, dict)
                or len(indices) != len(set(indices)) or opts.get('group2') is not None and group is None
                or opts.get('group_mean', False) and group is None):
            raise ValueError('纵轴分配仅用于叠在同一绘图区的有效折线变量。')
        single = settings.get('mode') == 'single'
        if single:
            settings = {**settings, 'axes': {'1': dict(title=opts.get('ylabel', ''),
                                                       min=opts.get('ymin'), max=opts.get('ymax'),
                                                       step=opts.get('ystep'))}}
        plain = single and not specs
        figure = plot_builder(frame, kind, x, ys, group, **opts) if plain else None
        if plain and not freeze_single:
            return figure, None
        try:
            data = prepare_curves(frame, x, ys, settings, group=group, group2=opts.get('group2'),
                                  group_mean=opts.get('group_mean', False), options=opts)
        except (ValueError, TypeError, OverflowError, NotImplementedError):
            if plain:
                return figure, None
            raise
        if plain or guide_preview:
            return figure, data
        return self._guided_figure(data, specs)

    def preview_plot_builder(self, name, rows, kind, x, ys, group, options):
        from project_results import figure_png

        figure, _ = self._plot_builder_result(name, rows, kind, x, ys, group, options, freeze_single=False)
        return b64encode(figure_png(figure)).decode('ascii')

    def _builder_scope_text(self, name, rows):
        frame = self._frame(name)
        if rows is None:
            first, count, selection = 0, len(frame), '全部可见行'
        else:
            first, count = rows
            self._check_cell_range(frame, first, 0, count, 1)
            selection = '选区'
        view = '筛选视图' if name in self._views else '工作表'
        interval = f'可见第 {first + 1}–{first + count} 行，' if count else ''
        return f'绘图输入范围：{view}{selection}（{interval}输入 {count} 行）。'

    def save_plot_builder_result(self, name, columns, options, encoded, request=None):
        from project_results import MAX_RESULT_FIGURE_BYTES, figure_png

        if request is None:
            return self.save_plot_snapshot(name, 'plot_builder', columns, options, encoded)
        rows, x, ys, group = (request[key] for key in ('rows', 'x', 'ys', 'group'))
        settings = {key: value for key, value in options.items() if key not in ('rows', 'x', 'group', 'kind')}
        scope = self._builder_scope_text(name, rows)
        blocks = [scope]
        figure, data = self._plot_builder_result(name, rows, options['kind'], x, ys, group, settings,
                                                 distribution_blocks=blocks)
        png = figure_png(figure)
        if len(png) > MAX_RESULT_FIGURE_BYTES:
            raise ValueError('工程附图超过单图容量限制。')
        if (options['kind'] in ('hist', 'box') or 'builder_' + options['kind'] in COMPARISON_BUILDERS) and data is not None:
            from distribution_plots import chart_payload

            chart = chart_payload(data, 'comparison' if data['method'] in COMPARISON_BUILDERS else 'distribution')
            options = {k: v for k, v in options.items() if k != 'distribution_options'} | data['options']
        elif options['kind'] == 'scatter' and data is not None:
            chart = dict(kind='builder_scatter', data=data)
        else:
            chart = self._editable_line_chart(data) if data is not None else None
        expected = [i for i in (x, *ys, group, settings.get('group2')) if i is not None]
        if columns != expected:
            raise ValueError('图形来源与所选绘图变量不一致。')
        parameters = {key: value for key, value in options.items() if key not in ('line_axes', 'trendlines', 'line_guides')}
        if chart and chart['kind'] in ('distribution', 'comparison'):
            parameters['plot_input_scope'] = scope  # Rebuild reports from frozen data, not the current worksheet.
        return self._record_result(name, 'plot_builder', columns, blocks, parameters=parameters, png=png, chart=chart)

    def save_scatter_snapshot(self, name, x, y, encoded, group=None, parameters=None):
        columns = [x, y] + ([] if group is None else [group])
        return self.save_plot_snapshot(name, 'scatter', columns, parameters or {}, encoded)

    @staticmethod
    def _scatter_figure(data, options):
        from matplotlib import colormaps
        from matplotlib.figure import Figure

        figure = Figure()
        axes = figure.subplots()
        if data.get('groups') is None:
            axes.scatter(data['x'], data['y'], s=8, edgecolors='none')
        else:
            colors = colormaps['tab10']
            for index, group in enumerate(data['groups']):
                points = np.frombuffer(b64decode(group['points']), dtype='<f8').reshape(-1, 2)
                axes.scatter(points[:, 0], points[:, 1], s=8, edgecolors='none',
                             color=colors(index % 10), label=group['label'])
            if options.get('show_legend', False):
                axes.legend()
        axes.set(xlabel=data['x_label'], ylabel=data['y_label'])
        Workspace._finish_scatter_axes(axes, {**data, **options})
        return figure

    def export_scatter(self, name, x_column, y_column, filename, group_column=None, options=None):
        if Path(filename).suffix.lower() not in {'.png', '.pdf'}:
            raise ValueError('请指定 .png 或 .pdf 文件')
        options = dict(options or {})
        data = self.scatter_data(name, x_column, y_column, group_column, options)
        if options.get('trendlines'):
            chart = dict(kind='scatter', data=self._wire_scatter_chart(data))
            figure, _, _ = self._scatter_preview_figure(chart, options['trendlines'])
        else:
            figure = self._scatter_figure(data, options)
        with atomic_output(filename) as temporary:
            figure.savefig(temporary, bbox_inches='tight')
