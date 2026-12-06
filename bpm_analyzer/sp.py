import threading

_lock = threading.RLock()
_mods = {}


def _mod(name):
    m = _mods.get(name)
    if m is None:
        with _lock:
            m = _mods.get(name)
            if m is None:
                import importlib
                m = importlib.import_module(name)
                _mods[name] = m
    return m


def ndimage():
    return _mod('scipy.ndimage')


def signal():
    return _mod('scipy.signal')


def median_filter(*a, **k):
    return ndimage().median_filter(*a, **k)


def uniform_filter1d(*a, **k):
    return ndimage().uniform_filter1d(*a, **k)


def gaussian_filter1d(*a, **k):
    return ndimage().gaussian_filter1d(*a, **k)


def resample_poly(*a, **k):
    return signal().resample_poly(*a, **k)


def warm():
    ndimage()
    signal()
