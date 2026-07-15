"""True-model adapter configuration and runtime helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
import json

from audio_pipeline.config import assert_local_path
from audio_pipeline.contracts import TargetPosition, write_json

StageName = Literal["extraction", "acoustic_priors", "spatialization"]
ModelRunMode = Literal["fallback", "mixed", "real_model_only"]
AdapterMode = Literal["real_model", "fallback", "unavailable"]
RuntimeStatus = Literal["pending", "running", "succeeded", "failed"]

REQUIRED_STAGES: tuple[StageName, ...] = ("extraction", "acoustic_priors", "spatialization")


@dataclass(slots=True)
class ModelAdapterConfig:
    stage: StageName
    enabled: bool
    model_family: str
    model_source: str
    model_checkpoint: str
    license_or_usage: str
    local_asset_path: str
    preprocessing_summary: str
    supported_devices: list[str]
    preferred_device: str
    allow_fallback: bool
    adapter_entrypoint: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelAdapterConfig":
        return cls(
            stage=data["stage"],
            enabled=bool(data.get("enabled", True)),
            model_family=data["model_family"],
            model_source=data["model_source"],
            model_checkpoint=data["model_checkpoint"],
            license_or_usage=data["license_or_usage"],
            local_asset_path=data["local_asset_path"],
            preprocessing_summary=data["preprocessing_summary"],
            supported_devices=list(data["supported_devices"]),
            preferred_device=data["preferred_device"],
            allow_fallback=bool(data.get("allow_fallback", False)),
            adapter_entrypoint=data["adapter_entrypoint"],
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def config_id(self) -> str:
        return f"{self.stage}:{self.model_family}:{self.model_checkpoint}"

    def validate(self) -> None:
        if self.stage not in REQUIRED_STAGES:
            raise ValueError(f"unsupported model adapter stage: {self.stage}")
        if not self.supported_devices:
            raise ValueError(f"{self.stage} adapter must list at least one supported device")
        if self.preferred_device not in self.supported_devices:
            raise ValueError(f"{self.stage} preferred device {self.preferred_device!r} is not supported")
        for name in ("model_family", "model_source", "model_checkpoint", "license_or_usage", "local_asset_path", "preprocessing_summary", "adapter_entrypoint"):
            if not getattr(self, name):
                raise ValueError(f"{self.stage} adapter {name} is required")
        validate_local_model_asset_path(self.local_asset_path)


@dataclass(slots=True)
class ModelRuntimeStatus:
    stage: StageName
    mode: AdapterMode
    status: RuntimeStatus
    selected_device: str
    asset_resolved: bool
    resource_status: Literal["available", "insufficient", "unknown"]
    progress_events: list[str] = field(default_factory=list)
    started_at: str | None = None
    completed_at: str | None = None
    failure_reason: str | None = None
    actionable_correction: str | None = None
    adapter_config_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class BaselineComparison:
    comparison_id: str
    source_run_id: str
    baseline_run_id: str
    shared_input_refs: dict[str, Any]
    real_model_report_path: str
    fallback_report_path: str
    differences: list[dict[str, Any]] = field(default_factory=list)
    review_notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_local_model_asset_path(path: str | Path) -> Path:
    model_path = assert_local_path(path)
    return model_path


def load_model_adapter_configs(path: str | Path | None) -> dict[StageName, ModelAdapterConfig]:
    if path is None:
        return {}
    config_path = assert_local_path(path)
    data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    items = data.get("adapters", data if isinstance(data, list) else [data])
    configs: dict[StageName, ModelAdapterConfig] = {}
    for item in items:
        config = ModelAdapterConfig.from_dict(item)
        config.validate()
        configs[config.stage] = config
    return configs


def validate_adapter_availability(config: ModelAdapterConfig) -> ModelRuntimeStatus:
    try:
        config.validate()
    except Exception as exc:
        return ModelRuntimeStatus(
            stage=config.stage,
            mode="unavailable",
            status="failed",
            selected_device=config.preferred_device or "unknown",
            asset_resolved=False,
            resource_status="unknown",
            failure_reason=str(exc),
            actionable_correction="Fix the adapter configuration and use local model asset paths.",
            adapter_config_id=config.config_id,
            progress_events=[f"{config.stage} adapter validation failed"],
        )
    asset = Path(config.local_asset_path)
    if not asset.exists():
        return ModelRuntimeStatus(
            stage=config.stage,
            mode="unavailable",
            status="failed",
            selected_device=config.preferred_device,
            asset_resolved=False,
            resource_status="unknown",
            failure_reason=f"model asset not found: {asset}",
            actionable_correction="Provide an existing local model asset path or local cache location.",
            adapter_config_id=config.config_id,
            progress_events=[f"{config.stage} model asset missing"],
        )
    return ModelRuntimeStatus(
        stage=config.stage,
        mode="real_model",
        status="pending",
        selected_device=config.preferred_device,
        asset_resolved=True,
        resource_status="available",
        adapter_config_id=config.config_id,
        progress_events=[f"{config.stage} adapter available"],
    )


def require_real_model_configs(configs: dict[StageName, ModelAdapterConfig]) -> None:
    missing = [stage for stage in REQUIRED_STAGES if stage not in configs or not configs[stage].enabled]
    if missing:
        raise ValueError(f"real-model-only mode requires all stage adapters: {', '.join(missing)}")
    failures = [validate_adapter_availability(configs[stage]) for stage in REQUIRED_STAGES]
    unavailable = [status for status in failures if status.status == "failed"]
    if unavailable:
        detail = "; ".join(f"{status.stage}: {status.failure_reason}" for status in unavailable)
        raise ValueError(f"real-model-only adapter validation failed: {detail}")


def should_use_real_model(stage: StageName, configs: dict[StageName, ModelAdapterConfig]) -> bool:
    config = configs.get(stage)
    if config is None or not config.enabled:
        return False
    return validate_adapter_availability(config).status != "failed"


def make_fallback_status(stage: StageName, reason: str = "deterministic fallback selected") -> ModelRuntimeStatus:
    return ModelRuntimeStatus(
        stage=stage,
        mode="fallback",
        status="succeeded",
        selected_device="cpu",
        asset_resolved=False,
        resource_status="available",
        progress_events=[reason],
    )


def make_success_status(config: ModelAdapterConfig) -> ModelRuntimeStatus:
    return ModelRuntimeStatus(
        stage=config.stage,
        mode="real_model",
        status="succeeded",
        selected_device=config.preferred_device,
        asset_resolved=True,
        resource_status="available",
        adapter_config_id=config.config_id,
        progress_events=[f"{config.stage} real model started", f"{config.stage} real model completed"],
    )


def annotate_artifact(artifact: Any, config: ModelAdapterConfig | None, mode: AdapterMode, runtime_status: ModelRuntimeStatus) -> Any:
    artifact.produced_by = mode
    artifact.runtime_status_id = f"runtime-{artifact.stage}"
    artifact.smoke_test_status = "passed" if artifact.status == "succeeded" else "failed"
    if config is not None:
        artifact.adapter_config_id = config.config_id
        artifact.model_family = config.model_family
        artifact.model_checkpoint = config.model_checkpoint
        artifact.model_source = config.model_source
        artifact.usage_constraints = config.license_or_usage
        artifact.preprocessing_summary = config.preprocessing_summary
        artifact.device = config.preferred_device
    artifact.progress_events.extend(runtime_status.progress_events)
    return artifact


def _input_signature(value: Any) -> Any:
    if isinstance(value, dict) and "path" in value:
        return Path(str(value["path"])).name
    return value


def create_baseline_comparison(real_summary: dict[str, Any], fallback_summary: dict[str, Any], output_path: str | Path) -> BaselineComparison:
    for key in ("source_media", "target_speaker_reference"):
        if _input_signature(real_summary.get(key)) != _input_signature(fallback_summary.get(key)):
            raise ValueError(f"cannot compare runs with different {key}")
    if real_summary.get("target_position") != fallback_summary.get("target_position"):
        raise ValueError("cannot compare runs with different target_position")
    differences: list[dict[str, Any]] = []
    for field in ("status", "verification_report_path"):
        if real_summary.get(field) != fallback_summary.get(field):
            differences.append({"field": field, "real_model_value": real_summary.get(field), "fallback_value": fallback_summary.get(field), "notes": None})
    real_stages = {stage.get("stage"): stage for stage in real_summary.get("stages", [])}
    fallback_stages = {stage.get("stage"): stage for stage in fallback_summary.get("stages", [])}
    for stage_name, real_stage in real_stages.items():
        fallback_stage = fallback_stages.get(stage_name, {})
        for field in ("model_family", "path", "duration_seconds", "channel_count", "produced_by", "smoke_test_status"):
            if real_stage.get(field) != fallback_stage.get(field):
                differences.append({"field": f"{stage_name}.{field}", "real_model_value": real_stage.get(field), "fallback_value": fallback_stage.get(field), "notes": None})
    comparison = BaselineComparison(
        comparison_id=f"comparison-{real_summary['run_id']}-vs-{fallback_summary['run_id']}",
        source_run_id=real_summary["run_id"],
        baseline_run_id=fallback_summary["run_id"],
        shared_input_refs={
            "source_media": real_summary["source_media"]["path"],
            "target_speaker_reference": real_summary["target_speaker_reference"]["path"],
            "target_position": real_summary["target_position"],
        },
        real_model_report_path=real_summary.get("verification_report_path") or "",
        fallback_report_path=fallback_summary.get("verification_report_path") or "",
        differences=differences,
    )
    write_json(output_path, comparison.to_dict())
    return comparison
