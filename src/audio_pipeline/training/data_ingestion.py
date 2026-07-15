"""Data ingestion — COLMAP SfM runner and video frame extraction.

Implements FR-005, FR-006: image/video input → COLMAP SfM or frame extraction,
with COLMAP pre-flight PATH check before any GPU computation.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class ColmapNotFoundError(RuntimeError):
    """Raised when COLMAP executable is not found on PATH."""

    def __init__(self) -> None:
        super().__init__(
            "COLMAP not found on PATH. "
            "COLMAP is required for Structure-from-Motion reconstruction.\n"
            "Installation instructions:\n"
            "  - Linux (apt):     sudo apt install colmap\n"
            "  - macOS (brew):    brew install colmap\n"
            "  - Windows:         Download from https://colmap.github.io/\n"
            "  - From source:     https://colmap.github.io/install.html"
        )


class ColmapExecutionError(RuntimeError):
    """Raised when COLMAP execution fails mid-process (not pre-flight)."""

    def __init__(self, stage: str, detail: str) -> None:
        msg = f"COLMAP {stage} failed: {detail}"
        super().__init__(msg)


def check_colmap_available() -> str:
    """Verify COLMAP executable is on PATH.

    Runs before any GPU computation (FR-006 pre-flight check).

    Returns:
        Path to the COLMAP executable.

    Raises:
        ColmapNotFoundError: If COLMAP is not on PATH.
    """
    colmap_path = shutil.which("colmap")
    if colmap_path is None:
        raise ColmapNotFoundError()
    return colmap_path


def _run_colmap_stage(args: list[str], stage: str) -> str:
    """Run a COLMAP stage and capture output.

    Args:
        args: Command-line arguments to pass to COLMAP.
        stage: Human-readable stage name for error messages.

    Returns:
        stdout output as string.

    Raises:
        ColmapExecutionError: If the subprocess fails.
    """
    try:
        result = subprocess.run(
            ["colmap", *args],
            capture_output=True,
            text=True,
            timeout=600,  # 10 minutes per stage
        )
    except subprocess.TimeoutExpired:
        raise ColmapExecutionError(stage, "timeout (exceeded 10 minutes)")
    if result.returncode != 0:
        raise ColmapExecutionError(
            stage,
            result.stderr.strip() or f"exit code {result.returncode}",
        )
    return result.stdout


def run_colmap_sfm(
    input_path: str | Path,
    output_dir: str | Path,
    quality: str = "high",
) -> Path:
    """Run COLMAP Structure-from-Motion pipeline.

    Steps: feature_extractor → exhaustive_matcher → mapper

    Args:
        input_path: Directory of images OR path to a video file.
        output_dir: Output directory for COLMAP reconstruction.
        quality: COLMAP quality preset ("low", "medium", "high").

    Returns:
        Path to the sparse reconstruction directory (contains cameras.bin,
        images.bin, points3D.bin).

    Raises:
        ColmapNotFoundError: If COLMAP is not on PATH.
        ColmapExecutionError: If any COLMAP stage fails.
        FileNotFoundError: If input_path does not exist.
    """
    # Pre-flight check before any computation (FR-006)
    check_colmap_available()

    input_p = Path(input_path)
    if not input_p.exists():
        raise FileNotFoundError(f"Input path does not exist: {input_p}")

    # If input is a video file, extract frames first
    if input_p.is_file() and input_p.suffix.lower() in (".mp4", ".mov", ".avi", ".mkv"):
        images_dir = Path(output_dir) / "extracted_frames"
        extract_frames_from_video(input_p, images_dir)
        input_p = images_dir
    elif input_p.is_file():
        raise ValueError(
            f"Input must be a directory of images or a video file. "
            f"Got file with unsupported extension: {input_p.suffix}"
        )

    output = Path(output_dir)
    database_path = output / "database.db"
    sparse_path = output / "sparse"

    sparse_path.mkdir(parents=True, exist_ok=True)

    # Stage 1: Feature extraction
    _run_colmap_stage(
        [
            "feature_extractor",
            "--database_path", str(database_path),
            "--image_path", str(input_p),
            "--SiftExtraction.quality", quality,
        ],
        stage="feature extraction",
    )

    # Stage 2: Exhaustive matching
    _run_colmap_stage(
        [
            "exhaustive_matcher",
            "--database_path", str(database_path),
        ],
        stage="feature matching",
    )

    # Stage 3: Sparse mapper
    _run_colmap_stage(
        [
            "mapper",
            "--database_path", str(database_path),
            "--image_path", str(input_p),
            "--output_path", str(sparse_path),
        ],
        stage="sparse mapping",
    )

    # Verify output files exist
    for expected in ("cameras.bin", "images.bin", "points3D.bin"):
        expected_path = sparse_path / "0" / expected
        if not expected_path.exists():
            # Some COLMAP versions write directly to sparse_path
            alt = sparse_path / expected
            if not alt.exists():
                raise ColmapExecutionError(
                    "mapper",
                    f"expected output file not found: {expected}. "
                    "COLMAP may have failed silently or produced no reconstruction.",
                )

    # Find the actual reconstruction subdirectory
    recon_dir = sparse_path / "0"
    if not recon_dir.exists():
        # Try to find any subdirectory with reconstruction output
        subdirs = [d for d in sparse_path.iterdir() if d.is_dir()]
        if subdirs:
            recon_dir = subdirs[0]
        else:
            recon_dir = sparse_path

    return recon_dir


def extract_frames_from_video(
    video_path: str | Path,
    output_dir: str | Path,
    fps: float | None = None,
) -> Path:
    """Extract frames from a video file using OpenCV.

    FR-005: Accepts video files as scene input, extracting frames
    for COLMAP processing.

    Args:
        video_path: Path to the video file (MP4/MOV/AVI/MKV).
        output_dir: Directory to write extracted frame images.
        fps: Frames per second to extract. If None, extracts all frames
             (may produce very many images — use with caution).

    Returns:
        Path to the output directory containing extracted frames.

    Raises:
        ImportError: If OpenCV (cv2) is not installed, with installation
                     instructions.
    """
    try:
        import cv2
    except ImportError:
        raise ImportError(
            "OpenCV (cv2) is required for video frame extraction. "
            "Install it with: pip install opencv-python\n"
            "Or install all training dependencies: pip install -e '.[training]'"
        )

    video_p = Path(video_path)
    if not video_p.exists():
        raise FileNotFoundError(f"Video file not found: {video_p}")

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_p))
    if not cap.isOpened():
        raise ValueError(f"Cannot open video file: {video_p}")

    video_fps = cap.get(cv2.CAP_PROP_FPS)
    extract_fps = fps if fps is not None else video_fps
    frame_interval = max(1, int(video_fps / extract_fps)) if extract_fps > 0 else 1

    frame_count = 0
    saved_count = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_count % frame_interval == 0:
            frame_path = output / f"frame_{saved_count:06d}.jpg"
            cv2.imwrite(str(frame_path), frame)
            saved_count += 1
        frame_count += 1

    cap.release()

    if saved_count == 0:
        raise ValueError(f"No frames extracted from video: {video_p}")

    return output
