"""Spatial audio generation stage."""

from __future__ import annotations

from importlib import util
from pathlib import Path
import math

import numpy as np

from audio_pipeline.contracts import StageArtifact, TargetPosition
from audio_pipeline.samples import write_wav
from audio_pipeline.verification import read_wav_float, inspect_audio


def _target_position_to_spherical(target_position: TargetPosition) -> tuple[float, float, float]:
    horizontal = (target_position.x ** 2 + target_position.y ** 2) ** 0.5
    distance = max((horizontal ** 2 + target_position.z ** 2) ** 0.5, 1.0)
    azimuth = math.degrees(math.atan2(target_position.x, target_position.y))
    elevation = math.degrees(math.atan2(target_position.z, horizontal)) if horizontal else 90.0 if target_position.z > 0 else -90.0 if target_position.z < 0 else 0.0
    return azimuth, elevation, distance


def _deterministic_foa(mono: np.ndarray, target_position: TargetPosition) -> np.ndarray:
    # Deterministic FOA fallback, ACN/SN3D order: W, Y, Z, X.
    distance = max((target_position.x ** 2 + target_position.y ** 2 + target_position.z ** 2) ** 0.5, 1.0)
    w = mono * 0.7071
    y = mono * (target_position.y / distance) * 0.5
    z = mono * (target_position.z / distance) * 0.5
    x = mono * (target_position.x / distance) * 0.5
    return np.stack([w, y, z, x], axis=1)


def _load_helix_model(asset_path: Path, device: str):
    model_file = asset_path / "helix_model.py" if asset_path.is_dir() else asset_path.with_name("helix_model.py")
    model_dir = asset_path if asset_path.is_dir() else asset_path.parent
    if not model_file.exists():
        raise FileNotFoundError(f"Helix model code not found: {model_file}")
    spec = util.spec_from_file_location("audio_pipeline_local_helix_model", model_file)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load Helix model module from {model_file}")
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.HelixModel.from_pretrained(model_dir, device=device)


def _helix_to_pipeline_order(helix_foa: np.ndarray) -> np.ndarray:
    # Helix returns channel-first W,X,Y,Z; the pipeline writes sample-first W,Y,Z,X.
    if helix_foa.ndim != 2:
        raise ValueError(f"Helix FOA output must be 2D, got shape {helix_foa.shape}")
    if helix_foa.shape[0] == 4:
        w, x, y, z = helix_foa[0], helix_foa[1], helix_foa[2], helix_foa[3]
    elif helix_foa.shape[1] == 4:
        w, x, y, z = helix_foa[:, 0], helix_foa[:, 1], helix_foa[:, 2], helix_foa[:, 3]
    else:
        raise ValueError(f"Helix FOA output must have 4 channels, got shape {helix_foa.shape}")
    return np.stack([w, y, z, x], axis=1)


def _run_helix_v07(mono: np.ndarray, sample_rate: int, target_position: TargetPosition, output: Path, model_config) -> list[str]:
    """Run the local Helix v0.7 model and write pipeline-order FOA."""
    asset_path = Path(model_config.local_asset_path)
    if not asset_path.exists():
        raise FileNotFoundError(f"Helix v0.7 local asset not found: {asset_path}")
    azimuth, elevation, distance = _target_position_to_spherical(target_position)
    device = model_config.preferred_device
    model = _load_helix_model(asset_path, device=device)
    helix_foa = model.spatialize_custom(
        mono,
        azimuth=azimuth,
        elevation=elevation,
        distance=distance,
        sample_rate=sample_rate,
    )
    foa = _helix_to_pipeline_order(np.asarray(helix_foa, dtype=np.float32))
    write_wav(output, foa, sample_rate=24_000, channels=4)
    return [
        "spatialization Helix v0.7 started",
        f"target mapped to azimuth={azimuth:.2f}, elevation={elevation:.2f}, distance={distance:.2f}",
        "Helix output reordered from W,X,Y,Z to FOA ACN/SN3D W,Y,Z,X",
        "spatialization Helix v0.7 completed",
    ]


def _rirmode_spatialize(mono: np.ndarray, voice_sr: int, rir_path: Path,
                        output: Path) -> list[str]:
    """NeRAF RIR 卷积模式: 加载 RIR → 重采样 → FFT 卷积 → 空间化输出。

    Args:
        mono: 纯净人声 (1D)
        voice_sr: 人声采样率 (Hz)
        rir_path: NeRAF 生成的 RIR WAV 文件
        output: 输出 WAV 路径
    """
    from scipy.signal import fftconvolve, resample_poly

    rir_data, rir_sr, rir_ch = read_wav_float(rir_path)
    rir_mono = rir_data[:, 0] if rir_data.ndim == 2 else rir_data

    # 重采样 RIR 到人声采样率
    if rir_sr != voice_sr:
        import math
        gcd_val = math.gcd(voice_sr, rir_sr)
        up = voice_sr // gcd_val
        down = rir_sr // gcd_val
        rir_mono = resample_poly(rir_mono.astype(np.float64), up, down).astype(np.float32)

    # FFT 卷积
    spatialized = fftconvolve(mono.astype(np.float64), rir_mono.astype(np.float64))
    spatialized = spatialized[:len(mono) + len(rir_mono) - 1]
    spatialized = np.clip(spatialized.astype(np.float32), -1.0, 1.0)

    # Normalize
    peak = np.max(np.abs(spatialized)) or 1.0
    spatialized = (spatialized / peak * 0.95).astype(np.float32)

    write_wav(output, spatialized, sample_rate=voice_sr, channels=1)

    return [
        "spatialization NeRAF RIR mode started",
        f"NeRAF RIR loaded: {rir_path.name} ({rir_sr}Hz → {voice_sr}Hz, {rir_ch}ch)",
        f"FFT convolution: voice({len(mono)}) ⊛ rir({len(rir_mono)}) → spatialized({len(spatialized)})",
        "spatialization NeRAF RIR mode completed",
    ]


def spatialize_voice(clean_voice: str | Path, acoustic_priors: str | Path, target_position: TargetPosition, output_dir: str | Path, model_config=None) -> StageArtifact:
    priors_path = Path(acoustic_priors)
    samples, sample_rate, _channels = read_wav_float(clean_voice)
    mono = samples[:, 0] if samples.ndim == 2 else samples
    output = Path(output_dir) / "target_spatial_foa.wav"
    progress_events: list[str]
    used_rir_mode = False

    # 检测 NeRAF RIR 模式: acoustic_priors 是 WAV 文件 (非 JSON)
    if priors_path.suffix.lower() in (".wav",) and priors_path.exists():
        progress_events = _rirmode_spatialize(mono, sample_rate, priors_path, output)
        used_rir_mode = True
    elif model_config is not None and model_config.model_family == "Helix":
        progress_events = _run_helix_v07(mono, sample_rate, target_position, output, model_config)
    else:
        del acoustic_priors
        foa = _deterministic_foa(mono, target_position)
        write_wav(output, foa, sample_rate=sample_rate, channels=4)
        progress_events = ["spatialization started", "spatialization completed"]
    info = inspect_audio(output)
    if used_rir_mode:
        return StageArtifact(
            artifact_id="spatial_audio",
            stage="spatialization",
            status="succeeded",
            artifact_type="spatial_audio",
            path=str(output),
            format="wav",
            duration_seconds=info.duration_seconds,
            sample_rate_hz=info.sample_rate_hz,
            channel_count=info.channel_count,
            channel_order="monaural (NeRAF RIR convolution)",
            model_family="NeRAF (RIR convolution)",
            model_checkpoint="NeRAF-EmptyRoom-ICLR2025",
            model_source="https://github.com/AmandineBtto/NeRAF",
            usage_constraints="CC-BY-NC-SA-4.0",
            preprocessing_summary="FFT convolution of clean voice with NeRAF-generated RIR from pre-trained EmptyRoom scene.",
            device="cpu",
            progress_events=progress_events,
        )
    if model_config is not None:
        return StageArtifact(
            artifact_id="spatial_audio",
            stage="spatialization",
            status="succeeded",
            artifact_type="spatial_audio",
            path=str(output),
            format="wav",
            duration_seconds=info.duration_seconds,
            sample_rate_hz=info.sample_rate_hz,
            channel_count=info.channel_count,
            channel_order="FOA ACN/SN3D (W,Y,Z,X)",
            model_family=model_config.model_family,
            model_checkpoint=model_config.model_checkpoint,
            model_source=model_config.model_source,
            usage_constraints=model_config.license_or_usage,
            preprocessing_summary=model_config.preprocessing_summary,
            device=model_config.preferred_device,
            progress_events=progress_events,
        )
    return StageArtifact(
        artifact_id="spatial_audio",
        stage="spatialization",
        status="succeeded",
        artifact_type="spatial_audio",
        path=str(output),
        format="wav",
        duration_seconds=info.duration_seconds,
        sample_rate_hz=info.sample_rate_hz,
        channel_count=info.channel_count,
        channel_order="FOA ACN/SN3D (W,Y,Z,X)",
        model_family="deterministic-fallback-spatializer",
        model_checkpoint="local-v1",
        model_source="built-in",
        usage_constraints="local verification only",
        preprocessing_summary="Generated deterministic FOA channels from target position.",
        device="cpu",
        progress_events=progress_events,
    )
