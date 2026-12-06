"""工业时序预处理的共享趋势预览。"""
from industrial_filter import finite_numeric
from time_series import time_series_plot


def preview_processed_time(figure, result, column):
    columns = {'滤波前': column}
    if column in result.pairs:
        raw, filtered = result.pairs[column]
        columns = {'滤波前': raw, '滤波后': filtered}
    values = {
        label: finite_numeric(result.frame[name]).to_numpy(dtype=float, na_value=float('nan'))
        for label, name in columns.items()
    }
    time = result.frame.iloc[:, 0]
    time_series_plot(figure, result.frame, list(values), time_column=time.name,
                     title=str(column), ylabels={1: str(column)}, prepared=(time.to_numpy(), values))
