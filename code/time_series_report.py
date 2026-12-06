"""时间序列结果的共享标签及报告转换。"""
import json

import pandas as pd

from sheet_context import export_source_labels
from stat_table import StatTable


TITLES = {'model_selection': '模型比较', 'smoothing': '平滑与拟合', 'summary': '模型摘要', 'prepared': '分析数据', 'acf': '自相关', 'pacf': '偏自相关',
          'ccf': '交叉相关', 'stationarity': '平稳性检验', 'decomposition': '季节分解',
          'trend': '趋势分析', 'residuals': '模型残差', 'forecast': '预测', 'diagnostics': '残差诊断',
          'coefficients': '模型参数', 'data': '分析数据', 'status': '各项执行状态',
          'trend_coefficients': '趋势参数', 'model_summary': '模型摘要',
          'model_coefficients': '模型参数', 'residual_acf': '残差自相关'}
HEADERS = {'smoothed': '平滑值', 'source_row': '来源行号', 'source_rows': '来源行号集合', 'source_index': '来源索引',
           'timestamp': '时间 / 序号', 'value': '观测值', 'other': '配对观测值',
           'lag': '滞后', 'correlation': '相关系数', 'ci_lower': '区间下限', 'ci_upper': '区间上限',
           'mean': '预测均值', 'fitted': '拟合值', 'observed': '观测值', 'trend': '趋势', 'deterministic': '常数项／漂移',
           'boxcox_lambda': 'Box–Cox λ', 'value_transformed': '变换后观测值',
           'seasonal': '季节项', 'residual': '残差', 'statistic': '统计量', 'p_value': 'p 值',
           'test': '检验', 'null': '原假设', 'aic': 'AIC', 'bic': 'BIC', 'n_obs': '样本数',
           'term': '参数', 'estimate': '估计值', 'std_error': '标准误', 'method': '方法',
           'definition': '定义', 'model': '模型', 'n_pairs': '重叠样本数',
           'source_indices': '来源索引集合', 'time': '实际时间', 'elapsed': '经过时间',
           'sequence': '分析序号', 'step': '预测步数', 'predicted': '预测值',
           'analysis': '分析项目', 'status': '状态', 'message': '说明',
           'coefficient': '系数', 'lags': '实际滞后数', 'nobs': '观测数',
           'alternative': '备择假设', 'regression': '确定项', 'reject': '拒绝原假设',
           'critical_1pct': '1% 临界值', 'critical_5pct': '5% 临界值', 'critical_10pct': '10% 临界值',
           'p_value_bound': 'p 值边界说明', 'order': '非季节阶数', 'seasonal_order': '季节阶数',
           'effective_nobs': '有效样本数', 'log_likelihood': '对数似然', 'rmse': '残差均方根',
           'converged': '收敛', 'burn': '诊断起始扣除步数', 'alpha': '显著性水平',
           'diagnostic_used': '用于残差诊断', 'df': '自由度'}
ANALYSES = {'相关分析': 'correlation', '趋势与季节分解': 'decomposition', '平稳性检验': 'stationarity',
            'ARIMA 建模': 'ARIMA', 'SARIMA 建模': 'SARIMA', '自动选择 ARIMA': 'auto_arima', '全部分析': 'all'}
SMOOTHING_OPTIONS = {'移动平均': 'moving_average', '简单指数平滑': 'single_exponential',
                     '双指数平滑': 'double_exponential', 'Winters 平滑': 'winters'}
ANALYSES.update(SMOOTHING_OPTIONS)
PLOTS = {'平滑与预测': 'smoothing', '原始序列': 'series', '自相关 ACF': 'acf', '偏自相关 PACF': 'pacf', '交叉相关 CCF': 'ccf',
         '趋势分析': 'trend', '季节分解': 'decomposition', '模型残差': 'residual',
         '残差 QQ': 'residual_qq', '模型预测': 'forecast'}


def export_frame(frame):
    """Excel 以文本保留时长、时区和来源标识，数值结果不舍入。"""
    result = export_source_labels(frame)
    for column in result:
        series = result[column]
        if pd.api.types.is_timedelta64_dtype(series) or isinstance(series.dtype, pd.DatetimeTZDtype):
            result[column] = series.astype(str).where(series.notna(), None)
        elif series.dtype == object:
            result[column] = series.map(lambda value: json.dumps(value, ensure_ascii=False, default=str)
                                        if isinstance(value, (list, tuple)) else value)
    return result.rename(columns=HEADERS)


def report_table(key, frame):
    shown = export_frame(frame)
    return StatTable(title=TITLES.get(key, key), headers=list(shown.columns),
                     values=shown.astype(object).where(pd.notna(shown), None).values.tolist())
