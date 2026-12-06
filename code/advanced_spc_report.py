"""高级 SPC 的共享报告标签与表格。"""
import pandas as pd

from sheet_context import export_source_labels
from stat_table import StatTable


TITLES = {'summary': '模型摘要', 'parameters': '基线参数', 'comparison': '基线与当前对比',
          'limits': '控制限', 'settings': '控制图设置', 'covariance': '基线协方差',
          'observations': '当前监控观测', 'baseline': '历史基线观测', 'alarms': '异常记录'}
HEADERS = {'parameter': '项目', 'value': '数值', 'variable': '变量', 'mean': '均值', 'std': '标准差',
           'baseline_n': '基线样本数', 'baseline_mean': '基线均值', 'baseline_std': '基线标准差',
           'current_n': '当前样本数', 'current_mean': '当前均值', 'current_std': '当前标准差',
           'difference': '均值差（当前−基线）', 'phase': '阶段', 'confidence': '控制限置信度',
           'lower': '下控制限', 'upper': '上控制限', 'center': '中心线', 'method': '计算方法',
           'source_row': '来源行号', 'source_index': '来源索引', 'sequence': '分析序号',
           'event_time': '事件日期',
           'subgroup_size': '子组大小', 'standard_error': '均值标准误',
           'z': '标准化观测', 'statistic': '统计量', 'negative': 'CUSUM 负支',
           'alarm': '异常标记', 'rules': '触发规则', 'rule': '规则', 'description': '规则说明',
           'window_start': '窗口起始序号', 'window_end': '窗口末端序号', 'members': '窗口来源行号',
           'row_variable': '行变量', 'column_variable': '列变量', 'covariance': '协方差'}
ITEMS = {'chart': '控制图', 'phase': '监控阶段', 'n': '当前样本数', 'baseline_n': '基线样本数',
         'variables': '变量', 'alarm_points': '异常观测数', 'alarm_records': '异常记录数',
         'probability': '事件概率', 'definition': '机会数口径', 'distribution': '持续时间分布',
         'shape': '形状', 'scale': '尺度',
         'confidence': '控制限置信度', 'lambda': 'EWMA λ', 'L': 'EWMA 限宽 L',
         'k': 'CUSUM 参考值 k', 'h': 'CUSUM 阈值 h', 'rules': '启用规则'}
PHASES = {'phase1': 'Phase I（自身基线）', 'phase2': 'Phase II（独立监控）', 'known': '已知参数'}


def display_frame(frame):
    """仅翻译报告标签；计算结果和工作表列值不在后端改写。"""
    result = frame.copy()
    if 'parameter' in result:
        if 'value' in result:
            mask = result['parameter'].eq('phase')
            result.loc[mask, 'value'] = result.loc[mask, 'value'].replace(PHASES)
            mask = result['parameter'].eq('chart') & result['value'].eq('T2')
            if mask.any():
                result.loc[mask, 'value'] = 'Hotelling T²'
        result['parameter'] = result['parameter'].replace(ITEMS)
    if 'phase' in result:
        result['phase'] = result['phase'].replace(PHASES)
    return result.rename(columns=HEADERS)


def export_frame(frame):
    """来源索引按文本导出，避免 Excel 损失大整数或前导零。"""
    return display_frame(export_source_labels(frame))


def report_table(key, frame):
    display = export_frame(frame)
    return StatTable(title=TITLES.get(key, key), headers=list(display.columns),
                     values=display.astype(object).where(pd.notna(display), None).values.tolist())
