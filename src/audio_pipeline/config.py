"""Configuration and local run-directory helpers."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4


def ensure_base_run_dir(base_dir: str | Path = "runs") -> Path:
    base = Path(base_dir)
    base.mkdir(parents=True, exist_ok=True)
    return base


def create_run_directory(base_dir: str | Path = "runs", run_id: str | None = None, overwrite: bool = False) -> tuple[str, Path]:
    base = ensure_base_run_dir(base_dir)
    selected = run_id or uuid4().hex[:12]
    run_dir = base / selected
    if run_dir.exists() and not overwrite:
        if run_id is not None:
            raise FileExistsError(f"run directory already exists: {run_dir}")
        while run_dir.exists():
            selected = uuid4().hex[:12]
            run_dir = base / selected
    run_dir.mkdir(parents=True, exist_ok=overwrite)
    for child in ("extraction", "acoustic_priors", "spatialization", "verification", "logs"):
        (run_dir / child).mkdir(parents=True, exist_ok=True)
    return selected, run_dir


def assert_local_path(path: str | Path) -> Path:
    raw = str(path)
    if raw.startswith(("http://", "https://", "s3://", "gs://")):
        raise ValueError("only local filesystem paths are allowed")
    return Path(path)
