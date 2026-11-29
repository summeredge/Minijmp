from tkinter import Frame, Menu, BOTH, Toplevel, END, Tk
import pickle
import os
import platform
import time
import re
###############################
from pandastable_local import config, plotting
# ####### Own Module ###########
from worksheets import Worksheets
from modified_app import Minijmp_pre
from icon_resource import create_icon_image, create_plot_icon_images
from modified_table import MTable as Table
from plots import plot_viewer
from txt_output import txt_viewer
from help_link import open_help
from project_results import figure_png, png_image, report_block, restore_block


class Minijmp(Worksheets, Minijmp_pre):
    """Basic test frame for the table"""

    def __init__(self, parent=None):
        self.parent = parent
        Frame.__init__(self)
        self.main = self.master
        self.main.geometry('600x400+50+100')
        #  self.main.title('Untitled - Minijmp')

        # Get platform into a variable
        self.currplatform = platform.system()
        self.setConfigDir()
        if not hasattr(self, 'defaultsavedir'):
            self.defaultsavedir = os.path.join(os.path.expanduser('~'))
        self.loadAppOptions()
        # start logging
        self.start_logging()

        self.init_worksheets()
        self.createMenuBar()
        self.setStyles()
        self.clipboarddf = None
        self.projopen = False
        self.plots = dict()
        self.table.tOut = None

        self.main.protocol('WM_DELETE_WINDOW', self.quit)
        self.main.lift()
        self.pickle_fname = None
        self.update_title()
        return

    def createMenuBar(self):
        """Create the menu bar for the application. """

        self.menu = Menu(self.main)
        file_menu = Menu(self.menu, tearoff=0)
        # add recent first
        #  self.createRecentMenu(file_menu)
        filemenuitems = {'01新建项目': {'cmd': self.new_file},
                         '02打开项目': {'cmd': self.load_file},
                         '04保存': {'cmd': self.save_file},
                         '05另存为': {'cmd': self.save_as_file},
                         '06sep': '',
                         '07导入 CSV': {'cmd': self.import_csv},
                         '08高级导入': {'cmd': lambda: self.import_csv(advanced=True)},
                         '09导入 PI 数据': {'cmd': self.import_pi_data},
                         '10导入 Excel': {'cmd': self.load_excel},
                         '10导出 CSV': {'cmd': lambda: self._call('doExport')},
                         '10导出当前表（单表 / Excel）': {'cmd': self.export_sheet},
                         '11sep': '',
                         '12退出': {'cmd': self.quit}}

        self.file_menu = self.createPulldown(
            self.menu, filemenuitems, var=file_menu)
        self.menu.add_cascade(label='文件', menu=self.file_menu['var'])

        sheetmenu = {'01新增工作表': {'cmd': self.addSheet},
                     '02复制工作表': {'cmd': self.copySheet},
                     '03重命名工作表': {'cmd': self.renameSheet},
                     '04删除工作表': {'cmd': self.deleteSheet},
                     '05合并项目工作表': {'cmd': self.merge_project_worksheets}}
        self.sheet_menu = self.createPulldown(self.menu, sheetmenu)
        self.menu.add_cascade(label='工作表', menu=self.sheet_menu['var'])

        editmenuitems = {'01撤销 (Ctrl+Z)': {'cmd': self.undo},
                         '02重做': {'cmd': lambda: self._call('redo')},
                         '03粘贴（不含表头）(Ctrl+V)': {'cmd': lambda: self._call('paste')},
                         '04粘贴（含表头）': {'cmd': lambda: self._call('paste_header')},
                         '05复制整表': {'cmd': self.copyTable},
                         '06复制所选 (Ctrl+C)': {'cmd': lambda: self._call('copy')},
                         '07删除所选并上移': {'cmd': lambda: self._call('clearDataUp')},
                         '08清除所选 (Del)': {'cmd': lambda: self._call('clearData')},
                         '13查找/替换 (Ctrl+F)': {'cmd': self.findText},
                         '20sep': 'ddddd',
                         '24首选项': {'cmd': self.currentTablePrefs}}
        self.edit_menu = self.createPulldown(self.menu, editmenuitems)
        self.menu.add_cascade(label='编辑', menu=self.edit_menu['var'])

        self.view_menu = {
            '01放大': {
                'cmd': lambda: self._call('zoomIn')}, '02缩小': {
                'cmd': lambda: self._call('zoomOut')}, '03列宽自动换行': {
                'cmd': lambda: self._call('setWrap')}, '04sep': '', '05深色主题': {
                    'cmd': lambda: self._call(
                        'setTheme', name='dark')}, 
                        # '06Bold Theme': {'cmd': lambda: self._call(
                        #         'setTheme', name='bold')}, 
                                '07浅色主题': {
                                    'cmd': lambda: self._call(
                                        'setTheme', name='default')},
            '08查看统计结果': {'cmd': self.view_sheet_results},
            '09分析导航': {'cmd': self.toggle_result_navigation},
        }
        self.view_menu = self.createPulldown(self.menu, self.view_menu)
        self.menu.add_cascade(label='视图', menu=self.view_menu['var'])

        self.data_menu = {
            '01创建分类变量': {'cmd': lambda: self._call('createCategorical')},
            '02应用函数': {'cmd': lambda: self._call('applyColumnFunction')},
            '03重抽样/变换': {'cmd': lambda: self._call('applyTransformFunction')},
            '04取值计数': {'cmd': lambda: self._call('valueCounts')},
            '05字符串处理': {'cmd': lambda: self._call('applyStringMethod')},
            '06日期/时间转换': {'cmd': lambda: self._call('convertDates')},
            '10sep': '',
            '11时间戳与采样周期检查': {'cmd': lambda: self.industrial_time('时间戳与采样周期检查')},
            '12时间对齐与重采样': {'cmd': lambda: self.industrial_time('时间对齐与重采样')},
            '13缺失值与异常值处理': {'cmd': lambda: self.industrial_time('缺失值与异常值处理')},
            '14时序滤波': {'cmd': lambda: self.industrial_time('时序滤波')},
            '15sep': '',
            '22筛选行': {'cmd': lambda: self._call('queryBar')},
            '23子集化工作表': {'cmd': self.subset_sheet},
            '24按类别拆分工作表': {'cmd': self.split_worksheet},
            '32拆分数据列': {'cmd': lambda: self._call('splitColumn')},
            '33逆堆叠列': {'cmd': lambda: self.worksheet_calculation('逆堆叠列')},
            '33堆叠所选列': {'cmd': lambda: self._call('stackColumn')},
            '34全部列排序': {'cmd': lambda: self._call('sortAll')},
            '35所选列排序': {'cmd': lambda: self._call('sortSelected')},
            '42首行提升为列名': {'cmd': lambda: self._call('row1ToHeader')},
            '30sep': '', '40sep': ''}
        self.data_menu = self.createPulldown(self.menu, self.data_menu)
        self.menu.add_cascade(label='数据', menu=self.data_menu['var'])

        self.table_menu = {
            #  '01Describe Table': {'cmd': self.describe},
            '02转换列名': {'cmd': lambda: self._call('convertColumnNames')},
            '03转换为数值': {'cmd': lambda: self._call('convertNumeric')},
            '05查找重复项': {'cmd': lambda: self._call('findDuplicates')},
            #  '06Correlation Matrix': {'cmd': lambda: self._call('corrMatrix')},
            #  '07Concatenate Tables': {'cmd': self.concat},
            '08表格转换为文本': {'cmd': lambda: self._call('showasText')},
            '09表格信息': {'cmd': lambda: self._call('showInfo')},
            '10sep': '',
            '10列公式': {'cmd': lambda: self._call('calculator')},
            '11数值变换': {'cmd': lambda: self._call('transform')},
            '12分组聚合': {'cmd': lambda: self._call('aggregate')},
            '13交叉表': {'cmd': lambda: self._call('crosstab')},
            '14合并/拼接表': {'cmd': lambda: self._call('doCombine')},
            '15透视表': {'cmd': lambda: self._call('pivot')},
            '16逆透视表': {'cmd': lambda: self._call('melt')},
            '18sep': '',
            '19从列随机抽样': {'cmd': lambda: self.worksheet_calculation('从列随机抽样')},
            '20生成随机数据': {'cmd': lambda: self.worksheet_calculation('生成随机数据')},
            '21概率分布': {'cmd': lambda: self.worksheet_calculation('概率分布')},
        }
        self.table_menu = self.createPulldown(self.menu, self.table_menu)
        self.menu.add_cascade(label='工具', menu=self.table_menu['var'])

        from doe_dialog import CreateDOE, CreateGeneralFactorial, AnalyzeDOE
        from doe_foldover_dialog import FoldoverDOE
        from doe_splitplot_dialog import CreateSplitPlot
        from doe_optimize_dialog import OptimizeRSM
        from doe_predict_dialog import PredictRSM
        from doe_overlay_dialog import OverlayContours
        from doe_custom_dialog import DefineCustomDOE
        from doe_optimal_dialog import (AugmentDesignDialog, EvaluateDesignDialog,
                                        ModifyDesignDialog, OptimalDesignDialog)
        from doe_mixture_dialog import (AnalyzeMixtureDesign, CreateMixtureDesign,
                                        MixtureOptimalDesignDialog, MixturePlots,
                                        OptimizeMixture, PredictMixture)
        from doe_taguchi_dialog import CreateTaguchi
        from doe_taguchi_analysis_dialog import AnalyzeTaguchi
        from doe_binary_dialog import AnalyzeBinaryDOE
        from doe_variability_dialog import AnalyzeVariabilityDOE
        from doe_power_dialog import AnalyzeDOEPower
        self.doe_menu = self.createPulldown(self.menu, {
            '01创建两水平全因子设计': {'cmd': lambda: CreateDOE(self)},
            '02创建两水平部分因子设计': {
                'cmd': lambda: CreateDOE(self, fractional=True)},
            '03分析因子设计': {'cmd': lambda: AnalyzeDOE(self)},
            '04创建中心复合设计': {'cmd': lambda: CreateDOE(self, ccd=True)},
            '05分析响应面模型': {'cmd': lambda: AnalyzeDOE(self)},
            '06优化响应面（DOE-4）': {'cmd': lambda: OptimizeRSM(self)},
            '07创建 Box-Behnken 设计': {'cmd': lambda: CreateDOE(self, bbd=True)},
            '08响应面预测': {'cmd': lambda: PredictRSM(self)},
            '09叠加等高线': {'cmd': lambda: OverlayContours(self)},
            '10创建 Plackett–Burman 设计': {'cmd': lambda: CreateDOE(self, pb=True)},
            '11创建筛选设计（DSD）': {'cmd': lambda: CreateDOE(self, dsd=True)},
            '12分析筛选设计': {'cmd': lambda: AnalyzeDOE(self, screening=True)},
            '13创建一般全因子设计': {'cmd': lambda: CreateGeneralFactorial(self)},
            '14折叠两水平部分因子设计': {'cmd': lambda: FoldoverDOE(self)},
            '15创建多因子裂区设计': {'cmd': lambda: CreateSplitPlot(self)},
            '16sep': '',
            '17定义自定义因子设计': {
                'cmd': lambda: DefineCustomDOE(self, 'custom_factorial')},
            '18定义自定义响应面设计': {
                'cmd': lambda: DefineCustomDOE(self, 'custom_rsm')},
            '19定义自定义筛选设计': {
                'cmd': lambda: DefineCustomDOE(self, 'custom_screening')},
            '20sep': '',
            '21修改设计': {'cmd': lambda: ModifyDesignDialog(self)},
            '22增加运行': {'cmd': lambda: AugmentDesignDialog(self)},
            '23选择最优设计': {'cmd': lambda: OptimalDesignDialog(self)},
            '24评价设计': {'cmd': lambda: EvaluateDesignDialog(self)},
            '25sep': '',
            '26创建混料设计': {'cmd': lambda: CreateMixtureDesign(self)},
            '27分析混料设计': {'cmd': lambda: AnalyzeMixtureDesign(self)},
            '28混料预测': {'cmd': lambda: PredictMixture(self)},
            '29优化混料响应': {'cmd': lambda: OptimizeMixture(self)},
            '30混料最优设计': {'cmd': lambda: MixtureOptimalDesignDialog(self)},
            '31混料图形': {'cmd': lambda: MixturePlots(self)},
            '32sep': '',
            '33创建 Taguchi 设计（静态）': {'cmd': lambda: CreateTaguchi(self)},
            '34创建 Taguchi 设计（动态）': {
                'cmd': lambda: CreateTaguchi(self, dynamic=True)},
            '35分析 Taguchi 设计': {'cmd': lambda: AnalyzeTaguchi(self)},
            '36因子设计二元响应分析': {
                'cmd': lambda: AnalyzeBinaryDOE(self, 'factorial')},
            '37筛选设计二元响应分析': {
                'cmd': lambda: AnalyzeBinaryDOE(self, 'screening')},
            '38响应面二元响应分析': {
                'cmd': lambda: AnalyzeBinaryDOE(self, 'rsm')},
            '39因子设计变异性分析': {
                'cmd': lambda: AnalyzeVariabilityDOE(self)},
        })

        self.stats_menu = {
            '01描述性统计': {'cmd': self.describe},
            '02多变量描述性统计': {'cmd': self.multi_describe},
            '04正态性检验': {'cmd': self.norm_test},
            '05置信区间': {'cmd': self.confidence_interval},
            '06分布拟合': {'cmd': self.fit_dist},
            '13相关分析': {'cmd': self.correlation},
            '16正交回归': {'cmd': self.ortho_fit},
            '14线性回归': {'cmd': self.linear_fit},
            '15残差图': {'cmd': self.resid},
            '17相关系数矩阵': {'cmd': self.multi_cor},
            '18完整回归分析': {'cmd': self.advanced_regression},
            '19泊松回归': {'cmd': lambda: self.advanced_regression(model='Poisson')},
            '20名义多分类 Logistic 回归': {'cmd': lambda: self.advanced_regression(model='Nominal')},
            '21有序 Logistic 回归': {'cmd': lambda: self.advanced_regression(model='Ordinal')},
            '22偏最小二乘回归（PLS）': {'cmd': lambda: self.advanced_regression(model='PLS')},
            '23时间序列分析': {'cmd': self.time_series_analysis},
            '25单样本均值 t 检验': {'cmd': self.mean_1sample},
            '26单样本均值 Z 检验': {'cmd': self.mean_1sampleZ},
            '27单样本标准差检验': {'cmd': self.var_1sample},
            '28单比率检验': {'cmd': self.prop_1sample},
            '29双样本 t 检验': {'cmd': self.mean_2samples},
            '30配对 t 检验': {'cmd': self.paired_t},
            '31双比率检验': {'cmd': self.prop_2samples},
            '32双样本离散度检验': {'cmd': self.variance_ratio},
            '32多样本标准差检验': {'cmd': self.multi_var},
            '32单样本泊松率检验': {'cmd': self.poisson_rate_1sample},
            '32双样本泊松率检验': {'cmd': self.poisson_rate_2samples},
            '34单因子方差分析': {'cmd': self.anova_1way},
            #  '33Mean Comparison t': {'cmd': self.JMP_t_test},
            '35双因子方差分析': {'cmd': self.anova_2way},
            '35固定效应一般线性模型': {'cmd': self.fixed_effects},
            '36基础功效与样本量': {'cmd': self.basic_power},
            '36试验设计功效与样本量': {'cmd': lambda: AnalyzeDOEPower(self)},
            '42列联表与卡方检验': {'cmd': self.chi2table},
            '43比率卡方检验': {'cmd': self.chi2prop},
            '06sep': '', '24sep': '', '33sep': '', '40sep': ''}
        self.stats_menu = self.createPulldown(self.menu, self.stats_menu)
        multivariate = self.createPulldown(self.stats_menu['var'], {
            '01主成分分析': {'cmd': self.pca_analysis},
            '02观测聚类': {'cmd': lambda: self.hierarchical_cluster('observations')},
            '03变量聚类': {'cmd': lambda: self.hierarchical_cluster('variables')},
            '04K-means 聚类': {'cmd': self.kmeans_cluster},
            '05因子分析': {'cmd': self.factor_analysis},
            '06判别分析': {'cmd': self.discriminant_analysis},
            '07简单对应分析': {'cmd': lambda: self.correspondence_analysis('ca')},
            '08多重对应分析': {'cmd': lambda: self.correspondence_analysis('mca')},
        })
        self.stats_menu['var'].add_cascade(label='多变量分析', menu=multivariate['var'])
        from sample_test_dialog import EQUIVALENCE_TITLES, NONPARAMETRIC_TITLES
        nonparametric = Menu(self.stats_menu['var'], tearoff=False)
        for kind, label in NONPARAMETRIC_TITLES.items():
            nonparametric.add_command(label=label, command=lambda key=kind: self.nonparametric(key))
        self.stats_menu['var'].add_cascade(label='非参数检验', menu=nonparametric)
        equivalence = Menu(self.stats_menu['var'], tearoff=False)
        for kind, label in EQUIVALENCE_TITLES.items():
            equivalence.add_command(label=label, command=lambda key=kind: self.equivalence(key))
        self.stats_menu['var'].add_cascade(label='等效性检验', menu=equivalence)
        self.stats_menu['var'].add_cascade(label='试验设计（DOE）', menu=self.doe_menu['var'])
        self.menu.add_cascade(label='统计', menu=self.stats_menu['var'])

        self.quality_menu = {
            '50帕累托图': {'cmd': self.pareto_chart},
            '51运行图': {'cmd': self.run_chart},
            '52因果图': {'cmd': self.cause_effect},
            '53多变异图': {'cmd': self.multi_vari},
            '54属性一致性分析': {'cmd': self.attribute_agreement},
            '49sep': '',
            '01量具 R&R 研究（交叉）': {'cmd': self.grr},
            '02量具 R&R 研究（嵌套）': {'cmd': self.grr_nst},
            '02量具研究（1 型）': {'cmd': self.type1_gage},
            '02量具线性与偏倚': {'cmd': self.gage_linearity},
            '07过程能力分析 (Cpk)': {'cmd': self.cpk},
            '08含子组的 Cpk': {'cmd': self.cpksub},
            '09正态过程能力（完整）': {'cmd': lambda: self.capability_analysis('正态能力')},
            '10非正态过程能力': {'cmd': lambda: self.capability_analysis('非正态能力')},
            '11Box-Cox / Johnson 变换': {'cmd': lambda: self.capability_analysis('变换诊断')},
            '12正态能力 Sixpack': {'cmd': lambda: self.capability_analysis('正态 Sixpack')},
            '13非正态能力 Sixpack': {'cmd': lambda: self.capability_analysis('非正态 Sixpack')},
            '14二项过程能力': {'cmd': self.binomial_capability},
            '15泊松过程能力': {'cmd': self.poisson_capability},
            '22容差区间': {'cmd': self.ti_norm},
            '32控制图 I-MR': {'cmd': self.cChartIMR},
            '33控制图 I（单值）': {'cmd': self.cChartI},
            '34控制图 MR（移动极差）': {'cmd': self.cChartMR},
            '35控制图 Xbar-R': {'cmd': self.cChartXBR},
            '36控制图 Xbar-S': {'cmd': self.cChartXBS},
            '36控制图 Xbar': {'cmd': lambda: self.cChartSubgroup('Xbar')},
            '36控制图 R': {'cmd': lambda: self.cChartSubgroup('R')},
            '36控制图 S': {'cmd': lambda: self.cChartSubgroup('S')},
            '37高级 SPC 控制图': {'cmd': self.advanced_spc},
            '38罕见事件控制图': {'cmd': self.rare_events},
            '42控制图 NP': {'cmd': self.cChartNP},
            '43控制图 P': {'cmd': self.cChartP},
            '44控制图 C': {'cmd': self.cChartC},
            '45控制图 U': {'cmd': self.cChartU},
            '06sep': '', '20sep': '', '30sep': '', '40sep': ''}
        self.quality_menu = self.createPulldown(self.menu, self.quality_menu)
        self.menu.add_cascade(label='质量', menu=self.quality_menu['var'])

        plot_icons = create_plot_icon_images(self)
        self.plots_menu = {
            '01通用绘图器': {'cmd': self.plot_selected, 'img': plot_icons['carbon-chart--custom']},
            '53保存图形': {'cmd': self.addPlot},
            '54清除图形': {'cmd': self.updatePlotsMenu},
            '55PDF 报告': {'cmd': self.pdfReport},
            '12直方图与分布拟合': {'cmd': self.singleHisto, 'img': plot_icons['carbon-chart--histogram']},
            '13分组直方图': {'cmd': self.multiHisto, 'img': plot_icons['carbon-chart--cluster-bar']},
            '14二维直方图': {'cmd': self.xyHisto, 'img': plot_icons['carbon-chart--treemap']},
            '15多变量箱线图': {'cmd': self.singleBox, 'img': plot_icons['carbon-chart--candlestick']},
            '16分组箱线图': {'cmd': self.multiBox, 'img': plot_icons['carbon-chart--violin-plot']},
            '18分组计数图': {'cmd': self.countPlot, 'img': plot_icons['carbon-chart--cluster-bar']},
            '17条形图': {'cmd': lambda: self.basicPlot('bar'), 'img': plot_icons['carbon-chart--bar']},
            '19饼图': {'cmd': lambda: self.basicPlot('pie'), 'img': plot_icons['carbon-chart--pie']},
            '20线条图': {'cmd': self.linePlot, 'img': plot_icons['carbon-chart--line']},
            '21时间序列图': {'cmd': self.timeSeriesPlot, 'img': plot_icons['carbon-chart--line--data']},
            '22散点图': {'cmd': self.dotPlot, 'img': plot_icons['carbon-chart--scatter']},
            '23区域图': {'cmd': lambda: self.basicPlot('area'), 'img': plot_icons['carbon-chart--area-smooth']},
            '24点图': {'cmd': lambda: self.basicPlot('dotplot'), 'img': plot_icons['carbon-chart--lollipop']},
            '25矩阵图': {'cmd': lambda: self.basicPlot('scatter_matrix'), 'img': plot_icons['tabler-grid-dots']},
            '26等值线图': {'cmd': lambda: self.basicPlot('contour'), 'img': plot_icons['tabler-chart-arcs-3']},
            '27三维散点图': {'cmd': lambda: self.basicPlot('scatter3d'), 'img': plot_icons['tabler-chart-scatter-3d']},
            '28三维曲面图': {'cmd': lambda: self.basicPlot('surface'), 'img': plot_icons['carbon-chart--3D']},
            '30sep': '',
            '34气泡图': {'cmd': lambda: self.statPlot('bubble'), 'img': plot_icons['carbon-chart--bubble']},
            '35经验累积分布函数图': {'cmd': lambda: self.statPlot('ecdf'), 'img': plot_icons['tabler-chart-area-line']},
            '36单值图': {'cmd': lambda: self.statPlot('individual'), 'img': plot_icons['carbon-chart--point']},
            '37区间图': {'cmd': lambda: self.statPlot('interval'), 'img': plot_icons['carbon-chart--error-bar']},
            '38边际图': {'cmd': lambda: self.statPlot('marginal'), 'img': plot_icons['carbon-chart--multitype']},
            '39茎叶图': {'cmd': lambda: self.statPlot('stem'), 'img': plot_icons['tabler-chart-dots-3']},
            '40样本概率图': {'cmd': lambda: self.statPlot('probability'), 'img': plot_icons['carbon-chart--line--data']},
            '32概率图': {'cmd': self.distDPPlot, 'img': plot_icons['carbon-chart--logistic-regression']},
            '33概率图对比': {'cmd': self.dist2XPlot, 'img': plot_icons['carbon-chart--multi-line']},
            '02sep': '', '50sep': '', '60sep': ''}
        self.plots_menu = self.createPulldown(self.menu, self.plots_menu)
        self.menu.add_cascade(label='图形', menu=self.plots_menu['var'])
        self.plot_menu_orig_len = len(self.plots_menu)

        self.debug_menu = {
            '01打印数据框': {'cmd': self.printDF},
            '06sep': ''}
        self.debug_menu = self.createPulldown(self.menu, self.debug_menu)
        self.menu.add_cascade(label='调试', menu=self.debug_menu['var'])

        self.help_menu = {'01帮助文档': {'cmd': lambda: open_help(parent=self.main)},
                          '03查看错误日志': {'cmd': self.showErrorLog},
                          '04关于': {'cmd': self.about}}
        self.help_menu = self.createPulldown(self.menu, self.help_menu)
        self.menu.add_cascade(label='帮助', menu=self.help_menu['var'])

        self.main.config(menu=self.menu)
        self.main.bind('<F1>', lambda event: open_help(parent=self.main))
        return

    def printDF(self):
        print(self.table.model.df)
        return

    def addPlot(self, table=None):
        """Store the current plot so it can be re-loaded"""

        table = table if table is not None else self.table
        if getattr(table, 'pf', None) is None:
            from tkinter import messagebox
            messagebox.showinfo('保存图形', '当前工作表还没有图形。', parent=self.main)
            return
        fig = table.pf.fig
        t = time.strftime("%H:%M:%S")
        source = next(name for name, item in self.sheets.items() if item is table)
        count = len(self.plots) + 1
        label = f'{source} {t} ({count})'
        while label in self.plots:
            count += 1
            label = f'{source} {t} ({count})'
        # dump and reload the figure to get a new object
        p = pickle.dumps(fig)
        fig = pickle.loads(p)
        self.plots[label] = fig
        record = self.capture_result_plot(table.pf, label)
        self._plot_records[label] = record
        self._add_stored_plot_menu(label)

    def _add_stored_plot_menu(self, label):
        def func(label):
            item = self.plots[label]
            if isinstance(item, bytes):
                self.show_result_plot(item, label)
            else:
                win = Toplevel()
                win.title(label)
                plotting.addFigure(win, item)

        menu = self.plots_menu['var']
        menu.add_command(label=label, command=lambda: func(label))

    def updatePlotsMenu(self, clear=True):
        """Clear stored plots"""

        if clear:
            self.plots = {}
            self._plot_records.clear()
            for record in self.project_results:
                record.pop('png', None)
            self.project_results[:] = [record for record in self.project_results if record['blocks']]
            self.refresh_result_navigation()
        menu = self.plots_menu['var']
        menu.delete(self.plot_menu_orig_len - 1, menu.index(END))
        return

    def run_sheet_analysis(self, table, title, columns, parameters, action):
        previous = getattr(table, 'pf', None)
        context = {'table': table, 'title': title, 'columns': columns, 'parameters': parameters,
                   'records': [], 'failed': False}
        old_scope = self._result_scope
        self._result_scope = context
        committed = False
        try:
            result = action()
            viewer = getattr(table, 'pf', None)
            if viewer is not None and viewer is not previous:
                self.capture_result_plot(viewer)
            if result is not False and not context['failed']:
                self.project_results.extend(context['records'])
                committed = True
                self.refresh_result_navigation()
            return result
        finally:
            if not committed:
                viewer = getattr(table, 'pf', None)
                record = getattr(viewer, '_project_result', None)
                if any(item is record for item in context['records']):
                    viewer._skip_project_result = True
            self._result_scope = old_scope

    def _new_result(self, table, title, *, additional=False):
        scope = self._result_scope
        if scope is not None and scope['table'] is table and scope['records'] and not additional:
            return scope['records'][0]
        source = next(name for name, item in self.sheets.items() if item is table)
        result = dict(source=source, source_label=source, title=title, blocks=[],
                      time=time.strftime('%Y-%m-%d %H:%M:%S'))
        if scope is not None and scope['table'] is table:
            result.update(title=scope['title'] or title, columns=scope['columns'],
                          parameters={key: str(value) for key, value in scope['parameters'].items()})
            scope['records'].append(result)
        else:
            self.project_results.append(result)
            self.refresh_result_navigation()
        return result

    def capture_result_plot(self, viewer, label=None):
        if label is None and (not any(axis.has_data() for axis in viewer.fig.axes)
                              or getattr(viewer, '_skip_project_result', False)):
            return
        record = getattr(viewer, '_project_result', None)
        staged = self._result_scope['records'] if self._result_scope is not None else []
        if record is not None and (any(item is record for item in self.project_results)
                                   or any(item is record for item in staged)):
            if label is not None:
                record['png'] = figure_png(viewer.fig)
            return record
        if viewer.table in self.sheets.values():
            titles = [ax.get_title() for ax in viewer.fig.axes if ax.get_title()]
            png = figure_png(viewer.fig)
            record = self._new_result(viewer.table, titles[0] if titles else 'Matplotlib 图形',
                                      additional=bool(staged and 'png' in staged[0]))
            viewer._project_result = record
            record['png'] = png
            return record

    def capture_live_result_plots(self):
        for table in self.sheets.values():
            viewer = getattr(table, 'pf', None)
            if viewer is not None:
                self.capture_result_plot(viewer)

    def restore_result_plots(self):
        for index, record in enumerate(self.project_results, 1):
            if 'png' not in record:
                continue
            source = record['source_label'] + ('（已删除）' if record['source'] is None else '')
            label = f"{source} · {record['title']} ({index})"
            while label in self.plots:
                label += ' · 快照'
            self.plots[label] = record['png']
            self._plot_records[label] = record
            self._add_stored_plot_menu(label)

    @staticmethod
    def _snapshot_figure(png, figure=None):
        from matplotlib.figure import Figure

        image = png_image(png)
        if figure is None:
            figure = Figure(figsize=(image.width/110, image.height/110), dpi=110)
        figure.set_layout_engine('none')
        ax = figure.add_axes((0, 0, 1, 1))
        ax.imshow(image)
        ax.axis('off')
        return figure

    def show_result_plot(self, png, label):
        viewer = plot_viewer(table=None, showoptions=False)
        viewer.main.title(label)
        self._snapshot_figure(png, viewer.fig)
        viewer.canvas.draw()
        return viewer

    def pdfReport(self):
        from tkinter import filedialog
        from matplotlib.backends.backend_pdf import PdfPages
        from pandastable_local.util import atomic_output

        filename = filedialog.asksaveasfilename(parent=self.main, defaultextension='.pdf',
                                                initialdir=self.defaultsavedir,
                                                filetypes=[('PDF', '*.pdf')])
        if filename:
            with atomic_output(filename) as temporary, PdfPages(temporary) as pages:
                for item in self.plots.values():
                    pages.savefig(self._snapshot_figure(item) if isinstance(item, bytes) else item)

    def view_sheet_results(self):
        from tkinter import messagebox

        source = self.getCurrentSheet()
        records = [record for record in self.project_results if record['source'] == source and record['blocks']]
        if not records:
            messagebox.showinfo('统计结果', '当前工作表没有统计结果。', parent=self.main)
            return
        return self.show_result_report(records, f'{source} · 统计结果快照')

    def toggle_result_navigation(self):
        from result_navigation import ResultNavigation

        pane = getattr(self, 'result_navigation', None)
        if pane is None:
            pane = self.result_navigation = ResultNavigation(self)
        if pane.winfo_manager():
            pane.pack_forget()
        else:
            pane.pack(side='left', fill='y', before=self.nb)
            pane.refresh()

    def refresh_result_navigation(self, *, focus_sheet=False):
        pane = getattr(self, 'result_navigation', None)
        if pane is not None:
            pane.refresh(focus_sheet=focus_sheet)

    def result_navigation_state(self):
        pane = getattr(self, 'result_navigation', None)
        return pane.state() if pane is not None else {}

    def restore_result_navigation(self, state):
        from result_navigation import ResultNavigation

        pane = getattr(self, 'result_navigation', None)
        if pane is None and isinstance(state, dict) and state.get('visible') is True:
            pane = self.result_navigation = ResultNavigation(self)
        if pane is not None:
            pane.restore(state if isinstance(state, dict) else {})

    def delete_result(self, record):
        self.project_results[:] = [item for item in self.project_results if item is not record]
        for table in self.sheets.values():
            viewer = getattr(table, 'pf', None)
            if viewer is not None and getattr(viewer, '_project_result', None) is record:
                viewer._skip_project_result = True
        for label, saved in list(self._plot_records.items()):
            if saved is record:
                self._plot_records.pop(label)
                self.plots.pop(label)
        self.updatePlotsMenu(clear=False)
        for label in self.plots:
            self._add_stored_plot_menu(label)
        self.refresh_result_navigation()

    @staticmethod
    def show_result_report(records, title, *, show_history=False):
        from stat_table import StatTable

        viewer = txt_viewer(table=None)
        viewer.main.title(title)
        for record in records:
            if show_history:
                viewer.add_txt(f"{record['title']} · {record['time']}\n")
                if record.get('columns'):
                    viewer.add_txt("输入列 " + '、'.join(record['columns']) + "\n")
                if record.get('parameters'):
                    viewer.add_txt('，'.join(f'{key}={value}' for key, value
                                           in record['parameters'].items()) + "\n")
            for block in record['blocks']:
                value, end = restore_block(block)
                if isinstance(value, StatTable):
                    viewer.add_table(value, end)
                else:
                    viewer.add_txt(value)
        viewer.T.see('1.0')
        return viewer

    def plot_selected(self):
        table = self.getCurrentTable()
        viewer = getattr(table, '_plot_preview', None)
        if viewer is not None:
            viewer.main.deiconify()
            viewer.main.lift()
            return
        viewer = plotting.PlotViewer(table, register=False)
        viewer.startPreview(self.replacePlotViewer, self.getCurrentSheet())

    def showPlotViewer(self, parent=None, figsize=(10, 7), save_last=True, table=None,
                       deferred=False):
        table = table if table is not None else self.table
        viewer = plot_viewer(table=table, parent=parent, figsize=figsize,
                             register=False)
        if deferred:
            viewer.main.withdraw()
            return viewer
        self.replacePlotViewer(viewer, save_last=save_last)
        return viewer

    def replacePlotViewer(self, viewer, save_last=True):
        """Publish a completed plot only to its source worksheet."""
        table = viewer.table
        previous = getattr(table, 'pf', None)
        child = getattr(table, 'child', None)
        child_previous = getattr(child, 'pf', None)
        if previous is not None and previous.main.winfo_exists():
            if save_last and not getattr(previous, '_skip_project_result', False):
                self.addPlot(table=table)
            previous.close()
        table.pf = viewer
        if child is not None and (child_previous is None or child_previous is previous):
            child.pf = viewer
        def capture():
            if getattr(table, 'pf', None) is viewer and viewer.main.winfo_exists():
                self.capture_result_plot(viewer)

        if viewer.fig.axes:
            capture()
        else:
            viewer.main.after_idle(capture)

    def print(self, txt, end="\n", table=None, record_result=True):
        table = table if table is not None else self.table
        if table.tOut is None:
            table.tOut = txt_viewer(table=table)
        self.tOut = table.tOut
        from stat_table import StatTable
        if isinstance(txt, StatTable):
            table.tOut.add_table(txt, end)
        else:
            table.tOut.add_txt(txt + end)
        table.tOut.to_end(defer=True)
        scope = self._result_scope
        scoped = scope is not None and scope['table'] is table
        if not record_result:
            if scoped:
                scope['failed'] = True
            return
        heading = re.match(r'^\s*----\s*(.+?)\s*----', str(txt)) if not isinstance(txt, StatTable) else None
        record = getattr(table, '_current_result', None)
        if scoped or record is None or heading is not None or not any(
                item is record for item in self.project_results):
            title = heading.group(1) if heading else (txt.title if isinstance(txt, StatTable) else '统计结果')
            record = self._new_result(table, title or '统计结果')
            if not scoped:
                table._current_result = record
        record['blocks'].append(report_block(txt, end))

    def linear_fit(self):
        from fit_dialog import LinearFitDialog

        _ = LinearFitDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Linear Regression')
        return

    def advanced_regression(self, model='OLS'):
        from regression_dialog import RegressionDialog
        RegressionDialog(parent=self.table, df=self.table.model.df, app=self, model=model)

    def pca_analysis(self):
        from pca_dialog import PCADialog
        PCADialog(parent=self.table, df=self.table.model.df, app=self)

    def kmeans_cluster(self):
        from kmeans_dialog import KMeansDialog
        KMeansDialog(parent=self.table, df=self.table.model.df, app=self)

    def discriminant_analysis(self):
        from discriminant_dialog import DiscriminantDialog
        DiscriminantDialog(parent=self.table, df=self.table.model.df, app=self)

    def correspondence_analysis(self, mode):
        from correspondence_dialog import CorrespondenceDialog
        CorrespondenceDialog(parent=self.table, df=self.table.model.df, app=self, mode=mode)

    def factor_analysis(self):
        from factor_dialog import FactorDialog
        FactorDialog(parent=self.table, df=self.table.model.df, app=self)

    def hierarchical_cluster(self, mode):
        from hierarchical_dialog import HierarchicalDialog
        HierarchicalDialog(parent=self.table, df=self.table.model.df, app=self, mode=mode)

    def time_series_analysis(self):
        from advanced_time_series_dialog import TimeSeriesAnalysisDialog
        TimeSeriesAnalysisDialog(parent=self.table, df=self.table.model.df, app=self)

    def rare_events(self):
        from advanced_spc_dialog import RareEventDialog
        RareEventDialog(parent=self.table, df=self.table.model.df, app=self)

    def advanced_spc(self):
        from advanced_spc_dialog import AdvancedSPCDialog
        AdvancedSPCDialog(parent=self.table, df=self.table.model.df, app=self)

    def correlation(self):
        from fit_dialog import CorrelationDialog

        _ = CorrelationDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Correlation')
        return

    def ortho_fit(self):
        from fit_dialog import OrthoFitDialog

        _ = OrthoFitDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Orthogonal Regression')
        return

    def describe(self):
        from basic_dialogs import DescribeDialog
        _ = DescribeDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Stats Summary')
        return

    def multi_describe(self):
        from basic_dialogs import MultiDescribeDialog
        _ = MultiDescribeDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Stats Summary Multi Datasets')
        return

    def norm_test(self):
        from basic_dialogs import NormTestDialog
        _ = NormTestDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Normality Test')
        return

    def resid(self):
        from fit_dialog import ResidDialog
        _ = ResidDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Residual Plots')
        return

    def confidence_interval(self):
        from basic_dialogs import CIDialog
        _ = CIDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Confidence Intervals')
        return

    def multi_cor(self):
        from fit_dialog import MCorDialog
        _ = MCorDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Multi Column Correlation')
        return

    def nonparametric(self, kind):
        from sample_test_dialog import NonparametricDialog

        return NonparametricDialog(self.table, self.table.model.df, self, kind)

    def equivalence(self, kind):
        from sample_test_dialog import EquivalenceDialog

        return EquivalenceDialog(self.table, self.table.model.df, self, kind)

    def variance_ratio(self):
        from sample_test_dialog import VarianceRatioDialog

        return VarianceRatioDialog(self.table, self.table.model.df, '双样本离散度检验', self)

    def mean_1sample(self):
        from sample_test_dialog import Mean1SampleDialog
        _ = Mean1SampleDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='One sample mean t-test')
        return

    def mean_1sampleZ(self):
        from sample_test_dialog import Mean1SampleZDialog
        _ = Mean1SampleZDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='One sample mean Z-test')
        return

    def var_1sample(self):
        from sample_test_dialog import Var1SampleDialog
        _ = Var1SampleDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='One sample Std Dev test')
        return

    def mean_2samples(self):
        from sample_test_dialog import Mean2SampleDialog
        _ = Mean2SampleDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Two samples t-test')
        return

    def paired_t(self):
        from sample_test_dialog import PairedTDialog
        _ = PairedTDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Paired t-test')
        return

    def multi_var(self):
        from sample_test_dialog import MultiVarDialog
        _ = MultiVarDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Mutli-sample Std Dev Test')
        return

    def prop_1sample(self):
        from sample_test_dialog import Prop1SDialog
        _ = Prop1SDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='One Proportion Test')
        return

    def prop_2samples(self):
        from sample_test_dialog import Prop2SDialog
        _ = Prop2SDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Two Proportions Test')
        return

    def poisson_rate_1sample(self):
        from sample_test_dialog import PoissonRateDialog
        PoissonRateDialog(self.table, app=self, df=self.table.model.df, title='单样本泊松率检验')

    def poisson_rate_2samples(self):
        from sample_test_dialog import PoissonRate2Dialog
        PoissonRate2Dialog(self.table, app=self, df=self.table.model.df, title='双样本泊松率检验')

    def basic_power(self):
        from sample_test_dialog import BasicPowerDialog
        BasicPowerDialog(self.table, app=self, df=self.table.model.df, title='基础功效与样本量')

    def fixed_effects(self):
        from regression_dialog import FixedEffectsDialog
        FixedEffectsDialog(parent=self.table, df=self.table.model.df, app=self)

    def anova_1way(self):
        from anova_dialog import Anova1WayDialog
        _ = Anova1WayDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='One-Way ANOVA')
        return

    def JMP_t_test(self):
        from anova_dialog import TtestDialog
        _ = TtestDialog(
            self.table, app=self,
            df=self.table.model.df,
            title="Mean Comparison Student's t")
        return

    def anova_2way(self):
        from anova_dialog import Anova2WayDialog
        _ = Anova2WayDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Two-Way ANOVA')
        return

    def chi2table(self):
        from chi2_dialog import Chi2TableDialog
        _ = Chi2TableDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Contingency Table and Chi SQ Test')
        return

    def chi2prop(self):
        from chi2_dialog import Chi2PropDialog
        _ = Chi2PropDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Propabilities Chi SQ Test')
        return

    def type1_gage(self):
        from qc_dialog import Type1GageDialog
        Type1GageDialog(self.table, app=self, df=self.table.model.df, title='量具研究（1 型）')

    def gage_linearity(self):
        from qc_dialog import GageLinearityDialog
        GageLinearityDialog(self.table, app=self, df=self.table.model.df, title='量具线性与偏倚')

    def grr(self):
        from qc_dialog import GRRDialog
        _ = GRRDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Crossed Gage R&R')
        return

    def grr_nst(self):
        from qc_dialog import GRR_Nested_Dialog
        _ = GRR_Nested_Dialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Nested Gage R&R')
        return

    def cpk(self):
        from qc_dialog import CpkDialog
        _ = CpkDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Process Capability')
        return

    def pareto_chart(self):
        from quality_tools_dialog import QualityToolsDialog
        return QualityToolsDialog(self.table, self.table.model.df, self, kind='pareto')

    def run_chart(self):
        from quality_tools_dialog import QualityToolsDialog
        return QualityToolsDialog(self.table, self.table.model.df, self, kind='run_chart')

    def cause_effect(self):
        from quality_tools_dialog import QualityToolsDialog
        return QualityToolsDialog(self.table, self.table.model.df, self, kind='cause_effect')

    def multi_vari(self):
        from quality_tools_dialog import QualityToolsDialog
        return QualityToolsDialog(self.table, self.table.model.df, self, kind='multi_vari')

    def attribute_agreement(self):
        from quality_tools_dialog import QualityToolsDialog
        return QualityToolsDialog(self.table, self.table.model.df, self, kind='attribute_agreement')

    def capability_analysis(self, mode):
        from capability_dialog import CapabilityDialog
        return CapabilityDialog(parent=self.table, df=self.table.model.df, app=self, mode=mode)

    def binomial_capability(self):
        from capability_dialog import BinomialCapabilityDialog
        return BinomialCapabilityDialog(self.table, self)

    def poisson_capability(self):
        from capability_dialog import PoissonCapabilityDialog
        return PoissonCapabilityDialog(self.table, self)

    def cpksub(self):
        from qc_dialog import CpkSubDialog
        _ = CpkSubDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Process Capability with Subgroups')
        return

    def ti_norm(self):
        from qc_dialog import TIDialog
        _ = TIDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Normal Dist TI')
        return

    def cChartIMR(self):
        from ctrlchart_dialog import IMRDialog
        _ = IMRDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart I/MR')
        return

    def cChartI(self):
        from ctrlchart_dialog import IDialog
        _ = IDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart I')
        return

    def cChartMR(self):
        from ctrlchart_dialog import MRDialog
        _ = MRDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart MR')
        return

    def cChartSubgroup(self, kind):
        from ctrlchart_dialog import SubgroupChartDialog

        return SubgroupChartDialog(self.table, self.table.model.df, self, kind)

    def cChartXBR(self):
        from ctrlchart_dialog import XBRDialog
        _ = XBRDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart X Bar/R')
        return

    def cChartXBS(self):
        from ctrlchart_dialog import XBSDialog
        _ = XBSDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart X Bar/S')
        return

    def cChartNP(self):
        from ctrlchart_dialog import NPDialog
        _ = NPDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart NP')
        return

    def cChartP(self):
        from ctrlchart_dialog import PDialog
        _ = PDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart P')
        return

    def cChartC(self):
        from ctrlchart_dialog import CDialog
        _ = CDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart C')
        return

    def cChartU(self):
        from ctrlchart_dialog import UDialog
        _ = UDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Control Chart U')
        return

    def fit_dist(self):
        from basic_dialogs import FitDistDialog
        _ = FitDistDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Fit Distributions')
        return

    def singleHisto(self):
        from sb_hist_dialog import singleHistoDialog
        _ = singleHistoDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Histogram + Distribution Fit')
        return

    def multiHisto(self):
        from sb_hist_dialog import multiHistoDialog
        _ = multiHistoDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Histogram with Groups')
        return

    def xyHisto(self):
        from sb_hist_dialog import xyHistoDialog
        _ = xyHistoDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='2D Histogram')
        return

    def singleBox(self):
        from sb_box_dialog import singleBoxDialog
        _ = singleBoxDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Box Plot')
        return

    def multiBox(self):
        from sb_box_dialog import multiBoxDialog
        _ = multiBoxDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Box Plot with Groups')
        return

    def countPlot(self):
        from sb_misc_dialog import countPlotDialog
        _ = countPlotDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Count Plot with Groups')
        return

    def statPlot(self, kind):
        from stat_plot_dialog import StatPlotDialog
        StatPlotDialog(self.table, app=self, df=self.table.model.df, kind=kind)

    def basicPlot(self, kind):
        from basic_plot_dialog import BasicPlotDialog
        BasicPlotDialog(self.table, app=self, df=self.table.model.df, kind=kind)

    def linePlot(self):
        from sb_misc_dialog import linePlotDialog
        _ = linePlotDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Line Plot with Groups')
        return

    def timeSeriesPlot(self):
        from time_series_dialog import TimeSeriesDialog
        _ = TimeSeriesDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='时间序列图')
        return

    def dotPlot(self):
        from sb_misc_dialog import dotPlotDialog
        _ = dotPlotDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Dot Plot with Groups')
        return

    def distDPPlot(self):
        from dist_plot_dialog import displayProbDialog
        _ = displayProbDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Distribution Plot')
        return

    def dist2XPlot(self):
        from dist_plot_dialog import displayProb2xDialog
        _ = displayProb2xDialog(
            self.table, app=self,
            df=self.table.model.df,
            title='Distribution Plot Compare')
        return


def main():
    # Create the main window
    root = Tk()
    icon = create_icon_image(root)
    root.iconphoto(True, icon)

    # Create an instance of the custom frame
    _ = Minijmp(root)

    # Close the startup splash screen now that the main window can be shown. The
    # splash is the process' first window, so the window class keeps Tk's default
    # icon until the icon is set again after it is gone.
    try:
        import pyi_splash
    except ImportError:
        pass  # running from source, there is no splash screen
    else:
        root.update()
        pyi_splash.close()
        root.iconphoto(True, icon)

    # Run the application
    root.mainloop()
    return


if __name__ == "__main__":
    main()

#  if __name__ == "__main__":
#      app = Minijmp()
#      # launch the app
#      app.mainloop()
