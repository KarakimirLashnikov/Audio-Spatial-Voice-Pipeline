# Implementation Plan: Import True Model

**Branch**: `002-import-true-model` | **Date**: 2026-07-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-import-true-model/spec.md`

## Summary

Add true model adapter configuration and execution support to the existing local verified audio
pipeline. The feature keeps the current deterministic fallback path, but allows all three pipeline
stages—target speaker extraction, acoustic-prior estimation, and spatial audio generation—to run
through pinned, user-supplied local model adapter configurations. Real-model-only runs require all
three adapters to be available and contract-valid; mixed-mode runs are allowed only when fallback is
explicitly permitted and clearly recorded. Verification remains local-only and extends the existing
mandatory audio contracts with adapter provenance, setup validation, runtime status, and
representative smoke-test checks.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: Existing project dependencies (`numpy`, `jsonschema`, Python standard
library WAV/JSON/path handling); optional third-party model packages are adapter-specific and loaded
only when configured by local path or installed environment.

**Storage**: Local filesystem only. Run artifacts remain under `runs/<run-id>/`; model weights are
referenced from user-provided local paths or local cache locations and are not copied into the
project workspace.

**Testing**: `pytest` contract, unit, and integration tests. Real model integrations use adapter
contract tests, unavailable-resource failure tests, and representative smoke tests; deterministic
fallback remains the CI-safe path.

**Target Platform**: Windows-first local desktop/workstation Python CLI and importable library, with
CPU fallback behavior and optional accelerator metadata.

**Project Type**: Single Python CLI/library project.

**Performance Goals**: Operators can diagnose common model configuration failures in under five
minutes using local summaries/reports. Representative smoke tests complete on a small generated
sample without requiring full production-length media.

**Constraints**: Local-only processing; no cloud model execution or media upload. Real-model-only
mode fails if any required stage adapter is unavailable. Existing audio contract gates remain
mandatory before success. Model assets are not committed or copied into the project.

**Scale/Scope**: One local pipeline run at a time, three model-backed stages, one representative
sample comparison workflow, and local run artifacts suitable for review under `runs/<run-id>/`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Target Speaker Fidelity**: PASS — the plan preserves the target speaker as the primary signal
  and requires clean voice contract checks, non-silence checks, duration alignment, and separate
  listening-review metadata for real-model outputs.
- **Modular Pipeline Contracts**: PASS — each adapter maps to one existing stage boundary and must
  declare inputs, outputs, units/formats, sample-rate/channel expectations, failure modes, and
  fallback behavior.
- **Reproducible Model Integration**: PASS — every adapter configuration pins model family,
  checkpoint/version, source, license/usage constraints, preprocessing, local asset path/cache, and
  supported devices.
- **Testable Audio Quality Gates**: PASS — real model outputs must pass the existing mandatory audio
  checks plus representative smoke tests before success; listening review is recorded separately and
  cannot override failed mandatory contracts.
- **Observability and Resource Governance**: PASS — runtime status includes selected device,
  resource availability, progress/failure status, local paths, and actionable corrections; model
  assets remain user-provided local paths.

## Project Structure

### Documentation (this feature)

```text
specs/002-import-true-model/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── model-adapter-config.schema.json
│   ├── model-runtime-status.schema.json
│   └── baseline-comparison.schema.json
└── tasks.md
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── __init__.py
├── cli.py
├── config.py
├── contracts.py
├── model_adapters.py          # adapter config/runtime dataclasses and validation
├── pipeline.py                # real-model mode orchestration and mixed-mode reporting
├── verification.py            # model metadata and smoke-test verification
├── samples.py
└── stages/
    ├── __init__.py
    ├── extraction.py          # extraction adapter hook + fallback
    ├── acoustic_priors.py     # acoustic-prior adapter hook + fallback
    └── spatialization.py      # spatialization adapter hook + fallback

tests/
├── contract/
│   ├── test_model_adapter_config_contract.py
│   ├── test_model_runtime_status_contract.py
│   └── test_baseline_comparison_contract.py
├── integration/
│   └── test_import_true_model.py
└── unit/
    ├── test_model_adapters.py
    └── test_model_verification.py
```

**Structure Decision**: Extend the existing single Python package. Keep stage-specific fallback
modules in place and add a shared `model_adapters.py` layer for pinned configuration, runtime
status, availability checks, and adapter dispatch. Feature docs/contracts live under
`specs/002-import-true-model/`.

## Complexity Tracking

No constitution violations or additional structural complexity are required.

## Phase 0: Research

Research decisions are captured in [research.md](./research.md). Key outcomes:

- Model assets are referenced by user-provided local paths or local cache locations; no weights are
  copied into the project.
- Adapter configurations are pinned per stage rather than using one global mutable profile.
- Real-model-only mode requires all three stage adapters to be available; mixed-mode requires
  explicit fallback permission.
- Success is based on objective contracts and smoke tests; listening review is recorded separately.

## Phase 1: Design & Contracts

Design artifacts:

- [data-model.md](./data-model.md)
- [contracts/model-adapter-config.schema.json](./contracts/model-adapter-config.schema.json)
- [contracts/model-runtime-status.schema.json](./contracts/model-runtime-status.schema.json)
- [contracts/baseline-comparison.schema.json](./contracts/baseline-comparison.schema.json)
- [quickstart.md](./quickstart.md)

## Constitution Check (Post-Design)

- **Target Speaker Fidelity**: PASS — data model and quickstart include clean voice, spatial audio,
  smoke-test, and listening-review separation.
- **Modular Pipeline Contracts**: PASS — contracts define per-stage adapter configuration and
  runtime state without bypassing existing stage artifact contracts.
- **Reproducible Model Integration**: PASS — model identity, source, checkpoint/version, license,
  preprocessing, local asset paths, and device metadata are required fields.
- **Testable Audio Quality Gates**: PASS — quickstart defines fallback, mixed-mode, real-model-only
  failure, and comparison validation scenarios.
- **Observability and Resource Governance**: PASS — runtime status contract captures setup state,
  selected device, resource status, failure reason, and actionable correction.
