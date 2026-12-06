import os
import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from . import widgets as W
from .i18n import t
from .mania import fmt_ms
from .widgets import BG, card

SAMPLESETS = ('Auto', 'Normal', 'Soft', 'Drum')
META_ROWS = (('Artist', 'ms.artist'), ('ArtistUnicode', 'ms.artist_u'), ('Title', 'ms.title'),
             ('TitleUnicode', 'ms.title_u'), ('Creator', 'ms.creator'), ('Version', 'ms.version'),
             ('Source', 'ms.source'), ('Tags', 'ms.tags'))


def _f(s):
    try:
        return float(str(s).replace(',', '.').strip())
    except ValueError:
        return None


def _num_text(v):
    return str(int(v)) if float(v).is_integer() else f'{v:g}'


class SongSetupDialog(tk.Toplevel):

    def __init__(self, app, editor):
        super().__init__(app)
        self.app, self.editor = app, editor
        c = editor.chart
        self.title(t('ms.title_win'))
        self.configure(bg=BG)
        self.transient(app)
        self.resizable(False, False)
        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('ms.title_win'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(box, text=os.path.basename(c.path) if c.path else c.display, style='Muted.TLabel').pack(
            anchor='w', pady=(0, 10))
        cols = ttk.Frame(box)
        cols.pack(fill='both', expand=True)
        left = card(cols, padding=(16, 12))
        left.pack(side='left', fill='both', expand=True)
        right = ttk.Frame(cols)
        right.pack(side='left', fill='y', padx=(12, 0))
        ttk.Label(left, text=t('ms.metadata').upper(), style='Card.H3.TLabel').grid(row=0, column=0, columnspan=2,
                                                                                   sticky='w', pady=(0, 6))
        self.vars = {}
        for i, (k, label) in enumerate(META_ROWS, start=1):
            ttk.Label(left, text=t(label), style='Card.Muted.TLabel').grid(row=i, column=0, sticky='w', pady=3,
                                                                          padx=(0, 12))
            v = tk.StringVar(value=c.meta.get(k, ''))
            e = ttk.Entry(left, textvariable=v, width=44)
            e.grid(row=i, column=1, sticky='we', pady=3)
            self.vars[k] = v
            v.trace_add('write', lambda *a: self._check())
            if k == 'Artist':
                self.first = e
        n = len(META_ROWS) + 1
        self.warn = ttk.Label(left, text='', style='Card.Warn.TLabel', wraplength=int(420 * W.SCALE), justify='left')
        self.warn.grid(row=n, column=0, columnspan=2, sticky='w', pady=(6, 0))
        others = c.set_files()
        self.v_sync = tk.BooleanVar(value=bool(c.sync_set or others))
        if others:
            ttk.Checkbutton(left, text=t('ms.sync', n=len(others)), variable=self.v_sync).grid(
                row=n + 1, column=0, columnspan=2, sticky='w', pady=(8, 0))
        self.others = others

        d = card(right, padding=(16, 12))
        d.pack(fill='x')
        ttk.Label(d, text=t('ms.difficulty').upper(), style='Card.H3.TLabel').grid(row=0, column=0, columnspan=2,
                                                                                  sticky='w', pady=(0, 6))
        self.v_hp = tk.StringVar(value=c.meta.get('HPDrainRate', '8'))
        self.v_od = tk.StringVar(value=c.meta.get('OverallDifficulty', '8'))
        for r, (label, var) in enumerate(((t('ms.hp'), self.v_hp), (t('ms.od'), self.v_od)), start=1):
            ttk.Label(d, text=label, style='Card.Muted.TLabel').grid(row=r, column=0, sticky='w', pady=3,
                                                                    padx=(0, 12))
            ttk.Spinbox(d, from_=0, to=10, increment=0.1, textvariable=var, width=7, format='%.1f').grid(
                row=r, column=1, sticky='w', pady=3)
        ttk.Label(d, text=t('ms.keys'), style='Card.Muted.TLabel').grid(row=3, column=0, sticky='w', pady=3)
        ttk.Label(d, text=f'{c.keys}K', style='Card.TLabel').grid(row=3, column=1, sticky='w', pady=3)

        a = card(right, padding=(16, 12))
        a.pack(fill='x', pady=(12, 0))
        ttk.Label(a, text=t('ms.audio').upper(), style='Card.H3.TLabel').grid(row=0, column=0, columnspan=3,
                                                                             sticky='w', pady=(0, 6))
        ttk.Label(a, text=t('ms.file'), style='Card.Muted.TLabel').grid(row=1, column=0, sticky='w', pady=3,
                                                                       padx=(0, 12))
        ttk.Label(a, text=c.meta.get('AudioFilename', '—'), style='Card.TLabel').grid(row=1, column=1, columnspan=2,
                                                                                     sticky='w', pady=3)
        self.v_prev = tk.StringVar(value=c.meta.get('PreviewTime', '-1'))
        self.v_lead = tk.StringVar(value=c.meta.get('AudioLeadIn', '0'))
        ttk.Label(a, text=t('ms.preview'), style='Card.Muted.TLabel').grid(row=2, column=0, sticky='w', pady=3)
        ttk.Entry(a, textvariable=self.v_prev, width=9).grid(row=2, column=1, sticky='w', pady=3)
        b = ttk.Button(a, text=t('ms.here'), command=self._preview_here)
        b.grid(row=2, column=2, sticky='w', padx=(6, 0))
        W.tip(b, t('ms.here_tip'))
        ttk.Label(a, text=t('ms.leadin'), style='Card.Muted.TLabel').grid(row=3, column=0, sticky='w', pady=3)
        ttk.Entry(a, textvariable=self.v_lead, width=9).grid(row=3, column=1, sticky='w', pady=3)
        ttk.Label(a, text=t('ms.sampleset'), style='Card.Muted.TLabel').grid(row=4, column=0, sticky='w', pady=3)
        cur = c.meta.get('SampleSet', 'Soft')
        self.v_ss = tk.StringVar(value=cur if cur in SAMPLESETS[1:] else 'Soft')
        ttk.Combobox(a, textvariable=self.v_ss, values=SAMPLESETS[1:], state='readonly', width=9).grid(
            row=4, column=1, columnspan=2, sticky='w', pady=3)

        btns = ttk.Frame(box)
        btns.pack(fill='x', pady=(14, 0))
        ttk.Button(btns, text=t('ed.apply'), style='Accent.TButton', command=self.apply).pack(side='right')
        ttk.Button(btns, text=t('cancel'), command=self.destroy).pack(side='right', padx=6)
        ttk.Label(btns, text=t('ms.undo_hint'), style='Faint.TLabel').pack(side='left')
        self.bind('<Return>', lambda e: self.apply())
        self.bind('<Escape>', lambda e: self.destroy())
        self._check()
        self.grab_set()
        self.first.focus_set()

    def _check(self):
        bad = [t(label) for k, label in META_ROWS if k in ('Artist', 'Title', 'Version', 'Creator')
               and any(ord(ch) > 126 for ch in self.vars[k].get())]
        self.warn.configure(text=t('ms.ascii', f=', '.join(bad)) if bad else '')

    def _preview_here(self):
        self.v_prev.set(str(int(round(self.editor.st.cursor))))

    def apply(self):
        c = self.editor.chart
        if c is None:
            self.destroy()
            return
        hp, od = _f(self.v_hp.get()), _f(self.v_od.get())
        prev, lead = _f(self.v_prev.get()), _f(self.v_lead.get())
        if hp is None or od is None or not (0 <= hp <= 10 and 0 <= od <= 10):
            self.app.notify(t('ms.bad_diff'), 'error')
            return
        if prev is None or lead is None or lead < 0 or prev < -1:
            self.app.notify(t('ms.bad_audio'), 'error')
            return
        changes = {}
        for k, v in self.vars.items():
            val = v.get().strip()
            if k in c.meta or val:
                changes[k] = val
        if not changes.get('Version'):
            self.app.notify(t('ms.need_version'), 'error')
            return
        changes['HPDrainRate'] = _num_text(round(hp, 1))
        changes['OverallDifficulty'] = _num_text(round(od, 1))
        changes['PreviewTime'] = str(int(round(prev)))
        changes['AudioLeadIn'] = str(int(round(lead)))
        changes['SampleSet'] = self.v_ss.get()
        changed = c.set_meta(changes)
        c.sync_set = bool(self.others) and self.v_sync.get()
        if changed:
            self.editor.changed()
            self.app.notify(t('ms.applied') + (' ' + t('ms.applied_sync', n=len(self.others)) if c.sync_set else ''),
                            'ok')
        self.destroy()


class TimingPanel(tk.Toplevel):

    def __init__(self, app, editor):
        super().__init__(app)
        self.app, self.editor = app, editor
        self.title(t('tp.title'))
        self.configure(bg=BG)
        self.transient(app)
        self.geometry(f'{int(1000 * W.SCALE)}x{int(580 * W.SCALE)}')
        self.minsize(int(900 * W.SCALE), int(460 * W.SCALE))
        self.rows = []
        self.sel_tp = None
        box = ttk.Frame(self, padding=16)
        box.pack(fill='both', expand=True)
        head = ttk.Frame(box)
        head.pack(fill='x')
        ttk.Label(head, text=t('tp.title'), style='H1.TLabel').pack(side='left')
        ttk.Label(head, text=t('tp.subtitle'), style='Muted.TLabel').pack(side='left', padx=(12, 0), pady=(6, 0))
        bar = ttk.Frame(box)
        bar.pack(fill='x', pady=(10, 8))
        ttk.Button(bar, text='+  ' + t('tp.add_red'), command=self.add_red).pack(side='left')
        ttk.Button(bar, text='+  ' + t('tp.add_green'), command=self.add_green).pack(side='left', padx=6)
        self.btn_del = ttk.Button(bar, text=t('tp.delete'), command=self.delete)
        self.btn_del.pack(side='left')
        ttk.Checkbutton(bar, text=t('ed.follow'), variable=editor.v_follow, style='Head.TCheckbutton',
                        command=lambda: setattr(editor.st, 'follow', editor.v_follow.get())).pack(side='left',
                                                                                                  padx=(12, 0))

        body = ttk.Frame(box)
        body.pack(fill='both', expand=True)
        lf = card(body, padding=(8, 8))
        lf.pack(side='left', fill='both', expand=True)
        sh = ttk.Frame(lf, style='Card.TFrame')
        sh.pack(side='bottom', fill='x', pady=(8, 0))
        ttk.Label(sh, text=t('tp.shift'), style='Card.Muted.TLabel').pack(side='left', padx=(4, 6))
        self.v_shift = tk.StringVar(value='0')
        ttk.Entry(sh, textvariable=self.v_shift, width=7).pack(side='left')
        ttk.Label(sh, text='ms', style='Card.Muted.TLabel').pack(side='left', padx=(4, 6))
        b = ttk.Button(sh, text=t('tp.shift_btn'), command=self.shift_all)
        b.pack(side='left')
        W.tip(b, t('tp.shift_tip'))
        frame, self.tv = W.tree(lf, (('time', t('tp.c_time'), 96), ('kind', t('tp.c_kind'), 70),
                                     ('value', t('tp.c_value'), 100), ('meter', t('tp.c_meter'), 64),
                                     ('ss', t('tp.c_ss'), 80), ('vol', t('tp.c_vol'), 72),
                                     ('kiai', t('tp.c_kiai'), 50)))
        frame.pack(fill='both', expand=True)
        self.tv.bind('<<TreeviewSelect>>', self._on_select)
        self.tv.bind('<Delete>', lambda e: self.delete())

        f = card(body, padding=(16, 12))
        f.pack(side='right', fill='y', padx=(12, 0))
        lf.pack_forget()
        lf.pack(side='left', fill='both', expand=True)
        self.kind_lbl = ttk.Label(f, text='', style='Card.H3.TLabel')
        self.kind_lbl.grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 8))
        self.v_time = tk.StringVar()
        self.v_value = tk.StringVar()
        self.v_meter = tk.StringVar(value='4')
        self.v_omit = tk.BooleanVar(value=False)
        self.v_ss = tk.StringVar(value='Auto')
        self.v_vol = tk.StringVar(value='100')
        self.v_kiai = tk.BooleanVar(value=False)
        ttk.Label(f, text=t('ed.red_time'), style='Card.Muted.TLabel').grid(row=1, column=0, sticky='w', pady=3,
                                                                           padx=(0, 10))
        self.e_time = ttk.Entry(f, textvariable=self.v_time, width=11)
        self.e_time.grid(row=1, column=1, sticky='w', pady=3)
        b = ttk.Button(f, text=t('ms.here'), command=self._time_here)
        b.grid(row=1, column=2, sticky='w', padx=(6, 0))
        W.tip(b, t('tp.here_tip'))
        self.value_lbl = ttk.Label(f, text='BPM', style='Card.Muted.TLabel')
        self.value_lbl.grid(row=2, column=0, sticky='w', pady=3)
        self.e_value = ttk.Entry(f, textvariable=self.v_value, width=11)
        self.e_value.grid(row=2, column=1, sticky='w', pady=3)
        ttk.Label(f, text=t('ed.red_meter'), style='Card.Muted.TLabel').grid(row=3, column=0, sticky='w', pady=3)
        self.sp_meter = ttk.Spinbox(f, from_=1, to=16, textvariable=self.v_meter, width=5)
        self.sp_meter.grid(row=3, column=1, sticky='w', pady=3)
        self.cb_omit = ttk.Checkbutton(f, text=t('tp.omit'), variable=self.v_omit)
        self.cb_omit.grid(row=4, column=0, columnspan=3, sticky='w', pady=(2, 6))
        ttk.Label(f, text=t('tp.c_ss'), style='Card.Muted.TLabel').grid(row=5, column=0, sticky='w', pady=3)
        ttk.Combobox(f, textvariable=self.v_ss, values=SAMPLESETS, state='readonly', width=9).grid(
            row=5, column=1, columnspan=2, sticky='w', pady=3)
        ttk.Label(f, text=t('tp.c_vol'), style='Card.Muted.TLabel').grid(row=6, column=0, sticky='w', pady=3)
        ttk.Spinbox(f, from_=5, to=100, increment=5, textvariable=self.v_vol, width=5).grid(row=6, column=1,
                                                                                         sticky='w', pady=3)
        ttk.Checkbutton(f, text=t('tp.kiai'), variable=self.v_kiai).grid(row=7, column=0, columnspan=3, sticky='w',
                                                                         pady=(6, 0))
        self.btn_apply = ttk.Button(f, text=t('ed.apply') + '  (Enter)', style='Accent.TButton', command=self.apply)
        self.btn_apply.grid(row=8, column=0, columnspan=3, sticky='we', pady=(14, 0))
        self.hint = ttk.Label(f, text='', style='Card.Faint.TLabel', wraplength=int(250 * W.SCALE), justify='left')
        self.hint.grid(row=9, column=0, columnspan=3, sticky='w', pady=(10, 0))
        self.bind('<Return>', lambda e: self.apply())
        self.bind('<KP_Enter>', lambda e: self.apply())
        self.bind('<Escape>', lambda e: self.destroy())
        self.bind('<Control-z>', lambda e: self._undo(False))
        self.bind('<Control-y>', lambda e: self._undo(True))
        self.bind('<Control-Z>', lambda e: self._undo(True))
        self.refresh(select_cursor=True)

    def _undo(self, redo):
        self.editor.undo(redo)
        return 'break'

    def _points(self):
        c = self.editor.chart
        return list(c.tps) if c is not None else []

    def refresh(self, select_cursor=False):
        if not self.winfo_exists():
            return
        c = self.editor.chart
        keep = self.sel_tp
        self.tv.delete(*self.tv.get_children())
        self.rows = self._points()
        target = None
        for k, tp in enumerate(self.rows):
            if tp.uninherited:
                kind, value, meter, tag = t('tp.red'), f'{tp.bpm:.6g} BPM', str(tp.meter), 'red'
            else:
                kind, value, meter, tag = t('tp.green'), f'×{tp.sv:.2f}', '', 'green'
            self.tv.insert('', 'end', iid=str(k), tags=(tag,),
                           values=(fmt_ms(tp.time), kind, value, meter, SAMPLESETS[tp.sample_set % 4],
                                   str(tp.volume), '✓' if tp.kiai else ''))
            if keep is not None and abs(tp.time - keep[0]) < 0.5 and tp.uninherited == keep[1]:
                target = k
        if target is None and select_cursor and c is not None and self.rows:
            cur = self.editor.st.cursor
            before = [k for k, tp in enumerate(self.rows) if tp.time <= cur + 0.5]
            target = before[-1] if before else 0
        if target is not None:
            self.tv.selection_set(str(target))
            self.tv.see(str(target))
        else:
            self._fill(None)

    def _selected(self):
        sel = self.tv.selection()
        if not sel:
            return None
        k = int(sel[0])
        return self.rows[k] if k < len(self.rows) else None

    def _on_select(self, _e=None):
        tp = self._selected()
        self._fill(tp)
        if tp is not None and not self.editor.playing():
            self.editor.set_cursor(tp.time)

    def _fill(self, tp):
        state = 'normal' if tp is not None else 'disabled'
        self.btn_apply.configure(state=state)
        self.btn_del.configure(state=state)
        if tp is None:
            self.sel_tp = None
            self.kind_lbl.configure(text='')
            self.hint.configure(text=t('tp.pick'))
            return
        self.sel_tp = (tp.time, tp.uninherited)
        self.v_time.set(f'{tp.time:g}')
        self.v_ss.set(SAMPLESETS[tp.sample_set % 4])
        self.v_vol.set(str(tp.volume))
        self.v_kiai.set(tp.kiai)
        if tp.uninherited:
            self.kind_lbl.configure(text=t('tp.red_point').upper())
            self.value_lbl.configure(text='BPM')
            self.v_value.set(f'{tp.bpm:.6g}')
            self.v_meter.set(str(tp.meter))
            self.v_omit.set(bool(tp.effects & 8))
            self.sp_meter.configure(state='normal')
            self.cb_omit.configure(state='normal')
            self.hint.configure(text=t('tp.red_hint'))
        else:
            self.kind_lbl.configure(text=t('tp.green_point').upper())
            self.value_lbl.configure(text=t('tp.sv'))
            self.v_value.set(f'{tp.sv:.4g}')
            self.sp_meter.configure(state='disabled')
            self.cb_omit.configure(state='disabled')
            self.hint.configure(text=t('tp.green_hint'))

    def _time_here(self):
        self.v_time.set(str(int(round(self.editor.st.cursor))))

    def apply(self):
        c = self.editor.chart
        tp = self._selected()
        if c is None or tp is None:
            return
        tm, val, vol = _f(self.v_time.get()), _f(self.v_value.get()), _f(self.v_vol.get())
        meter = _f(self.v_meter.get()) if tp.uninherited else tp.meter
        if tm is None or val is None or vol is None or meter is None:
            self.app.notify(t('ed.red_bad'), 'error')
            return
        ss = SAMPLESETS.index(self.v_ss.get()) if self.v_ss.get() in SAMPLESETS else tp.sample_set
        vol = int(max(5, min(100, round(vol))))
        effects = (tp.effects & ~1) | (1 if self.v_kiai.get() else 0)
        if tp.uninherited:
            if not 5 <= val <= 2000:
                self.app.notify(t('ed.red_bad'), 'error')
                return
            effects = (effects & ~8) | (8 if self.v_omit.get() else 0)
            meter = int(max(1, min(16, round(meter))))
            bl = 60000.0 / val
            timing = abs(tm - tp.time) > 1e-6 or abs(bl - tp.beat_length) > 1e-9 or meter != tp.meter
            extra = ss != tp.sample_set or vol != tp.volume or effects != tp.effects
            if not timing and not extra:
                return
            i = next(k for k, r in enumerate(c.reds) if r is tp)
            base = c.snapshot()
            c.push()
            if timing:
                c.edit_red(i, base, time=tm, beat_length=bl, meter=meter, move_notes=self.editor.st.follow)
            if extra:
                r = c.reds[i]
                c.swap_point(r, replace(r, sample_set=ss, volume=vol, effects=effects, raw=None))
            self.sel_tp = (c.reds[i].time, True)
        else:
            if not 0.01 <= val <= 10:
                self.app.notify(t('tp.bad_sv'), 'error')
                return
            new = replace(tp, time=float(round(tm)), beat_length=round(-100.0 / val, 8), sample_set=ss, volume=vol,
                          effects=effects, raw=None)
            if new == tp:
                return
            c.push()
            c.swap_point(tp, new)
            self.sel_tp = (new.time, False)
        self.editor.changed()
        self.app.notify(t('tp.applied'), 'ok')

    def add_red(self):
        c = self.editor.chart
        if c is None:
            return
        n = len(c.reds)
        self.editor.add_red()
        if len(c.reds) > n:
            self.sel_tp = (float(round(c.snap(self.editor.st.cursor, self.editor.st.div))), True)
            self.refresh()

    def add_green(self):
        c = self.editor.chart
        if c is None:
            return
        tm = c.snap(self.editor.st.cursor, self.editor.st.div)
        prev = [tp for tp in c.tps if tp.time <= tm + 0.5 and not tp.uninherited]
        new = c.add_green(tm, prev[-1].sv if prev else 1.0)
        if new is None:
            self.app.notify(t('tp.green_exists'), 'info')
            return
        self.sel_tp = (new.time, False)
        self.editor.changed()
        self.app.notify(t('tp.green_added', t=fmt_ms(new.time)), 'ok')

    def delete(self):
        c = self.editor.chart
        tp = self._selected()
        if c is None or tp is None:
            return
        if tp.uninherited and len(c.reds) < 2:
            self.app.notify(t('ed.red_last'), 'info')
            return
        if c.delete_point(tp):
            self.sel_tp = None
            self.editor.changed()
            self.app.notify(t('tp.deleted', t=fmt_ms(tp.time)), 'ok')

    def shift_all(self):
        c = self.editor.chart
        dt = _f(self.v_shift.get())
        if c is None or dt is None or abs(dt) < 0.5:
            return
        if c.shift_all(dt):
            if self.sel_tp:
                self.sel_tp = (self.sel_tp[0] + round(dt), self.sel_tp[1])
            self.editor.changed()
            self.app.notify(t('tp.shifted', d=f'{round(dt):+.0f}'), 'ok')
