"""可复用统计表格；str(table) 保留 print_port / TXT 的文本协议。"""
import math
from numbers import Real
from worksheet_core.table_export import atomic_output

RESULT_BACKGROUND = '#FFFFFF'
LABEL_CELL_LIMIT = 1000
PNG_MAX_SIDE = 32768
PNG_MAX_PIXELS = 32_000_000  # Pillow RGB 约 4 B/像素；预留编码副本后约 256 MiB。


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


def export_excel(table, filename):
    from copy import copy
    from openpyxl import Workbook
    from openpyxl.cell import Cell
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = '统计结果'
    heading_font = Font(name='Microsoft YaHei', bold=True)
    body_font = Font(name='Microsoft YaHei')
    left = Alignment(horizontal='left')
    right = Alignment(horizontal='right')
    styles = []
    for i, fmt in enumerate(table.number_formats):
        heading, text, numeric = (Cell(sheet) for _ in range(3))
        heading.font = heading_font
        text.font = numeric.font = body_font
        heading.alignment = text.alignment = numeric.alignment = right if i else left
        numeric.number_format = fmt
        styles.append((heading, text, numeric))

    def append(values, heading=False):
        cells = []
        for i, value in enumerate(values):
            # 原型只读，复用已绑定的样式；避免每个单元格再查找/注册样式。
            kind = 0 if heading else 2 if isinstance(value, Real) and not isinstance(value, bool) else 1
            cell = copy(styles[i][kind])
            cell.value = value
            if cell.data_type == 'f':  # 标签永远作为文本，避免 Excel 将其解释为公式。
                cell.data_type = 's'
            cells.append(cell)
        sheet.append(cells)

    for i, header in enumerate(table.headers, 1):
        sheet.column_dimensions[get_column_letter(i)].width = max(12, len(header)*2+2,
            max((len(row[i-1])*2+2 for row in table.display), default=0))
    sheet.freeze_panes = 'B3'
    append([table.title] + [None]*(len(table.headers)-1), heading=True)
    append(table.headers, heading=True)
    for row, shown in zip(table.values, table.display):
        append([v if isinstance(v, Real) and math.isfinite(v) else text
                for v, text in zip(row, shown)])
    try:
        with atomic_output(filename) as temporary:
            book.save(temporary)
    finally:
        book.close()


def clipboard_tsv(table):
    import csv
    import io

    from worksheet_core.table_export import escape_text

    output = io.StringIO(newline='')
    writer = csv.writer(output, delimiter='\t', lineterminator='\r\n')
    writer.writerow([escape_text(header) for header in table.headers])
    for values, shown in zip(table.values, table.display):
        writer.writerow([escape_text(text) if not isinstance(value, Real) else text
                         for value, text in zip(values, shown)])
    return output.getvalue()


def export_png(table, filename):
    height = 72 + 36 * (len(table.display) + 1)
    if height > PNG_MAX_SIDE:
        raise ValueError(f'PNG 预计高度 {height:,} 像素，超过安全上限 '
                         f'{PNG_MAX_SIDE:,} 像素。请使用 Excel 导出完整数据。')
    from PIL import Image, ImageDraw, ImageFont
    from matplotlib import font_manager
    path = font_manager.findfont(font_manager.FontProperties(
        family=['Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC', 'DejaVu Sans']))
    face = ImageFont.truetype(path, 20)
    rows = [table.headers] + table.display
    widths = [max(face.getlength(row[i]) for row in rows) + 32
              for i in range(len(table.headers))]
    width = int(max(sum(widths)+32, face.getlength(table.title)+40))
    pixels = width * height
    if width > PNG_MAX_SIDE or pixels > PNG_MAX_PIXELS:
        raise ValueError(f'PNG 预计尺寸 {width:,} × {height:,} 像素，'
                         f'位图约 {pixels*4/1024**2:.1f} MiB，'
                         f'含编码副本约 {pixels*8/1024**2:.1f} MiB，超过安全上限。'
                         '请使用 Excel 导出完整数据。')
    image = Image.new('RGB', (width, height), 'white')
    try:
        draw = ImageDraw.Draw(image)
        draw.text((16, 12), table.title, font=face, fill='#17476b')
        for r, row in enumerate(rows):
            x = 16
            for c, text in enumerate(row):
                offset = widths[c]-16-face.getlength(text) if c and r else 8
                draw.text((x+offset, 60+36*r), text, font=face, fill='#202020')
                x += widths[c]
        draw.line((16, 90, width-16, 90), fill='#9caab5', width=1)
        with atomic_output(filename) as temporary:
            image.save(temporary, format='PNG')
    finally:
        image.close()


def __getattr__(name):
    if name in {'TableBlock', 'configure_result_styles', 'filedialog', 'messagebox'}:
        import stat_table_view

        return getattr(stat_table_view, name)
    raise AttributeError(name)
