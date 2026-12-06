import bisect
import os
import re
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import numpy as np

from .cli import fmt_bpm, fmt_time
from . import theme as _theme
from .i18n import t

globals().update(_theme.palette())
SCALE = 1.0
PX = 96 / 72


def sz(pt):
    return -max(1, int(round(pt * PX * SCALE)))

FONT = 'Segoe UI'
MONO = 'Consolas'
SANS_CHOICES = ('Segoe UI', 'Noto Sans', 'Cantarell', 'Ubuntu', 'Inter', 'Open Sans', 'DejaVu Sans',
                'Liberation Sans', 'Helvetica', 'Arial', 'FreeSans')
MONO_CHOICES = ('Consolas', 'JetBrains Mono', 'Noto Sans Mono', 'Ubuntu Mono', 'DejaVu Sans Mono',
                'Liberation Mono', 'Source Code Pro', 'Menlo', 'Courier New', 'FreeMono')


_FONTS = {}


def nf(family, size, weight='normal'):
    f = _FONTS.get((family, size, weight))
    if f is None:
        f = _FONTS[(family, size, weight)] = tkfont.Font(family=family, size=size, weight=weight)
    return f


def pick_fonts(root):
    global FONT, MONO
    try:
        fams = {f.lower(): f for f in tkfont.families(root)}
    except tk.TclError:
        return
    FONT = next((fams[c.lower()] for c in SANS_CHOICES if c.lower() in fams),
                tkfont.Font(root=root, name='TkDefaultFont', exists=True).actual('family'))
    MONO = next((fams[c.lower()] for c in MONO_CHOICES if c.lower() in fams),
                tkfont.Font(root=root, name='TkFixedFont', exists=True).actual('family'))


def apply_theme(root):
    pick_fonts(root)
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkTooltipFont', 'TkIconFont',
                 'TkCaptionFont', 'TkSmallCaptionFont', 'TkFixedFont'):
        try:
            tkfont.nametofont(name, root=root).configure(family=MONO if name == 'TkFixedFont' else FONT,
                                                         size=sz(10))
        except tk.TclError:
            pass
    st = ttk.Style(root)
    st.theme_use('clam')
    st.configure('.', background=BG, foreground=FG, fieldbackground=CARD2, font=nf(FONT, sz(10)),
                 bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD, troughcolor=CARD, focuscolor=ACCENT,
                 insertcolor=FG, selectbackground=SEL, selectforeground=FG)
    for name, bg in (('TFrame', BG), ('Card.TFrame', CARD), ('Side.TFrame', SIDEBAR), ('Status.TFrame', SIDEBAR)):
        st.configure(name, background=bg)
    st.configure('TLabel', background=BG, foreground=FG)
    for prefix, bg in (('', BG), ('Card.', CARD), ('Side.', SIDEBAR), ('Status.', SIDEBAR)):
        st.configure(f'{prefix}TLabel', background=bg, foreground=FG)
        st.configure(f'{prefix}Muted.TLabel', background=bg, foreground=MUTED)
        st.configure(f'{prefix}Faint.TLabel', background=bg, foreground=FAINT, font=nf(FONT, sz(9)))
    st.configure('H1.TLabel', background=BG, foreground=FG, font=nf(FONT, sz(20), 'bold'))
    st.configure('Card.H2.TLabel', background=CARD, foreground=FG, font=nf(FONT, sz(15), 'bold'))
    st.configure('Card.H3.TLabel', background=CARD, foreground=MUTED, font=nf(FONT, sz(9), 'bold'))
    st.configure('H3.TLabel', background=BG, foreground=MUTED, font=nf(FONT, sz(9), 'bold'))
    st.configure('Big.TLabel', background=CARD, foreground=ACCENT, font=nf(FONT, sz(34), 'bold'))
    st.configure('Now.TLabel', background=CARD, foreground=ACCENT, font=nf(FONT, sz(12), 'bold'))
    st.configure('Time.TLabel', background=CARD, foreground=FG, font=nf(MONO, sz(11)))
    st.configure('Logo.TLabel', background=SIDEBAR, foreground=ACCENT, font=nf(FONT, sz(15), 'bold'))
    st.configure('Card.Good.TLabel', background=CARD, foreground=GREEN)
    st.configure('Card.Warn.TLabel', background=CARD, foreground=WARN)

    st.configure('TButton', background=CARD2, foreground=FG, borderwidth=2, bordercolor=CARD2,
                 lightcolor=CARD2, darkcolor=CARD2, padding=(12, 6), focusthickness=0, relief='flat')
    st.map('TButton', background=[('disabled', CARD), ('pressed', BORDER), ('active', HOVER)],
           foreground=[('disabled', FAINT)],
           bordercolor=[('focus', ACCENT), ('active', HOVER)],
           lightcolor=[('focus', ACCENT)], darkcolor=[('focus', ACCENT)])
    st.configure('Accent.TButton', background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                 lightcolor=ACCENT, darkcolor=ACCENT, font=nf(FONT, sz(10), 'bold'))
    st.map('Accent.TButton', background=[('disabled', CARD), ('pressed', ACCENT_DOWN), ('active', ACCENT_HI)],
           foreground=[('disabled', FAINT)],
           bordercolor=[('focus', FG), ('active', ACCENT_HI)], lightcolor=[('focus', FG)],
           darkcolor=[('focus', FG)])
    st.configure('Tight.TButton', padding=(2, 6))
    st.configure('Tight.Accent.TButton', padding=(2, 6))
    st.configure('Ghost.TButton', background=CARD, bordercolor=CARD, lightcolor=CARD, darkcolor=CARD,
                 padding=(10, 5))
    st.map('Ghost.TButton', background=[('disabled', CARD), ('active', CARD2)], foreground=[('disabled', FAINT)],
           bordercolor=[('focus', ACCENT), ('active', CARD2)], lightcolor=[('focus', ACCENT)],
           darkcolor=[('focus', ACCENT)])
    for name, fg in (('Nav.TButton', MUTED), ('NavSel.TButton', FG)):
        bg = SIDEBAR if name == 'Nav.TButton' else CARD2
        st.configure(name, background=bg, foreground=fg, bordercolor=bg, lightcolor=bg, darkcolor=bg,
                     anchor='w', padding=(16, 9), font=nf(FONT, sz(11), 'bold' if name == 'NavSel.TButton' else 'normal'))
        st.map(name, background=[('active', CARD2)], foreground=[('active', FG)],
               bordercolor=[('focus', ACCENT), ('active', CARD2)], lightcolor=[('focus', ACCENT)],
               darkcolor=[('focus', ACCENT)])

    for name, fg in (('Toc.TButton', MUTED), ('TocSel.TButton', ACCENT_HI)):
        bg = CARD if name == 'Toc.TButton' else CARD2
        st.configure(name, background=bg, foreground=fg, bordercolor=bg, lightcolor=bg, darkcolor=bg,
                     anchor='w', padding=(12, 7), font=nf(FONT, sz(10), 'bold' if name == 'TocSel.TButton' else 'normal'))
        st.map(name, background=[('active', CARD2)], foreground=[('active', FG)],
               bordercolor=[('active', CARD2)], lightcolor=[('active', CARD2)], darkcolor=[('active', CARD2)])

    st.configure('Head.TCheckbutton', background=BG, foreground=FG, indicatorbackground=CARD2,
                 indicatorforeground=ACCENT, focuscolor=BG, padding=(2, 3))
    st.map('Head.TCheckbutton', background=[('active', BG)],
           indicatorbackground=[('selected', ACCENT), ('active', BORDER)],
           foreground=[('focus', ACCENT_HI), ('active', FG)])
    for w in ('TCheckbutton', 'TRadiobutton'):
        st.configure(w, background=CARD, foreground=FG, indicatorbackground=CARD2, indicatorforeground=ACCENT,
                     upperbordercolor=BORDER, lowerbordercolor=BORDER, focuscolor=CARD, padding=(2, 3))
        st.map(w, background=[('active', CARD)], indicatorbackground=[('selected', ACCENT), ('active', BORDER)],
               indicatorforeground=[('selected', ON_ACCENT)], foreground=[('focus', ACCENT_HI), ('active', FG)])

    st.configure('TEntry', fieldbackground=CARD2, foreground=FG, bordercolor=BORDER, lightcolor=CARD2,
                 darkcolor=CARD2, padding=(8, 5), insertcolor=FG)
    st.map('TEntry', bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)])
    st.configure('TSpinbox', fieldbackground=CARD2, foreground=FG, bordercolor=BORDER, lightcolor=CARD2,
                 darkcolor=CARD2, arrowcolor=FG, background=CARD2, padding=(8, 4), insertcolor=FG)
    st.map('TSpinbox', bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)])
    st.configure('TCombobox', fieldbackground=CARD2, background=CARD2, foreground=FG, arrowcolor=FG,
                 bordercolor=BORDER, lightcolor=CARD2, darkcolor=CARD2, padding=(8, 4))
    st.map('TCombobox', fieldbackground=[('readonly', CARD2)], foreground=[('readonly', FG)],
           selectbackground=[('readonly', CARD2)], selectforeground=[('readonly', FG)],
           bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)],
           background=[('active', BORDER), ('readonly', CARD2)])
    root.option_add('*TCombobox*Listbox.background', CARD2)
    root.option_add('*TCombobox*Listbox.foreground', FG)
    root.option_add('*TCombobox*Listbox.selectBackground', SEL)
    root.option_add('*TCombobox*Listbox.font', nf(FONT, sz(10)))

    st.configure('Treeview', background=CARD, fieldbackground=CARD, foreground=FG, rowheight=int(26 * SCALE), borderwidth=0,
                 bordercolor=CARD, lightcolor=CARD, darkcolor=CARD)
    st.configure('Treeview.Heading', background=CARD, foreground=MUTED, borderwidth=0, relief='flat',
                 font=nf(FONT, sz(9), 'bold'), padding=(6, 6), bordercolor=CARD, lightcolor=CARD, darkcolor=CARD)
    st.map('Treeview.Heading', background=[('active', CARD2)])
    st.map('Treeview', background=[('selected', SEL)], foreground=[('selected', FG)])
    st.configure('Palette.Treeview', rowheight=int(30 * SCALE), font=nf(FONT, sz(11)), background=CARD, fieldbackground=CARD)
    st.map('Palette.Treeview', background=[('selected', SEL)], foreground=[('selected', FG)])
    st.configure('TNotebook', background=CARD, borderwidth=0, bordercolor=CARD, lightcolor=CARD, darkcolor=CARD,
                 tabmargins=(0, 0, 0, 0))
    st.configure('TNotebook.Tab', background=CARD, foreground=MUTED, padding=(16, 8), borderwidth=0,
                 bordercolor=CARD, lightcolor=CARD, focuscolor=ACCENT, font=nf(FONT, sz(10), 'bold'))
    st.map('TNotebook.Tab', background=[('selected', CARD2), ('active', CARD2)],
           foreground=[('selected', ACCENT), ('active', FG)], expand=[('selected', [0, 0, 0, 0])],
           bordercolor=[('selected', CARD2), ('!selected', CARD)], lightcolor=[('selected', CARD2), ('!selected', CARD)],
           darkcolor=[('selected', CARD2), ('!selected', CARD)])
    for o in ('Vertical', 'Horizontal'):
        st.configure(f'{o}.TScrollbar', background=BORDER, troughcolor=CARD, bordercolor=CARD, arrowcolor=MUTED,
                     lightcolor=BORDER, darkcolor=BORDER, gripcount=0)
        st.map(f'{o}.TScrollbar', background=[('active', FAINT)])
    st.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor=SIDEBAR, borderwidth=0,
                 bordercolor=SIDEBAR, lightcolor=ACCENT, darkcolor=ACCENT, thickness=6)
    st.configure('Horizontal.TScale', background=ACCENT, troughcolor=CARD2, bordercolor=CARD2,
                 lightcolor=ACCENT_HI, darkcolor=ACCENT, sliderthickness=12, sliderlength=14, troughrelief='flat')
    st.map('Horizontal.TScale', background=[('focus', ACCENT_HI)])
    st.configure('TSeparator', background=BORDER)
    return st


def card(parent, padding=14, **kw):
    return ttk.Frame(parent, style='Card.TFrame', padding=padding, **kw)


def listbox(parent, **kw):
    return tk.Listbox(parent, bg=CARD, fg=FG, selectbackground=SEL, selectforeground=FG, borderwidth=0,
                      highlightthickness=1, highlightbackground=CARD, highlightcolor=BORDER, activestyle='none',
                      font=nf(FONT, sz(10)), exportselection=False, **kw)


def tree(parent, cols, height=None):
    frame = ttk.Frame(parent, style='Card.TFrame')
    tv = ttk.Treeview(frame, columns=[c[0] for c in cols], show='headings', selectmode='browse',
                      **({'height': height} if height else {}))
    for key, text, width in cols:
        tv.heading(key, text=text, anchor='w')
        tv.column(key, width=width, anchor='w', stretch=key == cols[-1][0])
    sb = ttk.Scrollbar(frame, orient='vertical', command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    tv.tag_configure('red', foreground=RED)
    tv.tag_configure('green', foreground=GREEN)
    tv.tag_configure('muted', foreground=MUTED)
    tv.tag_configure('accent', foreground=ACCENT)
    return frame, tv


def focus_first_item(tv):
    def on_focus(_e):
        if not tv.selection():
            kids = tv.get_children()
            if kids:
                tv.selection_set(kids[0])
                tv.focus(kids[0])
    tv.bind('<FocusIn>', on_focus, add='+')


def kbd_label(parent, text, style='Side.Faint.TLabel'):
    return ttk.Label(parent, text=text, style=style)


GENERIC_NAMES = {'audio', 'song', 'music', 'track', 'bgm'}
_NAME_CACHE = {}


def osu_title(folder):
    try:
        osus = [f for f in os.listdir(folder) if f.lower().endswith('.osu')]
    except OSError:
        return None
    for f in osus:
        meta = {}
        try:
            with open(os.path.join(folder, f), encoding='utf-8', errors='replace') as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith('[TimingPoints]'):
                        break
                    if ':' in line:
                        k, v = line.split(':', 1)
                        meta[k.strip()] = v.strip()
        except OSError:
            continue
        if meta.get('Title'):
            return f"{meta.get('Artist', '').strip()} - {meta['Title']}".strip(' -')
    return None


def display_name(path):
    if path in _NAME_CACHE:
        return _NAME_CACHE[path]
    stem = os.path.splitext(os.path.basename(path))[0]
    folder = os.path.dirname(path)
    name = stem
    if stem.lower() in GENERIC_NAMES:
        name = osu_title(folder) or re.sub(r'^\d+\s+', '', os.path.basename(folder)) or stem
    _NAME_CACHE[path] = name
    return name


class BpmGraph(tk.Canvas):
    MIN_SPAN = 0.25
    TICKS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200)

    def __init__(self, master, on_hover=None, on_seek=None, **kw):
        kw.setdefault('height', 230)
        super().__init__(master, bg=CARD, highlightthickness=0, cursor='hand2', **kw)
        self.result = None
        self.wave = None
        self.wave_fn = None
        self.playhead = None
        self.on_hover = on_hover
        self.on_seek = on_seek
        self.v0 = self.v1 = None
        self._geo = None
        self._drag = None
        self._wcache = None
        self._starts = []
        self.sel = None
        self.overlay = None
        self.filter_label = ''
        self._pending = None
        self.bind('<Configure>', lambda e: self.redraw())
        self.bind('<Motion>', self._motion)
        self.bind('<Shift-ButtonPress-1>', self._sel_start)
        self.bind('<Shift-B1-Motion>', self._sel_move)
        self.bind('<ButtonPress-1>', self._press1)
        self.bind('<B1-Motion>', self._drag1)
        self.bind('<ButtonRelease-1>', self._release)
        for b in ('2', '3'):
            self.bind(f'<ButtonPress-{b}>', self._pan_start)
            self.bind(f'<B{b}-Motion>', self._pan_move)
            self.bind(f'<ButtonRelease-{b}>', self._release)
        self.bind('<Double-Button-3>', lambda e: self.reset_zoom())
        self.bind('<Double-Button-2>', lambda e: self.reset_zoom())
        self.bind('<MouseWheel>', self._wheel)
        self.bind('<Shift-MouseWheel>', self._shift_wheel)
        self.bind('<Button-4>', lambda e: self.zoom(1 / 1.25, e.x))
        self.bind('<Button-5>', lambda e: self.zoom(1.25, e.x))
        self.bind('<Shift-Button-4>', lambda e: self.scroll_by(-0.15))
        self.bind('<Shift-Button-5>', lambda e: self.scroll_by(0.15))
        for seq, d in (('<Button-6>', -0.15), ('<Button-7>', 0.15)):
            try:
                self.bind(seq, lambda e, d=d: self.scroll_by(d))
            except tk.TclError:
                pass
        self.bind('<Leave>', self._leave)

    def show(self, result):
        old = self.result
        if (result is None or old is None or getattr(old, 'path', None) != getattr(result, 'path', None)
                or abs(old.duration - result.duration) > 1e-3):
            self.v0 = self.v1 = None
            self.sel = None
            self.overlay = None
        self.result = result
        self._starts = [s.start for s in result.segments] if result is not None else []
        self._wcache = None
        self.redraw()

    def set_wave(self, peaks):
        self.wave = peaks
        self._wcache = None
        self.redraw()

    @property
    def zoomed(self):
        return self.v0 is not None

    def _dur(self):
        return max(self.result.duration, 1e-3) if self.result is not None else 1.0

    def _span(self):
        return (0.0, self._dur()) if self.v0 is None else (self.v0, self.v1)

    def _ready(self):
        return self._geo is not None and self.result is not None and bool(self.result.segments)

    def set_view(self, start, span):
        if self.result is None:
            return
        dur = self._dur()
        span = min(dur, max(self.MIN_SPAN, span))
        if span >= dur - 1e-9:
            self.v0 = self.v1 = None
        else:
            start = max(0.0, min(dur - span, start))
            self.v0, self.v1 = start, start + span
        self.redraw()

    def zoom(self, factor, x=None):
        if not self._ready():
            return
        v0, v1 = self._span()
        if x is not None:
            c = self._x_to_t(x)
        elif self.playhead is not None and v0 <= self.playhead <= v1:
            c = self.playhead
        else:
            c = (v0 + v1) / 2
        span = v1 - v0
        new = min(self._dur(), max(self.MIN_SPAN, span * factor))
        frac = (c - v0) / span if span > 0 else 0.5
        self.set_view(c - frac * new, new)

    def reset_zoom(self):
        if self.v0 is not None:
            self.v0 = self.v1 = None
            self.redraw()

    def scroll_by(self, frac):
        if self.v0 is None:
            return
        span = self.v1 - self.v0
        self.set_view(self.v0 + frac * span, span)

    def center_on(self, tm):
        if self.v0 is None:
            return
        span = self.v1 - self.v0
        self.set_view(tm - span / 2, span)

    def _wheel(self, e):
        if not e.delta:
            return
        steps = e.delta / (1.0 if sys.platform == 'darwin' else 120.0)
        self.zoom(1.25 ** (-steps), e.x)
        return 'break'

    def _shift_wheel(self, e):
        if e.delta:
            steps = e.delta / (1.0 if sys.platform == 'darwin' else 120.0)
            self.scroll_by(-0.15 * steps)
        return 'break'

    def set_playhead(self, tm, follow=None):
        prev = self.playhead
        self.playhead = tm
        if tm is not None and self.v0 is not None and not (self.v0 <= tm <= self.v1):
            span = self.v1 - self.v0
            if follow == 'center':
                self.set_view(tm - span / 2, span)
                return
            if follow == 'page' and prev is not None and self.v0 <= prev <= self.v1 and tm > self.v1:
                self.set_view(tm - span * 0.05, span)
                return
        self.delete('playhead')
        if self._geo is None or tm is None:
            return
        L, R, T, B, v0, v1, w, h = self._geo
        if not (v0 <= tm <= v1):
            return
        x = L + (w - L - R) * (tm - v0) / (v1 - v0)
        self.create_line(x, T - 6, x, h - B, fill=PLAYHEAD, width=2, tags='playhead')
        self.create_oval(x - 4, T - 10, x + 4, T - 2, fill=PLAYHEAD, outline='', tags='playhead')

    def _x_to_t(self, x):
        L, R, T, B, _, _, w, h = self._geo
        v0, v1 = self._span()
        return max(0.0, min(self._dur(), v0 + (x - L) / (w - L - R) * (v1 - v0)))

    def _strip_to_t(self, x):
        L, R, T, B, v0, v1, w, h = self._geo
        return max(0.0, min(self._dur(), (x - L) / (w - L - R) * self._dur()))

    def selection(self):
        if self.sel and self.sel[1] - self.sel[0] >= 0.5:
            return self.sel
        return None

    def clear_selection(self):
        if self.sel is not None or self.overlay is not None:
            self.sel = None
            self.overlay = None
            self.redraw()

    def set_overlay(self, bpm, offset, a, b):
        self.overlay = (bpm, offset, a, b)
        self.redraw()

    def _sel_start(self, ev):
        if not self._ready():
            return
        tm = self._x_to_t(ev.x)
        self._drag = ('sel', tm)
        self.sel = (tm, tm)
        self.overlay = None
        self.redraw()

    def _sel_move(self, ev):
        if not (isinstance(self._drag, tuple) and self._drag[0] == 'sel' and self._ready()):
            return self._drag1(ev)
        a, b = self._drag[1], self._x_to_t(ev.x)
        self.sel = (min(a, b), max(a, b))
        self.redraw()

    def _press1(self, ev):
        if not self._ready():
            return
        if self.zoomed and ev.y <= 12:
            self._drag = 'strip'
            self.center_on(self._strip_to_t(ev.x))
            return
        self._drag = 'seek'
        if self.on_seek:
            self.on_seek(self._x_to_t(ev.x))

    def _drag1(self, ev):
        if not self._ready():
            return
        if isinstance(self._drag, tuple) and self._drag[0] == 'sel':
            return self._sel_move(ev)
        if self._drag == 'strip':
            self.center_on(self._strip_to_t(ev.x))
        elif self.on_seek:
            self.on_seek(self._x_to_t(ev.x))
        self._motion(ev)

    def _release(self, _e=None):
        self._drag = None
        self.configure(cursor='hand2')

    def _pan_start(self, ev):
        if self._ready() and self.zoomed:
            self._drag = ('pan', ev.x, self.v0)
            self.configure(cursor='fleur')

    def _pan_move(self, ev):
        if not (isinstance(self._drag, tuple) and self._drag[0] == 'pan' and self._ready()):
            return
        _, x0, start = self._drag
        L, R, T, B, v0, v1, w, h = self._geo
        span = v1 - v0
        self.set_view(start - (ev.x - x0) / (w - L - R) * span, span)

    def _leave(self, _e):
        self.delete('hover')
        if self.on_hover:
            self.on_hover('')

    def _waveform(self, v0, v1, n):
        if self.v0 is not None and self.wave_fn is not None:
            key = (round(v0, 6), round(v1, 6), n)
            if self._wcache is not None and self._wcache[0] == key:
                return self._wcache[1]
            try:
                peaks = self.wave_fn(v0, v1, n)
            except Exception:
                peaks = None
            if peaks is not None:
                self._wcache = (key, peaks)
                return peaks
        if self.wave is None or not len(self.wave):
            return None
        dur = self._dur()
        m = len(self.wave)
        i0 = max(0, int(v0 / dur * m))
        i1 = min(m, int(np.ceil(v1 / dur * m)) + 1)
        if i1 - i0 < 2:
            return None
        part = np.asarray(self.wave[i0:i1], dtype=float)
        src = (np.arange(i0, i1) + 0.5) / m * dur
        return np.interp(np.linspace(v0, v1, n), src, part)

    @staticmethod
    def _tick_label(tm, step):
        if step >= 1:
            tm = int(round(tm))
            return f'{tm // 60}:{tm % 60:02d}'
        dec = 1 if step >= 0.1 else 2 if step >= 0.01 else 3
        ms = int(round(tm * 1000))
        m, rest = divmod(ms, 60000)
        return f'{m}:{rest / 1000:0{3 + dec}.{dec}f}'

    def redraw(self):
        if self._pending is None:
            self._pending = self._root().after_idle(self._redraw_idle)

    def _redraw_idle(self):
        self._pending = None
        try:
            self.redraw_now()
        except tk.TclError:
            pass

    def redraw_now(self):
        if self._pending is not None:
            self._root().after_cancel(self._pending)
            self._pending = None
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        res = self.result
        if not res or not res.segments or w < 50:
            self._geo = None
            self.create_text(w / 2, h / 2 - 12, text='♪', fill=FAINT, font=nf(FONT, sz(28)))
            self.create_text(w / 2, h / 2 + 22, text=t('an.graph_empty'), fill=MUTED, font=nf(FONT, sz(11)))
            if not res:
                self.create_text(w / 2, h / 2 + 46, text=t('an.graph_help'), fill=FAINT, font=nf(FONT, sz(9)))
            return
        L, R, T, B = 50, 18, 24, 28
        PW = w - L - R
        segs = res.segments
        bpms = [s.bpm for s in segs]
        lo, hi = min(bpms), max(bpms)
        pad = max(5.0, (hi - lo) * 0.18)
        lo, hi = lo - pad, hi + pad
        dur = self._dur()
        v0, v1 = self._span()
        span = v1 - v0
        X = lambda tm: L + PW * (tm - v0) / span
        Xc = lambda tm: X(min(max(tm, v0), v1))
        Y = lambda b: T + (h - T - B) * (1 - (b - lo) / (hi - lo))
        self._geo = (L, R, T, B, v0, v1, w, h)

        bstep = next((s for s in (1, 2, 5, 10, 20, 25, 50, 100) if (hi - lo) / s <= 5), 200)
        b = (lo // bstep + 1) * bstep
        while b < hi:
            y = Y(b)
            self.create_line(L, y, w - R, y, fill=CARD2)
            self.create_text(L - 8, y, text=f'{b:g}', anchor='e', fill=FAINT, font=nf(FONT, sz(8)))
            b += bstep

        step = next((s for s in self.TICKS if span / s <= max(2.0, PW / 85)), 2400)
        k = int(np.ceil(v0 / step - 1e-9))
        while k * step <= v1 + 1e-9:
            tm = k * step
            x = X(tm)
            if self.zoomed:
                self.create_line(x, T, x, h - B, fill=CARD2)
            self.create_text(x, h - B + 14, text=self._tick_label(tm, step), fill=FAINT, font=nf(FONT, sz(8)))
            k += 1

        if self.sel is not None and self.sel[1] > self.sel[0]:
            a, b = max(self.sel[0], v0), min(self.sel[1], v1)
            if b > a:
                self.create_rectangle(X(a), T, X(b), h - B, fill=SEL_RANGE, outline='')
                self.create_line(X(a), T, X(a), h - B, fill=BLUE)
                self.create_line(X(b), T, X(b), h - B, fill=BLUE)
                if X(b) - X(a) > 150:
                    self.create_text((X(a) + X(b)) / 2, h - B - 10,
                                     text=f'{fmt_time(self.sel[0])} – {fmt_time(self.sel[1])}', fill=BLUE,
                                     font=nf(FONT, sz(8)))
        peaks = self._waveform(v0, v1, max(2, min(int(PW), 1600)))
        wave_id = None
        if peaks is not None and len(peaks) > 1:
            mid = (T + h - B) / 2
            amp = (h - T - B) * 0.42
            xs = np.linspace(L, w - R, len(peaks))
            top = [v for x, p_ in zip(xs, peaks) for v in (x, mid - p_ * amp)]
            bot = [v for x, p_ in zip(xs[::-1], peaks[::-1]) for v in (x, mid + p_ * amp)]
            wave_id = self.create_polygon(*(top + bot), fill=WAVE_ZOOM if self.zoomed else WAVE, outline='')

        i0 = max(0, bisect.bisect_right(self._starts, v0) - 1)
        i1 = bisect.bisect_right(self._starts, v1)
        vis = range(i0, max(i0 + 1, i1))
        ends = lambda i: dur if i == len(segs) - 1 else segs[i].end
        starts = lambda i: 0.0 if i == 0 else segs[i].start

        if self.zoomed:
            beats = []
            for i in vis:
                s = segs[i]
                P = 60.0 / s.bpm
                a, e = max(v0, s.start), min(v1, ends(i))
                if e <= a:
                    continue
                n0 = int(np.ceil((a - s.start) / P - 1e-9))
                n = n0
                while s.start + n * P <= e + 1e-9 and s.start + n * P < ends(i) - 1e-6:
                    beats.append((s.start + n * P, n))
                    n += 1
                    if len(beats) > PW:
                        break
            if beats and len(beats) <= PW / 5:
                gap = PW / max(1, len(beats))
                for tm, n in beats:
                    x = X(tm)
                    down = n % 4 == 0
                    if gap >= 22:
                        self.create_line(x, T, x, h - B, fill=BEAT_DOWN if down else BEAT)
                    self.create_line(x, h - B - (12 if down else 6), x, h - B, fill=MUTED if down else FAINT,
                                     width=2 if down else 1)

        pts = []
        for i in vis:
            s = segs[i]
            x0, x1 = Xc(starts(i)), Xc(ends(i))
            pts += [x0, Y(s.bpm), x1, Y(s.bpm)]
        if len(pts) >= 4:
            poly = [pts[0], h - B] + pts + [pts[-2], h - B]
            fid = self.create_polygon(*poly, fill=FILL, outline='')
            if wave_id is not None:
                self.tag_lower(fid, wave_id)
        marks = [i for i in vis if i > 0 and v0 <= segs[i].start <= v1]
        if len(marks) <= 80:
            last = -1e9
            for i in marks:
                x = X(segs[i].start)
                self.create_line(x, T, x, h - B, fill=BLUE, dash=(2, 4))
                if (self.zoomed or len(marks) <= PW / 90) and x - last >= 74 and x <= w - R - 60:
                    self.create_text(x + 3, T + 2, text=fmt_time(segs[i].start), anchor='nw', fill=BLUE,
                                     font=nf(FONT, sz(8)))
                    last = x
        if len(pts) >= 4:
            self.create_line(*pts, fill=ACCENT, width=3)
        for i in vis:
            s = segs[i]
            x0, x1 = Xc(starts(i)), Xc(ends(i))
            if x1 - x0 > 46:
                self.create_text((x0 + x1) / 2, Y(s.bpm) - 11, text=fmt_bpm(s.bpm), fill=FG,
                                 font=nf(FONT, sz(9), 'bold'))

        if self.overlay is not None:
            bpm, off, a, b = self.overlay
            P = 60.0 / bpm
            lo_t, hi_t = max(a, v0), min(b, v1)
            if hi_t > lo_t and (hi_t - lo_t) / P <= PW / 4:
                k = int(np.ceil((lo_t - off) / P - 1e-9))
                while off + k * P <= hi_t:
                    x = X(off + k * P)
                    self.create_line(x, T + 14, x, h - B, fill=GREEN, dash=(3, 3) if k % 4 else ())
                    k += 1
        if self.zoomed:
            self.create_rectangle(L, 4, w - R, 9, fill=CARD2, outline='')
            a = L + PW * v0 / dur
            self.create_rectangle(a, 3, max(a + 3, L + PW * v1 / dur), 10, fill=MUTED, outline='')
            self.create_text(L - 8, 7, text=f'×{dur / span:.3g}', anchor='e', fill=ACCENT, font=nf(FONT, sz(8), 'bold'))
        if self.filter_label and self.zoomed and span <= 20.0:
            self.create_text(w - R, T + 2, text=self.filter_label, anchor='ne', fill=WARN, font=nf(FONT, sz(8), 'bold'))
        self.set_playhead(self.playhead)

    def _motion(self, ev):
        self.delete('hover')
        if not self._ready():
            return
        L, R, T, B, v0, v1, w, h = self._geo
        if not (L <= ev.x <= w - R):
            return
        tm = self._x_to_t(ev.x)
        segs = self.result.segments
        seg = segs[max(0, bisect.bisect_right(self._starts, tm) - 1)]
        self.create_line(ev.x, T, ev.x, h - B, fill=FAINT, tags='hover')
        if self.on_hover:
            self.on_hover(f'{fmt_time(tm)}  ({int(round(tm * 1000))} ms)  ·  {seg.bpm:.2f} BPM')


_tip = {'job': None, 'win': None, 'owner': None}


def _tip_hide(_e=None):
    w = _tip['owner']
    if _tip['job'] is not None and w is not None:
        try:
            w.after_cancel(_tip['job'])
        except tk.TclError:
            pass
    _tip['job'] = None
    if _tip['win'] is not None:
        try:
            _tip['win'].destroy()
        except tk.TclError:
            pass
    _tip['win'] = None


def _tip_show(widget, text):
    _tip['job'] = None
    try:
        if not widget.winfo_viewable():
            return
        win = tk.Toplevel(widget)
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        tk.Label(win, text=text, bg=CARD2, fg=FG, font=nf(FONT, sz(9)), padx=10, pady=5, justify='left',
                 highlightthickness=1, highlightbackground=BORDER).pack()
        win.update_idletasks()
        x = widget.winfo_rootx() + (widget.winfo_width() - win.winfo_reqwidth()) // 2
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        sw, sh = widget.winfo_screenwidth(), widget.winfo_screenheight()
        if y + win.winfo_reqheight() > sh - 40:
            y = widget.winfo_rooty() - win.winfo_reqheight() - 6
        x = max(4, min(sw - win.winfo_reqwidth() - 4, x))
        win.geometry(f'+{x}+{y}')
        _tip['win'] = win
    except tk.TclError:
        _tip['win'] = None


def tip(widget, text):
    def enter(_e):
        _tip_hide()
        _tip['owner'] = widget
        _tip['job'] = widget.after(550, lambda: _tip_show(widget, text))
    widget.bind('<Enter>', enter, add='+')
    widget.bind('<Leave>', _tip_hide, add='+')
    widget.bind('<ButtonPress>', _tip_hide, add='+')
    return widget


class Toast:

    def __init__(self, root):
        self.root = root
        self.lbl = tk.Label(root, bg=CARD2, fg=FG, font=nf(FONT, sz(10)), padx=16, pady=10, justify='left',
                            highlightthickness=1, highlightbackground=BORDER, wraplength=420)
        self._job = None

    def show(self, text, kind='info', ms=2800):
        color = {'info': BLUE, 'ok': GREEN, 'warn': WARN, 'error': RED}.get(kind, BLUE)
        self.lbl.configure(text=text, highlightbackground=color, bg=CARD2, fg=FG)
        self.lbl.place(relx=1.0, rely=1.0, x=-22, y=-44, anchor='se')
        self.lbl.lift()
        if self._job:
            self.root.after_cancel(self._job)
        self._job = self.root.after(ms, self.hide)

    def hide(self):
        self._job = None
        self.lbl.place_forget()


class CommandPalette(tk.Toplevel):

    def __init__(self, root, commands, on_close):
        super().__init__(root)
        self.commands = commands
        self.on_close = on_close
        self.overrideredirect(True)
        self.configure(bg=BORDER)
        self.transient(root)
        w = 560
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + 90
        self.geometry(f'{w}x380+{x}+{y}')
        inner = tk.Frame(self, bg=CARD)
        inner.pack(fill='both', expand=True, padx=1, pady=1)
        self.var = tk.StringVar()
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill='x', padx=12, pady=(12, 6))
        tk.Label(top, text='⌕', bg=CARD, fg=ACCENT, font=nf(FONT, sz(14))).pack(side='left')
        self.entry = tk.Entry(top, textvariable=self.var, bg=CARD, fg=FG, insertbackground=FG, relief='flat',
                              font=nf(FONT, sz(13)), highlightthickness=0)
        self.entry.pack(side='left', fill='x', expand=True, padx=(8, 0))
        self.ph = tk.Label(top, text=t('cmd.palette'), bg=CARD, fg=FAINT, font=nf(FONT, sz(13)))
        self.ph.place(in_=self.entry, x=2, y=0)
        self.ph.bind('<Button-1>', lambda e: self.entry.focus_set())
        tk.Frame(inner, bg=BORDER, height=1).pack(fill='x')
        self.tv = ttk.Treeview(inner, columns=('label', 'keys'), show='', selectmode='browse',
                               style='Palette.Treeview')
        self.tv.column('label', anchor='w', stretch=True)
        self.tv.column('keys', anchor='e', width=130, stretch=False)
        self.tv.pack(fill='both', expand=True, padx=6, pady=6)
        self.items = []
        self.var.trace_add('write', lambda *a: self._filter())
        self.entry.bind('<Down>', lambda e: self._move(1))
        self.entry.bind('<Up>', lambda e: self._move(-1))
        self.entry.bind('<Next>', lambda e: self._move(8))
        self.entry.bind('<Prior>', lambda e: self._move(-8))
        self.entry.bind('<Return>', lambda e: self._run())
        self.entry.bind('<KP_Enter>', lambda e: self._run())
        self.tv.bind('<Return>', lambda e: self._run())
        self.tv.bind('<Double-1>', lambda e: self._run())
        self.bind('<Escape>', lambda e: self.close())
        self.bind('<FocusOut>', self._focus_out)
        self._filter()
        self.entry.focus_force()

    def _focus_out(self, _e):
        def check():
            if not self.winfo_exists():
                return
            try:
                f = self.focus_get()
            except (KeyError, tk.TclError):
                f = None
            if f is None or f.winfo_toplevel() is not self:
                self.close()
        self.after(80, check)

    def _filter(self):
        q = self.var.get().lower().strip()
        if q:
            self.ph.place_forget()
        else:
            self.ph.place(in_=self.entry, x=2, y=0)
        words = q.split()
        self.items = [c for c in self.commands if all(wd in (c[0] + ' ' + c[1]).lower() for wd in words)]
        self.tv.delete(*self.tv.get_children())
        for i, (label, keys, _) in enumerate(self.items):
            self.tv.insert('', 'end', iid=str(i), values=('  ' + label, keys + '  '))
        if self.items:
            self.tv.selection_set('0')
            self.tv.see('0')

    def _move(self, d):
        if not self.items:
            return 'break'
        cur = self.tv.selection()
        i = min(len(self.items) - 1, max(0, (int(cur[0]) if cur else 0) + d))
        self.tv.selection_set(str(i))
        self.tv.see(str(i))
        return 'break'

    def _run(self):
        cur = self.tv.selection()
        if not cur or not self.items:
            return 'break'
        fn = self.items[int(cur[0])][2]
        self.close()
        self.master.after(10, fn)
        return 'break'

    def close(self):
        if self.winfo_exists():
            self.destroy()
            self.on_close()


class ShortcutsDialog(tk.Toplevel):
    def __init__(self, root, rows):
        super().__init__(root)
        self.title(t('sc.title'))
        self.configure(bg=BG)
        self.transient(root)
        self.resizable(False, True)
        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('sc.title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(box, text=t('sc.note'), style='Muted.TLabel', wraplength=520, justify='left').pack(
            anchor='w', pady=(4, 12))
        c = card(box, padding=6)
        c.pack(fill='both', expand=True)
        frame, tv = tree(c, (('k', '', 170), ('a', '', 360)), height=min(22, len(rows)))
        tv.configure(show='')
        frame.pack(fill='both', expand=True)
        for keys, label in rows:
            tv.insert('', 'end', values=(keys, label), tags=('accent',) if not label else ())
        btn = ttk.Button(box, text=t('close'), style='Accent.TButton', command=self.destroy)
        btn.pack(anchor='e', pady=(12, 0))
        self.bind('<Escape>', lambda e: self.destroy())
        self.bind('<F1>', lambda e: self.destroy())
        self.bind('<F2>', lambda e: self.destroy())
        root.update_idletasks()
        self.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - self.winfo_reqwidth()) // 2
        y = root.winfo_rooty() + 60
        self.geometry(f'+{max(0, x)}+{max(0, y)}')
        btn.focus_set()
        self.grab_set()
