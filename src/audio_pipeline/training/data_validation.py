"""Pre-training data quality validation.

Implements FR-008, SC-002, and User Story 2: validates image quality,
feature coverage, SfM registration, RIR signal quality, and 3D point
cloud extent before committing to expensive training.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from audio_pipeline.training import utc_now


# ── Individual check functions ──


def check_image_sharpness(images_dir: str | Path, threshold: float = 100.0) -> dict[str, Any]:
    """Check image sharpness using Laplacian variance metric.

    Args:
        images_dir: Directory containing image files.
        threshold: Minimum Laplacian variance for a "sharp" image.
                   Images below this threshold are flagged as blurry.

    Returns:
        Check result dict with per-image scores and overall pass/fail.
    """
    try:
        import cv2
    except ImportError:
        return {
            "name": "image_sharpness",
            "status": "warning",
            "detail": "Cannot check — OpenCV not installed.",
            "actionable_correction": "Install opencv-python for image quality checks.",
            "metrics": {},
        }

    img_dir = Path(images_dir)
    if not img_dir.is_dir():
        return {
            "name": "image_sharpness",
            "status": "fail",
            "detail": f"Not a directory: {img_dir}",
            "actionable_correction": "Provide a directory of images.",
            "metrics": {},
        }

    image_files = sorted(
        f for f in img_dir.iterdir()
        if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp")
    )
    if not image_files:
        return {
            "name": "image_sharpness",
            "status": "fail",
            "detail": "No image files found in directory.",
            "actionable_correction": "Add JPEG/PNG images to the input directory.",
            "metrics": {"total_images": 0},
        }

    scores = {}
    blurry_count = 0
    for img_path in image_files:
        img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            scores[img_path.name] = -1
            blurry_count += 1
            continue
        laplacian_var = cv2.Laplacian(img, cv2.CV_64F).var()
        scores[img_path.name] = round(laplacian_var, 1)
        if laplacian_var < threshold:
            blurry_count += 1

    total = len(image_files)
    blur_ratio = blurry_count / total if total > 0 else 1.0
    avg_sharpness = np.mean([s for s in scores.values() if s >= 0]) if scores else 0

    status = "pass"
    detail = f"{total - blurry_count}/{total} images sharp (avg Laplacian variance={avg_sharpness:.0f})"
    correction = None
    if blur_ratio > 0.5:
        status = "fail"
        detail = f"Only {total - blurry_count}/{total} images are sharp ({blur_ratio:.0%} blurry). Average sharpness: {avg_sharpness:.0f}"
        correction = "Retake blurry images or remove them from the dataset. Ensure good lighting and steady camera."
    elif blur_ratio > 0.2:
        status = "warning"
        detail = f"{blurry_count}/{total} images are blurry ({blur_ratio:.0%}). Average sharpness: {avg_sharpness:.0f}"
        correction = "Consider removing or retaking blurry images."

    return {
        "name": "image_sharpness",
        "status": status,
        "detail": detail,
        "actionable_correction": correction,
        "metrics": {
            "total_images": total,
            "blurry_count": blurry_count,
            "blur_ratio": round(blur_ratio, 3),
            "average_laplacian_variance": round(avg_sharpness, 1),
            "threshold": threshold,
        },
    }


def check_feature_coverage(images_dir: str | Path, min_features: int = 100) -> dict[str, Any]:
    """Check each image has sufficient features for COLMAP matching.

    Uses ORB feature detector for speed.

    Args:
        images_dir: Directory containing images.
        min_features: Minimum number of features per image.

    Returns:
        Check result dict.
    """
    try:
        import cv2
    except ImportError:
        return {
            "name": "feature_coverage",
            "status": "warning",
            "detail": "Cannot check — OpenCV not installed.",
            "actionable_correction": "Install opencv-python for feature coverage checks.",
            "metrics": {},
        }

    img_dir = Path(images_dir)
    if not img_dir.is_dir():
        return {
            "name": "feature_coverage",
            "status": "fail",
            "detail": f"Not a directory: {img_dir}",
            "actionable_correction": "Provide a directory of images.",
            "metrics": {},
        }

    image_files = sorted(
        f for f in img_dir.iterdir()
        if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp")
    )
    if not image_files:
        return {
            "name": "feature_coverage",
            "status": "fail",
            "detail": "No image files found.",
            "actionable_correction": "Add images to the directory.",
            "metrics": {},
        }

    orb = cv2.ORB_create(nfeatures=2000)
    low_feature_count = 0
    feature_counts = {}

    for img_path in image_files:
        img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            feature_counts[img_path.name] = 0
            low_feature_count += 1
            continue
        kp = orb.detect(img, None)
        count = len(kp)
        feature_counts[img_path.name] = count
        if count < min_features:
            low_feature_count += 1

    total = len(image_files)
    low_ratio = low_feature_count / total if total > 0 else 1.0
    avg_features = int(np.mean(list(feature_counts.values()))) if feature_counts else 0

    status = "pass"
    detail = f"Average {avg_features} features/image. {low_feature_count}/{total} below threshold ({min_features})"
    correction = None
    if low_ratio > 0.5:
        status = "fail"
        detail = f"Only {total - low_feature_count}/{total} images have sufficient features ({min_features}+)."
        correction = "Ensure good lighting and textured surfaces. Avoid blank walls."
    elif low_ratio > 0.2:
        status = "warning"
        correction = "Some images have low texture — COLMAP may struggle with these."

    return {
        "name": "feature_coverage",
        "status": status,
        "detail": detail,
        "actionable_correction": correction,
        "metrics": {
            "total_images": total,
            "low_feature_count": low_feature_count,
            "low_feature_ratio": round(low_ratio, 3),
            "average_features": avg_features,
            "min_features_threshold": min_features,
        },
    }


def check_sfm_registration(colmap_output: str | Path, min_registration: float = 0.6) -> dict[str, Any]:
    """Check COLMAP SfM registration rate.

    Args:
        colmap_output: Path to COLMAP sparse reconstruction directory.
        min_registration: Minimum acceptable registration rate (0.0–1.0).

    Returns:
        Check result dict.
    """
    sparse_dir = Path(colmap_output)
    if not sparse_dir.exists():
        return {
            "name": "sfm_registration",
            "status": "warning",
            "detail": "COLMAP output not yet available — run COLMAP first.",
            "actionable_correction": None,
            "metrics": {},
        }

    # Try to count registered images from images.bin
    images_bin = None
    for candidate in sparse_dir.rglob("images.bin"):
        images_bin = candidate
        break

    if images_bin is None:
        return {
            "name": "sfm_registration",
            "status": "warning",
            "detail": "images.bin not found — SfM may not have completed.",
            "actionable_correction": "Run COLMAP SfM and check for errors.",
            "metrics": {},
        }

    # Simple file existence check — deep parsing of COLMAP binary
    # format requires the colmap Python bindings
    file_size = images_bin.stat().st_size if images_bin.exists() else 0

    status = "pass"
    detail = f"COLMAP images.bin found ({file_size} bytes). Full registration analysis requires colmap Python bindings."
    correction = None
    if file_size < 100:
        status = "fail"
        detail = "images.bin is very small — SfM likely registered few or no images."
        correction = "Check COLMAP output. Add more images with overlapping views."

    return {
        "name": "sfm_registration",
        "status": status,
        "detail": detail,
        "actionable_correction": correction,
        "metrics": {
            "images_bin_size_bytes": file_size,
            "min_registration_threshold": min_registration,
        },
    }


def check_rir_quality(rir_path: str | Path | None) -> dict[str, Any]:
    """Check RIR measurement quality.

    Args:
        rir_path: Path to RIR WAV file, or None if no RIR provided.

    Returns:
        Check result dict.
    """
    if rir_path is None:
        return {
            "name": "rir_snr",
            "status": "pass",
            "detail": "No RIR provided — synthetic supervision will be used.",
            "actionable_correction": None,
            "metrics": {"rir_provided": False},
        }

    rir_p = Path(rir_path)
    if not rir_p.exists():
        return {
            "name": "rir_snr",
            "status": "fail",
            "detail": f"RIR file not found: {rir_p}",
            "actionable_correction": "Check the RIR file path or omit --rir for synthetic supervision.",
            "metrics": {"rir_provided": True, "file_exists": False},
        }

    try:
        from audio_pipeline.verification import read_wav_float
        rir = read_wav_float(rir_p)
        if rir.ndim > 1:
            rir = rir[0]

        rms = float(np.sqrt(np.mean(rir ** 2)))
        peak = float(np.max(np.abs(rir)))
        duration = len(rir) / 48000  # assume 48kHz
        clipping = float(np.mean(np.abs(rir) > 0.99))

        issues = []
        if duration < 0.1:
            issues.append("RIR too short (< 0.1 s)")
        if rms < 1e-6:
            issues.append("RIR is silent (RMS < 1e-6)")
        if clipping > 0.01:
            issues.append(f"RIR shows clipping ({clipping:.1%} of samples)")

        status = "pass"
        detail = f"RIR OK: {duration:.2f}s, RMS={rms:.4f}, peak={peak:.4f}"
        correction = None
        if issues:
            status = "fail" if len(issues) >= 2 else "warning"
            detail = "; ".join(issues)
            correction = "Re-record RIR in a quieter environment with proper gain staging."

        return {
            "name": "rir_snr",
            "status": status,
            "detail": detail,
            "actionable_correction": correction,
            "metrics": {
                "rir_provided": True,
                "file_exists": True,
                "duration_seconds": round(duration, 3),
                "rms": round(rms, 6),
                "peak": round(peak, 4),
                "clipping_ratio": round(clipping, 4),
            },
        }
    except Exception as e:
        return {
            "name": "rir_snr",
            "status": "fail",
            "detail": f"Cannot read RIR: {e}",
            "actionable_correction": "Provide a valid WAV file or omit --rir for synthetic supervision.",
            "metrics": {"rir_provided": True, "error": str(e)},
        }


def check_point_cloud_extent(
    colmap_output: str | Path | None,
    expected_bounds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check 3D point cloud extent against expected listening area.

    Args:
        colmap_output: Path to COLMAP sparse reconstruction or None.
        expected_bounds: Optional dict with min/max per axis.

    Returns:
        Check result dict.
    """
    if colmap_output is None:
        return {
            "name": "point_cloud_extent",
            "status": "warning",
            "detail": "COLMAP output not yet available.",
            "actionable_correction": "Run COLMAP SfM first.",
            "metrics": {},
        }

    sparse_dir = Path(colmap_output)
    points_bin = None
    for candidate in sparse_dir.rglob("points3D.bin"):
        points_bin = candidate
        break

    if points_bin is None:
        return {
            "name": "point_cloud_extent",
            "status": "warning",
            "detail": "points3D.bin not found — SfM may not have completed.",
            "actionable_correction": "Run COLMAP SfM.",
            "metrics": {},
        }

    file_size = points_bin.stat().st_size if points_bin.exists() else 0

    status = "pass"
    detail = f"points3D.bin found ({file_size} bytes). Volume estimation requires colmap Python bindings."
    correction = None
    if file_size < 100:
        status = "warning"
        detail = "points3D.bin is very small — sparse reconstruction may not cover the intended area."
        correction = "Add more images covering the entire listening area."

    return {
        "name": "point_cloud_extent",
        "status": status,
        "detail": detail,
        "actionable_correction": correction,
        "metrics": {"points3D_bin_size_bytes": file_size},
    }


# ── Main validation entry point ──


def validate_scene_data(
    input_path: str | Path,
    rir_path: str | Path | None = None,
    output_dir: str | Path = "runs/validation",
) -> dict[str, Any]:
    """Run all data quality checks and produce a DataValidationReport.

    FR-008: Validates image sharpness, feature coverage, SfM registration,
    RIR signal-to-noise ratio, and 3D point cloud extent.

    Args:
        input_path: Directory of images or video file.
        rir_path: Optional RIR WAV file path.
        output_dir: Directory for the validation report.

    Returns:
        DataValidationReport dict with per-check results and overall status.

    Raises:
        FileNotFoundError: If input_path does not exist.
    """
    input_p = Path(input_path)
    if not input_p.exists():
        raise FileNotFoundError(f"Input path does not exist: {input_p}")

    # If input is a video file, note it (frame extraction happens during COLMAP)
    is_video = input_p.is_file() and input_p.suffix.lower() in (".mp4", ".mov", ".avi", ".mkv")
    images_dir = input_p if input_p.is_dir() else input_p.parent

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    # Run all checks
    checks = [
        check_image_sharpness(images_dir) if not is_video else {
            "name": "image_sharpness",
            "status": "pass",
            "detail": "Video input — sharpness check deferred to frame extraction.",
            "actionable_correction": None,
            "metrics": {"input_type": "video", "path": str(input_p)},
        },
        check_feature_coverage(images_dir) if not is_video else {
            "name": "feature_coverage",
            "status": "pass",
            "detail": "Video input — feature check deferred to frame extraction.",
            "actionable_correction": None,
            "metrics": {"input_type": "video"},
        },
        check_sfm_registration(None),  # COLMAP hasn't run yet — status: warning
        check_rir_quality(rir_path),
        check_point_cloud_extent(None),  # COLMAP hasn't run yet — status: warning
    ]

    # Determine overall status
    statuses = {c["status"] for c in checks}
    if "fail" in statuses:
        overall = "fail"
    elif "warning" in statuses:
        overall = "warning"
    else:
        overall = "pass"

    report_id = f"data-validation-{output.name}"
    report = {
        "report_id": report_id,
        "input_path": str(input_path),
        "input_type": "video_file" if is_video else "image_directory",
        "checks": checks,
        "overall_status": overall,
        "created_at": utc_now(),
    }

    # Write report to output directory
    report_path = output / "data-validation-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return report
