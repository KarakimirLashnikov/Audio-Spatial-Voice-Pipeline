"""Target-speaker extraction stage."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from audio_pipeline.contracts import StageArtifact
from audio_pipeline.samples import write_wav
from audio_pipeline.samples import write_wav


# ---------------------------------------------------------------------------
# ClearVoice singleton (lazy init, auto-downloads model on first call)
# ---------------------------------------------------------------------------
_CLEARVOICE_MODEL = None


def _get_clearvoice_model(device: str = "cpu"):
    """Lazy-load the ClearVoice MossFormer2_SE_48K speech enhancement model."""
    global _CLEARVOICE_MODEL
    if _CLEARVOICE_MODEL is None:
        from clearvoice import ClearVoice
        _CLEARVOICE_MODEL = ClearVoice("speech_enhancement", ["MossFormer2_SE_48K"])
        # Force the model onto the requested device by overriding args
        if device == "cpu":
            _CLEARVOICE_MODEL.models[0].args.use_cuda = 0
    return _CLEARVOICE_MODEL


def _run_clearvoice_extraction(source_audio: np.ndarray, sample_rate: int, output: Path, model_config) -> list[str]:
    """Run ClearVoice MossFormer2_SE_48K speech enhancement on the source audio.

    Uses 48kHz model to preserve full bandwidth — critical for downstream
    spatialization with NeRAF 48kHz RIRs.
    """
    device = model_config.preferred_device
    cv = _get_clearvoice_model(device=device)

    # ClearVoice expects (batch, samples) float32 tensor/ndarray
    mono = source_audio if source_audio.ndim == 1 else source_audio[:, 0]
    input_tensor = np.expand_dims(mono.astype(np.float32), axis=0)

    # Run enhancement
    enhanced = cv(input_tensor)
    enhanced_mono = np.asarray(enhanced, dtype=np.float32).squeeze()

    # MossFormer2_SE_48K outputs at 48kHz
    write_wav(output, enhanced_mono, sample_rate=48000, channels=1)
    return [
        "extraction ClearVoice MossFormer2_SE_48K started",
        f"source {sample_rate}Hz -> enhanced 48000Hz",
        "extraction ClearVoice completed",
    ]


def extract_target_voice(source_media: str | Path, reference: str | Path, output_dir: str | Path, model_config=None) -> StageArtifact:
    output = Path(output_dir) / "clean_target_voice.wav"
    output.parent.mkdir(parents=True, exist_ok=True)

    import soundfile as sf
    samples, sample_rate = sf.read(str(source_media))
    if samples.ndim > 1:
        samples = samples[:, 0]  # stereo → mono
    samples = samples.astype(np.float32)

    if model_config is not None and model_config.model_family == "ClearerVoice":
        # MossFormer2_SE_48K 原生支持 48kHz，无需手动重采样
        progress_events = _run_clearvoice_extraction(samples, sample_rate, output, model_config)
    else:
        del reference  # fallback 原样复制, 保持原始采样率
        import shutil
        shutil.copyfile(source_media, output)
        progress_events = ["extraction started", "extraction completed"]

    import soundfile as _sf
    info_data = _sf.info(str(output))
    info = type("AudioInfo", (), {
        "duration_seconds": info_data.duration,
        "sample_rate_hz": info_data.samplerate,
        "channel_count": info_data.channels,
    })()
    if model_config is not None:
        return StageArtifact(
            artifact_id="clean_voice",
            stage="extraction",
            status="succeeded",
            artifact_type="clean_voice",
            path=str(output),
            format="wav",
            duration_seconds=info.duration_seconds,
            sample_rate_hz=info.sample_rate_hz,
            channel_count=info.channel_count,
            model_family=model_config.model_family,
            model_checkpoint=model_config.model_checkpoint,
            model_source=model_config.model_source,
            usage_constraints=model_config.license_or_usage,
            preprocessing_summary=model_config.preprocessing_summary,
            device=model_config.preferred_device,
            progress_events=progress_events,
        )
    return StageArtifact(
        artifact_id="clean_voice",
        stage="extraction",
        status="succeeded",
        artifact_type="clean_voice",
        path=str(output),
        format="wav",
        duration_seconds=info.duration_seconds,
        sample_rate_hz=info.sample_rate_hz,
        channel_count=info.channel_count,
        model_family="deterministic-fallback-extractor",
        model_checkpoint="local-v1",
        model_source="built-in",
        usage_constraints="local verification only",
        preprocessing_summary="Copied source monaural audio as clean target voice fallback.",
        device="cpu",
        progress_events=progress_events,
    )
