from dataclasses import dataclass

import numpy as np
from .sp import resample_poly

from .core import ONSET_LATENCY, _beat_phase, _fine_bpm, onset_envelope

WINDOW = 0.022


@dataclass
class Candidate:
    bpm: float
    offset: float
    confidence: float


def _onsets(env, fps, t0):
    if len(env) < 3:
        return np.array([]), np.array([])
    thr = max(0.08, float(np.mean(env) + 0.5 * np.std(env)))
    c = env[1:-1]
    peaks = np.where((c > env[:-2]) & (c >= env[2:]) & (c > thr))[0] + 1
    if not len(peaks):
        return np.array([]), np.array([])
    a, b, d = env[peaks - 1], env[peaks], env[peaks + 1]
    den = a - 2 * b + d
    shift = np.where(np.abs(den) > 1e-9, 0.5 * (a - d) / np.where(den == 0, 1, den), 0.0)
    times = t0 + (peaks + np.clip(shift, -0.5, 0.5)) / fps - ONSET_LATENCY
    return times, b.astype(np.float64)


def _fitness(times, strength, period, bins=None):
    if bins is None:
        bins = max(16, int(round(period / 0.002)))
    ph = np.mod(times, period) / period
    hist = np.bincount(np.minimum((ph * bins).astype(np.int64), bins - 1), weights=strength, minlength=bins)
    half = max(1, int(round(WINDOW / period * bins)))
    k = np.hanning(2 * half + 1)
    ext = np.concatenate([hist[-half:], hist, hist[:half]])
    conv = np.convolve(ext, k, mode='valid')
    score = conv + 0.5 * np.roll(conv, bins // 2)
    i = int(np.argmax(score))
    return float(score[i]), (i + 0.5) / bins * period


def _scan(times, strength, bpms):
    out = np.empty(len(bpms))
    for j, b in enumerate(bpms):
        out[j] = _fitness(times, strength, 60.0 / b)[0]
    return out


def _prior(bpm, center):
    return float(np.exp(-0.5 * (np.log2(bpm / center) / 0.65) ** 2))


def _distinct(values, rel=0.015):
    out = []
    for v in values:
        if all(abs(v / o - 1) > rel for o in out):
            out.append(v)
    return out


def find_tempo(samples, sr, t0, t1, min_bpm=60.0, max_bpm=320.0, top=3, center=170.0):
    t0 = max(0.0, t0)
    a, b = int(t0 * sr), int(t1 * sr)
    x = np.asarray(samples[a:b], dtype=np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if len(x) < sr * 1.5:
        return []
    if sr != 22050:
        g = np.gcd(int(sr), 22050)
        x = resample_poly(x, 22050 // g, int(sr) // g).astype(np.float32)
        sr = 22050
    env, _, fps = onset_envelope(x, sr)
    dur = len(env) / fps
    times, strength = _onsets(env, fps, 0.0)
    if len(times) < 4:
        return []

    coarse = np.arange(min_bpm, max_bpm, 0.25)
    periods = 60.0 / coarse
    fit = _scan(times, strength, coarse)
    poly = np.polyfit(periods, fit, 3)
    norm = fit - np.polyval(poly, periods)
    best = norm.max()
    if best <= 0:
        return []
    order = [coarse[i] for i in np.argsort(-norm) if norm[i] >= best * 0.35]
    seeds = _distinct(order)[:8]
    pool = _distinct([s_ * m for s_ in seeds for m in (0.5, 1.0, 2.0) if min_bpm <= s_ * m <= max_bpm])

    def fold(bpm):
        return _fitness(times, strength, 60.0 / bpm)[0] - float(np.polyval(poly, 60.0 / bpm))

    scored = []
    for c in pool:
        bpm, _ = _fine_bpm(env, fps, 0.0, dur, c, rel=0.012)
        sc = fold(bpm)
        for r in (float(round(bpm)), round(bpm * 2) / 2.0):
            if r != bpm and abs(bpm - r) < 0.3:
                sr_ = fold(r)
                if sr_ >= sc * 0.97:
                    bpm, sc = r, sr_
                    break
        if sc > 0:
            scored.append((bpm, sc * _prior(bpm, center)))
    scored.sort(key=lambda r: -r[1])
    kept = []
    for bpm, w in scored:
        if all(abs(bpm / k - 1) > 0.015 for k, _ in kept):
            kept.append((bpm, w))
        if len(kept) >= top:
            break
    if not kept:
        return []
    total = sum(w for _, w in kept)
    out = []
    for bpm, w in kept:
        period = 60.0 / bpm
        ph = float(np.mod(_beat_phase(env, fps, 0.0, dur, bpm), period))
        out.append(Candidate(bpm=float(bpm), offset=t0 + ph, confidence=w / total))
    return out
