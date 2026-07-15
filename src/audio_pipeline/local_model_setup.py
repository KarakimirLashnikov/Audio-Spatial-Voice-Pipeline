"""Local model setup readiness and adapter export helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
import json

from audio_pipeline.config import assert_local_path
from audio_pipeline.contracts import write_json

ModelFamily = Literal["ClearerVoice", "NeRAF", "Helix"]
SetupStage = Literal["extraction", "acoustic_priors", "spatialization"]
ReadinessClassification = Literal["ready", "fallback_recommended", "unavailable"]
OverallStatus = Literal["ready", "mixed", "blocked"]

MODEL_STAGE_MAP: dict[str, SetupStage] = {
    "ClearerVoice": "extraction",
    "NeRAF": "acoustic_priors",
    "Helix": "spatialization",
}
RESOURCE_HEAVY_MODELS = {"NeRAF"}
LIGHTWEIGHT_4GB_READY_MODELS = {"Helix"}


@dataclass(slots=True)
class LocalHardwareProfile:
    profile_id: str = "default-rtx3050-4gb"
    system_memory_gb: float = 16
    cpu_cores: int = 8
    gpu_model: str = "RTX3050"
    gpu_memory_gb: float = 4
    permitted_devices: list[str] = field(default_factory=lambda: ["cpu", "cuda"])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LocalHardwareProfile":
        return cls(
            profile_id=data.get("profile_id", "default-rtx3050-4gb"),
            system_memory_gb=float(data.get("system_memory_gb", 16)),
            cpu_cores=int(data.get("cpu_cores", 8)),
            gpu_model=data.get("gpu_model", "RTX3050"),
            gpu_memory_gb=float(data.get("gpu_memory_gb", 4)),
            permitted_devices=list(data.get("permitted_devices", ["cpu", "cuda"])),
        )

    def validate(self) -> None:
        if self.system_memory_gb <= 0:
            raise ValueError("system memory must be positive")
        if self.cpu_cores < 1:
            raise ValueError("cpu cores must be at least 1")
        if self.gpu_memory_gb < 0:
            raise ValueError("gpu memory cannot be negative")
        if not self.permitted_devices:
            raise ValueError("at least one permitted device is required")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LocalModelSetupEntry:
    model_family: ModelFamily
    stage: SetupStage
    model_source: str
    model_checkpoint: str
    license_or_usage: str
    local_asset_path: str
    preprocessing_summary: str
    supported_devices: list[str]
    preferred_device: str
    allow_fallback: bool
    lightweight_or_4gb_compatible: bool = False
    estimated_gpu_memory_gb: float | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LocalModelSetupEntry":
        family = data["model_family"]
        return cls(
            model_family=family,
            stage=data.get("stage", MODEL_STAGE_MAP.get(family)),
            model_source=data["model_source"],
            model_checkpoint=data["model_checkpoint"],
            license_or_usage=data["license_or_usage"],
            local_asset_path=data["local_asset_path"],
            preprocessing_summary=data["preprocessing_summary"],
            supported_devices=list(data["supported_devices"]),
            preferred_device=data["preferred_device"],
            allow_fallback=bool(data.get("allow_fallback", False)),
            lightweight_or_4gb_compatible=bool(data.get("lightweight_or_4gb_compatible", False)),
            estimated_gpu_memory_gb=data.get("estimated_gpu_memory_gb"),
        )

    def validate(self) -> None:
        if self.model_family not in MODEL_STAGE_MAP:
            raise ValueError(f"unsupported model family: {self.model_family}")
        expected_stage = MODEL_STAGE_MAP[self.model_family]
        if self.stage != expected_stage:
            raise ValueError(f"{self.model_family} must map to {expected_stage}")
        if self.preferred_device not in self.supported_devices:
            raise ValueError(f"preferred device {self.preferred_device!r} is not supported")
        for name in ("model_source", "model_checkpoint", "license_or_usage", "local_asset_path", "preprocessing_summary"):
            if not getattr(self, name):
                raise ValueError(f"{self.model_family} {name} is required")
        assert_local_path(self.local_asset_path)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ModelReadinessEntry:
    model_family: ModelFamily
    stage: SetupStage
    classification: ReadinessClassification
    selected_device: str
    resource_assessment: str
    reason: str
    actionable_correction: str
    can_export: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ModelReadinessReport:
    report_id: str
    hardware_profile: LocalHardwareProfile
    output_directory: str
    entries: list[ModelReadinessEntry]
    overall_status: OverallStatus
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "hardware_profile": self.hardware_profile.to_dict(),
            "output_directory": self.output_directory,
            "entries": [entry.to_dict() for entry in self.entries],
            "overall_status": self.overall_status,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class ExportedAdapterConfiguration:
    export_id: str
    readiness_report_path: str
    output_path: str
    real_model_only: bool
    adapters: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_local_model_setup(path: str | Path) -> list[LocalModelSetupEntry]:
    setup_path = assert_local_path(path)
    data = json.loads(setup_path.read_text(encoding="utf-8-sig"))
    items = data.get("models", data if isinstance(data, list) else [data])
    return [LocalModelSetupEntry.from_dict(item) for item in items]


def load_hardware_profile(path: str | Path | None = None) -> LocalHardwareProfile:
    if path is None:
        profile = LocalHardwareProfile()
    else:
        profile_path = assert_local_path(path)
        profile = LocalHardwareProfile.from_dict(json.loads(profile_path.read_text(encoding="utf-8-sig")))
    profile.validate()
    return profile


def _prepare_output_dir(output_dir: str | Path, overwrite: bool = False) -> Path:
    output = Path(output_dir)
    if output.exists() and any(output.iterdir()) and not overwrite:
        # Existing directories are fine for runs, but individual files still get overwrite checks.
        return output
    output.mkdir(parents=True, exist_ok=True)
    return output


def _assert_can_write(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"refusing to overwrite existing local output: {path}")


def classify_model_entry(entry: LocalModelSetupEntry, profile: LocalHardwareProfile) -> ModelReadinessEntry:
    try:
        entry.validate()
    except Exception as exc:
        return ModelReadinessEntry(
            model_family=entry.model_family,
            stage=entry.stage,
            classification="unavailable",
            selected_device=entry.preferred_device or "unknown",
            resource_assessment="configuration invalid",
            reason=str(exc),
            actionable_correction="Fix required metadata and use an operator-provided local filesystem path.",
            can_export=False,
        )
    asset = Path(entry.local_asset_path)
    if not asset.exists():
        return ModelReadinessEntry(
            model_family=entry.model_family,
            stage=entry.stage,
            classification="unavailable",
            selected_device=entry.preferred_device,
            resource_assessment="model asset missing",
            reason=f"local model asset not found: {asset}",
            actionable_correction="Provide an existing local model path or cache location; validation will not download assets.",
            can_export=False,
        )
    selected_device = entry.preferred_device
    if selected_device == "cuda":
        if "cuda" not in profile.permitted_devices:
            return ModelReadinessEntry(entry.model_family, entry.stage, "fallback_recommended", "cpu", "GPU not permitted", "CUDA is not permitted by the hardware profile.", "Permit CUDA, choose CPU, or allow fallback.", entry.allow_fallback)
        estimated = entry.estimated_gpu_memory_gb
        helix_known_lightweight = entry.model_family in LIGHTWEIGHT_4GB_READY_MODELS and estimated is None
        fits_vram = helix_known_lightweight or entry.lightweight_or_4gb_compatible or (estimated is not None and estimated <= profile.gpu_memory_gb)
        if not fits_vram:
            classification: ReadinessClassification = "fallback_recommended"
            return ModelReadinessEntry(
                model_family=entry.model_family,
                stage=entry.stage,
                classification=classification,
                selected_device="cpu" if "cpu" in profile.permitted_devices else selected_device,
                resource_assessment=f"{profile.gpu_model} {profile.gpu_memory_gb:g}GB VRAM not declared compatible",
                reason="GPU readiness requires lightweight_or_4gb_compatible or estimated memory within 4GB.",
                actionable_correction="Use CPU, allow fallback, or provide a lightweight/4GB-compatible checkpoint declaration.",
                can_export=entry.allow_fallback,
            )
    if entry.model_family in RESOURCE_HEAVY_MODELS and profile.gpu_memory_gb <= 4 and not entry.lightweight_or_4gb_compatible:
        return ModelReadinessEntry(
            model_family=entry.model_family,
            stage=entry.stage,
            classification="fallback_recommended",
            selected_device="cpu",
            resource_assessment=f"{entry.model_family} defaults to fallback on {profile.gpu_memory_gb:g}GB VRAM",
            reason="Resource-heavy model family is not marked lightweight or 4GB-compatible.",
            actionable_correction="Mark a lightweight checkpoint as 4GB-compatible, select CPU with known risk, or allow fallback.",
            can_export=entry.allow_fallback,
        )
    return ModelReadinessEntry(
        model_family=entry.model_family,
        stage=entry.stage,
        classification="ready",
        selected_device=selected_device,
        resource_assessment="local assets and declared resources accepted",
        reason="ready for local adapter configuration export",
        actionable_correction="",
        can_export=True,
    )


def validate_local_model_readiness(setup_config: str | Path, output_dir: str | Path, hardware_profile: str | Path | None = None, overwrite: bool = False) -> ModelReadinessReport:
    entries = load_local_model_setup(setup_config)
    profile = load_hardware_profile(hardware_profile)
    output = _prepare_output_dir(output_dir, overwrite=overwrite)
    readiness = [classify_model_entry(entry, profile) for entry in entries]
    classifications = {entry.classification for entry in readiness}
    if classifications == {"ready"} and len(readiness) == 3:
        overall: OverallStatus = "ready"
    elif any(entry.can_export for entry in readiness):
        overall = "mixed"
    else:
        overall = "blocked"
    report = ModelReadinessReport(
        report_id=f"readiness-{output.name}",
        hardware_profile=profile,
        output_directory=str(output),
        entries=readiness,
        overall_status=overall,
        created_at=_utc_now(),
    )
    report_path = output / "readiness-report.json"
    _assert_can_write(report_path, overwrite)
    write_json(report_path, report.to_dict())
    return report


def _adapter_from_setup(entry: LocalModelSetupEntry, readiness: ModelReadinessEntry, allow_fallback: bool) -> dict[str, Any]:
    return {
        "stage": entry.stage,
        "enabled": readiness.classification == "ready",
        "model_family": entry.model_family,
        "model_source": entry.model_source,
        "model_checkpoint": entry.model_checkpoint,
        "license_or_usage": entry.license_or_usage,
        "local_asset_path": entry.local_asset_path,
        "preprocessing_summary": entry.preprocessing_summary,
        "supported_devices": entry.supported_devices,
        "preferred_device": readiness.selected_device,
        "allow_fallback": allow_fallback or entry.allow_fallback or readiness.classification == "fallback_recommended",
        "adapter_entrypoint": f"local_models.{entry.model_family}",
    }


def export_adapter_config_from_readiness(
    setup_config: str | Path,
    readiness_report: str | Path,
    output_path: str | Path,
    *,
    real_model_only: bool = False,
    allow_fallback: bool = False,
    overwrite: bool = False,
) -> ExportedAdapterConfiguration:
    report_path = assert_local_path(readiness_report)
    report_data = json.loads(report_path.read_text(encoding="utf-8-sig"))
    entries = {entry.model_family: entry for entry in load_local_model_setup(setup_config)}
    readiness_entries = report_data.get("entries", [])
    blocking = [item for item in readiness_entries if item["classification"] != "ready"]
    if real_model_only and blocking:
        names = ", ".join(item["model_family"] for item in blocking)
        raise ValueError(f"real-model-only export blocked by non-ready entries: {names}")
    adapters: list[dict[str, Any]] = []
    for item in readiness_entries:
        entry = entries[item["model_family"]]
        readiness = ModelReadinessEntry(**item)
        if readiness.classification == "unavailable":
            if not allow_fallback and not entry.allow_fallback:
                raise ValueError(f"cannot export unavailable entry without fallback: {entry.model_family}")
        if readiness.classification == "fallback_recommended" and not (allow_fallback or entry.allow_fallback):
            raise ValueError(f"fallback must be explicitly allowed for {entry.model_family}")
        adapters.append(_adapter_from_setup(entry, readiness, allow_fallback))
    output = assert_local_path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    _assert_can_write(output, overwrite)
    exported = ExportedAdapterConfiguration(
        export_id=f"export-{output.stem}",
        readiness_report_path=str(report_path),
        output_path=str(output),
        real_model_only=real_model_only,
        adapters=adapters,
    )
    write_json(output, {"adapters": adapters})
    write_json(output.with_name("exported-adapter-config.json"), exported.to_dict())
    return exported
