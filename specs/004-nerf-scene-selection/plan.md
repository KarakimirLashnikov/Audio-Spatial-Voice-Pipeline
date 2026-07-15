# Implementation Plan: NeRF Scene Selection

**Branch**: `004-nerf-scene-selection` | **Date**: 2026-07-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-nerf-scene-selection/spec.md`

## Summary

Add a local-only scene selection layer for a fixed six-scene subset of official NeRF Synthetic scenes. The feature extends the existing Python CLI/audio pipeline with a scene catalog, scene selection request validation, scene parameter provenance, scene readiness/fallback reporting, and contracts for scene catalog/request/report artifacts. Real scene execution is allowed only when local assets and license/usage metadata are present; explicit fallback produces deterministic placeholder priors or reports clearly marked as non-real scene priors.

## Technical Context

**Language/Version**: Python >= 3.11

**Primary Dependencies**: Existing `audio_pipeline` package, `numpy`, `jsonschema`; existing optional audio stack (`soundfile`, `scipy`) and model adapters remain compatible. No new remote service dependency is introduced.

**Storage**: Local filesystem only. Scene catalog/config metadata lives in project-local model/config paths; generated scene reports, placeholder priors, logs, and output audio remain under ignored local `runs/` output directories.

**Testing**: `pytest` with contract, unit, and integration tests. On this workstation, use `conda run -n clearvoice ...` for runtime smoke tests because the base Anaconda NumPy environment has been unstable.

**Target Platform**: Local Windows workstation and compatible local Python environments; no remote execution, upload, or automatic download during validation/execution.

**Project Type**: Python package plus CLI audio pipeline.

**Performance Goals**: A pipeline operator can list scenes, validate a scene selection, and understand ready/fallback/blocked status in under five minutes. Scene validation should complete before model inference and avoid loading heavy model code unless real-model execution is selected.

**Constraints**: Exactly six scene choices; fixed NeRF Synthetic subset; local-only paths; no automatic downloads; missing license/usage metadata blocks real-model scene execution; missing real assets block real-model-only execution; explicit fallback must mark placeholder priors/reports as non-real scene priors; source/listener coordinates must be within selected scene bounds; default duration handling preserves accepted input duration.

**Scale/Scope**: Six official pretrained scene records, single local input audio file per scene selection request, one run/report directory per validation or generation run. Multi-user service, remote storage, training, and dynamic scene discovery are out of scope.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Target Speaker Fidelity**: PASS. The feature validates input audio metadata before model execution and preserves accepted input duration by default. It does not alter target-speaker extraction behavior; any generated spatial/audio artifacts must keep existing sample-rate/channel/duration reporting.
- **Modular Pipeline Contracts**: PASS. The design adds explicit scene catalog, scene selection request, scene parameter set, and scene run report contracts. It preserves existing extraction, acoustic-prior, spatialization, and verification boundaries.
- **Reproducible Model Integration**: PASS. Scene records require scene ID, model/checkpoint source, local asset path, license/usage constraints, coordinate bounds, supported devices, and readiness status. Missing license/usage metadata blocks real-model execution.
- **Testable Audio Quality Gates**: PASS. Quickstart and contracts define repeatable validations for catalog listing, invalid scene rejection, input audio metadata, coordinate bounds, fallback marking, and real-model-only blocking.
- **Observability and Resource Governance**: PASS. Reports include selected scene, local asset status, license/usage metadata status, mode, parameters, artifact paths, actionable corrections, and local-only provenance.

No constitution violations are required.

## Project Structure

### Documentation (this feature)

```text
specs/004-nerf-scene-selection/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── scene-catalog.schema.json
│   ├── scene-selection-request.schema.json
│   └── scene-run-report.schema.json
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── cli.py                         # add scene-catalog / scene-validate commands
├── contracts.py                   # reuse JSON helpers and existing run/artifact contracts
├── config.py                      # reuse local path and output directory safeguards
├── pipeline.py                    # integrate scene-aware acoustic-prior/report flow if needed
├── stages/
│   ├── acoustic_priors.py         # extend scene-aware real/fallback prior generation if needed
│   └── spatialization.py          # continue consuming RIR WAV or fallback priors
└── scene_selection.py             # new scene catalog, request validation, reports

tests/
├── contract/
│   ├── test_scene_catalog_contract.py
│   ├── test_scene_selection_request_contract.py
│   └── test_scene_run_report_contract.py
├── unit/
│   └── test_scene_selection.py
└── integration/
    └── test_nerf_scene_selection.py
```

**Structure Decision**: Use the existing single Python package/CLI structure. Add a focused `scene_selection.py` module for catalog and validation logic, extend `cli.py` for user-facing commands, and connect to existing acoustic-prior/spatialization stages only where scene-aware artifacts must be produced.

## Phase 0: Research

Research completed in [research.md](./research.md).

Key decisions:

- Fixed six-scene NeRF Synthetic catalog instead of filesystem-derived or user-defined catalog.
- Local-only validation and execution; remote paths and automatic downloads remain out of scope.
- Deterministic placeholder fallback for missing real scene priors, clearly marked as non-real.
- Scene coordinate bounds are mandatory; out-of-bounds coordinates fail validation.
- Default duration handling preserves accepted input duration.
- Missing license/usage metadata blocks real-model scene execution.
- Extend the existing Python CLI pipeline rather than adding a separate application surface.

## Phase 1: Design and Contracts

Design artifacts generated:

- [data-model.md](./data-model.md): Defines `OfficialNeRFScene`, `SceneSelectionRequest`, `SceneParameterSet`, and `SceneRunReport` with validation rules and report state transitions.
- [contracts/scene-catalog.schema.json](./contracts/scene-catalog.schema.json): Requires exactly six scene records and scene metadata needed for validation.
- [contracts/scene-selection-request.schema.json](./contracts/scene-selection-request.schema.json): Defines operator request shape, fallback modes, positions, duration behavior, output directory, and overwrite preference.
- [contracts/scene-run-report.schema.json](./contracts/scene-run-report.schema.json): Defines validation/execution report fields including input audio metadata, selected scene status, mode, artifacts, corrections, and local-only assertion.
- [quickstart.md](./quickstart.md): Provides runnable validation scenarios for listing catalog, valid selection, invalid scene ID, coordinate bounds, fallback behavior, real-model-only blocking, and automated tests.

## Post-Design Constitution Check

- **Target Speaker Fidelity**: PASS. Data model and quickstart require input audio metadata and duration preservation by default.
- **Modular Pipeline Contracts**: PASS. Contracts separate catalog, request, parameter, report, and existing stage artifacts.
- **Reproducible Model Integration**: PASS. Scene contract requires source, checkpoint/local asset paths, license/usage constraints, coordinate bounds, and status.
- **Testable Audio Quality Gates**: PASS. Quickstart includes contract, unit, and integration validation expectations with measurable report fields.
- **Observability and Resource Governance**: PASS. Reports capture readiness, fallback/blocked mode, asset/license status, artifact paths, and actionable corrections.

No complexity exceptions are needed.

## Complexity Tracking

No constitution violations or additional complexity exceptions.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
