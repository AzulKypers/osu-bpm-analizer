import argparse
import json
import os
import sys
import time

from .core import Params, analyze_file

AUDIO_EXT = {'.mp3', '.ogg', '.wav', '.flac', '.aiff', '.aif', '.opus', '.m4a', '.aac', '.wma'}


def fmt_time(t):
    sign = '-' if t < 0 else ''
    t = abs(t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    if h:
        return f'{sign}{h}:{m:02d}:{s:02d}.{ms:03d}'
    return f'{sign}{m:02d}:{s:02d}.{ms:03d}'


def fmt_bpm(b):
    r = round(b)
    return f'{r}' if abs(b - r) < 0.05 else f'{b:.2f}'


def same_bpm(a, b):
    return abs(a - b) < 0.05


def group_changes(segments, ramp_max_len=10.0, ramp_step=0.08):
    events = []
    i = 1
    while i < len(segments):
        j = i
        if same_bpm(segments[i].bpm, segments[i - 1].bpm):
            events.append(('reajuste', segments[i].start, segments[i].start,
                           segments[i - 1].bpm, segments[i].bpm))
            i += 1
            continue
        direction = 1 if segments[i].bpm > segments[i - 1].bpm else -1
        while (j + 1 < len(segments)
               and segments[j].end - segments[j].start <= ramp_max_len
               and (segments[j + 1].bpm - segments[j].bpm) * direction > 0
               and abs(segments[j + 1].bpm / segments[j].bpm - 1) <= ramp_step
               and abs(segments[j].bpm / segments[j - 1].bpm - 1) <= ramp_step):
            j += 1
        if j > i:
            events.append(('gradual', segments[i].start, segments[j].start,
                           segments[i - 1].bpm, segments[j].bpm))
        else:
            events.append(('cambio', segments[i].start, segments[i].start,
                           segments[i - 1].bpm, segments[i].bpm))
        i = j + 1
    return events


def print_result(res, show_osu=False, out=sys.stdout):
    w = out.write
    w(f'\n{res.path}\n')
    w(f'  Duración: {fmt_time(res.duration)}\n')
    if not res.segments:
        w('  No se encontró pulso rítmico.\n')
        return
    bpms = [s.bpm for s in res.segments]
    if len(res.segments) == 1:
        w(f'  BPM: {fmt_bpm(bpms[0])} (constante)   offset del primer beat: {fmt_time(res.segments[0].start)}\n')
    else:
        w(f'  BPM principal: {fmt_bpm(res.main_bpm)}   rango: {fmt_bpm(min(bpms))} - {fmt_bpm(max(bpms))}\n')
        w(f'\n  {"#":>3}  {"Desde":>11}  {"Hasta":>11}  {"BPM":>8}  {"Dura":>8}\n')
        for k, s in enumerate(res.segments, 1):
            w(f'  {k:>3}  {fmt_time(s.start):>11}  {fmt_time(s.end):>11}  {s.bpm:>8.2f}  {s.end - s.start:>7.1f}s\n')
        w('\n  Cambios de BPM:\n')
        for kind, t0, t1, b0, b1 in group_changes(res.segments):
            arrow = 'sube' if b1 > b0 else 'baja'
            if kind == 'reajuste':
                w(f'    {fmt_time(t0):>11}   {fmt_bpm(b0):>6}    (mismo BPM, reajuste de offset)\n')
            elif kind == 'cambio':
                w(f'    {fmt_time(t0):>11}   {fmt_bpm(b0):>6} -> {fmt_bpm(b1):<6} ({arrow})\n')
            else:
                w(f'    {fmt_time(t0):>11}   {fmt_bpm(b0):>6} -> {fmt_bpm(b1):<6} ({arrow} gradualmente hasta {fmt_time(t1)})\n')
    if show_osu:
        w('\n  [TimingPoints] para osu!:\n')
        for s in res.segments:
            w(f'    {int(round(s.start * 1000))},{60000.0 / s.bpm:.12g},4,2,0,100,1,0\n')


def to_dict(res):
    return {
        'archivo': res.path,
        'duracion': round(res.duration, 3),
        'bpm_principal': res.main_bpm,
        'tramos': [{'inicio': round(s.start, 3), 'fin': round(s.end, 3), 'inicio_texto': fmt_time(s.start),
                    'bpm': round(s.bpm, 3)} for s in res.segments],
        'cambios': [{'tipo': k, 'inicio': round(t0, 3), 'fin': round(t1, 3), 'inicio_texto': fmt_time(t0),
                     'bpm_antes': round(b0, 3), 'bpm_despues': round(b1, 3)}
                    for k, t0, t1, b0, b1 in group_changes(res.segments)],
    }


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                files += [os.path.join(root, n) for n in sorted(names)
                          if os.path.splitext(n)[1].lower() in AUDIO_EXT]
        else:
            files.append(p)
    return files


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(prog='bpm_analyzer',
                                 description='Detecta el BPM de canciones y todos sus cambios de BPM, con el instante exacto.')
    ap.add_argument('rutas', nargs='+', help='archivos de audio o carpetas')
    ap.add_argument('--json', metavar='ARCHIVO', help='guarda los resultados en JSON')
    ap.add_argument('--osu', action='store_true', help='muestra los timing points en formato .osu')
    ap.add_argument('--min-bpm', type=float, default=Params.min_bpm, help='BPM mínimo a considerar (def. %(default)s)')
    ap.add_argument('--max-bpm', type=float, default=Params.max_bpm, help='BPM máximo a considerar (def. %(default)s)')
    ap.add_argument('--centro', type=float, default=Params.prior_center,
                    help='BPM "típico" para decidir entre doble/mitad (def. %(default)s; usa ~120 para pop/rock)')
    ap.add_argument('--sensibilidad', type=float, default=1.0,
                    help='>1 detecta más cambios, <1 menos (def. 1.0)')
    ap.add_argument('--directo', '--live', action='store_true',
                    help='grabación en directo: sigue el tempo compás a compás')
    ap.add_argument('--octava', type=float, default=1.0, choices=(0.25, 0.5, 1.0, 2.0, 4.0),
                    help='multiplica el BPM: 0.5 = mitad, 2 = doble (como lo cronometre el mapa)')
    a = ap.parse_args(argv)

    p = Params(min_bpm=a.min_bpm, max_bpm=a.max_bpm, prior_center=a.centro,
               switch_penalty=Params.switch_penalty / max(a.sensibilidad, 1e-3), live=a.directo,
               octave=a.octava)
    files = collect(a.rutas)
    if not files:
        print('No se encontraron archivos de audio.')
        return 1
    results = []
    for f in files:
        t0 = time.time()
        try:
            res = analyze_file(f, p)
        except Exception as ex:
            print(f'\n{os.path.basename(f)}\n  ERROR: {ex}')
            continue
        print_result(res, a.osu)
        print(f'  (analizado en {time.time() - t0:.1f}s)')
        results.append(to_dict(res))
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(results, fh, ensure_ascii=False, indent=2)
        print(f'\nResultados guardados en {a.json}')
    return 0
