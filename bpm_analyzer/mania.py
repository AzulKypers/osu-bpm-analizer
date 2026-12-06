import bisect
import math
import os
import re
import shutil
import zipfile
from dataclasses import replace

from .osu import TimingPoint, _num, sort_points

DIVISORS = (1, 2, 3, 4, 6, 8, 12, 16)
LAYOUTS = {
    1: 'b', 2: 'f j', 3: 'f b j', 4: 'd f j k', 5: 'd f b j k', 6: 's d f j k l', 7: 's d f b j k l',
    8: 'a s d f j k l semicolon', 9: 'a s d f b j k l semicolon', 10: 'q w e r v n u i o p',
}
NUMBER_KEYS = ('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')


def column_of(x, keys):
    return max(0, min(keys - 1, int(float(x) * keys / 512)))


def x_of(col, keys):
    return int(512 * col / keys + 256 / keys)


def quant_of(t, red):
    if red is None or red.beat_length <= 0:
        return 0
    x = (t - red.time) / red.beat_length
    for d in DIVISORS:
        if abs(x * d - round(x * d)) * red.beat_length / d < 2.5:
            return d
    return 0


class Chart:

    def __init__(self, keys=4):
        self.path = None
        self.lines = None
        self.newline = '\r\n'
        self.bom = False
        self.meta = {}
        self.keys = keys
        self.notes = []
        self.extra = {}
        self.bookmarks = []
        self.tps = []
        self.reds = []
        self._red_t = []
        self.undo_stack = []
        self.redo_stack = []
        self.dirty = False
        self.backed_up = False
        self.sync_set = False

    @classmethod
    def load(cls, path, header_only=False):
        with open(path, 'rb') as fh:
            raw = fh.read()
        text = raw.decode('utf-8-sig', errors='replace')
        c = cls()
        c.path = path
        c.bom = raw.startswith(b'\xef\xbb\xbf')
        c.newline = '\r\n' if '\r\n' in text else '\n'
        c.lines = text.splitlines()
        section = None
        tps, objs = [], []
        for line in c.lines:
            s = line.strip()
            if s.startswith('[') and s.endswith(']'):
                section = s[1:-1]
                continue
            if not s or s.startswith('//'):
                continue
            if section in ('General', 'Metadata', 'Difficulty'):
                if ':' in s:
                    k, v = s.split(':', 1)
                    c.meta[k.strip()] = v.strip()
            elif section == 'Editor' and s.startswith('Bookmarks') and ':' in s:
                c.bookmarks = _parse_bookmarks(s.split(':', 1)[1])
            elif header_only:
                if section == 'HitObjects':
                    objs.append(None)
            elif section == 'TimingPoints':
                try:
                    tps.append(TimingPoint.parse(s))
                except ValueError:
                    pass
            elif section == 'HitObjects':
                objs.append(s)
        try:
            c.keys = max(1, min(18, int(round(float(c.meta.get('CircleSize', '4'))))))
        except ValueError:
            c.keys = 4
        if header_only:
            c.count = len(objs)
            return c
        notes = []
        for s in objs:
            p = s.split(',')
            try:
                x, t, typ = float(p[0]), int(float(p[2])), int(p[3])
            except (IndexError, ValueError):
                continue
            end = t
            tail = p[5] if len(p) > 5 else '0:0:0:0:'
            if typ & 128 and len(p) > 5:
                head, _, tail = p[5].partition(':')
                try:
                    end = max(t, int(float(head)))
                except ValueError:
                    pass
            n = (t, column_of(x, c.keys), end)
            notes.append(n)
            hs = p[4].strip() if len(p) > 4 else '0'
            if hs != '0' or tail not in ('0:0:0:0:', '0:0:0:0', ''):
                c.extra[n] = (hs, tail)
        c.notes = sorted(set(notes))
        c.set_timing(tps)
        return c

    @classmethod
    def new(cls, keys, meta, tps, template_lines=None):
        c = cls(keys)
        c.meta = dict(meta)
        c.lines = list(template_lines) if template_lines else _blank_template()
        c.set_timing(tps)
        c.dirty = True
        return c

    @property
    def mode(self):
        try:
            return int(self.meta.get('Mode', '0'))
        except ValueError:
            return 0

    @property
    def audio_path(self):
        a = self.meta.get('AudioFilename')
        if not a:
            return None
        base = os.path.dirname(self.path) if self.path else self.meta.get('_folder', '')
        return os.path.join(base, a)

    @property
    def version(self):
        return self.meta.get('Version', '')

    @property
    def display(self):
        return f"{self.meta.get('Artist', '')} - {self.meta.get('Title', '')} [{self.version}]"

    def set_timing(self, tps):
        self.tps = sort_points(tps)
        self.reds = [tp for tp in self.tps if tp.uninherited and tp.beat_length > 0]
        if not self.reds:
            self.reds = [TimingPoint(0.0, 500.0)]
            self.tps = sort_points(self.tps + self.reds)
        self._red_t = [r.time for r in self.reds]

    def red_at(self, t):
        i = bisect.bisect_right(self._red_t, t + 0.5) - 1
        return self.reds[max(0, i)], max(0, i)

    def bpm_at(self, t):
        return self.red_at(t)[0].bpm

    def snap(self, t, div):
        r, i = self.red_at(t)
        L = r.beat_length / div
        s = r.time + round((t - r.time) / L) * L
        if i + 1 < len(self.reds) and s > self.reds[i + 1].time - 0.5:
            s = self.reds[i + 1].time
        return s

    def step(self, t, div, n=1):
        for _ in range(abs(n)):
            t = self._step1(t, div, 1 if n > 0 else -1)
        return t

    def _step1(self, t, div, d):
        r, i = self.red_at(t)
        L = r.beat_length / div
        k = (t - r.time) / L
        if d > 0:
            s = r.time + (math.floor(k + 1e-3) + 1) * L
            if i + 1 < len(self.reds) and s > self.reds[i + 1].time - 0.5:
                s = self.reds[i + 1].time
            return s
        s = r.time + (math.ceil(k - 1e-3) - 1) * L
        if s < r.time - 0.5 and i > 0:
            p = self.reds[i - 1]
            Lp = p.beat_length / div
            kp = math.ceil((r.time - p.time) / Lp - 1e-3) - 1
            return p.time + kp * Lp
        return s

    def measure_step(self, t, n):
        r, _ = self.red_at(t)
        return self.step(t, 1, n * max(1, r.meter))

    def grid(self, t0, t1, div):
        out = []
        for i, r in enumerate(self.reds):
            a = r.time if i else min(r.time, t0)
            b = self.reds[i + 1].time if i + 1 < len(self.reds) else t1
            a, b = max(a, t0), min(b, t1)
            if b < a:
                continue
            L = r.beat_length / div
            k0 = math.ceil((a - r.time) / L - 1e-6)
            k1 = math.floor((b - r.time) / L + 1e-6)
            if k1 - k0 > 4000:
                continue
            meter = max(1, r.meter)
            for k in range(k0, k1 + 1):
                tm = r.time + k * L
                if i + 1 < len(self.reds) and tm > self.reds[i + 1].time - 0.5:
                    break
                sub = k % div
                if sub == 0:
                    beat = k // div
                    kind = 'measure' if beat % meter == 0 else 1
                else:
                    kind = div // math.gcd(sub, div)
                out.append((tm, kind))
        return out

    def quant(self, t):
        return quant_of(t, self.red_at(t)[0])

    def snapshot(self):
        return list(self.notes), list(self.tps), dict(self.extra), list(self.bookmarks), dict(self.meta)

    def restore(self, snap):
        self.notes, tps, self.extra = list(snap[0]), list(snap[1]), dict(snap[2])
        if len(snap) > 3:
            self.bookmarks = list(snap[3])
        if len(snap) > 4:
            self.meta = dict(snap[4])
        self.set_timing(tps)

    def set_meta(self, changes):
        changes = {k: str(v) for k, v in changes.items() if self.meta.get(k) != str(v)}
        if not changes:
            return False
        self.push()
        self.meta.update(changes)
        return True

    def swap_point(self, old, new):
        self.set_timing([new if tp is old else tp for tp in self.tps])
        self.dirty = True
        for tp in self.tps:
            if tp is new:
                return tp
        return new

    def shift_all(self, dt):
        dt = float(round(dt))
        if not dt:
            return False
        self.push()
        moved, extra = [], {}
        for n in self.notes:
            m = (int(n[0] + dt), n[1], int(n[2] + dt))
            moved.append(m)
            if n in self.extra:
                extra[m] = self.extra[n]
        self.notes = sorted(set(moved))
        self.extra = extra
        self.bookmarks = sorted({int(b + dt) for b in self.bookmarks})
        self.set_timing([replace(tp, time=tp.time + dt, raw=None) for tp in self.tps])
        return True

    def set_files(self):
        if not self.path:
            return []
        folder = os.path.dirname(self.path)
        try:
            names = sorted(n for n in os.listdir(folder) if n.lower().endswith('.osu'))
        except OSError:
            return []
        me = os.path.normcase(os.path.abspath(self.path))
        return [os.path.join(folder, n) for n in names if os.path.normcase(os.path.abspath(os.path.join(folder, n))) != me]

    def sync_set_meta(self):
        done = []
        changes = {k: self.meta[k] for k in SET_KEYS if k in self.meta}
        for f in self.set_files():
            try:
                if update_meta_file(f, changes):
                    done.append(f)
            except OSError:
                pass
        return done

    def add_green(self, t, sv=1.0):
        t = float(round(t))
        if any(abs(x.time - t) < 1 and not x.uninherited for x in self.tps):
            return None
        r, _ = self.red_at(t)
        prev = [tp for tp in self.tps if tp.time <= t + 0.5]
        ref = prev[-1] if prev else r
        self.push()
        new = TimingPoint(t, round(-100.0 / max(0.01, min(10.0, sv)), 8), r.meter, ref.sample_set, ref.sample_index,
                          ref.volume, False, ref.effects & 1)
        self.set_timing(self.tps + [new])
        return new

    def delete_point(self, tp):
        if tp.uninherited and len(self.reds) < 2:
            return False
        if not any(x is tp for x in self.tps):
            return False
        self.push()
        self.set_timing([x for x in self.tps if x is not tp])
        return True

    def push(self):
        self.undo_stack.append(self.snapshot())
        if len(self.undo_stack) > 400:
            del self.undo_stack[0]
        self.redo_stack.clear()
        self.dirty = True

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self.snapshot())
        self.restore(self.undo_stack.pop())
        self.dirty = True
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self.snapshot())
        self.restore(self.redo_stack.pop())
        self.dirty = True
        return True

    def red_index(self, t):
        return self.red_at(t)[1]

    def edit_red(self, i, base, time=None, beat_length=None, meter=None, move_notes=True):
        notes, tps, extra = base[:3]
        reds = [tp for tp in sort_points(tps) if tp.uninherited and tp.beat_length > 0]
        if not 0 <= i < len(reds):
            return False
        old = reds[i]
        lo = reds[i - 1].time + 1 if i > 0 else -10000.0
        hi = reds[i + 1].time - 1 if i + 1 < len(reds) else 1e12
        nt = old.time if time is None else float(min(hi, max(lo, round(time, 3))))
        nb = old.beat_length if beat_length is None else float(min(60000.0 / 5, max(60000.0 / 2000, beat_length)))
        nm = old.meter if meter is None else max(1, min(16, int(meter)))
        new = replace(old, time=nt, beat_length=nb, meter=nm, raw=None)
        red_t = [r.time for r in reds]

        def section(t):
            return max(0, bisect.bisect_right(red_t, t + 0.5) - 1)

        def remap(t):
            if section(t) != i:
                return t
            return new.time + (t - old.time) / old.beat_length * new.beat_length

        out_tps = []
        for tp in tps:
            if tp is old:
                out_tps.append(new)
            elif move_notes and not tp.uninherited and section(tp.time) == i and abs(remap(tp.time) - tp.time) > 0.01:
                out_tps.append(replace(tp, time=float(round(remap(tp.time))), raw=None))
            else:
                out_tps.append(tp)
        self.extra = dict(extra)
        if move_notes:
            moved, new_extra = [], {}
            for n in notes:
                t0 = int(round(remap(n[0])))
                t1 = int(round(remap(n[2]))) if n[2] > n[0] else t0
                m = (t0, n[1], max(t0, t1))
                moved.append(m)
                if n in extra:
                    new_extra[m] = extra[n]
            self.notes = sorted(set(moved))
            self.extra = new_extra
        else:
            self.notes = list(notes)
        self.set_timing(out_tps)
        self.dirty = True
        return True

    def add_red(self, t):
        t = float(round(t))
        r, _ = self.red_at(t)
        if any(abs(x.time - t) < 1 for x in self.reds):
            return None
        self.push()
        new = TimingPoint(t, r.beat_length, r.meter, r.sample_set, r.sample_index, r.volume, True, r.effects & ~1)
        self.set_timing(self.tps + [new])
        return self.red_index(t)

    def kiai_spans(self, end=math.inf):
        spans, start = [], None
        for tp in self.tps:
            on = bool(tp.effects & 1)
            if on and start is None:
                start = tp.time
            elif not on and start is not None:
                if tp.time > start:
                    spans.append((start, tp.time))
                start = None
        if start is not None:
            spans.append((start, end))
        return spans

    def kiai_at(self, t):
        return any(a - 0.5 <= t < b - 0.5 for a, b in self.kiai_spans())

    def _ensure_point(self, tps, t):
        if any(abs(tp.time - t) < 1 for tp in tps):
            return tps
        prev = [tp for tp in tps if tp.time <= t]
        base = prev[-1] if prev else self.reds[0]
        r, _ = self.red_at(t)
        bl = -100.0 if base.uninherited else base.beat_length
        new = TimingPoint(float(round(t)), bl, r.meter, base.sample_set, base.sample_index, base.volume, False,
                          base.effects)
        return sort_points(tps + [new])

    def set_kiai_spans(self, spans):
        merged = []
        for a, b in sorted((float(round(a)), b if math.isinf(b) else float(round(b))) for a, b in spans):
            if b <= a:
                continue
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        self.push()
        tps = list(self.tps)
        for a, b in merged:
            tps = self._ensure_point(tps, a)
            if not math.isinf(b):
                tps = self._ensure_point(tps, b)
        out = []
        for tp in tps:
            inside = any(a - 0.5 <= tp.time < b - 0.5 for a, b in merged)
            eff = (tp.effects | 1) if inside else (tp.effects & ~1)
            out.append(tp if eff == tp.effects else replace(tp, effects=eff))
        self.set_timing(out)
        return merged

    def toggle_kiai(self, t):
        t = float(round(t))
        spans = self.kiai_spans()
        for k, (a, b) in enumerate(spans):
            if a - 0.5 <= t < b - 0.5:
                rest = spans[:k] + spans[k + 1:]
                if t - a >= 1:
                    rest.append((a, t))
                self.set_kiai_spans(rest)
                return False
        later = [s for s in spans if s[0] > t]
        rest = [s for s in spans if s[0] <= t]
        if later:
            rest += [(t, later[0][1])] + later[1:]
        else:
            rest.append((t, math.inf))
        self.set_kiai_spans(rest)
        return True

    def kiai_range(self, t0, t1):
        spans = self.kiai_spans()
        covered = any(a - 0.5 <= t0 and t1 <= b + 0.5 for a, b in spans)
        if covered:
            out = []
            for a, b in spans:
                if b <= t0 or a >= t1:
                    out.append((a, b))
                    continue
                if a < t0:
                    out.append((a, t0))
                if b > t1:
                    out.append((t1, b))
            self.set_kiai_spans(out)
            return False
        self.set_kiai_spans(spans + [(t0, t1)])
        return True

    def bookmark_near(self, t, tol=5.0):
        for b in self.bookmarks:
            if abs(b - t) <= tol:
                return b
        return None

    def toggle_bookmark(self, t):
        t = int(round(t))
        self.push()
        hit = self.bookmark_near(t)
        if hit is not None:
            self.bookmarks = [b for b in self.bookmarks if b != hit]
            return False
        self.bookmarks = sorted(set(self.bookmarks + [t]))
        return True

    def clear_bookmarks(self):
        if not self.bookmarks:
            return False
        self.push()
        self.bookmarks = []
        return True

    def bookmark_span(self, t):
        prev = [b for b in self.bookmarks if b <= t + 0.5]
        nxt = [b for b in self.bookmarks if b > t + 0.5]
        if not prev or not nxt:
            return None
        return float(prev[-1]), float(nxt[0])

    def kiai_from_bookmarks(self):
        bm = sorted(self.bookmarks)
        pairs = [(float(bm[k]), float(bm[k + 1])) for k in range(0, len(bm) - 1, 2)]
        if not pairs:
            return []
        self.set_kiai_spans(self.kiai_spans() + pairs)
        return pairs

    def delete_red(self, i):
        if len(self.reds) < 2 or not 0 <= i < len(self.reds):
            return False
        self.push()
        gone = self.reds[i]
        self.set_timing([tp for tp in self.tps if tp is not gone])
        return True

    def visible(self, t0, t1):
        i = bisect.bisect_left(self.notes, (int(t0) - 600000,))
        out = []
        for n in self.notes[i:]:
            if n[0] > t1:
                break
            if n[2] >= t0:
                out.append(n)
        return out

    def note_at(self, col, t, tol):
        best = None
        for n in self.visible(t - tol - 1, t + tol + 1):
            if n[1] != col:
                continue
            if n[2] > n[0] and n[0] - tol <= t <= n[2] + tol:
                d = 0 if n[0] <= t <= n[2] else min(abs(t - n[0]), abs(t - n[2]))
            elif abs(n[0] - t) <= tol:
                d = abs(n[0] - t)
            else:
                continue
            if best is None or d < best[0]:
                best = (d, n)
        return best[1] if best else None

    def _clear_overlap(self, col, t, end, keep=()):
        self.notes = [n for n in self.notes
                      if n in keep or n[1] != col or n[2] < t or n[0] > end]

    def add(self, col, t, end=None, record=True):
        t = int(round(t))
        end = t if end is None or end <= t else int(round(end))
        if record:
            self.push()
        self._clear_overlap(col, t, end)
        n = (t, col, end)
        bisect.insort(self.notes, n)
        return n

    def toggle(self, col, t):
        t = int(round(t))
        for n in self.visible(t - 1, t + 1):
            if n[1] == col and abs(n[0] - t) <= 1:
                self.remove([n])
                return None
        return self.add(col, t)

    def remove(self, notes, record=True):
        rm = set(notes)
        if not rm:
            return
        if record:
            self.push()
        self.notes = [n for n in self.notes if n not in rm]

    def replace(self, old, new, record=True):
        if record:
            self.push()
        rm = set(old)
        rest = [n for n in self.notes if n not in rm]
        cleaned = []
        for n in new:
            if 0 <= n[1] < self.keys:
                cleaned.append((int(n[0]), int(n[1]), int(max(n[0], n[2]))))
        olds = sorted(old)
        if len(olds) == len(cleaned):
            for a, b in zip(olds, cleaned):
                if a in self.extra:
                    self.extra[b] = self.extra[a]
        keep = set(cleaned)
        for n in cleaned:
            rest = [m for m in rest if m[1] != n[1] or m[2] < n[0] or m[0] > n[2]]
        self.notes = sorted(set(rest) | keep)
        return sorted(keep)

    def hitsound(self, n):
        hs = self.extra.get(n, ('0',))[0]
        try:
            return int(hs)
        except ValueError:
            return 0

    def set_hitsound(self, notes, bit, on):
        have = set(self.notes)
        notes = [n for n in notes if n in have]
        if not notes:
            return False
        self.push()
        for n in notes:
            hs, tail = self.extra.get(n, ('0', '0:0:0:0:'))
            try:
                v = int(hs)
            except ValueError:
                v = 0
            v = (v | bit) if on else (v & ~bit)
            if v == 0 and tail in ('0:0:0:0:', '0:0:0:0', ''):
                self.extra.pop(n, None)
            else:
                self.extra[n] = (str(v), tail)
        return True

    def background(self):
        folder = os.path.dirname(self.path) if self.path else self.meta.get('_folder')
        if not folder:
            return None
        section = None
        for line in self.lines or []:
            s = line.strip()
            if s.startswith('[') and s.endswith(']'):
                section = s[1:-1]
                continue
            if section == 'Events' and s.startswith(('0,0,', '0,0 ,')):
                parts = s.split(',')
                if len(parts) >= 3:
                    name = parts[2].strip().strip('"')
                    full = os.path.join(folder, name)
                    if os.path.isfile(full):
                        return full
        return None

    def mirror(self, notes):
        new = [(t, self.keys - 1 - c, e) for t, c, e in notes]
        return self.replace(notes, new)

    def stats(self):
        holds = sum(1 for n in self.notes if n[2] > n[0])
        if not self.notes:
            return dict(notes=0, holds=0, length=0, nps=0.0, peak=0.0)
        t0, t1 = self.notes[0][0], max(n[2] for n in self.notes)
        length = max(1, t1 - t0)
        times = [n[0] for n in self.notes]
        peak, j = 0, 0
        for i, tm in enumerate(times):
            while times[j] < tm - 1000:
                j += 1
            peak = max(peak, i - j + 1)
        return dict(notes=len(self.notes), holds=holds, length=length / 1000, nps=len(self.notes) / length * 1000,
                    peak=float(peak))

    def density(self, duration_ms, bins):
        out = [0] * bins
        if duration_ms <= 0:
            return out
        for t, _, _ in self.notes:
            k = int(t / duration_ms * bins)
            if 0 <= k < bins:
                out[k] += 1
        return out

    def hit_lines(self):
        out = []
        for t, col, end in self.notes:
            x = x_of(col, self.keys)
            hs, tail = self.extra.get((t, col, end), ('0', '0:0:0:0:'))
            if end > t:
                out.append(f'{x},192,{t},128,{hs},{end}:{tail}')
            else:
                out.append(f'{x},192,{t},1,{hs},{tail}')
        return out

    def render(self):
        over = {'Mode': '3', 'CircleSize': str(self.keys)}
        for k in META_KEYS:
            if k in self.meta:
                over[k] = self.meta[k]
        seen, out, section = set(), [], None
        sections = {'General', 'Metadata', 'Difficulty'}

        def flush(sec):
            if sec in sections:
                for k, v in over.items():
                    if k not in seen and _section_of(k) == sec:
                        out.append(f'{k}:{v}' if sec != 'General' else f'{k}: {v}')
                        seen.add(k)

        has = set()
        for line in self.lines:
            s = line.strip()
            if s.startswith('[') and s.endswith(']'):
                while out and not out[-1].strip() and section in sections:
                    out.pop()
                flush(section)
                if section in sections:
                    out.append('')
                section = s[1:-1]
                has.add(section)
                out.append(line)
                if section == 'Editor' and self.bookmarks:
                    out.append('Bookmarks: ' + ','.join(str(int(b)) for b in self.bookmarks))
                if section == 'TimingPoints':
                    out.extend(tp.to_line() for tp in self.tps)
                    out.append('')
                elif section == 'HitObjects':
                    out.extend(self.hit_lines())
                continue
            if section in ('TimingPoints', 'HitObjects'):
                continue
            if section == 'Editor' and s.startswith('Bookmarks'):
                continue
            if section in sections and ':' in s and not s.startswith('//'):
                k = s.split(':', 1)[0].strip()
                if k in over:
                    if k in seen:
                        continue
                    seen.add(k)
                    out.append(f'{k}:{over[k]}' if section != 'General' else f'{k}: {over[k]}')
                    continue
            out.append(line)
        flush(section)
        if 'Editor' not in has and self.bookmarks:
            out += ['', '[Editor]', 'Bookmarks: ' + ','.join(str(int(b)) for b in self.bookmarks)]
        if 'TimingPoints' not in has:
            out += ['', '[TimingPoints]'] + [tp.to_line() for tp in self.tps] + ['']
        if 'HitObjects' not in has:
            out += ['', '[HitObjects]'] + self.hit_lines()
        text = self.newline.join(out)
        if not text.endswith(self.newline):
            text += self.newline
        return text

    def filename_for(self, folder):
        name = f"{self.meta.get('Artist', '')} - {self.meta.get('Title', '')} ({self.meta.get('Creator', '')}) " \
               f"[{self.version}].osu"
        name = re.sub(r'[\\/:*?"<>|]', '', name).strip()
        return os.path.join(folder, name)

    def save(self, path=None):
        path = path or self.path
        if os.path.exists(path) and not self.backed_up and os.path.abspath(path) == os.path.abspath(self.path or ''):
            shutil.copy2(path, path + '.bak')
            self.backed_up = True
        data = self.render().encode('utf-8')
        if self.bom:
            data = b'\xef\xbb\xbf' + data
        tmp = path + '.tmp'
        with open(tmp, 'wb') as fh:
            fh.write(data)
        os.replace(tmp, path)
        self.path = path
        self.dirty = False
        return path


META_KEYS = ('AudioFilename', 'Title', 'TitleUnicode', 'Artist', 'ArtistUnicode', 'Creator', 'Version', 'Source',
             'Tags', 'BeatmapID', 'HPDrainRate', 'OverallDifficulty', 'ApproachRate', 'PreviewTime', 'AudioLeadIn',
             'SampleSet')
SET_KEYS = ('Title', 'TitleUnicode', 'Artist', 'ArtistUnicode', 'Creator', 'Source', 'Tags')


def update_meta_file(path, changes):
    with open(path, 'rb') as fh:
        raw = fh.read()
    text = raw.decode('utf-8-sig', errors='replace')
    nl = '\r\n' if '\r\n' in text else '\n'
    left = {k: str(v) for k, v in changes.items()}
    out, section = [], None

    def fmt(k, v):
        return f'{k}: {v}' if _section_of(k) == 'General' else f'{k}:{v}'

    def flush(sec):
        while out and not out[-1].strip():
            out.pop()
        for k in [k for k in left if _section_of(k) == sec]:
            out.append(fmt(k, left.pop(k)))
        out.append('')

    changed = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('[') and s.endswith(']'):
            if section in ('General', 'Metadata', 'Difficulty') and any(_section_of(k) == section for k in left):
                flush(section)
                changed = True
            section = s[1:-1]
            out.append(line)
            continue
        if section in ('General', 'Metadata', 'Difficulty') and ':' in s and not s.startswith('//'):
            k = s.split(':', 1)[0].strip()
            if k in left and _section_of(k) == section:
                new = fmt(k, left.pop(k))
                changed = changed or new != line
                out.append(new)
                continue
        out.append(line)
    if not changed:
        return False
    if not os.path.exists(path + '.bak'):
        shutil.copy2(path, path + '.bak')
    data = nl.join(out)
    if not data.endswith(nl):
        data += nl
    data = data.encode('utf-8')
    if raw.startswith(b'\xef\xbb\xbf'):
        data = b'\xef\xbb\xbf' + data
    tmp = path + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, path)
    return True


def _parse_bookmarks(text):
    out = []
    for part in text.split(','):
        try:
            out.append(int(round(float(part.strip()))))
        except ValueError:
            pass
    return sorted(set(out))


def _section_of(key):
    if key in ('AudioFilename', 'Mode', 'PreviewTime', 'AudioLeadIn', 'SampleSet', 'StackLeniency', 'Countdown',
               'LetterboxInBreaks', 'SpecialStyle', 'WidescreenStoryboard'):
        return 'General'
    if key in ('Title', 'TitleUnicode', 'Artist', 'ArtistUnicode', 'Creator', 'Version', 'Source', 'Tags',
               'BeatmapID', 'BeatmapSetID'):
        return 'Metadata'
    return 'Difficulty'


def _blank_template():
    return ['osu file format v14', '', '[General]', 'AudioLeadIn: 0', 'PreviewTime: -1', 'Countdown: 0',
            'SampleSet: Soft', 'StackLeniency: 0.7', 'Mode: 3', 'LetterboxInBreaks: 0', 'SpecialStyle: 0',
            'WidescreenStoryboard: 0', '', '[Editor]', 'DistanceSpacing: 1', 'BeatDivisor: 4', 'GridSize: 4',
            'TimelineZoom: 1', '', '[Metadata]', 'Source:', 'Tags:', 'BeatmapSetID:-1', '', '[Difficulty]',
            'SliderMultiplier:1.4', 'SliderTickRate:1', '', '[Events]', '//Background and Video events',
            '//Break Periods', '', '[TimingPoints]', '', '[HitObjects]']


def template_from(path):
    with open(path, 'rb') as fh:
        text = fh.read().decode('utf-8-sig', errors='replace')
    out, section = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('[') and s.endswith(']'):
            section = s[1:-1]
            out.append(line)
            continue
        if section in ('TimingPoints', 'HitObjects'):
            continue
        if section == 'Events' and s and not s.startswith('//') and not s.startswith(('0,', '1,', 'Video,')):
            continue
        if section in ('Editor',) and s.startswith('Bookmarks'):
            continue
        out.append(line)
    return out


def meta_from(path):
    c = Chart.load(path)
    return {k: c.meta[k] for k in ('Artist', 'ArtistUnicode', 'Title', 'TitleUnicode', 'Creator', 'Source', 'Tags',
                                     'BeatmapSetID', 'AudioFilename', 'PreviewTime') if k in c.meta}


def guess_meta(audio_path):
    stem = os.path.splitext(os.path.basename(audio_path))[0]
    folder = os.path.basename(os.path.dirname(audio_path))
    src = stem if ' - ' in stem else re.sub(r'^\d+\s+', '', folder) if ' - ' in folder else stem
    artist, _, title = src.partition(' - ')
    if not title:
        artist, title = '', src
    return {'Artist': artist.strip(), 'Title': title.strip(), 'AudioFilename': os.path.basename(audio_path)}


def export_osz(folder, out_path):
    names = []
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(folder)):
            p = os.path.join(folder, f)
            if not os.path.isfile(p) or f.lower().endswith(('.bak', '.osz', '.tmp')):
                continue
            if os.path.abspath(p) == os.path.abspath(out_path):
                continue
            z.write(p, f)
            names.append(f)
    return names


def red_lines_from_segments(segments):
    out = []
    for s in segments:
        out.append(TimingPoint(float(round(s.start * 1000)), 60000.0 / s.bpm, 4, 2, 0, 70, True, 0))
    return out


def fmt_ms(ms):
    ms = int(round(ms))
    sign = '-' if ms < 0 else ''
    ms = abs(ms)
    return f'{sign}{ms // 60000:02d}:{ms // 1000 % 60:02d}:{ms % 1000:03d}'


__all__ = ['Chart', 'DIVISORS', 'LAYOUTS', 'NUMBER_KEYS', 'export_osz', 'guess_meta', 'meta_from', 'template_from',
           'red_lines_from_segments', 'fmt_ms', '_num', 'update_meta_file', 'META_KEYS', 'SET_KEYS']
