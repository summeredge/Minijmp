"""默认启动 WebView2；开发预览包保留独立的 Tk 启动选项。"""
import ctypes
from pathlib import Path
import sys

if len(str(Path(sys.executable).parent)) > 80:
    ctypes.windll.user32.MessageBoxW(None, '请完整解压到不超过 80 个字符的本地目录。', '安装路径过长', 0x10)
    raise SystemExit(1)

try:
    if sys.argv[1:] == ['--tk']:
        from MiniJMP import main
    else:
        from start_web import main
    main()
except Exception as error:
    ctypes.windll.user32.MessageBoxW(None, str(error), 'MiniJMP 启动失败', 0x10)
    raise
