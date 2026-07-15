# NeRAF 全流程训练框架

**状态**：设计完成，代码框架已实现，**未经硬件验证**（因缺乏 ≥8 GB VRAM 的 NVIDIA GPU 环境）

**最后更新**：2026-07-16

---

## 重要声明

> ⚠️ **本训练框架的代码已实现（`src/audio_pipeline/training/`），但尚未在任何 GPU 环境中实际运行和验证。**
>
> 原因：NeRAF 全流程训练要求 **NVIDIA GPU（CUDA）且 VRAM ≥ 8 GB（推荐 16 GB+）**，同时依赖 COLMAP（系统级 C++ 程序）和 nerfstudio（Python 深度学习训练框架）。当前开发环境不具备这些硬件条件，因此：
>
> - 所有代码按设计意图和规格编写，通过了语法检查和导入验证
> - 端到端训练流程的正确性、收敛性、性能指标（PSNR ≥ 25 dB、12 小时完成训练等）均为设计目标，**尚未实测**
> - 在具备 GPU 硬件后，应按照本文档的验证步骤进行首次运行

---

## 目录

- [1. 设计目标](#1-设计目标)
- [2. 系统架构](#2-系统架构)
- [3. 期望的运行方式](#3-期望的运行方式)
- [4. 模块说明](#4-模块说明)
- [5. 数据流与状态机](#5-数据流与状态机)
- [6. 硬件要求与错误处理](#6-硬件要求与错误处理)
- [7. 与现有推理管线的集成](#7-与现有推理管线的集成)
- [8. 首次验证指南](#8-首次验证指南)

---

## 1. 设计目标

### 1.1 背景

现有系统仅支持 NeRAF 的 **推理**——使用官方预训练的 8 个场景（EmptyRoom、FurnishedRoom、apartment_1/2、frl_apartment_2/4、office_4、room_2）生成房间脉冲响应 (RIR)。操作者无法训练自己的场景。

### 1.2 本框架要解决的问题

扩展系统以支持 NeRAF 的完整生命周期：

```
采集场景数据 → 数据验证 → COLMAP SfM → NeRF 视觉预训练 → NeRAF 声学联合训练 → 导出 → 推理
```

### 1.3 核心设计要求

| # | 需求 | 说明 |
|---|------|------|
| FR-001 | GPU 强制检测 | 启动时检测 CUDA GPU，无 GPU 则报错退出（零等待） |
| FR-002 | VRAM 门槛 | 最低 8 GB VRAM，不足则报告要求值 vs 实际值并退出 |
| FR-003 | COLMAP 预检 | 在 GPU 计算开始前检查 COLMAP 是否在 PATH 上 |
| FR-005 | 输入格式 | 接受图片目录 (JPEG/PNG) 或视频文件 (MP4/MOV/AVI/MKV) |
| FR-006 | COLMAP SfM | 自动运行特征提取 → 穷举匹配 → 稀疏重建 |
| FR-008 | 数据验证 | 5 项训练前检查：图像清晰度、特征覆盖率、SfM 注册率、RIR 信噪比、点云范围 |
| FR-009 | NeRF 预训练 | 使用 nerfstudio 的 nerfacto 模型进行视觉场景训练 |
| FR-013 | NeRAF 联合训练 | 加载 NeRF checkpoint，初始化音频分支，联合训练 |
| FR-014 | 合成声学监督 | 无真实 RIR 时，使用 image-source 方法生成合成 RIR 作为监督信号 |
| FR-016 | 场景导出 | 从完整 checkpoint 提取仅含推理所需权重的精简 checkpoint |
| FR-020 | 管线集成 | 自定义场景通过 `--nerf-scene <场景名>` 与预训练场景一样使用 |

---

## 2. 系统架构

### 2.1 模块组织

```
src/audio_pipeline/training/          # 新增：训练子包
├── __init__.py                       # 公共 API 出口 + 唯一 utc_now() 定义
├── gpu_check.py                      # GPU 检测、VRAM 验证、硬性强制 (FR-001~004)
├── training_log.py                   # JSON Lines 训练进度日志 + stderr 可读摘要 (FR-011)
├── training_run.py                   # TrainingRun 状态机、场景名验证、resume 支持
├── data_ingestion.py                 # COLMAP SfM 管道 + 视频帧提取 (FR-005, FR-006)
├── data_validation.py                # 5 项数据质量检查 + 报告生成 (FR-008, SC-002)
├── synthetic_rir.py                  # image-source 合成 RIR (pyroomacoustics) (FR-014)
├── nerf_trainer.py                   # NeRF 视觉预训练 (nerfstudio nerfacto) (FR-009~012)
├── neraf_trainer.py                  # NeRAF 声学联合训练 + 质量验证 (FR-013~015, T023)
└── scene_exporter.py                 # 音频推理权重提取、注册、烟雾测试 (FR-016~018)

src/audio_pipeline/
├── neraf_adapter.py                  # [扩展] 动态场景注册表、自定义场景自动发现
├── stages/acoustic_priors.py         # [扩展] 自定义场景 checkpoint 路径解析
├── cli.py                            # [扩展] train / validate-data / export-scene 子命令
└── config.py                         # [扩展] create_training_run_directory()

run.py                                # [扩展] --nerf-scene 支持动态场景列表
models/local-model-setup.json         # [扩展] NeRAF-Custom 适配器条目
```

### 2.2 架构分层

```
┌──────────────────────────────────────────────────┐
│              CLI 层 (cli.py)                      │
│  train │ validate-data │ export-scene             │
│  信号处理 (SIGINT/SIGTERM → 'interrupted')        │
└────────────────────┬─────────────────────────────┘
                     │
┌────────────────────┴─────────────────────────────┐
│              编排层                                │
│  TrainingRunManager: 状态机 + 阶段追踪 + 持久化     │
│  TrainingLogger: JSONL 日志 + stderr 可读输出      │
└────────────────────┬─────────────────────────────┘
                     │
┌────────────────────┴─────────────────────────────┐
│              执行层                                │
│  gpu_check → data_validation → data_ingestion     │
│  → nerf_trainer → neraf_trainer → scene_exporter  │
└────────────────────┬─────────────────────────────┘
                     │
┌────────────────────┴─────────────────────────────┐
│              基础层 (现有)                          │
│  neraf_adapter (NeRAFInferenceModel)              │
│  contracts (TrainingStatus, StageArtifact)         │
│  verification (inspect_audio, verify_artifacts)    │
└──────────────────────────────────────────────────┘
```

---

## 3. 期望的运行方式

### 3.1 环境准备

```bash
# 1. 创建环境
conda create -n neraf-training python=3.11 -y
conda activate neraf-training

# 2. 安装项目 + 训练依赖
cd /path/to/Audio
pip install -e ".[audio,dev,training]"
# training 组包含: nerfstudio>=1.0, torch>=2.0, torchaudio, opencv-python, pyroomacoustics

# 3. 安装 COLMAP（系统级，需单独安装）
# Ubuntu/Debian:  sudo apt install colmap
# macOS:         brew install colmap
# Windows:       下载 https://colmap.github.io/

# 4. 验证 GPU
python -c "import torch; assert torch.cuda.is_available(), 'CUDA GPU required'; print(torch.cuda.get_device_name(0))"
# 期望输出: NVIDIA GeForce RTX 4080 (或类似型号)

# 5. 验证 COLMAP
colmap --help
# 期望输出: COLMAP 帮助文本
```

### 3.2 场景数据准备

```
my_room_photos/                    # 输入目录
├── IMG_0001.jpg                   # 多视角照片 (50-200 张推荐)
├── IMG_0002.jpg
├── ...
└── IMG_0050.jpg

my_room_rir.wav                    # 可选: 真实 RIR 测量 (无则使用合成监督)
```

拍摄建议：
- 覆盖房间的各个角落和方向
- 相邻照片之间有 ≥60% 的重叠区域
- 避免纯白墙壁（无纹理特征的区域会导致 COLMAP 失败）
- 使用固定焦距，不要缩放
- 如果是视频录制，缓慢平移扫描整个房间

### 3.3 期望的 CLI 工作流

#### 第一步：数据验证

```bash
python -m audio_pipeline.cli validate-data \
  --input my_room_photos/ \
  --rir my_room_rir.wav \          # 可选
  --output-dir runs/validation
```

**期望输出** (`runs/validation/data-validation-report.json`)：

```json
{
  "report_id": "data-validation-...",
  "input_path": "my_room_photos/",
  "input_type": "image_directory",
  "overall_status": "pass",
  "checks": [
    {
      "name": "image_sharpness",
      "status": "pass",
      "detail": "48/50 images sharp (avg Laplacian variance=342.5)",
      "metrics": {"total_images": 50, "blurry_count": 2, "average_laplacian_variance": 342.5}
    },
    {
      "name": "feature_coverage",
      "status": "pass",
      "detail": "Average 847 features/image. 0/50 below threshold (100)",
      "metrics": {"total_images": 50, "low_feature_count": 0}
    },
    {
      "name": "sfm_registration",
      "status": "warning",
      "detail": "COLMAP output not yet available — run COLMAP first."
    },
    {
      "name": "rir_snr",
      "status": "pass",
      "detail": "RIR OK: 1.24s, RMS=0.0321, peak=0.7840",
      "metrics": {"rir_provided": true, "duration_seconds": 1.24, "rms": 0.0321}
    },
    {
      "name": "point_cloud_extent",
      "status": "warning",
      "detail": "COLMAP output not yet available."
    }
  ],
  "created_at": "2026-07-16T..."
}
```

> **注**：`sfm_registration` 和 `point_cloud_extent` 在 COLMAP 运行前输出 `warning` 而非 `fail`——这是预期行为，它们需要在 COLMAP 完成后才有数据。

#### 第二步：训练

```bash
python -m audio_pipeline.cli train \
  --input my_room_photos/ \
  --scene-name my_living_room \
  --rir my_room_rir.wav \          # 可选：真实 RIR → supervision: "real_rir"
  --output-dir runs/training \
  --auto-train                      # 验证通过后自动继续（无需人工确认）
```

期望流程（系统自动串行执行）：

```
[GPU]  NVIDIA GeForce RTX 4080 | VRAM: 16.0 GB total, 12.0 GB free | CUDA: 12.1
[Train] Training run created: train-a1b2c3d4e5f6

Phase 1/5: Data validation
  image_sharpness ........ pass
  feature_coverage ...... pass
  sfm_registration ...... warning (not yet run)
  rir_snr ............... pass
  point_cloud_extent .... warning (not yet run)
  → overall: pass

Phase 2/5: COLMAP SfM
[COLMAP] Feature extraction ... done (47/50 images)
[COLMAP] Exhaustive matching ... done
[COLMAP] Sparse reconstruction ... done (45 cameras registered)

Phase 3/5: NeRF visual pre-training
[NeRF] Starting visual pre-training with nerfacto
[NeRF] GPU: NVIDIA GeForce RTX 4080 (16.0 GB)
[iter      0]  loss=1.234567  PSNR=12.34 dB  GPU=8234 MB  elapsed=12s
[iter   1000]  loss=0.023456  PSNR=24.56 dB  GPU=8456 MB  elapsed=245s
[iter   2000]  loss=0.012345  PSNR=27.89 dB  GPU=8432 MB  elapsed=487s
...
[iter  30000]  loss=0.001234  PSNR=32.10 dB  GPU=8410 MB  elapsed=7200s
[NeRF] Training complete. Final checkpoint: runs/training/train-a1b2c3/nerf_checkpoints/step-000030000.ckpt

Phase 4/5: NeRAF joint audio-visual training
[NeRAF] Starting joint audio-visual training
[NeRAF] Supervision: real RIR
[iter      0]  loss=0.500000  GPU=10234 MB  elapsed=5s
[iter     10]  loss=0.023400  GPU=10250 MB  elapsed=45s
...
[iter    100]  loss=0.001200  GPU=10230 MB  elapsed=420s
[NeRAF] Running audio quality verification...
[NeRAF] RIR RMS energy: 0.045032
[NeRAF] Decay check: early=0.089234 late=0.003421 (OK)
[NeRAF] Audio quality verification complete.
[NeRAF] Training complete.

Phase 5/5: Export
[Export] Full checkpoint: 15234.5 MB
[Export] Slim checkpoint: 5421.2 MB (36% of full size)
[Export] Scene 'my_living_room' registered in scene registry.
[Export] Available via --nerf-scene my_living_room
[Verify] Scene export smoke test passed.

Training complete! Scene 'my_living_room' is ready.
Run ID: train-a1b2c3d4e5f6
```

#### 第三步：使用自定义场景推理

```bash
# 与预训练场景完全相同的用法
python run.py \
  --source mynoisy.wav \
  --ref myclean.wav \
  --nerf-scene my_living_room \
  --device cuda \
  --run-id living-room-test
```

期望输出：标准流水线产物（`clean_target_voice.wav` → `neraf_rir.wav`（使用自定义场景权重） → `target_spatial_foa.wav`），`my_living_room` 出现在 `--nerf-scene` 的可用选项中。

### 3.4 训练中断与恢复

```bash
# 发送 Ctrl+C 或 SIGTERM
# 期望行为：当前阶段完成后保存 checkpoint 并退出
[Train] Interrupt received — will save state and exit after current phase.
[Train] Interrupted during nerf_training. Saving state...

# 恢复
python -m audio_pipeline.cli train --resume train-a1b2c3d4e5f6
# 或
python -m audio_pipeline.cli train --resume-latest --output-dir runs/training

# 期望：从最近一次成功保存的 checkpoint 继续，丢失不超过 100 次迭代
```

### 3.5 合成监督模式（无 RIR 测量）

```bash
python -m audio_pipeline.cli train \
  --input my_room_photos/ \
  --scene-name synth_test \        # 不传 --rir → 自动使用合成监督
  --output-dir runs/training \
  --auto-train
```

期望：训练正常完成，但导出场景的 metadata 中 `supervision: "synthetic"`，且日志输出 `NOTE: Synthetic supervision — lower spatial accuracy expected.`。合成 RIR 由 pyroomacoustics 的 image-source 方法从 COLMAP 点云估算的房间尺寸生成。

### 3.6 GPU 不足时的硬性拒绝

```bash
# 场景 A：无 GPU
$ CUDA_VISIBLE_DEVICES="" python -m audio_pipeline.cli train --input ./photos --scene-name test
ERROR: CUDA-capable GPU required for NeRAF training.
Detected: No CUDA GPU available.
Action: Run on a machine with an NVIDIA GPU and CUDA toolkit installed.
(exit code 1, 完成时间 < 3 秒)

# 场景 B：GPU 显存不足
$ python -m audio_pipeline.cli train --input ./photos --scene-name test --min-vram 16
ERROR: Insufficient GPU VRAM for NeRAF training.
Required: 16.0 GB VRAM
Detected: 8.0 GB VRAM (NVIDIA GeForce RTX 3070)
Action: Use a GPU with at least 8 GB VRAM (16 GB recommended).
(exit code 1)

# 场景 C：COLMAP 未安装
$ python -m audio_pipeline.cli train --input ./photos --scene-name test
[GPU]  NVIDIA GeForce RTX 4080 | VRAM: 16.0 GB total | CUDA: 12.1
ERROR: COLMAP not found on PATH.
Installation instructions:
  - Linux (apt):     sudo apt install colmap
  - macOS (brew):    brew install colmap
  - Windows:         Download from https://colmap.github.io/
(exit code 1, 检测在 GPU 工作之前完成)
```

---

## 4. 模块说明

### 4.1 gpu_check.py — GPU 检测与强制

```
detect_gpu(min_vram_gb=8.0) → GPUInfo
    ├── 检查 torch.cuda.is_available()
    ├── 读取设备名称、总 VRAM、空闲 VRAM
    ├── 检查 CUDA 版本
    └── 返回 GPUInfo (含 meets_requirement 判定)

enforce_gpu(min_vram_gb=8.0) → GPUInfo
    ├── 调用 detect_gpu()
    ├── 写 GPU 信息到 stderr (FR-004 诊断日志)
    ├── 不满足 → 打印错误消息 + raise GPURuntimeError
    └── 满足 → 返回 GPUInfo
```

`GPURuntimeError` 由 CLI 层捕获，转换为 `sys.exit(1)`。

### 4.2 training_log.py — 训练进度日志

每行一条 JSON，写入 `<output_dir>/training_log.jsonl`：

```jsonl
{"event": "training_started", "timestamp": "2026-07-16T00:00:00.000Z"}
{"iteration": 0, "loss": 1.234, "psnr": 12.34, "elapsed_seconds": 12.5, "gpu_memory_mb": 8234.0, "timestamp": "2026-07-16T00:00:12.500Z"}
{"iteration": 1000, "loss": 0.023, "psnr": 24.56, "elapsed_seconds": 245.0, "gpu_memory_mb": 8456.0, "timestamp": "2026-07-16T00:04:05.000Z"}
{"event": "training_ended", "timestamp": "2026-07-16T02:00:00.000Z"}
```

同时 stderr 输出可读摘要：
```
[iter      0]  loss=1.234567  PSNR=12.34 dB  GPU=8234 MB  elapsed=12s
```

JSONL 格式的优势：追加写入（崩溃安全）、可用 `tail -f | jq` 实时查看。

### 4.3 training_run.py — 状态机

```
pending → validating → colmap_running → nerf_training → neraf_training → exporting → completed
  │          │              │               │                │              │
  └──────────┴──────────────┴───────────────┴────────────────┴──────────────┘
                                    │
                            failed / interrupted
                                    │
                         --resume → [从最近的 checkpoint 继续]
```

关键特性：
- **状态转移校验**：非法转移（如 `completed → nerf_training`）抛出 `ValueError`
- **阶段追踪**：每个阶段独立记录 `started_at`、`completed_at`、`iterations_completed`
- **持久化**：每步写入 `training_run.json`，支持崩溃恢复
- **场景名验证**：`validate_scene_name()` 拒绝内置场景名冲突和非法标识符
- **resume 支持**：`--resume <run_id>` 或 `--resume-latest`

### 4.4 data_ingestion.py — 数据摄入

```
run_colmap_sfm(input_path, output_dir, quality="high")
    ├── 检查 COLMAP 在 PATH 上 (check_colmap_available, <1ms)
    ├── 如果是视频: extract_frames_from_video()
    ├── COLMAP feature_extractor    ── SIFT 特征提取
    ├── COLMAP exhaustive_matcher   ── 图像对匹配
    ├── COLMAP mapper               ── 稀疏 3D 重建
    └── 返回 sparse/ 目录路径 (含 cameras.bin, images.bin, points3D.bin)
```

COLMAP 各阶段的错误被捕获并映射为不同的 `ColmapExecutionError`：
- `feature extraction failed` — 可能因为图像纹理不足
- `feature matching failed` — 可能因为图像间重叠不够
- `mapper failed` — 可能因为几何退化

### 4.5 data_validation.py — 数据质量检查

5 项训练前检查，生成 `DataValidationReport` JSON：

| 检查项 | 方法 | 阈值 | 失败含义 |
|--------|------|------|----------|
| `image_sharpness` | Laplacian 方差 | <100 | 图像模糊，COLMAP 特征提取受影响 |
| `feature_coverage` | ORB 特征计数 | <100 特征/图 | 低纹理区域无法匹配 |
| `sfm_registration` | 解析 images.bin | 文件极小 | SfM 注册率低 |
| `rir_snr` | RMS/峰值/削波检测 | RMS<1e-6 或削波>1% | RIR 无效或质量差 |
| `point_cloud_extent` | 解析 points3D.bin | 文件极小 | 稀疏重建覆盖不足 |

每项检查包含 `actionable_correction` 字段，给出具体修复建议。

### 4.6 nerf_trainer.py — NeRF 视觉预训练

调用 nerfstudio 的 `nerfacto` 模型，以编程方式（非子进程）进行训练。关键设计决策：
- 使用 `TrainerConfig` API 配置所有参数
- 通过 `TrainingLogger` 记录进度
- 按 `checkpoint_interval` 保存中间 checkpoint (默认每 1000 次迭代)
- 捕获 `torch.cuda.OutOfMemoryError` 并提供清晰的错误消息

### 4.7 neraf_trainer.py — NeRAF 声学联合训练

加载 NeRF checkpoint，初始化音频分支（3D ResNet + 位置/SH 编码 + MLP 声场），使用 RIR 测量或合成监督进行联合训练。训练完成后运行宪法要求的质量验证（T023）：
- 生成测试 RIR，检查 RMS > 1e-8（非静音）
- 比较前半段和后半段的能量，验证衰减包络（late < early）

### 4.8 scene_exporter.py — 场景导出

从完整 checkpoint 中提取仅含音频推理权重的精简 checkpoint：
- `--mode audio-only`（默认）：仅保留 `audio_model.*` 键（grid、resnet3d、field、encoding 参数），写入 `models/neraf/custom/<场景名>/checkpoint.ckpt`
- `--mode full`：保存完整 checkpoint 用于存档/未来微调
- 自动注册到 `_SCENE_REGISTRY`，使 `--nerf-scene <场景名>` 可用
- 烟雾测试验证导出产物可正常生成 RIR

### 4.9 synthetic_rir.py — 合成声学监督

使用 pyroomacoustics 的 image-source 方法生成合成 RIR：
- 从 COLMAP 点云估算房间尺寸（`estimate_room_from_point_cloud`）
- 使用 Sabine 公式从 RT60 推算吸收系数
- 在给定声源-麦克风位置对之间生成 RIR
- 可选 gpuRIR 后端（需 CUDA），否则回退到 pyroomacoustics

---

## 5. 数据流与状态机

### 5.1 全流程数据流

```
输入: 图片目录 或 视频文件
  │
  ├─ [env]  GPU 检测 ──────────────────── CUDA? VRAM ≥ 8 GB? → 否则 EXIT 1
  ├─ [env]  COLMAP 检测 ──────────────── 在 PATH? → 否则 EXIT 1
  ├─ [env]  场景名验证 ────────────────── 不与内置场景冲突? → 否则 EXIT 1
  │
  ├─ [P1]   数据验证 ──────────────────── 5 项检查 → DataValidationReport JSON
  │          overall_status = fail → EXIT 1
  │
  ├─ [P2]   COLMAP SfM ───────────────── 特征提取 → 匹配 → 稀疏重建
  │          输出: cameras.bin, images.bin, points3D.bin
  │
  ├─ [P3]   视觉预训练 ────────────────── nerfacto → NeRF checkpoint
  │          日志: training_log.jsonl + stderr
  │          checkpoint 间隔: 每 1000 迭代
  │
  ├─ [P4]   联合训练 ──────────────────── NeRF checkpoint + RIR/合成 → NeRAF checkpoint
  │          监督: real_rir 或 synthetic
  │          质量验证: 非静音 + 衰减包络检查
  │
  ├─ [P5]   导出 ──────────────────────── 完整 checkpoint → 精简 checkpoint (~36%)
  │          注册: _SCENE_REGISTRY
  │          烟雾测试: 生成测试 RIR
  │
  └─ 输出: 已注册的自定义场景 (可在推理管线中使用)
```

### 5.2 TrainingRun 状态转换

```
                  ┌──────────┐
                  │ pending  │
                  └────┬─────┘
                       │
                  ┌────▼─────┐
                  │validating│
                  └────┬─────┘
                       │
                  ┌────▼──────────┐
                  │colmap_running │
                  └────┬──────────┘
                       │
                  ┌────▼──────────┐     (SIGINT/SIGTERM)
                  │nerf_training  │────────┐
                  └────┬──────────┘        │
                       │               ┌───▼──────────┐
                  ┌────▼──────────┐    │ interrupted  │─── --resume ──→ nerf_training
                  │neraf_training │────┤               │
                  └────┬──────────┘    │               │─── --resume ──→ neraf_training
                       │               └───────────────┘
                  ┌────▼──────┐
                  │ exporting │
                  └────┬──────┘
                       │
                  ┌────▼──────┐      ┌────────┐
                  │ completed │      │ failed │  (terminal)
                  └───────────┘      └────────┘
```

每个转移都会写入 `training_run.json`，确保崩溃后可恢复。

---

## 6. 硬件要求与错误处理

### 6.1 硬性要求

| 资源 | 最低 | 推荐 |
|------|------|------|
| GPU | NVIDIA CUDA-capable | RTX 4080 / A5000 或更高 |
| VRAM | 8 GB | 16 GB+ |
| 系统 RAM | 16 GB | 32 GB |
| 磁盘 | 20 GB 空闲 | 50 GB (含模型权重和中间产物) |
| 软件 | COLMAP (系统 PATH) | nerfstudio ≥ 1.0, CUDA toolkit 11.8+ |

### 6.2 错误处理策略

| 场景 | 行为 | 退出码 | 额外措施 |
|------|------|--------|----------|
| 无 CUDA GPU | `ERROR: CUDA-capable GPU required` | 1 | <3 秒退出 |
| VRAM < 最低要求 | `ERROR: Insufficient GPU VRAM. Required: X GB, Detected: Y GB` | 1 | <3 秒退出 |
| COLMAP 不在 PATH | `ERROR: COLMAP not found` + 安装说明 | 1 | GPU 检查之后 |
| 场景名冲突 | `ERROR: Scene name 'X' conflicts with built-in scene` | 1 | — |
| 数据验证失败 | `ERROR: Data validation failed` + 报告路径 | 1 | 报告已写入磁盘 |
| COLMAP 特征提取失败 | `ERROR: COLMAP feature extraction failed` | 1 | — |
| COLMAP 匹配失败 | `ERROR: COLMAP matching failed` | 1 | — |
| COLMAP 重建失败 | `ERROR: COLMAP mapper failed` | 1 | — |
| GPU OOM (训练中) | `ERROR: GPU out of memory` + 当前 VRAM 用量 | 1 | checkpoint 已保存 → 可用 `--resume` 恢复 |
| SIGTERM / Ctrl+C | 保存 checkpoint → 状态 `interrupted` | 1 | 可用 `--resume` 恢复 |

---

## 7. 与现有推理管线的集成

### 7.1 场景注册机制

```
自定义场景导出后:
  models/neraf/custom/<场景名>/
  ├── checkpoint.ckpt         # 精简的音频推理权重
  └── exported_scene.json     # 场景元数据

导入时 (neraf_adapter.py 自动扫描):
  _scan_custom_scenes("models/neraf/custom")
  → 发现 <场景名>
  → 读取 exported_scene.json
  → 构建 NeRAFSceneConfig (is_custom=True)
  → 注册到 _SCENE_REGISTRY

推理时:
  --nerf-scene <场景名>
  → acoustic_priors.py 检测 is_custom=True
  → 使用 custom_cfg.checkpoint_path 加载
  → 与预训练场景相同的推理流程
```

### 7.2 模型就绪检查

`NeRAF-Custom` 条目已添加到 `models/local-model-setup.json`：

```json
{
  "model_family": "NeRAF-Custom",
  "stage": "acoustic_priors",
  "local_asset_path": "models/neraf/custom",
  "preferred_device": "cuda",
  "allow_fallback": false,
  "estimated_gpu_memory_gb": 3.5
}
```

### 7.3 run.py 集成

`run.py` 的 `--nerf-scene` 参数现在动态获取可用场景列表（内置 8 个 + 已注册的自定义场景），无需手动编辑 `NERF_SCENES` 列表。

---

## 8. 首次验证指南

在具备 GPU 硬件后，按以下步骤进行首次验证：

### 8.1 最小规模验证（约 30 分钟）

使用一个小型测试数据集（5-10 张简单室内照片，不要求高质量重建结果）验证全流程能跑通：

```bash
# 1. 准备测试图片
mkdir -p test_data/small_room
# 放入 5-10 张室内照片

# 2. 验证数据
python -m audio_pipeline.cli validate-data \
  --input test_data/small_room/ \
  --output-dir runs/validation

# 3. 用小规模训练参数运行
python -m audio_pipeline.cli train \
  --input test_data/small_room/ \
  --scene-name test_validation \
  --output-dir runs/training \
  --auto-train

# 4. 检查产物
# 确认 training_run.json 状态为 "completed" 或 "failed"
# 如 failed，查看 error 字段了解原因
```

### 8.2 完整规模验证（约 12 小时）

使用完整数据集（50+ 张高质量照片，覆盖良好的室内空间）：

```bash
# 完整流程
python -m audio_pipeline.cli train \
  --input full_room_photos/ \
  --rir full_room_rir.wav \      # 如果可用
  --scene-name validation_full \
  --output-dir runs/training \
  --auto-train

# 验证集成
python run.py \
  --source mynoisy.wav \
  --ref myclean.wav \
  --nerf-scene validation_full \
  --device cuda \
  --run-id integration-test
```

### 8.3 需要验证的关键行为

| # | 验证项 | 期望 |
|---|--------|------|
| 1 | 无 GPU 时报错退出 | `ERROR: CUDA-capable GPU required`, <3s |
| 2 | VRAM 不足时报错 | `ERROR: Insufficient GPU VRAM` 带期望 vs 实际 |
| 3 | COLMAP 不在 PATH 时报错 | `ERROR: COLMAP not found` + 安装说明 |
| 4 | 数据验证报告完整 | 5 项检查均有结果 |
| 5 | NeRF 训练有进度日志 | JSONL 文件可 `tail -f`，stderr 有可读行 |
| 6 | PSNR 随迭代提高 | 最终 PSNR ≥ 25 dB (SC-003) |
| 7 | 总训练时间可控 | ≤ 12 小时 (SC-004) |
| 8 | 导出 checkpoint 尺寸 | ≤ 完整 checkpoint 的 50% (SC-005) |
| 9 | 导出 checkpoint 可用 | `--nerf-scene <场景名>` 正常推理 |
| 10 | Ctrl+C 后可用 --resume | 状态为 `interrupted`，可恢复 |
| 11 | 合成监督模式可运行 | 不传 `--rir` 时正常完成，metadata 带 `synthetic` 标记 |
| 12 | 场景名冲突被拒绝 | 使用 `EmptyRoom` 作为场景名时报错 |

### 8.4 已知待验证风险

1. **nerfstudio API 兼容性**：`nerf_trainer.py` 使用 `TrainerConfig.setup()` 编程方式启动训练，具体 API 可能因 nerfstudio 版本而异。如果 API 不兼容，`train_nerf_scene()` 会抛出清晰的错误。

2. **NeRAF 训练收敛**：`neraf_trainer.py` 中的联合训练循环是简化的参考实现。完整的 NeRAF 训练协议（如原始论文所述）可能需要更复杂的损失函数、学习率调度和数据加载逻辑。在实际 GPU 上运行时，可能需要根据收敛情况调整。

3. **COLMAP 输出解析**：`check_sfm_registration()` 和 `check_point_cloud_extent()` 目前仅检查输出文件的尺寸。完整实现需要使用 COLMAP 的 Python 绑定或手动解析二进制格式来获取注册图像数和 3D 点数量。

4. **合成监督的声学质量**：pyroomacoustics 的 image-source 方法生成的 RIR 精度有限（仅处理矩形房间的镜面反射）。对于复杂几何形状的房间，合成 RIR 可能不够准确，导致训练出的模型空间精度下降。这是设计预期的——FR-014 通过 `supervision: "synthetic"` 标记来明确区分。

---

## 相关文档

- [spec.md](../specs/006-neraf-full-pipeline/spec.md) — 功能规格（需求、用户场景、成功标准）
- [plan.md](../specs/006-neraf-full-pipeline/plan.md) — 实现计划（技术选型、架构决策）
- [research.md](../specs/006-neraf-full-pipeline/research.md) — 技术研究（10 项设计决策及理由）
- [data-model.md](../specs/006-neraf-full-pipeline/data-model.md) — 数据模型（6 个实体定义）
- [tasks.md](../specs/006-neraf-full-pipeline/tasks.md) — 任务分解（52 项实现任务）
- [quickstart.md](../specs/006-neraf-full-pipeline/quickstart.md) — 快速验证指南
- [audio-pipeline.md](audio-pipeline.md) — 主推理管线使用文档
