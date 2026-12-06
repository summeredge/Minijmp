"""Text representations shared by the worksheet viewers and export API."""
from io import StringIO


def table_info(frame):
    buffer = StringIO()
    frame.info(verbose=True, buf=buffer, memory_usage=True)
    return buffer.getvalue()


def format_table_text(frame, *, justify='left', header=True, index=True, sparsify=False,
                      na_rep='', max_cols=0):
    if justify not in ('left', 'right') or max_cols < 0:
        raise ValueError('请选择对齐方式，最大列数须为非负整数。')
    return frame.to_string(justify=justify, header=header, index=index,
                           sparsify=sparsify, na_rep=na_rep, max_cols=max_cols or None)
