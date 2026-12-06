import numpy as np
from .sp import gaussian_filter1d, median_filter, uniform_filter1d


def local_tempo_curve(times, path_bpm, coarse, fps, n_frames):
    lvl = np.empty(len(times))
    for a, b, bpm in coarse:
        lvl[(times >= a) & (times < b + 1e-9)] = bpm
    lvl[times >= coarse[-1][1]] = coarse[-1][2]
    k = np.round(np.log2(lvl / path_bpm))
    folded = path_bpm * 2.0 ** k
    bad = np.abs(np.log2(folded / lvl)) > 0.2
    folded[bad] = lvl[bad]
    folded = np.exp(median_filter(np.log(folded), size=5, mode='nearest'))
    ft = np.arange(n_frames) / fps
    return np.interp(ft, times, folded)


def refine_tempo_curve(env, fps, curve, bpms, tempogram_fn, viterbi_fn, params_short, band=0.3):
    times, S, _ = tempogram_fn(env, fps, bpms, params_short)
    ft = np.arange(len(env)) / fps
    c = np.interp(times, ft, curve)
    S = S / (S.max(axis=1, keepdims=True) + 1e-9)
    mask = np.abs(np.log2(bpms[None, :] / c[:, None])) < band
    S = np.where(mask, S, 0.0)
    path = viterbi_fn(S, bpms, params_short)
    return np.interp(ft, times, bpms[path])


def track_beats(env, fps, bpm_curve, tightness=100.0):
    n = len(env)
    e = gaussian_filter1d(env.astype(np.float64), 1.0)
    period = 60.0 * fps / bpm_curve
    score = e.copy()
    back = np.full(n, -1, dtype=np.int64)
    for t in range(n):
        p = period[t]
        lo = max(1, int(round(0.7 * p)))
        hi = int(round(1.4 * p))
        if t - lo < 0:
            continue
        taus = np.arange(lo, min(hi, t) + 1)
        prev = score[t - taus] - tightness * np.log(taus / p) ** 2
        k = int(np.argmax(prev))
        score[t] = e[t] + prev[k]
        back[t] = t - taus[k]
    p_end = int(round(period[-1]))
    tail = np.arange(max(0, n - p_end - 1), n)
    cur = int(tail[np.argmax(score[tail])])
    beats = []
    while cur >= 0:
        beats.append(cur)
        cur = int(back[cur])
    beats = np.array(beats[::-1], dtype=np.float64)

    out = beats.copy()
    for i, b in enumerate(beats.astype(int)):
        if 1 <= b < n - 1:
            j = b + int(np.argmax(e[b - 1:b + 2])) - 1
            if 1 <= j < n - 1 and e[j] >= e[j - 1] and e[j] >= e[j + 1]:
                den = e[j - 1] - 2 * e[j] + e[j + 1]
                d = 0.5 * (e[j - 1] - e[j + 1]) / den if den < 0 else 0.0
                out[i] = j + float(np.clip(d, -0.5, 0.5))
    return out


def trim_silence(beat_t, env, fps):
    act = uniform_filter1d(env.astype(np.float64), int(fps))
    thr = 0.1 * np.median(act[act > 0]) if np.any(act > 0) else 0
    on = np.nonzero(act > thr)[0]
    if len(on) == 0:
        return beat_t
    t0, t1 = on[0] / fps - 0.3, on[-1] / fps + 0.3
    return beat_t[(beat_t >= t0) & (beat_t <= t1)]


class _Fit:

    def __init__(self, t):
        i = np.arange(len(t), dtype=np.float64)
        z = np.zeros(1)
        self.S1 = np.concatenate((z, np.cumsum(np.ones_like(t))))
        self.Si = np.concatenate((z, np.cumsum(i)))
        self.Sii = np.concatenate((z, np.cumsum(i * i)))
        self.St = np.concatenate((z, np.cumsum(t)))
        self.Stt = np.concatenate((z, np.cumsum(t * t)))
        self.Sit = np.concatenate((z, np.cumsum(i * t)))

    def sse(self, s, e):
        n = self.S1[e] - self.S1[s]
        si = self.Si[e] - self.Si[s]
        sii = self.Sii[e] - self.Sii[s]
        st = self.St[e] - self.St[s]
        stt = self.Stt[e] - self.Stt[s]
        sit = self.Sit[e] - self.Sit[s]
        vi = sii - si * si / n
        vt = stt - st * st / n
        cit = sit - si * st / n
        with np.errstate(divide='ignore', invalid='ignore'):
            r = vt - np.where(vi > 0, cit * cit / vi, 0.0)
        return np.maximum(r, 0.0)

    def line(self, s, e):
        n = self.S1[e] - self.S1[s]
        si = self.Si[e] - self.Si[s]
        sii = self.Sii[e] - self.Sii[s]
        st = self.St[e] - self.St[s]
        sit = self.Sit[e] - self.Sit[s]
        P = (sit - si * st / n) / (sii - si * si / n)
        a = (st - P * si) / n
        return a, P


def segment_beats(t, penalty_factor=30.0, min_beats=4, sigma_floor=0.003):
    n = len(t)
    if n < 2 * min_beats:
        return [(0, n)]
    d2 = t[2:] - 2 * t[1:-1] + t[:-2]
    sigma = max(sigma_floor, np.median(np.abs(d2)) / 0.6745 / np.sqrt(6))
    lam = penalty_factor * sigma * sigma
    fit = _Fit(t)
    F = np.full(n + 1, np.inf)
    F[0] = 0.0
    arg = np.zeros(n + 1, dtype=np.int64)
    for e in range(min_beats, n + 1):
        s = np.arange(0, e - min_beats + 1)
        s = s[np.isfinite(F[s])]
        if len(s) == 0:
            continue
        c = F[s] + fit.sse(s, np.full(len(s), e)) + lam
        k = int(np.argmin(c))
        F[e] = c[k]
        arg[e] = s[k]
    if not np.isfinite(F[n]):
        return [(0, n)]
    segs = []
    e = n
    while e > 0:
        s = int(arg[e])
        segs.append((s, e))
        e = s
    return segs[::-1], fit, sigma


def snap_bpm(t_seg, bpm, sigma):
    i = np.arange(len(t_seg), dtype=np.float64)

    def rms_for(b):
        P = 60.0 / b
        a = np.mean(t_seg - P * i)
        return np.sqrt(np.mean((t_seg - a - P * i) ** 2)), a

    base, _ = rms_for(bpm)
    tol = max(0.0015, 0.25 * sigma)
    for step in (1.0, 0.5, 0.25):
        b = round(bpm / step) * step
        r, _ = rms_for(b)
        if r <= base + tol:
            return b
    return round(bpm, 2)


def _grid_fit(t_seg, idx, bpm):
    P = 60.0 / bpm
    a = np.median(t_seg - P * idx)
    return a, t_seg - a - P * idx


def _inliers(t_seg, idx, bpm, tol):
    _, r = _grid_fit(t_seg, idx, bpm)
    return np.abs(r) < tol


def beat_segments(beat_t, penalty_factor=30.0, min_beats=4, tol=0.02):
    res = segment_beats(beat_t, penalty_factor, min_beats)
    if isinstance(res, list):
        return []
    segs, fit, sigma = res
    idx_all = np.arange(len(beat_t), dtype=np.float64)
    parts = []
    for s, e in segs:
        _, P = fit.line(s, e)
        parts.append([s, e, snap_bpm(beat_t[s:e], 60.0 / P, sigma)])

    while len(parts) > 1:
        best = None
        for k in range(len(parts) - 1):
            (s1, e1, b1), (s2, e2, b2) = parts[k], parts[k + 1]
            if abs(np.log2(b1 / b2)) > 0.1:
                continue
            sep = np.concatenate((_inliers(beat_t[s1:e1], idx_all[s1:e1], b1, tol),
                                  _inliers(beat_t[s2:e2], idx_all[s2:e2], b2, tol))).mean()
            _, P = fit.line(s1, e2)
            bm = snap_bpm(beat_t[s1:e2], 60.0 / P, sigma)
            mer = _inliers(beat_t[s1:e2], idx_all[s1:e2], bm, tol).mean()
            if mer >= sep - 0.03 and (best is None or sep - mer < best[0]):
                best = (sep - mer, k, bm)
        if best is None:
            break
        _, k, bm = best
        parts[k:k + 2] = [[parts[k][0], parts[k + 1][1], bm]]

    out = []
    for k, (s, e, bpm) in enumerate(parts):
        a, _ = _grid_fit(beat_t[s:e], idx_all[s:e], bpm)
        start = a + 60.0 / bpm * s
        if k > 0 and abs(beat_t[s - 1] - (start - 60.0 / bpm)) < tol:
            start -= 60.0 / bpm
        out.append((float(start), float(bpm)))
    return out


def smooth_beats(t, w=3):
    n = len(t)
    if w <= 0 or n < 2 * w + 2:
        return t.copy()
    i = np.arange(n, dtype=np.float64)
    c = lambda x: np.concatenate(([0.0], np.cumsum(x)))
    S1, Si, Sii, St, Sit = c(np.ones(n)), c(i), c(i * i), c(t), c(i * t)
    a = np.clip(i - w, 0, n).astype(int)
    b = np.clip(i + w + 1, 0, n).astype(int)
    N, si, sii, st, sit = S1[b] - S1[a], Si[b] - Si[a], Sii[b] - Sii[a], St[b] - St[a], Sit[b] - Sit[a]
    P = (sit - si * st / N) / (sii - si * si / N)
    A = (st - P * si) / N
    return A + P * i


def downbeat_phase(t, strength, meter=4):
    if len(t) < 2 * meter:
        return 0
    scores = [float(np.mean(strength[k::meter])) for k in range(meter)]
    return int(np.argmax(scores))


def bar_lines(t, phase=0, meter=4, tol=0.012):
    n = len(t)
    if n < 2:
        return []
    starts = [0] + [k for k in range(phase if phase > 0 else meter, n - 1, meter)]
    out = []
    k = 0
    while k < len(starts):
        s = starts[k]
        best = None
        j = k + 1
        while j <= len(starts):
            e = starts[j] if j < len(starts) else n - 1
            if e <= s:
                j += 1
                continue
            d = np.arange(e - s + 1, dtype=np.float64)
            y = t[s:e + 1] - t[s]
            P = float(np.dot(y, d) / np.dot(d, d))
            if best is not None and np.max(np.abs(P * d - y)) > tol:
                break
            best = (P, j)
            j += 1
        if best is None:
            break
        P, j = best
        out.append((s, float(t[s]), 60.0 / P))
        k = j
    return out
