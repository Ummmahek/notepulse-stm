"""
NotePulse – note_utils.py

High-precision musical pitch detection, frequency interpolation,
and note classification across the entire musical scale (C3 to C6).
"""

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Specialized ML target notes
MODEL_NOTES = ["C4", "C5", "F5"]

# Standard frequencies for reference
STANDARD_FREQUENCIES = {}
for midi in range(48, 85):
    name = NOTE_NAMES[midi % 12] + str(midi // 12 - 1)
    STANDARD_FREQUENCIES[name] = round(440.0 * (2.0 ** ((midi - 69) / 12.0)), 2)


try:
    from fast_dsp import c_rms_and_dc, c_parabolic_interpolate
    HAS_FAST_DSP = True
except ImportError:
    HAS_FAST_DSP = False


def detect_pitch_and_confidence(audio: np.ndarray, fs: int = 44100) -> tuple:
    """
    Sub-Hertz high-precision fundamental pitch detection using normalized autocorrelation
    with octave-error prevention and parabolic peak interpolation.
    Accelerated via C fast_dsp when available.

    Returns:
        (detected_freq_hz: float, confidence: float, rms: float)
    """
    if len(audio) == 0:
        return 0.0, 0.0, 0.0

    audio_f32 = np.ascontiguousarray(audio, dtype=np.float32)

    if HAS_FAST_DSP:
        rms, mean_v = c_rms_and_dc(audio_f32)
        if rms < 0.0001:
            return 0.0, 0.0, rms
        x = audio_f32 - mean_v
    else:
        rms = float(np.sqrt(np.mean(audio_f32 ** 2)))
        if rms < 0.0001:
            return 0.0, 0.0, rms
        x = audio_f32 - np.mean(audio_f32)

    # Fast FFT-based normalized autocorrelation
    n = len(x)
    n_fft = 1 << (2 * n - 1).bit_length()
    fx = np.fft.rfft(x, n=n_fft)
    r = np.fft.irfft(fx * np.conj(fx), n=n_fft)[:n]

    if r[0] <= 1e-12:
        return 0.0, 0.0, rms

    r_norm = (r / r[0]).astype(np.float32)

    # Musical pitch range: 65 Hz (C2) to 1200 Hz (D6)
    min_lag = max(2, int(fs / 1200))
    max_lag = min(n - 2, int(fs / 65))

    if min_lag >= max_lag:
        return 0.0, 0.0, rms

    if HAS_FAST_DSP:
        detected_freq, confidence = c_parabolic_interpolate(r_norm, min_lag, max_lag, float(fs))
    else:
        search = r_norm[min_lag:max_lag]
        peak_local = np.argmax(search)
        peak_lag = min_lag + peak_local
        peak_val = search[peak_local]

        # Octave error prevention: check if fundamental exists at sub-multiple lag
        for divisor in [2, 3]:
            sub_lag = int(round(peak_lag / divisor))
            if sub_lag >= min_lag:
                window_slice = r_norm[max(min_lag, sub_lag - 3) : min(max_lag, sub_lag + 4)]
                if len(window_slice) > 0 and np.max(window_slice) > 0.75 * peak_val:
                    peak_lag = max(min_lag, sub_lag - 3) + np.argmax(window_slice)
                    peak_val = r_norm[peak_lag]
                    break

        # Parabolic interpolation for sub-Hertz accuracy
        a = float(r_norm[peak_lag - 1])
        b = float(r_norm[peak_lag])
        c = float(r_norm[peak_lag + 1])
        denom = a - 2.0 * b + c
        delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0

        true_lag = peak_lag + delta
        detected_freq = float(fs / true_lag) if true_lag > 0 else 0.0
        confidence = float(np.clip(peak_val, 0.0, 0.99))

    return detected_freq, confidence, rms


def frequency_to_note(freq: float) -> dict:
    """
    Convert a physical frequency (Hz) to its exact musical note,
    target frequency, MIDI number, and cents tuning deviation.
    """
    if freq < 65.0 or freq > 1500.0 or np.isnan(freq):
        return {
            "note": "—",
            "pitch_class": "—",
            "octave": 0,
            "midi": 0.0,
            "target_freq": 0.0,
            "cents_off": 0.0,
            "is_known_model": False,
            "tuning_status": "NONE"
        }

    # Standard formula: midi = 69 + 12 * log2(freq / 440)
    midi_float = 69.0 + 12.0 * np.log2(freq / 440.0)
    midi_round = int(round(midi_float))

    pitch_class = NOTE_NAMES[midi_round % 12]
    octave = (midi_round // 12) - 1
    note_name = f"{pitch_class}{octave}"

    target_freq = 440.0 * (2.0 ** ((midi_round - 69) / 12.0))
    cents_off = round(1200.0 * np.log2(freq / target_freq), 1)

    if abs(cents_off) <= 15:
        tuning_status = "IN_TUNE"
    elif cents_off > 15:
        tuning_status = "SHARP"
    else:
        tuning_status = "FLAT"

    return {
        "note": note_name,
        "pitch_class": pitch_class,
        "octave": octave,
        "midi": round(float(midi_float), 2),
        "target_freq": round(float(target_freq), 2),
        "cents_off": float(cents_off),
        "is_known_model": note_name in MODEL_NOTES,
        "tuning_status": tuning_status
    }
