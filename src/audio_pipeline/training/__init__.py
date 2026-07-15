"""NeRAF full pipeline training subpackage.

Provides end-to-end custom scene training: data ingestion → COLMAP SfM →
NeRF visual pre-training → NeRAF joint audio-visual training → scene export.
GPU (CUDA ≥ 8 GB VRAM) is required for all training operations.
"""

from datetime import datetime, timezone


def utc_now() -> str:
    """Return ISO 8601 timestamp with milliseconds in UTC.

    Single canonical definition used by all training subpackage modules.
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


from audio_pipeline.training.gpu_check import detect_gpu, enforce_gpu, GPUInfo
from audio_pipeline.training.training_log import TrainingLogger
from audio_pipeline.training.training_run import TrainingRunManager
from audio_pipeline.training.data_ingestion import run_colmap_sfm, extract_frames_from_video
from audio_pipeline.training.data_validation import validate_scene_data
from audio_pipeline.training.synthetic_rir import SyntheticRIRSimulator
from audio_pipeline.training.nerf_trainer import train_nerf_scene
from audio_pipeline.training.neraf_trainer import train_neraf_audio
from audio_pipeline.training.scene_exporter import export_scene

__all__ = [
    "detect_gpu",
    "enforce_gpu",
    "GPUInfo",
    "TrainingLogger",
    "TrainingRunManager",
    "run_colmap_sfm",
    "extract_frames_from_video",
    "validate_scene_data",
    "SyntheticRIRSimulator",
    "train_nerf_scene",
    "train_neraf_audio",
    "export_scene",
    "utc_now",
]
