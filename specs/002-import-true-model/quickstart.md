# Quickstart: Import True Model

This guide validates real model adapter integration using local files only. It assumes the existing
verified fallback pipeline is already working.

## Prerequisites

- Python 3.11+ environment for the local CLI/library.
- Existing pipeline dependencies installed.
- Local model packages and runtime dependencies installed by the operator when testing true model
  adapters.
- User-provided local paths or cache locations for all required model assets/checkpoints.
- Permission to process all source media, target speaker references, and model assets used for
  validation.
- No source media, model-generated artifacts, reports, logs, or model metadata may be uploaded or
  published during normal validation.

## Commands

From the repository root, run commands with `PYTHONPATH=src` until the package is installed in
editable mode.

Example fallback baseline:

```bash
python -m audio_pipeline.cli run --default-sample --output-dir runs --run-id true-model-baseline --overwrite --x 0 --y 1 --z 0
python -m audio_pipeline.cli verify runs/true-model-baseline
```

Example real-model run shape after adapter support is implemented:

```bash
python -m audio_pipeline.cli run --default-sample --output-dir runs --run-id true-model-sample --overwrite --x 0 --y 1 --z 0 --model-config path/to/local-model-config.json --real-model-only
python -m audio_pipeline.cli verify runs/true-model-sample
```

Example mixed-mode run shape after adapter support is implemented:

```bash
python -m audio_pipeline.cli run --default-sample --output-dir runs --run-id true-model-mixed --overwrite --x 0 --y 1 --z 0 --model-config path/to/local-model-config.json --allow-fallback
```

The exact CLI flags may be finalized during implementation, but the user-facing behavior must match
this guide: pinned local adapter configuration, real-model-only failure on unavailable stages,
explicit mixed-mode fallback, and local verification artifacts.

**Validation recorded on 2026-07-15**: `python -m pytest` passed with 35 tests. The fallback baseline, stub real-model representative sample, independent verification, and baseline comparison scenarios produced local artifacts under `runs/true-model-baseline/` and `runs/true-model-sample/` with no mandatory contract violations.

## Scenario 1: Validate real-model-only configuration

1. Prepare a local adapter configuration that pins all three stages:
   - target speaker extraction;
   - acoustic-prior estimation;
   - spatial audio generation.
2. Ensure each configuration includes model family, source, checkpoint/version, license or usage
   constraints, preprocessing summary, local asset path/cache, and supported devices.
3. Run the pipeline in real-model-only mode with the representative sample.

**Expected outcome**:

- All three stages report `real_model` mode.
- No stage uses deterministic fallback.
- Run summary records model provenance, preprocessing, selected device, fallback status, and local
  artifact paths for every stage.
- Verification report passes mandatory audio contracts and representative smoke tests.
- Listening review metadata, if present, is recorded separately and does not override mandatory
  contract results.

## Scenario 2: Missing model asset failure

1. Configure all three model adapters but point one stage to a missing local asset path.
2. Run in real-model-only mode.

**Expected outcome**:

- The run fails before being marked successful.
- The failing stage is identified.
- The missing local asset path or cache location is named.
- The report includes at least one actionable correction.
- Completed earlier artifacts and logs remain local and inspectable.

## Scenario 3: Explicit mixed-mode fallback

1. Configure at least one real model adapter and leave another stage unavailable.
2. Enable fallback explicitly.
3. Run the representative sample.

**Expected outcome**:

- Real-model stages report `real_model` mode.
- Fallback stages report `fallback` mode.
- The run summary identifies whether each artifact was produced by a real model, fallback, or a
  mixed-mode dependency chain.
- Verification applies the same mandatory contracts to all artifacts.

## Scenario 4: Compare against fallback baseline

1. Run the deterministic fallback baseline for a representative sample.
2. Run a real-model or mixed-mode run for the same source media, target speaker reference, and target
   position.
3. Compare local run summaries and verification reports.

**Expected outcome**:

- Reviewer can identify selected models, fallback status, artifact paths, duration, channel count,
  and verification outcomes in under five minutes.
- Baseline artifacts remain available and are not overwritten.
- If the real-model artifact violates a mandatory contract, the real-model run is failed while the
  fallback baseline remains intact for diagnosis.

## Scenario 5: Local-only enforcement

1. Attempt to configure a model asset using a remote URL or cloud storage location.
2. Attempt to run a real-model stage.

**Expected outcome**:

- Configuration validation rejects non-local model asset locations.
- No source media, model assets, generated artifacts, reports, or logs are uploaded/exported.
- Failure summary explains that only local filesystem paths or local cache locations are allowed.

## Contract references

- Model adapter configuration: [contracts/model-adapter-config.schema.json](./contracts/model-adapter-config.schema.json)
- Model runtime status: [contracts/model-runtime-status.schema.json](./contracts/model-runtime-status.schema.json)
- Baseline comparison: [contracts/baseline-comparison.schema.json](./contracts/baseline-comparison.schema.json)
- Entity model: [data-model.md](./data-model.md)
