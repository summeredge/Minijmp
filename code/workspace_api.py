"""供桌面界面、MCP 和脚本使用的本地工作区。"""
from pathlib import Path
from numbers import Integral, Real
import math

import pandas as pd

from pandastable_local import import_limits
from pandastable_local.csv_import import detect_csv, read_csv, read_worksheet_csv
from pandastable_local.util import atomic_output, save_frame
from worksheet_io import _read_excel, read_project_file, valid_sheet_name, write_project_file


def wire_cell(value):
    """保留浏览器无法精确表示的整数；其余非 JSON 单元格使用文本。"""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, Integral):
        return int(value) if abs(value) < 2**53 else str(value)
    if isinstance(value, Real):
        return float(value) if math.isfinite(value) else None
    return str(value)


def report_data(block):
    from stat_table import StatTable

    if isinstance(block, StatTable):
        return dict(kind='table', title=block.title, headers=block.headers,
                    rows=[[wire_cell(cell) for cell in row] for row in block.values],
                    display=block.display)
    return dict(kind='text', text=str(block))


class Workspace:
    """每个实例持有独立数据集。调用方按顺序提交工作区操作。"""

    def __init__(self):
        self._project = {'meta': {}}

    def _frames(self):
        return {name: record['table'] for name, record in self._project.items() if name != 'meta'}

    def _frame(self, name):
        if name == 'meta' or name not in self._project:
            raise ValueError(f'找不到工作表：{name}')
        return self._project[name]['table']

    def list_datasets(self):
        return [dict(name=name, rows=len(frame), columns=len(frame.columns))
                for name, frame in self._frames().items()]

    def schema(self, name):
        frame = self._frame(name)
        return [dict(name=str(label), dtype=str(dtype))
                for label, dtype in zip(frame.columns, frame.dtypes)]

    def page(self, name, offset=0, limit=100, column_offset=0, column_limit=40):
        if min(offset, column_offset) < 0 or not (1 <= limit <= 500 and 1 <= column_limit <= 100):
            raise ValueError('分页参数超出范围')
        frame = self._frame(name).iloc[offset:offset + limit, column_offset:column_offset + column_limit]
        return [[wire_cell(cell) for cell in row]
                for row in frame.itertuples(index=False, name=None)]

    def _add(self, frames):
        combined = self._frames()
        added = []
        for name, frame in frames.items():
            base = str(name).strip()[:70]
            if not valid_sheet_name(base):
                base = '工作表'
            name, number = base, 2
            while name in combined:
                name = f'{base} ({number})'
                number += 1
            combined[name] = frame
            added.append(name)
        import_limits.check_frames(combined)
        self._project.update({name: {'table': combined[name], 'meta': {}} for name in added})
        return added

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
                raise ValueError('请明确指定 CSV 的编码、分隔符和表头') from error
        else:
            frame = read_csv(path, **csv_options)
        return self._add({path.stem: frame})

    def csv_options(self, filename):
        return detect_csv(filename)

    def open_project(self, filename):
        self._project = read_project_file(filename)
        return self.list_datasets()

    def remove_dataset(self, name):
        self._frame(name)
        metadata = self._project['meta']
        if metadata.get('active') == name:
            metadata.pop('active')
        if 'results' in metadata:
            metadata['results'] = [record for record in metadata['results'] if record.get('source') != name]
        del self._project[name]

    def save_project(self, filename):
        write_project_file(filename, self._project)

    def export_dataset(self, name, filename):
        if Path(filename).suffix.lower() not in {'.csv', '.xlsx'}:
            raise ValueError('请指定 .csv 或 .xlsx 文件')
        with atomic_output(filename) as temporary:
            save_frame(self._frame(name), temporary)

    def search_pi(self, mask, config_path=None):
        from pi_reader import search_pi_tags
        from pi_settings import load_pi_paths

        return search_pi_tags(mask, config_path=config_path or load_pi_paths().get('config_path'))

    def import_pi(self, tags, start, end, interval='1m', config_path=None):
        from pi_reader import read_pi_data
        from pi_settings import load_pi_paths

        frame = read_pi_data(tags, start, end, interval,
                             config_path=config_path or load_pi_paths().get('config_path'))
        return self._add({'PI 数据': frame})

    def _series(self, name, column):
        frame = self._frame(name)
        if not 0 <= column < frame.shape[1]:
            raise ValueError(f'列位置超出范围：{column}')
        return frame.iloc[:, column]

    def analyze(self, name, method, columns, *, target=0.0, alpha=0.05):
        result, blocks = self._analyze(name, method, columns, target=target, alpha=alpha)
        return dict(statistics={key: wire_cell(value) if not isinstance(value, (list, tuple))
                                else [wire_cell(item) for item in value]
                                for key, value in result.items()},
                    report=[report_data(block) for block in blocks])

    def _analyze(self, name, method, columns, *, target, alpha):
        from describe import describe_column, print_descriptive
        from utilities import number_list, number_2lists

        blocks = []
        if method == 'linear_fit' and len(columns) == 2:
            from linear_fit import linear_fit

            x, y = number_2lists(*(self._series(name, column) for column in columns))
            if len(x) < 3 or len(set(x)) < 2:
                raise ValueError('线性回归需要至少三对观测和两个不同的自变量值')
            return linear_fit(x, y, print_port=blocks.append), blocks
        if len(columns) != 1:
            raise ValueError('此分析需要一个数据列')
        series = self._series(name, columns[0])
        if method == 'describe':
            result, missing = describe_column(series)
            label = str(series.name)
            print_descriptive({label: result}, print_port=blocks.append,
                              missing={label: missing})
        elif method == 't_test':
            from t_test import t_test_1sample

            if not math.isfinite(target) or not 0 < alpha < 1:
                raise ValueError('检验均值必须有限，显著性水平必须介于 0 和 1 之间')
            values = number_list(series)
            if len(values) < 2:
                raise ValueError('至少需要两个数值观测值')
            result = t_test_1sample(values, target, alpha=alpha, print_out=True, print_port=blocks.append)
        else:
            raise ValueError(f'未知分析方法：{method}')
        return result, blocks

    def export_report(self, name, method, columns, filename, *, target=0.0, alpha=0.05):
        _, blocks = self._analyze(name, method, columns, target=target, alpha=alpha)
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

    def scatter_data(self, name, x_column, y_column):
        from utilities import number_2lists

        x_series = self._series(name, x_column)
        y_series = self._series(name, y_column)
        x, y = number_2lists(x_series, y_series)
        return dict(x_label=str(x_series.name), y_label=str(y_series.name), x=x, y=y)

    def export_scatter(self, name, x_column, y_column, filename):
        from matplotlib.figure import Figure

        if Path(filename).suffix.lower() not in {'.png', '.pdf'}:
            raise ValueError('请指定 .png 或 .pdf 文件')
        data = self.scatter_data(name, x_column, y_column)
        figure = Figure()
        axes = figure.subplots()
        axes.scatter(data['x'], data['y'], s=8, edgecolors='none')
        axes.set(xlabel=data['x_label'], ylabel=data['y_label'])
        with atomic_output(filename) as temporary:
            figure.savefig(temporary, bbox_inches='tight')
