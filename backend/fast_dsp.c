/*
 * NotePulse - fast_dsp.c
 * High-performance C-accelerated DSP hotpath routines for real-time audio analysis.
 * Compile: gcc -O3 -shared -fPIC fast_dsp.c -o fast_dsp.dll
 */

#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

/* Compute RMS and DC offset in a single SIMD-friendly loop */
EXPORT void fast_rms_and_dc(const float* __restrict__ audio, int n, float* out_rms, float* out_mean) {
    if (n <= 0) {
        *out_rms = 0.0f;
        *out_mean = 0.0f;
        return;
    }
    double sum = 0.0;
    double sum_sq = 0.0;
    for (int i = 0; i < n; i++) {
        float val = audio[i];
        sum += val;
        sum_sq += (double)val * val;
    }
    *out_mean = (float)(sum / n);
    *out_rms = (float)sqrt(sum_sq / n);
}

/* Fast parabolic peak interpolation on normalized autocorrelation / FFT magnitude array */
EXPORT void fast_parabolic_interpolate(
    const float* __restrict__ r_norm,
    int n,
    int min_lag,
    int max_lag,
    float fs,
    float* out_freq,
    float* out_confidence
) {
    if (min_lag >= max_lag || max_lag >= n - 1) {
        *out_freq = 0.0f;
        *out_confidence = 0.0f;
        return;
    }

    /* 1. Find primary peak */
    int peak_lag = min_lag;
    float peak_val = r_norm[min_lag];
    for (int i = min_lag + 1; i < max_lag; i++) {
        if (r_norm[i] > peak_val) {
            peak_val = r_norm[i];
            peak_lag = i;
        }
    }

    /* 2. Octave error prevention: check 2nd and 3rd sub-harmonics */
    int divisors[2] = {2, 3};
    for (int d = 0; d < 2; d++) {
        int sub_lag = (int)((float)peak_lag / divisors[d] + 0.5f);
        if (sub_lag >= min_lag) {
            int w_start = sub_lag - 3 >= min_lag ? sub_lag - 3 : min_lag;
            int w_end = sub_lag + 4 <= max_lag ? sub_lag + 4 : max_lag;
            
            float sub_max = -1.0f;
            int sub_best_lag = w_start;
            for (int j = w_start; j < w_end; j++) {
                if (r_norm[j] > sub_max) {
                    sub_max = r_norm[j];
                    sub_best_lag = j;
                }
            }

            if (sub_max > 0.75f * peak_val) {
                peak_lag = sub_best_lag;
                peak_val = sub_max;
                break;
            }
        }
    }

    /* 3. Parabolic peak fitting */
    float a = r_norm[peak_lag - 1];
    float b = r_norm[peak_lag];
    float c = r_norm[peak_lag + 1];
    float denom = a - 2.0f * b + c;
    float delta = 0.0f;
    if (fabsf(denom) > 1e-12f) {
        delta = 0.5f * (a - c) / denom;
    }

    float true_lag = (float)peak_lag + delta;
    *out_freq = (true_lag > 0.0f) ? (fs / true_lag) : 0.0f;
    
    /* Clamp confidence */
    float conf = peak_val;
    if (conf < 0.0f) conf = 0.0f;
    if (conf > 0.99f) conf = 0.99f;
    *out_confidence = conf;
}

/* Fast downsample & dynamic visual gain for frontend oscilloscope */
EXPORT int fast_downsample_waveform(
    const float* __restrict__ audio,
    int in_len,
    float* __restrict__ out_wave,
    int target_len
) {
    if (in_len <= 0 || target_len <= 0) return 0;

    float peak = 0.0f;
    for (int i = 0; i < in_len; i++) {
        float abs_v = fabsf(audio[i]);
        if (abs_v > peak) peak = abs_v;
    }

    float gain = 1.0f;
    if (peak > 0.0003f) {
        gain = 0.7f / peak;
        if (gain > 40.0f) gain = 40.0f;
    }

    int step = in_len / target_len;
    if (step < 1) step = 1;

    int written = 0;
    for (int i = 0; i < in_len && written < target_len; i += step) {
        out_wave[written++] = (float)(round((double)(audio[i] * gain) * 1000.0) / 1000.0);
    }
    return written;
}
