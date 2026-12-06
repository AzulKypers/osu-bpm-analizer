import numpy as np
from numpy.lib.stride_tricks import sliding_window_view


def params(rate, sr):
    seq = min(90.0, max(40.0, 106.67 - 33.33 * rate))
    seek = min(20.0, max(15.0, 21.67 - 3.33 * rate))
    ov = 8.0
    return int(sr * seq / 1000), int(sr * seek / 1000), int(sr * ov / 1000)


class Stretcher:
    def __init__(self, data, rate, sr, pos=0.0):
        self.data = data
        self.rate = float(rate)
        self.seq, self.seek, self.ov = params(self.rate, sr)
        self.hop = self.seq - self.ov
        self.back = int(self.hop * (1.0 - self.rate) * (1.0 - self.rate / 2)) if self.rate < 1.0 else 0
        t = (np.arange(self.ov, dtype=np.float32) + 0.5) / self.ov
        self.fade_in = (0.5 - 0.5 * np.cos(np.pi * t))[:, None].astype(np.float32)
        self.fade_out = 1.0 - self.fade_in
        self.reset(pos)

    def reset(self, pos):
        self.ipos = float(pos)
        self.mid = None
        self.buf = np.zeros((0, 2), dtype=np.float32)
        self.base = 0
        self.steps = []
        self.done = False

    def _mono(self, a, b):
        return self.data[a:b].astype(np.float32).sum(axis=1)

    def _best(self, nominal):
        total = len(self.data)
        lo = max(0, nominal - self.seek // 2)
        hi = min(total - self.seq, nominal + self.seek // 2)
        if hi <= lo:
            return max(0, min(nominal, total - self.seq))
        ref = self.mid.sum(axis=1)
        x = self._mono(lo, hi + self.ov)
        win = sliding_window_view(x, self.ov)
        dots = win @ ref
        sq = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
        en = sq[self.ov:] - sq[:-self.ov]
        score = dots / np.sqrt(en + 1e-3)
        return lo + int(np.argmax(score[:hi - lo + 1]))

    def _step(self):
        total = len(self.data)
        if int(round(self.ipos)) >= total - 1:
            self.done = True
            return
        nominal = max(0, int(round(self.ipos)) - self.back)
        if self.mid is None:
            s = nominal
        else:
            s = self._best(nominal)
        seg = self.data[s:s + self.seq].astype(np.float32)
        if len(seg) < self.seq:
            seg = np.vstack([seg, np.zeros((self.seq - len(seg), 2), dtype=np.float32)])
        out = seg[:self.hop].copy()
        if self.mid is not None:
            out[:self.ov] = self.mid * self.fade_out + seg[:self.ov] * self.fade_in
        self.mid = seg[self.hop:self.hop + self.ov].copy()
        o = self.base + len(self.buf)
        self.steps.append((o, self.ipos, s))
        self.buf = np.vstack([self.buf, out])
        self.ipos += self.hop * self.rate

    def nominal_at(self, g):
        for o, ip, s in reversed(self.steps):
            if o <= g:
                return ip + (g - o) * self.rate
        return self.ipos

    def place(self, b, start):
        for o, ip, s in self.steps:
            if s <= b < s + self.hop + self.ov // 2:
                return int(o + b - s) - start
        for o, ip, s in self.steps:
            if ip <= b < ip + self.hop * self.rate:
                return int(round(o + (b - ip) / self.rate)) - start
        return None

    def render(self, n):
        while len(self.buf) < n and not self.done:
            self._step()
        start = self.base
        m = min(n, len(self.buf))
        out = self.buf[:m]
        self.buf = self.buf[m:]
        self.base += m
        end = self.base
        a = self.nominal_at(start)
        b = self.nominal_at(end) if (len(self.buf) or not self.done) else float(len(self.data))
        return out, start, a, b

    def trim(self):
        keep = self.base - self.seq * 4
        self.steps = [st for st in self.steps if st[0] + self.hop >= keep]
