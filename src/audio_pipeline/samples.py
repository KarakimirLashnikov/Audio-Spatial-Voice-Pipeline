"""Synthetic verification sample generation."""

from __future__ import annotations

from pathlib import Path
import math
import wave

import numpy as np

SAMPLE_RATE = 16_000


def write_wav(path: str | Path, data: np.ndarray, sample_rate: int = SAMPLE_RATE, channels: int = 1) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    array = np.asarray(data, dtype=np.float32)
    if channels > 1 and array.ndim == 1:
        array = np.tile(array[:, None], (1, channels))
    clipped = np.clip(array, -1.0, 1.0)
    pcm = (clipped * 32767).astype("<i2")
    with wave.open(str(output), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return output


def generate_default_samples(output_dir: str | Path) -> tuple[Path, Path]:
    base = Path(output_dir)
    base.mkdir(parents=True, exist_ok=True)
    t = np.linspace(0, 1.0, SAMPLE_RATE, endpoint=False)
    voice = 0.25 * np.sin(2 * math.pi * 220 * t)
    noise = 0.03 * np.sin(2 * math.pi * 1800 * t)
    source = write_wav(base / "sample_noisy_mono.wav", voice + noise, SAMPLE_RATE, channels=1)
    reference = write_wav(base / "sample_target_reference.wav", voice, SAMPLE_RATE, channels=1)
    return source, reference
