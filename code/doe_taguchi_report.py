"""田口静态和动态分析的共用表格及图形。"""

STATIC_LABELS = {
    'Smaller is better': 'smaller',
    'Larger is better': 'larger',
    'Nominal is best (I)': 'nominal',
    'Nominal is best (II)': 'nominal_ii',
}


def show_taguchi_tables(result, show_table):
    dynamic = result["kind"] == "dynamic"
    if dynamic:
        show_table('动态拟合', ['控制设定', 'n', '斜率', '截距', 'MSE', 'df', '动态S/N'], [
            ['、'.join(f'{key}={value}' for key, value in row['settings'].items()),
             row['n'], row['slope'], row['intercept'], row['mse'], row['df'], row['sn']]
            for row in result['combinations']])
        _response_tables(show_table, result, result['slope_table'], '斜率')
        _response_tables(show_table, result, result['response_table'], '动态 S/N')
    else:
        headers = (['控制设定', 'n', 'Mean', 'SD', 'ln(SD)', 'S/N']
                   if result['ln_sd'] else ['控制设定', 'n', 'Mean', 'SD', 'S/N'])
        show_table('组合统计', headers, [
            ['、'.join(f'{key}={value}' for key, value in row['settings'].items()),
             row['n'], row['mean'], row['sd'],
             *([row['ln_sd']] if result['ln_sd'] else []), row['sn']]
            for row in result['combinations']])
        _response_tables(show_table, result, result['response_table'], 'S/N')
        show_table('设定', ['项目', '值'], [
            ['S/N 类型', next(label for label, key in STATIC_LABELS.items() if key == result["kind"])],
            ['adjusted', '是' if result['adjusted'] else '否'],
            ['ln(s)', '是' if result['ln_sd'] else '否'],
            ['原始观测数', result['n_observations']]])


def _response_tables(show_table, result, table, label):
    ln_sd = bool(result.get('ln_sd'))
    show_table(f'{label}响应表', ['因子', '水平', 'Mean',
                                      'ln(SD)' if ln_sd else 'SD', 'S/N', '效应', 'n'], [
        [row['factor_id'], level['level'], level['mean'],
         level.get('ln_sd') if ln_sd else level['sd'],
         level['sn'], level['effect'], level['n']]
        for row in table['factors'] for level in row['levels']])
    show_table(f'{label} Delta', ['因子', 'Delta', 'Rank'], [
        [row['factor_id'], row['delta'], row['rank']]
        for row in sorted(table['factors'], key=lambda item: item['rank'])])


def plot_taguchi(figure, result):
    dynamic = result["kind"] == "dynamic"
    from chart_style import font_families
    from matplotlib.font_manager import FontProperties
    font = FontProperties(family=font_families('Microsoft YaHei'))
    if dynamic:
        axes = figure.subplots(2, 2)
        for row in result['combinations'][:6]:
            axes[0, 0].plot(row['signal'], row['response'], marker='o',
                            linestyle='none')
            span = [float(row['signal'].min()), float(row['signal'].max())]
            axes[0, 0].plot(span, [row['intercept'] + row['slope'] * value
                                   for value in span], linewidth=1)
        axes[0, 0].set_title('Signal vs Response')
        axes[0, 0].set_xlabel('Signal')
        axes[0, 0].set_ylabel('Response')
        _effect_panel(axes[0, 1], result['slope_table'], '斜率主效应')
        _effect_panel(axes[1, 0], result['response_table'], '动态 S/N 主效应')
        residuals = [value for row in result['combinations']
                     for value in (row['response'] - row['intercept']
                                   - row['slope'] * row['signal'])]
        axes[1, 1].scatter(range(1, len(residuals) + 1), residuals)
        axes[1, 1].axhline(0, color='gray')
        axes[1, 1].set_title('残差（按观测顺序）')
    else:
        axes = figure.subplots(2, 2)
        _effect_panel(axes[0, 0], result['response_table'], 'S/N 主效应')
        _effect_panel(axes[0, 1], result['response_table'], 'Mean 主效应',
                           metric='mean')
        _effect_panel(axes[1, 0], result['response_table'], 'SD 主效应',
                           metric='sd')
        values = [row['sn'] for row in result['combinations']]
        axes[1, 1].scatter(range(1, len(values) + 1), values)
        axes[1, 1].set_title('各控制组合 S/N')
        axes[1, 1].set_xlabel('控制组合')
    for axis in axes.flat:
        axis.title.set_fontproperties(font)
        axis.xaxis.label.set_fontproperties(font)
        axis.yaxis.label.set_fontproperties(font)
    figure.tight_layout()


def _effect_panel(axis, table, title, metric='sn'):
    for row in table['factors']:
        axis.plot(range(1, len(row['levels']) + 1),
                  [level[metric] for level in row['levels']], marker='o',
                  label=row['factor_id'])
    axis.set_title(title)
    axis.set_xticks(range(1, len(table['factors'][0]['levels']) + 1))
    axis.legend()


def show_noise_tables(result, show_table):
    show_table('控制设定', ['控制运行', '控制设定', '信号', '噪声条件数',
                          '观测数', 'Mean', 'SD', '噪声均值极差', 'S/N'], [
        [row['control_run_id'],
         '、'.join(f'{key}={value}' for key, value in row['settings'].items()),
         row['signal'], row['condition_count'], row['observation_count'],
         row['mean'], row['sd'], row['condition_mean_range'], row['sn']]
        for row in result['rows']])
    show_table('噪声设置', ['控制运行', '噪声条件', '噪声设定', '重复', '标准序', '运行 ID',
                           '观测数', 'Mean', 'SD', '重复内极差'], [
        [row['control_run_id'], condition['condition_id'],
         '、'.join(f'{key}={value}' for key, value in condition['noise_settings'].items()),
         '、'.join(map(str, condition['replicates'])),
         '、'.join(map(str, condition['standard_orders'])),
         '、'.join(map(str, condition['run_ids'])), condition['n'],
         condition['mean'], condition['sd'], condition['response_range']]
        for row in result['rows'] for condition in row['noise_conditions']])
    table = result['response_table']
    show_table('因子水平 S/N', ['因子', '水平', 'Mean', 'SD', 'S/N'], [
        [row['factor_id'], level['level'], level['mean'], level['sd'], level['sn']]
        for row in table['factors'] for level in row['levels']])
    show_table('Delta/Rank', ['因子', 'Delta', 'Rank'], [
        [row['factor_id'], row['delta'], row['rank']]
        for row in sorted(table['factors'], key=lambda item: item['rank'])])


def show_noise_model_tables(result, show_table):
    show_table('系数', ['模型项', '估计值', '标准误', 't', 'p', '95% CI'], [
        [term, estimate,
         next((row['se'] for row in result['inference'] or ()
               if row['term'] == term), None),
         next((row['t'] for row in result['inference'] or ()
               if row['term'] == term), None),
         next((row['p'] for row in result['inference'] or ()
               if row['term'] == term), None),
         (None if not result['inference'] else
          f"{next(row['ci_low'] for row in result['inference'] if row['term'] == term):.6g}–"
          f"{next(row['ci_high'] for row in result['inference'] if row['term'] == term):.6g}")]
        for term, estimate in (result['coefficients'] or {}).items()])
    show_table('交互可估性', ['交互项', '状态'], [
        [row['interaction'], '可估' if row['estimable'] else '不可估/混杂']
        for row in result['interaction_estimability']])
    if result['residuals'] is not None:
        show_table('残差', ['运行 ID', '拟合值', '残差'], [
            [row['run_id'], row['fitted'], row['residual']]
            for row in result['residuals']])
    show_table('控制组合', ['最优', '控制设置', '预测 Mean', '预测 SD', '目标偏差', '已观测'], [
        ['✓' if row['settings'] == result['best'] else '',
         '；'.join(f'{key}={value}' for key, value in row['settings'].items()),
         row['predicted_mean'], row['predicted_sd'], row['target_deviation'],
         '是' if row['observed_control_setting'] else '否']
        for row in result['candidates']])
