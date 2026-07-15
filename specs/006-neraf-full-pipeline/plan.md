# Implementation Plan: NeRAF Full Pipeline Framework

**Branch**: `006-neraf-full-pipeline` | **Date**: 2026-07-16 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/006-neraf-full-pipeline/spec.md`

## Summary

Extend the current inference-only NeRAF adapter to support the complete NeRAF workflow: data ingestion & validation → COLMAP SfM → NeRF visual pre-training → NeRAF joint audio-visual training → scene export → inference. GPU is mandatory (CUDA ≥ 8 GB VRAM); the system exits with a clear error otherwise. The framework integrates seamlessly with the existing `run_pipeline` / `run.py` flow so custom-trained scenes work alongside the 8 pre-trained scenes.

## Technical Context

**Language/Version**: Python ≥ 3.11

**Primary Dependencies**: PyTorch ≥ 2.0 (CUDA), nerfstudio ≥ 1.0, COLMAP (system executable on PATH), torchaudio, numpy, soundfile, scipy; optionally OpenCV (video frame extraction) and pyacoustics / gpuRIR (geometric acoustic simulation)

**Storage**: Local filesystem only — model checkpoints (5–15 GB each), scene datasets (~1–5 GB images per scene), training logs (JSONL), exported checkpoints (~50% of full size). All outputs under `runs/` and `models/` directories (git-ignored).

**Testing**: pytest ≥ 8.0 with existing project patterns; contract tests for checkpoint format compatibility; integration tests for end-to-end pipeline with a minimal synthetic dataset

**Target Platform**: Linux (primary, CUDA GPU) or Windows with WSL/CUDA. macOS with Apple Silicon is out of scope (no CUDA).

**Project Type**: Python CLI + library; extends existing `audio_pipeline` package

**Performance Goals**: Data validation ≤ 5 minutes; NeRF visual pre-training PSNR ≥ 25 dB within default iterations; full training ≤ 12 hours on 16 GB GPU for 50-image scene; COLMAP-not-found error within 3 seconds

**Constraints**: Hard GPU requirement (≥ 8 GB VRAM); all computation local (no cloud/API calls); nerfstudio checkpoint format compatibility; exported audio-only checkpoint must be ≤ 50% of full checkpoint size and numerically identical (1e-5 tolerance)

**Scale/Scope**: Single-scene training (not batch/multi-scene); single-GPU (no distributed); 50–200 images per scene; 8 existing pre-trained scenes preserved alongside new custom scenes

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Target Speaker Fidelity**: This feature extends the acoustic priors stage (NeRAF) and adds training; it does not modify the extraction stage (ClearerVoice). The target speaker path through the pipeline is preserved — training produces RIR checkpoints, and inference uses those RIRs in the existing spatialization stage. The existing RIR health check (EmptyRoom decay envelope fix) is extended to custom-trained scenes. ✅ PASS

- **II. Modular Pipeline Contracts**: New stages (data validation, NeRF training, NeRAF training, scene export) are added as discrete pipeline phases with documented inputs, outputs, and failure modes. The existing `acoustic_priors` stage contract is extended to accept custom-trained checkpoints alongside the 8 pre-trained scenes. All new stage boundaries are documented in `data-model.md` and `contracts/`. ✅ PASS

- **III. Reproducible Model Integration**: Training configuration (data paths, parameters, hardware profile) is persisted alongside output checkpoints. Exported checkpoints include scene metadata (sample rate, STFT config, bounding box, supervision type). The existing `model_family`, `model_checkpoint`, `model_source`, `license_or_usage` fields in `StageArtifact` are preserved. ✅ PASS

- **IV. Testable Audio Quality Gates**: Trained checkpoints are validated by: (a) non-silent RIR smoke test, (b) physically plausible decay envelope, (c) numerical identity between full and exported checkpoint (1e-5 tolerance), (d) existing verification stage in `run_pipeline`. Synthetic-supervised scenes carry metadata flag distinguishing them from real-RIR scenes. ✅ PASS

- **V. Observability and Resource Governance**: GPU detection and VRAM check at startup with clear error on failure. COLMAP pre-flight check before any GPU work. Training progress logged as structured JSONL (iteration, loss, PSNR, elapsed time, GPU memory) with human-readable stderr summaries. Manual resume via `--resume` / `--resume-latest`. Phase-level progress reporting (data validation → NeRF training → NeRAF training → export). ✅ PASS

## Project Structure

### Documentation (this feature)

```text
specs/006-neraf-full-pipeline/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   ├── training-config.schema.json
│   ├── data-validation-report.schema.json
│   ├── training-run.schema.json
│   ├── exported-scene.schema.json
│   └── training-log-entry.schema.json
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── __init__.py
├── cli.py                          # [EXTEND] Add train, validate-data, export-scene commands
├── pipeline.py                     # [EXTEND] Support custom-trained scene in run_pipeline
├── contracts.py                    # [EXTEND] Add training-related data classes
├── config.py                       # [EXTEND] Extend run directory for training outputs
├── model_adapters.py               # [EXTEND] Add training-specific adapter entries
├── local_model_setup.py            # [EXTEND] Support custom-trained scene readiness
├── neraf_adapter.py                # [EXTEND] Extend scene registry for custom scenes
├── verification.py                 # [UNCHANGED] Existing verification handles new scenes
├── quality_assessment.py           # [UNCHANGED] Existing quality report works with new scenes
├── samples.py                      # [UNCHANGED]
├── scene_selection.py              # [UNCHANGED] Scene catalog unchanged
├── stages/
│   ├── __init__.py
│   ├── extraction.py               # [UNCHANGED]
│   ├── acoustic_priors.py          # [EXTEND] Accept custom-trained checkpoint paths
│   └── spatialization.py           # [UNCHANGED]
├── training/                       # [NEW] Training pipeline module
│   ├── __init__.py
│   ├── gpu_check.py                # GPU detection, VRAM verification, CUDA capability
│   ├── data_ingestion.py           # Image/video input, COLMAP execution, SfM validation
│   ├── data_validation.py          # Image quality, SfM coverage, RIR quality checks
│   ├── nerf_trainer.py             # NeRF visual pre-training via nerfstudio
│   ├── neraf_trainer.py            # NeRAF joint audio-visual training
│   ├── scene_exporter.py           # Checkpoint extraction (audio-only vs. full)
│   ├── synthetic_rir.py            # Geometric acoustic simulation (image-source/ray tracing)
│   └── training_log.py             # Structured JSONL training progress logging

tests/
├── test_pipeline.py                # [EXTEND] Custom scene integration tests
├── test_neraf_adapter.py           # [EXTEND] Custom scene loading tests
├── test_stages.py                  # [EXTEND] Custom scene acoustic priors tests
└── training/                       # [NEW] Training pipeline tests
    ├── test_gpu_check.py
    ├── test_data_ingestion.py
    ├── test_data_validation.py
    ├── test_nerf_trainer.py
    ├── test_neraf_trainer.py
    ├── test_scene_exporter.py
    ├── test_synthetic_rir.py
    └── test_training_log.py

models/
├── local-model-setup.json          # [EXTEND] Add training adapter entries
├── hardware-profile.json           # [UNCHANGED]
├── neraf/                          # [EXTEND] Custom-trained checkpoints stored here
└── ...

runs/
└── training/                       # [NEW] Training runs output directory
```

**Structure Decision**: This feature adds a new `training/` subpackage under the existing `audio_pipeline` package, following the established pattern of separating concerns into modules (e.g., `stages/` for pipeline stages). The existing modules receive minimal extensions to support custom-trained scenes alongside pre-trained ones. The CLI is extended with new subcommands (`train`, `validate-data`, `export-scene`) rather than replaced.

## Complexity Tracking

> No constitution violations to justify.
