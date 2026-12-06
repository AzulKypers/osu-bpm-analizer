import ctypes
import queue
import sys
from ctypes import wintypes

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4


def enable(root, callback):
    if sys.platform != 'win32':
        return _enable_tkdnd(root, callback)
    user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                       wintypes.LPARAM]
    user32.CallWindowProcW.restype = LRESULT
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragFinish.argtypes = [ctypes.c_void_p]
    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]

    root.update_idletasks()
    hwnd = int(root.wm_frame(), 16)
    dropped = queue.Queue()
    state = {}

    def proc(h, msg, wp, lp):
        if msg == WM_DROPFILES:
            n = shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
            files = []
            for i in range(n):
                ln = shell32.DragQueryFileW(wp, i, None, 0)
                buf = ctypes.create_unicode_buffer(ln + 1)
                shell32.DragQueryFileW(wp, i, buf, ln + 1)
                files.append(buf.value)
            shell32.DragFinish(wp)
            dropped.put(files)
            return 0
        return user32.CallWindowProcW(state['old'], h, msg, wp, lp)

    state['proc'] = WNDPROC(proc)
    state['old'] = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(state['proc'], ctypes.c_void_p))
    shell32.DragAcceptFiles(hwnd, True)
    root._dragdrop_state = state

    def poll():
        while not dropped.empty():
            callback(dropped.get_nowait())
        root.after(100, poll)

    root.after(100, poll)
    return True


def _enable_tkdnd(root, callback):
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(root)
    except Exception:
        return False

    def on_drop(data):
        try:
            files = [f for f in root.tk.splitlist(data) if f]
        except Exception:
            files = [data] if data else []
        if files:
            root.after_idle(callback, files)
        return 'copy'

    cmd = root.register(on_drop)
    root.tk.call('tkdnd::drop_target', 'register', root._w, ('DND_Files',))
    root.tk.call('bind', root._w, '<<Drop:DND_Files>>', cmd + ' %D')
    root.tk.call('bind', root._w, '<<DropPosition>>', 'return copy')
    root._dragdrop_state = {'cmd': cmd}
    return True
