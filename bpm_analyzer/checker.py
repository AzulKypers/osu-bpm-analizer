from dataclasses import dataclass, field

import numpy as np

from .core import ONSET_LATENCY, _beat_phase, _fine_bpm, onset_envelope
from .region import _onsets
from .sp import gaussian_filter1d, resample_poly, uniform_filter1d

SR = 22050
BIAS = -0.0075


@dataclass
class Issue:
    start: float
    end: float
    error_ms: float
    kind: str
    local_bpm: float
    offset: float
    section: int = 0


@dataclass
class GridReport:
    bpm: float
    offset: float
    duration: float
    times: np.ndarray
    errors: np.ndarray
    confidence: np.ndarray
    valid: np.ndarray
    sync: np.ndarray
    fit: float
    tol_ms: float
    fine_bpm: float
    fine_offset: float
    fine_fit: float
    issues: list = field(default_factory=list)
    periods: np.ndarray = None
    sections: list = field(default_factory=list)


class Audio:
    def __init__(self, samples, sr):
        x = np.asarray(samples, dtype=np.float32)
        if x.ndim == 2:
            x = x.mean(axis=1)
        if sr != SR:
            g = np.gcd(int(sr), SR)
            x = resample_poly(x, SR // g, int(sr) // g).astype(np.float32)
        self.env, _, self.fps = onset_envelope(x, SR)
        self.duration = len(self.env) / self.fps
        self.onsets, self.strength = _onsets(self.env, self.fps, 0.0)
        self.smooth = gaussian_filter1d(self.env.astype(np.float64), 1.0)


def _wrap(v, period):
    return (v + period / 2) % period - period / 2


def _local_error(times, strength, offset, period, bins):
    r = _wrap(times - offset, period)
    w = strength
    edges = np.linspace(-period / 2, period / 2, bins + 1)
    hist, _ = np.histogram(r, bins=edges, weights=w)
    half = max(1, int(round(0.012 / period * bins)))
    k = np.hanning(2 * half + 1)
    ext = np.concatenate([hist[-half:], hist, hist[:half]])
    conv = np.convolve(ext, k, mode='valid')
    i = int(np.argmax(conv))
    lo, hi = max(0, i - 1), min(bins - 1, i + 1)
    if 0 < i < bins - 1:
        a, b, c = conv[i - 1], conv[i], conv[i + 1]
        den = a - 2 * b + c
        shift = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    else:
        shift = 0.0
    centre = edges[0] + (i + 0.5 + float(np.clip(shift, -0.5, 0.5))) * (period / bins)
    mean = float(conv.mean()) + 1e-9
    near = np.abs(r - centre) <= 0.02
    sel = near & (w > 0)
    if sel.sum() >= 2:
        centre = float(np.average(r[sel], weights=w[sel]))
    return centre, float(conv[i] / mean), int(sel.sum())


def _l1_min(prev, lam):
    m = len(prev)
    idx = np.arange(m)
    g = prev - lam * idx
    cm = np.minimum.accumulate(g)
    af = np.maximum.accumulate(np.where(g <= cm, idx, 0))
    fwd = cm + lam * idx
    h = (prev + lam * idx)[::-1]
    cmb = np.minimum.accumulate(h)
    ab = np.maximum.accumulate(np.where(h <= cmb, idx, 0))
    bwd = cmb[::-1] - lam * idx
    ab = (m - 1 - ab)[::-1]
    use_b = bwd < fwd
    return np.where(use_b, bwd, fwd), np.where(use_b, ab, af)


def scan(audio, bpm, offset, window_beats=8, min_conf=1.5, step_ms=1.0, jump_cost=20.0, lo=None, hi=None):
    period = 60.0 / bpm
    dur = audio.duration
    lo = 0.0 if lo is None else max(0.0, lo)
    hi = dur if hi is None else min(dur, hi)
    k0 = int(np.ceil((lo - offset) / period - 1e-9))
    k1 = int(np.ceil((hi - offset) / period - 1e-9)) - 1
    if k1 <= k0:
        z = np.zeros(0)
        return z, z, z, z.astype(bool)
    es = audio.smooth
    fps = audio.fps
    shifts = np.arange(-period / 2, period / 2, step_ms / 1000.0)
    beats = offset + np.arange(k0, k1 + 1) * period
    pos = (beats[:, None] + shifts[None, :] + ONSET_LATENCY + BIAS) * fps
    vals = np.interp(pos, np.arange(len(es)), es, left=0.0, right=0.0)
    win = uniform_filter1d(vals, size=window_beats, axis=0, mode='nearest')
    mu = win.mean(axis=1, keepdims=True)
    sd = win.std(axis=1, keepdims=True) + 1e-9
    z = (win - mu) / sd
    lam = jump_cost / (period * 1000.0 / 2) * step_ms
    n, m = z.shape
    acc = -z[0]
    back = np.zeros((n, m), dtype=np.int32)
    for k in range(1, n):
        best, arg = _l1_min(acc, lam)
        back[k] = arg
        acc = best - z[k]
    path = np.empty(n, dtype=np.int64)
    path[-1] = int(np.argmin(acc))
    for k in range(n - 1, 0, -1):
        path[k - 1] = back[k, path[k]]
    errs = shifts[path] * 1000.0
    conf = z[np.arange(n), path]
    valid = (conf >= min_conf) & (win.max(axis=1) > 1e-6)
    scan.z0 = z[:, int(np.argmin(np.abs(shifts)))]
    return beats, errs, conf, valid


def _fit_line(t, e):
    if len(t) < 3:
        return 0.0, float(np.mean(e)) if len(e) else 0.0
    A = np.vstack([t, np.ones_like(t)]).T
    s, a = np.linalg.lstsq(A, e, rcond=None)[0]
    return float(s), float(a)


def _runs(mask):
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


def _stable_runs(times, errs, valid, step_ms=12.0, max_gap=4):
    idx = np.where(valid)[0]
    runs, cur = [], []
    for i in idx:
        if cur and (i - cur[-1] > max_gap or abs(errs[i] - errs[cur[-1]]) > step_ms):
            runs.append(cur)
            cur = []
        cur.append(i)
    if cur:
        runs.append(cur)
    return runs


def _fit_of(errs, valid, tol_ms, ok=None):
    if not valid.sum():
        return 0.0
    good = np.abs(errs) <= tol_ms
    if ok is not None:
        good = good | ok
    return float(np.mean(good[valid]))


def _offbeat(errs, z0, period):
    p = period * 1000.0
    a = np.abs(errs)
    near = np.zeros(len(errs), dtype=bool)
    for d in (2, 3, 4):
        for k in range(1, d):
            f = k * p / d
            if f <= p / 2 + 1:
                near |= np.abs(a - f) <= 10.0
    return near & (a > 35.0) & (z0 > 0.4)


def _try_grid(audio, bpm, offset, ta, tb, tol_ms, lo=None, hi=None):
    t1, e1, _, v1 = scan(audio, bpm, offset, lo=lo, hi=hi)
    sel = v1 & (t1 >= ta) & (t1 <= tb)
    if sel.sum() < 4:
        return None
    off = offset + float(np.median(e1[sel])) / 1000.0
    t2, e2, _, v2 = scan(audio, bpm, off, lo=lo, hi=hi)
    inn = (t2 >= ta) & (t2 <= tb)
    return off, _fit_of(e2[inn], v2[inn], tol_ms / 2), _fit_of(e2, v2, tol_ms)


def _main_group(times, errs, runs, tol_ms):
    runs = [r for r in runs if len(r) >= 4]
    if not runs:
        return None
    groups = []
    for r in sorted(runs, key=lambda r: times[r[0]]):
        t0 = times[r[0]]
        e0 = float(np.median(errs[r[:6]]))
        placed = False
        for g in groups:
            tg, eg = times[g], errs[g]
            if len(g) >= 8:
                sl, a = _fit_line(tg, eg)
                pred = sl * t0 + a
            else:
                pred = float(np.median(eg[-6:]))
            if abs(e0 - pred) <= tol_ms:
                g.extend(r)
                placed = True
                break
        if not placed:
            groups.append(list(r))
    best = max(len(g) for g in groups)
    for g in groups:
        if len(g) >= 0.6 * best:
            return np.array(sorted(g))
    return None


def check(audio, bpm, offset, tol_ms=15.0, meter=4, lo=None, hi=None):
    period = 60.0 / bpm
    times, errs, conf, valid = scan(audio, bpm, offset, lo=lo, hi=hi)
    if len(times) == 0:
        z = np.zeros(0)
        return GridReport(bpm=bpm, offset=offset, duration=audio.duration, times=z, errors=z, confidence=z,
                          valid=z.astype(bool), sync=z.astype(bool), fit=0.0, tol_ms=tol_ms, fine_bpm=bpm,
                          fine_offset=offset, fine_fit=0.0, issues=[], periods=z)
    sync = _offbeat(errs, scan.z0, period)
    fit = _fit_of(errs, valid, tol_ms, sync)

    fine_bpm, fine_offset, fine_fit = bpm, offset, fit
    group = _main_group(times, errs, _stable_runs(times, errs, valid), tol_ms)
    if group is not None and len(group) >= 8:
        tv, ev = times[group], errs[group] / 1000.0
        ta, tb = float(tv[0]), float(tv[-1])
        sl, _ = _fit_line(tv, ev)
        cand_bpm = bpm / (1.0 + sl)
        if abs(cand_bpm / bpm - 1) < 0.02 and tb - ta > 4 * period:
            if tb - ta > 16 * period:
                cand_bpm, _ = _fine_bpm(audio.env, audio.fps, ta, tb, cand_bpm, rel=0.003)
            cand_bpm = float(cand_bpm)
            if abs(cand_bpm - bpm) < 0.0005:
                cand_bpm = bpm
            in1 = (times >= ta) & (times <= tb)
            g_old = _fit_of(errs[in1], valid[in1], tol_ms / 2)
            tries = [bpm]
            for rb in (float(round(cand_bpm)), round(cand_bpm * 2) / 2.0, cand_bpm):
                if rb not in tries and (rb == cand_bpm or abs(rb - cand_bpm) < 0.08):
                    tries.append(rb)
            found = []
            for cb in tries:
                r = _try_grid(audio, cb, offset, ta, tb, tol_ms, lo, hi)
                if r is not None:
                    found.append((cb,) + r)
            if found:
                top = max(f[2] for f in found)
                cb, cand_off, g_new, full = next(f for f in found if f[2] >= top - 0.03)
                shift = cand_off - offset
                if g_new > g_old + 0.02 or (abs(shift) * 1000 >= 4 and g_new >= g_old) or (cb != bpm and g_new >= g_old):
                    fine_bpm, fine_offset, fine_fit = cb, float(cand_off), full

    bad = valid & (np.abs(errs) > tol_ms) & ~sync
    filled = bad.copy()
    for i in range(1, len(bad) - 1):
        if not bad[i] and bad[i - 1] and bad[i + 1]:
            filled[i] = True
    raw = [(a, b) for a, b in _runs(filled) if b - a + 1 >= 3 and valid[a:b + 1].sum() >= 3]
    merged = []
    for a, b in raw:
        if merged:
            pa, pb = merged[-1]
            e_prev = float(np.median(errs[pa:pb + 1][valid[pa:pb + 1]]))
            e_cur = float(np.median(errs[a:b + 1][valid[a:b + 1]]))
            if times[a] - times[pb] < 2.5 and abs(e_cur - e_prev) < 20.0:
                merged[-1] = (pa, b)
                continue
        merged.append((a, b))
    issues = []
    for a, b in merged:
        seg = slice(a, b + 1)
        vm = valid[seg]
        ts, es = times[seg][vm], errs[seg][vm]
        slope, _ = _fit_line(ts, es / 1000.0)
        first_err = float(np.median(es[:4]))
        t0, t1 = float(times[a]), float(times[b])
        lb = bpm / (1.0 + slope) if abs(slope) < 0.2 else bpm
        if t1 - t0 >= 4 * period:
            fb, _ = _fine_bpm(audio.env, audio.fps, max(0.0, t0 - period), min(audio.duration, t1 + period), lb,
                              rel=0.04)
            if abs(fb / bpm - 1) > abs(lb / bpm - 1) * 0.5:
                lb = fb
        rel = abs(lb / bpm - 1)
        q = max(2, len(es) // 4)
        drift_ms = abs(float(np.median(es[-q:])) - float(np.median(es[:q])))
        if rel >= 0.01:
            kind = 'bpm'
        elif drift_ms > tol_ms * 1.5:
            kind = 'drift'
        else:
            kind = 'jump'
        issues.append(Issue(start=t0, end=t1 + period, error_ms=float(np.median(es)), kind=kind,
                            local_bpm=float(lb), offset=float(t0 + first_err / 1000.0)))
    if abs(fine_bpm - bpm) >= 0.005:
        pf = 60.0 / fine_bpm
        for it in issues:
            if it.kind in ('jump', 'drift'):
                tm = (it.start + it.end) / 2
                pred = _wrap((fine_offset - offset) + (tm - offset) / period * (pf - period), period) * 1000.0
                if abs(it.error_ms - pred) < tol_ms:
                    it.kind = 'drift'
    sv = valid & sync
    sf = sv.copy()
    for i in range(1, len(sv) - 1):
        if not sv[i] and sv[i - 1] and sv[i + 1]:
            sf[i] = True
    sruns = []
    for a, b in _runs(sf):
        if sruns and times[a] - times[sruns[-1][1]] < 3.0:
            sruns[-1] = (sruns[-1][0], b)
        else:
            sruns.append((a, b))
    for a, b in sruns:
        if sv[a:b + 1].sum() >= 8:
            es = errs[a:b + 1][sv[a:b + 1]]
            issues.append(Issue(start=float(times[a]), end=float(times[b] + period), error_ms=float(np.median(es)),
                                kind='sync', local_bpm=float(bpm), offset=float(times[a])))
    issues.sort(key=lambda it: it.start)
    return GridReport(bpm=bpm, offset=offset, duration=audio.duration, times=times, errors=errs, confidence=conf,
                      valid=valid, sync=sync, fit=fit, tol_ms=tol_ms, fine_bpm=fine_bpm, fine_offset=fine_offset,
                      fine_fit=fine_fit, issues=issues, periods=np.full(len(times), period))


def check_multi(audio, lines, tol_ms=15.0):
    lines = sorted(lines, key=lambda x: x[0])
    reps = []
    for i, (start, bpm, meter) in enumerate(lines):
        lo = None if i == 0 else start
        hi = lines[i + 1][0] if i + 1 < len(lines) else None
        r = check(audio, bpm, start, tol_ms, meter, lo, hi)
        for it in r.issues:
            it.section = i
        reps.append(r)
    cat = lambda name: np.concatenate([getattr(r, name) for r in reps]) if reps else np.zeros(0)
    times, errs, valid, sync = cat('times'), cat('errors'), cat('valid').astype(bool), cat('sync').astype(bool)
    issues = [it for r in reps for it in r.issues]
    fit = _fit_of(errs, valid, tol_ms, sync)
    b0 = reps[0]
    tot = sum(len(r.times) for r in reps) or 1
    fine_fit = sum(r.fine_fit * len(r.times) for r in reps) / tot
    return GridReport(bpm=b0.bpm, offset=b0.offset, duration=audio.duration, times=times, errors=errs,
                      confidence=cat('confidence'), valid=valid, sync=sync, fit=fit, tol_ms=tol_ms,
                      fine_bpm=b0.fine_bpm, fine_offset=b0.fine_offset, fine_fit=fine_fit, issues=issues,
                      periods=cat('periods'), sections=reps)


def refine(audio, bpm, t0=0.0, t1=None, near=None, lo=None, hi=None):
    t1 = audio.duration if t1 is None else t1
    fb, _ = _fine_bpm(audio.env, audio.fps, t0, t1, bpm, rel=0.02)
    p = 60.0 / fb
    ph = float(np.mod(_beat_phase(audio.env, audio.fps, t0, t1, fb), p))
    if lo is not None:
        ph = ph + np.ceil((lo - ph) / p - 1e-9) * p
    rep = check(audio, float(fb), ph, lo=lo, hi=hi)
    fb, ph = rep.fine_bpm, rep.fine_offset
    p = 60.0 / fb
    if near is not None:
        ph = ph + round((near - ph) / p) * p
    ph = ph - np.floor(ph / p) * p if ph < 0 or near is None else ph
    return float(fb), float(ph)


class Tapper:
    def __init__(self, reset_after=2.5):
        self.taps = []
        self.reset_after = reset_after

    def tap(self, t):
        if self.taps and (t - self.taps[-1] > self.reset_after or t <= self.taps[-1]):
            self.taps = []
        self.taps.append(t)

    def clear(self):
        self.taps = []

    def result(self):
        n = len(self.taps)
        if n < 2:
            return None
        t = np.array(self.taps)
        k = np.arange(n)
        if n == 2:
            period = t[1] - t[0]
            intercept = t[0]
            jitter = 0.0
        else:
            period, intercept = np.polyfit(k, t, 1)
            jitter = float(np.std(t - (intercept + period * k)) * 1000.0)
        if period <= 0:
            return None
        return {'bpm': 60.0 / period, 'offset': float(intercept % period), 'taps': n, 'jitter_ms': jitter,
                'period': float(period)}


def timing_lines(sections, issues=()):
    sections = sorted(sections, key=lambda x: x[0])
    lines = [(t, b, m, 0) for t, b, m in sections]
    for it in issues:
        if it.kind == 'sync' or it.section >= len(sections):
            continue
        st, bpm, meter = sections[it.section]
        nxt = sections[it.section + 1][0] if it.section + 1 < len(sections) else None
        if it.kind == 'bpm':
            lines.append((it.offset, it.local_bpm, meter, 1))
            base = 60.0 / bpm
            back = st + round((it.end - st) / base) * base
            if nxt is None or back < nxt - 0.05:
                lines.append((back, bpm, meter, 1))
        else:
            lines.append((it.offset, bpm, meter, 1))
    lines.sort(key=lambda x: (x[0], x[3]))
    out = []
    for ln in lines:
        if out and abs(ln[0] - out[-1][0]) < 0.05:
            if out[-1][3] == 1:
                out[-1] = ln
        else:
            out.append(ln)
    return [f'{int(round(t * 1000))},{60000.0 / b:.12g},{m},2,0,60,1,0' for t, b, m, _ in out]


def snap_table(bpm):
    beat = 60000.0 / bpm
    return [(d, beat / d) for d in (1, 2, 3, 4, 6, 8, 12, 16)]
