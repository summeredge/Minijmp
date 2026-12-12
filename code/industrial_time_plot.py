"""工业时序预处理的共享趋势预览。"""
from chart_style import apply_text_fonts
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


def preview_time_anomalies(figure, result):
    x = result.time.to_numpy()
    series = {'原始': result.raw}
    if result.cleaned is not None:
        series['处理后'] = result.cleaned
    basis = '时间（UTC）' if result.time.tz is not None else '时间'
    ax = time_series_plot(figure, None, list(series), time_column=basis, legend=False,
                          ylabels={1: '测量值'}, prepared=(x, series))[1]
    if len(x) < 100:
        for line in ax.lines:
            line.set_marker('.')
    if result.cleaned is not None:
        ax.lines[1].set_linestyle('--')
        ax.lines[1].set_color('#007963')
    ax.plot(x[result.flags], result.raw[result.flags], 'x', color='#ce5216', label='可疑点')
    apply_text_fonts(ax.legend(loc='best', ncols=len(series) + 1))
