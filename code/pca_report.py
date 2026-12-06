"""共享的主成分分析表格标签及报告格式。"""

import pandas as pd

from sheet_context import export_source_labels
from stat_table import StatTable


TITLES = {'variance': '特征值与贡献率', 'loadings': '载荷', 'limits': '控制限及方法',
          'preprocessing': '预处理参数', 'cv': '交叉验证辅助', 'scores': '得分',
          'monitoring': '统计监控', 'residuals': '模型残差', 'reconstructed': '重构值',
          'contribution': '样本贡献', 'groups': 'A/B 变量统计', 'selection': '选区样本'}
HEADERS = {'source_row': '来源行号', 'source_index': '来源索引', 'variable': '变量',
           'contribution': '贡献', 'n_a': 'A 样本数', 'mean_a': 'A 均值', 'std_a': 'A 标准差',
           'n_b': 'B 样本数', 'mean_b': 'B 均值', 'std_b': 'B 标准差', 'difference': '均值差 A−B',
           'group': '选区', 'component': '主成分', 'eigenvalue': '特征值',
           'explained_variance_ratio': '解释方差比例', 'cumulative_variance_ratio': '累计解释方差',
           'mean': '均值', 'scale': '缩放因子', 't2': 'T²', 'q': 'Q / SPE',
           'phase': '监控阶段', 'confidence': '覆盖率', 'theta1': '遗漏谱一阶矩', 'theta2': '遗漏谱二阶矩',
           't2_method': 'T² 限方法', 'q_method': 'Q 限方法', 'selected': '保留主成分',
           't2_flag_95': 'T² 超95%限', 't2_flag_99': 'T² 超99%限',
           'q_flag_95': 'Q 超95%限', 'q_flag_99': 'Q 超99%限',
           'abnormal_95': '95%异常', 'abnormal_99': '99%异常',
           'n_components': '主成分数', 'mse': '重构均方误差', 'n_values': '验证单元数',
           't2_limit_95': 'T² 95%限', 't2_limit_99': 'T² 99%限',
           'q_limit_95': 'Q 95%限', 'q_limit_99': 'Q 99%限'}
PLOTS = {'得分图': 'score', '载荷图': 'loading', '双标图': 'biplot', '碎石图': 'scree',
         '累计贡献率': 'cumulative', 'T² 统计量': 't2', 'Q 统计量': 'q',
         '单变量贡献': 'single_variable', 'A/B 贡献对比': 'compare_contribution'}


def report_table(key, frame):
    shown = export_source_labels(frame)
    return StatTable(title=TITLES.get(key, key), headers=[HEADERS.get(c, str(c)) for c in frame.columns],
                     values=shown.astype(object).where(pd.notna(shown), None).values.tolist())
