# Data Model: NeRAF Full Pipeline Framework

## GPUInfo

Represents the detected GPU hardware at training startup. Used by FR-001 through FR-004.

### Fields

- `cuda_available`: Boolean. Whether PyTorch detects any CUDA-capable device.
- `gpu_name`: String. GPU model name from `torch.cuda.get_device_name(0)`. Empty if no GPU.
- `vram_total_gb`: Float. Total VRAM in GB from `torch.cuda.get_device_properties(0).total_mem`.
- `vram_free_gb`: Float. Currently free VRAM at detection time.
- `cuda_version`: String. CUDA toolkit version (e.g., "11.8", "12.1").
- `pytorch_cuda_version`: String. PyTorch's compiled CUDA version.
- `meets_requirement`: Boolean. True if `cuda_available` and `vram_total_gb >= min_vram_gb`.
- `min_vram_gb`: Float. Required minimum VRAM (default 8.0, configurable).
- `error_message`: String or null. Human-readable error when `meets_requirement` is false.

### Validation Rules

- `cuda_available` must be true for any training to proceed; otherwise FR-002 triggers immediate exit.
- `vram_total_gb >= min_vram_gb` must hold; otherwise FR-003 triggers exit with required vs. available report.
- `vram_free_gb` is informational only (not gating) — actual memory usage depends on model loading.

## DataValidationReport

Represents the results of pre-training data quality checks (FR-008, User Story 2).

### Fields

- `report_id`: String. Unique identifier, e.g., `"data-validation-{uuid}"`.
- `input_path`: String. Path to the input directory or video file.
- `input_type`: String. One of `"image_directory"`, `"video_file"`.
- `checks`: List of `ValidationCheck` objects (one per quality dimension).
- `overall_status`: String. One of `"pass"`, `"fail"`, `"warning"`.
- `created_at`: ISO 8601 timestamp.

### ValidationCheck (nested)

- `name`: String. Check name, e.g., `"image_sharpness"`, `"feature_coverage"`, `"sfm_registration"`, `"rir_snr"`, `"point_cloud_extent"`.
- `status`: String. One of `"pass"`, `"fail"`, `"warning"`.
- `detail`: String. Human-readable result, e.g., `"42/50 images registered (84%)"`.
- `actionable_correction`: String or null. Remediation suggestion, e.g., `"Add more photos of the back wall"`.
- `metrics`: Dict (optional). Quantitative values, e.g., `{"registered_images": 42, "total_images": 50, "registration_rate": 0.84}`.

### Validation Rules

- All five quality dimensions (image sharpness, feature coverage, SfM registration rate, RIR signal-to-noise ratio, 3D point cloud extent) must be checked.
- `overall_status` is `"pass"` when all checks pass; `"fail"` when any check has status `"fail"`; `"warning"` otherwise.
- The `--auto-train` flag only proceeds when `overall_status` is `"pass"` or `"warning"`.

## TrainingConfig

Persisted configuration for a single training run (FR-021). Written to `<output_dir>/training_config.json`.

### Fields

- `config_id`: String. Unique identifier.
- `scene_name`: String. User-chosen name for the trained scene (becomes the scene ID in `_SCENE_REGISTRY`).
- `input_data_path`: String. Path to images directory or video file.
- `rir_path`: String or null. Path to optional RIR measurement WAV.
- `output_dir`: String. Training output directory.
- `nerf_config`: Dict. NeRF pre-training parameters:
  - `model`: String. nerfstudio model name, default `"nerfacto"`.
  - `max_iterations`: Int. Default 30,000.
  - `batch_size`: Int. Default based on VRAM.
  - `learning_rate`: Float. Default from nerfstudio.
  - `checkpoint_interval`: Int. Save checkpoint every N iterations (default 1000).
- `neraf_config`: Dict. NeRAF joint training parameters:
  - `audio_epochs`: Int. Default 100.
  - `rir_sample_rate`: Int. Target sample rate for RIR synthesis.
  - `use_synthetic_supervision`: Boolean. True if no real RIR provided.
- `hardware`: GPUInfo snapshot at training start.
- `colmap_config`: Dict. COLMAP parameters (default: standard SfM preset).
- `created_at`: ISO 8601 timestamp.

### Validation Rules

- `scene_name` must be a valid Python identifier (used as `_SCENE_REGISTRY` key).
- `scene_name` must not collide with existing built-in scene names (EmptyRoom, FurnishedRoom, apartment_1, etc.) or previously registered custom scenes.
- `input_data_path` must be a local filesystem path with readable content.
- If `neraf_config.use_synthetic_supervision` is true, `rir_path` must be null (mutually exclusive).

## TrainingRun

Represents a single execution of the training pipeline (FR-019). Tracks state across the multi-phase process.

### Fields

- `run_id`: String. Unique identifier, e.g., `"train-{uuid_hex}"`.
- `scene_name`: String. Copied from TrainingConfig.
- `status`: String. One of `"pending"`, `"validating"`, `"colmap_running"`, `"nerf_training"`, `"neraf_training"`, `"exporting"`, `"completed"`, `"failed"`, `"interrupted"`.
- `phases`: Dict mapping phase name to `PhaseStatus`.
- `output_dir`: String. Training output directory.
- `training_config_path`: String. Path to persisted TrainingConfig JSON.
- `colmap_output_path`: String or null. Path to COLMAP sparse reconstruction.
- `nerf_checkpoint_path`: String or null. Path to latest NeRF visual checkpoint.
- `neraf_checkpoint_path`: String or null. Path to latest NeRAF joint checkpoint.
- `exported_checkpoint_path`: String or null. Path to exported audio-only checkpoint.
- `training_log_path`: String. Path to `training_log.jsonl`.
- `gpu_info`: GPUInfo snapshot.
- `created_at`: ISO 8601 timestamp.
- `updated_at`: ISO 8601 timestamp.
- `completed_at`: ISO 8601 timestamp or null.
- `error`: String or null. Error message if status is `"failed"`.

### PhaseStatus (nested)

- `phase`: String. Phase name (`"data_validation"`, `"colmap"`, `"nerf_training"`, `"neraf_training"`, `"export"`).
- `status`: String. One of `"pending"`, `"running"`, `"succeeded"`, `"failed"`.
- `started_at`: ISO 8601 timestamp or null.
- `completed_at`: ISO 8601 timestamp or null.
- `iterations_completed`: Int or null. For training phases.
- `iterations_total`: Int or null. For training phases.

### State Transitions

```
pending → validating → colmap_running → nerf_training → neraf_training → exporting → completed
  │           │              │                │               │               │          │
  └───────────┴──────────────┴────────────────┴───────────────┴───────────────┴──────────┘
                                      │
                                  failed / interrupted → (manual --resume) → [continues from last checkpoint phase]
```

- `failed`: Terminal state when an error occurs and cannot be recovered automatically.
- `interrupted`: Set when training is terminated by SIGTERM/SIGINT; the latest checkpoint remains on disk for manual resume.
- Resume via `--resume <run-id>` or `--resume-latest` re-reads the TrainingRun state, finds the latest successful phase + checkpoint, and restarts from the next phase.

### Validation Rules

- Status transitions must be sequential (no skipping phases).
- `interrupted` can only transition to the same phase it was in (after manual resume).
- `nerf_checkpoint_path` must be populated before `status` can advance past `nerf_training`.
- `neraf_checkpoint_path` must be populated before `status` can advance past `neraf_training`.
- `exported_checkpoint_path` must be populated before `status` can reach `completed`.

## ExportedScene

Represents a completed, deployable audio-only scene checkpoint (FR-016, FR-017, FR-018).

### Fields

- `scene_name`: String. Scene identifier for `_SCENE_REGISTRY` and `--nerf-scene`.
- `dataset_type`: String. `"RAF"` or `"SoundSpaces"` — determines audio parameters.
- `sample_rate`: Int. RIR sample rate (48000 for RAF, 22050 for SoundSpaces).
- `mic_ch`: Int. Number of output channels (1 for RAF mono, 2 for SoundSpaces binaural).
- `N_freq_stft`: Int. STFT frequency bins.
- `hop_len`: Int. Griffin-Lim hop length.
- `win_len`: Int. Griffin-Lim window length.
- `max_len`: Int. RIR time frames.
- `N_features`: Int. ResNet3D feature dimension (1024 or 2048).
- `W_field`: Int. MLP width.
- `aabb`: List of 2×3 floats. Scene axis-aligned bounding box.
- `supervision`: String. `"real_rir"` or `"synthetic"` — per FR-014 quality flag.
- `checkpoint_path`: String. Path to the exported `.ckpt` file.
- `source_training_run`: String. TrainingRun `run_id` that produced this scene.
- `created_at`: ISO 8601 timestamp.

### Validation Rules

- Exported checkpoint must be loadable by `NeRAFInferenceModel.from_checkpoint()`.
- Exported checkpoint RIR output must match full checkpoint RIR output within 1e-5 numerical tolerance (SC-005).
- File size must be ≤ 50% of the full training checkpoint (SC-005).
- Scene name must not collide with existing registrations (built-in or previously exported custom).
- `supervision` must be `"real_rir"` when a real RIR was used in training; `"synthetic"` otherwise.
- `aabb` must describe a valid 3D bounding box (min < max on all axes).

## TrainingLogEntry

Single record in the JSONL training progress log (FR-011, Q1 clarification).

### Fields

- `iteration`: Int. Current training iteration.
- `loss`: Float. Current loss value.
- `psnr`: Float or null. PSNR metric (NeRF visual training only; null during NeRAF audio training).
- `elapsed_seconds`: Float. Wall-clock seconds since training start.
- `gpu_memory_mb`: Float. Current GPU memory usage in MB.
- `timestamp`: ISO 8601 timestamp with milliseconds.

### Validation Rules

- One JSON object per line in `<output_dir>/training_log.jsonl`.
- `iteration` must be monotonically increasing within a single training phase.
- `loss` must be finite (not NaN, not Inf).
- `gpu_memory_mb` should reflect `torch.cuda.memory_allocated()` at log time.

## SceneConfigMetadata (extends existing NeRAFSceneConfig)

Custom-trained scenes extend the existing `NeRAFSceneConfig` dataclass in `neraf_adapter.py` with additional fields for provenance tracking.

### New fields (in addition to existing NeRAFSceneConfig fields)

- `supervision`: String. `"real_rir"` or `"synthetic"` — source of acoustic supervision.
- `training_run_id`: String. TrainingRun `run_id` that produced this scene.
- `is_custom`: Boolean. Always `true` for custom-trained scenes (distinguishes from built-in).
- `registration_source`: String. Always `"dynamic_scan"` (how the scene entered `_SCENE_REGISTRY`).

### Integration with _SCENE_REGISTRY

Custom scenes are registered at runtime by scanning `models/neraf/custom/` (or configured directory) for exported checkpoint files. Each subdirectory matching pattern `models/neraf/custom/<scene_name>/` with a valid exported checkpoint is added to `_SCENE_REGISTRY` at import time. Registration is idempotent (scanning twice produces the same state).
