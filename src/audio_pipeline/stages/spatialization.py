"""Spatial audio generation stage."""

from __future__ import annotations

from importlib import util
from pathlib import Path
import math

import numpy as np

from audio_pipeline.contracts import StageArtifact, TargetPosition
from audio_pipeline.samples import write_wav
from audio_pipeline.verification import read_wav_float, inspect_audio


def _read_acoustic_scene(acoustic_priors: str | Path) -> str:
    """Read the NeRAF scene name from the scene_config.json adjacent to the RIR.

    The NeRAF adapter writes scene_config.json alongside the generated RIR WAV
    during the acoustic_priors stage.  The file contains:
        {"model_type": "NeRAF", "scene": "<checkpoint_name>"}

    Two lookup paths are tried because ``acoustic_priors`` may point to the
    RIR WAV file itself or to the directory that holds both WAV and config::

        1. <acoustic_priors_parent>/scene_config.json   (WAV sibling)
        2. <acoustic_priors_parent>/acoustic_priors/scene_config.json (nested)

    Returns "" when no config file is found — callers treat this as "unknown
    scene" and proceed without scene-specific logic.
    """
    config_path = Path(acoustic_priors).parent / "scene_config.json"
    if not config_path.exists():
        config_path = Path(acoustic_priors).parent / "acoustic_priors" / "scene_config.json"
    if config_path.exists():
        import json
        return json.loads(config_path.read_text(encoding="utf-8")).get("scene", "")
    return ""


def _process_emptyroom_rir(rir: np.ndarray, sr: int) -> np.ndarray:
    """Apply decay envelope + multi-notch filtering to fix EmptyRoom's anomalous RIR.

    EmptyRoom RIR problems
    ----------------------
    1. Envelope peaks at ~76 ms then stays flat at ~1.0 until ~314 ms —
       no natural decay.  Convolution with this RIR drowns the dry voice in
       continuous reverberation.
    2. Narrow-band room-mode resonances at 317 Hz and 1.5–4.1 kHz create a
       harsh, "screeching" timbre when convolved with broadband speech.

    Fix strategy (applied in order)
    -------------------------------
    a) **Decay envelope (RT60 = 150 ms)** — An exponential decay is applied
       starting from the peak sample, simulating a small furnished room's
       mid-frequency RT60.  RT60 = 150 ms was chosen as a balance: short
       enough to eliminate the unnatural EmptyRoom sustain, long enough to
       retain spatial envelopment.  A shorter RT60 (e.g. 60 ms) would sound
       too dry; longer (e.g. 300 ms) would still sound muddy.

       The factor ``-6.9078`` is ``ln(0.001)``, so ``exp(-6.9078·t / RT60)``
       reaches −60 dB at exactly ``t = RT60``.

       A 10 ms linear crossfade bridges the natural attack (pre-peak) and
       the artificial decay (post-peak) to prevent an audible click: any
       discontinuity shorter than ~5 ms produces a broadband transient.

    b) **Notch filters (Q = 3) at 6 modal frequencies** — Frequencies
       (referenced to 48 kHz): 317, 1582, 2200, 2840, 3475, 4100 Hz.
       These were identified from the EmptyRoom RIR magnitude spectrum as
       narrow peaks exceeding the broadband level by 15–30 dB:

       * 317 Hz — fundamental axial mode of a ~0.5 m dimension
         (half-wavelength in air).
       * 1582 Hz — roughly the 5th harmonic of 317 Hz.
       * 2200–4100 Hz cluster — higher-order axial / tangential modes.

       Q = 3 gives a bandwidth of ``f0 / 3`` (~106 Hz at 317 Hz,
       ~1367 Hz at 4100 Hz), wide enough to capture the full modal peak
       without carving out too much nearby spectral content.  Frequencies
       scale proportionally if the RIR sample rate differs from 48 kHz.

       ``sosfilt`` (second-order sections) is preferred over FFT-based
       filtering here because the RIR is short (~15K samples) and SOS
       filtering is zero-latency with no wrap-around / circular-convolution
       artifacts.

    c) **Renormalization** — The processed RIR is peak-normalized to unit
       amplitude, ensuring consistent gain staging in the downstream
       convolution stage regardless of how much energy the notch filters
       removed.

    Returns
    -------
    np.ndarray (float32)
        Processed RIR with the same length as the input, peak-amplitude = 1.0.
        The original file on disk is **never** modified.
    """
    from scipy.signal import iirnotch, sosfilt

    rir = rir.astype(np.float64)

    # 1. 找到 RIR 峰值位置, 峰值前保持自然起振, 峰值后施加指数衰减
    peak_idx = int(np.argmax(np.abs(rir)))
    rt60 = 0.150  # 150ms RT60 — 保留空间感的同时消除持续共振

    # -6.9078 = ln(0.001): exp(-6.9078 * t / RT60) → -60 dB at t = RT60
    env = np.ones(len(rir), dtype=np.float64)
    post_peak = np.arange(len(rir) - peak_idx, dtype=np.float64)
    decay = np.exp(-6.9078 * post_peak / sr / rt60)
    env[peak_idx:] = decay

    # 峰值附近 10ms 平滑过渡, 避免包络跳变引入咔嗒声
    # 任何 <5ms 的间断都会产生宽频瞬态 → 10ms 交叉淡化是安全选择
    fade_len = int(0.010 * sr)
    start_fade = max(0, peak_idx - fade_len)
    for i in range(start_fade, min(peak_idx + fade_len, len(rir))):
        if i <= peak_idx and peak_idx > start_fade:
            frac = float(i - start_fade) / float(peak_idx - start_fade)
            env[i] = 1.0 - frac * (1.0 - float(decay[0]))

    rir_env = rir * env

    # 2. 多频陷波: 削除 EmptyRoom 的房间模态共振峰
    # Q=3 → 带宽 = f0/3, 足够覆盖共振峰但不过度削除相邻频谱
    # 频率来自 EmptyRoom RIR 频谱实测, 支持非 48kHz 采样率自动缩放
    freq_48k = [317, 1582, 2200, 2840, 3475, 4100]
    freqs = [int(f * sr / 48000) for f in freq_48k] if sr != 48000 else freq_48k
    sos_list = []
    for f0 in freqs:
        if f0 < sr / 2 - 10:  # 离 Nyquist 至少 10Hz, 避免滤波器不稳定
            b, a = iirnotch(f0, Q=3, fs=sr)
            sos_list.append(np.hstack([b, a]))
    if sos_list:
        sos = np.array(sos_list)
        # sosfilt (二阶节级联) 对高阶 IIR 数值稳定, 优于直接 lfilter
        rir_processed = sosfilt(sos, rir_env).astype(np.float32)
    else:
        rir_processed = rir_env.astype(np.float32)

    # 3. 重归一化到单位峰值 — 确保后续卷积阶段增益一致
    peak = np.max(np.abs(rir_processed))
    if peak > 0:
        rir_processed = (rir_processed / peak).astype(np.float32)

    return rir_processed


def _check_rir_health(rir: np.ndarray, sr: int, scene_name: str) -> list[str]:
    """Perform fast health checks on a NeRAF RIR and return warning strings.

    Detects three categories of anomalous RIRs that would degrade the
    convolution result.  All checks are signal-based (scene-agnostic).

    Check 1 — RMS level
        Normal NeRAF RIRs (FurnishedRoom, apartment_*) sit around
        0.005–0.008 RMS.  A threshold of 0.1 is ~12–20× normal and
        catches the EmptyRoom pathology (RMS ≈ 0.69) while leaving
        ample headroom against false positives.

    Check 2 — Envelope decay
        Splits the post-peak amplitude envelope into two halves.
        A healthy RIR's second half drops well below the first half
        (ratio < 0.5).  EmptyRoom stays flat (ratio ≈ 1.0).
        Threshold is 0.75 — only clearly non-decaying RIRs trigger.

    Check 3 — Spectral peakiness
        A single 8K-point FFT is grouped into ~24 coarse bands.
        If any band exceeds the median band by >20 dB, the RIR has
        narrow-band modal dominance (e.g. EmptyRoom's 317 Hz tone).

    Returns an empty list when the RIR passes all checks.
    """
    warnings: list[str] = []

    # --- Guard: invalid data ---
    rir_f64 = rir.astype(np.float64)
    if not np.isfinite(rir_f64).all():
        return [f"[{scene_name}] RIR contains non-finite values (NaN or Inf)."]
    if np.max(np.abs(rir_f64)) < 1e-10:
        return [f"[{scene_name}] RIR is effectively silent (peak < 1e-10)."]

    # ----------------------------------------------------------------
    # Check 1: Overall RMS level
    # Normal NeRAF RIRs: ~0.005–0.008 RMS.  EmptyRoom: 0.69 RMS.
    # >0.1 means the RIR energy is 12–140× normal — it will swamp
    # the dry voice during convolution.
    # ----------------------------------------------------------------
    rms = float(np.sqrt(np.mean(rir_f64 ** 2)))
    if rms > 0.1:
        warnings.append(
            f"[{scene_name}] RIR RMS={rms:.3f} — unusually high "
            f"({rms / 0.006:.0f}x typical). Convolution may overwhelm dry signal."
        )

    # ----------------------------------------------------------------
    # Check 2: Envelope decay after the peak
    # EmptyRoom envelope peaks at ~76 ms then stays flat at ~1.0
    # until ~314 ms.  A normal RIR decays to near-silence.
    # Heuristic: split the post-peak absolute-value envelope at its
    # midpoint.  If the second half hasn't dropped below 25% of the
    # first half, the RIR is effectively not decaying.
    # ----------------------------------------------------------------
    env = np.abs(rir_f64)
    peak_idx = int(np.argmax(env))
    post_peak = env[peak_idx:]

    half = len(post_peak) // 2
    if half > 200:  # need ~4 ms at 48 kHz for meaningful split
        first_mean = float(np.mean(post_peak[:half]))
        second_mean = float(np.mean(post_peak[half:]))
        if first_mean > 1e-9 and second_mean / first_mean > 0.75:
            ratio = second_mean / first_mean
            warnings.append(
                f"[{scene_name}] RIR envelope shows little decay "
                f"(2nd-half/first-half ratio={ratio:.2f}). May cause unnatural sustain."
            )

    # ----------------------------------------------------------------
    # Check 3: Spectral peakiness (narrow-band dominance)
    # A single short FFT, grouped into ~24 coarse bands.  If the
    # loudest band exceeds the median band by >20 dB, the RIR has
    # narrow-band modal dominance (ringing resonance).
    # ----------------------------------------------------------------
    nfft = min(8192, len(rir))
    spec = np.abs(np.fft.rfft(rir_f64, n=nfft))
    n_bins = len(spec)
    if n_bins > 8:
        band_size = max(1, n_bins // 24)  # ~24 bands across Nyquist
        band_energies: list[float] = []
        for start in range(1, n_bins, band_size):  # skip DC (bin 0)
            end = min(start + band_size, n_bins)
            segment = spec[start:end]
            if len(segment) > 0:
                band_energies.append(float(np.mean(segment)))
        if len(band_energies) >= 3:
            band_energies_sorted = sorted(band_energies)
            median_energy = band_energies_sorted[len(band_energies_sorted) // 2]
            max_energy = max(band_energies)
            if median_energy > 1e-12:
                db_ratio = 20.0 * math.log10(max_energy / median_energy)
                if db_ratio > 20.0:
                    freq_bin = int(np.argmax(spec))
                    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
                    dominant_hz = freqs[freq_bin] if freq_bin < len(freqs) else 0.0
                    warnings.append(
                        f"[{scene_name}] RIR spectrum has narrow-band dominance "
                        f"({db_ratio:.0f} dB peak/median, ~{dominant_hz:.0f} Hz). "
                        f"May indicate ringing resonance."
                    )

    return warnings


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
                        output: Path, rir_processor=None) -> list[str]:
    """NeRAF RIR convolution mode: load RIR → [optional preprocess] → resample → FFT convolve.

    Strategy: resample the voice to the RIR's sample rate (NeRAF outputs
    48 kHz) to preserve the high-frequency reflection detail, then perform
    FFT convolution.  Output stays at the RIR sample rate.

    Parameters
    ----------
    rir_processor : callable | None
        Optional callback with signature ``(rir_mono, rir_sr) -> rir_mono``.
        Called on the loaded RIR **before** convolution.  This is the
        extension point for scene-specific RIR fixes (e.g. EmptyRoom's
        decay-envelope repair).  The processor must not change the sample
        rate or channel count — only the sample values.
    """
    from scipy.signal import fftconvolve, resample_poly

    rir_data, rir_sr, rir_ch = read_wav_float(rir_path)
    rir_mono = rir_data[:, 0] if rir_data.ndim == 2 else rir_data

    # 可选 RIR 预处理 (如 EmptyRoom 衰减包络+去共振).
    # 回调模式避免了在卷积函数中硬编码场景特定逻辑.
    if rir_processor is not None:
        rir_mono = rir_processor(rir_mono, rir_sr)

    # 将人声重采样到 RIR 采样率 (保持 RIR 的高频反射特征).
    # 使用有理数重采样 (resample_poly) 而非线性插值: 语音信号的高频成分
    # 需要精确的抗混叠滤波. GCD 确保 up/down 互质, 最小化滤波器的过渡带宽.
    if voice_sr != rir_sr:
        import math
        gcd_val = math.gcd(rir_sr, voice_sr)
        up = rir_sr // gcd_val
        down = voice_sr // gcd_val
        mono = resample_poly(mono.astype(np.float64), up, down).astype(np.float32)

    # FFT 卷积: scipy.signal.fftconvolve 对长序列使用 overlap-add,
    # 复杂度 O(N log N) vs 直接卷积 O(N²).
    spatialized = fftconvolve(mono.astype(np.float64), rir_mono.astype(np.float64))
    spatialized = spatialized[:len(mono) + len(rir_mono) - 1]  # 标准卷积长度
    spatialized = np.clip(spatialized.astype(np.float32), -1.0, 1.0)  # 防止溢出

    # Normalize 到 -0.5 dBFS, 为后续 Helix 处理留余量
    peak = np.max(np.abs(spatialized)) or 1.0
    spatialized = (spatialized / peak * 0.95).astype(np.float32)

    write_wav(output, spatialized, sample_rate=rir_sr, channels=1)

    return [
        "spatialization NeRAF RIR mode started",
        f"NeRAF RIR loaded: {rir_path.name} ({rir_sr}Hz, {rir_ch}ch)",
        f"Voice resampled {voice_sr}Hz → {rir_sr}Hz, FFT convolution: "
        f"voice({len(mono)}) ⊛ rir({len(rir_mono)}) → spatialized({len(spatialized)})",
        "spatialization NeRAF RIR mode completed",
    ]


def spatialize_voice(clean_voice: str | Path, acoustic_priors: str | Path, target_position: TargetPosition, output_dir: str | Path, model_config=None) -> StageArtifact:
    """Spatialize clean voice audio into First-Order Ambisonics (FOA).

    Supports three operational modes selected automatically:

    1. **NeRAF RIR mode** (``acoustic_priors`` is a ``.wav`` file):
       a) Read the scene name from scene_config.json.
       b) Run RIR health checks — emit warnings for abnormal RIRs via
          progress_events.
       c) If EmptyRoom: preprocess the RIR to fix its non-decaying
          envelope and modal resonances.  Other scenes use the RIR as-is.
       d) Convolve the (possibly preprocessed) RIR with the clean voice
          using FFT convolution.
       e) Pass the convolved mono result through Helix v0.7 to render
          FOA, or fall back to deterministic panning if Helix is
          unavailable.
       Output: 4-channel FOA WAV at the RIR sample rate.

    2. **Helix-only mode** (model_config is Helix, no RIR provided):
       Run Helix v0.7 directly on the mono voice to produce FOA.
       Output: 4-channel FOA WAV at 24 kHz.

    3. **Deterministic fallback** (no model config, no RIR):
       Create basic FOA channels from the target position using simple
       amplitude panning (SN3D normalization).
       Output: 4-channel FOA WAV at the voice sample rate.

    All warnings and progress messages are collected in the returned
    ``StageArtifact.progress_events`` list.
    """
    priors_path = Path(acoustic_priors)
    samples, sample_rate, _channels = read_wav_float(clean_voice)
    mono = samples[:, 0] if samples.ndim == 2 else samples
    output = Path(output_dir) / "target_spatial_foa.wav"
    progress_events: list[str]

    # NeRAF RIR 模式: [RIR 健康检查] → [EmptyRoom 修复] → RIR 卷积 → Helix FOA 空间化
    if priors_path.suffix.lower() in (".wav",) and priors_path.exists():
        _scene = _read_acoustic_scene(acoustic_priors)

        # --- RIR 健康检查 (所有 NeRAF 场景) ---
        # 在卷积前检测 RIR 异常: RMS 过高、包络不衰减、窄带共振.
        # 健康 RIR (FurnishedRoom, apartment_*) 返回空列表跳过.
        _rir_data, _rir_sr, _ = read_wav_float(priors_path)
        _rir_mono = _rir_data[:, 0] if _rir_data.ndim == 2 else _rir_data
        health_warnings = _check_rir_health(_rir_mono, _rir_sr, _scene)

        # EmptyRoom 场景的 RIR 包络不衰减+多频共振, 需在卷积前处理 RIR 本身.
        # 其他场景 (FurnishedRoom, apartment_*) 的 RIR 正常, 不自动修复.
        if _scene == "EmptyRoom":
            rir_processor = _process_emptyroom_rir
            progress_events_extra = health_warnings + [
                "EmptyRoom: RIR decay envelope (RT60=150ms) + multi-notch (317Hz-4.1kHz)"
            ]
        else:
            rir_processor = None
            progress_events_extra = health_warnings

        # Step A: 用 (可能已处理的) NeRAF RIR 做卷积, 得到带真实混响的单声道
        rir_progress = _rirmode_spatialize(mono, sample_rate, priors_path,
                                           output_dir / "_rir_convolved.wav",
                                           rir_processor=rir_processor)
        progress_events = progress_events_extra + rir_progress

        # Step B: 用 Helix 把卷积结果渲染成 FOA
        rir_mono, rir_sr, _ = read_wav_float(output_dir / "_rir_convolved.wav")
        rir_mono_1d = rir_mono[:, 0] if rir_mono.ndim == 2 else rir_mono
        if model_config is not None and model_config.model_family == "Helix":
            helix_progress = _run_helix_v07(rir_mono_1d, rir_sr, target_position, output, model_config)
            progress_events += helix_progress
            helix_used = True
        else:
            # 没有 Helix 配置 → 用确定性 FOA 做空间定位
            foa = _deterministic_foa(rir_mono_1d, target_position)
            write_wav(output, foa, sample_rate=rir_sr, channels=4)
            progress_events.append("spatialization deterministic FOA fallback completed")
            helix_used = False

        info = inspect_audio(output)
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
            channel_order="FOA ACN/SN3D (W,Y,Z,X) — NeRAF RIR + Helix FOA" if helix_used else "NeRAF RIR + deterministic FOA",
            model_family="NeRAF + Helix" if helix_used else "NeRAF (RIR) + fallback FOA",
            model_checkpoint="NeRAF+Helix" if helix_used else "NeRAF-RIR-fallback",
            model_source="https://github.com/AmandineBtto/NeRAF + https://huggingface.co/soundsol/helix-v0.7",
            usage_constraints="CC-BY-NC-SA-4.0 + CC BY 4.0",
            preprocessing_summary="NeRAF RIR convolution → Helix FOA spatialization (cascaded).",
            device=model_config.preferred_device if model_config else "cpu",
            progress_events=progress_events,
        )

    elif model_config is not None and model_config.model_family == "Helix":
        progress_events = _run_helix_v07(mono, sample_rate, target_position, output, model_config)
    else:
        del acoustic_priors
        foa = _deterministic_foa(mono, target_position)
        write_wav(output, foa, sample_rate=sample_rate, channels=4)
        progress_events = ["spatialization started", "spatialization completed"]
    info = inspect_audio(output)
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
