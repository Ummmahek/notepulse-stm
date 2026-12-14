"""
NotePulse – build_fast_dsp.py
================================
Compiles the C DSP hotpath (backend/fast_dsp.c) into a shared library that
shared/fast_dsp.py loads at runtime via ctypes.

Usage:
    python build_fast_dsp.py

The project runs fully without the compiled library — shared/fast_dsp.py falls
back to vectorized NumPy — so this step is optional but recommended for the
lower-latency path.
"""

import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ROOT_DIR, "backend", "fast_dsp.c")


def build() -> int:
    if not os.path.exists(SOURCE):
        print(f"[error] Source not found: {SOURCE}")
        return 1

    if sys.platform == "win32":
        output = os.path.join(ROOT_DIR, "backend", "fast_dsp.dll")
        command = ["gcc", "-O3", "-Wall", "-Wextra", "-shared", "-fPIC", SOURCE, "-o", output]
    elif sys.platform == "darwin":
        output = os.path.join(ROOT_DIR, "backend", "fast_dsp.dylib")
        command = ["cc", "-O3", "-Wall", "-Wextra", "-dynamiclib", SOURCE, "-o", output]
    else:
        output = os.path.join(ROOT_DIR, "backend", "fast_dsp.so")
        command = ["cc", "-O3", "-Wall", "-Wextra", "-shared", "-fPIC", SOURCE, "-o", output]

    print("[build]", " ".join(command))
    try:
        result = subprocess.run(command, check=False)
    except FileNotFoundError:
        print("[error] No C compiler found. Install gcc (MinGW/CLang) or a build-essential toolchain.")
        return 1

    if result.returncode != 0:
        print(f"[error] Compilation failed with exit code {result.returncode}.")
        return result.returncode

    print(f"[ok] Built {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
