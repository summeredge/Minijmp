"""Run synthetic cases in a fresh Minitab COM automation instance."""
import json
from pathlib import Path

import win32com.client

HERE = Path(__file__).resolve().parent
cases = json.loads((HERE / 'native_cases.json').read_text(encoding='utf-8-sig'))
app = win32com.client.DispatchEx('Mtb.Application')
app.UserInterface.DisplayAlerts = False
app.UserInterface.Visible = False
app.UserInterface.UserControl = False
print(app.Version, app.AppPath, flush=True)
results = {'version': str(app.Version), 'app_path': app.AppPath, 'cases': {}}
try:
    for name, case in cases.items():
        project = None
        app.New()
        project = app.ActiveProject
        result = {'commands': [], 'stored': {}}
        results['cases'][name] = result
        for i, col in enumerate(case.get('data', []), 1):
            data = ' '.join('*' if value is None else str(value) for value in col)
            project.ExecuteCommand(f'SET C{i}\n{data}\nEND.')
        for command in case['commands']:
            entry = {'command': command, 'outputs': []}
            result['commands'].append(entry)
            try:
                before = project.Commands.Count
                project.ExecuteCommand(command.replace('@HERE@', HERE.as_posix()))
                for j in range(before+1, project.Commands.Count+1):
                    obj = project.Commands.Item(j)
                    outputs = []
                    for k in range(1,obj.Outputs.Count+1):
                        output = obj.Outputs.Item(k)
                        outputs.append({'type': output.OutputType, 'text': output.Text})
                    entry['outputs'].append({'name': obj.Name, 'outputs': outputs})
            except Exception as exc:
                entry['error'] = str(exc)
            entry['last_error'] = str(app.LastError or '')
        for i in case.get('store', []):
            try:
                value = project.ActiveWorksheet.Columns.Item(i).GetData()
                result['stored'][i] = list(value) if isinstance(value, (tuple, list)) else [value]
            except Exception as exc:
                result['stored'][i] = {'error': str(exc)}
        print(name, [entry.get('error','OK') for entry in result['commands']], flush=True)
        (HERE / 'native_outputs.json').write_text(
            json.dumps(results, ensure_ascii=False, indent=2, default=str)+'\n', encoding='utf-8')
finally:
    del app
