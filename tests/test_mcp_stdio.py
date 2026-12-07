import asyncio
from pathlib import Path
import sys

import pytest
import numpy as np


def test_local_stdio_workflow(tmp_path):
    pytest.importorskip('mcp.server.mcpserver')
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters

    async def run():
        entry = Path(__file__).resolve().parents[1] / 'start_mcp.py'
        params = StdioServerParameters(command=sys.executable, args=[str(entry)])
        source = tmp_path / 'demo.csv'
        source.write_text('X,Y\n1,3\n2,5\n3,8\n4,9\n', encoding='utf-8')
        async with Client(params) as client:
            tools = await client.list_tools()
            assert {'analyze', 'list_analyses', 'import_dataset', 'new_dataset', 'subset_dataset',
                    'split_dataset', 'merge_datasets', 'export_scatter', 'define_formula',
                    'list_formulas', 'insert_rows', 'delete_rows', 'append_column'} <= {
                        tool.name for tool in tools.tools}

            async def call(tool, **arguments):
                result = await client.call_tool(tool, arguments)
                assert not result.is_error, result
                assert result.structured_content is not None
                return result.structured_content

            catalog = await call('list_analyses')
            assert any(method.get('multiple_columns') for method in catalog['result'])
            assert any(field['type'] == 'text'
                       for method in catalog['result'] for field in method['parameters'])
            await call('import_dataset', filename=str(source),
                       csv_options=dict(encoding='utf-8', delimiter=',', header=True))
            await call('copy_dataset', name='demo', new_name='formula-test')
            await call('define_formula', name='formula-test', column=0, new_column='Double',
                       expression='C1 * 2')
            formulas = await call('list_formulas', name='formula-test')
            assert formulas['auto'] is True
            assert formulas['items'][0]['column'] == 'Double'
            inserted = await call('insert_rows', name='formula-test', row=1, count=1)
            assert any(dataset['name'] == 'formula-test' for dataset in inserted['result'])
            assert await call('dataset_page', name='formula-test', offset=1, limit=1) == {
                'result': [[None, None, None]]}
            await call('delete_rows', name='formula-test', row=1, count=1)
            appended = await call('append_column', name='formula-test', new_name='Notes')
            assert appended['result'][-1]['name'] == 'Notes'
            assert (await call('edit_history', name='formula-test'))['result'] is True
            await call('remove_dataset', name='formula-test')
            created = await call('new_dataset')
            assert created['result'] == '工作表'
            await call('remove_dataset', name='工作表')
            assert await call('dataset_page', name='demo', limit=1) == {'result': [[1, 3]]}
            subset = await call('subset_dataset', name='demo', columns=[0, 1],
                                conditions=[{'column': 0, 'operator': '>', 'value': '2'}])
            assert await call('dataset_page', name=subset['result']) == {'result': [[3, 8], [4, 9]]}
            split = await call('split_dataset', name='demo', columns=[0])
            assert len(split['result']) == 4
            merged = await call('merge_datasets', left='demo', right=split['result'][0], left_columns=[0],
                                right_columns=[0], keys=([0], [0]), how='inner')
            assert await call('dataset_page', name=merged['result'], limit=1) == {'result': [[1, 1]]}
            assert (await call('worksheet_quality', name='demo'))['result'] == []
            assert await call('clean_dataset', name='demo', options={'drop_duplicate_rows': True},
                              preview=True) == {'rows': 4, 'columns': 2}
            duplicates = await call('find_duplicate_rows', name='demo', columns=[0], keep='last')
            assert duplicates == {'name': None, 'count': 0, 'removed': False}
            converted = await call('convert_worksheet_columns', name='demo', action='categorical', columns=[0],
                                   options={'mode': 'codes', 'output_name': '编码'})
            assert converted['result'] == 'demo'
            assert await call('dataset_page', name='demo', limit=1) == {'result': [[1, 0, 3]]}
            assert (await call('edit_history', name='demo'))['result'] is True
            text = await call('worksheet_text', name='demo',
                              options={'cells': [0, 1, 1, 1], 'index': False, 'header': False})
            assert text['text'].strip() == '3'
            calculated = await call('calculate_worksheet', name='demo', action='probability',
                                    options={'operation': 'cdf', 'constant': 0})
            assert await call('dataset_page', name=calculated['result']) == {'result': [[0.5]]}
            await call('calculate_worksheet', name='demo', action='sort_all',
                       options={'keys': [0, 1], 'ascending': [False, True]})
            assert await call('dataset_page', name='demo', limit=1) == {'result': [[4, 9]]}
            await call('transform_worksheet', name='demo', action='window', function='mean',
                       options={'columns': [0], 'operation': 'shift'})
            assert await call('dataset_page', name='demo', limit=2) == {
                'result': [[4, None, 9], [3, 4, 8]]}
            await call('edit_history', name='demo')
            counts = await call('reshape_dataset', name='demo', action='counts', options={'columns': [0]})
            assert await call('dataset_page', name=counts['result'], limit=1) == {'result': [[4, 1]]}
            result = await call('analyze', name='demo', method='linear_fit', columns=[0, 1])
            assert result['statistics']['slope'] == pytest.approx(2.1)
            interval = await call('analyze', name='demo', method='confidence_intervals', columns=[0],
                                  parameters={'alpha': .1})
            lo, hi = interval['statistics']['mean 2side']
            assert (lo + hi) / 2 == pytest.approx(2.5)
            assert any(block.get('title') == '置信区间' for block in interval['report'])
            z_test = await call('analyze', name='demo', method='z_test', columns=[],
                                parameters={'sample_n': 25, 'sample_mean': 2, 'target': 1, 's0': 5})
            assert z_test['statistics']['z'] == pytest.approx(1)
            std_test = await call('analyze', name='demo', method='single_std_test', columns=[],
                                  parameters={'sample_n': 25, 'sample_std': 5, 's0': 4})
            assert std_test['statistics']['df'] == 24
            assert std_test['statistics']['Bonett p'] is None
            compared = await call('analyze', name='demo', method='two_sample_t', columns=[0],
                                  parameters={'n1': 10, 'u1': 1, 's1': 2})
            samples = next(block for block in compared['report'] if block.get('title') == '样本统计')
            assert [row[1] for row in samples['rows']] == [10, 4]
            anova = await call('analyze', name='demo', method='one_way_anova_columns', columns=[0, 1],
                               parameters={'comp_mean': True})
            assert anova['statistics']['df W'] == 6
            assert any(block.get('title') == '均值逐对比较' for block in anova['report'])
            theoretical = await call('analyze', name='demo', method='distribution_probability_chart', columns=[],
                                     parameters={'distribution_1': 't', 'df_1': 12, 'probability': .1, 'show_plot': False})
            assert theoretical['statistics']['distributions'][0]['statistics']['x_left'] == pytest.approx(-1.356217334, rel=1e-7)
            proportion = await call('analyze', name='demo', method='proportion_1', columns=[],
                                    parameters={'proportion_1_column': 0, 'event_1': '3'})
            assert any(block.get('kind') == 'table' for block in proportion['report'])
            rate = await call('analyze', name='demo', method='poisson_rates_1', columns=[],
                              parameters={'events_1': 30, 'exposure_1': 15, 'null': 2})
            assert rate['statistics']['rates'] == [2]
            spread = await call('analyze', name='demo', method='variance_ratio', columns=[],
                                parameters={'input_mode': '汇总', 'n_1': 8, 'n_2': 9, 'value_1': 3, 'value_2': 2})
            assert spread['statistics']['estimate'] == pytest.approx(2.25)
            assert any(block.get('title') == '样本离散度' for block in spread['report'])
            fit = await call('analyze', name='demo', method='chi_square_proportions', columns=[0],
                             parameters={'probabilities': '4,0.25\n3,0.25\n2,0.25\n1,0.25'})
            assert fit['statistics']['p Pearson'] == pytest.approx(1)
            assert any(block.get('title') == '各水平概率' for block in fit['report'])
            power = await call('analyze', name='demo', method='basic_power', columns=[],
                               parameters={'method': '双样本 t', 'effect': .5, 'target': .8})
            assert power['statistics']['n'] == 64
            assert power['statistics']['power'] >= .8
            power_design = await call('create_two_level_design', factors=[
                dict(factor_id=key, name=key, low=-1, high=1) for key in 'AB'], responses=['Y'])
            variability = await call('create_two_level_design', factors=[
                dict(factor_id=key, name=key, low=-1, high=1) for key in 'AB'],
                responses=['Y1', 'Y2', 'Y3'], seed=17)
            variability_name = variability['result']
            variability_schema = (await call('dataset_schema', name=variability_name))['result']
            factor_columns = {column['name']: index for index, column in enumerate(variability_schema)
                              if column['name'] in ('设定_A', '设定_B')}
            response_columns = [index for index, column in enumerate(variability_schema)
                                if column['name'].startswith('响应_')]
            variability_rows = (await call('dataset_page', name=variability_name))['result']
            measurements = []
            for row in variability_rows:
                coded = (row[factor_columns['设定_A']], row[factor_columns['设定_B']])
                sd = float(np.exp(
                    .4 + .2 * coded[0] + .3 * coded[1] + .25 * coded[0] * coded[1]))
                measurements.append([0., -sd, sd])
            await call('edit_cells', name=variability_name, row=0,
                       column=response_columns[0], values=measurements)
            variability_result = await call(
                'analyze', name=variability_name, method='doe_variability',
                columns=response_columns, parameters={'mode': '同次运行多响应'})
            assert variability_result['statistics']['inference_status'] == 'available'
            assert any(block.get('title') == '主效应检验'
                       for block in variability_result['report'])
            candidate = tmp_path / 'candidate.csv'
            candidate.write_text(
                'ID,Standard,Order,Point,Repeat,A,B,Y\n'
                'R1,1,1,factorial,1,low,low,10\n'
                'R2,2,2,factorial,1,high,low,14\n'
                'R3,3,3,factorial,1,low,high,12\n'
                'R4,4,4,factorial,1,high,high,20\n', encoding='utf-8')
            await call('import_dataset', filename=str(candidate))
            custom_options = dict(
                name='candidate', design_type='custom_factorial', response='Y',
                factors=[dict(factor_id=key, name=key, low=None, high=None, column=key,
                              factor_type='categorical', levels=['low', 'high'], level_type='text') for key in 'AB'],
                columns=dict(run_id='ID', standard_order='Standard', run_order='Order',
                             point_type='Point', replicate='Repeat'),
            )
            custom_preview = await call('define_custom_design', **custom_options, preview=True)
            assert custom_preview['result']['rank'] == 3
            custom_created = await call('define_custom_design', **custom_options)
            assert custom_created['result'] == 'candidate 自定义'
            evaluation = await call('analyze', name=custom_created['result'],
                                    method='doe_evaluate_design', columns=[])
            assert evaluation['statistics']['metrics']['rank'] == 3
            planned = await call('select_optimal_design', name=custom_created['result'], count=4, preview=True)
            assert planned['result']['summary']['rank'] == 3
            selected = await call('select_optimal_design', name=custom_created['result'], count=4)
            assert selected['result'] == 'candidate 自定义 最优'
            continuous = await call('define_custom_design', name=power_design['result'],
                                    design_type='custom_factorial', response='响应_Y',
                                    factors=[dict(factor_id=key, name=key, low=-1, high=1, column=f'设定_{key}')
                                             for key in 'AB'],
                                    columns=dict(run_id='运行ID', standard_order='标准序', run_order='运行序',
                                                 point_type='点类型', replicate='重复'))
            parent = continuous['result']
            first_grid = await call('create_two_level_design', factors=[
                dict(factor_id=key, name=key, low=-1, high=1) for key in 'AB'], responses=['Y'], seed=1)
            second_grid = await call('create_two_level_design', factors=[
                dict(factor_id=key, name=key, low=-1, high=1) for key in 'AB'], responses=['Y'], seed=2)
            blank = tmp_path / 'blank.csv'
            blank.write_text('ID,Standard,Order,Point,Repeat,A,B,Y\n'
                             'R1,1,1,factorial,1,-1,-1,\n'
                             'R2,2,2,factorial,1,1,-1,\n'
                             'R3,3,3,factorial,1,-1,1,\n'
                             'R4,4,4,factorial,1,1,1,\n', encoding='utf-8')
            await call('import_dataset', filename=str(blank))
            defined = await call('define_custom_design', name='blank', design_type='custom_factorial',
                       response='Y', factors=[dict(factor_id=key, name=key, low=-1, high=1,
                                                   column=key) for key in 'AB'],
                       columns=dict(run_id='ID', standard_order='Standard', run_order='Order',
                                    point_type='Point', replicate='Repeat'))
            candidate_copy = await call('copy_dataset', name='candidate 自定义', new_name='Improve Candidates')
            assert candidate_copy['result'] == 'Improve Candidates'
            improved_blank = tmp_path / 'improve-blank.csv'
            improved_blank.write_text('ID,Standard,Order,Point,Repeat,A,B,Y\n'
                                      'R1,1,1,factorial,1,-1,-1,\n'
                                      'R2,2,2,factorial,1,1,-1,\n'
                                      'R3,3,3,factorial,1,-1,1,\n'
                                      'R4,4,4,factorial,1,1,1,\n', encoding='utf-8')
            await call('import_dataset', filename=str(improved_blank))
            improve_parent = await call('define_custom_design', name='improve-blank', design_type='custom_factorial',
                       preview=False,
                       design_id='improve-parent',
                       response='Y', factors=[dict(factor_id=key, name=key, low=-1, high=1,
                                                   column=key) for key in 'AB'],
                       columns=dict(run_id='ID', standard_order='Standard', run_order='Order',
                                    point_type='Point', replicate='Repeat'))
            improve_candidate = await call('define_custom_design', name='improve-blank 自定义',
                                           design_type='custom_factorial', response='Y',
                                           factors=[dict(factor_id=key, name=key, low=-1, high=1, column=key) for key in 'AB'],
                                           columns=dict(run_id='ID', standard_order='Standard', run_order='Order',
                                                        point_type='Point', replicate='Repeat'))
            parent_copy = await call('copy_dataset', name=improve_parent['result'], new_name='Improve Parent')
            parent_ids = (await call('design_improvement_inputs', name='Improve Parent'))['runs']
            candidate_ids = (await call('design_improvement_inputs', name=improve_candidate['result']))['candidates']
            assert candidate_ids
            unlocked_parent = parent_ids[-1]['id']
            locked = [run['id'] for run in parent_ids if run['id'] != unlocked_parent]
            improvement = await call('improve_design', parent='Improve Parent', candidate=improve_candidate['result'],
                                     locked_run_ids=locked, replaceable_run_ids=[unlocked_parent],
                                     candidate_run_ids=[run['id'] for run in candidate_ids], preview=True)
            assert improvement['result']['parent_n'] == improvement['result']['current_n'] == 4
            assert improvement['result']['rank'] == 3
            improved = await call('improve_design', parent='Improve Parent', candidate=improve_candidate['result'],
                                  locked_run_ids=locked, replaceable_run_ids=[unlocked_parent],
                                  candidate_run_ids=[run['id'] for run in candidate_ids])
            assert improved['result'] == 'Improve Parent Improve'
            augmentation = await call('design_augmentation_options', name=parent)
            assert [factor['id'] for factor in augmentation['factors']] == ['A', 'B']
            schema = (await call('dataset_schema', name=parent))['result']
            response = next(i for i, column in enumerate(schema) if column['name'] == '响应_Y')
            augmented = await call('augment_design', name=parent, criterion='manual',
                                   candidates=[dict(A=0, B=0)], point_types=['center'], batch_id='WEB1')
            assert augmented['result'] == f'{parent} 增补'
            augmented_rows = (await call('dataset_page', name=augmented['result']))['result']
            batch = next(i for i, column in enumerate(schema) if column['name'] == 'DOE 批次')
            assert [row[response] for row in augmented_rows] == [None, None, None, None, None]
            assert augmented_rows[-1][batch] == 'WEB1'
            doe_power = await call('analyze', name=power_design['result'], method='doe_power', columns=[],
                                   parameters={'main_factor': 'B', 'mode': '目标功效', 'target_power': .8})
            assert doe_power['statistics']['power'] >= .8
            assert doe_power['statistics']['total_runs'] == 4 * doe_power['statistics']['replicates']
            orthogonal = await call('analyze', name='demo', method='orthogonal_fit', columns=[0, 1],
                                    parameters={'ortho_ratio': 2, 'ortho_resid': True})
            assert orthogonal['statistics']['Orthogonal Regression']['slope'] > 2
            assert any(block.get('title') == '逐观测诊断' for block in orthogonal['report'])
            correlations = await call('analyze', name='demo', method='correlation_matrix', columns=[0, 1],
                                      parameters={'spearman': True})
            assert correlations['statistics']["Spearman's rho"]['correlation'][1][0] == pytest.approx(1)
            residuals = await call('analyze', name='demo', method='regression_residuals', columns=[0, 1])
            assert 0 <= residuals['statistics']['shapiro p'] <= 1
            equivalence = await call('analyze', name='demo', method='equivalence_paired', columns=[0, 1],
                                     parameters={'lower': -6, 'upper': 0, 'direction': '第一列减第二列'})
            assert equivalence['statistics']['estimate'] == pytest.approx(-3.75)
            assert any(block.get('title') == '等效性区间及结论' for block in equivalence['report'])
            chart = await call('analyze', name='demo', method='run_chart', columns=[0])
            assert chart['statistics']['center'] == pytest.approx(2.5)
            ratings = tmp_path / 'ratings.csv'
            ratings.write_text('Sample,Rater,Rating,Standard\n1,A,Good,Good\n1,B,Good,Good\n'
                               '2,A,Bad,Bad\n2,B,Good,Bad\n', encoding='utf-8')
            await call('import_dataset', filename=str(ratings))
            agreement = await call('analyze', name='ratings', method='attribute_agreement', columns=[0, 1, 2],
                                   parameters={'standard_column': 3})
            assert agreement['statistics']['has_standard'] is True
            assert '正确评价比例' in agreement['statistics']['tables']
            yields = await call('analyze', name='demo', method='six_sigma_yields', columns=[],
                                parameters={'stages': 'A,20,19\nB,0.8'})
            assert yields['statistics']['rty'] == pytest.approx(.76)
            metrics = await call('analyze', name='demo', method='six_sigma_metrics', columns=[],
                                 parameters={'count_0_column': 0, 'total_1': '2'})
            assert metrics['statistics']['inputs']['检查单位数'] == 10
            limits = await call('analyze', name='demo', method='tolerance_interval', columns=[0],
                                parameters={'method': '非参数', 'coverage': .5})
            assert any(block.get('title') == '统计容差区间（非参数方法）' for block in limits['report'])
            capability = await call('analyze', name='demo', method='poisson_capability',
                                    columns=[0], parameters={'fixed': 10})
            assert capability['statistics']['summary']['估计值']['0'] == pytest.approx(.25)
            scatter = tmp_path / 'scatter.png'
            await call('export_scatter', name='demo', x_column=0, y_column=1, filename=str(scatter))
            assert scatter.read_bytes().startswith(b'\x89PNG')
            report = tmp_path / 'report.txt'
            await call('export_report', name='demo', method='describe', columns=[0], filename=str(report))
            computed = await call('analyze', name='demo', method='describe', columns=[0], remember=True)
            table_index = next(i for i, part in enumerate(computed['report']) if part['kind'] == 'table')
            table_path = tmp_path / 'description.csv'
            await call('export_result_table', index=computed['result_index'], block=table_index, filename=str(table_path))
            assert table_path.is_file()
            table = await call('result_table_to_dataset', index=computed['result_index'], block=table_index)
            assert (await call('dataset_page', name=table['result'], limit=1))['result']
            await call('remove_dataset', name=table['result'])
            assert '2.500' in report.read_text(encoding='utf-8')
            await call('analyze', name='demo', method='histogram', columns=[0], remember=True)
            project_report = tmp_path / 'graphs.pdf'
            await call('export_project_graphs', filename=str(project_report))
            assert project_report.read_bytes().startswith(b'%PDF')
            await call('export_sheet_reports', name='demo', filename=str(report))
            assert '单列直方图' in report.read_text(encoding='utf-8')
            samples = tmp_path / 'samples.csv'
            samples.write_text('time,value\n2026-03-01 00:00:00,2\n2026-03-01 00:01:00,4\n', encoding='utf-8')
            await call('import_dataset', filename=str(samples),
                       csv_options=dict(encoding='utf-8', delimiter=',', header=True))
            converted_dates = await call('convert_worksheet_columns', name='samples', action='datetime', columns=[0],
                                         options={'mode': 'parse', 'date_format': '%Y-%m-%d %H:%M:%S', 'inplace': True})
            assert converted_dates['result'] == 'samples'
            assert (await call('dataset_schema', name='samples'))['result'][0]['dtype'].startswith('datetime64')
            assert (await call('edit_history', name='samples'))['result'] is True
            combined = await call('combine_datasets', left='demo', right='samples',
                                  options={'method': 'concat', 'how': 'outer', 'ignore_index': True})
            assert await call('dataset_page', name=combined['result'], offset=5) == {
                'result': [[None, None, '2026-03-01 00:01:00', 4]]}
            inspection = await call('inspect_time_column', name='samples', column=0)
            assert inspection['numeric_columns'] == [1]
            transformed = await call('process_time_dataset', name='samples', column=0, rule='2min',
                                     filters=[{'column': 1, 'method': 'moving_average', 'parameters': {'window': 2}}])
            result = await call('dataset_page', name=transformed['name'], limit=1)
            assert result['result'][0][1:] == [3, 3]
            processed = tmp_path / 'processed.csv'
            direct = await call('export_time_processing', name='samples', column=0, rule='2min',
                                filename=str(processed),
                                filters=[{'column': 1, 'method': 'moving_average', 'parameters': {'window': 2}}])
            assert direct['result'] == transformed['messages']
            assert 'value_filtered' in processed.read_text(encoding='utf-8-sig')
            design = await call('create_general_factorial_design', factors=[
                dict(factor_id='A', name='A', level_type='numeric', levels=[100, 150, 200]),
                dict(factor_id='B', name='B', level_type='text', levels=['x', 'y']),
            ], responses=['Y'])
            name = design['result']
            columns = await call('dataset_schema', name=name)
            response = next(i for i, column in enumerate(columns['result']) if column['name'] == '响应_Y')
            for row in range(6):
                await call('edit_cell', name=name, row=row, column=response, value=str(row + 1))
            analysis = await call('analyze', name=name, method='doe_general_factorial', columns=[response])
            assert analysis['statistics']['n'] == 6
            assert analysis['statistics']['plot_factors'] == ['A', 'B']
            effects = tmp_path / 'effects.pdf'
            await call('export_analysis_chart', name=name, method='doe_general_factorial',
                       columns=[response], filename=str(effects),
                       parameters={'main_factor': 'B', 'interaction_plot': False})
            assert effects.read_bytes().startswith(b'%PDF')
            pb_design = await call('create_plackett_burman_design', factors=[
                dict(factor_id='F1', name='温度', low=100, high=200),
                dict(factor_id='F2', name='工艺', level_type='text', levels=['甲', '乙']),
            ], responses=['Y'], center_points=1)
            pb_name = pb_design['result']
            pb_columns = await call('dataset_schema', name=pb_name)
            pb_response = next(i for i, column in enumerate(pb_columns['result']) if column['name'] == '响应_Y')
            for row in range(14):
                await call('edit_cell', name=pb_name, row=row, column=pb_response, value=str(row + 1))
            pb_result = await call('analyze', name=pb_name, method='doe_plackett_burman', columns=[pb_response])
            assert pb_result['statistics']['n'] == 14
            assert pb_result['statistics']['curvature'] is not None
            fold = await call('preview_design_foldover', name=pb_name, factors=['F1'])
            assert fold['rows'] == [14, 28]
            folded = await call('foldover_design', name=pb_name, factors=['F1'])
            assert folded['result'] == f'{pb_name} Foldover'
            dsd = await call('create_definitive_screening_design', factors=[
                dict(factor_id='F1', name='温度', low=100, high=200),
                dict(factor_id='F2', name='速度', low=1, high=2),
            ], responses=['Y', 'Trials'])
            dsd_name = dsd['result']
            dsd_page = (await call('dataset_page', name=dsd_name))['result']
            dsd_columns = (await call('dataset_schema', name=dsd_name))['result']
            dsd_response = next(i for i, column in enumerate(dsd_columns) if column['name'] == '响应_Y')
            dsd_trials = next(i for i, column in enumerate(dsd_columns) if column['name'] == '响应_Trials')
            for row in range(len(dsd_page)):
                await call('edit_cell', name=dsd_name, row=row, column=dsd_response, value=str(row ** 2 + 1))
                await call('edit_cell', name=dsd_name, row=row, column=dsd_trials, value='200')
            selected = await call('analyze', name=dsd_name, method='doe_dsd_selection', columns=[dsd_response],
                                  parameters={'selection_method': 'information_criteria', 'criterion': 'BIC'})
            assert selected['statistics']['selection']['criterion'] == 'bic'
            assert selected['statistics']['selection']['criterion_path']
            binary = await call('analyze', name=dsd_name, method='doe_binary', columns=[dsd_response, dsd_trials])
            assert binary['statistics']['n_trials'] == len(dsd_page) * 200
            from doe_bbd import create_bbd
            from doe_core import DesignSpec, FactorSpec
            from worksheet_io import write_project_file

            factors = tuple(FactorSpec(key, key, -1, 1) for key in 'ABC')
            design = DesignSpec('binary', factors, ('Events', 'Trials'), seed=37, design_type='box_behnken')
            frame, metadata = create_bbd(design)
            frame['响应_Events'] = [8 + i % 3 for i in range(len(frame))]
            frame['响应_Trials'] = 20
            project = tmp_path / 'binary.dexpl'
            write_project_file(project, {'meta': {}, 'binary': {'table': frame, 'meta': {'doe': metadata}}})
            await call('open_project', filename=str(project))
            prediction = await call('predict_doe_binary_probability', name='binary',
                                    events_column=frame.columns.get_loc('响应_Events'),
                                    trials_column=frame.columns.get_loc('响应_Trials'),
                                    settings={'A': .25, 'B': 0, 'C': 0}, side='upper')
            assert prediction['statistics']['ci_high'] > prediction['statistics']['p_hat']
            assert prediction['statistics']['ci_low'] is None
            optimized = await call('optimize_doe_binary_response', name='binary',
                                   events_column=frame.columns.get_loc('响应_Events'),
                                   trials_column=frame.columns.get_loc('响应_Trials'),
                                   lower=0., target=.6, bounds={'A': [-.5, .5]})
            assert optimized['statistics']['candidate_found']
            continuous = await call('analyze', name='binary', method='doe_continuous_rsm',
                                    columns=[frame.columns.get_loc('响应_Events')])
            assert continuous['statistics']['n'] == len(frame)
            point = await call('predict_doe_continuous_response', name='binary',
                               response_column=frame.columns.get_loc('响应_Events'),
                               settings={'A': .25, 'B': 0, 'C': 0}, side='lower')
            assert point['statistics']['intervals']['pi_low'] < point['statistics']['intervals']['ci_low']
            objectives = {
                '响应_Events': dict(mode='maximize', low=0, high=20, target=None, power_low=1, power_high=1, weight=1),
                '响应_Trials': dict(mode='target', low=10, high=30, target=20, power_low=1, power_high=1, weight=1),
            }
            continuous_optimum = await call('optimize_doe_continuous_response', name='binary',
                                            objectives=objectives, bounds={'A': [-.5, .5]})
            assert continuous_optimum['statistics']['status'] == 'success'
            assert set(continuous_optimum['statistics']['best']['predictions']) == {'Events', 'Trials'}
            import json

            overlay = await call('analyze', name='binary', method='doe_overlay_contours', columns=[],
                                 parameters={'main_factor': 'A', 'interaction_factor': 'B',
                                             'ranges': json.dumps({'Events': [0, 20], 'Trials': [10, 30]}),
                                             'fixed': '{}', 'categories': '{}', 'grid': 11})
            assert overlay['statistics']['feasible_fraction'] >= 0
            assert overlay['statistics']['fixed']['C'] == 0
            assert any(block.get('title') == '叠加等高线摘要' for block in overlay['report'])

            contour = tmp_path / 'optimization.png'
            await call('export_analysis_chart', name='binary', method='doe_continuous_rsm_optimization',
                       columns=[], filename=str(contour), parameters={
                           'objectives': json.dumps(objectives), 'plot_response': '响应_Trials',
                       })
            assert contour.read_bytes().startswith(b'\x89PNG')
            preview = await call('create_rsm_design', family='central_composite', factors=[
                dict(factor_id='A', name='A', low=0, high=2),
                dict(factor_id='B', name='B', low=0, high=2),
            ], responses=['Y'], ccd_type='CCC', preview=True)
            assert preview['rows'] == 13
            assert len(preview['axial']) == 2
            split_factors = [
                dict(factor_id='A', name='A', low=0, high=1, randomization_role='hard_to_change'),
                dict(factor_id='B', name='B', levels=['a', 'b'], level_type='text', randomization_role='easy_to_change'),
            ]
            split = await call('preview_split_plot_design', factors=split_factors, responses=['Y'])
            assert split['rows'] == 12
            assert split['whole_df'] == 2
            created_split = await call('create_split_plot_design', factors=split_factors, responses=['Y'])
            added = await call('modify_doe_design', name=created_split['result'], operation='replicate', count=1)
            assert not (await call('design_modification_options', name=added['name']))['can_replicate']
            catalog = await call('list_taguchi_arrays')
            l18 = next(array for array in catalog['result'] if array['id'] == 'L18(2^1 3^7)')
            assert l18['columns'][-1]['number'] == 9
            taguchi = await call('create_taguchi_design', array_id='L4(2^3)', factors=[
                dict(factor_id=key, name=key, levels=['低', '高'], level_type='text', role='control', column=i)
                for i, key in enumerate('AB', 1)
            ], responses=['Y'])
            assert taguchi['name'] == 'Taguchi'
            schema = await call('dataset_schema', name='Taguchi')
            response = next(index for index, column in enumerate(schema['result'])
                            if column['name'] == '响应_Y')
            for row in range(4):
                await call('edit_cell', name='Taguchi', row=row, column=response, value=str(row + 1))
            best = await call('analyze', name='Taguchi', method='doe_taguchi_best', columns=[response])
            confirmation = await call('create_taguchi_confirmation', name='Taguchi', column=response,
                                      parameters={}, snapshot=best['confirmation_snapshot'])
            assert confirmation['name'] == 'Taguchi 确认实验'


            components = [dict(component_id=key, name=key, lower=0, upper=1) for key in 'ABC']
            preview = await call('create_mixture_design', components=components, responses=['Y'], preview=True)
            assert preview['rows'] == 6
            mixture = await call('create_mixture_design', components=components, responses=['Y'])
            assert mixture['name'] == '混料设计'

            columns = (await call('dataset_schema', name=mixture['name']))['result']
            response = next(index for index, column in enumerate(columns) if column['name'] == '响应_Y')
            for row in range(6):
                await call('edit_cell', name=mixture['name'], row=row, column=response, value=str(row + 10))
            fit = await call('analyze', name=mixture['name'], method='doe_mixture_fit',
                             columns=[response], parameters={'degree': 1})
            assert fit['statistics']['rank'] == 3
            prediction = await call('analyze', name=mixture['name'], method='doe_mixture_prediction',
                                    columns=[response], parameters={
                                        'degree': 1, 'settings': '{"A": 0.5, "B": 0.25, "C": 0.25}',
                                    })
            assert prediction['statistics']['intervals']['status'] == '可用'

            optimum = await call('analyze', name=mixture['name'], method='doe_mixture_optimization',
                                 columns=[], parameters={
                                     'degree': 1, 'objectives':
                                         '[{"response":"Y","goal":"maximize","lower":10,"upper":15}]',
                                 })
            assert optimum['statistics']['feasible']
            assert sum(optimum['statistics']['components'].values()) == pytest.approx(1)

            chart = tmp_path / 'mixture-trace.png'
            await call('export_analysis_chart', name=mixture['name'], method='doe_mixture_plot',
                       columns=[response], filename=str(chart), parameters={
                           'degree': 1, 'settings': '{"A": 0.5, "B": 0.25, "C": 0.25}',
                       })
            assert chart.stat().st_size > 0

            inputs = await call('mixture_design_inputs', name=mixture['name'])
            assert all(run['protected'] for run in inputs['runs'])
            options = {'degree': 1, 'count': 3}
            selection = await call('modify_mixture_design', candidate=mixture['name'],
                                   operation='select', options=options)
            assert selection['rows'] == 3
            created = await call('modify_mixture_design', candidate=mixture['name'], operation='select',
                                 options=options, snapshot=selection['snapshot'])
            assert created['name'] == '混料最优设计'

            columns = (await call('dataset_schema', name='Taguchi'))['result']
            taguchi_response = next(index for index, column in enumerate(columns) if column['name'] == '响应_Y')
            pca = await call('analyze', name='Taguchi', method='pca', columns=[taguchi_response],
                             parameters={'n_components': 1})
            assert pca['statistics']['n_components'] == 1
            model_path = tmp_path / 'model.json'
            await call('save_pca_model', filename=str(model_path))
            loaded = await call('load_pca_model', filename=str(model_path))
            assert loaded['columns'] == ['响应_Y']
            projection = await call('analyze', name='Taguchi', method='pca_projection', columns=[])
            assert projection['statistics']['n_components'] == 1

            comparison = await call('analyze', name='Taguchi', method='pca_explore', columns=[],
                                    parameters={'kind': 'compare', 'selection': '{"A":[0,1],"B":[2,3]}'})
            assert comparison['statistics']['tables']['groups']['n_a']['0'] == 2

            cluster_file = tmp_path / 'cluster-input.csv'
            cluster_file.write_bytes(source.read_bytes())
            await call('import_dataset', filename=str(cluster_file),
                       csv_options=dict(encoding='utf-8', delimiter=',', header=True))
            cluster = await call('analyze', name='cluster-input', method='kmeans', columns=[0, 1],
                                 parameters={'seed': 7}, remember=True)
            assert cluster['cluster_writeback']
            await call('write_cluster_assignments', index=cluster['result_index'])
            updated = await call('dataset_schema', name='cluster-input')
            assert [column['name'] for column in updated['result'][-2:]] == [
                'K-means 聚类编号', 'K-means 中心距离',
            ]

            mca = await call('analyze', name='cluster-input', method='multiple_correspondence', columns=[0, 1])
            assert mca['statistics']['eigenvalues']
            details = tmp_path / 'mca.csv'
            await call('export_mca_details', name='cluster-input', columns=[0, 1], filename=str(details))
            assert '主坐标' in details.read_text(encoding='utf-8-sig')

            fitted = await call('analyze', name='cluster-input', method='discriminant_analysis', columns=[2, 0, 1])
            assert sorted(fitted['statistics']['classes']) == [1, 2]
            model = await call('discriminant_model_info')
            assert model == {'method': 'lda', 'columns': ['X', 'Y']}
            predicted = await call('analyze', name='cluster-input', method='discriminant_prediction', columns=[0, 1])
            assert len(predicted['statistics']['posterior']) == 4

            await call('edit_cells', name='cluster-input', row=0, column=0, values=[[21, 22], [23, 24]])
            edited = await call('dataset_page', name='cluster-input', limit=2)
            assert [row[:2] for row in edited['result']] == [[21, 22], [23, 24]]

            await call('paste_with_header', name='cluster-input', column=0, text='XX\tY\n30\t31\n40\t41')
            await call('delete_cells_up', name='cluster-input', row=0, column=0, height=1, width=1)
            edited = await call('dataset_page', name='cluster-input', limit=2)
            assert [row[:2] for row in edited['result']] == [[40, 31], [None, 41]]

            hits = await call('find_cells', name='cluster-input', query='40')
            assert hits['matches'] == [{'row': 0, 'column': 0, 'value': 40}]
            changed = await call('replace_cells', name='cluster-input', query='40', replacement='42')
            assert changed['result'] == 1

            query = await call('query_dataset', name='cluster-input', expression='XX >= 42',
                               conditions=[[1, '=', '31', '', 'AND']])
            assert query['count'] == 1
            assert (await call('dataset_page', name='cluster-input', limit=2))['result'][0][:2] == [42, 31]

    asyncio.run(run())
