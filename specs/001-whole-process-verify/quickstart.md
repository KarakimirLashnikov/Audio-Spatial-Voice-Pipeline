# Quickstart: Whole Process Verification

This guide validates the feature end-to-end using local files only. It is a run and verification
guide, not an implementation recipe.

## Prerequisites

- Python 3.11+ environment for the local CLI/library.
- Required audio inspection dependencies installed by the project setup.
- Optional model adapters configured if running real model-backed extraction, acoustic-prior, or
  spatialization stages.
- Permission to process any source media and target speaker reference used for validation.

## Commands

From the repository root, run commands with `PYTHONPATH=src` (PowerShell example: `$env:PYTHONPATH = "D:\\MyCode\\Python\\Audio\\src"`) until the package is installed in editable mode.

```bash
python -m audio_pipeline.cli run --default-sample --output-dir runs --run-id quickstart-sample --overwrite --x 0 --y 1 --z 0
python -m audio_pipeline.cli verify runs/quickstart-sample
python -m pytest
```

**Validation recorded on 2026-07-15**: `python -m pytest` passed with 19 tests. The quickstart sample produced local artifacts under `runs/quickstart-sample/` and independent verification passed with no mandatory contract violations.

## Scenario 1: Run the default verification sample

1. Generate or locate the default representative sample media.
2. Start a full pipeline run with:
   - local noisy monaural source media;
   - local target speaker reference;
   - user-provided target 3D position;
   - local output run directory.
3. Wait for the workflow to finish.

**Expected outcome**:

- A run directory is created under `runs/<run-id>/`.
- The run summary records source media, target reference, target position, selected models/settings,
  stage statuses, progress events, and local artifact paths.
- Stage artifacts include clean target voice, acoustic priors, spatial audio output, and verification
  report.
- `verification-report.json` passes all mandatory checks.
- No source media, reports, or artifacts are uploaded/exported.

## Scenario 2: Inspect intermediate stage outputs

1. Open the run summary from Scenario 1.
2. Review each stage entry.
3. Confirm every stage lists input relationship, output artifact, status, and contract fields.

**Expected outcome**:

- Extraction output has a clean voice artifact with duration, sample rate, and channel count.
- Acoustic-prior output has a structured local artifact with scene-prior metadata.
- Spatialization output has declared sample rate, duration, bit depth or dtype, channel count, and
  FOA channel convention/order when FOA is used.
- Model-backed stages record model family, checkpoint/version, source, preprocessing, and selected
  device or clear fallback behavior.

## Scenario 3: Verify previously generated artifacts

1. Run verification against the artifacts from Scenario 1 without rerunning all generation stages.
2. Compare the report to the original report.

**Expected outcome**:

- Verification can run independently against previous artifacts.
- Mandatory checks are repeated and recorded.
- The reviewer can identify source inputs, selected model versions, intermediate artifacts, and
  verification outcomes in under 5 minutes.

## Scenario 4: Mandatory audio contract failure

1. Provide or construct a spatial audio artifact with a missing file, unreadable audio, unexpected
   channel count, missing channel convention, silence, or duration mismatch beyond tolerance.
2. Run verification.

**Expected outcome**:

- Verification report status is `failed`.
- The pipeline run status is `failed`.
- The failed stage and mandatory contract violation are listed.
- At least one actionable correction is provided.
- Partial artifacts are preserved with explicit failed status.

## Scenario 5: Invalid input failure

1. Start a run with a silent source audio track or an invalid target speaker reference.
2. Let validation fail.

**Expected outcome**:

- The run fails before being reported as successful.
- The failure summary identifies the invalid input or stage.
- Existing generated artifacts are not overwritten unless replacement was explicitly requested.
- Partial artifacts and logs remain local for diagnosis.

## Contract references

- Pipeline run summary: [contracts/pipeline-run.schema.json](./contracts/pipeline-run.schema.json)
- Stage artifact: [contracts/stage-artifact.schema.json](./contracts/stage-artifact.schema.json)
- Verification report: [contracts/verification-report.schema.json](./contracts/verification-report.schema.json)
- Entity model: [data-model.md](./data-model.md)
