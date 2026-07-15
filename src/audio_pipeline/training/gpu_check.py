"""GPU detection and VRAM verification for NeRAF training.

Implements FR-001 through FR-004: GPU detection, VRAM checking,
and mandatory GPU enforcement with clear error messages.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, asdict
from typing import Any


@dataclass(slots=True)
class GPUInfo:
    """Detected GPU hardware information."""

    cuda_available: bool
    gpu_name: str
    vram_total_gb: float
    vram_free_gb: float
    cuda_version: str
    pytorch_cuda_version: str
    meets_requirement: bool
    min_vram_gb: float
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GPURuntimeError(RuntimeError):
    """Raised when GPU requirements are not met.

    The error message is designed to be user-facing — it explains
    what was detected vs. what is required and exits immediately.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def detect_gpu(min_vram_gb: float = 8.0) -> GPUInfo:
    """Detect CUDA-capable GPU hardware and check VRAM.

    Performs a one-shot detection of the first CUDA device (index 0)
    and verifies that total VRAM meets the minimum requirement.

    Args:
        min_vram_gb: Minimum required VRAM in GB. Default 8.0.

    Returns:
        GPUInfo with detection results and pass/fail status.
    """
    try:
        import torch
    except ImportError:
        return GPUInfo(
            cuda_available=False,
            gpu_name="",
            vram_total_gb=0.0,
            vram_free_gb=0.0,
            cuda_version="",
            pytorch_cuda_version="",
            meets_requirement=False,
            min_vram_gb=min_vram_gb,
            error_message="PyTorch is not installed. Install PyTorch with CUDA support.",
        )

    cuda_available = torch.cuda.is_available()
    if not cuda_available:
        return GPUInfo(
            cuda_available=False,
            gpu_name="",
            vram_total_gb=0.0,
            vram_free_gb=0.0,
            cuda_version="",
            pytorch_cuda_version=torch.version.cuda or "",
            meets_requirement=False,
            min_vram_gb=min_vram_gb,
            error_message="No CUDA-capable GPU detected. NeRAF training requires an NVIDIA GPU with CUDA support.",
        )

    gpu_name = torch.cuda.get_device_name(0)
    device_props = torch.cuda.get_device_properties(0)
    vram_total_bytes = device_props.total_mem
    vram_total_gb = vram_total_bytes / (1024 ** 3)

    # Free VRAM at detection time
    try:
        vram_free_bytes = (
            vram_total_bytes
            - torch.cuda.memory_allocated(0)
            - torch.cuda.memory_reserved(0)
        )
        vram_free_gb = vram_free_bytes / (1024 ** 3)
    except Exception:
        vram_free_gb = 0.0

    cuda_version = torch.version.cuda or ""
    pytorch_cuda_version = torch.version.cuda or ""

    meets = vram_total_gb >= min_vram_gb
    error_msg = None
    if not meets:
        error_msg = (
            f"Insufficient GPU VRAM: detected {vram_total_gb:.1f} GB, "
            f"requires {min_vram_gb:.1f} GB. "
            "NeRAF training needs at least 8 GB VRAM; 16 GB recommended."
        )

    return GPUInfo(
        cuda_available=True,
        gpu_name=gpu_name,
        vram_total_gb=round(vram_total_gb, 1),
        vram_free_gb=round(vram_free_gb, 1),
        cuda_version=cuda_version,
        pytorch_cuda_version=pytorch_cuda_version,
        meets_requirement=meets,
        min_vram_gb=min_vram_gb,
        error_message=error_msg,
    )


def enforce_gpu(min_vram_gb: float = 8.0) -> GPUInfo:
    """Detect GPU and enforce requirements — exits on failure.

    This is the single entry point called at training startup.
    If GPU requirements are not met, it prints a clear error
    message to stderr and exits with exit code 1.

    Args:
        min_vram_gb: Minimum required VRAM in GB.

    Returns:
        GPUInfo if requirements are met.

    Raises:
        GPURuntimeError: Always raised when GPU requirements fail.
        The caller should NOT catch this — it should propagate to
        the CLI layer which calls sys.exit(1).
    """
    info = detect_gpu(min_vram_gb=min_vram_gb)

    # Log GPU info for diagnostics (FR-004)
    print(
        f"[GPU] {info.gpu_name} | "
        f"VRAM: {info.vram_total_gb:.1f} GB total, {info.vram_free_gb:.1f} GB free | "
        f"CUDA: {info.cuda_version}",
        file=sys.stderr,
    )

    if not info.cuda_available:
        msg = (
            "ERROR: CUDA-capable GPU required for NeRAF training.\n"
            f"Detected: No CUDA GPU available.\n"
            "Action: Run on a machine with an NVIDIA GPU and CUDA toolkit installed."
        )
        print(msg, file=sys.stderr)
        raise GPURuntimeError(msg)

    if not info.meets_requirement:
        msg = (
            f"ERROR: Insufficient GPU VRAM for NeRAF training.\n"
            f"Required: {min_vram_gb:.1f} GB VRAM\n"
            f"Detected: {info.vram_total_gb:.1f} GB VRAM ({info.gpu_name})\n"
            "Action: Use a GPU with at least 8 GB VRAM (16 GB recommended)."
        )
        print(msg, file=sys.stderr)
        raise GPURuntimeError(msg)

    return info
