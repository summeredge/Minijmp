"""Frozen g18_before: keep just the original table contract exercised by the regression test."""
import math
from numbers import Real


def export_excel(table, filename):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = '统计结果'
    sheet.append([table.title])
    sheet.append(table.headers)
    for row, shown in zip(table.values, table.display):
        sheet.append([v if isinstance(v, Real) and math.isfinite(v) else text
                      for v, text in zip(row, shown)])
    heading_font = Font(name='Microsoft YaHei', bold=True)
    body_font = Font(name='Microsoft YaHei')
    left = Alignment(horizontal='left')
    right = Alignment(horizontal='right')
    for row in sheet:
        for cell in row:
            cell.font = heading_font if cell.row <= 2 else body_font
            cell.alignment = right if cell.column > 1 else left
            if cell.data_type == 'f':  # 标签永远作为文本，避免 Excel 将其解释为公式。
                cell.data_type = 's'
            if cell.row > 2 and cell.data_type == 'n':
                cell.number_format = table.number_formats[cell.column-1]
    for i, header in enumerate(table.headers, 1):
        sheet.column_dimensions[get_column_letter(i)].width = max(12, len(header)*2+2,
            max((len(row[i-1])*2+2 for row in table.display), default=0))
    sheet.freeze_panes = 'B3'
    book.save(filename)
    book.close()
