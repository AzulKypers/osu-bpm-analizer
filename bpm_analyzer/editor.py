import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

from . import patterns as PT
from .mapsetup import SongSetupDialog, TimingPanel
from . import platform_utils as PU
from . import theme
from . import widgets as W
from .i18n import t
from .mania import (DIVISORS, LAYOUTS, NUMBER_KEYS, Chart, export_osz, fmt_ms, guess_meta, meta_from,
                    red_lines_from_segments, template_from)
from .widgets import ACCENT, BG, BORDER, CARD, CARD2, FAINT, FG, MUTED, card

QUANT_COLORS = {1: '#ff5f5f', 2: '#5f8dff', 3: '#c06bff', 4: '#ffd84d', 6: '#ff8fd2', 8: '#ffa04d',
                12: '#5fe3ff', 16: '#7ee08a', 0: '#9a9cb0'}
LINE_COLORS = {'measure': '#e8e8f0', 1: '#a8aabb', 2: '#e05a6a', 3: '#a565e0', 4: '#5a8de0', 6: '#7a4fb0',
               8: '#d8b04a', 12: '#6a6c80', 16: '#55576a'}
COLUMN_COLORS = ('#e8e8f0', '#66ccff', '#ff66aa', '#ffd84d', '#7ee08a')
NOTE_H = 14
HIT_FROM_BOTTOM = 110
KIAI = '#ffb347'
BOOKMARK = '#3d8bff'
JUDGE = '#a6ff3a'
OSU_COL = ('#000000', '#07070b')
OSU_SEP = '#34343e'
TL_SPANS = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
SPEEDS = ('25%', '50%', '75%', '100%')
HS_BITS = (('whistle', 2), ('finish', 4), ('clap', 8))
PPS_MIN, PPS_MAX = 120.0, 3000.0


class _Seg:
    def __init__(self, start, end, bpm, meter=4):
        self.start, self.end, self.bpm, self.meter = start, end, bpm, meter


class EditorState:
    def __init__(self):
        self.chart = None
        self.audio = None
        self.cursor = 0.0
        self.div = 4
        self.pps = 520.0
        self.color = 'snap'
        self.ticks = True
        self.sel = set()
        self.clip = []
        self.gap = 0
        self.pat = None
        self.pat_open = False
        self.ref = None
        self.ref_on = False
        self.tool = 'note'
        self.hs_default = 0
        self.tl_span = 4.0
        self.bg_on = True
        self.bg_dim = 0.7


def _blend(a, b, f):
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{int(x * f + y * (1 - f)):02x}' for x, y in zip(ca, cb))


def column_colors(keys):
    out = []
    for c in range(keys):
        m = min(c, keys - 1 - c)
        if keys % 2 and c == keys // 2:
            out.append(COLUMN_COLORS[3])
        else:
            out.append(COLUMN_COLORS[0] if m % 2 == 0 else COLUMN_COLORS[1])
    return out


class EditorPage:

    def __init__(self, app, page):
        self.app = app
        if not hasattr(app, 'ed'):
            app.ed = EditorState()
            try:
                app.ed.gap = max(0, min(24, int(app.db.get('ed_gap', 0) or 0)))
                app.ed.pps = max(PPS_MIN, min(PPS_MAX, float(app.db.get('ed_pps', 520.0) or 520.0)))
                app.ed.bg_on = bool(app.db.get('ed_bg', True))
                app.ed.bg_dim = max(0.0, min(0.95, float(app.db.get('ed_bg_dim', 0.7))))
            except (TypeError, ValueError, AttributeError):
                pass
        self.st = app.ed
        self._ref_geom = None
        self._xl, self._wave = None, True
        self._bg_cache = (None, None)
        self._tl_last = 0.0
        self._prog_key = None
        self._hs_key = None
        self.page = page
        self.drag = None
        self.hover = None
        self.down = {}
        self.release_jobs = {}
        self.loop_job = None
        self.mini_cache = None
        self.layout = {}
        self.version = 0
        self._drawn = None
        self._pending = None
        self.timing_hover = None
        self._build()
        self.refresh_all()

    @property
    def chart(self):
        return self.st.chart

    def _build(self):
        page = self.page
        head = ttk.Frame(page)
        head.pack(fill='x', pady=(0, 12))
        ttk.Label(head, text=t('nav.editor'), style='H1.TLabel').pack(side='left')
        self.btn_osz = ttk.Button(head, text=t('ed.export'), command=self.export)
        self.btn_osz.pack(side='right')
        self.btn_save = ttk.Button(head, text=t('ed.save') + '  (Ctrl+S)', style='Accent.TButton', command=self.save)
        self.btn_save.pack(side='right', padx=6)
        ttk.Button(head, text=t('ed.new'), command=self.new_dialog).pack(side='right')
        ttk.Button(head, text=t('ed.open'), command=self.open_dialog).pack(side='right', padx=6)
        self.btn_close = ttk.Button(head, text='✕  ' + t('ed.close'), command=self.close_chart)
        self.btn_close.pack(side='right', padx=(0, 6))
        W.tip(self.btn_close, t('ed.close_tip'))
        self.name_lbl = ttk.Label(head, text='', style='Muted.TLabel')
        self.name_lbl.pack(side='left', padx=(14, 0))

        self._build_topbar(page)
        self._build_bottombar(page)
        body = ttk.Frame(page)
        body.pack(fill='both', expand=True)
        side = card(body, padding=(14, 12))
        side.pack(side='right', fill='y', padx=(10, 0))
        self.side = side
        self.side_cv = tk.Canvas(side, bg=W.CARD, highlightthickness=0, width=1, height=1)
        self.side_sb = ttk.Scrollbar(side, orient='vertical', command=self.side_cv.yview)
        self.side_cv.configure(yscrollcommand=self.side_sb.set)
        inner = ttk.Frame(self.side_cv, style='Card.TFrame')
        self.side_inner = inner
        self.side_cv.create_window(0, 0, window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: self._side_fit())
        self.side_cv.bind('<Configure>', lambda e: self._side_fit())
        self.side_cv.pack(side='left', fill='y')
        self._build_toolbox(body)
        fc = card(body, padding=0)
        fc.pack(side='left', fill='both', expand=True)
        self.fc = fc
        self._build_pattern_dock(body)
        self.mini = tk.Canvas(fc, width=34, bg=CARD, highlightthickness=0, cursor='hand2')
        self.mini.pack(side='right', fill='y')
        self.cv = tk.Canvas(fc, bg=W.FIELD, highlightthickness=0, takefocus=True)
        self.cv.pack(side='left', fill='both', expand=True)
        self.start = ttk.Frame(fc, style='Card.TFrame', padding=24)

        cv = self.cv
        cv.bind('<Configure>', lambda e: self.redraw())
        cv.bind('<Map>', lambda e: self.app.after_idle(self.redraw))
        cv.bind('<Button-1>', self._press)
        cv.bind('<B1-Motion>', self._motion)
        cv.bind('<ButtonRelease-1>', self._release)
        cv.bind('<Button-3>', self._erase)
        cv.bind('<B3-Motion>', self._erase)
        cv.bind('<ButtonRelease-3>', self._erase_end)
        cv.bind('<Motion>', self._hover)
        cv.bind('<Leave>', lambda e: (setattr(self, 'hover', None), self._draw_hover()))
        cv.bind('<MouseWheel>', self._wheel)
        cv.bind('<Button-4>', lambda e: self._wheel(e, 1))
        cv.bind('<Button-5>', lambda e: self._wheel(e, -1))
        self.mini.bind('<Button-1>', self._mini_click)
        self.mini.bind('<B1-Motion>', self._mini_click)
        self.mini.bind('<Configure>', lambda e: self._draw_mini(force=True))

        self._build_side(inner)
        self._bind_side_wheel(side)

    def _build_side(self, side):
        ttk.Label(side, text=t('ed.sound').upper(), style='Card.H3.TLabel').pack(anchor='w', pady=(0, 4))
        self.v_ticks = tk.BooleanVar(value=self.st.ticks)
        ttk.Checkbutton(side, text=t('ed.ticks') + '  (F4)', variable=self.v_ticks, takefocus=False,
                        command=self._ticks_changed).pack(anchor='w')
        mrow = ttk.Frame(side, style='Card.TFrame')
        mrow.pack(fill='x', pady=(0, 10))
        ttk.Checkbutton(mrow, text=t('pl.metronome') + '  (F3)', variable=self.app.v_metro, takefocus=False,
                        command=self.app._metro_changed).pack(side='left')
        self.app.metro_sound_box(mrow).pack(side='left', padx=6)

        ttk.Label(side, text=t('ed.view').upper(), style='Card.H3.TLabel').pack(anchor='w')
        self.v_color = tk.StringVar(value=self.st.color)
        crow = ttk.Frame(side, style='Card.TFrame')
        crow.pack(anchor='w', pady=(4, 0))
        for val, key in (('snap', 'ed.color_snap'), ('column', 'ed.color_col')):
            ttk.Radiobutton(crow, text=t(key), value=val, variable=self.v_color, takefocus=False,
                            command=self._color_changed).pack(side='left', padx=(0, 10))
        crow.pack_configure(pady=(4, 4))
        self.v_gap = tk.IntVar(value=self.st.gap)
        self.v_vsp = tk.DoubleVar(value=self._pps_to_slider(self.st.pps))
        for label, var, lo, hi, cmd, tipkey in (
                (t('ed.sp_vert'), self.v_vsp, 0.0, 100.0, self._vsp_changed, 'ed.sp_vert_tip'),
                (t('ed.sp_cols'), self.v_gap, 0, 24, self._gap_changed, 'ed.sp_cols_tip')):
            srow = ttk.Frame(side, style='Card.TFrame')
            srow.pack(fill='x', pady=1)
            ttk.Label(srow, text=label, style='Card.Muted.TLabel', width=9).pack(side='left')
            sc = ttk.Scale(srow, from_=lo, to=hi, variable=var, orient='horizontal', length=int(150 * W.SCALE),
                           command=lambda v, f=cmd: f(), takefocus=False)
            sc.pack(side='left', padx=(4, 0))
            W.tip(sc, t(tipkey))
        self.v_bg = tk.BooleanVar(value=self.st.bg_on)
        self.v_dim = tk.DoubleVar(value=self.st.bg_dim * 100)
        brow = ttk.Frame(side, style='Card.TFrame')
        brow.pack(fill='x', pady=(4, 10))
        ttk.Checkbutton(brow, text=t('ed.bg'), variable=self.v_bg, takefocus=False, command=self._bg_changed).pack(
            side='left')
        sc = ttk.Scale(brow, from_=0, to=95, variable=self.v_dim, orient='horizontal', length=int(110 * W.SCALE),
                       command=lambda v: self._bg_changed(), takefocus=False)
        sc.pack(side='left', padx=(8, 0))
        W.tip(sc, t('ed.bg_dim_tip'))

        ttk.Label(side, text=t('ed.keys').upper(), style='Card.H3.TLabel').pack(anchor='w')
        self.keys_lbl = ttk.Label(side, text='', style='Card.TLabel', font=W.nf(W.MONO, W.sz(11)))
        self.keys_lbl.pack(anchor='w', pady=(4, 0))
        ttk.Label(side, text=t('ed.keys_hint'), style='Card.Faint.TLabel', wraplength=250,
                  justify='left').pack(anchor='w', pady=(2, 10))

        ttk.Label(side, text=t('ed.timing_head').upper(), style='Card.H3.TLabel').pack(anchor='w')
        self.red_lbl = ttk.Label(side, text='—', style='Card.TLabel', font=W.nf(W.MONO, W.sz(9)))
        self.red_lbl.pack(anchor='w', pady=(4, 2))
        trow = ttk.Frame(side, style='Card.TFrame')
        trow.pack(anchor='w', pady=2)
        ttk.Button(trow, text='+ (T)', width=6, takefocus=False, command=self.add_red).pack(side='left')
        ttk.Button(trow, text=t('ed.red_edit'), takefocus=False, command=self.edit_red_dialog).pack(
            side='left', padx=4)
        ttk.Button(trow, text=t('ed.find_bpm'), takefocus=False, command=self.find_bpm).pack(side='left')
        krow = ttk.Frame(side, style='Card.TFrame')
        krow.pack(anchor='w', pady=2)
        b = ttk.Button(krow, text='✦ ' + t('ed.kiai') + '  (Ctrl+I)', takefocus=False, command=self.toggle_kiai)
        b.pack(side='left')
        W.tip(b, t('ed.kiai_tip'))
        b = ttk.Button(krow, text='▮ ' + t('ed.bookmark') + '  (Ctrl+B)', takefocus=False, command=self.toggle_bookmark)
        b.pack(side='left', padx=4)
        W.tip(b, t('ed.bm_tip'))
        brow = ttk.Frame(side, style='Card.TFrame')
        brow.pack(anchor='w', pady=2)
        b = ttk.Button(brow, text='⇄ ' + t('ed.bm_kiai'), takefocus=False, command=self.kiai_from_bookmarks)
        b.pack(side='left')
        W.tip(b, t('ed.bm_kiai_tip'))
        self.kiai_lbl = ttk.Label(brow, text='', style='Card.Muted.TLabel')
        self.kiai_lbl.pack(side='left', padx=8)
        if not hasattr(self.st, 'follow'):
            self.st.follow = True
        self.v_follow = tk.BooleanVar(value=self.st.follow)
        ttk.Checkbutton(side, text=t('ed.follow'), variable=self.v_follow, takefocus=False,
                        command=lambda: setattr(self.st, 'follow', self.v_follow.get())).pack(anchor='w')
        ttk.Label(side, text=t('ed.timing_hint'), style='Card.Faint.TLabel', justify='left').pack(
            anchor='w', pady=(2, 10))

        ttk.Label(side, text=t('ed.stats').upper(), style='Card.H3.TLabel').pack(anchor='w')
        self.stats_lbl = ttk.Label(side, text='', style='Card.Muted.TLabel', justify='left')
        self.stats_lbl.pack(anchor='w', pady=(4, 0))

    def _build_topbar(self, page):
        top = card(page, padding=(8, 6))
        top.pack(fill='x', pady=(0, 8))
        zf = ttk.Frame(top, style='Card.TFrame')
        zf.pack(side='left')
        for txt, f, key in (('+', 0.5, 'ed.tl_zoom_in'), ('−', 2.0, 'ed.tl_zoom_out')):
            b = ttk.Button(zf, text=txt, width=3, takefocus=False, command=lambda f=f: self.tl_zoom(f))
            b.pack(pady=(0, 4) if txt == '+' else 0)
            W.tip(b, t(key))
        dv = ttk.Frame(top, style='Card.TFrame')
        dv.pack(side='right', padx=(14, 4))
        ttk.Label(dv, text=t('ed.divisor'), style='Card.TLabel', font=W.nf(W.FONT, W.sz(11), 'bold')).grid(
            row=0, column=0, columnspan=2, sticky='w')
        self.v_div = tk.DoubleVar(value=DIVISORS.index(self.st.div) if self.st.div in DIVISORS else 3)
        sc = ttk.Scale(dv, from_=0, to=len(DIVISORS) - 1, variable=self.v_div, orient='horizontal',
                       length=int(200 * W.SCALE), command=lambda v: self._div_scale(), takefocus=False)
        sc.grid(row=1, column=0, pady=(2, 0))
        W.tip(sc, t('ed.snap_hint'))
        self.div_lbl = ttk.Label(dv, text='1/4', style='Card.TLabel', font=W.nf(W.MONO, W.sz(15), 'bold'), width=5,
                                 anchor='e')
        self.div_lbl.grid(row=1, column=1, padx=(8, 0))
        self.tl = tk.Canvas(top, height=int(58 * W.SCALE), bg=W.FIELD, highlightthickness=0, cursor='hand2')
        self.tl.pack(side='left', fill='x', expand=True, padx=(8, 0))
        self.tl.bind('<Configure>', lambda e: self._draw_tl(force=True))
        self.tl.bind('<Button-1>', self._tl_click)
        self.tl.bind('<B1-Motion>', self._tl_click)
        self.tl.bind('<MouseWheel>', self._wheel)
        self.tl.bind('<Button-4>', lambda e: self._wheel(e, 1))
        self.tl.bind('<Button-5>', lambda e: self._wheel(e, -1))
        self._tl_drag = None

    def _build_bottombar(self, page):
        bot = card(page, padding=(10, 6))
        bot.pack(side='bottom', fill='x', pady=(8, 0))
        self.time_lbl = ttk.Label(bot, text='00:00:000', style='Time.TLabel')
        self.time_lbl.pack(side='left')
        self.pct_lbl = ttk.Label(bot, text='0,0%', style='Card.Muted.TLabel', width=7)
        self.pct_lbl.pack(side='left', padx=(10, 6))
        sp = ttk.Frame(bot, style='Card.TFrame')
        sp.pack(side='right')
        ttk.Label(sp, text=t('ed.rate'), style='Card.Muted.TLabel').pack(side='left', padx=(0, 6))
        self.speed_btns = {}
        for v in SPEEDS:
            b = ttk.Button(sp, text=v, width=5, takefocus=False, command=lambda v=v: self.app.v_speed.set(v))
            b.pack(side='left', padx=(0, 3))
            self.speed_btns[v] = b
        tr = ttk.Frame(bot, style='Card.TFrame')
        tr.pack(side='right', padx=(10, 14))
        self.play_btn = ttk.Button(tr, text='▶', width=3, style='Accent.TButton', takefocus=False,
                                   command=self.toggle_play)
        self.play_btn.pack(side='left')
        W.tip(self.play_btn, t('ed.play_tip') + '   ·   Space')
        b = ttk.Button(tr, text='⏸', width=3, takefocus=False, command=self.pause)
        b.pack(side='left', padx=3)
        W.tip(b, t('ed.pause_tip'))
        b = ttk.Button(tr, text='■', width=3, takefocus=False, command=self.stop)
        b.pack(side='left')
        W.tip(b, t('ed.stop_tip'))
        self.prog = tk.Canvas(bot, height=int(26 * W.SCALE), bg=W.CARD, highlightthickness=0, cursor='hand2')
        self.prog.pack(side='left', fill='x', expand=True, padx=(4, 0))
        self.prog.bind('<Configure>', lambda e: self._draw_prog(force=True))
        self.prog.bind('<Button-1>', self._prog_click)
        self.prog.bind('<B1-Motion>', self._prog_click)
        tid = self.app.v_speed.trace_add('write', lambda *a: self._update_speed())
        self.page.bind('<Destroy>', lambda e, tid=tid: e.widget is self.page and self._untrace(tid), add='+')
        self._update_speed()

    def _untrace(self, tid):
        try:
            self.app.v_speed.trace_remove('write', tid)
        except tk.TclError:
            pass

    def _update_speed(self):
        cur = self.app.v_speed.get()
        for v, b in self.speed_btns.items():
            try:
                b.configure(style='Accent.TButton' if v == cur else 'TButton')
            except tk.TclError:
                pass

    def _build_toolbox(self, body):
        box = card(body, padding=(8, 10))
        box.pack(side='left', fill='y', padx=(0, 10))
        ttk.Label(box, text=t('ed.tools').upper(), style='Card.H3.TLabel').pack(anchor='w', pady=(0, 6))
        self.tool_btns = {}
        for key, icon in (('select', '⬚'), ('note', '●'), ('hold', '▮')):
            b = ttk.Button(box, text=f'{icon}  ' + t('ed.tool_' + key), takefocus=False,
                           command=lambda k=key: self.set_tool(k))
            b.pack(fill='x', pady=2, ipady=4)
            W.tip(b, t('ed.tool_' + key + '_tip'))
            self.tool_btns[key] = b
        ttk.Separator(box).pack(fill='x', pady=10)
        ttk.Label(box, text=t('ed.hitsounds').upper(), style='Card.H3.TLabel').pack(anchor='w', pady=(0, 6))
        self.hs_btns = {}
        for key, bit in HS_BITS:
            b = ttk.Button(box, text=t('ed.hs_' + key), takefocus=False, command=lambda b_=bit: self.toggle_hs(b_))
            b.pack(fill='x', pady=2)
            W.tip(b, t('ed.hs_tip'))
            self.hs_btns[bit] = b
        ttk.Separator(box).pack(fill='x', pady=10)
        b = ttk.Button(box, text='▦  ' + t('ed.pat_btn') + '  F6', takefocus=False, command=self.toggle_pattern_panel)
        b.pack(fill='x', pady=2)
        W.tip(b, t('ed.pat_btn_tip'))
        self.ref_btn = ttk.Button(box, text='◫  ' + t('ed.ref_btn') + '  F7', takefocus=False,
                                  command=lambda: self.ref_menu(self.ref_btn))
        self.ref_btn.pack(fill='x', pady=2)
        W.tip(self.ref_btn, t('ed.ref_btn_tip'))
        ttk.Separator(box).pack(fill='x', pady=10)
        b = ttk.Button(box, text='ⓘ  ' + t('ms.btn') + '  F5', takefocus=False, command=self.song_setup)
        b.pack(fill='x', pady=2)
        W.tip(b, t('ms.btn_tip'))
        b = ttk.Button(box, text='⏱  ' + t('tp.btn') + '  F8', takefocus=False, command=self.timing_panel)
        b.pack(fill='x', pady=2)
        W.tip(b, t('tp.btn_tip'))
        self._update_tools()

    def set_tool(self, key):
        self.st.tool = key
        self._update_tools()
        self.cv.focus_set()

    def _update_tools(self):
        for k, b in self.tool_btns.items():
            b.configure(style='Accent.TButton' if k == self.st.tool else 'TButton')
        self._update_hs_buttons(force=True)

    def toggle_hs(self, bit):
        c = self.chart
        sel = sorted(self.st.sel)
        if c is not None and sel:
            on = not all(c.hitsound(n) & bit for n in sel)
            c.set_hitsound(sel, bit, on)
            name = dict((b_, k) for k, b_ in HS_BITS)[bit]
            self.app.notify(t('ed.hs_set' if on else 'ed.hs_unset', name=t('ed.hs_' + name), n=len(sel)), 'info')
            self.changed()
        else:
            self.st.hs_default ^= bit
            self._update_hs_buttons(force=True)

    def _update_hs_buttons(self, force=False):
        c = self.chart
        sel = self.st.sel
        key = (self.version, len(sel), self.st.hs_default)
        if not force and key == self._hs_key:
            return
        self._hs_key = key
        for bit, b in self.hs_btns.items():
            if c is not None and sel:
                on = all(c.hitsound(n) & bit for n in sel)
            else:
                on = bool(self.st.hs_default & bit)
            b.configure(style='Accent.TButton' if on else 'TButton')

    def _new_note_hs(self, n):
        c = self.chart
        if n is not None and self.st.hs_default and c is not None:
            c.extra[n] = (str(self.st.hs_default), '0:0:0:0:')

    def _div_scale(self):
        i = int(round(float(self.v_div.get())))
        i = max(0, min(len(DIVISORS) - 1, i))
        if abs(float(self.v_div.get()) - i) > 1e-6:
            self.v_div.set(i)
        if DIVISORS[i] != self.st.div:
            self.set_div(DIVISORS[i])

    def tl_zoom(self, f):
        spans = TL_SPANS
        cur = min(range(len(spans)), key=lambda k: abs(spans[k] - self.st.tl_span))
        cur = max(0, min(len(spans) - 1, cur + (-1 if f < 1 else 1)))
        self.st.tl_span = spans[cur]
        self._draw_tl(force=True)

    def _tl_x(self, ms, cur, w):
        return w / 2 + (ms - cur) / (self.st.tl_span * 1000.0) * w

    def _draw_tl(self, force=False):
        cv = self.tl
        c = self.chart
        try:
            w, h = cv.winfo_width(), cv.winfo_height()
        except tk.TclError:
            return
        if w <= 2:
            return
        import time as _time
        now = _time.perf_counter()
        if not force and self.playing() and now - self._tl_last < 0.033:
            return
        self._tl_last = now
        cv.delete('all')
        cv.configure(bg=W.FIELD)
        if c is None:
            cv.create_text(w / 2, h / 2, text=t('ed.tl_empty'), fill=W.FIELD_HINT, font=W.nf(W.FONT, W.sz(9)))
            return
        cur = self.now()
        span = self.st.tl_span * 1000.0
        a, b = cur - span / 2, cur + span / 2
        base = h - 6
        for k0, k1 in c.kiai_spans():
            if k1 < a or k0 > b:
                continue
            cv.create_rectangle(self._tl_x(max(k0, a), cur, w), 0, self._tl_x(min(k1, b), cur, w), 4, fill=KIAI,
                                width=0)
        for tm, kind in c.grid(a, b, self.st.div):
            x = self._tl_x(tm, cur, w)
            if kind == 'measure':
                cv.create_line(x, base - 30, x, base, fill='#ffffff', width=2)
            else:
                ln = 18 if kind == 1 else 12 if kind in (2, 3) else 8
                cv.create_line(x, base - ln, x, base, fill=LINE_COLORS.get(kind, W.COL_LINE))
        cv.create_line(0, base, w, base, fill=W.FIELD_TICK)
        for r in c.reds:
            if a <= r.time <= b:
                x = self._tl_x(r.time, cur, w)
                cv.create_line(x, 0, x, h, fill='#ff4d4d', width=2)
        for bm in c.bookmarks:
            if a <= bm <= b:
                x = self._tl_x(bm, cur, w)
                cv.create_line(x, 0, x, h, fill=BOOKMARK, width=2)
        ccols = column_colors(c.keys)
        rad = max(3, min(6, int((base - 34) / max(1, c.keys) / 2)))
        top = 8
        rowh = (base - 34 - top) / max(1, c.keys - 1) if c.keys > 1 else 0
        for tm, col, end in c.visible(a, b):
            y = top + col * rowh + rad
            x = self._tl_x(tm, cur, w)
            colour = QUANT_COLORS.get(c.quant(tm), QUANT_COLORS[0]) if self.st.color == 'snap' else ccols[col]
            if end > tm:
                cv.create_line(x, y, self._tl_x(min(end, b), cur, w), y, fill=_blend(colour, W.FIELD, 0.5), width=rad)
            cv.create_oval(x - rad, y - rad, x + rad, y + rad, fill=colour, outline='')
        cv.create_line(w / 2, 0, w / 2, h, fill='#ffffff', width=2)
        cv.create_text(6, 4, text=f'{self.st.tl_span:g}s', anchor='nw', fill=W.FIELD_HINT, font=W.nf(W.FONT, W.sz(8)))

    def _tl_click(self, e):
        c = self.chart
        if c is None:
            return
        w = max(1, self.tl.winfo_width())
        cur = self.now()
        ms = cur + (e.x - w / 2) / w * self.st.tl_span * 1000.0
        if self.playing():
            self.app.player.seek(max(0.0, ms / 1000.0))
            return
        self.set_cursor(c.snap(ms, self.st.div))

    def _song_ms(self):
        c = self.chart
        if c is None:
            return 1.0
        if self.app.editor_ready():
            return max(1.0, self.app.player.duration * 1000.0)
        return max(1.0, max([n[2] for n in c.notes] + [c.reds[-1].time + 10000]))

    def _draw_prog(self, force=False):
        cv = self.prog
        c = self.chart
        try:
            w, h = cv.winfo_width(), cv.winfo_height()
        except tk.TclError:
            return
        if w <= 2:
            return
        dur = self._song_ms()
        key = None if c is None else (w, h, dur, id(c), self.version)
        if force or key != self._prog_key:
            self._prog_key = key
            cv.delete('all')
            cv.configure(bg=W.CARD)
            y = h / 2
            cv.create_line(4, y, w - 4, y, fill=W.BORDER, width=2)
            if c is not None:
                X = lambda ms: 4 + (w - 8) * max(0.0, min(1.0, ms / dur))
                for k0, k1 in c.kiai_spans(end=dur):
                    cv.create_rectangle(X(k0), y - 3, X(k1), y + 3, fill=KIAI, width=0)
                for r in c.reds:
                    cv.create_line(X(r.time), y - 7, X(r.time), y + 7, fill='#ff4d4d')
                for bm in c.bookmarks:
                    cv.create_line(X(bm), 2, X(bm), h - 2, fill=BOOKMARK, width=2)
            cv.create_line(0, 0, 0, h, fill='#ffffff', width=3, tags='head')
        if c is None:
            return
        x = 4 + (w - 8) * max(0.0, min(1.0, self.now() / dur))
        cv.coords('head', x, 1, x, h - 1)

    def _prog_click(self, e):
        c = self.chart
        if c is None:
            return
        w = max(10, self.prog.winfo_width())
        ms = max(0.0, min(1.0, (e.x - 4) / (w - 8))) * self._song_ms()
        if self.playing():
            self.app.player.seek(ms / 1000.0)
            return
        self.set_cursor(c.snap(ms, self.st.div))

    def pause(self):
        if self.playing():
            self.toggle_play()

    def stop(self):
        if self.chart is None:
            return
        if self.playing():
            self.toggle_play()
        self.set_cursor(0.0)

    def _bg_changed(self):
        self.st.bg_on = bool(self.v_bg.get())
        self.st.bg_dim = max(0.0, min(0.95, float(self.v_dim.get()) / 100.0))
        self.version += 1
        try:
            self.app.db.set('ed_bg', self.st.bg_on)
            self.app.db.set('ed_bg_dim', round(self.st.bg_dim, 2))
        except Exception:
            pass
        self.redraw()

    def _bg_image(self, w, h):
        c = self.chart
        if c is None or not self.st.bg_on:
            return None
        path = c.background()
        if not path:
            return None
        key = (path, w, h, round(self.st.bg_dim, 2))
        if self._bg_cache[0] == key:
            return self._bg_cache[1]
        img = None
        try:
            from PIL import Image, ImageTk
            im = Image.open(path).convert('RGB')
            sc = max(w / im.width, h / im.height)
            im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BILINEAR)
            left, top = (im.width - w) // 2, (im.height - h) // 2
            im = im.crop((left, top, left + w, top + h))
            im = Image.blend(im, Image.new('RGB', im.size, (0, 0, 0)), self.st.bg_dim)
            img = ImageTk.PhotoImage(im, master=self.cv)
        except Exception:
            img = None
        self._bg_cache = (key, img)
        return img

    def _side_fit(self):
        inner, cv = self.side_inner, self.side_cv
        w, h = inner.winfo_reqwidth(), inner.winfo_reqheight()
        cv.configure(scrollregion=(0, 0, w, h), width=w)
        need = h > cv.winfo_height() + 2
        if need and not self.side_sb.winfo_ismapped():
            self.side_sb.pack(side='right', fill='y', padx=(6, 0))
        elif not need and self.side_sb.winfo_ismapped():
            self.side_sb.pack_forget()
            cv.yview_moveto(0)

    def _bind_side_wheel(self, w):
        if not isinstance(w, ttk.Combobox):
            w.bind('<MouseWheel>', self._side_wheel, add='+')
            w.bind('<Button-4>', lambda e: self._side_wheel(e, 1), add='+')
            w.bind('<Button-5>', lambda e: self._side_wheel(e, -1), add='+')
        for ch in w.winfo_children():
            self._bind_side_wheel(ch)

    def _side_wheel(self, e, direction=None):
        if not self.side_sb.winfo_ismapped():
            return None
        if direction is None:
            direction = 1 if e.delta > 0 else -1
        self.side_cv.yview_scroll(-2 * direction, 'units')
        return 'break'

    def _build_pattern_dock(self, body):
        dock = card(body, padding=(12, 10))
        self.pat_dock = dock
        head = ttk.Frame(dock, style='Card.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text=t('ed.pat_title').upper(), style='Card.H3.TLabel').pack(side='left')
        b = ttk.Button(head, text='✕', width=3, takefocus=False, command=self.toggle_pattern_panel)
        b.pack(side='right')
        W.tip(b, t('ed.pat_close') + '   ·   F6')
        self.pat_names = {PT.PATTERNS[k][3][0]: k for k in PT.pattern_keys()}
        self.v_pat = tk.StringVar()
        cb = ttk.Combobox(dock, textvariable=self.v_pat, values=list(self.pat_names), state='readonly',
                          width=20, takefocus=False)
        cb.pack(fill='x', pady=(6, 6))
        cb.bind('<<ComboboxSelected>>', lambda e: self.show_pattern(self.pat_names.get(self.v_pat.get()), go=False))
        pw, ph = int(190 * W.SCALE), int(300 * W.SCALE)
        self.pat_cv = tk.Canvas(dock, width=pw, height=ph, bg=W.CARD, highlightthickness=0)
        self.pat_cv.pack()
        self.pat_desc = ttk.Label(dock, text='', style='Card.Muted.TLabel', wraplength=pw, justify='left')
        self.pat_desc.pack(anchor='w', pady=(6, 6))
        nrow = ttk.Frame(dock, style='Card.TFrame')
        nrow.pack(fill='x')
        ttk.Button(nrow, text='◀', width=3, takefocus=False, command=lambda: self.step_pattern(-1)).pack(side='left')
        ttk.Button(nrow, text='▶', width=3, takefocus=False, command=lambda: self.step_pattern(1)).pack(
            side='left', padx=4)
        b = ttk.Button(nrow, text=t('ed.pat_copy'), takefocus=False, command=self.copy_pattern)
        b.pack(side='left', padx=(4, 0))
        W.tip(b, t('ed.pat_copy_tip'))
        b = ttk.Button(dock, text=t('ed.pat_insert'), style='Accent.TButton', takefocus=False,
                       command=lambda: self.copy_pattern(insert=True))
        b.pack(fill='x', pady=(6, 0))
        W.tip(b, t('ed.pat_insert_tip'))
        ttk.Label(dock, text=t('ed.pat_hint'), style='Card.Faint.TLabel', wraplength=pw, justify='left').pack(
            anchor='w', pady=(8, 0))
        if self.st.pat_open:
            dock.pack(side='left', fill='y', padx=(0, 12), before=self.fc)
            self._draw_pattern()

    def toggle_pattern_panel(self):
        self.st.pat_open = not self.st.pat_open
        if self.st.pat_open:
            if self.st.pat is None:
                self.st.pat = PT.pattern_keys()[0]
            self.pat_dock.pack(side='left', fill='y', padx=(0, 12), before=self.fc)
            self._draw_pattern()
        else:
            self.pat_dock.pack_forget()
        self.redraw()

    def show_pattern(self, key, go=True):
        if key not in PT.PATTERNS:
            return
        self.st.pat = key
        if not self.st.pat_open:
            self.toggle_pattern_panel()
        else:
            self._draw_pattern()
        if go and self.chart is not None:
            self.cv.focus_set()

    def step_pattern(self, d):
        keys = PT.pattern_keys()
        i = keys.index(self.st.pat) if self.st.pat in keys else 0
        self.show_pattern(keys[(i + d) % len(keys)], go=False)

    def _draw_pattern(self):
        key = self.st.pat if self.st.pat in PT.PATTERNS else PT.pattern_keys()[0]
        self.st.pat = key
        cat, hue, rows, names = PT.PATTERNS[key]
        self.v_pat.set(names[0])
        self.pat_desc.configure(text=PT.pattern_desc(key))
        cv = self.pat_cv
        cv.delete('all')
        cv.configure(bg=W.CARD)
        w, h = int(cv.cget('width')), int(cv.cget('height'))
        col = PT.HUES[hue]
        cv.create_rectangle(0, 0, w - 1, h - 1, fill=theme.blend(W.CARD, col, 0.10), outline=theme.blend(W.CARD, col, 0.4))
        PT.draw_field(cv, 8, 8, w - 16, h - 16, rows, min_rows=10, max_nh=10.0)

    def copy_pattern(self, insert=False):
        c = self.chart
        if c is None or self.st.pat not in PT.PATTERNS:
            self.app.notify(t('ed.pat_need_chart'), 'info')
            return
        r, _ = c.red_at(self.st.cursor)
        step = r.beat_length / max(1, self.st.div)
        notes, cropped = PT.pattern_notes(self.st.pat, c.keys, step)
        self.st.clip = notes
        name = PT.PATTERNS[self.st.pat][3][0]
        if insert:
            self.paste()
            self.app.notify(t('ed.pat_inserted', name=name, n=len(notes), d=self.st.div), 'ok')
        else:
            self.app.notify(t('ed.pat_copied', name=name, n=len(notes), d=self.st.div), 'ok')
        if cropped:
            self.app.notify(t('ed.pat_wide'), 'warn')

    def ref_menu(self, widget=None):
        m = tk.Menu(self.app, tearoff=0)
        c = self.chart
        audio = self.app.current or (c.audio_path if c else None)
        cur = os.path.normcase(os.path.abspath(c.path)) if c is not None and c.path else None
        maps = [(p, lb) for p, lb in (self.song_maps(audio) if audio else [])
                if os.path.normcase(os.path.abspath(p)) != cur]
        for p, lb in maps:
            m.add_command(label=lb, command=lambda p=p: self.set_ref(p))
        if maps:
            m.add_separator()
        m.add_command(label=t('ed.ref_other'), command=self._ref_file)
        if self.st.ref is not None:
            m.add_command(label=t('ed.ref_hide') if self.st.ref_on else t('ed.ref_show'), command=self.toggle_ref)
            m.add_command(label=t('ed.ref_remove'), command=lambda: self.set_ref(None))
        w = widget or self.cv
        try:
            m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())
        finally:
            m.grab_release()

    def _ref_file(self):
        start = os.path.dirname(self.app.current) if self.app.current else self.app.v_songs.get()
        p = filedialog.askopenfilename(parent=self.app, initialdir=start if os.path.isdir(start or '') else None,
                                       filetypes=[('osu! beatmap', ' '.join(PU.patterns(['.osu']))), (t('an.all'), '*')])
        if p:
            self.set_ref(p)

    def set_ref(self, path):
        if path is None:
            self.st.ref, self.st.ref_on = None, False
            self.version += 1
            self.redraw()
            return
        try:
            r = Chart.load(path)
        except (OSError, ValueError) as ex:
            self.app.notify(t('ed.cant_open', e=ex), 'error')
            return
        if r.mode != 3:
            self.app.notify(t('ed.not_mania'), 'error')
            return
        self.st.ref, self.st.ref_on = r, True
        self.version += 1
        self.redraw()
        self.app.notify(t('ed.ref_loaded', n=r.display, k=r.keys), 'ok')
        c = self.chart
        ra, ca = r.audio_path, (c.audio_path if c is not None else None)
        if ra and ca and os.path.normcase(os.path.abspath(ra)) != os.path.normcase(os.path.abspath(ca)):
            self.app.notify(t('ed.ref_other_song'), 'warn')

    def toggle_ref(self):
        if self.st.ref is None:
            self.ref_menu(self.ref_btn)
            return
        self.st.ref_on = not self.st.ref_on
        self.version += 1
        self.redraw()

    @staticmethod
    def _pps_to_slider(pps):
        return (math.log(pps) - math.log(PPS_MIN)) / (math.log(PPS_MAX) - math.log(PPS_MIN)) * 100.0

    @staticmethod
    def _slider_to_pps(v):
        return math.exp(math.log(PPS_MIN) + v / 100.0 * (math.log(PPS_MAX) - math.log(PPS_MIN)))

    def _vsp_changed(self):
        pps = self._slider_to_pps(self.v_vsp.get())
        if abs(pps - self.st.pps) < 0.5:
            return
        self.st.pps = pps
        self._save_view()
        self.redraw()

    def _gap_changed(self):
        g = int(round(float(self.v_gap.get())))
        if g == self.st.gap:
            return
        self.st.gap = g
        self.version += 1
        self._save_view()
        self.redraw()

    def _save_view(self):
        if getattr(self, '_view_job', None) is not None:
            try:
                self.app.after_cancel(self._view_job)
            except tk.TclError:
                pass

        def save():
            self._view_job = None
            try:
                self.app.db.set('ed_gap', int(self.st.gap))
                self.app.db.set('ed_pps', round(float(self.st.pps), 1))
            except Exception:
                pass
        self._view_job = self.app.after(600, save)

    def toggle_bookmark(self):
        c = self.chart
        if c is None:
            return
        tm = c.snap(self.now(), self.st.div)
        on = c.toggle_bookmark(tm)
        self.app.notify(t('ed.bm_added' if on else 'ed.bm_removed', a=fmt_ms(tm), n=len(c.bookmarks)), 'info')
        self.changed()

    def delete_bookmark(self):
        c = self.chart
        if c is None:
            return
        cur = self.now()
        r, _ = c.red_at(cur)
        near = [b for b in c.bookmarks if abs(b - cur) <= r.beat_length]
        if not near:
            self.app.notify(t('ed.bm_none'), 'info')
            return
        b = min(near, key=lambda x: abs(x - cur))
        c.toggle_bookmark(b)
        self.app.notify(t('ed.bm_removed', a=fmt_ms(b), n=len(c.bookmarks)), 'info')
        self.changed()

    def kiai_from_bookmarks(self):
        c = self.chart
        if c is None:
            return
        if len(c.bookmarks) < 2:
            self.app.notify(t('ed.bm_kiai_few'), 'info')
            return
        pairs = c.kiai_from_bookmarks()
        txt = ', '.join(f'{fmt_ms(a)[:5]}–{fmt_ms(b)[:5]}' for a, b in pairs[:4]) + (' …' if len(pairs) > 4 else '')
        self.app.notify(t('ed.bm_kiai_done', n=len(pairs), s=txt), 'ok')
        if len(c.bookmarks) % 2:
            self.app.notify(t('ed.bm_kiai_odd', a=fmt_ms(c.bookmarks[-1])), 'warn')
        self.changed()

    def refresh_all(self):
        self.version += 1
        c = self.chart
        if c is None:
            self.red_lbl.configure(text='—')
            self.kiai_lbl.configure(text='')
            self.cv.pack_forget()
            self.mini.pack_forget()
            self._build_start()
            self.start.pack(fill='both', expand=True)
        else:
            self.start.pack_forget()
            self.mini.pack(side='right', fill='y')
            self.cv.pack(side='left', fill='both', expand=True)
        state = 'normal' if c is not None else 'disabled'
        self.btn_save.configure(state=state)
        self.btn_close.configure(state=state)
        self.btn_osz.configure(state=state if c is not None and c.path else 'disabled')
        self._update_name()
        self._update_div()
        self._update_keys()
        self._update_stats()
        self.mini_cache = None
        self._sync_ticks()
        self.redraw()
        self._draw_tl(force=True)
        self._draw_prog(force=True)
        if c is None:
            self.time_lbl.configure(text='00:00:000')
            self.pct_lbl.configure(text='')

    def _build_start(self):
        for w in self.start.winfo_children():
            w.destroy()
        box = self.start
        ttk.Label(box, text=t('ed.start_title'), style='Card.H2.TLabel').pack(anchor='w')
        ttk.Label(box, text=t('ed.start_desc'), style='Card.Muted.TLabel', wraplength=620,
                  justify='left').pack(anchor='w', pady=(4, 16))
        f = self.app.current
        maps = self.song_maps(f) if f else []
        if f:
            ttk.Label(box, text=W.display_name(f), style='Card.TLabel', font=W.nf(W.FONT, W.sz(11), 'bold')).pack(anchor='w')
        if maps:
            ttk.Label(box, text=t('ed.existing').upper(), style='Card.H3.TLabel').pack(anchor='w', pady=(10, 4))
            for path, label in maps[:12]:
                ttk.Button(box, text='✎  ' + label, command=lambda p=path: self.open_chart(p)).pack(
                    anchor='w', pady=2)
        row = ttk.Frame(box, style='Card.TFrame')
        row.pack(anchor='w', pady=(16, 0))
        ttk.Button(row, text='+  ' + t('ed.new'), style='Accent.TButton', command=self.new_dialog,
                   state='normal' if f else 'disabled').pack(side='left')
        ttk.Button(row, text=t('ed.open'), command=self.open_dialog).pack(side='left', padx=8)
        if not f:
            ttk.Label(box, text=t('ed.no_song'), style='Card.Faint.TLabel').pack(anchor='w', pady=(10, 0))

    def song_maps(self, audio):
        folder = os.path.dirname(audio)
        out = []
        try:
            names = sorted(n for n in os.listdir(folder) if n.lower().endswith('.osu'))
        except OSError:
            return out
        for n in names:
            p = os.path.join(folder, n)
            try:
                c = Chart.load(p, header_only=True)
            except (OSError, ValueError):
                continue
            ap = c.audio_path
            if c.mode != 3 or not ap or os.path.normcase(os.path.abspath(ap)) != os.path.normcase(
                    os.path.abspath(audio)):
                continue
            out.append((p, f'[{c.version}]  {c.keys}K  ·  {c.count} ' + t('ed.notes_word')))
        return out

    def confirm_discard(self):
        c = self.chart
        if c is None or not c.dirty:
            return True
        r = messagebox.askyesnocancel(t('ed.unsaved_title'), t('ed.unsaved', n=c.display), parent=self.app)
        if r is None:
            return False
        if r:
            return self.save()
        return True

    def close_chart(self):
        if self.chart is None:
            return
        if not self.confirm_discard():
            return
        name = self.chart.display
        self.app.player.pause()
        self.app.player.set_note_ticks(None)
        self.st.chart = None
        self.st.sel = set()
        self.drag = None
        self.refresh_all()
        self.app._sync_grid()
        self.app.notify(t('ed.closed', n=name), 'info')

    def kiai_end(self):
        c = self.chart
        if self.app.editor_ready():
            return self.app.player.duration * 1000.0
        return max([n[2] for n in c.notes] + [c.reds[-1].time + 10000])

    def toggle_kiai(self):
        c = self.chart
        if c is None:
            return
        sel = self.st.sel
        if sel:
            t0 = min(n[0] for n in sel)
            t1 = max(max(n[0], n[2]) for n in sel)
            if t1 - t0 < 1:
                t1 = c.step(t0, 1)
            on = c.kiai_range(t0, t1)
            self.app.notify(t('ed.kiai_on_range' if on else 'ed.kiai_off_range', a=fmt_ms(t0), b=fmt_ms(t1)), 'info')
        elif c.bookmark_span(self.now()) is not None:
            t0, t1 = c.bookmark_span(self.now())
            on = c.kiai_range(t0, t1)
            self.app.notify(t('ed.kiai_on_range' if on else 'ed.kiai_off_range', a=fmt_ms(t0), b=fmt_ms(t1)), 'info')
        else:
            tm = c.snap(self.st.cursor, self.st.div)
            on = c.toggle_kiai(tm)
            self.app.notify(t('ed.kiai_start' if on else 'ed.kiai_end', a=fmt_ms(tm)), 'info')
        self.changed()

    def open_dialog(self):
        if not self.confirm_discard():
            return
        start = os.path.dirname(self.app.current) if self.app.current else self.app.v_songs.get()
        p = filedialog.askopenfilename(parent=self.app, initialdir=start if os.path.isdir(start or '') else None,
                                       filetypes=[('osu! beatmap', ' '.join(PU.patterns(['.osu']))), (t('an.all'), '*')])
        if p:
            self.open_chart(p)

    def open_chart(self, path):
        if self.chart is not None and self.chart.path != path and not self.confirm_discard():
            return
        try:
            c = Chart.load(path)
        except (OSError, ValueError) as ex:
            self.app.notify(t('ed.cant_open', e=ex), 'error')
            return
        if c.mode != 3:
            self.app.notify(t('ed.not_mania'), 'error')
            return
        ap = c.audio_path
        if not ap or not os.path.exists(ap):
            self.app.notify(t('ed.no_audio', a=c.meta.get('AudioFilename', '?')), 'error')
            return
        self.set_chart(c, ap)

    def set_chart(self, c, audio):
        self.st.chart = c
        self.st.sel = set()
        self.st.cursor = max(0.0, c.reds[0].time if c.notes == [] else c.notes[0][0] - 500)
        self.app.editor_audio(audio)
        self.refresh_all()
        self.cv.focus_set()

    def new_dialog(self):
        f = self.app.current
        if not f:
            self.app.notify(t('ed.no_song'), 'error')
            return
        if not self.confirm_discard():
            return
        NewChartDialog(self.app, self, f)

    def create_chart(self, audio, meta, keys, timing_src):
        folder = os.path.dirname(audio)
        maps = self.song_maps(audio)
        tmpl = template_from(maps[0][0]) if maps else None
        if timing_src and timing_src != 'detected':
            tps = Chart.load(timing_src).tps
        else:
            res = self.app.results.get(audio)
            if res is None or not res.segments:
                self.app.notify(t('ed.no_analysis'), 'error')
                return False
            tps = red_lines_from_segments(res.segments)
        c = Chart.new(keys, meta, tps, tmpl)
        c.meta['_folder'] = folder
        target = c.filename_for(folder)
        if os.path.exists(target):
            if not messagebox.askyesno(t('ed.exists_title'), t('ed.exists', p=os.path.basename(target)),
                                       parent=self.app):
                return False
        c.path = target
        c.backed_up = True
        try:
            c.save(target)
        except OSError as ex:
            self.app.notify(t('ed.cant_save', e=ex), 'error')
            return False
        self.set_chart(c, audio)
        self.app.notify(t('ed.created', p=os.path.basename(target)), 'ok')
        return True

    def save(self):
        c = self.chart
        if c is None:
            return False
        try:
            c.save()
        except OSError as ex:
            self.app.notify(t('ed.cant_save', e=ex), 'error')
            return False
        self._update_name()
        self.btn_osz.configure(state='normal')
        others = c.sync_set_meta() if c.sync_set else []
        if others:
            self.app.notify(t('ed.saved_set', p=os.path.basename(c.path), n=len(others)), 'ok')
        else:
            self.app.notify(t('ed.saved', p=os.path.basename(c.path)), 'ok')
        return True

    def export(self):
        c = self.chart
        if c is None or not c.path:
            return
        if c.dirty and not self.save():
            return
        folder = os.path.dirname(c.path)
        name = f"{c.meta.get('Artist', '')} - {c.meta.get('Title', '')}".strip(' -') or 'beatmap'
        out = filedialog.asksaveasfilename(parent=self.app, defaultextension='.osz', initialfile=name + '.osz',
                                           initialdir=os.path.dirname(folder),
                                           filetypes=[('osu! beatmap', '*.osz')])
        if not out:
            return
        try:
            files = export_osz(folder, out)
        except OSError as ex:
            self.app.notify(t('ed.cant_save', e=ex), 'error')
            return
        self.app.notify(t('ed.exported', n=len(files), p=os.path.basename(out)), 'ok')

    def _update_name(self):
        c = self.chart
        if c is None:
            self.name_lbl.configure(text='')
            return
        self.name_lbl.configure(text=('● ' if c.dirty else '') + f'{c.display}  ·  {c.keys}K')

    def set_div(self, d):
        self.st.div = d
        self._update_div()
        self.redraw()

    def _update_div(self):
        d = self.st.div
        self.div_lbl.configure(text=f'1/{d}')
        if d in DIVISORS and int(round(float(self.v_div.get()))) != DIVISORS.index(d):
            self.v_div.set(DIVISORS.index(d))

    def step_div(self, n):
        i = DIVISORS.index(self.st.div) if self.st.div in DIVISORS else 3
        self.set_div(DIVISORS[max(0, min(len(DIVISORS) - 1, i + n))])

    def key_columns(self):
        c = self.chart
        if c is None:
            return {}
        out = {}
        for i, k in enumerate(NUMBER_KEYS[:c.keys]):
            out[k] = i
        for i, k in enumerate(LAYOUTS.get(c.keys, '').split()):
            out[k] = i
            if k == 'semicolon':
                out['ntilde'] = i
        return out

    def _update_keys(self):
        c = self.chart
        if c is None:
            self.keys_lbl.configure(text='—')
            return
        names = {'semicolon': 'Ñ'}
        lay = ' '.join(names.get(k, k.upper()) for k in LAYOUTS.get(c.keys, '').split())
        self.keys_lbl.configure(text=f'{lay}   ·   1–{c.keys if c.keys < 10 else 0}')

    def _update_stats(self):
        c = self.chart
        if c is None:
            self.stats_lbl.configure(text='—')
            return
        s = c.stats()
        self.stats_lbl.configure(text=t('ed.stats_text', n=s['notes'], h=s['holds'], nps=f"{s['nps']:.1f}",
                                         peak=f"{s['peak']:.0f}", d=fmt_ms(s['length'] * 1000)[:5],
                                         r=len(c.reds)))

    def _ticks_changed(self):
        self.st.ticks = self.v_ticks.get()
        self._sync_ticks()

    def toggle_ticks(self):
        self.v_ticks.set(not self.v_ticks.get())
        self._ticks_changed()

    def _color_changed(self):
        self.st.color = self.v_color.get()
        self.redraw()

    def _sync_ticks(self):
        c = self.chart
        p = self.app.player
        if c is None or self.app.page != 'editor':
            p.set_note_ticks(None)
            return
        p.set_note_ticks(sorted({n[0] for n in c.notes}) if self.st.ticks else None)
        if self.app.editor_ready():
            dur = p.duration
            segs = []
            for i, r in enumerate(c.reds):
                end = c.reds[i + 1].time / 1000 if i + 1 < len(c.reds) else dur
                segs.append(_Seg(max(0.0, r.time / 1000), end, r.bpm, r.meter))
            p.set_grid(segs)

    def changed(self):
        self.version += 1
        c = self.chart
        self.st.sel = {n for n in self.st.sel if n in set(c.notes)} if self.st.sel else set()
        self._update_name()
        self._update_stats()
        self.mini_cache = None
        self._sync_ticks()
        self.redraw()
        win = getattr(self, 'timing_win', None)
        if win is not None:
            try:
                win.refresh()
            except tk.TclError:
                self.timing_win = None

    def song_setup(self):
        if self.chart is None:
            self.app.notify(t('ed.no_chart'), 'info')
            return
        SongSetupDialog(self.app, self)

    def timing_panel(self):
        if self.chart is None:
            self.app.notify(t('ed.no_chart'), 'info')
            return
        win = getattr(self, 'timing_win', None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_set()
                return
        except tk.TclError:
            pass
        self.timing_win = TimingPanel(self.app, self)

    def playing(self):
        return self.app.player.playing and self.app.editor_ready()

    def now(self):
        if self.playing():
            return self.app.player.time * 1000.0
        return self.st.cursor

    def set_cursor(self, ms, seek=True):
        dur = self.app.player.duration * 1000 if self.app.editor_ready() else None
        ms = max(0.0, ms if dur is None else min(ms, dur))
        self.st.cursor = ms
        if seek and self.app.editor_ready():
            self.app.player.seek(ms / 1000.0)
        self.redraw()

    def toggle_play(self):
        if not self.app.editor_ready() or self.chart is None:
            return
        p = self.app.player
        if p.playing:
            p.pause()
            self.st.cursor = p.time * 1000.0
        else:
            self._sync_ticks()
            p.seek(self.st.cursor / 1000.0)
            p.play()
            self._loop()
        self.play_btn.configure(text='⏸' if p.playing else '▶')
        self.redraw()

    def on_show(self):
        self._sync_ticks()
        if self.chart is not None:
            self.cv.focus_set()
        else:
            self.refresh_all()
        self.redraw()

    def on_hide(self):
        self.app.player.set_note_ticks(None)
        self.app._sync_grid()

    def _loop(self):
        if self.loop_job is not None:
            try:
                self.app.after_cancel(self.loop_job)
            except tk.TclError:
                pass
            self.loop_job = None
        if self.app.page != 'editor' or not self.cv.winfo_exists():
            return
        p = self.app.player
        self.redraw_now()
        if p.playing:
            self.loop_job = self.app.after(15, self._loop)
        else:
            self.st.cursor = p.time * 1000.0 if self.app.editor_ready() else self.st.cursor
            self.play_btn.configure(text='▶')
            self.redraw_now()

    def geom(self):
        w, h = max(200, self.cv.winfo_width()), max(200, self.cv.winfo_height())
        keys = self.chart.keys if self.chart else 4
        gap = self.st.gap
        ref = self.st.ref if self.st.ref_on else None
        if ref is None:
            colw = int(max(26, min(78, (w - 300) / keys))) + gap
            fw = colw * keys
            x0 = (w - fw) // 2 + 30
            self._ref_geom = None
            self._xl, self._wave = None, True
        else:
            rk = ref.keys
            rcolw = int(max(18, min(44, (w - 480) / (keys + rk) * 0.7)))
            rw = rcolw * rk
            colw = int(max(22, min(78, (w - 480 - rw) / keys))) + gap
            fw = colw * keys
            self._wave = w >= 165 + rw + 14 + fw + 140
            left = 165 if self._wave else 92
            rx0 = max(left, (w - (rw + 14 + fw)) // 2 + 20) if self._wave else left
            x0 = rx0 + rw + 14
            self._ref_geom = (rx0, rcolw)
            self._xl = rx0
        hit = h - HIT_FROM_BOTTOM
        return w, h, keys, colw, x0, hit

    def y_of(self, ms, cur, hit):
        return hit - (ms - cur) / 1000.0 * self.st.pps

    def t_of(self, y, cur, hit):
        return cur + (hit - y) / self.st.pps * 1000.0

    def col_of(self, x):
        w, h, keys, colw, x0, hit = self.geom()
        c = int((x - x0) // colw)
        return c if 0 <= c < keys else None

    def redraw(self):
        if self._pending is None:
            self._pending = self.app.after_idle(self._redraw_idle)

    def _redraw_idle(self):
        self._pending = None
        try:
            self.redraw_now()
        except tk.TclError:
            pass

    def redraw_now(self):
        if self._pending is not None:
            self.app.after_cancel(self._pending)
            self._pending = None
        cv = self.cv
        if self.chart is None or cv.winfo_manager() != 'pack' or cv.winfo_width() <= 1:
            return
        c = self.chart
        w, h, keys, colw, x0, hit = self.geom()
        cur = self.now()
        playing = self.playing()
        key = (self.version, self.timing_hover, w, h, self.st.pps, self.st.div, self.st.color, len(self.st.sel),
               self.app.editor_ready(), self.st.gap, id(self.st.ref), self.st.ref_on)
        d = self._drawn
        if playing and self.drag is None and d is not None and d['key'] == key:
            if self.t_of(-NOTE_H, cur, hit) <= d['hi'] and self.t_of(h + NOTE_H, cur, hit) >= d['lo']:
                cv.move('scroll', 0, (cur - d['cur']) / 1000.0 * self.st.pps)
                d['cur'] = cur
                self._fixed_labels(c, cur)
                self._set_time(cur)
                self._draw_mini()
                return
        cv.delete('all')
        bg = self._bg_image(w, h)
        if bg is not None:
            cv.create_image(0, 0, image=bg, anchor='nw')
        ahead = h * 1.2 / self.st.pps * 1000 if playing else 0.0
        t_top, t_bot = self.t_of(-NOTE_H, cur, hit) + ahead, self.t_of(h + NOTE_H, cur, hit)
        self._drawn = {'key': key, 'cur': cur, 'lo': t_bot, 'hi': t_top}
        x1 = x0 + keys * colw
        sc = ('scroll',)
        g2 = self.st.gap / 2
        for k in range(keys):
            cv.create_rectangle(x0 + k * colw + g2, 0, x0 + (k + 1) * colw - g2, h,
                                fill=OSU_COL[1] if k % 2 or g2 else OSU_COL[0], width=0)
        for a, b in c.kiai_spans():
            if b < t_bot or a > t_top:
                continue
            ya, yb = self.y_of(max(a, t_bot), cur, hit), self.y_of(min(b, t_top), cur, hit)
            for k in range(keys):
                base = OSU_COL[1] if k % 2 or g2 else OSU_COL[0]
                cv.create_rectangle(x0 + k * colw + g2, yb, x0 + (k + 1) * colw - g2, ya,
                                    fill=theme.blend(base, KIAI, 0.13), width=0, tags=sc)
            cv.create_rectangle(x0 - 5, yb, x0 - 1, ya, fill=KIAI, width=0, tags=sc)
            if t_bot <= a <= t_top:
                cv.create_text(x0 - 8, ya, text='kiai ▲', anchor='se', fill=KIAI, font=W.nf(W.FONT, W.sz(8), 'bold'),
                               tags=sc)
        xl = (self._xl if self._xl is not None else x0) - (0 if self._wave else -74)
        if self._wave:
            self._draw_wave(xl, t_bot, t_top, cur, hit)
        sc = ('scroll',)
        for tm, kind in c.grid(t_bot, t_top, self.st.div):
            y = self.y_of(tm, cur, hit)
            col = LINE_COLORS.get(kind, W.COL_LINE)
            cv.create_line(x0, y, x1, y, fill=col, width=2 if kind == 'measure' else 1, tags=sc)
            if kind == 'measure':
                cv.create_text(xl - 82, y, text=fmt_ms(tm), anchor='e', fill=W.FIELD_TICK, font=W.nf(W.MONO, W.sz(8)), tags=sc)
        for tm, kind in c.grid(t_bot, t_top, 1):
            y = self.y_of(tm, cur, hit)
            cv.create_line(x1 + 2, y, x1 + (9 if kind == 'measure' else 6), y, fill=W.FIELD_TICK, tags=sc)
        hot = self.timing_hover
        for k, r in enumerate(c.reds):
            if t_bot <= r.time <= t_top:
                y = self.y_of(r.time, cur, hit)
                cv.create_line(x0, y, x1, y, fill=ACCENT, width=1, dash=(6, 3), tags=sc)
                cv.create_line(x1, y, x1 + 14, y, fill=ACCENT, width=4 if hot == ('red', k) else 2, tags=sc)
                cv.create_text(x1 + 18, y, text=f'{r.bpm:.3f}'.rstrip('0').rstrip('.') + ' BPM', anchor='w',
                               fill=ACCENT, font=W.nf(W.FONT, W.sz(9), 'bold'), tags=sc)
        for tm in c.bookmarks:
            if t_bot <= tm <= t_top:
                y = self.y_of(tm, cur, hit)
                cv.create_line(x0 - 12, y, x1 + 4, y, fill=BOOKMARK, width=3, tags=sc)
                cv.create_polygon(x0 - 20, y - 6, x0 - 12, y, x0 - 20, y + 6, fill=BOOKMARK, outline='', tags=sc)
        if not g2:
            for k in range(keys + 1):
                cv.create_line(x0 + k * colw, 0, x0 + k * colw, h, fill=OSU_SEP)
        if self._ref_geom is not None:
            self._draw_ref(t_bot, t_top, cur, hit, h)

        drag = self.drag
        hidden = set(drag['orig']) if drag and drag['kind'] == 'move' and drag.get('moved') else set()
        ccols = column_colors(keys)
        sel = self.st.sel
        for n in c.visible(t_bot, t_top):
            if n in hidden:
                continue
            self._draw_note(n, cur, hit, x0, colw, ccols, n in sel)
        if drag and drag['kind'] == 'move' and drag.get('moved'):
            for n in drag['moved']:
                self._draw_note(n, cur, hit, x0, colw, ccols, True)
        if drag and drag['kind'] == 'place':
            n = (drag['t'], drag['col'], max(drag['t'], drag.get('end', drag['t'])))
            self._draw_note(n, cur, hit, x0, colw, ccols, False, ghost=True)
        if drag and drag['kind'] == 'box' and drag.get('x2') is not None:
            cv.create_rectangle(drag['x'], drag['y'], drag['x2'], drag['y2'], outline=ACCENT, fill='', dash=(4, 2))
        if hot and hot[0] == 'beat' and not playing:
            y = self.y_of(hot[2], cur, hit)
            cv.create_line(x0, y, x1 + 12, y, fill='#ffffff', width=2)

        cv.create_rectangle(x0, hit - 2, x1, hit + 2, fill=JUDGE, width=0)
        cv.create_text(xl - 82, hit, text='', anchor='e', fill=W.FIELD_FG, font=W.nf(W.MONO, W.sz(11), 'bold'), tags='curtime')
        cv.create_text(x1 + 18, hit + 18, text='', anchor='w', fill=W.FIELD_HINT, font=W.nf(W.FONT, W.sz(9), 'bold'), tags='curbpm')
        self._fixed_labels(c, cur)
        self._draw_hover()
        self._update_hs_buttons()
        if self.app.editor_loading():
            cv.create_text(w / 2, 30, text=t('ed.loading'), fill=W.FIELD_HINT, font=W.nf(W.FONT, W.sz(11)))
        self._set_time(cur)
        self._draw_mini()

    def _draw_ref(self, t_bot, t_top, cur, hit, h):
        ref = self.st.ref
        rx0, rcw = self._ref_geom
        cv = self.cv
        rk = ref.keys
        rx1 = rx0 + rk * rcw
        sc = ('scroll',)
        for k in range(rk):
            cv.create_rectangle(rx0 + k * rcw, 0, rx0 + (k + 1) * rcw, h, fill=W.COL_B if k % 2 else W.COL_A, width=0)
        for a, b in ref.kiai_spans():
            if b < t_bot or a > t_top:
                continue
            ya, yb = self.y_of(max(a, t_bot), cur, hit), self.y_of(min(b, t_top), cur, hit)
            cv.create_rectangle(rx0 - 4, yb, rx0 - 1, ya, fill=KIAI, width=0, tags=sc)
        for tm, kind in self.chart.grid(t_bot, t_top, 1):
            if kind == 'measure':
                y = self.y_of(tm, cur, hit)
                cv.create_line(rx0, y, rx1, y, fill=W.COL_LINE, tags=sc)
        ccols = column_colors(rk)
        nh = max(6, NOTE_H - 4)
        for tm, col, end in ref.visible(t_bot, t_top):
            colour = _blend(ccols[col], W.FIELD, 0.7)
            xa, xb = rx0 + col * rcw + 2, rx0 + (col + 1) * rcw - 2
            y = self.y_of(tm, cur, hit)
            if end > tm:
                ye = self.y_of(end, cur, hit)
                cv.create_rectangle(xa + rcw * 0.2, ye, xb - rcw * 0.2, y, fill=_blend(colour, W.FIELD, 0.45), width=0,
                                    tags=sc)
            cv.create_rectangle(xa, y - nh / 2, xb, y + nh / 2, fill=colour, width=0, tags=sc)
        for k in range(rk + 1):
            cv.create_line(rx0 + k * rcw, 0, rx0 + k * rcw, h, fill=W.COL_LINE)
        cv.create_rectangle(rx0, hit - 1, rx1, hit + 1, fill=W.FIELD_HINT, width=0)
        room = max(3, int((rx1 - rx0) / (6.5 * W.SCALE)))
        name = f'{ref.keys}K  {ref.version}'
        if len(name) > room:
            name = name[:max(2, room - 1)] + '…'
        cv.create_rectangle(rx0, 0, rx1, 20, fill=W.FIELD, width=0)
        cv.create_text((rx0 + rx1) / 2, 10, text=name, fill=W.FIELD_HINT, font=W.nf(W.FONT, W.sz(8), 'bold'))

    def _draw_hover(self):
        cv = self.cv
        cv.delete('hover')
        if not self.hover or self.drag or self.playing() or self.chart is None:
            return
        w, h, keys, colw, x0, hit = self.geom()
        col, tm = self.hover
        y = self.y_of(tm, self.now(), hit)
        g2 = self.st.gap / 2
        cv.create_rectangle(x0 + col * colw + 3 + g2, y - NOTE_H / 2, x0 + (col + 1) * colw - 3 - g2, y + NOTE_H / 2,
                            outline=W.FIELD_HINT, dash=(3, 2), tags='hover')
        cv.create_text(10, h - 10, text=f'{fmt_ms(tm)}  ·  {t("ed.col")} {col + 1}', anchor='sw', fill=W.FIELD_HINT,
                       font=W.nf(W.MONO, W.sz(9)), tags='hover')

    def _fixed_labels(self, c, cur):
        r, i = c.red_at(cur)
        txt = f'{i + 1}/{len(c.reds)}  {fmt_ms(r.time)}  {r.bpm:.3f}'.rstrip('0').rstrip('.') + f' BPM  {r.meter}/4'
        if self.red_lbl.cget('text') != txt:
            self.red_lbl.configure(text=txt)
        kt = t('ed.kiai_here') if c.kiai_at(cur) else ''
        if self.kiai_lbl.cget('text') != kt:
            self.kiai_lbl.configure(text=kt, foreground=KIAI)
        bpm = c.bpm_at(cur)
        self.cv.itemconfigure('curtime', text=fmt_ms(cur))
        self.cv.itemconfigure('curbpm', text=f'{bpm:.2f}'.rstrip('0').rstrip('.') + f' BPM  ·  1/{self.st.div}')

    def _draw_note(self, n, cur, hit, x0, colw, ccols, selected, ghost=False):
        tm, col, end = n
        cv = self.cv
        if self.st.color == 'snap':
            color = QUANT_COLORS.get(self.chart.quant(tm), QUANT_COLORS[0])
        else:
            color = ccols[col]
        g2 = self.st.gap / 2
        xa, xb = x0 + col * colw + 3 + g2, x0 + (col + 1) * colw - 3 - g2
        y = self.y_of(tm, cur, hit)
        outline = FG if selected else ''
        sc = ('scroll',)
        if end > tm:
            ye = self.y_of(end, cur, hit)
            inset = colw * 0.22
            cv.create_rectangle(xa + inset, ye, xb - inset, y, fill=_blend(color, W.FIELD, 0.45) if not ghost else '',
                                outline=color if ghost else ('#ffffff' if selected else ''), width=1, tags=sc)
            cv.create_rectangle(xa + 4, ye - 4, xb - 4, ye + 4, fill=color if not ghost else '', outline=color, tags=sc)
        if ghost:
            cv.create_rectangle(xa, y - NOTE_H / 2, xb, y + NOTE_H / 2, outline=color, width=2, dash=(4, 2))
            return
        cv.create_rectangle(xa, y - NOTE_H / 2, xb, y + NOTE_H / 2, fill=color, outline=outline,
                            width=2 if selected else 0, tags=sc)

    def _draw_wave(self, x0, t_bot, t_top, cur, hit):
        if not self.app.editor_ready():
            return
        env = self.app.player.envelope()
        if env is None or not len(env):
            return
        a, b = max(0, int(t_bot / 4)), min(len(env), int(t_top / 4) + 1)
        if b - a < 2:
            return
        span_px = (t_top - t_bot) / 1000 * self.st.pps
        n = max(16, min(b - a, int(span_px / 3)))
        k = max(1, (b - a) // n)
        seg = env[a:a + (b - a) // k * k].reshape(-1, k).max(axis=1)
        width, xr = 70, x0 - 76
        pts = [xr + width, self.y_of(a * 4, cur, hit)]
        for i, v in enumerate(seg):
            pts += [xr + width - float(v) * width, self.y_of((a + (i + 0.5) * k) * 4, cur, hit)]
        pts += [xr + width, self.y_of((a + len(seg) * k) * 4, cur, hit)]
        self.cv.create_polygon(pts, fill=W.FIELD_WAVE, outline='', tags=('scroll',))

    def _draw_mini(self, force=False):
        m = self.mini
        c = self.chart
        if c is None or m.winfo_manager() != 'pack' or m.winfo_height() <= 1:
            return
        h = max(50, m.winfo_height())
        dur = self.app.player.duration * 1000 if self.app.editor_ready() else max(
            [n[2] for n in c.notes] + [c.reds[-1].time + 10000])
        kspans = tuple(c.kiai_spans(end=dur))
        key = (h, len(c.notes), id(c), dur, kspans, tuple(c.bookmarks))
        if force or self.mini_cache != key:
            self.mini_cache = key
            m.delete('all')
            dens = c.density(dur, h // 2)
            top = max(dens) if dens and max(dens) > 0 else 1
            for i, v in enumerate(dens):
                if v:
                    y = h - (i + 0.5) * 2
                    m.create_line(4, y, 4 + 26 * v / top, y, fill=W.FAINT, width=2)
            for a, b in kspans:
                m.create_rectangle(30, h - min(b, dur) / max(1, dur) * h, 34, h - a / max(1, dur) * h, fill=KIAI,
                                   width=0)
            for b in c.bookmarks:
                y = h - b / max(1, dur) * h
                m.create_line(0, y, 8, y, fill=BOOKMARK, width=2)
            m.create_rectangle(0, 0, 0, 0, outline=ACCENT, width=2, tags='view')
        w, ch, keys, colw, x0, hit = self.geom()
        cur = self.now()
        a, b = self.t_of(ch, cur, hit), self.t_of(0, cur, hit)
        ya, yb = h - a / max(1, dur) * h, h - b / max(1, dur) * h
        m.coords('view', 1, max(1, yb), 33, min(h - 1, max(ya, yb + 3)))

    def _mini_click(self, e):
        if self.chart is None:
            return
        h = max(50, self.mini.winfo_height())
        dur = self.app.player.duration * 1000 if self.app.editor_ready() else 0
        if dur <= 0:
            return
        ms = (1 - e.y / h) * dur
        self.set_cursor(self.chart.snap(ms, self.st.div) if not self.playing() else ms)

    def _set_time(self, ms):
        txt = fmt_ms(ms)
        if self.time_lbl.cget('text') != txt:
            self.time_lbl.configure(text=txt)
            pct = f'{ms / self._song_ms() * 100:.1f}%' if self.chart is not None else ''
            if t('ed.decimal') == ',':
                pct = pct.replace('.', ',')
            self.pct_lbl.configure(text=pct)
        self._draw_tl()
        self._draw_prog()

    def _event_pos(self, e):
        w, h, keys, colw, x0, hit = self.geom()
        cur = self.now()
        return self.col_of(e.x), self.t_of(e.y, cur, hit)

    def _timing_hit(self, x, y):
        c = self.chart
        w, h, keys, colw, x0, hit = self.geom()
        x1 = x0 + keys * colw
        if not x1 + 1 <= x <= x1 + 150:
            return None
        cur = self.now()
        best = None
        for k, r in enumerate(c.reds):
            d = abs(self.y_of(r.time, cur, hit) - y)
            if d <= 8 and (best is None or d < best[0]):
                best = (d, ('red', k))
        if best:
            return best[1]
        tm = self.t_of(y, cur, hit)
        r, i = c.red_at(tm)
        kbeat = round((tm - r.time) / r.beat_length)
        bt = r.time + kbeat * r.beat_length
        if kbeat >= 1 and abs(self.y_of(bt, cur, hit) - y) <= 7 and (i + 1 >= len(c.reds) or bt < c.reds[i + 1].time):
            return ('beat', i, bt, kbeat)
        return None

    def _hover(self, e):
        if self.chart is None:
            return
        th = None if self.playing() or self.drag else self._timing_hit(e.x, e.y)
        if th != self.timing_hover:
            self.timing_hover = th
            self.cv.configure(cursor='sb_v_double_arrow' if th else '')
            if th:
                self.hover = None
            self.redraw()
        if th:
            return
        col, tm = self._event_pos(e)
        new = None if col is None else (col, self.chart.snap(tm, self.st.div))
        if new != self.hover:
            self.hover = new
            if not self.playing() and self._pending is None:
                self._draw_hover()

    def _tol(self):
        return 9 / self.st.pps * 1000

    def _press(self, e):
        self.cv.focus_set()
        c = self.chart
        if c is None:
            return
        col, tm = self._event_pos(e)
        shift, ctrl = bool(e.state & 0x1), bool(e.state & 0x4)
        th = None if self.playing() else self._timing_hit(e.x, e.y)
        if th is not None:
            base = c.snapshot()
            c.push()
            i = th[1]
            self.drag = {'kind': 'timing', 'what': th[0], 'i': i, 'base': base, 'red': c.reds[i],
                         'k': th[3] if th[0] == 'beat' else 0, 'changed': False}
            return
        if shift or col is None or (self.st.tool == 'select' and c.note_at(col, tm, self._tol()) is None):
            self.drag = {'kind': 'box', 'x': e.x, 'y': e.y, 'x2': None, 'add': ctrl or shift}
            return
        hit = c.note_at(col, tm, self._tol())
        if hit is not None:
            if ctrl:
                self.st.sel ^= {hit}
            elif hit not in self.st.sel:
                self.st.sel = {hit}
            self.drag = {'kind': 'move', 'orig': sorted(self.st.sel), 'col': col, 't': c.snap(hit[0], self.st.div),
                         'grab': hit, 'moved': None}
            self.redraw()
            return
        if not ctrl:
            self.st.sel = set()
        ts = c.snap(tm, self.st.div)
        self.drag = {'kind': 'place', 'col': col, 't': int(round(ts)), 'end': int(round(ts))}
        self.redraw()

    def _motion(self, e):
        d, c = self.drag, self.chart
        if d is None or c is None:
            return
        col, tm = self._event_pos(e)
        if d['kind'] == 'timing':
            r = d['red']
            if d['what'] == 'red':
                c.edit_red(d['i'], d['base'], time=tm, move_notes=self.st.follow)
            elif tm - r.time > 1:
                c.edit_red(d['i'], d['base'], beat_length=(tm - r.time) / d['k'], move_notes=self.st.follow)
            d['changed'] = True
            self.version += 1
            self.redraw()
            return
        if d['kind'] == 'box':
            d['x2'], d['y2'] = e.x, e.y
        elif d['kind'] == 'place':
            end = c.snap(tm, self.st.div)
            d['end'] = int(round(end)) if end > d['t'] + 1 else d['t']
        elif d['kind'] == 'move':
            ccol = self.col_of(e.x)
            dcol = 0 if ccol is None else ccol - d['col']
            target = c.snap(tm, self.st.div)
            dt = target - d['t']
            if any(not 0 <= n[1] + dcol < c.keys for n in d['orig']):
                dcol = 0
            if abs(dt) < 0.5 and dcol == 0:
                d['moved'] = None
            else:
                d['moved'] = [(int(round(n[0] + dt)), n[1] + dcol, int(round(n[2] + dt))) for n in d['orig']]
        self.redraw()

    def _release(self, e):
        d, c = self.drag, self.chart
        self.drag = None
        if d is None or c is None:
            return
        if d['kind'] == 'timing':
            if not d['changed'] and c.undo_stack:
                c.undo_stack.pop()
            self.changed()
            return
        if d['kind'] == 'box':
            if d.get('x2') is not None:
                w, h, keys, colw, x0, hit = self.geom()
                cur = self.now()
                xa, xb = sorted((d['x'], d['x2']))
                ya, yb = sorted((d['y'], d['y2']))
                ta, tb = self.t_of(yb, cur, hit), self.t_of(ya, cur, hit)
                got = {n for n in c.visible(ta, tb)
                       if x0 + n[1] * colw < xb and x0 + (n[1] + 1) * colw > xa and n[0] <= tb and n[2] >= ta}
                self.st.sel = (self.st.sel | got) if d['add'] else got
            else:
                self.st.sel = set()
            self.redraw()
            return
        if d['kind'] == 'place':
            end = d['end'] if d['end'] > d['t'] else None
            if self.st.tool == 'hold' and end is None:
                end = int(round(c.step(d['t'], 1)))
            n = c.add(d['col'], d['t'], end)
            self._new_note_hs(n)
            self.st.sel = set()
            self.changed()
            return
        if d['kind'] == 'move':
            if d.get('moved'):
                new = c.replace(d['orig'], d['moved'])
                self.st.sel = set(new)
                self.changed()
            else:
                self.redraw()

    def _erase(self, e):
        c = self.chart
        if c is None:
            return
        self.cv.focus_set()
        col, tm = self._event_pos(e)
        if col is None:
            return
        n = c.note_at(col, tm, self._tol())
        if n is None:
            return
        first = not getattr(self, '_erasing', False)
        self._erasing = True
        c.remove([n], record=first)
        self.st.sel.discard(n)
        self.changed()

    def _erase_end(self, e):
        self._erasing = False

    def _wheel(self, e, direction=None):
        c = self.chart
        if c is None:
            return
        if direction is None:
            direction = 1 if e.delta > 0 else -1
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        if ctrl:
            self.zoom(1.15 if direction > 0 else 1 / 1.15)
            return
        if shift:
            self.step_div(direction)
            return
        self.move(direction)

    def zoom(self, f):
        self.st.pps = max(PPS_MIN, min(PPS_MAX, self.st.pps * f))
        self.v_vsp.set(self._pps_to_slider(self.st.pps))
        self._save_view()
        self.redraw()

    def move(self, n):
        c = self.chart
        if c is None:
            return
        if self.playing():
            self.app.player.seek(max(0.0, self.app.player.time + n * 0.5))
            return
        self.set_cursor(c.step(c.snap(self.st.cursor, self.st.div), self.st.div, n))

    def move_measure(self, n):
        c = self.chart
        if c is None:
            return
        if self.playing():
            self.app.player.seek(max(0.0, self.app.player.time + n * 2.0))
            return
        self.set_cursor(c.measure_step(c.snap(self.st.cursor, 1), n))

    def nudge(self, dt_steps=0, dcol=0):
        c = self.chart
        sel = sorted(self.st.sel)
        if c is None or not sel:
            return
        if any(not 0 <= n[1] + dcol < c.keys for n in sel):
            return
        out = []
        for tm, col, end in sel:
            nt = c.step(tm, self.st.div, dt_steps) if dt_steps else tm
            out.append((int(round(nt)), col + dcol, int(round(end + (nt - tm)))))
        self.st.sel = set(c.replace(sel, out))
        self.changed()

    def delete_selection(self):
        c = self.chart
        if c is None or not self.st.sel:
            return
        c.remove(self.st.sel)
        self.st.sel = set()
        self.changed()

    def copy(self, cut=False):
        c = self.chart
        sel = sorted(self.st.sel)
        if c is None or not sel:
            return
        base = sel[0][0]
        self.st.clip = [(tm - base, col, end - tm) for tm, col, end in sel]
        if cut:
            self.delete_selection()
        self.app.notify(t('ed.copied', n=len(sel)), 'ok')

    def paste(self):
        c = self.chart
        if c is None or not self.st.clip:
            return
        base = c.snap(self.now(), self.st.div)
        new = [(int(round(base + dt)), col, int(round(base + dt + ln))) for dt, col, ln in self.st.clip
               if col < c.keys]
        self.st.sel = set(c.replace([], new))
        self.changed()

    def select_all(self):
        if self.chart is not None:
            self.st.sel = set(self.chart.notes)
            self.redraw()

    def mirror(self):
        c = self.chart
        if c is None:
            return
        target = sorted(self.st.sel) if self.st.sel else list(c.notes)
        self.st.sel = set(c.mirror(target)) if self.st.sel else set()
        self.changed()

    def undo(self, redo=False):
        c = self.chart
        if c is None:
            return
        if (c.redo() if redo else c.undo()):
            self.changed()

    def on_key(self, e):
        if e.keysym == 'F6' and not e.state & 0x4:
            self.toggle_pattern_panel()
            return True
        if self.chart is None and e.keysym not in ('F1',):
            return False
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        ks = e.keysym
        low = ks.lower()
        if ctrl and ks in ('Left', 'Right', 'Up', 'Down') and not self.playing():
            step = 10 if shift else 1
            if ks in ('Left', 'Right'):
                self.nudge_red(dt=step if ks == 'Right' else -step)
            else:
                self.nudge_red(dbpm=(0.1 if shift else 0.01) * (1 if ks == 'Up' else -1))
            return True
        if ctrl and ks == 'Delete':
            self.delete_red()
            return True
        if ctrl:
            fn = {('t', False): self.edit_red_dialog, ('g', False): self.find_bpm,
                  ('b', False): self.toggle_bookmark, ('b', True): self.delete_bookmark,
                  ('i', False): self.toggle_kiai, ('w', False): self.close_chart,
                  ('z', False): self.undo, ('y', False): lambda: self.undo(True), ('z', True): lambda: self.undo(True),
                  ('c', False): self.copy, ('x', False): lambda: self.copy(True), ('v', False): self.paste,
                  ('a', False): self.select_all, ('s', False): self.save, ('h', False): self.mirror}.get((low, shift))
            if fn:
                fn()
                return True
            return False
        if shift and ks in ('Up', 'Down', 'Left', 'Right') and self.st.sel and not self.playing():
            self.nudge(*{'Up': (1, 0), 'Down': (-1, 0), 'Left': (0, -1), 'Right': (0, 1)}[ks])
            return True
        simple = {
            'space': self.toggle_play, 'Up': lambda: self.move(1), 'Down': lambda: self.move(-1),
            'Prior': lambda: self.move_measure(1), 'Next': lambda: self.move_measure(-1),
            'Home': lambda: self.set_cursor(0.0), 'End': lambda: self.set_cursor(
                max([n[2] for n in self.chart.notes] + [0])),
            'Left': lambda: self.step_div(-1), 'Right': lambda: self.step_div(1),
            'Delete': self.delete_selection, 'BackSpace': self.delete_selection,
            'Escape': lambda: (self.st.sel.clear(), self.redraw()),
            'plus': lambda: self.zoom(1.15), 'KP_Add': lambda: self.zoom(1.15), 'equal': lambda: self.zoom(1.15),
            'minus': lambda: self.zoom(1 / 1.15), 'KP_Subtract': lambda: self.zoom(1 / 1.15),
            'F3': self.app.toggle_metronome, 'F4': self.toggle_ticks, 'F7': self.toggle_ref,
            'F5': self.song_setup, 'F8': self.timing_panel,
            't': self.add_red, 'T': self.add_red,
        }
        fn = simple.get(ks)
        if fn:
            fn()
            return True
        cols = self.key_columns()
        col = cols.get(low, cols.get(ks))
        if ks.startswith('KP_') and ks[3:].isdigit():
            col = cols.get(ks[3:])
        if col is None:
            return False
        self._column_key(low, col)
        return True

    def _column_key(self, key, col):
        c = self.chart
        if key in self.down:
            job = self.release_jobs.pop(key, None)
            if job is not None:
                try:
                    self.app.after_cancel(job)
                except tk.TclError:
                    pass
            return
        if self.playing():
            tm = c.snap(self.app.player.time * 1000.0, self.st.div)
            n = c.add(col, tm)
            self._new_note_hs(n)
            self.down[key] = (col, n, self.app.player.time * 1000.0)
            self.changed()
        else:
            self.down[key] = (col, None, None)
            self._new_note_hs(c.toggle(col, c.snap(self.st.cursor, self.st.div)))
            self.changed()

    def active_red(self):
        c = self.chart
        return c.red_index(self.now()) if c is not None else None

    def add_red(self):
        c = self.chart
        if c is None or self.playing():
            return
        k = c.add_red(c.snap(self.st.cursor, self.st.div))
        if k is None:
            self.app.notify(t('ed.red_exists'), 'info')
            return
        self.changed()
        self.app.notify(t('ed.red_added', t=fmt_ms(c.reds[k].time)), 'ok')

    def delete_red(self, i=None):
        c = self.chart
        if c is None:
            return
        i = self.active_red() if i is None else i
        if len(c.reds) < 2:
            self.app.notify(t('ed.red_last'), 'info')
            return
        r = c.reds[i]
        if c.delete_red(i):
            self.changed()
            self.app.notify(t('ed.red_deleted', t=fmt_ms(r.time)), 'ok')

    def nudge_red(self, dt=0.0, dbpm=0.0):
        c = self.chart
        if c is None:
            return
        i = self.active_red()
        r = c.reds[i]
        base = c.snapshot()
        c.push()
        if dt:
            c.edit_red(i, base, time=r.time + dt, move_notes=self.st.follow)
        else:
            c.edit_red(i, base, beat_length=60000.0 / max(5.0, r.bpm + dbpm), move_notes=self.st.follow)
        self.changed()

    def apply_red(self, i, time=None, bpm=None, meter=None):
        c = self.chart
        base = c.snapshot()
        c.push()
        c.edit_red(i, base, time=time, beat_length=None if bpm is None else 60000.0 / bpm, meter=meter,
                   move_notes=self.st.follow)
        self.changed()

    def edit_red_dialog(self):
        if self.chart is None or self.playing():
            return
        TimingDialog(self.app, self, self.active_red())

    def find_bpm(self):
        c = self.chart
        if c is None or not self.app.editor_ready():
            return
        from .player import SR
        from .region import find_tempo
        i = self.active_red()
        r = c.reds[i]
        end = c.reds[i + 1].time if i + 1 < len(c.reds) else self.app.player.duration * 1000
        cur = self.now()
        a, b = max(r.time, cur - 12000), min(end, cur + 12000)
        if b - a < 8000:
            a, b = max(r.time, min(a, b - 8000)), min(end, max(b, a + 8000))
        if b - a < 3000:
            self.app.notify(t('ed.bpm_short'), 'info')
            return
        self.cv.configure(cursor='watch')
        self.cv.update_idletasks()
        try:
            cands = find_tempo(self.app.player.samples, SR, a / 1000, b / 1000,
                               center=getattr(self.app.params(), 'prior_center', 170.0))
        finally:
            self.cv.configure(cursor='')
        if not cands:
            self.app.notify(t('ed.bpm_none'), 'info')
            return
        best = cands[0]
        P = 60000.0 / best.bpm
        off = best.offset * 1000
        nt = off + round((r.time - off) / P) * P
        if i == 0 and nt - P >= 0 and abs(nt - P - r.time) < abs(nt - r.time):
            nt -= P
        self.apply_red(i, time=nt, bpm=best.bpm)
        alts = ', '.join(f'{x.bpm:g}' for x in cands[1:3])
        self.app.notify(t('ed.bpm_found', b=f'{best.bpm:g}', d=f'{nt - r.time:+.0f}', a=alts or '—'), 'ok')

    def on_key_release(self, e):
        key = e.keysym.lower()
        if key not in self.down:
            return
        old = self.release_jobs.pop(key, None)
        if old is not None:
            try:
                self.app.after_cancel(old)
            except tk.TclError:
                pass
        self.release_jobs[key] = self.app.after(35, lambda: self._finish_key(key))

    def _finish_key(self, key):
        self.release_jobs.pop(key, None)
        col, n, t0 = self.down.pop(key, (None, None, None))
        c = self.chart
        if n is None or c is None or n not in c.notes:
            return
        r, _ = c.red_at(n[0])
        now = self.app.player.time * 1000.0 if self.playing() else self.st.cursor
        end = c.snap(now, self.st.div)
        if now - t0 >= max(150.0, r.beat_length / self.st.div * 1.5) and end > n[0] + 1:
            c.replace([n], [(n[0], n[1], int(round(end)))], record=False)
            self.changed()


class NewChartDialog(tk.Toplevel):

    def __init__(self, app, editor, audio):
        super().__init__(app)
        self.app, self.editor, self.audio = app, editor, audio
        self.title(t('ed.new_title'))
        self.configure(bg=BG)
        self.transient(app)
        self.resizable(False, False)
        maps = editor.song_maps(audio)
        meta = meta_from(maps[0][0]) if maps else guess_meta(audio)
        meta['AudioFilename'] = os.path.basename(audio)
        self.base_meta = meta
        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('ed.new_title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(box, text=W.display_name(audio), style='Muted.TLabel').pack(anchor='w', pady=(0, 10))
        c = card(box, padding=(16, 12))
        c.pack(fill='x')
        self.vars = {}
        rows = (('Artist', t('ed.artist'), meta.get('Artist', '')), ('Title', t('ed.title'), meta.get('Title', '')),
                ('Creator', t('ed.creator'), meta.get('Creator') or app.db.get('mapper', '')),
                ('Version', t('ed.version'), ''))
        for i, (k, label, val) in enumerate(rows):
            ttk.Label(c, text=label, style='Card.Muted.TLabel').grid(row=i, column=0, sticky='w', pady=3,
                                                                     padx=(0, 12))
            v = tk.StringVar(value=val)
            e = ttk.Entry(c, textvariable=v, width=40)
            e.grid(row=i, column=1, sticky='we', pady=3)
            self.vars[k] = v
            if k == 'Version':
                self.version_entry = e
        r = len(rows)
        ttk.Label(c, text=t('ed.keys_count'), style='Card.Muted.TLabel').grid(row=r, column=0, sticky='w', pady=3)
        self.v_keys = tk.StringVar(value=str(app.db.get('editor_keys', 4)))
        ttk.Spinbox(c, from_=1, to=10, textvariable=self.v_keys, width=5, command=self._auto_version).grid(
            row=r, column=1, sticky='w', pady=3)
        self.v_keys.trace_add('write', lambda *a: self._auto_version())
        ttk.Label(c, text='HP / OD', style='Card.Muted.TLabel').grid(row=r + 1, column=0, sticky='w', pady=3)
        hpod = ttk.Frame(c, style='Card.TFrame')
        hpod.grid(row=r + 1, column=1, sticky='w')
        self.v_hp = tk.StringVar(value='8')
        self.v_od = tk.StringVar(value='8')
        ttk.Spinbox(hpod, from_=0, to=10, increment=0.5, textvariable=self.v_hp, width=5).pack(side='left')
        ttk.Spinbox(hpod, from_=0, to=10, increment=0.5, textvariable=self.v_od, width=5).pack(side='left', padx=6)
        ttk.Label(c, text=t('ed.timing'), style='Card.Muted.TLabel').grid(row=r + 2, column=0, sticky='nw',
                                                                          pady=(8, 3))
        tf = ttk.Frame(c, style='Card.TFrame')
        tf.grid(row=r + 2, column=1, sticky='w', pady=(8, 3))
        self.v_timing = tk.StringVar(value='detected')
        res = app.results.get(audio)
        det = t('ed.timing_detected') + (f'  ({len(res.segments)})' if res is not None else '  — ' + t('ed.wait'))
        ttk.Radiobutton(tf, text=det, value='detected', variable=self.v_timing).pack(anchor='w')
        for path, label in maps[:8]:
            ttk.Radiobutton(tf, text=t('ed.timing_from') + ' ' + label.split('  ')[0], value=path,
                            variable=self.v_timing).pack(anchor='w')
        if res is None and maps:
            self.v_timing.set(maps[0][0])
        self._auto_version()
        btns = ttk.Frame(box)
        btns.pack(fill='x', pady=(14, 0))
        ttk.Button(btns, text=t('ed.create'), style='Accent.TButton', command=self.create).pack(side='right')
        ttk.Button(btns, text=t('cancel'), command=self.destroy).pack(side='right', padx=6)
        self.bind('<Return>', lambda e: self.create())
        self.bind('<Escape>', lambda e: self.destroy())
        self.grab_set()
        self.version_entry.focus_set()

    def _keys(self):
        try:
            return max(1, min(10, int(float(self.v_keys.get()))))
        except ValueError:
            return 4

    def _auto_version(self):
        v = self.vars.get('Version')
        if v is None:
            return
        cur = v.get().strip()
        if not cur or (cur.endswith('K') and cur[:-1].isdigit()):
            v.set(f'{self._keys()}K')

    def create(self):
        meta = dict(self.base_meta)
        for k, v in self.vars.items():
            meta[k] = v.get().strip()
        if not meta['Version']:
            meta['Version'] = f'{self._keys()}K'
        meta['BeatmapID'] = '0'
        meta['HPDrainRate'] = self.v_hp.get() or '8'
        meta['OverallDifficulty'] = self.v_od.get() or '8'
        if meta.get('Creator'):
            self.app.db.set('mapper', meta['Creator'])
        self.app.db.set('editor_keys', self._keys())
        if self.editor.create_chart(self.audio, meta, self._keys(), self.v_timing.get()):
            self.destroy()


class TimingDialog(tk.Toplevel):

    def __init__(self, app, editor, i):
        super().__init__(app)
        self.app, self.editor, self.i = app, editor, i
        c = editor.chart
        r = c.reds[i]
        self.title(t('ed.red_title'))
        self.configure(bg=BG)
        self.transient(app)
        self.resizable(False, False)
        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('ed.red_title') + f'  {i + 1}/{len(c.reds)}', style='H1.TLabel').pack(anchor='w')
        f = card(box, padding=(16, 12))
        f.pack(fill='x', pady=(10, 0))
        self.v_time = tk.StringVar(value=f'{r.time:g}')
        self.v_bpm = tk.StringVar(value=f'{r.bpm:.6g}')
        self.v_meter = tk.StringVar(value=str(r.meter))
        rows = ((t('ed.red_time'), self.v_time), ('BPM', self.v_bpm), (t('ed.red_meter'), self.v_meter))
        for k, (label, var) in enumerate(rows):
            ttk.Label(f, text=label, style='Card.Muted.TLabel').grid(row=k, column=0, sticky='w', pady=3, padx=(0, 12))
            e = ttk.Entry(f, textvariable=var, width=16)
            e.grid(row=k, column=1, sticky='w', pady=3)
            if k == 1:
                self.bpm_entry = e
        ttk.Checkbutton(f, text=t('ed.follow'), variable=editor.v_follow,
                        command=lambda: setattr(editor.st, 'follow', editor.v_follow.get())).grid(
            row=3, column=0, columnspan=2, sticky='w', pady=(8, 0))
        btns = ttk.Frame(box)
        btns.pack(fill='x', pady=(14, 0))
        ttk.Button(btns, text=t('ed.apply'), style='Accent.TButton', command=self.apply).pack(side='right')
        ttk.Button(btns, text=t('cancel'), command=self.destroy).pack(side='right', padx=6)
        ttk.Button(btns, text=t('ed.red_delete'), command=self.delete,
                   state='normal' if len(c.reds) > 1 else 'disabled').pack(side='left')
        self.bind('<Return>', lambda e: self.apply())
        self.bind('<Escape>', lambda e: self.destroy())
        self.grab_set()
        self.bpm_entry.focus_set()
        self.bpm_entry.select_range(0, 'end')

    def apply(self):
        try:
            tm = float(self.v_time.get().replace(',', '.'))
            bpm = float(self.v_bpm.get().replace(',', '.'))
            meter = int(float(self.v_meter.get()))
        except ValueError:
            self.app.notify(t('ed.red_bad'), 'error')
            return
        if not 5 <= bpm <= 2000:
            self.app.notify(t('ed.red_bad'), 'error')
            return
        self.editor.apply_red(self.i, time=tm, bpm=bpm, meter=meter)
        self.destroy()

    def delete(self):
        self.editor.delete_red(self.i)
        self.destroy()
