"""Shared analysis guide and Web destinations."""
# Each purpose offers the data structures that affect its choice of method.
GUIDE = {
    '了解数据分布': {
        '连续测量': [
            ('描述性统计', 'describe', '先看中心、离散程度和异常值。'),
            ('直方图与分布拟合', 'singleHisto', '观察分布形状和可能的多峰。'),
            ('正态性检验', 'norm_test', '在独立观测上检验正态前提，结合概率图判断。')],
    },
    '比较总体均值': {
        '一个样本对目标': [('单样本均值 t 检验', 'mean_1sample', '样本独立；小样本检查严重偏态和异常值。')],
        '两个独立样本': [('双样本 t 检验', 'mean_2samples', '组间独立；方差不齐可选 Welch。'),
                         ('Mann–Whitney 检验', ('nonparametric', 'mann'), '比较两组秩分布，按位置差解释需分布形状相近。')],
        '两次配对测量': [('配对 t 检验', 'paired_t', '同一对象成对匹配，检查配对差的分布。')],
        '三个或更多独立样本': [('单因子方差分析', 'anova_1way', '一项分组因素；检查残差与方差假设。')],
        '三次或更多重复测量': [('Friedman 检验', ('nonparametric', 'friedman'), '完整匹配区组或重复测量的秩比较。')],
    },
    '比较比例或发生率': {
        '一组不合格品': [('单比率检验', 'prop_1sample', '每单位一个二分类结果，与目标比例比较。')],
        '两组独立不合格品': [('双比率检验', 'prop_2samples', '两组独立，每单位一个二分类结果。')],
        '多组独立类别计数': [('列联表与卡方检验', 'chi2table', '分类频数，检查期望频数是否充足。')],
        '一组事件计数与暴露量': [('单样本泊松率检验', 'poisson_rate_1sample', '独立计数和对应暴露量，与目标发生率比较。')],
        '两组独立事件计数与暴露量': [('双样本泊松率检验', 'poisson_rate_2samples', '按各组暴露量比较事件率。')],
    },
    '比较波动程度': {
        '一个连续样本': [('单样本标准差检验', 'var_1sample', '与目标标准差比较，检查所选检验的分布要求。')],
        '两个独立连续样本': [('双样本离散度检验', 'variance_ratio', '比较两组离散程度，按数据分布选方法。')],
        '多个独立连续样本': [('多样本标准差检验', 'multi_var', '比较多个独立组的波动。')],
    },
    '评价测量系统': {
        '计量型：评价员测量相同工件': [('交叉量具 R&R', 'grr', '每位评价员重复测量相同工件。')],
        '计量型：评价员测量不同工件': [('嵌套量具 R&R', 'grr_nst', '工件嵌套在评价员内，例如破坏性测量。')],
        '计量型：已知参考值': [('量具线性与偏倚', 'gage_linearity', '比较测量值与覆盖工作范围的已知参考值。'),
                             ('量具研究（1 型）', 'type1_gage', '对同一标准件重复测量。')],
        '属性型：分类评级': [('属性一致性分析', 'attribute_agreement', '各评价员对同一组样本评级，可提供标准答案。')],
    },
    '评价过程能力': {
        '连续测量，过程稳定，近似正态': [('正态过程能力', ('capability_analysis', '正态能力'), '用工程规格限比较过程位置和波动。')],
        '连续测量，过程稳定，明显非正态': [('非正态过程能力', ('capability_analysis', '非正态能力'), '按拟合或变换结果检查尾部。')],
        '不合格品数': [('二项过程能力', 'binomial_capability', '每个单位只记一次合格或不合格。')],
        '缺陷数与检验机会': [('泊松过程能力', 'poisson_capability', '每个单位可出现多个缺陷，需要对应暴露量。')],
    },
    '判断过程稳定性': {
        '连续单值，常规监控': [('I-MR', 'cChartIMR', '每个时间点只有一个测量值；保持时间顺序。')],
        '小型合理子组，常规监控': [('Xbar-R', 'cChartXBR', '用子组极差监控波动，再解释均值图。'),
                             ('中位数控制图', ('cChartSubgroup', '中位数'), '等大小子组，每组 2–10 点；同时检查 R 图。')],
        '较大合理子组，常规监控': [('Xbar-S', 'cChartXBS', '用子组标准差监控组内波动。')],
        '连续测量，探测小幅偏移': [('高级 SPC 控制图', 'advanced_spc', '较小持久偏移可考虑 EWMA 或 CUSUM，确认基线稳定。')],
        '不合格品数，样本量固定': [('NP 图', 'cChartNP', '固定样本量下监控不合格单位计数。')],
        '不合格品数，样本量变化': [('P 图', 'cChartP', '样本量变化时监控不合格品比例。')],
        '缺陷数，检验机会固定': [('C 图', 'cChartC', '每期检验机会相同，监控缺陷数。')],
        '缺陷数，检验机会变化': [('U 图', 'cChartU', '每期机会量可变，监控单位机会缺陷数。')],
    },
    '分析影响因素': {
        '连续响应与连续变量': [('相关分析', 'correlation', '探索成对关联；结合散点图和分析背景。'),
                         ('完整回归分析', 'advanced_regression', '估计给定其他变量时的关联，检查残差与预测表现。')],
        '事件计数': [('泊松回归', ('advanced_regression', 'Poisson'), '分析计数与解释变量的关系，检查离散程度。')],
    },
    '筛选及优化试验因素': {
        '计划筛选候选因素': [('两水平部分因子设计', 'fractional', '用较少运行筛选因素，先核对别名结构。')],
        '拟合连续因素曲率': [('创建中心复合设计', 'ccd', '用于二阶响应面，考虑轴点范围。')],
        '已有响应面模型或设计': [('优化响应面', 'optimize', '在模型支持范围内按目标或期望度选择运行条件。')],
    },
    '确定试验样本量': {
        '均值、比例或其他基础检验': [('基础功效与样本量', 'basic_power', '输入有工程意义的效应、显著性水平和目标功效。')],
        '两水平因子设计': [('试验设计功效与样本量', 'doe_power', '使用已有设计估计检测指定效应所需的重复次数。')],
    },
}


WEB_ACTIONS = {
    'describe': ('describe',),
    'singleHisto': ('histogram',),
    'norm_test': ('normality',),
    'mean_1sample': ('t_test',),
    'mean_2samples': ('two_sample_t',),
    ('nonparametric', 'mann'): ('mann_whitney',),
    ('nonparametric', 'friedman'): ('friedman',),
    'paired_t': ('paired_t',),
    'anova_1way': ('one_way_anova',),
    'prop_1sample': ('proportion_1',),
    'prop_2samples': ('proportion_2',),
    'chi2table': ('chi_square_contingency',),
    'poisson_rate_1sample': ('poisson_rates_1',),
    'poisson_rate_2samples': ('poisson_rates_2',),
    'var_1sample': ('single_std_test',),
    'variance_ratio': ('variance_ratio',),
    'multi_var': ('multi_variance',),
    'grr': ('gage_rr_crossed',),
    'grr_nst': ('gage_rr_nested',),
    'gage_linearity': ('gage_linearity',),
    'type1_gage': ('type1_gage',),
    'attribute_agreement': ('attribute_agreement',),
    ('capability_analysis', '正态能力'): ('process_capability',),
    ('capability_analysis', '非正态能力'): ('process_capability',),
    'binomial_capability': ('binomial_capability',),
    'poisson_capability': ('poisson_capability',),
    'cChartIMR': ('spc_i_mr',),
    'cChartXBR': ('spc_xbar_r',),
    ('cChartSubgroup', '中位数'): ('spc_median',),
    'cChartXBS': ('spc_xbar_s',),
    'advanced_spc': ('spc_ewma', 'spc_cusum'),
    'cChartNP': ('spc_np',),
    'cChartP': ('spc_p',),
    'cChartC': ('spc_c',),
    'cChartU': ('spc_u',),
    'correlation': ('correlation',),
    'advanced_regression': ('regression_ols',),
    ('advanced_regression', 'Poisson'): ('regression_poisson',),
    'fractional': ('create_fractional',),
    'ccd': ('create_ccd',),
    'optimize': ('doe_continuous_rsm_optimization',),
    'basic_power': ('basic_power',),
    'doe_power': ('doe_power',),
}


def web_analysis_guide():
    return {purpose: {structure: [
        dict(label=label, destinations=WEB_ACTIONS[action],
             reason=reason if action != ('capability_analysis', '非正态能力')
             else '先选择适用的非正态分布或变换，再检查拟合与尾部。')
        for label, action, reason in methods]
        for structure, methods in structures.items()}
        for purpose, structures in GUIDE.items()}
