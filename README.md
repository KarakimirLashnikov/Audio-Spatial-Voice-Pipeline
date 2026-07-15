# Audio Spatial Voice Pipeline

从嘈杂单声道音频中提取目标说话人纯净人声，推断声学场景 3D 几何结构，并生成目标位置的一阶 Ambisonics (FOA) 空间音频的端到端本地推理流水线。

## 项目名称

**Audio Spatial Voice Pipeline** 可译为 **"空间音频人声管线"**——一个将任意嘈杂语音输入转化为具有真实空间定位感的 3D 音频输出的完整工具链。

## 架构概览

```
输入: 嘈杂单声道音频 + 目标人声参考 + 3D 目标位置
  │
  ├─ [阶段一] 目标说话人提取 ── ClearerVoice (MossFormer2_SE_48K)
  │    输出: 48kHz 纯净人声 (单声道 WAV)
  │
  ├─ [阶段二] 声学先验推断 ── NeRAF (ICLR 2025)
  │    输出: 房间脉冲响应 WAV + 场景配置 (scene_config.json)
  │
  ├─ [阶段三] 空间音频生成 ── Helix v0.7 + RIR 健康检查
  │    输出: 24kHz 4通道 FOA WAV (ACN/SN3D: W,Y,Z,X)
  │    内置: RIR 异常检测 (RMS 异常、包络不衰减、窄带共振)
  │
  └─ [验证] 合约检查 + 产物冒烟测试 + 声学质量评估报告
```

## 系统要求

### 硬件

| 组件     | 最低要求                    | 推荐配置                                   |
| -------- | --------------------------- | ------------------------------------------ |
| GPU 显存 | 无（纯 CPU 可跑全部三模型） | **16 GB+**（全部三模型用 CUDA 加速） |
| 系统内存 | 8 GB                        | 32 GB                                      |
| CPU 核心 | 4                           | 16                                         |
| 磁盘空间 | 3 GB（最小）                | 15 GB（含所有模型权重）                    |

> **注意**：NeRAF 模型权合约 7.5 GB，但 **支持纯 CPU 推理**。ClearVoice (MossFormer2_SE_48K) 约 2 GB，首次运行自动下载。Helix v0.7 约 10 MB。全部三模型均可在 CPU 上运行，GPU 仅用于加速。

### 软件

| 依赖       | 版本    | 说明                             |
| ---------- | ------- | -------------------------------- |
| Python     | ≥ 3.11 |                                  |
| PyTorch    | ≥ 2.0  | CUDA 或 CPU 版本均可             |
| clearvoice | latest  | 自动下载 MossFormer2_SE_48K 模型 |
| numpy      | ≥ 1.24 |                                  |
| soundfile  | ≥ 0.12 | 音频读写                         |
| scipy      | ≥ 1.10 | 信号处理                         |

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

# NeRAF（约 7.5 GB，支持 CPU 推理）
huggingface-cli download AmandineBtto/NeRAF --local-dir models/neraf

# ClearerVoice (MossFormer2_SE_48K) 无需手动下载，首次运行自动从 HuggingFace 下载（约 2 GB）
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

### 方式一：使用 `run.py`（推荐，支持 NeRAF 场景选择）

```bash
# 使用默认音频 + EmptyRoom 场景
python run.py --nerf-scene EmptyRoom --run-id my-first-run

# 使用自己的音频 + 指定场景
python run.py \
  --source mynoisy.wav \
  --ref myclean.wav \
  --nerf-scene FurnishedRoom \
  --run-id my-experiment

# 可用场景: EmptyRoom, FurnishedRoom, apartment_1, apartment_2,
#           frl_apartment_2, frl_apartment_4, office_4, room_2
```

`run.py` 自动完成模型就绪检查 → 导出配置 → 运行流水线 → 生成声学质量报告四步。

### 方式二：使用 CLI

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

> **注意**：CLI 方式需先运行 `model-readiness` 和 `export-model-config` 两步生成 `model-config.json`。`run.py` 自动完成这些步骤。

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

### `run.py` — 一键运行（推荐）

```bash
python run.py [选项]

选项:
  --source PATH             源音频文件 (默认: mynoisy.wav)
  --ref PATH                目标说话人参考音频 (默认: myclear.wav)
  --target-x FLOAT          听者 X 坐标 (默认: 0.5)
  --target-y FLOAT          听者 Y 坐标 (默认: 0.3)
  --target-z FLOAT          听者 Z 坐标 (默认: 0.2)
  --source-x FLOAT          声源 X 坐标 (默认: 0.1)
  --source-y FLOAT          声源 Y 坐标 (默认: 0.1)
  --source-z FLOAT          声源 Z 坐标 (默认: 0.1)
  --nerf-scene SCENE        NeRAF 场景名 (默认: room_2)
  --device {cpu,cuda}       推理设备 (默认: cpu)
  --output-dir DIR          输出目录 (默认: runs)
  --run-id ID               指定运行 ID
  --skip-setup              跳过模型就绪检查
```

> 可用场景: `EmptyRoom`, `FurnishedRoom`, `apartment_1`, `apartment_2`, `frl_apartment_2`, `frl_apartment_4`, `office_4`, `room_2`

### `run` — 运行完整流水线（CLI 方式）

```
python -m audio_pipeline.cli run [选项]

选项:
  --source PATH             源音频文件
  --reference PATH          目标说话人参考音频
  --default-sample          使用内置合成样本
  --x FLOAT                 目标 X 坐标 (右)
  --y FLOAT                 目标 Y 坐标 (前)
  --z FLOAT                 目标 Z 坐标 (上)
  --output-dir DIR          输出目录 (默认: runs)
  --run-id ID               指定运行 ID
  --overwrite               覆盖已有输出
  --model-config PATH       模型适配器配置 JSON
  --real-model-only         强制所有三阶段使用真实模型
  --allow-fallback          允许某些阶段使用确定性回退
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
│   └── clean_target_voice.wav      # 48kHz 纯净人声 (ClearerVoice)
├── acoustic_priors/
│   ├── neraf_rir.wav               # NeRAF 生成的房间脉冲响应
│   └── scene_config.json            # 场景配置 (供后续阶段使用)
├── spatialization/
│   ├── _rir_convolved.wav           # 人声 ⊛ RIR 卷积中间产物
│   └── target_spatial_foa.wav      # 4ch FOA 空间音频 (W,Y,Z,X)
├── verification/
│   └── verification-report.json    # 合约验证报告
├── quality-report.html             # 声学质量评估报告 (含波形/频谱/RIR分析)
├── logs/
│   └── failure.txt                 # 失败日志 (仅失败时)
└── run-summary.json                # 完整运行摘要 (含 progress_events)
```

## 项目结构

```
Audio/
├── models/                          # 模型配置与权重
│   ├── hardware-profile.json        # 硬件配置
│   ├── local-model-setup.json       # 模型清单
│   ├── helix/                       # Helix v0.7 权重目录 (~10 MB)
│   ├── neraf/                       # NeRAF 权重目录 (~7.5 GB)
│   └── clearervoice/                # ClearerVoice 目录 (模型自动下载)
├── src/audio_pipeline/              # 源代码
│   ├── cli.py                       # 命令行接口
│   ├── pipeline.py                  # 流水线编排
│   ├── contracts.py                 # 数据合约定义
│   ├── model_adapters.py            # 模型适配器配置
│   ├── local_model_setup.py         # 就绪检查与导出
│   ├── verification.py              # 产物合约验证
│   ├── quality_assessment.py        # 声学质量评估 + HTML 报告生成
│   ├── samples.py                   # 样本生成
│   ├── config.py                    # 运行目录管理
│   ├── neraf_adapter.py             # NeRAF 独立推理引擎 (零 nerfstudio 依赖)
│   └── stages/                      # 三阶段模块
│       ├── extraction.py            # 说话人提取 (ClearerVoice)
│       ├── acoustic_priors.py       # 声学先验 (NeRAF RIR 生成)
│       └── spatialization.py        # 空间化 (RIR 卷积 + Helix FOA + RIR 健康检查)
├── run.py                           # 一键运行脚本 (推荐入口)
├── params.json                      # run.py 默认参数
├── tests/                           # 测试套件
├── docs/                            # 文档
├── specs/                           # 功能规格
└── pyproject.toml                   # 项目配置
```

## 模型说明

| 模型                                        | 阶段     | 输入                 | 输出                   | 许可            |
| ------------------------------------------- | -------- | -------------------- | ---------------------- | --------------- |
| **ClearerVoice** (MossFormer2_SE_48K) | 提取     | 嘈杂单声道 WAV       | 48kHz 纯净人声         | Apache 2.0      |
| **NeRAF** (ICLR 2025)                 | 声学先验 | 3D 声源+听者位置     | 房间脉冲响应 (RIR) WAV | CC BY-NC-SA 4.0 |
| **Helix v0.7**                        | 空间化   | 单声道音频 + 3D 坐标 | 24kHz 4ch FOA WAV      | CC BY 4.0       |

### 关于 NeRAF

NeRAF (Neural Room Acoustics Framework) 是发表于 ICLR 2025 的神经声学框架。它通过

1. 用预训练的 **3D ResNet** 从场景几何体素网格中提取空间特征，
2. 结合 **正弦位置编码** 和 **球谐函数方向编码** 表示声源/听者的空间关系，
3. 经 **5 层 MLP** 推理出对数幅度 STFT 谱图，
4. 通过 **Griffin-Lim** 算法将谱图反变换为时域 RIR 波形，

从而实现在任意 3D 位置生成物理上合理的房间脉冲响应。

#### 完整版 NeRAF 的强大能力

NeRAF 的完整设计目标是 **同时生成声场和视觉新视角**——

- **声场渲染**: 在场景中任意位置生成空间音频 RIR，支持 mono、binaural、Ambisonics 多种输出格式。
- **视觉新视角合成**: 给定任意相机位姿，渲染对应视角的 RGB 图像。
- **跨模态一致性**: 视觉和听觉共享同一个 3D 场景表征，确保"看到什么就听到什么"。
- **Nerfstudio 集成**: 完整版支持从 RGB 图像、深度图、3D 扫描等数据训练自定义场景，然后在训练好的场景中自由放置声源和听者。

这要求用户具备:

- 目标空间的多视角图像或 3D 扫描数据
- 高性能 GPU (≥16 GB 显存) 用于训练
- Nerfstudio 环境配置 (依赖复杂, 约 50+ Python 包)

#### 为什么当前实现使用官方预训练 Checkpoint

受硬件条件限制，本项目采用 **NeRAF 官方发布的预训练 checkpoint** 作为声学先验的替代方案，
这是务实且可快速验证整体流水线可行性的选择：

| 维度               | 完整版 (nerfstudio 训练)     | 本项目 (预训练 checkpoint)    |
| ------------------ | ---------------------------- | ----------------------------- |
| **硬件需求** | GPU ≥16 GB + 数小时训练     | CPU 推理约 2-5 秒             |
| **数据需求** | 目标空间多视角图像 / 3D 扫描 | 无 — 直接使用                |
| **环境依赖** | Nerfstudio + 50+ Python 包   | PyTorch + numpy (零额外依赖)  |
| **场景数量** | 任意 (自训练)                | 8 个预置场景                  |
| **灵活度**   | 任意位置、朝向、场景         | 预置场景内任意位置            |
| **适用场景** | 产品级、定制化空间音频       | 原型验证、算法研究、快速 demo |

> 💡 本项目独立实现的 `neraf_adapter.py` (~560 行) 完整复现了 NeRAF 音频管线的推理逻辑
> (3D ResNet + 位置编码 + MLP 声场网络 + Griffin-Lim)，
> **完全不需要 Nerfstudio 依赖**，可直接从官方 `.ckpt` 权重文件加载并推理。

#### 完全版实现思路

当硬件条件允许时，升级到完整版 NeRAF 的路径如下:

1. **安装 Nerfstudio**:

   ```bash
   pip install nerfstudio
   ```
2. **采集场景数据**: 拍摄目标房间的多视角照片或录制视频 (推荐 50-200 张)，运行 COLMAP 进行 SfM 重建。
3. **训练自定义场景**:

   ```bash
   ns-train nerfacto --data <场景图片目录>
   ```
4. **将训练好的 NeRF 接入 NeRAF 管线**: NeRAF 同时训练视觉和音频分支，
   训练完成后可调用 `generate_rir()` 在场景中任意位置生成高保真 RIR。
5. **替换 adapte**: 将本项目 `neraf_adapter.py` 的轻量加载替换为
   Nerfstudio pipeline 直接加载，即可在自训练场景中生成空间音频。

这种"先验证后升级"的策略确保: 在获得 GPU 资源前，已经完成了除场景训练外的全部管线开发和调优工作。

## Training Custom NeRAF Scenes

从图像/视频训练自定义 NeRAF 场景，生成可在推理管线中使用的空间音频场景。

### 硬件要求

- **NVIDIA GPU** (CUDA)，≥ 8 GB VRAM（16 GB 推荐）
- COLMAP 已安装并在 PATH 上

### 安装训练依赖

```bash
pip install -e ".[training]"
# COLMAP 需要单独安装: https://colmap.github.io/
```

### 快速开始

```bash
# 1. 验证场景数据质量
python -m audio_pipeline.cli validate-data \
  --input my_room_photos/ \
  --output-dir runs/validation

# 2. 训练自定义场景 (数据验证 → COLMAP → NeRF → NeRAF → 导出)
python -m audio_pipeline.cli train \
  --input my_room_photos/ \
  --scene-name my_living_room \
  --output-dir runs/training \
  --auto-train

# 3. 使用自定义场景运行推理管线
python run.py \
  --source mynoisy.wav \
  --ref myclean.wav \
  --nerf-scene my_living_room \
  --device cuda
```

### 训练 CLI 命令

| 命令 | 说明 |
|---|---|
| `validate-data` | 验证场景数据质量 (图像清晰度、特征覆盖、RIR质量) |
| `train` | 端到端训练 (验证 → COLMAP → NeRF → NeRAF → 导出) |
| `export-scene` | 从已完成训练运行中导出场景 checkpoint |

### 恢复中断的训练

```bash
# 恢复指定运行
python -m audio_pipeline.cli train --resume train-<id>

# 恢复最新的中断运行
python -m audio_pipeline.cli train --resume-latest --output-dir runs/training
```

### 合成声学监督 (无 RIR 测量)

当没有真实 RIR 测量时，系统使用几何声学模拟 (image-source 方法) 作为监督信号。使用 `--no-rir` 运行训练，导出的场景标记为 `supervision: "synthetic"` — 结构检查通过但空间精度较低。

## 运行测试

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## 故障排除

| 问题                      | 解决方案                                                                                                                                                                     |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `model asset not found` | 检查`local-model-setup.json` 中的 `local_asset_path`，确保目录存在                                                                                                       |
| `CUDA out of memory`    | 将对应模型的`preferred_device` 改为 `cpu`；NeRAF 和 ClearVoice 均支持 CPU 推理                                                                                           |
| ClearVoice 首次运行卡住   | 首次运行需从 HuggingFace 下载 MossFormer2_SE_48K（约 2 GB），耐心等待或设置 HF 镜像                                                                                          |
| NeRAF 下载失败            | 确认`models/neraf/weights/` 存在且包含场景子目录 (RAF/, SoundSpaces/)                                                                                                      |
| EmptyRoom 输出刺耳        | 这是 NeRAF EmptyRoom RIR 的已知问题 (包络不衰减+窄带共振)。流水线已内置自动修复 (RT60=150ms 衰减包络+多频陷波)，`progress_events` 中可看到 `[RIR Health]` 警告和修复记录 |
| `refusing to overwrite` | 使用`--overwrite` 标志 (CLI 方式)，或删除已有运行目录                                                                                                                      |
| 输出 WAV 采样率不对       | Helix 输出固定 24kHz；确定性回退保持输入采样率。ClearerVoice 输出 48kHz                                                                                                      |
| NeRAF 场景不存在          | 检查`--nerf-scene` 参数，可用场景见 `python -c "from audio_pipeline.neraf_adapter import list_available_scenes; print(list_available_scenes())"`                         |

## 许可证

本项目代码采用 MIT 许可证。各AI模型遵循各自许可条款：

- ClearerVoice: Apache 2.0
- NeRAF: CC BY-NC-SA 4.0
- Helix v0.7: CC BY 4.0
