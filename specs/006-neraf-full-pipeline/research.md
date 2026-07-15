# Research: NeRAF Full Pipeline Framework

## Decision: Extend existing audio_pipeline package with a training/ subpackage

**Decision**: The full pipeline training functionality will be implemented as a new `audio_pipeline.training` subpackage, with CLI subcommands added to the existing `audio_pipeline.cli` module.

**Rationale**: The project has established patterns for modular pipeline stages (`stages/`) and domain modules (`local_model_setup.py`, `model_adapters.py`, `scene_selection.py`). Adding a `training/` subpackage follows this pattern. The existing CLI uses argparse subcommands (`run`, `verify`, `model-readiness`, `quality-report`, etc.) and training commands naturally fit as additional subcommands (`train`, `validate-data`, `export-scene`). This avoids creating a separate entry point while keeping training concerns isolated from inference concerns.

**Alternatives considered**:

- Separate `neraf_training` top-level package: rejected because it creates a second Python package surface, duplicates configuration and contracts patterns, and complicates dependency management.
- Extend `neraf_adapter.py` to include training: rejected because the adapter is already ~560 lines of pure inference logic; adding training would create a monolithic module.
- Training as external scripts in a `scripts/` directory: rejected because it loses type safety, testability, and package integration with the existing model adapter/readiness infrastructure.

## Decision: Use nerfstudio as the NeRF training backend

**Decision**: NeRF visual pre-training (FR-009) will use the nerfstudio framework's `nerfacto` model, invoked programmatically from the `audio_pipeline.training.nerf_trainer` module. NeRAF joint training (FR-013) will extend nerfstudio's training loop with the audio branch defined in the existing `neraf_adapter.py`.

**Rationale**: The project README already documents the nerfstudio upgrade path ("安装 Nerfstudio: `pip install nerfstudio`"). The existing `neraf_adapter.py` is designed to load nerfstudio-format checkpoints (`pipeline` dict with `_model.audio_model.*` keys). Using nerfstudio directly ensures checkpoint format compatibility between training and inference. The NeRAF authors' original codebase also builds on nerfstudio, so architectural alignment is preserved.

**Alternatives considered**:

- Pure PyTorch NeRF implementation from scratch: rejected because it duplicates nerfstudio's mature training loop, data loading, camera model, and checkpoint management — all of which are necessary for reliable NeRF training.
- Use instant-ngp or tiny-cuda-nn directly: rejected because NeRAF's architecture uses 3D ResNet + MLP (not hash grids), and nerfstudio already wraps these primitives cleanly.
- Use NeRAF authors' original training code directly: rejected because it depends on a specific nerfstudio fork/version and may not be maintained; wrapping via the public nerfstudio API is more stable.

## Decision: COLMAP invoked via subprocess with pre-flight PATH check

**Decision**: COLMAP will be invoked as a subprocess (not via Python bindings), with a pre-flight check at training startup that verifies the `colmap` executable is on PATH. If absent, the system exits with a clear error message including installation instructions before any GPU work begins.

**Rationale**: COLMAP is a C++ application distributed as a standalone binary. The pre-flight check (checking `shutil.which("colmap")`, ~1 ms) satisfies FR-006's requirement to fail fast before GPU computation. Subprocess invocation matches the existing project pattern of invoking external tools. The installation instructions in the error message point to the official COLMAP website and common package managers (apt, brew, vcpkg).

**Alternatives considered**:

- pycolmap Python bindings: rejected because they require compiling COLMAP from source, are platform-sensitive, and may lag behind the main COLMAP release. Subprocess invocation is simpler and more portable.
- Bundling COLMAP with the project: rejected because COLMAP is ~50 MB and has its own dependency chain (CUDA, Ceres, etc.). Requiring system installation is standard practice for SfM pipelines.

## Decision: Geometric acoustic simulation via image-source method with pyroomacoustics or gpuRIR

**Decision**: Synthetic RIR supervision (FR-014, when no real RIR is provided) will use the image-source method. The primary implementation will wrap `pyroomacoustics` (CPU, pure Python + C extensions) with an optional `gpuRIR` backend (GPU-accelerated) for faster simulation. The choice is made at runtime based on available dependencies.

**Rationale**: Image-source method is the standard approach for shoebox/polyhedral room acoustics simulation. It produces physically plausible RIRs (direct sound + early reflections + exponential decay) that serve as adequate supervision for NeRAF's audio branch. `pyroomacoustics` is well-maintained, pure-Python installable, and handles the core use case. `gpuRIR` provides faster simulation for complex room geometries but requires CUDA — making it optional preserves flexibility.

**Alternatives considered**:

- Ray tracing (e.g., with Embree/OptiX): more accurate for complex geometries but requires compiled dependencies and longer simulation times. Overkill for training supervision where approximate RIRs are sufficient.
- Wave-based simulation (FDTD/FEM): too computationally expensive (hours per RIR) for training loop integration.
- Skip synthetic supervision entirely: rejected because FR-014 explicitly requires it, and it's a key differentiator — operators without acoustic measurement equipment can still train custom scenes.

## Decision: Training progress logging as JSON Lines (.jsonl)

**Decision**: Training progress (FR-011) writes structured JSON Lines to `<output_dir>/training_log.jsonl`, with human-readable summary lines echoed to stderr. JSONL was chosen over a single JSON array because it supports append-only writes (safe for crash recovery) and allows tailing the file during training.

**Rationale**: JSONL is append-friendly (no need to rewrite the entire file for each log entry), human-readable with standard tools (`tail -f`, `jq`), and machine-parseable. This aligns with the clarification Q1 answer. The stderr summary lines follow the existing pipeline's `progress_events` pattern.

**Alternatives considered**:

- Single JSON array file: rejected because it requires rewriting the entire file on each log entry, risking data loss on crash.
- CSV: rejected because it doesn't handle nested structures well (e.g., per-phase metrics may have different fields).
- TensorBoard / W&B integration: explicitly out of scope per the spec, but the JSONL format could be consumed by these tools later.

## Decision: Manual checkpoint resume via --resume / --resume-latest flags

**Decision**: Training interruption recovery (FR-012, SC-008) requires the operator to explicitly pass `--resume <run-id>` or `--resume-latest` to continue an interrupted run. The system saves checkpoints at configurable intervals (default: every 1000 iterations for NeRF pre-training) and records the latest checkpoint path in the training run state.

**Rationale**: Manual resume is safer for expensive GPU workloads — the operator must consciously decide to continue a failed run (the failure may have been caused by bad data they've since fixed). This matches the nerfstudio convention (`ns-train --load-checkpoint`) and the clarification Q3 answer.

**Alternatives considered**:

- Automatic resume: rejected because it could silently continue a fundamentally broken run, wasting GPU hours on bad data.
- Interactive prompt: rejected because training is long-running and operators may not be present at the terminal.

## Decision: Register custom-trained scenes in the existing _SCENE_REGISTRY

**Decision**: After export, custom-trained scenes are registered in the existing `_SCENE_REGISTRY` dict in `neraf_adapter.py` dynamically at runtime, appearing in `list_available_scenes()` results alongside the 8 pre-trained scenes. Registration happens by scanning a configurable directory (default: `models/neraf/custom/`) for exported checkpoint files.

**Rationale**: FR-018 and SC-006 require seamless integration with `--nerf-scene`. Dynamic registration ensures the operator doesn't need to modify source code to add custom scenes. The scan-on-load pattern is used by many ML frameworks (e.g., HuggingFace transformers' model registry).

**Alternatives considered**:

- Hard-code custom scene names: rejected because it requires editing source files after each training run, violating the "no code changes" requirement.
- Separate scene registry for custom scenes: rejected because it complicates the `--nerf-scene` API — the operator would need to know which registry a scene belongs to.
- Environment variable for custom scene paths: considered but rejected in favor of directory scanning, which is more discoverable and less fragile.

## Decision: Video frame extraction via OpenCV (optional dependency)

**Decision**: When input is a video file (FR-005), frames are extracted using OpenCV (`cv2`), which is declared as an optional dependency (`[training]` extras in pyproject.toml). If OpenCV is not installed and a video file is provided, the system reports a clear error with installation instructions.

**Rationale**: OpenCV is the standard Python video I/O library with reliable frame extraction and broad format support. Making it optional avoids adding it to the base package dependencies (the project currently has minimal dependencies). The error message pattern matches the COLMAP pre-flight check.

**Alternatives considered**:

- ffmpeg subprocess: viable but requires ffmpeg on PATH (another system dependency), and frame timing/extraction logic is more fragile via CLI parsing.
- imageio / decord: lighter than OpenCV but less tested for arbitrary video formats.
- Require pre-extracted frames: rejected because FR-005 explicitly requires video file support.

## Decision: Data validation produces a JSON report matching existing report patterns

**Decision**: The data validation report (FR-008) follows the existing project pattern of JSON reports (`readiness-report.json`, `verification-report.json`), with structured fields for each check, a pass/fail/warning status per check, and actionable remediation suggestions.

**Rationale**: The project already has `ModelReadinessReport`, `VerificationReport`, and `SceneRunReport` with consistent JSON formatting, per-check statuses, and actionable corrections. Extending this pattern keeps the training subsystem consistent with the rest of the pipeline.

**Alternatives considered**:

- HTML report for data validation: premature — the existing quality report is HTML because it's consumer-facing with charts; data validation is a developer/operator tool where JSON is more appropriate and parseable by automation.
