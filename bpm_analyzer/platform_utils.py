import os
import subprocess
import sys
import tkinter as tk

IS_WIN = sys.platform == 'win32'
IS_MAC = sys.platform == 'darwin'
ALT_MASK = 0x20000 if IS_WIN else 0x10 if IS_MAC else 0x8


def data_dir(app='osu-BPM-Analizer'):
    if IS_WIN:
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
    elif IS_MAC:
        base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, app)


def songs_dir_candidates():
    home = os.path.expanduser('~')
    if IS_WIN:
        out = [r'E:\osu!\Songs', os.path.join(os.environ.get('LOCALAPPDATA', ''), 'osu!', 'Songs')]
        for drive in 'CDEFG':
            out.append(drive + r':\osu!\Songs')
        return out
    user = os.environ.get('USER') or os.path.basename(home)
    xdg = os.environ.get('XDG_DATA_HOME') or os.path.join(home, '.local', 'share')
    return [
        os.path.join(xdg, 'osu-wine', 'osu!', 'Songs'),
        os.path.join(xdg, 'osu-wine', 'OSU', 'Songs'),
        os.path.join(home, '.osu', 'drive_c', 'osu!', 'Songs'),
        os.path.join(home, '.wine', 'drive_c', 'osu!', 'Songs'),
        os.path.join(home, '.wine', 'drive_c', 'users', user, 'AppData', 'Local', 'osu!', 'Songs'),
        os.path.join(home, '.wine', 'drive_c', 'users', user, 'Local Settings', 'Application Data', 'osu!',
                     'Songs'),
        os.path.join(home, 'Games', 'osu', 'drive_c', 'osu!', 'Songs'),
        os.path.join(home, 'osu!', 'Songs'),
        os.path.join(home, 'osu', 'Songs'),
    ]


def patterns(exts):
    if IS_WIN or IS_MAC:
        return ['*' + e for e in exts]
    out = []
    for e in exts:
        for v in (e.lower(), e.upper()):
            if '*' + v not in out:
                out.append('*' + v)
    return out


def _detached(cmd):
    kw = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL, 'stdin': subprocess.DEVNULL}
    if not IS_WIN:
        kw['start_new_session'] = True
    env = dict(os.environ)
    if getattr(sys, 'frozen', False) and not IS_WIN:
        orig = env.get('LD_LIBRARY_PATH_ORIG')
        if orig is not None:
            env['LD_LIBRARY_PATH'] = orig
        else:
            env.pop('LD_LIBRARY_PATH', None)
    try:
        subprocess.Popen(cmd, env=env, **kw)
        return True
    except OSError:
        return False


def reveal(path):
    path = os.path.normpath(path)
    if IS_WIN:
        return _detached(['explorer', '/select,', path])
    if IS_MAC:
        return _detached(['open', '-R', path])
    uri = 'file://' + os.path.abspath(path)
    try:
        r = subprocess.run(['dbus-send', '--session', '--print-reply', '--dest=org.freedesktop.FileManager1',
                            '--type=method_call', '/org/freedesktop/FileManager1',
                            'org.freedesktop.FileManager1.ShowItems', f'array:string:{uri}', 'string:'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        if r.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    for cmd in (['xdg-open', folder], ['gio', 'open', folder], ['kde-open5', folder], ['exo-open', folder]):
        if _detached(cmd):
            return True
    return False


def enable_dpi_awareness():
    if not IS_WIN:
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


NOEMOJI_CONF = """<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">{base}</include>
  <selectfont>
    <rejectfont>
      <pattern><patelt name="color"><bool>true</bool></patelt></pattern>
      <glob>*Emoji*</glob>
    </rejectfont>
  </selectfont>
</fontconfig>
"""


def avoid_color_emoji():
    if IS_WIN or IS_MAC:
        return
    try:
        import ctypes
        if ctypes.CDLL('libXft.so.2').XftGetVersion() >= 20305:
            return
    except (OSError, AttributeError):
        pass
    from xml.sax.saxutils import escape
    path = os.path.join(data_dir(), 'fonts-noemoji.conf')
    base = os.environ.get('FONTCONFIG_FILE') or '/etc/fonts/fonts.conf'
    if os.path.abspath(base) == os.path.abspath(path):
        return
    text = NOEMOJI_CONF.format(base=escape(base))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path) or open(path, encoding='utf-8').read() != text:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
    except OSError:
        return
    os.environ['FONTCONFIG_FILE'] = path


def set_titlebar(win, dark):
    if not IS_WIN:
        return
    try:
        import ctypes
        if win.overrideredirect():
            return
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


def setup_tk(root):
    if IS_WIN or IS_MAC:
        return
    try:
        root.tk.call('tk', 'appname', 'osu-bpm-analizer')
    except tk.TclError:
        pass
    try:
        root.tk.eval('catch {tk_getOpenFile -foobar}')
        root.tk.eval('set ::tk::dialog::file::showHiddenBtn 1')
        root.tk.eval('set ::tk::dialog::file::showHiddenVar 0')
    except tk.TclError:
        pass
