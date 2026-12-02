"""Modal PI import: workers perform I/O; only the Tk thread touches widgets."""
import json
import ntpath
import os
import queue
import re
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

import pandas as pd

import pi_reader


# The current Windows user owns these preferences; no administrator access is needed.
# Registry values are unaffected by the transparent file-encryption client.
_PI_SETTINGS_KEY = r'Software\MiniJMP\PIImport'
_PI_SETTING_NAMES = ('config_path',)


def normalize_pi_path(value):
    """Accept either Windows slash style, and display native separators."""
    value = str(value or '').strip().strip('"')
    if not value:
        return ''
    return ntpath.normpath(value) if os.name == 'nt' else os.path.normpath(value)


def _pi_settings_file():
    return Path.home() / '.config' / 'MiniJMP' / 'pi_import_paths.json'


def load_pi_paths():
    """Read path-only preferences, without accessing PI credentials."""
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PI_SETTINGS_KEY) as key:
                values = {}
                for name in _PI_SETTING_NAMES:
                    try:
                        value, _ = winreg.QueryValueEx(key, name)
                        if isinstance(value, str) and value.strip():
                            values[name] = normalize_pi_path(value)
                    except FileNotFoundError:
                        pass
                return values
        except FileNotFoundError:
            return {}
    try:
        data = json.loads(_pi_settings_file().read_text(encoding='utf-8'))
        return {key: normalize_pi_path(data[key]) for key in _PI_SETTING_NAMES
                if isinstance(data, dict) and isinstance(data.get(key), str)
                and data[key].strip()}
    except (FileNotFoundError, ValueError):
        return {}


def save_pi_paths(values):
    """Persist path-only preferences for the current user."""
    values = {key: normalize_pi_path(values.get(key)) for key in _PI_SETTING_NAMES
              if values.get(key)}
    if os.name == 'nt':
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _PI_SETTINGS_KEY, 0,
                                winreg.KEY_SET_VALUE) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        return
    dest = _pi_settings_file()
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + '.tmp')
    try:
        temp.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def query_size(tags, start, end, interval):
    """Estimate common PI expressions without changing the reader's time semantics."""
    now = pd.Timestamp.now()

    def timestamp(value):
        match = re.fullmatch(r'\*(?:-([0-9]+)([smhd]))?', value)
        if match:
            unit = 'D' if match[2] == 'd' else match[2]
            return now - (pd.Timedelta(int(match[1]), unit=unit) if match[1]
                          else pd.Timedelta(0))
        if value.startswith('*'):
            return None
        return pd.Timestamp(value)

    first, last = timestamp(start), timestamp(end)
    if first is None or last is None:
        return None
    if last <= first:
        raise ValueError('结束时间必须晚于开始时间')
    return (int((last - first) / pd.Timedelta(interval)) + 1) * len(tags)


class PIImportDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title('导入 PI 数据')
        self.transient(parent)
        self.df = None
        self.pending = None
        self.busy = False
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        self.bind('<Escape>', lambda event: self.cancel())
        body = ttk.Frame(self, padding=12)
        body.grid(sticky='nsew')
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(5, weight=1)
        body.rowconfigure(7, weight=2)
        root = pi_reader.application_root()
        default_config = root / 'PIReader' / 'config.txt'
        try:
            self._saved_paths = load_pi_paths()
            self._settings_error = None
        except OSError as exc:
            self._saved_paths = {}
            self._settings_error = f'PI 路径设置读取失败：{exc}'
        self._save_after = None
        self.config = tk.StringVar(value=normalize_pi_path(
            self._saved_paths.get('config_path') or os.environ.get('PI_CONFIG')
            or str(default_config)))
        self.start = tk.StringVar(value='*-1d')
        self.end = tk.StringVar(value='*')
        self.interval = tk.StringVar(value='5m')
        self.mask = tk.StringVar()
        ttk.Label(body, text='config.txt').grid(row=0, column=0, sticky='w', padx=(0, 8))
        entry = ttk.Entry(body, textvariable=self.config, width=55)
        entry.grid(row=0, column=1, sticky='ew')
        entry.bind('<FocusOut>', lambda event: self.save_current_paths())
        entry.bind('<Return>', lambda event: self.save_current_paths())
        browse = ttk.Button(body, text='浏览…', command=lambda: self.browse(self.config, '*.txt'))
        browse.grid(row=0, column=2, sticky='ew', padx=(8, 0))
        self._config_controls = [entry, browse]

        connection = ttk.Frame(body)
        connection.grid(row=1, column=0, columnspan=2, sticky='ew', pady=4)
        self.connection_fields = {}
        self._connection_path = None
        self._connection_values = {}
        for column, (key, label) in enumerate([('server', 'PI Server'), ('user', '用户'), ('password', '密码')]):
            field = self.connection_fields[key] = tk.StringVar()
            ttk.Label(connection, text=label).grid(row=0, column=column * 2, padx=(0, 8))
            entry = ttk.Entry(connection, textvariable=field, show='•' if key == 'password' else '', width=10)
            entry.grid(
                row=0, column=column * 2 + 1, sticky='ew', padx=(0, 8 if column < 2 else 0))
            self._config_controls.append(entry)
            connection.columnconfigure(column * 2 + 1, weight=1)
        save = ttk.Button(body, text='保存配置', command=self.write_config)
        save.grid(row=1, column=2, sticky='ew', padx=(8, 0))
        self._config_controls.append(save)

        ttk.Label(body, text='Tag 搜索').grid(row=2, column=0, sticky='w')
        search_entry = ttk.Entry(body, textvariable=self.mask)
        search_entry.grid(row=2, column=1, sticky='ew')
        search_entry.bind('<Return>', lambda event: self.search())
        self.search_button = ttk.Button(body, text='搜索', command=self.search)
        self.search_button.grid(row=2, column=2, sticky='ew', padx=(8, 0))

        times = ttk.Frame(body)
        times.grid(row=3, column=0, columnspan=3, sticky='ew', pady=(8, 10))
        for column, label, variable in [(0, '开始时间', self.start), (2, '结束时间', self.end)]:
            ttk.Label(times, text=label).grid(row=0, column=column, padx=(0, 8))
            ttk.Entry(times, textvariable=variable, width=16).grid(row=0, column=column + 1, sticky='ew', padx=(0, 12))
            times.columnconfigure(column + 1, weight=1)
        ttk.Label(times, text='采样间隔').grid(row=0, column=4, padx=(0, 8))
        ttk.Combobox(times, textvariable=self.interval, values=pi_reader.INTERVAL_OPTIONS, state='readonly', width=6).grid(row=0, column=5)

        ttk.Label(body, text='已查询位号').grid(row=4, column=0, columnspan=2, sticky='w')
        ttk.Button(body, text='添加勾选 Tag', command=self.add_tags).grid(row=4, column=2, sticky='e')
        results = ttk.Frame(body)
        results.grid(row=5, column=0, columnspan=3, sticky='nsew', pady=(4, 0))
        self.results = ttk.Treeview(results, columns=('selected', 'tag'), show='headings', height=5, selectmode='none')
        self.results.heading('selected', text='勾选')
        self.results.heading('tag', text='Tag')
        self.results.column('selected', width=48, stretch=False, anchor='center')
        self.results.column('tag', width=400)
        self.results.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(results, orient='vertical', command=self.results.yview)
        scrollbar.pack(side='right', fill='y')
        self.results.configure(yscrollcommand=scrollbar.set)
        self.results.bind('<Button-1>', self.toggle_tag)
        self.results.bind('<space>', self.toggle_tag)
        ttk.Label(body, text='待导入 Tag（每行一个，最多 20 个）').grid(row=6, column=0, columnspan=3, sticky='w', pady=(10, 4))
        self.tags = ScrolledText(body, height=8, width=65, wrap='none')
        self.tags.grid(row=7, column=0, columnspan=3, sticky='nsew')
        footer = ttk.Frame(body)
        footer.grid(row=8, column=0, columnspan=3, sticky='ew', pady=(8, 0))
        footer.columnconfigure(0, weight=1)
        self.status = tk.StringVar()
        self.status_view = ttk.Entry(footer, textvariable=self.status, state='readonly', width=1)
        self.status_view.grid(row=0, column=0, sticky='ew', padx=(0, 8))
        self.status_view.grid_remove()
        actions = ttk.Frame(footer)
        actions.grid(row=0, column=1, sticky='e')
        self.import_button = ttk.Button(actions, text='导入数据', command=self.query)
        self.import_button.pack(side='left', padx=(0, 8))
        ttk.Button(actions, text='取消', command=self.cancel).pack(side='left')
        self.refresh_connection()
        self.update_idletasks()
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())
        self.grab_set()
        search_entry.focus_set()
        self._path_traces = [(self.config, self.config.trace_add('write', self.schedule_save))]
        self.bind('<Destroy>', self._cancel_pending_save, add='+')
        if self._settings_error:
            self.set_status(' '.join(filter(None, (self._settings_error, self.status.get()))))

    def set_status(self, message):
        self.status.set(' '.join(message.splitlines()))
        self.status_view.grid()
        self.status_view.xview_moveto(0)

    def refresh_connection(self):
        candidate = normalize_pi_path(self.config.get())
        if candidate == self._connection_path:
            return True
        if not candidate:
            self.set_status('请先选择 PI 配置文件。')
            return False
        fields = dict.fromkeys(self.connection_fields, '')
        try:
            with Path(candidate).open(encoding='utf-8-sig') as config:
                for line in config:
                    key, separator, value = line.partition('=')
                    key = key.strip().lower()
                    if separator and key in self.connection_fields:
                        fields[key] = value.strip()
        except (OSError, UnicodeError, ValueError):
            self.set_status(f'无法读取 PI 配置文件：{Path(candidate).absolute()}。请检查路径、权限和 UTF-8 编码后重试。')
            return False
        self._connection_path = candidate
        self._connection_values = fields
        for key, field in self.connection_fields.items():
            field.set(fields[key])
        self.results.delete(*self.results.get_children())
        self.set_status('已加载 PI 配置。')
        return True

    def write_config(self):
        if self.busy:
            return
        candidate = normalize_pi_path(self.config.get())
        if candidate != self._connection_path:
            self.refresh_connection()
            return
        fields = {key: field.get().strip() for key, field in self.connection_fields.items()}
        if not fields['server'] or any('\r' in value or '\n' in value for value in fields.values()):
            self.set_status('PI Server 不能为空，配置值须为单行。')
            return
        temp = None
        try:
            path = Path(candidate).resolve()
            original = path.read_bytes().decode('utf-8')
            line_break = re.search(r'\r\n|\n|\r', original)
            newline = line_break.group() if line_break else '\n'
            updated_keys = set()

            def replace(match):
                key = match[2].lower()
                updated_keys.add(key)
                return match[1] + fields[key]

            updated = re.sub(r'(?im)(?:^|(?<=\r))(\ufeff?[ \t]*(Server|User|Password)[ \t]*=[ \t]*)[^\r\n]*',
                             replace, original)
            missing = [f'{key.title()}={value}{newline}' for key, value in fields.items()
                       if key not in updated_keys]
            if missing and updated and not updated.endswith(('\r', '\n')):
                updated += newline
            updated += ''.join(missing)
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as config:
                temp = Path(config.name)
                config.write(updated.encode('utf-8'))
            os.chmod(temp, path.stat().st_mode)
            if os.name == 'nt':
                # Python operations on .txt files trigger transparent encryption.
                subprocess.run(
                    ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                     "$ErrorActionPreference = 'Stop'; "
                     "[IO.File]::Replace($env:MINIJMP_PI_STAGE, $env:MINIJMP_PI_DEST, [NullString]::Value)"],
                    env={**os.environ, 'MINIJMP_PI_STAGE': str(temp), 'MINIJMP_PI_DEST': str(path)},
                    capture_output=True, check=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                os.replace(temp, path)
        except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
            self.set_status('无法保存 PI 配置文件，请检查文件编码和写入权限。')
        else:
            if fields['server'] != self._connection_values['server']:
                self.results.delete(*self.results.get_children())
            self._connection_values = fields
            for key, field in self.connection_fields.items():
                field.set(fields[key])
            self.set_status('PI 配置已保存。')
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def schedule_save(self, *_):
        """Debounce manual edits; browsing and leaving a field save immediately."""
        if self._save_after is not None:
            self.after_cancel(self._save_after)
        self._save_after = self.after(650, self.save_current_paths)

    def _cancel_pending_save(self, event):
        if event.widget is self:
            if self._save_after is not None:
                self.after_cancel(self._save_after)
                self._save_after = None
            for variable, trace in self._path_traces:
                variable.trace_remove('write', trace)
            self._path_traces.clear()

    def save_current_paths(self):
        if self._save_after is not None:
            self.after_cancel(self._save_after)
            self._save_after = None
        if self.busy:
            return
        candidate = normalize_pi_path(self.config.get())
        loaded = self.refresh_connection()
        if self.config.get() != candidate:
            self.config.set(candidate)
        # Store independently selected valid files, not incomplete typing or guesses.
        updates = {'config_path': candidate} if loaded and Path(candidate).is_file() else {}
        # Normalization may have scheduled another callback through StringVar traces.
        if self._save_after is not None:
            self.after_cancel(self._save_after)
            self._save_after = None
        next_values = {**self._saved_paths, **updates}
        if next_values != self._saved_paths:
            try:
                save_pi_paths(next_values)
            except OSError as exc:
                self.set_status(f'PI 路径自动保存失败：{exc}')
            else:
                self._saved_paths = next_values
                self.set_status('PI 路径已自动保存。')

    def browse(self, variable, pattern):
        if self.busy:
            return
        filename = filedialog.askopenfilename(parent=self, filetypes=[('PI 文件', pattern), ('所有文件', '*.*')])
        if filename:
            variable.set(normalize_pi_path(filename))
            self.save_current_paths()

    def paths(self):
        self.save_current_paths()
        return dict(config_path=normalize_pi_path(self.config.get()))

    def query_paths(self):
        if self._connection_path is not None and any(
                field.get() != self._connection_values[key]
                for key, field in self.connection_fields.items()):
            self.set_status('连接参数有未保存的修改，请先点击「保存配置」。')
            return None
        paths = self.paths()
        return paths if paths['config_path'] == self._connection_path else None

    def toggle_tag(self, event):
        item = self.results.identify_row(event.y) if event.type != tk.EventType.KeyPress else self.results.focus()
        if item:
            checked, tag = self.results.item(item, 'values')
            self.results.item(item, values=('☐' if checked == '☑' else '☑', tag))
            self.results.focus(item)

    def add_tags(self):
        try:
            values = self.tags.get('1.0', 'end').splitlines()
            values += [self.results.item(item, 'values')[1] for item in self.results.get_children()
                       if self.results.item(item, 'values')[0] == '☑']
            values = pi_reader.normalize_tags(values)
            self.tags.delete('1.0', 'end')
            self.tags.insert('1.0', '\n'.join(values))
        except (ValueError, TypeError) as error:
            self.set_status(str(error))

    def search(self):
        if not self.busy:
            paths = self.query_paths()
            if paths is not None:
                mask = self.mask.get()
                self.run('search', lambda: pi_reader.search_pi_tags(mask, **paths))

    def query(self):
        if self.busy:
            return
        paths = self.query_paths()
        if paths is None:
            return
        try:
            tags = pi_reader.normalize_tags(self.tags.get('1.0', 'end').splitlines())
            start = pi_reader._format_time(self.start.get(), '开始时间')
            end = pi_reader._format_time(self.end.get(), '结束时间')
            interval = self.interval.get()
            size = query_size(tags, start, end, interval)
            if size is None or size > 1_000_000:
                text = ('无法估算该 PI 时间表达式的数据量。' if size is None else f'预计约 {size:,} 个数据点。')
                if not messagebox.askokcancel('查询数据量', text + '\n大查询可能耗时且占用较多内存，是否继续？', parent=self):
                    return
            self.tags.delete('1.0', 'end')
            self.tags.insert('1.0', '\n'.join(tags))
            self.run('query', lambda: pi_reader.read_pi_data(tags, start, end, interval, **paths))
        except (ValueError, TypeError) as error:
            self.set_status(str(error))

    def set_busy(self, busy):
        self.busy = busy
        for control in (*self._config_controls, self.search_button, self.import_button):
            control.state(['disabled' if busy else '!disabled'])

    def run(self, kind, operation):
        self.set_busy(True)
        self.set_status('正在查询…（最多等待 300 秒）')
        mailbox = queue.Queue()

        def worker():
            try:
                mailbox.put((True, operation()))
            except pi_reader.PIReaderError as error:
                mailbox.put((False, str(error)))
            except Exception:
                mailbox.put((False, 'PI 连接、认证或查询失败，请检查配置和查询条件后重试。'))

        threading.Thread(target=worker, daemon=True).start()
        self.poll(kind, mailbox)

    def poll(self, kind, mailbox):
        self.pending = None
        try:
            success, result = mailbox.get_nowait()
        except queue.Empty:
            self.pending = self.after(50, self.poll, kind, mailbox)
            return
        self.set_busy(False)
        if not success:
            self.set_status('查询失败：' + result)
        elif kind == 'search':
            self.results.delete(*self.results.get_children())
            for tag in result['tags']:
                self.results.insert('', 'end', values=('☐', tag))
            self.set_status(f"找到 {result['count']} 个 Tag。" + (result['message'] or ('结果已截断，请缩小 Mask。' if result['truncated'] else '')))
        elif result.empty:
            self.set_status('查询结果为空，请检查 Tag 和时间范围。')
        else:
            try:
                time_column = 'Timestamp'
                suffix = 1
                while time_column in result.columns:
                    time_column = f'Timestamp (time {suffix})'
                    suffix += 1
                self.df = result.reset_index(names=time_column)
            except (ValueError, TypeError) as error:
                self.set_status('数据转换失败：' + str(error))
                return
            self.cancel()

    def cancel(self):
        self.save_current_paths()
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        # A canceled reader may finish within its timeout; its isolated result is discarded.
        self.destroy()
