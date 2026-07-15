"""Scene catalog and validation helpers for official NeRF scene selection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from audio_pipeline.config import assert_local_path
from audio_pipeline.contracts import write_json
from audio_pipeline.verification import inspect_audio

SceneReadiness = Literal["ready", "fallback_permitted", "blocked"]
SceneMode = Literal["real_model", "fallback", "report_only", "blocked"]
DurationHandling = Literal["preserve", "chunk", "trim"]
FallbackMode = Literal["allow_fallback", "real_model_only", "report_only"]

REMOTE_PREFIXES = ("http://", "https://", "s3://", "gs://")
DEFAULT_CONVENTION = "right-handed: x=right, y=front, z=up"
DEFAULT_UNIT = "meters"


@dataclass(slots=True)
class ScenePosition:
    x: float
    y: float
    z: float
    unit: str = DEFAULT_UNIT
    coordinate_convention: str = DEFAULT_CONVENTION

    def validate(self) -> None:
        for name, value in (("x", self.x), ("y", self.y), ("z", self.z)):
            if not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
                raise ValueError(f"scene position {name} must be a finite number")
        if not self.unit:
            raise ValueError("scene position unit is required")
        if not self.coordinate_convention:
            raise ValueError("scene position coordinate convention is required")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


@dataclass(slots=True)
class CoordinateBounds:
    min: ScenePosition
    max: ScenePosition

    def contains(self, position: ScenePosition) -> bool:
        position.validate()
        return (
            self.min.x <= position.x <= self.max.x
            and self.min.y <= position.y <= self.max.y
            and self.min.z <= position.z <= self.max.z
        )

    def to_dict(self) -> dict[str, Any]:
        return {"min": self.min.to_dict(), "max": self.max.to_dict()}


@dataclass(slots=True)
class OfficialNeRFScene:
    scene_id: str
    label: str
    source: str
    local_asset_path: str
    metadata_path: str
    license_or_usage: str
    coordinate_bounds: CoordinateBounds
    model_checkpoint: str = "nerf-synthetic"
    acoustic_prior_path: str | None = None
    supported_devices: list[str] = field(default_factory=lambda: ["cpu", "cuda"])
    coordinate_convention: str = DEFAULT_CONVENTION
    unit: str = DEFAULT_UNIT
    resource_notes: str = "Official NeRF Synthetic scene assets must be provided locally."
    status: SceneReadiness = "blocked"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["coordinate_bounds"] = self.coordinate_bounds.to_dict()
        return data


@dataclass(slots=True)
class SceneSelectionRequest:
    input_audio_path: str
    scene_id: str
    output_dir: str
    fallback_mode: FallbackMode
    source_position: ScenePosition | None = None
    listener_position: ScenePosition | None = None
    duration_handling: DurationHandling = "preserve"
    overwrite: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["source_position"] = self.source_position.to_dict() if self.source_position else None
        data["listener_position"] = self.listener_position.to_dict() if self.listener_position else None
        return data


@dataclass(slots=True)
class SceneParameterSet:
    source_position: ScenePosition
    listener_position: ScenePosition
    coordinate_convention: str
    unit: str
    scene_bounds: CoordinateBounds
    duration_handling: DurationHandling = "preserve"
    defaults_used: list[str] = field(default_factory=list)
    user_provided: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_position": self.source_position.to_dict(),
            "listener_position": self.listener_position.to_dict(),
            "coordinate_convention": self.coordinate_convention,
            "unit": self.unit,
            "scene_bounds": self.scene_bounds.to_dict(),
            "duration_handling": self.duration_handling,
            "defaults_used": list(self.defaults_used),
            "user_provided": list(self.user_provided),
        }


@dataclass(slots=True)
class SceneRunReport:
    run_id: str
    input_audio_metadata: dict[str, Any]
    selected_scene: dict[str, Any]
    parameters: SceneParameterSet
    mode: SceneMode
    artifacts: list[str]
    local_only: bool = True
    warnings: list[str] = field(default_factory=list)
    actionable_corrections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "input_audio_metadata": self.input_audio_metadata,
            "selected_scene": self.selected_scene,
            "parameters": self.parameters.to_dict(),
            "mode": self.mode,
            "artifacts": list(self.artifacts),
            "warnings": list(self.warnings),
            "actionable_corrections": list(self.actionable_corrections),
            "local_only": self.local_only,
        }


def _bounds() -> CoordinateBounds:
    return CoordinateBounds(
        min=ScenePosition(-4.0, -4.0, -1.0),
        max=ScenePosition(4.0, 4.0, 4.0),
    )


def _scene(scene_id: str, label: str) -> OfficialNeRFScene:
    base = f"models/nerf_synthetic/{scene_id}"
    return OfficialNeRFScene(
        scene_id=scene_id,
        label=label,
        source="Official NeRF Synthetic pretrained scene subset",
        local_asset_path=base,
        metadata_path=f"{base}/scene-metadata.json",
        acoustic_prior_path=f"{base}/acoustic-prior.wav",
        license_or_usage="Use according to the official NeRF Synthetic provider metadata.",
        coordinate_bounds=_bounds(),
        model_checkpoint=scene_id,
    )


SCENE_CATALOG: tuple[OfficialNeRFScene, ...] = (
    _scene("lego", "Lego"),
    _scene("chair", "Chair"),
    _scene("drums", "Drums"),
    _scene("ficus", "Ficus"),
    _scene("hotdog", "Hotdog"),
    _scene("materials", "Materials"),
)


def valid_scene_ids(catalog: tuple[OfficialNeRFScene, ...] = SCENE_CATALOG) -> list[str]:
    return [scene.scene_id for scene in catalog]


def get_scene(scene_id: str, catalog: tuple[OfficialNeRFScene, ...] = SCENE_CATALOG) -> OfficialNeRFScene:
    for scene in catalog:
        if scene.scene_id == scene_id:
            return scene
    raise ValueError(f"unsupported scene identifier {scene_id!r}; valid choices: {', '.join(valid_scene_ids(catalog))}")


def _is_remote(path: str | None) -> bool:
    return bool(path and path.startswith(REMOTE_PREFIXES))


def _path_exists(path: str | None) -> bool:
    return bool(path) and Path(path).exists()


def _catalog_scene_status(scene: OfficialNeRFScene) -> tuple[SceneReadiness, str, str]:
    license_status = "present" if scene.license_or_usage else "missing"
    asset_status = "ready" if _path_exists(scene.local_asset_path) and _path_exists(scene.metadata_path) else "missing"
    if license_status == "missing":
        return "blocked", asset_status, license_status
    if asset_status == "ready":
        return "ready", asset_status, license_status
    return "fallback_permitted", asset_status, license_status


def list_scene_catalog(catalog: tuple[OfficialNeRFScene, ...] = SCENE_CATALOG) -> dict[str, Any]:
    scenes = []
    for scene in catalog:
        status, asset_status, license_status = _catalog_scene_status(scene)
        data = scene.to_dict()
        data["status"] = status
        data["asset_status"] = asset_status
        data["license_or_usage_status"] = license_status
        scenes.append(data)
    return {"catalog_id": "nerf-synthetic-six-scene-v1", "scenes": scenes}


def _input_audio_metadata(path: Path) -> dict[str, Any]:
    info = inspect_audio(path)
    return {
        "path": str(path),
        "readable": info.readable,
        "non_silent": info.non_silent,
        "sample_rate_hz": info.sample_rate_hz,
        "channel_count": info.channel_count,
        "duration_seconds": info.duration_seconds,
    }


def _prepare_output_dir(output_dir: str | Path, overwrite: bool) -> Path:
    output = assert_local_path(output_dir)
    report_path = output / "scene-run-report.json"
    placeholder_path = output / "acoustic_priors" / "placeholder-priors.json"
    if not overwrite and (report_path.exists() or placeholder_path.exists()):
        raise FileExistsError(f"scene output already exists: {output}")
    output.mkdir(parents=True, exist_ok=True)
    (output / "acoustic_priors").mkdir(parents=True, exist_ok=True)
    return output


def _default_parameters(request: SceneSelectionRequest, scene: OfficialNeRFScene) -> SceneParameterSet:
    defaults_used: list[str] = []
    user_provided: list[str] = []
    if request.source_position is None:
        source_position = ScenePosition(0.0, 0.0, 0.0, scene.unit, scene.coordinate_convention)
        defaults_used.append("source_position")
    else:
        source_position = request.source_position
        user_provided.append("source_position")
    if request.listener_position is None:
        listener_position = ScenePosition(0.0, 1.0, 0.0, scene.unit, scene.coordinate_convention)
        defaults_used.append("listener_position")
    else:
        listener_position = request.listener_position
        user_provided.append("listener_position")
    if request.duration_handling == "preserve":
        defaults_used.append("duration_handling")
    else:
        user_provided.append("duration_handling")
    return SceneParameterSet(
        source_position=source_position,
        listener_position=listener_position,
        coordinate_convention=scene.coordinate_convention,
        unit=scene.unit,
        scene_bounds=scene.coordinate_bounds,
        duration_handling=request.duration_handling,
        defaults_used=defaults_used,
        user_provided=user_provided,
    )


def _validate_positions(parameters: SceneParameterSet) -> list[str]:
    corrections: list[str] = []
    for label, position in (("source_position", parameters.source_position), ("listener_position", parameters.listener_position)):
        position.validate()
        if not parameters.scene_bounds.contains(position):
            corrections.append(f"{label} is outside selected scene bounds; choose coordinates within {parameters.scene_bounds.to_dict()}.")
    return corrections


def _write_placeholder_priors(output_dir: Path, scene: OfficialNeRFScene, request: SceneSelectionRequest) -> Path:
    path = output_dir / "acoustic_priors" / "placeholder-priors.json"
    write_json(path, {
        "scene_id": scene.scene_id,
        "scene_label": scene.label,
        "source_audio": request.input_audio_path,
        "non_real_scene_priors": True,
        "rir": {"type": "deterministic-placeholder", "rt60_seconds": 0.35},
        "warning": "Fallback placeholder only; not generated from official NeRF scene assets.",
    })
    return path


def validate_scene_selection(
    request: SceneSelectionRequest,
    catalog: tuple[OfficialNeRFScene, ...] = SCENE_CATALOG,
) -> SceneRunReport:
    if _is_remote(request.input_audio_path) or _is_remote(request.output_dir):
        raise ValueError("only local filesystem paths are allowed for scene selection")
    scene = get_scene(request.scene_id, catalog)
    for scene_path in (scene.local_asset_path, scene.metadata_path, scene.acoustic_prior_path):
        if _is_remote(scene_path):
            raise ValueError("only local filesystem paths are allowed for scene assets")

    output_dir = _prepare_output_dir(request.output_dir, request.overwrite)
    input_path = assert_local_path(request.input_audio_path)
    input_metadata = _input_audio_metadata(input_path)
    parameters = _default_parameters(request, scene)
    corrections: list[str] = []
    warnings: list[str] = []
    artifacts: list[str] = []

    if not input_metadata["readable"] or not input_metadata["non_silent"]:
        corrections.append("Provide a readable, non-silent local audio file.")
    corrections.extend(_validate_positions(parameters))

    readiness, asset_status, license_status = _catalog_scene_status(scene)
    if license_status == "missing":
        corrections.append("Add scene license or usage metadata before real-model execution.")
    if asset_status != "ready":
        corrections.append("Place required scene checkpoint, metadata, and acoustic-prior assets at the documented local paths.")

    mode: SceneMode
    if corrections and (request.fallback_mode == "real_model_only" or any("audio" in item or "coordinates" in item for item in corrections)):
        mode = "blocked"
    elif license_status == "missing" and request.fallback_mode == "real_model_only":
        mode = "blocked"
    elif asset_status != "ready" and request.fallback_mode == "real_model_only":
        mode = "blocked"
    elif corrections and request.fallback_mode == "report_only":
        mode = "report_only"
    elif corrections and request.fallback_mode == "allow_fallback":
        mode = "fallback"
    elif readiness == "ready":
        mode = "real_model"
    elif request.fallback_mode == "allow_fallback":
        mode = "fallback"
    elif request.fallback_mode == "report_only":
        mode = "report_only"
    else:
        mode = "blocked"

    if mode == "fallback":
        placeholder = _write_placeholder_priors(output_dir, scene, request)
        artifacts.append(str(placeholder))
        warnings.append("Generated deterministic placeholder priors marked as non-real scene priors.")
    elif mode == "real_model":
        expected = output_dir / "acoustic_priors" / "nerf-scene-priors.json"
        artifacts.append(str(expected))
    elif mode == "report_only":
        warnings.append("Report-only mode did not produce real scene priors.")

    selected_scene = {
        "scene_id": scene.scene_id,
        "label": scene.label,
        "asset_status": asset_status,
        "license_or_usage_status": license_status,
        "readiness": readiness if mode != "blocked" else "blocked",
    }
    report = SceneRunReport(
        run_id=output_dir.name,
        input_audio_metadata=input_metadata,
        selected_scene=selected_scene,
        parameters=parameters,
        mode=mode,
        artifacts=artifacts,
        warnings=warnings,
        actionable_corrections=corrections,
    )
    report_path = output_dir / "scene-run-report.json"
    write_json(report_path, report.to_dict())
    report.artifacts.append(str(report_path))
    write_json(report_path, report.to_dict())
    return report
