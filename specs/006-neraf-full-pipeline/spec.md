# Feature Specification: NeRAF Full Pipeline Framework

**Feature Branch**: `006-neraf-full-pipeline`

**Created**: 2026-07-16

**Status**: Draft

**Input**: User description: "当前这个项目虽然不能完全支持NeRAF从训练到推理的全流程链路，但是要提供框架满足这种能力，所以在当前系统上扩展NeRAF全流程框架（默认GPU且满足需求，否则报错退出）"

## Clarifications

### Session 2026-07-16

- Q: What form should training progress output take — human-readable console only, structured log file, or both? → A: Structured JSON log file written to disk, with human-readable summary lines echoed to stderr.
- Q: How should the system handle the case where COLMAP is not found on PATH? → A: Fail fast with a pre-flight check before any GPU computation begins; report a clear "COLMAP not found" error with installation instructions and exit.
- Q: Should training resume after interruption be automatic or manual? → A: Manual — the operator must explicitly pass a `--resume` (with run ID) or `--resume-latest` flag to continue an interrupted run.
- Q: What is the minimum quality bar for a synthetic-supervision-trained scene vs. a real-RIR-trained scene? → A: Synthetic scenes must pass the same structural checks (non-silent RIR, physically plausible decay envelope), but metadata flags "synthetic supervision — lower spatial accuracy expected" to distinguish from real-RIR-trained scenes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Operator Trains a Custom NeRAF Scene from Scratch (Priority: P1)

A researcher has captured multi-view images (50–200 photos) or a video walkthrough of a real room, along with spatial audio impulse response measurements. They want to train a complete NeRAF model on this custom scene — including NeRF visual geometry learning and NeRAF audio field learning — so the scene can later be used for spatial audio rendering at arbitrary positions. They expect a single-command workflow that takes their data directory and produces a deployable scene checkpoint.

**Why this priority**: This is the core value proposition — the ability to go beyond 8 pre-trained scenes and create custom spatial audio scenes. Without this, the "full pipeline" is not actually full. Everything else (validation, export, inference) depends on having a trained scene.

**Independent Test**: Provide a minimal dataset (10 images + a mesh/point cloud of a simple room, plus a short RIR recording), run the training command, and verify that (a) a NeRF visual model is trained to convergence, (b) the NeRAF audio branch is trained jointly, (c) the output checkpoint passes a smoke test (generates a non-silent RIR at a test position), and (d) the checkpoint is loadable by the existing inference adapter.

**Acceptance Scenarios**:

1. **Given** a directory with 50+ calibrated images and a COLMAP-compatible scene, **When** the operator runs the training command with GPU available, **Then** the system completes NeRF pre-training, NeRAF joint training, and produces a checkpoint file within the expected output directory structure.
2. **Given** a scene with insufficient GPU memory (<8 GB VRAM), **When** the operator initiates training, **Then** the system reports a clear error with the required vs. available VRAM and exits with a non-zero exit code before starting any computation.
3. **Given** a training run that completes successfully, **When** the operator runs the existing `model-readiness` check pointing to the new checkpoint, **Then** the system reports the scene as "ready" and the existing `run_pipeline` function can use it for RIR generation.

---

### User Story 2 - Operator Preprocesses and Validates Scene Data (Priority: P2)

Before committing to a potentially hours-long training run, the operator wants to validate their input data: check image quality, verify COLMAP reconstruction succeeded, confirm that the 3D geometry covers the intended listening area, and ensure RIR measurements (if provided) are usable. The system should run these checks quickly (under 5 minutes on GPU) and report any issues that would cause training to fail or produce poor results.

**Why this priority**: Catching data problems early saves hours of wasted GPU time. This is independently valuable but can be built after the core training pipeline works.

**Independent Test**: Provide a deliberately flawed dataset (e.g., blurry images, missing coverage of one wall), run the data validation command, and verify that it (a) completes in under 5 minutes, (b) reports specific actionable issues (not just "failed"), and (c) does not proceed to the expensive training phase when issues are blocking.

**Acceptance Scenarios**:

1. **Given** a directory with images and an optional RIR recording, **When** the operator runs the data validation command, **Then** the system checks image sharpness, coverage completeness, SfM reconstruction quality, and RIR validity, producing a pass/fail report with per-check details.
2. **Given** a data validation that passes all checks, **When** the operator adds the `--auto-train` flag, **Then** the system proceeds directly from validation into training without manual intervention.
3. **Given** a data validation that finds blocking issues (e.g., COLMAP failed), **When** the operator views the report, **Then** each issue includes a suggested remediation (e.g., "add more photos of the back wall", "re-record RIR in a quieter environment").

---

### User Story 3 - Operator Exports and Deploys Trained Scenes (Priority: P3)

After training completes, the operator wants to export the trained scene into a portable format compatible with the existing lightweight inference adapter (`neraf_adapter.py`). This export strips training-specific artifacts (optimizer state, visual-only weights if not needed) and produces a compact checkpoint that can be copied to other machines for inference-only use.

**Why this priority**: This bridges the training and inference worlds. It's essential for the "full pipeline" but logically comes after training works.

**Independent Test**: Take a trained NeRAF checkpoint, run the export command, copy the exported checkpoint to a different directory (simulating deployment to another machine), and verify the existing `NeRAFInferenceModel.from_checkpoint()` can load it and generate a valid RIR.

**Acceptance Scenarios**:

1. **Given** a fully trained NeRAF checkpoint with both visual and audio weights, **When** the operator runs the export command with `--audio-only`, **Then** the system produces a slim checkpoint containing only the audio inference path (3D ResNet grid features + MLP weights + Griffin-Lim config), with file size ≤ 50% of the full checkpoint.
2. **Given** an exported audio-only checkpoint and a fresh environment with only PyTorch installed (no nerfstudio, no COLMAP), **When** the operator loads the checkpoint via the existing `neraf_adapter.py`, **Then** RIR generation succeeds with the same output quality as inference from the full checkpoint.
3. **Given** a trained scene that the operator wants to keep for future fine-tuning, **When** they run export with `--full`, **Then** the complete checkpoint (visual + audio + optimizer state) is packaged for archival.

---

### Edge Cases

- What happens when COLMAP is not installed or not found on PATH? Does the system detect this before starting GPU work?
- What happens when the GPU runs out of memory mid-training (after N epochs)? Can training be resumed from the last saved checkpoint?
- What happens when the input images have inconsistent resolutions or aspect ratios?
- What happens when the RIR measurement file has a different sample rate than expected (e.g., 44.1 kHz instead of 48 kHz)?
- What happens when the user provides a video file instead of individual images?
- What happens when the scene bounding box estimated by COLMAP is too small or too large for the intended audio rendering area?
- What happens when no GPU is detected at all — does the system refuse to start (per the requirement) or offer a degraded CPU-only path with an explicit warning?
- What happens when training is interrupted by a system shutdown or SIGTERM — can the operator resume with `--resume-latest`, or must they restart from scratch?

## Requirements *(mandatory)*

### Functional Requirements

**GPU Enforcement**

- **FR-001**: System MUST detect whether a CUDA-capable GPU with sufficient VRAM is available before starting any training, data preprocessing, or resource-intensive computation.
- **FR-002**: System MUST refuse to start and exit with a non-zero exit code when no CUDA-capable GPU is detected, displaying a clear error message stating the GPU requirement and the detected hardware.
- **FR-003**: System MUST verify that available GPU VRAM meets the minimum requirement (8 GB for training, configurable) and exit with an error if insufficient, reporting both required and available VRAM.
- **FR-004**: System MUST log GPU model, VRAM capacity, and CUDA version at the start of every operation for diagnostics.

**Data Ingestion & Preprocessing**

- **FR-005**: System MUST accept a directory of images (JPEG/PNG, any resolution) or a video file as scene input, automatically extracting frames from video.
- **FR-006**: System MUST perform a pre-flight check that the COLMAP executable is available on PATH before any GPU computation begins; if absent, report a clear error with installation instructions and exit. On success, system MUST run COLMAP Structure-from-Motion (SfM) on input images to estimate camera poses and sparse 3D point cloud, reporting success/failure with per-image registration statistics.
- **FR-007**: System MUST support an optional RIR measurement audio file (WAV, any sample rate) as ground-truth acoustic data for training, with automatic resampling to the target sample rate.
- **FR-008**: System MUST validate input data quality before training: image sharpness, feature coverage, SfM registration rate, RIR signal-to-noise ratio, and 3D point cloud extent.

**NeRF Visual Pre-training**

- **FR-009**: System MUST support NeRF visual scene training using the nerfstudio framework (or equivalent) on the COLMAP output, producing a visual-only checkpoint as the geometric foundation.
- **FR-010**: System MUST expose configurable training parameters: number of iterations, batch size, learning rate, and scene bounding box, with sensible defaults.
- **FR-011**: System MUST log training progress at regular intervals as structured JSON records (iteration number, loss value, PSNR metric, elapsed time, GPU memory usage) written to a log file on disk, with human-readable summary lines echoed to stderr for interactive monitoring.
- **FR-012**: System MUST save intermediate checkpoints during visual pre-training at configurable intervals to enable recovery from interruptions. Resume is manual: the operator must explicitly pass `--resume <run-id>` or `--resume-latest` to continue from the latest checkpoint.

**NeRAF Joint Audio-Visual Training**

- **FR-013**: System MUST load the pre-trained NeRF visual checkpoint and continue training with the audio branch (3D ResNet grid features + position encoding + MLP sound field), using the provided RIR measurements as supervision.
- **FR-014**: System MUST support training without RIR measurements by using geometric acoustic simulation (image-source method or ray tracing) as synthetic supervision when no real RIR is provided. Synthetic-supervised scenes MUST pass the same structural checks (non-silent RIR, physically plausible decay envelope) as real-RIR scenes, and MUST carry a metadata flag `supervision: "synthetic"` with the caveat "lower spatial accuracy expected" to distinguish them from real-RIR-trained scenes.
- **FR-015**: System MUST produce a final checkpoint containing both visual and audio model weights, compatible with the NeRAF model architecture defined in the existing `neraf_adapter.py`.

**Scene Export & Inference Compatibility**

- **FR-016**: System MUST provide an export function that extracts audio-only inference weights (3D ResNet grid features, position/SH encodings, MLP sound field, Griffin-Lim config) from the full training checkpoint.
- **FR-017**: Exported audio-only checkpoints MUST be loadable by the existing `NeRAFInferenceModel.from_checkpoint()` without requiring nerfstudio or COLMAP dependencies.
- **FR-018**: System MUST register newly trained/exported scenes into the existing scene registry (`_SCENE_REGISTRY`) so they appear in `list_available_scenes()`.

**Pipeline Integration**

- **FR-019**: System MUST expose a single-command entry point for the full pipeline (data validation → NeRF training → NeRAF training → export) with per-phase progress reporting.
- **FR-020**: System MUST integrate with the existing `run_pipeline` / `run.py` flow so that a custom-trained scene can be selected via `--nerf-scene` just like the 8 pre-trained scenes.
- **FR-021**: System MUST persist the full pipeline configuration (data paths, training parameters, hardware profile) alongside the output so results are reproducible.

### Audio and Model Contracts

- **Input Images**: JPEG or PNG, any resolution (COLMAP will handle), ≥ 50 images recommended; or a video file (MP4/MOV/AVI) from which frames are extracted.
- **Input RIR (optional)**: Mono or multi-channel WAV, any sample rate (auto-resampled to target), with sufficient length to capture full reverberation decay (≥ 0.5 s recommended).
- **Intermediate COLMAP Output**: Sparse reconstruction (cameras.bin, images.bin, points3D.bin) in COLMAP format.
- **NeRF Visual Checkpoint**: nerfstudio-compatible checkpoint with density field and color field weights.
- **NeRAF Full Checkpoint**: Contains `pipeline` dict with `_model.audio_model.*` and `_model.visual_model.*` keys, plus optimizer state and config — nerfstudio format.
- **Exported Audio-Only Checkpoint**: Slim checkpoint with only `audio_model.*` keys (grid, resnet3d, field, encoding), plus scene config metadata (sample rate, channel count, STFT params, bounding box). Format: standard PyTorch `.ckpt` or `.pt`.
- **Output RIR (inference)**: WAV at scene-native sample rate (48 kHz for RAF, 22.05 kHz for SoundSpaces), mono or binaural per scene config, generated via `NeRAFInferenceModel.generate_rir()`.
- **Verification Criteria**: Trained checkpoint must produce non-silent RIR with physically plausible decay envelope (energy decreases over time after direct sound); exported checkpoint must produce RIR identical to full checkpoint (within numerical tolerance of 1e-5).
- **Training Progress Log**: JSON Lines file (one JSON object per line) with fields: `iteration`, `loss`, `psnr`, `elapsed_seconds`, `gpu_memory_mb`, `timestamp`. Written to `<output_dir>/training_log.jsonl`.

### Key Entities

- **NeRAFScene**: A self-contained spatial audio scene with learned 3D geometry (grid features) and acoustic properties (MLP weights). Has a name, dataset type (RAF or SoundSpaces), audio parameters (sample rate, STFT config), bounding box, and checkpoint path.
- **TrainingRun**: A single execution of the training pipeline, tracking input data, COLMAP output, NeRF training metrics, NeRAF training metrics, hardware used, duration, and final checkpoint path.
- **DataValidationReport**: Results of pre-training data checks — image quality scores, SfM coverage map, RIR quality metrics, overall pass/fail status, and per-issue remediation suggestions.
- **ExportedScene**: A lightweight, portable representation of a trained scene for inference-only deployment — contains only the audio inference weights and metadata needed by `neraf_adapter.py`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator with a valid dataset (50+ images + optional RIR) can complete the full training pipeline (data validation → NeRF pre-training → NeRAF joint training → export) with a single entry-point command.
- **SC-002**: Data validation completes in under 5 minutes and catches ≥ 90% of common data issues (blurry images, insufficient coverage, failed SfM) that would otherwise cause training to fail after hours of GPU time.
- **SC-003**: NeRF visual pre-training on a 50-image dataset reaches PSNR ≥ 25 dB within the default iteration budget on a 16 GB GPU.
- **SC-004**: The full NeRAF training pipeline (visual + audio) completes within 12 hours on a 16 GB GPU for a typical 50-image scene.
- **SC-005**: An exported audio-only checkpoint is ≤ 50% the size of the full training checkpoint and generates RIRs numerically identical (within 1e-5 tolerance) to the full checkpoint.
- **SC-006**: A newly trained scene integrates seamlessly with the existing `run_pipeline` API — `--nerf-scene <custom-scene-name>` produces a valid FOA spatial audio output without any code changes to the inference pipeline.
- **SC-007**: When no GPU is available, the system exits with a clear error message within 3 seconds of startup (no lengthy timeout or hang).
- **SC-008**: Training can be resumed from the latest checkpoint after an interruption, with no more than the last 100 iterations of progress lost.

## Assumptions

- The target operator has access to a machine with an NVIDIA GPU (≥ 8 GB VRAM for training; 16 GB recommended) and has CUDA toolkit and drivers installed. This is a hard requirement — the system will not attempt CPU-only training.
- COLMAP is pre-installed and available on the system PATH. The training framework will invoke it as a subprocess rather than bundling it.
- The nerfstudio Python package is available (the training framework will declare it as a dependency, and the operator is expected to install it as part of environment setup, as documented in the existing README's "完全版实现思路" section).
- Input images are reasonably well-exposed and in focus — the system validates these properties but cannot fix fundamentally unusable data.
- The scene is static (no moving objects during image capture) — this is a fundamental assumption of NeRF/NeRAF and is not validated by the system.
- The 8 existing pre-trained scenes from the NeRAF authors continue to work alongside custom-trained scenes — the framework extends rather than replaces the existing scene registry.
- Training batch size and iteration counts have sensible defaults that work on 16 GB GPUs; operators with larger GPUs can increase these for faster convergence.
- The framework targets the NeRAF model architecture published at ICLR 2025. Future architecture variants would require separate integration work.
- RIR measurements, if provided, are recorded in the same physical space as the images, with the microphone placed at a position visible in the 3D reconstruction.

## Out of Scope

- Real-time training progress visualization (TensorBoard integration may be added in a future feature).
- Automated hyperparameter tuning for NeRF or NeRAF training.
- Support for non-NVIDIA GPUs (AMD ROCm, Apple MPS) — CUDA is the only supported GPU backend.
- Active acoustic measurements (playing test signals through speakers) — the system only ingests pre-recorded RIR files or uses geometric simulation.
- Multi-GPU distributed training.
- Fine-tuning pre-trained NeRAF scenes with new data (this could be a follow-up feature).
