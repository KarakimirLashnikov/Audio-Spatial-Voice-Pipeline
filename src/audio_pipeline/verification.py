"""Audio contract verification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import wave

import numpy as np

from audio_pipeline.contracts import read_json, StageArtifact, VerificationCheck, VerificationReport, write_json
from audio_pipeline.model_adapters import BaselineComparison, create_baseline_comparison


@dataclass(slots=True)
class AudioInfo:
    path: str
    readable: bool
    duration_seconds: float
    sample_rate_hz: int
    channel_count: int
    non_silent: bool


def read_wav_float(path: str | Path) -> tuple[np.ndarray, int, int]:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_rate = handle.getframerate()
        frames = handle.getnframes()
        raw = handle.readframes(frames)
        width = handle.getsampwidth()
    if width != 2:
        raise ValueError(f"unsupported WAV sample width {width}; expected 16-bit PCM")
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767.0
    if channels > 1:
        data = data.reshape(-1, channels)
    return data, sample_rate, channels


def inspect_audio(path: str | Path) -> AudioInfo:
    audio_path = Path(path)
    if not audio_path.exists():
        return AudioInfo(str(audio_path), False, 0.0, 0, 0, False)
    data, sample_rate, channels = read_wav_float(audio_path)
    frame_count = data.shape[0]
    duration = frame_count / sample_rate if sample_rate else 0.0
    non_silent = bool(np.max(np.abs(data)) > 1e-4) if data.size else False
    return AudioInfo(str(audio_path), True, duration, sample_rate, channels, non_silent)


def _check(condition: bool, name: str, details: str, correction: str) -> VerificationCheck:
    return VerificationCheck(
        name=name,
        status="passed" if condition else "failed",
        mandatory=True,
        details=details,
        actionable_correction=None if condition else correction,
    )


def _verify_model_metadata(artifact: StageArtifact, checks: list[VerificationCheck]) -> None:
    if artifact.produced_by == "real_model":
        checks.append(_check(bool(artifact.model_family), f"{artifact.artifact_type} model family", str(artifact.model_family), "Record model family for real-model artifact."))
        checks.append(_check(bool(artifact.model_checkpoint), f"{artifact.artifact_type} model checkpoint", str(artifact.model_checkpoint), "Record model checkpoint/version for real-model artifact."))
        checks.append(_check(bool(artifact.model_source), f"{artifact.artifact_type} model source", str(artifact.model_source), "Record model source for real-model artifact."))
        checks.append(_check(bool(artifact.preprocessing_summary), f"{artifact.artifact_type} preprocessing", str(artifact.preprocessing_summary), "Record preprocessing summary for real-model artifact."))
        checks.append(_check(bool(artifact.adapter_config_id), f"{artifact.artifact_type} adapter config", str(artifact.adapter_config_id), "Record adapter configuration identifier."))
        checks.append(_check(artifact.smoke_test_status == "passed", f"{artifact.artifact_type} smoke test", str(artifact.smoke_test_status), "Run representative smoke test for real-model artifact."))
    elif artifact.produced_by in {"fallback", "mixed"}:
        checks.append(_check(True, f"{artifact.artifact_type} produced_by", artifact.produced_by, ""))


def verify_artifacts(run_id: str, artifacts: list[StageArtifact], report_path: str | Path) -> VerificationReport:
    checks: list[VerificationCheck] = []
    by_type = {artifact.artifact_type: artifact for artifact in artifacts}
    required_types = ["clean_voice", "acoustic_priors", "spatial_audio"]
    for artifact_type in required_types:
        artifact = by_type.get(artifact_type)
        checks.append(_check(artifact is not None, f"{artifact_type} exists", f"Required artifact type {artifact_type}", f"Produce {artifact_type} artifact."))
        if artifact is None:
            continue
        path = Path(artifact.path)
        checks.append(_check(path.exists(), f"{artifact_type} file exists", str(path), f"Regenerate missing {artifact_type} file."))
        if artifact.format.lower() == "wav" and path.exists():
            try:
                info = inspect_audio(path)
                checks.append(_check(info.readable, f"{artifact_type} readable", str(path), "Write a readable 16-bit PCM WAV file."))
                checks.append(_check(info.non_silent, f"{artifact_type} non-silent", str(path), "Regenerate artifact with non-silent signal."))
                checks.append(_check(info.duration_seconds > 0, f"{artifact_type} duration", f"{info.duration_seconds:.3f}s", "Generate non-empty audio."))
                if artifact_type == "spatial_audio":
                    is_mono_rir = artifact.channel_order and "monaural" in str(artifact.channel_order).lower()
                    if is_mono_rir:
                        checks.append(_check(info.channel_count == 1, "spatial_audio channel count", str(info.channel_count), "Expected mono output for NeRAF RIR convolution."))
                    else:
                        checks.append(_check(info.channel_count == 4, "spatial_audio channel count", str(info.channel_count), "Generate FOA output with 4 channels."))
                    checks.append(_check(bool(artifact.channel_order), "spatial_audio channel order", str(artifact.channel_order), "Declare FOA channel convention/order."))
            except Exception as exc:
                checks.append(_check(False, f"{artifact_type} readable", str(exc), "Regenerate readable WAV artifact."))
        elif artifact.format.lower() == "json" and path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8"))
                checks.append(_check(True, f"{artifact_type} json readable", str(path), ""))
            except Exception as exc:
                checks.append(_check(False, f"{artifact_type} json readable", str(exc), "Write valid JSON."))
        _verify_model_metadata(artifact, checks)
    violations = [check.name for check in checks if check.mandatory and check.status == "failed"]
    report = VerificationReport(
        report_id=f"verification-{run_id}",
        run_id=run_id,
        status="failed" if violations else "passed",
        checks=checks,
        mandatory_contract_violations=violations,
        artifact_contract_summary=artifacts,
        listening_checklist=[
            "Target speaker remains intelligible.",
            "No obvious clipping or silence in final output.",
            "Spatial output matches declared target position convention.",
        ],
        failed_stage="verification" if violations else None,
    )
    write_json(report_path, report.to_dict())
    return report


def verify_run(run_directory: str | Path) -> VerificationReport:
    run_dir = Path(run_directory)
    summary = json.loads((run_dir / "run-summary.json").read_text(encoding="utf-8"))
    artifacts = [StageArtifact(**item) for item in summary.get("stages", [])]
    return verify_artifacts(summary["run_id"], artifacts, run_dir / "verification" / "verification-report.json")


def compare_runs(real_run_directory: str | Path, fallback_run_directory: str | Path) -> BaselineComparison:
    real_dir = Path(real_run_directory)
    fallback_dir = Path(fallback_run_directory)
    real_summary = read_json(real_dir / "run-summary.json")
    fallback_summary = read_json(fallback_dir / "run-summary.json")
    return create_baseline_comparison(real_summary, fallback_summary, real_dir / "baseline-comparison.json")
