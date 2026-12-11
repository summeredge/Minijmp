"""Small Win32 startup splash for the Tk-free packaged Web workspace."""
import ctypes
from ctypes import wintypes as w
from threading import Event, Thread


class _Bitmap(ctypes.Structure):
    _fields_ = [('type', w.LONG), ('width', w.LONG), ('height', w.LONG),
                ('width_bytes', w.LONG), ('planes', w.WORD), ('bits_pixel', w.WORD),
                ('bits', w.LPVOID)]


class _Monitor(ctypes.Structure):
    _fields_ = [('size', w.DWORD), ('bounds', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]


def _function(api, name, result, *arguments):
    function = getattr(api, name)
    function.argtypes = arguments
    function.restype = result
    return function


class StartupSplash:
    """Own the wait window's Win32 thread; it never activates or takes focus."""
    TITLE = 'MiniJMP · 正在启动，请稍候…'
    _CLOSE = 0x8001  # Private WM_APP message to its own native thread.

    def __init__(self, bitmap):
        self._ready = Event()
        self._close_window = None
        self._thread = Thread(target=self._show, args=(str(bitmap),), daemon=True, name='MiniJMP startup splash')
        self._thread.start()
        # Wait only for the first native paint, not a minimum display time.
        self._ready.wait()

    def close(self):
        close_window = self._close_window
        if close_window is not None:
            close_window()
            self._thread.join(timeout=2)

    def _show(self, path):
        hwnd = bitmap = displayed = None
        try:
            user = ctypes.WinDLL('user32', use_last_error=True)
            gdi = ctypes.WinDLL('gdi32', use_last_error=True)
            load = _function(user, 'LoadImageW', w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int,
                             ctypes.c_int, w.UINT)
            describe = _function(gdi, 'GetObjectW', ctypes.c_int, w.HANDLE, ctypes.c_int, w.LPVOID)
            delete = _function(gdi, 'DeleteObject', w.BOOL, w.HANDLE)
            create = _function(user, 'CreateWindowExW', w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU,
                               w.HINSTANCE, w.LPVOID)
            send = _function(user, 'SendMessageW', w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
            post = _function(user, 'PostMessageW', w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
            show = _function(user, 'ShowWindow', w.BOOL, w.HWND, ctypes.c_int)
            update = _function(user, 'UpdateWindow', w.BOOL, w.HWND)
            destroy = _function(user, 'DestroyWindow', w.BOOL, w.HWND)
            get_message = _function(user, 'GetMessageW', ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
            dispatch = _function(user, 'DispatchMessageW', w.LPARAM, ctypes.POINTER(w.MSG))
            bitmap = load(None, path, 0, 0, 0, 0x2010)  # IMAGE_BITMAP, LOADFROMFILE | CREATEDIBSECTION
            size = _Bitmap()
            if not bitmap or not describe(bitmap, ctypes.sizeof(size), ctypes.byref(size)):
                raise OSError('Windows could not load the startup image')
            x, y = self._center(user, size.width, size.height)
            # TOOLWINDOW | TOPMOST | NOACTIVATE; POPUP | STATIC bitmap. No
            # Tk, WinForms, Python.NET, or browser import is needed to paint.
            hwnd = create(0x08000088, 'STATIC', self.TITLE, 0x8000000E,
                          x, y, size.width, size.height, None, None, None, None)
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            send(hwnd, 0x0172, 0, bitmap)  # STM_SETIMAGE, IMAGE_BITMAP
            displayed = send(hwnd, 0x0173, 0, 0)  # STM_GETIMAGE
            show(hwnd, 4)  # SW_SHOWNOACTIVATE
            update(hwnd)
            self._close_window = lambda: post(hwnd, self._CLOSE, 0, 0)
            self._ready.set()
            message = w.MSG()
            while get_message(ctypes.byref(message), None, 0, 0) > 0 and message.message != self._CLOSE:
                dispatch(ctypes.byref(message))
        except Exception:
            # The waiting image is optional. It must never prevent the actual
            # app from starting or replace its real startup error.
            import logging
            logging.getLogger(__name__).warning('Windows startup splash unavailable.', exc_info=True)
        finally:
            if hwnd:
                destroy(hwnd)
            if displayed and displayed != bitmap:
                delete(displayed)
            if bitmap:
                delete(bitmap)
            self._close_window = None
            self._ready.set()

    @staticmethod
    def _center(user, width, height):
        cursor = w.POINT()
        _function(user, 'GetCursorPos', w.BOOL, ctypes.POINTER(w.POINT))(ctypes.byref(cursor))
        monitor = _function(user, 'MonitorFromPoint', w.HANDLE, w.POINT, w.DWORD)(cursor, 2)
        info = _Monitor()
        info.size = ctypes.sizeof(info)
        if monitor and _function(user, 'GetMonitorInfoW', w.BOOL, w.HANDLE,
                                 ctypes.POINTER(_Monitor))(monitor, ctypes.byref(info)):
            area = info.work
            return area.left + (area.right - area.left - width) // 2, area.top + (area.bottom - area.top - height) // 2
        metric = _function(user, 'GetSystemMetrics', ctypes.c_int, ctypes.c_int)
        return (metric(0) - width) // 2, (metric(1) - height) // 2
