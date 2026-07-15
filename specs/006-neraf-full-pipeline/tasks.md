# Tasks: NeRAF Full Pipeline Framework

**Input**: Design documents from `/specs/006-neraf-full-pipeline/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Tests are included per the project constitution (Section IV: Testable Audio Quality Gates) — any change affecting audio generation or model behavior requires a repeatable verification method. Constitution-driven audio contract and quality-gate validation tasks are REQUIRED for changes that affect acoustic priors, generated artifacts, or model behavior (per the constitution).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/audio_pipeline/`, `tests/` at repository root
- Training subpackage: `src/audio_pipeline/training/`
- Tests: `tests/training/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization — add training dependencies, create the training subpackage structure, extend configuration for training outputs

- [x] T001 Extend `pyproject.toml` with optional `[training]` dependency group: `nerfstudio>=1.0`, `torch>=2.0` (CUDA), `torchaudio`, `opencv-python`, `pyroomacoustics`; add `gpuRIR` as optional extra in `pyproject.toml`
- [x] T002 [P] Create `src/audio_pipeline/training/__init__.py` with public API exports for the training subpackage in `src/audio_pipeline/training/__init__.py`
- [x] T003 [P] Extend `src/audio_pipeline/config.py` to add `create_training_run_directory()` function that creates output dirs (colmap/, nerf_checkpoints/, neraf_checkpoints/, export/, logs/) alongside existing `create_run_directory()` in `src/audio_pipeline/config.py`
- [x] T004 [P] Extend `src/audio_pipeline/contracts.py` to add `TrainingRun` status literal type (`TrainingStatus = Literal["pending", "validating", "colmap_running", "nerf_training", "neraf_training", "exporting", "completed", "failed", "interrupted"]`) and re-export from `src/audio_pipeline/contracts.py`

**Checkpoint**: Training subpackage scaffolded, dependencies declared, output directory layout established

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented — GPU detection, training logging, scene registry extension

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T005 Implement GPU detection and VRAM checking module: `detect_gpu()` returns `GPUInfo` dataclass (cuda_available, gpu_name, vram_total_gb, vram_free_gb, cuda_version, pytorch_cuda_version, meets_requirement, min_vram_gb, error_message); `enforce_gpu()` raises `GPURuntimeError` with clear message and exits with non-zero code per FR-001–FR-004 in `src/audio_pipeline/training/gpu_check.py`
- [x] T006 [P] Implement training progress logging module: `TrainingLogger` class that writes JSONL records (iteration, loss, psnr, elapsed_seconds, gpu_memory_mb, timestamp) to `<output_dir>/training_log.jsonl` and echoes human-readable summaries to stderr per FR-011 and research.md decision in `src/audio_pipeline/training/training_log.py`
- [x] T007 [P] Extend `src/audio_pipeline/neraf_adapter.py` to support dynamic scene registration: add `register_custom_scene(name, config, checkpoint_path)` function that adds to `_SCENE_REGISTRY`; add `_scan_custom_scenes(base_dir)` that auto-discovers exported checkpoints from `models/neraf/custom/` directory; add `is_custom`, `supervision`, `training_run_id` fields to `NeRAFSceneConfig` dataclass in `src/audio_pipeline/neraf_adapter.py`
- [x] T008 [P] Implement COLMAP pre-flight check: `check_colmap_available()` that calls `shutil.which("colmap")` and raises `ColmapNotFoundError` with installation instructions before any GPU work per FR-006 in `src/audio_pipeline/training/data_ingestion.py`
- [x] T009 [P] Create contract test for exported-scene schema: validate a minimal valid ExportedScene against `contracts/exported-scene.schema.json` using jsonschema, verify rejection of missing required fields in `tests/training/test_contracts.py`
- [x] T010 [P] Create contract test for training-config schema: validate valid/invalid configs against `contracts/training-config.schema.json` in `tests/training/test_contracts.py`

**Checkpoint**: Foundation ready — GPU checks, logging, dynamic scene registry, COLMAP pre-flight, and contract validation all operational. User story implementation can now begin.

---

## Phase 3: User Story 1 - Operator Trains a Custom NeRAF Scene from Scratch (Priority: P1) 🎯 MVP

**Goal**: End-to-end custom scene training: images/video in → COLMAP SfM → NeRF visual pre-training → NeRAF joint audio-visual training → trained checkpoint out. Single-command interface with GPU enforcement and progress reporting.

**Independent Test**: Provide a minimal dataset (10 images of a simple room + optional RIR WAV) on a GPU machine, run `python -m audio_pipeline.cli train --input <dir> --scene-name test_scene --output-dir runs/training`, verify that (a) GPU is detected and VRAM is validated before any computation, (b) COLMAP SfM runs and produces a sparse reconstruction, (c) NeRF visual training reaches measurable PSNR improvement, (d) NeRAF audio training produces a checkpoint, and (e) the checkpoint generates a non-silent RIR via the existing `NeRAFInferenceModel.generate_rir()`.

### Tests for User Story 1

- [x] T011 [P] [US1] Unit test for GPU detection: mock CUDA available/unavailable states, verify `enforce_gpu()` raises correct error on no-GPU, insufficient VRAM scenarios in `tests/training/test_gpu_check.py`
- [x] T012 [P] [US1] Unit test for training progress logging: write sample JSONL entries, verify format (required fields present, loss is finite, iteration monotonic), verify stderr summary output in `tests/training/test_training_log.py`
- [x] T013 [P] [US1] Integration test for COLMAP ingestion: with a pre-prepared small image set, verify `run_colmap_sfm()` produces expected output files (cameras.bin, images.bin, points3D.bin) and reports per-image registration stats in `tests/training/test_data_ingestion.py`
- [x] T014 [US1] Smoke test for full training pipeline: with a minimal synthetic dataset (5 images + dummy RIR), run train command end-to-end, verify TrainingRun status reaches "completed" and exported checkpoint is loadable in `tests/training/test_pipeline.py`

### Implementation for User Story 1

- [x] T015 [US1] Implement COLMAP SfM runner: `run_colmap_sfm(input_path, output_dir)` that invokes COLMAP via subprocess (feature_extractor → exhaustive_matcher → mapper) with configurable quality preset, captures per-image registration stats, and returns path to sparse reconstruction in `src/audio_pipeline/training/data_ingestion.py`
- [x] T016 [US1] Implement video frame extraction: `extract_frames_from_video(video_path, output_dir, fps)` using OpenCV (`cv2`), with clear error if OpenCV not installed, as fallback path when input is a video file per FR-005 in `src/audio_pipeline/training/data_ingestion.py`
- [x] T017 [US1] Implement NeRF visual pre-training via nerfstudio: `train_nerf_scene(colmap_path, output_dir, config, logger)` that invokes nerfstudio's `nerfacto` model programmatically (not subprocess), passing COLMAP output, training parameters from `TrainingConfig`, and logging progress via `TrainingLogger` per FR-009–FR-012 in `src/audio_pipeline/training/nerf_trainer.py`
- [x] T018 [US1] Implement NeRAF joint audio-visual training: `train_neraf_audio(nerf_checkpoint_path, rir_path_or_simulator, output_dir, config, logger)` that loads the pre-trained NeRF checkpoint, initializes the audio branch (3D ResNet + position encoding + MLP sound field from `neraf_adapter.py`), and trains jointly using RIR measurements or synthetic supervision per FR-013–FR-015 in `src/audio_pipeline/training/neraf_trainer.py`
- [x] T019 [US1] Implement geometric acoustic simulation: `SyntheticRIRSimulator` class using pyroomacoustics (image-source method), with optional gpuRIR backend, producing RIR WAV files from room geometry estimated from COLMAP point cloud for synthetic supervision mode per FR-014 in `src/audio_pipeline/training/synthetic_rir.py`
- [x] T020 [US1] Implement TrainingRun state management: `TrainingRunManager` class that creates/updates/loads TrainingRun JSON state files, enforces state transition validity (pending→validating→...→completed), logs phase transitions, and supports status="interrupted" on SIGTERM/SIGINT per data-model.md in `src/audio_pipeline/training/training_run.py`
- [x] T021 [US1] Implement CLI `train` subcommand: add to `audio_pipeline.cli` — `--input`, `--scene-name`, `--rir` (optional), `--output-dir`, `--min-vram`, `--auto-train` flags; orchestrates GPU check → COLMAP → validation → NeRF training → NeRAF training → export in sequence; supports `--resume <run-id>` and `--resume-latest` per FR-019–FR-021 in `src/audio_pipeline/cli.py`
- [x] T022 [US1] Implement checkpoint saving at configurable intervals during NeRF pre-training: save intermediate `.ckpt` files at `checkpoint_interval` iterations, record latest path in TrainingRun state, support manual resume from latest checkpoint per FR-012 in `src/audio_pipeline/training/nerf_trainer.py`
- [x] T023 [US1] Add constitution-driven audio quality verification: after training completes, verify the produced checkpoint generates a non-silent RIR with physically plausible decay envelope (energy decreases after direct sound peak) using existing `inspect_audio` utilities from `verification.py`; record result in TrainingRun.phases["export"].status in `src/audio_pipeline/training/neraf_trainer.py`

**Checkpoint**: User Story 1 complete — an operator can train a custom NeRAF scene from scratch with a single command, GPU enforcement, progress logging, and checkpoint recovery

---

## Phase 4: User Story 2 - Operator Preprocesses and Validates Scene Data (Priority: P2)

**Goal**: Pre-training data quality validation — image sharpness, SfM coverage, RIR quality, 3D point cloud extent checks with actionable remediation suggestions. Completes in under 5 minutes.

**Independent Test**: Provide a deliberately flawed dataset (blurry images, one wall uncovered), run `python -m audio_pipeline.cli validate-data --input <dir>`, verify report shows specific failures with remediation suggestions, and confirm `--auto-train` does NOT proceed when validation fails.

### Tests for User Story 2

- [x] T024 [P] [US2] Unit test for image quality checks: provide sharp and blurry test images, verify `check_image_sharpness()` returns appropriate scores and detects blur below threshold in `tests/training/test_data_validation.py`
- [x] T025 [P] [US2] Integration test for SfM coverage: run COLMAP on a small image set with known coverage gaps, verify `check_sfm_coverage()` detects missing wall coverage and reports it in `tests/training/test_data_validation.py`
- [x] T026 [P] [US2] Unit test for RIR quality checks: provide valid and corrupted RIR WAV files (clipped, too short, noisy), verify `check_rir_quality()` returns appropriate pass/fail/warning status in `tests/training/test_data_validation.py`

### Implementation for User Story 2

- [x] T027 [P] [US2] Implement image sharpness check: `check_image_sharpness(images_dir)` using Laplacian variance metric, with configurable threshold, returning per-image scores and overall pass/fail in `src/audio_pipeline/training/data_validation.py`
- [x] T028 [P] [US2] Implement feature coverage check: `check_feature_coverage(images_dir)` verifying each image has sufficient SIFT/ORB features for COLMAP matching, flagging low-texture images in `src/audio_pipeline/training/data_validation.py`
- [x] T029 [US2] Implement SfM registration rate check: `check_sfm_registration(colmap_output)` parsing COLMAP output to report registered vs. total images, flagging low registration rates with remediation in `src/audio_pipeline/training/data_validation.py`
- [x] T030 [US2] Implement RIR signal quality check: `check_rir_quality(rir_path)` verifying non-silent, adequate length (≥ 0.5 s), SNR above noise floor, clipping percentage, with pass/fail/warning per metric in `src/audio_pipeline/training/data_validation.py`
- [x] T031 [US2] Implement 3D point cloud extent check: `check_point_cloud_extent(colmap_output, expected_bounds)` comparing COLMAP sparse point cloud extent against expected listening area, flagging insufficient coverage of intended region in `src/audio_pipeline/training/data_validation.py`
- [x] T032 [US2] Implement `DataValidationReport` generation: `validate_scene_data(input_path, rir_path, output_dir)` that runs all 5 checks, produces a `DataValidationReport` JSON with per-check status/detail/metrics/correction, and an overall pass/fail/warning verdict, completes in under 5 minutes per FR-008 and SC-002 in `src/audio_pipeline/training/data_validation.py`
- [x] T033 [US2] Implement CLI `validate-data` subcommand: add to `audio_pipeline.cli` — `--input`, `--rir` (optional), `--output-dir`, `--auto-train` flags; runs `validate_scene_data()`, prints report to stdout, and exits non-zero on failure unless `--auto-train` with warning-level result in `src/audio_pipeline/cli.py`
- [x] T034 [US2] Integrate validation into `train` CLI flow: the `train` subcommand (from T021) runs `validate_scene_data()` as its first phase (after GPU check), stores report in TrainingRun.phases["data_validation"], and only proceeds to COLMAP/NeRF if status is "pass" or "warning" with `--auto-train` per User Story 2 acceptance scenarios in `src/audio_pipeline/cli.py`

**Checkpoint**: User Stories 1 AND 2 both work — data validation catches common issues before expensive training, with actionable remediation

---

## Phase 5: User Story 3 - Operator Exports and Deploys Trained Scenes (Priority: P3)

**Goal**: Export trained scene to portable audio-only checkpoint, register in scene registry, and integrate seamlessly with existing inference pipeline via `--nerf-scene`.

**Independent Test**: Take a trained NeRAF checkpoint, run `python -m audio_pipeline.cli export-scene --run-id <id> --mode audio-only`, verify exported checkpoint is ≤ 50% size of full checkpoint, loads via `NeRAFInferenceModel.from_checkpoint()` without nerfstudio, and produces numerically identical RIR (1e-5 tolerance). Then verify `--nerf-scene <custom-name>` works in existing `run_pipeline`.

### Tests for User Story 3

- [x] T035 [P] [US3] Unit test for scene export: with a mock NeRAF checkpoint, verify `export_scene()` extracts only audio-model keys (grid, resnet3d, field, encoding), strips optimizer state and visual weights, and output size ≤ 50% of input in `tests/training/test_scene_exporter.py`
- [x] T036 [P] [US3] Integration test for exported checkpoint compatibility: export from a small trained model, load via `NeRAFInferenceModel.from_checkpoint()`, generate RIR, compare with full checkpoint RIR (assert max difference < 1e-5) in `tests/training/test_scene_exporter.py`
- [x] T037 [US3] Integration test for custom scene in run_pipeline: register a custom scene, run `run_pipeline` with `--nerf-scene <custom>`, verify FOA output is valid (non-silent, correct channels, expected sample rate) in `tests/test_pipeline.py`

### Implementation for User Story 3

- [x] T038 [P] [US3] Implement scene exporter: `export_scene(training_run, mode)` that reads the full NeRAF checkpoint, extracts audio-only weights (grid, resnet3d, field, field MLP layers, encoding params, Griffin-Lim config), writes slim `.ckpt` file with scene metadata (sample rate, channel count, STFT params, bounding box, supervision flag, N_features, W_field), and produces `ExportedScene` JSON per FR-016 and FR-017 in `src/audio_pipeline/training/scene_exporter.py`
- [x] T039 [US3] Implement numerical identity verification: `verify_exported_checkpoint(original_path, exported_path)` that generates RIRs from both checkpoints at identical positions, computes max absolute difference, and asserts < 1e-5 tolerance per SC-005, integrated into export flow in `src/audio_pipeline/training/scene_exporter.py`
- [x] T040 [US3] Implement `--full` export mode: when `--mode full`, preserve complete checkpoint (visual + audio + optimizer state) for archival/future fine-tuning, with appropriate metadata per User Story 3 scenario 3 in `src/audio_pipeline/training/scene_exporter.py`
- [x] T041 [US3] Implement custom scene registration integration: after export, call `register_custom_scene()` from `neraf_adapter.py` (built in T007), verify scene appears in `list_available_scenes()`, write exported checkpoint to `models/neraf/custom/<scene_name>/` per FR-018 in `src/audio_pipeline/training/scene_exporter.py`
- [x] T042 [US3] Implement CLI `export-scene` subcommand: add to `audio_pipeline.cli` — `--run-id` (required), `--mode` (choices: audio-only/full, default: audio-only), `--output-dir` (default: models/neraf/custom); orchestrates export → verification → registration per User Story 3 in `src/audio_pipeline/cli.py`
- [x] T043 [US3] Extend `src/audio_pipeline/stages/acoustic_priors.py` to support custom-trained scene checkpoints: when `model_config.model_checkpoint` is a custom scene name, resolve the checkpoint path from `_SCENE_REGISTRY` and load via `NeRAFInferenceModel.from_checkpoint()` with the custom checkpoint path; preserve backward compatibility with 8 pre-trained scenes in `src/audio_pipeline/stages/acoustic_priors.py`
- [x] T044 [US3] Extend `run_pipeline` and `run.py` to accept custom scene names via `--nerf-scene`: ensure custom-trained scenes (detected via `_SCENE_REGISTRY[scene_name].is_custom`) pass through model readiness and adapter config export without requiring the pre-trained checkpoint paths per SC-006 in `src/audio_pipeline/pipeline.py` and `run.py`
- [x] T045 [US3] Add constitution-driven quality verification for exported scenes: the export flow includes a smoke test (load exported checkpoint → generate RIR at test position → verify non-silent output with plausible decay) and records synthetic supervision caveat in scene metadata per FR-014 and Q4 clarification in `src/audio_pipeline/training/scene_exporter.py`

**Checkpoint**: All three user stories complete — custom scenes are trainable, validatable, and deployable through the existing `--nerf-scene` interface

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Documentation updates, error message polish, edge case hardening, end-to-end validation

- [x] T046 [P] Update `README.md` to document the new training pipeline: add "Training Custom Scenes" section after existing "完全版实现思路" section, covering environment setup (GPU requirement, COLMAP installation), quickstart commands, available CLI subcommands (train, validate-data, export-scene), and how custom scenes integrate with existing `--nerf-scene` in `README.md`
- [x] T047 [P] Update `models/local-model-setup.json` to add training adapter entries for custom-trained scenes: add a `"model_family": "NeRAF-Custom"` entry with `local_asset_path: "models/neraf/custom"`, appropriate supported_devices/preferred_device, and allow_fallback settings compatible with the existing readiness check flow in `models/local-model-setup.json`
- [x] T048 [P] Add error handling for COLMAP failures mid-execution: distinguish between "COLMAP not found" (pre-flight), "COLMAP feature extraction failed" (low-texture images), "COLMAP matching failed" (insufficient overlap), and "COLMAP mapper failed" (degenerate geometry) — each with distinct actionable error messages in `src/audio_pipeline/training/data_ingestion.py`
- [x] T049 [P] Add error handling for GPU OOM mid-training: catch `torch.cuda.OutOfMemoryError` during training, save current checkpoint, set TrainingRun status to "failed" with clear message including current VRAM usage and recommended batch size reduction, preserve checkpoint for manual resume in `src/audio_pipeline/training/nerf_trainer.py` and `src/audio_pipeline/training/neraf_trainer.py`
- [x] T050 [P] Add SIGTERM/SIGINT handling: register signal handlers in the `train` CLI flow that set TrainingRun status to "interrupted" (not "failed"), flush TrainingLogger, save current checkpoint, and exit gracefully — enabling `--resume` recovery in `src/audio_pipeline/cli.py`
- [x] T051 Add scene name collision detection: `validate_scene_name(name)` checks against existing built-in scenes (EmptyRoom, FurnishedRoom, apartment_1, etc.) and previously registered custom scenes, rejects duplicates with clear error before training begins in `src/audio_pipeline/training/training_run.py`
- [x] T052 Run end-to-end quickstart.md validation: execute all 5 steps from `quickstart.md` in sequence (environment setup → validate → train → export → use in pipeline), verify each expected output, confirm all verification points pass in `quickstart.md`

**Checkpoint**: Production-ready — full training pipeline is documented, hardened against common failures, and validated end-to-end

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2) — No dependencies on other stories
- **User Story 2 (Phase 4)**: Depends on Foundational (Phase 2) — integrates with US1's CLI flow (T034) but independently testable
- **User Story 3 (Phase 5)**: Depends on Foundational (Phase 2) and US1 (needs trained checkpoints, scene registry from T007) — independently testable with a pre-existing trained checkpoint
- **Polish (Phase 6)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational — No dependencies on other stories. Produces trained checkpoints that US3 consumes.
- **User Story 2 (P2)**: Can start after Foundational — No dependencies on other stories for core validation logic. T034 (integrate into train flow) depends on T021 (train CLI).
- **User Story 3 (P3)**: Can start after Foundational — T038 (exporter) is independently testable with mock checkpoints. T043, T044, T045 depend on US1 for real trained checkpoints.

### Within Each User Story

- GPU check module → training logger → scene registry (all in Foundational, blocking)
- COLMAP runner → NeRF trainer → NeRAF trainer → CLI orchestration (US1)
- Individual data checks → DataValidationReport → CLI subcommand → integration with train (US2)
- Scene exporter → registration → inference integration → CLI subcommand (US3)

### Parallel Opportunities

- All Setup tasks T002, T003, T004 can run in parallel
- All Foundational tasks T006, T007, T008, T009, T010 can run in parallel (T005 must come first as it establishes the GPUInfo type)
- Within US1: T011, T012, T013 (tests) can run in parallel; T015, T016 (data ingestion parts) can run in parallel; T017 and T019 (NeRF trainer and synthetic RIR) can run in parallel after T015
- Within US2: T024, T025, T026 (tests) can run in parallel; T027, T028 (image checks) can run in parallel; T030, T031 (RIR and point cloud checks) can run in parallel after T029 (COLMAP runner)
- Within US3: T035, T036 (tests) can run in parallel; T038 (exporter) and T043 (acoustic_priors extension) can start in parallel (different files)
- User Stories 2 and 3 can both start while US1 is being implemented (after Foundational phase)

---

## Parallel Example: User Story 1

```bash
# Launch all US1 tests together:
Task: "Unit test for GPU detection in tests/training/test_gpu_check.py"
Task: "Unit test for training progress logging in tests/training/test_training_log.py"
Task: "Integration test for COLMAP ingestion in tests/training/test_data_ingestion.py"

# Launch data ingestion components together:
Task: "Implement COLMAP SfM runner in src/audio_pipeline/training/data_ingestion.py"
Task: "Implement video frame extraction in src/audio_pipeline/training/data_ingestion.py"

# Launch NeRF trainer and synthetic RIR simulator together (different files, no cross-dependency):
Task: "Implement NeRF visual pre-training in src/audio_pipeline/training/nerf_trainer.py"
Task: "Implement geometric acoustic simulation in src/audio_pipeline/training/synthetic_rir.py"
```

## Parallel Example: User Story 2

```bash
# Launch all US2 tests together:
Task: "Unit test for image quality checks in tests/training/test_data_validation.py"
Task: "Integration test for SfM coverage in tests/training/test_data_validation.py"
Task: "Unit test for RIR quality checks in tests/training/test_data_validation.py"

# Launch image checks together:
Task: "Implement image sharpness check in src/audio_pipeline/training/data_validation.py"
Task: "Implement feature coverage check in src/audio_pipeline/training/data_validation.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001–T004)
2. Complete Phase 2: Foundational (T005–T010) — **CRITICAL — blocks all stories**
3. Complete Phase 3: User Story 1 (T011–T023)
4. **STOP and VALIDATE**: Test User Story 1 independently — train a custom scene end-to-end with the `train` CLI
5. Deploy/demo if ready — this is the core value proposition

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready (GPU checks, logging, scene registry, COLMAP pre-flight)
2. Add User Story 1 → Test independently → **MVP!** (operator can train custom scenes)
3. Add User Story 2 → Test independently → safer training (data validation catches issues early)
4. Add User Story 3 → Test independently → full pipeline (export + inference integration)
5. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: User Story 1 (core training pipeline)
   - Developer B: User Story 2 (data validation — can test with COLMAP outputs from Dev A)
   - Developer C: User Story 3 (scene export — can start with mock checkpoints, then integrate with real outputs from Dev A)
3. Stories complete and integrate independently

---

## Notes

- [P] tasks = different files, no dependencies on incomplete same-phase tasks
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- T005 (gpu_check.py) must be first in Foundational phase — GPUInfo type used by other modules
- T015 (COLMAP runner) must precede T017 (NeRF trainer) — trainer consumes COLMAP output
- T018 (NeRAF trainer) must follow T017 (NeRF trainer) — requires pre-trained NeRF checkpoint
- T034 (integrate validation into train) must follow both T021 (train CLI) and T032 (validation report)
- Constitution-driven audio quality verification (T023, T045) are REQUIRED — not optional
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- All training output goes to `runs/training/` (git-ignored)
- All custom checkpoints go to `models/neraf/custom/` (git-ignored)
