import sys
import tkinter as tk
from tkinter import ttk
from unittest import mock

sys.path.insert(0, '.')
mode = sys.argv[1]

if mode.startswith('app'):
    from bpm_analyzer import gui
    if 'noplayer' in mode:
        def fake():
            m = mock.MagicMock()
            m.metro_sound = 'drum'
            m.music_vol = 0.8
            return m
        gui.Player = fake
    if 'noanalyzer' in mode:
        gui.App._build_analyzer = lambda self, page: None
    if 'nothreads' in mode:
        import threading
        threading.Thread.start = lambda self: None
    app = gui.App([])
    print(mode, 'built')
    app.after(3000, app.destroy)
    app.mainloop()
    print(mode, 'ok')
    raise SystemExit

from bpm_analyzer import widgets as W, theme, platform_utils as PU
if 'noanalyzer' in mode:
    pass
r = tk.Tk()
if 'setup' in mode:
    PU.setup_tk(r)
if 'scal' in mode:
    base = float(r.tk.call('tk', 'scaling'))
    print('base scaling', base)
    W.PX = base
    r.tk.call('tk', 'scaling', base)
if 'pal' in mode:
    theme.apply('sakura', '', 1.0)
if 'nomap' in mode:
    ttk.Style.map = lambda self, *a, **k: None
if 'player' in mode:
    from bpm_analyzer.player import Player
    p = Player()
    print('player made')
if 'theme' in mode:
    W.apply_theme(r)
else:
    ttk.Style(r).theme_use('clam')
f = ttk.Frame(r)
f.pack()
bs = [ttk.Button(f, text=v, width=5) for v in ('25%', '50%', '75%', '100%')]
for b in bs:
    b.pack(side='left')
print(mode, 'created')
for b in bs:
    b.configure(style='Accent.TButton')
print(mode, 'switched')
r.update()
print(mode, 'ok')
