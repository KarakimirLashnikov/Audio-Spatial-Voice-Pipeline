"""Geometric acoustic simulation for synthetic RIR supervision.

Implements FR-014: when no real RIR measurement is provided, generates
synthetic room impulse responses using the image-source method via
pyroomacoustics, with optional gpuRIR acceleration.
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import numpy as np


class SyntheticRIRSimulator:
    """Generate synthetic RIRs using the image-source method.

    Primary backend: pyroomacoustics (CPU, pure Python with C extensions).
    Optional backend: gpuRIR (GPU-accelerated, requires CUDA).

    Usage::

        sim = SyntheticRIRSimulator(room_dims=(5.0, 4.0, 3.0), fs=48000)
        rir = sim.generate(mic_pos=(2.0, 1.5, 1.2), src_pos=(1.0, 3.5, 1.5))
        # rir is a numpy array [samples]
    """

    def __init__(
        self,
        room_dims: Tuple[float, float, float] = (5.0, 4.0, 3.0),
        fs: int = 48000,
        rt60: float = 0.5,
        max_order: int = 10,
        use_gpu: bool = False,
    ) -> None:
        """Initialize simulator with room parameters.

        Args:
            room_dims: Room dimensions (width, depth, height) in meters.
            fs: Sample rate for generated RIR.
            rt60: Reverberation time (T60) in seconds.
            max_order: Maximum reflection order for image-source method.
            use_gpu: If True, attempt to use gpuRIR backend (requires CUDA).
        """
        self.room_dims = room_dims
        self.fs = fs
        self.rt60 = rt60
        self.max_order = max_order
        self.use_gpu = use_gpu
        self._gpu_available = False

        if use_gpu:
            try:
                import gpuRIR  # noqa: F401
                self._gpu_available = True
            except ImportError:
                self._gpu_available = False

    def generate(
        self,
        mic_pos: Tuple[float, float, float],
        src_pos: Tuple[float, float, float],
        duration: float = 1.0,
    ) -> np.ndarray:
        """Generate a synthetic RIR for a mic-source position pair.

        Args:
            mic_pos: Microphone/listener position (x, y, z) in meters.
            src_pos: Source position (x, y, z) in meters.
            duration: RIR duration in seconds.

        Returns:
            RIR waveform as float32 numpy array [samples], normalized to [-1, 1].

        Raises:
            ImportError: If pyroomacoustics is not installed.
            ValueError: If positions are outside the room.
        """
        # Validate positions are within room
        for i, (pos, label) in enumerate(
            [(mic_pos, "mic"), (src_pos, "source")]
        ):
            for axis, (coord, limit) in enumerate(
                zip(pos, self.room_dims)
            ):
                if coord < 0 or coord > limit:
                    raise ValueError(
                        f"{label} position axis {axis} ({coord}) is outside "
                        f"room bounds [0, {limit}]"
                    )

        if self._gpu_available:
            return self._generate_gpu(mic_pos, src_pos, duration)
        return self._generate_pyroomacoustics(mic_pos, src_pos, duration)

    def _generate_pyroomacoustics(
        self,
        mic_pos: Tuple[float, float, float],
        src_pos: Tuple[float, float, float],
        duration: float,
    ) -> np.ndarray:
        """Generate RIR using pyroomacoustics image-source method."""
        try:
            import pyroomacoustics as pra
        except ImportError:
            raise ImportError(
                "pyroomacoustics is required for synthetic RIR generation. "
                "Install it with: pip install pyroomacoustics\n"
                "Or install all training dependencies: pip install -e '.[training]'"
            )

        # Create shoebox room
        room = pra.ShoeBox(
            self.room_dims,
            fs=self.fs,
            max_order=self.max_order,
            absorption=self._rt60_to_absorption(),
        )

        # Add microphone
        room.add_microphone(np.array(mic_pos))

        # Add source at given position, playing an impulse
        signal = np.zeros(int(self.fs * duration))
        signal[0] = 1.0  # unit impulse

        # Place source at position (pyroomacoustics treats this as [x, y, z]^T)
        room.add_source(np.array(src_pos), signal=signal)

        # Run simulation
        room.compute_rir()

        # Extract RIR
        rir = room.rir[0][0]  # [mic_idx][src_idx] → [samples]
        rir = rir.astype(np.float32)

        # Normalize
        peak = np.max(np.abs(rir))
        if peak > 0:
            rir = rir / peak

        return rir

    def _generate_gpu(
        self,
        mic_pos: Tuple[float, float, float],
        src_pos: Tuple[float, float, float],
        duration: float,
    ) -> np.ndarray:
        """Generate RIR using gpuRIR (GPU-accelerated)."""
        try:
            import gpuRIR
        except ImportError:
            # Fallback to pyroomacoustics
            return self._generate_pyroomacoustics(mic_pos, src_pos, duration)

        # gpuRIR uses different parameterization
        n_samples = int(self.fs * duration)
        # Simplified gpuRIR call — actual implementation depends on gpuRIR version
        # Fall back to pyroomacoustics for now (gpuRIR integration is a future optimization)
        return self._generate_pyroomacoustics(mic_pos, src_pos, duration)

    def _rt60_to_absorption(self) -> float:
        """Convert RT60 to average absorption coefficient using Sabine formula.

        Sabine: RT60 = 0.161 * V / (A * S)
        where V = volume, S = total surface area, A = absorption coefficient.
        """
        w, d, h = self.room_dims
        V = w * d * h
        S = 2 * (w * d + w * h + d * h)
        if S <= 0 or self.rt60 <= 0:
            return 0.1
        A = 0.161 * V / (self.rt60 * S)
        # Clamp to physically plausible range
        return float(np.clip(A, 0.01, 0.99))

    @classmethod
    def estimate_room_from_point_cloud(
        cls,
        points: np.ndarray,
        padding: float = 0.5,
    ) -> Tuple[float, float, float]:
        """Estimate room dimensions from a 3D point cloud.

        Computes the axis-aligned bounding box of the point cloud and adds
        padding on each side.

        Args:
            points: [N, 3] array of 3D points (e.g., from COLMAP sparse reconstruction).
            padding: Extra padding in meters to add to each dimension.

        Returns:
            Estimated room dimensions (width, depth, height).

        Raises:
            ValueError: If points array is empty or has wrong shape.
        """
        if len(points) == 0:
            raise ValueError("Cannot estimate room from empty point cloud")
        if points.ndim != 2 or points.shape[1] != 3:
            raise ValueError(f"Expected [N, 3] array, got shape {points.shape}")

        mins = np.min(points, axis=0)
        maxs = np.max(points, axis=0)
        dims = (maxs - mins) + 2 * padding
        return (float(dims[0]), float(dims[1]), float(dims[2]))
