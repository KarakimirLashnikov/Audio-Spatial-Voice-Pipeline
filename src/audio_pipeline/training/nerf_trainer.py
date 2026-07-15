"""NeRF visual pre-training via nerfstudio.

Implements FR-009 through FR-012: COLMAP-based NeRF scene training
using nerfstudio's nerfacto model, with configurable parameters,
progress logging, and intermediate checkpoint saving.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]


def train_nerf_scene(
    colmap_path: str | Path,
    output_dir: str | Path,
    config: dict[str, Any],
    logger: Any,  # TrainingLogger
) -> Path:
    """Train a NeRF visual scene using nerfstudio's nerfacto model.

    This function invokes nerfstudio programmatically (not via subprocess)
    to train a visual-only NeRF model on COLMAP output. Training progress
    is logged via the provided TrainingLogger instance.

    Args:
        colmap_path: Path to COLMAP sparse reconstruction directory
                     (must contain cameras.bin, images.bin, points3D.bin).
        output_dir: Directory for training outputs and checkpoints.
        config: NeRF training configuration dict with keys:
            - model: nerfstudio model name (default "nerfacto")
            - max_iterations: total training iterations
            - batch_size: rays per batch
            - learning_rate: initial learning rate
            - checkpoint_interval: save checkpoint every N iterations
        logger: TrainingLogger instance for progress recording.

    Returns:
        Path to the final trained checkpoint file.

    Raises:
        ImportError: If nerfstudio is not installed.
        RuntimeError: If training fails.
    """
    try:
        import nerfstudio.configs.method_configs as method_configs
        from nerfstudio.engine.trainer import TrainerConfig
        from nerfstudio.utils import profiler
    except ImportError:
        raise ImportError(
            "nerfstudio is required for NeRF visual pre-training. "
            "Install it with: pip install nerfstudio\n"
            "Or install all training dependencies: pip install -e '.[training]'"
        )

    colmap_p = Path(colmap_path)
    output_p = Path(output_dir)
    nerf_output = output_p / "nerf_checkpoints"
    nerf_output.mkdir(parents=True, exist_ok=True)

    # Extract config parameters with defaults
    model_name = config.get("model", "nerfacto")
    max_iterations = config.get("max_iterations", 30000)
    checkpoint_interval = config.get("checkpoint_interval", 1000)

    # Build nerfstudio training config
    # The nerfacto model expects COLMAP data at the parent of the sparse dir
    data_dir = colmap_p.parent if colmap_p.name == "sparse" else colmap_p

    print(
        f"[NeRF] Starting visual pre-training with nerfacto\n"
        f"[NeRF] Data: {data_dir}\n"
        f"[NeRF] Max iterations: {max_iterations}\n"
        f"[NeRF] Output: {nerf_output}",
        file=sys.stderr,
    )

    # Build the trainer config programmatically
    trainer_cfg = TrainerConfig(
        method_name=model_name,
        output_dir=str(nerf_output),
        max_num_iterations=max_iterations,
        steps_per_save=checkpoint_interval,
        steps_per_eval_image=500,
        steps_per_eval_batch=500,
        steps_per_eval_all_images=5000,
    )

    # Configure the data parser for COLMAP
    trainer_cfg.pipeline.datamanager.data = str(data_dir)
    trainer_cfg.pipeline.datamanager.dataparser = "colmap"

    # Log hardware info
    if torch is not None and torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        gpu_mem = torch.cuda.get_device_properties(0).total_mem / (1024 ** 3)
        print(f"[NeRF] GPU: {gpu_name} ({gpu_mem:.1f} GB)", file=sys.stderr)

    # Create trainer and start training
    trainer = trainer_cfg.setup(local_rank=0, world_size=1)

    logger.start()
    try:
        trainer.train()
    except torch.cuda.OutOfMemoryError as e:
        logger.close()
        raise RuntimeError(
            f"GPU out of memory during NeRF training. "
            f"Try reducing batch_size from {config.get('batch_size', 'default')} "
            f"or use a GPU with more VRAM."
        ) from e
    except Exception as e:
        logger.close()
        raise RuntimeError(f"NeRF training failed: {e}") from e
    finally:
        logger.close()

    # Find the latest checkpoint
    ckpt_dir = nerf_output / model_name / str(data_dir).replace("/", "_").replace("\\", "_")
    if not ckpt_dir.exists():
        # Try to find any checkpoint directory
        ckpt_dirs = sorted(nerf_output.rglob("step-*.ckpt"))
        if ckpt_dirs:
            return ckpt_dirs[-1]
        raise RuntimeError(f"No checkpoint found in {nerf_output}")

    # Return the last step checkpoint
    ckpt_files = sorted(ckpt_dir.rglob("step-*.ckpt"))
    if not ckpt_files:
        raise RuntimeError(f"No checkpoint files found in {ckpt_dir}")

    final_ckpt = ckpt_files[-1]
    print(f"[NeRF] Training complete. Final checkpoint: {final_ckpt}", file=sys.stderr)
    return final_ckpt
