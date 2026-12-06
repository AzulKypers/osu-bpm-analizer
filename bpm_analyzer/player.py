import threading

import numpy as np

from . import sp
from .stretch import Stretcher

SR = 44100


def _decode(path):
    try:
        import miniaudio
        dec = miniaudio.decode_file(path, output_format=miniaudio.SampleFormat.SIGNED16,
                                    nchannels=2, sample_rate=SR)
        return np.frombuffer(dec.samples, dtype=np.int16).reshape(-1, 2)
    except Exception:
        from .audio import load_audio
        x, _ = load_audio(path, SR)
        x = np.clip(x * 32767, -32768, 32767).astype(np.int16)
        return np.stack([x, x], axis=1)


def _click(freq, ms=35, vol=0.6):
    n = int(SR * ms / 1000)
    t = np.arange(n) / SR
    w = np.sin(2 * np.pi * freq * t) * np.exp(-t * 90) * vol * 32767
    return w.astype(np.int32)


def _tick(ms=28, vol=0.5):
    n = int(SR * ms / 1000)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n)
    noise = np.diff(np.concatenate([[0.0], noise]))
    w = (noise * 0.35 + np.sin(2 * np.pi * 2600 * t)) * np.exp(-t * 160) * vol * 32767
    return np.clip(w, -32767, 32767).astype(np.int32)


def _env(n, rate):
    return np.exp(-np.arange(n) / SR * rate)


def _kick(vol=0.9, ms=190):
    n = int(SR * ms / 1000)
    t = np.arange(n) / SR
    f = 48 + 110 * np.exp(-t * 32)
    ph = 2 * np.pi * np.cumsum(f) / SR
    w = np.sin(ph) * _env(n, 17) + 0.25 * np.sin(ph * 2) * _env(n, 60)
    click = np.random.default_rng(3).standard_normal(n) * _env(n, 900) * 0.25
    return (w + click) * vol


def _snare(vol=0.55, ms=150):
    n = int(SR * ms / 1000)
    t = np.arange(n) / SR
    noise = np.random.default_rng(11).standard_normal(n)
    noise = np.diff(np.concatenate([[0.0], noise])) * 0.7
    body = np.sin(2 * np.pi * 185 * t) * _env(n, 30) + 0.5 * np.sin(2 * np.pi * 330 * t) * _env(n, 45)
    return (noise * _env(n, 24) + body * 0.6) * vol


def _hat(vol=0.22, ms=45):
    n = int(SR * ms / 1000)
    noise = np.random.default_rng(5).standard_normal(n)
    hp = np.diff(np.diff(np.concatenate([[0.0, 0.0], noise])))
    return hp * _env(n, 110) * vol / 2


def _mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def _kit(*sounds, peak=0.6):
    top = max(float(np.abs(x).max()) for x in sounds) + 1e-9
    return tuple(np.clip(x / top * peak * 32767, -32767, 32767).astype(np.int32) for x in sounds)


METRO_SOUNDS = ('click', 'drum', 'kick')


def metro_kit(kind):
    if kind == 'drum':
        k, sn, h = _kick(), _snare(), _hat()
        return _kit(_mix(k, h * 1.3), _mix(sn, h), _mix(k * 0.75, h))
    if kind == 'kick':
        k = _kick()
        return _kit(_mix(k, _hat(0.3)), _mix(k * 0.8), _mix(k * 0.8))
    hi, lo = _click(1760), _click(1175, vol=0.45)
    return (hi, lo, lo)


class Player:
    def __init__(self):
        self.device = None
        self.samples = None
        self.pos = 0
        self.playing = False
        self.metronome = False
        self.music_vol = 1.0
        self.speed = 1.0
        self.wave_filter = 'all'
        self.beats = np.array([], dtype=np.int64)
        self.downbeats = set()
        self.note_ticks = None
        self.tick_snd = _tick()
        self.beat_kind = np.zeros(0, dtype=np.int8)
        self.metro_sound = 'click'
        self.kit = metro_kit('click')
        self.buffer_ms = 60
        self.path = None
        self._wave_ref = None
        self._env = None
        self._lock = threading.Lock()
        self._st = None
        self._st_pos = -1

    def load(self, path):
        data = _decode(path)
        with self._lock:
            self.samples = data
            self.pos = 0
            self.playing = False
            self.path = path
            self._wave_ref = None
            self._env = None
        self._ensure_device()

    def waveform(self, n=1400):
        data = self.samples
        if data is None or len(data) == 0:
            return None
        k = max(1, len(data) // n)
        rms = np.empty(n, dtype=np.float64)
        for i in range(n):
            blk = data[i * k:(i + 1) * k:4, 0].astype(np.float32)
            rms[i] = np.sqrt(np.mean(blk * blk)) if len(blk) else 0.0
        self._wave_ref = float(np.percentile(rms, 99)) + 1e-9
        db = 20 * np.log10(rms / self._wave_ref + 1e-6)
        return np.clip((db + 36) / 36, 0, 1) ** 1.5

    detail_span = 20.0

    def envelope(self, bin_ms=4):
        env = self._env
        if env is not None and env[0] == (self.path, bin_ms):
            return env[1]
        data = self.samples
        if data is None or len(data) == 0:
            return None
        step = max(1, int(SR * bin_ms / 1000))
        n = len(data) // step
        out = np.empty(n, dtype=np.float32)
        chunk = step * 4096
        for a in range(0, n * step, chunk):
            b = min(n * step, a + chunk)
            x = data[a:b].astype(np.float32).mean(axis=1) / 32768.0
            out[a // step:b // step] = np.sqrt((x.reshape(-1, step) ** 2).mean(axis=1))
        ref = float(np.percentile(out, 99)) if n else 1.0
        out = np.clip(out / max(ref, 1e-6), 0, 1) ** 1.5
        self._env = ((self.path, bin_ms), out)
        return out

    def waveform_range(self, t0, t1, n=1400, probes=96):
        data, ref = self.samples, self._wave_ref
        if data is None or ref is None or len(data) == 0 or n < 2:
            return None
        f0 = max(0.0, t0 * SR)
        f1 = min(float(len(data)), t1 * SR)
        if f1 - f0 < 2:
            return None
        if (t1 - t0) <= self.detail_span:
            return self._detail(data, int(f0), int(np.ceil(f1)), n)
        edges = np.linspace(f0, f1, n + 1)
        width = (edges[1:] - edges[:-1])[:, None]
        idx = (edges[:-1, None] + width * (np.arange(probes) + 0.5)[None, :] / probes).astype(np.int64)
        np.clip(idx, 0, len(data) - 1, out=idx)
        blk = data[idx, 0].astype(np.float32)
        rms = np.sqrt(np.mean(blk * blk, axis=1))
        db = 20 * np.log10(rms / ref + 1e-6)
        return np.clip((db + 36) / 36, 0, 1) ** 1.5

    def _detail(self, data, f0, f1, n):
        pad = int(0.05 * SR) if self.wave_filter != 'all' else 0
        a = max(0, f0 - pad)
        x = data[a:f1].astype(np.float32).mean(axis=1)
        if self.wave_filter != 'all' and len(x) > 32:
            sig = sp.signal()
            butter, sosfilt = sig.butter, sig.sosfilt
            if self.wave_filter == 'low':
                sos = butter(4, 160, btype='lowpass', fs=SR, output='sos')
            else:
                sos = butter(4, 2500, btype='highpass', fs=SR, output='sos')
            x = sosfilt(sos, x).astype(np.float32)
        x = x[f0 - a:]
        if len(x) < n:
            x = np.interp(np.linspace(0, len(x) - 1, n * 2), np.arange(len(x)), x)
        edges = np.linspace(0, len(x), n + 1).astype(np.int64)
        sq = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
        cnt = np.maximum(1, edges[1:] - edges[:-1])
        rms = np.sqrt((sq[edges[1:]] - sq[edges[:-1]]) / cnt)
        top = float(np.percentile(rms, 99)) + 1e-9
        return np.clip(rms / top, 0, 1) ** 2

    def set_metro_sound(self, kind):
        kind = kind if kind in METRO_SOUNDS else 'click'
        kit = metro_kit(kind)
        with self._lock:
            self.metro_sound = kind
            self.kit = kit

    def set_grid(self, segments):
        beats, first, kinds = [], [], []
        for s in segments:
            P = 60.0 / s.bpm
            k = np.arange(int(np.ceil(max(0.0, s.end - s.start) / P - 1e-6)))
            b = s.start + k * P
            meter = max(1, int(getattr(s, 'meter', 4) or 4))
            pos = k % meter
            kinds.extend(np.where(pos == 0, 0, np.where(pos % 2 == 1, 1, 2)).tolist())
            first.append(len(beats))
            beats.extend(b.tolist())
        with self._lock:
            self.beats = np.round(np.array(beats) * SR).astype(np.int64)
            self.beat_kind = np.array(kinds, dtype=np.int8)
            self.downbeats = set(first)

    def set_note_ticks(self, times_ms):
        with self._lock:
            if not times_ms:
                self.note_ticks = None
            else:
                self.note_ticks = np.round(np.asarray(times_ms, dtype=np.float64) / 1000.0 * SR).astype(np.int64)

    def play(self):
        if self.samples is None:
            return
        if self.pos >= len(self.samples):
            self.pos = 0
        self.playing = True

    def pause(self):
        self.playing = False

    def toggle(self):
        self.pause() if self.playing else self.play()

    def seek(self, seconds):
        if self.samples is None:
            return
        with self._lock:
            self.pos = int(np.clip(seconds * SR, 0, len(self.samples)))

    @property
    def duration(self):
        return 0.0 if self.samples is None else len(self.samples) / SR

    @property
    def time(self):
        lag = self.buffer_ms / 1000 * self.speed if self.playing else 0.0
        return max(0.0, self.pos / SR - lag)

    def close(self):
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None

    def _ensure_device(self):
        if self.device:
            return
        import miniaudio
        self.device = miniaudio.PlaybackDevice(output_format=miniaudio.SampleFormat.SIGNED16, nchannels=2,
                                               sample_rate=SR, buffersize_msec=self.buffer_ms,
                                               app_name='osu! BPM Analizer')
        gen = self._generator()
        next(gen)
        self.device.start(gen)

    def _generator(self):
        n = yield b''
        while True:
            with self._lock:
                if not self.playing or self.samples is None:
                    out = np.zeros((n, 2), dtype=np.int16)
                else:
                    out = self._render(n)
            n = yield out

    def _render(self, n):
        data = self.samples
        total = len(data)
        rate = self.speed
        a = self.pos
        st = None
        if rate == 1.0:
            self._st = None
            b = min(a + n, total)
            chunk = data[a:b].astype(np.int32)
            src_end = b
            m = b - a
        else:
            st = self._st
            if st is None or st.rate != rate or st.data is not data or self._st_pos != a:
                st = self._st = Stretcher(data, rate, SR, a)
            out, g0, na, nb = st.render(n)
            m = len(out)
            chunk = out.astype(np.int32)
            src_end = min(total, int(round(nb)))
            if st.done and not len(st.buf):
                src_end = total
            self._st_pos = src_end

        def mix(times, kinds_of, span):
            if not len(times) or not m:
                return
            if st is None:
                lo = np.searchsorted(times, a - span)
                hi = np.searchsorted(times, src_end)
            else:
                lo = np.searchsorted(times, a - span * rate - st.seek - st.hop)
                hi = np.searchsorted(times, src_end + st.seek + st.hop)
            for k in range(lo, hi):
                snd = kinds_of(k)
                if st is None:
                    at = int(times[k] - a)
                else:
                    at = st.place(int(times[k]), g0)
                    if at is None:
                        continue
                c0, c1 = max(0, -at), min(len(snd), m - at)
                if c1 > c0:
                    chunk[at + c0:at + c1] += snd[c0:c1, None]

        if self.music_vol != 1.0:
            chunk = (chunk * self.music_vol).astype(np.int32)
        if self.metronome and len(self.beats):
            kit = self.kit
            kinds = self.beat_kind
            mix(self.beats, lambda k: kit[int(kinds[k]) if k < len(kinds) else 1], max(len(c) for c in kit))
        ticks = self.note_ticks
        if ticks is not None:
            snd = self.tick_snd
            mix(ticks, lambda k: snd, len(snd))
        if st is not None:
            st.trim()
        out = np.zeros((n, 2), dtype=np.int16)
        out[:m] = np.clip(chunk, -32768, 32767)
        self.pos = src_end
        if src_end >= total:
            self.playing = False
        return out
