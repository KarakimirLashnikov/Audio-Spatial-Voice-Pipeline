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
- [9. NeRAF 场景说明](#9-neraf-场景说明)
- [10. 故障排除](#10-故障排除)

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
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu118
```

CPU 版本：

```bash
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
```

> **注意**：本项目所有模型均支持纯 CPU 推理，GPU 仅用于加速。无 GPU 的情况下仍可完整运行全部三阶段流水线。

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

无需手动下载。首次运行时 `clearvoice` 包会自动从 HuggingFace 拉取 `MossFormer2_SE_48K` 模型（48kHz 语音增强）。

仅在 `models/local-model-setup.json` 中确保 `local_asset_path` 指向的目录存在：

```bash
mkdir -p models/clearervoice
```

> **注意**：如果网络受限，可通过设置 `HF_ENDPOINT=https://hf-mirror.com` 使用 HuggingFace 镜像。

### 2.3 NeRAF（约 7.5 GB，支持 CPU 推理）

```bash
huggingface-cli download AmandineBtto/NeRAF --local-dir models/neraf
```

下载后的目录结构应为：

```
models/neraf/weights/
├── RAF/
│   ├── EmptyRoom_NeRAF/NeRAF/<timestamp>/nerfstudio_models/step-*.ckpt
│   └── FurnishedRoom_NeRAF/NeRAF/<timestamp>/nerfstudio_models/step-*.ckpt
└── SoundSpaces/
    ├── apartment_1_NeRAF/NeRAF/<timestamp>/nerfstudio_models/step-*.ckpt
    ├── apartment_2_NeRAF/NeRAF/<timestamp>/nerfstudio_models/step-*.ckpt
    └── ...
```

> NeRAF 模型虽大（7.5 GB），但本项目的独立推理引擎 `neraf_adapter.py`（~560 行）**完全不需要 Nerfstudio 依赖**，可直接从官方 `.ckpt` 权重文件加载并在 CPU 上推理。推理耗时约 2-5 秒/RIR（CPU）。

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
| `gpu_memory_gb` | GPU 显存（GB） |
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
| `allow_fallback` | 是否允许使用确定性回退 |

**常见调整**：

```bash
# 所有模型用 CPU（无需 GPU）
# 将各模型的 preferred_device 改为 "cpu"

# NeRAF 走 GPU 加速
# preferred_device: "cuda"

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
  "overall_status": "ready",
  "entries": [
    {
      "model_family": "ClearerVoice",
      "classification": "ready",
      "selected_device": "cpu",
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

### 5.1 方式一：`run.py`（推荐，一键运行）

`run.py` 自动完成 就绪检查 → 导出配置 → 运行流水线 → 生成质量报告 四步。

```bash
# 使用默认音频 + 指定 NeRAF 场景
python run.py --nerf-scene FurnishedRoom --run-id my-first-run

# 使用自定义音频
python run.py \
  --source /data/source/noisy_recording.wav \
  --ref /data/speaker_bob/enrollment.wav \
  --nerf-scene EmptyRoom \
  --target-x 1.5 --target-y 2.0 --target-z 0.3 \
  --run-id bob-in-room

# 可用 NeRAF 场景
# EmptyRoom, FurnishedRoom, apartment_1, apartment_2,
# frl_apartment_2, frl_apartment_4, office_4, room_2
```

参数参考 `params.json` 和命令行 `--help`。

### 5.2 方式二：CLI 分步运行

**快速测试（内置合成样本）**：

```bash
python -m audio_pipeline.cli run \
  --default-sample \
  --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback
```

**使用自定义音频**：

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

单位：米

```bash
# 正前方 2 米，耳朵高度
--target-x 0.0 --target-y 2.0 --target-z 0.0

# 右前方 1.5 米，上方 0.5 米
--target-x 1.5 --target-y 1.5 --target-z 0.5

# 正左侧 1 米
--target-x -1.0 --target-y 0.0 --target-z 0.0
```

### 5.4 运行模式

| 选项 | 行为 |
|------|------|
| 默认（无附加选项） | 无模型配置，全部走确定性回退 |
| `--model-config PATH` | 按适配器配置运行，未配置的阶段回退 |
| `--model-config PATH --allow-fallback` | 模型优先，失败时自动回退 |
| `--model-config PATH --real-model-only` | **强制**三阶段全部真实模型，任一失败则整体失败 |

### 5.5 输出产物

```
runs/<run-id>/
├── extraction/
│   └── clean_target_voice.wav      # 48kHz 纯净人声 (ClearerVoice MossFormer2_SE_48K)
├── acoustic_priors/
│   ├── neraf_rir.wav               # NeRAF 生成的房间脉冲响应 (48kHz 单声道)
│   └── scene_config.json            # 场景配置 (供 spatialization 阶段读取)
├── spatialization/
│   ├── _rir_convolved.wav           # 人声 ⊛ RIR 卷积中间产物
│   └── target_spatial_foa.wav      # 4ch FOA 空间音频 (24kHz, W,Y,Z,X)
├── verification/
│   └── verification-report.json    # 合约验证报告
├── quality-report.html             # 声学质量评估报告 (波形/频谱/RIR分析)
├── logs/
│   └── failure.txt                 # 失败日志 (仅失败时)
└── run-summary.json                # 完整运行摘要 (含 progress_events)
```

---

## 6. 验证与分析

### 6.1 查看运行摘要

```bash
python -m audio_pipeline.cli summary runs/my-experiment-001
```

### 6.2 声学质量评估报告

每次 `run.py` 运行后自动在 `runs/<run-id>/quality-report.html` 生成自包含的 HTML 质量报告，包含：

- **提取阶段**: SNR 改进、分段 SNR、与参考音频的 Pearson 相关性
- **声学先验阶段**: RT60、EDT、C50 (清晰度指数)、DRR (直达混响比)、Schroder 衰减曲线
- **空间化阶段**: RMS/峰值能量、频谱因子、纯净人声 vs 空间化输出频谱对比、波形可视化

在浏览器中打开 `quality-report.html` 即可查看。

### 6.3 独立验证运行产物

```bash
python -m audio_pipeline.cli verify runs/my-experiment-001
```

验证检查项：
- WAV 文件存在且可读
- 非静音
- 通道数匹配（4 通道 FOA）
- FOA 通道顺序正确（W,Y,Z,X）

### 6.4 比较真实模型 vs 回退基线

```bash
# 先跑一次真实模型运行
python run.py --nerf-scene FurnishedRoom --run-id real-run

# 再跑一次纯回退运行
python -m audio_pipeline.cli run \
  --default-sample --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs --run-id fallback-run \
  --overwrite

# 比较两者
python -m audio_pipeline.cli compare runs/real-run runs/fallback-run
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
    for evt in stage.progress_events:
        print(f"    - {evt}")
```

### 7.2 独立验证

```python
from audio_pipeline.verification import verify_artifacts

artifacts = result.stages  # from run_pipeline return value
report = verify_artifacts("api-test-001", artifacts, "runs/api-test-001/verification/report.json")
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

### 7.4 NeRAF 独立推理

```python
from audio_pipeline.neraf_adapter import load_neraf_model, list_available_scenes

print("Available scenes:", list_available_scenes())

# 加载 EmptyRoom 场景
model = load_neraf_model("EmptyRoom", "models/neraf/weights", device="cpu")

# 在场景中生成 RIR
rir = model.generate_rir(
    mic_position=(1.0, 0.5, 0.0),      # 听者位置 (x, y, z)
    source_position=(0.0, 0.0, 0.0),    # 声源位置
    rotation_deg=0.0,
    device="cpu",
)
# rir: [1, samples] numpy array → mono RIR 波形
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

ClearerVoice + Helix + NeRAF 均 `ready`（NeRAF 约 7.5 GB 权重，但推理时显存峰值更低）：

- 将 NeRAF 的 `preferred_device` 设为 `"cuda"` 以利用 GPU 加速
- 或设为 `"cpu"` 避免显存竞争

**场景 C：纯 CPU（无 GPU）**

全部三模型 `ready`，使用 CPU 推理：

```json
{
  "gpu_memory_gb": 0,
  "permitted_devices": ["cpu"]
}
```

各模型 `preferred_device` 都设为 `"cpu"`。NeRAF CPU 推理约 2-5 秒/RIR，ClearVoice 约 3-8 秒/4 秒音频。

### 8.2 调整模型使用策略

在 `models/local-model-setup.json` 中：

```json
{
  "model_family": "NeRAF",
  "allow_fallback": true,
  "preferred_device": "cuda",
  "estimated_gpu_memory_gb": 7.5
}
```

### 8.3 输出格式约定

| 阶段 | 输出 | 采样率 | 通道数 | 格式 |
|------|------|--------|--------|------|
| extraction | `clean_target_voice.wav` | 48kHz | 1 | 16-bit PCM WAV |
| acoustic_priors | `neraf_rir.wav` | 48kHz (RAF) / 22.05kHz (SoundSpaces) | 1 (RAF) / 2 (SoundSpaces) | 16-bit PCM WAV |
| spatialization | `target_spatial_foa.wav` | 24kHz (Helix) / 48kHz (RIR fallback) | 4 | 16-bit PCM WAV |

FOA 通道顺序：ACN/SN3D 约定 → **(W, Y, Z, X)**

- W：全向通道
- Y：前后轴
- Z：上下轴
- X：左右轴

---

## 9. NeRAF 场景说明

### 9.1 可用预训练场景

NeRAF 官方提供了 8 个预训练场景，分为两类：

**RAF 场景** (48kHz, 单声道 RIR)：
| 场景 | 特点 |
|------|------|
| `EmptyRoom` | 空房间，强反射。**已内置 RIR 修复**（衰减包络+多频陷波） |
| `FurnishedRoom` | 带家具房间，正常混响 |

**SoundSpaces 场景** (22.05kHz, 双耳 RIR)：
| 场景 | 特点 |
|------|------|
| `apartment_1` | 公寓 1 |
| `apartment_2` | 公寓 2 |
| `frl_apartment_2` | 带家具客厅公寓 |
| `frl_apartment_4` | 带家具客厅公寓 (大型) |
| `office_4` | 办公室 |
| `room_2` | 房间 2 |

### 9.2 EmptyRoom 的已知问题与内置修复

> **问题**：EmptyRoom 的 RIR 包络在峰值后完全不衰减（持续到 314ms），且存在多个窄带房间模态共振（317Hz、1.5-4.1kHz），导致卷积后的人声被刺耳的持续共鸣淹没。

流水线已内置自动修复 (`_process_emptyroom_rir`)：
- 在 RIR 峰值后施加指数衰减包络 (RT60=150ms)，模拟自然混响
- 对 6 个主要共振频率施加 Q=3 陷波滤波器
- 修复仅在 EmptyRoom 场景触发，不影响其他场景

此外，`_check_rir_health()` 对所有场景的 RIR 进行三项健康检查（RMS 异常、包络衰减、窄带共振），
异常时会通过 `progress_events` 警告用户。对于 EmptyRoom，健康警告后紧跟修复记录；
对于其他场景，仅报告警告（不自动修复）。

### 9.3 完整版 vs 预训练 Checkpoint

| 维度 | 完整版 (nerfstudio 训练) | 本项目 (预训练 checkpoint) |
|------|--------------------------|---------------------------|
| **硬件需求** | GPU ≥16 GB + 数小时训练 | CPU 推理约 2-5 秒 |
| **数据需求** | 目标空间多视角图像 / 3D 扫描 | 无 — 直接使用 |
| **环境依赖** | Nerfstudio + 50+ Python 包 | PyTorch + numpy (零额外依赖) |
| **场景数量** | 任意（自训练） | 8 个预置场景 |
| **灵活度** | 任意位置、朝向、场景 | 预置场景内任意位置 |
| **适用场景** | 产品级、定制化空间音频 | 原型验证、算法研究、快速 demo |

### 9.4 升级到完整版

当 GPU 资源充足时，升级路径：
1. 安装 Nerfstudio：`pip install nerfstudio`
2. 采集目标房间的多视角照片（推荐 50-200 张），运行 COLMAP 进行 SfM 重建
3. 训练自定义 NeRF：`ns-train nerfacto --data <场景图片目录>`
4. 将训练好的 NeRF 接入 NeRAF 管线进行联合训练
5. 替换本项目 adapter 为 Nerfstudio pipeline 加载

---

## 10. 故障排除

### 10.1 常见错误

| 错误信息 | 原因 | 解决方案 |
|----------|------|----------|
| `model asset not found: models/xxx` | 模型权重目录不存在 | 下载对应模型权重到 `models/` 目录 |
| `CUDA out of memory` | 显存不足 | 设 `preferred_device: "cpu"`，所有模型均支持 CPU |
| `ClearVoice model download failed` | 网络问题 | 设 `HF_ENDPOINT=https://hf-mirror.com` |
| `real model unavailable` | `--real-model-only` 模式下某模型不可用 | 改用 `--allow-fallback` 或修复该模型 |
| `source media must contain non-silent audio` | 源音频为静音或不可读 | 使用非静音的 WAV 文件 |
| `refusing to overwrite` | 输出已存在 | 删除已有运行目录或更换 `--run-id` |
| `cannot import HelixModel` | Helix 权重文件不全 | 重新下载 `huggingface-cli download soundsol/helix-v0.7 --local-dir models/helix` |
| `Unknown scene 'xxx'` | NeRAF 场景名无效 | 用 `python -c "from audio_pipeline.neraf_adapter import list_available_scenes; print(list_available_scenes())"` 查看可用场景 |
| NeRAF checkpoint 目录不存在 | 权重文件结构不对 | 确保 `models/neraf/weights/RAF/<scene>_NeRAF/NeRAF/<timestamp>/nerfstudio_models/` 下有 `.ckpt` 文件 |
| EmptyRoom 输出刺耳 | NeRAF EmptyRoom RIR 异常 | 流水线已内置修复，检查 `progress_events` 中是否有 `[RIR Health]` 警告和修复记录 |

### 10.2 RIR 健康警告说明

在 `run-summary.json` 的 `spatialization` 阶段 `progress_events` 中可能出现的 RIR 健康警告：

| 警告类型 | 含义 | 严重程度 |
|----------|------|----------|
| `RIR RMS unusually high` | RIR 能量远超正常值（>100x），会淹没干信号 | ⚠️ 高 — EmptyRoom 自动修复 |
| `RIR envelope shows little decay` | RIR 峰值后包络不衰减，导致不自然的持续混响 | ⚠️ 高 — EmptyRoom 自动修复 |
| `RIR spectrum has narrow-band dominance` | 存在窄带频谱共振（房间模态），可能产生刺耳声 | ⚠️ 中 — EmptyRoom 自动修复 |
| `RIR is effectively silent` | RIR 接近静音，卷积无效果 | 🔴 严重 — 检查 NeRAF 生成过程 |

> 对于 EmptyRoom 场景，三条警告后会紧跟修复记录。对于其他场景，警告仅作提示，不自动干预。

### 10.3 日志位置

- 运行摘要：`runs/<run-id>/run-summary.json`
- 失败日志：`runs/<run-id>/logs/failure.txt`
- 验证报告：`runs/<run-id>/verification/verification-report.json`
- 质量报告：`runs/<run-id>/quality-report.html`
