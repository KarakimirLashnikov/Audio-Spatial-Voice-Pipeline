# Audio Pipeline 详细使用文档

## 目录

- [1. 环境搭建](#1-环境搭建)
- [2. 模型权重准备](#2-模型权重准备)
- [3. 配置模型与硬件](#3-配置模型与硬件)
- [4. 就绪检查](#4-就绪检查)
- [5. 运行流水线](#5-运行流水线)
- [6. 验证与分析](#6-验证与分析)
- [7. Python API](#7-python-api)
- [8. 高级配置](#8-高级配置)
- [9. 故障排除](#9-故障排除)

---

## 1. 环境搭建

### 1.1 创建 Conda 环境

```bash
conda create -n audio-pipeline python=3.11 -y
conda activate audio-pipeline
```

### 1.2 安装 PyTorch

根据 CUDA 版本选择（CUDA 11.8 示例）：

```bash
pip install torch==2.4.0 torchaudio==2.4.0 --index-url https://download.pytorch.org/whl/cu118
```

CPU 版本：

```bash
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
```

### 1.3 安装项目

```bash
cd /path/to/Audio
pip install -e ".[audio,dev]"
```

### 1.4 安装 ClearVoice（语音增强）

```bash
pip install clearvoice
```

### 1.5 验证安装

```bash
python -c "import torch; print(f'PyTorch {torch.__version__}, CUDA: {torch.cuda.is_available()}')"
python -c "from clearvoice import ClearVoice; print('ClearVoice OK')"
```

---

## 2. 模型权重准备

### 2.1 Helix v0.7（必装，约 10 MB）

```bash
huggingface-cli download soundsol/helix-v0.7 --local-dir models/helix
```

下载后 `models/helix/` 目录应包含：
- `helix_model.py` — 模型推理代码
- 模型权重文件（`.pt`/`.pth`）

验证：

```bash
ls models/helix/
python -c "from pathlib import Path; print(Path('models/helix').exists())"
```

### 2.2 ClearerVoice（自动下载，约 2 GB）

无需手动下载。首次运行时 `clearvoice` 包会自动从 HuggingFace 拉取 `FRCRN_SE_16K` 模型。

仅在 `models/local-model-setup.json` 中确保 `local_asset_path` 指向的目录存在：

```bash
mkdir -p models/clearervoice
```

> **注意**：如果网络受限，可通过设置 `HF_ENDPOINT=https://hf-mirror.com` 使用 HuggingFace 镜像。

### 2.3 NeRAF（可选，约 7.5 GB，需 ≥8GB GPU 显存）

```bash
huggingface-cli download AmandineBtto/NeRAF --local-dir models/neraf
```

> NeRAF 需要 Nerfstudio 数据格式和特定的场景采集数据。如果不使用 NeRAF 的真实推理，声学先验阶段会自动使用决定论回退（生成合成 JSON），不影响流水线整体运行。

---

## 3. 配置模型与硬件

### 3.1 硬件配置 `models/hardware-profile.json`

```json
{
  "profile_id": "gpu-server-16gb",
  "system_memory_gb": 32,
  "cpu_cores": 16,
  "gpu_model": "NVIDIA (16GB+ VRAM)",
  "gpu_memory_gb": 16,
  "permitted_devices": ["cpu", "cuda"]
}
```

| 字段 | 说明 |
|------|------|
| `profile_id` | 硬件配置名称（可自定） |
| `system_memory_gb` | 系统 RAM（GB） |
| `cpu_cores` | CPU 核心数 |
| `gpu_memory_gb` | GPU 显存（GB），决定哪些模型可标记为 ready |
| `permitted_devices` | 允许使用的设备列表 |

### 3.2 模型配置 `models/local-model-setup.json`

每个模型条目的关键字段：

| 字段 | 说明 |
|------|------|
| `model_family` | 模型族名：`ClearerVoice` / `NeRAF` / `Helix` |
| `stage` | 流水线阶段：`extraction` / `acoustic_priors` / `spatialization` |
| `local_asset_path` | 本地模型权重/代码目录路径 |
| `preferred_device` | 首选设备：`cpu` 或 `cuda` |
| `estimated_gpu_memory_gb` | 估算 GPU 显存占用（决定就绪分类） |
| `lightweight_or_4gb_compatible` | 是否兼容 4GB 显存 |
| `allow_fallback` | 是否允许使用决定论回退 |

**常见调整**：

```bash
# 所有模型用 CPU（无需 GPU）
# 将各模型的 preferred_device 改为 "cpu"

# 强制 NeRAF 走 GPU
# preferred_device: "cuda", estimated_gpu_memory_gb: 7.5

# 禁用某个模型的回退
# allow_fallback: false
```

---

## 4. 就绪检查

### 4.1 运行检查

```bash
python -m audio_pipeline.cli model-readiness \
  --setup-config models/local-model-setup.json \
  --output-dir runs/readiness \
  --hardware-profile models/hardware-profile.json \
  --overwrite
```

### 4.2 解读输出

```json
{
  "overall_status": "ready",   // ready | mixed | blocked
  "entries": [
    {
      "model_family": "ClearerVoice",
      "classification": "ready",  // ready | fallback_recommended | unavailable
      "selected_device": "cuda",
      "can_export": true,
      "reason": "ready for local adapter configuration export"
    }
  ]
}
```

**状态说明**：

| overall_status | 含义 |
|----------------|------|
| `ready` | 三模型全部就绪 |
| `mixed` | 部分就绪，部分需回退 |
| `blocked` | 有关键模型不可用 |

| classification | 含义 |
|----------------|------|
| `ready` | 模型可用 |
| `fallback_recommended` | 模型硬件不满足但可回退 |
| `unavailable` | 模型不可用（路径无效或配置错误） |

### 4.3 导出适配器配置

```bash
python -m audio_pipeline.cli export-model-config \
  runs/readiness/readiness-report.json \
  --setup-config models/local-model-setup.json \
  --output runs/local-model-readiness/model-config.json \
  --allow-fallback \
  --overwrite
```

| 选项 | 说明 |
|------|------|
| `--real-model-only` | 所有模型必须 ready，否则导出失败 |
| `--allow-fallback` | 允许 fallback 模型的适配器导出 |
| `--overwrite` | 覆盖已有配置 |

---

## 5. 运行流水线

### 5.1 快速测试（内置合成样本）

```bash
python -m audio_pipeline.cli run \
  --default-sample \
  --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback
```

### 5.2 使用自定义音频

**输入要求**：

- 源音频（`--source`）：单声道 WAV，含噪声的录音
- 参考音频（`--reference`）：单声道 WAV，目标说话人的干净录音
- 两者时长不需要一致（参考音频用于声纹识别）

```bash
python -m audio_pipeline.cli run \
  --source /data/source/noisy_recording.wav \
  --reference /data/speaker_bob/enrollment.wav \
  --x 1.5 --y 2.0 --z 0.3 \
  --output-dir runs \
  --run-id bob-in-room-corner \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback \
  --overwrite
```

### 5.3 坐标系统

采用右手坐标系：
- **X**：右（正值 = 监听者右侧）
- **Y**：前（正值 = 监听者前方）
- **Z**：上（正值 = 监听者上方）

单位：米（默认 `--unit meters`）

```bash
# 正前方 2 米，耳朵高度
--x 0.0 --y 2.0 --z 0.0

# 右前方 1.5 米，上方 0.5 米
--x 1.5 --y 1.5 --z 0.5

# 正左侧 1 米
--x -1.0 --y 0.0 --z 0.0
```

### 5.4 运行模式

| 选项 | 行为 |
|------|------|
| 默认（无附加选项） | 无模型配置，全部走决定论回退 |
| `--model-config PATH` | 按适配器配置运行，未配置的阶段回退 |
| `--model-config PATH --allow-fallback` | 模型优先，失败时自动回退 |
| `--model-config PATH --real-model-only` | **强制**三阶段全部真实模型，任一失败则整体失败 |

### 5.5 输出产物

```
runs/<run-id>/
├── sample/                         # 合成样本（仅 --default-sample 时）
│   ├── source_mono.wav
│   └── reference_mono.wav
├── extraction/
│   └── clean_target_voice.wav      # 纯净人声（16kHz 单声道）
├── acoustic_priors/
│   └── acoustic_priors.json        # 声学场景几何 + RIR
├── spatialization/
│   └── target_spatial_foa.wav      # FOA 空间音频（24kHz 4通道）
├── verification/
│   └── verification-report.json    # 验证报告
├── logs/
│   └── failure.txt                 # 失败原因（仅失败时）
└── run-summary.json                # 运行摘要
```

---

## 6. 验证与分析

### 6.1 查看运行摘要

```bash
python -m audio_pipeline.cli summary runs/my-experiment-001
```

### 6.2 独立验证运行产物

```bash
python -m audio_pipeline.cli verify runs/my-experiment-001
```

验证检查项：
- WAV 文件存在且可读
- 非静音
- 通道数匹配（4 通道 FOA）
- FOA 通道顺序正确（W,Y,Z,X）

### 6.3 比较真实模型 vs 回退基线

```bash
# 先跑一次真实模型运行
python -m audio_pipeline.cli run \
  --default-sample --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs --run-id real-run \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback --overwrite

# 再跑一次纯回退运行
python -m audio_pipeline.cli run \
  --default-sample --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs --run-id fallback-run \
  --overwrite

# 比较两者
python -m audio_pipeline.cli compare runs/real-run runs/fallback-run
```

输出示例：
```json
{
  "differences": [
    {"stage.model_family": {"real": "ClearerVoice", "fallback": "deterministic-fallback-extractor"}},
    {"stage.model_family": {"real": "Helix", "fallback": "deterministic-fallback-spatializer"}}
  ]
}
```

---

## 7. Python API

### 7.1 基本用法

```python
from audio_pipeline.pipeline import run_pipeline
from audio_pipeline.contracts import TargetPosition

result = run_pipeline(
    source_media="input/noisy.wav",
    target_reference="input/ref_clean.wav",
    target_position=TargetPosition(x=0.5, y=1.0, z=0.2),
    output_dir="runs",
    model_config="runs/local-model-readiness/model-config.json",
    allow_fallback=True,
    run_id="api-test-001",
    overwrite=True,
)

print(f"Status: {result.status}")
for stage in result.stages:
    print(f"  {stage.stage}: {stage.model_family} ({stage.status})")
```

### 7.2 独立验证

```python
from audio_pipeline.verification import verify_run

report = verify_run("runs/api-test-001")
print(f"Verification: {report.status}")
if report.status != "passed":
    for v in report.mandatory_contract_violations:
        print(f"  FAIL: {v}")
```

### 7.3 模型就绪检查

```python
from audio_pipeline.local_model_setup import validate_local_model_readiness

report = validate_local_model_readiness(
    setup_config="models/local-model-setup.json",
    output_dir="runs/readiness",
    hardware_profile="models/hardware-profile.json",
    overwrite=True,
)
print(f"Overall: {report.overall_status}")
for entry in report.entries:
    print(f"  {entry.model_family}: {entry.classification} ({entry.selected_device})")
```

---

## 8. 高级配置

### 8.1 不同硬件场景配置

**场景 A：GPU 服务器（16GB+ 显存）**

所有模型 `ready`，NeRAF 走 CUDA：

```json
{
  "gpu_memory_gb": 16,
  "permitted_devices": ["cpu", "cuda"]
}
```

**场景 B：中端 GPU（8GB 显存，如 RTX 3070）**

ClearerVoice + Helix `ready`，NeRAF 可能勉强：

- 将 NeRAF 的 `estimated_gpu_memory_gb` 设为 `7.5`（刚好在 8GB 边缘）
- 或设置 `hardware_profile.gpu_memory_gb: 8`

**场景 C：低端 GPU / CPU Only（<4GB 显存）**

仅 ClearerVoice + Helix `ready`，NeRAF 必走回退：

```json
{
  "gpu_memory_gb": 4,
  "permitted_devices": ["cpu"]
}
```

各模型 `preferred_device` 都设为 `"cpu"`。

### 8.2 调整模型使用策略

在 `models/local-model-setup.json` 中：

```json
{
  "model_family": "NeRAF",
  "allow_fallback": true,        // 允许该阶段回退
  "preferred_device": "cuda",    // 优先 CUDA，不可用时用回退
  "estimated_gpu_memory_gb": 7.5
}
```

### 8.3 输出格式约定

| 阶段 | 输出 | 采样率 | 通道数 | 格式 |
|------|------|--------|--------|------|
| extraction | `clean_target_voice.wav` | 16kHz | 1 | 16-bit PCM WAV |
| acoustic_priors | `acoustic_priors.json` | N/A | N/A | JSON |
| spatialization | `target_spatial_foa.wav` | 24kHz (Helix) | 4 | 16-bit PCM WAV |

FOA 通道顺序：ACN/SN3D 约定 → **(W, Y, Z, X)**

- W：全向通道
- Y：前后轴
- Z：上下轴
- X：左右轴

---

## 9. 故障排除

### 9.1 常见错误

| 错误信息 | 原因 | 解决方案 |
|----------|------|----------|
| `model asset not found: models/xxx` | 模型权重目录不存在 | `mkdir -p models/xxx` 并放入权重 |
| `CUDA out of memory` | 显存不足 | 设 `preferred_device: "cpu"` |
| `ClearVoice model download failed` | 网络问题 | 设 `HF_ENDPOINT=https://hf-mirror.com` |
| `real model unavailable` | `--real-model-only` 模式下某模型不可用 | 改用 `--allow-fallback` 或修复该模型 |
| `source media must contain non-silent monaural audio` | 源音频非单声道或为静音 | 使用单声道且非静音的 WAV 文件 |
| `refusing to overwrite` | 输出已存在 | 使用 `--overwrite` 或更换 `--run-id` |
| `cannot import HelixModel` | Helix 权重文件不全 | 重新下载 `huggingface-cli download soundsol/helix-v0.7` |

### 9.2 NeRAF 特别说明

NeRAF 的真实推理需要完整的 Nerfstudio 场景（多视角图像 + 声学录音），这在很多场景下不是必须的。如果没有 NeRAF 需要的场景数据：

1. 保持 `allow_fallback: true`（配置文件已默认设置）
2. 声学先验阶段会自动输出合成 JSON（含 RIR stub，RT60=0.35s）
3. 这条合成 JSON 不会影响 Helix 空间化阶段的运行

### 9.3 日志位置

- 运行摘要：`runs/<run-id>/run-summary.json`
- 失败日志：`runs/<run-id>/logs/failure.txt`
- 验证报告：`runs/<run-id>/verification/verification-report.json`
