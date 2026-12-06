from dataclasses import dataclass, field

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from .sp import median_filter, uniform_filter1d, gaussian_filter1d

from .audio import load_audio

NFFT = 2048
HOP = 256
ONSET_LATENCY = 0.015


@dataclass
class Params:
    min_bpm: float = 40.0
    max_bpm: float = 320.0
    bins_per_octave: int = 96
    win_sec: float = 8.0
    hop_sec: float = 0.5
    switch_penalty: float = 6.0
    drift_penalty: float = 0.15
    related_penalty: float = 8.0
    min_segment_sec: float = 4.0
    merge_tol: float = 0.02
    downbeat_lookahead: float = 2.0
    downbeat_ratio: float = 1.0
    consolidate_ratio: float = 0.7
    neighbor_explain: float = 0.75
    beat_level: bool = True
    beat_window: float = 4.0
    beat_tightness: float = 100.0
    beat_penalty: float = 30.0
    merge_explain: float = 0.6
    hybrid_margin: float = 0.15
    glitch_fit: float = 0.3
    live: bool = False
    live_drift_tol: float = 0.02
    live_drift_frac: float = 0.2
    live_tol: float = 0.012
    live_margin: float = 0.15
    prior_center: float = 170.0
    octave: float = 1.0
    ramp: bool = True
    ramp_margin: float = 0.2
    prior_octaves: float = 0.95
    round_tol: float = 0.07
    round_fit: float = 0.97
    phase_bands: bool = True
    flip_low: float = 0.0
    flip_mid: float = 0.05


@dataclass
class Segment:
    start: float
    end: float
    bpm: float
    offset: float
    confidence: float = 0.0


@dataclass
class Result:
    path: str
    duration: float
    segments: list = field(default_factory=list)

    @property
    def main_bpm(self):
        if not self.segments:
            return None
        durs = {}
        for s in self.segments:
            key = round(s.bpm, 1)
            durs[key] = durs.get(key, 0) + (s.end - s.start)
        return max(durs, key=durs.get)


def _log_filterbank(sr, n_fft, n_bands_per_oct=12, fmin=30.0, fmax=11000.0):
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    n_oct = np.log2(fmax / fmin)
    centers = fmin * 2.0 ** (np.arange(int(n_oct * n_bands_per_oct) + 2) / n_bands_per_oct)
    fb = []
    for lo, c, hi in zip(centers[:-2], centers[1:-1], centers[2:]):
        up = (freqs - lo) / (c - lo)
        down = (hi - freqs) / (hi - c)
        tri = np.maximum(0, np.minimum(up, down))
        if tri.sum() == 0:
            tri[np.argmin(np.abs(freqs - c))] = 1.0
        fb.append(tri / tri.sum())
    return np.array(fb, dtype=np.float32), centers[1:-1]


PHASE_EDGES = ((20.0, 90.0), (200.0, 500.0), (500.0, 1500.0), (1500.0, 4000.0))


def onset_envelope(x, sr):
    return _onset(x, sr)[:3]


def _onset(x, sr, extra=False):
    peak = np.max(np.abs(x)) if len(x) else 0
    if peak > 0:
        x = x / peak
    pad = NFFT // 2
    xp = np.pad(x, (pad, pad))
    frames = sliding_window_view(xp, NFFT)[::HOP]
    n = frames.shape[0]
    fb, centers = _log_filterbank(sr, NFFT)
    win = np.hanning(NFFT).astype(np.float32)
    bands = np.empty((n, fb.shape[0]), dtype=np.float32)
    freqs = np.fft.rfftfreq(NFFT, 1.0 / sr)
    masks = [(freqs >= lo) & (freqs < hi) for lo, hi in PHASE_EDGES] if extra else []
    ext = np.empty((len(masks), n), dtype=np.float32)
    for s in range(0, n, 2048):
        spec = np.abs(np.fft.rfft(frames[s:s + 2048] * win, axis=1)).astype(np.float32)
        bands[s:s + 2048] = spec @ fb.T
        for k, m in enumerate(masks):
            ext[k, s:s + 2048] = np.log1p(1000.0 * spec[:, m].mean(axis=1))
    logb = np.log1p(1000.0 * bands)
    diff = np.zeros_like(logb)
    diff[2:] = logb[2:] - logb[:-2]
    np.maximum(diff, 0, out=diff)
    fps = sr / HOP
    low = centers < 200.0

    def finish(e):
        e = e - uniform_filter1d(e, int(fps * 0.5))
        e = np.maximum(e, 0)
        s = np.percentile(e, 99) if len(e) else 0
        return (e / s if s > 0 else e).astype(np.float32)

    out = finish(diff.sum(axis=1)), finish(diff[:, low].sum(axis=1)), fps
    if not extra:
        return out + (None,)
    d = np.zeros_like(ext)
    d[:, 2:] = ext[:, 2:] - ext[:, :-2]
    np.maximum(d, 0, out=d)
    d = d - uniform_filter1d(d, int(fps * 0.5), axis=1)
    np.maximum(d, 0, out=d)
    d = gaussian_filter1d(d, 1.0, axis=1)
    return out + (d / (d.mean(axis=1, keepdims=True) + 1e-9),)


def _tempo_grid(p):
    n = int(np.floor(np.log2(p.max_bpm / p.min_bpm) * p.bins_per_octave)) + 1
    return p.min_bpm * 2.0 ** (np.arange(n) / p.bins_per_octave)


HARMONICS = (1, 2, 4)


def tempogram(env, fps, bpms, p):
    W = int(round(p.win_sec * fps))
    H = max(1, int(round(p.hop_sec * fps)))
    padded = np.pad(env, (W // 2, W // 2))
    win_view = sliding_window_view(padded, W)[::H]
    times = np.arange(win_view.shape[0]) * H / fps
    hann = np.hanning(W).astype(np.float32)
    t = np.arange(W) / fps
    Es = [np.exp(-2j * np.pi * (h * bpms / 60.0)[:, None] * t[None, :]).astype(np.complex64)
          for h in HARMONICS]
    S = np.zeros((len(times), len(bpms)), dtype=np.float32)
    energy = np.empty(len(times), dtype=np.float32)
    for s in range(0, len(times), 512):
        blk = win_view[s:s + 512].astype(np.float32)
        energy[s:s + len(blk)] = blk.mean(axis=1)
        blk = (blk - blk.mean(axis=1, keepdims=True)) * hann
        for E in Es:
            S[s:s + len(blk)] += np.abs(blk @ E.T)
    return times, S, energy


def salience(S, bpms, p):
    prior = np.exp(-0.5 * (np.log2(bpms / p.prior_center) / p.prior_octaves) ** 2)
    S = S * prior[None, :]
    return S / (S.max(axis=1, keepdims=True) + 1e-9)


RELATED = (2.0, 0.5, 1.5, 2 / 3, 3.0, 1 / 3, 4 / 3, 3 / 4)


def transition_costs(bpms, p):
    lr = np.log2(bpms)[:, None] - np.log2(bpms)[None, :]
    C = np.full(lr.shape, p.switch_penalty, dtype=np.float32)
    for m in RELATED:
        C[np.abs(lr - np.log2(m)) < 0.025] = p.switch_penalty + p.related_penalty
    d = np.abs(np.arange(len(bpms))[:, None] - np.arange(len(bpms))[None, :])
    C[d == 1] = p.drift_penalty
    C[d == 0] = 0.0
    return C


def viterbi(S, bpms, p, floor=0.03):
    obs = np.log(S + floor).astype(np.float32)
    C = transition_costs(bpms, p)
    n_t, n_s = obs.shape
    back = np.empty((n_t, n_s), dtype=np.int32)
    score = obs[0].copy()
    for t in range(1, n_t):
        M = score[:, None] - C
        arg = np.argmax(M, axis=0)
        back[t] = arg
        score = M[arg, np.arange(n_s)] + obs[t]
    path = np.empty(n_t, dtype=np.int32)
    path[-1] = int(np.argmax(score))
    for t in range(n_t - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return path


def _path_to_segments(path, bpms, times, p, duration):
    segs = []
    start = 0
    for i in range(1, len(path) + 1):
        if i == len(path) or abs(int(path[i]) - int(path[i - 1])) > 1 or \
                abs(np.log2(bpms[path[i]] / bpms[path[start]])) > 0.03:
            segs.append([times[start], times[i] if i < len(path) else duration,
                         float(np.median(bpms[path[start:i]]))])
            start = i
    segs[0][0] = 0.0
    return _merge_segments(segs, p)


def _merge_segments(segs, p):
    changed = True
    while changed and len(segs) > 1:
        changed = False
        out = [segs[0]]
        for s in segs[1:]:
            if abs(s[2] / out[-1][2] - 1) < p.merge_tol:
                d0, d1 = out[-1][1] - out[-1][0], s[1] - s[0]
                out[-1] = [out[-1][0], s[1], (out[-1][2] * d0 + s[2] * d1) / (d0 + d1)]
                changed = True
            else:
                out.append(s)
        segs = out
        durs = [s[1] - s[0] for s in segs]
        k = int(np.argmin(durs))
        if len(segs) > 1 and durs[k] < p.min_segment_sec:
            if k == 0:
                j = 1
            elif k == len(segs) - 1:
                j = k - 1
            else:
                r = lambda a, b: abs(np.log2(a[2] / b[2]))
                j = k - 1 if r(segs[k - 1], segs[k]) <= r(segs[k + 1], segs[k]) else k + 1
            lo, hi = min(j, k), max(j, k)
            segs[lo:hi + 1] = [[segs[lo][0], segs[hi][1], segs[j][2]]]
            changed = True
    return segs


def _consolidate(segs, S, times, bpms, p):
    lb = np.log2(bpms)

    def sal(seg, bpm):
        m = (times >= seg[0]) & (times < seg[1])
        if not np.any(m):
            return 0.0
        j = int(np.argmin(np.abs(lb - np.log2(bpm))))
        lo, hi = max(0, j - 1), min(len(bpms), j + 2)
        return float(S[m, lo:hi].max(axis=1).mean())

    for _ in range(20):
        if len(segs) < 2:
            break
        tot = {}
        for a, b, t in segs:
            k = round(t, 1)
            tot[k] = tot.get(k, 0) + (b - a)
        cands = sorted(tot, key=tot.get, reverse=True)
        changed = False
        for seg in sorted(segs, key=lambda x: x[1] - x[0]):
            own = sal(seg, seg[2])
            for c in cands:
                if abs(np.log2(c / seg[2])) < 0.085 or tot[c] <= seg[1] - seg[0]:
                    continue
                if sal(seg, c) >= p.consolidate_ratio * own:
                    seg[2] = c
                    changed = True
                    break
            if changed:
                break
        if not changed:
            break
        segs = _merge_segments(segs, p)
    return segs


def _tempo_score(env, fps, t0, t1, cands):
    a, b = int(t0 * fps), int(t1 * fps)
    e = env[a:b].astype(np.float64)
    e = e - e.mean()
    t = np.arange(len(e)) / fps
    cands = np.atleast_1d(np.asarray(cands, dtype=np.float64))
    out = np.zeros(len(cands))
    for h, w in ((1, 1.0), (2, 0.5), (4, 0.25)):
        f = h * cands / 60.0
        for s in range(0, len(cands), 64):
            ph = np.exp(-2j * np.pi * f[s:s + 64, None] * t[None, :])
            out[s:s + 64] += w * np.abs(ph @ e)
    return out


def _fine_bpm(env, fps, t0, t1, bpm0, rel=0.03):
    a, b = int(t0 * fps), int(t1 * fps)
    e = env[a:b].astype(np.float64)
    if len(e) < fps * 2:
        return bpm0, 0.0
    e = e - e.mean()

    def score(cands):
        return _tempo_score(env, fps, t0, t1, cands)

    cands = bpm0 * (1 + np.linspace(-rel, rel, 121))
    sc = score(cands)
    best = cands[np.argmax(sc)]
    step = cands[1] - cands[0]
    cands = best + np.linspace(-step, step, 81)
    sc = score(cands)
    i = int(np.argmax(sc))
    conf = sc[i] / (np.sqrt(np.sum(e ** 2) * len(e)) + 1e-9)
    return float(cands[i]), float(conf)


def _beat_phase(env, fps, t0, t1, bpm):
    a, b = int(t0 * fps), int(t1 * fps)
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    period = 60.0 * fps / bpm
    if b - a < period * 2:
        return t0
    phases = np.arange(0, period, 0.25)
    k = np.arange(int((b - a - period) / period) + 1)
    pos = a + phases[:, None] + k[None, :] * period
    vals = np.interp(pos, np.arange(len(e)), e)
    best = phases[np.argmax(vals.mean(axis=1))]
    return (a + best) / fps - ONSET_LATENCY


def _grid(offset, bpm, t0, t1):
    period = 60.0 / bpm
    k0 = np.ceil((t0 - offset) / period - 1e-9)
    k1 = np.floor((t1 - offset) / period + 1e-9)
    return offset + np.arange(k0, k1 + 1) * period


def _refine_boundary(env, fps, A, B, p, search=8.0):
    lo = max(A.start + 0.5 * (A.end - A.start), B.start - search)
    hi = min(B.end - 0.5 * (B.end - B.start), B.start + search)
    lo, hi = min(lo, B.start - 1.0), max(hi, B.start + 1.0)
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    idx = np.arange(len(e))
    base = np.interp(np.arange(lo, hi, 1.0 / fps) * fps, idx, e).mean()
    ga = _grid(A.offset, A.bpm, lo, hi)
    gb = _grid(B.offset, B.bpm, lo, hi)
    if len(gb) == 0 or len(ga) == 0:
        return B.start
    va = (np.interp(ga * fps, idx, e) - base) * (60.0 / A.bpm)
    vb = (np.interp(gb * fps, idx, e) - base) * (60.0 / B.bpm)
    ca = np.concatenate(([0.0], np.cumsum(va)))
    cb = np.concatenate((np.cumsum(vb[::-1])[::-1], [0.0]))
    na = np.searchsorted(ga, gb - 1e-6)
    score = ca[na] + cb[:-1]
    j0 = int(np.argmax(score))
    if p.downbeat_lookahead <= 0:
        return float(gb[j0])
    t0 = gb[j0]
    gfull = _grid(B.offset, B.bpm, t0, min(B.end, t0 + 8.0))
    if len(gfull) < 4:
        return float(t0)
    strength = np.interp(gfull * fps, idx, e)
    ref = np.percentile(strength, 75)
    for t, v in zip(gfull, strength):
        if t > t0 + p.downbeat_lookahead:
            break
        if v >= p.downbeat_ratio * ref:
            return float(t)
    return float(t0)


def analyze_signal(x, sr, p=None, path=''):
    p = p or Params()
    duration = len(x) / sr
    env, env_low, fps, benv = _onset(x, sr, p.phase_bands)
    if duration < 3 or env.max() <= 0:
        return Result(path, duration, [])
    bpms = _tempo_grid(p)
    times, raw_s, energy = tempogram(env, fps, bpms, p)
    S = salience(raw_s, bpms, p)
    quiet = energy < 0.05 * np.median(energy[energy > 0]) if np.any(energy > 0) else energy >= 0
    S[quiet] = 1.0
    path_idx = viterbi(S, bpms, p)
    raw = _path_to_segments(path_idx, bpms, times, p, duration)
    raw = _consolidate(raw, S, times, bpms, p)

    segs = []
    for t0, t1, b0 in raw:
        bpm, conf = _fine_bpm(env, fps, t0, t1, b0)
        segs.append(Segment(t0, t1, bpm, 0.0, conf))
    def explains(seg, bpm):
        own = _tempo_score(env, fps, seg.start, seg.end, [seg.bpm])[0]
        other = _tempo_score(env, fps, seg.start, seg.end, bpm * (1 + np.linspace(-0.002, 0.002, 5))).max()
        return own > 0 and other >= p.neighbor_explain * own

    changed = True
    while changed and len(segs) > 1:
        changed = False
        for i in range(1, len(segs)):
            a_, b_ = segs[i - 1], segs[i]
            close = abs(b_.bpm / a_.bpm - 1) < p.merge_tol * 0.5
            near = abs(b_.bpm / a_.bpm - 1) < 0.08
            if close or (near and (explains(b_, a_.bpm) if (b_.end - b_.start) <= (a_.end - a_.start)
                                   else explains(a_, b_.bpm))):
                keep = a_ if (a_.end - a_.start) >= (b_.end - b_.start) else b_
                m = Segment(a_.start, b_.end, keep.bpm, 0.0)
                m.bpm, m.confidence = _fine_bpm(env, fps, m.start, m.end, keep.bpm, rel=0.01)
                segs[i - 1:i + 1] = [m]
                changed = True
                break
    for s in segs:
        s.offset = _beat_phase(env, fps, s.start, s.end, s.bpm)
    for i in range(1, len(segs)):
        t = _refine_boundary(env, fps, segs[i - 1], segs[i], p)
        segs[i - 1].end = t
        segs[i].start = t
    first = segs[0]
    g = _grid(first.offset, first.bpm, 0.0, first.end)
    if len(g):
        first.start = float(g[0])
    if p.beat_level:
        exact, bt = _beat_level_segments(env, fps, times, bpms, path_idx, segs, p, duration)
        if exact:
            segs = _hybrid(segs, exact, env, fps, p)
        segs = _snap_round(segs, env, fps, p)
        segs, bt = _phase_flip(segs, bt, benv, fps, p)
        if p.octave != 1.0:
            segs, bt = _apply_octave(segs, bt, env, fps, p.octave)
        if p.ramp and bt is not None:
            segs = _ramp_pass(segs, bt, env, fps, p)
        if p.live and bt is not None:
            segs = _live_pass(segs, bt, env, env_low, fps, p)
    else:
        segs = _snap_round(segs, env, fps, p)
        segs, _ = _phase_flip(segs, None, benv, fps, p)
        if p.octave != 1.0:
            segs, _ = _apply_octave(segs, None, env, fps, p.octave)
    return Result(path, duration, segs)


def _phase_flip(segs, bt, benv, fps, p):
    if benv is None or not segs:
        return segs, bt
    idx = np.arange(benv.shape[1])

    def st(k, g):
        return float(np.interp((g + ONSET_LATENCY) * fps, idx, benv[k]).mean())

    for i, s in enumerate(segs):
        if s.end - s.start < 15.0:
            continue
        P = 60.0 / s.bpm
        g = _grid(s.offset, s.bpm, s.start, s.end - P)
        if len(g) < 16:
            continue
        on = [st(k, g) for k in range(benv.shape[0])]
        half = [st(k, g + P / 2) for k in range(benv.shape[0])]
        q = st(0, np.concatenate([g + P / 4, g + 3 * P / 4]))
        mid = np.mean([np.log((half[k] + 1e-2) / (on[k] + 1e-2)) for k in range(1, benv.shape[0])])
        low_q = np.log((q + 1e-2) / (on[0] + 1e-2))
        if not (low_q > p.flip_low and mid > p.flip_mid):
            continue
        s.offset += P / 2
        if i == 0:
            s.start = s.start - P / 2 if s.start - P / 2 >= 0 else s.start + P / 2
        elif s.start + P / 2 < s.end:
            s.start += P / 2
            segs[i - 1].end = s.start
        if bt is not None and len(bt):
            bt = np.asarray(bt, dtype=np.float64).copy()
            m = (bt >= s.start - P) & (bt < s.end)
            bt[m] += P / 2
            bt = np.sort(bt)
    return segs, bt


def _snap_round(segs, env, fps, p):
    if not segs or p.round_tol <= 0:
        return segs
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    for i, s in enumerate(segs):
        r = float(round(s.bpm))
        if r <= 0 or abs(s.bpm - r) < 1e-6 or abs(s.bpm - r) > p.round_tol or s.end - s.start < 10.0:
            continue
        P, Q = 60.0 / s.bpm, 60.0 / r
        k = np.round((0.5 * (s.start + s.end) - s.offset) / P)
        mid = s.offset + k * P
        base = mid - k * Q
        best, best_v = None, -np.inf
        for d in np.arange(-0.012, 0.0121, 0.001):
            v = _grid_alignment(e, fps, base + d, r, s.start, s.end)
            if v > best_v:
                best, best_v = base + d, v
        own = _grid_alignment(e, fps, s.offset, s.bpm, s.start, s.end)
        if own > 0 and best_v < p.round_fit * own:
            continue
        on_grid = abs(((s.start - s.offset + P / 2) % P) - P / 2) < 0.002
        s.bpm = r
        s.offset = float(best)
        if on_grid:
            n = np.round((s.start - s.offset) / Q)
            t = float(s.offset + n * Q)
            if i == 0:
                if t < 0:
                    t += Q
                s.start = t
            elif t > segs[i - 1].start and t < s.end:
                s.start = t
                segs[i - 1].end = t
    return segs


def _grid_strength(es, fps, offset, period, t0, t1):
    k0 = np.ceil((t0 - offset) / period - 1e-9)
    g = offset + np.arange(k0, (t1 - offset) / period + 1e-9) * period
    if not len(g):
        return 0.0
    return float(np.interp((g + ONSET_LATENCY) * fps, np.arange(len(es)), es).mean())


def _apply_octave(segs, bt, env, fps, factor):
    es = gaussian_filter1d(env.astype(np.float64), 1.0)
    out = []
    for s in segs:
        P = 60.0 / s.bpm
        off = s.offset
        if factor < 1.0:
            alt = s.offset + P
            if _grid_strength(es, fps, alt, 2 * P, s.start, s.end) > _grid_strength(es, fps, off, 2 * P, s.start, s.end):
                off = alt
        out.append(Segment(s.start, s.end, s.bpm * factor, off, s.confidence))
    for i, s in enumerate(out):
        P = 60.0 / s.bpm
        st = s.offset + np.ceil((s.start - s.offset) / P - 1e-6) * P
        if i == 0 or st < s.end - 1e-6:
            s.start = float(st)
            if i:
                out[i - 1].end = s.start
    if bt is not None and len(bt) > 4:
        if factor < 1.0:
            a, b = bt[0::2], bt[1::2]
            sa = np.interp((a + ONSET_LATENCY) * fps, np.arange(len(es)), es).mean()
            sb = np.interp((b + ONSET_LATENCY) * fps, np.arange(len(es)), es).mean()
            bt = a if sa >= sb else b
        else:
            bt = np.sort(np.concatenate([bt, (bt[1:] + bt[:-1]) / 2]))
    return out, bt


def _ramp_pass(segs, bt, env, fps, p, lo=0.04, hi=0.5, min_beats=3):
    from . import beats as B
    if len(bt) < 16 or len(segs) < 2:
        return segs
    es = gaussian_filter1d(env.astype(np.float64), 1.0)
    at = lambda tt: np.interp((np.asarray(tt) + ONSET_LATENCY) * fps, np.arange(len(es)), es)
    sm = B.smooth_beats(np.asarray(bt, dtype=np.float64), 1)
    out = [Segment(s.start, s.end, s.bpm, s.offset, s.confidence) for s in segs]
    i = 1
    while i < len(out):
        A, Z = out[i - 1], out[i]
        r = np.log(Z.bpm / A.bpm)
        if not lo < abs(r) < hi or abs(abs(r) - np.log(2)) < 0.03:
            i += 1
            continue
        Pa, Pz, tb = 60.0 / A.bpm, 60.0 / Z.bpm, Z.start
        w = sm[(sm > max(A.start, tb - max(16 * Pa, 8.0))) & (sm < min(Z.end, tb + max(12 * Pz, 6.0)))]
        if len(w) < 8:
            i += 1
            continue
        u = np.log(np.diff(w) / Pa) / np.log(Pz / Pa)
        mid = (u > 0.1) & (u < 0.9)
        k0 = int(np.argmin(np.abs(w[:-1] - tb)))
        idx = np.flatnonzero(mid)
        if not len(idx):
            i += 1
            continue
        k = int(idx[np.argmin(np.abs(idx - k0))])
        if abs(w[k] - w[k0]) > max(4 * Pa, 2.0):
            i += 1
            continue
        a = b = k
        while a > 0 and mid[a - 1]:
            a -= 1
        while b + 1 < len(u) and mid[b + 1]:
            b += 1
        if b - a + 1 < min_beats or np.corrcoef(np.arange(b - a + 1), u[a:b + 1])[0, 1] < 0.5:
            i += 1
            continue
        ga = _grid(A.offset, A.bpm, A.start - 1e-6, max(A.end, w[a]) + Pa)
        gz = _grid(Z.offset, Z.bpm, min(Z.start, w[b + 1]) - Pz, Z.end)
        if not len(ga) or not len(gz):
            i += 1
            continue
        s0 = float(ga[np.argmin(np.abs(ga - w[a]))])
        s1 = float(gz[np.argmin(np.abs(gz - w[b + 1]))])
        pts = np.concatenate([[s0], w[a + 1:b + 1], [s1]])
        if (abs(s0 - w[a]) > 0.3 * Pa or abs(s1 - w[b + 1]) > 0.3 * Pz or s0 <= A.start or s1 >= Z.end
                or np.any(np.diff(pts) <= 0)):
            i += 1
            continue
        w0, w1 = s0 - 4 * Pa, s1 + 4 * Pz
        ramp = np.concatenate([_grid(A.offset, A.bpm, w0, s0 - 1e-6), pts[:-1], _grid(Z.offset, Z.bpm, s1, w1)])
        abrupt = np.concatenate([_grid(A.offset, A.bpm, w0, tb - 1e-6), _grid(Z.offset, Z.bpm, tb, w1)])
        base = es[int(max(0, w0) * fps):int(w1 * fps)].mean()
        if at(ramp).mean() - base <= (at(abrupt).mean() - base) * (1 + p.ramp_margin):
            i += 1
            continue
        pts = list(pts)
        cnt = [1] * (len(pts) - 1)
        sign = 1.0 if Z.bpm > A.bpm else -1.0
        merged = True
        while merged and len(cnt) > 1:
            merged = False
            bp = [60.0 * cnt[j] / (pts[j + 1] - pts[j]) for j in range(len(cnt))]
            ref = [A.bpm] + bp + [Z.bpm]
            for j in range(1, len(ref) - 1):
                if (ref[j] - ref[j - 1]) * sign < 0 or abs(ref[j] / ref[j - 1] - 1) < 0.004:
                    k = max(1, min(j, len(cnt) - 1))
                    cnt[k - 1] += cnt[k]
                    del cnt[k]
                    del pts[k]
                    merged = True
                    break
        steps = [Segment(float(pts[j]), float(pts[j + 1]), 60.0 * cnt[j] / float(pts[j + 1] - pts[j]), float(pts[j]))
                 for j in range(len(cnt))]
        A.end = s0
        Z.start = s1
        out[i:i] = steps
        i += len(steps) + 1
    return out


def _live_pass(segs, bt, env, env_low, fps, p):
    from . import beats as B
    if len(bt) < 32:
        return segs
    sm = B.smooth_beats(np.asarray(bt, dtype=np.float64), 3)
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    el = gaussian_filter1d(env_low.astype(np.float64), 2.0)
    at = lambda sig, tt: np.interp((tt + ONSET_LATENCY) * fps, np.arange(len(sig)), sig)
    out = []
    for s in segs:
        P = 60.0 / s.bpm
        tb = sm[(sm >= s.start - 0.25 * P) & (sm < s.end - 0.5 * P)]
        if len(tb) < 16 or abs(np.log(np.median(np.diff(tb)) / P)) > 0.1:
            out.append(s)
            continue
        r = (((tb - s.offset) / P + 0.5) % 1 - 0.5) * P
        if np.mean(np.abs(r) > p.live_drift_tol) < p.live_drift_frac:
            out.append(s)
            continue
        phase = B.downbeat_phase(tb, at(el, tb))
        lines = B.bar_lines(tb, phase, 4, p.live_tol)
        if len(lines) < 2:
            out.append(s)
            continue
        cand = []
        for k, (_, t0, bpm) in enumerate(lines):
            t1 = lines[k + 1][1] if k + 1 < len(lines) else s.end
            cand.append(Segment(t0, t1, bpm, t0))
        live_beats = np.concatenate([_grid(c.offset, c.bpm, c.start, c.end - 1e-6) for c in cand])
        const_beats = _grid(s.offset, s.bpm, s.start, s.end - 1e-6)
        ev_live, ev_const = at(e, live_beats), at(e, const_beats)
        use = np.zeros(len(cand), bool)
        for k, c in enumerate(cand):
            w0, w1 = c.start - 8 * P, c.end + 8 * P
            ml = (live_beats >= w0) & (live_beats < w1)
            mc = (const_beats >= w0) & (const_beats < w1)
            if ml.sum() < 4 or mc.sum() < 4:
                continue
            base = e[int(max(0, w0) * fps):int(w1 * fps)].mean()
            sl, sc = ev_live[ml].mean() - base, ev_const[mc].mean() - base
            use[k] = sl > sc * (1 + p.live_margin) or sc <= 0
        if len(use) >= 5:
            use = median_filter(use.astype(np.uint8), size=5, mode='nearest').astype(bool)
        if not use.any():
            out.append(s)
            continue
        k = 0
        while k < len(cand):
            j = k
            while j < len(cand) and use[j] == use[k]:
                j += 1
            if use[k]:
                if out and cand[k].start > out[-1].start:
                    out[-1].end = cand[k].start
                out.extend(cand[k:j])
            else:
                t0 = s.start if k == 0 else cand[k].start
                t1 = s.end if j == len(cand) else cand[j].start
                g = _grid(s.offset, s.bpm, t0 - 1e-6, t1)
                if k > 0 and len(g):
                    t0 = float(g[0])
                    out[-1].end = t0
                out.append(Segment(t0, t1, s.bpm, s.offset, s.confidence))
            k = j
    return out


def _clip(segs, t0, t1):
    out = []
    for g in segs:
        a, b = max(g.start, t0), min(g.end, t1)
        if b - a > 1e-3:
            out.append(Segment(a, b, g.bpm, g.offset))
    return out


def _hybrid(coarse, exact, env, fps, p):
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    out = []
    for c in coarse:
        part = _clip(exact, c.start, c.end)
        if not part:
            out.append(c)
            continue
        sc = _grid_alignment(e, fps, c.offset, c.bpm, c.start, c.end)
        tot = sum(g.end - g.start for g in part)
        sb = sum((g.end - g.start) * _grid_alignment(e, fps, g.offset, g.bpm, g.start, g.end)
                 for g in part) / tot
        margin = min(0.5, p.hybrid_margin + 0.05 * (len(part) - 1))
        out.extend(part if sb > sc * (1 + margin) else [c])
    merged = [out[0]]
    for g in out[1:]:
        m = merged[-1]
        P = 60.0 / g.bpm
        ph = ((g.offset - m.offset) / P + 0.5) % 1 - 0.5
        if abs(g.bpm - m.bpm) < 0.05 and (abs(ph) < 0.1 or min(g.end - g.start, m.end - m.start) < 8 * P):
            if g.end - g.start > m.end - m.start:
                m.offset = g.offset
            m.end = g.end
        else:
            g.start = float(_grid(g.offset, g.bpm, g.start - 1e-6, g.end)[0]) if                 len(_grid(g.offset, g.bpm, g.start - 1e-6, g.end)) else g.start
            m.end = g.start
            merged.append(g)
    while len(merged) > 1:
        short = [i for i, g in enumerate(merged) if g.end - g.start < 4 * 60.0 / g.bpm]
        if not short:
            break
        i = short[0]
        g = merged[i]
        nb = [j for j in (i - 1, i + 1) if 0 <= j < len(merged)]
        j = min(nb, key=lambda j: abs(np.log2(merged[j].bpm / g.bpm)))
        if j < i:
            merged[j].end = g.end
        else:
            merged[j].start = g.start if i == 0 else merged[j].start
            if i > 0:
                merged[i - 1].end = merged[j].start
        del merged[i]
    return merged


def _beat_level_segments(env, fps, times, bpms, path_idx, coarse, p, duration):
    from dataclasses import replace
    from . import beats as B
    level = [(s.start if i else 0.0, s.end, s.bpm) for i, s in enumerate(coarse)]
    curve = B.local_tempo_curve(times, bpms[path_idx], level, fps, len(env))
    short = replace(p, win_sec=p.beat_window, hop_sec=0.25, switch_penalty=20.0, drift_penalty=0.3)
    curve = B.refine_tempo_curve(env, fps, curve, bpms, tempogram, viterbi, short)
    frames = B.track_beats(env, fps, curve, p.beat_tightness)
    bt = B.trim_silence(frames / fps, env, fps) - ONSET_LATENCY
    if len(bt) < 16:
        return None, None
    parts = B.beat_segments(bt, p.beat_penalty)
    if not parts:
        return None, bt
    out = []
    for k, (start, bpm) in enumerate(parts):
        end = parts[k + 1][0] if k + 1 < len(parts) else duration
        out.append(Segment(float(start), float(end), float(bpm), float(start)))
    return _validate_against_audio(out, env, fps, p), bt


def _grid_alignment(e, fps, offset, bpm, t0, t1):
    g = _grid(offset, bpm, t0, t1 - 1e-6) + ONSET_LATENCY
    a, b = int(max(0, t0) * fps), int(t1 * fps)
    if len(g) == 0 or b <= a:
        return 0.0
    vals = np.interp(g * fps, np.arange(len(e)), e)
    return float(vals.mean() - e[a:b].mean())


def _validate_against_audio(segs, env, fps, p):
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    segs = list(segs)
    while len(segs) > 1:
        best = None
        for k in range(len(segs) - 1):
            A, B = segs[k], segs[k + 1]
            la, lb = B.start - A.start, B.end - B.start
            short, long_ = (A, B) if la < lb else (B, A)
            s0, s1 = short.start, short.end
            own = _grid_alignment(e, fps, short.offset, short.bpm, s0, s1)
            alt = _grid_alignment(e, fps, long_.offset, long_.bpm, s0, s1)
            ref = _grid_alignment(e, fps, long_.offset, long_.bpm, long_.start, long_.end)
            bad = own < p.glitch_fit * ref
            ratio = alt / own if own > 1e-9 else np.inf
            if bad or ratio >= p.merge_explain:
                score = np.inf if bad else ratio
                if best is None or score > best[0]:
                    best = (score, k, long_)
        if best is None:
            break
        _, k, cand = best
        A, B = segs[k], segs[k + 1]
        segs[k:k + 2] = [Segment(A.start, B.end, cand.bpm, cand.offset)]
    for i, sgm in enumerate(segs):
        P = 60.0 / sgm.bpm
        n = np.round((sgm.start - sgm.offset) / P)
        sgm.offset = sgm.offset + n * P
        if i:
            segs[i - 1].end = sgm.start = sgm.offset
    return segs


def analyze_file(path, p=None):
    x, sr = load_audio(path)
    return analyze_signal(x, sr, p, path)
