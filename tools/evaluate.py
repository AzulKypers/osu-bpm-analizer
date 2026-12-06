import json, os, random, sys, time
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from bpm_analyzer.core import analyze_file, Params

HERE = os.path.dirname(os.path.abspath(__file__))


def clean_truth(tps, tol=0.03, min_len=6.0, end=1e9):
    tps = [t for t in tps if 40 <= t['bpm'] <= 400]
    segs = []
    for i, t in enumerate(tps):
        e = tps[i + 1]['t'] if i + 1 < len(tps) else end
        segs.append(dict(t=t['t'], end=e, bpm=t['bpm']))
    segs = [s for s in segs if s['end'] - s['t'] >= min_len] or segs[:1]
    out = []
    for s in segs:
        if out and abs(s['bpm'] / out[-1]['bpm'] - 1) < tol:
            out[-1]['end'] = s['end']; continue
        out.append(dict(s))
    return out


def bpm_at(segs, t, key_t='t', key_b='bpm'):
    cur = segs[0][key_b]
    for s in segs:
        if s[key_t] <= t + 1e-9:
            cur = s[key_b]
    return cur


def truth_beats(tps, t_end):
    tps = [t for t in tps if 40 <= t['bpm'] <= 400]
    out = []
    for i, t in enumerate(tps):
        e = tps[i + 1]['t'] if i + 1 < len(tps) else t_end
        if e - t['t'] < 0.05:
            continue
        P = 60.0 / t['bpm']
        out.append(np.arange(t['t'], e - 1e-6, P))
    b = np.concatenate(out) if out else np.array([])
    return b[(b >= 0) & (b <= t_end)]


def est_beats(segs, t_end):
    out = []
    for g in segs:
        P = 60.0 / g.bpm
        k0 = np.ceil((g.start - g.offset) / P - 1e-6)
        out.append(g.offset + np.arange(k0, (g.end - g.offset) / P + 1e-6) * P)
    b = np.concatenate(out) if out else np.array([])
    return np.sort(b[(b >= 0) & (b <= t_end)])


def beat_match(tb, eb, tol=0.025):
    if len(tb) == 0 or len(eb) == 0:
        return 0.0, 0.0, []
    j = np.clip(np.searchsorted(eb, tb), 1, len(eb) - 1)
    d = np.minimum(np.abs(eb[j] - tb), np.abs(eb[j - 1] - tb))
    mid = (eb[1:] + eb[:-1]) / 2
    eb2 = np.sort(np.concatenate([eb, mid]))
    j = np.clip(np.searchsorted(eb2, tb), 1, len(eb2) - 1)
    d2 = np.minimum(np.abs(eb2[j] - tb), np.abs(eb2[j - 1] - tb))
    return float(np.mean(d <= tol)), float(np.mean(d2 <= tol)), d[d <= tol].tolist()


def evaluate_one(item):
    r, pdict = item
    try:
        t0 = time.time()
        res = analyze_file(r['audio'], Params(**pdict))
        el = time.time() - t0
    except Exception as ex:
        return dict(dir=r['dir'], error=repr(ex))
    truth = r['truth']
    est = [dict(t=s.start, bpm=s.bpm) for s in res.segments]
    if not est:
        return dict(dir=r['dir'], error='sin tramos')
    t_start = max(0.0, truth[0]['t'])
    ts = np.arange(t_start, res.duration, 0.1)
    ok1 = ok2 = 0
    for t in ts:
        tb, eb = bpm_at(truth, t), bpm_at(est, t)
        rr = eb / tb
        if abs(rr - 1) < 0.02: ok1 += 1; ok2 += 1
        elif any(abs(rr / m - 1) < 0.02 for m in (2, 0.5, 1.5, 2 / 3, 3, 1 / 3)): ok2 += 1
    n = max(1, len(ts))
    tch = [s['t'] for s in truth[1:] if s['t'] < res.duration]
    raw = [t for t in r['tps'] if 40 <= t['bpm'] <= 400]

    def is_clean(i):
        t = truth[i]['t']
        near = [x for x in raw if abs(x['t'] - t) < 6 and abs(x['t'] - t) > 0.01 and
                abs(x['bpm'] / truth[i]['bpm'] - 1) > 0.005 and abs(x['bpm'] / truth[i - 1]['bpm'] - 1) > 0.005]
        return not near

    real = [truth[i]['t'] for i in range(1, len(truth)) if truth[i]['t'] < res.duration and
            min(abs(truth[i]['bpm'] / truth[i - 1]['bpm'] - m) for m in (2, 0.5)) > 0.03 and is_clean(i)]
    ech = [s['t'] for s in est[1:]]
    hit1 = sum(any(abs(e - t) <= 1.0 for e in ech) for t in tch)
    hit01 = sum(any(abs(e - t) <= 0.05 for e in ech) for t in tch)
    phase = []; sphase = []
    for s_ in truth:
        for g in res.segments:
            if g.start <= s_['t'] + 2 < g.end and abs(g.bpm / s_['bpm'] - 1) < 0.003:
                P = 60.0 / s_['bpm']
                d = (s_['t'] - g.offset) % P
                phase.append(min(d, P - d) / P)
                sphase.append((d if d < P / 2 else d - P) * 1000)
    errs = [min(abs(e - t) for e in ech) for t in real if ech]
    errs = [e for e in errs if e <= 1.0]
    false = sum(not any(abs(e - t) <= 2.0 for t in tch) for e in ech)
    t_end = res.duration - 3.0
    tb_, eb_ = truth_beats(r['tps'], t_end), est_beats(res.segments, t_end)
    bs, bt, bd = beat_match(tb_, eb_)
    bp = beat_match(eb_, tb_)[0]
    bf = 2 * bs * bp / (bs + bp) if bs + bp > 0 else 0.0
    return dict(beatsF=bf, beats=bs, beats2=bt, beat_med=float(np.median(bd)) * 1000 if bd else None,dir=r['dir'], title=f"{r['artist']} - {r['title']}", acc1=ok1 / n, acc2=ok2 / n,
                n_true=len(tch), hit1=hit1, hit01=hit01, n_est=len(ech), false=false, secs=el,
                n_real=len(real), real_hit=len(errs), real_errs=errs, real=real, phase=phase, sphase=sphase,
                truth=[(round(s['t'], 2), round(s['bpm'], 2)) for s in truth],
                est=[(round(s['t'], 2), round(s['bpm'], 2)) for s in est])


def build_set(n_var, n_const, seed):
    d = json.load(open(os.path.join(HERE, 'osu_index.json'), encoding='utf-8'))
    var, const = [], []
    for r in d:
        tr = clean_truth(r['tps'])
        r['truth'] = tr
        if not tr:
            continue
        if 2 <= len(tr) <= 6:
            var.append(r)
        elif len(tr) == 1 and len(r['distinct']) == 1:
            const.append(r)
    rnd = random.Random(seed)
    extra = [x for x in os.environ.get('EXTRA', '').split('|') if x]
    ex = [r for r in d if any(e in r['dir'] for e in extra)]
    return ex + rnd.sample(var, n_var) + rnd.sample(const, n_const)


def main():
    n_var = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    n_const = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    pdict = json.loads(os.environ.get('BPM_PARAMS', '{}'))
    items = build_set(n_var, n_const, seed)
    with Pool(max(1, os.cpu_count() - 1)) as pool:
        out = pool.map(evaluate_one, [(r, pdict) for r in items], chunksize=1)
    errs = [o for o in out if 'error' in o]
    ok = [o for o in out if 'error' not in o]
    var = [o for o in ok if o['n_true'] > 0]
    const = [o for o in ok if o['n_true'] == 0]
    tag = os.environ.get('TAG', 'run')
    json.dump(out, open(os.path.join(HERE, f'eval_{tag}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    m = lambda L, k: np.mean([o[k] for o in L]) if L else float('nan')
    print(f'errores: {len(errs)}', [e['error'][:80] for e in errs[:3]])
    print(f'VARIABLES ({len(var)}): acc1={m(var,"acc1"):.3f} acc2={m(var,"acc2"):.3f} '
          f'cambios detectados ±1s={sum(o["hit1"] for o in var)}/{sum(o["n_true"] for o in var)} '
          f'±50ms={sum(o["hit01"] for o in var)} falsos={sum(o["false"] for o in var)}')
    allerr = np.array([e for o in var for e in o['real_errs']])
    print(f'   cambios no-octava: {len(allerr)}/{sum(o["n_real"] for o in var)} a ±1s; '
          f'±0.1s={np.sum(allerr<=0.1)} ±0.03s={np.sum(allerr<=0.03)} mediana error={np.median(allerr) if len(allerr) else 0:.3f}s')
    ph = np.array([x for o in ok for x in o['phase']])
    print(f'   fase: {len(ph)} tramos, error<5% beat={np.mean(ph<0.05):.2f}, a medio beat={np.mean(ph>0.4):.2f}, a 1/4={np.mean(np.abs(ph-0.25)<0.05):.2f}')
    print(f'CONSTANTES ({len(const)}): acc1={m(const,"acc1"):.3f} acc2={m(const,"acc2"):.3f} '
          f'falsos cambios={sum(o["false"] for o in const)}')
    print(f'BEATS EXACTOS (±25 ms): variables={m(var,"beats"):.3f} (con medio beat {m(var,"beats2"):.3f})  '
          f'constantes={m(const,"beats"):.3f} (con medio beat {m(const,"beats2"):.3f})  '
          f'error mediano={np.median([o["beat_med"] for o in ok if o["beat_med"] is not None]):.1f} ms')
    print(f'BEATS F (mismo BPM, ni doble ni mitad): variables={m(var,"beatsF"):.3f} constantes={m(const,"beatsF"):.3f}')
    print(f'tiempo medio por canción: {m(ok,"secs"):.1f}s')


if __name__ == '__main__':
    main()
