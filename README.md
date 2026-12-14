<div align="center">

# 🎵 NOTE PULSE
### Real-Time Edge AI Musical Note & Vocal Pitch Intelligence

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![STMicroelectronics](https://img.shields.io/badge/Hardware-SensorTile.box_PRO-03234C?style=for-the-badge&logo=stmicroelectronics&logoColor=white)](https://www.st.com/en/evaluation-tools/steval-mkboxpro.html)
[![Scikit-Learn](https://img.shields.io/badge/ML-Scikit--Learn_SVM-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)](https://scikit-learn.org)
[![WebSocket](https://img.shields.io/badge/Telemetry-WebSocket_AsyncIO-010101?style=for-the-badge&logo=socketdotio&logoColor=white)](https://websockets.readthedocs.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

<br/>

> **"A tiny MEMS microphone. A live acoustic signal. An AI ear."**

*A cyber-futuristic, dual-engine pitch and musical note monitoring system streaming live high-fidelity audio from the STMicroelectronics SensorTile.box PRO over USB, classifying musical notes with machine learning, tracking vocal pitch contours with sub-Hertz precision, and rendering telemetry at a measured median pipeline latency of 22–45 ms depending on host load.*

<br/>

[Key Highlights](#-key-highlights) •
[Architecture](#-system-architecture) •
[Measured Performance](#-measured-performance) •
[Interactive Dashboard](#-cyber-futuristic-dashboard) •
[Hardware Specs](#-hardware--sensor-specs) •
[Quickstart](#-quickstart-guide) •
[Configuration](#-tunable-parameters)

---

</div>

<br/>

## ⚡ What Makes NotePulse Interesting?

Most musical tuners and pitch detectors rely solely on simplistic zero-crossing algorithms or rudimentary autocorrelation that easily stumble on complex vocal harmonics, background noise, or room reverb. On the other end of the spectrum, deep learning audio models are often too heavy to stream seamlessly with edge microcontrollers.

**NotePulse bridges physical edge acoustic sensing directly to a real-time dual-engine AI pipeline:**

1. **Dual-Engine Detection (Physics + Machine Learning)**:
   - **Engine 1 (128-D Feature SVM Classifier)**: Trained directly on real MEMS microphone acoustic recordings (`C4`, `C5`, `F5`) through STFT spectral envelopes, harmonic ratios, and chroma profiles, achieving **95.5% validation accuracy**.
   - **Engine 2 (Sub-Hertz Fundamental Frequency Tracker)**: FFT-based normalized autocorrelation with octave-error prevention and parabolic peak interpolation, locking onto vocal fundamentals across **C2 to D6** with real-time **cents-deviation tuning** (±50 cents accuracy).
   - **Reconciliation Engine**: Dynamically reconciles ML class probabilities with physical acoustic fundamentals to eliminate octave jumping and false positives.

2. **Ultra-Low Latency Pipeline**:
   - Streams 48 kHz uncompressed int16 audio from the hardware MEMS microphone over USB via ST's **HSDLink v2 / PnPL** protocol.
   - Pushes into a preallocated ring buffer, performs polyphase resampling (48 kHz → 44.1 kHz), and executes feature extraction & inference with a **measured median latency of 22–45 ms** (p99 31–73 ms) over a 500 ms analysis window with a 250 ms hop. See [Measured Performance](#-measured-performance).

3. **C-Accelerated DSP Hotpath (Optional)**:
   - The RMS/DC measurement, parabolic peak interpolation, and waveform decimation routines are implemented in C and compiled at **-O3**, loaded through `ctypes` at runtime.
   - The Python project runs unchanged without the compiled library — `shared/fast_dsp.py` transparently falls back to vectorized NumPy. Rebuild with `python build_fast_dsp.py`.

4. **Three Versatile Operational Modes**:
   - 🔌 **SensorTile USB Mode**: Streams directly from the STMicroelectronics SensorTile.box PRO board.
   - 🎙️ **PC Microphone Mode**: Capture directly from your computer or headset microphone with zero hardware needed!
   - 🧪 **Mock Simulation Mode**: Generates realistic musical sweeps with synthetic vocal vibrato for testing UI and telemetry pipelines offline.

5. **Complete Song & Vocal Performance Analytics**:
   - Sing, hum, or play an instrument, and hit the **"Complete Song & Summary"** button to review your session pitch accuracy, note distribution, in-tune percentage, and longest note hold duration.

---

## 🏛 System Architecture

```mermaid
flowchart TD
    subgraph Audio_Source ["Acoustic Input Layer"]
        A1["SensorTile.box PRO\n(MP23DB01HP MEMS @ 48 kHz)"] -- "USB / HSDLink v2" --> B["Python Backend"]
        A2["PC / Headset Microphone"] -- "Web Audio API" --> B
        A3["Mock Signal Generator\n(Synthetic Vibrato & Scale)"] --> B
    end

    subgraph Backend_Pipeline ["Real-Time Processing Pipeline"]
        B --> C["Thread-Safe Preallocated Ring Buffer\n(0.5s Analysis Window, 0.25s Hop)"]
        C --> D["Noise Gate & RMS Energy Detector"]
        D -- "Signal > MIN_RMS" --> E["Polyphase Resampling\n(48 kHz → 44.1 kHz)"]
        D -- "Silent" --> S["Emit SILENCE Telemetry"]
        E --> F["Dynamic Digital AGC\n(Automatic Gain Control)"]
        
        F --> G1["Engine 1: 128-D Feature Extraction\n(STFT, Chroma, Harmonic Ratios)"]
        F --> G2["Engine 2: Sub-Hertz Pitch Estimator\n(FFT Autocorrelation + Parabolic Peak Fit)"]
        
        G1 --> H1["Scikit-Learn SVM Model\n(StandardScaler + SVC Pipeline)"]
        G2 --> H2["Cents Deviation & MIDI Mapper"]
        
        H1 --> I["Confidence & Arbitration Engine"]
        H2 --> I
    end

    subgraph Telemetry_UI ["Presentation Layer (Measured Telemetry)"]
        I --> J["AsyncIO WebSocket Server\n(ws://localhost:8765)"]
        J --> K["Cyber-Futuristic Dashboard"]
        K --> K1["Hero Note Glyph & Glow"]
        K --> K2["Vocal Pitch Contour & Target Roll"]
        K --> K3["MEMS Oscilloscope Waveform"]
        K --> K4["Confidence Ring & Class Probabilities"]
        K --> K5["Cents Tuning Meter (Flat / Sharp)"]
        K --> K6["Session Analytics & Performance Modal"]
    end
```

---

## ⚡ Measured Performance

Every number below is produced by `benchmark_pipeline.py`, which you can run yourself:

```powershell
python build_fast_dsp.py     # optional: compile the C hotpath at -O3
python benchmark_pipeline.py
```

### End-to-end pipeline latency

Each frame runs the full real-time path: ring-buffer fetch → RMS gate → polyphase resampling (48 kHz → 44.1 kHz) → AGC → 128-D feature extraction → dual-engine prediction (SVM + pitch tracker) → waveform decimation. Measured on Windows 11 / Python 3.13 / NumPy 2.2.4 / SciPy 1.15.3 / scikit-learn 1.6.1 with 500–1500 frames per run. Reported as the range observed across repeated runs because results depend on host load:

| Metric | Value |
| :--- | :--- |
| **Median (p50) latency** | **22.3–44.6 ms** |
| Mean latency | 22.6–45.6 ms |
| p90 latency | 27.1–50.4 ms |
| p95 latency | 28.3–53.2 ms |
| p99 latency | 31.5–73.0 ms |
| Analysis window / hop | 500 ms / 250 ms |

These are backend compute times on synthetic tone input, excluding USB transfer and browser render time. All measured p99 values remained below the 250 ms hop budget.

### C hotpath vs. NumPy

| Routine | Python/NumPy | C (-O3) | Speedup |
| :--- | --- | --- | --- |
| Parabolic peak interpolation | 12.9 µs/call | 6.5 µs/call | **2.0x** |
| RMS + DC offset | 52.8 µs/call | 36.5 µs/call | **1.4x** |

The C and Python implementations were verified to produce identical pitch estimates (within 0.0001 Hz) across test tones from 110 Hz to 880 Hz, and identical RMS, DC, and waveform-decimation values.

### Ring buffer throughput

Replacing the `collections.deque` buffer with a preallocated NumPy ring buffer:

| Metric | Value |
| :--- | :--- |
| Throughput | 183–237 million samples/sec (across 3 runs) |
| Speedup vs. `deque` | 251–309x |

---

## 🎛 Cyber-Futuristic Dashboard

The NotePulse dashboard is designed with a dark sci-fi aesthetic inspired by avionics displays and modular synthesizers:

- **Hero Note Display**: Large geometric note glyph with adaptive ambient backglow (emerald for in-tune, cyan for active, amber for tuning corrections).
- **Pitch Contour & Target Roll**: Real-time canvas rendering continuous pitch trajectories plotted alongside standard musical target lanes (C4, C5, F5, etc.).
- **Digital Oscilloscope**: Live audio wave visualizer showing instantaneous MEMS microphone voltage fluctuations with dynamic visual scaling.
- **AI Confidence Gauge & Probabilities**: Animated SVG circular confidence meter paired with real-time class probability breakdown bars.
- **Tuning Precision Meter**: Real-time cents calculation ($cents = 1200 \times \log_2(f / f_{target})$) indicating whether the performer is pitch-perfect, flat, or sharp.
- **Live Event Stream**: Interactive telemetry table recording timestamped note detections, frequencies, deviations, and latencies.

---

## 🔬 Hardware & Sensor Specs

| Specification | ST SensorTile.box PRO (`STEVAL-MKBOXPRO`) |
| :--- | :--- |
| **Microphone IC** | ST MP23DB01HP (High-Performance Digital MEMS) |
| **Sampling Frequency (ODR)** | 48,000 Hz |
| **Bit Depth & Format** | 16-bit signed PCM (int16), Mono |
| **Acoustic Overload Point** | 135 dBSPL |
| **Signal-to-Noise Ratio (SNR)** | 65 dB |
| **Protocol / Interface** | USB High-Speed Datalog v2 (HSDLink) / PnPL |
| **Timestamp Decoupling** | Automatic 8-byte sub-frame timestamp extraction |

---

## 📂 Project Structure

```
notepulse/
├── backend/
│   ├── realtime_sensor.py    # ST SensorTile HSDLink streaming & DataReader thread
│   ├── audio_processor.py    # Resampling, 128-D feature extraction & inference loop
│   ├── model_service.py      # Dual-engine reconciliation & SVM prediction service
│   ├── server.py             # Asyncio WebSocket server & client manager
│   ├── fast_dsp.c             # C DSP hotpath (compiled at -O3, loaded via ctypes)
│   └── __init__.py
├── frontend/
│   ├── index.html            # Main dashboard markup & modal views
│   ├── style.css             # Cyberpunk dark mode design system & animations
│   └── app.js                # WebSocket client, pitch canvas & analytics engine
├── models/
│   ├── note_classifier.joblib # Serialized scikit-learn SVM model (95.5% val acc)
│   └── train_note_classifier.py # 128-D feature extraction & model training script
├── raspberry_pi/
│   ├── pi_client.py          # WebSocket client, terminal HUD & GPIO LED/OLED controller
│   ├── requirements.txt      # Raspberry Pi dependencies
│   └── README.md             # Pi wiring diagrams & hardware setup guide
├── shared/
│   ├── config.py             # Global tunable thresholds & server ports
│   ├── note_utils.py         # Sub-Hertz pitch detection & frequency-to-cents math
│   ├── fast_dsp.py           # ctypes wrapper for the C hotpath (NumPy fallback)
│   └── __init__.py
├── requirements.txt          # Python library dependencies
├── benchmark_pipeline.py     # Latency, jitter & throughput benchmark suite
├── build_fast_dsp.py        # Compiles backend/fast_dsp.c at -O3 (optional)
├── .gitignore                # Git ignore rules for caches and environments
└── README.md                 # Project documentation
```

---

## 🚀 Quickstart Guide

### 1. Clone the Repository
```bash
git clone https://github.com/Ummmahek/notepulse-stm.git
cd notepulse-stm
```

### 2. Set Up Python Environment
Create and activate a virtual environment:
```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

Install the dependencies:
```powershell
pip install -r requirements.txt
```

---

### 3. Run the Backend

Choose whichever mode matches your current setup:

#### Option A: Mock Simulation (No Hardware Needed)
> Ideal for testing the dashboard, pitch contour canvas, and animations immediately.
```powershell
python backend/server.py --mock
```

#### Option B: Real ST SensorTile.box PRO Hardware
1. Connect the **SensorTile.box PRO** to your computer via USB.
2. Ensure the ST DATALOG GUI is **closed** (to prevent USB port conflicts).
3. Start the backend:
```powershell
python backend/server.py --real
```

*(Optional: Set the `ST_SDK_ROOT` environment variable if your ST DataLog SDK is in a custom folder)*:
```powershell
$env:ST_SDK_ROOT="C:\path\to\your\stdatalog-pysdk"
python backend/server.py --real
```

---

### 4. Launch the Dashboard

Simply open `frontend/index.html` in your favorite modern browser:

```powershell
# Using Python's built-in HTTP server:
python -m http.server 3000 --directory frontend
```
Navigate to **`http://localhost:3000`** and click **`▶ START MONITORING`**!

---

## ⚙️ Tunable Parameters

All core thresholds, audio sample rates, and analysis parameters can be customized in `shared/config.py`:

| Parameter | Default | Description |
| :--- | :--- | :--- |
| `CONFIDENCE_THRESHOLD` | `0.55` | Confidence cutoff below which unknown sounds are labeled as unclassified |
| `WINDOW_SECONDS` | `0.50` | Length of audio analysis slice (seconds) |
| `STEP_SECONDS` | `0.25` | Interval between consecutive AI predictions (hop size) |
| `MIN_RMS` | `0.00025` | Signal energy threshold below which frames are flagged as silence |
| `SENSOR_SAMPLE_RATE` | `48000` | Native sample rate delivered by SensorTile MEMS microphone (Hz) |
| `MODEL_SAMPLE_RATE` | `44100` | Sample rate expected by the ML feature extraction pipeline (Hz) |
| `SERVER_PORT` | `8765` | WebSocket listening port |

---

## 🧠 Machine Learning Details

- **Input Dimension**: 128 acoustic features per window.
- **Extracted Features**:
  - Short-Time Fourier Transform (STFT) spectral distribution across 64 bins.
  - Multi-order harmonic ratios ($f_0$, $2f_0$, $3f_0$, $4f_0$).
  - Spectral roll-off, spectral centroid, spectral flux, and RMS energy.
  - 12-dimensional chroma vector tracking pitch class energy.
- **Classifier**: Support Vector Machine (`SVC(kernel='rbf', probability=True)`) with prior `StandardScaler` normalization.
- **Classes**: `C4` (~261.6 Hz), `C5` (~523.3 Hz), `F5` (~698.5 Hz) specialized classification, coupled with continuous arbitrary-pitch chromatic tracking ($C_3$–$C_6$).

---

## 📜 License & Attribution

- Built with ❤️ for acoustic intelligence and edge AI exploration.
- Sensor interface utilizes the STMicroelectronics High Speed Datalog protocol (`stdatalog-pysdk`).
- Distributed under the [MIT License](LICENSE).
