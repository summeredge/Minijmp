"""回归结果的共享标签与报告表格。"""
import pandas as pd

from sheet_context import export_source_labels
from stat_table import StatTable


TABLE_TITLES = {
    'summary': '模型摘要', 'coefficients': '系数', 'anova': '方差分析',
    'diagnostics': '残差诊断', 'vif': '共线性诊断', 'observations': '观测诊断',
    'comparison': '模型比较', 'classification': '分类评估', 'roc': 'ROC',
    'prediction': '新数据预测',
    'thresholds': '有序模型阈值', 'response_levels': '响应类别编码',
    'confusion': '分类矩阵', 'probabilities': '类别概率',
    'x_scores': 'X 得分', 'y_scores': 'Y 得分', 'x_loadings': 'X 载荷',
    'y_loadings': 'Y 载荷', 'variance': '解释方差', 'vip': '变量重要性（VIP）',
    'cv': '交叉验证', 'cv_predictions': '交叉验证预测',
    'gof': 'Hosmer–Lemeshow 分组',
}
PLOTS = {'实测与预测': 'observed', '残差与拟合值': 'residual', '残差 QQ': 'qq',
         '残差序列': 'sequence', '影响点诊断': 'influence', '系数置信区间': 'coefficients',
         '模型比较': 'comparison', '预测图': 'prediction', 'ROC 曲线': 'roc',
         '类别概率': 'probabilities', '分类矩阵': 'confusion', '交叉验证误差': 'cv',
         '潜变量得分': 'scores', '潜变量载荷': 'loadings', '变量重要性（VIP）': 'vip',
         '回归系数': 'coefficients'}
MODEL_PLOTS = {
    'Poisson': ('observed', 'residual', 'sequence', 'influence', 'coefficients', 'prediction'),
    'Nominal': ('probabilities', 'confusion', 'coefficients'),
    'Ordinal': ('probabilities', 'confusion', 'coefficients'),
    'PLS': ('observed', 'residual', 'sequence', 'coefficients', 'prediction',
            'cv', 'scores', 'loadings', 'vip'),
}
HEADERS = {'model': '模型', 'n_obs': '有效样本数', 'n_parameters': '参数数',
           'df_resid': '残差自由度', 'log_likelihood': '对数似然', 'aic': 'AIC', 'bic': 'BIC',
           'sse': '残差平方和', 'rmse': '均方根误差', 'residual_std': '残差标准差',
           'r_squared': 'R²', 'adj_r_squared': '调整 R²', 'pseudo_r_squared': 'McFadden 伪 R²',
           'deviance_r_squared': '偏差 R²', 'adj_deviance_r_squared': '调整偏差 R²', 'aicc': 'AICc',
           'press': 'PRESS', 'pred_r_squared': '预测 R²',
           'auc': 'AUC', 'term': '模型项', 'estimate': '估计值', 'std_error': '标准误',
           'statistic': '统计量', 'statistic_type': '统计量类型', 'p_value': 'p 值',
           'ci_lower': '置信下限', 'ci_upper': '置信上限', 'source': '变异来源',
           'sum_sq': '平方和', 'df': '自由度', 'mean_sq': '均方', 'test': '检验',
           'definition': '定义', 'vif': 'VIF', 'source_row': '来源行号', 'source_index': '来源索引',
           'actual': '实测值', 'fitted': '拟合值', 'residual': '残差', 'whitened_residual': '白化残差',
           'standardized_residual': '标准化残差', 'leverage': '杠杆值', 'cooks_distance': 'Cook 距离',
           'outlier': '残差异常', 'high_leverage': '高杠杆', 'influential': '强影响',
           'terms': '模型项组合', 'score': '筛选评分（越小越好）', 'selected': '选中模型',
           'status': '状态', 'threshold': '分类阈值', 'tn': '真阴性', 'fp': '假阳性',
           'fn': '假阴性', 'tp': '真阳性', 'accuracy': '准确率', 'precision': '精确率',
           'recall': '召回率', 'specificity': '特异度', 'f1': 'F1', 'fpr': '假阳性率',
           'tpr': '真阳性率', 'predicted': '预测值', 'mean_ci_lower': '均值置信下限',
           'mean_ci_upper': '均值置信上限', 'pi_lower': '观测预测下限', 'pi_upper': '观测预测上限',
           'probability': '事件概率', 'predicted_class': '预测类别',
           'response': '响应', 'category': '类别', 'level': '类别水平', 'code': '编码',
           'group': '组', 'size': '组大小', 'successes': '观测成功数',
           'expected_success': '期望成功数', 'failures': '观测失败数',
           'expected_failure': '期望失败数',
           'reference': '参考类别', 'actual_class': '实际类别', 'count': '频数',
           'component': '潜变量', 'n_components': '潜变量数', 'variable': '变量',
           'score_x': 'X 得分', 'score_y': 'Y 得分', 'loading': '载荷',
           'vip': 'VIP', 'deviance': '偏差', 'pearson_chi2': 'Pearson 卡方',
           'dispersion': '离散度', 'deviance_residual': '偏差残差',
           'pearson_residual': 'Pearson 残差', 'link': '链接函数',
           'fold': '验证折', 'cv_rmse': '交叉验证 RMSE', 'press': '预测残差平方和',
           'x_variance': 'X 解释方差', 'y_variance': 'Y 解释方差',
           'category_code': '类别编码', 'conditional_lower': '条件计数分位下限',
           'conditional_upper': '条件计数分位上限', 'negative_log_probability': '实际类别负对数概率',
           'probability_actual': '实际类别概率', 'misclassified': '分类错误',
           'log_loss': '对数损失', 'brier_score': 'Brier 分数', 'n_predictors': '预测变量数',
           'x_rank': '中心化 X 秩', 'scaled': '已标准化', 'cv_folds': '交叉验证折数',
           'rmsecv': '交叉验证 RMSE', 'rmsep': '预测 RMSE', 'standardized_press': '标准化 PRESS',
           'mean_standardized_press': '平均标准化 PRESS',
           'x_variance_ratio': 'X 方差解释比例', 'x_cumulative_ratio': 'X 累计解释比例',
           'y_variance_ratio': 'Y 方差解释比例', 'y_cumulative_ratio': 'Y 累计解释比例'}


def column_header(column):
    for prefix, label in [('component_', '潜变量'), ('probability_', '类别概率（编码')]:
        suffix = str(column).removeprefix(prefix)
        if str(column).startswith(prefix) and suffix.isdigit():
            return f'{label} {suffix}' + ('）' if prefix == 'probability_' else '')
    return HEADERS.get(column, str(column))


def report_table(key, frame):
    shown = export_source_labels(frame)
    return StatTable(title=TABLE_TITLES.get(key, key), headers=[column_header(c) for c in frame.columns],
                     values=shown.astype(object).where(pd.notna(shown), None).values.tolist())
