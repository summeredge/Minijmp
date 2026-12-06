"""确定性筛选设计选模报告的共用表格和标签。"""


def _criterion_label(value):
    return {'aicc': 'AICc', 'bic': 'BIC'}.get(str(value).lower(), str(value))

def _selection_method_label(value):
    return {'stepwise': 'Stepwise F 检验', 'forward': 'Forward',
            'backward': 'Backward', 'information_criteria': 'Forward IC'
            }.get(value, value)

def _selection_stop_label(value):
    return {
        'no_eligible_entry': '无可进入项', 'selection_stable': '选择稳定',
        'residual_df_limit': '残差自由度不足', 'rank_deficiency': '候选项秩亏或不可估',
        'zero_error_variance': '残差方差为零', 'iteration_budget': '达到步骤上限',
        'model_cycle_detected': '检测到模型循环',
        'initial_model_saturated': 'Backward 初始模型饱和，请缩小候选项集合',
        'initial_model_rank_deficient': 'Backward 初始模型含秩亏项，请缩小候选项集合',
        'information_criterion_unavailable': '信息准则无定义',
        'full_model': '已达到完整模型', 'no_eligible_removal': '无可移除项',
    }.get(value, value)

def _selection_status_label(value):
    return {
        'eligible': '可评估', 'forced': '强制保留',
        'hierarchy_required': '强层级未满足',
        'rank_deficient': '秩亏或不可估',
        'residual_df_limit': '残差自由度不足',
        'information_criterion_unavailable': '信息准则无定义',
        'zero_error_variance': '残差方差为零',
        'p_value_unavailable': 'p 值不可用',
    }.get(value, value)

def show_selection_tables(selection, show_table):
    if selection.get('method') == 'information_criteria':
        criterion_label = _criterion_label(selection['criterion'])
        show_table('选择历史', ['步骤', '动作', '项', 'p',
                                     f'{criterion_label} 前',
                                     f'{criterion_label} 后', '误差df'], [
            [step['step'], '进入', step['label'], step.get('p'),
             step.get('criterion_before'), step.get('criterion_after'),
             step['error_df']]
            for step in selection['selection_steps']])
        path = selection['criterion_path']
        if path:
            best_step = min(path, key=lambda item: item['value'])['step']
            show_table('信息准则路径', [
                '步骤', '模型项', '秩', '残差df', 'SSE', 'k',
                criterion_label, '最终选择'], [
                [item['step'], '、'.join(
                    f'{term[0]}²' if len(term) == 2 and term[0] == term[1]
                    else '*'.join(term) for term in item['terms']),
                 item['rank'], item['error_df'], item['sse'], item['k'],
                 item['value'], '是' if item['step'] == best_step else '']
                for item in path])
    else:
        show_table('选择历史', ['步骤', '动作', '项', 'F', 'p',
                                     'SSE 前', 'SSE 后', '秩前', '秩后',
                                     '误差df'], [
            [step['step'], '进入' if step['action'] == 'enter' else '移除',
             step['label'], step['f'], step['p'], step['sse_before'],
             step['sse_after'], step['rank_before'], step['rank_after'],
             step['error_df']] for step in selection['selection_steps']])
    candidate_rows = [
        [step['step'], '移除' if step['action'] == 'remove' else '进入',
         item['label'], item.get('f'), item.get('p_value'),
         item.get('criterion_value'),
         item.get('df_changed'), item.get('error_df'),
         _selection_status_label(item.get('status', ''))]
        for step in selection['candidate_path']
        for item in step['candidates']]
    if candidate_rows:
        criterion_column = ([_criterion_label(selection['criterion'])]
                            if selection.get('method') == 'information_criteria'
                            else [])
        show_table('候选项判据',
                        ['步骤', '动作', '候选项', 'F', 'p']
                        + criterion_column + ['新增/移除df', '残差df', '状态'],
                        [row[:5] + ([row[5]] if criterion_column else [])
                         + row[6:] for row in candidate_rows])
    show_table('选模汇总', ['项目', '值'], [
        ['方法', _selection_method_label(selection.get('method', 'stepwise'))],
        ['判据', selection.get('criterion_definition')],
        ['信息准则', _criterion_label(selection.get('criterion'))
         if selection.get('method') == 'information_criteria' else None],
        ['最佳准则值', selection.get('best_criterion')],
        ['进入α', selection.get('alpha_enter')
         if selection.get('method') in ('stepwise', 'forward') else None],
        ['移除α', selection.get('alpha_remove')
         if selection.get('method') in ('stepwise', 'backward') else None],
        ['强制项', '、'.join('*'.join(term) for term in selection['forced_terms']) or '无'],
        ['最终模型', '、'.join(
            f'{term[0]}²' if len(term) == 2 and term[0] == term[1]
            else '*'.join(term) for term in selection['selected_terms']) or '仅截距'],
        ['停止原因', _selection_stop_label(selection['stop_reason'])],
        ['迭代步数', selection['iterations']],
        ['最终秩', selection['final_rank']],
        ['最终残差df', selection['final_residual_df']],
        ['候选项数', len(selection['candidate_terms'])],
        ['推断边界', selection['note']]])
