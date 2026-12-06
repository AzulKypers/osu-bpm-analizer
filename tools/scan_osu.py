import os, sys, json

def parse_osu(path):
    info = {}; tps = []; section = None
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('//'):
                continue
            if line.startswith('[') and line.endswith(']'):
                section = line[1:-1]
                if section == 'HitObjects':
                    break
                continue
            if section in ('General', 'Metadata'):
                if ':' in line:
                    k, v = line.split(':', 1); info[k.strip()] = v.strip()
            elif section == 'TimingPoints':
                p = line.split(',')
                if len(p) < 2:
                    continue
                try:
                    t = float(p[0]); bl = float(p[1])
                except ValueError:
                    continue
                unint = int(p[6]) if len(p) > 6 and p[6].strip() else 1
                if unint == 1 and bl > 0:
                    meter = int(p[2]) if len(p) > 2 and p[2].strip() else 4
                    tps.append({'t': t / 1000.0, 'bpm': 60000.0 / bl, 'meter': meter})
    return info, tps

def main(songs_dir, out):
    res = []
    for d in sorted(os.listdir(songs_dir)):
        full = os.path.join(songs_dir, d)
        if not os.path.isdir(full):
            continue
        osus = [f for f in os.listdir(full) if f.lower().endswith('.osu')]
        if not osus:
            continue
        try:
            info, tps = parse_osu(os.path.join(full, osus[0]))
        except Exception:
            continue
        audio = info.get('AudioFilename')
        if not audio or not os.path.exists(os.path.join(full, audio)) or not tps:
            continue
        bpms = sorted({round(t['bpm'], 1) for t in tps})
        res.append({'dir': d, 'audio': os.path.join(full, audio), 'title': info.get('Title', ''),
                    'artist': info.get('Artist', ''), 'tps': tps, 'distinct': bpms})
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    var = [r for r in res if len(r['distinct']) > 1]
    print(f'{len(res)} mapas con audio, {len(var)} con BPM variable')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
