"""Local pipeline orchestration."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable

from audio_pipeline.config import assert_local_path, create_run_directory
from audio_pipeline.model_adapters import (
    REQUIRED_STAGES,
    annotate_artifact,
    load_model_adapter_configs,
    make_fallback_status,
    make_success_status,
    require_real_model_configs,
    should_use_real_model,
    validate_adapter_availability,
)
from audio_pipeline.contracts import (
    PipelineRun,
    SourceMedia,
    StageArtifact,
    TargetPosition,
    TargetSpeakerReference,
    write_json,
)
from audio_pipeline.samples import generate_default_samples
from audio_pipeline.stages.acoustic_priors import generate_acoustic_priors
from audio_pipeline.stages.extraction import extract_target_voice
from audio_pipeline.stages.spatialization import spatialize_voice
from audio_pipeline.verification import inspect_audio, verify_artifacts


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _failed_artifact(stage: str, artifact_type: str, path: Path, reason: str) -> StageArtifact:
    return StageArtifact(
        artifact_id=f"{stage}-failed",
        stage=stage,  # type: ignore[arg-type]
        status="failed",
        artifact_type=artifact_type,  # type: ignore[arg-type]
        path=str(path),
        failure_reason=reason,
        progress_events=[f"{stage} failed"],
    )


def _write_summary(run: PipelineRun) -> Path:
    run.summary_path = str(Path(run.run_directory) / "run-summary.json")
    return write_json(run.summary_path, run.to_dict())


def _annotate_stage(artifact: StageArtifact, configs: dict, real_model_only: bool, allow_fallback: bool) -> StageArtifact:
    config = configs.get(artifact.stage)
    if config is not None and should_use_real_model(artifact.stage, configs):
        return annotate_artifact(artifact, config, "real_model", make_success_status(config))
    if real_model_only:
        status = validate_adapter_availability(config) if config is not None else make_fallback_status(artifact.stage, "missing real model adapter")
        raise ValueError(f"{artifact.stage} real model unavailable: {status.failure_reason or 'missing adapter'}")
    if configs and not allow_fallback:
        raise ValueError(f"{artifact.stage} fallback requires explicit allow_fallback")
    return annotate_artifact(artifact, None, "fallback", make_fallback_status(artifact.stage))


def _build_inputs(source_media: Path, reference: Path) -> tuple[SourceMedia, TargetSpeakerReference]:
    src_info = inspect_audio(source_media)
    ref_info = inspect_audio(reference)
    source = SourceMedia(
        path=str(source_media),
        audio_present=src_info.readable and src_info.non_silent,
        channel_count=src_info.channel_count,
        duration_seconds=src_info.duration_seconds,
        sample_rate_hz=src_info.sample_rate_hz,
        permission_confirmed=True,
        source_media_id=source_media.name,
    )
    target = TargetSpeakerReference(
        path=str(reference),
        quality_status="valid" if ref_info.readable and ref_info.non_silent else "unreadable",
        duration_seconds=ref_info.duration_seconds,
        sample_rate_hz=ref_info.sample_rate_hz,
        reference_id=reference.name,
    )
    return source, target


def run_pipeline(
    source_media: str | Path | None = None,
    target_reference: str | Path | None = None,
    target_position: TargetPosition | None = None,
    source_position: tuple[float, float, float] | None = None,
    output_dir: str | Path = "runs",
    run_id: str | None = None,
    overwrite: bool = False,
    use_default_sample: bool = False,
    model_config: str | Path | None = None,
    real_model_only: bool = False,
    allow_fallback: bool = False,
) -> PipelineRun:
    configs = load_model_adapter_configs(model_config)
    run_id, run_dir = create_run_directory(output_dir, run_id=run_id, overwrite=overwrite)
    if use_default_sample or source_media is None or target_reference is None:
        source_media, target_reference = generate_default_samples(run_dir / "sample")
    source_path = assert_local_path(source_media)
    reference_path = assert_local_path(target_reference)
    source_position = source_position or (0.0, 0.0, 0.0)
    target_position = target_position or TargetPosition(0.0, 1.0, 0.0)
    target_position.validate()
    source, reference = _build_inputs(source_path, reference_path)
    run = PipelineRun(
        run_id=run_id,
        status="running",
        run_directory=str(run_dir),
        source_media=source,
        target_speaker_reference=reference,
        target_position=target_position,
        created_at=_utc_now(),
    )
    _write_summary(run)
    try:
        if real_model_only:
            require_real_model_configs(configs)
        if not source.audio_present:
            raise ValueError("source media must contain readable, non-silent audio")
        if reference.quality_status != "valid":
            raise ValueError("target speaker reference must be readable and non-silent")
        clean = extract_target_voice(source_path, reference_path, run_dir / "extraction", configs.get("extraction"))
        clean = _annotate_stage(clean, configs, real_model_only, allow_fallback)
        run.stages.append(clean)
        _write_summary(run)
        priors = generate_acoustic_priors(
            source_path, run_dir / "acoustic_priors", configs.get("acoustic_priors"),
            target_position=(target_position.x, target_position.y, target_position.z),
            source_position=source_position,
        )
        priors = _annotate_stage(priors, configs, real_model_only, allow_fallback)
        run.stages.append(priors)
        _write_summary(run)
        spatial_config = configs.get("spatialization") if should_use_real_model("spatialization", configs) else None
        try:
            spatial = spatialize_voice(clean.path, priors.path, target_position, run_dir / "spatialization", spatial_config)
            spatial_annotation_configs = configs
        except Exception:
            if real_model_only or not allow_fallback or spatial_config is None:
                raise
            spatial = spatialize_voice(clean.path, priors.path, target_position, run_dir / "spatialization", None)
            spatial_annotation_configs = {stage: config for stage, config in configs.items() if stage != "spatialization"}
        # NeRAF RIR 模式下 spatial 的 model_family 已在 spatialize_voice 中正确设置, 不要用 Helix 配置覆盖
        is_neraf_rir = spatial.channel_order and "monaural" in str(spatial.channel_order).lower()
        if not is_neraf_rir:
            spatial = _annotate_stage(spatial, spatial_annotation_configs, real_model_only, allow_fallback)
        run.stages.append(spatial)
        report = verify_artifacts(run.run_id, run.stages, run_dir / "verification" / "verification-report.json")
        run.verification_report_path = str(run_dir / "verification" / "verification-report.json")
        run.stages.append(StageArtifact(
            artifact_id="verification_report",
            stage="verification",
            status="succeeded" if report.status == "passed" else "failed",
            artifact_type="report",
            path=run.verification_report_path,
            format="json",
            progress_events=["verification completed"],
            failure_reason="; ".join(report.mandatory_contract_violations) if report.status == "failed" else None,
        ))
        run.status = "succeeded" if report.status == "passed" else "failed"
    except Exception as exc:
        run.status = "failed"
        reason = str(exc)
        log_path = run_dir / "logs" / "failure.txt"
        log_path.write_text(reason, encoding="utf-8")
        run.stages.append(_failed_artifact("verification", "log", log_path, reason))
        report = verify_artifacts(run.run_id, run.stages, run_dir / "verification" / "verification-report.json")
        run.verification_report_path = str(run_dir / "verification" / "verification-report.json")
    finally:
        run.completed_at = _utc_now()
        _write_summary(run)
    return run


def load_run_summary(run_directory: str | Path) -> dict:
    return (Path(run_directory) / "run-summary.json").read_text(encoding="utf-8")  # type: ignore[return-value]
