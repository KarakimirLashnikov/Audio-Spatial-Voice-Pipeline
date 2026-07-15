# Implementation Plan: Configure Local Models

**Branch**: `003-config-local-models` | **Date**: 2026-07-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-config-local-models/spec.md`

## Summary

Add a local model setup readiness and export workflow for ClearerVoice, NeRAF, and
Helix v0.7 on the declared workstation profile: 16GB system memory, 8 CPU cores, and RTX3050
4GB VRAM. The workflow validates operator-provided local model paths and metadata, classifies each
model as ready, fallback-recommended, or unavailable, and exports pipeline-compatible adapter
configuration only after readiness validation. Generated readiness reports and exported configs are
written to ignored local run/output directories, not tracked spec or docs files.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: Existing project dependencies (`numpy`, `jsonschema`, Python standard
library JSON/path handling). No model downloads or heavyweight model packages are required for the
readiness/export layer.

**Storage**: Local filesystem only. Generated readiness reports and exported adapter configs are
written under ignored local run/output directories such as `runs/<run-id>/`. Model weights are
referenced by operator-provided local paths or local cache locations and are never copied.

**Testing**: `pytest` contract, unit, and integration tests covering local path validation, hardware
profile validation, readiness classification, export rules, overwrite protection, and local-only
policy.

**Target Platform**: Windows-first local desktop/workstation Python CLI and importable library.
Declared hardware baseline: 16GB system memory, 8 CPU cores, RTX3050 GPU with 4GB VRAM.

**Project Type**: Single Python CLI/library project.

**Performance Goals**: Operator can inspect readiness, resource risk, selected device, and next
corrective action for all three model families in under five minutes. Validation avoids full model
inference and does not download assets.

**Constraints**: Local-only operation; no cloud execution, no automatic downloads, no remote model
asset paths. RTX3050 GPU is preferred only for entries explicitly marked 4GB-compatible. NeRAF
defaults to fallback-recommended on 4GB VRAM unless a lightweight/4GB-compatible checkpoint is
declared; Helix v0.7 is treated as lightweight-ready when its local asset exists and no explicit
over-VRAM estimate is declared.

**Scale/Scope**: Three model families, one local hardware profile, one readiness report per
validation run, and optional exported adapter configuration for the existing true-model pipeline.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Target Speaker Fidelity**: PASS — setup validation preserves the existing mapping from
  ClearerVoice to target speaker extraction and requires preprocessing conflicts with audio
  contracts to be identified before readiness.
- **Modular Pipeline Contracts**: PASS — each model family maps to one existing stage boundary and
  export targets the existing adapter configuration contract.
- **Reproducible Model Integration**: PASS — model source, checkpoint/version, license/usage,
  preprocessing, local asset path/cache, supported devices, and fallback policy are required.
- **Testable Audio Quality Gates**: PASS — readiness validation checks compatibility with existing
  audio/model contracts before adapter configs are exported.
- **Observability and Resource Governance**: PASS — declared CPU, memory, GPU model, GPU memory,
  selected device, resource risk, output path, and actionable corrections are captured.

## Project Structure

### Documentation (this feature)

```text
specs/003-config-local-models/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── local-hardware-profile.schema.json
│   ├── local-model-setup-entry.schema.json
│   ├── model-readiness-report.schema.json
│   └── exported-adapter-config.schema.json
└── tasks.md
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── __init__.py
├── cli.py                         # setup/readiness/export CLI commands
├── model_adapters.py              # existing adapter configuration contract support
├── local_model_setup.py           # hardware profile, readiness, export helpers
└── contracts.py                   # schema validation helpers

tests/
├── contract/
│   ├── test_local_hardware_profile_contract.py
│   ├── test_local_model_setup_entry_contract.py
│   ├── test_model_readiness_report_contract.py
│   └── test_exported_adapter_config_contract.py
├── integration/
│   └── test_config_local_models.py
└── unit/
    └── test_local_model_setup.py
```

**Structure Decision**: Extend the existing single Python package with `local_model_setup.py` for
readiness and export logic. Reuse `model_adapters.py` for pipeline-compatible adapter config shape
and `contracts.py` for JSON schema validation.

## Complexity Tracking

No constitution violations or additional structural complexity are required.

## Phase 0: Research

Research decisions are captured in [research.md](./research.md). Key outcomes:

- Model weights/checkpoints are always operator-provided local paths; validation never downloads.
- RTX3050 4GB GPU is used only when an entry declares 4GB compatibility.
- NeRAF defaults to fallback-recommended on 4GB VRAM unless marked lightweight; Helix v0.7 is treated as lightweight-ready when its local asset exists.
- Readiness validation is required before adapter config export.
- Generated reports/configs are written only to ignored local output directories.

## Phase 1: Design & Contracts

Design artifacts:

- [data-model.md](./data-model.md)
- [contracts/local-hardware-profile.schema.json](./contracts/local-hardware-profile.schema.json)
- [contracts/local-model-setup-entry.schema.json](./contracts/local-model-setup-entry.schema.json)
- [contracts/model-readiness-report.schema.json](./contracts/model-readiness-report.schema.json)
- [contracts/exported-adapter-config.schema.json](./contracts/exported-adapter-config.schema.json)
- [quickstart.md](./quickstart.md)

## Constitution Check (Post-Design)

- **Target Speaker Fidelity**: PASS — setup entries require preprocessing and stage mappings that
  preserve existing extraction/acoustic-prior/spatialization contracts.
- **Modular Pipeline Contracts**: PASS — exported adapter config conforms to the existing pipeline
  adapter contract and reports stage-specific readiness.
- **Reproducible Model Integration**: PASS — all model identity, source, checkpoint/version,
  license, preprocessing, path, and device fields are contractually required.
- **Testable Audio Quality Gates**: PASS — quickstart defines local path rejection, GPU fallback,
  real-model-only export failure, mixed-mode export, and no-download behavior.
- **Observability and Resource Governance**: PASS — readiness report captures hardware baseline,
  selected device, resource risk, classification, and correction per model family.
