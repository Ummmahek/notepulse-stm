"""
NotePulse – benchmark_pipeline.py
==================================
Systems Performance & Jitter Benchmark Suite:
1. Memory & Ring Buffer Throughput (Deque vs Preallocated Contiguous Buffer)
2. DSP Hotpath Speedup (Python/NumPy vs C-Accelerated fast_dsp.dll)
3. End-to-End Latency & Jitter Profiling (p50, p90, p95, p99) across 500 frames
"""

import os
import sys
import time
from collections import deque
import numpy as np

# Ensure paths
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
SHARED_DIR = os.path.join(ROOT_DIR, "shared")
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
MODELS_DIR = os.path.join(ROOT_DIR, "models")
for p in [SHARED_DIR, BACKEND_DIR, MODELS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from model_service import ModelService
from realtime_sensor import RollingAudioBuffer
from note_utils import detect_pitch_and_confidence, frequency_to_note
from fast_dsp import c_rms_and_dc, c_parabolic_interpolate, is_c_accel_active


# ─────────────────────────────────────────────────────────────
# 1. Ring Buffer Benchmark: Deque vs Preallocated Contiguous
# ─────────────────────────────────────────────────────────────
class LegacyDequeBuffer:
    def __init__(self, max_samples: int):
        self._buf = deque(maxlen=max_samples)
    def push(self, samples: np.ndarray) -> None:
        self._buf.extend(samples.tolist())
    def get_window(self, n_samples: int):
        if len(self._buf) < n_samples:
            return None
        return np.array(list(self._buf)[-n_samples:], dtype=np.float32)


def benchmark_ring_buffer(iterations: int = 5000):
    print(f"\n[1/3] Benchmarking Ring Buffer Throughput ({iterations} push/read ops)...")
    chunk_size = 1000
    window_size = 24000
    capacity = 48000 * 3
    data_chunk = np.random.randn(chunk_size).astype(np.float32)

    # Legacy Deque
    legacy_buf = LegacyDequeBuffer(capacity)
    t0 = time.perf_counter()
    for _ in range(iterations):
        legacy_buf.push(data_chunk)
        if _ % 2 == 0:
            _ = legacy_buf.get_window(window_size)
    t_legacy = time.perf_counter() - t0

    # New Preallocated Contiguous Buffer
    new_buf = RollingAudioBuffer(capacity)
    t0 = time.perf_counter()
    for _ in range(iterations):
        new_buf.push(data_chunk)
        if _ % 2 == 0:
            _ = new_buf.get_window(window_size)
    t_new = time.perf_counter() - t0

    speedup = t_legacy / t_new if t_new > 0 else float('inf')
    throughput_samples = (iterations * chunk_size) / t_new

    print(f"  - Legacy Deque Buffer:            {t_legacy*1000:7.2f} ms ({iterations / t_legacy:8.0f} ops/sec)")
    print(f"  - Preallocated Contiguous Buffer: {t_new*1000:7.2f} ms ({iterations / t_new:8.0f} ops/sec)")
    print(f"  --> Ring Buffer Speedup:          {speedup:6.2f}x faster")
    print(f"  --> Ingestion Throughput:         {throughput_samples / 1e6:6.2f} Million samples/sec")

    return {
        "legacy_ms": t_legacy * 1000,
        "new_ms": t_new * 1000,
        "speedup": speedup,
        "throughput_msamples_sec": throughput_samples / 1e6,
    }


# ─────────────────────────────────────────────────────────────
# 2. DSP Hotpath Benchmark: Python vs C Acceleration
# ─────────────────────────────────────────────────────────────
def benchmark_dsp_hotpath(iterations: int = 2000):
    print(f"\n[2/3] Benchmarking DSP Hotpath routines ({iterations} iterations)...")
    print(f"  - C Extension Loaded: {is_c_accel_active()} (fast_dsp.dll)")

    # Prepare audio signal (440 Hz A4 tone with harmonics)
    fs = 44100
    t = np.linspace(0, 0.5, int(0.5 * fs), endpoint=False, dtype=np.float32)
    audio = 0.5 * np.sin(2 * np.pi * 440.0 * t) + 0.2 * np.sin(2 * np.pi * 880.0 * t)

    # 1. RMS + DC benchmark
    t0 = time.perf_counter()
    for _ in range(iterations):
        mean_v = float(np.mean(audio))
        rms_v = float(np.sqrt(np.mean(audio ** 2)))
    t_py_rms = time.perf_counter() - t0

    t0 = time.perf_counter()
    for _ in range(iterations):
        rms_c, mean_c = c_rms_and_dc(audio)
    t_c_rms = time.perf_counter() - t0

    # 2. Parabolic Peak Interpolation benchmark
    r_norm = np.random.rand(22050).astype(np.float32)
    min_lag = int(fs / 1200)
    max_lag = int(fs / 65)

    # Python version
    t0 = time.perf_counter()
    for _ in range(iterations):
        search = r_norm[min_lag:max_lag]
        peak_local = np.argmax(search)
        peak_lag = min_lag + peak_local
        peak_val = search[peak_local]
        for divisor in [2, 3]:
            sub_lag = int(round(peak_lag / divisor))
            if sub_lag >= min_lag:
                w_slice = r_norm[max(min_lag, sub_lag - 3): min(max_lag, sub_lag + 4)]
                if len(w_slice) > 0 and np.max(w_slice) > 0.75 * peak_val:
                    peak_lag = max(min_lag, sub_lag - 3) + np.argmax(w_slice)
                    peak_val = r_norm[peak_lag]
                    break
        a = float(r_norm[peak_lag - 1])
        b = float(r_norm[peak_lag])
        c = float(r_norm[peak_lag + 1])
        denom = a - 2.0 * b + c
        delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
        true_lag = peak_lag + delta
        f_py = float(fs / true_lag) if true_lag > 0 else 0.0
    t_py_interp = time.perf_counter() - t0

    t0 = time.perf_counter()
    for _ in range(iterations):
        f_c, conf_c = c_parabolic_interpolate(r_norm, min_lag, max_lag, float(fs))
    t_c_interp = time.perf_counter() - t0

    speedup_rms = t_py_rms / t_c_rms if t_c_rms > 0 else 1.0
    speedup_interp = t_py_interp / t_c_interp if t_c_interp > 0 else 1.0

    print(f"  - RMS / DC Calculation:       Python: {t_py_rms*1000:6.2f} ms | C-SIMD: {t_c_rms*1000:6.2f} ms --> {speedup_rms:4.1f}x speedup")
    print(f"  - Parabolic Interpolation:    Python: {t_py_interp*1000:6.2f} ms | C-SIMD: {t_c_interp*1000:6.2f} ms --> {speedup_interp:4.1f}x speedup")

    return {
        "speedup_rms": speedup_rms,
        "speedup_interp": speedup_interp,
    }


# ─────────────────────────────────────────────────────────────
# 3. End-to-End Latency & Jitter Profiling (Percentiles)
# ─────────────────────────────────────────────────────────────
def benchmark_end_to_end(n_frames: int = 500):
    print(f"\n[3/3] Profiling End-to-End Pipeline Latency & Jitter ({n_frames} frames)...")

    # Load models & feature extractor
    from audio_processor import get_extract_features
    from scipy.signal import resample_poly

    model_service = ModelService()
    if not model_service.load():
        print("  [Warning] Model failed to load, testing DSP-only pipeline.")
    extract_features = get_extract_features()

    latencies_ms = []

    # Synthesize realistic audio (musical scale sweep)
    sample_rate_in = config.SENSOR_SAMPLE_RATE  # 48000
    window_samples = int(config.WINDOW_SECONDS * sample_rate_in)  # 24000
    
    buf = RollingAudioBuffer(max_samples=sample_rate_in * 3)

    # Pre-fill buffer
    base_t = np.linspace(0, 0.5, window_samples, endpoint=False, dtype=np.float32)
    test_signal = 0.6 * np.sin(2 * np.pi * 261.63 * base_t)  # C4 tone
    buf.push(test_signal)

    for i in range(n_frames):
        # Vary frequency slightly across frames
        freq = 261.63 + 10.0 * np.sin(i * 0.1)
        frame_data = 0.5 * np.sin(2 * np.pi * freq * base_t[:12000])
        buf.push(frame_data)

        # Measure single window end-to-end processing
        t_start = time.perf_counter()

        # 1. Buffer fetch
        window = buf.get_window(window_samples)

        # 2. RMS Gate
        rms, mean_v = c_rms_and_dc(window)

        # 3. Polyphase resample 48 kHz -> 44.1 kHz
        resampled = resample_poly(window, up=147, down=160).astype(np.float32)

        # 4. AGC
        peak = float(np.max(np.abs(resampled)))
        gain = min(0.5 / peak, 150.0) if peak > 0.0001 else 1.0
        resampled_norm = (resampled * gain).astype(np.float32)

        # 5. 128-D Feature Extraction
        features = extract_features(resampled_norm, config.MODEL_SAMPLE_RATE)

        # 6. Dual-Engine Prediction (Physical Sub-Hertz FFT + SVM Classifier)
        pred = model_service.predict(features, audio=resampled_norm)

        # 7. Telemetry preparation & waveform decimation
        from audio_processor import _downsample_waveform
        wave = _downsample_waveform(window)

        t_end = time.perf_counter()
        latencies_ms.append((t_end - t_start) * 1000.0)

    latencies = np.array(latencies_ms)
    p50 = np.percentile(latencies, 50)
    p90 = np.percentile(latencies, 90)
    p95 = np.percentile(latencies, 95)
    p99 = np.percentile(latencies, 99)
    mean_lat = np.mean(latencies)
    min_lat = np.min(latencies)
    max_lat = np.max(latencies)
    jitter_std = np.std(latencies)
    fps = 1000.0 / mean_lat if mean_lat > 0 else 0.0

    print("=" * 65)
    print(" NOTEPULSE REAL-TIME LATENCY & JITTER BENCHMARK RESULTS")
    print("=" * 65)
    print(f"  - Total Frames Profiled:       {n_frames}")
    print(f"  - Mean Latency:                {mean_lat:6.2f} ms")
    print(f"  - Min / Max Latency:           {min_lat:6.2f} ms / {max_lat:6.2f} ms")
    print(f"  - p50 Latency (Median):        {p50:6.2f} ms")
    print(f"  - p90 Latency:                 {p90:6.2f} ms")
    print(f"  - p95 Latency:                 {p95:6.2f} ms")
    print(f"  - p99 Latency:                 {p99:6.2f} ms")
    print(f"  - Jitter (Std Dev sigma):      {jitter_std:6.2f} ms")
    print(f"  - Processing Throughput:       {fps:6.1f} frames/sec (Hop budget: 250 ms)")
    print(f"  - CPU Hop Budget Headroom:     {((250.0 - p99) / 250.0)*100:5.1f}% idle headroom at p99")
    print("=" * 65)

    return {
        "mean_ms": mean_lat,
        "min_ms": min_lat,
        "max_ms": max_lat,
        "p50_ms": p50,
        "p90_ms": p90,
        "p95_ms": p95,
        "p99_ms": p99,
        "jitter_std_ms": jitter_std,
        "fps": fps,
    }


if __name__ == "__main__":
    print("=" * 65)
    print("  NotePulse Performance Benchmark Suite")
    print("=" * 65)
    res_buf = benchmark_ring_buffer(5000)
    res_dsp = benchmark_dsp_hotpath(2000)
    res_e2e = benchmark_end_to_end(500)
