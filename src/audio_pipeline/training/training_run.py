"""Training run state management.

Implements FR-019, FR-021: persistent TrainingRun JSON state with
phase-level tracking, state transition enforcement, and resume support.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from audio_pipeline.contracts import TrainingStatus
from audio_pipeline.training import utc_now


_VALID_TRANSITIONS: dict[TrainingStatus, set[TrainingStatus]] = {
    "pending": {"validating"},
    "validating": {"colmap_running", "failed"},
    "colmap_running": {"nerf_training", "failed"},
    "nerf_training": {"neraf_training", "failed", "interrupted"},
    "neraf_training": {"exporting", "failed", "interrupted"},
    "exporting": {"completed", "failed"},
    "completed": set(),  # Terminal
    "failed": set(),     # Terminal (manual resume creates new run or --resume overrides)
    "interrupted": {"nerf_training", "neraf_training"},  # Manual resume
}

BUILTIN_SCENE_NAMES = {
    "EmptyRoom", "FurnishedRoom",
    "apartment_1", "apartment_2",
    "frl_apartment_2", "frl_apartment_4",
    "office_4", "room_2",
}


def validate_scene_name(name: str) -> None:
    """Validate that a scene name is valid and does not collide.

    Args:
        name: Proposed scene name.

    Raises:
        ValueError: If the name is invalid or collides with existing scenes.
    """
    if not name:
        raise ValueError("Scene name must not be empty")
    if not (name[0].isalpha() or name[0] == "_"):
        raise ValueError(
            f"Scene name '{name}' must start with a letter or underscore"
        )
    if not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(
            f"Scene name '{name}' must contain only letters, digits, and underscores"
        )
    if name in BUILTIN_SCENE_NAMES:
        raise ValueError(
            f"Scene name '{name}' conflicts with built-in scene. "
            f"Choose a different name."
        )

    # Also check already-registered custom scenes
    try:
        from audio_pipeline.neraf_adapter import _SCENE_REGISTRY
        if name in _SCENE_REGISTRY and _SCENE_REGISTRY[name].is_custom:
            raise ValueError(
                f"Scene name '{name}' is already registered as a custom scene. "
                f"Choose a different name or remove the existing scene first."
            )
    except ImportError:
        pass


class TrainingRunManager:
    """Manages persistent TrainingRun state for a single training execution.

    Handles state transitions, phase tracking, JSON persistence,
    and manual resume support.

    Usage::

        mgr = TrainingRunManager.create(
            scene_name="my_room",
            output_dir=runs/training,
            training_config=config_dict,
            gpu_info=gpu_info_dict,
        )
        mgr.set_status("validating")
        mgr.set_phase("data_validation", "running")
        # ... after validation ...
        mgr.set_phase("data_validation", "succeeded")
        mgr.set_status("colmap_running")
    """

    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state

    @classmethod
    def create(
        cls,
        scene_name: str,
        output_dir: str | Path,
        training_config: dict[str, Any],
        gpu_info: dict[str, Any],
        run_id: str | None = None,
    ) -> "TrainingRunManager":
        """Create a new TrainingRun.

        Args:
            scene_name: User-chosen scene identifier.
            output_dir: Training output directory.
            training_config: TrainingConfig dict.
            gpu_info: GPUInfo.to_dict() result.
            run_id: Optional run ID (auto-generated if None).
        """
        from uuid import uuid4

        validate_scene_name(scene_name)

        run_id = run_id or f"train-{uuid4().hex[:12]}"
        run_dir = Path(output_dir) / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        now = utc_now()
        state = {
            "run_id": run_id,
            "scene_name": scene_name,
            "status": "pending",
            "phases": {},
            "output_dir": str(run_dir),
            "training_config_path": str(run_dir / "training_config.json"),
            "colmap_output_path": None,
            "nerf_checkpoint_path": None,
            "neraf_checkpoint_path": None,
            "exported_checkpoint_path": None,
            "training_log_path": str(run_dir / "logs" / "training_log.jsonl"),
            "gpu_info": gpu_info,
            "created_at": now,
            "updated_at": now,
            "completed_at": None,
            "error": None,
        }

        # Persist training config
        config_path = run_dir / "training_config.json"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(
            json.dumps(training_config, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        mgr = cls(state)
        mgr._save()
        return mgr

    @classmethod
    def load(cls, run_id_or_path: str | Path) -> "TrainingRunManager":
        """Load an existing TrainingRun from its state file.

        Args:
            run_id_or_path: Either a run ID (looked up in runs/training/<id>)
                           or a direct path to the run directory.

        Returns:
            TrainingRunManager with loaded state.

        Raises:
            FileNotFoundError: If the run state file does not exist.
        """
        path = Path(run_id_or_path)
        if not path.is_absolute() and not path.exists():
            # Try as run ID under default training dir
            path = Path("runs/training") / str(run_id_or_path)
        if path.is_dir():
            state_path = path / "training_run.json"
        else:
            state_path = path

        if not state_path.exists():
            raise FileNotFoundError(
                f"Training run state not found: {state_path}\n"
                f"Use --resume-latest to find the latest interrupted run, "
                f"or start a new training run."
            )

        state = json.loads(state_path.read_text(encoding="utf-8"))
        return cls(state)

    @classmethod
    def find_latest(cls, base_dir: str | Path = "runs/training") -> "TrainingRunManager":
        """Find the most recently updated training run.

        Used by --resume-latest functionality.

        Args:
            base_dir: Base training output directory.

        Returns:
            TrainingRunManager for the latest run.

        Raises:
            FileNotFoundError: If no training runs exist.
        """
        base = Path(base_dir)
        if not base.exists():
            raise FileNotFoundError(f"No training runs found in {base}")

        run_dirs = sorted(
            [d for d in base.iterdir() if d.is_dir() and (d / "training_run.json").exists()],
            key=lambda d: (d / "training_run.json").stat().st_mtime,
            reverse=True,
        )
        if not run_dirs:
            raise FileNotFoundError(f"No training runs found in {base}")

        return cls.load(run_dirs[0])

    def set_status(self, new_status: TrainingStatus) -> None:
        """Transition training run to a new status.

        Args:
            new_status: Target status.

        Raises:
            ValueError: If the transition is invalid.
        """
        current = self._state["status"]
        allowed = _VALID_TRANSITIONS.get(current, set())
        if new_status not in allowed and current != new_status:
            raise ValueError(
                f"Invalid status transition: {current} → {new_status}. "
                f"Allowed transitions: {sorted(allowed)}"
            )
        self._state["status"] = new_status
        self._state["updated_at"] = utc_now()
        if new_status == "completed":
            self._state["completed_at"] = utc_now()
        self._save()

    def set_phase(
        self,
        phase: str,
        status: str,
        iterations_completed: int | None = None,
        iterations_total: int | None = None,
    ) -> None:
        """Set status for a specific training phase.

        Args:
            phase: Phase name (data_validation, colmap, nerf_training,
                   neraf_training, export).
            status: Phase status (pending, running, succeeded, failed).
            iterations_completed: For training phases.
            iterations_total: For training phases.
        """
        now = utc_now()
        phase_state = self._state["phases"].get(phase, {})
        phase_state["phase"] = phase
        phase_state["status"] = status
        if status == "running" and phase_state.get("started_at") is None:
            phase_state["started_at"] = now
        if status in ("succeeded", "failed"):
            phase_state["completed_at"] = now
        if iterations_completed is not None:
            phase_state["iterations_completed"] = iterations_completed
        if iterations_total is not None:
            phase_state["iterations_total"] = iterations_total
        self._state["phases"][phase] = phase_state
        self._state["updated_at"] = now
        self._save()

    def set_checkpoint(self, phase: str, path: str | Path) -> None:
        """Record a checkpoint path for a training phase."""
        key_map = {
            "colmap": "colmap_output_path",
            "nerf_training": "nerf_checkpoint_path",
            "neraf_training": "neraf_checkpoint_path",
            "export": "exported_checkpoint_path",
        }
        key = key_map.get(phase)
        if key:
            self._state[key] = str(path)
            self._state["updated_at"] = utc_now()
            self._save()

    def set_error(self, error: str) -> None:
        """Record an error and transition to failed status."""
        self._state["error"] = error
        self._state["updated_at"] = utc_now()
        self._save()

    def _save(self) -> None:
        """Persist current state to disk."""
        state_path = Path(self._state["output_dir"]) / "training_run.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(self._state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @property
    def run_id(self) -> str:
        return self._state["run_id"]

    @property
    def scene_name(self) -> str:
        return self._state["scene_name"]

    @property
    def status(self) -> str:
        return self._state["status"]

    @property
    def output_dir(self) -> Path:
        return Path(self._state["output_dir"])

    @property
    def nerf_checkpoint_path(self) -> str | None:
        return self._state.get("nerf_checkpoint_path")

    @property
    def neraf_checkpoint_path(self) -> str | None:
        return self._state.get("neraf_checkpoint_path")

    @property
    def exported_checkpoint_path(self) -> str | None:
        return self._state.get("exported_checkpoint_path")

    @property
    def training_config_path(self) -> str:
        return self._state["training_config_path"]

    def to_dict(self) -> dict[str, Any]:
        return dict(self._state)
