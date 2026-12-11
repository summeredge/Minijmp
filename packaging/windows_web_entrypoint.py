"""启动离线 WebView2 工作区。"""
import ctypes
from pathlib import Path
import sys

if len(str(Path(sys.executable).parent)) > 80:
    ctypes.windll.user32.MessageBoxW(None, '请完整解压到不超过 80 个字符的本地目录。', '安装路径过长', 0x10)
    raise SystemExit(1)

splash = None
try:
    if getattr(sys, 'frozen', False):
        from web_startup_splash import StartupSplash

        splash = StartupSplash(Path(sys._MEIPASS) / 'splash.bmp')

    import matplotlib

    matplotlib.use('Agg')
    from start_web import main
    main(startup_displayed=splash.close if splash is not None else None)
except Exception as error:
    if splash is not None:
        splash.close()  # Do not cover the real startup error.
    ctypes.windll.user32.MessageBoxW(None, str(error), 'MiniJMP 启动失败', 0x10)
    raise
finally:
    if splash is not None:
        splash.close()
