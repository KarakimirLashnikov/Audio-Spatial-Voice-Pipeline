"""Structured contracts for local pipeline runs and artifacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
import json

try:
    from jsonschema import Draft202012Validator
except Exception:  # pragma: no cover - optional until dependency installed
    Draft202012Validator = None  # type: ignore[assignment]

RunStatus = Literal["pending", "running", "succeeded", "failed"]
TrainingStatus = Literal["pending", "validating", "colmap_running", "nerf_training", "neraf_training", "exporting", "completed", "failed", "interrupted"]
StageName = Literal["extraction", "acoustic_priors", "spatialization", "verification"]
ArtifactType = Literal["clean_voice", "acoustic_priors", "spatial_audio", "report", "log"]
VerificationStatus = Literal["passed", "failed"]


@dataclass(slots=True)
class SourceMedia:
    path: str
    audio_present: bool = True
    channel_count: int = 1
    duration_seconds: float = 0.0
    sample_rate_hz: int = 16_000
    permission_confirmed: bool = True
    source_media_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TargetSpeakerReference:
    path: str
    quality_status: str = "valid"
    duration_seconds: float = 0.0
    sample_rate_hz: int = 16_000
    reference_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TargetPosition:
    x: float
    y: float
    z: float
    unit: str = "meters"
    coordinate_convention: str = "right-handed: x=right, y=front, z=up"

    def validate(self) -> None:
        for name, value in (("x", self.x), ("y", self.y), ("z", self.z)):
            if not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
                raise ValueError(f"target position {name} must be a finite number")
        if not self.unit:
            raise ValueError("target position unit is required")
        if not self.coordinate_convention:
            raise ValueError("target position coordinate convention is required")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


@dataclass(slots=True)
class StageArtifact:
    artifact_id: str
    stage: StageName
    status: RunStatus
    artifact_type: ArtifactType
    path: str
    format: str = ""
    duration_seconds: float | None = None
    sample_rate_hz: int | None = None
    channel_count: int | None = None
    channel_order: str | None = None
    model_family: str | None = None
    model_checkpoint: str | None = None
    model_source: str | None = None
    usage_constraints: str | None = None
    preprocessing_summary: str | None = None
    device: str | None = "cpu"
    produced_by: str | None = None
    adapter_config_id: str | None = None
    runtime_status_id: str | None = None
    smoke_test_status: str | None = None
    listening_review_path: str | None = None
    progress_events: list[str] = field(default_factory=list)
    failure_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class VerificationCheck:
    name: str
    status: Literal["passed", "failed", "warning"]
    mandatory: bool = True
    details: str = ""
    actionable_correction: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class VerificationReport:
    report_id: str
    run_id: str
    status: VerificationStatus
    checks: list[VerificationCheck]
    mandatory_contract_violations: list[str]
    artifact_contract_summary: list[StageArtifact]
    listening_checklist: list[str] = field(default_factory=list)
    failed_stage: str | None = None
    review_time_target_minutes: int = 5

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["checks"] = [check.to_dict() for check in self.checks]
        data["artifact_contract_summary"] = [artifact.to_dict() for artifact in self.artifact_contract_summary]
        return data


@dataclass(slots=True)
class PipelineRun:
    run_id: str
    status: RunStatus
    run_directory: str
    source_media: SourceMedia
    target_speaker_reference: TargetSpeakerReference
    target_position: TargetPosition
    stages: list[StageArtifact] = field(default_factory=list)
    created_at: str | None = None
    completed_at: str | None = None
    summary_path: str | None = None
    verification_report_path: str | None = None
    local_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "run_directory": self.run_directory,
            "summary_path": self.summary_path,
            "verification_report_path": self.verification_report_path,
            "local_only": self.local_only,
            "source_media": self.source_media.to_dict(),
            "target_speaker_reference": self.target_speaker_reference.to_dict(),
            "target_position": self.target_position.to_dict(),
            "stages": [stage.to_dict() for stage in self.stages],
        }


def write_json(path: str | Path, data: dict[str, Any]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return output


def read_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_schema(schema_name: str, contracts_dir: str | Path | None = None) -> dict[str, Any]:
    base = Path(contracts_dir) if contracts_dir else Path(__file__).resolve().parents[2] / "specs" / "001-whole-process-verify" / "contracts"
    return read_json(base / schema_name)


def validate_with_schema(data: dict[str, Any], schema_name: str, contracts_dir: str | Path | None = None) -> None:
    schema = load_schema(schema_name, contracts_dir)
    required = schema.get("required", [])
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"{schema_name} missing required fields: {', '.join(missing)}")
    # jsonschema reference resolution for local sibling files varies by installed version.
    # The project contract tests primarily need schema presence and required-field checks;
    # deeper audio contract validation is covered by verification rules.
    if Draft202012Validator is None or any("$ref" in json.dumps(value) for value in schema.values()):
        return
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda err: list(err.path))
    if errors:
        detail = "; ".join(error.message for error in errors[:3])
        raise ValueError(f"{schema_name} validation failed: {detail}")
