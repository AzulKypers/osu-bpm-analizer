import math
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from . import checker, theme
from . import widgets as W
from .cli import fmt_time
from .i18n import t
from .osu import parse_timing_text
from .player import SR
from .widgets import card, display_name, tip, tree

TOLS = ('10', '15', '20', '25', '30')
METERS = ('3', '4', '5', '6', '7')
TAP_SPEEDS = ('25%', '50%', '75%', '100%')
DIVS = (1, 2, 3, 4, 6, 8, 12, 16)


def _num(s):
    try:
        return float(str(s).replace(',', '.').strip())
    except ValueError:
        return None


def parse_time(s):
    s = str(s).strip().replace(',', '.')
    if not s:
        return None
    if ':' in s:
        parts = s.split(':')
        try:
            if len(parts) == 3:
                return (int(parts[0]) * 60 + int(parts[1])) * 1000 + float(parts[2])
            if len(parts) == 2:
                return int(parts[0]) * 60000 + float(parts[1]) * 1000
        except ValueError:
            return None
        return None
    return _num(s)


def fmt_osu_time(ms):
    neg = ms < 0
    ms = abs(int(round(ms)))
    return ('-' if neg else '') + f'{ms // 60000:02d}:{ms // 1000 % 60:02d}:{ms % 1000:03d}'


def fmt_num(v, nd=3):
    s = f'{v:.{nd}f}'.rstrip('0').rstrip('.')
    return s or '0'


class _Grid:
    def __init__(self, start, end, bpm, meter):
        self.start, self.end, self.bpm, self.meter = start, end, bpm, meter


class ToolsPage:
    def __init__(self, app, page):
        self.app = app
        self.page = page
        if not hasattr(app, 'tool_state'):
            app.tool_state = {'tapper': checker.Tapper(), 'tap_song': None, 'audio': None, 'report': None,
                              'report_key': None, 'busy': False, 'listening': False, 'song': None,
                              'sections': [{'t': None, 'bpm': None, 'meter': 4}], 'sel': 0}
            app.v_mbpm = tk.StringVar(value='')
            app.v_moff = tk.StringVar(value='')
            app.v_tol = tk.StringVar(value='15')
            app.v_meter = tk.StringVar(value='4')
            app.v_svref = tk.StringVar(value='')
            app.v_conv = tk.StringVar(value='')
            app.v_blen = tk.StringVar(value='')
        self.st = app.tool_state
        self._loading = False
        self._build()
        self._traces = []
        for v in (app.v_mbpm, app.v_moff, app.v_meter):
            self._traces.append((v, v.trace_add('write', lambda *a: self._fields_changed())))
        for v in (app.v_svref, app.v_conv, app.v_blen):
            self._traces.append((v, v.trace_add('write', lambda *a: self._update_calc())))
        self._traces.append((app.v_speed, app.v_speed.trace_add('write', lambda *a: self._update_speed())))
        self._update_speed()
        page.bind('<Destroy>', self._destroyed, add='+')
        self._refresh_tap()
        self._fill_sections()
        self._update_calc()
        self._show_report()

    def _destroyed(self, e):
        if e.widget is not self.page:
            return
        for v, tid in self._traces:
            try:
                v.trace_remove('write', tid)
            except tk.TclError:
                pass
        self._traces = []

    def _build(self):
        app, page = self.app, self.page
        head = ttk.Frame(page)
        head.pack(fill='x')
        ttk.Label(head, text=t('tl.title'), style='H1.TLabel').pack(side='left')
        b = ttk.Button(head, text='⟲  ' + t('tl.clear'), command=self.clear_all, takefocus=False)
        b.pack(side='right')
        tip(b, t('tl.clear_tip'))
        self.song_lbl = ttk.Label(head, text='', style='Muted.TLabel')
        self.song_lbl.pack(side='right', padx=(0, 12))
        ttk.Label(page, text=t('tl.subtitle'), style='Faint.TLabel').pack(anchor='w', pady=(2, 12))

        body = ttk.Frame(page)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body, width=int(340 * W.SCALE))
        left.pack(side='left', fill='y', padx=(0, 12))
        left.pack_propagate(False)
        right = ttk.Frame(body)
        right.pack(side='left', fill='both', expand=True)

        c = card(left, padding=(16, 12))
        c.pack(fill='x')
        ttk.Label(c, text=t('tl.tap').upper(), style='Card.H3.TLabel').pack(anchor='w')
        top = ttk.Frame(c, style='Card.TFrame')
        top.pack(fill='x')
        self.tap_big = ttk.Label(top, text='—', style='Big.TLabel')
        self.tap_big.pack(side='left')
        self.play_btn = ttk.Button(top, text='▶', width=3, command=self.toggle_play, takefocus=False)
        self.play_btn.pack(side='right')
        tip(self.play_btn, t('cmd.play') + '   ·   Space')
        self.tap_info = ttk.Label(c, text='', style='Card.Muted.TLabel')
        self.tap_info.pack(anchor='w')
        self.time_lbl = ttk.Label(c, text='', style='Card.Faint.TLabel')
        self.time_lbl.pack(anchor='w')
        self.tap_btn = ttk.Button(c, text=t('tl.tap_btn') + '   ·   T', style='Accent.TButton', takefocus=False)
        self.tap_btn.pack(fill='x', pady=(8, 6), ipady=6)
        self.tap_btn.bind('<ButtonPress-1>', lambda e: self.tap())
        tip(self.tap_btn, t('tl.tap_hint'))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(fill='x')
        for k in range(3):
            row.columnconfigure(k, weight=1, uniform='tap')
        b = ttk.Button(row, text=t('tl.tap_reset'), command=self.reset_taps, takefocus=False)
        b.grid(row=0, column=0, sticky='ew')
        tip(b, t('tl.tap_reset_tip'))
        self.refine_btn = ttk.Button(row, text=t('tl.refine_short'), command=self.refine_tap, takefocus=False)
        self.refine_btn.grid(row=0, column=1, sticky='ew', padx=5)
        tip(self.refine_btn, t('tl.refine_tip'))
        b = ttk.Button(row, text=t('tl.use_short'), command=self.use_tap, takefocus=False)
        b.grid(row=0, column=2, sticky='ew')
        tip(b, t('tl.use_tap_tip'))
        srow = ttk.Frame(c, style='Card.TFrame')
        srow.pack(fill='x', pady=(8, 0))
        ttk.Label(srow, text=t('pl.speed'), style='Card.Muted.TLabel').grid(row=0, column=0, padx=(0, 8))
        self.speed_btns = {}
        for k, sp in enumerate(TAP_SPEEDS):
            srow.columnconfigure(k + 1, weight=1, uniform='spd')
            b = ttk.Button(srow, text=sp, width=1, style='Tight.TButton', takefocus=False, command=lambda sp=sp: self.app.v_speed.set(sp))
            b.grid(row=0, column=k + 1, sticky='ew', padx=(0 if k == 0 else 4, 0))
            tip(b, t('tl.speed_tip'))
            self.speed_btns[sp] = b

        c = card(left, padding=(16, 12))
        c.pack(fill='both', expand=True, pady=(12, 0))
        ttk.Label(c, text=t('tl.sections').upper(), style='Card.H3.TLabel').pack(anchor='w')
        ttk.Label(c, text=t('tl.sections_hint'), style='Card.Faint.TLabel', wraplength=int(300 * W.SCALE),
                  justify='left').pack(anchor='w', pady=(2, 6))
        brow = ttk.Frame(c, style='Card.TFrame')
        brow.pack(side='bottom', fill='x', pady=(8, 0))
        brow2 = ttk.Frame(c, style='Card.TFrame')
        brow2.pack(side='bottom', fill='x', pady=(6, 0))
        tf, self.sec_tree = tree(c, (('n', '#', 28), ('start', t('tl.col_start'), 86), ('bpm', 'BPM', 66),
                                     ('meter', t('tl.col_meter'), 56), ('fit', t('tl.col_fit'), 44)), height=5)
        tf.pack(fill='both', expand=True)
        self.sec_tree.bind('<<TreeviewSelect>>', lambda e: self._sec_selected())
        self.sec_tree.bind('<Delete>', lambda e: self.del_section())
        self.sec_tree.bind('<Double-1>', lambda e: self._sec_go())
        for text, fn, key in ((t('tl.sec_add'), self.add_section, 'tl.sec_add_tip'),
                              (t('tl.sec_del'), self.del_section, 'tl.sec_del_tip')):
            b = ttk.Button(brow2, text=text, command=fn, takefocus=False)
            b.pack(side='left', padx=(0, 6))
            tip(b, t(key))
        for text, fn, key in ((t('tl.sec_paste'), self.paste_sections, 'tl.sec_paste_tip'),
                              (t('tl.from_analysis'), self.use_analysis, 'tl.from_analysis_tip')):
            b = ttk.Button(brow, text=text, command=fn, takefocus=False)
            b.pack(side='left', padx=(0, 6))
            tip(b, t(key))

        nb = ttk.Notebook(right)
        nb.pack(fill='both', expand=True)
        c = card(nb, padding=(16, 12))
        calc = card(nb, padding=(16, 12))
        nb.add(c, text=t('tl.tab_check'))
        nb.add(calc, text=t('tl.tab_calc'))
        self.nb = nb

        ttk.Label(c, text=t('tl.check_hint'), style='Card.Faint.TLabel').pack(anchor='w', pady=(0, 8))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(fill='x')
        self.sec_lbl = ttk.Label(row, text='', style='Card.TLabel', font=W.nf(W.FONT, W.sz(10), 'bold'))
        self.sec_lbl.pack(side='left', padx=(0, 12))
        ttk.Label(row, text='BPM', style='Card.Muted.TLabel').pack(side='left')
        self.e_bpm = ttk.Entry(row, textvariable=app.v_mbpm, width=10)
        self.e_bpm.pack(side='left', padx=(6, 12))
        ttk.Label(row, text=t('tl.offset'), style='Card.Muted.TLabel').pack(side='left')
        self.e_off = ttk.Entry(row, textvariable=app.v_moff, width=9)
        self.e_off.pack(side='left', padx=(6, 12))
        tip(self.e_bpm, t('tl.wheel_bpm'))
        tip(self.e_off, t('tl.wheel_off'))
        ttk.Label(row, text=t('tl.meter'), style='Card.Muted.TLabel').pack(side='left')
        ttk.Combobox(row, textvariable=app.v_meter, values=METERS, width=3, state='readonly').pack(
            side='left', padx=(6, 12))
        for en, small, big in ((self.e_bpm, 0.01, 1.0), (self.e_off, 1.0, 10.0)):
            en.bind('<Return>', lambda e: (self.run_check(), 'break')[1])
            en.bind('<KP_Enter>', lambda e: (self.run_check(), 'break')[1])
            en.bind('<MouseWheel>', lambda e, w=en, s=small, b=big: self._wheel(e, w, s, b))
            en.bind('<Button-4>', lambda e, w=en, s=small, b=big: self._wheel(e, w, s, b, 1))
            en.bind('<Button-5>', lambda e, w=en, s=small, b=big: self._wheel(e, w, s, b, -1))

        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(fill='x', pady=(8, 0))
        for text, k in (('×2', 2.0), ('÷2', 0.5)):
            ttk.Button(row, text=text, width=4, takefocus=False,
                       command=lambda k=k: self._scale_bpm(k)).pack(side='left', padx=(0, 6))
        ttk.Label(row, text=t('tl.tol'), style='Card.Muted.TLabel').pack(side='left', padx=(10, 0))
        cb = ttk.Combobox(row, textvariable=app.v_tol, values=TOLS, width=4, state='readonly')
        cb.pack(side='left', padx=(6, 0))
        tip(cb, t('tl.tol_tip'))
        self.check_btn = ttk.Button(row, text=t('tl.run'), style='Accent.TButton', command=self.run_check)
        self.check_btn.pack(side='right')
        tip(self.check_btn, t('tl.run') + '   ·   Enter')
        self.busy_lbl = ttk.Label(row, text='', style='Card.Muted.TLabel')
        self.busy_lbl.pack(side='right', padx=10)

        self.summary = ttk.Label(c, text='', style='Card.TLabel', wraplength=600, justify='left')
        self.summary.pack(anchor='w', fill='x', pady=(10, 0))
        srow = ttk.Frame(c, style='Card.TFrame')
        srow.pack(fill='x', pady=(4, 0))
        self.suggest_lbl = ttk.Label(srow, text='', style='Card.Good.TLabel', wraplength=520, justify='left')
        self.suggest_lbl.pack(side='left')
        self.apply_btn = ttk.Button(srow, text=t('tl.apply'), command=self.apply_suggestion, takefocus=False)
        c.bind('<Configure>', lambda e: (self.summary.configure(wraplength=max(200, e.width - 40)),
                                         self.suggest_lbl.configure(wraplength=max(200, e.width - 200))), add='+')

        brow = ttk.Frame(c, style='Card.TFrame')
        brow.pack(side='bottom', fill='x', pady=(10, 0))
        self.cv = tk.Canvas(c, height=int(170 * W.SCALE), bg=W.CARD2, highlightthickness=0, cursor='hand2')
        self.cv.pack(fill='x', pady=(10, 0))
        self.cv.bind('<Configure>', lambda e: self._draw_plot())
        self.cv.bind('<Button-1>', self._plot_click)
        self.cv.bind('<Motion>', self._plot_motion)
        self.cv.bind('<Leave>', lambda e: self.cv.delete('hover'))
        leg = ttk.Frame(c, style='Card.TFrame')
        leg.pack(fill='x', pady=(4, 0))
        for col, key in ((W.GREEN, 'tl.leg_ok'), (W.RED, 'tl.leg_bad'), (W.WARN, 'tl.leg_sync')):
            dot = tk.Canvas(leg, width=10, height=10, bg=W.CARD, highlightthickness=0)
            dot.create_oval(1, 1, 9, 9, fill=col, outline='')
            dot.pack(side='left', padx=(0, 4))
            ttk.Label(leg, text=t(key), style='Card.Faint.TLabel').pack(side='left', padx=(0, 14))
        ttk.Label(leg, text=t('tl.plot_click'), style='Card.Faint.TLabel').pack(side='right')

        tf, self.issues = tree(c, (('sec', '#', 34), ('from', t('tl.col_from'), 80), ('to', t('tl.col_to'), 80),
                                   ('err', t('tl.col_err'), 80), ('bpm', t('tl.col_bpm'), 90),
                                   ('kind', t('tl.col_kind'), 200)), height=4)
        tf.pack(fill='both', expand=True, pady=(10, 0))
        self.issues.tag_configure('warn', foreground=W.WARN)
        self.issues.bind('<Double-1>', lambda e: self._issue_go())
        self.issues.bind('<Return>', lambda e: self._issue_go())
        self.listen_btn = ttk.Button(brow, text='', command=self.toggle_listen, takefocus=False)
        self.listen_btn.pack(side='left')
        tip(self.listen_btn, t('tl.listen_tip'))
        app.metro_sound_box(brow).pack(side='left', padx=(6, 0))
        b = ttk.Button(brow, text=t('tl.copy_lines'), command=self.copy_lines, takefocus=False)
        b.pack(side='left', padx=6)
        tip(b, t('tl.copy_lines_tip'))
        self._listen_label()

        self.snap_title = ttk.Label(calc, text='', style='Card.H3.TLabel')
        self.snap_title.pack(anchor='w')
        grid = ttk.Frame(calc, style='Card.TFrame')
        grid.pack(anchor='w', pady=(6, 0))
        self.snap_lbls = []
        for k, d in enumerate(DIVS):
            lb = ttk.Label(grid, text='', style='Card.TLabel', font=W.nf(W.MONO, W.sz(10)))
            lb.grid(row=k // 4, column=k % 4, sticky='w', padx=(0, 26), pady=1)
            self.snap_lbls.append(lb)
        for title, var, tipkey, attr in (('tl.sv', app.v_svref, 'tl.sv_tip', 'sv_lbl'),
                                         ('tl.blen', app.v_blen, 'tl.blen_tip', 'blen_lbl'),
                                         ('tl.conv', app.v_conv, 'tl.conv_tip', 'conv_lbl')):
            ttk.Label(calc, text=t(title).upper(), style='Card.H3.TLabel').pack(anchor='w', pady=(18, 4))
            row = ttk.Frame(calc, style='Card.TFrame')
            row.pack(fill='x')
            e = ttk.Entry(row, textvariable=var, width=14)
            e.pack(side='left')
            tip(e, t(tipkey))
            lb = ttk.Label(row, text='', style='Card.TLabel', justify='left')
            lb.pack(side='left', padx=10)
            setattr(self, attr, lb)

    def _update_speed(self):
        cur = self.app.v_speed.get()
        for sp, b in self.speed_btns.items():
            try:
                b.configure(style='Tight.Accent.TButton' if sp == cur else 'Tight.TButton')
            except tk.TclError:
                pass

    def clear_all(self):
        st = self.st
        busy = len(st['sections']) > 1 or st['report'] is not None or st['tapper'].taps or self.app.v_mbpm.get()
        if busy and not messagebox.askyesno(t('tl.clear'), t('tl.clear_ask'), parent=self.app):
            return
        if st['listening']:
            self.toggle_listen()
        st['tapper'].clear()
        st['tap_song'] = None
        st['sections'] = [{'t': None, 'bpm': None, 'meter': 4}]
        st['sel'] = 0
        st['report'] = None
        st['report_key'] = None
        self._loading = True
        try:
            self.app.v_mbpm.set('')
            self.app.v_moff.set('')
            self.app.v_meter.set('4')
        finally:
            self._loading = False
        self._refresh_tap()
        self._fill_sections()
        self._show_report()
        self.app.notify(t('tl.cleared'), 'info')

    def on_show(self):
        self.page.focus_set()
        self.tick(force=True)

    def on_hide(self):
        if self.st['listening']:
            self.toggle_listen()

    def on_key(self, e):
        ks = e.keysym
        if ks in ('t', 'T'):
            self.tap()
            return True
        if ks == 'Escape':
            self.reset_taps()
            return True
        if ks == 'space':
            self.toggle_play()
            return True
        if ks in ('Left', 'Right') and not isinstance(e.widget, (ttk.Combobox, ttk.Treeview, ttk.Notebook)):
            self._seek_rel(-5 if ks == 'Left' else 5)
            return True
        if ks in ('Return', 'KP_Enter') and not isinstance(e.widget, (ttk.Treeview, ttk.Button)):
            self.run_check()
            return True
        if ks == 'm':
            self.app.toggle_metronome()
            return True
        if ks == 'M':
            self.app.cycle_metro_sound()
            return True
        if ks in ('a', 'A'):
            self.add_section()
            return True
        if ks in ('comma', 'period'):
            self.app.step_speed(-1 if ks == 'comma' else 1)
            return True
        return False

    def _ready(self):
        a = self.app
        return a.current is not None and a.player.samples is not None and a.player_path == a.current

    def toggle_play(self):
        if not self._ready():
            self.app.notify(t('tl.need_song'), 'warn')
            return
        self.app.player.toggle()
        self.tick(force=True)

    def _seek_rel(self, d):
        if self._ready():
            p = self.app.player
            p.seek(max(0.0, min(p.duration, p.time + d)))
            self.tick(force=True)

    def _seek(self, tm, play=False):
        if not self._ready():
            self.app.notify(t('tl.need_song'), 'warn')
            return
        p = self.app.player
        p.seek(max(0.0, min(p.duration, tm)))
        if play:
            p.play()
        self.tick(force=True)

    def tick(self, force=False):
        a = self.app
        f = a.current
        if f != self.st['song']:
            self.st['song'] = f
            if self.st['listening']:
                self.toggle_listen()
            self._show_report()
            force = True
        p = a.player
        ready = self._ready()
        tm = p.time if ready else 0.0
        state = (f, ready, round(tm, 2), p.playing)
        if not force and state == getattr(self, '_tstate', None):
            return
        self._tstate = state
        name = display_name(f) if f else t('tl.no_song')
        if f and not ready:
            name = '⏳  ' + name
        W_set(self.song_lbl, name)
        W_set(self.time_lbl, f'{fmt_time(tm)} / {fmt_time(p.duration)}' if ready else '')
        W_set(self.play_btn, '⏸' if p.playing and ready else '▶')
        self.cv.delete('ph')
        if ready and self._dur() > 0:
            x = self._x(tm)
            self.cv.create_line(x, 0, x, self.cv.winfo_height(), fill=W.PLAYHEAD, tags='ph')

    def tap(self):
        p = self.app.player
        song = self._ready() and p.playing
        now = p.time if song else time.perf_counter()
        tp = self.st['tapper']
        if self.st['tap_song'] is not None and self.st['tap_song'] != song:
            tp.clear()
        self.st['tap_song'] = song
        tp.tap(now)
        self._refresh_tap(flash=True)

    def reset_taps(self):
        self.st['tapper'].clear()
        self.st['tap_song'] = None
        self._refresh_tap()

    def _refresh_tap(self, flash=False):
        r = self.st['tapper'].result()
        n = len(self.st['tapper'].taps)
        if r is None:
            W_set(self.tap_big, '—')
            W_set(self.tap_info, t('tl.tap_start') if n == 0 else t('tl.tap_more'))
        else:
            W_set(self.tap_big, f'{r["bpm"]:.2f}')
            info = t('tl.tap_info', n=r['taps'], j=int(round(r['jitter_ms'])))
            if self.st['tap_song']:
                info += '  ·  ' + t('tl.tap_offset', ms=int(round(r['offset'] * 1000)))
            W_set(self.tap_info, info)
        if flash:
            self.tap_big.configure(foreground=W.ACCENT_HI)
            self.app.after(90, lambda: self.tap_big.winfo_exists() and self.tap_big.configure(foreground=W.ACCENT))

    def _sec(self):
        secs = self.st['sections']
        self.st['sel'] = max(0, min(self.st['sel'], len(secs) - 1))
        return secs[self.st['sel']]

    def _set_fields(self, sec):
        self._loading = True
        try:
            self.app.v_mbpm.set(fmt_num(sec['bpm']) if sec['bpm'] else '')
            self.app.v_moff.set(str(int(round(sec['t']))) if sec['t'] is not None else '')
            self.app.v_meter.set(str(sec['meter']))
        finally:
            self._loading = False
        self._update_calc()

    def _fill_sections(self, keep_fields=False):
        tv = self.sec_tree
        for i in tv.get_children():
            tv.delete(i)
        fits = self._section_fits()
        for i, s in enumerate(self.st['sections']):
            tv.insert('', 'end', iid=str(i), values=self._sec_row(i, s, fits))
        sel = str(self.st['sel'])
        if tv.exists(sel):
            tv.selection_set(sel)
            tv.see(sel)
        W_set(self.sec_lbl, t('tl.sec_label', n=self.st['sel'] + 1))
        if not keep_fields:
            self._set_fields(self._sec())

    def _sec_row(self, i, s, fits=None):
        start = fmt_osu_time(s['t']) if s['t'] is not None else '—'
        bpm = fmt_num(s['bpm'], 3) if s['bpm'] else '—'
        fit = f'{int(round(fits[i] * 100))}%' if fits and i < len(fits) and fits[i] is not None else ''
        return (i + 1, start, bpm, f'{s["meter"]}/4', fit)

    def _section_fits(self):
        rep = self._report()
        if rep is None or not rep.sections or self.st['report_key'][1:] != self._key():
            return None
        return [r.fit if len(r.times) else None for r in rep.sections]

    def _sec_selected(self):
        sel = self.sec_tree.selection()
        if not sel or not sel[0].isdigit():
            return
        i = int(sel[0])
        if i == self.st['sel'] and self.app.v_mbpm.get():
            return
        self.st['sel'] = i
        W_set(self.sec_lbl, t('tl.sec_label', n=i + 1))
        self._set_fields(self._sec())

    def _sec_go(self):
        s = self._sec()
        if s['t'] is not None:
            self._seek(max(0.0, s['t'] / 1000.0 - 1.0), play=True)

    def _sort_sections(self):
        secs = self.st['sections']
        cur = secs[self.st['sel']] if secs else None
        secs.sort(key=lambda s: (s['t'] is None, s['t'] if s['t'] is not None else 0.0))
        if cur is not None:
            self.st['sel'] = secs.index(cur)

    def add_section(self):
        secs = self.st['sections']
        base = self._sec()
        if not base['bpm']:
            self.app.notify(t('tl.bad_bpm'), 'warn')
            self.e_bpm.focus_set()
            return
        lines = [(s['t'] or 0.0, s['bpm'], s['meter']) for s in secs if s['bpm']]
        last = max(lines, key=lambda x: x[0])
        tm = None
        if self._ready():
            now = self.app.player.time * 1000.0
            cont = [ln for ln in lines if ln[0] <= now]
            ref = max(cont, key=lambda x: x[0]) if cont else lines[0]
            P = 60000.0 / ref[1]
            tm = ref[0] + round((now - ref[0]) / P) * P
            if any(abs(tm - ln[0]) < 1.0 for ln in lines):
                tm = None
            bpm, meter = ref[1], ref[2]
        if tm is None:
            P = 60000.0 / last[1]
            tm = last[0] + 4 * last[2] * P
            bpm, meter = last[1], last[2]
        new = {'t': float(round(tm)), 'bpm': bpm, 'meter': meter}
        secs.append(new)
        self.st['sel'] = len(secs) - 1
        self._sort_sections()
        self._fill_sections()
        self.e_bpm.focus_set()
        self.e_bpm.select_range(0, 'end')
        self.app.notify(t('tl.sec_added', n=self.st['sel'] + 1, ms=fmt_osu_time(new['t'])), 'info')
        self._after_timing_change()

    def del_section(self):
        secs = self.st['sections']
        if len(secs) <= 1:
            self.app.notify(t('tl.need_one'), 'warn')
            return
        secs.pop(self.st['sel'])
        self.st['sel'] = max(0, self.st['sel'] - 1)
        self._fill_sections()
        self._after_timing_change()

    def _set_sections(self, lines, msg):
        if not lines:
            return
        self.st['sections'] = [{'t': float(round(tm)), 'bpm': float(b), 'meter': int(m or 4)} for tm, b, m in lines]
        self.st['sel'] = 0
        self._sort_sections()
        self._fill_sections()
        self.app.notify(msg, 'ok')
        self._after_timing_change()

    def paste_sections(self):
        try:
            text = self.app.clipboard_get()
        except tk.TclError:
            text = ''
        reds = [tp for tp in parse_timing_text(text) if tp.uninherited and tp.beat_length > 0]
        if not reds:
            self.app.notify(t('tl.paste_none'), 'warn')
            return
        self._set_sections([(tp.time, 60000.0 / tp.beat_length, tp.meter) for tp in reds],
                           t('tl.pasted', n=len(reds)))

    def use_analysis(self):
        res = self.app._res()
        if res is None:
            self.app.notify(t('tl.no_analysis'), 'warn')
            return
        self._set_sections([(s.start * 1000.0, s.bpm, 4) for s in res.segments],
                           t('tl.from_analysis_done', n=len(res.segments)))

    def use_tap(self):
        r = self.st['tapper'].result()
        if r is None:
            self.app.notify(t('tl.tap_more'), 'warn')
            return
        sec = self._sec()
        self.app.v_mbpm.set(f'{r["bpm"]:.2f}')
        if self.st['tap_song']:
            ph = r['offset'] * 1000.0
            P = r['period'] * 1000.0
            if sec['t'] is not None and self.st['sel'] > 0:
                ph = ph + round((sec['t'] - ph) / P) * P
            self.app.v_moff.set(str(int(round(ph))))

    def _scale_bpm(self, k):
        b = _num(self.app.v_mbpm.get())
        if b:
            self.app.v_mbpm.set(fmt_num(b * k))

    def _wheel(self, e, w, small, big, direction=None):
        d = direction if direction is not None else (1 if e.delta > 0 else -1)
        step = big if e.state & 0x1 else small
        var = self.app.v_mbpm if w is self.e_bpm else self.app.v_moff
        v = _num(var.get())
        if v is None:
            return 'break'
        var.set(fmt_num(v + d * step, 3 if w is self.e_bpm else 0))
        return 'break'

    def _lines(self):
        out = []
        for s in self.st['sections']:
            if not s['bpm'] or not 10.0 <= s['bpm'] <= 2000.0:
                return None
            out.append(((s['t'] or 0.0) / 1000.0, float(s['bpm']), int(s['meter'])))
        out.sort(key=lambda x: x[0])
        return out

    def _key(self):
        ln = self._lines()
        return (tuple(ln) if ln else None, self._tol())

    def _tol(self):
        v = _num(self.app.v_tol.get())
        return v if v else 15.0

    def _fields_changed(self):
        if self._loading:
            return
        sec = self._sec()
        bpm = _num(self.app.v_mbpm.get())
        off = _num(self.app.v_moff.get())
        sec['bpm'] = bpm if bpm and bpm > 0 else None
        sec['t'] = off
        try:
            sec['meter'] = int(self.app.v_meter.get())
        except ValueError:
            sec['meter'] = 4
        i = str(self.st['sel'])
        if self.sec_tree.exists(i):
            self.sec_tree.item(i, values=self._sec_row(self.st['sel'], sec, self._section_fits()))
        self._update_calc()
        self._after_timing_change()

    def _after_timing_change(self):
        if self.st['listening']:
            self._apply_listen_grid()

    def _audio(self, f, samples):
        cur = self.st['audio']
        if cur is not None and cur[0] == f:
            return cur[1]
        a = checker.Audio(samples, SR)
        self.st['audio'] = (f, a)
        return a

    def _start(self, kind, fn):
        if self.st['busy']:
            return False
        if not self._ready():
            self.app.notify(t('tl.need_song'), 'warn')
            return False
        f, samples = self.app.current, self.app.player.samples
        self.st['busy'] = True
        self._set_busy(True)

        def work():
            try:
                res = fn(self._audio(f, samples))
            except Exception as ex:
                res = ex
            self.app.done.put(('tool', f, (kind, res)))

        threading.Thread(target=work, daemon=True).start()
        return True

    def _set_busy(self, on):
        W_set(self.busy_lbl, t('tl.working') if on else '')
        self.check_btn.configure(state='disabled' if on else 'normal')
        self.refine_btn.configure(state='disabled' if on else 'normal')

    def run_check(self):
        lines = self._lines()
        if lines is None:
            self.app.notify(t('tl.bad_bpm'), 'warn')
            for i, s in enumerate(self.st['sections']):
                if not s['bpm']:
                    self.st['sel'] = i
                    self._fill_sections()
                    break
            self.e_bpm.focus_set()
            return
        self._sort_sections()
        self._fill_sections(keep_fields=True)
        tol = self._tol()
        key = self._key()
        self.nb.select(0)
        self._start('check', lambda a: (key, checker.check_multi(a, lines, tol_ms=tol)))

    def refine_tap(self):
        r = self.st['tapper'].result()
        sec = self._sec()
        i = self.st['sel']
        lines = sorted(self.st['sections'], key=lambda s: s['t'] or 0.0)
        idx = lines.index(sec)
        lo = None if idx == 0 else (sec['t'] or 0.0) / 1000.0
        hi = (lines[idx + 1]['t'] / 1000.0) if idx + 1 < len(lines) and lines[idx + 1]['t'] is not None else None
        near = (sec['t'] / 1000.0) if sec['t'] is not None else None
        if r is not None:
            bpm = r['bpm']
            taps = self.st['tapper'].taps
            span = (taps[0] - 4.0, taps[-1] + 4.0) if self.st['tap_song'] else None
        elif sec['bpm']:
            bpm, span = sec['bpm'], None
        else:
            self.app.notify(t('tl.tap_more'), 'warn')
            return

        def fn(a):
            a0 = lo or 0.0
            a1 = hi if hi is not None else a.duration
            if span is not None:
                c = (span[0] + span[1]) / 2
                half = max(15.0, (span[1] - span[0]) / 2)
                t0, t1 = max(a0, c - half), min(a1, c + half)
                if t1 - t0 < 4.0:
                    t0, t1 = a0, a1
            else:
                t0, t1 = a0, a1
            return i, checker.refine(a, bpm, t0, t1, near=near, lo=lo, hi=hi)

        self._start('refine', fn)

    def on_done(self, f, kind, res):
        self.st['busy'] = False
        self._set_busy(False)
        if isinstance(res, Exception):
            self.app.notify(f'{t("error")}: {res}', 'error')
            return
        if f != self.app.current:
            return
        if kind == 'refine':
            i, (fb, ph) = res
            if i < len(self.st['sections']):
                self.st['sel'] = i
                sec = self.st['sections'][i]
                sec['bpm'], sec['t'] = float(round(fb, 3)), float(round(ph * 1000))
                self._fill_sections()
            self.app.notify(t('tl.refined', bpm=fmt_num(fb, 3), ms=int(round(ph * 1000))), 'ok')
            self.app.after(10, self.run_check)
            return
        key, rep = res
        self.st['report'] = rep
        self.st['report_key'] = (f,) + key
        self._fill_sections(keep_fields=True)
        self._show_report()

    def _report(self):
        rep = self.st['report']
        k = self.st['report_key']
        if rep is None or k is None or k[0] != self.app.current:
            return None
        return rep

    def _suggestions(self, rep):
        out = []
        for i, r in enumerate(rep.sections):
            if not len(r.times):
                continue
            db = r.fine_bpm - r.bpm
            do = (r.fine_offset - r.offset) * 1000.0
            if abs(db) >= 0.0005 or abs(do) >= 3.5:
                out.append((i, r, db, do))
        return out

    def _show_report(self):
        rep = self._report()
        for i in self.issues.get_children():
            self.issues.delete(i)
        self.apply_btn.pack_forget()
        if rep is None:
            W_set(self.summary, t('tl.empty'))
            self.summary.configure(foreground=W.MUTED)
            W_set(self.suggest_lbl, '')
            self._draw_plot()
            return
        nv = int(rep.valid.sum())
        bad = [it for it in rep.issues if it.kind != 'sync']
        sync = [it for it in rep.issues if it.kind == 'sync']
        lines = [t('tl.fit', fit=int(round(rep.fit * 100)), tol=fmt_num(rep.tol_ms, 0),
                   valid=int(round(100 * nv / max(1, len(rep.valid)))))]
        if rep.fit >= 0.85 and not bad:
            lines.append(t('tl.verdict_ok'))
            colour = W.GREEN
        elif bad:
            kinds = {it.kind for it in bad}
            parts = [t('tl.kl_' + k) for k in ('bpm', 'drift', 'jump') if k in kinds]
            lines.append(t('tl.verdict_bad', n=len(bad), kinds=', '.join(parts)))
            colour = W.WARN if rep.fit >= 0.6 else W.RED
        else:
            lines.append(t('tl.verdict_mid'))
            colour = W.WARN
        if sync:
            lines.append(t('tl.verdict_sync', n=len(sync)))
        if self.st['report_key'][1:] != self._key():
            lines.append(t('tl.stale'))
        W_set(self.summary, '\n'.join(lines))
        self.summary.configure(foreground=colour)
        sug = self._suggestions(rep)
        if sug:
            parts = []
            for i, r, db, do in sug[:3]:
                txt = t('tl.suggest', n=i + 1, bpm=fmt_num(r.fine_bpm), ms=int(round(r.fine_offset * 1000)),
                        fit=int(round(r.fine_fit * 100)))
                if abs(db) < 0.0005:
                    txt += ' · ' + t('tl.shift', d=f'{do:+.0f}')
                parts.append(txt)
            if len(sug) > 3:
                parts.append(t('tl.suggest_more', n=len(sug) - 3))
            W_set(self.suggest_lbl, '\n'.join(parts))
            self.suggest_lbl.configure(foreground=W.GREEN)
            self.apply_btn.pack(side='right')
        else:
            W_set(self.suggest_lbl, t('tl.best'))
            self.suggest_lbl.configure(foreground=W.MUTED)
        for i, it in enumerate(rep.issues):
            kind = t('tl.kind_' + it.kind)
            bpm = fmt_num(it.local_bpm, 2) if it.kind == 'bpm' else '—'
            self.issues.insert('', 'end', iid=str(i), values=(it.section + 1, fmt_time(it.start), fmt_time(it.end),
                                                              f'{it.error_ms:+.0f} ms', bpm, kind),
                               tags=('warn' if it.kind == 'sync' else 'red',))
        self._draw_plot()

    def apply_suggestion(self):
        rep = self._report()
        if rep is None:
            return
        secs = sorted(self.st['sections'], key=lambda s: s['t'] or 0.0)
        for i, r, db, do in self._suggestions(rep):
            if i < len(secs):
                fo = r.fine_offset * 1000.0
                if i == 0 and fo < 0:
                    fo -= math.floor(fo / (60000.0 / r.fine_bpm)) * (60000.0 / r.fine_bpm)
                secs[i]['bpm'] = float(round(r.fine_bpm, 3))
                secs[i]['t'] = float(round(fo))
        self._sort_sections()
        self._fill_sections()
        self.run_check()

    def _issue_go(self):
        rep = self._report()
        sel = self.issues.focus()
        if rep is None or not sel or not sel.isdigit():
            return
        it = rep.issues[int(sel)]
        self._seek(max(0.0, it.start - 2.0), play=True)

    def _geom(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        return w, h, 46, 10, 10, 20

    def _dur(self):
        rep = self._report()
        if rep is not None:
            return rep.duration
        p = self.app.player
        return p.duration if self._ready() else 0.0

    def _x(self, tm):
        w, h, L, R, T, B = self._geom()
        return L + (w - L - R) * tm / max(self._dur(), 1e-6)

    def _draw_wave(self, X, T, ph, L, pw):
        f = self.app.current
        peaks = self.app.waves.get(f) if f and self._ready() else None
        if peaks is None or not len(peaks):
            return
        peaks = np.asarray(peaks, dtype=np.float64)
        n = max(2, int(pw))
        idx = np.linspace(0, len(peaks) - 1, n)
        v = np.interp(idx, np.arange(len(peaks)), peaks)
        v = v / (float(v.max()) + 1e-9)
        xs = L + np.linspace(0, pw, n)
        mid = T + ph / 2
        amp = v * ph * 0.48
        pts = list(np.column_stack([xs, mid - amp]).ravel()) + list(np.column_stack([xs[::-1], (mid + amp)[::-1]]).ravel())
        self.cv.create_polygon(pts, fill=theme.blend(W.CARD2, W.FG, 0.09), outline='')

    def _draw_plot(self):
        cv = self.cv
        cv.delete('all')
        cv.configure(bg=W.CARD2)
        w, h, L, R, T, B = self._geom()
        if w < 50:
            return
        rep = self._report()
        dur = self._dur()
        pw, ph = w - L - R, h - T - B
        if dur <= 0:
            cv.create_text(w / 2, h / 2, text=t('tl.plot_empty'), fill=W.FAINT, font=W.nf(W.FONT, W.sz(10)))
            return

        def X(tm):
            return L + pw * tm / dur

        self._draw_wave(X, T, ph, L, pw)
        f = (W.FONT, W.sz(8))
        step = next((s for s in (5, 10, 15, 20, 30, 60, 120, 300) if dur / s <= 10), 600)
        for s in np.arange(0, dur, step):
            x = X(s)
            cv.create_line(x, T + ph, x, T + ph + 3, fill=W.FAINT)
            cv.create_text(x, T + ph + 4, text=f'{int(s // 60)}:{int(s % 60):02d}', anchor='n', fill=W.FAINT, font=f)
        lines = self._lines() or []
        last_lbl = -1e9
        for k, (st, bpm, meter) in enumerate(lines):
            if k == 0 and len(lines) == 1:
                break
            x = X(max(0.0, st))
            cv.create_line(x, T, x, T + ph, fill=theme.blend(W.CARD2, W.ACCENT, 0.55), dash=(3, 3))
            if x - last_lbl > 44:
                cv.create_text(x + 3, T + 1, text=fmt_num(bpm, 2), anchor='nw', fill=W.ACCENT, font=f)
                last_lbl = x
        if rep is None:
            cv.create_text(w / 2, T + ph / 2, text=t('tl.plot_empty'), fill=W.FAINT, font=W.nf(W.FONT, W.sz(10)))
            self.tick(force=True)
            return
        per = rep.periods if rep.periods is not None and len(rep.periods) else np.array([60.0 / rep.bpm])
        ymax = float(np.max(per)) * 500.0

        def Y(e):
            return T + ph * (ymax - e) / (2 * ymax)

        for it in rep.issues:
            col = theme.blend(W.CARD2, W.WARN if it.kind == 'sync' else W.RED, 0.14)
            cv.create_rectangle(X(it.start), T, X(it.end), T + ph, fill=col, outline='', stipple='gray50')
        band = theme.blend(W.CARD2, W.GREEN, 0.13)
        cv.create_rectangle(L, Y(rep.tol_ms), L + pw, Y(-rep.tol_ms), fill=band, outline='', stipple='gray75')
        cv.create_line(L, Y(0), L + pw, Y(0), fill=W.BORDER)
        for e in (ymax, ymax / 2, 0, -ymax / 2, -ymax):
            cv.create_text(L - 6, Y(e), text=f'{e:+.0f}' if e else '0', anchor='e', fill=W.FAINT, font=f)
        tm, er, v = rep.times, rep.errors, rep.valid
        sync = rep.sync
        ok = v & (np.abs(er) <= rep.tol_ms)
        groups = ((v & ~ok & ~sync, W.RED), (v & sync & ~ok, W.WARN), (ok, W.GREEN))
        r = 1.6 if len(tm) > 900 else 2.2
        for mask, col in groups:
            for x0, y0 in zip(X(tm[mask]), Y(er[mask])):
                cv.create_oval(x0 - r, y0 - r, x0 + r, y0 + r, fill=col, outline='')
        cv.create_text(L + 4, T + 12, text=t('tl.axis_late'), anchor='nw', fill=W.FAINT, font=f)
        cv.create_text(L + 4, T + ph - 2, text=t('tl.axis_early'), anchor='sw', fill=W.FAINT, font=f)
        self.tick(force=True)

    def _plot_time(self, x):
        dur = self._dur()
        if dur <= 0:
            return None
        w, h, L, R, T, B = self._geom()
        return min(dur, max(0.0, (x - L) / max(1, w - L - R) * dur))

    def _plot_click(self, e):
        tm = self._plot_time(e.x)
        if tm is not None:
            self._seek(max(0.0, tm - 1.0), play=self.app.player.playing)

    def _plot_motion(self, e):
        self.cv.delete('hover')
        tm = self._plot_time(e.x)
        if tm is None:
            return
        rep = self._report()
        txt = fmt_time(tm)
        x = e.x
        if rep is not None and len(rep.times):
            i = int(np.argmin(np.abs(rep.times - tm)))
            x = self._x(rep.times[i])
            txt = fmt_time(rep.times[i])
            txt += f'   {rep.errors[i]:+.0f} ms' if rep.valid[i] else '   ' + t('tl.no_hit')
        w = self.cv.winfo_width()
        anchor = 'ne' if x > w - 150 else 'nw'
        self.cv.create_line(x, 0, x, self.cv.winfo_height(), fill=W.FAINT, dash=(2, 3), tags='hover')
        self.cv.create_text(x + (-6 if anchor == 'ne' else 6), 4, text=txt, anchor=anchor, fill=W.FG,
                            font=W.nf(W.MONO, W.sz(9)), tags='hover')

    def _listen_label(self):
        W_set(self.listen_btn, ('■  ' + t('tl.listen_stop')) if self.st['listening'] else ('♪  ' + t('tl.listen')))

    def _apply_listen_grid(self):
        lines = self._lines()
        p = self.app.player
        if lines is None or p.samples is None:
            return
        segs = []
        for i, (st, bpm, meter) in enumerate(lines):
            P = 60.0 / bpm
            end = lines[i + 1][0] if i + 1 < len(lines) else p.duration
            start = st - math.floor(st / P) * P if i == 0 else st
            if end > start:
                segs.append(_Grid(start, end, bpm, meter))
        p.set_grid(segs)

    def toggle_listen(self):
        if not self.st['listening']:
            if self._lines() is None:
                self.app.notify(t('tl.bad_bpm'), 'warn')
                return
            if not self._ready():
                self.app.notify(t('tl.need_song'), 'warn')
                return
            self.st['listening'] = True
            self._apply_listen_grid()
            if not self.app.v_metro.get():
                self.app.toggle_metronome()
            self.app.notify(t('tl.listening'), 'info')
        else:
            self.st['listening'] = False
            self.app._sync_grid()
        try:
            self._listen_label()
        except tk.TclError:
            pass

    def copy_lines(self):
        lines = self._lines()
        if lines is None:
            self.app.notify(t('tl.bad_bpm'), 'warn')
            return
        rep = self._report()
        issues = ()
        if rep is not None and self.st['report_key'][1:] == self._key():
            issues = rep.issues
        out = checker.timing_lines(lines, issues)
        self.app._clip('\n'.join(out), t('tl.copied', n=len(out)))

    def _update_calc(self):
        sec = self._sec()
        bpm = sec['bpm'] if sec['bpm'] and 10.0 <= sec['bpm'] <= 2000.0 else None
        if bpm:
            W_set(self.snap_title, t('tl.snaps', bpm=fmt_num(bpm, 3)).upper())
            for lb, (d, ms) in zip(self.snap_lbls, checker.snap_table(bpm)):
                W_set(lb, f'1/{d:<3}{ms:9.2f} ms')
        else:
            W_set(self.snap_title, t('tl.snaps_none').upper())
            for lb in self.snap_lbls:
                W_set(lb, '')
        ref = _num(self.app.v_svref.get())
        if bpm and ref:
            W_set(self.sv_lbl, t('tl.sv_res', sv=f'{ref / bpm:.3f}', bpm=fmt_num(bpm, 2)))
        else:
            W_set(self.sv_lbl, t('tl.sv_none'))
        bl = _num(self.app.v_blen.get())
        if bl and bl > 0:
            W_set(self.blen_lbl, t('tl.blen_res', a=fmt_num(60000.0 / bl, 3), b=fmt_num(60000.0 / bl, 3)))
        else:
            W_set(self.blen_lbl, t('tl.blen_none'))
        ms = parse_time(self.app.v_conv.get())
        if ms is None:
            W_set(self.conv_lbl, t('tl.conv_none'))
            return
        txt = f'{int(round(ms))} ms  =  {fmt_osu_time(ms)}'
        lines = self._lines()
        if lines:
            k = max([i for i, ln in enumerate(lines) if ln[0] * 1000.0 <= ms] or [0])
            st, b, meter = lines[k]
            P = 60000.0 / b
            q = (ms - st * 1000.0) / P
            qr = round(q)
            rem = (q - qr) * P
            bar = math.floor(qr / meter) + 1
            beat = int(qr % meter) + 1
            txt += '\n' + t('tl.conv_beat', sec=k + 1, bar=bar, beat=beat, d=f'{rem:+.1f}')
        W_set(self.conv_lbl, txt)


def W_set(widget, text):
    try:
        if widget.cget('text') != text:
            widget.configure(text=text)
    except tk.TclError:
        pass
