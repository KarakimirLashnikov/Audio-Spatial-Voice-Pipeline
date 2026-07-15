"""Training progress logging via JSON Lines + stderr summaries.

Implements FR-011: structured JSONL records written to disk,
with human-readable summary lines echoed to stderr.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from audio_pipeline.training import utc_now


class TrainingLogger:
    """Writes structured JSON Lines training progress + stderr summaries.

    Each log entry is one JSON object per line in a .jsonl file,
    making it append-safe (survives crashes) and tail-friendly.

    Usage::

        logger = TrainingLogger(output_dir / "training_log.jsonl")
        logger.log(iteration=100, loss=0.05, psnr=28.3, gpu_memory_mb=4500.0)
    """

    def __init__(self, log_path: str | Path) -> None:
        """Initialize logger.

        Args:
            log_path: Path to the .jsonl log file. Parent directories
                      are created automatically.
        """
        self._path = Path(log_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._start_time: float | None = None
        self._file = None

    def _open(self) -> None:
        if self._file is None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._file = open(str(self._path), "a", encoding="utf-8")

    def start(self) -> None:
        """Record training start time."""
        self._start_time = time.time()
        self._open()
        start_entry = {
            "event": "training_started",
            "timestamp": utc_now(),
        }
        self._file.write(json.dumps(start_entry, ensure_ascii=False) + "\n")
        self._file.flush()

    def log(
        self,
        iteration: int,
        loss: float,
        psnr: float | None = None,
        gpu_memory_mb: float = 0.0,
    ) -> None:
        """Write a single training progress record.

        Args:
            iteration: Current training iteration.
            loss: Current loss value (must be finite).
            psnr: PSNR metric for visual training (None for audio-only).
            gpu_memory_mb: Current GPU memory usage in MB.
        """
        self._open()
        elapsed = time.time() - self._start_time if self._start_time else 0.0

        entry: dict[str, Any] = {
            "iteration": iteration,
            "loss": float(loss),
            "psnr": float(psnr) if psnr is not None else None,
            "elapsed_seconds": round(elapsed, 2),
            "gpu_memory_mb": round(float(gpu_memory_mb), 1),
            "timestamp": utc_now(),
        }

        # Write JSONL record
        self._file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._file.flush()

        # Echo human-readable summary to stderr
        psnr_str = f"  PSNR={psnr:.2f} dB" if psnr is not None else ""
        print(
            f"[iter {iteration:>6d}]  loss={loss:.6f}{psnr_str}  "
            f"GPU={gpu_memory_mb:.0f} MB  elapsed={elapsed:.0f}s",
            file=sys.stderr,
        )

    def close(self) -> None:
        """Close the log file."""
        if self._file is not None:
            end_entry = {
                "event": "training_ended",
                "timestamp": utc_now(),
            }
            try:
                self._file.write(json.dumps(end_entry, ensure_ascii=False) + "\n")
                self._file.flush()
            except Exception:
                pass
            self._file.close()
            self._file = None

    @property
    def path(self) -> Path:
        return self._path
