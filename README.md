# Audio Spatial Voice Pipeline

从嘈杂单声道音频中提取目标说话人纯净人声，推断声学场景 3D 几何结构，并生成目标位置的一阶 Ambisonics (FOA) 空间音频的端到端本地推理流水线。

## 架构概览

```
输入: 嘈杂单声道音频 + 目标人声参考 + 3D 目标位置
  │
  ├─ [阶段一] 目标说话人提取 ── ClearerVoice (FRCRN_SE_16K)
  │    输出: 16kHz 纯净人声 (单声道 WAV)
  │
  ├─ [阶段二] 声学先验推断 ── NeRAF (ICLR 2025)
  │    输出: 声学场景几何 + 房间脉冲响应 (JSON)
  │
  ├─ [阶段三] 空间音频生成 ── Helix v0.7
  │    输出: 24kHz 4通道 FOA WAV (ACN/SN3D: W,Y,Z,X)
  │
  └─ [验证] 合约检查 + 产物冒烟测试
```

## 系统要求

### 硬件

| 组件 | 最低要求 | 推荐配置 |
|------|----------|----------|
| GPU 显存 | 4 GB（仅 ClearerVoice + Helix） | **16 GB+**（全部三模型） |
| 系统内存 | 8 GB | 32 GB |
| CPU 核心 | 4 | 16 |
| 磁盘空间 | 2 GB（最小） | 15 GB（含所有模型权重） |

> **注意**：NeRAF 模型权合约 7.5 GB，需要 **≥8 GB 显存**。如果不跑 NeRAF，4 GB 显存可跑 ClearerVoice + Helix。

### 软件

| 依赖 | 版本 | 说明 |
|------|------|------|
| Python | ≥ 3.11 | |
| PyTorch | ≥ 2.0 | CUDA 或 CPU 版本均可 |
| clearvoice | latest | 自动下载 FRCRN_SE_16K 模型 |
| numpy | ≥ 1.24 | |
| soundfile | ≥ 0.12 | 音频读写 |
| scipy | ≥ 1.10 | 信号处理 |

## 安装

### 1. 克隆仓库

```bash
git clone <repo-url>
cd Audio
```

### 2. 创建虚拟环境

```bash
conda create -n audio-pipeline python=3.11 -y
conda activate audio-pipeline
```

### 3. 安装依赖

```bash
# 安装 PyTorch（根据 CUDA 版本选择）
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu118

# 安装项目 + 音频依赖
pip install -e ".[audio]"

# 安装 ClearVoice（语音增强）
pip install clearvoice
```

### 4. 下载模型权重

```bash
# Helix v0.7（约 10 MB）
huggingface-cli download soundsol/helix-v0.7 --local-dir models/helix

# NeRAF（约 7.5 GB，仅在 GPU 显存 ≥ 8GB 时需要）
huggingface-cli download AmandineBtto/NeRAF --local-dir models/neraf

# ClearerVoice 无需手动下载，首次运行自动从 HuggingFace 下载
```

### 5. 硬件配置

根据实际 GPU 显存修改 `models/hardware-profile.json`：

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

如有需要，还可调整 `models/local-model-setup.json` 中各模型的 `preferred_device`（`cpu` 或 `cuda`）。

### 6. 验证安装

```bash
# 运行就绪检查
python -m audio_pipeline.cli model-readiness \
  --setup-config models/local-model-setup.json \
  --output-dir runs/readiness \
  --hardware-profile models/hardware-profile.json \
  --overwrite

# 预期输出: "overall_status": "ready"
```

## 快速开始

### 一键运行

```bash
# 使用内置合成样本跑一次端到端流水线
python -m audio_pipeline.cli run \
  --default-sample \
  --x 0.5 --y 1.0 --z 0.2 \
  --output-dir runs \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback
```

### 用自己的音频文件

```bash
python -m audio_pipeline.cli run \
  --source path/to/noisy_mic.wav \
  --reference path/to/target_speaker_clean.wav \
  --x 1.5 --y 2.0 --z 0.3 \
  --output-dir runs \
  --model-config runs/local-model-readiness/model-config.json \
  --allow-fallback \
  --run-id my-experiment-001
```

### Python API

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
)
print(result.status)  # "succeeded"
for stage in result.stages:
    print(f"  [{stage.stage}] {stage.model_family} | {stage.status}")
```

## CLI 参考

### `run` — 运行完整流水线

```
python -m audio_pipeline.cli run [选项]

选项:
  --source PATH           源音频文件（单声道 WAV）
  --reference PATH        目标说话人参考音频（单声道 WAV）
  --default-sample        使用内置合成样本
  --x FLOAT               目标 X 坐标（右）
  --y FLOAT               目标 Y 坐标（前）
  --z FLOAT               目标 Z 坐标（上）
  --output-dir DIR        输出目录（默认: runs）
  --run-id ID             指定运行 ID
  --overwrite             覆盖已有输出
  --model-config PATH     模型适配器配置 JSON
  --real-model-only       强制所有三阶段使用真实模型，不允许回退
  --allow-fallback        允许某些阶段使用决定论回退
```

### `verify` — 验证已有运行

```bash
python -m audio_pipeline.cli verify runs/my-experiment-001
```

### `summary` — 查看运行摘要

```bash
python -m audio_pipeline.cli summary runs/my-experiment-001
```

### `compare` — 比较真实模型与回退基线

```bash
python -m audio_pipeline.cli compare runs/real-run runs/fallback-run
```

### `model-readiness` — 本地模型就绪检查

```bash
python -m audio_pipeline.cli model-readiness \
  --setup-config models/local-model-setup.json \
  --output-dir runs/readiness \
  --hardware-profile models/hardware-profile.json
```

### `export-model-config` — 导出适配器配置

```bash
python -m audio_pipeline.cli export-model-config \
  runs/readiness/readiness-report.json \
  --setup-config models/local-model-setup.json \
  --output runs/local-model-readiness/model-config.json \
  --allow-fallback
```

## 运行产物

每次运行在 `runs/<run-id>/` 下生成：

```
runs/<run-id>/
├── extraction/
│   └── clean_target_voice.wav      # 纯净人声
├── acoustic_priors/
│   └── acoustic_priors.json        # 声学先验
├── spatialization/
│   └── target_spatial_foa.wav      # 空间音频（FOA）
├── verification/
│   └── verification-report.json    # 验证报告
├── logs/
│   └── failure.txt                 # 失败日志（仅失败时）
└── run-summary.json                # 完整运行摘要
```

## 项目结构

```
Audio/
├── models/                          # 模型配置与权重
│   ├── hardware-profile.json        # 硬件配置
│   ├── local-model-setup.json       # 模型清单
│   ├── helix/                       # Helix v0.7 权重目录
│   ├── neraf/                       # NeRAF 权重目录
│   └── clearervoice/                # ClearerVoice 目录（模型自动下载）
├── src/audio_pipeline/              # 源代码
│   ├── cli.py                       # 命令行接口
│   ├── pipeline.py                  # 流水线编排
│   ├── contracts.py                 # 数据合约定义
│   ├── model_adapters.py            # 模型适配器配置
│   ├── local_model_setup.py         # 就绪检查与导出
│   ├── verification.py              # 产物验证
│   ├── samples.py                   # 样本生成
│   ├── config.py                    # 运行目录管理
│   └── stages/                      # 三阶段模块
│       ├── extraction.py            # 说话人提取
│       ├── acoustic_priors.py       # 声学先验
│       └── spatialization.py        # 空间化
├── tests/                           # 测试套件
├── docs/                            # 文档
├── specs/                           # 功能规格
└── pyproject.toml                   # 项目配置
```

## 模型说明

| 模型 | 阶段 | 输入 | 输出 | 许可 |
|------|------|------|------|------|
| **ClearerVoice** (FRCRN_SE_16K) | 提取 | 嘈杂单声道 WAV | 16kHz 纯净人声 | Apache 2.0 |
| **NeRAF** (ICLR 2025) | 声学先验 | Nerfstudio 场景数据 | 场景几何 + RIR JSON | CC BY-NC-SA 4.0 |
| **Helix v0.7** | 空间化 | 单声道音频 + 3D 坐标 | 24kHz 4ch FOA WAV | CC BY 4.0 |

## 运行测试

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## 故障排除

| 问题 | 解决方案 |
|------|----------|
| `model asset not found` | 检查 `local-model-setup.json` 中的 `local_asset_path`，确保目录存在 |
| `CUDA out of memory` | 将对应模型的 `preferred_device` 改为 `cpu`，或使用 `--allow-fallback` |
| ClearVoice 首次运行卡住 | 首次运行需从 HuggingFace 下载 FRCRN_SE_16K（约 2GB），耐心等待或设置 HF 镜像 |
| NeRAF `fallback_recommended` | 确认 GPU 显存 ≥ 8GB 且 `estimated_gpu_memory_gb` ≤ 实际显存 |
| `refusing to overwrite` | 使用 `--overwrite` 标志 |
| 输出 WAV SR 不对 | Helix 输出固定 24kHz；决定论回退保持输入采样率 |

## 许可证

本项目代码采用 MIT 许可证。各AI模型遵循各自许可条款：
- ClearerVoice: Apache 2.0
- NeRAF: CC BY-NC-SA 4.0
- Helix v0.7: CC BY 4.0
