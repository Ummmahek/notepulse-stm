"""
NotePulse – fast_dsp.py

Python ctypes wrapper for C-accelerated DSP routines (fast_dsp.dll / .so).
Provides SIMD-optimized RMS, parabolic peak interpolation, and waveform decimation
with automatic fallback to vectorized NumPy.
"""

import os
import sys
import ctypes
import numpy as np

_lib = None


def _candidate_library_paths():
    """Yield plausible locations for the compiled fast_dsp shared library."""
    if sys.platform == "win32":
        names = ["fast_dsp.dll"]
    elif sys.platform == "darwin":
        names = ["fast_dsp.dylib", "fast_dsp.so"]
    else:
        names = ["fast_dsp.so"]

    roots = [
        os.path.dirname(__file__),
        os.path.join(os.path.dirname(__file__), "..", "backend"),
        os.path.join(os.path.dirname(__file__), "..", "..", "backend"),
    ]
    for root in roots:
        for name in names:
            yield os.path.abspath(os.path.join(root, name))


def _load_library():
    """Load the compiled DSP library if it is present; return None otherwise."""
    for path in _candidate_library_paths():
        if not os.path.exists(path):
            continue
        try:
            return ctypes.CDLL(path)
        except OSError:
            continue
    return None

try:
    _lib = _load_library()
    if _lib is not None:
        
        # fast_rms_and_dc(audio, n, &rms, &mean)
        _lib.fast_rms_and_dc.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float)
        ]
        _lib.fast_rms_and_dc.restype = None

        # fast_parabolic_interpolate(r_norm, n, min_lag, max_lag, fs, &freq, &conf)
        _lib.fast_parabolic_interpolate.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_float,
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float)
        ]
        _lib.fast_parabolic_interpolate.restype = None

        # fast_downsample_waveform(audio, in_len, out_wave, target_len)
        _lib.fast_downsample_waveform.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int
        ]
        _lib.fast_downsample_waveform.restype = ctypes.c_int
except Exception:
    _lib = None


def c_rms_and_dc(audio: np.ndarray) -> tuple[float, float]:
    """Compute RMS and mean DC offset via C SIMD loop or NumPy fallback."""
    if _lib is not None and audio.dtype == np.float32 and audio.flags['C_CONTIGUOUS']:
        out_rms = ctypes.c_float()
        out_mean = ctypes.c_float()
        ptr = audio.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        _lib.fast_rms_and_dc(ptr, len(audio), ctypes.byref(out_rms), ctypes.byref(out_mean))
        return float(out_rms.value), float(out_mean.value)
    
    mean_val = float(np.mean(audio))
    rms_val = float(np.sqrt(np.mean(audio ** 2)))
    return rms_val, mean_val


def c_parabolic_interpolate(
    r_norm: np.ndarray,
    min_lag: int,
    max_lag: int,
    fs: float
) -> tuple[float, float]:
    """Sub-Hertz parabolic peak interpolation in C with octave prevention."""
    if _lib is not None and r_norm.dtype == np.float32 and r_norm.flags['C_CONTIGUOUS']:
        out_freq = ctypes.c_float()
        out_conf = ctypes.c_float()
        ptr = r_norm.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        _lib.fast_parabolic_interpolate(
            ptr, len(r_norm), min_lag, max_lag, ctypes.c_float(fs),
            ctypes.byref(out_freq), ctypes.byref(out_conf)
        )
        return float(out_freq.value), float(out_conf.value)

    # Pure Python / NumPy fallback
    search = r_norm[min_lag:max_lag]
    peak_local = np.argmax(search)
    peak_lag = min_lag + peak_local
    peak_val = search[peak_local]

    for divisor in [2, 3]:
        sub_lag = int(round(peak_lag / divisor))
        if sub_lag >= min_lag:
            window_slice = r_norm[max(min_lag, sub_lag - 3): min(max_lag, sub_lag + 4)]
            if len(window_slice) > 0 and np.max(window_slice) > 0.75 * peak_val:
                peak_lag = max(min_lag, sub_lag - 3) + np.argmax(window_slice)
                peak_val = r_norm[peak_lag]
                break

    a = float(r_norm[peak_lag - 1])
    b = float(r_norm[peak_lag])
    c = float(r_norm[peak_lag + 1])
    denom = a - 2.0 * b + c
    delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
    true_lag = peak_lag + delta
    freq = float(fs / true_lag) if true_lag > 0 else 0.0
    conf = float(np.clip(peak_val, 0.0, 0.99))
    return freq, conf


def c_downsample_waveform(audio: np.ndarray, target_len: int = 200) -> list[float]:
    """Fast downsampling with visual dynamic gain in C."""
    n = len(audio)
    if n == 0:
        return []
    
    if _lib is not None and audio.dtype == np.float32 and audio.flags['C_CONTIGUOUS']:
        out_buf = (ctypes.c_float * target_len)()
        ptr = audio.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        written = _lib.fast_downsample_waveform(ptr, n, out_buf, target_len)
        return [round(float(out_buf[i]), 3) for i in range(written)]

    # NumPy fallback
    peak = float(np.max(np.abs(audio)))
    gain = min(0.7 / peak, 40.0) if peak > 0.0003 else 1.0
    step = max(1, n // target_len)
    return [round(float(audio[i] * gain), 3) for i in range(0, n, step)][:target_len]


def is_c_accel_active() -> bool:
    return _lib is not None
