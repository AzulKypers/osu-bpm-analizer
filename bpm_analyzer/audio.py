import contextlib
import os
import sys
import shutil
import subprocess
from math import gcd

import numpy as np
import soundfile as sf
from .sp import resample_poly

TARGET_SR = 22050


@contextlib.contextmanager
def _quiet_stderr():
    try:
        fd = sys.stderr.fileno()
        saved = os.dup(fd)
    except Exception:
        yield
        return
    try:
        with open(os.devnull, 'w') as dn:
            sys.stderr.flush()
            os.dup2(dn.fileno(), fd)
            yield
    finally:
        os.dup2(saved, fd)
        os.close(saved)


def _load_ffmpeg(path, sr):
    exe = shutil.which('ffmpeg')
    if not exe:
        raise RuntimeError('formato no soportado y ffmpeg no está instalado')
    out = subprocess.run([exe, '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def _load_miniaudio(path, sr):
    import miniaudio
    dec = miniaudio.decode_file(path, output_format=miniaudio.SampleFormat.FLOAT32,
                                nchannels=1, sample_rate=sr)
    return np.frombuffer(dec.samples, dtype=np.float32).copy()


def load_audio(path, sr=TARGET_SR):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    try:
        with _quiet_stderr():
            data, file_sr = sf.read(path, dtype='float32', always_2d=True)
    except Exception as first_error:
        try:
            return _load_miniaudio(path, sr), sr
        except Exception:
            pass
        try:
            return _load_ffmpeg(path, sr), sr
        except Exception:
            raise RuntimeError(f'no se pudo leer el audio ({first_error})') from None
    x = data.mean(axis=1)
    if file_sr != sr:
        g = gcd(int(file_sr), sr)
        x = resample_poly(x, sr // g, int(file_sr) // g).astype(np.float32)
    return x, sr
