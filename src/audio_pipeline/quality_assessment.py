"""Acoustic quality assessment — metric computation + self-contained HTML report generation.

用法:
    from audio_pipeline.quality_assessment import generate_quality_report
    report_path = generate_quality_report("runs/<run-id>", reference_audio="ref.wav")
"""

from __future__ import annotations

import base64
import io
import json
import math
import sys
import wave
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import resample_poly, stft
from scipy.ndimage import uniform_filter1d

# ---------------------------------------------------------------------------
# 阈值配置 (与 contracts/metric-thresholds.schema.json 同步)
# ---------------------------------------------------------------------------

THRESHOLDS: dict[str, dict[str, dict[str, Any]]] = {
    "extraction": {
        "snr_improvement_db": {
            "pass_min": 3.0, "warn_min": 0.0,
            "description": "SNR improvement (output - input) in dB",
            "suggestions": {
                "low": "ClearerVoice may not be improving the signal. Check that the model loaded correctly and the input contains audible speech.",
            },
        },
        "segsnr_db": {
            "pass_min": 2.0, "warn_min": 0.0,
            "description": "Segmental SNR averaged over 20ms frames in dB",
            "suggestions": {
                "low": "Frame-level SNR is low. The extraction may be introducing artifacts or failing to suppress noise segments.",
            },
        },
        "pearson_correlation": {
            "pass_min": 0.7, "warn_min": 0.4,
            "description": "Pearson correlation between output and reference",
            "suggestions": {
                "low": "Low correlation with reference. The extracted voice may not match the target speaker. Verify that the reference belongs to the same speaker as the source.",
            },
        },
    },
    "acoustic_priors": {
        "rt60_s": {
            "pass_range": [0.1, 2.0], "warn_below": 0.05, "warn_above": 5.0,
            "description": "Reverberation time RT60 (seconds)",
            "suggestions": {
                "low": "RT60 is unusually short. The RIR may not contain meaningful room acoustics. Check that the NeRAF scene checkpoint loaded correctly.",
                "high": "RT60 is very long (> 5s). This may indicate the RIR has a high noise floor or the decay was measured incorrectly.",
            },
        },
        "edt_s": {
            "pass_range": [0.05, 1.5], "warn_below": 0.02, "warn_above": 3.0,
            "description": "Early decay time EDT (seconds)",
            "suggestions": {
                "low": "EDT is extremely short. Early reflections may be absent.",
                "high": "EDT is very long. The initial decay slope is shallow, suggesting a large or highly reflective space.",
            },
        },
        "c50_db": {
            "pass_min": -8.0, "warn_min": -15.0,
            "description": "Clarity index C50 (dB)",
            "suggestions": {
                "low": "C50 is low. Speech clarity may be poor — late reverberation dominates early energy. Consider moving the listener closer to the source.",
            },
        },
        "drr_db": {
            "pass_min": -10.0, "warn_min": -20.0,
            "description": "Direct-to-reverberant ratio DRR (dB)",
            "suggestions": {
                "low": "DRR is very low. The direct sound may be buried in reverberation. Try moving the listener closer to the source or selecting a smaller scene.",
            },
        },
    },
    "spatialization": {
        "rms_dbfs": {
            "pass_range": [-40.0, 0.0], "warn_below": -60.0,
            "description": "RMS energy (dBFS)",
            "suggestions": {
                "low": "RMS energy is near silence. The spatialized output may contain no usable signal.",
            },
        },
        "peak_dbfs": {
            "pass_range": [-20.0, 0.0], "warn_below": -40.0,
            "description": "Peak amplitude (dBFS)",
            "suggestions": {
                "low": "Peak amplitude is very low. The spatialized output may be severely attenuated.",
            },
        },
        "crest_factor_db": {
            "pass_max": 20.0, "warn_above": 25.0,
            "description": "Crest factor (peak/RMS ratio in dB)",
            "suggestions": {
                "high": "High crest factor detected. The spatialized output may contain transient artifacts or be under-normalized.",
            },
        },
        "tail_duration_s": {
            "pass_min": 0.05, "warn_min": 0.01,
            "description": "Estimated convolution tail duration (seconds)",
            "suggestions": {
                "low": "No detectable convolution tail. The RIR convolution may not have been applied. Check that the acoustic priors stage produced a real RIR WAV.",
            },
        },
    },
}


# ---------------------------------------------------------------------------
# 指标计算
# ---------------------------------------------------------------------------

def _db(x: np.ndarray, eps: float = 1e-10) -> np.ndarray:
    return 20.0 * np.log10(np.maximum(np.abs(x), eps))


def _dbfs(x: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    return float(20.0 * math.log10(max(rms, 1e-10)))


def _to_mono(a: np.ndarray) -> np.ndarray:
    """安全转单声道."""
    if a.ndim > 1:
        return a[:, 0]
    return a


def compute_snr_improvement(clean_output: np.ndarray, reference: np.ndarray,
                            noisy_input: np.ndarray | None = None) -> dict[str, Any]:
    """计算输出 vs 参考的 SNR 改善。"""
    ref = _to_mono(reference.astype(np.float64))
    out = _to_mono(clean_output.astype(np.float64))
    min_len = min(len(ref), len(out))
    ref, out = ref[:min_len], out[:min_len]

    residual = out - ref
    sig_var = float(np.var(ref))
    noise_var = float(np.var(residual))
    snr_out = 10.0 * math.log10(max(sig_var / max(noise_var, 1e-15), 1e-15))
    result = {"snr_output_db": round(snr_out, 1)}

    if noisy_input is not None:
        n_in = _to_mono(noisy_input.astype(np.float64)[:min_len])
        residual_in = n_in - ref
        noise_var_in = float(np.var(residual_in))
        snr_in = 10.0 * math.log10(max(sig_var / max(noise_var_in, 1e-15), 1e-15))
        improvement = snr_out - snr_in
        result["snr_input_db"] = round(snr_in, 1)
        result["snr_improvement_db"] = round(improvement, 1)
    else:
        result["snr_improvement_db"] = result["snr_output_db"]

    return result


def compute_segsnr(clean_output: np.ndarray, reference: np.ndarray,
                   frame_ms: float = 20.0, sample_rate: int = 16000) -> dict[str, Any]:
    """计算分段 SNR (20ms 不重叠帧)。静音帧 (RMS < -60 dBFS) 排除。"""
    ref = _to_mono(reference.astype(np.float64))
    out = _to_mono(clean_output.astype(np.float64))
    min_len = min(len(ref), len(out))
    ref, out = ref[:min_len], out[:min_len]

    frame_samples = max(int(frame_ms * sample_rate / 1000.0), 1)
    num_frames = len(ref) // frame_samples
    if num_frames < 2:
        return {"segsnr_db": None, "segsnr_frames_used": 0, "segsnr_frames_skipped": 0, "segsnr_note": "Audio too short for SegSNR"}

    seg_snrs = []
    skipped = 0
    for i in range(num_frames):
        r = ref[i * frame_samples:(i + 1) * frame_samples]
        o = out[i * frame_samples:(i + 1) * frame_samples]
        rms = float(np.sqrt(np.mean(r ** 2)))
        if rms < 1e-6:  # < -60 dBFS
            skipped += 1
            continue
        noise = o - r
        ns = float(np.var(noise))
        rs = float(np.var(r))
        seg_snrs.append(10.0 * math.log10(max(rs / max(ns, 1e-15), 1e-15)))

    if not seg_snrs:
        return {"segsnr_db": None, "segsnr_frames_used": 0, "segsnr_frames_skipped": skipped, "segsnr_note": "All frames silent"}

    return {"segsnr_db": round(float(np.mean(seg_snrs)), 1),
            "segsnr_frames_used": len(seg_snrs), "segsnr_frames_skipped": skipped}


def compute_pearson_correlation(clean_output: np.ndarray, reference: np.ndarray) -> dict[str, Any]:
    """计算 Pearson 相关系数。"""
    ref = _to_mono(reference.astype(np.float64))
    out = _to_mono(clean_output.astype(np.float64))
    min_len = min(len(ref), len(out))
    ref, out = ref[:min_len], out[:min_len]

    if np.std(ref) < 1e-10 or np.std(out) < 1e-10:
        return {"pearson_r": 0.0, "pearson_note": "Near-constant signal"}

    r = float(np.corrcoef(ref, out)[0, 1])
    return {"pearson_r": round(r, 4) if not math.isnan(r) else 0.0}


def compute_rt60_edt(rir: np.ndarray, sample_rate: int) -> dict[str, Any]:
    """Schröder 反向积分法计算 RT60 和 EDT。"""
    rir = rir.astype(np.float64)
    if rir.ndim > 1:
        rir = rir[:, 0]

    # 找到峰值
    peak_idx = int(np.argmax(np.abs(rir)))
    rir_from_peak = rir[peak_idx:]

    # Schröder 反向累积
    squared = rir_from_peak ** 2
    sch = np.cumsum(squared[::-1])[::-1]
    sch_db = 10.0 * np.log10(np.maximum(sch, 1e-15))
    sch_db -= sch_db[0]  # 归一化到 0 dB 在峰值

    # 平滑
    sch_smooth = uniform_filter1d(sch_db.astype(np.float64), size=max(int(sample_rate * 0.01), 3))

    result: dict[str, Any] = {"schroder_curve": sch_smooth.tolist(), "schroder_time": (np.arange(len(sch_smooth)) / sample_rate).tolist()}

    # EDT: -0 到 -10 dB 斜率 × 6
    idx_0 = 0
    idx_m10 = int(np.argmax(sch_smooth <= -10.0)) if np.any(sch_smooth <= -10.0) else -1
    if idx_m10 > idx_0 + 1:
        edt_time = (idx_m10 - idx_0) / sample_rate
        result["edt_s"] = round(edt_time * 6.0, 4)
    else:
        result["edt_s"] = None
        result["edt_note"] = "Decay curve did not reach -10 dB within the RIR duration"

    # RT60: 线性回归在 -5 dB 到 -25 dB 区间
    idx_m5 = int(np.argmax(sch_smooth <= -5.0)) if np.any(sch_smooth <= -5.0) else 0
    idx_m25 = int(np.argmax(sch_smooth <= -25.0)) if np.any(sch_smooth <= -25.0) else -1
    if idx_m25 > idx_m5 + 2:
        x = np.arange(idx_m5, idx_m25 + 1, dtype=np.float64) / sample_rate
        y = sch_smooth[idx_m5:idx_m25 + 1]
        slope, intercept = np.polyfit(x, y, 1)
        if slope < -0.01:
            rt60 = -60.0 / slope
            result["rt60_s"] = round(rt60, 4)
            result["rt60_slope_db_per_s"] = round(float(slope), 1)
        else:
            result["rt60_s"] = None
            result["rt60_note"] = "Decay slope too shallow for RT60 estimate"
    else:
        result["rt60_s"] = None
        result["rt60_note"] = "Decay curve did not reach -25 dB within the RIR duration"

    return result


def compute_c50(rir: np.ndarray, sample_rate: int) -> dict[str, Any]:
    """计算清晰度指数 C50 (dB)。"""
    rir = rir.astype(np.float64)
    if rir.ndim > 1:
        rir = rir[:, 0]
    peak_idx = int(np.argmax(np.abs(rir)))
    rir_from_peak = rir[peak_idx:]

    t50_samples = int(0.05 * sample_rate)
    if len(rir_from_peak) <= t50_samples:
        return {"c50_db": None, "c50_note": "RIR too short for C50"}

    early = np.sum(rir_from_peak[:t50_samples] ** 2)
    late = np.sum(rir_from_peak[t50_samples:] ** 2)
    if late < 1e-15:
        return {"c50_db": None, "c50_note": "No late energy"}
    return {"c50_db": round(float(10.0 * math.log10(max(early / late, 1e-15))), 1)}


def compute_drr(rir: np.ndarray, sample_rate: int) -> dict[str, Any]:
    """计算直达混响比 DRR (dB)。"""
    rir = rir.astype(np.float64)
    if rir.ndim > 1:
        rir = rir[:, 0]
    peak_idx = int(np.argmax(np.abs(rir)))
    peak_val = rir[peak_idx]

    # 在峰值后 5-50ms 内找第一个包络极小值作为混响声起始
    search_start = peak_idx + int(0.005 * sample_rate)
    search_end = peak_idx + int(0.05 * sample_rate)
    search_end = min(search_end, len(rir))

    if search_end <= search_start + 3:
        tail_start = peak_idx + int(0.01 * sample_rate)
    else:
        # 用移动 RMS 包络找极小值
        window = int(0.002 * sample_rate)  # 2ms window
        if window < 2:
            window = 2
        envelope = np.array([np.sqrt(np.mean(rir[max(0, i - window):min(len(rir), i + window)] ** 2))
                             for i in range(search_start, search_end)])
        min_idx = int(np.argmin(envelope))
        tail_start = search_start + min_idx

    tail_start = min(tail_start, len(rir) - 1)
    if tail_start <= peak_idx + 1:
        return {"drr_db": None, "drr_note": "Cannot separate direct from reverberant"}

    peak_power = float(peak_val ** 2)
    tail_power = float(np.mean(rir[tail_start:] ** 2))
    if tail_power < 1e-15:
        return {"drr_db": None, "drr_note": "No reverberant energy"}

    return {"drr_db": round(float(10.0 * math.log10(max(peak_power / tail_power, 1e-15))), 1),
            "drr_tail_start_ms": round((tail_start - peak_idx) / sample_rate * 1000, 1)}


def compute_signal_stats(audio: np.ndarray, sample_rate: int) -> dict[str, Any]:
    """计算 RMS、峰值、波峰因数、尾部长。"""
    a = audio.astype(np.float64)
    if a.ndim > 1:
        a = a[:, 0]

    rms_val = float(np.sqrt(np.mean(a ** 2)))
    peak_val = float(np.max(np.abs(a)))
    rms_db = float(20.0 * math.log10(max(rms_val, 1e-10)))
    peak_db = float(20.0 * math.log10(max(peak_val, 1e-10)))
    crest = peak_db - rms_db if rms_val > 1e-10 else 0.0

    # 尾部长: 最后一个 > -20 dBFS 的峰到降至 -60 dBFS 以下
    env = uniform_filter1d(np.abs(a), size=max(int(sample_rate * 0.01), 3))
    env_db = 20.0 * np.log10(np.maximum(env, 1e-10))
    last_peak = int(np.argmax(env_db > -20.0)) if np.any(env_db > -20.0) else 0
    # 从末尾倒数找
    for i in range(len(env_db) - 1, -1, -1):
        if env_db[i] > -20.0:
            last_peak = i
            break

    tail_samples = 0
    for i in range(last_peak, len(env_db)):
        if env_db[i] < -60.0:
            tail_samples = i - last_peak
            break
    if tail_samples == 0 and last_peak < len(env_db) - 1:
        tail_samples = len(env_db) - last_peak

    tail_dur = tail_samples / sample_rate if sample_rate > 0 else 0.0

    return {"rms_dbfs": round(rms_db, 1), "peak_dbfs": round(peak_db, 1),
            "crest_factor_db": round(crest, 1), "tail_duration_s": round(tail_dur, 4)}


def compute_spectrogram(audio: np.ndarray, sample_rate: int,
                        nperseg: int = 1024, noverlap: int = 512) -> dict[str, Any]:
    """STFT 频谱图 (Hann窗, dB scale)。"""
    a = audio.astype(np.float64)
    if a.ndim > 1:
        a = a[:, 0]

    # Long audio: cap FFT resolution
    duration = len(a) / sample_rate
    if duration > 300:
        nperseg = min(nperseg, 512)
        noverlap = nperseg // 2

    f, t, Zxx = stft(a, fs=sample_rate, window="hann", nperseg=nperseg, noverlap=noverlap)
    mag_db = _db(Zxx)
    mag_db = np.clip(mag_db, -80.0, 0.0)

    # Downsample for chart size
    max_t_bins = 500
    if Zxx.shape[1] > max_t_bins:
        step = Zxx.shape[1] // max_t_bins
        mag_db = mag_db[:, ::step]
        t = t[::step]

    return {"freq_hz": f.tolist(), "time_s": t.tolist(),
            "magnitude_db": mag_db.T.tolist()}


# ---------------------------------------------------------------------------
# 状态判定
# ---------------------------------------------------------------------------

def evaluate_metric(metric_name: str, value: float | None, stage: str,
                    metric_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """根据阈值判定 pass/warn/fail/na。"""
    thresholds = THRESHOLDS.get(stage, {}).get(metric_name, {})
    if value is None:
        return {"name": metric_name, "value": None, "status": "na",
                "interpretation": thresholds.get("description", ""),
                "suggestion": "Metric could not be computed."}

    status = "pass"
    suggestion = ""
    why = ""

    pass_range = thresholds.get("pass_range")
    pass_min = thresholds.get("pass_min")
    pass_max = thresholds.get("pass_max")
    warn_min_val = thresholds.get("warn_min")
    warn_below = thresholds.get("warn_below")
    warn_above = thresholds.get("warn_above")

    if pass_range:
        lo, hi = pass_range
        if value < lo or value > hi:
            status = "fail"
        if warn_below is not None and value < warn_below:
            status = "warn"
            suggestion = thresholds.get("suggestions", {}).get("low", "")
        elif warn_above is not None and value > warn_above:
            status = "warn"
            suggestion = thresholds.get("suggestions", {}).get("high", "")
    elif pass_min is not None:
        if value < pass_min:
            status = "fail"
        if warn_min_val is not None and warn_below is not None:
            if value < warn_below:
                status = "fail"
            elif value < pass_min:
                status = "warn"
                suggestion = thresholds.get("suggestions", {}).get("low", "")
    elif pass_max is not None:
        # 只有上限的指标：超过 pass_max 但低于 warn_above 是 warn，超过 warn_above 是 fail
        if warn_above is not None and value > warn_above:
            status = "fail"
            suggestion = thresholds.get("suggestions", {}).get("high", "")
        elif value > pass_max:
            status = "warn"
            suggestion = thresholds.get("suggestions", {}).get("high", "")

    if status == "pass":
        return {"name": metric_name, "value": value, "status": "pass",
                "interpretation": thresholds.get("description", ""), "suggestion": ""}

    return {"name": metric_name, "value": value, "status": status,
            "interpretation": thresholds.get("description", ""),
            "suggestion": suggestion or f"{metric_name} is outside the expected range."}


# ---------------------------------------------------------------------------
# 音频预览 (base64 WAV)
# ---------------------------------------------------------------------------

def _wav_to_base64(audio: np.ndarray, sample_rate: int, max_duration: float = 10.0,
                   target_sr: int = 16000) -> str:
    """将前 N 秒音频编码为 base64 PCM WAV data URI。"""
    a = audio.astype(np.float32)
    if a.ndim > 1:
        a = a[:, 0]
    max_samples = int(max_duration * sample_rate)
    a = a[:max_samples]

    # 重采样到 target_sr (减小体积)
    if sample_rate != target_sr and sample_rate > 0:
        g = math.gcd(target_sr, sample_rate)
        a = resample_poly(a.astype(np.float64), target_sr // g, sample_rate // g).astype(np.float32)
        used_sr = target_sr
    else:
        used_sr = sample_rate

    # Normalize
    peak = float(np.max(np.abs(a))) or 1.0
    a = np.clip(a / peak * 0.95, -1.0, 1.0)
    pcm = (a * 32767).astype("<i2")

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(used_sr)
        wf.writeframes(pcm.tobytes())
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:audio/wav;base64,{b64}"


def load_audio_safe(path: str | Path) -> tuple[np.ndarray, int] | None:
    """安全加载音频文件, 返回 (data, sr) 或 None。"""
    try:
        import soundfile as sf
        data, sr = sf.read(str(path))
        return data.astype(np.float32), int(sr)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# HTML 模板
# ---------------------------------------------------------------------------

CSS = """
:root{--bg:#0d1117;--card:#161b22;--text:#c9d1d9;--muted:#8b949e;--accent:#58a6ff;--green:#3fb950;--orange:#d2991d;--red:#f85149;--border:#30363d}
*{box-sizing:border-box;margin:0;padding:0}
body{font:14px/1.6 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);color:var(--text);padding:24px;max-width:1100px;margin:0 auto}
h1{font-size:24px;margin-bottom:4px}
h2{font-size:18px;border-bottom:1px solid var(--border);padding-bottom:6px;margin:32px 0 16px}
h3{font-size:15px;margin:16px 0 8px;color:var(--accent)}
.summary{display:flex;gap:16px;margin:16px 0;flex-wrap:wrap}
.summary .card{flex:1;min-width:200px;background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px}
.summary .card .label{font-size:11px;color:var(--muted);text-transform:uppercase}
.summary .card .value{font-size:20px;font-weight:600;margin-top:4px}
.badge{display:inline-block;padding:2px 10px;border-radius:12px;font-size:12px;font-weight:600}
.badge-pass{background:var(--green);color:#000}
.badge-warn{background:var(--orange);color:#000}
.badge-fail{background:var(--red);color:#fff}
.badge-na{background:var(--border);color:var(--muted)}
.badge-skip{background:var(--border);color:var(--muted)}
table{width:100%;border-collapse:collapse;margin:12px 0}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid var(--border);font-size:13px}
th{color:var(--muted);font-weight:500}
.metric-pass{color:var(--green)}.metric-warn{color:var(--orange)}.metric-fail{color:var(--red)}.metric-na{color:var(--muted)}
.suggestion{font-size:12px;color:var(--orange);margin-top:2px}
.chart-container{margin:16px 0;background:var(--card);border:1px solid var(--border);border-radius:8px;padding:12px}
.chart-container canvas{display:block;width:100%}
.chart-title{font-size:12px;color:var(--muted);margin-bottom:8px}
.alert{padding:10px 14px;border-radius:6px;margin:8px 0;font-size:13px}
.alert-warn{background:#3d2e00;border:1px solid var(--orange);color:var(--orange)}
.alert-info{background:#0d2137;border:1px solid var(--accent);color:var(--accent)}
.alert-fail{background:#3d000a;border:1px solid var(--red);color:var(--red)}
audio{width:100%;height:32px;margin:6px 0;filter:invert(.9)}
.meta{font-size:12px;color:var(--muted)}
.meta span{margin-right:16px}
"""

JS_CHARTS = r"""
<script>
// Helper: safe min/max that doesn't blow the stack on large arrays
function arrMin(arr) { var m = Infinity; for (var i = 0; i < arr.length; i++) { if (arr[i] < m) m = arr[i]; } return m; }
function arrMax(arr) { var m = -Infinity; for (var i = 0; i < arr.length; i++) { if (arr[i] > m) m = arr[i]; } return m; }

function drawWaveform(canvasId, series, xLabel, yLabel) {
    var c = document.getElementById(canvasId);
    if (!c) return;
    var ctx = c.getContext('2d');
    var W = c.width, H = c.height, pad = {top:20,right:20,bottom:40,left:50};
    var pw = W - pad.left - pad.right, ph = H - pad.top - pad.bottom;

    ctx.fillStyle = '#161b22'; ctx.fillRect(0, 0, W, H);

    var allX = []; series.forEach(function(s){ allX = allX.concat(s.x); });
    var xMin = arrMin(allX), xMax = arrMax(allX);
    var allY = []; series.forEach(function(s){ allY = allY.concat(s.y); });
    var yMin = arrMin(allY), yMax = arrMax(allY);
    var yRange = yMax - yMin || 1;

    function tx(x) { return pad.left + (x - xMin) / (xMax - xMin) * pw; }
    function ty(y) { return pad.top + (yMax - y) / yRange * ph; }

    // grid
    ctx.strokeStyle = '#21262d'; ctx.lineWidth = 0.5;
    for (var i = 0; i <= 4; i++) {
        var gy = pad.top + i / 4 * ph;
        ctx.beginPath(); ctx.moveTo(pad.left, gy); ctx.lineTo(W - pad.right, gy); ctx.stroke();
    }

    // series
    series.forEach(function(s) {
        ctx.strokeStyle = s.color || '#58a6ff';
        ctx.lineWidth = s.width || 1;
        ctx.beginPath();
        for (var i = 0; i < s.x.length; i++) {
            var sx = tx(s.x[i]), sy = ty(s.y[i]);
            if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        }
        ctx.stroke();
    });

    // axes
    ctx.fillStyle = '#8b949e'; ctx.font = '11px sans-serif';
    ctx.fillText(xLabel || 'Time (s)', W / 2 - 30, H - 4);
    ctx.save(); ctx.translate(10, H / 2); ctx.rotate(-Math.PI / 2);
    ctx.fillText(yLabel || 'Amplitude', -30, 0); ctx.restore();
    for (var i = 0; i <= 4; i++) {
        var v = yMax - i / 4 * yRange;
        ctx.fillText(v.toFixed(2), 6, pad.top + i / 4 * ph + 3);
    }
}

function drawSpectrogram(canvasId, freqHz, timeS, magDb) {
    var c = document.getElementById(canvasId);
    if (!c) return;
    var ctx = c.getContext('2d');
    var W = c.width, H = c.height;

    var img = ctx.createImageData(W, H);
    for (var py = 0; py < H; py++) {
        var fi = Math.floor(py / H * freqHz.length);
        if (fi >= freqHz.length) fi = freqHz.length - 1;
        for (var px = 0; px < W; px++) {
            var ti = Math.floor(px / W * timeS.length);
            if (ti >= timeS.length) ti = timeS.length - 1;
            var row = magDb[ti];
            if (!row) continue;
            var val = row[fi] !== undefined ? row[fi] : -80;
            var t = (val + 80) / 80; // map [-80,0] to [0,1]
            t = Math.max(0, Math.min(1, t));
            var idx = (py * W + px) * 4;
            // blue-yellow-red heatmap
            var r, g, b;
            if (t < 0.33) { r = 0; g = 0; b = Math.floor(t / 0.33 * 200); }
            else if (t < 0.66) { r = Math.floor((t - 0.33) / 0.33 * 255); g = Math.floor((t - 0.33) / 0.33 * 200); b = Math.floor(200 - (t - 0.33) / 0.33 * 200); }
            else { r = 255; g = Math.floor(200 - (t - 0.66) / 0.34 * 200); b = 0; }
            img.data[idx] = r; img.data[idx + 1] = g; img.data[idx + 2] = b; img.data[idx + 3] = 255;
        }
    }
    ctx.putImageData(img, 0, 0);
}

function drawDecayCurve(canvasId, time, curve, rt60Val, edtVal, crossPoint) {
    var c = document.getElementById(canvasId);
    if (!c) return;
    var ctx = c.getContext('2d');
    var W = c.width, H = c.height, pad = {top:20,right:20,bottom:40,left:55};
    var pw = W - pad.left - pad.right, ph = H - pad.top - pad.bottom;

    ctx.fillStyle = '#161b22'; ctx.fillRect(0, 0, W, H);

    var tMax = time[time.length - 1] || 0.3;
    function tx(t) { return pad.left + t / tMax * pw; }
    function ty(db) { return pad.top + (db + 5) / (-75) * ph; }

    // grid
    ctx.strokeStyle = '#21262d'; ctx.lineWidth = 0.5;
    for (var db = 0; db >= -80; db -= 10) {
        var gy = ty(db); ctx.beginPath(); ctx.moveTo(pad.left, gy); ctx.lineTo(W - pad.right, gy); ctx.stroke();
        ctx.fillStyle = '#8b949e'; ctx.fillText(db + ' dB', 2, gy + 4);
    }

    // curve
    ctx.strokeStyle = '#58a6ff'; ctx.lineWidth = 2;
    ctx.beginPath();
    for (var i = 0; i < time.length; i++) {
        var sx = tx(time[i]), sy = ty(Math.max(-75, curve[i]));
        if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
    }
    ctx.stroke();

    // -5 dB line
    ctx.strokeStyle = 'rgba(248,81,73,0.5)'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(pad.left, ty(-5)); ctx.lineTo(W - pad.right, ty(-5)); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#f85149'; ctx.fillText('-5 dB', W - pad.right - 35, ty(-5) - 3);

    // -60 dB line
    ctx.strokeStyle = 'rgba(63,185,80,0.5)'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(pad.left, ty(-60)); ctx.lineTo(W - pad.right, ty(-60)); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#3fb950'; ctx.fillText('-60 dB', W - pad.right - 40, ty(-60) - 3);

    // annotations
    ctx.fillStyle = '#d2991d'; ctx.font = '11px sans-serif';
    if (rt60Val) ctx.fillText('RT60 = ' + rt60Val + ' s', pad.left + 8, pad.top + 14);
    if (edtVal) ctx.fillText('EDT = ' + edtVal + ' s', pad.left + 8, pad.top + 30);

    ctx.fillStyle = '#8b949e'; ctx.font = '11px sans-serif';
    ctx.fillText('Time (s)', W / 2 - 20, H - 4);
}

function drawSpectrumComparison(canvasId, series, xLabel, yLabel) {
    var c = document.getElementById(canvasId);
    if (!c) return;
    var ctx = c.getContext('2d');
    var W = c.width, H = c.height, pad = {top:20,right:20,bottom:40,left:55};
    var pw = W - pad.left - pad.right, ph = H - pad.top - pad.bottom;

    ctx.fillStyle = '#161b22'; ctx.fillRect(0, 0, W, H);

    var xMax = series[0].x.length > 0 ? series[0].x[series[0].x.length - 1] : 8000;
    function tx(f) { return pad.left + f / xMax * pw; }
    function ty(db) { return pad.top + (db + 5) / (-85) * ph; }

    // grid
    ctx.strokeStyle = '#21262d'; ctx.lineWidth = 0.5;
    for (var db = 0; db >= -80; db -= 20) {
        var gy = ty(db); ctx.beginPath(); ctx.moveTo(pad.left, gy); ctx.lineTo(W - pad.right, gy); ctx.stroke();
        ctx.fillStyle = '#8b949e'; ctx.fillText(db + ' dB', 2, gy + 4);
    }

    series.forEach(function(s) {
        ctx.strokeStyle = s.color || '#58a6ff'; ctx.lineWidth = s.width || 1.5;
        ctx.beginPath();
        for (var i = 0; i < s.x.length; i++) {
            var sx = tx(s.x[i]), sy = ty(Math.max(-80, s.y[i] || -80));
            if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        }
        ctx.stroke();
    });

    ctx.fillStyle = '#8b949e'; ctx.font = '11px sans-serif';
    ctx.fillText(xLabel || 'Frequency (Hz)', W / 2 - 30, H - 4);
    ctx.save(); ctx.translate(10, H / 2); ctx.rotate(-Math.PI / 2);
    ctx.fillText(yLabel || 'Magnitude (dB)', -35, 0); ctx.restore();
}

// Render all charts on load
window.addEventListener('DOMContentLoaded', function() {
    var charts = document.querySelectorAll('[data-chart]');
    charts.forEach(function(el) {
        var cfg = JSON.parse(el.getAttribute('data-chart'));
        if (cfg.type === 'waveform') drawWaveform(cfg.canvasId, cfg.series, cfg.xLabel, cfg.yLabel);
        else if (cfg.type === 'spectrogram') drawSpectrogram(cfg.canvasId, cfg.freq_hz, cfg.time_s, cfg.magnitude_db);
        else if (cfg.type === 'decay_curve') drawDecayCurve(cfg.canvasId, cfg.time, cfg.curve, cfg.rt60, cfg.edt);
        else if (cfg.type === 'spectrum_comparison') drawSpectrumComparison(cfg.canvasId, cfg.series, cfg.xLabel, cfg.yLabel);
    });
});
</script>
"""


# ---------------------------------------------------------------------------
# HTML 生成
# ---------------------------------------------------------------------------

def _badge(status: str) -> str:
    return f'<span class="badge badge-{status}">{status.upper()}</span>'


def _metric_row(m: dict) -> str:
    name = m["name"]
    val = m["value"]
    status = m["status"]
    display_val = f"{val}" if val is not None else "N/A"
    suggestion = m.get("suggestion", "")
    if isinstance(val, float) and not math.isnan(val):
        display_val = f"{val:.3g}"
    sug_html = f'<div class="suggestion">{suggestion}</div>' if suggestion else ""
    return f"""<tr>
        <td>{name}</td>
        <td class="metric-{status}">{display_val}</td>
        <td>{_badge(status)}</td>
        <td>{m.get('interpretation', '')}{sug_html}</td>
    </tr>"""


def _audio_player(b64_uri: str) -> str:
    if not b64_uri:
        return ""
    return f'<audio controls src="{b64_uri}"></audio>'


def _chart_div(canvas_id: str, chart_type: str, chart_data: dict, title: str = "") -> str:
    cfg = {"canvasId": canvas_id, "type": chart_type, "xLabel": chart_data.get("x_label", ""),
           "yLabel": chart_data.get("y_label", "")}
    cfg.update(chart_data)
    cfg_json = json.dumps(cfg, ensure_ascii=False)
    return f"""<div class="chart-container">
        <div class="chart-title">{title}</div>
        <canvas id="{canvas_id}" width="800" height="300" data-chart='{cfg_json}'></canvas>
    </div>"""


def _build_extraction_section(run_dir: Path, summary: dict, reference_path: str | None,
                              source_path: str | None, long_audio: bool) -> str:
    """构建提取阶段 HTML。"""
    clean_wav = run_dir / "extraction" / "clean_target_voice.wav"
    if not clean_wav.exists():
        return '<h2>🔊 Extraction</h2><div class="alert alert-info">Skipped — artifact not found</div>'

    audio_out = load_audio_safe(clean_wav)
    if audio_out is None:
        return '<h2>🔊 Extraction</h2><div class="alert alert-fail">Cannot read extraction output</div>'

    out_data, out_sr = audio_out
    out_data = out_data[:max_samples(long_audio, out_sr)]

    nperseg = 1024 if not long_audio else 512
    spec_out = compute_spectrogram(out_data, out_sr, nperseg=nperseg, noverlap=nperseg // 2)

    html = '<h2>🔊 Extraction (ClearerVoice)</h2>'

    # 输入音频
    noisy_data = None
    noisy_sr = out_sr
    if source_path:
        noisy_loaded = load_audio_safe(source_path)
        if noisy_loaded:
            noisy_data, noisy_sr = noisy_loaded
            noisy_data = noisy_data[:max_samples(long_audio, noisy_sr)]
            # 输入频谱
            spec_in = compute_spectrogram(noisy_data, noisy_sr, nperseg=nperseg, noverlap=nperseg // 2)
            html += '<div style="display:flex;gap:12px;">'
            html += _chart_div("chart_ext_spec_in", "spectrogram", spec_in, "Before: Noisy Input Spectrogram")
            html += _chart_div("chart_ext_spec_out", "spectrogram", spec_out, "After: ClearerVoice Output Spectrogram")
            html += '</div>'

            # 波形: 输入和输出分开展示，各自独立 Y 轴
            # Take first channel for waveform display (multi-channel data breaks the JS chart)
            _noisy_mono = noisy_data if noisy_data.ndim == 1 else noisy_data[:, 0]
            _out_mono = out_data if out_data.ndim == 1 else out_data[:, 0]
            _n_in = len(_noisy_mono)
            _step_in = max(1, _n_in // 10000)
            _n_out = len(_out_mono)
            _step_out = max(1, _n_out // 10000)
            html += _chart_div("chart_ext_wf_in", "waveform",
                               {"series": [{"label": "Noisy Input", "color": "#8b949e",
                                            "x": (np.arange(0, _n_in, _step_in) / noisy_sr).tolist(),
                                            "y": _noisy_mono[::_step_in].tolist(), "width": 1}],
                                "x_label": "Time (s)", "y_label": "Amplitude"},
                               "Waveform: Noisy Input")
            html += _chart_div("chart_ext_wf_out", "waveform",
                               {"series": [{"label": "Output", "color": "#58a6ff",
                                            "x": (np.arange(0, _n_out, _step_out) / out_sr).tolist(),
                                            "y": _out_mono[::_step_out].tolist(), "width": 1}],
                                "x_label": "Time (s)", "y_label": "Amplitude"},
                               "Waveform: ClearerVoice Output")

    # 指标
    rows = ""
    if reference_path:
        ref_loaded = load_audio_safe(reference_path)
        if ref_loaded:
            ref_data, ref_sr = ref_loaded
            ref_data = ref_data[:max_samples(long_audio, ref_sr)]

            snr_result = compute_snr_improvement(out_data, ref_data, noisy_data)
            seg_result = compute_segsnr(out_data, ref_data, sample_rate=out_sr)
            corr_result = compute_pearson_correlation(out_data, ref_data)

            # 参考频谱对比
            spec_ref = compute_spectrogram(ref_data, ref_sr, nperseg=nperseg, noverlap=nperseg // 2)
            html += _chart_div("chart_ext_spec_ref", "spectrogram", spec_ref, "Reference Spectrogram")

            for name, key, thresh_key in [("SNR Improvement", "snr_improvement_db", "snr_improvement_db"),
                                             ("Segmental SNR", "segsnr_db", "segsnr_db"),
                                             ("Pearson Correlation", "pearson_r", "pearson_correlation")]:
                val = snr_result.get(key) if key in snr_result else seg_result.get(key) if key in seg_result else corr_result.get(key)
                if val is None:
                    rows += f'<tr><td>{name}</td><td>N/A</td><td>{_badge("na")}</td><td>Reference required</td></tr>'
                else:
                    ev = evaluate_metric(thresh_key, val, "extraction")
                    rows += _metric_row(ev)
    else:
        rows += '<tr><td colspan="4" class="metric-na">Reference audio not provided — extraction quality metrics (SNR, SegSNR, correlation) unavailable.</td></tr>'

    html += f'<table><tr><th>Metric</th><th>Value</th><th>Status</th><th>Details</th></tr>{rows}</table>'

    # 音频预览
    b64 = _wav_to_base64(out_data, out_sr)
    html += _audio_player(b64)
    return html


def _build_priors_section(run_dir: Path, summary: dict, long_audio: bool) -> str:
    """构建声学先验阶段 HTML。"""
    # 查找 RIR WAV
    rir_paths = list(run_dir.glob("acoustic_priors/*.wav"))
    json_paths = list(run_dir.glob("acoustic_priors/*.json"))

    html = '<h2>📐 Acoustic Priors (NeRAF)</h2>'

    if rir_paths:
        rir_path = rir_paths[0]
        rir_loaded = load_audio_safe(rir_path)
        if rir_loaded is None:
            return html + '<div class="alert alert-fail">Cannot read RIR file</div>'
        rir_data, rir_sr = rir_loaded

        rt60_result = compute_rt60_edt(rir_data, rir_sr)
        c50_result = compute_c50(rir_data, rir_sr)
        drr_result = compute_drr(rir_data, rir_sr)

        rows = ""
        for name, key in [("RT60", "rt60_s"), ("EDT", "edt_s"), ("C50", "c50_db"), ("DRR", "drr_db")]:
            val = rt60_result.get(key) if key in rt60_result else c50_result.get(key) if key in c50_result else drr_result.get(key)
            ev = evaluate_metric(key, val, "acoustic_priors")
            rows += _metric_row(ev)

        html += f'<table><tr><th>Metric</th><th>Value</th><th>Status</th><th>Details</th></tr>{rows}</table>'

        # Schröder 曲线
        sch_data = {
            "series": [{"color": "#58a6ff", "x": rt60_result["schroder_time"],
                        "y": [max(-75, v) for v in rt60_result["schroder_curve"]], "width": 2}],
        }
        html += _chart_div("chart_schroder", "decay_curve",
                           {"time": rt60_result["schroder_time"],
                            "curve": [max(-75, v) for v in rt60_result["schroder_curve"]],
                            "rt60": f"{rt60_result.get('rt60_s', 0):.3f}" if rt60_result.get("rt60_s") else "N/A",
                            "edt": f"{rt60_result.get('edt_s', 0):.3f}" if rt60_result.get("edt_s") else "N/A"},
                           "Schröder Energy Decay Curve")

        b64 = _wav_to_base64(rir_data, rir_sr)
        html += _audio_player(b64)
    elif json_paths:
        j = json.loads(Path(json_paths[0]).read_text(encoding="utf-8"))
        html += '<div class="alert alert-info">Fallback Mode — no acoustic metrics available</div>'
        html += f'<pre style="color:var(--muted);font-size:12px;overflow-x:auto">{json.dumps(j, indent=2)}</pre>'
    else:
        html += '<div class="alert alert-info">Skipped — artifact not found</div>'

    return html


def _build_spatialization_section(run_dir: Path, summary: dict, long_audio: bool) -> str:
    """构建空间化阶段 HTML。"""
    spat_wav = run_dir / "spatialization" / "target_spatial_foa.wav"
    if not spat_wav.exists():
        return '<h2>🎧 Spatialization</h2><div class="alert alert-info">Skipped — artifact not found</div>'

    spat_loaded = load_audio_safe(spat_wav)
    if spat_loaded is None:
        return '<h2>🎧 Spatialization</h2><div class="alert alert-fail">Cannot read spatialized output</div>'

    spat_data, spat_sr = spat_loaded
    spat_data = spat_data[:max_samples(long_audio, spat_sr)]

    stats = compute_signal_stats(spat_data, spat_sr)
    rows = ""
    for name, key in [("RMS Energy", "rms_dbfs"), ("Peak Amplitude", "peak_dbfs"),
                       ("Crest Factor", "crest_factor_db"), ("Tail Duration", "tail_duration_s")]:
        ev = evaluate_metric(key, stats.get(key), "spatialization")
        rows += _metric_row(ev)

    html = f'<h2>🎧 Spatialization</h2><table><tr><th>Metric</th><th>Value</th><th>Status</th><th>Details</th></tr>{rows}</table>'

    # 频谱对比: 纯净人声 vs 空间化输出
    clean_wav = run_dir / "extraction" / "clean_target_voice.wav"
    if clean_wav.exists():
        clean_loaded = load_audio_safe(clean_wav)
        if clean_loaded:
            clean_data, clean_sr = clean_loaded
            clean_data = clean_data[:max_samples(long_audio, clean_sr)]

            nperseg = 1024 if not long_audio else 512
            # 频谱对比 — 各自取单声道做 FFT
            # clean_data is mono (extraction output); spat_data may be multi-channel (FOA)
            _clean_mono = clean_data if clean_data.ndim == 1 else clean_data[:, 0]
            _spat_mono = spat_data if spat_data.ndim == 1 else spat_data[:, 0]
            _min_len = min(len(_clean_mono), len(_spat_mono))
            f_clean = np.abs(np.fft.rfft(_clean_mono.astype(np.float64)[:_min_len]))
            f_spat = np.abs(np.fft.rfft(_spat_mono.astype(np.float64)[:_min_len]))
            freq_clean = np.fft.rfftfreq(_min_len, d=1.0 / clean_sr)

            # Downsample for chart
            max_points = 500
            step = max(len(freq_clean) // max_points, 1)
            freq_ds = freq_clean[::step].tolist()
            f_clean_db = _db(f_clean[::step]).tolist()
            f_spat_db = _db(f_spat[::step]).tolist()

            # Normalize each to 0 dB peak so we can compare spectral *shape*
            _pk_clean = max(f_clean_db) if f_clean_db else -80
            _pk_spat = max(f_spat_db) if f_spat_db else -80
            f_clean_norm = [v - _pk_clean for v in f_clean_db]
            f_spat_norm = [v - _pk_spat for v in f_spat_db]

            # Two separate charts for absolute level (independent Y axes)
            html += '<div style="display:flex;gap:12px;">'
            html += _chart_div("chart_spec_spat_clean", "spectrum_comparison",
                               {"series": [{"label": "Clean Voice", "color": "#3fb950", "x": freq_ds,
                                            "y": f_clean_db, "width": 1.5}],
                                "x_label": "Frequency (Hz)", "y_label": "Magnitude (dB)"},
                               "Spectrum: Clean Voice")
            html += _chart_div("chart_spec_spat_spat", "spectrum_comparison",
                               {"series": [{"label": "Spatialized", "color": "#58a6ff", "x": freq_ds,
                                            "y": f_spat_db, "width": 1.5}],
                                "x_label": "Frequency (Hz)", "y_label": "Magnitude (dB)"},
                               "Spectrum: Spatialized Output")
            html += '</div>'

            # Normalized overlay to compare spectral shape
            html += _chart_div("chart_spec_comp", "spectrum_comparison",
                               {"series": [{"label": "Clean Voice (norm)", "color": "#3fb950", "x": freq_ds,
                                            "y": f_clean_norm, "width": 1.5},
                                           {"label": "Spatialized (norm)", "color": "#58a6ff", "x": freq_ds,
                                            "y": f_spat_norm, "width": 1.5}],
                                "x_label": "Frequency (Hz)", "y_label": "Magnitude (dB, normalized to 0 dB peak)"},
                               "Spectrum Shape Comparison (peak-normalized)")

    b64 = _wav_to_base64(spat_data, spat_sr)
    html += _audio_player(b64)
    return html


def max_samples(long_audio: bool, sr: int) -> int:
    return 5000 * sr if long_audio else 20 * 60 * sr  # 5k sec cap or 20 min cap


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def generate_quality_report(run_directory: str | Path,
                            reference_audio: str | Path | None = None,
                            output_path: str | Path | None = None) -> str:
    """生成声学质量评估 HTML 报告。

    Args:
        run_directory: 流水线运行目录 (包含 run-summary.json)
        reference_audio: 可选干净参考音频路径
        output_path: 输出 HTML 路径 (默认: <run_directory>/quality-report.html)

    Returns:
        输出文件路径
    """
    run_dir = Path(run_directory)
    summary_path = run_dir / "run-summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"run-summary.json not found in {run_dir}")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    run_id = summary.get("run_id", run_dir.name)
    if output_path is None:
        output_path = run_dir / "quality-report.html"
    output_path = Path(output_path)

    # 源音频路径
    source_media = summary.get("source_media", {})
    source_path: str | None = source_media.get("path") if source_media else None
    if source_path and not Path(source_path).exists():
        # Try relative to cwd
        alt = Path.cwd() / Path(source_path).name
        if alt.exists():
            source_path = str(alt)
        else:
            source_path = None

    duration = source_media.get("duration_seconds", 0)
    long_audio = duration > 300  # > 5 minutes

    sys.stderr.write("Computing extraction metrics...\n")
    extraction_html = _build_extraction_section(run_dir, summary, str(reference_audio) if reference_audio else None, source_path, long_audio)

    sys.stderr.write("Computing acoustic priors metrics...\n")
    priors_html = _build_priors_section(run_dir, summary, long_audio)

    sys.stderr.write("Computing spatialization metrics...\n")
    spat_html = _build_spatialization_section(run_dir, summary, long_audio)

    sys.stderr.write("Rendering HTML report...\n")

    # 整体评估
    def _stage_status(html_str: str) -> str:
        if "metric-fail" in html_str or "alert-fail" in html_str:
            return "fail"
        if "metric-warn" in html_str or "alert-warn" in html_str:
            return "warn"
        if "Skipped" in html_str:
            return "warn"
        return "pass"

    e_status = _stage_status(extraction_html)
    p_status = _stage_status(priors_html)
    s_status = _stage_status(spat_html)

    if "fail" in (e_status, p_status, s_status):
        overall = "fail"
    elif "warn" in (e_status, p_status, s_status):
        overall = "warn"
    else:
        overall = "pass"

    overall_labels = {"pass": "All stages within expected ranges", "warn": "Warnings in some stages",
                      "fail": "Failures detected"}
    ref_provided = reference_audio is not None and Path(str(reference_audio)).exists()

    meta_html = f"""<div class="meta">
        <span>Run ID: {run_id}</span>
        <span>Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}</span>
        <span>Source: {Path(source_path).name if source_path else 'N/A'} ({duration:.1f}s, {source_media.get('sample_rate_hz', '?')} Hz, {source_media.get('channel_count', '?')} ch)</span>
        <span>Reference: {'Provided' if ref_provided else 'Not provided'}</span>
    </div>"""

    summary_html = f"""<div class="summary">
        <div class="card"><div class="label">Overall</div><div class="value">{_badge(overall)} {overall_labels.get(overall, '')}</div></div>
        <div class="card"><div class="label">Extraction</div><div class="value">{_badge(e_status)}</div></div>
        <div class="card"><div class="label">Acoustic Priors</div><div class="value">{_badge(p_status)}</div></div>
        <div class="card"><div class="label">Spatialization</div><div class="value">{_badge(s_status)}</div></div>
    </div>"""

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Acoustic Quality Report — {run_id}</title>
<style>{CSS}</style>
</head>
<body>
<h1>Acoustic Quality Report</h1>
{meta_html}
{summary_html}
{extraction_html}
{priors_html}
{spat_html}
{JS_CHARTS}
</body>
</html>"""

    output_path.write_text(full_html, encoding="utf-8")
    sys.stdout.write(f"{output_path}\n")
    return str(output_path)
