import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np


from . import dragdrop, i18n, platform_utils as PU, sp, theme
from . import widgets as W
from .cli import AUDIO_EXT, collect, fmt_bpm, fmt_time, group_changes, same_bpm, to_dict
from .core import Params, analyze_file
from .db import Database
from .editor import EditorPage
from .help import HelpPage
from .tools import ToolsPage
from .patterns import PatternsPage
from .i18n import t
from .osu import (OsuMap, bpm_durations, dominant_bpm, find_maps, normalize, parse_timing_text, sort_points,
                  sv_effects, timing_from_segments)
from .player import METRO_SOUNDS, SR, Player
from .region import find_tempo
from .widgets import (ACCENT, ACCENT_HI, BG, CARD, CARD2, FAINT, FG, MUTED, RED, BpmGraph, CommandPalette, ShortcutsDialog,
                      Toast, apply_theme, card, display_name, focus_first_item, listbox, tip, tree)

APP_NAME = 'osu! BPM Analizer'
LIVE_RE = re.compile(r'(\blive\b|ライブ|directo|en vivo)', re.IGNORECASE)
SENS = {'low': 0.6, 'normal': 1.0, 'high': 1.6}
SPEEDS = ('25%', '50%', '75%', '100%', '125%', '150%', '200%')
WAVE_FILTERS = ('all', 'low', 'high')
PAGES = (('analyzer', '♪', 'nav.analyzer'), ('editor', '✎', 'nav.editor'), ('tools', '⌖', 'nav.tools'),
         ('patterns', '▦', 'nav.patterns'), ('normalizer', '≈', 'nav.normalizer'),
         ('history', '◷', 'nav.history'), ('settings', '⚙', 'nav.settings'), ('help', '?', 'nav.help'))


def _default_songs_dir():
    for d in PU.songs_dir_candidates():
        if os.path.isdir(d):
            return d
    return ''


def _is_text_input(w):
    return isinstance(w, (tk.Entry, ttk.Entry, tk.Text, tk.Spinbox))


def fmt_octave(x):
    return {0.25: '¼', 0.5: '½', 0.75: '¾'}.get(x, f'{x:g}')


def _ms(ms):
    return f'{fmt_time(ms / 1000.0)}  ({int(round(ms))})'


class App(tk.Tk):
    def __init__(self, files=(), db_path=None):
        super().__init__()
        self.db = Database(db_path)
        i18n.set_lang(self.db.get('lang', i18n.DEFAULT))
        self.title(APP_NAME)
        PU.setup_tk(self)
        self._base_scaling = float(self.tk.call('tk', 'scaling'))
        W.PX = self._base_scaling
        scale = self.db.get('ui_scale', 1.0)
        theme.apply(self.db.get('theme', theme.DEFAULT), self.db.get('accent', '') or '',
                    scale if scale in theme.SCALES else 1.0)
        self.tk.call('tk', 'scaling', self._base_scaling * theme.current['scale'])
        self.geometry(self.db.get('geometry', '1240x800'))
        if self.db.get('zoomed', False):
            try:
                self.state('zoomed')
            except tk.TclError:
                pass
        self.minsize(980, 640)
        self.configure(bg=BG)
        self._set_icon()
        apply_theme(self)

        self.results = {}
        self.order = []
        self.visible = []
        self.current = None
        self.jobs = queue.Queue()
        self.done = queue.Queue()
        self.busy = False
        self.player = Player()
        self.player_path = None
        self.waves = {}
        self.page = self.db.get('page', 'analyzer')
        if not files and not self.db.get('help_seen', False):
            self.page = 'help'
            self.db.set('help_seen', True)
        self.palette = None
        self.nmap = None
        self.diffs = []
        self.paste_text = ''
        self.norm_rows = None
        self.sv_dialog = None
        self.tempo_dialog = None
        self.tempo_busy = False
        self.v_speed = tk.StringVar(value='100%')
        self.v_speed.trace_add('write', lambda *a: self._speed_changed())

        self.v_filter = tk.StringVar()
        self.v_metro = tk.BooleanVar(value=False)
        self.v_msound = tk.StringVar()
        self.v_vol = tk.DoubleVar(value=self.db.get('volume', 80))
        self.v_status = tk.StringVar(value='')
        self.sens_code = self.db.get('sensitivity', 'normal')
        self.v_center = tk.StringVar(value=str(self.db.get('center', int(Params.prior_center))))
        self.v_songs = tk.StringVar(value=self.db.get('songs_dir', _default_songs_dir()))
        self.v_map = tk.StringVar()
        self.v_diff = tk.StringVar()
        self.v_ref = tk.StringVar()
        self.v_svmode = tk.StringVar(value=self.db.get('norm_svmode', 'keep'))
        self.v_source = tk.StringVar(value='map')
        self.v_output = tk.StringVar(value=self.db.get('norm_output', 'new'))
        self.v_name = tk.StringVar()
        self.v_live = tk.BooleanVar(value=False)
        self.song_modes = self.db.get('song_modes', {}) or {}
        self.song_octave = self.db.get('song_octave', {}) or {}
        self.player.music_vol = self.v_vol.get() / 100
        snd = self.db.get('metro_sound', 'drum')
        self.player.set_metro_sound(snd)
        self.v_msound.set(t('ms.' + self.player.metro_sound))
        self.v_vol.trace_add('write', lambda *a: self._volume_changed())
        self.v_center.trace_add('write', lambda *a: self._save_center())
        self.v_songs.trace_add('write', lambda *a: self.db.set('songs_dir', self.v_songs.get()))
        self.v_filter.trace_add('write', lambda *a: self._refresh_list())
        self.v_svmode.trace_add('write', lambda *a: self.db.set('norm_svmode', self.v_svmode.get()))
        self.v_output.trace_add('write', lambda *a: self.db.set('norm_output', self.v_output.get()))

        self.toast = Toast(self)
        self._build_commands()
        self._build_ui()
        self._load_library()

        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._poll)
        self.after(40, self._tick)
        self.after(1500, lambda: threading.Thread(target=sp.warm, daemon=True).start())
        self.bind_all('<Key>', self._on_key)
        self.bind_all('<KeyRelease>', self._on_key_release)
        self.protocol('WM_DELETE_WINDOW', self.quit_app)
        self.bind_class('Toplevel', '<Map>', lambda e: PU.set_titlebar(e.widget, W.DARK), add='+')
        self.after(10, lambda: PU.set_titlebar(self, W.DARK))
        try:
            dragdrop.enable(self, self._dropped)
        except Exception:
            pass
        if files:
            self._dropped(files)

    def _set_icon(self):
        base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self._logo_img = None
        try:
            self._logo_img = tk.PhotoImage(file=os.path.join(base, 'logo.png'))
        except tk.TclError:
            pass
        ico = os.path.join(base, 'icono.ico')
        png = os.path.join(base, 'icono.png')
        if sys.platform == 'win32' and os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
                return
            except tk.TclError:
                pass
        if os.path.exists(png):
            try:
                self._icon_img = tk.PhotoImage(file=png)
                self.iconphoto(True, self._icon_img)
            except tk.TclError:
                pass

    def quit_app(self):
        if hasattr(self, 'editor') and not self.editor.confirm_discard():
            return
        try:
            if self.state() == 'normal':
                self.db.set('geometry', self.geometry())
            self.db.set('zoomed', self.state() == 'zoomed')
            self.db.set('page', self.page)
            self.db.set('volume', int(self.v_vol.get()))
        except Exception:
            pass
        self.player.close()
        self.db.close()
        for job in self.tk.call('after', 'info'):
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self.destroy()

    def params(self, f=None):
        try:
            center = float(self.v_center.get())
        except ValueError:
            center = Params.prior_center
        return Params(prior_center=min(260.0, max(60.0, center)),
                      switch_penalty=Params.switch_penalty / SENS.get(self.sens_code, 1.0),
                      live=bool(f) and self.is_live(f), octave=self.octave_of(f) if f else 1.0)

    def is_live(self, f):
        mode = self.song_modes.get(f)
        if mode is not None:
            return mode == 'live'
        return bool(LIVE_RE.search(display_name(f)) or LIVE_RE.search(os.path.basename(os.path.dirname(f))))

    def toggle_live(self):
        f = self.current
        if not f:
            return
        self.song_modes[f] = 'studio' if self.is_live(f) else 'live'
        self.db.set('song_modes', self.song_modes)
        self.v_live.set(self.is_live(f))
        self.notify(t('an.live_on') if self.is_live(f) else t('an.live_off'), 'info')
        self._reload(f)

    def octave_of(self, f):
        try:
            return float(self.song_octave.get(f, 1.0))
        except (TypeError, ValueError):
            return 1.0

    def change_octave(self, mult):
        f = self.current
        if not f:
            return
        new = min(4.0, max(0.25, self.octave_of(f) * mult))
        if new == self.octave_of(f):
            return
        if new == 1.0:
            self.song_octave.pop(f, None)
        else:
            self.song_octave[f] = new
        self.db.set('song_octave', self.song_octave)
        self._octave_label()
        self.notify(t('an.octave_set', x=fmt_octave(new)), 'info')
        self._reload(f)

    def _octave_label(self):
        x = self.octave_of(self.current) if self.current else 1.0
        self.btn_half.configure(style='Accent.TButton' if x < 1.0 else 'TButton')
        self.btn_double.configure(style='Accent.TButton' if x > 1.0 else 'TButton')

    def _reload(self, f):
        cached = self.db.cached(f, self.params(f))
        if cached is not None:
            self.results[f] = cached
            self._update_row(f)
            self._show_current()
        else:
            self.add_files([f], force=True)

    def _save_center(self):
        try:
            self.db.set('center', int(float(self.v_center.get())))
        except ValueError:
            pass

    def _volume_changed(self):
        try:
            v = float(self.v_vol.get())
        except (ValueError, tk.TclError):
            return
        self.player.music_vol = v / 100
        if hasattr(self, 'vol_lbl') and self.vol_lbl.winfo_exists():
            self.vol_lbl.configure(text=f'{int(v)}%')

    def notify(self, text, kind='info'):
        self.toast.show(text, kind)

    def _build_commands(self):
        an = lambda fn: (lambda: (self.show_page('analyzer', focus=False), fn()))
        self.commands = [
            ('cmd.open', 'Ctrl+O', self.open_files, ('o', False)),
            ('cmd.open_folder', 'Ctrl+Shift+O', self.open_folder, ('o', True)),
            ('cmd.go_analyzer', 'Ctrl+1', lambda: self.show_page('analyzer'), ('1', False)),
            ('cmd.go_normalizer', 'Ctrl+2', lambda: self.show_page('normalizer'), ('2', False)),
            ('cmd.go_history', 'Ctrl+3', lambda: self.show_page('history'), ('3', False)),
            ('cmd.go_settings', 'Ctrl+4', lambda: self.show_page('settings'), ('4', False)),
            ('cmd.go_editor', 'Ctrl+E', lambda: self.show_page('editor'), ('e', False)),
            ('cmd.go_tools', 'Ctrl+5', lambda: self.show_page('tools'), ('5', False)),
            ('cmd.go_patterns', 'Ctrl+6', lambda: self.show_page('patterns'), ('6', False)),
            ('cmd.open_wiki', '', lambda: self.patterns.open_wiki(), None),
            ('cmd.search', 'Ctrl+F', self.focus_filter, ('f', False)),
            ('cmd.reanalyze', 'Ctrl+R', self.reanalyze, ('r', False)),
            ('cmd.copy_changes', 'Ctrl+Shift+C', self.copy_changes, ('c', True)),
            ('cmd.copy_tp', 'Ctrl+Shift+T', self.copy_osu, ('t', True)),
            ('cmd.save_json', 'Ctrl+S', self.save_json, ('s', False)),
            ('cmd.normalize', 'Ctrl+N', self.normalize_current_song, ('n', False)),
            ('cmd.normalize_sv', 'Ctrl+Shift+N', self.open_sv_dialog, ('n', True)),
            ('cmd.preview', 'Ctrl+P', lambda: (self.show_page('normalizer', focus=False), self.norm_preview()),
             ('p', False)),
            ('cmd.apply', 'Ctrl+Enter', lambda: (self.show_page('normalizer', focus=False), self.norm_apply()),
             ('return', False)),
            ('cmd.play', 'Space', an(self.toggle_play), 'space'),
            ('cmd.back', '←', an(lambda: self.seek_rel(-5)), 'Left'),
            ('cmd.fwd', '→', an(lambda: self.seek_rel(5)), 'Right'),
            ('cmd.prev_change', 'PgUp', an(lambda: self.jump_change(-1)), 'Prior'),
            ('cmd.next_change', 'PgDn', an(lambda: self.jump_change(1)), 'Next'),
            ('cmd.restart', 'Home', an(lambda: self.seek(0.0)), 'Home'),
            ('cmd.metronome', 'M', an(self.toggle_metronome), 'm'),
            ('cmd.metro_sound', 'Shift+M', self.cycle_metro_sound, 'M'),
            ('cmd.vol_up', '+', an(lambda: self.v_vol.set(min(100, self.v_vol.get() + 10))), 'plus'),
            ('cmd.vol_down', '−', an(lambda: self.v_vol.set(max(0, self.v_vol.get() - 10))), 'minus'),
            ('cmd.remove', 'Delete', an(self.remove_current), 'Delete'),
            ('cmd.live', 'L', an(self.toggle_live), 'l'),
            ('cmd.half', 'H', an(lambda: self.change_octave(0.5)), 'h'),
            ('cmd.double', 'D', an(lambda: self.change_octave(2.0)), 'd'),
            ('cmd.zoom_in', 'Z', an(lambda: self.graph.zoom(0.5)), 'z'),
            ('cmd.zoom_out', 'X', an(lambda: self.graph.zoom(2.0)), 'x'),
            ('cmd.zoom_reset', '0', an(lambda: self.graph.reset_zoom()), '0'),
            ('cmd.find_bpm', 'B', an(self.find_bpm), 'b'),
            ('cmd.clear_sel', 'Esc', an(lambda: self.graph.clear_selection()), 'Escape'),
            ('cmd.speed_down', ',', an(lambda: self.step_speed(-1)), 'comma'),
            ('cmd.speed_up', '.', an(lambda: self.step_speed(1)), 'period'),
            ('cmd.wave_filter', 'W', an(self.cycle_wave_filter), 'w'),
            ('cmd.language', 'Ctrl+L', self.toggle_language, ('l', False)),
            ('cmd.theme_next', 'Ctrl+Shift+L', self.next_theme, ('l', True)),
            ('ed.k_place', t('ed.k_place_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_hold', t('ed.k_hold_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_erase', t('ed.k_erase_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_select', t('ed.k_select_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_columns', t('ed.k_columns_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_record', t('ed.k_record_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_move', '↑ ↓  /  ' + t('ed.wheel'), lambda: self.show_page('editor'), None),
            ('ed.k_measure', 'PgUp / PgDn', lambda: self.show_page('editor'), None),
            ('ed.k_snap', '← →  /  Shift+' + t('ed.wheel'), lambda: self.show_page('editor'), None),
            ('ed.k_zoom', 'Ctrl+' + t('ed.wheel') + '  /  + −', lambda: self.show_page('editor'), None),
            ('ed.k_nudge', 'Shift+↑ ↓ ← →', lambda: self.show_page('editor'), None),
            ('ed.k_undo', 'Ctrl+Z / Ctrl+Y', lambda: self._ed('undo'), None),
            ('ed.k_copy', 'Ctrl+C / X / V', lambda: self._ed('copy'), None),
            ('ed.k_all', 'Ctrl+A', lambda: self._ed('select_all'), None),
            ('ed.k_mirror', 'Ctrl+H', lambda: self._ed('mirror'), None),
            ('ed.k_delete', 'Del / Supr', lambda: self._ed('delete_selection'), None),
            ('ed.k_ticks', 'F3 / F4', lambda: self._ed('toggle_ticks'), None),
            ('ed.k_save', 'Ctrl+S', lambda: self._ed('save'), None),
            ('ed.k_timing_drag', t('ed.k_timing_drag_keys'), lambda: self.show_page('editor'), None),
            ('ed.k_red_add', 'T', lambda: self._ed('add_red'), None),
            ('ed.k_red_edit', 'Ctrl+T', lambda: self._ed('edit_red_dialog'), None),
            ('ed.k_offset', 'Ctrl+← →', lambda: self.show_page('editor'), None),
            ('ed.k_bpm', 'Ctrl+↑ ↓', lambda: self.show_page('editor'), None),
            ('ed.k_find', 'Ctrl+G', lambda: self._ed('find_bpm'), None),
            ('ed.k_red_del', 'Ctrl+Del', lambda: self._ed('delete_red'), None),
            ('ed.k_kiai', 'Ctrl+I', lambda: self._ed('toggle_kiai'), None),
            ('ed.k_close', 'Ctrl+W', lambda: self._ed('close_chart'), None),
            ('ed.k_bookmark', 'Ctrl+B', lambda: self._ed('toggle_bookmark'), None),
            ('ed.k_bm_del', 'Ctrl+Shift+B', lambda: self._ed('delete_bookmark'), None),
            ('ed.k_bm_kiai', '', lambda: self._ed('kiai_from_bookmarks'), None),
            ('ed.k_pattern', 'F6', lambda: self._ed('toggle_pattern_panel'), None),
            ('ed.k_ref', 'F7', lambda: self._ed('toggle_ref'), None),
            ('ed.k_setup', 'F5', lambda: self._ed('song_setup'), None),
            ('ed.k_timing', 'F8', lambda: self._ed('timing_panel'), None),
            ('tl.k_tap', 'T', lambda: self._tl('tap'), None),
            ('tl.k_reset', 'Esc', lambda: self._tl('reset_taps'), None),
            ('tl.k_play', 'Space', lambda: self._tl('toggle_play'), None),
            ('tl.k_seek', '← →', lambda: self.show_page('tools'), None),
            ('tl.k_check', 'Enter', lambda: self._tl('run_check'), None),
            ('tl.k_add', 'A', lambda: self._tl('add_section'), None),
            ('tl.k_speed', ', .', lambda: self.show_page('tools'), None),
            ('tl.k_metro', 'M', lambda: self.show_page('tools'), None),
            ('tl.k_wheel', t('tl.k_wheel_keys'), lambda: self.show_page('tools'), None),
            *[('cmdt.' + name, '', lambda n=name: self.set_theme(n), None) for name in theme.ORDER],
            ('cmd.palette_name', 'Ctrl+K', self.open_palette, ('k', False)),
            ('cmd.go_help', 'F1', lambda: self.show_page('help'), 'F1'),
            ('cmd.shortcuts', 'F2', self.show_shortcuts, 'F2'),
            ('cmd.quit', 'Ctrl+Q', self.quit_app, ('q', False)),
        ]
        self.ctrl_keys = {k: fn for _, _, fn, k in self.commands if isinstance(k, tuple)}
        self.ctrl_keys[('kp_enter', False)] = self.ctrl_keys[('return', False)]
        self.single_keys = {k: fn for _, _, fn, k in self.commands if isinstance(k, str)}
        self.single_keys.update({'L': self.single_keys['l'], 'KP_Add': self.single_keys['plus'],
                                 'equal': self.single_keys['plus'], 'KP_Subtract': self.single_keys['minus'],
                                 'Z': self.single_keys['z'], 'X': self.single_keys['x'],
                                 'B': self.single_keys['b'], 'W': self.single_keys['w'],
                                 'H': self.single_keys['h'], 'D': self.single_keys['d'],
                                 'KP_0': self.single_keys['0'], 'KP_Insert': self.single_keys['0']})

    def _on_key(self, e):
        if self.palette is not None:
            return
        try:
            if e.widget.winfo_toplevel() is not self:
                return
        except (AttributeError, KeyError, tk.TclError):
            return
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        ks = e.keysym
        if self.page == 'editor' and not _is_text_input(e.widget) and not e.state & PU.ALT_MASK:
            if self.editor.on_key(e):
                return 'break'
        if ctrl:
            fn = self.ctrl_keys.get((ks.lower(), shift))
            if fn:
                fn()
                return 'break'
            return
        if e.state & PU.ALT_MASK:
            return
        if ks == 'F1':
            self.show_page('help')
            return 'break'
        if ks == 'F2':
            self.show_shortcuts()
            return 'break'
        if self.page == 'tools' and not _is_text_input(e.widget) and hasattr(self, 'tools'):
            if self.tools.on_key(e):
                return 'break'
            return
        if _is_text_input(e.widget) or self.page != 'analyzer':
            return
        if ks == 'space' and isinstance(e.widget, (ttk.Button, ttk.Checkbutton, ttk.Radiobutton, tk.Button)):
            return
        if ks in ('Left', 'Right') and isinstance(e.widget, (ttk.Scale, tk.Scale, ttk.Notebook)):
            return
        fn = self.single_keys.get(ks)
        if fn:
            fn()
            return 'break'

    def _on_key_release(self, e):
        if self.page == 'editor' and hasattr(self, 'editor'):
            try:
                if e.widget.winfo_toplevel() is not self:
                    return
            except (AttributeError, KeyError, tk.TclError):
                return
            self.editor.on_key_release(e)

    def _tl(self, name):
        self.show_page('tools', focus=False)
        getattr(self.tools, name)()

    def show_pattern(self, key):
        self.show_page('editor', focus=False)
        self.editor.show_pattern(key)

    def _ed(self, name):
        self.show_page('editor', focus=False)
        getattr(self.editor, name)()

    def editor_audio(self, audio):
        audio = os.path.normpath(audio)
        self.ed.audio = audio
        if audio not in self.order:
            self.add_files([audio])
        else:
            self.select(audio)
        if self.player_path != audio:
            self._load_player(audio)

    def editor_ready(self):
        a = getattr(getattr(self, 'ed', None), 'audio', None)
        p = self.player
        return bool(a) and p.samples is not None and p.path is not None and \
            os.path.normcase(os.path.normpath(p.path)) == os.path.normcase(a)

    def editor_loading(self):
        a = getattr(getattr(self, 'ed', None), 'audio', None)
        return bool(a) and not self.editor_ready()

    def open_palette(self):
        if self.palette is not None:
            self.palette.close()
            return
        cmds = [(t(k), keys, fn) for k, keys, fn, _ in self.commands if k != 'cmd.palette_name']
        self.palette = CommandPalette(self, cmds, on_close=self._palette_closed)

    def _palette_closed(self):
        self.palette = None

    def show_shortcuts(self):
        groups = (('nav.analyzer', ('cmd.open', 'cmd.open_folder', 'cmd.search', 'cmd.reanalyze', 'cmd.play',
                                    'cmd.back', 'cmd.fwd', 'cmd.prev_change', 'cmd.next_change', 'cmd.restart',
                                    'cmd.metronome', 'cmd.metro_sound', 'cmd.vol_up', 'cmd.vol_down', 'cmd.copy_changes',
                                    'cmd.zoom_in', 'cmd.zoom_out', 'cmd.zoom_reset', 'cmd.find_bpm',
                                    'cmd.clear_sel', 'cmd.wave_filter', 'cmd.speed_down', 'cmd.speed_up',
                                    'cmd.copy_tp', 'cmd.save_json', 'cmd.live', 'cmd.half', 'cmd.double',
                                    'cmd.remove')),
                  ('nav.editor', ('ed.k_place', 'ed.k_hold', 'ed.k_erase', 'ed.k_select', 'ed.k_columns',
                                  'ed.k_record', 'ed.k_move', 'ed.k_measure', 'ed.k_snap', 'ed.k_zoom', 'ed.k_nudge',
                                  'ed.k_undo', 'ed.k_copy', 'ed.k_all', 'ed.k_mirror', 'ed.k_delete', 'ed.k_ticks',
                                  'ed.k_save', 'ed.k_timing_drag', 'ed.k_red_add', 'ed.k_red_edit', 'ed.k_offset',
                                  'ed.k_bpm', 'ed.k_find', 'ed.k_red_del', 'ed.k_kiai', 'ed.k_bookmark', 'ed.k_bm_del',
                                  'ed.k_bm_kiai', 'ed.k_pattern', 'ed.k_ref', 'ed.k_setup', 'ed.k_timing', 'ed.k_close')),
                  ('nav.tools', ('tl.k_tap', 'tl.k_reset', 'tl.k_play', 'tl.k_seek', 'tl.k_check', 'tl.k_add', 'tl.k_speed', 'tl.k_metro',
                                 'tl.k_wheel')),
                  ('nav.normalizer', ('cmd.normalize_sv', 'cmd.normalize', 'cmd.preview', 'cmd.apply')),
                  ('nav.shortcuts', ('cmd.go_analyzer', 'cmd.go_editor', 'cmd.go_tools', 'cmd.go_patterns', 'cmd.go_normalizer', 'cmd.go_history', 'cmd.go_settings',
                                     'cmd.palette_name', 'cmd.language', 'cmd.theme_next', 'cmd.go_help',
                                     'cmd.shortcuts',
                                     'cmd.quit')))
        by = {k: keys for k, keys, _, _ in self.commands}
        rows = []
        for title, keys in groups:
            rows.append((t(title).upper(), ''))
            rows += [(by[k], t(k)) for k in keys]
        ShortcutsDialog(self, rows)

    def _build_ui(self):
        self._tick_state = None
        self.ui = ttk.Frame(self)
        self.ui.pack(fill='both', expand=True)

        side = ttk.Frame(self.ui, style='Side.TFrame', width=int(214 * W.SCALE))
        side.pack(side='left', fill='y')
        side.pack_propagate(False)
        logo = ttk.Frame(side, style='Side.TFrame')
        logo.pack(anchor='w', padx=18, pady=(20, 0))
        if self._logo_img is not None:
            ttk.Label(logo, image=self._logo_img, style='Side.TLabel').pack(side='left', padx=(0, 10))
        ttk.Label(logo, text='osu! BPM', style='Logo.TLabel').pack(side='left')
        ttk.Label(side, text=t('app.subtitle'), style='Side.Faint.TLabel').pack(anchor='w', padx=20, pady=(6, 20))
        self.nav = {}
        for name, icon, key in PAGES:
            b = ttk.Button(side, text=f'{icon}   {t(key)}', style='Nav.TButton',
                           command=lambda n=name: self.show_page(n))
            b.pack(fill='x', padx=10, pady=2)
            self.nav[name] = b
            self._tip(b, {'analyzer': 'cmd.go_analyzer', 'editor': 'cmd.go_editor', 'tools': 'cmd.go_tools', 'patterns': 'cmd.go_patterns',
                          'normalizer': 'cmd.go_normalizer',
                          'history': 'cmd.go_history', 'settings': 'cmd.go_settings', 'help': 'cmd.go_help'}[name])
        self.nav_ind = tk.Frame(side, bg=ACCENT, width=3, height=10)
        bottom = ttk.Frame(side, style='Side.TFrame')
        bottom.pack(side='bottom', fill='x', padx=10, pady=14)
        other = 'Español' if i18n.get_lang() == 'en' else 'English'
        self._tip(ttk.Button(bottom, text=f'↔   {other}', style='Nav.TButton', command=self.toggle_language),
                  'cmd.language').pack(fill='x')
        ttk.Button(bottom, text=f'⌨   {t("nav.shortcuts")}  ·  F2', style='Nav.TButton',
                   command=self.show_shortcuts).pack(fill='x', pady=(2, 0))
        ttk.Button(bottom, text='⌕   Ctrl+K', style='Nav.TButton', command=self.open_palette).pack(
            fill='x', pady=(2, 0))

        main = ttk.Frame(self.ui)
        main.pack(side='left', fill='both', expand=True)
        bar = ttk.Frame(main, style='Status.TFrame', padding=(16, 5))
        bar.pack(side='bottom', fill='x')
        ttk.Label(bar, textvariable=self.v_status, style='Status.Muted.TLabel').pack(side='left')
        self.progress = ttk.Progressbar(bar, mode='indeterminate', length=140)
        ttk.Label(bar, text=t('hint.global'), style='Status.Faint.TLabel').pack(side='right')

        holder = ttk.Frame(main)
        holder.pack(fill='both', expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.pages = {}
        for name, builder in (('analyzer', self._build_analyzer), ('editor', self._build_editor),
                              ('tools', self._build_tools), ('patterns', self._build_patterns),
                              ('normalizer', self._build_normalizer),
                              ('history', self._build_history), ('settings', self._build_settings),
                              ('help', self._build_help)):
            f = ttk.Frame(holder, padding=(22, 18, 22, 12))
            f.grid(row=0, column=0, sticky='nsew')
            builder(f)
            self.pages[name] = f
        self.show_page(self.page if self.page in self.pages else 'analyzer', focus=False)
        if self.busy:
            self.progress.pack(side='left', padx=12)
            self.progress.start(12)
        self._update_status()

    def _build_editor(self, page):
        self.editor = EditorPage(self, page)

    def _build_tools(self, page):
        self.tools = ToolsPage(self, page)

    def _build_patterns(self, page):
        self.patterns = PatternsPage(self, page)

    def _build_help(self, page):
        self.help = HelpPage(self, page)

    def show_page(self, name, focus=True):
        old = self.page
        self.page = name
        self.pages[name].tkraise()
        if hasattr(self, 'editor'):
            if old == 'editor' and name != 'editor':
                self.editor.on_hide()
            if name == 'editor':
                self.editor.on_show()
        if hasattr(self, 'tools'):
            if old == 'tools' and name != 'tools':
                self.tools.on_hide()
            if name == 'tools':
                self.tools.on_show() if focus else self.tools.tick(force=True)
        for n, b in self.nav.items():
            b.configure(style='NavSel.TButton' if n == name else 'Nav.TButton')
        if name in self.nav:
            self.nav_ind.place(in_=self.nav[name], x=0, y=8, width=3, relheight=1, height=-16)
            self.nav_ind.lift()
        if name == 'history':
            self.refresh_history()
        elif name == 'settings':
            self._refresh_db_info()
        if name == 'patterns' and hasattr(self, 'patterns'):
            self.patterns.on_show()
        if name == 'help' and focus and hasattr(self, 'help'):
            self.help.on_show()
        if focus:
            w = {'analyzer': 'songs', 'normalizer': 'bpm_tree', 'history': 'hist_songs',
                 'settings': 'first_setting'}.get(name)
            w = getattr(self, w, None) if w else None
            if w is not None:
                w.focus_set()

    def _tip(self, widget, key):
        keys = next((k for c, k, _, _ in self.commands if c == key), '')
        tip(widget, t(key) + (f'   ·   {keys}' if keys else ''))
        return widget

    def rebuild_ui(self):
        if hasattr(self, 'paste_box'):
            try:
                self.paste_text = self.paste_box.get('1.0', 'end-1c')
            except tk.TclError:
                pass
        self._build_commands()
        self.v_msound.set(t('ms.' + self.player.metro_sound))
        self.configure(cursor='watch')
        self.update_idletasks()
        old = self.ui
        self._build_ui()
        old.destroy()
        self.configure(cursor='')
        self._refresh_list()
        self._show_current()
        if self.nmap is not None:
            self._fill_map_widgets()
        if self.norm_rows:
            self._fill_preview(*self.norm_rows)

    def set_theme(self, name=None, accent=None, scale=None):
        theme.apply(name, accent, scale)
        cur = theme.current
        self.db.set('theme', cur['name'])
        self.db.set('accent', cur['accent'] or '')
        self.db.set('ui_scale', cur['scale'])
        self.tk.call('tk', 'scaling', self._base_scaling * cur['scale'])
        apply_theme(self)
        self.configure(bg=W.BG)
        if self.toast._job:
            self.after_cancel(self.toast._job)
        self.toast.lbl.destroy()
        self.toast = Toast(self)
        self.rebuild_ui()
        PU.set_titlebar(self, W.DARK)
        if self.state() == 'normal':
            w, h = self.winfo_width(), self.winfo_height()
            self.geometry(f'{w + 1}x{h}')
            self.update_idletasks()
            self.geometry(f'{w}x{h}')
        for w in self.winfo_children():
            if isinstance(w, tk.Toplevel):
                PU.set_titlebar(w, W.DARK)
        self.notify(t('th.applied', n=t('th.' + cur['name'])), 'ok')

    def next_theme(self):
        order = theme.ORDER
        i = order.index(theme.current['name']) if theme.current['name'] in order else -1
        self.set_theme(order[(i + 1) % len(order)])

    def toggle_language(self):
        self.set_language('es' if i18n.get_lang() == 'en' else 'en')

    def set_language(self, code):
        if code == i18n.get_lang():
            return
        if hasattr(self, 'paste_box'):
            self.paste_text = self.paste_box.get('1.0', 'end-1c')
        i18n.set_lang(code)
        self.db.set('lang', code)
        self.rebuild_ui()
        self.notify('English' if code == 'en' else 'Español', 'ok')

    def _placeholder(self, entry, var, text):
        lbl = tk.Label(entry, text=text, bg=CARD2, fg=FAINT, font=(W.FONT, W.sz(10)))

        def update(*_):
            try:
                if var.get() or entry.focus_get() is entry:
                    lbl.place_forget()
                else:
                    lbl.place(x=8, rely=0.5, anchor='w')
            except (tk.TclError, KeyError):
                pass
        lbl.bind('<Button-1>', lambda e: entry.focus_set())
        entry.bind('<FocusIn>', update, add='+')
        entry.bind('<FocusOut>', update, add='+')
        var.trace_add('write', update)
        update()

    def _build_analyzer(self, page):
        head = ttk.Frame(page)
        head.pack(fill='x', pady=(0, 14))
        ttk.Label(head, text=t('nav.analyzer'), style='H1.TLabel').pack(side='left')
        self._tip(ttk.Button(head, text=t('an.normalize'), command=self.normalize_current_song),
                  'cmd.normalize').pack(side='right')
        self._tip(ttk.Button(head, text=t('an.reanalyze'), command=self.reanalyze), 'cmd.reanalyze').pack(
            side='right', padx=6)
        ttk.Checkbutton(head, text=t('an.live') + '  (L)', variable=self.v_live, style='Head.TCheckbutton',
                        command=self._live_clicked).pack(side='right', padx=(0, 12))
        self._tip(ttk.Button(head, text=t('an.open_folder'), command=self.open_folder), 'cmd.open_folder').pack(
            side='right')
        self._tip(ttk.Button(head, text='+  ' + t('an.open'), style='Accent.TButton', command=self.open_files),
                  'cmd.open').pack(side='right', padx=6)

        body = ttk.Frame(page)
        body.pack(fill='both', expand=True)

        lib = card(body, padding=(10, 12))
        lib.pack(side='left', fill='y')
        ttk.Label(lib, text=t('an.library').upper(), style='Card.H3.TLabel').pack(anchor='w', padx=4)
        self.filter_entry = ttk.Entry(lib, textvariable=self.v_filter, width=int(34 / W.SCALE))
        self.filter_entry.pack(fill='x', pady=(8, 8))
        self._placeholder(self.filter_entry, self.v_filter, t('an.search') + '  (Ctrl+F)')
        lf = ttk.Frame(lib, style='Card.TFrame')
        lf.pack(fill='both', expand=True)
        self.songs = listbox(lf, width=36)
        sb = ttk.Scrollbar(lf, orient='vertical', command=self.songs.yview)
        self.songs.configure(yscrollcommand=sb.set)
        self.songs.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.songs.bind('<<ListboxSelect>>', self._list_selected)
        self.songs.bind('<FocusIn>', lambda e: self._list_move(0), add='+')
        self.filter_entry.bind('<Down>', lambda e: (self.songs.focus_set(), 'break')[1])
        self.filter_entry.bind('<Return>', lambda e: (self.songs.focus_set(), 'break')[1])
        self.lib_count = ttk.Label(lib, text='', style='Card.Faint.TLabel')
        self.lib_count.pack(anchor='w', padx=4, pady=(6, 0))

        right = ttk.Frame(body)
        right.pack(side='left', fill='both', expand=True, padx=(14, 0))

        top = card(right, padding=(18, 14))
        top.pack(fill='x')
        big = ttk.Frame(top, style='Card.TFrame')
        big.pack(side='right', padx=(16, 0))
        info = ttk.Frame(top, style='Card.TFrame')
        info.pack(side='left', fill='x', expand=True)
        self.title_lbl = ttk.Label(info, text=t('an.empty_title'), style='Card.H2.TLabel')
        self.title_lbl.pack(anchor='w')
        self.info_lbl = ttk.Label(info, text=t('an.empty_info'), style='Card.Muted.TLabel')
        self.info_lbl.pack(anchor='w', pady=(4, 0))
        self.path_lbl = ttk.Label(info, text='', style='Card.Faint.TLabel')
        self.path_lbl.pack(anchor='w', pady=(2, 0))
        self.big_lbl = ttk.Label(big, text='', style='Big.TLabel')
        self.big_lbl.pack(anchor='e')
        self.big_sub = ttk.Label(big, text='', style='Card.Muted.TLabel', justify='right')
        self.big_sub.pack(anchor='e')

        gc = card(right, padding=(8, 8, 8, 6))
        gc.pack(fill='x', pady=(12, 0))
        self.graph = BpmGraph(gc, height=210, on_hover=self._graph_hover, on_seek=self.seek)
        self.graph.wave_fn = self._wave_range
        self.graph.pack(fill='x')
        tr = ttk.Frame(gc, style='Card.TFrame')
        tr.pack(fill='x', padx=6, pady=(8, 0))
        self.play_btn = ttk.Button(tr, text='▶  ' + t('pl.play'), style='Accent.TButton', width=13,
                                   command=self.toggle_play, state='disabled')
        self._tip(self.play_btn, 'cmd.play').pack(side='left')
        self._tip(ttk.Button(tr, text='⏮', width=3, style='Ghost.TButton', command=lambda: self.seek(0.0)),
                  'cmd.restart').pack(side='left', padx=(6, 0))
        self.time_lbl = ttk.Label(tr, text='00:00.000 / 00:00.000', style='Time.TLabel')
        self.time_lbl.pack(side='left', padx=14)
        self.now_lbl = ttk.Label(tr, text='', style='Now.TLabel')
        self.now_lbl.pack(side='left')
        ttk.Button(tr, text='⌖  ' + t('an.find_bpm') + '  (B)', command=self.find_bpm).pack(side='right')
        tr2 = ttk.Frame(gc, style='Card.TFrame')
        tr2.pack(fill='x', padx=6, pady=(6, 0))
        tr = tr2
        ttk.Label(tr, text=t('an.octave'), style='Card.Muted.TLabel').pack(side='left', padx=(0, 6))
        self.btn_half = ttk.Button(tr, text='½×', width=3, command=lambda: self.change_octave(0.5))
        self._tip(self.btn_half, 'cmd.half').pack(side='left')
        self.btn_double = ttk.Button(tr, text='2×', width=3, command=lambda: self.change_octave(2.0))
        self._tip(self.btn_double, 'cmd.double').pack(side='left', padx=(4, 0))
        self.vol_lbl = ttk.Label(tr, text=f'{int(self.v_vol.get())}%', style='Card.Muted.TLabel', width=5)
        self.vol_lbl.pack(side='right')
        tk.Scale(tr, from_=0, to=100, orient='horizontal', variable=self.v_vol, length=120, showvalue=False,
                 width=8, sliderlength=16, bg=ACCENT, activebackground=ACCENT_HI, troughcolor=CARD2, bd=0,
                 sliderrelief='flat', highlightthickness=2, highlightbackground=CARD, highlightcolor=ACCENT,
                 takefocus=True).pack(side='right')
        ttk.Label(tr, text=t('pl.volume'), style='Card.Muted.TLabel').pack(side='right', padx=(14, 6))
        ttk.Checkbutton(tr, text=t('pl.metronome') + '  (M)', variable=self.v_metro,
                        command=self._metro_changed).pack(side='right', padx=(14, 0))
        ttk.Combobox(tr, textvariable=self.v_speed, values=SPEEDS, state='readonly', width=6).pack(side='right')
        ttk.Label(tr, text=t('pl.speed'), style='Card.Muted.TLabel').pack(side='right', padx=(0, 6))
        self.hover_lbl = ttk.Label(gc, text=t('an.zoom_hint'), style='Card.Faint.TLabel')
        self.hover_lbl.pack(anchor='w', padx=6, pady=(4, 0))

        tc = card(right, padding=(0, 0, 0, 10))
        tc.pack(fill='both', expand=True, pady=(12, 0))
        btns = ttk.Frame(tc, style='Card.TFrame')
        btns.pack(side='bottom', fill='x', padx=10, pady=(8, 0))
        nb = ttk.Notebook(tc)
        nb.pack(fill='both', expand=True)
        fr, self.changes = tree(nb, (('t', t('an.col_time'), 130), ('de', t('an.col_from'), 100),
                                     ('a', t('an.col_to'), 100), ('tipo', t('an.col_kind'), 260)))
        nb.add(fr, text=t('an.tab_changes'))
        self.changes.bind('<Double-1>', self._jump_to_row)
        self.changes.bind('<Return>', self._jump_to_row)
        focus_first_item(self.changes)
        fr, self.segtree = tree(nb, (('n', '#', 44), ('desde', t('an.col_start'), 120),
                                     ('hasta', t('an.col_end'), 120), ('bpm', 'BPM', 100),
                                     ('dura', t('an.col_len'), 100)))
        nb.add(fr, text=t('an.tab_sections'))
        focus_first_item(self.segtree)
        self.btn_copy = ttk.Button(btns, text=t('an.copy_changes'), command=self.copy_changes, state='disabled')
        self._tip(self.btn_copy, 'cmd.copy_changes').pack(side='left')
        self.btn_osu = ttk.Button(btns, text=t('an.copy_tp'), command=self.copy_osu, state='disabled')
        self._tip(self.btn_osu, 'cmd.copy_tp').pack(side='left', padx=8)
        self.btn_json = ttk.Button(btns, text=t('an.save_json'), command=self.save_json, state='disabled')
        self._tip(self.btn_json, 'cmd.save_json').pack(side='left')
        self.btn_sv = ttk.Button(btns, text=t('an.normalize_sv'), style='Accent.TButton',
                                 command=self.open_sv_dialog, state='disabled')
        self._tip(self.btn_sv, 'cmd.normalize_sv').pack(side='right')

    def _graph_hover(self, text):
        self._set_text(self.hover_lbl, text or t('an.zoom_hint'))

    def _wave_range(self, t0, t1, n):
        if self.player_path != self.current or self.player.path != self.current:
            return None
        return self.player.waveform_range(t0, t1, n)

    def _load_library(self):
        for path in self.db.library():
            if not os.path.exists(path) or path in self.order:
                continue
            p = self.params(path)
            self.order.append(path)
            cached = self.db.cached(path, p)
            if cached is not None:
                self.results[path] = cached
            else:
                self.jobs.put((path, p))
        self._refresh_list()
        last = self.db.get('current')
        if last in self.order:
            self.select(last)
        elif self.order:
            self.select(self.order[-1])

    def _row_text(self, f):
        res = self.results.get(f)
        if res is None:
            return '  ⏳  ' + display_name(f)
        if isinstance(res, Exception):
            return '  ✗  ' + display_name(f)
        extra = ''
        if res.segments:
            extra = f'   {fmt_bpm(res.main_bpm)}' + ('  ⇅' if len(res.segments) > 1 else '')
        return '  ♪  ' + display_name(f) + extra

    def _row_color(self, f):
        res = self.results.get(f)
        return RED if isinstance(res, Exception) else (MUTED if res is None else FG)

    def _refresh_list(self):
        if not hasattr(self, 'songs') or not self.songs.winfo_exists():
            return
        q = self.v_filter.get().lower().strip()
        self.visible = [f for f in self.order if not q or q in display_name(f).lower() or q in f.lower()]
        self.songs.delete(0, 'end')
        for f in self.visible:
            self.songs.insert('end', self._row_text(f))
            self.songs.itemconfigure('end', fg=self._row_color(f))
        if self.current in self.visible:
            i = self.visible.index(self.current)
            self.songs.selection_set(i)
            self.songs.see(i)
        n = len(self.order)
        self.lib_count.configure(text=f'{len(self.visible)} / {n}' if q else str(n))

    def _update_row(self, f):
        if f in self.visible and hasattr(self, 'songs'):
            i = self.visible.index(f)
            self.songs.delete(i)
            self.songs.insert(i, self._row_text(f))
            self.songs.itemconfigure(i, fg=self._row_color(f))
            if f == self.current:
                self.songs.selection_set(i)

    def _list_selected(self, _e=None):
        sel = self.songs.curselection()
        if sel and sel[0] < len(self.visible) and self.visible[sel[0]] != self.current:
            self.select(self.visible[sel[0]])

    def _list_move(self, i):
        if self.visible and not self.songs.curselection():
            self.songs.selection_set(i)
            self.songs.activate(i)
            self._list_selected()

    def focus_filter(self):
        if self.page == 'help':
            self.help.focus_search()
            return
        if self.page == 'patterns':
            self.patterns.focus_search()
            return
        self.show_page('analyzer', focus=False)
        self.filter_entry.focus_set()
        self.filter_entry.select_range(0, 'end')

    def select(self, f):
        self.current = f
        self.v_live.set(self.is_live(f))
        self._octave_label()
        self.db.set('current', f)
        if f in self.visible:
            i = self.visible.index(f)
            self.songs.selection_clear(0, 'end')
            self.songs.selection_set(i)
            self.songs.activate(i)
            self.songs.see(i)
        self._show_current()

    def _dropped(self, files):
        osus = [f for f in files if f.lower().endswith('.osu')]
        rest = [f for f in files if not f.lower().endswith('.osu')]
        if rest:
            self.add_files(rest)
            self.show_page('analyzer')
        if osus and self.page == 'editor':
            self.editor.open_chart(osus[0])
        elif osus:
            self.load_map(osus[0])
            self.show_page('normalizer')

    def _initial_dir(self):
        d = self.v_songs.get()
        return d if d and os.path.isdir(d) else None

    def open_files(self):
        exts = ' '.join(PU.patterns(sorted(AUDIO_EXT)))
        files = filedialog.askopenfilenames(parent=self, title=t('an.pick_songs'), initialdir=self._initial_dir(),
                                            filetypes=[(t('an.audio'), exts), (t('an.all'), '*')])
        if files:
            self.add_files(files)
            self.show_page('analyzer')

    def open_folder(self):
        d = filedialog.askdirectory(parent=self, title=t('an.pick_folder'), initialdir=self._initial_dir())
        if d:
            files = collect([d])
            if len(files) > 200 and not messagebox.askyesno(APP_NAME, t('an.many', n=len(files)), parent=self):
                return
            self.add_files(files)
            self.show_page('analyzer')

    def add_files(self, files, force=False):
        first = None
        for f in collect(files):
            f = os.path.normpath(f)
            if not os.path.isfile(f) or os.path.splitext(f)[1].lower() not in AUDIO_EXT:
                continue
            p = self.params(f)
            if f not in self.order:
                self.order.append(f)
            self.db.touch_song(f, display_name(f))
            first = first or f
            if not force:
                if f in self.results:
                    continue
                cached = self.db.cached(f, p)
                if cached is not None:
                    self.results[f] = cached
                    continue
            self.results.pop(f, None)
            self.jobs.put((f, p))
        self._refresh_list()
        if first:
            self.select(first)
        self._update_status()

    def _live_clicked(self):
        if not self.current:
            self.v_live.set(False)
            return
        if self.v_live.get() != self.is_live(self.current):
            self.toggle_live()

    def reanalyze(self):
        if self.current:
            self.add_files([self.current], force=True)
            self.show_page('analyzer', focus=False)

    def remove_current(self):
        f = self.current
        if not f or f not in self.order:
            return
        i = self.order.index(f)
        self.order.remove(f)
        self.db.remove_from_library(f)
        if self.player_path == f:
            self.player.pause()
        self.current = None
        self._refresh_list()
        if self.order:
            self.select(self.order[min(i, len(self.order) - 1)])
        else:
            self._show_current()
        self.notify(t('an.removed'))

    def _worker(self):
        while True:
            f, p = self.jobs.get()
            self.done.put(('start', f, None))
            t0 = time.time()
            try:
                res = analyze_file(f, p)
            except Exception as ex:
                res = ex
            self.done.put(('end', f, (res, p, time.time() - t0)))

    def _poll(self):
        try:
            while True:
                kind, f, data = self.done.get_nowait()
                if kind == 'player':
                    self._player_ready(f, *data)
                    continue
                if kind == 'tempo':
                    self._tempo_ready(f, *data)
                    continue
                if kind == 'tool':
                    if hasattr(self, 'tools'):
                        self.tools.on_done(f, *data)
                    continue
                if kind == 'start':
                    self.busy = True
                    self.progress.pack(side='left', padx=12)
                    self.progress.start(12)
                else:
                    res, p, elapsed = data
                    self.results[f] = res
                    if not isinstance(res, Exception):
                        try:
                            self.db.store(f, display_name(f), p, res, elapsed)
                        except Exception:
                            pass
                    self._update_row(f)
                    if self.current is None or self.current == f:
                        self.select(f)
                    if self.jobs.empty():
                        self.busy = False
                        self.progress.stop()
                        self.progress.pack_forget()
                self._update_status()
        except queue.Empty:
            pass
        except tk.TclError:
            pass
        self.after(100, self._poll)

    def _update_status(self):
        pending = self.jobs.qsize() + (1 if self.busy else 0)
        self.v_status.set(t('status.analyzing', n=pending) if pending else t('status.ready'))

    def _res(self, f=None):
        res = self.results.get(f or self.current)
        return None if res is None or isinstance(res, Exception) or not res.segments else res

    def _show_current(self):
        f = self.current
        for tv in (self.changes, self.segtree):
            tv.delete(*tv.get_children())
        for b in (self.btn_copy, self.btn_osu, self.btn_json, self.btn_sv):
            b.configure(state='disabled')
        if not f:
            self.title_lbl.configure(text=t('an.empty_title'))
            self.info_lbl.configure(text=t('an.empty_info'))
            self.path_lbl.configure(text='')
            self.big_lbl.configure(text='')
            self.big_sub.configure(text='')
            self.graph.wave = None
            self.graph.show(None)
            return
        self.title_lbl.configure(text=display_name(f))
        self.path_lbl.configure(text=f)
        self.graph.wave = self.waves.get(f)
        self.graph.playhead = None
        self.now_lbl.configure(text='')
        self._load_player(f)
        res = self.results.get(f)
        if res is None:
            self.info_lbl.configure(text=t('an.analyzing'))
            self.big_lbl.configure(text='…')
            self.big_sub.configure(text='')
            self.graph.show(None)
            return
        if isinstance(res, Exception):
            self.info_lbl.configure(text=t('an.failed', e=res))
            self.big_lbl.configure(text='—')
            self.big_sub.configure(text='')
            self.graph.show(None)
            return
        segs = res.segments
        if not segs:
            self.info_lbl.configure(text=t('an.no_beat', d=fmt_time(res.duration)))
            self.big_lbl.configure(text='—')
            self.big_sub.configure(text='')
            self.graph.show(None)
            return
        bpms = [s.bpm for s in segs]
        if len(segs) == 1:
            sub = t('an.constant')
            info = t('an.info_const', d=fmt_time(res.duration), o=fmt_time(segs[0].start))
        else:
            sub = t('an.main', lo=fmt_bpm(min(bpms)), hi=fmt_bpm(max(bpms)))
            nch = sum(not same_bpm(a.bpm, b.bpm) for a, b in zip(segs, segs[1:]))
            info = t('an.info_var', d=fmt_time(res.duration), n=nch)
        if self.is_live(f):
            info += '  ·  ' + t('an.live_tag')
        if self.octave_of(f) != 1.0:
            info += '  ·  ' + t('an.octave_tag', x=fmt_octave(self.octave_of(f)))
        self.big_lbl.configure(text=fmt_bpm(res.main_bpm))
        if len(segs) > 1 and not same_bpm(segs[0].bpm, res.main_bpm):
            sub += '\n' + t('an.starts', b=fmt_bpm(segs[0].bpm))
        self.big_sub.configure(text=sub)
        self.info_lbl.configure(text=info)
        self.graph.show(res)
        if f == self.player_path:
            self._sync_grid()

        ramps = [(t0, t1, b1 > b0) for kind, t0, t1, b0, b1 in group_changes(segs) if kind == 'gradual']
        for i in range(1, len(segs)):
            a, b = segs[i - 1], segs[i]
            if same_bpm(a.bpm, b.bpm):
                self.changes.insert('', 'end', iid=str(i), tags=('muted',),
                                    values=(fmt_time(b.start), fmt_bpm(a.bpm), fmt_bpm(b.bpm), t('an.reset')))
                continue
            kind = ('▲ ' + t('an.up')) if b.bpm > a.bpm else ('▼ ' + t('an.down'))
            tag = next((f'  ({t("an.accel") if up else t("an.rit")})' for r0, r1, up in ramps
                        if r0 - 1e-6 <= b.start <= r1 + 1e-6), '')
            self.changes.insert('', 'end', iid=str(i),
                                values=(fmt_time(b.start), fmt_bpm(a.bpm), fmt_bpm(b.bpm), kind + tag))
        if len(segs) == 1:
            self.changes.insert('', 'end', tags=('muted',),
                                values=('—', fmt_bpm(bpms[0]), fmt_bpm(bpms[0]), t('an.nochange')))
        for k, s in enumerate(segs, 1):
            self.segtree.insert('', 'end', values=(k, fmt_time(s.start), fmt_time(s.end), f'{s.bpm:.2f}',
                                                   f'{s.end - s.start:.1f} s'))
        for b in (self.btn_copy, self.btn_osu, self.btn_json, self.btn_sv):
            b.configure(state='normal')

    def _load_player(self, f):
        if self.player_path == f:
            if self.player.samples is not None:
                self.play_btn.configure(state='normal')
            return
        self.player.pause()
        self.player_path = f
        self.play_btn.configure(state='disabled', text='▶  ' + t('pl.play'))

        def work():
            try:
                self.player.load(f)
                self.done.put(('player', f, (self.player.waveform(), None)))
            except Exception as ex:
                self.done.put(('player', f, (None, ex)))

        threading.Thread(target=work, daemon=True).start()

    def _player_ready(self, f, peaks, err):
        if f != self.player_path:
            return
        if err is not None:
            self.notify(t('pl.cant_play', e=err), 'error')
            return
        self.waves[f] = peaks
        if self.current == f:
            self.graph.set_wave(peaks)
        self._sync_grid()
        self.play_btn.configure(state='normal')
        if self.page == 'editor' and hasattr(self, 'editor'):
            self.editor.on_show()

    def _sync_grid(self):
        res = self._res(self.player_path)
        if res is not None:
            self.player.set_grid(res.segments)

    def _can_play(self):
        return self.player.samples is not None and self.player_path == self.current

    def toggle_play(self):
        if self._can_play():
            self.player.toggle()

    def seek(self, tm):
        if not self._can_play():
            return
        self.player.seek(max(0.0, min(tm, self.player.duration)))
        self.graph.set_playhead(self.player.time, follow='center')

    def seek_rel(self, d):
        if self._can_play():
            self.seek(self.player.time + d)

    def jump_change(self, direction):
        res = self._res()
        if res is None or len(res.segments) < 2 or not self._can_play():
            return
        pos = self.player.time + 3.0
        starts = [s.start for s in res.segments[1:]]
        if direction > 0:
            cand = [s for s in starts if s > pos + 0.5]
        else:
            cand = [s for s in starts if s < pos - 0.5][-1:]
        if not cand:
            if direction < 0:
                self.seek(0.0)
            return
        self.seek(max(0.0, cand[0] - 3.0))
        for i, s in enumerate(res.segments):
            if abs(s.start - cand[0]) < 1e-9 and self.changes.exists(str(i)):
                self.changes.selection_set(str(i))
                self.changes.see(str(i))

    def _speed_changed(self):
        try:
            v = float(self.v_speed.get().rstrip('%')) / 100.0
        except ValueError:
            return
        self.player.speed = min(4.0, max(0.1, v))

    def step_speed(self, d):
        cur = self.v_speed.get()
        i = SPEEDS.index(cur) if cur in SPEEDS else SPEEDS.index('100%')
        i = min(len(SPEEDS) - 1, max(0, i + d))
        self.v_speed.set(SPEEDS[i])
        self.notify(t('pl.speed') + ' ' + SPEEDS[i])

    def cycle_wave_filter(self):
        cur = self.player.wave_filter
        nxt = WAVE_FILTERS[(WAVE_FILTERS.index(cur) + 1) % len(WAVE_FILTERS)] if cur in WAVE_FILTERS else 'all'
        self.player.wave_filter = nxt
        self.graph.filter_label = '' if nxt == 'all' else t('an.wf_' + nxt)
        self.graph._wcache = None
        self.graph.redraw()
        self.notify(t('an.wf_' + nxt) + ('' if self.graph.zoomed else '  ·  ' + t('an.wf_zoom')))

    def _tempo_region(self):
        g = self.graph
        sel = g.selection()
        if sel:
            a, b = sel
        elif g.zoomed:
            a, b = g.v0, g.v1
        else:
            c = self.player.time if self._can_play() else 0.0
            a, b = c - 15.0, c + 15.0
        dur = self.player.duration
        a, b = max(0.0, a), min(dur, b)
        if b - a > 120.0:
            m = (a + b) / 2
            a, b = m - 60.0, m + 60.0
        return a, b

    def find_bpm(self):
        if not self._can_play():
            self.notify(t('tf.wait'), 'warn')
            return
        if self.tempo_busy:
            return
        a, b = self._tempo_region()
        if b - a < 2.0:
            self.notify(t('tf.short'), 'warn')
            return
        self.tempo_busy = True
        self.notify(t('tf.running', a=fmt_time(a), b=fmt_time(b)))
        f, data, center = self.current, self.player.samples, self.params().prior_center

        def work():
            try:
                res = find_tempo(data, SR, a, b, center=center)
            except Exception as ex:
                res = ex
            self.done.put(('tempo', f, ((a, b), res)))

        threading.Thread(target=work, daemon=True).start()

    def _tempo_ready(self, f, region, res):
        self.tempo_busy = False
        if f != self.current:
            return
        if isinstance(res, Exception):
            self.notify(f'{t("error")}: {res}', 'error')
            return
        if not res:
            self.notify(t('tf.none'), 'warn')
            return
        d = self.tempo_dialog
        if d is not None:
            try:
                d.destroy()
            except tk.TclError:
                pass
        self.tempo_dialog = TempoDialog(self, region, res)

    def metro_sound_box(self, parent, width=9):
        cb = ttk.Combobox(parent, textvariable=self.v_msound, state='readonly', width=width,
                          values=[t('ms.' + k) for k in METRO_SOUNDS], takefocus=False)
        cb.bind('<<ComboboxSelected>>', lambda e: self._msound_picked())
        tip(cb, t('ms.tip'))
        return cb

    def _msound_picked(self):
        names = {t('ms.' + k): k for k in METRO_SOUNDS}
        self.set_metro_sound(names.get(self.v_msound.get(), 'click'))

    def set_metro_sound(self, kind, announce=False):
        self.player.set_metro_sound(kind)
        self.db.set('metro_sound', self.player.metro_sound)
        self.v_msound.set(t('ms.' + self.player.metro_sound))
        if announce:
            self.notify(t('ms.now', name=t('ms.' + self.player.metro_sound)))

    def cycle_metro_sound(self):
        i = METRO_SOUNDS.index(self.player.metro_sound) if self.player.metro_sound in METRO_SOUNDS else 0
        self.set_metro_sound(METRO_SOUNDS[(i + 1) % len(METRO_SOUNDS)], announce=True)
        if not self.v_metro.get():
            self.toggle_metronome()

    def toggle_metronome(self):
        self.v_metro.set(not self.v_metro.get())
        self._metro_changed()

    def _metro_changed(self):
        self.player.metronome = self.v_metro.get()

    def _jump_to_row(self, _e=None):
        item = self.changes.focus()
        res = self._res()
        if not item or res is None or not item.isdigit() or not self._can_play():
            return
        idx = int(item)
        if idx < len(res.segments):
            self.seek(max(0.0, res.segments[idx].start - 3.0))
            self.player.play()

    def _tick(self):
        try:
            p = self.player
            if self._can_play() and self.page == 'analyzer':
                tm = p.time
                state = (round(tm, 2), p.playing, self.current, id(self.results.get(self.current)), round(p.duration, 3))
                if state != getattr(self, '_tick_state', None):
                    self._tick_state = state
                    self.graph.set_playhead(tm, follow='page' if p.playing else None)
                    self._set_text(self.time_lbl, f'{fmt_time(tm)} / {fmt_time(p.duration)}')
                    res = self._res()
                    if res is not None:
                        cur = res.segments[0]
                        for sg in res.segments:
                            if sg.start <= tm:
                                cur = sg
                            else:
                                break
                        self._set_text(self.now_lbl, f'♩ {fmt_bpm(cur.bpm)} BPM')
                    self._set_text(self.play_btn, ('⏸  ' + t('pl.pause')) if p.playing else ('▶  ' + t('pl.play')))
            elif self.page == 'tools' and hasattr(self, 'tools'):
                self.tools.tick()
        except tk.TclError:
            pass
        self.after(30 if self.player.playing else 120, self._tick)

    @staticmethod
    def _set_text(widget, text):
        if widget.cget('text') != text:
            widget.configure(text=text)

    def _clip(self, text, msg):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.notify(msg, 'ok')

    def copy_changes(self):
        res = self._res()
        if res is None:
            return
        segs = res.segments
        lines = [display_name(self.current), f'BPM: {fmt_bpm(res.main_bpm)}',
                 f'{fmt_time(segs[0].start)}  {fmt_bpm(segs[0].bpm)} ({t("an.start")})']
        for a, b in zip(segs, segs[1:]):
            if same_bpm(a.bpm, b.bpm):
                lines.append(f'{fmt_time(b.start)}  {fmt_bpm(b.bpm)} ({t("an.reset")})')
            else:
                lines.append(f'{fmt_time(b.start)}  {fmt_bpm(a.bpm)} -> {fmt_bpm(b.bpm)}')
        self._clip('\n'.join(lines), t('an.copied_changes'))

    def copy_osu(self):
        res = self._res()
        if res is None:
            return
        text = '\n'.join(f'{int(round(s.start * 1000))},{60000.0 / s.bpm:.12g},4,2,0,100,1,0' for s in res.segments)
        self._clip(text, t('an.copied_tp'))

    def save_json(self):
        res = self._res()
        if res is None:
            return
        out = filedialog.asksaveasfilename(parent=self, defaultextension='.json',
                                           initialfile=display_name(self.current) + '.json',
                                           filetypes=[('JSON', '*.json')])
        if out:
            with open(out, 'w', encoding='utf-8') as fh:
                json.dump(to_dict(res), fh, ensure_ascii=False, indent=2)
            self.notify(t('an.saved', p=out), 'ok')

    def _build_normalizer(self, page):
        ttk.Label(page, text=t('no.title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(page, text=t('no.desc'), style='Muted.TLabel', wraplength=900, justify='left').pack(
            anchor='w', pady=(4, 12))

        mc = card(page, padding=(16, 12))
        mc.pack(fill='x')
        mc.columnconfigure(1, weight=1)
        ttk.Label(mc, text=t('no.map').upper(), style='Card.H3.TLabel').grid(row=0, column=0, sticky='w',
                                                                           padx=(0, 12))
        self.map_entry = ttk.Entry(mc, textvariable=self.v_map)
        self.map_entry.grid(row=0, column=1, sticky='ew')
        self.map_entry.bind('<Return>', lambda e: self.load_map(self.v_map.get().strip().strip('"')))
        ttk.Button(mc, text=t('no.browse'), command=self.browse_map).grid(row=0, column=2, padx=(8, 0))
        ttk.Button(mc, text=t('no.from_song') + '  (Ctrl+N)', command=self.normalize_current_song).grid(
            row=0, column=3, padx=(8, 0))
        ttk.Label(mc, text=t('no.difficulty').upper(), style='Card.H3.TLabel').grid(row=1, column=0, sticky='w',
                                                                                  pady=(10, 0))
        self.diff_box = ttk.Combobox(mc, textvariable=self.v_diff, state='readonly')
        self.diff_box.grid(row=1, column=1, sticky='ew', pady=(10, 0))
        self.diff_box.bind('<<ComboboxSelected>>', self._diff_selected)
        self.map_info = ttk.Label(mc, text='', style='Card.Muted.TLabel')
        self.map_info.grid(row=2, column=1, columnspan=3, sticky='w', pady=(8, 0))

        mid = ttk.Frame(page)
        mid.pack(fill='x', pady=(12, 0))
        mid.columnconfigure(0, weight=2, uniform='m')
        mid.columnconfigure(1, weight=3, uniform='m')
        mid.rowconfigure(0, weight=1)

        bc = card(mid, padding=(0, 10, 0, 0))
        bc.grid(row=0, column=0, sticky='nsew', padx=(0, 12))
        ttk.Label(bc, text=t('no.bpms').upper(), style='Card.H3.TLabel').pack(anchor='w', padx=14, pady=(0, 6))
        fr, self.bpm_tree = tree(bc, (('bpm', t('no.col_bpm'), 90), ('time', t('no.col_time'), 110),
                                      ('share', t('no.col_share'), 90)), height=8)
        fr.pack(fill='both', expand=True)
        self.bpm_tree.bind('<<TreeviewSelect>>', self._bpm_picked)
        self.bpm_tree.bind('<Return>', lambda e: self.norm_preview())
        focus_first_item(self.bpm_tree)

        oc = card(mid, padding=(16, 12))
        oc.grid(row=0, column=1, sticky='nsew')
        oc.columnconfigure(1, weight=1)
        ttk.Label(oc, text=t('no.ref').upper(), style='Card.H3.TLabel').grid(row=0, column=0, sticky='w')
        ref = ttk.Entry(oc, textvariable=self.v_ref, width=12, font=(W.FONT, W.sz(13), 'bold'))
        ref.grid(row=0, column=1, sticky='w', padx=(12, 0))
        ref.bind('<Return>', lambda e: self.norm_preview())
        ttk.Label(oc, text=t('no.ref_hint'), style='Card.Faint.TLabel', wraplength=480, justify='left').grid(
            row=1, column=0, columnspan=2, sticky='w', pady=(4, 6))

        def radios(row, label, var, options):
            ttk.Label(oc, text=label.upper(), style='Card.H3.TLabel').grid(row=row, column=0, sticky='w',
                                                                          pady=(6, 0))
            box = ttk.Frame(oc, style='Card.TFrame')
            box.grid(row=row, column=1, sticky='w', padx=(12, 0), pady=(6, 0))
            for val, key in options:
                ttk.Radiobutton(box, text=t(key), value=val, variable=var,
                                command=self._source_changed).pack(side='left', padx=(0, 14))

        radios(2, t('no.sv_mode'), self.v_svmode, (('keep', 'no.keep'), ('replace', 'no.replace')))
        radios(3, t('no.source'), self.v_source, (('map', 'no.src_map'), ('audio', 'no.src_audio'),
                                                    ('paste', 'no.src_paste')))
        self.paste_frame = ttk.Frame(oc, style='Card.TFrame')
        self.paste_frame.grid(row=4, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
        ttk.Label(self.paste_frame, text=t('no.paste'), style='Card.Faint.TLabel').pack(anchor='w')
        self.paste_box = tk.Text(self.paste_frame, height=4, bg=CARD2, fg=FG, insertbackground=FG, relief='flat',
                                 font=(W.MONO, W.sz(9)), highlightthickness=1, highlightbackground=CARD2,
                                 highlightcolor=ACCENT, wrap='none')
        self.paste_box.pack(fill='both', expand=True)
        self.paste_box.insert('1.0', self.paste_text)
        self.paste_box.bind('<Tab>', lambda e: (self.paste_box.tk_focusNext().focus_set(), 'break')[1])
        radios(5, t('no.output'), self.v_output, (('new', 'no.out_new'), ('overwrite', 'no.out_overwrite'),
                                                    ('copy', 'no.out_copy')))
        ttk.Label(oc, text=t('no.suffix').upper(), style='Card.H3.TLabel').grid(row=6, column=0, sticky='w',
                                                                              pady=(10, 0))
        self.name_entry = ttk.Entry(oc, textvariable=self.v_name)
        self.name_entry.grid(row=6, column=1, sticky='ew', padx=(12, 0), pady=(10, 0))
        acts = ttk.Frame(oc, style='Card.TFrame')
        acts.grid(row=7, column=0, columnspan=2, sticky='e', pady=(12, 0))
        ttk.Button(acts, text=t('no.preview') + '  (Ctrl+P)', command=self.norm_preview).pack(side='left')
        ttk.Button(acts, text=t('no.apply') + '  (Ctrl+Enter)', style='Accent.TButton',
                   command=self.norm_apply).pack(side='left', padx=(8, 0))

        pc = card(page, padding=(0, 10, 0, 0))
        pc.pack(fill='both', expand=True, pady=(12, 0))
        hdr = ttk.Frame(pc, style='Card.TFrame')
        hdr.pack(fill='x', padx=14, pady=(0, 6))
        ttk.Label(hdr, text=t('no.preview').upper(), style='Card.H3.TLabel').pack(side='left')
        self.norm_summary = ttk.Label(hdr, text='', style='Card.Muted.TLabel')
        self.norm_summary.pack(side='right')
        fr, self.prev_tree = tree(pc, (('t', t('no.col_t'), 170), ('type', t('no.col_type'), 80),
                                       ('val', t('no.col_val'), 120), ('line', t('no.col_line'), 300)))
        fr.pack(fill='both', expand=True)
        focus_first_item(self.prev_tree)
        self._source_changed()

    def _source_changed(self):
        if self.v_source.get() == 'paste':
            self.paste_frame.grid()
        else:
            self.paste_frame.grid_remove()

    def browse_map(self):
        init = os.path.dirname(self.v_map.get()) if self.v_map.get() else self._initial_dir()
        f = filedialog.askopenfilename(parent=self, title=t('no.pick'), initialdir=init,
                                       filetypes=[('osu! beatmap', ' '.join(PU.patterns(['.osu']))), (t('an.all'), '*')])
        if f:
            self.load_map(f)

    def load_map(self, path, quiet=False):
        path = os.path.normpath(path)
        try:
            m = OsuMap(path)
        except (OSError, UnicodeError) as ex:
            self.notify(f'{t("error")}: {ex}', 'error')
            return False
        self.nmap = m
        self.diffs = []
        for d in find_maps(os.path.dirname(path)):
            try:
                self.diffs.append((os.path.normpath(d), OsuMap(d).version or os.path.basename(d)))
            except (OSError, UnicodeError):
                continue
        dom = dominant_bpm(m.timing_points, m.last_time()) if m.red_lines() else None
        self.v_ref.set(f'{dom:g}' if dom else '')
        self.v_name.set(f'{m.version} (Normalized)'.strip())
        self.norm_rows = None
        self._fill_map_widgets()
        self.prev_tree.delete(*self.prev_tree.get_children())
        self.norm_summary.configure(text='')
        if m.mode != 3 and not quiet:
            self.notify(t('no.not_mania', m=m.mode), 'warn')
        return True

    def _fill_map_widgets(self):
        m = self.nmap
        self.v_map.set(m.path)
        self.diff_box.configure(values=[v for _, v in self.diffs])
        self.v_diff.set(m.version)
        reds, greens = m.red_lines(), m.green_lines()
        modes = {0: 'osu!', 1: 'taiko', 2: 'catch', 3: 'mania'}
        keys = f' {m.meta.get("CircleSize", "?")}K' if m.mode == 3 else ''
        self.map_info.configure(text=f'{m.artist} - {m.title}  ·  {modes.get(m.mode, m.mode)}{keys}  ·  '
                                     f'{len(reds)} {t("no.red")} / {len(greens)} {t("no.green")}  ·  '
                                     f'{len(m.hit_objects)} {t("no.objects")}')
        tv = self.bpm_tree
        tv.delete(*tv.get_children())
        durs = bpm_durations(m.timing_points, m.last_time())
        total = sum(d for _, d in durs) or 1
        for bpm, d in durs:
            tv.insert('', 'end', iid=f'{bpm:g}', values=(f'{bpm:g}', fmt_time(d / 1000), f'{100 * d / total:.1f}%'))

    def _diff_selected(self, _e=None):
        i = self.diff_box.current()
        if self.nmap and 0 <= i < len(self.diffs) and self.diffs[i][0] != os.path.normpath(self.nmap.path):
            self.load_map(self.diffs[i][0])

    def _bpm_picked(self, _e=None):
        sel = self.bpm_tree.selection()
        if sel:
            self.v_ref.set(sel[0])

    def open_sv_dialog(self):
        res = self._res()
        if res is None or not res.segments:
            self.notify(t('sv.no_result'), 'warn')
            return
        self.show_page('analyzer', focus=False)
        d = self.sv_dialog
        if d is not None:
            try:
                if d.winfo_exists() and d.path == self.current:
                    d.lift()
                    d.focus_set()
                    return
                d.destroy()
            except tk.TclError:
                pass
        self.sv_dialog = SvDialog(self, self.current, res)

    def normalize_current_song(self):
        self.show_page('normalizer')
        maps = find_maps(os.path.dirname(self.current)) if self.current else []
        if not maps:
            self.notify(t('no.no_map'), 'warn')
            return
        if self.nmap is not None and os.path.normpath(self.nmap.path) in [os.path.normpath(p) for p in maps]:
            return
        mania = []
        for p in maps:
            try:
                if OsuMap(p).mode == 3:
                    mania.append(p)
            except (OSError, UnicodeError):
                pass
        self.load_map((mania or maps)[0])
        self.bpm_tree.focus_set()

    def _compute(self):
        try:
            ref = float(self.v_ref.get().replace(',', '.'))
            if not 1 <= ref <= 10000:
                raise ValueError
        except ValueError:
            self.notify(t('no.bad_bpm'), 'error')
            return None
        src = self.v_source.get()
        m = self.nmap
        if src == 'paste':
            base = parse_timing_text(self.paste_box.get('1.0', 'end'))
        else:
            if m is None:
                self.notify(t('no.no_map'), 'error')
                return None
            if src == 'audio':
                audio = os.path.normpath(m.audio_path or '')
                res = self._res(audio)
                if res is None:
                    if os.path.isfile(audio) and audio not in self.results:
                        cur = self.current
                        self.add_files([audio])
                        if cur:
                            self.select(cur)
                    self.notify(t('no.no_analysis'), 'warn')
                    return None
                base = timing_from_segments(res.segments, m.timing_points) + m.green_lines()
            else:
                base = m.timing_points
        if not any(tp.uninherited for tp in base):
            self.notify(t('no.no_reds'), 'error')
            return None
        tps, rep = normalize(base, ref, keep_sv=self.v_svmode.get() == 'keep')
        return ref, tps, rep

    def _fill_preview(self, tps, rep):
        tv = self.prev_tree
        tv.delete(*tv.get_children())
        for tp in tps:
            if tp.uninherited:
                tv.insert('', 'end', tags=('red',), values=(_ms(tp.time), t('no.red'), f'{tp.bpm:.3f} BPM',
                                                            tp.to_line()))
            else:
                tv.insert('', 'end', tags=('green',), values=(_ms(tp.time), t('no.green'), f'{tp.sv:.4f}×',
                                                              tp.to_line()))
        x = t('no.clamped', n=rep['clamped']) if rep['clamped'] else ''
        if rep.get('prior_ref'):
            x += t('no.already', b=f'{rep["prior_ref"]:.6g}')
        self.norm_summary.configure(text=t('no.summary', r=rep['reds'], g=rep['greens_after'], c=rep['created'],
                                           x=x))

    def norm_preview(self):
        out = self._compute()
        if out is None:
            return None
        ref, tps, rep = out
        self.norm_rows = (tps, rep)
        self._fill_preview(tps, rep)
        return out

    def norm_apply(self):
        out = self.norm_preview()
        if out is None:
            return
        ref, tps, rep = out
        m = self.nmap
        mode = self.v_output.get()
        greens = rep['greens_after']
        if mode == 'copy' or m is None:
            self._clip('\n'.join(tp.to_line() for tp in sort_points(tps)), t('no.copied'))
            self.db.add_normalization(m.path if m else '', '', ref, self.v_svmode.get(), self.v_source.get(),
                                      rep['reds'], greens)
            return
        try:
            if mode == 'overwrite':
                if not messagebox.askyesno(APP_NAME, t('no.confirm_over', f=os.path.basename(m.path)), parent=self):
                    return
                path = m.save(tps, m.path)
            else:
                name = self.v_name.get().strip() or f'{m.version} (Normalized)'
                path = m.filename_for(name)
                if os.path.normpath(path) == os.path.normpath(m.path):
                    self.notify(t('no.exists', f=os.path.basename(path)), 'error')
                    return
                if os.path.exists(path) and not messagebox.askyesno(
                        APP_NAME, t('no.exists', f=os.path.basename(path)), parent=self):
                    return
                path = m.save(tps, path, version=name, beatmap_id=0)
        except OSError as ex:
            self.notify(f'{t("error")}: {ex}', 'error')
            return
        self.db.add_normalization(m.path, path, ref, self.v_svmode.get(), self.v_source.get(), rep['reds'], greens)
        self.load_map(path, quiet=True)
        self.norm_rows = (tps, rep)
        self._fill_preview(tps, rep)
        self.notify(t('no.done', p=os.path.basename(path)), 'ok')

    def _build_history(self, page):
        head = ttk.Frame(page)
        head.pack(fill='x', pady=(0, 14))
        ttk.Label(head, text=t('hi.title'), style='H1.TLabel').pack(side='left')
        ttk.Button(head, text=t('hi.refresh'), command=self.refresh_history).pack(side='right')
        ttk.Button(head, text=t('hi.reveal'), command=self._hist_reveal).pack(side='right', padx=6)
        ttk.Button(head, text=t('hi.open'), style='Accent.TButton', command=self._hist_open).pack(side='right')
        c = card(page, padding=0)
        c.pack(fill='both', expand=True)
        self.hist_nb = ttk.Notebook(c)
        self.hist_nb.pack(fill='both', expand=True)
        fr, self.hist_songs = tree(self.hist_nb, (('song', t('hi.col_song'), 420), ('bpm', t('hi.col_bpm'), 90),
                                                  ('ch', t('hi.col_changes'), 90), ('date', t('hi.col_date'), 160)))
        self.hist_nb.add(fr, text=t('hi.songs'))
        fr2, self.hist_norm = tree(self.hist_nb, (('date', t('hi.col_date'), 150), ('map', t('hi.col_map'), 380),
                                                  ('ref', t('hi.col_ref'), 80), ('mode', t('hi.col_mode'), 110),
                                                  ('out', t('hi.col_out'), 300)))
        self.hist_nb.add(fr2, text=t('hi.norms'))
        for tv in (self.hist_songs, self.hist_norm):
            focus_first_item(tv)
            tv.bind('<Double-1>', lambda e: self._hist_open())
            tv.bind('<Return>', lambda e: self._hist_open())
        self.hist_paths = {}

    def refresh_history(self):
        if not hasattr(self, 'hist_songs'):
            return
        self.hist_paths = {}
        tv = self.hist_songs
        tv.delete(*tv.get_children())
        for i, r in enumerate(self.db.history()):
            ch = max(0, len(json.loads(r['segments'])) - 1) if r['segments'] else '—'
            bpm = fmt_bpm(r['main_bpm']) if r['main_bpm'] else '—'
            iid = f's{i}'
            self.hist_paths[iid] = r['path']
            tv.insert('', 'end', iid=iid, values=(r['name'], bpm, ch,
                                                  time.strftime('%Y-%m-%d %H:%M', time.localtime(r['opened_at']))),
                      tags=() if os.path.exists(r['path']) else ('muted',))
        tv = self.hist_norm
        tv.delete(*tv.get_children())
        for r in self.db.normalizations():
            iid = f'n{r["id"]}'
            self.hist_paths[iid] = r['out_path'] or r['map_path']
            mode = (t('no.keep') if r['mode'] == 'keep' else t('no.replace')).split(' (')[0]
            out = os.path.basename(r['out_path']) if r['out_path'] else t('no.out_copy')
            tv.insert('', 'end', iid=iid, values=(time.strftime('%Y-%m-%d %H:%M', time.localtime(r['created_at'])),
                                                  os.path.basename(r['map_path']), f'{r["ref_bpm"]:g}', mode, out))

    def _hist_selected(self):
        tv = self.hist_songs if self.hist_nb.index('current') == 0 else self.hist_norm
        sel = tv.selection()
        return tv, (self.hist_paths.get(sel[0]) if sel else None)

    def _hist_open(self):
        tv, path = self._hist_selected()
        if not path or not os.path.exists(path):
            return
        if tv is self.hist_songs:
            self.add_files([path])
            self.show_page('analyzer')
        elif path.lower().endswith('.osu'):
            self.load_map(path)
            self.show_page('normalizer')
        else:
            PU.reveal(path)

    def _hist_reveal(self):
        _, path = self._hist_selected()
        if path and os.path.exists(path):
            PU.reveal(path)

    def _build_settings(self, page):
        ttk.Label(page, text=t('se.title'), style='H1.TLabel').pack(anchor='w', pady=(0, 14))
        cols = ttk.Frame(page)
        cols.pack(fill='both', expand=True)
        left = ttk.Frame(cols)
        left.pack(side='left', fill='y', padx=(0, 12))
        page = ttk.Frame(cols)
        page.pack(side='left', fill='both', expand=True)

        c = card(left, padding=(18, 14))
        c.pack(fill='both', expand=True)
        ttk.Label(c, text=t('se.appearance').upper(), style='Card.H3.TLabel').pack(anchor='w')
        ttk.Label(c, text=t('se.theme'), style='Card.Muted.TLabel').pack(anchor='w', pady=(10, 4))
        grid = ttk.Frame(c, style='Card.TFrame')
        grid.pack(anchor='w')
        self.first_setting = None
        for k, name in enumerate(theme.ORDER):
            cell = ttk.Frame(grid, style='Card.TFrame')
            cell.grid(row=k // 4, column=k % 4, padx=(0, 10), pady=(0, 8), sticky='w')
            sw = self._theme_swatch(cell, name)
            sw.pack()
            sel = name == theme.current['name']
            ttk.Label(cell, text=t('th.' + name), style='Card.TLabel' if sel else 'Card.Muted.TLabel',
                      font=(W.FONT, W.sz(9), 'bold' if sel else 'normal')).pack(anchor='w', pady=(3, 0))
            self.first_setting = self.first_setting or sw

        ttk.Label(c, text=t('se.accent'), style='Card.Muted.TLabel').pack(anchor='w', pady=(8, 4))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(anchor='w')
        cur_acc = (theme.current['accent'] or '').lower()
        for col in theme.ACCENTS:
            self._accent_dot(row, col, col.lower() == cur_acc).pack(side='left', padx=(0, 6))
        row2 = ttk.Frame(c, style='Card.TFrame')
        row2.pack(anchor='w', pady=(8, 0))
        ttk.Button(row2, text=t('se.accent_custom'), command=self._pick_accent).pack(side='left')
        ttk.Button(row2, text=t('se.accent_reset'), style='Ghost.TButton',
                   command=lambda: self.set_theme(accent='')).pack(side='left', padx=6)

        ttk.Label(c, text=t('se.ui_scale'), style='Card.Muted.TLabel').pack(anchor='w', pady=(14, 4))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(anchor='w')
        self.v_scale = tk.DoubleVar(value=theme.current['scale'])
        for sc in theme.SCALES:
            ttk.Radiobutton(row, text=f'{int(round(sc * 100))} %', value=sc, variable=self.v_scale,
                            command=lambda: self.after(10, lambda: self.set_theme(scale=self.v_scale.get()))).pack(
                side='left', padx=(0, 14))

        ttk.Label(c, text=t('se.metro_sound'), style='Card.Muted.TLabel').pack(anchor='w', pady=(14, 4))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(anchor='w')
        self.v_msound_se = tk.StringVar(value=self.player.metro_sound)
        for k in METRO_SOUNDS:
            ttk.Radiobutton(row, text=t('ms.' + k), value=k, variable=self.v_msound_se,
                            command=lambda: self.set_metro_sound(self.v_msound_se.get())).pack(side='left', padx=(0, 14))
        ttk.Label(c, text=t('se.language'), style='Card.Muted.TLabel').pack(anchor='w', pady=(14, 4))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(anchor='w')
        self.v_lang = tk.StringVar(value=i18n.get_lang())
        for code, label in i18n.LANGS.items():
            ttk.Radiobutton(row, text=label, value=code, variable=self.v_lang,
                            command=lambda: self.after(10, self.set_language, self.v_lang.get())).pack(
                side='left', padx=(0, 18))
        ttk.Label(c, text=t('se.appearance_hint'), style='Card.Faint.TLabel').pack(anchor='w', pady=(12, 0))

        c = card(page, padding=(18, 14))
        c.pack(fill='x')
        c.columnconfigure(1, weight=1)
        ttk.Label(c, text=t('se.analysis').upper(), style='Card.H3.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Label(c, text=t('se.sensitivity'), style='Card.TLabel').grid(row=1, column=0, sticky='w', pady=(10, 0))
        labels = {code: t(f'se.sens_{code}') for code in SENS}
        self.v_sens = tk.StringVar(value=labels.get(self.sens_code, labels['normal']))
        cb = ttk.Combobox(c, textvariable=self.v_sens, values=list(labels.values()), state='readonly', width=14)
        cb.grid(row=1, column=1, sticky='w', padx=(14, 0), pady=(10, 0))

        def sens_changed(_e=None):
            self.sens_code = next((k for k, v in labels.items() if v == self.v_sens.get()), 'normal')
            self.db.set('sensitivity', self.sens_code)
            self.notify(t('se.applied') + ' — ' + t('se.apply_hint'), 'ok')
        cb.bind('<<ComboboxSelected>>', sens_changed)
        ttk.Label(c, text=t('se.center'), style='Card.TLabel').grid(row=2, column=0, sticky='w', pady=(10, 0))
        ttk.Spinbox(c, from_=60, to=260, increment=10, textvariable=self.v_center, width=8).grid(
            row=2, column=1, sticky='w', padx=(14, 0), pady=(10, 0))
        ttk.Label(c, text=t('se.center_hint'), style='Card.Faint.TLabel').grid(row=3, column=0, columnspan=2,
                                                                             sticky='w', pady=(6, 0))
        ttk.Label(c, text=t('se.apply_hint'), style='Card.Faint.TLabel').grid(row=4, column=0, columnspan=2,
                                                                            sticky='w')

        c = card(page, padding=(18, 14))
        c.pack(fill='x', pady=(12, 0))
        c.columnconfigure(0, weight=1)
        ttk.Label(c, text=t('se.songs_dir').upper(), style='Card.H3.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Entry(c, textvariable=self.v_songs).grid(row=1, column=0, sticky='ew', pady=(8, 0))

        def browse():
            d = filedialog.askdirectory(parent=self, initialdir=self._initial_dir())
            if d:
                self.v_songs.set(os.path.normpath(d))
        ttk.Button(c, text=t('no.browse'), command=browse).grid(row=1, column=1, padx=(8, 0), pady=(8, 0))

        c = card(page, padding=(18, 14))
        c.pack(fill='x', pady=(12, 0))
        ttk.Label(c, text=t('se.database').upper(), style='Card.H3.TLabel').pack(anchor='w')
        self.db_info = ttk.Label(c, text='', style='Card.TLabel')
        self.db_info.pack(anchor='w', pady=(8, 0))
        ttk.Label(c, text='SQLite  ·  ' + self.db.path, style='Card.Faint.TLabel').pack(anchor='w', pady=(2, 0))
        row = ttk.Frame(c, style='Card.TFrame')
        row.pack(anchor='w', pady=(10, 0))
        ttk.Button(row, text=t('se.clear_cache'), command=self._clear_cache).pack(side='left')
        ttk.Button(row, text=t('se.clear_history'), command=self._clear_history).pack(side='left', padx=8)

    def _theme_swatch(self, parent, name):
        p = theme.palette(name, theme.current['accent'])
        sel = name == theme.current['name']
        cv = tk.Canvas(parent, width=92, height=58, bg=p['BG'], highlightthickness=2, cursor='hand2',
                       highlightbackground=W.ACCENT if sel else W.BORDER, highlightcolor=W.FG, takefocus=True)
        cv.create_rectangle(0, 0, 22, 62, fill=p['SIDEBAR'], width=0)
        cv.create_rectangle(4, 8, 6, 16, fill=p['ACCENT'], width=0)
        cv.create_rectangle(9, 10, 19, 13, fill=p['FG'], width=0)
        cv.create_rectangle(9, 20, 18, 22, fill=p['MUTED'], width=0)
        cv.create_rectangle(9, 27, 17, 29, fill=p['MUTED'], width=0)
        cv.create_rectangle(28, 8, 88, 52, fill=p['CARD'], width=0)
        cv.create_rectangle(33, 13, 60, 16, fill=p['FG'], width=0)
        cv.create_rectangle(33, 21, 74, 23, fill=p['MUTED'], width=0)
        cv.create_line(33, 42, 45, 42, 45, 33, 58, 33, 58, 38, 83, 38, fill=p['ACCENT'], width=2)
        cv.create_rectangle(68, 12, 84, 18, fill=p['ACCENT'], width=0)
        cv.scale('all', 0, 0, 76 / 92, 48 / 58)
        cv.configure(width=76, height=48)
        go = lambda e=None: self.after(10, lambda: self.set_theme(name))
        cv.bind('<Button-1>', go)
        cv.bind('<Return>', go)
        cv.bind('<space>', go)
        tip(cv, t('th.' + name))
        return cv

    def _accent_dot(self, parent, color, sel):
        cv = tk.Canvas(parent, width=26, height=26, bg=W.CARD, highlightthickness=0, cursor='hand2')
        if sel:
            cv.create_oval(1, 1, 25, 25, outline=W.FG, width=2)
        cv.create_oval(5, 5, 21, 21, fill=color, outline='')
        cv.bind('<Button-1>', lambda e: self.after(10, lambda: self.set_theme(accent=color)))
        return cv

    def _pick_accent(self):
        from tkinter import colorchooser
        res = colorchooser.askcolor(color=W.ACCENT, parent=self, title=t('se.accent_custom'))
        if res and res[1]:
            self.set_theme(accent=res[1].lower())

    def _refresh_db_info(self):
        if hasattr(self, 'db_info'):
            s = self.db.stats()
            self.db_info.configure(text=t('se.db_info', s=s['songs'], a=s['analyses'], n=s['normalizations'],
                                          kb=s['size'] // 1024))

    def _clear_cache(self):
        if messagebox.askyesno(APP_NAME, t('se.confirm_clear'), parent=self):
            n = self.db.clear_cache()
            self.notify(t('se.cache_cleared', n=n), 'ok')
            self._refresh_db_info()

    def _clear_history(self):
        if messagebox.askyesno(APP_NAME, t('se.confirm_clear'), parent=self):
            self.db.clear_history()
            self.notify(t('se.history_cleared'), 'ok')
            self._refresh_db_info()
            self.refresh_history()


class TempoDialog(tk.Toplevel):
    def __init__(self, app, region, cands):
        super().__init__(app)
        self.app, self.region, self.cands = app, region, cands
        a, b = region
        self.title(t('tf.title'))
        self.configure(bg=BG)
        self.transient(app)
        self.resizable(False, False)
        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('tf.title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(box, text=t('tf.region', a=fmt_time(a), b=fmt_time(b), d=f'{b - a:.1f}'),
                  style='Muted.TLabel').pack(anchor='w', pady=(2, 10))
        c = card(box, padding=(0, 6, 0, 6))
        c.pack(fill='x')
        fr, self.tv = tree(c, (('bpm', 'BPM', 110), ('off', t('tf.offset'), 190), ('conf', t('tf.conf'), 150)),
                           height=len(cands))
        fr.pack(fill='x')
        for i, k in enumerate(cands):
            bar = '█' * max(1, int(round(k.confidence * 10)))
            self.tv.insert('', 'end', iid=str(i), tags=('accent',) if i == 0 else (),
                           values=(f'{k.bpm:g}', _ms(k.offset * 1000), f'{bar}  {k.confidence * 100:.0f}%'))
        ttk.Label(box, text=t('tf.hint'), style='Faint.TLabel', wraplength=460, justify='left').pack(
            anchor='w', pady=(10, 0))
        btns = ttk.Frame(box)
        btns.pack(fill='x', pady=(12, 0))
        b1 = ttk.Button(btns, text=t('tf.copy') + '  (Ctrl+C)', style='Accent.TButton', command=self.copy)
        b1.pack(side='left')
        ttk.Button(btns, text=t('tf.listen') + '  (M)', command=self.listen).pack(side='left', padx=8)
        ttk.Button(btns, text=t('close') + '  (Esc)', command=self.close).pack(side='right')
        self.tv.bind('<<TreeviewSelect>>', lambda e: self._show())
        self.tv.bind('<Double-1>', lambda e: self.listen())
        self.tv.bind('<Return>', lambda e: self.listen())
        self.bind('<Escape>', lambda e: self.close())
        for k in ('<Control-c>', '<Control-C>'):
            self.bind(k, lambda e: (self.copy(), 'break')[1])
        for k in ('<m>', '<M>'):
            self.bind(k, lambda e: self.listen())
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.tv.selection_set('0')
        self.tv.focus('0')
        app.update_idletasks()
        self.update_idletasks()
        x = app.winfo_rootx() + app.winfo_width() - self.winfo_reqwidth() - 40
        y = app.winfo_rooty() + 120
        self.geometry(f'+{max(0, x)}+{max(0, y)}')
        self.tv.focus_set()
        self._show()

    def _cand(self):
        sel = self.tv.selection()
        return self.cands[int(sel[0])] if sel else self.cands[0]

    def _show(self):
        k = self._cand()
        a, b = self.region
        self.app.graph.set_overlay(k.bpm, k.offset, a, b)

    def copy(self):
        k = self._cand()
        line = f'{int(round(k.offset * 1000))},{60000.0 / k.bpm:.12g},4,2,0,100,1,0'
        self.app._clip(line, t('tf.copied', b=f'{k.bpm:g}'))

    def listen(self):
        k = self._cand()
        a, b = self.region
        p = self.app.player
        P = 60.0 / k.bpm
        n0 = int(np.floor((a - k.offset) / P))
        n1 = int(np.ceil((b - k.offset) / P))
        beats = k.offset + np.arange(n0, n1 + 1) * P
        beats = beats[(beats >= a - 1e-6) & (beats <= b + 1e-6)]
        with p._lock:
            p.beats = np.round(beats * SR).astype(np.int64)
            p.downbeats = set(range(0, len(beats), 4))
        self.app.v_metro.set(True)
        self.app._metro_changed()
        self.app.seek(max(0.0, a - 1.0))
        p.play()
        self.app.notify(t('tf.listening', b=f'{k.bpm:g}'))

    def close(self):
        if self.app.tempo_dialog is self:
            self.app.tempo_dialog = None
        try:
            self.app.graph.clear_selection()
            self.app._sync_grid()
        except tk.TclError:
            pass
        self.destroy()


class SvDialog(tk.Toplevel):
    def __init__(self, app, path, res):
        super().__init__(app)
        self.app, self.path, self.res = app, path, res
        self.rows = None
        self._job = None
        self.title(f'{t("sv.title")} · {display_name(path)}')
        self.configure(bg=BG)
        self.transient(app)
        self.minsize(820, 560)
        self.maps = self._find_maps()

        box = ttk.Frame(self, padding=18)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=t('sv.title'), style='H1.TLabel').pack(anchor='w')
        ttk.Label(box, text=display_name(path), style='Muted.TLabel').pack(anchor='w')
        ttk.Label(box, text=t('sv.desc'), style='Faint.TLabel', wraplength=780, justify='left').pack(
            anchor='w', pady=(6, 12))

        top = card(box, padding=(16, 12))
        top.pack(fill='x')
        top.columnconfigure(2, weight=1)
        ttk.Label(top, text=t('no.ref').upper(), style='Card.H3.TLabel').grid(row=0, column=0, sticky='w',
                                                                            padx=(0, 12))
        choices = self._ref_choices()
        self.v_ref = tk.StringVar(value=choices[0].split()[0] if choices else '')
        self.ref_box = ttk.Combobox(top, textvariable=self.v_ref, values=choices, width=26)
        self.ref_box.grid(row=0, column=1, sticky='w')
        ttk.Label(top, text=t('sv.ref_hint'), style='Card.Faint.TLabel').grid(row=0, column=2, sticky='w',
                                                                              padx=(12, 0))
        self.v_map = tk.StringVar()
        self.map_box = None
        if self.maps:
            ttk.Label(top, text=t('sv.map').upper(), style='Card.H3.TLabel').grid(row=1, column=0, sticky='w',
                                                                                pady=(10, 0))
            names = [t('sv.no_map')] + [v for _, v in self.maps]
            self.map_box = ttk.Combobox(top, textvariable=self.v_map, values=names, state='readonly', width=40)
            self.map_box.grid(row=1, column=1, columnspan=2, sticky='w', pady=(10, 0))
            self.map_box.current(1)
            self.map_box.bind('<<ComboboxSelected>>', lambda e: self.refresh())

        pc = card(box, padding=(0, 6, 0, 0))
        pc.pack(fill='both', expand=True, pady=(12, 0))
        fr, self.tv = tree(pc, (('t', t('no.col_t'), 150), ('k', t('no.col_type'), 80),
                                ('v', t('no.col_val'), 120), ('l', t('no.col_line'), 320)))
        fr.pack(fill='both', expand=True)
        focus_first_item(self.tv)
        self.summary = ttk.Label(box, text='', style='Muted.TLabel')
        self.summary.pack(anchor='w', pady=(8, 0))

        btns = ttk.Frame(box)
        btns.pack(fill='x', pady=(12, 0))
        self.btn_copy = ttk.Button(btns, text=t('sv.copy') + '  (Ctrl+C)', style='Accent.TButton', command=self.copy)
        self.btn_copy.pack(side='left')
        ttk.Button(btns, text=t('sv.save') + '  (Ctrl+S)', command=self.save_txt).pack(side='left', padx=8)
        self.btn_diff = None
        if self.maps:
            self.btn_diff = ttk.Button(btns, text=t('sv.create') + '  (Ctrl+Enter)', command=self.create_diff)
            self.btn_diff.pack(side='left')
        ttk.Button(btns, text=t('close') + '  (Esc)', command=self.close).pack(side='right')

        self.v_ref.trace_add('write', lambda *a: self._schedule())
        self.ref_box.bind('<<ComboboxSelected>>', lambda e: self.refresh())
        self.ref_box.bind('<Return>', lambda e: (self.refresh(), 'break')[1])
        self.bind('<Escape>', lambda e: self.close())
        for k in ('<Control-c>', '<Control-C>'):
            self.bind(k, self._ctrl_c)
        for k in ('<Control-s>', '<Control-S>'):
            self.bind(k, lambda e: (self.save_txt(), 'break')[1])
        for k in ('<Control-Return>', '<Control-KP_Enter>'):
            self.bind(k, lambda e: (self.create_diff(), 'break')[1])
        self.protocol('WM_DELETE_WINDOW', self.close)

        app.update_idletasks()
        w, h = 900, 640
        x = app.winfo_rootx() + max(0, (app.winfo_width() - w) // 2)
        y = app.winfo_rooty() + max(0, (app.winfo_height() - h) // 3)
        self.geometry(f'{w}x{h}+{x}+{y}')
        self.refresh()
        self.btn_copy.focus_set()

    def _find_maps(self):
        out = []
        for p in find_maps(os.path.dirname(self.path)):
            try:
                m = OsuMap(p)
            except (OSError, UnicodeError, ValueError):
                continue
            ap = m.audio_path
            if ap and os.path.normcase(os.path.normpath(ap)) != os.path.normcase(os.path.normpath(self.path)):
                continue
            out.append((p, m.version or os.path.basename(p), m.mode))
        out.sort(key=lambda x: (x[2] != 3, x[1].lower()))
        return [(p, v) for p, v, _ in out]

    def _ref_choices(self):
        segs = self.res.segments
        dur = {}
        for i, s in enumerate(segs):
            end = self.res.duration if i == len(segs) - 1 else s.end
            k = round(s.bpm, 2)
            dur[k] = dur.get(k, 0.0) + max(0.0, end - s.start)
        total = sum(dur.values()) or 1.0
        main = round(self.res.main_bpm, 2)
        order = sorted(dur, key=lambda b: -dur[b])
        if main in order:
            order.remove(main)
        order.insert(0, main)
        return [f'{b:g}   ({100 * dur.get(b, 0.0) / total:.0f}%)' for b in order[:15]]

    def _ref(self):
        m = re.match(r'\s*([0-9]+(?:[.,][0-9]+)?)', self.v_ref.get())
        if not m:
            return None
        ref = float(m.group(1).replace(',', '.'))
        return ref if 1 <= ref <= 10000 else None

    def _map(self):
        if not self.maps or self.map_box is None:
            return None
        i = self.map_box.current()
        if i <= 0:
            return None
        try:
            return OsuMap(self.maps[i - 1][0])
        except (OSError, UnicodeError, ValueError):
            return None

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(350, self.refresh)

    def compute(self):
        ref = self._ref()
        if ref is None:
            return None
        m = self._map()
        segs = self.res.segments
        if m is None:
            base = timing_from_segments(segs, [])
        else:
            base = timing_from_segments(segs, m.timing_points) + sv_effects(m.timing_points)
        tps, rep = normalize(base, ref, keep_sv=True, prior_ref=None)
        return ref, tps, rep, m

    def refresh(self):
        self._job = None
        try:
            out = self.compute()
        except (ValueError, ZeroDivisionError) as ex:
            out = None
            self.summary.configure(text=f'{t("error")}: {ex}')
        tv = self.tv
        tv.delete(*tv.get_children())
        if out is None:
            self.rows = None
            if self._ref() is None:
                self.summary.configure(text=t('no.bad_bpm'))
            if self.btn_diff is not None:
                self.btn_diff.configure(state='disabled')
            return
        ref, tps, rep, m = out
        self.rows = out
        for tp in tps:
            if tp.uninherited:
                tv.insert('', 'end', tags=('red',), values=(_ms(tp.time), t('no.red'), f'{tp.bpm:.3f} BPM',
                                                            tp.to_line()))
            else:
                tv.insert('', 'end', tags=('green',), values=(_ms(tp.time), t('no.green'), f'{tp.sv:.4f}×',
                                                              tp.to_line()))
        x = t('no.clamped', n=rep['clamped']) if rep['clamped'] else ''
        self.summary.configure(text=t('sv.summary', r=rep['reds'], g=rep['greens_after'], b=f'{ref:g}', x=x))
        if self.btn_diff is not None:
            self.btn_diff.configure(state='normal' if m is not None else 'disabled')

    def _lines(self):
        return '\n'.join(tp.to_line() for tp in sort_points(self.rows[1]))

    def _ctrl_c(self, e):
        if _is_text_input(e.widget) or isinstance(e.widget, ttk.Combobox):
            return
        self.copy()
        return 'break'

    def _record(self, out_path, src_map=None):
        ref, tps, rep, m = self.rows
        self.app.db.add_normalization(src_map or self.path, out_path, ref, 'keep', 'audio', rep['reds'],
                                      rep['greens_after'])

    def copy(self):
        if self._job:
            self.refresh()
        if not self.rows:
            return
        self.app._clip(self._lines(), t('sv.copied'))
        self._record('')

    def save_txt(self):
        if self._job:
            self.refresh()
        if not self.rows:
            return
        ref = self.rows[0]
        out = filedialog.asksaveasfilename(parent=self, defaultextension='.txt',
                                           initialdir=os.path.dirname(self.path),
                                           initialfile=f'{display_name(self.path)} [SV {ref:g}].txt',
                                           filetypes=[(t('sv.txt'), ' '.join(PU.patterns(['.txt']))),
                                                      (t('an.all'), '*')])
        if not out:
            return
        try:
            with open(out, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write('[TimingPoints]\n' + self._lines() + '\n')
        except OSError as ex:
            self.app.notify(f'{t("error")}: {ex}', 'error')
            return
        self._record(out)
        self.app.notify(t('an.saved', p=out), 'ok')

    def create_diff(self):
        if self._job:
            self.refresh()
        if not self.rows or self.rows[3] is None:
            return
        ref, tps, rep, m = self.rows
        name = f'{m.version} (SV {ref:g})'
        path = m.filename_for(name)
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(m.path)):
            self.app.notify(t('no.exists', f=os.path.basename(path)), 'error')
            return
        if os.path.exists(path) and not messagebox.askyesno(APP_NAME, t('no.exists', f=os.path.basename(path)),
                                                            parent=self):
            return
        try:
            path = m.save(tps, path, version=name, beatmap_id=0)
        except OSError as ex:
            self.app.notify(f'{t("error")}: {ex}', 'error')
            return
        self._record(path, m.path)
        self.app.notify(t('no.done', p=os.path.basename(path)), 'ok')

    def close(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.app.sv_dialog is self:
            self.app.sv_dialog = None
        self.destroy()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    PU.enable_dpi_awareness()
    PU.avoid_color_emoji()
    app = App([a for a in argv if os.path.exists(a)])
    try:
        app.mainloop()
    finally:
        try:
            app.player.close()
            app.db.close()
        except Exception:
            pass
        sys.stdout and sys.stdout.flush()
        os._exit(0)


if __name__ == '__main__':
    main()
