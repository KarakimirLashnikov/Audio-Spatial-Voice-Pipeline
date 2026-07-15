# Implementation Plan: Whole Process Verification

**Branch**: `001-whole-process-verify` | **Date**: 2026-07-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-whole-process-verify/spec.md`

## Summary

Implement a local, end-to-end audio pipeline runner that accepts a noisy monaural video, a target
speaker reference, and a user-provided target 3D position, then produces a clean target voice
artifact, acoustic scene priors, a spatial audio output, and a verification report. The plan uses a
single Python CLI/library structure with explicit stage contracts, local artifact storage, preserved
failed-run artifacts, default verification sample support, and repeatable audio quality gates.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: Standard library for orchestration and JSON reports; `numpy` for signal
sanity checks; `soundfile` or `scipy.io.wavfile` for WAV inspection/writing; optional adapters for
ClearerVoice-Studio-style target speaker extraction, NeRAF-style acoustic priors, and
ImmerseDiffusion-style FOA generation.

**Storage**: Local filesystem only. Each pipeline run writes artifacts under `runs/<run-id>/` with
stage subdirectories, `run-summary.json`, and `verification-report.json`.

**Testing**: `pytest` for unit and integration tests; generated or bundled tiny sample media for
repeatable contract verification.

**Target Platform**: Local desktop/workstation execution on Windows first, with portable paths and
no external upload/export behavior.

**Project Type**: Python CLI plus importable pipeline library.

**Performance Goals**: For the default tiny verification sample, the full stubbed/local validation
workflow completes in under 2 minutes on CPU-only hardware; model-backed production runs report
progress at least once per stage and do not appear stalled.

**Constraints**: All reports and artifacts remain local; failed-run partial artifacts are preserved
with failed status; mandatory audio contract violations fail the run; model training is out of
scope; GPU acceleration is optional and must have CPU-compatible fallback behavior or a clear
failure reason.

**Scale/Scope**: One user-initiated local pipeline run at a time for v1; one noisy monaural source,
one target speaker reference, one target 3D position, and one final FOA spatial audio artifact per
run.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Target Speaker Fidelity**: PASS — Spec requires target speaker reference, clean target voice
  artifact, intelligibility/alignment verification, and perceptual checklist fallback.
- **Modular Pipeline Contracts**: PASS — Plan defines extraction, acoustic-prior, spatialization,
  and verification stages with persisted contracts and stage artifacts.
- **Reproducible Model Integration**: PASS — Model adapters must record model family,
  checkpoint/version, source, usage constraints, preprocessing, and selected configuration in the
  run summary.
- **Testable Audio Quality Gates**: PASS — Verification report covers existence, readability,
  duration alignment, channel count/order, non-silent signal sanity checks, and listening checklist.
- **Observability and Resource Governance**: PASS — Run summary records progress, status, selected
  device/checkpoint, paths, failures, and resource/fallback behavior.

## Project Structure

### Documentation (this feature)

```text
specs/001-whole-process-verify/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── pipeline-run.schema.json
│   ├── stage-artifact.schema.json
│   └── verification-report.schema.json
└── tasks.md
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── __init__.py
├── cli.py
├── config.py
├── contracts.py
├── pipeline.py
├── stages/
│   ├── __init__.py
│   ├── extraction.py
│   ├── acoustic_priors.py
│   └── spatialization.py
├── verification.py
└── samples.py

tests/
├── contract/
│   ├── test_pipeline_run_contract.py
│   ├── test_stage_artifact_contract.py
│   └── test_verification_report_contract.py
├── integration/
│   └── test_whole_process_verify.py
└── unit/
    ├── test_artifact_paths.py
    ├── test_audio_contracts.py
    └── test_verification_rules.py

runs/
└── <run-id>/               # Generated local artifacts, ignored by git
```

**Structure Decision**: Use a single Python package and CLI because the feature is a local pipeline
rather than a web service. Stage modules keep model adapters isolated while shared contracts and
verification logic stay reusable across tests, CLI runs, and future UI/API wrappers.

## Complexity Tracking

No constitution violations or justified complexity exceptions are required.

## Phase 0: Research Summary

See [research.md](./research.md) for decisions on pipeline orchestration, artifact contracts,
verification gates, default sample generation, and model adapter boundaries.

## Phase 1: Design Summary

See [data-model.md](./data-model.md) for entities and state transitions. Contracts are defined in
[contracts/](./contracts/). End-to-end validation is documented in [quickstart.md](./quickstart.md).

## Post-Design Constitution Check

- **Target Speaker Fidelity**: PASS — Data model carries target-speaker reference and verification
  report contains intelligibility/alignment checks.
- **Modular Pipeline Contracts**: PASS — Contract schemas define pipeline run, stage artifact, and
  verification report boundaries.
- **Reproducible Model Integration**: PASS — Stage artifacts and run summary include model metadata
  and selected configuration.
- **Testable Audio Quality Gates**: PASS — Quickstart and verification contract define repeatable
  success/failure scenarios.
- **Observability and Resource Governance**: PASS — Pipeline run state includes stage statuses,
  progress events, failed artifact preservation, and local-only storage.
