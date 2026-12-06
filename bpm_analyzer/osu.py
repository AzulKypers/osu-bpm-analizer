import os
import re
import shutil
from dataclasses import dataclass, field, replace

SV_MIN, SV_MAX = 0.01, 10.0


def _num(x):
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f'{x:.15g}'


@dataclass
class TimingPoint:
    time: float
    beat_length: float
    meter: int = 4
    sample_set: int = 0
    sample_index: int = 0
    volume: int = 100
    uninherited: bool = True
    effects: int = 0
    raw: str = field(default=None, compare=False, repr=False)

    @property
    def bpm(self):
        return 60000.0 / self.beat_length if self.uninherited and self.beat_length > 0 else None

    @property
    def sv(self):
        if self.uninherited:
            return 1.0
        return -100.0 / self.beat_length if self.beat_length < 0 else 1.0

    @property
    def kiai(self):
        return bool(self.effects & 1)

    @classmethod
    def parse(cls, line):
        p = [x.strip() for x in line.split(',')]
        if len(p) < 2:
            raise ValueError(line)
        t, bl = float(p[0]), float(p[1])
        get = lambda i, d: int(float(p[i])) if len(p) > i and p[i] != '' else d
        unin = get(6, 1 if bl > 0 else 0)
        return cls(t, bl, get(2, 4) or 4, get(3, 0), get(4, 0), get(5, 100), bool(unin) and bl > 0, get(7, 0),
                   line.strip())

    def to_line(self):
        if self.raw:
            return self.raw
        return ','.join((_num(self.time), _num(self.beat_length), str(self.meter), str(self.sample_set),
                         str(self.sample_index), str(self.volume), '1' if self.uninherited else '0',
                         str(self.effects)))


def sv_point(time, sv, template):
    return TimingPoint(time, round(-100.0 / sv, 8), template.meter, template.sample_set, template.sample_index,
                       template.volume, False, template.effects)


def parse_timing_text(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(('//', '[')):
            continue
        try:
            out.append(TimingPoint.parse(line))
        except ValueError:
            continue
    return out


class OsuMap:

    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as fh:
            raw = fh.read()
        self.bom = raw.startswith(b'\xef\xbb\xbf')
        text = raw.decode('utf-8-sig', errors='replace')
        self.newline = '\r\n' if '\r\n' in text else '\n'
        self.lines = text.splitlines()
        self.meta = {}
        self.timing_points = []
        self.hit_objects = []
        section = None
        for line in self.lines:
            s = line.strip()
            if s.startswith('[') and s.endswith(']'):
                section = s[1:-1]
                continue
            if not s or s.startswith('//'):
                continue
            if section in ('General', 'Metadata', 'Difficulty'):
                if ':' in s:
                    k, v = s.split(':', 1)
                    self.meta[k.strip()] = v.strip()
            elif section == 'TimingPoints':
                try:
                    self.timing_points.append(TimingPoint.parse(s))
                except ValueError:
                    pass
            elif section == 'HitObjects':
                p = s.split(',')
                try:
                    t, typ = int(float(p[2])), int(p[3])
                except (IndexError, ValueError):
                    continue
                end = t
                if typ & (8 | 128) and len(p) > 5:
                    try:
                        end = int(float(p[5].split(':')[0]))
                    except ValueError:
                        pass
                self.hit_objects.append((t, end))

    @property
    def title(self):
        return self.meta.get('Title', '')

    @property
    def artist(self):
        return self.meta.get('Artist', '')

    @property
    def version(self):
        return self.meta.get('Version', '')

    @property
    def creator(self):
        return self.meta.get('Creator', '')

    @property
    def mode(self):
        try:
            return int(self.meta.get('Mode', '0'))
        except ValueError:
            return 0

    @property
    def audio_path(self):
        a = self.meta.get('AudioFilename')
        return os.path.join(os.path.dirname(self.path), a) if a else None

    @property
    def display(self):
        return f'{self.artist} - {self.title} [{self.version}]'

    def last_time(self):
        if self.hit_objects:
            return max(e for _, e in self.hit_objects)
        return max((tp.time for tp in self.timing_points), default=0)

    def red_lines(self):
        return sorted((tp for tp in self.timing_points if tp.uninherited), key=lambda tp: tp.time)

    def green_lines(self):
        return sorted((tp for tp in self.timing_points if not tp.uninherited), key=lambda tp: tp.time)

    def render(self, timing_points, version=None, beatmap_id=None):
        out, section, blanks = [], None, 0
        for line in self.lines:
            s = line.strip()
            if s.startswith('[') and s.endswith(']'):
                if section == 'TimingPoints':
                    out.extend(tp.to_line() for tp in sort_points(timing_points))
                    out.extend([''] * max(1, blanks))
                section = s[1:-1]
                out.append(line)
                continue
            if section == 'TimingPoints':
                blanks = blanks + 1 if not s else 0
                continue
            if section == 'Metadata' and version is not None and re.match(r'\s*Version\s*:', line):
                out.append(f'Version:{version}')
                continue
            if section == 'Metadata' and beatmap_id is not None and re.match(r'\s*BeatmapID\s*:', line):
                out.append(f'BeatmapID:{beatmap_id}')
                continue
            out.append(line)
        if section == 'TimingPoints':
            out.extend(tp.to_line() for tp in sort_points(timing_points))
        text = self.newline.join(out)
        if not text.endswith(self.newline):
            text += self.newline
        return text

    def save(self, timing_points, path, version=None, beatmap_id=None, backup=True):
        if os.path.abspath(path) == os.path.abspath(self.path) and backup:
            shutil.copy2(self.path, self.path + '.bak')
        data = self.render(timing_points, version, beatmap_id).encode('utf-8')
        if self.bom:
            data = b'\xef\xbb\xbf' + data
        with open(path, 'wb') as fh:
            fh.write(data)
        return path

    def filename_for(self, version):
        name = f'{self.artist} - {self.title} ({self.creator}) [{version}].osu'
        name = re.sub(r'[\\/:*?"<>|]', '', name)
        return os.path.join(os.path.dirname(self.path), name)


def sort_points(tps):
    return sorted(tps, key=lambda tp: (tp.time, 0 if tp.uninherited else 1))


def bpm_durations(tps, last_time):
    reds = sorted((tp for tp in tps if tp.uninherited), key=lambda tp: tp.time)
    dur = {}
    for i, r in enumerate(reds):
        end = reds[i + 1].time if i + 1 < len(reds) else max(last_time, r.time)
        key = round(r.bpm, 3)
        dur[key] = dur.get(key, 0.0) + max(0.0, end - r.time)
    return sorted(dur.items(), key=lambda kv: -kv[1])


def dominant_bpm(tps, last_time):
    d = bpm_durations(tps, last_time)
    return d[0][0] if d else None


def detect_normalized(tps, tol=1.0, spread=0.015):
    reds = [tp for tp in tps if tp.uninherited]
    greens = [tp for tp in tps if not tp.uninherited]
    prods, bpms = [], set()
    for r in reds:
        g = next((g for g in greens if abs(g.time - r.time) <= tol), None)
        if g is None:
            continue
        prods.append(g.sv * r.bpm)
        bpms.add(round(r.bpm, 2))
    if len(prods) < 2 or len(bpms) < 2:
        return None
    med = sorted(prods)[len(prods) // 2]
    med = round(med, 3) if abs(med - round(med, 3)) < 1e-6 else med
    if all(abs(p / med - 1) <= spread for p in prods):
        for r in reds:
            if not any(abs(g.time - r.time) <= tol for g in greens) and abs(r.bpm / med - 1) > spread:
                return None
        return med
    return None


def normalize(tps, ref_bpm, keep_sv=True, tol=1.0, prior_ref='auto'):
    reds = sorted((tp for tp in tps if tp.uninherited), key=lambda tp: tp.time)
    greens = sorted((tp for tp in tps if not tp.uninherited), key=lambda tp: tp.time)
    if not reds:
        raise ValueError('no red lines')
    if prior_ref == 'auto':
        prior_ref = detect_normalized(tps, tol) if keep_sv else None
    report = {'reds': len(reds), 'greens_before': len(greens), 'clamped': 0, 'created': 0,
              'prior_ref': prior_ref}
    undo = (lambda bpm: bpm / prior_ref) if prior_ref else (lambda bpm: 1.0)

    def clamp(sv):
        c = min(SV_MAX, max(SV_MIN, sv))
        if abs(c - sv) > 1e-9:
            report['clamped'] += 1
        return c

    def red_for(t):
        cur = reds[0]
        for r in reds:
            if r.time <= t + tol:
                cur = r
            else:
                break
        return cur

    on_red, used = {}, set()
    for g in greens:
        for r in reds:
            if abs(g.time - r.time) <= tol:
                on_red[id(r)] = g
                used.add(id(g))
    out = []
    for r in reds:
        out.append(replace(r))
        f = ref_bpm / r.bpm
        g = on_red.get(id(r))
        base = g.sv * undo(r.bpm) if (g is not None and keep_sv) else 1.0
        sv = clamp(base * f)
        if g is not None or abs(sv - 1.0) > 1e-9:
            out.append(sv_point(r.time, sv, g if g is not None else r))
            if g is None:
                report['created'] += 1
    for g in greens:
        if id(g) in used:
            continue
        bpm = red_for(g.time).bpm
        sv = clamp((g.sv * undo(bpm) if keep_sv else 1.0) * ref_bpm / bpm)
        out.append(sv_point(g.time, sv, g))
    out = sort_points(out)
    report['greens_after'] = sum(1 for tp in out if not tp.uninherited)
    return out, report


def sv_effects(tps, tol=1.0):
    greens = sorted((tp for tp in tps if not tp.uninherited), key=lambda tp: tp.time)
    prior = detect_normalized(tps, tol)
    if not prior:
        return greens
    reds = sorted((tp for tp in tps if tp.uninherited), key=lambda tp: tp.time)
    out = []
    for g in greens:
        cur = reds[0] if reds else None
        for r in reds:
            if r.time <= g.time + tol:
                cur = r
            else:
                break
        sv = g.sv * cur.bpm / prior if cur is not None else g.sv
        if (cur is not None and abs(cur.time - g.time) <= tol and abs(sv - 1.0) < 1e-4
                and g.kiai == cur.kiai and g.volume == cur.volume):
            continue
        out.append(sv_point(g.time, sv, g))
    return out


def timing_from_segments(segments, template_tps):
    tps = sort_points(template_tps)
    reds = []
    for s in segments:
        t = round(s.start * 1000)
        tmpl = TimingPoint(0, 500)
        for tp in tps:
            if tp.time <= t:
                tmpl = tp
        reds.append(TimingPoint(float(t), 60000.0 / s.bpm, 4, tmpl.sample_set, tmpl.sample_index, tmpl.volume,
                                True, tmpl.effects & ~1))
    return reds


def find_maps(folder):
    try:
        return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith('.osu'))
    except OSError:
        return []
