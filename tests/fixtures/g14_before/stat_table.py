"""Frozen g14_before: keep just the original table contract exercised by the regression test."""
import math
from numbers import Real


def display_value(value, column):
    if isinstance(value, Real):
        if not math.isfinite(value):
            return '*'
        return str(int(value)) if column in ('N', 'N*', '众数频数') else f'{value:.3f}'
    return '*' if value is None else str(value)


class StatTable(str):
    """标题、列名、二维原值及显示字符串的共同载体。

    兼容 StatTable(text, title, headers, values)。省略 text 时由显示数据生成
    PrettyTable；传入 text（含 PrettyTable 对象）时原样保留其字符串。
    number_formats 为逐列 Excel 格式；不改变原始数值精度或 display。
    """

    def __new__(cls, text=None, title='', headers=(), values=(), *,
                display=None, number_formats=None):
        if isinstance(headers, (str, bytes)):
            raise TypeError('列名必须为字符串序列，不能为单个字符串')
        headers = list(headers)
        if not headers or not all(isinstance(header, str) for header in headers):
            raise ValueError('列名必须为非空的字符串序列')
        if not isinstance(title, str):
            raise TypeError('标题必须为字符串')
        values = list(values)
        if any(isinstance(row, (str, bytes)) for row in values):
            raise ValueError('行数据必须为二维序列')
        values = [list(row) for row in values]
        if any(len(row) != len(headers) for row in values):
            raise ValueError('每行数据的列数必须与列名一致')
        if display is None:
            display = [[display_value(v, h) for h, v in zip(headers, row)]
                       for row in values]
        else:
            display = list(display)
            if any(isinstance(row, (str, bytes)) for row in display):
                raise ValueError('显示数据必须为二维序列')
            display = [list(row) for row in display]
            if len(display) != len(values) or any(len(row) != len(headers) for row in display):
                raise ValueError('显示数据的行列数必须与原值一致')
            if any(not isinstance(cell, str) for row in display for cell in row):
                raise TypeError('显示数据的单元格必须为字符串')
        if number_formats is None:
            number_formats = ['0' if h in ('N', 'N*', '众数频数') else '0.000' for h in headers]
        else:
            if isinstance(number_formats, (str, bytes)):
                raise TypeError('数字格式必须为逐列序列')
            number_formats = list(number_formats)
            if len(number_formats) != len(headers) or any(
                    not isinstance(fmt, str) or not fmt for fmt in number_formats):
                raise ValueError('数字格式必须为与列名等长的非空字符串序列')
        if text is None:
            from prettytable import PrettyTable
            text = PrettyTable(headers)
            text.add_rows(display)
            text.align = 'r'
            text.align[headers[0]] = 'l'
        obj = super().__new__(cls, str(text))
        obj.title = title
        obj.headers = headers
        obj.values = values
        obj.display = display
        obj.number_formats = number_formats
        return obj
